# Korean immersion radio

A low-intensity background "radio" for passive Korean listening. It takes the words you are
learning in KimchiReader, has Claude write short radio segments around them, reads them aloud
(Korean, then English), and leaves deliberate quiet gaps so it stays easy to have on while
doing other things.

## Running

Double-click `run.command` (macOS) or `run.bat` (Windows), or from a terminal in this folder:

```bash
uv run -m radio
```

The launchers first import the newest KimchiReader export from `~/Downloads` (if there is a
newer one), then start the radio. Press Ctrl+C to stop.

Requirements: [uv](https://docs.astral.sh/uv/) (`brew install uv`), which sets up Python and
the packages from `pyproject.toml` by itself on first run, and
[Claude Code](https://claude.com/claude-code) installed and logged in. Text is generated with `claude -p`, so it uses your Claude subscription (not API
billing). Speech is generated with edge-tts (free, needs internet).

## Layout

```
radio/    the code (run with `uv run -m radio`)
data/     your personal files; gitignored
```

| File in `data/` | What it is |
|---|---|
| `word-statuses.csv` | KimchiReader word-status export (`word,status`; 1 = learning, 2 = known, 3 = ignored). Read only. |
| `sentences.txt` | Your own Korean sentences, one per line, used for the translation quiz and as offline fallback. |
| `progress.json` | What the radio has played and when (created automatically). |
| `csv_backups/` | The last 10 versions of `word-statuses.csv`, kept by the import script. |
| `audio_cache/` | Generated audio, pruned after 14 days unused. |

## Importing a new export

Exports are picked up automatically at launch. To import while the radio runs, or to check first:

```bash
uv run -m radio.import_words              # newest ~/Downloads/word-statuses*.csv
uv run -m radio.import_words --dry-run    # show what would change
uv run -m radio.import_words some.csv     # a specific file
```

## How words are scheduled

Every play counts as an exposure; no input from you is needed. A word comes back after
10 min, 1 hour, 1 day, 2 days, 4 days, and then weekly for as long as it stays in "learning".
Mark it known in KimchiReader to retire it. Words you knew before and moved back to learning
start at the 1-day gap. Each block keeps 2 slots for words not heard yet, so new words keep
flowing in even when many reviews are due.

## Settings (`.env`, all optional)

| Setting | Default | Meaning |
|---|---|---|
| `PLAYBACK_VOLUME` | `0.5` | 0.0 – 1.0 |
| `VOICE_RATE` | `+0%` | Speed of the Korean sentences, e.g. `-40%` |
| `CLAUDE_MODEL` | `haiku` | `sonnet` gives more natural Korean but uses more of your plan |
| `GAP_AFTER_SENTENCE` | `5` | Seconds between a Korean sentence and its translation |
| `GAP_BETWEEN_ITEMS` | `1` | Seconds between words |
| `GAP_BETWEEN_SEGMENTS` | `30-90` | Quiet break after each block (a range picks a random value) |
| `GAP_QUIZ_THINK` | `22` | Time to translate in your head during the quiz |
| `GAP_QUIZ_AFTER_ANSWER` | `10` | Pause after each quiz answer |
| `WORDS_PER_BLOCK` | `5-7` | Words per segment |
| `WORDS_BETWEEN_QUIZZES` | `18-22` | How often the translation quiz comes up |
| `NEW_WORDS_MIN_PER_BLOCK` | `2` | Slots per block reserved for words not heard yet |
| `SRS_INTERVALS` | `10m,1h,1d,2d,4d,7d` | Gaps between plays; the last one repeats |
| `RETURNING_START` | `1d` | Where previously known words start on that ladder |
| `HOST_VOICE`, `ANSWER_VOICE`, `ENGLISH_VOICE`, `QUIZ_ENGLISH_VOICE` | edge-tts voices | Any `edge-tts --list-voices` name |

## Code (`radio/`)

`__main__.py` (prepares the next segment while the current one plays) · `segments.py` (what each
segment contains) · `scheduler.py` (word picking and progress) · `llm.py` (Claude) ·
`audio.py` (speech, cache and playback) · `config.py` (settings) · `import_words.py` (CSV import).
