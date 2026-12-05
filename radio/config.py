"""All settings, read once from the environment / .env file. See README.md for what each one does."""
import os
import random
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Range:
    """A fixed value ("5") or a random range ("30-90"), e.g. for pauses in seconds or word counts."""
    low: float
    high: float

    @classmethod
    def parse(cls, raw: str) -> "Range":
        parts = [float(p) for p in raw.replace(" ", "").split("-")]
        return cls(parts[0], parts[-1])

    def sample(self) -> float:
        return random.uniform(self.low, self.high)

    def randint(self) -> int:
        return random.randint(int(self.low), int(self.high))


BEAT = Range(1, 1)  # short pause after an announcement


def _env(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def _path(name: str, default: str) -> Path:
    return ROOT / Path(_env(name, default)).expanduser()  # absolute paths in .env stay absolute


def _range(name: str, default: str) -> Range:
    return Range.parse(_env(name, default))


def _rate(name: str, default: str) -> str:
    """edge-tts wants a signed percentage like '+0%' or '-15%'."""
    raw = _env(name, default)
    return raw if raw[:1] in "+-" else f"+{raw}"


# --- Files ---
VOCAB_FILE = _path("VOCAB_FILE", "data/word-statuses.csv")
PROGRESS_FILE = _path("PROGRESS_FILE", "data/progress.json")
BACKUP_DIR = _path("BACKUP_DIR", "data/csv_backups")
AUDIO_CACHE_DIR = _path("AUDIO_CACHE_DIR", "data/audio_cache")
AUDIO_CACHE_DAYS = float(_env("AUDIO_CACHE_DAYS", "2"))  # clips are rarely reused: keep briefly
EPISODES_DIR = _path("EPISODES_DIR", "~/Sync/Korean_Radio")  # point this at a folder that syncs to your phone
EPISODE_MINUTES = float(_env("EPISODE_MINUTES", "60"))
EPISODES_KEEP = int(_env("EPISODES_KEEP", "10"))      # older episodes are deleted
VOCAB_STATUS = _env("VOCAB_STATUS", "1")  # KimchiReader status to train ("learning")
KNOWN_STATUS = _env("KNOWN_STATUS", "2")  # KimchiReader status meaning "known"

# --- Claude (through the `claude` CLI, so it uses your Claude subscription) ---
CLAUDE_BIN = _env("CLAUDE_BIN", "claude")
CLAUDE_MODEL = _env("CLAUDE_MODEL", "haiku")
CLAUDE_TIMEOUT = float(_env("CLAUDE_TIMEOUT", "180"))
CLAUDE_RETRIES = int(_env("CLAUDE_RETRIES", "3"))

# --- Audio ---
PLAYBACK_VOLUME = float(_env("PLAYBACK_VOLUME", "0.5"))
VOICE_RATE = _rate("VOICE_RATE", "+0%")
HOST_VOICE = _env("HOST_VOICE", "ko-KR-SunHiNeural")
ENGLISH_VOICE = _env("ENGLISH_VOICE", "en-US-AriaNeural")

# --- Pauses (seconds) ---
GAP_AFTER_SENTENCE = _range("GAP_AFTER_SENTENCE", "5")
GAP_BETWEEN_ITEMS = _range("GAP_BETWEEN_ITEMS", "10")
GAP_BETWEEN_SEGMENTS = _range("GAP_BETWEEN_SEGMENTS", "40-50")
GAP_RECALL_THINK = _range("GAP_RECALL_THINK", "20")

# --- Structure ---
WORDS_PER_BLOCK = _range("WORDS_PER_BLOCK", "17-29")
RECALL_SENTENCES = _range("RECALL_SENTENCES", "2-3")  # sentences replayed English-first at the end of a block; 0 = off

# --- Spaced repetition ---
NEW_WORDS_MIN_PER_BLOCK = int(_env("NEW_WORDS_MIN_PER_BLOCK", "2"))
SRS_INTERVALS = _env("SRS_INTERVALS", "10m,1h,1d,2d,4d,7d")  # last gap repeats until marked known
RETURNING_START = _env("RETURNING_START", "1d")  # where previously known words join the ladder
