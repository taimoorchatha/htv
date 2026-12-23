# htv (harnesstv)

[![CI](https://github.com/taimoorchatha/htv/actions/workflows/ci.yml/badge.svg)](https://github.com/taimoorchatha/htv/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> **htop for your AI coding sessions.** One terminal dashboard for every Claude Code, pi and Kiro session on your machine.

![htv demo: browsing, searching and grepping made-up sessions](docs/demo.gif)

## Why

If you use AI coding agents across many directories, you've already lost track of your sessions. They're all somewhere, but you don't remember where, and `claude --resume` on one that's *already running* silently forks it.

htv answers "what's running where?" One list, every directory, every harness, live activity, and a guard that refuses to re-resume a session that's already running.

## Install

Python 3.11+ on Linux or macOS. Stdlib only, no runtime dependencies.

```sh
pip install --user git+https://github.com/taimoorchatha/htv
htv doctor   # prints config + what each adapter found, no TUI
htv
```

Or from source:

```sh
git clone https://github.com/taimoorchatha/htv ~/workspace/htv
ln -s ~/workspace/htv/bin/htv ~/bin/htv
```

The first run writes [`config.example.toml`](config.example.toml) to `~/.config/htv/config.toml`.

<details>
<summary><code>htv: command not found</code> after <code>pip install</code>?</summary>

Pip puts the script in your Python user-base `bin/`, which isn't always on `$PATH`. `python3 -m site --user-base` shows where; append `/bin` and add it to your shell rc:

| Environment | Add to `~/.zshrc` / `~/.bashrc` |
|---|---|
| macOS, Python.org installer | `export PATH="$HOME/Library/Python/3.13/bin:$PATH"` |
| macOS, Homebrew Python | `export PATH="$(brew --prefix)/opt/python@3.13/libexec/bin:$PATH"` |
| Linux | `export PATH="$HOME/.local/bin:$PATH"` |

Open a new terminal and run `htv doctor` to confirm.
</details>

## Features

- **Every session in one list.** Sorted by recency, live sessions first, with a tab per harness.
- **Find anything.** `/` filters by name, title and directory as you type. `g` greps the full text of every conversation and shows the matching line. `?` asks Claude in plain English (opt-in, see below).
- **No accidental forks.** A live session shows `●`. `Enter` on it opens a modal with its pid, tty, tmux pane and kitty window instead of starting a second copy.
- **One key to take over.** `Enter` resumes an idle session in this terminal. `t` jumps to the tmux pane or terminal window where it's running, or starts it in a new tmux session.
- **Read without resuming.** `v` opens a live, searchable view of the conversation.
- **Names and tags.** `r` renames, `#` tags, `F` filters by tag. They're stored in a sidecar file next to each session; htv never writes to the harness's own files.

## Keybindings

List view:

| Key | Action |
|---|---|
| `↑` `↓` / `j` `k` | Move |
| `1`-`4` / `Tab` / `Shift-Tab` | Switch tab (All / Kiro / Claude / Pi) |
| `Enter` | Idle: resume here. Live: show what's holding it. |
| `t` | Jump to its tmux pane or window, or start it in a new tmux session |
| `v` | View the conversation |
| `/` | Live search on name, title and directory |
| `g` | Grep every conversation's text |
| `?` | AI search (Anthropic API, asks first) |
| `r` / `#` / `F` | Rename / edit tags / filter by tag |
| `a` | Show or hide live sessions |
| `c` | Show the live config and its file path |
| `K` | Send `SIGTERM` to a live session's process |
| `Esc` | Clear search, then grep, then tag filter |
| `q` | Quit |

Conversation view:

| Key | Action |
|---|---|
| `↑` `↓` / `j` `k` / `PgUp` `PgDn` | Scroll |
| `g` / `G` | Top / bottom |
| `f` | Toggle follow |
| `/`, then `n` / `N` | Find, next / previous match |
| `q` / `Esc` | Back |

## Platform support

- **Linux and macOS.** Live detection reads `/proc` on Linux and `ps` + one batched `lsof` on macOS, on a background thread so the UI never waits.
- **Terminal focus (`t` on a live session outside tmux)** runs the `[focus] command` you configure. kitty targets the exact window and iTerm2 the exact session by tty; Ghostty and Terminal.app only bring the app forward. Recipes, including Linux window managers, are in [`config.example.toml`](config.example.toml).
- Windows isn't supported (no stdlib `curses`).

## Configuration

Everything lives in `~/.config/htv/config.toml`; see [`config.example.toml`](config.example.toml) for every key. The ones worth knowing:

- `[harnesses.<name>] resume_cmd`, templated with `{sid}`, `{cwd}`, `{jsonl}`.
- `resume_via_shell = true` (per harness) if the binary lives behind nvm / asdf / mise / pyenv / rbenv. htv then runs `$SHELL -i -c 'exec ...'` so lazy loaders fire first. Symptom it fixes: `Enter` prints `not found: 'pi'` though `which pi` works.
- `[app] cd_on_resume`: `"session"` (default) resumes in the session's directory, `"launch"` stays where you started htv.
- `[focus] command`, with `{pid}` `{tty}` `{title}` `{comm}` `{win_id}`.
- `[ai] model` and `api_key` for `?`. With no key set, htv uses `ANTHROPIC_API_KEY` or asks for one. The first `?` asks before sending titles, directories and first prompts to Anthropic.

## Adding a harness

Write an adapter in `htv_app/adapters/`: implement `list_sessions(procs) -> [SessionRow]` and `tail_entries(row) -> [(kind, text)]`, call `register()`, and add a `[harnesses.<name>]` block to your config. [`pi.py`](htv_app/adapters/pi.py) is a complete example in about 200 lines.

## Contributing

Issues and PRs are welcome. Run the tests with `python3 -m unittest discover -s tests` (stdlib only), and `bin/install-hooks` for the local review gate. Open work is on the [issue tracker](https://github.com/taimoorchatha/htv/issues).

## License

MIT. See [LICENSE](LICENSE).
