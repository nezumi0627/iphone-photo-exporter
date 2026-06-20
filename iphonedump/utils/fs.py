"""
iphonedump/utils/fs.py
ファイルシステムユーティリティ: 人間可読サイズ表示・既存ファイルスキャン等。
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def human_size(nbytes: int) -> str:
    """バイト数を人間可読な文字列に変換する。

    Args:
        nbytes: バイト数

    Returns:
        例: "1.5 MB", "320.0 KB"
    """
    value = float(nbytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0:
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} TB"


def scan_existing(root: Path) -> dict[str, set[int]]:
    """出力ルートディレクトリ配下の全ファイルをスキャンし
    ``{ファイル名: サイズ(bytes)}`` の辞書を返す。

    出力先に既にエクスポート済みのファイルがある場合、
    DL前にスキップ判定するために使用する。

    Args:
        root: スキャン対象のルートディレクトリ

    Returns:
        ファイル名をキー、サイズの set を値とする辞書。
        同名ファイルが複数フォルダにある場合も全サイズを保持する。
        ディレクトリが存在しない場合は空辞書を返す。
    """
    if not root.exists():
        return {}

    mapping: dict[str, set[int]] = {}
    for p in root.rglob("*"):
        if p.is_file():
            mapping.setdefault(p.name, set()).add(p.stat().st_size)

    logger.debug("Scanned %d existing files under %s", len(mapping), root)
    return mapping
