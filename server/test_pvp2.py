# -*- coding: utf-8 -*-
"""2:2 랭크 (시즌 7, server/app/pvp2.py) 검사.

    python server/test_pvp2.py

서버를 띄우지 않는다 (임시 DB). 판은 common/double_ai.simulate 로 돈다.

무엇을 못 박나:
  1. 시즌 7 전에는 길이 전부 404 ('2:2 랭크는 시즌 7 부터 열립니다').
  2. 2:2 팀은 꼭 4마리 (3 · 5마리 · 같은 종 두 마리는 400). 정하지 않았으면 랭크 팀의 앞 4마리가 골라진 채로 온다.
  3. 2:2 랜덤 배틀: 판은 pvp_match(kind='double'), 전적은 battle_record(kind='double') 양쪽에, 장부는 rank2_stat (건 쪽만).
     1:1 장부(rank_stat)의 판수 · RP 는 그대로이고, 상금은 1:1 과 같은 하루 한도를 같이 쓴다.
  4. 1:1 전적 · 순위에 2:2 판이 섞이지 않는다 (반대도).
  5. 다시 보기: kind 'double', 보는 사람 시점의 자리(me0 · foe1 …), 첫 사건 teams, 끝 사건 match, 상대 도구는 없다.
  6. 하루 20판 뒤는 연습판 (RP 그대로 · 100원). 1:1 과 2:2 를 동시에 계산하지 않는다 (같은 막이).
  7. 상대 고르기: 나 · 막은 사람 · 30분 안에 만난 사람은 안 뽑는다. 4마리를 못 채운 사람도 안 뽑는다.
"""
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-pvp2-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")

from common.pokelogic import make_pokemon                            # noqa: E402

from app import config, db, deps, items, pvp, pvp2, pvp2_routes, pvp_routes, season   # noqa: E402

OK = FAIL = 0
TEAMS = (("SNORLAX", "GARCHOMP", "GYARADOS", "TOGEKISS", "METAGROSS", "TYRANITAR"),
         ("DRAGONITE", "SCIZOR", "VENUSAUR", "BLASTOISE", "CHARIZARD", "ALAKAZAM"),
         ("MACHAMP", "GENGAR", "LAPRAS", "ARCANINE", "STARMIE", "JOLTEON"),
         ("PIKACHU", "RATTATA", "PIDGEY", "CATERPIE", "WEEDLE", "ZUBAT"))
HELD = ("LEFTOVERS", "LIFEORB", "SITRUSBERRY", "FOCUSSASH", "ROCKYHELMET", "CHOICESCARF")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def mkuser(name, species, level=50):
    now = pvp._iso()
    uid = db.run("INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
                 " created_at, last_login, last_ip) VALUES (?,?,?,1,10,1000,?,?,'')",
                 (name, b"x", b"x", now, now)).lastrowid
    d = deps.dex()
    rng = random.Random(uid)
    ids = []
    for i, sp in enumerate(species):
        m = make_pokemon(d.get(sp), level, rng)
        ids.append(db.run(
            "INSERT INTO pokemon (user_id, species, level, exp, nature, ability, hidden_ability, gender,"
            " shiny, happiness, ivs, evs, moves, on_desktop, slot, met_level, caught_at, held)"
            " VALUES (?,?,?,0,?,?,0,?,0,70,?,?,?,1,?,?,?,?)",
            (uid, m["species"], level, m["nature"], m.get("ability"), m.get("gender", "M"),
             json.dumps(m["ivs"]), json.dumps(m.get("evs", {})), json.dumps(m["moves"]), i, level, now,
             HELD[i])).lastrowid)
    return uid, ids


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
    a, a_ids = mkuser("가람", TEAMS[0])
    b, b_ids = mkuser("나래", TEAMS[1])
    c, c_ids = mkuser("다솜", TEAMS[2])
    low, _ = mkuser("새싹", TEAMS[3], level=20)

    print("=== 여는 때 ===")
    config.DOUBLE_RANK_FROM = season.SEASON + 1
    code, why = status(pvp2_routes.get_team, ctx(a))
    chk("시즌 7 전에는 404 · 까닭", code == 404 and "부터 열립니다" in str(why), (code, why))
    chk("  랜덤 배틀 · 순위 · 전적도", all(status(f, *args)[0] == 404 for f, args in (
        (pvp2_routes.random_battle, (None, ctx(a))), (pvp2_routes.ranking, (50, ctx(a))),
        (pvp2_routes.records, (30, ctx(a))))))
    config.DOUBLE_RANK_FROM = season.SEASON

    print("=== 팀 ===")
    v = pvp2_routes.get_team(ctx(a))
    chk("정하지 않았으면 랭크 팀(바탕화면 파티)의 앞 4마리 · size 4", v["size"] == 4 and v["ids"] == a_ids[:4]
        and v["registered"] is False and v["rankReady"] is True, (v["ids"], v["size"]))
    for ids, label in ((a_ids[:3], "3마리"), (a_ids[:5], "5마리")):
        code, why = status(pvp2_routes.put_team, pvp2_routes.TeamIn(ids=ids), ctx(a))
        chk("%s는 400 (꼭 4마리)" % label, code == 400 and "4마리" in str(why), (code, why))
    code, why = status(pvp2_routes.put_team, pvp2_routes.TeamIn(ids=b_ids[:4]), ctx(a))
    chk("남의 포켓몬은 400", code == 400, (code, why))
    v = pvp2_routes.put_team(pvp2_routes.TeamIn(ids=[a_ids[5], a_ids[4], a_ids[0], a_ids[1]]), ctx(a))
    chk("4마리를 정하면 그 차례대로 (앞 둘이 먼저)", v["registered"] and v["ids"] == [a_ids[5], a_ids[4], a_ids[0], a_ids[1]]
        and [m["species"] for m in pvp2.team(a)][:2] == ["TYRANITAR", "METAGROSS"], v["ids"])
    chk("  1:1 랭크 팀은 그대로", pvp.team_ids(a) == [] and len(pvp.ranked_team(a)) == 6)
    chk("Lv.50 4마리를 못 채우면 걸 수 없다", "4마리" in (pvp2.can_start(low) or ""), pvp2.can_start(low))

    print("=== 한 판 ===")
    money0 = items.wallet(a)["money"] if hasattr(items, "wallet") else None
    singles0 = dict(pvp._rating_row(a))
    out = pvp2_routes.random_battle(pvp2_routes.RandomIn(practice=1), ctx(a))
    m = db.q1("SELECT * FROM pvp_match WHERE id=?", (out["matchId"],))
    foe = m["b_id"]
    chk("판은 pvp_match kind 'double'", m["kind"] == "double" and m["a_id"] == a and foe in (b, c), dict(m)["kind"])
    recs = db.q("SELECT user_id, kind, started FROM battle_record WHERE match_id=?", (out["matchId"],))
    chk("  전적은 양쪽에 kind 'double' (건 쪽만 started)", sorted((r["user_id"], r["kind"], r["started"]) for r in recs)
        == sorted([(a, "double", 1), (foe, "double", 0)]), [tuple(r) for r in recs])
    s2a, s2b = pvp2.stat_row(a), pvp2.stat_row(foe)
    chk("  2:2 장부: 건 쪽만 판수가 오른다", s2a["games"] == 1 and s2b["games"] == 0 and s2a["fought"] == 1,
        (s2a["games"], s2b["games"]))
    s1 = pvp._rating_row(a)
    chk("  1:1 장부의 판수 · RP · 하루 판수는 그대로", (s1["games"], s1["rp"], s1["fought"]) ==
        (singles0["games"], singles0["rp"], singles0["fought"]), (s1["games"], s1["rp"], s1["fought"]))
    won = out["a"]["result"] == "win"
    chk("  이기면 500원 (1:1 과 같은 하루 한도 장부에)", (out["a"]["reward"] == 500 and s1["earned"] == 500) if won
        else (out["a"]["reward"] == 0), (out["a"]["result"], out["a"]["reward"], s1["earned"]))
    chk("  응답은 1:1 랜덤 배틀 꼴 (matchId · a/b · rp · rpDelta · tier)", all(k in out["a"] for k in
        ("result", "rp", "rpDelta", "tier", "tierKr", "myLeft", "foeLeft")) and out["kind"] == "double")

    print("=== 다시 보기 ===")
    va, vb = pvp.match_view(a, out["matchId"]), pvp.match_view(foe, out["matchId"])
    ev = va["events"]
    chk("kind 'double' · 첫 사건 teams(4 · 4) · 끝 사건 match", va["kind"] == "double" and ev[0]["t"] == "teams"
        and len(ev[0]["me"]) == 4 and len(ev[0]["foe"]) == 4 and ev[-1]["t"] == "match", (va["kind"], ev[0]["t"], ev[-1]))
    pos = [e.get("at") for e in ev if e.get("at")]
    chk("  자리는 보는 사람 시점 (me0 · me1 · foe0 · foe1)", pos and set(pos) <= {"me0", "me1", "foe0", "foe1"}, set(pos))
    chk("  a 의 me0 은 b 의 foe0", [e.get("at") for e in vb["events"] if e.get("t") == "switch"][:4]
        == [{"me0": "foe0", "me1": "foe1", "foe0": "me0", "foe1": "me1"}[p] for p in
            [e.get("at") for e in ev if e.get("t") == "switch"][:4]])
    chk("  상대 포켓몬의 도구는 실리지 않는다", not any("held" in (e.get("mon") or {}) for e in ev
                                          if e.get("t") == "switch" and e.get("who") == "foe"))
    chk("  레벨 상한 안내 (levelCap 50)", va["levelCap"] == season.LEVEL_CAP)

    print("=== 전적 · 순위가 섞이지 않는다 ===")
    singles_rec = pvp_routes.records(30, ctx(a))["records"]
    doubles_rec = pvp2_routes.records(30, ctx(a))["records"]
    chk("1:1 전적에는 2:2 판이 없다", not any(r["kind"] == "double" for r in singles_rec), [r["kind"] for r in singles_rec])
    chk("2:2 전적에는 2:2 판만 · 다시 붙기는 없다", doubles_rec and all(r["kind"] == "double" for r in doubles_rec)
        and not any(r["canFight"] for r in doubles_rec), [(r["kind"], r["canFight"]) for r in doubles_rec])
    for _ in range(5):
        db.run("UPDATE rank2_stat SET fought=0 WHERE user_id=?", (a,))
        db.run("DELETE FROM battle_record WHERE user_id=? AND kind='double'", (a,))   # (같은 상대 30분 막이를 풀려고)
        pvp2_routes.random_battle(pvp2_routes.RandomIn(practice=1), ctx(a))
    r2 = pvp2_routes.ranking(50, ctx(a))
    chk("배치 5판을 마치면 2:2 순위표에 오른다", any(x["userId"] == a for x in r2["ranking"]) and r2["fmt"] == "double"
        and r2["me"]["games"] >= 5 and r2["me"]["fight"]["dailyBattles"] == 20, [x["userId"] for x in r2["ranking"]])
    chk("  1:1 순위표에는 안 오른다", not any(x["userId"] == a for x in pvp.ranking(50, a)))

    print("=== 연습판 · 막이 ===")
    db.run("UPDATE rank2_stat SET fought=20, fought_day=? WHERE user_id=?", (pvp._today(), a))
    db.run("DELETE FROM battle_record WHERE user_id=? AND kind='double'", (a,))
    chk("20판을 다 쓰면 옛 앱 꼴(practice 0)은 막힌다", status(pvp2_routes.random_battle, pvp2_routes.RandomIn(practice=0),
                                                       ctx(a))[0] == 409)
    before = pvp2.stat_row(a)
    out = pvp2_routes.random_battle(pvp2_routes.RandomIn(practice=1), ctx(a))
    after = pvp2.stat_row(a)
    chk("  새 앱은 연습판 - RP · 판수 그대로", out["practice"] and (after["rp"], after["games"]) == (before["rp"], before["games"])
        and out["a"]["rpDelta"] == 0, (out["practice"], before["rp"], after["rp"]))
    pvp_routes._busy.add(a)
    code, why = status(pvp2_routes.random_battle, pvp2_routes.RandomIn(practice=1), ctx(a))
    pvp_routes._busy.discard(a)
    chk("1:1 을 계산하는 동안에는 2:2 도 못 건다 (같은 막이)", code == 409 and "계산" in str(why), (code, why))

    print("=== 상대 고르기 ===")
    db.run("DELETE FROM battle_record WHERE user_id=? AND kind='double'", (a,))
    got = set(pvp2.find_opponent(a, random.Random(s)) for s in range(30))
    chk("나 · Lv.50 4마리를 못 채운 사람은 안 뽑는다", a not in got and low not in got and got <= {b, c}, got)
    db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (b, a, pvp._iso()))
    got = set(pvp2.find_opponent(a, random.Random(s)) for s in range(30))
    chk("  나를 막은 사람은 안 뽑는다", b not in got and got == {c}, got)
    pvp2.run_match(a, c)
    chk("  30분 안에 만난 사람은 안 뽑는다 (남은 사람이 없으면 None)", pvp2.find_opponent(a) is None)

    print("=== 검토에서 나온 것 (11/30) ===")
    db.run("DELETE FROM friend_block")
    db.run("DELETE FROM battle_record")
    pvp2.run_match(b, c)
    chk("2:2 판은 1:1 의 같은 상대 쿨타임 · 건너뛰기에 안 든다", c not in pvp._recent_foes(b)
        and c not in pvp._last_met(b, 60 * 24) and "30분" not in (pvp.can_fight(b, c, "random") or ""),
        (pvp._recent_foes(b), pvp.can_fight(b, c, "random")))
    n_double = db.q1("SELECT COUNT(*) n FROM battle_record WHERE user_id=? AND kind='double'", (b,))["n"]
    pvp.clear_records(b)
    chk("1:1 전적 지우기는 2:2 전적(과 그 쿨타임)을 안 지운다", n_double > 0 and db.q1(
        "SELECT COUNT(*) n FROM battle_record WHERE user_id=? AND kind='double'", (b,))["n"] == n_double)
    d_ids = mkuser("라온", TEAMS[2])[1]
    d = db.q1("SELECT user_id FROM pokemon WHERE id=?", (d_ids[0],))["user_id"]
    pvp2.set_team(d, d_ids[:4])
    db.run("UPDATE pokemon SET on_desktop=0 WHERE id=?", (d_ids[1],))
    from app import expedition
    try:
        expedition.send(d, d_ids[1], expedition.X.PLACES[0]["id"], expedition.X.HOURS[0])
        sent = True
    except Exception as e:                                  # noqa: BLE001
        sent = "2:2" not in str(getattr(e, "detail", e))
    chk("2:2 팀에 든 포켓몬은 탐험에 못 보낸다", sent is False, sent)
    db.run("INSERT INTO expedition (user_id, pokemon_id, state, place, hours, started_at, ends_at, grade, score)"
           " VALUES (?,?, 'out', 'forest', 1, ?, ?, 'C', 1)", (d, d_ids[2], pvp._iso(), pvp._iso()))
    chk("  (이미 나가 있으면) 그 포켓몬은 2:2 에 안 나간다 · 걸 수도 없다", d_ids[2] not in [m["id"] for m in pvp2.team(d)]
        and pvp2.can_start(d) is not None, ([m["id"] for m in pvp2.team(d)], pvp2.can_start(d)))
    out = pvp2.run_match(a, b)
    ev = pvp.unpack(db.q1("SELECT log FROM pvp_match WHERE id=?", (out["matchId"],))["log"])
    chk("다시 보기 글에 진짜 이름이 들어간다 (A · B 가 아니다)", any("나래" in (e.get("text") or "") for e in ev)
        and not any(" B 님" in (e.get("text") or "") or (e.get("text") or "").startswith("B 님") for e in ev),
        [e.get("text") for e in ev if e.get("t") in ("intro", "over")])
    db.run("UPDATE rank2_stat SET rp=?, peak_rp=? WHERE user_id=?", (777, 777, b))
    db.run("UPDATE rank_stat SET rp=0 WHERE user_id=?", (b,))
    v = pvp.match_view(a, out["matchId"])
    chk("2:2 다시 보기 이름표의 티어는 2:2 RP 로", v["foe"].get("tier") == season.tier_of(777), v["foe"].get("tier"))

    print("\n%d OK, %d FAIL" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
