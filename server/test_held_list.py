# -*- coding: utf-8 -*-
"""가방의 [지닌 포켓몬] 칸이 읽는 목록 - GET /api/pokemon/held (게시판 #1147).

    python server/test_held_list.py

못 박는 것:

  1. 도구를 지닌 내 포켓몬만 온다. 빈손 · 빈 글자 · 남의 것은 안 온다.
  2. 줄 하나에 쓸 것만 싣는다 - 번호 · 이름(별명) · 종 이름 · 레벨 · 그림(도감 번호 · 폼 그림 번호 · 이로치 · 색조) ·
     지닌 도구와 그 이름 · 따라다님. 능력치 · 기술 · 도감 정보 같은 무거운 것은 없다.
  3. 값은 상자 목록(GET /api/pokemon)의 그 포켓몬과 같다 (이름 · 폼 그림 · 도구 이름까지).
  4. 벗기면(DELETE /api/pokemon/{pid}/hold) 목록에서 빠지고 도구는 가방으로.
  5. 길: GET /api/pokemon/held 가 이 함수로 간다. 이 길이 없는 옛 서버에서는 405 다 (DELETE /api/pokemon/{pid} 에
     걸린다) - 앱이 그것을 보고 '서버 업데이트 뒤에' 를 적는다.
"""
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="poket-held-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")

from starlette.routing import Match                          # noqa: E402

from common import pokelogic as P                            # noqa: E402
from app import auth, db, items, main, migrations            # noqa: E402

OK = FAIL = 0
WANT = {"id", "name", "species", "speciesKr", "level", "num", "shiny", "held", "heldKr", "onDesktop"}
EXTRA = {"formNum", "tint"}                                   # 있을 때만


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, str(got)[:300]))


def mkuser(name):
    return db.run("INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
                  " created_at, last_login, last_ip) VALUES (?,?,?,1,10,0,'','','')", (name, b"x", b"x")).lastrowid


def give(uid, species, level=30, held=None, nickname=None, shiny=False, tint=None, on=False):
    sp = main.dex().get(species)
    mon = P.make_pokemon(sp, level, random.Random(len(species) + level), force_shiny=False)
    pid = db.insert_mon(uid, mon, auth.now_iso())
    db.run("UPDATE pokemon SET held=?, nickname=?, shiny=?, tint=?, on_desktop=?, slot=? WHERE id=?",
           (held, nickname, 1 if shiny else 0, tint, 1 if on else 0, 0 if on else None, pid))
    return pid


def listing(uid):
    r = main.list_held({"user": {"id": uid}})
    return json.loads(r.body)


def main_():
    db.init()
    migrations.run()
    me, other = mkuser("지닌주인"), mkuser("남")
    a = give(me, "PIKACHU", 35, held="LEFTOVERS", nickname="번개", on=True)
    b = give(me, "CHARMANDER", 20, held="ORANBERRY")
    c = give(me, "BULBASAUR", 12)                                     # 빈손
    d = give(me, "SQUIRTLE", 15, held="")                             # 빈 글자 (옛 행)
    e = give(me, "GIRATINA", 70, held="GRISEOUSORB")                  # 지닌 도구로 바뀌는 폼 (오리진폼)
    f = give(me, "EEVEE", 25, held="LEFTOVERS", shiny=True, tint="s090")
    give(other, "PIKACHU", 10, held="LEFTOVERS")
    full = dict((m["id"], m) for m in main.box_listing(me)["pokemon"])

    print("1. 무엇이 오나")
    r = listing(me)
    got = dict((m["id"], m) for m in r["pokemon"])
    chk("지닌 것만 온다 (넷)", sorted(got) == sorted([a, b, e, f]), sorted(got))
    chk("빈손 · 빈 글자는 안 온다", c not in got and d not in got)
    chk("남의 것은 안 온다", len(got) == 4)
    chk("상자 목록과 같은 차례 (따라다니는 것 먼저)", r["pokemon"][0]["id"] == a, [m["id"] for m in r["pokemon"]])

    print("2. 줄 하나에 쓸 것만")
    keys = set()
    for m in r["pokemon"]:
        keys |= set(m)
    chk("싣는 칸이 정해진 것뿐이다", WANT <= keys <= WANT | EXTRA, sorted(keys))
    chk("  무거운 것은 없다 (능력치 · 기술 · 도감 정보 · 개체값)",
        not keys & {"stats", "moves", "info", "ivs", "evs", "heldDesc", "deco"}, sorted(keys))
    chk("별명이 있으면 별명, 종 이름은 따로", got[a]["name"] == "번개" and got[a]["speciesKr"] == "피카츄",
        (got[a]["name"], got[a]["speciesKr"]))
    chk("별명이 없으면 종 이름", got[b]["name"] == "파이리" == got[b]["speciesKr"], got[b])
    chk("도구 열쇠와 한글 이름", (got[a]["held"], got[a]["heldKr"]) == ("LEFTOVERS", "먹다남은음식")
        and got[b]["heldKr"] == "오랭열매", (got[a], got[b]))
    chk("레벨 · 따라다님", got[a]["level"] == 35 and got[a]["onDesktop"] is True and got[b]["onDesktop"] is False,
        got[a])
    chk("지닌 도구로 바뀐 폼은 폼 그림 번호 (기라티나 오리진폼)", got[e].get("formNum") == 10007
        and got[e]["num"] == 487, got[e])
    chk("이로치 · 색조 (그림 열쇠)", got[f]["shiny"] is True and got[f].get("tint") == "s090", got[f])
    chk("  이로치가 아니면 색조 칸이 없다", "tint" not in got[b] and got[b]["shiny"] is False, got[b])

    print("3. 값은 상자 목록과 같다")
    same = all(m[k] == full[m["id"]][k] for m in r["pokemon"] for k in m if k not in ("name", "speciesKr"))
    chk("번호 · 레벨 · 그림 · 도구가 상자 목록의 것과 같다", same)
    chk("이름은 상자 목록의 info 와 같다", all(m["name"] == full[m["id"]]["info"]["name"]
                                       and m["speciesKr"] == full[m["id"]]["info"]["species"] for m in r["pokemon"]))

    print("4. 벗기면 빠진다")
    before = items.bag_get(me).get("ORANBERRY", 0)
    out = main.unhold(b, {"user": {"id": me}})
    chk("벗긴다", out.get("ok") and out["pokemon"].get("held") is None, out)
    r = listing(me)
    chk("목록에서 빠졌다", b not in [m["id"] for m in r["pokemon"]] and len(r["pokemon"]) == 3,
        [m["id"] for m in r["pokemon"]])
    chk("도구는 가방으로", items.bag_get(me).get("ORANBERRY", 0) == before + 1, items.bag_get(me))
    chk("아무도 안 지니면 빈 목록", listing(other)["pokemon"][0]["held"] == "LEFTOVERS"
        and listing(mkuser("빈손"))["pokemon"] == [])

    print("5. 길")
    scope = {"type": "http", "path": "/api/pokemon/held", "method": "GET"}
    full_hits = [rt for rt in main.app.router.routes if rt.matches(scope)[0] == Match.FULL]
    chk("GET /api/pokemon/held 는 이 함수로 간다 (다른 길에 먹히지 않는다)",
        full_hits and getattr(full_hits[0], "endpoint", None) is main.list_held,
        [getattr(rt, "path", rt) for rt in full_hits])
    rest = [rt for rt in main.app.router.routes if getattr(rt, "endpoint", None) is not main.list_held]
    old = [rt.matches(scope)[0] for rt in rest]
    chk("이 길이 없는 옛 서버라면 405 (모양만 맞는 길이 있다 - 앱은 404 · 405 를 '옛 서버' 로 본다)",
        Match.FULL not in old and Match.PARTIAL in old)

    print("\n%d OK, %d FAIL" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main_())
