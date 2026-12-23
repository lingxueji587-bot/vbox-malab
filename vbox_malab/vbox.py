"""A thin, testable wrapper around the ``VBoxManage`` command line."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from typing import Callable, List, Optional


class VBoxError(RuntimeError):
    """Raised when a ``VBoxManage`` invocation exits non-zero."""

    def __init__(self, result: "CommandResult") -> None:
        self.result = result
        text = (result.stderr or result.stdout or "").strip()
        super().__init__(f"VBoxManage failed ({result.returncode}): {' '.join(result.argv)}\n{text}")


@dataclass
class CommandResult:
    argv: List[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0


Runner = Callable[[List[str]], "tuple[int, str, str]"]


def _subprocess_runner(argv: List[str]):
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=600)
    return proc.returncode, proc.stdout or "", proc.stderr or ""


@dataclass
class VBoxManage:
    """Wrap the calls the runner needs; injectable for tests and dry runs."""

    executable: str = "VBoxManage"
    runner: Optional[Runner] = None
    dry_run: bool = False
    history: List["CommandResult"] = field(default_factory=list)

    def _run(self, argv: List[str], check: bool = True) -> "CommandResult":
        if self.dry_run:
            result = CommandResult(list(argv), 0, "", "")
        else:
            runner = self.runner or _subprocess_runner
            try:
                code, out, err = runner(list(argv))
            except OSError as exc:  # executable missing
                code, out, err = 127, "", str(exc)
            result = CommandResult(list(argv), code, out, err)
        self.history.append(result)
        if check and not result.ok:
            raise VBoxError(result)
        return result

    # -- inventory ---------------------------------------------------------

    def version(self) -> str:
        res = self._run([self.executable, "--version"])
        return res.stdout.strip()

    def list_vms(self) -> List[str]:
        res = self._run([self.executable, "list", "vms"])
        names: List[str] = []
        for line in res.stdout.splitlines():
            line = line.strip()
            if line.startswith('"') and '"' in line[1:]:
                names.append(line[1 : line.index('"', 1)])
        return names

    def list_snapshots(self, vm: str) -> List[str]:
        res = self._run([self.executable, "snapshot", vm, "list", "--machinereadable"])
        names: List[str] = []
        for line in res.stdout.splitlines():
            if line.startswith("SnapshotName="):
                names.append(line.split("=", 1)[1].strip().strip('"'))
        return names

    # -- lifecycle ---------------------------------------------------------

    def restore_snapshot(self, vm: str, snapshot: str) -> "CommandResult":
        return self._run([self.executable, "snapshot", vm, "restore", snapshot])

    def start_headless(self, vm: str) -> "CommandResult":
        return self._run([self.executable, "startvm", vm, "--type", "headless"])

    def poweroff(self, vm: str) -> "CommandResult":
        return self._run([self.executable, "controlvm", vm, "poweroff"], check=False)

    def guest_ready(self, vm: str) -> bool:
        res = self._run(
            [self.executable, "guestcontrol", vm, "stat", "--username", "x"],
            check=False,
        )
        # ``guestcontrol stat`` only checks the guest control connection; any
        # non-zero return code means the guest is not reachable yet.
        if self.dry_run:
            return True
        return res.ok

    # -- guest control -----------------------------------------------------

    def copy_to(self, vm: str, host_path: str, guest_path: str, username: str, password: str) -> "CommandResult":
        return self._run(
            [
                self.executable,
                "guestcontrol",
                vm,
                "copyto",
                host_path,
                guest_path,
                "--username",
                username,
                "--password",
                password,
            ]
        )

    def copy_from(self, vm: str, guest_path: str, host_path: str, username: str, password: str) -> "CommandResult":
        return self._run(
            [
                self.executable,
                "guestcontrol",
                vm,
                "copyfrom",
                guest_path,
                host_path,
                "--username",
                username,
                "--password",
                password,
            ]
        )

    def run_in_guest(
        self,
        vm: str,
        exe: str,
        args: List[str],
        username: str,
        password: str,
        timeout: int = 120,
    ) -> "CommandResult":
        argv = [
            self.executable,
            "guestcontrol",
            vm,
            "run",
            "--exe",
            exe,
            "--username",
            username,
            "--password",
            password,
            "--wait-stdout",
            "--wait-stderr",
            "--timeout",
            str(timeout * 1000),
        ]
        if args:
            argv += ["--"] + list(args)
        return self._run(argv)
