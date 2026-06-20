# iphonedump

iPhoneの写真・動画をWindowsへ日付別に整理してエクスポートするCLIツール。

Export iPhone photos/videos to Windows, organized by date — using PhotosDB, EXIF, and ffprobe for accurate timestamps.

---

## 特徴 / Features

- **PhotosDB 使用**: `Photos.sqlite` の `ZDATECREATED` を参照し、最も正確な撮影日時を取得
- **多段フォールバック**: PhotosDB → EXIF → ffprobe → `st_mtime` の優先順位で日付解決
- **HEIC/HEIF 対応**: pillow-heif により Apple フォーマットの写真も完全サポート
- **並列ダウンロード**: `asyncio.Semaphore` で最大 N 並列転送 (`--workers N`)
- **インクリメンタル実行**: 出力先に同名・同サイズのファイルが存在する場合はスキップ
- **Wi-Fi sync 対応**: USB に加え Wi-Fi 経由での接続もサポート (`--wifi`)
- **リッチな出力**: rich によるカラープログレスバーとサマリーテーブル

---
- **Uses PhotosDB**: Reads `ZDATECREATED` from `Photos.sqlite` for the most accurate timestamps
- **Multi-stage fallback**: PhotosDB → EXIF → ffprobe → `st_mtime`
- **HEIC/HEIF support**: Full Apple format support via pillow-heif
- **Parallel download**: Up to N parallel transfers via `asyncio.Semaphore`
- **Incremental export**: Skips files that already exist at destination (same name + size)
- **Wi-Fi sync support**: Connect via USB or Wi-Fi (`--wifi`)
- **Rich output**: Colorized progress bar and summary table via rich

---

## インストール / Installation

### 前提条件 / Prerequisites

1. **Python 3.11+**
2. **Apple Devices** (旧: iTunes) — Windows 用 Apple ドライバー
   - Microsoft Store: `Apple Devices` を検索
3. **ffprobe** (オプション・動画の日付解決に使用)
   - https://ffmpeg.org/download.html からダウンロードし PATH に追加

### パッケージインストール / Install Package

```bash
pip install -e .
```

または依存関係のみ:

```bash
pip install -r requirements.txt
```

---

## 使い方 / Usage

### 写真をエクスポート / Export photos

```bash
# USB接続 (デフォルト出力先: ./iPhone_Export)
iphonedump export

# 出力先を指定
iphonedump export D:\Photos

# Wi-Fi経由で接続
iphonedump export D:\Photos --wifi

# 並列DL数を増やす (高速ネットワーク向け)
iphonedump export D:\Photos --workers 8

# デバッグログを表示
iphonedump export D:\Photos -v
```

出力構造 / Output structure:
```
D:\Photos\
  2025\
    12\
      25\
        IMG_1234.HEIC
        IMG_1235.JPG
  2026\
    01\
      01\
        IMG_2000.MP4
```

### デバイス情報を表示 / Show device info

```bash
iphonedump info
iphonedump info --wifi
```

---

## 動作要件 / Requirements

| 項目 | 要件 |
|------|------|
| OS | Windows 10/11 |
| Python | 3.11 以上 |
| Apple Drivers | Apple Devices (Microsoft Store) |
| iPhone | iOS 14 以上 (要「信頼」設定) |
| ffprobe | オプション (動画日付精度向上) |

---

## ライセンス / License

MIT License — Copyright (c) 2026 nezumi0627

詳細は [LICENSE](LICENSE) を参照してください。
