"""
iphonedump/cli.py
CLI エントリポイント。

サブコマンド:
  iphonedump export [output] [--wifi] [--workers N] [-v]
  iphonedump info   [--wifi] [-v]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler

from .device.connector import DeviceConnector, DeviceNotFoundError, ConnectionError
from .device.info import DeviceInfoFetcher
from .photos.collector import DCIMCollector
from .photos.exporter import PhotoExporter
from .utils.fs import scan_existing

# デフォルト値
DEFAULT_OUTPUT: Path = Path.cwd() / "iPhone_Export"
DEFAULT_WORKERS: int = 4

console = Console()


def _setup_logging(verbose: bool) -> None:
    """ロギングを設定する。

    Args:
        verbose: True の場合 DEBUG レベル、False の場合 WARNING レベル。
    """
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


# ---------------------------------------------------------------------------
# export サブコマンド
# ---------------------------------------------------------------------------

async def _cmd_export(args: argparse.Namespace) -> int:
    """export サブコマンドの非同期実装。

    Args:
        args: argparse で解析した引数

    Returns:
        終了コード (0: 成功, 1: エラー)
    """
    output_root = Path(args.output)

    # デバイス接続
    connector = DeviceConnector()
    try:
        conn_label = "Wi-Fi" if args.wifi else "USB"
        console.print(f"[cyan]{conn_label}接続のiPhoneを検索中...[/cyan]")
        connection = await connector.connect(prefer_wifi=args.wifi)
    except DeviceNotFoundError as exc:
        console.print(f"[red]エラー: {exc}[/red]")
        return 1
    except ConnectionError as exc:
        console.print(f"[red]接続エラー: {exc}[/red]")
        return 1

    console.print(
        f"[green]接続完了[/green] UDID=[bold]{connection.udid}[/bold]"
        f" via [bold]{connection.connection_type}[/bold]"
    )

    vals = connection.lockdown.all_values
    console.print(f"  デバイス名    : [bold]{vals.get('DeviceName', '?')}[/bold]")
    console.print(f"  iOS バージョン: [bold]{vals.get('ProductVersion', '?')}[/bold]")

    # 既存ファイルスキャン
    console.print("\n[cyan]既存ファイルをスキャン中...[/cyan]")
    existing = scan_existing(output_root)
    if existing:
        console.print(f"  既存: [bold]{sum(len(v) for v in existing.values()):,}[/bold] ファイル ({len(existing):,} ユニーク名)")
    else:
        console.print("  既存ファイルなし (初回エクスポート)")

    from pymobiledevice3.services.afc import AfcService

    async with AfcService(connection.lockdown) as afc:
        # PhotosDB 取得
        console.print("\n[cyan]PhotosDB を取得中...[/cyan]")
        exporter_tmp = PhotoExporter(
            output_root=output_root,
            workers=args.workers,
            photos_map={},
            existing=existing,
        )
        photos_map = await exporter_tmp.download_photos_db(afc)

        # DCIM 走査
        console.print("\n[cyan]DCIM フォルダを走査中...[/cyan]")
        collector = DCIMCollector()
        files = await collector.collect(afc)

        if not files:
            console.print("[yellow]対象ファイルが見つかりませんでした。[/yellow]")
            return 0

        # エクスポート実行
        exporter = PhotoExporter(
            output_root=output_root,
            workers=args.workers,
            photos_map=photos_map,
            existing=existing,
        )
        stats = await exporter.export(afc, files)
        exporter.print_summary(stats)

    return 0 if stats.errors == 0 else 1


# ---------------------------------------------------------------------------
# info サブコマンド
# ---------------------------------------------------------------------------

async def _cmd_info(args: argparse.Namespace) -> int:
    """info サブコマンドの非同期実装。

    Args:
        args: argparse で解析した引数

    Returns:
        終了コード (0: 成功, 1: エラー)
    """
    connector = DeviceConnector()
    try:
        conn_label = "Wi-Fi" if args.wifi else "USB"
        console.print(f"[cyan]{conn_label}接続のiPhoneを検索中...[/cyan]")
        connection = await connector.connect(prefer_wifi=args.wifi)
    except DeviceNotFoundError as exc:
        console.print(f"[red]エラー: {exc}[/red]")
        return 1
    except ConnectionError as exc:
        console.print(f"[red]接続エラー: {exc}[/red]")
        return 1

    fetcher = DeviceInfoFetcher()
    info = await fetcher.fetch(connection.lockdown)
    fetcher.display(info)
    return 0


# ---------------------------------------------------------------------------
# argparse 設定
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    """ArgumentParser を構築して返す。

    Returns:
        設定済みの ArgumentParser インスタンス。
    """
    parser = argparse.ArgumentParser(
        prog="iphonedump",
        description="iPhoneの写真・動画をWindowsへ日付別にエクスポートする",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  iphonedump export                        # USB接続、カレントディレクトリ/iPhone_Export
  iphonedump export D:\\Photos              # 出力先を指定
  iphonedump export D:\\Photos --workers 8  # 並列DL数を8に増やす
  iphonedump export --wifi                 # Wi-Fi経由で接続
  iphonedump info                          # デバイス情報を表示
  iphonedump info --wifi                   # Wi-Fi経由でデバイス情報を表示
""",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="DEBUG ログを表示する",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # export サブコマンド
    export_parser = sub.add_parser(
        "export",
        help="iPhoneの写真・動画をエクスポートする",
        description="iPhoneのDCIMフォルダを走査し、日付別フォルダに出力します。",
    )
    export_parser.add_argument(
        "output",
        nargs="?",
        default=str(DEFAULT_OUTPUT),
        help=f"出力先フォルダ (default: {DEFAULT_OUTPUT})",
    )
    export_parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        metavar="N",
        help=f"並列ダウンロード数 (default: {DEFAULT_WORKERS})",
    )
    export_parser.add_argument(
        "--wifi",
        action="store_true",
        help="Wi-Fi (Network) 経由で接続する (USB にフォールバック可)",
    )

    # info サブコマンド
    info_parser = sub.add_parser(
        "info",
        help="接続中のiPhoneのデバイス情報を表示する",
        description="USB/Wi-Fi接続されたiPhoneのデバイス詳細情報を表示します。",
    )
    info_parser.add_argument(
        "--wifi",
        action="store_true",
        help="Wi-Fi (Network) 経由で接続する",
    )

    return parser


# ---------------------------------------------------------------------------
# エントリポイント
# ---------------------------------------------------------------------------

def main() -> None:
    """CLI のメインエントリポイント。pyproject.toml の scripts から呼ばれる。"""
    parser = _build_parser()
    args = parser.parse_args()

    _setup_logging(args.verbose)

    if args.command == "export":
        coro = _cmd_export(args)
    elif args.command == "info":
        coro = _cmd_info(args)
    else:
        parser.print_help()
        sys.exit(1)

    exit_code = asyncio.run(coro)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
