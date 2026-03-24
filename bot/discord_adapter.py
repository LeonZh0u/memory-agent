"""Discord event handlers and message routing."""

import discord
from discord.ext import commands
import asyncio
from typing import Optional
from datetime import datetime


class DiscordAdapter(commands.Bot):
    """Discord bot with owner binding and agent integration."""

    def __init__(self, owner_user_id: int, agent, *args, **kwargs):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents, *args, **kwargs)

        self.owner_user_id = owner_user_id
        self.agent = agent
        self.owner_user: Optional[discord.User] = None
        self.send_lock = asyncio.Lock()  # Prevents simultaneous reactive + proactive messages

    async def setup_hook(self):
        """Called when bot is ready to start."""
        print(f"Bot logged in as {self.user}")

        # Fetch owner user
        try:
            self.owner_user = await self.fetch_user(self.owner_user_id)
            print(f"Owner bound: {self.owner_user.name} (ID: {self.owner_user_id})")
        except discord.NotFound:
            print(f"ERROR: Could not find user with ID {self.owner_user_id}")
        except Exception as e:
            print(f"Error fetching owner user: {e}")

    async def on_ready(self):
        """Called when bot is fully ready."""
        print(f"Ready! Serving guilds: {len(self.guilds)}")

        # Start heartbeat
        self.loop.create_task(self.agent.start_heartbeat(self))

    async def on_message(self, message: discord.Message):
        """Handle incoming messages."""
        # Ignore own messages
        if message.author == self.user:
            return

        # Only respond to owner
        if message.author.id != self.owner_user_id:
            return

        # Ignore commands
        if message.content.startswith("!"):
            await self.process_commands(message)
            return

        # Handle regular message through agent
        async with message.channel.typing():
            response = await self.agent.handle_message(
                user_id=message.author.id,
                user_name=message.author.name,
                content=message.content,
                timestamp=datetime.utcnow(),
            )

        # Use send lock to prevent collision with proactive messages
        if response:
            async with self.send_lock:
                await message.channel.send(response)

    async def send_to_owner(self, content: str) -> bool:
        """
        Send a proactive message to the owner.
        Uses send_lock to prevent collision with reactive responses.
        Returns True if successful, False otherwise.
        """
        if not self.owner_user:
            print("Cannot send to owner: owner_user not set")
            return False

        # Use send lock to coordinate with reactive message sending
        async with self.send_lock:
            try:
                # Send as DM
                await self.owner_user.send(content)
                print(f"Sent proactive message to owner: {content[:50]}...")
                return True
            except discord.Forbidden:
                print("Cannot DM owner: DMs are closed or bot is blocked")
                return False
            except Exception as e:
                print(f"Error sending to owner: {e}")
                return False


def setup_commands(bot: DiscordAdapter):
    """Register owner-only debug commands."""

    def is_owner():
        async def predicate(ctx):
            return ctx.author.id == bot.owner_user_id
        return commands.check(predicate)

    @bot.command(name="state")
    @is_owner()
    async def show_state(ctx):
        """Show current identity and relationship state."""
        identity = await bot.agent.get_identity()
        relationship = await bot.agent.get_relationship()

        embed = discord.Embed(title="Bot State", color=discord.Color.blue())
        embed.add_field(
            name="Identity",
            value=f"**Name:** {identity.provisional_name or 'not yet chosen'}\n"
                  f"**Confidence:** {identity.name_confidence:.2f}\n"
                  f"**Stage:** {identity.stage}",
            inline=False
        )
        embed.add_field(
            name="Relationship",
            value=f"**Owner:** {relationship.owner_name or 'learning'}\n"
                  f"**Trust:** {relationship.trust_level}\n"
                  f"**Ignored count:** {relationship.ignored_proactive_count}",
            inline=False
        )
        await ctx.send(embed=embed)

    @bot.command(name="memories")
    @is_owner()
    async def show_memories(ctx):
        """Show recent memories."""
        memories = await bot.agent.get_recent_memories(limit=10)

        if not memories:
            await ctx.send("No memories yet.")
            return

        embed = discord.Embed(title="Recent Memories", color=discord.Color.green())
        for mem in memories[:5]:  # Show top 5
            embed.add_field(
                name=mem.get("kind", "memory"),
                value=mem.get("text", "")[:100],
                inline=False
            )
        await ctx.send(embed=embed)

    @bot.command(name="heartbeat")
    @is_owner()
    async def trigger_heartbeat(ctx):
        """Manually trigger heartbeat evaluation and show reasoning."""
        await ctx.send("Evaluating heartbeat...")
        result = await bot.agent.evaluate_heartbeat()

        if result:
            embed = discord.Embed(title="Heartbeat Result", color=discord.Color.gold())
            embed.add_field(name="Decision", value="✓ Message queued", inline=False)
            embed.add_field(name="Reasoning", value=result["reasoning"][:1000], inline=False)
            embed.add_field(name="Message", value=result["message"][:500], inline=False)
            await ctx.send(embed=embed)
        else:
            await ctx.send("No proactive message needed at this time.")

    @bot.command(name="reset_cooldown")
    @is_owner()
    async def reset_cooldown(ctx):
        """Reset proactive message cooldown."""
        relationship = await bot.agent.get_relationship()
        relationship.cooldown_until = None
        relationship.ignored_proactive_count = 0
        await bot.agent.save_relationship(relationship)
        await ctx.send("Cooldown reset.")
