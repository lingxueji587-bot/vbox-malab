# vbox-malab

[![ci](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml/badge.svg)](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml)

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

Drive a VirtualBox VM through a single-sample dynamic-analysis run: restore a clean snapshot, boot headless,
copy the sample in, run it, collect artifacts and restore the snapshot again — driven by `VBoxManage` and a JSON
config.

## Contents

| Path | Description |
|---|---|
| `vbox_malab/config.py` | `LabConfig` (JSON config, validation, `{sample}` / `{out}` placeholders) |
| `vbox_malab/vbox.py` | `VBoxManage` wrapper (version, list VMs/snapshots, copyto/copyfrom, `guestcontrol run`) |
| `vbox_malab/runner.py` | `LabRunner`: `doctor`, `plan`, `run` → `out/report.json` with per-step results |
| `vbox_malab/cli.py` | `doctor`, `plan`, `run` |
| `examples/lab.json` | sample configuration |
| `docs/usage.md` | VM preparation, config keys, exit codes |
| `tests/` | 14 unit tests (config, wrapper, runner, CLI) with a fake `VBoxManage` |

## Quick start

```bash
pip install .
export VBOX_LAB_PASSWORD=...          # PowerShell: $env:VBOX_LAB_PASSWORD = "..."
vbox-malab doctor --config examples/lab.json
vbox-malab plan   --config examples/lab.json --sample samples/foo.exe
vbox-malab run    --config examples/lab.json --sample samples/foo.exe --out out
```

`plan` prints the exact `VBoxManage` commands with the password masked; `run` executes them and writes
`out/report.json`:

```json
{"tool": "vbox-malab", "version": "0.1.0", "vm": "SF-Lab", "ok": true,
 "sample": {"path": "...", "size": 149320, "sha256": "..."},
 "steps": [{"name": "snapshot-restore", "ok": true, "command": ["VBoxManage", "snapshot", "SF-Lab", "restore", "clean"]}],
 "artifacts": [{"name": "result.txt", "size": 12, "sha256": "..."}]}
```

## Run sequence

`snapshot-restore` → `startvm --type headless` → `guest-ready` (polls `guestcontrol stat`) → `copyto` →
`guestcontrol run --exe ... --wait-stdout --wait-stderr` → `copyfrom` each configured artifact →
`cleanup` (`poweroff` + `snapshot restore`). Cleanup runs even when an earlier step fails.

## Requirements

- VirtualBox installed on the analysis host; `VBoxManage` on `PATH`, or set `vboxmanage` in the config.
- Guest Additions in the VM and a guest account the runner can log into with `guestcontrol`.
- A clean snapshot created before the run. Network isolation is your setup, not this tool's job.

## Notes

- The guest password is read from the environment (never stored in the JSON), but `VBoxManage` still receives it
  on its command line; keep the analysis host single-user.
- `doctor` checks the executable, VM name, snapshot name and the password variable.
- All tests run against an injected fake runner, so CI needs no VirtualBox.

## License

Apache-2.0 — [LICENSE](LICENSE).
