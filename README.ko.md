# vbox-malab (한국어)

[![ci](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml/badge.svg)](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml)

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

VirtualBox VM 에서 단일 샘플 동적 분석을 한 번 실행한다: 깨끗한 스냅샷을 복원하고, 헤드리스로 부팅하고,
샘플을 복사해 실행한 뒤, 산출물을 수집하고 다시 스냅샷을 복원한다 — 전 과정이 `VBoxManage` 와 JSON 설정으로
구동된다.

## 내용

| 경로 | 설명 |
|---|---|
| `vbox_malab/config.py` | `LabConfig`(JSON 설정, 검증, `{sample}` / `{out}` 자리표시자) |
| `vbox_malab/vbox.py` | `VBoxManage` 래퍼(버전, VM/스냅샷 목록, copyto/copyfrom, `guestcontrol run`) |
| `vbox_malab/runner.py` | `LabRunner`: `doctor`, `plan`, `run` → `out/report.json` 에 단계별 결과 기록 |
| `vbox_malab/cli.py` | `doctor`, `plan`, `run` |
| `examples/lab.json` | 예시 설정 |
| `docs/usage.md` | VM 준비, 설정 키, 종료 코드 |
| `tests/` | 단위 테스트 14개(설정, 래퍼, 러너, CLI) — 가짜 `VBoxManage` 사용 |

## 빠른 시작

```bash
pip install .
export VBOX_LAB_PASSWORD=...          # PowerShell: $env:VBOX_LAB_PASSWORD = "..."
vbox-malab doctor --config examples/lab.json
vbox-malab plan   --config examples/lab.json --sample samples/foo.exe
vbox-malab run    --config examples/lab.json --sample samples/foo.exe --out out
```

`plan` 은 비밀번호를 가린 `VBoxManage` 명령을 출력하고, `run` 은 실행 후 `out/report.json` 을 쓴다. 보고서에는
샘플 크기와 SHA-256, 단계별 명령, 수집된 산출물 해시, 전체 `ok` 가 들어 있다.

## 실행 순서

`snapshot-restore` → `startvm --type headless` → `guest-ready`(`guestcontrol stat` 폴링) → `copyto` →
`guestcontrol run --exe ... --wait-stdout --wait-stderr` → 설정된 산출물마다 `copyfrom` →
`cleanup`(`poweroff` + `snapshot restore`). 앞 단계가 실패해도 cleanup 은 실행된다.

## 요구 사항

- 분석 호스트에 VirtualBox 설치, `VBoxManage` 가 `PATH` 에 있거나 설정의 `vboxmanage` 지정.
- VM 에 Guest Additions 설치, `guestcontrol` 로 로그인할 수 있는 게스트 계정.
- 실행 전 깨끗한 스냅샷 생성. 네트워크 격리는 환경 준비의 몫이다.

## 참고

- 게스트 비밀번호는 환경 변수에서 읽으며 JSON 에 저장하지 않지만, `VBoxManage` 명령줄에는 전달되므로 분석 호스트는
  단일 사용자로 운영한다.
- `doctor` 는 실행 파일, VM 이름, 스냅샷 이름, 비밀번호 환경 변수를 확인한다.
- 모든 테스트는 주입한 가짜 runner 로 실행되므로 CI 에 VirtualBox 가 필요 없다.

## 라이선스

Apache-2.0 — [LICENSE](LICENSE).
