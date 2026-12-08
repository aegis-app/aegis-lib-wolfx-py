# aegis-lib-wolfx (Python 版)

緊急地震速報 (予報) の Wolfx 経路の取り込みライブラリの Python 版。
Node 版 `aegis-lib-wolfx` の移植で、外部の開発者が自分の
プログラムへ解析処理を組み込めるよう、両言語で同じ挙動を提供
する (二言語方針は `https://github.com/aegis-app/aegis-lib-core/blob/main/SPLIT-PLAN.md` 参照)。

- 変換 (`convert`): Wolfx `jma_eew` JSON を EEW 下書き (EewDraft)
  へ変換する。同一視キー (base_key) は P2P 556 の変換と完全に
  一致させ、同じ EEW が経路によらず同一視されるようにしている。
  訓練報・発表から5分を過ぎた報は使わない。`wolfx_eew_null_reason`
  が None の理由 (訓練 / 古い報 / 形式異常) を切り分ける (判断記録 37)
- HTTP 取得 (`source`): `fetch_wolfx_eew()` が最新1件を取得して
  変換する (WS 切断時のフォールバック)。None は「現在 EEW が
  無い」定常状態として扱い、取得自体の失敗は例外を投げる。
  リトライ規則 (5xx のみリトライ、待機 1秒→3秒、4xx は即失敗)
  は Node 版と同じ
- WebSocket (`ws`): `WolfxMessageHandler` が受信メッセージの
  解釈・変換・無ドラフトのログ切り分けを担う。接続そのもの
  (再接続・死活監視) は Node 版と違い組み込み側の責務とし、
  変換規則とログの切り分け (訓練・古い報は INFO、形式異常は
  WARN) は同一にしている
- 型 (`types`): `EewEvent` / `EewDraft` (dataclass。属性は
  snake_case、`to_dict()` が Node 版と同一の camelCase 辞書を返す)

依存: `aegis-lib-core` (Python 版。数値解釈・同一視キー規則)、
Python 標準ライブラリのみ (Python 3.11+)

## 使い方 (Python)

変換だけを使う場合 (取得は自前で行う組み込み):

```python
import json
from aegis_lib_wolfx import parse_wolfx_eew

draft = parse_wolfx_eew(json.load(open("jma_eew.json")))
if draft is not None:
    print(draft.hypocenter, draft.est_scale, draft.is_warn)
```

WebSocket のメッセージ処理を使う場合 (接続は自前):

```python
from aegis_lib_wolfx import WolfxMessageHandler

handler = WolfxMessageHandler(on_eew=lambda eew: print(eew.base_key))
# 受信のたびに handler.handle_message(raw_text) を呼ぶ
```

## 使い方 (Node 版・参考)

```ts
import { WolfxWsClient } from "aegis-lib-wolfx";

const client = new WolfxWsClient({
  onEew: (eew) => console.log(eew.hypocenter, eew.estScale, eew.isWarn),
});
client.start();
```

## Node 版との契約 (言語間契約テスト)

- フィクスチャ (Wolfx の実 JSON) は Node 版と同一のものを同梱する
- `tests/fixtures/expected/` は Node 版の変換器 (dist ビルド) の
  出力そのもので、Python 版の出力が完全一致することを
  `tests/test_contract.py` で固定している。再生成手順: Node 版
  リポジトリで `npm run build` し、`dist/src/convert.js` の
  `parseWolfxEew` を実フィクスチャへ (基準時刻は Node 版テストと
  同じ固定値で) 通して戻り値を JSON 化し、本フォルダへ置く
- 出力に影響する JavaScript の癖は再現している: Number() の
  数値解釈と座標キーの toFixed 丸め (共有基盤)、Date の ISO
  解釈の繰り越し (2月31日→3月3日、24:00→翌日0時。p2p_time)
- 表現差として意図的に残しているもの: WebSocket の接続管理
  (再接続・死活監視) は Python 版では持たない (メッセージ処理
  のみ)。時刻解釈で西暦 0000 年は Python の datetime で表現
  できないため解釈不能とする (実電文では現れない)

## テスト

```sh
python -m unittest discover -s tests   # 17件 (変換7 + WS 5 + HTTP 4 + 契約1 (部分テスト4))
```

ローカル開発では未インストールでも回せるよう、テストが兄弟
リポジトリ `aegis-lib-core-py` の src を自動で参照する。配布時は
`pip install ../aegis-lib-core-py` のように依存を導入すること。
