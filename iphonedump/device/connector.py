"""
iphonedump/device/connector.py
USB / Wi-Fi でiPhoneに接続し DeviceConnection を返すモジュール。
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from pymobiledevice3.lockdown import LockdownClient, create_using_usbmux
from pymobiledevice3.usbmux import select_devices_by_connection_type

logger = logging.getLogger(__name__)

# 接続タイプ定数
CONNECTION_USB = "USB"
CONNECTION_NETWORK = "Network"


class IphoneDumpError(Exception):
    """iphonedump パッケージ共通の基底例外クラス。"""


class DeviceNotFoundError(IphoneDumpError):
    """接続可能なiPhoneデバイスが見つからない場合に送出される例外。"""


class ConnectionError(IphoneDumpError):
    """デバイスへの接続・ペアリングに失敗した場合に送出される例外。"""


@dataclass(slots=True)
class DeviceConnection:
    """iPhoneとの接続情報を保持するデータクラス。

    Attributes:
        udid: デバイスのUnique Device Identifier
        connection_type: 接続方式 ("USB" または "Network")
        lockdown: ペアリング済みの LockdownClient インスタンス
    """

    udid: str
    connection_type: str
    lockdown: LockdownClient


class DeviceConnector:
    """iPhoneへの接続を管理するクラス。

    USB接続を優先し、``prefer_wifi=True`` の場合はNetwork接続を優先する。
    優先接続が見つからない場合は、もう一方の接続タイプにフォールバックする。
    """

    async def connect(self, prefer_wifi: bool = False) -> DeviceConnection:
        """iPhoneに接続して DeviceConnection を返す。

        Args:
            prefer_wifi: ``True`` の場合はNetwork(Wi-Fi)接続を優先する。
                         見つからなければUSB接続にフォールバックする。

        Returns:
            接続が確立された DeviceConnection インスタンス。

        Raises:
            DeviceNotFoundError: どの接続タイプでもデバイスが見つからない場合。
            ConnectionError: LockdownClient の作成に失敗した場合。
        """
        primary   = CONNECTION_NETWORK if prefer_wifi else CONNECTION_USB
        secondary = CONNECTION_USB if prefer_wifi else CONNECTION_NETWORK

        logger.debug("Searching for devices via %s...", primary)
        devices = await select_devices_by_connection_type(connection_type=primary)

        if not devices:
            logger.info(
                "No devices found via %s, falling back to %s", primary, secondary
            )
            devices = await select_devices_by_connection_type(connection_type=secondary)

        if not devices:
            raise DeviceNotFoundError(
                f"No iPhone found. Tried {primary} and {secondary}.\n"
                "  - Make sure iPhone is connected and you tapped 'Trust'.\n"
                "  - For Wi-Fi: iPhone and PC must be on the same network."
            )

        device = devices[0]
        udid = device.serial
        conn_type = device.connection_type
        logger.debug("Found device UDID=%s via %s", udid, conn_type)

        try:
            lockdown = await create_using_usbmux(serial=udid)
        except Exception as exc:
            raise ConnectionError(
                f"Failed to pair with device {udid}: {exc}"
            ) from exc

        logger.info("Connected to %s via %s", udid, conn_type)
        return DeviceConnection(udid=udid, connection_type=conn_type, lockdown=lockdown)
