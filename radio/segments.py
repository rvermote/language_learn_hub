"""Builds radio segments: each segment is a list of steps (speak a line / stay quiet)."""
import random
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import config, llm
from .config import BEAT, Range
from .scheduler import Tracker

BROADCAST_FORMATS = [
    "sharing a brief personal anecdote",
    "giving a piece of daily advice to listeners",
    "reading a fictional listener's message",
    "delivering a short, neutral informational update",
    "making a thoughtful observation about modern life",
    "discussing a common daily struggle",
]

HOST_TONES = [
    "warm and empathetic",
    "professional and objective",
    "lighthearted and casual",
    "calm and reflective",
    "upbeat and encouraging",
]


# --- Steps -------------------------------------------------------------------

@dataclass
class Speak:
    text: str
    voice: str
    rate: str = "+0%"
    word: str | None = None    # target word to record as heard when this line plays
    audio: Path | None = None  # filled in before playback


@dataclass
class Pause:
    gap: Range


@dataclass
class Segment:
    name: str
    steps: list = field(default_factory=list)
    words: list[str] = field(default_factory=list)  # target words reserved for this segment
    gap: Range = config.GAP_BETWEEN_SEGMENTS        # quiet break after the segment

    def __post_init__(self):
        self.steps.append(Pause(self.gap))


def setup() -> Tracker:
    """Load what the radio and episodes need, or exit with a clear message."""
    if not shutil.which(config.CLAUDE_BIN):
        sys.exit(f"Error: '{config.CLAUDE_BIN}' not found. Install Claude Code and log in first.")
    tracker = Tracker()
    if not tracker.words:
        sys.exit(f"Error: no words with status {config.VOCAB_STATUS} in '{config.VOCAB_FILE}' (missing or empty?).")
    return tracker


# --- Claude output formats ---------------------------------------------------

def _obj(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props)}


STR = {"type": "string"}
TEXT_SCHEMA = _obj(text=STR)
BLOCK_SCHEMA = _obj(transition=STR, recall_intro=STR, items={"type": "array", "items": _obj(korean=STR, word_english=STR, english=STR)})


# --- Planner -----------------------------------------------------------------

class Planner:
    """Decides what comes next and asks Claude for the content, one segment at a time."""

    def __init__(self, tracker: Tracker):
        self.tracker = tracker
        self.format = random.choice(BROADCAST_FORMATS)
        self.tone = random.choice(HOST_TONES)
        self.blocks_played = -1  # -1: intro still to come

    async def next_segment(self) -> Segment:
        """Raises llm.LLMError when Claude is unavailable; the caller retries later."""
        return await (self._intro() if self.blocks_played < 0 else self._word_block())

    async def _intro(self) -> Segment:
        print("[planner] generating introduction...")
        self.blocks_played = 0
        data = await llm.generate_json(
            "Briefly introduce yourself in Korean as the host of a Korean radio show, in 2-3 "
            "sentences. Be positive and light-hearted. At the end, briefly mention that the first "
            f"section is about {self.format}. Put the Korean text in 'text'.",
            TEXT_SCHEMA,
        )
        return Segment("intro", [Speak(data["text"], config.HOST_VOICE, "-10%")], gap=BEAT)

    async def _word_block(self) -> Segment:
        if self.blocks_played:  # every block after the first gets a new format and an announcement
            self.format = random.choice([f for f in BROADCAST_FORMATS if f != self.format])
            self.tone = random.choice([t for t in HOST_TONES if t != self.tone])

        words = self.tracker.pick(config.WORDS_PER_BLOCK.randint())
        print(f"[planner] generating block ({self.format}, {self.tone}): {', '.join(words)}")
        try:
            data = await llm.generate_json(
                f"You are a Korean radio host {self.format}, in a {self.tone} tone.\n"
                f"Target words, in this order: {', '.join(words)}\n\n"
                "For each target word, in the same order, write one item:\n"
                "- korean: one brief, natural TOPIK 3-4 level Korean sentence that uses the word, "
                "spoken in character as the host. The sentences should loosely follow each other "
                "as one radio segment.\n"
                "- word_english: the English meaning of the word as it is used in that sentence\n"
                "- english: a natural English translation of the sentence\n"
                "Also write 'transition': one Korean sentence in which the host announces that we "
                f"are moving on to a new segment about {self.format}.\n"
                "Also write 'recall_intro': one short, simple Korean sentence in which the host "
                "invites listeners to try saying a few of these sentences in Korean themselves "
                "when they hear them in English.",
                BLOCK_SCHEMA,
            )
        except BaseException:
            self.tracker.release(words)
            raise

        items = list(zip(words, data["items"]))  # Claude may drop an item: keep the ones covered
        self.tracker.release(words[len(items):])
        steps = [Speak(data["transition"], config.HOST_VOICE, "-15%"), Pause(BEAT)] if self.blocks_played else []
        for word, item in items:
            steps += [
                Speak(f"{word}\n\n{item['korean']}", config.HOST_VOICE, config.VOICE_RATE, word=word),
                Pause(config.GAP_AFTER_SENTENCE),
                Speak(f"{item['word_english']}\n\n{item['english']}", config.ENGLISH_VOICE),
                Pause(config.GAP_BETWEEN_ITEMS),
            ]
        steps += self._recall([item for _, item in items], data["recall_intro"])
        self.blocks_played += 1
        return Segment(f"block: {self.format}", steps, [w for w, _ in items])

    @staticmethod
    def _recall(items: list[dict], intro: str) -> list:
        """Replay a few of the block's sentences English-first, with time to say them in Korean.
        The words are not recorded again: they were heard minutes ago in this same block."""
        chosen = random.sample(items, min(config.RECALL_SENTENCES.randint(), len(items)))
        if not chosen:
            return []
        steps = [Speak(intro, config.HOST_VOICE, "-15%"), Pause(BEAT)]
        for item in chosen:
            steps += [
                Speak(item["english"], config.ENGLISH_VOICE),
                Pause(config.GAP_RECALL_THINK),
                Speak(item["korean"], config.HOST_VOICE, config.VOICE_RATE),
                Pause(config.GAP_BETWEEN_ITEMS),
            ]
        return steps
