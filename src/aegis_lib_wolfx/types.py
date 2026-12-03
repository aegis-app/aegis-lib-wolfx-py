"""緊急地震速報 (EEW) のイベント型 (Node 版 aegis-lib-wolfx の types の Python 版)。

📌 EEW は P2P 556 / DMDSS / Wolfx の3経路が同じ形を出すため、
フィールド名・規則は Node 版と同一に保ち、`to_dict()` は Node 版
のオブジェクトと同じ camelCase のフィールド名で辞書を返す
(言語間契約。tests/test_contract.py で Node 版の出力と一致する
ことを固定している)。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class EewAreaArrival:
    """都道府県ごとの主要動到達予想時刻 (発表値)。"""

    pref: str
    # 🕐 到達予想時刻 (P2P 表記)
    arrival_time: str

    def to_dict(self) -> dict:
        return {"pref": self.pref, "arrivalTime": self.arrival_time}


@dataclass
class EewAreaScale:
    """細分区域ごとの予想震度。

    scale は下限値。scale_to は上限値で、99 は「〜程度以上」。
    lg_from / lg_to は区域ごとの予想長周期地震動階級 (1〜4) で
    DMDSS 由来の区域だけが持つ。Wolfx 由来では常に欠落 (None)
    のため、to_dict では None の間はキー自体を出さない (Node 版
    の Wolfx 下書きがキーを持たないことと揃える)。
    """

    pref: str
    name: str
    scale: int
    scale_to: int | None
    lg_from: int | None = None
    lg_to: int | None = None

    def to_dict(self) -> dict:
        d: dict = {
            "pref": self.pref,
            "name": self.name,
            "scale": self.scale,
            "scaleTo": self.scale_to,
        }
        if self.lg_from is not None:
            d["lgFrom"] = self.lg_from
        if self.lg_to is not None:
            d["lgTo"] = self.lg_to
        return d


@dataclass
class EewDraft:
    """EEW イベントの下書き (封筒の id / source / sources /
    received_at / updated_at を除いたもの。Node 版 EewDraft 相当)。
    """

    kind: Literal["eew"]
    # 🌍 同一視キー (取消時は base_key + "-cancel")
    key: str
    # 🌍 イベント同一性キー (取消でも変わらない)
    base_key: str
    # 🕐 発表時刻 (P2P 表記)。announced_time と同値の従来フィールド
    time: str
    # 🕐 発表時刻 (P2P 表記)。time と常に同値 (判断記録 25)
    announced_time: str
    # 🕐 発生時刻 (P2P 表記)
    origin_time: str
    cancel: bool
    # ⚠️ 警報かどうか
    is_warn: bool
    # 📌 最終報かどうか (Wolfx の isFinal)。P2P 556 由来は常に False
    is_final: bool
    # 📌 報番号 (Wolfx Serial / P2P 556 issue.serial)。取れない場合は None
    serial: int | None
    # 📌 イベント ID (Wolfx EventID / P2P 556 issue.eventId)。取れない場合は None
    event_id: str | None
    # 🌍 仮定震源要素かどうか
    is_assumption: bool
    hypocenter: str
    # 📳 推定最大震度コード。-1 は不明
    est_scale: int
    est_magnitude: float | None
    # 🔁 対象の都道府県 (重複なし、最大6件)
    prefs: list[str]
    lat: float | None
    lon: float | None
    depth_km: float | None
    # 🕐 都道府県ごとの主要動到達予想時刻 (発表値、あれば)
    area_arrivals: list[EewAreaArrival] = field(default_factory=list)
    # 📳 細分区域ごとの予想震度
    area_scales: list[EewAreaScale] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Node 版のオブジェクトと同一形状 (camelCase) の辞書。"""
        return {
            "kind": self.kind,
            "key": self.key,
            "baseKey": self.base_key,
            "time": self.time,
            "announcedTime": self.announced_time,
            "originTime": self.origin_time,
            "cancel": self.cancel,
            "isWarn": self.is_warn,
            "isFinal": self.is_final,
            "serial": self.serial,
            "eventId": self.event_id,
            "isAssumption": self.is_assumption,
            "hypocenter": self.hypocenter,
            "estScale": self.est_scale,
            "estMagnitude": self.est_magnitude,
            "prefs": list(self.prefs),
            "lat": self.lat,
            "lon": self.lon,
            "depthKm": self.depth_km,
            "areaArrivals": [a.to_dict() for a in self.area_arrivals],
            "areaScales": [a.to_dict() for a in self.area_scales],
        }


@dataclass
class EewEvent(EewDraft):
    """EEW イベント (封筒つき。Node 版 EewEvent 相当)。

    封筒フィールド (id / source / sources / received_at /
    updated_at) はハブのストアが割り当てるため、下書き
    (EewDraft) には含まれない。lg_forecast は DMDSS 経路だけが
    持つ予想長周期地震動階級のイベント最大で、Wolfx 由来では
    欠落 (None) し、to_dict でもキーを出さない。
    """

    id: str = ""
    source: str = ""
    sources: tuple[str, ...] = ()
    received_at: str = ""
    updated_at: str = ""
    # 📳 予想長周期地震動階級のイベント最大 ({"from": int, "to": int | None}。
    # DMDSS 経路だけが持つ)
    lg_forecast: dict | None = None

    def to_dict(self) -> dict:
        base = super().to_dict()
        d: dict = {
            "kind": base["kind"],
            "id": self.id,
            "key": base["key"],
            "source": self.source,
            "sources": list(self.sources),
            **{k: v for k, v in base.items() if k not in ("kind", "key")},
            "receivedAt": self.received_at,
            "updatedAt": self.updated_at,
        }
        if self.lg_forecast is not None:
            d["lgForecast"] = self.lg_forecast
        return d
