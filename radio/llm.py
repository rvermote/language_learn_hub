"""Text generation through the Claude Code CLI (`claude -p`), billed to your Claude subscription."""
import asyncio
import json
import os
import tempfile

from . import config


class LLMError(Exception):
    pass


SYSTEM_PROMPT = (
    "You write Korean listening material for a background 'radio' that an intermediate "
    "(TOPIK 3-4) learner listens to while doing other things. Write natural, spoken-style "
    "Korean that is easy to follow by ear: short sentences, everyday vocabulary, no rare "
    "idioms. English translations must be natural and faithful. Never use markdown, "
    "romanization, emoji or stage directions in any field."
)


def _subprocess_env() -> dict:
    env = dict(os.environ)
    # If an API key is set, the CLI would bill the API instead of the subscription.
    env.pop("ANTHROPIC_API_KEY", None)
    return env


async def _run_once(prompt: str, schema: dict) -> dict:
    cmd = [
        config.CLAUDE_BIN, "-p",
        "--model", config.CLAUDE_MODEL,
        "--output-format", "json",
        "--json-schema", json.dumps(schema),
        "--system-prompt", SYSTEM_PROMPT,
        "--tools", "",
        "--strict-mcp-config",
        "--setting-sources", "",
        "--no-session-persistence",
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=tempfile.gettempdir(),  # keep project files / CLAUDE.md out of the context
        env=_subprocess_env(),
    )
    try:
        out, err = await asyncio.wait_for(
            proc.communicate(prompt.encode("utf-8")), timeout=config.CLAUDE_TIMEOUT
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise LLMError(f"claude timed out after {config.CLAUDE_TIMEOUT:.0f}s")

    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        detail = (err or out).decode("utf-8", "replace").strip()[:300]
        raise LLMError(f"claude exited with code {proc.returncode}: {detail}")

    if result.get("is_error") or result.get("structured_output") is None:
        raise LLMError(f"claude returned no usable output: {str(result.get('result'))[:300]}")
    return result["structured_output"]


async def generate_json(prompt: str, schema: dict) -> dict:
    """Ask Claude for JSON matching `schema`. Retries with backoff, then raises LLMError."""
    last_error = None
    for attempt in range(1, config.CLAUDE_RETRIES + 1):
        try:
            return await _run_once(prompt, schema)
        except (LLMError, OSError) as e:
            last_error = e
            if attempt < config.CLAUDE_RETRIES:
                wait = 5 * 2 ** (attempt - 1)
                print(f"[claude] attempt {attempt} failed ({e}); retrying in {wait}s")
                await asyncio.sleep(wait)
    raise LLMError(str(last_error))
