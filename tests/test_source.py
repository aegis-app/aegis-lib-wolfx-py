"""テスト: Wolfx HTTP フォールバック (取得の差し替え)。

📌 取得処理 (fetch_once) と待機 (sleep) を差し替えて、取得→変換
の配線、HTTP 経路の None の作法 (訓練報は例外でなく None)、
リトライ規則 (4xx は即失敗、5xx はリトライ) を固定する。
"""

import json
import unittest
from pathlib import Path

import _bootstrap  # noqa: F401
from aegis_lib_wolfx import (
    HttpError,
    WolfxParseOptions,
    fetch_wolfx_eew,
    parse_p2p_time,
)

FIXTURES = Path(__file__).parent / "fixtures" / "wolfx"
NOW = parse_p2p_time("2026/11/19 02:24:00")


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class WolfxHttpTest(unittest.TestCase):
    def test_取得した_jma_eewが変換されて返る(self):
        calls: list[str] = []

        def fetch_once(url: str, timeout_ms: float):
            calls.append(url)
            # 📌 補完経路のためタイムアウトは短めの10秒
            self.assertEqual(timeout_ms, 10000)
            return fixture("wolfx-eew-kumamoto.json")

        eew = fetch_wolfx_eew(WolfxParseOptions(now=NOW), fetch_once=fetch_once)
        self.assertIsNotNone(eew)
        assert eew is not None
        self.assertEqual(eew.base_key, "eew-id:20261119022225")
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].endswith("jma_eew.json"))

    def test_訓練報は例外でなく_none_定常状態として扱う(self):
        def fetch_once(url: str, timeout_ms: float):
            return {**fixture("wolfx-eew-kumamoto.json"), "isTraining": True}

        self.assertIsNone(fetch_wolfx_eew(WolfxParseOptions(now=NOW), fetch_once=fetch_once))

    def test_4xxはリトライせず即失敗する(self):
        calls: list[str] = []

        def fetch_once(url: str, timeout_ms: float):
            calls.append(url)
            raise HttpError(404, url)

        with self.assertRaises(HttpError) as ctx:
            fetch_wolfx_eew(WolfxParseOptions(now=NOW), fetch_once=fetch_once, sleep=lambda _s: None)
        self.assertEqual(ctx.exception.status, 404)
        self.assertEqual(len(calls), 1)

    def test_5xxはリトライして回復すれば返る(self):
        calls: list[str] = []
        sleeps: list[float] = []

        def fetch_once(url: str, timeout_ms: float):
            calls.append(url)
            if len(calls) == 1:
                raise HttpError(503, url)
            return fixture("wolfx-eew-kumamoto.json")

        eew = fetch_wolfx_eew(
            WolfxParseOptions(now=NOW),
            fetch_once=fetch_once,
            sleep=sleeps.append,
        )
        self.assertIsNotNone(eew)
        self.assertEqual(len(calls), 2)
        # 📌 初回の待機は1秒 (1000ms)
        self.assertEqual(sleeps, [1.0])


if __name__ == "__main__":
    unittest.main()
