# アーキテクチャ説明 / Architecture

## 処理フロー / Processing Flow

```mermaid
flowchart TD
    A([iphonedump export]) --> B[DeviceConnector.connect]
    B --> C{USB / Wi-Fi}
    C -->|USB優先| D[create_using_usbmux]
    C -->|--wifi| E[Network接続を試みる]
    E -->|見つからない| D
    D --> F[scan_existing: 出力先をスキャン]
    F --> G[AfcService 接続]
    G --> H[PhotoExporter.download_photos_db]
    H --> I[(Photos.sqlite DL)]
    I --> J[_load_photos_db_sync: ZASSET 全件読込]
    J --> K[DCIMCollector.collect]
    K --> L[afc.walk DCIM: ファイル一覧取得]
    L --> M[PhotoExporter.export]
    M --> N{asyncio.gather: 並列処理}
    N --> O[_process_file × N]
    O --> P{既存スキップ?}
    P -->|同名+同サイズ| Q([スキップ])
    P -->|新規 or サイズ違い| R[afc.pull: ダウンロード]
    R --> S[DateResolver.resolve]
    S --> T{日付ソース優先順位}
    T -->|1| U[PhotosDB]
    T -->|2| V[EXIF exifread/piexif]
    T -->|3| W[ffprobe subprocess]
    T -->|4| X[st_mtime fallback]
    U & V & W & X --> Y[dest_dir: year/MM/DD/]
    Y --> Z[shutil.move]
    Z --> AA[ExportStats 更新]
    AA --> AB([PhotoExporter.print_summary])
```

---

## 日付解決の優先順位と理由 / Date Resolution Priority

| 優先度 | ソース | 理由 |
|--------|--------|------|
| 1 | **PhotosDB** (`Photos.sqlite`) | iOSが管理する最も正確な撮影日時。EXIF不正なファイルも正確。 |
| 2 | **EXIF** `DateTimeOriginal` | カメラアプリが埋め込む撮影日時。HEIC/JPEGで信頼性が高い。 |
| 3 | **ffprobe** `creation_time` | 動画ファイルのメタデータ。mp4/movに有効。 |
| 4 | **st_mtime** | AFC stat の最終更新日時。転送日時になりやすいため最後の手段。 |

### PhotosDB (iOS CoreData タイムスタンプ)

iOSの `Photos.sqlite` は `ZASSET` テーブルの `ZDATECREATED` カラムに撮影日時を保存しています。  
このタイムスタンプは **iOS CoreData 形式** で、起点が `2001-01-01 00:00:00 UTC` です。

```python
COCOA_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)
dt = (COCOA_EPOCH + timedelta(seconds=zdatecreated)).astimezone()
```

同名ファイルが複数エントリある場合 (バースト撮影等) は最も古い日付を採用します。

### EXIF 読み取り戦略

| 拡張子 | ライブラリ |
|--------|-----------|
| `.heic`, `.heif` | `pillow-heif` + `piexif` |
| `.jpg`, `.jpeg`, `.tiff` | `exifread` |

HEIC/HEIF は Pillow で開いて `img.info["exif"]` バイト列を `piexif.load()` で解析します。

---

## 並列化の設計 / Parallelism Design

### asyncio.gather + Semaphore

```
asyncio.gather([
    _process_file(file_1),  ─┐
    _process_file(file_2),   │ → asyncio.Semaphore(workers)
    _process_file(file_3),   │   同時実行数を制御
    ...                     ─┘
])
```

- 全ファイルの `_process_file` コルーチンを `asyncio.gather` で一括起動
- `asyncio.Semaphore(workers)` で同時ダウンロード数を制限
- ダウンロード完了後の EXIF/ffprobe 処理は `asyncio.to_thread` でスレッドプールにオフロード
- `ExportStats` の更新は `asyncio.Lock` で保護

### なぜ asyncio か

pymobiledevice3 の AfcService は asyncio ベースの I/O を提供しており、  
`async for` / `await afc.pull()` を直接使えます。  
スレッドプールを使うより asyncio.gather の方がオーバーヘッドが小さく、  
USB 転送の I/O 待ち時間を効率よく重ねられます。

---

## モジュール依存関係 / Module Dependencies

```
cli.py
  ├── device/connector.py  (DeviceConnector)
  │     └── pymobiledevice3
  ├── device/info.py       (DeviceInfoFetcher)
  │     └── rich
  ├── photos/collector.py  (DCIMCollector)
  │     └── pymobiledevice3.services.afc
  ├── photos/exporter.py   (PhotoExporter)
  │     ├── photos/date_resolver.py
  │     │     ├── exifread
  │     │     ├── pillow-heif (pillow)
  │     │     ├── piexif
  │     │     └── ffprobe (subprocess)
  │     └── utils/fs.py
  └── utils/fs.py          (scan_existing, human_size)
```
