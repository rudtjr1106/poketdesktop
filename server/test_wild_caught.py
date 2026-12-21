# -*- coding: utf-8 -*-
"""야생 포켓몬의 '도감에 잡은 적 있음' (12/17 게시판 - 본가처럼 표식에 몬스터볼). 서버를 띄우지 않는다.

    python server/test_wild_caught.py

못 박는 것:
  1. 풀숲을 드러내면 pokemon.dexCaught 가 실린다 - 그 종을 잡은 적이 없으면 False (드러내며 '봤다' 만 남는다)
  2. 잡은 적이 있으면 True. 다른 사람이 잡은 것은 상관없다
  3. 이미 드러낸 야생을 다시 물어도 (앱을 다시 켰을 때) 같은 값
  4. 풀숲 상태(드러내기 전)에는 실리지 않는다 - 무엇인지 알려 주지 않는다
  5. 숨겨진 특성이면 잡은 종이어도 False (12/21 게시판 - 볼이 없어야 숨특을 바로 쓰러뜨리지 않는다)
"""
import datetime
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-wild-caught-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")
os.environ["POKET_HOUSEKEEP"] = "0"

from common import pokelogic as P                            # noqa: E402

from app import db, deps, items, main                        # noqa: E402

OK = FAIL = 0
_N = [0]


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def mkuser():
    _N[0] += 1
    return db.run(
        "INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
        " created_at, last_login, last_ip) VALUES (?,?,?,1,30,0,'','','')",
        ("도감볼%d" % _N[0], b"x", b"x")).lastrowid


def ctx(uid):
    return {"user": dict(db.q1("SELECT * FROM users WHERE id=?", (uid,)))}


def mkwild(uid, species="PIDGEY", state="grass", hidden=False):
    m = P.make_pokemon(deps.dex().get(species), 5, random.Random(9), shiny_rate=10 ** 9)
    m["hiddenAbility"] = hidden
    t = datetime.datetime.now(datetime.timezone.utc)
    return db.run("INSERT INTO wild (user_id, state, species, data, throws, created_at, expires_at, src)"
                  " VALUES (?,?,?,?,0,?,?,'grass')",
                  (uid, state, species, json.dumps(m), main.iso(t),
                   main.iso(t + datetime.timedelta(seconds=60)))).lastrowid


def main_():
    db.init()
    print("=== 야생: 도감에 잡은 적 있음 ===")
    me, other = mkuser(), mkuser()
    wid = mkwild(me, "PIDGEY")
    g = main._wild_public(db.q1("SELECT * FROM wild WHERE id=?", (wid,)), False)
    chk("4. 풀숲(드러내기 전)에는 pokemon 도 dexCaught 도 없다", "pokemon" not in g and "dexCaught" not in json.dumps(g), g)
    r = main.wild_reveal(wid, ctx(me))
    chk("1. 처음 만난 종: dexCaught False", r["wild"]["pokemon"].get("dexCaught") is False, r["wild"]["pokemon"].get("dexCaught"))
    chk("   드러내며 '봤다' 만 남는다 (잡음은 아니다)", not items.has_caught(me, "PIDGEY"))

    items.mark_seen(other, "RATTATA", True, main.iso(datetime.datetime.now(datetime.timezone.utc)))
    wid2 = mkwild(me, "RATTATA")
    r = main.wild_reveal(wid2, ctx(me))
    chk("2. 다른 사람이 잡은 종은 상관없다 (False)", r["wild"]["pokemon"].get("dexCaught") is False)

    items.mark_seen(me, "PIDGEY", True, main.iso(datetime.datetime.now(datetime.timezone.utc)))
    wid3 = mkwild(me, "PIDGEY")
    r = main.wild_reveal(wid3, ctx(me))
    chk("   잡은 적 있는 종: dexCaught True", r["wild"]["pokemon"].get("dexCaught") is True, r["wild"]["pokemon"])
    again = main.wild_reveal(wid3, ctx(me))
    chk("3. 이미 드러낸 야생을 다시 물어도 True", again["wild"]["pokemon"].get("dexCaught") is True)
    row = db.q1("SELECT * FROM wild WHERE id=?", (wid3,))
    chk("   GET /api/wild 가 쓰는 공개 모양에도", main._wild_public(row, True)["pokemon"].get("dexCaught") is True)

    wid4 = mkwild(me, "PIDGEY", hidden=True)
    r = main.wild_reveal(wid4, ctx(me))
    chk("5. 숨겨진 특성: 잡은 종이어도 dexCaught False", r["wild"]["pokemon"].get("dexCaught") is False
        and r["wild"]["pokemon"].get("hiddenAbility") is True, r["wild"]["pokemon"].get("dexCaught"))

    print("\n%d OK, %d FAIL" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main_())
