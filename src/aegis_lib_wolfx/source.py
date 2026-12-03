"""Wolfx Open API の取り込み (EEW の HTTP フォールバック) (Python 版)。

📌 Wolfx `jma_eew` は緊急地震速報（予報）の再配信で、WebSocket
経路 (ws) が本線。こちらは WS 切断中のみハブが使う HTTP
フォールバックで、変換は convert を WS 経路と共用する。
API: https://api.wolfx.jp/jma_eew.json (最新1件のみ)

📌 Node 版との作法の揃え方: リトライつき取得は Node 版では P2P
経路と共用 (fetchJsonWithRetry) だが、正の置き場は
aegis-lib-p2p のため、本パッケージでは同じ作法の複製を内部に
持つ (作法を変えるときは両方をそろえること)。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from aegis_lib_core import USER_AGENT

from .convert import WolfxParseOptions, parse_wolfx_eew
from .types import EewDraft

# 🌐 Wolfx EEW (HTTP) の URL
WOLFX_EEW_URL = "https://api.wolfx.jp/jma_eew.json"


# ------------------------------------------
# 🔄 取得 (リトライつき)
# ------------------------------------------
@dataclass
class WolfxFetchOptions:
    """リトライつき取得のオプション (Node 版 WolfxFetchOptions 相当)。"""

    # ⏳ リトライ間隔 (ms)。要素数が試行回数-1 になる
    delays_ms: list[float] = field(default_factory=lambda: [1000, 3000])
    # ⏱️ 1回あたりのタイムアウト (ms)
    timeout_ms: float = 15000


class HttpError(Exception):
    """HTTP ステータス由来の失敗。4xx か 5xx かでリトライ可否を判定する。"""

    def __init__(self, status: int, url: str) -> None:
        super().__init__(f"HTTP {status} ({url})")
        self.status = status
        self.url = url


# 🔄 1回だけ JSON を取得する処理の差し替え口 (テスト用)
FetchJsonOnce = Callable[[str, float], object]


def _fetch_json_once(url: str, timeout_ms: float) -> object:
    """urllib で JSON を1回取得する。HTTP エラーは HttpError。"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout_ms / 1000) as res:
            body: bytes = res.read()
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, url) from e
    return json.loads(body.decode("utf-8"))


def fetch_json_with_retry(
    url: str,
    options: WolfxFetchOptions | None = None,
    *,
    fetch_once: FetchJsonOnce | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> object:
    """リトライつきで JSON を取得する (Node 版 fetchJsonWithRetry と同じ作法)。

    ⏳ リトライ規則: ネットワークエラーと HTTP 5xx のみ最大3回
    (初回+リトライ2回、待機 1秒→3秒)、4xx は即失敗。
    """
    opts = options if options is not None else WolfxFetchOptions()
    once = fetch_once if fetch_once is not None else _fetch_json_once
    delays = opts.delays_ms
    last_error: BaseException | None = None
    for attempt in range(len(delays) + 1):
        try:
            return once(url, opts.timeout_ms)
        except HttpError as e:
            # ⏳ 4xx は即失敗。それ以外 (ネットワークエラー・5xx) はリトライする
            if e.status < 500:
                raise
            last_error = e
        except Exception as e:  # noqa: BLE001 (Node 版も全例外をリトライ対象にする)
            last_error = e
        if attempt < len(delays):
            sleep(delays[attempt] / 1000)
    assert last_error is not None
    raise last_error


def fetch_wolfx_eew_json(
    *,
    fetch_once: FetchJsonOnce | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> object:
    """jma_eew.json の生 JSON を取得する。

    リトライ作法は P2P と同じだが、タイムアウトは補完経路のため
    短めの10秒にする (Bot と同じ)。
    """
    return fetch_json_with_retry(
        WOLFX_EEW_URL,
        WolfxFetchOptions(timeout_ms=10000),
        fetch_once=fetch_once,
        sleep=sleep,
    )


def fetch_wolfx_eew(
    options: WolfxParseOptions | None = None,
    *,
    fetch_once: FetchJsonOnce | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> EewDraft | None:
    """Wolfx から最新の EEW を取得する。

    訓練・鮮度切れ等で使えない場合は None を返し、取得自体が
    失敗した場合は例外を投げる。
    📌 HTTP 経路の None は「現在 EEW が無い」という定常状態その
    もので、形式異常と区別できない。そのため WS 経路 (メッセー
    ジが EEW の存在を主張する) と違い、ここでは理由をログに
    残さない (判断記録 37)。
    """
    return parse_wolfx_eew(fetch_wolfx_eew_json(fetch_once=fetch_once, sleep=sleep), options)
