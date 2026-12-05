"""Korean immersion radio: prepares the next segment while the current one plays, with deliberate gaps.

Run with:  uv run -m radio
"""
import asyncio
import shutil
import sys

from . import audio, config
from .scheduler import Tracker
from .segments import Pause, Planner, Speak, load_sentences


async def producer(planner: Planner, tracker: Tracker, queue: asyncio.Queue) -> None:
    while True:
        segment = None
        try:
            segment = await planner.next_segment()
            for step in segment.steps:
                if isinstance(step, Speak):
                    step.audio = await audio.render(step.text, step.voice, step.rate)
        except Exception as e:  # never let a bad segment stop the radio
            print(f"[producer] failed to build a segment: {e}")
            if segment:
                tracker.release(segment.words)
            await asyncio.sleep(10)
            continue
        await queue.put(segment)  # waits while the next segment is already queued


async def consumer(player: audio.Player, tracker: Tracker, queue: asyncio.Queue) -> None:
    while True:
        segment = await queue.get()
        print(f"\n=== {segment.name} ===")
        for step in segment.steps:
            if isinstance(step, Pause):
                await asyncio.sleep(step.gap.sample())
                continue
            print(f"{step.text}\n")
            try:
                await player.play(step.audio)
            except Exception as e:
                print(f"[player] could not play line: {e}")
            if step.word:
                tracker.record(step.word)


async def main() -> None:
    if not shutil.which(config.CLAUDE_BIN):
        sys.exit(f"Error: '{config.CLAUDE_BIN}' not found. Install Claude Code and log in first.")
    tracker = Tracker()
    if not tracker.words:
        sys.exit(f"Error: no words with status {config.VOCAB_STATUS} in '{config.VOCAB_FILE}' (missing or empty?).")
    sentences = load_sentences()
    if not sentences:
        sys.exit(f"Error: no sentences found in '{config.SENTENCES_FILE}'.")

    print(f"Loaded {len(tracker.words)} target words and {len(sentences)} sentences.")
    print(tracker.summary())
    print(f"Using Claude model '{config.CLAUDE_MODEL}' via your subscription.")
    audio.prune_cache()
    player = audio.Player(config.PLAYBACK_VOLUME)
    queue: asyncio.Queue = asyncio.Queue(maxsize=1)

    print(f"Starting your Korean immersion radio at {config.PLAYBACK_VOLUME * 100:.0f}% volume.")
    print("Press Ctrl+C to stop.\n")
    await asyncio.gather(producer(Planner(tracker, sentences), tracker, queue), consumer(player, tracker, queue))


def run() -> None:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nRadio station turned off. See you next time!")


if __name__ == "__main__":
    run()
