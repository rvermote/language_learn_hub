"""Import a KimchiReader word-status export and update listening progress.

Usage:
  uv run -m radio.import_words                 # newest ~/Downloads/word-statuses*.csv
  uv run -m radio.import_words path/to/file.csv
  uv run -m radio.import_words --dry-run       # show what would change, touch nothing
  uv run -m radio.import_words --auto          # only if the download is newer (used by run.command)

Safe to run while the radio is playing: it picks up the new list before its next block.
"""
import argparse
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

from . import config
from .scheduler import Tracker, read_statuses

DOWNLOADS = Path.home() / "Downloads"
KEEP_BACKUPS = 10
STATUS_NAMES = {"0": "unclassified", "1": "learning", "2": "known", "3": "ignored"}


def newest_download() -> Path | None:
    return max(DOWNLOADS.glob("word-statuses*.csv"), key=lambda p: p.stat().st_mtime, default=None)


def backup(current: Path) -> Path:
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dest = config.BACKUP_DIR / f"word-statuses-{time.strftime('%Y%m%d-%H%M%S')}.csv"
    shutil.copy2(current, dest)
    for old in sorted(config.BACKUP_DIR.glob("word-statuses-*.csv"))[:-KEEP_BACKUPS]:
        old.unlink()
    return dest


def report(old: dict[str, str], new: dict[str, str], tracker: Tracker) -> None:
    counts_old, counts_new = Counter(old.values()), Counter(new.values())
    for status in sorted(counts_old | counts_new):
        print(f"  {STATUS_NAMES.get(status, f'status {status}'):<13} "
              f"{counts_old[status]:>6,} -> {counts_new[status]:,}")

    def learning(statuses: dict[str, str]) -> set[str]:
        return {w for w, s in statuses.items() if s == config.VOCAB_STATUS}

    joined, left = learning(new) - learning(old), learning(old) - learning(new)
    resumed = {w for w in joined if w in tracker.heard}
    returning = {w for w in joined - resumed if w in tracker.known_before or old.get(w) == config.KNOWN_STATUS}
    print(f"  learning: +{len(joined):,} / -{len(left):,}")
    for count, text in [(len(returning), f"were known before -> they start at the {config.RETURNING_START} gap"),
                        (len(resumed), "were heard on the radio before -> their schedule resumes"),
                        (len(joined - resumed - returning), "brand-new -> they get the short same-day repeats first")]:
        if count:
            print(f"    {count:,} {text}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="export to import (default: newest in ~/Downloads)")
    ap.add_argument("--dry-run", action="store_true", help="show the changes without applying them")
    ap.add_argument("--auto", action="store_true", help="quietly skip if there is nothing newer to import")
    ap.add_argument("--force", action="store_true", help="import even if the file looks much smaller")
    args = ap.parse_args()

    target = config.VOCAB_FILE
    src = Path(args.file).expanduser() if args.file else newest_download()
    if not src or not src.exists():
        if not args.auto:
            print(f"No export found ({args.file or f'looking for {DOWNLOADS}/word-statuses*.csv'}).")
        return 0 if args.auto else 1
    if args.auto and target.exists() and src.stat().st_mtime <= target.stat().st_mtime:
        return 0  # already imported

    new = read_statuses(src)
    if not new:
        print(f"Could not read any words from {src}; nothing imported.")
        return 1
    old = read_statuses(target) or {}
    if len(new) < 0.5 * len(old) and not args.force:
        print(f"{src.name} has {len(new):,} words but the current list has {len(old):,}. "
              "That looks like an incomplete export; re-run with --force to import anyway.")
        return 1

    print(f"Importing {src} ({len(new):,} words)")
    tracker = Tracker(target, read_vocab=not args.dry_run)
    report(old, new, tracker)
    if args.dry_run:
        print("Dry run: nothing changed.")
        return 0

    if target.exists():
        print(f"Previous list backed up to {backup(target)}")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    shutil.copy2(src, tmp)
    tmp.replace(target)
    target.touch()  # newer than the download, so --auto won't import it again
    tracker.refresh()
    print(f"Updated {config.PROGRESS_FILE.name}. {tracker.summary()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
