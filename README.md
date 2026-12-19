# claude-sessions

Starts the long-running Claude sessions on this machine (homemng, nappy-orchestrator) and gives them a
maintenance mode.

| File | What it does |
|---|---|
| `bin/claude-maintenance` | Maintenance mode on/off, and the hook that tells running sessions |
| `bin/claude-autostart` | Sets up or stops the automatic start, for all sessions or one |
| `bin/claude-session-absent` | Run by the services before a start: no second session, none during maintenance |
| `bin/claude-start-session` | Starts a background session in a folder once the network is up, unless one is there |
| `systemd/` | One service and timer per session: shortly after a boot, then hourly |
| `install.sh` | Links all of this into `~/.local/bin` and `~/.config/systemd/user` |

What a session is told at its start is in its service file. To add a session, copy a service and a timer,
change name, folder and prompt, then run `./install.sh` and `claude-autostart on NAME`.

## Automatic start

    claude-autostart                # status: which sessions start by themselves, and the next look
    claude-autostart on [NAME...]   # set up; also starts a missing session right away
    claude-autostart off [NAME...]  # stop until switched on again; running sessions keep running

On a new machine: `./install.sh && claude-autostart on`. For a break that ends by itself, use maintenance mode.

## Changing something

**The links are live:** saving a file here changes the running setup. Work in a git worktree, and merge into
`main` once the checks pass:

    uv run pytest && uv run ruff check && uv run ruff format --check && uv run mypy

Run `./install.sh` after adding a file or changing a unit. The tests use a throwaway home folder and never
touch the real maintenance state.

Commit every change once it's done. The repo is local, without a remote.

## Maintenance mode

    claude-maintenance on [HOURS]   # 4 by default; ends by itself, also across reboots
    claude-maintenance off
    claude-maintenance status       # also: which running sessions have been told, and who is still busy

While it's on, no session is started. When it ends, by `off` or by time, the missing sessions are started if
their automatic start is on; for the end by time, `on` writes `claude-maintenance-end.timer`.

### Telling running sessions

A project whose sessions should pause has this in its `.claude/settings.json`, for both events:

    "SessionStart": [{"hooks": [{"type": "command", "asyncRewake": true, "timeout": 86400,
      "command": "[ ! -x ~/.local/bin/claude-maintenance ] || exec ~/.local/bin/claude-maintenance hook"}]}],
    "Stop": [ the same ]

Claude does nothing for it. The hook waits in the background of the session, looking at the flag file every 5
seconds, and ends with the session. When maintenance starts or ends, it exits with code 2, and Claude Code passes
its message to Claude, waking an idle session. Each change is told once per session; one that came while
the session was stopped is told when it resumes. A session that starts, resumes or is compacted while maintenance is
on is told (again), also after `/clear`. Sessions of other projects hear nothing.
