# -*- coding: utf-8 -*-
"""관장 도전 — 자료와 기록.

자료는 두 파일이다. 둘 다 tools/ 가 만들어 저장소에 들어 있다.

    data/gyms.json        256곳의 트레이너와 팀 (tools/build_gyms.py)
    data/korea_map.json   시·도 / 시·군·구 경계 (tools/build_korea_map.py)

기록은 DB 의 gym_clear(이긴 곳)와 gym_battle(진행 중인 판)이다.
"""
import datetime
import gzip
import hashlib
import json
import os

from . import config, db

_GYMS = None
_MAP = None


def gyms():
    global _GYMS
    if _GYMS is None:
        with open(config.GYMS_PATH, encoding="utf-8") as f:
            raw = json.load(f)
        by_id = {t["id"]: t for t in raw["trainers"]}
        raw["_by_id"] = by_id
        raw["_by_region"] = {code: by_id[tid] for code, tid in raw["regions"].items()}
        _GYMS = raw
    return _GYMS


def korea_map():
    """(gzip 한 본문, 요약값). 710KB 를 매번 읽지 않게 한 번만 만든다."""
    global _MAP
    if _MAP is None:
        with open(config.KOREA_MAP_PATH, "rb") as f:
            raw = f.read()
        _MAP = (gzip.compress(raw, 6), hashlib.sha256(raw).hexdigest()[:16])
    return _MAP


def trainer_at(region):
    return gyms()["_by_region"].get(region)


def trainer(tid):
    return gyms()["_by_id"].get(tid)


def today_kst():
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=9)).date().isoformat()


def reset_in():
    """한국 자정(하루 한 번 보상이 다시 열리는 때)까지 남은 초."""
    kst = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
    return int(86400 - (kst.hour * 3600 + kst.minute * 60 + kst.second))


def paid_today(row, today=None):
    """오늘 이곳에서 보상을 받았나 (처음 이긴 날도 든다).

    gym_clear.paid_on 은 '마지막으로 상금을 준 날' 이다. 오늘이면 다시 이겨도 상금이 없다 -
    화면이 '오늘 완료' 로 보여 주는 값이 이것이다 (1.10.5).
    """
    return bool(row) and row["paid_on"] == (today or today_kst())


def public(t, dex, full=False):
    """화면에 보낼 트레이너. full 이면 팀(종·레벨)까지.

    기술·특성·도구는 보내지 않는다. 붙어 보기 전에 다 알면 재미가 없다 -
    원작도 상대 포켓몬이 무엇인지까지만 알 수 있다.
    """
    out = {"id": t["id"], "name": t["name"], "role": t["role"], "sprite": t["sprite"],
           "battleSprite": t.get("battleSprite") or t["sprite"],
           "level": t["level"], "type": main_type(t, dex),
           "region": t.get("region"), "why": t.get("why") or ""}
    if t.get("entrySprite"):
        # 등장 연출 그림 이름 (시즌 챔피언 관장). 카드를 볼 때 앱이 미리 받아 두어, 도전하자마자 연출이
        # 나오게 한다 (11/19 지우 - 2.4MB 를 도전한 뒤에 받느라 서 있는 그림이 먼저 보였다).
        out["entrySprite"] = t["entrySprite"]
    if t.get("entryScene"):
        out["entryScene"] = t["entryScene"]      # 장면 전체에 그리는 등장 연출 - 이것도 카드를 볼 때 미리 받는다
    out["typeKr"] = dex.type_name(out["type"]) if out["type"] else None
    if full:
        team = []
        for m in t["team"]:
            sp = dex.get(m["species"]) or {}
            team.append({"species": m["species"], "num": sp.get("num"), "kr": sp.get("kr"),
                         "level": m["level"],
                         "types": [dex.type_name(x) for x in sp.get("types", [])]})
        out["team"] = team
        # 에이스 = 보통 맨 뒤. 시즌 챔피언 관장처럼 자료에 ace(종) 가 있으면 그 포켓몬 (순서는 그대로 두고)
        out["ace"] = next((i for i, m in enumerate(t["team"]) if m["species"] == t.get("ace")), len(team) - 1)
    return out


def main_type(t, dex):
    """'이 타입을 주로 쓴다' 고 말할 수 있는 타입. 없으면 None.

    자료의 type 은 배치에 쓰려고 **가장 많은 타입**을 무조건 하나 골라 둔
    값이다. 난천(한카리아스 한 마리뿐인 땅)이나 단델(고스트 둘)처럼 여러
    타입을 섞어 쓰는 트레이너에게 그대로 붙이면 틀린 말이 된다. 여섯 중
    셋 이상이 그 타입일 때만 전문 타입으로 친다.
    """
    ty = t.get("type")
    if not ty:
        return None
    n = sum(1 for m in t.get("team") or [] if ty in ((dex.get(m["species"]) or {}).get("types") or []))
    return ty if n >= 3 else None


def clears(uid):
    return {r["region"]: r for r in db.q("SELECT * FROM gym_clear WHERE user_id=?", (uid,))}


def clear_count(uid):
    """이긴 관장 수 - 색인만 읽는다 (11/23 부하 줄이기: 키스톤 카드가 /api/me 마다 clears() 로 두 번 다 읽었다)."""
    r = db.q1("SELECT COUNT(*) c FROM gym_clear WHERE user_id=?", (uid,))
    return int(r["c"] or 0) if r else 0


def record_win(uid, t, turns, now):
    """이긴 것을 적고 상금을 정한다. (상금, 처음 이겼나)"""
    from . import guild                     # 길드 일일 미션 (1.10.0)
    guild.note_safe(uid, "gym")
    region = t["region"]
    row = db.q1("SELECT * FROM gym_clear WHERE user_id=? AND region=?", (uid, region))
    today = today_kst()
    if not row:
        db.run("INSERT INTO gym_clear (user_id, region, trainer, wins, best_turns, first_at,"
               " last_at, paid_on) VALUES (?,?,?,1,?,?,?,?)",
               (uid, region, t["id"], turns, now, now, today))
        try:
            from . import champion           # 마지막 곳을 이겼으면 챔피언리그(독도) 참가자로 적는다
            champion.qualify(uid)
        except Exception:                                   # noqa: BLE001
            pass                             # 적지 못했어도 독도 창을 열 때 다시 본다
        return t["level"] * config.GYM_PRIZE_PER_LEVEL, True
    best = min(row["best_turns"] or turns, turns)
    pay = 0
    if row["paid_on"] != today:
        pay = t["level"] * config.GYM_REPEAT_PER_LEVEL
    db.run("UPDATE gym_clear SET wins=wins+1, best_turns=?, last_at=?, trainer=?,"
           " paid_on=? WHERE user_id=? AND region=?",
           (best, now, t["id"], today if pay else row["paid_on"], uid, region))
    return pay, False


def sprite_path(key):
    safe = "".join(c for c in (key or "") if c.isalnum() or c == "-")
    if not safe:
        return None
    p = os.path.join(config.TRAINER_SPRITE_DIR, safe + ".png")
    return p if os.path.exists(p) else None
