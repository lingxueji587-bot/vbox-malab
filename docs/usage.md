# Usage

## 1. Prepare the VM

Create a VM in VirtualBox with the Guest Additions installed, an account for the
runner, and a clean snapshot:

- Power off the VM.
- `VBoxManage snapshot SF-Lab take clean`
- Optionally attach a host-only or internal network adapter so the guest cannot
  reach the internet; this tool does not configure networking.

## 2. Write a configuration

Copy `examples/lab.json` and adjust:

| Key | Meaning |
|---|---|
| `vm_name` | VirtualBox VM name (required) |
| `snapshot` | snapshot restored before and after the run |
| `username` | guest account used by `guestcontrol` |
| `password_env` | name of the environment variable that holds the guest password |
| `guest_in` / `guest_out` | guest directories for the sample and collected files |
| `guest_sample_name` | filename given to the sample inside the guest |
| `run_exe` / `run_args` | what to launch; `{sample}` and `{out}` are replaced |
| `guest_artifacts` | files inside `guest_out` copied back to the host after the run |
| `boot_timeout` / `run_timeout` / `poll_seconds` | timing knobs |

The password never goes into the JSON file; it is read from the environment at
run time. Note that `VBoxManage` still receives it as a command line argument,
so it is visible to other local users while the run is in progress.

## 3. Dry run and checks

```bash
export VBOX_LAB_PASSWORD=...        # PowerShell: $env:VBOX_LAB_PASSWORD = "..."
vbox-malab doctor --config examples/lab.json
vbox-malab plan --config examples/lab.json --sample samples/foo.exe
```

`plan` prints the exact `VBoxManage` commands without executing them, with the
password masked.

## 4. Run

```bash
vbox-malab run --config examples/lab.json --sample samples/foo.exe --out out
```

Steps: `snapshot-restore` → `startvm` → `guest-ready` (polls `guestcontrol stat`)
→ `copy-to` → `sample` (`guestcontrol run`) → `collect:*` (`copyfrom`) →
`cleanup` (`poweroff` + `snapshot restore`). The cleanup steps run even when an
earlier step fails.

`out/report.json` contains the sample size and SHA-256, every step with its
command line, the collected artifacts with their hashes, and the overall `ok`
flag. `--dry-run` walks the same code path without executing anything and still
writes the report.

## Exit codes

- `0` — run ok / doctor ok / plan ok
- `1` — run failed or doctor found a problem
- `2` — configuration error or missing sample
