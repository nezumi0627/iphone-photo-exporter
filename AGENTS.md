# AGENTS.md — AI Agent ガイド

このファイルは AI エージェント (GitHub Copilot, Claude 等) が本リポジトリを理解・編集するための説明ドキュメントです。

---

## リポジトリ概要

**iphonedump** は USB/Wi-Fi 経由でiPhoneに接続し、DCIM フォルダの写真・動画を  
`<output>/<year>/<MM>/<DD>/<filename>` 形式でWindowsへエクスポートする Python CLI ツールです。

---

## ディレクトリ構造

```
iphonedump/
├── iphonedump/               # メインパッケージ
│   ├── __init__.py           # バージョン定義
│   ├── cli.py                # CLIエントリポイント (argparse + rich)
│   ├── device/
│   │   ├── connector.py      # USB/Wi-Fi デバイス接続 (DeviceConnector)
│   │   └── info.py           # デバイス情報取得・rich テーブル表示
│   ├── photos/
│   │   ├── collector.py      # DCIM 走査 (DCIMCollector)
│   │   ├── date_resolver.py  # 日付解決 PhotosDB/EXIF/ffprobe/stat (DateResolver)
│   │   └── exporter.py       # エクスポート本体 + PhotosDB DL (PhotoExporter)
│   └── utils/
│       └── fs.py             # human_size(), scan_existing()
├── docs/
│   ├── usage.md              # コマンドリファレンス・トラブルシューティング
│   └── architecture.md       # 設計説明・Mermaid フロー図
├── tests/
│   └── __init__.py
├── pyproject.toml
├── requirements.txt
├── README.md
└── LICENSE
```

---

## 各モジュールの役割

### `iphonedump/cli.py`
- `argparse` でサブコマンド `export` / `info` を解析
- `-v` フラグで `logging.DEBUG` レベルに切り替え
- `rich.logging.RichHandler` でカラーログ出力
- `asyncio.run()` で各コルーチンを実行

### `iphonedump/device/connector.py`
- `DeviceConnector.connect(prefer_wifi)` で USB/Network デバイスを検索・接続
- 優先接続が見つからない場合は逆の接続タイプにフォールバック
- 専用例外: `DeviceNotFoundError`, `ConnectionError`

### `iphonedump/device/info.py`
- `DeviceInfoFetcher.fetch()` で `lockdown.all_values` からフィールドをマッピング
- `DeviceInfoFetcher.display()` で rich `Table` に整形して出力

### `iphonedump/photos/collector.py`
- `DCIMCollector.collect()` で `afc.walk("DCIM")` を非同期走査
- `TARGET_EXTENSIONS` に一致する拡張子のみ収集
- `RemoteFile` dataclass に `remote_path / name / ext / size / stat_date` を格納

### `iphonedump/photos/date_resolver.py`
- `DateResolver.resolve()` で日付を優先順位に従って解決
- 優先順位: **PhotosDB** > **EXIF** > **ffprobe** > **stat**
- EXIF 読み取り: HEIC/HEIF は `pillow-heif + piexif`、他は `exifread`
- ffprobe: `subprocess.run()` を `asyncio.to_thread` でオフロード

### `iphonedump/photos/exporter.py`
- `PhotoExporter.export()` が `asyncio.gather` で全ファイルを並列処理
- `asyncio.Semaphore(workers)` でDL並列数を制御
- `PhotoExporter.download_photos_db()` で `Photos.sqlite` を取得してマッピング構築
- iOS CoreData タイムスタンプ変換: `COCOA_EPOCH (2001-01-01 UTC) + seconds`

### `iphonedump/utils/fs.py`
- `human_size(nbytes)`: B/KB/MB/GB/TB の人間可読文字列に変換
- `scan_existing(root)`: 出力ルート配下の `{filename: size}` を返す

---

## 開発上の注意点

1. **実機テスト必須**: iPhoneへの接続が必要なためユニットテストは限定的。
   AFC・lockdown の動作確認は実機でのみ可能。

2. **pymobiledevice3 の AFC API**: `afc.walk()` は `async for` で使用する。
   `afc.pull(remote, local)` の引数は両方とも文字列 (Path 非対応の場合あり)。

3. **COCOA_EPOCH**: iOS の `ZDATECREATED` は `2001-01-01 00:00:00 UTC` 起点の秒数。
   `datetime(2001,1,1,tzinfo=timezone.utc) + timedelta(seconds=ts)` で変換する。

4. **Windows パス**: `Path` を使えば `/` と `\` は自動変換されるが、
   `afc.pull()` に渡すリモートパスは必ず Unix スラッシュ区切り (`/`) を使う。

5. **pillow-heif**: `register_heif_opener()` を一度呼べばプロセス全体で有効になる。
   CLI 起動時ではなく `date_resolver.py` のモジュールレベルで登録している。

6. **ログ vs rich 出力**: 進捗・サマリーは `rich.Console` で出力し、
   デバッグ情報は `logging.getLogger(__name__)` 経由で出力する。

---

## 拡張ポイント

| 拡張内容 | 対象モジュール |
|----------|---------------|
| iCloud フォト対応 | `photos/collector.py` の走査先を拡張 |
| 重複ファイル検出 (ハッシュ比較) | `utils/fs.py` に `hash_file()` 追加 |
| GPSタグの保持・地図表示 | `photos/date_resolver.py` に GPS 解析追加 |
| GUI フロントエンド | `cli.py` の async 関数をそのまま利用可能 |
| ドライランモード | `exporter.py` に `dry_run` フラグ追加 |
| 出力先の重複ファイル名衝突処理 | `exporter.py` の `_process_file` を拡張 |
