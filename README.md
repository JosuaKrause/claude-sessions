# claude-sessions

Starts the long-running Claude sessions on this machine (homemng, nappy-orchestrator) and gives them a
maintenance mode.

This is one person's setup for one machine, published as it is. Read the [limitations](#limitations) before
using it elsewhere.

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

## Requirements

Linux with systemd user services, bash, GNU coreutils, `curl`, `jq`, and a signed-in Claude Code (`claude` in
`~/.local/bin`) with background sessions (`claude --bg`) and `claude agents --json`. The tests need `uv`.

## Automatic start

    claude-autostart                # status: which sessions start by themselves, and the next look
    claude-autostart on [NAME...]   # set up; also starts a missing session right away
    claude-autostart off [NAME...]  # stop until switched on again; running sessions keep running

On a new machine: `./install.sh && claude-autostart on`. For a break that ends by itself, use maintenance mode.

### When a session doesn't start

`journalctl --user -u claude-NAME.service` says why. The usual reasons: one is already running, maintenance is on,
there is no network, or a condition in its service file isn't met:

- homemng doesn't start while `state/STANDBY` exists in its folder.
- nappy starts only if `~/.config/nappy/orchestrator-here` and its start prompt,
  `.claude/briefs/autostart-prompt.md` in its folder, exist.

## Changing something

**The links are live:** saving a file here changes the running setup. Work in a git worktree, and merge into
`main` once the checks pass:

    uv run pytest && uv run ruff check && uv run ruff format --check && uv run mypy

Run `./install.sh` after adding a file or changing a unit. The tests use a throwaway home folder and never
touch the real maintenance state.

Commit every change once it's done.

## Maintenance mode

    claude-maintenance on [HOURS]   # 4 by default; ends by itself, also across reboots
    claude-maintenance off
    claude-maintenance status       # also: who was told, who has paused, and whether all have

While it's on, no session is started. When it ends, by `off` or by time, the missing sessions are started if
their automatic start is on; for the end by time, `on` writes `claude-maintenance-end.timer`.

### Telling running sessions

A project whose sessions should pause has this hook in its `.claude/settings.json` (or `settings.local.json`):

    "UserPromptSubmit": [{"hooks": [{"type": "command", "timeout": 10,
      "command": "[ ! -x ~/.local/bin/claude-maintenance ] || ~/.local/bin/claude-maintenance hook"}]}]

It tells Claude once that maintenance is on (at the session's next prompt: a message, a scheduled check, a finished
background task) and once that it's over, outside the chat; with any other prompt it prints nothing. Once Claude has
paused, it runs `claude-maintenance paused`; that is all it has to do. That it was told is noted by the hook.

What each session knows is in `~/.local/state/claude-maintenance/sessions/`, with the id of the maintenance window: if one
window ended and another began since the last prompt, the new one is told. A new session, also after `/clear`, is told. The
same command as a `SessionStart` hook tells a session again after it was resumed or compacted.
Sessions of other projects hear nothing; `status` lists them as not part of maintenance.

A project can add its own steps in `.claude/maintenance.md` (optional); they come with the first message.

**On doesn't mean safe to restart:** wrapping up can take a while, half an hour with many agents. Wait until
`claude-maintenance status` says that all have paused.

## Limitations

Known, and not being worked on at the moment.

**Tied to this machine**
- The service files are for two particular projects, with their folders, conditions and start prompts. For
  another machine, replace them.
- They also set this machine's `PATH` (with CUDA and WSL folders).
- Sessions are looked for at startup and every hour; that is fixed in the timers.
- No macOS (no systemd, other versions of `stat`, `date` and `touch`). Windows only inside WSL.
- The network check asks `api.anthropic.com` directly, so a setup that reaches Claude another way never starts.

**Starting sessions**
- One session per project folder: any live session in it, also one started by hand, blocks the automatic start.
- Made for sessions with a scheduled task. Claude Code stops an idle background session after about an hour, so
  one without a schedule is started again and again, each time with its start prompt.

**Maintenance mode**
- It asks, it doesn't force: a session keeps running, and Claude decides how to wrap up.
- A session hears of a change only with its next prompt. One that gets no prompts is never told.
- "Told" means that the hook printed the message, "paused" that Claude said so. Neither is checked.
- Only projects with the hook take part. Other sessions are listed, but "all have paused" ignores them.
- `claude-maintenance paused` has to be allowed in the project, or the session may wait for permission.

**Depends on Claude Code's details:** the fields of `claude agents --json`, the hook input and
`CLAUDE_CODE_SESSION_ID`. An update can change them, and the tests wouldn't notice: they use a stand-in for
`claude`.

## License

MIT, see [LICENSE](LICENSE).
