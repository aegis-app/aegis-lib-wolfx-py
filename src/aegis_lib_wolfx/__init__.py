"""aegis-lib-wolfx (Python 版): 緊急地震速報 (予報) の Wolfx 経路の取り込みライブラリ。

Node 版 aegis-lib-wolfx の Python 移植。公開 API は Node 版の
index.ts (types / convert / source / ws / p2p-time の全公開) と
揃え、同一フィクスチャに対する出力の一致を契約テストで固定
している。WebSocket は接続自体ではなくメッセージ処理
(WolfxMessageHandler) として提供する。
"""

from .convert import (
    WolfxParseOptions,
    parse_wolfx_eew,
    wolfx_eew_null_reason,
    wolfx_intensity_to_scale,
)
from .p2p_time import format_p2p_time, parse_p2p_time
from .source import (
    WOLFX_EEW_URL,
    HttpError,
    WolfxFetchOptions,
    fetch_json_with_retry,
    fetch_wolfx_eew,
    fetch_wolfx_eew_json,
)
from .types import EewAreaArrival, EewAreaScale, EewDraft, EewEvent
from .ws import WOLFX_WS_URL, WolfxMessageHandler

__all__ = [
    "WOLFX_EEW_URL",
    "WOLFX_WS_URL",
    "EewAreaArrival",
    "EewAreaScale",
    "EewDraft",
    "EewEvent",
    "HttpError",
    "WolfxFetchOptions",
    "WolfxMessageHandler",
    "WolfxParseOptions",
    "fetch_json_with_retry",
    "fetch_wolfx_eew",
    "fetch_wolfx_eew_json",
    "format_p2p_time",
    "parse_p2p_time",
    "parse_wolfx_eew",
    "wolfx_eew_null_reason",
    "wolfx_intensity_to_scale",
]

__version__ = "0.1.1"
