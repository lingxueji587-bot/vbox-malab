"""Run one sample in a VirtualBox VM and write a JSON report."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, List, Optional

from .config import ConfigError, LabConfig
from .vbox import CommandResult, VBoxError, VBoxManage


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Step:
    name: str
    ok: bool
    detail: str = ""
    command: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"name": self.name, "ok": self.ok, "detail": self.detail, "command": self.command}


class LabRunner:
    """Drive ``snapshot restore -> startvm -> copy sample -> run -> collect -> poweroff``."""

    def __init__(
        self,
        config: LabConfig,
        vbox: Optional[VBoxManage] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config.validate()
        self.vbox = vbox or VBoxManage(executable=config.vboxmanage)
        self.sleep = sleep
        self.clock = clock

    # -- doctor ------------------------------------------------------------

    def doctor(self) -> dict:
        checks: List[dict] = []

        def add(name: str, fn) -> None:
            try:
                ok, detail = fn()
            except VBoxError as exc:
                ok, detail = False, exc.result.stderr.strip() or str(exc)
            except ConfigError as exc:
                ok, detail = False, str(exc)
            checks.append({"name": name, "ok": bool(ok), "detail": detail})

        add("vboxmanage", lambda: (True, self.vbox.version()))
        add("vm", lambda: (self.config.vm_name in self.vbox.list_vms(), self.config.vm_name))
        add(
            "snapshot",
            lambda: (
                self.config.snapshot in self.vbox.list_snapshots(self.config.vm_name),
                self.config.snapshot,
            ),
        )
        add("password", lambda: (bool(self.config.password()), "password is set"))

        return {"ok": all(c["ok"] for c in checks), "checks": checks}

    # -- plan --------------------------------------------------------------

    def plan(self, sample: str) -> List[List[str]]:
        cfg = self.config
        exe = self.vbox.executable
        guest_sample = cfg.guest_sample_path()
        steps = [
            [exe, "snapshot", cfg.vm_name, "restore", cfg.snapshot],
            [exe, "startvm", cfg.vm_name, "--type", "headless"],
            [
                exe,
                "guestcontrol",
                cfg.vm_name,
                "copyto",
                os.path.abspath(sample),
                guest_sample,
                "--username",
                cfg.username,
                "--password",
                "<password>",
            ],
            [
                exe,
                "guestcontrol",
                cfg.vm_name,
                "run",
                "--exe",
                cfg.resolved_run_exe(),
                "--username",
                cfg.username,
                "--password",
                "<password>",
                "--wait-stdout",
                "--wait-stderr",
                "--timeout",
                str(cfg.run_timeout * 1000),
            ]
            + (["--"] + cfg.resolved_run_args() if cfg.resolved_run_args() else []),
        ]
        for name in cfg.guest_artifacts:
            steps.append(
                [
                    exe,
                    "guestcontrol",
                    cfg.vm_name,
                    "copyfrom",
                    cfg.guest_artifact_path(name),
                    os.path.join(os.path.abspath("out"), name),
                    "--username",
                    cfg.username,
                    "--password",
                    "<password>",
                ]
            )
        steps.append([exe, "controlvm", cfg.vm_name, "poweroff"])
        steps.append([exe, "snapshot", cfg.vm_name, "restore", cfg.snapshot])
        return steps

    # -- run ---------------------------------------------------------------

    def _wait_ready(self) -> bool:
        deadline = self.clock() + self.config.boot_timeout
        while True:
            if self.vbox.guest_ready(self.config.vm_name):
                return True
            if self.clock() >= deadline:
                return False
            self.sleep(self.config.poll_seconds)

    def run(self, sample: str, out_dir: Optional[str] = None) -> dict:
        cfg = self.config
        if not os.path.isfile(sample):
            raise FileNotFoundError(f"sample not found: {sample}")
        password = cfg.password()
        out_dir = out_dir or "out"
        os.makedirs(out_dir, exist_ok=True)

        sample_path = os.path.abspath(sample)
        sample_meta = {
            "path": sample_path,
            "size": os.path.getsize(sample_path),
            "sha256": sha256_file(sample_path),
        }
        steps: List[Step] = []
        started = _utcnow()
        ok = True

        def record(name: str, result: CommandResult, detail: str = "", assume_ok: bool = False) -> None:
            nonlocal ok
            good = True if assume_ok else result.ok
            ok = ok and good
            steps.append(Step(name, good, detail or (result.stderr.strip()), result.argv))

        try:
            res = self.vbox.restore_snapshot(cfg.vm_name, cfg.snapshot)
            record("snapshot-restore", res)
            res = self.vbox.start_headless(cfg.vm_name)
            record("startvm", res)
            ready = self._wait_ready()
            ok = ok and ready
            steps.append(Step("guest-ready", ready, f"waited up to {cfg.boot_timeout}s"))
            if ready:
                res = self.vbox.copy_to(cfg.vm_name, sample_path, cfg.guest_sample_path(), cfg.username, password)
                record("copy-to", res)
                res = self.vbox.run_in_guest(
                    cfg.vm_name,
                    cfg.resolved_run_exe(),
                    cfg.resolved_run_args(),
                    cfg.username,
                    password,
                    timeout=cfg.run_timeout,
                )
                record("sample", res)
                for name in cfg.guest_artifacts:
                    host_path = os.path.join(os.path.abspath(out_dir), name)
                    os.makedirs(os.path.dirname(host_path), exist_ok=True)
                    res = self.vbox.copy_from(
                        cfg.vm_name, cfg.guest_artifact_path(name), host_path, cfg.username, password
                    )
                    record(f"collect:{name}", res)
        except VBoxError as exc:
            ok = False
            steps.append(Step("error", False, str(exc), exc.result.argv))
        finally:
            cleanup = []
            cleanup.append(self.vbox.poweroff(cfg.vm_name))
            try:
                cleanup.append(self.vbox.restore_snapshot(cfg.vm_name, cfg.snapshot))
            except VBoxError as exc:
                cleanup.append(exc.result)
            for res in cleanup:
                steps.append(Step("cleanup", res.ok, res.argv))

        artifacts = []
        for name in cfg.guest_artifacts:
            host_path = os.path.join(os.path.abspath(out_dir), name)
            if os.path.isfile(host_path):
                artifacts.append(
                    {"name": name, "path": host_path, "size": os.path.getsize(host_path), "sha256": sha256_file(host_path)}
                )

        report = {
            "tool": "vbox-malab",
            "version": __import__("vbox_malab").__version__,
            "vm": cfg.vm_name,
            "snapshot": cfg.snapshot,
            "started": started,
            "finished": _utcnow(),
            "ok": ok,
            "sample": sample_meta,
            "steps": [s.to_dict() for s in steps],
            "artifacts": artifacts,
        }
        with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        return report
