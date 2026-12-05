"""Exposure-based spaced repetition for passive listening.

Every play counts as an exposure; no feedback is needed. A word moves one step up the interval
ladder only when it is heard while due, so extra early plays don't rush it through the schedule.
The ladder settles on a regular gap (weekly by default) for as long as the word stays in the
learning status: you retire it by marking it known in KimchiReader. Words seen as known before
skip the same-day steps meant for brand-new words.

The KimchiReader CSV is only read, never written, and is re-read whenever it changes on disk.
History is kept for words that leave the learning list, so a word that comes back resumes.
"""
import csv
import json
import os
import random
import re
import time
from itertools import chain
from pathlib import Path

from . import config


def parse_duration(text: str) -> float:
    """'30s', '10m', '1h', '2d' -> seconds."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smhd])\s*", text)
    if not m:
        raise ValueError(f"bad duration {text!r}; use e.g. 10m, 1h, 2d")
    return float(m[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m[2]]


INTERVALS = [parse_duration(p) for p in config.SRS_INTERVALS.split(",")]
RETURNING_STEP = next((i for i, v in enumerate(INTERVALS) if v >= parse_duration(config.RETURNING_START)),
                      len(INTERVALS) - 1)


def read_statuses(path: Path) -> dict[str, str] | None:
    """word -> status for every row of a KimchiReader export, or None if unreadable."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            return {row[0].strip(): row[1].strip() for row in csv.reader(f) if len(row) >= 2 and row[0].strip()}
    except (OSError, UnicodeDecodeError, csv.Error):
        return None


class Tracker:
    def __init__(self, vocab_path: Path = config.VOCAB_FILE, path: Path = config.PROGRESS_FILE,
                 read_vocab: bool = True):
        self.path, self.vocab_path = Path(path), Path(vocab_path)
        self.vocab_mtime = None
        data = self._load()
        self.heard: dict[str, dict] = data.get("heard", {})    # per-word listening history
        self.added: dict[str, float] = data.get("added", {})   # when a word first entered learning
        self.known_before: set[str] = set(data.get("known_before", []))  # ever seen as known
        self.words: list[str] = []
        self.reserved: set[str] = set()  # picked for a segment that hasn't played yet
        self.clock = time.time  # episodes swap in a virtual clock: "when will this be heard"
        self.autosave = True    # episodes save only once an episode file is written
        if read_vocab:
            self.refresh()

    # --- persistence ---

    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            backup = self.path.with_name(f"{self.path.name}.corrupt-{int(time.time())}")
            self.path.replace(backup)
            print(f"[scheduler] could not read {self.path.name} ({e}); moved it to {backup.name} and started fresh")
            return {}

    def save(self, merge: bool = True) -> None:
        """Merge with what is on disk first, so the live radio, episode generation and imports
        can run side by side: per word the most recent play wins. merge=False overwrites."""
        try:
            disk = json.loads(self.path.read_text(encoding="utf-8")) if merge else {}
        except (OSError, json.JSONDecodeError):
            disk = {}
        for w, s in disk.get("heard", {}).items():
            if s.get("last", 0) > self.heard.get(w, {}).get("last", -1):
                self.heard[w] = s
        for w, t in disk.get("added", {}).items():
            self.added[w] = min(t, self.added.get(w, t))
        self.known_before.update(disk.get("known_before", []))

        data = {"heard": self.heard, "added": self.added, "known_before": sorted(self.known_before)}
        tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(self.path)

    # --- vocabulary ---

    def refresh(self) -> None:
        """Re-read the CSV if it changed on disk (e.g. a new KimchiReader export)."""
        try:
            mtime = self.vocab_path.stat().st_mtime
        except OSError:
            return  # briefly missing while being replaced: keep the current list
        if mtime == self.vocab_mtime:
            return
        statuses = read_statuses(self.vocab_path) or {}
        words = [w for w, s in statuses.items() if s == config.VOCAB_STATUS]
        if not words:
            print(f"[scheduler] {self.vocab_path.name} has no learning words right now; keeping the previous list")
            return

        self.vocab_mtime = mtime
        self.known_before.update(w for w, s in statuses.items() if s == config.KNOWN_STATUS)
        before, self.words = set(self.words), words
        now = self.clock()
        for w in words:
            self.added.setdefault(w, now)
        joined, left = len(set(words) - before), len(before - set(words))
        if before and (joined or left):
            print(f"[scheduler] vocabulary updated: +{joined} learning, -{left} no longer learning")
        if self.autosave:
            self.save()

    # --- picking ---

    def pick(self, n: int) -> list[str]:
        """Choose n words: a few unheard words always get a slot (variety), due reviews fill the
        next slots, then more unheard words, then the least recently heard words."""
        self.refresh()
        now = self.clock()
        free = [w for w in self.words if w not in self.reserved]
        new = self._order_new([w for w in free if w not in self.heard])
        seen = [w for w in free if w in self.heard]
        due = sorted((w for w in seen if self.heard[w]["due"] <= now), key=lambda w: self.heard[w]["due"])
        stale = sorted((w for w in seen if self.heard[w]["due"] > now), key=lambda w: self.heard[w]["last"])

        k = min(config.NEW_WORDS_MIN_PER_BLOCK, n)
        picked = (new[:k] + due + new[k:] + stale)[:n]
        random.shuffle(picked)
        self.reserved.update(picked)
        return picked

    def _order_new(self, new: list[str]) -> list[str]:
        """Alternate the most recently added words with random older ones."""
        shuffled = random.sample(new, len(new))
        newest = sorted(shuffled, key=lambda w: -self.added.get(w, 0))  # stable sort: ties stay random
        return list(dict.fromkeys(chain.from_iterable(zip(newest, shuffled))))

    # --- recording ---

    def record(self, word: str) -> None:
        """Count one play of `word` and schedule its next appearance."""
        self.reserved.discard(word)
        now = self.clock()
        if word not in self.heard:
            start = RETURNING_STEP if word in self.known_before else 0
            self.heard[word] = {"exposures": 0, "step": start, "due": now, "first": now}
        s = self.heard[word]
        s["exposures"] += 1
        s["last"] = now
        if s["due"] <= now:  # heard on time (or late): move up the ladder
            s["due"] = now + INTERVALS[min(s["step"], len(INTERVALS) - 1)]
            s["step"] += 1
        if self.autosave:
            self.save()

    def release(self, words: list[str]) -> None:
        """Give back reserved words whose segment was dropped."""
        self.reserved.difference_update(words)

    def summary(self) -> str:
        now = self.clock()
        seen = [w for w in self.words if w in self.heard]
        due = sum(self.heard[w]["due"] <= now for w in seen)
        settled = sum(self.heard[w]["step"] >= len(INTERVALS) for w in seen)
        unheard = [w for w in self.words if w not in self.heard]
        returning = sum(w in self.known_before for w in unheard)
        return (f"{len(self.words)} learning words: {len(seen)} heard before ({due} due now, "
                f"{settled} at the longest gap), {len(unheard)} not heard yet "
                f"({returning} of them previously known)")
