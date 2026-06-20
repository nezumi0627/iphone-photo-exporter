"""
iphonedump/device/info.py
iPhoneのデバイス情報を取得・表示するモジュール。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from rich.console import Console
from rich.table import Table

from pymobiledevice3.lockdown import LockdownClient

logger = logging.getLogger(__name__)

# ストレージ関連キー（バイト → GB 変換対象）
_BYTE_KEYS: frozenset[str] = frozenset(
    {"TotalDiskCapacity", "TotalDataCapacity", "TotalDataAvailable"}
)

# 取得対象キーと日本語ラベルの対応
_KEY_LABELS: dict[str, str] = {
    "DeviceName":                           "デバイス名",
    "ProductType":                          "機種ID",
    "ProductVersion":                       "iOS バージョン",
    "BuildVersion":                         "ビルド番号",
    "HardwareModel":                        "ハードウェアモデル",
    "UniqueDeviceID":                       "UDID",
    "SerialNumber":                         "シリアル番号",
    "CPUArchitecture":                      "CPU アーキテクチャ",
    "DeviceColor":                          "カラー",
    "DeviceClass":                          "デバイスクラス",
    "ModelNumber":                          "モデル番号",
    "RegionInfo":                           "リージョン",
    "SIMStatus":                            "SIM ステータス",
    "PhoneNumber":                          "電話番号",
    "InternationalMobileEquipmentIdentity": "IMEI",
    "MobileEquipmentIdentifier":            "MEID",
    "BluetoothAddress":                     "Bluetooth アドレス",
    "WiFiAddress":                          "Wi-Fi アドレス",
    "TimeZone":                             "タイムゾーン",
    "PasswordProtected":                    "パスコード設定",
    "TotalDiskCapacity":                    "ストレージ合計",
    "TotalDataCapacity":                    "データ領域合計",
    "TotalDataAvailable":                   "データ残量",
}


def _bytes_to_gb(value: object) -> str:
    """バイト値を GB 文字列に変換する。

    Args:
        value: バイト数 (int または変換可能な型)

    Returns:
        例: "128.00 GB"
    """
    try:
        return f"{int(value) / (1024 ** 3):.2f} GB"
    except (TypeError, ValueError):
        return str(value)


@dataclass
class DeviceInfo:
    """iPhoneデバイス情報を保持するデータクラス。

    Attributes:
        name: デバイス名 (例: "nezumi0627のiPhone")
        product_type: 機種ID (例: "iPhone14,3")
        ios_version: iOS バージョン (例: "17.2.1")
        build_version: ビルド番号 (例: "21C66")
        hardware_model: ハードウェアモデル (例: "D27AP")
        udid: Unique Device Identifier
        serial_number: シリアル番号
        cpu_architecture: CPU アーキテクチャ (例: "arm64e")
        device_color: カラー (例: "1-DarkInk")
        device_class: デバイスクラス (例: "iPhone")
        model_number: モデル番号 (例: "MLKQ3J")
        region_info: リージョン (例: "J/A")
        sim_status: SIM ステータス
        phone_number: 電話番号
        imei: IMEI番号
        meid: MEID番号
        bluetooth_address: Bluetooth MACアドレス
        wifi_address: Wi-Fi MACアドレス
        timezone: タイムゾーン (例: "Asia/Tokyo")
        password_protected: パスコード設定の有無
        total_disk_capacity: ストレージ合計 (bytes)
        total_data_capacity: データ領域合計 (bytes)
        total_data_available: データ残量 (bytes)
        extra: 上記以外の追加情報
    """

    name: str = ""
    product_type: str = ""
    ios_version: str = ""
    build_version: str = ""
    hardware_model: str = ""
    udid: str = ""
    serial_number: str = ""
    cpu_architecture: str = ""
    device_color: str = ""
    device_class: str = ""
    model_number: str = ""
    region_info: str = ""
    sim_status: str = ""
    phone_number: str = ""
    imei: str = ""
    meid: str = ""
    bluetooth_address: str = ""
    wifi_address: str = ""
    timezone: str = ""
    password_protected: bool = False
    total_disk_capacity: int = 0
    total_data_capacity: int = 0
    total_data_available: int = 0
    extra: dict[str, object] = field(default_factory=dict)


class DeviceInfoFetcher:
    """iPhoneデバイス情報の取得と表示を担当するクラス。"""

    async def fetch(self, lockdown: LockdownClient) -> DeviceInfo:
        """LockdownClient からデバイス情報を取得して DeviceInfo を返す。

        Args:
            lockdown: ペアリング済みの LockdownClient インスタンス

        Returns:
            取得したデバイス情報を保持する DeviceInfo インスタンス。
        """
        all_values: dict = lockdown.all_values
        logger.debug("Fetched %d keys from lockdown", len(all_values))

        return DeviceInfo(
            name=str(all_values.get("DeviceName", "")),
            product_type=str(all_values.get("ProductType", "")),
            ios_version=str(all_values.get("ProductVersion", "")),
            build_version=str(all_values.get("BuildVersion", "")),
            hardware_model=str(all_values.get("HardwareModel", "")),
            udid=str(all_values.get("UniqueDeviceID", "")),
            serial_number=str(all_values.get("SerialNumber", "")),
            cpu_architecture=str(all_values.get("CPUArchitecture", "")),
            device_color=str(all_values.get("DeviceColor", "")),
            device_class=str(all_values.get("DeviceClass", "")),
            model_number=str(all_values.get("ModelNumber", "")),
            region_info=str(all_values.get("RegionInfo", "")),
            sim_status=str(all_values.get("SIMStatus", "")),
            phone_number=str(all_values.get("PhoneNumber", "")),
            imei=str(all_values.get("InternationalMobileEquipmentIdentity", "")),
            meid=str(all_values.get("MobileEquipmentIdentifier", "")),
            bluetooth_address=str(all_values.get("BluetoothAddress", "")),
            wifi_address=str(all_values.get("WiFiAddress", "")),
            timezone=str(all_values.get("TimeZone", "")),
            password_protected=bool(all_values.get("PasswordProtected", False)),
            total_disk_capacity=int(all_values.get("TotalDiskCapacity", 0)),
            total_data_capacity=int(all_values.get("TotalDataCapacity", 0)),
            total_data_available=int(all_values.get("TotalDataAvailable", 0)),
        )

    def display(self, info: DeviceInfo) -> None:
        """DeviceInfo の内容を rich テーブルでコンソールに表示する。

        Args:
            info: 表示するデバイス情報
        """
        console = Console()

        table = Table(
            title="iPhone デバイス情報",
            show_header=True,
            header_style="bold cyan",
            border_style="blue",
            min_width=60,
        )
        table.add_column("項目", style="bold", min_width=24)
        table.add_column("値", min_width=32)

        rows: list[tuple[str, str]] = [
            ("デバイス名",         info.name),
            ("機種ID",             info.product_type),
            ("iOS バージョン",     info.ios_version),
            ("ビルド番号",         info.build_version),
            ("ハードウェアモデル", info.hardware_model),
            ("UDID",               info.udid),
            ("シリアル番号",       info.serial_number),
            ("CPU アーキテクチャ", info.cpu_architecture),
            ("カラー",             info.device_color),
            ("デバイスクラス",     info.device_class),
            ("モデル番号",         info.model_number),
            ("リージョン",         info.region_info),
            ("SIM ステータス",     info.sim_status),
            ("電話番号",           info.phone_number),
            ("IMEI",               info.imei),
            ("MEID",               info.meid),
            ("Bluetooth アドレス", info.bluetooth_address),
            ("Wi-Fi アドレス",     info.wifi_address),
            ("タイムゾーン",       info.timezone),
            ("パスコード設定",     str(info.password_protected)),
            ("ストレージ合計",     _bytes_to_gb(info.total_disk_capacity)),
            ("データ領域合計",     _bytes_to_gb(info.total_data_capacity)),
            ("データ残量",         _bytes_to_gb(info.total_data_available)),
        ]

        for label, value in rows:
            if value and value not in ("", "0", "0.00 GB", "False"):
                table.add_row(label, value)

        console.print(table)
