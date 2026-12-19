import json
import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent


class Home:
    """A throwaway home folder with the commands linked into it, as install.sh does."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.bin = path / ".local/bin"
        self.flag = path / ".config/claude-maintenance"
        self.bin.mkdir(parents=True)
        self.flag.parent.mkdir()
        for f in (REPO / "bin").iterdir():
            (self.bin / f.name).symlink_to(f)
        # systemctl: notes every call in `systemctl.log`; a timer is on if enabled/NAME.timer exists
        self.enabled = path / "enabled"
        self.enabled.mkdir()
        self.fake(
            "systemctl",
            f"""shift; echo "$*" >> '{path}/systemctl.log'
for last; do :; done
t='{self.enabled}'/$(basename "$last")
case $1 in
  enable) touch "$t" ;; disable) rm "$t" ;; is-enabled) [ -e "$t" ] ;; show) echo tomorrow ;;
esac""",
        )
        self.env = {
            **os.environ,
            "HOME": str(path),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "CLAUDE_MAINTENANCE_POLL_S": "0.05",
        }
        self.started: list[subprocess.Popen[str]] = []

    def fake(self, name: str, body: str) -> None:
        f = self.bin / name
        f.write_text(f"#!/bin/sh\n{body}\n")
        f.chmod(0o755)

    def calls(self, verb: str) -> list[str]:
        log = self.path / "systemctl.log"
        lines = log.read_text().splitlines() if log.exists() else []
        return [line for line in lines if line.startswith(verb + " ")]

    def run(self, command: str, *args: str) -> subprocess.CompletedProcess[str]:
        cmd = [str(self.bin / command), *args]
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=5)

    def maintenance(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.run("claude-maintenance", *args)

    def hook(self, session: str, event: str = "Stop", process: str = "") -> subprocess.Popen[str]:
        """Start the hook as Claude Code does: JSON on stdin, then left running."""
        cmd = [str(self.bin / "claude-maintenance"), "hook"]
        pipe = subprocess.PIPE
        env = {**self.env, "CLAUDE_MAINTENANCE_OWNER": process or f"process-of-{session}"}
        p = subprocess.Popen(cmd, env=env, stdin=pipe, stderr=pipe, text=True)
        assert p.stdin
        p.stdin.write(json.dumps({"session_id": session, "hook_event_name": event}))
        p.stdin.close()
        p.stdin = None
        self.started.append(p)
        return p

    def run_out(self) -> None:
        """Let the maintenance window end by time."""
        past = time.time() - 5
        os.utime(self.flag, (past, past))


@pytest.fixture
def home(tmp_path: Path) -> Iterator[Home]:
    h = Home(tmp_path)
    yield h
    for p in h.started:
        p.kill()


needs_jq = pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")
