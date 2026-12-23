"""Configuration for a VirtualBox dynamic-analysis VM."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import List, Optional


class ConfigError(ValueError):
    """Raised when a lab configuration is incomplete or invalid."""


@dataclass
class LabConfig:
    """Everything the runner needs to drive one analysis VM."""

    vm_name: str
    snapshot: str = "clean"
    vboxmanage: str = "VBoxManage"
    username: str = "lab"
    password_env: str = "VBOX_LAB_PASSWORD"
    guest_in: str = "C:\\lab\\in"
    guest_out: str = "C:\\lab\\out"
    guest_sample_name: str = "sample.exe"
    run_exe: str = "{sample}"
    run_args: List[str] = field(default_factory=list)
    guest_artifacts: List[str] = field(default_factory=list)
    boot_timeout: int = 180
    run_timeout: int = 120
    poll_seconds: int = 5

    # -- validation --------------------------------------------------------

    def validate(self) -> "LabConfig":
        if not self.vm_name or not self.vm_name.strip():
            raise ConfigError("vm_name is required")
        if self.run_timeout <= 0:
            raise ConfigError("run_timeout must be positive")
        if self.boot_timeout <= 0:
            raise ConfigError("boot_timeout must be positive")
        return self

    # -- helpers -----------------------------------------------------------

    def password(self) -> str:
        """Read the guest password from the configured environment variable."""
        value = os.environ.get(self.password_env, "")
        if not value:
            raise ConfigError(
                f"environment variable {self.password_env!r} is not set "
                "(set it to the guest account password)"
            )
        return value

    def guest_sample_path(self) -> str:
        return self.guest_in.rstrip("\\/") + "\\" + self.guest_sample_name

    def guest_artifact_path(self, name: str) -> str:
        return self.guest_out.rstrip("\\/") + "\\" + name

    def resolved_run_exe(self) -> str:
        return self.run_exe.replace("{sample}", self.guest_sample_path())

    def resolved_run_args(self) -> List[str]:
        sample = self.guest_sample_path()
        return [a.replace("{sample}", sample).replace("{out}", self.guest_out) for a in self.run_args]

    # -- serialisation -----------------------------------------------------

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LabConfig":
        if not isinstance(data, dict):
            raise ConfigError("configuration must be a JSON object")
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        unknown = sorted(set(data) - known)
        if unknown:
            raise ConfigError(f"unknown configuration keys: {', '.join(unknown)}")
        if "vm_name" not in data:
            raise ConfigError("vm_name is required")
        cfg = cls(**data)
        return cfg.validate()

    @classmethod
    def from_json(cls, path: str) -> "LabConfig":
        with open(path, "r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    @classmethod
    def load(cls, path: Optional[str] = None) -> "LabConfig":
        if path is None:
            raise ConfigError("a configuration file is required (--config)")
        return cls.from_json(path)
