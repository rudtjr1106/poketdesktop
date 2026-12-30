# -*- coding: utf-8 -*-
"""관장 개편 손질 0420 (WhiteSna: 시즌 7 우승 파티로 바뀌어 모두 다시 도전한다).

    python server/test_gym_rematch.py

서버를 띄우지 않는다. 임시 DB 에 모듈을 직접 붙인다. 못 박는 것:

  1. 안산시 상록구(41271)의 클리어 기록은 하나도 안 남고, 다른 지역 기록은 그대로다.
  2. 그 자리에서 하던 판은 접고, 다른 판 · 끝난 판은 그대로다.
  3. 챔피언리그 참가 자격은 그대로다.
  4. gyms.json: 시즌 7 우승 파티 · 테라오브 · 새 그림 이름, 그림 파일이 다 있다. 카드 자료에 장면 연출이 실린다.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-gym-rematch-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")

from app import db, migrations  # noqa: E402

OK = FAIL = 0
SPOT = "41271"
TEAM = [("HIPPOWDON", "ROCKYHELMET"), ("LUCARIO", "LUCARIONITEZ"), ("MIRAIDON", "LIFEORB"),
        ("PRIMARINA", "ASSAULTVEST"), ("TOGEKISS", "LEFTOVERS"), ("KINGAMBIT", "DARKTERASHARD")]


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


def mkuser(name):
    return db.run(
        "INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
        " created_at, last_login, last_ip) VALUES (?,?,?,1,10,0,?,?,'')",
        (name, b"x", b"x", "2026-01-01", "2026-01-01")).lastrowid


def clear(uid, region, trainer):
    db.run("INSERT INTO gym_clear (user_id, region, trainer, wins, best_turns, first_at, last_at, paid_on)"
           " VALUES (?,?,?,1,20,?,?,?)", (uid, region, trainer, "2026-11-01", "2026-12-10", "2026-12-10"))


def fight(uid, region, trainer, state="active"):
    return db.run("INSERT INTO gym_battle (user_id, region, trainer, state, turn, rev, data, created_at, updated_at)"
                  " VALUES (?,?,?,?,0,0,'{}',?,?)", (uid, region, trainer, state, "2026-12-30", "2026-12-30")).lastrowid


def main():
    db.init()
    print("=== 관장 개편 0420 ===")
    a, b = mkuser("이긴사람"), mkuser("다른곳만")
    clear(a, SPOT, "whitesna")
    clear(a, "11230", "jiwoo")
    clear(b, "11230", "jiwoo")
    db.run("INSERT INTO champion_member (user_id, qualified_at) VALUES (?,?)", (a, "2026-12-01"))
    f_here, f_else = fight(a, SPOT, "whitesna"), fight(b, "11230", "jiwoo")
    f_done = fight(b, SPOT, "whitesna", state="done")

    conn = db.connect()
    print("  ", migrations._gym_rematch_whitesna(conn))
    conn.commit()

    left = [(r["user_id"], r["region"]) for r in db.q("SELECT user_id, region FROM gym_clear ORDER BY user_id")]
    chk("상록구 기록만 지운다", left == [(a, "11230"), (b, "11230")], left)
    st = {i: dict(db.q1("SELECT state, result FROM gym_battle WHERE id=?", (i,))) for i in (f_here, f_else, f_done)}
    chk("상록구에서 하던 판은 접는다", st[f_here] == {"state": "done", "result": "expired"}, st)
    chk("다른 판 · 끝난 판은 그대로", st[f_else]["state"] == "active" and st[f_done]["result"] is None, st)
    chk("챔피언리그 참가 자격은 그대로", bool(db.q1("SELECT 1 FROM champion_member WHERE user_id=?", (a,))))
    chk("손질 목록에 들어 있다 (서버가 뜰 때 한 번)",
        ("0420-gym-rematch-whitesna", migrations._gym_rematch_whitesna) in migrations.ONCE)

    print("\n=== 관장 자료 ===")
    g = json.load(open(os.path.join(HERE, "data", "gyms.json"), encoding="utf-8"))
    ws = next(t for t in g["trainers"] if t["id"] == "whitesna")
    chk("자리는 그대로 안산시 상록구", ws["region"] == SPOT and g["regions"][SPOT] == "whitesna")
    chk("시즌 7 우승 파티 (순서 · 도구)", [(m["species"], m["held"]) for m in ws["team"]] == TEAM,
        [(m["species"], m["held"]) for m in ws["team"]])
    chk("에이스는 대도각참, Z링 대신 테라오브", ws["ace"] == "KINGAMBIT" and ws.get("orb") is True and not ws.get("zring"),
        (ws["ace"], ws.get("orb"), ws.get("zring")))
    chk("문구에 시즌 7", ws["why"] == "[시즌 2, 3, 4, 7 챔피언] - THREEPEAT 1 DYNASTY", ws["why"])
    scene = ws.get("entryScene") or {}
    # 앱은 그림을 이름으로 남겨 두고 다시 받지 않는다 - 바뀐 그림은 옛 이름이면 안 된다
    keys = [ws["sprite"], ws["entrySprite"], scene.get("art")]
    chk("바뀐 그림은 새 이름", not {"whitesna", "whitesna-entry"} & set(keys), keys)
    paths = [os.path.join(HERE, "data", "trainer_sprites", "%s.png" % k) for k in keys + [ws["battleSprite"]]]
    chk("그림 파일이 다 있고 1MB 를 넘지 않는다", all(os.path.exists(p) and os.path.getsize(p) < 1_000_000 for p in paths),
        [(os.path.basename(p), os.path.exists(p) and os.path.getsize(p)) for p in paths])

    from app import gym as G
    from common import pokelogic as P
    dex = P.Pokedex.load(os.environ["POKET_POKEDEX"])
    pub = G.public(ws, dex, full=True)
    chk("카드 자료에 장면 연출이 실린다", pub.get("entryScene") == scene and pub.get("entrySprite") == ws["entrySprite"])
    chk("  에이스 자리는 맨 뒤", pub["ace"] == 5, pub["ace"])
    jw = next(t for t in g["trainers"] if t["id"] == "jiwoo")
    chk("  장면 연출이 없는 관장에는 안 싣는다", "entryScene" not in G.public(jw, dex))
    chk("도구 · 기술은 붙기 전에 새지 않는다", not any(set(m) & {"held", "moves", "ability"} for m in pub["team"]))

    print("\n  합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
