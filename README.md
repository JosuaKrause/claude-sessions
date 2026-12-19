# claude-sessions

Starts the long-running Claude sessions on this machine (homemng, nappy-orchestrator) and gives them a
maintenance mode.

| File | What it does |
|---|---|
| `bin/claude-maintenance` | Maintenance mode on/off; registered sessions are told when it changes |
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
    claude-maintenance status       # also: which sessions are registered, and who has confirmed

While it's on, no session is started. Running sessions keep running; registered ones are told to pause.

### Registering a session

A session runs this as a background command (Claude Code's `run_in_background`):

    claude-maintenance listen NAME

It waits until maintenance starts or ends, prints what happened and the next command, and exits, which wakes
the session. Once the session has wrapped up (or resumed), it runs that command, `claude-maintenance listen NAME
CHANGE`: this confirms the change and waits for the next one.

- Each maintenance window has an id, and the last confirmed change of each session is kept in
  `~/.local/state/claude-maintenance/listeners/`. So a change during a restart is told when the session registers
  again; an unconfirmed one is told again, and a confirmed end isn't.
- A session that registers without a CHANGE is always told when maintenance is on.
- A window that started and ended while nobody listened is skipped.
- `claude-maintenance forget NAME` removes a session.

A new session has to register again. homemng has a prompt hook for that (`tools/maintenance_hook.sh` there),
silent unless maintenance is on or the session isn't registered.
