"""テスト: Wolfx の変換 (EEW の予報経路) (Node 版 convert.test の鏡像)。

📌 鮮度判定は発表時刻からの経過で決まるため、基準時刻 (now) は
フィクスチャの発表時刻に合わせて固定値を渡す (実時計に依存しない)。
"""

import json
import unittest
from pathlib import Path

import _bootstrap  # noqa: F401
from aegis_lib_wolfx import (
    WolfxParseOptions,
    parse_p2p_time,
    parse_wolfx_eew,
    wolfx_intensity_to_scale,
)

FIXTURES = Path(__file__).parent / "fixtures" / "wolfx"


def fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class IntensityConversionTest(unittest.TestCase):
    def test_wolfxの震度表記を_p2pコードへ変換する(self):
        self.assertEqual(wolfx_intensity_to_scale("1"), 10)
        self.assertEqual(wolfx_intensity_to_scale("5弱"), 45)
        self.assertEqual(wolfx_intensity_to_scale("5強"), 50)
        self.assertEqual(wolfx_intensity_to_scale("6弱"), 55)
        self.assertEqual(wolfx_intensity_to_scale("7"), 70)
        self.assertEqual(wolfx_intensity_to_scale("不明"), -1)
        self.assertEqual(wolfx_intensity_to_scale(None), -1)


class WolfxEewConversionTest(unittest.TestCase):
    def test_実フィクスチャ石垣を変換し_serial_eventid_iswarnを保つ(self):
        now = parse_p2p_time("2026/11/22 17:44:00")
        eew = parse_wolfx_eew(fixture("wolfx-eew-ishigaki.json"), WolfxParseOptions(now=now))
        self.assertIsNotNone(eew)
        assert eew is not None
        self.assertFalse(eew.is_warn)
        self.assertEqual(eew.serial, 4)
        self.assertEqual(eew.event_id, "20261122174303")
        self.assertEqual(eew.est_scale, 10)
        self.assertEqual(eew.hypocenter, "石垣島近海")
        self.assertEqual(eew.base_key, "eew-id:20261122174303")

    def test_警報報は区域ごとの震度と到達予想を持つ(self):
        now = parse_p2p_time("2026/11/22 17:44:00")
        eew = parse_wolfx_eew(fixture("wolfx-eew-warn.json"), WolfxParseOptions(now=now))
        self.assertIsNotNone(eew)
        assert eew is not None
        self.assertTrue(eew.is_warn)
        self.assertEqual(eew.est_scale, 30)
        self.assertEqual(eew.prefs, ["沖縄県"])
        self.assertTrue(
            any(a.name == "沖縄県八重山地方" and a.scale == 30 for a in eew.area_scales)
        )
        self.assertTrue(
            any(
                a.pref == "沖縄県" and a.arrival_time == "2026/11/22 17:44:10"
                for a in eew.area_arrivals
            )
        )

    def test_5分超の古い報と訓練報は使わない(self):
        stale = parse_p2p_time("2026/11/22 17:50:00")
        self.assertIsNone(
            parse_wolfx_eew(fixture("wolfx-eew-ishigaki.json"), WolfxParseOptions(now=stale))
        )
        training = {**fixture("wolfx-eew-ishigaki.json"), "isTraining": True}
        now = parse_p2p_time("2026/11/22 17:44:00")
        self.assertIsNone(parse_wolfx_eew(training, WolfxParseOptions(now=now)))

    def test_isfinalを保ち_wolfxの区域震度は_scaletoを持たない(self):
        now = parse_p2p_time("2026/11/22 17:44:00")
        eew = parse_wolfx_eew(fixture("wolfx-eew-ishigaki.json"), WolfxParseOptions(now=now))
        self.assertIsNotNone(eew)
        assert eew is not None
        self.assertTrue(eew.is_final)  # 📌 フィクスチャは isFinal=true の実電文
        warn = parse_wolfx_eew(fixture("wolfx-eew-warn.json"), WolfxParseOptions(now=now))
        self.assertIsNotNone(warn)
        assert warn is not None
        self.assertFalse(warn.is_final)
        # 📌 Wolfx 由来の area_scales は上限の概念を持たないため scale_to は None
        self.assertTrue(len(warn.area_scales) > 0)
        self.assertTrue(all(a.scale_to is None for a in warn.area_scales))
        km = parse_wolfx_eew(
            fixture("wolfx-eew-kumamoto.json"),
            WolfxParseOptions(now=parse_p2p_time("2026/11/19 02:24:00")),
        )
        self.assertIsNotNone(km)
        assert km is not None
        self.assertFalse(km.is_final)  # 📌 isFinal キーが無い電文は False

    def test_warnareaの無い最終報は地域情報が空で変換できる(self):
        # 📌 2026-11-26 朝の実イベント (熊本県天草・芦北地方 M2.9) の
        # 最終報そのもの。Wolfx の最終報は WarnArea を含まないため、
        # 変換結果の地域情報は空になる (Node 版の同名テストと鏡像)
        now = parse_p2p_time("2026/11/26 08:58:00")
        eew = parse_wolfx_eew(
            fixture("wolfx-eew-kumamoto-20261126-final.json"), WolfxParseOptions(now=now)
        )
        self.assertIsNotNone(eew)
        assert eew is not None
        self.assertTrue(eew.is_final)
        self.assertEqual(eew.serial, 4)
        self.assertEqual(eew.event_id, "20261126085642")
        self.assertEqual(eew.area_scales, [])
        self.assertEqual(eew.area_arrivals, [])
        self.assertEqual(eew.prefs, [])


class CrossRouteIdentityTest(unittest.TestCase):
    def test_同じeewは_p2p556経路と同じ_basekey_推定震度になる(self):
        # 📌 期待値は P2P 側の出力 (ハブの tests/fixtures/p2p-556.json
        # の serial 1 件に対する実測値: baseKey
        # "eew-id:20261119022225" / estScale 45)。Node 版の同名
        # テストと同じ固定値で経路間同一性を固定する
        now = parse_p2p_time("2026/11/19 02:24:00")
        from_wolfx = parse_wolfx_eew(
            fixture("wolfx-eew-kumamoto.json"), WolfxParseOptions(now=now)
        )
        self.assertIsNotNone(from_wolfx)
        assert from_wolfx is not None
        self.assertEqual(from_wolfx.base_key, "eew-id:20261119022225")
        self.assertEqual(from_wolfx.est_scale, 45)
        self.assertFalse(from_wolfx.is_warn)  # Wolfx 側は予報として届いた時点の状態


if __name__ == "__main__":
    unittest.main()
