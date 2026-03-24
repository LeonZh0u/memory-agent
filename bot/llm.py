"""OpenAI LLM client wrapper with graceful fallbacks."""

import os
import json
from typing import Optional, Dict, Any, List
from openai import AsyncOpenAI
import asyncio


class LLMClient:
    """Thin wrapper around OpenAI client."""

    def __init__(self, model: str = "gpt-4o"):
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")

        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.8,
        max_tokens: Optional[int] = None,
    ) -> Optional[str]:
        """
        Generate a conversational response.
        Returns None on failure.
        """
        try:
            # Call OpenAI chat completion API
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )

            # Extract content from the response
            if response.choices and len(response.choices) > 0:
                return response.choices[0].message.content
            else:
                print(f"Unexpected response format: {response}")
                return None
        except Exception as e:
            print(f"LLM chat error: {e}")
            import traceback
            traceback.print_exc()
            return None

    async def structured(
        self,
        messages: List[Dict[str, str]],
        response_format: Dict[str, Any],
        temperature: float = 0.3,
    ) -> Optional[Dict[str, Any]]:
        """
        Generate a structured JSON response with strict schema validation.
        Returns None on failure.

        response_format should be a dict containing either:
        - {"type": "json_object"} for basic JSON mode
        - Full OpenAI schema format with "type": "json_schema" and "json_schema"
        """
        try:
            # Build OpenAI-compatible response format
            openai_format = None
            if response_format:
                if response_format.get("type") == "json_object":
                    # Use OpenAI's JSON mode
                    openai_format = {"type": "json_object"}
                elif response_format.get("type") == "json_schema":
                    # Use structured outputs with schema
                    openai_format = response_format

            # Call OpenAI API with response format
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
            }

            if openai_format:
                kwargs["response_format"] = openai_format

            response = await self.client.chat.completions.create(**kwargs)

            # Extract content from the response
            if response.choices and len(response.choices) > 0:
                content = response.choices[0].message.content
            else:
                print(f"Unexpected response format: {response}")
                return None

            if not content:
                return None

            # Try to extract JSON from markdown code blocks if present
            content = content.strip()
            if content.startswith("```json"):
                content = content[7:]  # Remove ```json
            if content.startswith("```"):
                content = content[3:]  # Remove ```
            if content.endswith("```"):
                content = content[:-3]  # Remove trailing ```
            content = content.strip()

            return json.loads(content)
        except json.JSONDecodeError as e:
            print(f"JSON decode error: {e}")
            print(f"Content was: {content[:200] if 'content' in locals() else 'N/A'}")
            import traceback
            traceback.print_exc()
            return None
        except Exception as e:
            print(f"LLM structured error: {e}")
            import traceback
            traceback.print_exc()
            return None

    async def image(
        self,
        prompt: str,
        size: str = "1024x1024",
        quality: str = "standard",
    ) -> Optional[str]:
        """
        Generate an image from a prompt using DALL-E.
        Returns URL on success, None on failure.
        """
        try:
            response = await self.client.images.generate(
                model="dall-e-3",
                prompt=prompt,
                size=size,
                quality=quality,
                n=1,
            )

            if response.data and len(response.data) > 0:
                return response.data[0].url
            else:
                print(f"Unexpected image response format: {response}")
                return None
        except Exception as e:
            print(f"Image generation error: {e}")
            import traceback
            traceback.print_exc()
            return None


# Global instance - initialized in main
_llm_client: Optional[LLMClient] = None


def init_llm(model: str = "gpt-4o") -> None:
    """Initialize global LLM client."""
    global _llm_client
    _llm_client = LLMClient(model)


def get_llm() -> LLMClient:
    """Get global LLM client."""
    if _llm_client is None:
        raise RuntimeError("LLM client not initialized. Call init_llm() first.")
    return _llm_client
