# vbox-malab（简体中文）

[![ci](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml/badge.svg)](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml)

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

把 VirtualBox 虚拟机跑完一次单样本动态分析：恢复干净快照、无头启动、拷入样本、运行、回传产物，再恢复快照
—— 全程由 `VBoxManage` 和一个 JSON 配置驱动。

## 内容

| 路径 | 说明 |
|---|---|
| `vbox_malab/config.py` | `LabConfig`（JSON 配置、校验、`{sample}` / `{out}` 占位符） |
| `vbox_malab/vbox.py` | `VBoxManage` 封装（版本、列出虚拟机/快照、copyto/copyfrom、`guestcontrol run`） |
| `vbox_malab/runner.py` | `LabRunner`：`doctor`、`plan`、`run` → 写出 `out/report.json`，含每步结果 |
| `vbox_malab/cli.py` | `doctor`、`plan`、`run` |
| `examples/lab.json` | 示例配置 |
| `docs/usage.md` | 虚拟机准备、配置项、退出码 |
| `tests/` | 14 个单元测试（配置、封装、运行器、CLI），使用假的 `VBoxManage` |

## 快速开始

```bash
pip install .
export VBOX_LAB_PASSWORD=...          # PowerShell: $env:VBOX_LAB_PASSWORD = "..."
vbox-malab doctor --config examples/lab.json
vbox-malab plan   --config examples/lab.json --sample samples/foo.exe
vbox-malab run    --config examples/lab.json --sample samples/foo.exe --out out
```

`plan` 打印带密码掩码的完整 `VBoxManage` 命令；`run` 执行并写出 `out/report.json`：

```json
{"tool": "vbox-malab", "version": "0.1.0", "vm": "SF-Lab", "ok": true,
 "sample": {"path": "...", "size": 149320, "sha256": "..."},
 "steps": [{"name": "snapshot-restore", "ok": true, "command": ["VBoxManage", "snapshot", "SF-Lab", "restore", "clean"]}],
 "artifacts": [{"name": "result.txt", "size": 12, "sha256": "..."}]}
```

## 执行顺序

`snapshot-restore` → `startvm --type headless` → `guest-ready`（轮询 `guestcontrol stat`）→ `copyto` →
`guestcontrol run --exe ... --wait-stdout --wait-stderr` → 对每个配置产物 `copyfrom` →
`cleanup`（`poweroff` + `snapshot restore`）。即使前面某步失败，清理也会执行。

## 前置条件

- 分析主机装有 VirtualBox；`VBoxManage` 在 `PATH` 中，或在配置里指定 `vboxmanage`。
- 虚拟机装有 Guest Additions，且存在可供 `guestcontrol` 登录的来宾账户。
- 运行前已有一个干净快照。网络隔离属于环境搭建，不是本工具的职责。

## 说明

- 来宾密码从环境变量读取（不写入 JSON），但 `VBoxManage` 命令行上仍会带上它；分析主机请保持单用户。
- `doctor` 检查可执行文件、虚拟机名、快照名和密码环境变量。
- 所有测试都跑在注入的假 runner 上，CI 无需 VirtualBox。

## 许可证

Apache-2.0 — [LICENSE](LICENSE)。
