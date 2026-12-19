# claude-sessions

Keeps long-running Claude Code sessions going on a Linux machine: starts them after a boot, starts them again if
they are gone, and has a maintenance mode that asks them to pause, for example before a restart. It works with any
project. Please read the [limitations](#limitations) first.

| File | What it does |
|---|---|
| `bin/claude-maintenance` | Maintenance mode on/off, and the hook that tells running sessions |
| `bin/claude-autostart` | Adds, changes and removes sessions, and switches their automatic start on and off |
| `bin/claude-session-absent` | Run by the services before a start: no second session, none during maintenance |
| `bin/claude-start-session` | Starts a background session in a folder once the network is up, unless one is there |
| `examples/` | The service and timer that `claude-autostart add` starts from |
| `systemd/` | The service that starts missing sessions at the end of maintenance |
| `install.sh` | Links the commands into `~/.local/bin` and that service into `~/.config/systemd/user` |

## Requirements

Linux with systemd user services, bash, GNU coreutils, `curl`, `jq`, and a signed-in Claude Code (`claude` in
`~/.local/bin`) with background sessions (`claude --bg`) and `claude agents --json`. The tests need `uv`.

## Setup

    ./install.sh
    claude-autostart add mybot ~/workspace/mybot "Read TASKS.md and follow it."

That starts the session `mybot` now and whenever it's gone, and lets the sessions of that project pause for
maintenance. For sessions to start at boot, before you sign in, run `loginctl enable-linger` once.

## Sessions

    claude-autostart add NAME FOLDER PROMPT     # set up a new session and start it
    claude-autostart update NAME FOLDER PROMPT  # another folder or prompt, from its next start on
    claude-autostart update NAME                # change anything else, in an editor
    claude-autostart remove NAME                # no automatic start any more; a running session keeps running

Each session is a `claude-NAME.service` and a `claude-NAME.timer` in `~/.config/systemd/user`, outside this repo, so
updating the repo doesn't touch them. Keep a backup. In the editor you can add conditions, for example to start
only if a file exists, and folders to its `PATH`.

### Automatic start on and off

    claude-autostart                # status: which sessions start by themselves, and the next look
    claude-autostart on [NAME...]   # set up; also starts a missing session right away
    claude-autostart off [NAME...]  # stop until switched on again; running sessions keep running

For a break that ends by itself, use maintenance mode.

### When a session doesn't start

`journalctl --user -u claude-NAME.service` says why. The usual reasons: one is already running, maintenance is on,
there is no network, or a condition in its service file isn't met.

## Maintenance mode

    claude-maintenance on [HOURS]   # 4 by default; ends by itself, also across reboots
    claude-maintenance off
    claude-maintenance status       # also shows the running sessions
    claude-maintenance wait         # the same, live, until all have paused; after 'off' until all know

    $ claude-maintenance status
    maintenance off
      🟢 mybot     working
      💤 reviewer  idle

    $ claude-maintenance status
    maintenance on until Sat 2026-12-19 10:35
      💤 mybot     paused
      🟡 reviewer  wrapping up
      🔴 research  not told yet
      💤 scratch   idle, not part of it

🟢 works as usual, 🟡 is in between, 🔴 hasn't been told yet, 💤 does nothing (idle or paused).
In `wait`, in a terminal, the yellow dot of a session that is still busy blinks. `wait` fails if maintenance is switched
on or off meanwhile.

A session that left a command running in the background hasn't paused, even if it says so. One with a schedule still
wakes up for it while paused; it goes on pausing.

While it's on, no session is started. When it ends, by `off` or by time, the missing sessions are started if
their automatic start is on; for the end by time, `on` writes `claude-maintenance-end.timer`.

### Telling running sessions

A project whose sessions should pause has a hook. `claude-autostart add` puts it into the project's
`.claude/settings.local.json`, as `UserPromptSubmit` and `SessionStart`; `remove` leaves it there. By hand, also for
a project without an automatic start:

    "UserPromptSubmit": [{"hooks": [{"type": "command", "timeout": 10,
      "command": "[ ! -x ~/.local/bin/claude-maintenance ] || ~/.local/bin/claude-maintenance hook"}]}]

It tells Claude once that maintenance is on (at the session's next prompt: a message, a scheduled check, a finished
background task) and once that it's over, outside the chat; with any other prompt it prints nothing. Once Claude has
paused, it runs `claude-maintenance paused`; that is all it has to do. That it was told is noted by the hook.

What each session knows is in `~/.local/state/claude-maintenance/sessions/`, with the id of the maintenance window: if one
window ended and another began since the last prompt, the new one is told. A new session, also after `/clear`, is told. The
same command as a `SessionStart` hook tells a session again after it was resumed or compacted.
Sessions of other projects hear nothing.

A project can add its own steps in `.claude/maintenance.md` (optional); they come with the first message.

**On doesn't mean safe to restart:** wrapping up can take a while, half an hour with many agents, and a session is
only told with its next prompt. So: `claude-maintenance on && claude-maintenance wait && sudo reboot`.

## Changing something

**The links are live:** saving a file here changes the running setup. Work in a git worktree, and merge into
`main` once the checks pass:

    uv run pytest && uv run ruff check && uv run ruff format --check && uv run mypy

Run `./install.sh` after adding a file. The tests use a throwaway home folder and never touch the real
maintenance state.

## Limitations

Known, and not being worked on at the moment.

**Platform**
- Linux with systemd only. No macOS (no systemd, other versions of `stat`, `date` and `touch`); Windows only
  inside WSL.
- The network check asks `api.anthropic.com` directly, so a setup that reaches Claude another way never starts.

**Starting sessions**
- One session per project folder: any live session in it, also one started by hand, blocks the automatic start.
- Made for sessions with a scheduled task. Claude Code stops an idle background session after about an hour, so
  one without a schedule is started again and again, each time with its start prompt.

**Maintenance mode**
- It asks, it doesn't force: a session keeps running, and Claude decides how to wrap up.
- A session hears of a change only with its next prompt: not during a long turn, nor while it sleeps or waits for a
  command. One that gets no prompts is never told.
- "Told" means that the hook printed the message, "paused" that Claude said so. Neither is checked.
- Only projects with the hook take part. Other sessions are listed, but `wait` ignores them.
- `claude-maintenance paused` has to be allowed in the project, or the session may wait for permission.

**Depends on Claude Code's details:** the fields of `claude agents --json`, the hook input and
`CLAUDE_CODE_SESSION_ID`. An update can change them, and the tests wouldn't notice: they use a stand-in for
`claude`.

## License

MIT, see [LICENSE](LICENSE).
