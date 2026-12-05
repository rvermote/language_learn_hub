"""Korean immersion radio: prepares the next segment while the current one plays, with deliberate gaps.

Run with:  uv run -m radio
"""
import asyncio
import time

from . import audio, config
from .scheduler import Tracker
from .segments import Pause, Planner, setup


async def producer(planner: Planner, tracker: Tracker, queue: asyncio.Queue) -> None:
    pruned = time.time()
    while True:
        if time.time() - pruned > 3600:  # keep the audio cache small during long sessions
            audio.prune_cache()
            pruned = time.time()
        segment = None
        try:
            segment = await planner.next_segment()
            await audio.render_all(segment.steps)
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
    tracker, sentences = setup()
    print(f"Loaded {len(tracker.words)} target words and {len(sentences)} sentences.")
    print(tracker.summary())
    print(f"Using Claude model '{config.CLAUDE_MODEL}' via your subscription.")
    audio.prune_cache()
    player = audio.Player(config.PLAYBACK_VOLUME)
    queue: asyncio.Queue = asyncio.Queue(maxsize=1)

    print(f"Starting your Korean immersion radio at {config.PLAYBACK_VOLUME * 100:.0f}% volume.")
    print("Press Ctrl+C to stop.\n")
    await asyncio.gather(producer(Planner(tracker, sentences), tracker, queue), consumer(player, tracker, queue))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nRadio station turned off. See you next time!")
