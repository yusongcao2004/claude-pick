# claude-pick

English · [简体中文](README.zh-CN.md) · [Deutsch](README.de.md)

I use this terminal picker to find a local Claude Code session by its title, working directory or session ID. It shows the most recently modified session first, with the project folder, file size and modification time beside each title.

## Run from a clone

I tested these commands from the repository directory on macOS with Python 3.9.6 and 3.14.6. The picker uses Python's `curses` module. I can print the list without signing in or opening a session.

```sh
./claude-pick --list
```

Each row shows the first eight characters of the session ID and up to 60 characters of the title. The last line gives the session count.

To choose a session, I open the picker in a terminal.

```sh
./claude-pick
```

I type to filter the list, use the arrow keys to select a row, press Enter to resume or Esc to quit. To resume, I need a working Claude Code installation on my `PATH`. The picker passes `--resume` and the full session ID to `claude`. It uses the recorded working directory when that directory is absolute and accessible. Otherwise it keeps the directory where I started the picker.

The picker only requests Remote Control when I start it with this flag. My Claude Code installation must support `--remote-control` for this option.

```sh
./claude-pick --remote-control
```

## Install a copy

To keep a copy in my local bin directory, I run these commands from the clone.

```sh
mkdir -p "$HOME/.local/bin"
install -m 755 ./claude-pick "$HOME/.local/bin/claude-pick"
"$HOME/.local/bin/claude-pick" --list
```

## What the picker reads

I keep my session logs under `~/.claude/projects`. The picker reads nonempty `.jsonl` files directly inside each visible project directory. It uses the last nonblank custom title, then the last nonblank summary, then the first nonblank user message text. If all three are missing, it shows `(untitled)`.

The first scan reads each log. Later scans reuse titles and working directories from `~/.cache/claude-pick-v3.json` for files whose metadata still matches. This cache can contain text from the first user message.

## Offline test

I run the test suite from the clone.

```sh
python3 tests/smoke.py
```

It uses synthetic logs, temporary home directories, a simulated terminal and a stand-in for `claude`.
