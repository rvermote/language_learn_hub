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


def load_sentences(path: Path = config.SENTENCES_FILE) -> list[str]:
    try:
        return [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    except FileNotFoundError:
        return []


def setup() -> tuple[Tracker, list[str]]:
    """Load what the radio and episodes need, or exit with a clear message."""
    if not shutil.which(config.CLAUDE_BIN):
        sys.exit(f"Error: '{config.CLAUDE_BIN}' not found. Install Claude Code and log in first.")
    tracker = Tracker()
    if not tracker.words:
        sys.exit(f"Error: no words with status {config.VOCAB_STATUS} in '{config.VOCAB_FILE}' (missing or empty?).")
    sentences = load_sentences()
    if not sentences:
        sys.exit(f"Error: no sentences in '{config.SENTENCES_FILE}' (missing or empty?).")
    return tracker, sentences


# --- Claude output formats ---------------------------------------------------

def _obj(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props)}


STR = {"type": "string"}
TEXT_SCHEMA = _obj(text=STR)
BLOCK_SCHEMA = _obj(transition=STR, items={"type": "array", "items": _obj(korean=STR, word_english=STR, english=STR)})
QUIZ_SCHEMA = _obj(intro=STR, translations={"type": "array", "items": STR})


# --- Planner -----------------------------------------------------------------

class Planner:
    """Decides what comes next and asks Claude for the content, one segment at a time."""

    def __init__(self, tracker: Tracker, sentences: list[str]):
        self.tracker = tracker
        self.sentences = sentences
        self.format = random.choice(BROADCAST_FORMATS)
        self.tone = random.choice(HOST_TONES)
        self.words_until_quiz = config.WORDS_BETWEEN_QUIZZES.randint()
        self.blocks_played = -1  # -1: intro still to come

    async def next_segment(self) -> Segment:
        if self.blocks_played < 0:
            build = self._intro
        elif self.words_until_quiz <= 0:
            self.words_until_quiz = config.WORDS_BETWEEN_QUIZZES.randint()
            build = self._quiz
        else:
            build = self._word_block
        try:
            return await build()
        except llm.LLMError as e:
            print(f"[planner] Claude unavailable ({e}); playing your own sentences instead")
            return self._fallback()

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
                f"are moving on to a new segment about {self.format}.",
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
        self.blocks_played += 1
        self.words_until_quiz -= len(items)
        return Segment(f"block: {self.format}", steps, [w for w, _ in items])

    async def _quiz(self) -> Segment:
        print("[planner] generating translation quiz...")
        chosen = random.sample(self.sentences, min(config.QUIZ_SENTENCES.randint(), len(self.sentences)))
        numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(chosen, 1))
        data = await llm.generate_json(
            "As a Korean radio host, write 'intro': one or two Korean sentences announcing a "
            "translation challenge where listeners hear an English sentence and try to say it "
            "in Korean themselves before hearing the answer.\n"
            "Then write 'translations': a natural English translation of each of these Korean "
            f"sentences, in the same order, one string per sentence:\n{numbered}",
            QUIZ_SCHEMA,
        )
        if len(data["translations"]) != len(chosen):
            raise llm.LLMError("quiz translations did not match the number of sentences")

        steps = [Speak(data["intro"], config.HOST_VOICE, "-15%"), Pause(BEAT)]
        for korean, english in zip(chosen, data["translations"]):
            steps += [
                Speak(english, config.QUIZ_ENGLISH_VOICE, "-25%"),
                Pause(config.GAP_QUIZ_THINK),
                Speak(korean, config.ANSWER_VOICE, "-45%"),
                Pause(config.GAP_QUIZ_AFTER_ANSWER),
            ]
        return Segment("translation quiz", steps)

    def _fallback(self) -> Segment:
        """Offline content: a few of your own sentences, read slowly, no Claude needed."""
        steps = []
        for s in random.sample(self.sentences, min(3, len(self.sentences))):
            steps += [Speak(s, config.ANSWER_VOICE, "-30%"), Pause(config.GAP_QUIZ_AFTER_ANSWER)]
        return Segment("fallback sentences", steps)
