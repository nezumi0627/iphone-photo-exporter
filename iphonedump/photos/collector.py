"""
iphonedump/photos/collector.py
iPhoneの DCIM フォルダを走査してエクスポート対象ファイルを収集するモジュール。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pymobiledevice3.services.afc import AfcService

logger = logging.getLogger(__name__)

# iPhoneの DCIM ルートパス
DCIM_ROOT: str = "DCIM"

# エクスポート対象拡張子
TARGET_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif",
        ".heic", ".heif", ".webp", ".raw", ".dng",
        ".mp4", ".mov", ".m4v", ".avi", ".mkv",
    }
)


def _stat_to_datetime(stat: dict) -> datetime:
    """AFC stat 辞書から最終更新日時を取得する。

    st_mtime を優先し、なければ st_birthtime を使う。
    どちらもなければ現在時刻を返す。

    Args:
        stat: AfcService.stat() が返す辞書

    Returns:
        datetime オブジェクト (tzinfo なしのローカルタイム)
    """
    ts = stat.get("st_mtime") or stat.get("st_birthtime")
    if ts is None:
        return datetime.now()
    if isinstance(ts, datetime):
        return ts.replace(tzinfo=None)
    try:
        return datetime.fromtimestamp(float(ts))
    except (OSError, ValueError, OverflowError):
        return datetime.now()


@dataclass(slots=True)
class RemoteFile:
    """iPhoneのリモートファイル情報を保持するデータクラス。

    Attributes:
        remote_path: デバイス上のフルパス (例: "DCIM/100APPLE/IMG_0001.JPG")
        name: ファイル名 (例: "IMG_0001.JPG")
        ext: 拡張子 (小文字、例: ".jpg")
        size: ファイルサイズ (bytes)
        stat_date: AFC stat から取得した最終更新日時
    """

    remote_path: str
    name: str
    ext: str
    size: int
    stat_date: datetime


class DCIMCollector:
    """iPhoneの DCIM フォルダを再帰走査してファイルを収集するクラス。"""

    async def collect(self, afc: AfcService) -> list[RemoteFile]:
        """DCIM フォルダ配下の全エクスポート対象ファイルを収集する。

        対象拡張子 (TARGET_EXTENSIONS) に一致するファイルのみを収集する。
        stat 取得に失敗した場合はサイズ 0・現在時刻でフォールバックする。

        Args:
            afc: 接続済みの AfcService インスタンス

        Returns:
            収集した RemoteFile のリスト。
        """
        files: list[RemoteFile] = []

        async for dirpath, _, filenames in afc.walk(DCIM_ROOT):
            for name in filenames:
                ext = Path(name).suffix.lower()
                if ext not in TARGET_EXTENSIONS:
                    continue

                remote_path = f"{dirpath}/{name}"
                try:
                    stat = await afc.stat(remote_path)
                    size = int(stat.get("st_size", 0))
                    stat_date = _stat_to_datetime(stat)
                except Exception as exc:
                    logger.debug("stat failed for %s: %s", remote_path, exc)
                    size = 0
                    stat_date = datetime.now()

                files.append(
                    RemoteFile(
                        remote_path=remote_path,
                        name=name,
                        ext=ext,
                        size=size,
                        stat_date=stat_date,
                    )
                )

        logger.info("Collected %d files from DCIM", len(files))
        return files
