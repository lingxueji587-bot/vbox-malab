# vbox-malab（日本語）

[![ci](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml/badge.svg)](https://github.com/lingxueji587-bot/vbox-malab/actions/workflows/ci.yml)

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

VirtualBox VM で単一サンプルの動的解析を 1 回実行する: クリーンなスナップショットを復元し、ヘッドレス起動し、
サンプルをコピーして実行し、成果物を回収して、再びスナップショットを復元する —— すべて `VBoxManage` と JSON
設定で駆動する。

## 内容

| パス | 説明 |
|---|---|
| `vbox_malab/config.py` | `LabConfig`（JSON 設定、検証、`{sample}` / `{out}` プレースホルダ） |
| `vbox_malab/vbox.py` | `VBoxManage` ラッパー（バージョン、VM/スナップショット一覧、copyto/copyfrom、`guestcontrol run`） |
| `vbox_malab/runner.py` | `LabRunner`：`doctor`、`plan`、`run` → `out/report.json` にステップごとの結果を出力 |
| `vbox_malab/cli.py` | `doctor`、`plan`、`run` |
| `examples/lab.json` | サンプル設定 |
| `docs/usage.md` | VM の準備、設定項目、終了コード |
| `tests/` | ユニットテスト 14 件（設定、ラッパー、ランナー、CLI）— 偽の `VBoxManage` を使用 |

## クイックスタート

```bash
pip install .
export VBOX_LAB_PASSWORD=...          # PowerShell: $env:VBOX_LAB_PASSWORD = "..."
vbox-malab doctor --config examples/lab.json
vbox-malab plan   --config examples/lab.json --sample samples/foo.exe
vbox-malab run    --config examples/lab.json --sample samples/foo.exe --out out
```

`plan` はパスワードを伏せた `VBoxManage` コマンドを表示し、`run` は実行して `out/report.json` を書き出す。
レポートにはサンプルのサイズと SHA-256、各ステップのコマンド、回収した成果物のハッシュ、総合 `ok` が入る。

## 実行順

`snapshot-restore` → `startvm --type headless` → `guest-ready`（`guestcontrol stat` をポーリング）→ `copyto` →
`guestcontrol run --exe ... --wait-stdout --wait-stderr` → 設定した成果物ごとに `copyfrom` →
`cleanup`（`poweroff` + `snapshot restore`）。途中で失敗しても cleanup は実行される。

## 前提

- 解析ホストに VirtualBox がインストール済みで、`VBoxManage` が `PATH` にあるか設定の `vboxmanage` を指定する。
- VM に Guest Additions が入り、`guestcontrol` でログインできるゲストアカウントがある。
- 実行前にクリーンなスナップショットを作成済みであること。ネットワーク分離は環境側の準備。

## 補足

- ゲストのパスワードは環境変数から読み込む（JSON には保存しない）が、`VBoxManage` のコマンドラインには渡るため、
  解析ホストは単一ユーザーで運用すること。
- `doctor` は実行ファイル、VM 名、スナップショット名、パスワード環境変数を確認する。
- テストはすべて注入した偽の runner で動くので、CI に VirtualBox は不要。

## ライセンス

Apache-2.0 — [LICENSE](LICENSE)。
