"""vbox-malab — drive a VirtualBox VM through a single-sample malware-analysis run."""

__version__ = "0.1.0"

from .config import ConfigError, LabConfig  # noqa: F401
from .runner import LabRunner  # noqa: F401
