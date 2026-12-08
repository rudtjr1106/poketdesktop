# -*- coding: utf-8 -*-
"""★ 즐겨찾기 검사 (게시판 #1147, POST /api/pokemon/{pid}/favorite).

    python server/test_favorite.py

서버를 띄우지 않고 app.main 의 함수를 직접 부른다 (test_release_many 와 같은 방식).

무엇을 못 박나:
  1. ★ 를 붙이고 뗀다. 내 포켓몬만 (남의 것 · 없는 번호는 404). 답에 지금 값과 포켓몬이 온다.
  2. 상자 목록(/api/pokemon) · 바뀐 것만 받기(/api/pokemon/pick) 에 "favorite": true/false 가 실린다. 옛 행은 false.
  3. ★ 가 붙은 포켓몬은 한 마리 놓아주기가 409 로 막는다 (말이 분명하다). 떼면 다시 놓아줄 수 있다.
  4. 여러 마리 놓아주기는 ★ 를 빼고 놓아준다: failed 에 favorite 표시 · skippedFavorite 수 · 알림 글
     "★ N마리는 놓아주지 않았습니다." (다른 까닭으로 막힌 것과 따로 센다).
  5. 부른 쪽이 본 뒤 그사이 ★ 가 붙어도 지우지 않는다 (_release_row 의 DELETE 가 favorite=0 을 본다).
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-favorite-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")

from fastapi import HTTPException                            # noqa: E402

from app import db, items, main                              # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


def mkuser(name, mons=0):
    uid = db.run(
        "INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
        " created_at, last_login, last_ip) VALUES (?,?,?,1,10,0,'','','')",
        (name, b"x", b"x")).lastrowid
    ids = []
    for _ in range(mons):
        ids.append(db.run(
            "INSERT INTO pokemon (user_id, species, level, exp, nature, ability,"
            " hidden_ability, gender, shiny, happiness, ivs, evs, moves,"
            " on_desktop, slot, met_level, caught_at)"
            " VALUES (?,'PIKACHU',5,0,'HARDY',NULL,0,'M',0,70,?,?,?,0,NULL,5,'')",
            (uid, json.dumps({}), json.dumps({}), json.dumps(["TACKLE"]))).lastrowid)
    return uid, ids


def ctx(uid):
    return {"user": {"id": uid}}


def alive(ids):
    if not ids:
        return set()
    return set(r["id"] for r in db.q("SELECT id FROM pokemon WHERE id IN (%s)" % ",".join("?" * len(ids)),
                                       tuple(ids)))


def fav(uid, pid, on):
    return main.set_favorite(pid, main.FavoriteIn(on=on), ctx(uid))


def status(fn):
    try:
        fn()
    except HTTPException as e:
        return e.status_code, e.detail
    return None, None


def listed(uid):
    return dict((m["id"], m) for m in main.box_listing(uid)["pokemon"])


def picked(uid, ids):
    r = main.pick_pokemon(main.PickIn(ids=ids), ctx(uid))
    data = json.loads(r.body.decode("utf-8")) if hasattr(r, "body") else r
    return dict((m["id"], m) for m in data["pokemon"])


def main_():
    db.init()
    uid, ids = mkuser("별", 8)
    other, oids = mkuser("남", 1)

    print("=== 붙이고 떼기 ===")
    got = listed(uid)
    chk("옛 행(★ 없음)은 상자 목록에 favorite=false", all(got[i].get("favorite") is False for i in ids),
        [got[i].get("favorite") for i in ids])
    r = fav(uid, ids[0], True)
    chk("★ 를 붙인다: 답에 지금 값과 포켓몬", r["ok"] and r["favorite"] is True and r["pokemon"]["id"] == ids[0]
        and r["pokemon"]["favorite"] is True, r)
    chk("  DB 에 남는다", db.q1("SELECT favorite FROM pokemon WHERE id=?", (ids[0],))["favorite"] == 1)
    chk("  상자 목록에 favorite=true (다른 것은 그대로 false)", listed(uid)[ids[0]]["favorite"] is True
        and listed(uid)[ids[1]]["favorite"] is False)
    chk("  바뀐 것만 받기(/api/pokemon/pick)에도 실린다", picked(uid, [ids[0], ids[1]])[ids[0]].get("favorite") is True
        and picked(uid, [ids[0], ids[1]])[ids[1]].get("favorite") is False)
    r = fav(uid, ids[0], True)
    chk("두 번 붙여도 그대로 붙어 있다", r["favorite"] is True)
    r = fav(uid, ids[0], False)
    chk("떼면 false", r["favorite"] is False and listed(uid)[ids[0]]["favorite"] is False, r)
    code, why = status(lambda: fav(uid, oids[0], True))
    chk("남의 포켓몬은 404 (안 바뀐다)", code == 404 and why == "그런 포켓몬이 없습니다."
        and db.q1("SELECT favorite FROM pokemon WHERE id=?", (oids[0],))["favorite"] == 0, (code, why))
    code, why = status(lambda: fav(uid, 999999, True))
    chk("없는 번호도 404", code == 404, (code, why))

    print("\n=== 한 마리 놓아주기 ===")
    fav(uid, ids[1], True)
    db.run("UPDATE pokemon SET held='LEFTOVERS' WHERE id=?", (ids[1],))
    bag0 = items.bag_count(uid, "LEFTOVERS")
    code, why = status(lambda: main.release(ids[1], ctx(uid)))
    chk("**★ 가 붙은 것은 409** - 말이 분명하다", code == 409 and "즐겨찾기(★)" in why and "풀어 주세요" in why, (code, why))
    chk("  포켓몬도 도구도 그대로", alive([ids[1]]) == {ids[1]} and items.bag_count(uid, "LEFTOVERS") == bag0)
    fav(uid, ids[1], False)
    r = main.release(ids[1], ctx(uid))
    chk("★ 를 떼면 놓아줄 수 있다 (도구는 가방으로, 글도 예전 그대로)", alive([ids[1]]) == set()
        and r["message"].startswith("피카츄 을(를) 보내주었습니다.") and items.bag_count(uid, "LEFTOVERS") == bag0 + 1, r)

    print("\n=== 여러 마리 놓아주기 ===")
    fav(uid, ids[2], True)
    fav(uid, ids[3], True)
    r = main.release_many(main.ReleaseManyIn(ids=[ids[2], ids[3], ids[4], oids[0]]), ctx(uid))
    by = dict((x["id"], x) for x in r["failed"])
    chk("**★ 는 빼고 놓아준다**", [x["id"] for x in r["released"]] == [ids[4]]
        and alive([ids[2], ids[3]]) == {ids[2], ids[3]} and alive([ids[4]]) == set(), r)
    chk("  뺀 것은 failed 에 favorite 표시 · 까닭과 이름 (옛 앱은 까닭을 읽는다)",
        by.get(ids[2], {}).get("favorite") is True and by.get(ids[3], {}).get("favorite") is True
        and "즐겨찾기(★)" in by[ids[2]].get("reason", "") and by[ids[2]].get("name") == "피카츄", r["failed"])
    chk("  다른 까닭(남의 것)은 favorite 표시가 없다", "favorite" not in by.get(oids[0], {}), by.get(oids[0]))
    chk("  몇 마리를 뺐는지 센다 (skippedFavorite)", r.get("skippedFavorite") == 2, r.get("skippedFavorite"))
    chk("  알림 글: 보낸 수 · ★ 수 · 못 보낸 수를 따로", "1마리를 보내주었습니다." in r["message"]
        and "★ 2마리는 놓아주지 않았습니다." in r["message"] and "1마리는 못 보냈습니다." in r["message"], r["message"])
    r = main.release_many(main.ReleaseManyIn(ids=[ids[2], ids[3]]), ctx(uid))
    chk("모두 ★ 면 한 마리도 안 놓고 그렇게 말한다", r["released"] == [] and r.get("skippedFavorite") == 2
        and r["message"] == "한 마리도 놓아주지 못했습니다. ★ 2마리는 놓아주지 않았습니다.", r["message"])
    r = main.release_many(main.ReleaseManyIn(ids=[ids[5]]), ctx(uid))
    chk("★ 가 없으면 글은 예전 그대로 (skippedFavorite 0)", r["message"] == "1마리를 보내주었습니다."
        and r.get("skippedFavorite") == 0, r)
    r = main.release_many(main.ReleaseManyIn(ids=[oids[0], 999999]), ctx(uid))
    chk("  다 막힌 글도 예전 그대로", r["message"] == "한 마리도 놓아주지 못했습니다. (2마리 모두 막혔습니다)", r["message"])

    print("\n=== 그사이 ★ 가 붙었다 ===")
    row = db.q1("SELECT * FROM pokemon WHERE id=?", (ids[6],))      # 부른 쪽이 ★ 없는 줄을 먼저 읽었다
    db.run("UPDATE pokemon SET favorite=1 WHERE id=?", (ids[6],))   # 그사이 다른 창에서 ★
    chk("_release_row 는 ★ 가 붙은 줄을 안 지운다", main._release_row(uid, row) is None and alive([ids[6]]) == {ids[6]})
    real = main._favorite
    seen = []

    def stale(r):
        # 처음 한 번은 ★ 를 못 본 것처럼 (요청 사이에 붙었다) - 지우기에서 막혀도 까닭이 ★ 로 나와야 한다
        if not seen:
            seen.append(1)
            return False
        return real(r)
    main._favorite = stale
    try:
        code, why = status(lambda: main.release(ids[6], ctx(uid)))
    finally:
        main._favorite = real
    chk("  한 마리 길: 지우기에서 막혀도 409 ★ (404 '없다' 가 아니다)", code == 409 and "즐겨찾기" in (why or "")
        and alive([ids[6]]) == {ids[6]}, (code, why))
    seen[:] = []
    main._favorite = stale
    try:
        r = main.release_many(main.ReleaseManyIn(ids=[ids[6]]), ctx(uid))
    finally:
        main._favorite = real
    chk("  여러 마리 길: ★ 로 뺀 것으로 센다", r["released"] == [] and r.get("skippedFavorite") == 1
        and r["failed"][0].get("favorite") is True and alive([ids[6]]) == {ids[6]}, r)

    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main_())
