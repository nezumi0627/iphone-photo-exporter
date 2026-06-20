"""
iphonedump/photos/date_resolver.py
ファイルの撮影日時を複数ソースから解決するモジュール。

日付解決の優先順位:
  1. PhotosDB (Photos.sqlite の ZDATECREATED) - 最も正確
  2. EXIF DateTimeOriginal (.jpg/.jpeg/.heic/.heif/.tiff)
  3. ffprobe creation_time (.mp4/.mov/.m4v/.avi/.mkv)
  4. st_mtime (フォールバック)
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import exifread
import piexif
from PIL import Image
from pillow_heif import register_heif_opener

# HEIC/HEIF を Pillow で開けるようにする (モジュールロード時に一度だけ実行)
register_heif_opener()

logger = logging.getLogger(__name__)

# 日付ソースの型エイリアス
DateSource = Literal["PhotosDB", "EXIF", "ffprobe", "stat"]

# EXIF 対応拡張子
EXIF_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".heic", ".heif", ".tiff", ".tif"}
)
# ffprobe 対応拡張子（動画）
VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".mov", ".m4v", ".avi", ".mkv"}
)

# ffprobe タイムアウト (秒)
FFPROBE_TIMEOUT: int = 15


@dataclass(slots=True)
class DateResult:
    """日付解決の結果を保持するデータクラス。

    Attributes:
        dt: 解決された撮影日時 (ローカルタイム、tzinfo なし)
        source: 日付の取得元ソース名
    """

    dt: datetime
    source: DateSource


def _read_exif_sync(filepath: str) -> datetime | None:
    """EXIF から DateTimeOriginal を同期的に読み取る。

    HEIC/HEIF は pillow-heif + piexif で処理し、
    その他の形式は exifread ライブラリで処理する。

    Args:
        filepath: 読み取り対象ファイルのパス文字列

    Returns:
        EXIF から取得した日時。取得できない場合は None。
    """
    ext = Path(filepath).suffix.lower()

    if ext in (".heic", ".heif"):
        try:
            img = Image.open(filepath)
            exif_bytes = img.info.get("exif")
            img.close()
            if exif_bytes:
                exif_data = piexif.load(exif_bytes)
                raw_dt = exif_data.get("Exif", {}).get(
                    piexif.ExifIFD.DateTimeOriginal
                ) or exif_data.get("0th", {}).get(piexif.ImageIFD.DateTime)
                if raw_dt:
                    return datetime.strptime(
                        raw_dt.decode("ascii"), "%Y:%m:%d %H:%M:%S"
                    )
        except Exception as exc:
            logger.debug("HEIC EXIF read failed for %s: %s", filepath, exc)
        return None

    try:
        with open(filepath, "rb") as fh:
            tags = exifread.process_file(
                fh, stop_tag="EXIF DateTimeOriginal", details=False
            )
        raw = tags.get("EXIF DateTimeOriginal") or tags.get("Image DateTime")
        if raw:
            return datetime.strptime(str(raw), "%Y:%m:%d %H:%M:%S")
    except Exception as exc:
        logger.debug("EXIF read failed for %s: %s", filepath, exc)

    return None


def _read_ffprobe_sync(filepath: str) -> datetime | None:
    """ffprobe で動画の creation_time を同期的に取得する。

    Args:
        filepath: 読み取り対象ファイルのパス文字列

    Returns:
        ffprobe から取得した日時 (ローカルタイム)。取得できない場合は None。
    """
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "quiet",
                "-print_format", "json",
                "-show_entries", "format_tags=creation_time",
                filepath,
            ],
            capture_output=True,
            text=True,
            timeout=FFPROBE_TIMEOUT,
        )
        creation_time = (
            json.loads(result.stdout)
            .get("format", {})
            .get("tags", {})
            .get("creation_time")
        )
        if creation_time:
            # "2024-01-15T10:30:00.000000Z" 形式を想定
            ct = creation_time.rstrip("Z").split(".")[0]
            from datetime import timezone

            dt_utc = datetime.strptime(ct, "%Y-%m-%dT%H:%M:%S").replace(
                tzinfo=timezone.utc
            )
            return dt_utc.astimezone().replace(tzinfo=None)
    except FileNotFoundError:
        logger.debug("ffprobe not found in PATH")
    except Exception as exc:
        logger.debug("ffprobe failed for %s: %s", filepath, exc)

    return None


class DateResolver:
    """ファイルの撮影日時を複数ソースから解決するクラス。

    Args:
        photos_map: PhotosDB から構築した ``{ファイル名: 撮影日時}`` マッピング
    """

    def __init__(self, photos_map: dict[str, datetime]) -> None:
        self._photos_map = photos_map

    async def resolve(
        self,
        filepath: Path,
        name: str,
        stat_date: datetime,
    ) -> DateResult:
        """ファイルの日付を優先順位に従って解決する。

        優先順位: PhotosDB > EXIF > ffprobe > stat_date

        Args:
            filepath: ローカルに保存されたファイルのパス
            name: ファイル名 (PhotosDB マッピングのキー)
            stat_date: AFC stat から取得した最終更新日時 (fallback)

        Returns:
            解決された DateResult インスタンス。
        """
        ext = filepath.suffix.lower()

        # 1. PhotosDB
        if name in self._photos_map:
            logger.debug("%s: date from PhotosDB", name)
            return DateResult(dt=self._photos_map[name], source="PhotosDB")

        # 2. EXIF
        if ext in EXIF_EXTENSIONS:
            dt = await asyncio.to_thread(_read_exif_sync, str(filepath))
            if dt is not None:
                logger.debug("%s: date from EXIF", name)
                return DateResult(dt=dt, source="EXIF")

        # 3. ffprobe
        if ext in VIDEO_EXTENSIONS:
            dt = await asyncio.to_thread(_read_ffprobe_sync, str(filepath))
            if dt is not None:
                logger.debug("%s: date from ffprobe", name)
                return DateResult(dt=dt, source="ffprobe")

        # 4. stat fallback
        logger.debug("%s: date from stat (fallback)", name)
        return DateResult(dt=stat_date, source="stat")

