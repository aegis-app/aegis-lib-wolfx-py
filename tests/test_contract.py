"""契約テスト: Node 版 aegis-lib-wolfx との出力一致 (言語間契約)。

tests/fixtures/expected/ は Node 版 (dist ビルド) の変換器を実
フィクスチャへ通して得た出力そのもの。Python 版の出力
(to_dict() の辞書) がこれと完全一致することを固定する。
期待値の再生成は Node 版リポジトリで変換器をビルドし、
parseWolfxEew の戻り値を JSON 化する (手順は README 参照)。

📌 基準時刻 (now) は Node 版テストと同じ固定値を使う:
- ishigaki / warn: 2026/11/22 17:44:00
- kumamoto: 2026/11/19 02:24:00
- kumamoto-final: 2026/11/26 08:58:00
"""

import json
import unittest
from pathlib import Path

import _bootstrap  # noqa: F401
from aegis_lib_wolfx import WolfxParseOptions, parse_p2p_time, parse_wolfx_eew

FIXTURES = Path(__file__).parent / "fixtures"
WOLFX = FIXTURES / "wolfx"
EXPECTED = FIXTURES / "expected"

CASES = [
    ("wolfx-eew-ishigaki.json", "ishigaki.json", "2026/11/22 17:44:00"),
    ("wolfx-eew-warn.json", "warn.json", "2026/11/22 17:44:00"),
    ("wolfx-eew-kumamoto.json", "kumamoto.json", "2026/11/19 02:24:00"),
    ("wolfx-eew-kumamoto-20261126-final.json", "kumamoto-final.json", "2026/11/26 08:58:00"),
]


def load(base: Path, name: str):
    return json.loads((base / name).read_text(encoding="utf-8"))


class NodeContractTest(unittest.TestCase):
    def test_全フィクスチャの変換結果が_node版と完全一致する(self):
        for src, expected_name, now_str in CASES:
            with self.subTest(fixture=src):
                draft = parse_wolfx_eew(
                    load(WOLFX, src),
                    WolfxParseOptions(now=parse_p2p_time(now_str)),
                )
                self.assertIsNotNone(draft)
                assert draft is not None
                self.assertEqual(draft.to_dict(), load(EXPECTED, expected_name))


if __name__ == "__main__":
    unittest.main()
