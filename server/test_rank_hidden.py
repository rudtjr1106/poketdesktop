# -*- coding: utf-8 -*-
"""운영자는 랭크에 안 나온다 (12/01, pvp.hidden_ids) 검사.

    python server/test_rank_hidden.py

서버를 띄우지 않는다 (임시 DB). 랭크에서 뺄 이름은 POKET_RANK_HIDDEN 으로 '운영자' 를 주고, 게시판 운영자
명단(POKET_BOARD_ADMINS)에는 '부운영자' 도 넣는다.

무엇을 못 박나:
  1. 1:1 랭크: 운영자는 상대로 안 뽑힌다 · 운영자만 남으면 '상대가 없다' · 운영자는 걸 수 없다 (409, 까닭).
  2. 2:2 랭크: 운영자는 짝으로도 상대로도 안 뽑힌다 · 운영자를 빼면 셋이 안 될 때 None · 운영자는 걸 수 없다 (409).
  3. 친구 배틀(can_start kind='friend')은 그대로 - 막이는 랭크에만.
  4. 이름이 정확히 같아야 빠진다 ('운영자2' 는 아니다).
  5. 게시판 운영자 명단과 따로다 - '부운영자' 는 게시판 운영자여도 랭크에 그대로 나온다 (12/01 사용자 "나여조경석만").
"""
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-rank-hidden-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")
os.environ["POKET_RANK_HIDDEN"] = "운영자"
os.environ["POKET_BOARD_ADMINS"] = "운영자,부운영자"

from common.pokelogic import make_pokemon                            # noqa: E402

from app import config, db, deps, pvp, pvp2, pvp2_routes, pvp_routes, season   # noqa: E402

OK = FAIL = 0
TEAM = ("SNORLAX", "GARCHOMP", "GYARADOS", "TOGEKISS", "METAGROSS", "TYRANITAR")
HELD = ("LEFTOVERS", "LIFEORB", "SITRUSBERRY", "FOCUSSASH", "ROCKYHELMET", "CHOICESCARF")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def mkuser(name, level=50):
    now = pvp._iso()
    uid = db.run("INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
                 " created_at, last_login, last_ip) VALUES (?,?,?,1,10,1000,?,?,'')",
                 (name, b"x", b"x", now, now)).lastrowid
    d = deps.dex()
    rng = random.Random(uid)
    for i, sp in enumerate(TEAM):
        m = make_pokemon(d.get(sp), level, rng)
        db.run("INSERT INTO pokemon (user_id, species, level, exp, nature, ability, hidden_ability, gender,"
               " shiny, happiness, ivs, evs, moves, on_desktop, slot, met_level, caught_at, held)"
               " VALUES (?,?,?,0,?,?,0,?,0,70,?,?,?,1,?,?,?,?)",
               (uid, m["species"], level, m["nature"], m.get("ability"), m.get("gender", "M"),
                json.dumps(m["ivs"]), json.dumps(m.get("evs", {})), json.dumps(m["moves"]), i, level, now,
                HELD[i]))
    return uid


def ctx(uid):
    return {"user": {"id": uid}}


def status(fn, *a, **k):
    try:
        fn(*a, **k)
        return 200, ""
    except Exception as e:                                  # noqa: BLE001
        return getattr(e, "status_code", repr(e)[:60]), getattr(e, "detail", "")


def main():
    db.init()
    op = mkuser("운영자")
    near = mkuser("운영자2")          # 이름이 비슷할 뿐 운영자가 아니다
    sub = mkuser("부운영자")          # 게시판 운영자지만 랭크는 한다
    a, b, c = mkuser("가람"), mkuser("나래"), mkuser("다솜")

    print("=== 누가 빠지나 ===")
    chk("hidden_ids 는 RANK_HIDDEN 과 이름이 정확히 같은 계정만", pvp.hidden_ids() == {op}, pvp.hidden_ids())
    chk("  게시판 운영자 명단에는 둘 다 있다 (따로 셈)", set(config.BOARD_ADMINS) == {"운영자", "부운영자"},
        config.BOARD_ADMINS)

    print("=== 1:1 랭크 ===")
    picks = set(pvp.find_opponent(a, random.Random(s)) for s in range(60))
    chk("운영자는 상대로 안 뽑힌다", op not in picks and picks <= {near, sub, b, c}, picks)
    # (상대는 전력이 가까운 몇 명 가운데서 고른다 - 넷이 다 나오지는 않는다. 볼 것은 부운영자가 빠지지 않는가)
    chk("  부운영자 · 운영자2 는 그대로 뽑힌다", {near, sub} <= picks, picks)
    chk("  부운영자는 랭크를 걸 수 있다", pvp.can_start(sub, "random", True) is None, pvp.can_start(sub, "random", True))
    chk("운영자가 찾으면 None", pvp.find_opponent(op) is None)
    chk("운영자는 랭크를 걸 수 없다 (까닭)", pvp.can_start(op, "random", True) == pvp.HIDDEN_TEXT,
        pvp.can_start(op, "random", True))
    code, why = status(pvp_routes.random_battle, None, ctx(op))
    chk("  길도 409 · 같은 까닭", code == 409 and why == pvp.HIDDEN_TEXT, (code, why))
    chk("다른 사람은 그대로 걸 수 있다", pvp.can_start(a, "random", True) is None, pvp.can_start(a, "random", True))
    chk("친구 배틀 조건은 그대로 (운영자도)", pvp.can_start(op, "friend") is None, pvp.can_start(op, "friend"))
    # 운영자 말고는 아무도 못 받게 하면 (다른 넷은 막아 둔다) 상대가 없다
    for other in (near, sub, b, c):
        db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (a, other, pvp._iso()))
    chk("운영자만 남으면 상대가 없다 (None)", pvp.find_opponent(a) is None)
    db.run("DELETE FROM friend_block")

    print("=== 2:2 랭크 ===")
    config.DOUBLE_RANK_FROM = season.SEASON
    seen = set()
    for s in range(40):
        g = pvp2.find_group(a, random.Random(s))
        seen |= set(g or ())
    chk("운영자는 짝으로도 상대로도 안 뽑힌다", seen and op not in seen, seen)
    chk("  부운영자는 2:2 에도 뽑힌다", sub in seen, seen)
    chk("운영자가 찾으면 None", pvp2.find_group(op) is None)
    chk("운영자는 2:2 를 걸 수 없다 (까닭)", pvp2.can_start(op, True) == pvp.HIDDEN_TEXT, pvp2.can_start(op, True))
    code, why = status(pvp2_routes.random_battle, None, ctx(op))
    chk("  길도 409 · 같은 까닭", code == 409 and why == pvp.HIDDEN_TEXT, (code, why))
    chk("  부운영자는 2:2 를 걸 수 있다", pvp2.can_start(sub, True) is None, pvp2.can_start(sub, True))
    for other in (near, sub):
        db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (a, other, pvp._iso()))
    chk("운영자를 빼면 셋이 안 될 때 None (운영자로 채우지 않는다)", pvp2.find_group(a) is None)
    db.run("DELETE FROM friend_block")

    print("\n%d OK · %d FAIL" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
