"""テスト: Wolfx WebSocket メッセージハンドラ (Node 版 ws.test の鏡像)。

📌 Python 版は接続 (再接続・死活監視) を持たず、メッセージ処理
だけを担うため、Node 版テストのうち変換・振り分け・無ドラフト
のログ切り分けを検証する。再接続と死活監視のテストは Node 版
(WolfxWsClient) 側にのみある。
"""

import json
import unittest
from pathlib import Path

import _bootstrap  # noqa: F401
from aegis_lib_wolfx import (
    WolfxMessageHandler,
    WolfxParseOptions,
    parse_p2p_time,
)

FIXTURES = Path(__file__).parent / "fixtures" / "wolfx"

# 📌 フィクスチャの発表時刻 (2026/11/19 02:23 JST) に鮮度判定の基準を合わせる
FIXTURE_NOW = parse_p2p_time("2026/11/19 02:24:00")


def fixture_json(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_handler(**kwargs):
    received: list = []
    handler = WolfxMessageHandler(
        on_eew=received.append,
        parse_options=WolfxParseOptions(now=FIXTURE_NOW),
        **kwargs,
    )
    return handler, received


class WolfxMessageHandlerTest(unittest.TestCase):
    def test_jma_eewが変換されて渡され_heartbeatは死活だけに効く(self):
        activities: list = []
        handler, received = make_handler(on_activity=lambda: activities.append(1))

        self.assertIsNone(handler.handle_message(json.dumps({"type": "heartbeat"})))
        self.assertEqual(len(received), 0)
        self.assertEqual(len(activities), 1)

        eew_json = {**fixture_json("wolfx-eew-kumamoto.json"), "type": "jma_eew"}
        result = handler.handle_message(json.dumps(eew_json))
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0].kind, "eew")
        self.assertIs(result, received[0])

    def test_jsonでないメッセージと_jma_eew以外は読み捨てる(self):
        handler, received = make_handler()
        self.assertIsNone(handler.handle_message("not json"))
        self.assertIsNone(handler.handle_message(json.dumps({"type": "pong"})))
        self.assertIsNone(handler.handle_message(json.dumps([1, 2, 3])))
        self.assertEqual(received, [])

    def test_無ドラフトの理由を切り分けてログに残す_判断記録37(self):
        logs: list[str] = []
        warnings: list[str] = []
        handler, received = make_handler(log=logs.append, warn=warnings.append)

        # 📌 訓練報は正当な無ドラフトとして INFO ログに残す (WARN にはしない)
        training = {**fixture_json("wolfx-eew-kumamoto.json"), "type": "jma_eew", "isTraining": True}
        self.assertIsNone(handler.handle_message(json.dumps(training)))
        self.assertEqual(len(received), 0)
        self.assertEqual(len([m for m in logs if "訓練報" in m]), 1)
        self.assertEqual(warnings, [])

        # 📌 発表時刻が読めない EEW は形式異常として WARN に残す
        broken = {**fixture_json("wolfx-eew-kumamoto.json"), "type": "jma_eew", "AnnouncedTime": "not-a-time"}
        self.assertIsNone(handler.handle_message(json.dumps(broken)))
        self.assertEqual(len(received), 0)
        self.assertEqual(len([m for m in warnings if "変換できませんでした" in m]), 1)

    def test_古い報は_infoログに残す(self):
        logs: list[str] = []
        warnings: list[str] = []
        received: list = []
        handler = WolfxMessageHandler(
            on_eew=received.append,
            # 📌 フィクスチャの発表 (02:23) から6分後を基準にすると stale
            parse_options=WolfxParseOptions(now=parse_p2p_time("2026/11/19 02:30:00")),
            log=logs.append,
            warn=warnings.append,
        )
        eew_json = {**fixture_json("wolfx-eew-kumamoto.json"), "type": "jma_eew"}
        self.assertIsNone(handler.handle_message(json.dumps(eew_json)))
        self.assertEqual(received, [])
        self.assertEqual(len([m for m in logs if "時間が経っている" in m]), 1)
        self.assertEqual(warnings, [])

    def test_oneewの例外は握って_warnに残す(self):
        warnings: list[str] = []

        def boom(_eew):
            raise RuntimeError("取り込み側の失敗")

        handler = WolfxMessageHandler(
            on_eew=boom,
            parse_options=WolfxParseOptions(now=FIXTURE_NOW),
            warn=warnings.append,
        )
        eew_json = {**fixture_json("wolfx-eew-kumamoto.json"), "type": "jma_eew"}
        result = handler.handle_message(json.dumps(eew_json))
        self.assertIsNotNone(result)
        self.assertEqual(len([m for m in warnings if "取り込みに失敗しました" in m]), 1)


if __name__ == "__main__":
    unittest.main()
