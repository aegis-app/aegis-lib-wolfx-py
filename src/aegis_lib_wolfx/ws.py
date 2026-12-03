"""Wolfx WebSocket のメッセージ処理 (EEW のプッシュ受信) (Python 版)。

📌 Node 版 aegis-lib-wolfx の ws.ts (WolfxWsClient) のうち、
メッセージの解釈・変換・無ドラフトのログ切り分けを移植した
もの。Python 版では WebSocket 接続そのもの (再接続・死活監視を
含む) は組み込み側の責務とし、本モジュールは「1メッセージを
受けて EEW を取り出す」処理だけを担う (変換規則は Node 版と
同一)。

API: wss://ws-api.wolfx.jp/jma_eew (サーバーは毎分
type:"heartbeat" を送る。対象は type:"jma_eew" のみ)
"""

from __future__ import annotations

import json
from typing import Callable

from .convert import WolfxParseOptions, parse_wolfx_eew, wolfx_eew_null_reason
from .types import EewDraft

# 🌐 Wolfx EEW WebSocket の URL (接続は組み込み側の責務)
WOLFX_WS_URL = "wss://ws-api.wolfx.jp/jma_eew"


class WolfxMessageHandler:
    """Wolfx WebSocket の受信メッセージを処理するハンドラ。

    Node 版 WolfxWsClient の handleMessage と同じ作法:
    - 全メッセージで on_activity を呼ぶ (死活の証跡)
    - JSON でないメッセージ・jma_eew 以外は読み捨てる
    - 変換できた EEW は on_eew へ渡す (on_eew の例外は握って
      WARN ログに残す)
    - 無ドラフトは理由を切り分けてログへ残す (判断記録 37):
      訓練報・古い報は正当な無ドラフトとして log (INFO)、
      それ以外 (発表時刻が読めない等の形式異常) は warn (WARN)
    """

    def __init__(
        self,
        *,
        on_eew: Callable[[EewDraft], None],
        on_activity: Callable[[], None] | None = None,
        log: Callable[[str], None] | None = None,
        warn: Callable[[str], None] | None = None,
        parse_options: WolfxParseOptions | None = None,
    ) -> None:
        self._on_eew = on_eew
        self._on_activity = on_activity
        self._log = log if log is not None else (lambda _msg: None)
        self._warn = warn if warn is not None else (lambda _msg: None)
        self._parse_options = parse_options

    def handle_message(self, data: object) -> EewDraft | None:
        """受信メッセージを処理する。変換できた EEW を返す (それ以外は None)。"""
        # 📌 heartbeat を含む全メッセージを死活の証跡にする
        if self._on_activity is not None:
            self._on_activity()
        if isinstance(data, (bytes, bytearray)):
            text = bytes(data).decode("utf-8", errors="replace")
        elif isinstance(data, str):
            text = data
        else:
            text = str(data)
        try:
            parsed = json.loads(text)
        except ValueError:
            return None  # JSON でないメッセージは対象外として読み捨てる
        if not isinstance(parsed, dict):
            return None
        # 📌 heartbeat / pong など jma_eew 以外は無視する
        if parsed.get("type") != "jma_eew":
            return None
        # 🔀 変換規則 (訓練除外・鮮度5分・同一視キー) は HTTP 経路と同一のものを使う
        eew = parse_wolfx_eew(parsed, self._parse_options)
        if eew is None:
            # 🛡️ 無ドラフトを無言で捨てない (判断記録 37)
            reason = wolfx_eew_null_reason(parsed, self._parse_options)
            if reason == "training":
                self._log("Wolfx の EEW は訓練報のため取り込みませんでした")
            elif reason == "stale":
                self._log("Wolfx の EEW は発表から時間が経っているため取り込みませんでした")
            else:
                self._warn(f"Wolfx の EEW を変換できませんでした (理由: {reason if reason else '不明'})")
            return None
        try:
            self._on_eew(eew)
        except Exception as err:  # noqa: BLE001 (Node 版も受け渡し側の例外を握って WARN に残す)
            self._warn(f"Wolfx WebSocket で受信した EEW の取り込みに失敗しました: {err}")
        return eew
