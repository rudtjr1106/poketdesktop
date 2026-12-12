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
  8. 두 사람씩 (12/1): 한 판에 네 사람 (나 + 짝 대 상대 둘) · 셋이 안 되면 409 · 짝은 두 편의 RP 합이 가깝게 · 짝이었던
     사람도 30분 막이에 든다 · 점수는 건 사람만 (기대치는 편의 평균) · 넷 다 전적 · 다시 보기 (trainers · you · 짝의 도구는
     안 보인다) · 안 본 대전 · 봤다.
  9. 시즌 8 (12/13, config.DOUBLE_SOLO_FROM): 한 사람 대 한 사람 · 편마다 자기 6마리. 팀은 꼭 6마리 (시즌 7 의 4마리 팀은
     못 쓴다 - 랭크 팀의 앞 6마리 · staleTeam) · 상대는 한 명 (1:1 과 같은 막 - 운영자 · 막은 사람 · RP 띠 · 6마리 못
     채운 사람 빼고, 없으면 409) · 점수는 건 사람만 · 다시 보기는 편마다 한 사람 (6 · 6) · 시즌 7 네 사람 판은 그대로.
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


def recs_of(mid):
    return dict((r["user_id"], r) for r in db.q("SELECT * FROM battle_record WHERE match_id=?", (mid,)))


def main():
    db.init()
    # 앞쪽은 시즌 7 (네 사람 · 4마리) 의 검사다 - 서버가 시즌 8 로 올라가도(0400) 그대로 돌게 시즌 번호를 7 로 둔다.
    # 시즌 8 (한 사람 · 6마리) 은 맨 뒤 season8() 이 config.DOUBLE_SOLO_FROM 을 내려 본다.
    season.SEASON = 7
    a, a_ids = mkuser("가람", TEAMS[0])
    b, b_ids = mkuser("나래", TEAMS[1])
    c, c_ids = mkuser("다솜", TEAMS[2])
    low, _ = mkuser("새싹", TEAMS[3], level=20)
    # 2:2 는 네 사람이 모여야 붙는다 (12/1) - 나 말고 넷을 더 둔다 (셋을 고를 때 고를 것이 남게)
    maru, _ = mkuser("마루", TEAMS[0])
    bada, _ = mkuser("바다", TEAMS[1])
    from common import double_ai as DA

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

    print("=== 한 판 (네 사람) ===")
    singles0 = dict(pvp._rating_row(a))
    others = (b, c, maru, bada)
    money0 = dict((u, db.q1("SELECT money FROM users WHERE id=?", (u,))["money"]) for u in others)
    out = pvp2_routes.random_battle(pvp2_routes.RandomIn(practice=1), ctx(a))
    m = db.q1("SELECT * FROM pvp_match WHERE id=?", (out["matchId"],))
    foe, partner, foe2 = m["b_id"], m["a2_id"], m["b2_id"]
    four = (a, partner, foe, foe2)
    chk("판은 pvp_match kind 'double' · 네 사람 (나 · 짝 · 상대 둘이 다 다르고 2:2 팀을 갖춘 사람)",
        m["kind"] == "double" and m["a_id"] == a and len(set(four)) == 4 and set(four[1:]) <= set(others),
        (m["kind"], four))
    chk("  응답에 짝 · 둘째 상대 (이름까지)", out["partner"]["userId"] == partner and out["b2"]["userId"] == foe2
        and out["partner"]["name"] == m["a2_name"] and out["partner"]["started"] is False, out.get("partner"))
    recs = db.q("SELECT user_id, kind, started FROM battle_record WHERE match_id=?", (out["matchId"],))
    chk("  전적은 넷 다 kind 'double' (건 쪽만 started)", sorted((r["user_id"], r["kind"], r["started"]) for r in recs)
        == sorted([(a, "double", 1), (partner, "double", 0), (foe, "double", 0), (foe2, "double", 0)]),
        [tuple(r) for r in recs])
    s2a = pvp2.stat_row(a)
    chk("  2:2 장부: 건 쪽만 판수가 오른다 (짝 · 상대는 판수 · 하루 판수 · RP 그대로)", s2a["games"] == 1
        and s2a["fought"] == 1 and all((pvp2.stat_row(u)["games"], pvp2.stat_row(u)["fought"], pvp2.stat_row(u)["rp"])
                                       == (0, 0, 0) for u in four[1:]), [dict(pvp2.stat_row(u)) for u in four[1:]])
    chk("  짝 · 상대의 돈은 그대로", all(db.q1("SELECT money FROM users WHERE id=?", (u,))["money"] == money0[u]
                                for u in four[1:]))
    # 이 뒤로는 수읽기를 끈다 - 판 하나가 몇 초씩이라 (서버 쪽 뒤처리를 보는 검사다. 수읽기 판은 위 한 판 · test_double_ai)
    DA.SEARCH = False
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
    chk("kind 'double' · 첫 사건 teams(8 · 8 - 사람마다 4마리) · 끝 사건 match", va["kind"] == "double"
        and ev[0]["t"] == "teams" and len(ev[0]["me"]) == 8 and len(ev[0]["foe"]) == 8 and ev[-1]["t"] == "match",
        (va["kind"], ev[0]["t"], ev[-1]))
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

    print("=== 상대 고르기 (세 사람) ===")
    db.run("DELETE FROM battle_record WHERE user_id=? AND kind='double'", (a,))
    groups = [pvp2.find_group(a, random.Random(s)) for s in range(30)]
    got = set(u for grp in groups for u in grp)
    chk("셋은 늘 서로 다른 세 사람 · 나 · Lv.50 4마리를 못 채운 사람은 안 뽑는다",
        all(len(set(grp)) == 3 for grp in groups) and a not in got and low not in got and got <= set(others), got)
    db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (b, a, pvp._iso()))
    groups = [pvp2.find_group(a, random.Random(s)) for s in range(30)]
    chk("  나를 막은 사람은 안 뽑는다 (남은 셋이 모인다)", all(set(grp) == {c, maru, bada} for grp in groups),
        set(u for grp in groups for u in grp))
    db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (c, maru, pvp._iso()))
    chk("  셋 가운데 서로 막은 사이면 못 모은다 (None)", pvp2.find_group(a) is None)
    db.run("DELETE FROM friend_block WHERE user_id=?", (c,))
    code, why = status(pvp2_routes.random_battle, pvp2_routes.RandomIn(practice=1), ctx(low))
    chk("  (Lv.50 4마리를 못 채운 사람은 걸 수도 없다)", code == 409, (code, why))

    print("=== 짝 고르기 · 셋이 안 되면 ===")
    db.run("DELETE FROM friend_block")
    db.run("DELETE FROM battle_record WHERE user_id=? AND kind='double'", (a,))
    # 나 100 · 마루 100 · 다솜 0 · 바다 200 (나래는 멀리 900): 띠 ±100 에 셋 - 짝이 마루면 200 대 200
    for u, rp in ((a, 100), (maru, 100), (c, 0), (bada, 200), (b, 900)):
        pvp2.stat_row(u)
        db.run("UPDATE rank2_stat SET rp=? WHERE user_id=?", (rp, u))
    picks = set(pvp2.find_group(a, random.Random(s)) for s in range(12))
    chk("RP 가 가까운 셋 · 짝은 두 편의 RP 합이 가장 가깝게 (마루와 한 편, 다솜 · 바다가 상대)",
        all(grp[0] == maru and set(grp[1:]) == {c, bada} for grp in picks), picks)
    db.run("UPDATE rank2_stat SET rp=0")
    out = pvp2.run_match(a, maru, c, bada)
    left = set(others) - {maru, c, bada}
    chk("  짝이었던 사람도 30분 막이에 든다 (상대 둘과 함께)", {maru, c, bada} <= set(pvp2._met(a, 30)), pvp2._met(a, 30))
    chk("  남은 사람이 셋이 안 되면 None", len(left) < 3 and pvp2.find_group(a) is None, left)
    code, why = status(pvp2_routes.random_battle, pvp2_routes.RandomIn(practice=1), ctx(a))
    chk("  2:2 랜덤 배틀은 409 · 네 사람이 모여야 한다는 글", code == 409 and "네 사람" in str(why), (code, why))

    print("=== 두 사람씩: 점수 · 전적 · 다시 보기 ===")
    db.run("DELETE FROM battle_record")
    db.run("UPDATE rank2_stat SET fought=0, rp=0, games=0")
    db.run("UPDATE rank2_stat SET rating=? WHERE user_id=?", (1200, maru))
    db.run("UPDATE rank2_stat SET rating=? WHERE user_id=?", (900, c))
    before = dict((u, dict(pvp2.stat_row(u))) for u in (a, maru, c, bada))
    out = pvp2.run_match(a, maru, c, bada, seed=5, practice=False)
    mid = out["matchId"]
    rec = recs_of(mid)
    mons = [pvp.strip_held(pvp.capped(pvp2.team(u)))[0] for u in (a, maru, c, bada)]
    exp = season.expected((before[a]["rating"] + 1200) / 2.0, (900 + before[bada]["rating"]) / 2.0,
                          pvp.power_ratio(mons[0] + mons[1], mons[2] + mons[3]))
    res = rec[a]["result"]
    chk("숨은 점수 기대치는 편의 평균끼리 (건 사람 + 짝 대 상대 둘)",
        rec[a]["delta"] == int(round(pvp.K * (pvp._score(res) - exp))), (rec[a]["delta"], exp, res))
    chk("  점수 · 판수가 움직이는 사람은 건 사람뿐", pvp2.stat_row(a)["games"] == before[a]["games"] + 1
        and all(dict(pvp2.stat_row(u)) == before[u] for u in (maru, c, bada)),
        [(u, dict(pvp2.stat_row(u))["games"]) for u in (maru, c, bada)])
    chk("  넷의 전적: 짝 · 상대 둘 · 이은 이름 (건 사람만 started)",
        (rec[a]["foe_id"], rec[a]["foe2_id"], rec[a]["partner_id"], rec[a]["foe_name"], rec[a]["started"])
        == (c, bada, maru, "다솜 · 바다", 1)
        and (rec[maru]["partner_id"], rec[maru]["foe_name"], rec[maru]["started"], rec[maru]["result"])
        == (a, "다솜 · 바다", 0, res)
        and (rec[c]["foe_id"], rec[c]["foe2_id"], rec[c]["partner_id"], rec[c]["foe_name"], rec[c]["started"])
        == (a, maru, bada, "가람 · 마루", 0)
        and rec[bada]["partner_name"] == "다솜" and rec[c]["result"] == {"win": "lose", "lose": "win"}.get(res, res),
        dict((u, (r["foe_id"], r["foe2_id"], r["partner_id"], r["foe_name"], r["started"])) for u, r in rec.items()))
    for u, mate, foes in ((a, "마루", "다솜 · 바다"), (maru, "가람", "다솜 · 바다"), (c, "바다", "가람 · 마루"),
                          (bada, "다솜", "가람 · 마루")):
        rows = [r for r in pvp2_routes.records(30, ctx(u))["records"] if r["matchId"] == mid]
        chk("  %s 의 2:2 전적에 그 판 (foe '%s' · partner '%s')" % (pvp._name(u), foes, mate),
            len(rows) == 1 and rows[0]["foe"] == foes and rows[0]["partner"] == mate and rows[0]["canReplay"],
            rows[:1])
    views = dict((u, pvp.match_view(u, mid)) for u in (a, maru, c, bada))
    chk("넷 다 다시 볼 수 있다 · 남은 못 본다", all(views.values()) and pvp.match_view(b, mid) is None)
    va, vp, vc = views[a], views[maru], views[c]
    chk("  me · foe · partner 이름 (상대는 둘을 이어서)", (va["me"]["name"], va["foe"]["name"], va["partner"]["name"])
        == ("가람", "다솜 · 바다", "마루") and (vc["me"]["name"], vc["foe"]["name"], vc["partner"]["name"])
        == ("다솜", "가람 · 마루", "바다"), (va["me"], va["foe"], va["partner"]))
    tr_a, tr_c = va["trainers"], vc["trainers"]
    chk("  trainers: 내 편 [나, 짝] · 상대 편 - 팀 자리 · you 는 보는 사람에게만 · 2:2 티어",
        [x["name"] for x in tr_a["me"]] == ["가람", "마루"] and [x["name"] for x in tr_a["foe"]] == ["다솜", "바다"]
        and tr_a["me"][0].get("you") is True and not any(x.get("you") for x in tr_a["me"][1:] + tr_a["foe"])
        and tr_a["me"][0]["slots"] == [0, 1, 2, 3] and tr_a["me"][1]["slots"] == [4, 5, 6, 7]
        and [x["name"] for x in tr_c["me"]] == ["다솜", "바다"] and tr_c["me"][0].get("you") is True
        and all("tier" in x for x in tr_a["me"] + tr_a["foe"]), tr_a)
    chk("  점수 · 상금은 보는 사람 것 (불려 온 짝은 0)", vp["rpDelta"] == 0 and vp["reward"] == 0
        and va["rpDelta"] == rec[a]["rp_delta"] and va["reward"] == out["a"]["reward"], (vp["rpDelta"], vp["reward"]))
    chk("  started: 건 사람만 참 (짝 · 상대 둘은 불려 간 판)", va["started"] is True
        and all(views[u]["started"] is False for u in (maru, c, bada)), [views[u].get("started") for u in views])
    chk("  결과는 편으로 (짝은 나와 같고 상대는 반대)", va["result"] == vp["result"] == res
        and vc["result"] == views[bada]["result"] == {"win": "lose", "lose": "win"}.get(res, res))

    def held_seen(v):
        """보는 사람이 본 switch 의 도구 - {(편, 팀 자리): 도구가 실렸나}."""
        return dict(((x["who"], x["slot"]), "held" in (x.get("mon") or {})) for x in v["events"] if x.get("t") == "switch")
    hp, ha, hc = held_seen(vp), held_seen(va), held_seen(vc)
    chk("  짝의 포켓몬은 도구가 안 보인다 (짝에게도 · 상대에게도) · 내 것만 보인다",
        all(v is False for (w, s), v in hp.items() if w == "foe" or s < 4)
        and all(v is True for (w, s), v in hp.items() if w == "me" and s >= 4)
        and all(v is False for (w, s), v in ha.items() if w == "foe" or s >= 4)
        and all(v is True for (w, s), v in ha.items() if w == "me" and s < 4)
        and all(v is False for (w, s), v in hc.items() if w == "foe" or s >= 4)
        and any(v for v in hp.values()) and any(v for v in ha.values()), (hp, ha))
    sw = [x for x in va["events"] if x.get("t") == "switch"]
    chk("  내보내기 글: 내 것은 '가랏!', 짝 · 상대는 주인 이름 · tr 이 팀 자리의 주인과 맞다",
        all(x["text"].startswith("가랏!") for x in sw if x["who"] == "me" and x["slot"] < 4)
        and all(x["text"].startswith("마루 님은") for x in sw if x["who"] == "me" and x["slot"] >= 4)
        and all(x["text"].startswith(("다솜 님은", "바다 님은")) for x in sw if x["who"] == "foe")
        and all(x["tr"] == (0 if x["slot"] < 4 else 1) for x in sw), [x["text"] for x in sw][:6])
    chk("  처음 나오는 넷은 사람마다 첫 포켓몬 (0 자리 = 첫 사람, 1 자리 = 짝)",
        sorted((x["at"], x["slot"]) for x in sw[:4]) == [("foe0", 0), ("foe1", 4), ("me0", 0), ("me1", 4)],
        [(x["at"], x["slot"]) for x in sw[:4]])
    unseen = pvp.unseen(maru)
    chk("짝 · 상대 둘에게 안 본 대전으로 뜬다 (상대는 이은 이름 · partner)", any(
        x["id"] == mid and x["foe"] == "다솜 · 바다" and x["partner"] == "가람" and not x["attacked"] for x in unseen)
        and all(any(x["id"] == mid for x in pvp.unseen(u)) for u in (c, bada)), unseen[:1])
    n0 = pvp.unseen_count(maru)
    chk("  봤다고 하면 그 사람 것만 지워진다 (a2_seen)", pvp.mark_seen(maru, mid) and pvp.unseen_count(maru) == n0 - 1
        and db.q1("SELECT a2_seen, b2_seen FROM pvp_match WHERE id=?", (mid,))["b2_seen"] == 0
        and pvp.mark_seen(b, mid) is False, pvp.unseen_count(maru))
    plan = " ".join(str(tuple(r)) for r in db.q("EXPLAIN QUERY PLAN SELECT COUNT(*) c FROM pvp_match WHERE "
                                                + pvp._UNSEEN, (1, 1, 1, 1)))
    chk("  안 본 대전 수는 넷 다 색인으로 찾는다", all(ix in plan for ix in ("idx_pvp_match_a_seen", "idx_pvp_match_b_seen",
                                                                "idx_pvp_match_a2_seen", "idx_pvp_match_b2_seen")), plan)

    print("=== 검토에서 나온 것 (11/30) ===")
    db.run("DELETE FROM friend_block")
    db.run("DELETE FROM battle_record")
    pvp2.run_match(b, c, maru, bada)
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
    out = pvp2.run_match(a, c, b, maru)
    ev = pvp.unpack(db.q1("SELECT log FROM pvp_match WHERE id=?", (out["matchId"],))["log"])
    chk("다시 보기 글에 진짜 이름이 들어간다 (A · B 가 아니다)", any("나래" in (e.get("text") or "") for e in ev)
        and not any(" B 님" in (e.get("text") or "") or (e.get("text") or "").startswith("B 님") for e in ev),
        [e.get("text") for e in ev if e.get("t") in ("intro", "over")])
    over = [e for e in ev if e.get("t") == "over"]
    chk("  이긴 글은 편의 두 사람 ('가람 · 다솜' / '나래 · 마루')", over and over[-1].get("result") in ("a", "b", "draw")
        and (over[-1]["result"] == "draw" or ("가람 · 다솜" if over[-1]["result"] == "a" else "나래 · 마루")
             in over[-1]["text"]), over[-1:])
    db.run("UPDATE rank2_stat SET rp=?, peak_rp=? WHERE user_id=?", (777, 777, b))
    db.run("UPDATE rank_stat SET rp=0 WHERE user_id=?", (b,))
    v = pvp.match_view(a, out["matchId"])
    chk("2:2 다시 보기 이름표의 티어는 2:2 RP 로", v["foe"].get("tier") == season.tier_of(777)
        and v["trainers"]["foe"][0].get("tier") == season.tier_of(777), v["foe"].get("tier"))

    # 한 사람이 두 자리였던 예전 2:2 판 (앱에 남은 것 · a2 가 없다): 예전 꼴 그대로 (두 사람만 · trainers 없이)
    old = DA.simulate(deps.dex(), pvp.strip_held(pvp.capped(pvp2.team(a)))[0], pvp.strip_held(pvp.capped(pvp2.team(b)))[0],
                      seed=9, names=("가람", "나래"), search=False)
    mid = db.run("INSERT INTO pvp_match (kind, a_id, b_id, a_name, b_name, winner, turns, seed, engine, log, created_at)"
                 " VALUES ('double',?,?,'가람','나래',NULL,?,9,'',?,?)",
                 (a, b, old["turns"], pvp.pack(old["events"]), pvp._iso())).lastrowid
    vo = pvp.match_view(b, mid)
    chk("예전(한 사람이 두 자리) 2:2 다시 보기는 예전 꼴 - b 시점 · trainers 없음 · 남은 못 본다",
        vo and vo["me"]["name"] == "나래" and vo["foe"]["name"] == "가람" and "trainers" not in vo
        and "partner" not in vo and vo["events"][0]["t"] == "teams" and len(vo["events"][0]["me"]) == 4
        and pvp.match_view(c, mid) is None and pvp.unseen_count(b) >= 1, vo and sorted(vo))

    four_mid = db.q1("SELECT id FROM pvp_match WHERE a2_id IS NOT NULL ORDER BY id DESC LIMIT 1")["id"]
    season8(a, b, c, low, maru, bada, d, d_ids, four_mid)

    print("\n%d OK, %d FAIL" % (OK, FAIL))
    return 1 if FAIL else 0


def season8(a, b, c, low, maru, bada, d, d_ids, four_mid):
    """시즌 8 (12/13): 2:2 는 한 사람 대 한 사람 · 편마다 자기 6마리 (pvp2.solo, config.DOUBLE_SOLO_FROM)."""
    from common import double_ai as DA
    print("=== 시즌 8: 한 사람 대 한 사람 (6마리) ===")
    chk("여는 때 config.DOUBLE_SOLO_FROM = 8 · 시즌 7 은 네 사람 그대로", config.DOUBLE_SOLO_FROM == 8
        and season.SEASON < 8 and not pvp2.solo() and pvp2.team_size() == 4, (config.DOUBLE_SOLO_FROM, season.SEASON))
    v7 = pvp2_routes.get_team(ctx(c))
    chk("  시즌 7 팀 응답: size 4 · solo 거짓 · lead 1 (앱이 네 사람 글을 고른다)",
        (v7["size"], v7["solo"], v7["lead"], "staleTeam" in v7) == (4, False, 1, False), v7.get("size"))
    s7 = season.SEASON
    season.SEASON = 8
    chk("  시즌 번호를 부를 때 읽는다 (시즌 8 이면 한 사람)", pvp2.solo() and pvp2.team_size() == 6)
    season.SEASON = s7
    config.DOUBLE_SOLO_FROM = season.SEASON          # 이 뒤로는 시즌 8 처럼

    db.run("DELETE FROM battle_record")
    db.run("DELETE FROM friend_block")
    db.run("DELETE FROM expedition")
    db.run("UPDATE pokemon SET on_desktop=1 WHERE id=?", (d_ids[1],))
    db.run("UPDATE rank2_stat SET fought=0, rp=0, games=0, rating=?", (pvp.BASE_RATING,))
    five, five_ids = mkuser("다섯", TEAMS[2][:5])          # 시즌 7 에는 4마리를 채우지만 6마리는 못 채운다
    op, _ = mkuser("운영", TEAMS[1])
    hidden0 = config.RANK_HIDDEN
    config.RANK_HIDDEN = ("운영",)

    print("=== 시즌 8: 팀 ===")
    v = pvp2_routes.get_team(ctx(c))
    chk("정하지 않았으면 랭크 팀(바탕화면 파티)의 앞 6마리 · size 6 · solo · lead 2",
        (v["size"], v["maxParty"], v["rankMin"]["count"], v["solo"], v["lead"]) == (6, 6, 6, True, 2)
        and v["registered"] is False and len(v["ids"]) == 6 and v["rankReady"] is True and "staleTeam" not in v,
        (v["size"], v["ids"], v.get("solo"), v.get("lead")))
    db.run("DELETE FROM rank2_team WHERE user_id=?", (d,))
    for pos, pid in enumerate(d_ids[:4]):           # 시즌 7 에 정해 둔 4마리 팀 (시즌 8 이 열린 뒤에도 DB 에 남아 있다)
        db.run("INSERT INTO rank2_team (user_id, pos, pokemon_id) VALUES (?,?,?)", (d, pos, pid))
    v = pvp2_routes.get_team(ctx(d))
    chk("시즌 7 의 4마리 팀은 못 쓴다 - 정하지 않은 것처럼 랭크 팀의 앞 6마리 · staleTeam 4",
        v["registered"] is False and v["ids"] == d_ids[:6] and v.get("staleTeam") == 4 and v["rankReady"] is True
        and pvp2.team_ids(d) == [] and [m["id"] for m in pvp2.team(d)] == d_ids[:6], (v["ids"], v.get("staleTeam")))
    s = pvp2.summary(d)
    chk("  장부(랭크 창)에도 staleTeam 4 · teamMax 6 · 걸 수 있다", s.get("staleTeam") == 4 and s["teamMax"] == 6
        and s["teamRegistered"] is False and s["solo"] is True and pvp2.can_start(d, True) is None,
        (s.get("staleTeam"), s["teamMax"], pvp2.can_start(d, True)))
    db.run("UPDATE pokemon SET on_desktop=0 WHERE id=?", (d_ids[0],))
    from app import expedition
    try:
        expedition.send(d, d_ids[0], expedition.X.PLACES[0]["id"], expedition.X.HOURS[0])
        why = ""
    except Exception as e:                                  # noqa: BLE001
        why = str(getattr(e, "detail", e))
    chk("  못 쓰는 옛 팀의 포켓몬은 탐험을 막지 않는다", "2:2" not in why, why)
    db.run("DELETE FROM expedition")
    db.run("UPDATE pokemon SET on_desktop=1 WHERE id=?", (d_ids[0],))
    for ids, label in ((d_ids[:4], "4마리"), (d_ids[:5], "5마리")):
        code, why = status(pvp2_routes.put_team, pvp2_routes.TeamIn(ids=ids), ctx(d))
        chk("%s는 400 (꼭 6마리)" % label, code == 400 and "6마리" in str(why), (code, why))
    order = [d_ids[5], d_ids[4], d_ids[3], d_ids[2], d_ids[1], d_ids[0]]
    v = pvp2_routes.put_team(pvp2_routes.TeamIn(ids=order), ctx(d))
    chk("6마리를 정하면 그 차례대로 · staleTeam 이 사라진다", v["registered"] and v["ids"] == order
        and "staleTeam" not in v and [m["id"] for m in pvp2.team(d)] == order, (v["ids"], v.get("staleTeam")))
    chk("Lv.50 6마리를 못 채우면 걸 수 없다 (5마리 · Lv.20)", "6마리" in (pvp2.can_start(five, True) or "")
        and "6마리" in (pvp2.can_start(low, True) or ""), (pvp2.can_start(five, True), pvp2.can_start(low, True)))
    r2 = pvp2_routes.ranking(50, ctx(a))
    chk("순위표 규칙: teamSize 6 · rankMin 6 · solo · lead 2", (r2["rules"]["teamSize"], r2["rules"]["rankMin"]["count"],
        r2["rules"]["solo"], r2["rules"]["lead"]) == (6, 6, True, 2), r2["rules"].get("teamSize"))

    print("=== 시즌 8: 상대 고르기 ===")
    eligible = {b, c, maru, bada, d}
    picks = [pvp2.find_opponent(a, random.Random(s)) for s in range(40)]
    chk("상대는 한 명 · 6마리 2:2 팀을 갖춘 사람만 (나 · 운영자 · 5마리 · Lv.20 은 안 뽑는다)",
        all(isinstance(p, int) for p in picks) and set(picks) <= eligible and len(set(picks)) >= 2, set(picks))
    chk("  운영자는 걸 수도 없다", pvp2.can_start(op, True) == pvp.HIDDEN_TEXT and pvp2.find_opponent(op) is None)
    db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (b, a, pvp._iso()))
    db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (a, c, pvp._iso()))
    picks = set(pvp2.find_opponent(a, random.Random(s)) for s in range(40))
    chk("  막은 사람 · 나를 막은 사람은 안 뽑는다", picks and not picks & {b, c}, picks)
    db.run("DELETE FROM friend_block")
    for u, rp in ((a, 300), (maru, 330), (b, 100), (c, 500), (bada, 900), (d, 0)):
        pvp2.stat_row(u)
        db.run("UPDATE rank2_stat SET rp=? WHERE user_id=?", (rp, u))
    picks = set(pvp2.find_opponent(a, random.Random(s)) for s in range(20))
    chk("  RP 가 가까운 띠부터 (±50 안의 마루만)", picks == {maru}, picks)
    db.run("UPDATE rank2_stat SET rp=0")

    print("=== 시즌 8: 한 판 ===")
    others = (b, c, maru, bada, d)
    money0 = dict((u, db.q1("SELECT money FROM users WHERE id=?", (u,))["money"]) for u in others)
    st0 = dict((u, dict(pvp2.stat_row(u))) for u in others)
    a0 = dict(pvp2.stat_row(a))
    DA.SEARCH = True                                # 서버가 도는 그대로 (수읽기) 한 판
    out = pvp2_routes.random_battle(pvp2_routes.RandomIn(practice=1), ctx(a))
    DA.SEARCH = False
    m = db.q1("SELECT * FROM pvp_match WHERE id=?", (out["matchId"],))
    foe = m["b_id"]
    chk("판은 두 사람 (a2 · b2 없음) · 상대는 고를 수 있는 사람 · 응답에 partner · b2 없음",
        m["kind"] == "double" and m["a_id"] == a and foe in eligible and m["a2_id"] is None and m["b2_id"] is None
        and "partner" not in out and "b2" not in out and out["b"]["userId"] == foe, (m["a2_id"], foe, sorted(out)))
    recs = db.q("SELECT user_id, started, partner_id, foe2_id, foe_id FROM battle_record WHERE match_id=?",
                (out["matchId"],))
    chk("  전적은 두 줄 (건 쪽만 started · 짝 · 둘째 상대 없음)", sorted((r["user_id"], r["started"], r["foe_id"]) for r in recs)
        == sorted([(a, 1, foe), (foe, 0, a)]) and all(r["partner_id"] is None and r["foe2_id"] is None for r in recs),
        [tuple(r) for r in recs])
    a1 = pvp2.stat_row(a)
    chk("  점수 · 판수 · 하루 판수는 건 사람만 (상대 장부 · 돈은 그대로)", a1["games"] == a0["games"] + 1
        and a1["fought"] == 1 and all(dict(pvp2.stat_row(u)) == st0[u] for u in others)
        and all(db.q1("SELECT money FROM users WHERE id=?", (u,))["money"] == money0[u] for u in others),
        (a1["games"], [(u, pvp2.stat_row(u)["games"]) for u in others]))
    chk("  응답은 1:1 랜덤 배틀 꼴 (rp · rpDelta · tier · 상대 started 거짓)", all(k in out["a"] for k in
        ("result", "rp", "rpDelta", "tier", "tierKr", "myLeft", "foeLeft")) and out["b"]["started"] is False
        and out["b"]["rpDelta"] == 0)
    va, vb = pvp.match_view(a, out["matchId"]), pvp.match_view(foe, out["matchId"])
    ev = va["events"]
    chk("다시 보기: teams 6 · 6 (편마다 한 사람 - trainers 없음) · 끝 사건 match", ev[0]["t"] == "teams"
        and len(ev[0]["me"]) == 6 and len(ev[0]["foe"]) == 6 and "trainers" not in ev[0] and "trainers" not in va
        and ev[-1]["t"] == "match", (len(ev[0]["me"]), len(ev[0]["foe"]), sorted(va)))
    chk("  처음 나오는 둘은 팀의 1 · 2번 (편마다)", sorted((e["at"], e["slot"]) for e in
        [x for x in ev if x.get("t") == "switch"][:4]) == [("foe0", 0), ("foe1", 1), ("me0", 0), ("me1", 1)],
        [(x["at"], x["slot"]) for x in ev if x.get("t") == "switch"][:4])
    chk("  상대도 볼 수 있다 - 내 시점 · started 거짓 · RP 0 · 상대 포켓몬의 도구는 안 보인다",
        vb and vb["me"]["name"] == pvp._name(foe) and vb["foe"]["name"] == "가람" and vb["started"] is False
        and vb["rpDelta"] == 0 and va["started"] is True
        and not any("held" in (x.get("mon") or {}) for x in vb["events"] if x.get("t") == "switch" and x["who"] == "foe")
        and pvp.match_view(low, out["matchId"]) is None, vb and (vb["me"], vb["started"]))
    chk("  상대에게 안 본 대전으로 뜬다", any(x["id"] == out["matchId"] and not x["attacked"] for x in pvp.unseen(foe)))
    rows = [r for r in pvp2_routes.records(30, ctx(foe))["records"] if r["matchId"] == out["matchId"]]
    chk("  상대의 2:2 전적에 불려 간 판으로 (partner 없음)", len(rows) == 1 and rows[0]["started"] is False
        and rows[0]["partner"] is None and rows[0]["foe"] == "가람", rows[:1])
    chk("  전적 장부에 solo · teamMax 6", pvp2_routes.records(30, ctx(a))["summary"]["solo"] is True
        and pvp2_routes.records(30, ctx(a))["summary"]["teamMax"] == 6)
    db.run("UPDATE rank2_stat SET fought=0 WHERE user_id=?", (d,))
    out = pvp2.run_solo(d, a, seed=3, practice=False)
    md = db.q1("SELECT log FROM pvp_match WHERE id=?", (out["matchId"],))
    head = pvp.unpack(md["log"])[0]
    chk("  정해 둔 6마리가 그 차례대로 싸운다", [x["species"] for x in head["me"]]
        == [db.q1("SELECT species FROM pokemon WHERE id=?", (i,))["species"] for i in order], head["me"][:2])

    print("=== 시즌 8: 붙을 사람이 없으면 · 시즌 7 판 다시 보기 ===")
    db.run("DELETE FROM battle_record")
    for u in (b, c, maru, bada, d):
        db.run("INSERT INTO friend_block (user_id, target_id, created_at) VALUES (?,?,?)", (a, u, pvp._iso()))
    code, why = status(pvp2_routes.random_battle, pvp2_routes.RandomIn(practice=1), ctx(a))
    chk("상대가 없으면 409 · 한 사람 글 (네 사람 글이 아니다)", code == 409 and "상대가 없습니다" in str(why)
        and "6마리" in str(why) and "네 사람" not in str(why), (code, why))
    db.run("DELETE FROM friend_block")
    v4 = pvp.match_view(a, four_mid)
    chk("시즌 7 의 네 사람 판은 시즌 8 에도 그대로 다시 본다 (trainers · 8 · 8)", v4 and len(v4["trainers"]["me"]) == 2
        and len(v4["events"][0]["me"]) == 8 and v4["partner"]["name"], v4 and sorted(v4))
    config.RANK_HIDDEN = hidden0
    config.DOUBLE_SOLO_FROM = 8


if __name__ == "__main__":
    sys.exit(main())
