"""
iphonedump/photos/exporter.py
エクスポートのオーケストレーターモジュール。

- 並列ダウンロード (asyncio.Semaphore)
- DL前の既存ファイルスキップ
- 日付解決 (DateResolver)
- rich Progress バーによる進捗表示
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)
from rich.table import Table

from pymobiledevice3.services.afc import AfcService

from .collector import RemoteFile
from .date_resolver import DateResolver
from ..utils.fs import human_size

logger = logging.getLogger(__name__)

# iOS CoreData タイムスタンプの起点 (2001-01-01 UTC)
COCOA_EPOCH: datetime = datetime(2001, 1, 1, tzinfo=timezone.utc)

# PhotosDB 内のパス (AFC root からの相対パス)
PHOTOS_DB_REMOTE: str = "PhotoData/Photos.sqlite"


def _cocoa_to_datetime(ts: object) -> datetime | None:
    """iOS CoreData タイムスタンプを datetime に変換する。

    Args:
        ts: ZDATECREATED の値 (float または None)

    Returns:
        ローカルタイムの datetime。変換失敗時は None。
    """
    if ts is None:
        return None
    try:
        return (COCOA_EPOCH + timedelta(seconds=float(ts))).astimezone().replace(
            tzinfo=None
        )
    except Exception:
        return None


def _load_photos_db_sync(db_path: str) -> dict[str, datetime]:
    """Photos.sqlite を同期的に読み込み ``{ファイル名: 撮影日時}`` を返す。

    同名ファイルが複数ある場合は最も古いエントリを採用する。

    Args:
        db_path: ローカルに保存された Photos.sqlite のパス文字列

    Returns:
        ファイル名をキー、撮影日時を値とする辞書。
    """
    mapping: dict[str, datetime] = {}
    try:
        con = sqlite3.connect(db_path)
        cur = con.cursor()
        cur.execute(
            "SELECT ZFILENAME, ZDATECREATED FROM ZASSET WHERE ZFILENAME IS NOT NULL"
        )
        for filename, ts in cur.fetchall():
            dt = _cocoa_to_datetime(ts)
            if dt is None:
                continue
            if filename not in mapping or dt < mapping[filename]:
                mapping[filename] = dt
        con.close()
        logger.debug("Loaded %d entries from PhotosDB", len(mapping))
    except Exception as exc:
        logger.warning("PhotosDB load error: %s", exc)
    return mapping


@dataclass
class ExportStats:
    """エクスポート処理の統計情報を保持するデータクラス。

    Attributes:
        copied: コピー成功ファイル数
        skipped: スキップ (既存) ファイル数
        errors: エラーファイル数
        copied_bytes: コピーした合計バイト数
        date_sources: 日付ソース別のファイル数 (例: {"PhotosDB": 100, "EXIF": 20})
    """

    copied: int = 0
    skipped: int = 0
    errors: int = 0
    copied_bytes: int = 0
    date_sources: dict[str, int] = field(default_factory=dict)


class PhotoExporter:
    """iPhoneの写真・動画を出力先へエクスポートするオーケストレータークラス。

    Args:
        output_root: エクスポート先のルートディレクトリ
        workers: 並列ダウンロード数
        photos_map: PhotosDB から構築した ``{ファイル名: 撮影日時}`` マッピング
        existing: 出力先の既存ファイル ``{ファイル名: サイズ}``
    """

    def __init__(
        self,
        output_root: Path,
        workers: int,
        photos_map: dict[str, datetime],
        existing: dict[str, set[int]],
    ) -> None:
        self._output_root = output_root
        self._workers = workers
        self._resolver = DateResolver(photos_map)
        self._existing = existing
        self._console = Console()

    async def download_photos_db(self, afc: AfcService) -> dict[str, datetime]:
        """デバイスから Photos.sqlite をダウンロードしてマッピングを返す。

        Args:
            afc: 接続済みの AfcService インスタンス

        Returns:
            ``{ファイル名: 撮影日時}`` の辞書。取得失敗時は空辞書。
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            db_local = Path(tmpdir) / "Photos.sqlite"
            try:
                self._console.print(
                    "  [cyan]Photos.sqlite をダウンロード中...[/cyan]"
                )
                await afc.pull(PHOTOS_DB_REMOTE, str(db_local))
                mapping = await asyncio.to_thread(
                    _load_photos_db_sync, str(db_local)
                )
                self._console.print(
                    f"  [green]PhotosDB: {len(mapping):,} 件読み込み完了[/green]"
                )
                return mapping
            except Exception as exc:
                self._console.print(
                    f"  [yellow]警告: PhotosDB 取得失敗 (EXIF/ffprobe/stat で代替): {exc}[/yellow]"
                )
                return {}

    async def export(
        self, afc: AfcService, files: list[RemoteFile]
    ) -> ExportStats:
        """ファイルリストをエクスポートする。

        Args:
            afc: 接続済みの AfcService インスタンス
            files: エクスポート対象ファイルのリスト

        Returns:
            エクスポート結果の統計情報。
        """
        total = len(files)
        total_bytes = sum(f.size for f in files)

        self._console.print()
        self._console.print(f"  対象ファイル数 : [bold]{total:,}[/bold]")
        self._console.print(f"  合計サイズ     : [bold]{human_size(total_bytes)}[/bold]")
        self._console.print(f"  並列DL数       : [bold]{self._workers}[/bold]")
        self._console.print(f"  出力先         : [bold]{self._output_root}[/bold]")
        self._console.print()

        stats = ExportStats()
        dl_sem = asyncio.Semaphore(self._workers)
        lock = asyncio.Lock()

        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            TaskProgressColumn(),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            console=self._console,
            transient=False,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)

            with progress:
                task_id = progress.add_task("エクスポート中...", total=total)

                async def _process(f: RemoteFile) -> None:
                    await self._process_file(
                        afc=afc,
                        f=f,
                        tmp_root=tmp_path,
                        dl_sem=dl_sem,
                        stats=stats,
                        lock=lock,
                    )
                    progress.advance(task_id)

                await asyncio.gather(*[_process(f) for f in files])

        return stats

    async def _process_file(
        self,
        afc: AfcService,
        f: RemoteFile,
        tmp_root: Path,
        dl_sem: asyncio.Semaphore,
        stats: ExportStats,
        lock: asyncio.Lock,
    ) -> None:
        """1ファイルのダウンロード・日付解決・保存を行う内部メソッド。

        Args:
            afc: 接続済みの AfcService
            f: 処理対象の RemoteFile
            tmp_root: 一時ディレクトリのパス
            dl_sem: ダウンロード並列数を制御する Semaphore
            stats: 統計情報 (ロックを取って更新する)
            lock: stats 更新用の asyncio.Lock
        """
        # --- 既存ファイルチェック (DL前にスキップ) ---
        if f.size in self._existing.get(f.name, set()):
            async with lock:
                logger.debug("Skip (existing): %s", f.name)
                stats.skipped += 1
            return

        tmp_file = tmp_root / f.name

        # --- ダウンロード ---
        async with dl_sem:
            try:
                await afc.pull(f.remote_path, str(tmp_file))
            except Exception as exc:
                async with lock:
                    logger.error("Download failed: %s - %s", f.name, exc)
                    self._console.print(
                        f"  [red]エラー(DL)[/red]   {f.name}  → {exc}"
                    )
                    stats.errors += 1
                return

        # --- 日付解決 ---
        date_result = await self._resolver.resolve(tmp_file, f.name, f.stat_date)

        # --- 保存先ディレクトリ作成 ---
        dest_dir = (
            self._output_root
            / str(date_result.dt.year)
            / f"{date_result.dt.month:02d}"
            / f"{date_result.dt.day:02d}"
        )
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_file = dest_dir / f.name

        # --- ファイル移動 ---
        try:
            shutil.move(str(tmp_file), str(dest_file))
            async with lock:
                date_str = (
                    f"{date_result.dt.year}/"
                    f"{date_result.dt.month:02d}/"
                    f"{date_result.dt.day:02d}"
                )
                logger.info(
                    "Copied: %s/%s (%s) [%s]",
                    date_str, f.name, human_size(f.size), date_result.source,
                )
                stats.copied += 1
                stats.copied_bytes += f.size
                stats.date_sources[date_result.source] = (
                    stats.date_sources.get(date_result.source, 0) + 1
                )
                self._existing.setdefault(f.name, set()).add(f.size)
        except Exception as exc:
            async with lock:
                logger.error("Save failed: %s - %s", f.name, exc)
                self._console.print(
                    f"  [red]エラー(保存)[/red] {f.name}  → {exc}"
                )
                stats.errors += 1
            tmp_file.unlink(missing_ok=True)

    def print_summary(self, stats: ExportStats) -> None:
        """エクスポート結果のサマリーを rich テーブルで表示する。

        Args:
            stats: エクスポート処理の統計情報
        """
        self._console.print()

        table = Table(
            title="エクスポート完了",
            show_header=False,
            border_style="green",
            min_width=50,
        )
        table.add_column("項目", style="bold")
        table.add_column("値")

        table.add_row(
            "コピー完了",
            f"[green]{stats.copied:,} ファイル ({human_size(stats.copied_bytes)})[/green]",
        )
        table.add_row(
            "スキップ (既存)",
            f"[yellow]{stats.skipped:,} ファイル[/yellow]",
        )
        table.add_row(
            "エラー",
            f"[red]{stats.errors:,} ファイル[/red]" if stats.errors else "0 ファイル",
        )

        self._console.print(table)

        if stats.date_sources:
            src_table = Table(
                title="日付ソース内訳",
                show_header=True,
                header_style="bold cyan",
                border_style="cyan",
                min_width=40,
            )
            src_table.add_column("ソース", style="bold")
            src_table.add_column("ファイル数", justify="right")

            for src in ("PhotosDB", "EXIF", "ffprobe", "stat"):
                n = stats.date_sources.get(src, 0)
                if n:
                    src_table.add_row(src, str(n))

            self._console.print(src_table)
