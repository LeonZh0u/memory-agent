# Migration from Bloomberg LLM Client to OpenAI

This document summarizes the changes made to migrate from Bloomberg's internal LLM client to OpenAI.

## Files Changed

### Core LLM Client
**File:** `bot/llm.py`
- Replaced `bloomberg.ai.llm_client.AsyncRemoteLLM` with `openai.AsyncOpenAI`
- Removed Bloomberg-specific imports (`Turn`, `GenerationConfig`)
- Updated `chat()` method to use OpenAI's `chat.completions.create()`
- Updated `structured()` method to use OpenAI's response format
- Implemented `image()` method to use DALL-E 3 for image generation
- Added `OPENAI_API_KEY` validation in `__init__`

### Main Entry Point
**File:** `bot/main.py`
- Removed SSL certificate configuration (Bloomberg-specific)
- Removed `CA_BUNDLE_PATH` environment variable setup
- Updated initialization message to reference OpenAI instead of Bloomberg AI
- Changed default model from `gemini-2.5-flash-lite` to `gpt-4o`

### Test Scripts
**File:** `scripts/interactive_test.py`
- Removed SSL certificate configuration
- Updated default model from `gemini-2.5-flash-lite` to `gpt-4o`
- Updated initialization message

**File:** `scripts/heartbeat_simulation.py`
- Removed SSL certificate configuration
- Updated default model from `gemini-2.5-flash-lite` to `gpt-4o`

### Dependencies
**File:** `requirements.txt`
- Removed: `bloomberg.ai.llm_client[remote]==0.6.4`
- Added: `openai>=1.0.0`

### Environment Configuration
**File:** `.env.example`
- Removed: `LLM_CLIENT_ROLE_USER`, `LLM_CLIENT_ROLE_PWD`, `CA_BUNDLE_PATH`
- Added: `OPENAI_API_KEY`
- Changed default `LLM_MODEL` from `gemini-2.5-flash-lite` to `gpt-4o`

### Documentation
**File:** `README.md`
- Updated architecture description: "Bloomberg AI client wrapper" → "OpenAI client wrapper"
- Updated configuration section with new environment variables
- Changed default model references

**File:** `CLAUDE.md`
- Updated setup instructions with new environment variables
- Updated LLM Integration section to reference OpenAI
- Added mention of DALL-E image generation capability

## Required Environment Variables (NEW)

```bash
# Required
OPENAI_API_KEY=your_openai_api_key_here

# Optional (with defaults)
LLM_MODEL=gpt-4o  # Default model
```

## Installation Steps

1. Install new dependencies:
```bash
pip install -r requirements.txt
```

2. Update your `.env` file:
```bash
# Remove these (no longer needed):
# LLM_CLIENT_ROLE_USER
# LLM_CLIENT_ROLE_PWD
# CA_BUNDLE_PATH

# Add this:
OPENAI_API_KEY=your_openai_api_key_here
```

3. Run tests to verify:
```bash
python3 scripts/interactive_test.py
```

## API Differences

### Chat Completion
- **Before:** `AsyncRemoteLLM.generate(prompt=[turns], config=GenerationConfig(...))`
- **After:** `AsyncOpenAI.chat.completions.create(model=..., messages=..., ...)`

### Structured Output
- **Before:** Bloomberg's `response_format` with `json_schema`
- **After:** OpenAI's native `response_format` (supports `json_object` and `json_schema`)

### Image Generation
- **Before:** Not implemented (stub only)
- **After:** Fully functional using DALL-E 3 via `client.images.generate()`

## Supported Models

The client now supports any OpenAI model, including:
- `gpt-4o` (default)
- `gpt-4-turbo`
- `gpt-4`
- `gpt-3.5-turbo`
- And any future OpenAI models

## Breaking Changes

None. The interface remains the same - only the underlying implementation changed.

## Testing

All existing functionality should work identically:
- Agent chat responses
- Structured state updates
- Heartbeat evaluation
- Interactive testing
- Discord integration

The only user-facing change is the need for an OpenAI API key instead of Bloomberg credentials.
