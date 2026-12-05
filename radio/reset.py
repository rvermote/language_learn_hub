"""Forget everything the radio has learned about your listening, and start the schedule over.

Usage:
  uv run -m radio.reset          # clear listening history (asks first)
  uv run -m radio.reset --all    # also delete the audio cache and generated episodes
  uv run -m radio.reset --yes    # don't ask

Kept: what comes from your KimchiReader exports (the current word list, which words you have
ever had as known, and when words first showed up). Cleared: which words were played, how often
and when, i.e. the whole replay schedule. A backup of progress.json is made first.

Stop the live radio and episode generation before resetting: a running radio would write its
in-memory history back on its next save.
"""
import argparse
import shutil
import sys
import time

from . import config
from .scheduler import Tracker


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="also delete the audio cache and generated episodes")
    ap.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    args = ap.parse_args()

    tracker = Tracker()
    episodes = list(config.EPISODES_DIR.glob("korean-radio-*.mp3"))
    cache = list(config.AUDIO_CACHE_DIR.glob("*"))
    print(f"Listening history for {len(tracker.heard):,} words will be cleared "
          f"(the CSV word list and the {len(tracker.known_before):,} previously known words are kept).")
    if args.all:
        print(f"Also deleted: {len(cache):,} cached audio clips and {len(episodes)} episodes in {config.EPISODES_DIR}.")
    print("Make sure the radio and episode generation are not running.")
    if not args.yes and input("Reset? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Nothing changed.")
        return 1

    if config.PROGRESS_FILE.exists():
        backup = config.PROGRESS_FILE.with_name(f"{config.PROGRESS_FILE.name}.before-reset-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(config.PROGRESS_FILE, backup)
        print(f"Backup: {backup}")
    tracker.heard = {}
    tracker.save(merge=False)  # a merging save would bring the history back from disk
    if args.all:
        shutil.rmtree(config.AUDIO_CACHE_DIR, ignore_errors=True)
        for ep in episodes:
            ep.unlink()
    print("Done. " + Tracker().summary())
    return 0


if __name__ == "__main__":
    sys.exit(main())
