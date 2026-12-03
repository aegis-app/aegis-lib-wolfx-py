"""Wolfx の変換 (EEW の予報経路) (Node 版 aegis-lib-wolfx の convert の移植)。

📌 Wolfx `jma_eew` は緊急地震速報 (予報) の再配信で、`is_warn` が
警報への格上げを示す。同一視キーは P2P 556 の変換と完全に一致
させ、同じ EEW が経路によらずストア上で同一視されるようにする。
取得 (HTTP / WebSocket) は source / ws の領分で、ここは純粋な
変換だけを行う。

📌 Node 版との表現差: なし (出力に影響する JS の癖 — Number()
意味論・toFixed の丸め・Date の繰り越し解釈 — は共有基盤と
p2p_time で再現済み)。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from aegis_lib_core import depth_or_null, eew_base_key, num_or_null, rounded_coord_key

from .p2p_time import format_p2p_time, parse_p2p_time
from .types import EewAreaArrival, EewAreaScale, EewDraft

# 🚨 jma_eew は最新1件のみを保持するため、古い EEW を遅れて取り込まないよう、
# 発表からこの時間を過ぎたものは使わない (既定5分)
MAX_AGE_MS = 5 * 60 * 1000


@dataclass
class WolfxParseOptions:
    """変換のオプション (鮮度判定の基準時刻はテストで固定できる)。"""

    # 🔍 鮮度判定の基準時刻 (テスト用に差し替え可能)
    now: datetime | None = None
    # 🚨 発表からこの時間を過ぎた EEW は使わない (既定5分)
    max_age_ms: float | None = None


# ------------------------------------------
# 📳 震度文字列 → 数値コード
# ------------------------------------------
# 📳 Wolfx の震度は "5弱" のような弱/強表記。P2P の数値コードへ変換する。
# 不明な表記は P2P の不明センチネル (-1) にそろえる
_INTENSITY_CODES: dict[str, int] = {
    "1": 10,
    "2": 20,
    "3": 30,
    "4": 40,
    "5弱": 45,
    "5強": 50,
    "6弱": 55,
    "6強": 60,
    "7": 70,
    "5-": 45,
    "5+": 50,
    "6-": 55,
    "6+": 60,
}

_FULLWIDTH_DIGITS_RE = re.compile(r"[０-９]")


def wolfx_intensity_to_scale(v: object) -> int:
    """Wolfx の震度表記 (5弱など) を P2P の数値コードに変換する。"""
    if not isinstance(v, str):
        return -1
    # 📌 全角数字を半角へそろえる (電文由来の表記ゆれ対策)
    s = _FULLWIDTH_DIGITS_RE.sub(lambda m: chr(ord(m.group(0)) - 0xFEE0), v.strip())
    return _INTENSITY_CODES.get(s, -1)


# ------------------------------------------
# 📍 WarnArea の地域名 → 都道府県
# ------------------------------------------
# 📍 Wolfx の WarnArea は細分区域名 (Chiiki) だけを持つため、地域名の
# 接頭辞から都道府県を導出する。導出できない地域は対象にしない
_PREFECTURE_NAMES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県",
    "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
    "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]

# 📍 都道府県名で始まらない地域名の特例 (地方名・諸島名)
_SPECIAL_AREA_PREFS: list[tuple[str, str]] = [
    ("道南", "北海道"),
    ("道央", "北海道"),
    ("道北", "北海道"),
    ("道東", "北海道"),
    ("伊豆諸島", "東京都"),
    ("小笠原", "東京都"),
]


def _pref_of_area(chiiki: str) -> str | None:
    """地域名の先頭から都道府県を導き出す。"""
    for pref in _PREFECTURE_NAMES:
        if chiiki.startswith(pref):
            return pref
    for prefix, pref in _SPECIAL_AREA_PREFS:
        if chiiki.startswith(prefix):
            return pref
    return None


_HHMMSS_RE = re.compile(r"[0-9]{6}")


def _warn_area_arrival(origin_time: str, hhmmss: str) -> str | None:
    """WarnArea の Time ("HHMMSS"、不明は "//////") をフル表記へ変換する。

    日付は発生時刻の日を使い、発生時刻より前になる場合は1日進める。
    """
    if not _HHMMSS_RE.fullmatch(hhmmss):
        return None
    origin = parse_p2p_time(origin_time)
    if origin is None:
        return None
    date_part = origin_time[:10]
    candidate = f"{date_part} {hhmmss[0:2]}:{hhmmss[2:4]}:{hhmmss[4:6]}"
    candidate_date = parse_p2p_time(candidate)
    if candidate_date is None:
        return None
    if candidate_date >= origin:
        return candidate
    return format_p2p_time(candidate_date + timedelta(hours=24))


# ------------------------------------------
# 🔀 変換
# ------------------------------------------
def wolfx_eew_null_reason(
    data: object,
    options: WolfxParseOptions | None = None,
) -> str | None:
    """parse_wolfx_eew が None を返す理由。変換できる場合は None。

    理由は "not-object" | "training" | "bad-announced-time" |
    "stale" のいずれか (判断記録 37)。取得層が「正当な無ドラフト
    (訓練・古い報)」と「形式異常」を区別してログへ残すために使う。
    """
    if not isinstance(data, dict):
        return "not-object"
    d = data
    # 📌 訓練報は取り込まない (正当な無ドラフト)
    if d.get("isTraining") is True:
        return "training"
    announced = d.get("AnnouncedTime")
    announced_str = announced if isinstance(announced, str) else ""
    announced_date = parse_p2p_time(announced_str)
    # 🕐 発表時刻が読めないものは鮮度を担保できないため使わない (形式異常)
    if announced_date is None:
        return "bad-announced-time"
    now = options.now if options and options.now is not None else datetime.now(timezone.utc)
    max_age_ms = (
        options.max_age_ms if options and options.max_age_ms is not None else MAX_AGE_MS
    )
    if (now - announced_date).total_seconds() * 1000 > max_age_ms:
        return "stale"
    return None


def parse_wolfx_eew(
    data: object,
    options: WolfxParseOptions | None = None,
) -> EewDraft | None:
    """Wolfx の jma_eew JSON を共通フォーマットの EEW 下書きへ変換する。

    使えない場合は None。key / base_key は P2P 556 の変換と完全に
    同じ規則で生成し、P2P 経由の同じ EEW とストア上で同一視される
    ようにする。
    """
    if wolfx_eew_null_reason(data, options) is not None:
        return None
    d = data  # wolfx_eew_null_reason が dict であることを保証済み
    assert isinstance(d, dict)
    announced_raw = d.get("AnnouncedTime")
    announced = announced_raw if isinstance(announced_raw, str) else ""

    cancel = d.get("isCancel") is True
    hypo_raw = d.get("Hypocenter")
    hypo_name = (
        hypo_raw if isinstance(hypo_raw, str) and hypo_raw.strip() != "" else "不明"
    )
    origin_raw = d.get("OriginTime")
    origin_time = (
        origin_raw if isinstance(origin_raw, str) and origin_raw != "" else announced
    )
    lat = num_or_null(d.get("Latitude"))
    lon = num_or_null(d.get("Longitude"))
    lat_ok = lat if lat is not None and -90 <= lat <= 90 else None
    lon_ok = lon if lon is not None and -180 <= lon <= 180 else None
    # 📌 Wolfx の Magnitude は未知値の互換値として 0 が入るため、0 は不明として None にする
    mag_raw = num_or_null(d.get("Magnitude"))
    est_magnitude = mag_raw if mag_raw is not None and mag_raw > 0 else None

    prefs: list[str] = []
    area_arrivals: list[EewAreaArrival] = []
    area_scales: list[EewAreaScale] = []
    warn_area = d.get("WarnArea")
    for a in warn_area if isinstance(warn_area, list) else []:
        chiiki_raw = a.get("Chiiki") if isinstance(a, dict) else None
        chiiki = chiiki_raw if isinstance(chiiki_raw, str) else ""
        if not chiiki:
            continue
        pref = _pref_of_area(chiiki)
        if pref is None:
            continue  # 都道府県を導出できない地域は対象にしない
        if pref not in prefs and len(prefs) < 6:
            prefs.append(pref)
        scale = wolfx_intensity_to_scale(a.get("Shindo1") if isinstance(a, dict) else None)
        # 📳 上限 (scaleTo) は Wolfx 由来では持たない: Shindo2 は上限としての
        # 意味論が確定しておらず、無理に作らない
        if scale > 0:
            area_scales.append(
                EewAreaScale(pref=pref, name=chiiki, scale=scale, scale_to=None)
            )
        time_raw = a.get("Time") if isinstance(a, dict) else None
        if isinstance(time_raw, str):
            arrival_time = _warn_area_arrival(origin_time, time_raw)
            if arrival_time:
                area_arrivals.append(EewAreaArrival(pref=pref, arrival_time=arrival_time))

    serial_raw = num_or_null(d.get("Serial"))
    event_id_raw = d.get("EventID")
    if isinstance(event_id_raw, str) and event_id_raw != "":
        event_id: str | None = event_id_raw
    elif isinstance(event_id_raw, (int, float)) and not isinstance(event_id_raw, bool):
        # 📌 JS の String(number) と揃える (整数値は小数点なしで文字列化)
        event_id = (
            str(int(event_id_raw))
            if float(event_id_raw).is_integer()
            else repr(float(event_id_raw))
        )
    else:
        event_id = None
    # 📌 同一視キーは P2P 556 と同じ規則 (JMA イベント ID 優先)
    coord_key = rounded_coord_key(lat_ok, lon_ok)
    base_key = eew_base_key(event_id, origin_time, coord_key, hypo_name)
    return EewDraft(
        kind="eew",
        key=base_key + ("-cancel" if cancel else ""),
        base_key=base_key,
        time=announced,
        # 🕐 発表時刻の明示フィールド (判断記録 25)。time と同値
        announced_time=announced,
        origin_time=origin_time,
        cancel=cancel,
        # 🌤️ jma_eew は予報の再配信で、isWarn=true のとき警報に格上げされている
        is_warn=d.get("isWarn") is True,
        # 📌 最終報フラグ (クライアントが「最終報」表示に使う)
        is_final=d.get("isFinal") is True,
        serial=int(math.trunc(serial_raw)) if serial_raw is not None else None,
        event_id=event_id,
        is_assumption=d.get("isAssumption") is True,
        hypocenter=hypo_name,
        est_scale=wolfx_intensity_to_scale(d.get("MaxIntensity")),
        est_magnitude=est_magnitude,
        prefs=prefs,
        lat=lat_ok,
        lon=lon_ok,
        depth_km=depth_or_null(d.get("Depth")),
        area_arrivals=area_arrivals,
        area_scales=area_scales,
    )
