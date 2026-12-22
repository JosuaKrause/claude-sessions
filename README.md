# claude-sessions

Keeps long-running Claude Code sessions going on a Linux machine: starts them after a boot, starts them again if
they are gone, and has a maintenance mode that asks them to pause, for example before a restart. It works with any
project. Please read the [limitations](#limitations) first.

| File | What it does |
|---|---|
| `bin/claude-maintenance` | Maintenance mode on/off, and the hook that tells running sessions |
| `bin/claude-autostart` | Adds, changes and removes sessions, and switches their automatic start on and off |
| `bin/claude-session-absent` | Run by the services before a start: no second session, none during maintenance |
| `bin/claude-session-current` | Which sessions count: those the start script started since the last boot |
| `bin/claude-session-attach` | Opens the current session in the terminal, also for a shortcut on another computer |
| `bin/claude-start-session` | Starts a background session in a folder once the network is up |
| `examples/` | The service and timer that `claude-autostart add` starts from |
| `systemd/` | The service that starts missing sessions at the end of maintenance |
| `windows/` | For WSL: starts the Linux side when Windows boots |
| `install.sh` | Links the commands into `~/.local/bin` and that service into `~/.config/systemd/user` |

## Requirements

Linux with systemd user services, bash, GNU coreutils, `curl`, `jq`, and a signed-in Claude Code (`claude` in
`~/.local/bin`) with background sessions (`claude --bg`) and `claude agents --json`. The tests need `uv`.

## Setup

    ./install.sh
    claude-autostart add mybot ~/workspace/mybot "Read TASKS.md and follow it."

That starts the session `mybot` now and whenever it's gone, and lets the sessions of that project pause for
maintenance. For sessions to start at boot, before you sign in, run `loginctl enable-linger` once. On Windows, see also [WSL](#windows-wsl).

Nobody is there to answer questions when a session starts, so before `add`:

- **Trust the folder:** run `claude` in it once and accept the question. Otherwise the start fails with `Workspace not
  trusted`.
- **Permissions:** a session waits for an answer at every permission prompt. Allow what it needs in the project's settings,
  or set `permissions.defaultMode` in `~/.claude/settings.json`; `auto` only works there, not in a project's settings.
- **Optional:** set up a way to [reach the sessions from elsewhere](#reaching-the-sessions-from-elsewhere), such as your
  phone, before the first start.

## Sessions

    claude-autostart add NAME FOLDER PROMPT     # set up a new session and start it
    claude-autostart update NAME FOLDER PROMPT  # another folder or prompt, from its next start on
    claude-autostart update NAME                # change anything else, in an editor
    claude-autostart remove NAME                # no automatic start any more; a running session keeps running

Each session is a `claude-NAME.service` and a `claude-NAME.timer` in `~/.config/systemd/user`, outside this repo, so
updating the repo doesn't touch them. Keep a backup. In the editor you can add conditions, for example to start
only if a file exists, and folders to its `PATH`.

### Which session counts

Only the **current** one: the session that the start script started last for a name, since the last boot. After
`/clear` it's still the same one.

Each session is named after its NAME and its start, such as `mybot 2026-12-19 09:36`, so you can tell it from the
older ones in `claude agents`, `/resume` and on your phone. The commands here take only `mybot`.

- After a restart, every session starts fresh, with its start prompt, and not with a long old conversation that is no
  longer cached. What it has to know, it must find in files. Claude Code stops all sessions at a shutdown
  and continues an old one only when you open it or reply to it.
- Old sessions that you open again, and those you start by hand, don't count: they don't keep a new one from being
  started, and they hear nothing of maintenance. To start a missing session right away: `claude-autostart start`.
- If the current session is gone, a new one is started within the hour. Claude Code stops one that has been idle for
  about an hour, unless it has a scheduled task.

A project can ask with `claude-session-current` (exit 0 if so), for example so that an old session leaves its
scheduled work to the new one.

### Reaching the sessions from elsewhere

The sessions run in the background and need none of this. But it lets you see what they do, answer a question or give
them something new while you're away from the machine.

**On the machine itself:** `claude-session-attach mybot` opens the current session `mybot`. `claude agents` lists all, and
Enter opens one. Leave with Ctrl+Z, or with ← on an empty prompt for the list; either way the session keeps running.

**From your phone or a browser: Remote Control.** It needs no network setup, only a claude.ai subscription, not an API key.
In `~/.claude/settings.json` (a project's settings can't switch it on):

    "remoteControlAtStartup": true

Sessions started from then on show up in the Claude app under **Code** and on [claude.ai/code](https://claude.ai/code), with
their names, under your account only. For one that already runs, type `/remote-control` in it. For a push message when a
session needs you, allow notifications in the app, and switch on the two **Push when** options in `/config` here.

**From another computer: SSH.** It shows the session as if you sat at the machine. It works in the same network, or from
anywhere with a VPN; don't open the port to the internet.

#### SSH: on this machine

Install an SSH server (on Ubuntu `sudo apt install openssh-server`). In WSL, also do this, or other devices don't get
through to it:

1. In `%UserProfile%\.wslconfig`, give WSL the network addresses of Windows (Windows 11 22H2 or later), then run
   `wsl --shutdown` once:

       [wsl2]
       networkingMode=mirrored

2. Let SSH through the firewall, in PowerShell as administrator (the id stands for WSL, the same on every PC):

       New-NetFirewallHyperVRule -Name SSH-WSL -DisplayName 'SSH to WSL' -Direction Inbound -Action Allow `
         -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol TCP -LocalPorts 22

The address is then that of the Windows PC (`ipconfig`). Have your router always give it the same one.

If the SSH server doesn't start because `Address already in use`, Windows has port 22: its own SSH server, or a forwarding
rule from before the mirrored network. `netsh interface portproxy show all` lists those, and as administrator
`netsh interface portproxy delete v4tov4 listenport=22 listenaddress=0.0.0.0` removes one.

#### SSH: on the Mac, or another computer

Claude Code isn't needed there. In its terminal:

1. Create a key, if `~/.ssh/id_ed25519.pub` doesn't exist: `ssh-keygen -t ed25519`.
2. Name the machine in `~/.ssh/config`, with your user name on it (in WSL, the one in Linux):

       Host claudebox
         HostName 192.168.1.20
         User me
         ConnectTimeout 8
         ServerAliveInterval 15
         ServerAliveCountMax 3

   So it says within seconds if the machine is off, an idle connection isn't dropped, and one that died, for example
   while the laptop slept, ends after about 45 seconds instead of hanging.
3. Let the key in: `ssh-copy-id claudebox`. If the server takes no passwords, that fails; then add the line in
   `id_ed25519.pub` to `~/.ssh/authorized_keys` on the machine yourself. Once the key works, switch passwords off there:
   `PasswordAuthentication no` in `/etc/ssh/sshd_config`.
4. A shortcut for each session, and one for a plain shell, in `~/.zshrc` (`~/.bashrc` on Linux):

       _claudebox() {
         ssh -t claudebox "$@"
         local code=$?
         if [ $code -eq 255 ]; then  # no connection, or lost: leave the full-screen view
           printf '\033[?1049l'
           echo "The connection to claudebox failed or was lost." >&2
         fi
         # switch off the reports of mouse, focus, paste and theme, and the key modes; cursor on, normal colors
         printf '\033[?1000l\033[?1002l\033[?1003l\033[?1006l\033[?1004l\033[?2004l\033[?2031l\033[<u\033[>4m\033[?25h\033[0m'
         return $code
       }
       alias mybot="_claudebox '~/.local/bin/claude-session-attach mybot'"
       alias claudebox="_claudebox"

   The function cleans up the terminal: when a connection is lost, Claude Code can't switch off what it switched on there,
   and every mouse movement then types junk such as `35;80;24M`. `stty sane` doesn't help against that.

Then `mybot` opens the session, and Ctrl+Z brings you back, also from the list of sessions (←). The `-t` gives it a
terminal, and the full path is needed because a command given to `ssh` doesn't find `~/.local/bin`. Go by the plain name,
as here, and not by the one in `claude agents --json`: that one has the start time in it and changes with every start. The
shortcut only opens a session that runs, it never starts one; to do that, run `claude-autostart start` on the machine.

A lost connection doesn't block the session: just open it again. The old view may stay on the machine for a while (up to
about two hours), which does no harm.

### Be ready for a sudden restart

Maintenance mode only helps with planned restarts. A power cut, a crash or an overnight update ends a session in the middle
of its work, without a warning, and the new one knows only its start prompt and what is in files. So set up the project
(its `CLAUDE.md` and the start prompt) so that a session can be cut off at any time:

- **Save as it goes**, not at the end: what it's doing, what is done and what comes next, in a file. Commit often.
- **Start by looking:** the start prompt names that file, and has the session check for half-finished work, such as
  uncommitted changes, before it begins something new.
- **Check before repeating** anything that others see or that can't be undone, such as a message, a payment or a merge: it
  may have gone through just before the restart. Note it before and after.
- **Set up schedules again:** a session's scheduled tasks end with it, so the new one has to create them.

To try it, stop a session while it works (`claude stop ID`), run `claude-autostart start`, and see if the new one carries on.

### Automatic start on and off

    claude-autostart                # status: which sessions start by themselves, and the next look
    claude-autostart on [NAME...]   # set up; also starts a missing session right away
    claude-autostart off [NAME...]  # stop until switched on again; running sessions keep running

For a break that ends by itself, use maintenance mode.

### When a session doesn't start

`journalctl --user -u claude-NAME.service` says why. The usual reasons: the current one is running, maintenance is on,
there is no network, the folder isn't trusted, or a condition in its service file isn't met.

## Maintenance mode

    claude-maintenance on [HOURS]   # 4 by default; ends by itself, also across reboots
    claude-maintenance off
    claude-maintenance status       # also shows the running sessions
    claude-maintenance wait         # the same, live, until all have paused; after 'off' until all know
    claude-maintenance log          # when it was switched on and off

    $ claude-maintenance status
    maintenance off
      🟢 mybot 2026-12-19 06:04     working
      💤 reviewer 2026-12-19 06:04  idle

    $ claude-maintenance status
    maintenance on until Sat 2026-12-19 10:35
      💤 mybot 2026-12-19 06:04     paused
      🟡 reviewer 2026-12-19 06:04  wrapping up
      🔴 research 2026-12-18 22:00  not told yet
      🟢 scratch                    working, not part of it

🟢 works as usual, 🟡 is in between, 🔴 hasn't been told yet, 💤 does nothing (idle or paused). Sessions that
don't take part are only listed while they work, because a restart would end that.
In `wait`, in a terminal, the yellow dot of a session that is still busy blinks. `wait` fails if maintenance is switched
on or off meanwhile.

A session that left a command running in the background hasn't paused, even if it says so. One with a schedule still
wakes up for it while paused; it goes on pausing.

While it's on, no session is started. When it ends, by `off` or by time, the missing sessions are started if
their automatic start is on; for the end by time, `on` writes `claude-maintenance-end.timer`.

### Telling running sessions

A project whose sessions should pause has a hook. `claude-autostart add` puts it into the project's
`.claude/settings.local.json`, as `UserPromptSubmit` and `SessionStart`; `remove` leaves it there. By hand:

    "UserPromptSubmit": [{"hooks": [{"type": "command", "timeout": 10,
      "command": "[ ! -x ~/.local/bin/claude-maintenance ] || ~/.local/bin/claude-maintenance hook"}]}]

It tells Claude once that maintenance is on (at the session's next prompt: a message, a scheduled check, a finished
background task) and once that it's over, outside the chat; with any other prompt it prints nothing. Once Claude has
paused, it runs `claude-maintenance paused`; that is all it has to do. That it was told is noted by the hook.

What each session knows is in `~/.local/state/claude-maintenance/sessions/`, with the id of the maintenance window: if one
window ended and another began since the last prompt, the new one is told. A new session, also after `/clear`, is told. The
same command as a `SessionStart` hook tells a session again after it was resumed or compacted.
Only [current sessions](#which-session-counts) are told, so a project's old sessions hear nothing.

A project can add its own steps in `.claude/maintenance.md` (optional); they come with the first message.

So that an idle session doesn't hear of it only at its next prompt, `on` also sends each session that takes part a message,
which is a prompt too. At the end, by `off` or by time, those that were told get another one and resume right away.
Claude Code has no command for that, only a tool for Claude, so each time it takes a small Haiku call (about $0.001). It
can't hold up or break the switch: if it fails, `claude-maintenance log` says so, and the sessions hear of it at their next prompt.

**On doesn't mean safe to restart:** wrapping up can take a while, half an hour with many agents. So: `claude-maintenance on && claude-maintenance wait && sudo reboot`.

## Windows (WSL)

Windows doesn't start WSL by itself, and WSL stops when nothing uses it. Systemd services and background sessions don't
count as use, only programs started from Windows do, such as an open terminal. To have it run from boot on:

1. In `/etc/wsl.conf` (in WSL), switch on systemd:

       [boot]
       systemd=true

2. In `%UserProfile%\.wslconfig` (in Windows; `/mnt/c/Users/NAME/.wslconfig` from WSL), switch off both idle timers:

       [general]
       instanceIdleTimeout=-1

       [wsl2]
       vmIdleTimeout=-1

   The first stops the distribution after 15 idle seconds, the second the virtual machine 60 seconds after the last
   distribution; `vmIdleTimeout` alone isn't enough. Use `-1`, not a huge number: the values are 32-bit, so at most about
   25 days. `instanceIdleTimeout` needs WSL 2.5.4 (`wsl --version`, `wsl --update`).
3. Run `wsl --shutdown` in Windows once. Both files are only read when WSL starts. It ends everything that runs in WSL.
4. In WSL: `loginctl enable-linger`, so the services run without a sign-in.
5. In PowerShell as administrator, run `windows/start-wsl-at-boot.ps1` (`-Distro NAME` if it isn't `Ubuntu`). It
   registers a scheduled task that starts WSL at boot, before sign-in, holds it open with a `sleep`, and looks again
   every 30 minutes. The holding also works without step 2, but then WSL stops whenever the task does.
6. Keep Windows itself awake, in the same PowerShell:

       powercfg /change standby-timeout-ac 0
       powercfg /hibernate off

   The second also switches off Fast Startup. On a laptop, see to the lid and the battery too.

To use the sessions from your phone or another computer, see
[Reaching the sessions from elsewhere](#reaching-the-sessions-from-elsewhere).

The sessions then start about a minute after Windows. To test it, restart without signing in, and look from another
device, or sign in later and compare `uptime -s` with the time of your sign-in.

### What still stops it

- **Signing out of Windows** ends the WSL that was started from that sign-in, with all sessions. Lock the screen instead
  (`Windows + L`). The task starts WSL again within 30 minutes.
- **Windows Update** restarts the PC, mostly at night, without maintenance mode, so the sessions
  have to [be ready for it](#be-ready-for-a-sudden-restart).
  Active hours (Settings > Windows Update > Advanced options) only move the time.
- **`wsl --shutdown`** ends it too, and the task starts it again within 30 minutes. To keep it off, for example for
  `wsl --export`, disable the task first: `Disable-ScheduledTask -TaskName 'Start WSL at boot (Ubuntu)'`, later
  `Enable-ScheduledTask`.

Use maintenance mode before a restart of Windows or a `wsl --shutdown`, as before a `reboot`.

The task's last result is often `0x800710E0`: it was still running, so it wasn't started again. That's how it should be.

### What is different in a session started at boot

- **No Windows folders in `PATH`:** `powershell.exe` isn't found, `/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe`
  works. Or add the folders to `PATH` in the service file, also `/usr/lib/wsl/lib` for `nvidia-smi`.
- **No screen**, which only matters if a session opens Linux windows: they (WSLg) don't work if WSL started before the
  sign-in. For screenshots and the like, run `Xvfb` as a user service and set `DISPLAY` to it.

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
- A session started by hand in the same folder isn't noticed: the automatic one runs beside it.
- Made for sessions with a scheduled task. Claude Code stops an idle background session after about an hour, so
  one without a schedule is started again and again, each time with its start prompt.

**Maintenance mode**
- It asks, it doesn't force: a session keeps running, and Claude decides how to wrap up.
- A session hears of a change only with its next prompt: not during a long turn, nor while it sleeps or waits for a
  command. One that gets no prompts is never told.
- "Told" means that the hook printed the message, "paused" that Claude said so. Neither is checked.
- Only current sessions of projects with the hook take part. `wait` ignores all others, and a restart ends them too.
- `claude-maintenance paused` has to be allowed in the project, or the session may wait for permission.

**Depends on Claude Code's details:** the fields of `claude agents --json`, the hook input and
`CLAUDE_CODE_SESSION_ID`, `CLAUDE_JOB_DIR` and what `claude --bg` prints. An update can change them, and the tests wouldn't notice: they use a stand-in for
`claude`.

## License

MIT, see [LICENSE](LICENSE).
