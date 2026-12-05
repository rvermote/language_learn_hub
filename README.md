# Korean immersion radio

A low-intensity background "radio" for passive Korean listening. It takes the words you are
learning in KimchiReader, has Claude write short radio segments around them, reads them aloud
(Korean, then English), and leaves deliberate quiet gaps so it stays easy to have on while
doing other things. Each block ends with a short recall round: a few of its sentences come back
in English first, with a pause to say them in Korean yourself before you hear the answer.

## Running

Double-click `run.command` (macOS) or `run.bat` (Windows), or from a terminal in this folder:

```bash
uv run -m radio
```

The launchers first import the newest KimchiReader export from `~/Downloads` (if there is a
newer one), then start the radio. Press Ctrl+C to stop. To start a launcher from elsewhere,
e.g. the Desktop, use an alias (Finder: right-click > Make Alias), not a copy.

Requirements: [uv](https://docs.astral.sh/uv/) (`brew install uv`), which sets up Python and
the packages from `pyproject.toml` by itself on first run, and
[Claude Code](https://claude.com/claude-code) installed and logged in. Text is generated with
`claude -p`, so it uses your Claude subscription (not API billing). Speech is generated with
edge-tts (free, needs internet).

### Shell commands (optional)

To get `radio`, `radio-episodes`, `radio-import` and `radio-reset` in any terminal, run this
once (zsh; it appends to `~/.zshrc`):

```bash
cat >> ~/.zshrc <<'EOF'

# --- Korean radio ---
export RADIO_DIR="$HOME/Documents/python_scripts"
unalias radio radio-episodes radio-import radio-reset 2>/dev/null

function _radio { uv run --quiet --directory "$RADIO_DIR" -m "$@"; }
function radio          { _radio radio.import_words --auto; _radio radio "$@"; }   # like run.command
function radio-episodes { _radio radio.import_words --auto; _radio radio.episodes "$@"; }
function radio-import   { _radio radio.import_words "$@"; }
function radio-reset    { _radio radio.reset "$@"; }
EOF
source ~/.zshrc
```

They run inside the project folder, so pass full paths for files (e.g. `radio-import
~/Downloads/word-statuses.csv`).

## Layout

```
radio/    the code (run with `uv run -m radio`)
data/     your personal files; gitignored
```

| File in `data/` | What it is |
|---|---|
| `word-statuses.csv` | KimchiReader word-status export (`word,status`; 1 = learning, 2 = known, 3 = ignored). Read only. |
| `progress.json` | What the radio has played and when (created automatically). |
| `csv_backups/` | The last 10 versions of `word-statuses.csv`, kept by the import script. |
| `audio_cache/` | Generated audio clips (~22 MB per hour of listening), deleted after 2 days unused. |

## Importing a new export

Exports are picked up automatically at launch. To import while the radio runs, or to check first:

```bash
uv run -m radio.import_words              # newest ~/Downloads/word-statuses*.csv
uv run -m radio.import_words --dry-run    # show what would change
uv run -m radio.import_words some.csv     # a specific file
```

## Episodes for your phone

Render the radio as mp3 episodes (same segments, same gaps) into a folder that syncs to your
phone (Syncthing, Google Drive, Dropbox, ...), then play them in any music or podcast app.
Double-click `make-episodes.command` (macOS) and enter how many episodes you want, or from a
terminal:

```bash
uv run -m radio.episodes              # one episode of EPISODE_MINUTES (default 60)
uv run -m radio.episodes -n 3         # three episodes, back to back
uv run -m radio.episodes -m 30        # 30-minute episodes
```

An hour of audio takes about 4 minutes to generate and is about 22 MB. An episode always
finishes the block it is in, so it can run a few minutes over its target length.

Words count as heard at the moment they play in the episode, assuming you listen to the
episodes in order starting now; an episode that is stopped halfway doesn't count at all. The
newest `EPISODES_KEEP` episodes are kept; older ones are deleted (and the sync app removes
them from the phone). It is safe to run while the live radio is playing.

## How words are scheduled

Every play counts as an exposure; no input from you is needed. A word comes back after
10 min, 1 hour, 1 day, 2 days, 4 days, and then weekly for as long as it stays in "learning".
Mark it known in KimchiReader to retire it. Words you knew before and moved back to learning
start at the 1-day gap. Each block keeps 2 slots for words not heard yet, so new words keep
flowing in even when many reviews are due.

## Starting over

```bash
uv run -m radio.reset          # forget the listening history and replay schedule (asks first)
uv run -m radio.reset --all    # also delete the audio cache and generated episodes
```

What comes from your KimchiReader exports is kept: the word list, which words you have ever had
as known, and when words first showed up. A backup of `progress.json` is made first. Stop the
radio and episode generation before resetting.

## Settings (`.env`, all optional)

| Setting | Default | Meaning |
|---|---|---|
| `PLAYBACK_VOLUME` | `0.5` | 0.0 – 1.0 |
| `VOICE_RATE` | `+0%` | Speed of the Korean sentences, e.g. `-40%` |
| `CLAUDE_MODEL` | `haiku` | `sonnet` gives more natural Korean but uses more of your plan |
| `GAP_AFTER_SENTENCE` | `5` | Seconds between a Korean sentence and its translation |
| `GAP_BETWEEN_ITEMS` | `10` | Seconds after each translation, to let the pair sink in before the next sentence |
| `GAP_BETWEEN_SEGMENTS` | `30-90` | Quiet break after each block (a range picks a random value) |
| `WORDS_PER_BLOCK` | `5-7` | Words per segment |
| `RECALL_SENTENCES` | `2-3` | Sentences from the block replayed English-first at its end, to say in Korean yourself (`0` = off) |
| `GAP_RECALL_THINK` | `20` | Seconds to say a recall sentence in your head before the Korean answer |
| `NEW_WORDS_MIN_PER_BLOCK` | `2` | Slots per block reserved for words not heard yet |
| `SRS_INTERVALS` | `10m,1h,1d,2d,4d,7d` | Gaps between plays; the last one repeats |
| `RETURNING_START` | `1d` | Where previously known words start on that ladder |
| `EPISODES_DIR` | `~/Sync/Korean_Radio` | Where episodes are saved: a folder that syncs to your phone |
| `EPISODE_MINUTES` | `60` | Default episode length |
| `EPISODES_KEEP` | `10` | How many episodes to keep |
| `AUDIO_CACHE_DAYS` | `2` | How long unused audio clips are kept |
| `HOST_VOICE`, `ENGLISH_VOICE` | edge-tts voices | Any `edge-tts --list-voices` name |

## Code (`radio/`)

`__main__.py` (prepares the next segment while the current one plays) · `segments.py` (what each
segment contains) · `scheduler.py` (word picking and progress) · `llm.py` (Claude) ·
`audio.py` (speech, cache and playback) · `mp3.py` (joins clips into episodes) · `episodes.py`
(episode rendering) · `config.py` (settings) · `import_words.py` (CSV import) · `reset.py` (start over).
