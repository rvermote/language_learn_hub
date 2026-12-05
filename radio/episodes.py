"""Render radio episodes as mp3 files, e.g. into a folder that syncs to your phone.

Usage:
  uv run -m radio.episodes              # one episode of EPISODE_MINUTES
  uv run -m radio.episodes -n 3         # three episodes, back to back
  uv run -m radio.episodes -m 30        # 30-minute episodes

Episodes contain the same segments and gaps as the live radio. Words are recorded as heard at
the moment they will play, assuming you listen to the episodes in order starting now, so the
short repeats (10 min, 1 hour) still happen inside an episode. Only finished episodes count.
"""
import argparse
import asyncio
import time

from . import audio, config, mp3
from .scheduler import Tracker
from .segments import Planner, Speak, setup

MAX_FAILURES = 3


async def build(tracker: Tracker, sentences: list[str], start: float, minutes: float) -> tuple[bytes, float]:
    """Return (audio, end time) for one episode on a virtual timeline starting at `start`."""
    now = start
    tracker.clock = lambda: now
    planner = Planner(tracker, sentences)
    out, failures = bytearray(), 0
    while now - start < minutes * 60:
        segment = None
        try:
            segment = await planner.next_segment()
            await audio.render_all(segment.steps)
        except Exception as e:
            failures += 1
            if segment:
                tracker.release(segment.words)
            if failures >= MAX_FAILURES:
                raise RuntimeError(f"giving up after {failures} failed segments ({e})") from e
            print(f"[episodes] skipped a segment: {e}")
            continue
        failures = 0
        for step in segment.steps:
            if isinstance(step, Speak):
                chunk = mp3.check(step.audio.read_bytes(), step.audio.name)
                if step.word:
                    tracker.record(step.word)  # heard at this point of the episode
            else:
                chunk = mp3.silence(step.gap.sample())
            out += chunk
            now += mp3.duration(chunk)
        print(f"[episodes] {segment.name}: {(now - start) / 60:.1f} of {minutes:g} min")
    return bytes(out), now


async def main_async(count: int, minutes: float) -> None:
    tracker, sentences = setup()
    config.EPISODES_DIR.mkdir(parents=True, exist_ok=True)
    audio.prune_cache()
    print(tracker.summary())
    tracker.autosave = False  # an unfinished episode must not count as heard

    start = time.time()
    stamp = time.localtime(start)  # one timestamp for the whole batch: names and titles match
    for i in range(1, count + 1):
        print(f"\nEpisode {i}/{count}")
        data, start = await build(tracker, sentences, start, minutes)
        path = config.EPISODES_DIR / f"korean-radio-{time.strftime('%Y%m%d-%H%M', stamp)}-{i:02d}.mp3"
        mp3.write(path, data, title=f"{time.strftime('%Y-%m-%d %H:%M', stamp)} · {i}/{count}", track=i)
        tracker.save()
        print(f"Saved {path} ({mp3.duration(data) / 60:.0f} min, {len(data) / 1e6:.1f} MB)")

    for old in sorted(config.EPISODES_DIR.glob("korean-radio-*.mp3"))[:-config.EPISODES_KEEP]:
        old.unlink()
        print(f"Deleted old episode {old.name}")
    print("\n" + tracker.summary())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-n", "--count", type=int, default=1, help="number of episodes (default 1)")
    ap.add_argument("-m", "--minutes", type=float, default=config.EPISODE_MINUTES,
                    help=f"length of each episode (default {config.EPISODE_MINUTES:g})")
    args = ap.parse_args()
    try:
        asyncio.run(main_async(args.count, args.minutes))
    except KeyboardInterrupt:
        print("\nStopped. Finished episodes are saved; the unfinished one was discarded.")


if __name__ == "__main__":
    main()
