# 使い方ガイド / Usage Guide

## インストール / Installation

### 1. 前提条件

#### Apple Devices (必須)
WindowsでiPhoneを認識させるために必要なドライバー。

Microsoft Store で **Apple Devices** を検索してインストールします。  
(旧: iTunes でも可)

#### Python 3.11+
```powershell
python --version  # 3.11.x 以上であること
```

#### ffprobe (オプション)
動画ファイル (.mp4/.mov 等) の撮影日時を正確に取得するために使用します。

1. https://ffmpeg.org/download.html から FFmpeg をダウンロード
2. 解凍して `bin\ffprobe.exe` を PATH の通ったディレクトリに配置
3. 確認: `ffprobe -version`

### 2. パッケージインストール

```powershell
# リポジトリをクローン
git clone https://github.com/yourname/iphonedump.git
cd iphonedump

# 開発インストール (推奨)
pip install -e .

# または requirements.txt から
pip install -r requirements.txt
```

---

## コマンドリファレンス / Command Reference

### `iphonedump export`

iPhoneのDCIMフォルダ全体をエクスポートします。

```
iphonedump export [OUTPUT] [--wifi] [--workers N] [-v]
```

| 引数 / オプション | 説明 | デフォルト |
|-------------------|------|-----------|
| `OUTPUT` | 出力先フォルダパス | `./iPhone_Export` |
| `--wifi` | Wi-Fi (Network) 経由で接続 | USB |
| `--workers N` | 並列ダウンロード数 | `4` |
| `-v, --verbose` | DEBUG ログを表示 | 無効 |

#### 出力構造

```
OUTPUT\
  <year>\
    <MM>\
      <DD>\
        IMG_XXXX.JPG
        IMG_XXXX.HEIC
        IMG_XXXX.MOV
```

#### 使用例

```powershell
# 基本的な使い方 (USB接続)
iphonedump export

# 出力先を D:\Photos に指定
iphonedump export D:\Photos

# 並列数を増やして高速化
iphonedump export D:\Photos --workers 8

# Wi-Fi経由 (Wi-Fi syncが有効なiPhoneで使用可)
iphonedump export D:\Photos --wifi

# デバッグログを表示しながらエクスポート
iphonedump export D:\Photos -v
```

### `iphonedump info`

接続中のiPhoneのデバイス情報を表示します。

```
iphonedump info [--wifi] [-v]
```

| オプション | 説明 |
|-----------|------|
| `--wifi` | Wi-Fi (Network) 経由で接続 |
| `-v` | DEBUG ログを表示 |

#### 表示される情報

- デバイス名、機種ID、iOS バージョン、ビルド番号
- UDID、シリアル番号
- ストレージ容量 (合計 / 使用可能)
- IMEI、Bluetooth/Wi-Fi アドレス
- タイムゾーン、パスコード設定の有無 など

---

## Wi-Fi Sync の有効化 / Enable Wi-Fi Sync

iPhone と PC を同じ Wi-Fi に接続し、以下の手順で Wi-Fi sync を有効化します。

### 手順 (iOS 16以降)
1. iPhoneをUSBでPCに接続し「信頼」をタップ
2. **Finder (Mac) / iTunes or Apple Devices (Windows)** を開く
3. デバイスを選択 → **「Wi-Fiがオンのときにこの iPhone と同期」** をオン
4. **「適用」** をクリック
5. USBを抜いても Wi-Fi 経由で接続できるようになります

その後は `--wifi` フラグで接続できます:
```powershell
iphonedump export D:\Photos --wifi
```

> **注意**: Wi-Fi sync はiPhoneの画面が開いている状態でないと接続できない場合があります。

---

## トラブルシューティング / Troubleshooting

### `DeviceNotFoundError: No iPhone found`

- USBケーブルを抜き差しして再試行
- iPhoneの画面で「**信頼**」をタップしていない可能性 → タップして再試行
- **Apple Devices** がインストールされているか確認
- USB ポートを変えてみる (USB 2.0 ポートで試す)

### `PasswordRequiredError` / `ConnectionError`

- iPhoneがロックされている → 画面を開いて再試行
- ペアリングをリセット: `設定 → 一般 → 転送またはiPhoneをリセット → 位置情報とプライバシーをリセット`

### PhotosDB 取得失敗 (警告のみ)

```
警告: PhotosDB 取得失敗 (EXIF/ffprobe/stat で代替)
```

PhotosDB へのアクセスに失敗してもエクスポートは続行します。  
この場合、日付は EXIF/ffprobe/stat から取得されます。

原因:
- AFC サービスがファイルにアクセスできない (権限の問題)
- `PhotoData/Photos.sqlite` が存在しない (iCloud のみ使用等)

### `ffprobe: command not found`

動画ファイルの日付が `stat` (ファイル日時) から取得されます。  
ffprobe をインストールして PATH に追加することで精度が向上します。

### エクスポートが遅い

- `--workers` を増やす: `--workers 8` や `--workers 12`
- Wi-Fi 接続より USB 接続の方が高速です
- USB 3.0 ポートを使用する

---

## 対応ファイル形式 / Supported Formats

| カテゴリ | 拡張子 |
|---------|--------|
| 写真 | `.jpg`, `.jpeg`, `.heic`, `.heif`, `.png`, `.tiff`, `.tif`, `.raw`, `.dng`, `.webp`, `.bmp`, `.gif` |
| 動画 | `.mp4`, `.mov`, `.m4v`, `.avi`, `.mkv` |
