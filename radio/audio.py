"""Speech (edge-tts, cached on disk) and playback (pygame)."""
import asyncio
import hashlib
import os
import time
from pathlib import Path

import edge_tts

from . import config

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402  (must come after the env var above)

CACHE = config.AUDIO_CACHE_DIR


async def render(text: str, voice: str, rate: str = "+0%", retries: int = 3) -> Path:
    """Return an mp3 of `text`, generating it only if it isn't cached yet."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{hashlib.sha1(f'{voice}|{rate}|{text}'.encode()).hexdigest()}.mp3"
    if path.exists() and path.stat().st_size:
        path.touch()  # mark as recently used so pruning keeps it
        return path

    tmp = path.with_suffix(".part")
    for attempt in range(1, retries + 1):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(tmp))
            tmp.replace(path)
            return path
        except Exception as e:
            if attempt == retries:
                raise
            print(f"[tts] attempt {attempt} failed ({e}); retrying")
            await asyncio.sleep(2 * attempt)


async def render_all(steps: list, parallel: int = 4) -> None:
    """Render every Speak step of a segment (a few at a time) and attach the audio file."""
    limit = asyncio.Semaphore(parallel)

    async def one(step) -> None:
        async with limit:
            step.audio = await render(step.text, step.voice, step.rate)

    await asyncio.gather(*(one(s) for s in steps if hasattr(s, "voice")))  # Speak steps only


def prune_cache() -> None:
    """Delete cached audio not used in AUDIO_CACHE_DAYS, plus unfinished downloads."""
    cutoff = time.time() - config.AUDIO_CACHE_DAYS * 86400
    for f in CACHE.glob("*"):
        if f.suffix == ".part" or f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)


class Player:
    def __init__(self, volume: float):
        pygame.mixer.init()
        pygame.mixer.music.set_volume(volume)

    async def play(self, path: Path) -> None:
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            await asyncio.sleep(0.1)
        pygame.mixer.music.unload()
