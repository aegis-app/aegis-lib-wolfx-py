"""P2P 時刻表記の解釈・整形 (Node 版 aegis-lib-wolfx の p2p-time の移植)。

P2P 地震情報の時刻表記 ("2026/11/19 06:41:00"、JST) の解釈と
整形。Wolfx 経路は jma_eew の AnnouncedTime / OriginTime が
この表記のため使う。

📌 JavaScript の Date (ISO 8601 解釈) の癖の再現:
- 月は 01–12、日は 01–31 の範囲チェックのみで、月末を超える日
  (2月31日など) は翌月へ繰り越して解釈される (V8 の実測)。
  本移植も timedelta で繰り越しを再現する
- 24:00:00 は翌日 0時として解釈される (24:30 は解釈不能)
- 秒の 60 (うるう秒) は解釈不能
- 表記の末尾はチェックしない (正規表現が前方一致) のも Node 版
  と同じ
📌 再現していない差: 西暦 0000 年は Python の datetime で表現
できないため解釈不能とする (実電文では現れない)。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

# 🕐 P2P の時刻は JST (UTC+9) 固定
JST = timezone(timedelta(hours=9))

# 📌 JS の \d は ASCII のみのため [0-9] で書く。末尾は固定しない
_P2P_TIME_RE = re.compile(
    r"^([0-9]{4})/([0-9]{2})/([0-9]{2}) ([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?"
)


def parse_p2p_time(s: object) -> datetime | None:
    """P2P の時刻表記 ("2026/11/19 06:41:00"、JST) を datetime に変換する。

    解釈できない場合は None。戻り値は JST の tzinfo を持つ。
    """
    if not isinstance(s, str):
        return None
    m = _P2P_TIME_RE.match(s)
    if not m:
        return None
    year, month, day, hour, minute = (int(m.group(i)) for i in range(1, 6))
    second = int(m.group(6)) if m.group(6) is not None else 0
    # 📌 JS (V8) の ISO 解釈の範囲規則: 月 01–12 / 日 01–31 /
    # 時 00–24 (24 は分・秒が 0 のときだけ) / 分・秒 00–59
    if not (1 <= month <= 12 and 1 <= day <= 31 and hour <= 24 and minute <= 59 and second <= 59):
        return None
    if hour == 24 and (minute != 0 or second != 0):
        return None
    try:
        # 📌 日の繰り越し (2月31日 → 3月3日) と 24時を再現するため、
        # 月初 + 経過量で構築する
        return datetime(year, month, 1, tzinfo=JST) + timedelta(
            days=day - 1, hours=hour, minutes=minute, seconds=second
        )
    except (ValueError, OverflowError):
        return None


def format_p2p_time(d: datetime) -> str:
    """datetime を P2P 表記 (JST) へ整形する。"""
    j = d.astimezone(JST)
    return (
        f"{j.year:04d}/{j.month:02d}/{j.day:02d} "
        f"{j.hour:02d}:{j.minute:02d}:{j.second:02d}"
    )
