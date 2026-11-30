# -*- coding: utf-8 -*-
"""시즌 6 -> 7 전환 (손질 0390) 과 시즌 7 의 규칙표 (2026-12-01).

    python server/test_season7.py

서버를 띄우지 않는다. 임시 DB 에 모듈을 직접 붙인다. 못 박는 것:

  1. 시즌 6 순위(RP 순)를 명예의 전당에 옮긴다. 배치를 마친 사람만.
  2. 보상은 **도달한 최고 티어**로, 챔피언·사천왕은 끝날 때의 자리로 준다 (선물함). 맨 위 다섯 자리에는 기술머신
     뽑기권도 (1등 타입 확정 · 2~5등 랜덤, season.S6_ITEMS).
  3. 그다음에 RP 를 0, 숨은 점수를 1000 쪽으로 절반만 남긴다. 친구 전적은 그대로.
  4. 두 번 돌려도 선물을 또 넣지 않는다.
  5. 2:2 랭크 장부(rank2_stat)는 건드리지 않는다 - 시즌 7 에 처음 열려 시즌 6 기록이 없다.
  6. 시즌 7 의 날짜 · 규칙표 · 칭호 목록이 시즌 7 것으로 나온다. 랭크 규칙은 시즌 6 그대로(rules_v5), 길드전은 1:1.
     시즌 7 에 여는 것(낚시 · 열매 텃밭 · 숨바꼭질 · 2:2 랭크)이 이제 열린다.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-season7-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")
# 시즌 7 에 여는 것들은 기본값(7)으로 본다 - 로컬에서 미리 열어 둔 값이 남아 있으면 '열렸다' 가 거짓으로 맞는다.
for _k in ("POKET_FISH_FROM", "POKET_GARDEN_FROM", "POKET_HIDE_FROM", "POKET_DOUBLE_RANK_FROM"):
    os.environ.pop(_k, None)

from app import achievements, config, db, fishing, garden, guild_war as GW, items, migrations, pvp, season  # noqa: E402

OK = FAIL = 0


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


def gifts_of(uid, title=migrations.S6_GIFT_TITLE):
    return [(r["kind"], r["item_id"], r["count"]) for r in db.q(
        "SELECT kind, item_id, count FROM gift WHERE user_id=? AND title=? ORDER BY id", (uid, title))]


def has_table(name):
    return db.q1("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)) is not None


def main():
    db.init()

    print("=== 시즌 7 ===")
    chk("시즌 7 은 12/1 ~ 12/15 (2주)", (season.SEASON, season.SEASON_STARTS, season.SEASON_ENDS)
        == (7, "2026-12-01", "2026-12-15"), (season.SEASON, season.SEASON_STARTS, season.SEASON_ENDS))
    chk("랭크 규칙은 시즌 6 그대로 (양쪽 길드전 AI · 같은 도구 한 마리 · 연승 · 연패 ±3)", season.rules_v5()
        and season.rp_bounds() == (20, 3, 15, 3))
    chk("길드전은 1:1 맞대결 그대로", GW.match_mode() is True)
    chk("티어 경계는 그대로", [(k, rp) for k, _n, rp in season.TIERS] == migrations.S6_TIER_RP, season.TIERS)
    rules = season.rules_public()
    chk("규칙표가 시즌 7 것 (날짜 · 칭호)", rules["season"] == 7 and rules["startsAt"] == "2026-12-01"
        and rules["endsAt"] == "2026-12-15"
        and [r["title"] for r in rules["rewards"]]
        == ["시즌 7 챔피언", "시즌 7 사천왕", "시즌 7 마스터볼", "시즌 7 하이퍼볼", "시즌 7 슈퍼볼"],
        [r["title"] for r in rules["rewards"]])
    chk("보상의 틀은 그대로 (챔피언 전설의 알 + 타입 확정 뽑기권 + 관장 등록, 사천왕 환상의 알 + 랜덤 뽑기권)",
        rules["rewards"][0]["egg"] == "전설의 포켓몬 알" and rules["rewards"][1]["egg"] == "환상의 포켓몬 알"
        and [x["id"] for x in rules["rewards"][0]["items"]] == ["RANKTICKETTMTYPE"]
        and [x["id"] for x in rules["rewards"][1]["items"]] == ["RANKTICKETTM"]
        and rules["rewards"][0]["perks"] == ["관장 등록"] and rules["rewards"][2]["egg"] is None, rules["rewards"][:2])
    chk("명패 · 사탕도 그대로 (금빛 · 은빛 · 마스터볼, 사탕은 마스터볼까지 1개)",
        [(r["frame"], r["shiny"]) for r in rules["rewards"]]
        == [("금빛 명패", 1), ("은빛 명패", 1), ("마스터볼 명패", 1), (None, 0), (None, 0)],
        [(r["frame"], r["shiny"]) for r in rules["rewards"]])
    chk("S7 표는 S6 와 같은 틀 (칭호 이름만 s7)", [(t, f, n, e) for t, _ti, f, n, e in season.S7_REWARDS]
        == [(t, f, n, e) for t, _ti, f, n, e in season.S6_REWARDS]
        and season.S7_ITEMS == season.S6_ITEMS and season.S7_PERKS == season.S6_PERKS)
    chk("시즌 7 칭호가 정해져 있다 (길드전 칭호는 없다 - 1:1)",
        all(season.TITLES.get(k) == "시즌 7 " + kr for k, kr in
            (("s7_champion", "챔피언"), ("s7_elite", "사천왕"), ("s7_master", "마스터볼"),
             ("s7_hyper", "하이퍼볼"), ("s7_super", "슈퍼볼")))
        and "s7_guildwar" not in season.TITLES)
    seasonal = [o for o in migrations.ONCE if "season" in o[0]]
    chk("시즌 손질 가운데 맨 끝이 시즌 7 열기",
        seasonal[-1] == ("0390-season7-open", migrations._season7_open), seasonal[-1][0])
    chk("시즌 7 열기는 손질 전체에서도 맨 끝 (0380 다음)",
        [n for n, _f in migrations.ONCE][-2:] == ["0380-gym-move-jiwoo", "0390-season7-open"],
        [n for n, _f in migrations.ONCE][-3:])
    howto = dict((t, (g, can)) for t, g, _how, can in achievements._season_titles())
    chk("칭호 목록: 시즌 7 은 지금 얻을 수 있고 시즌 6 은 지난 시즌",
        howto["s7_champion"][1] and howto["s7_champion"][0] == "랭킹전 시즌 7"
        and not howto["s6_champion"][1] and not howto["s5_guildwar"][1],
        dict((k, howto[k]) for k in ("s7_champion", "s6_champion", "s5_guildwar")))

    print("\n=== 시즌 7 에 여는 것 ===")
    chk("낚시가 열린다 (FISH_FROM = 7)", config.FISH_FROM == 7 and fishing.is_open())
    chk("열매 텃밭이 열린다 (GARDEN_FROM = 7)", config.GARDEN_FROM == 7 and garden.is_open())
    chk("숨바꼭질이 열린다 (HIDE_FROM = 7)", config.HIDE_FROM == 7 and season.SEASON >= config.HIDE_FROM)
    chk("2:2 랭크가 열린다 (DOUBLE_RANK_FROM = 7)",
        getattr(config, "DOUBLE_RANK_FROM", None) == 7 and season.SEASON >= config.DOUBLE_RANK_FROM,
        getattr(config, "DOUBLE_RANK_FROM", None))

    print("\n=== 시즌 6 -> 7 전환 ===")
    # 시즌 6 이 끝난 상태: 마스터볼 여섯(자리는 다섯), 하이퍼·슈퍼·몬스터, 배치 못 마친 사람.
    # 한 명은 한때 마스터볼(peak 620)이었다가 400 으로 내려왔다 - 최고 티어로 받는다.
    s6 = {}
    plan = [("m1", 900, 900), ("m2", 800, 850), ("m3", 700, 700), ("m4", 650, 700),
            ("m5", 640, 640), ("m6", 610, 610), ("fell", 400, 620), ("hy", 360, 380),
            ("su", 200, 240), ("mo", 90, 120)]
    for i, (name, rp, peak) in enumerate(plan):
        u = mkuser("s6_" + name)
        pvp._rating_row(u)
        db.run("UPDATE rank_stat SET rating=?, best=?, games=30, wins=20, losses=10, ranked=1,"
               " rp=?, peak_rp=?, fr_wins=2, earned=500, earned_day='2026-11-30', streak=3,"
               " win_day='2026-11-30' WHERE user_id=?", (1300 - i * 10, 1300 - i * 10, rp, peak, u))
        s6[name] = u
    un = mkuser("s6_unranked")
    pvp._rating_row(un)
    db.run("UPDATE rank_stat SET rating=980, games=2, ranked=0, rp=0 WHERE user_id=?", (un,))
    low = mkuser("s6_low")
    pvp._rating_row(low)
    db.run("UPDATE rank_stat SET rating=801, games=9, ranked=1, rp=10, peak_rp=10 WHERE user_id=?", (low,))
    # 시즌 5 때 받은 선물 · 명예의 전당이 남아 있어도 시즌 6 것과 헷갈리지 않는다
    db.run("INSERT INTO gift (user_id, kind, item_id, count, title, message, created_at)"
           " VALUES (?,?,?,?,?,?,?)", (s6["m1"], "title", "s5_champion", 1, migrations.S5_GIFT_TITLE, "", ""))
    db.run("INSERT INTO season_result (season, user_id, rank, name, rating, rp, tier, games, wins, losses,"
           " draws, title, at) VALUES (5,?,1,'s6_m1',1400,950,'champion',40,30,10,0,'s5_champion','x')",
           (s6["m1"],))
    # 2:2 랭크 장부 (시즌 7 에 처음 연다 - 시험 서버에서 미리 열어 본 줄이라 해도 손질이 지우지 않는다)
    has2 = has_table("rank2_stat")
    if has2:
        db.run("INSERT INTO rank2_stat (user_id, rating, games, wins, losses, draws, streak, best, ranked,"
               " fought_day, fought, rp, peak_rp, win_day, updated_at)"
               " VALUES (?,1111,12,8,4,0,2,1111,1,'2026-11-30',3,222,240,'2026-11-30','x')", (s6["m2"],))

    conn = db.connect()
    note = migrations._season7_open(conn)
    conn.commit()
    print("  (%s)" % note)
    res = dict((r["user_id"], r) for r in db.q("SELECT * FROM season_result WHERE season=6"))
    chk("배치를 마친 11명만 보관 (season=6)", len(res) == 11 and un not in res, len(res))
    chk("RP 1등이 1위 · 챔피언", res[s6["m1"]]["rank"] == 1 and res[s6["m1"]]["tier"] == "champion"
        and res[s6["m1"]]["title"] == "s6_champion", dict(res[s6["m1"]]))
    chk("2~5등은 사천왕 (자리는 넷)", all(res[s6[n]]["tier"] == "elite" for n in ("m2", "m3", "m4", "m5")),
        [res[s6[n]]["tier"] for n in ("m2", "m3", "m4", "m5")])
    chk("여섯째 마스터볼은 자리가 없어 마스터볼", res[s6["m6"]]["tier"] == "master", res[s6["m6"]]["tier"])
    chk("내려온 사람은 최고 티어(마스터볼)로, 순위는 지금 RP 로", res[s6["fell"]]["tier"] == "master"
        and res[s6["fell"]]["rp"] == 400 and res[s6["fell"]]["rank"] == 7, dict(res[s6["fell"]]))
    chk("하이퍼·슈퍼·몬스터", (res[s6["hy"]]["tier"], res[s6["su"]]["tier"], res[s6["mo"]]["tier"],
                          res[low]["tier"]) == ("hyper", "super", "monster", "monster"))
    chk("보관한 숫자 (판수 · 승 · 패 · 숨은 점수)", (res[s6["m1"]]["games"], res[s6["m1"]]["wins"],
                                         res[s6["m1"]]["losses"], res[s6["m1"]]["rating"]) == (30, 20, 10, 1300),
        dict(res[s6["m1"]]))
    old5 = db.q1("SELECT * FROM season_result WHERE season=5 AND user_id=?", (s6["m1"],))
    chk("시즌 5 명예의 전당은 그대로", old5 is not None and old5["rp"] == 950 and old5["title"] == "s5_champion")
    chk("챔피언: 전설의 알 + 칭호 + 금빛 명패 + 사탕 1 + 타입 확정 기술머신 뽑기권",
        gifts_of(s6["m1"]) == [("egg", "legendary", 1), ("title", "s6_champion", 1),
                               ("frame", "gold", 1), ("item", "SHINYCANDY", 1),
                               ("item", "RANKTICKETTMTYPE", 1)], gifts_of(s6["m1"]))
    chk("사천왕: 환상의 알 + 칭호 + 은빛 명패 + 사탕 1 + 랜덤 기술머신 뽑기권",
        all(gifts_of(s6[n]) == [("egg", "mythical", 1), ("title", "s6_elite", 1),
                                ("frame", "silver", 1), ("item", "SHINYCANDY", 1),
                                ("item", "RANKTICKETTM", 1)]
            for n in ("m2", "m3", "m4", "m5")), gifts_of(s6["m5"]))
    chk("마스터볼: 칭호 + 마스터볼 명패 + 사탕 1 (알 없음)",
        all(gifts_of(s6[n]) == [("title", "s6_master", 1), ("frame", "master", 1),
                                ("item", "SHINYCANDY", 1)] for n in ("m6", "fell")), gifts_of(s6["fell"]))
    chk("하이퍼볼·슈퍼볼: 칭호만", gifts_of(s6["hy"]) == [("title", "s6_hyper", 1)]
        and gifts_of(s6["su"]) == [("title", "s6_super", 1)], (gifts_of(s6["hy"]), gifts_of(s6["su"])))
    chk("몬스터볼·배치 못 마친 사람은 없음", gifts_of(s6["mo"]) == [] and gifts_of(un) == []
        and gifts_of(low) == [])
    chk("선물 제목은 '시즌 6 보상'", migrations.S6_GIFT_TITLE == "시즌 6 보상"
        and db.q1("SELECT COUNT(*) c FROM gift WHERE title=?", (migrations.S6_GIFT_TITLE,))["c"]
        == 5 + 5 * 4 + 3 * 2 + 1 + 1, db.q1("SELECT COUNT(*) c FROM gift WHERE title=?",
                                          (migrations.S6_GIFT_TITLE,))["c"])
    chk("시즌 5 선물은 그대로 한 줄", gifts_of(s6["m1"], migrations.S5_GIFT_TITLE) == [("title", "s5_champion", 1)])
    msg = db.q1("SELECT message FROM gift WHERE user_id=? AND title=?",
                (s6["m1"], migrations.S6_GIFT_TITLE))["message"]
    chk("안내: 시즌 6, 자리와 순위, 알, 뽑기권, 관장 등록", "시즌 6" in msg and "챔피언 자리" in msg and "1위" in msg
        and "켜 둔 시간" in msg and "타입 확정 기술머신 뽑기권 1장" in msg and "관장 등록" in msg, msg)
    msg = db.q1("SELECT message FROM gift WHERE user_id=? AND title=?",
                (s6["fell"], migrations.S6_GIFT_TITLE))["message"]
    chk("안내: 최고 티어", "시즌 6 에서 마스터볼 티어까지" in msg and "7위" in msg, msg)

    print("\n=== 점수 ===")
    st = pvp._rating_row(s6["m1"])
    chk("숨은 점수는 1000 쪽으로 절반 (1300 -> 1150)", st["rating"] == 1150 and st["best"] == 1150,
        (st["rating"], st["best"]))
    st_low = pvp._rating_row(low)
    chk("아래쪽도 절반 (801 -> 901)", st_low["rating"] == 901, st_low["rating"])
    chk("RP · 최고 RP · 판수 · 배치 · 연승 · 첫 승 날짜가 비었다",
        (st["rp"], st["peak_rp"], st["games"], st["wins"], st["losses"], st["ranked"], st["streak"],
         st["win_day"]) == (0, 0, 0, 0, 0, 0, 0, ""), dict(st))
    chk("배치 못 마친 사람의 점수도 같이 넘어간다 (980 -> 990)", pvp._rating_row(un)["rating"] == 990)
    chk("친구 전적·오늘 상금은 그대로", st["fr_wins"] == 2 and st["earned"] == 500)
    chk("자리가 비었다 (마스터볼이 없다)", season.seats() == {})
    if has2:
        r2 = db.q1("SELECT * FROM rank2_stat WHERE user_id=?", (s6["m2"],))
        chk("2:2 랭크 장부(rank2_stat)는 그대로 (시즌 7 에 처음 연다)",
            (r2["rating"], r2["rp"], r2["peak_rp"], r2["games"], r2["ranked"], r2["streak"], r2["win_day"])
            == (1111, 222, 240, 12, 1, 2, "2026-11-30"), dict(r2))
    else:
        print("  (rank2_stat 이 없다 - 2:2 랭크 장부 확인은 건너뜀)")

    print("\n=== 두 번 돌려도 ===")
    n_gift = db.q1("SELECT COUNT(*) c FROM gift")["c"]
    n_res = db.q1("SELECT COUNT(*) c FROM season_result WHERE season=6")["c"]
    migrations._season7_open(conn)
    conn.commit()
    chk("선물을 또 넣지 않는다", db.q1("SELECT COUNT(*) c FROM gift")["c"] == n_gift, n_gift)
    chk("순위표도 그대로다", db.q1("SELECT COUNT(*) c FROM season_result WHERE season=6")["c"] == n_res
        and db.q1("SELECT tier FROM season_result WHERE season=6 AND user_id=?", (s6["m1"],))["tier"] == "champion")

    print("\n=== 받기 ===")
    got = [x for x in items.gift_claim(s6["m1"])]
    kinds = [x["kind"] for x in got]
    chk("챔피언이 켜면 시즌 6 선물 다섯 줄을 받는다 (+ 남아 있던 시즌 5 칭호)", kinds.count("egg") == 1
        and "frame" in kinds and kinds.count("item") == 2 and kinds.count("title") == 2, kinds)
    titles_owned = [t["id"] for t in season.owned(s6["m1"])[0]]
    chk("칭호 '시즌 6 챔피언' 을 가진다", "s6_champion" in titles_owned, titles_owned)
    hall = season.hall(6)
    chk("명예의 전당(시즌 6)", hall[0]["name"] == "s6_m1" and hall[0]["rp"] == 900
        and hall[0]["tierKr"] == "챔피언" and hall[0]["title"] == "시즌 6 챔피언", hall[:1])

    print("\n=== 손질을 통째로 돌려도 ===")
    migrations.run()
    chk("끝났다고 적힌다", db.q1("SELECT v FROM meta WHERE k='mig:0390-season7-open'") is not None)
    chk("선물은 그대로다", db.q1("SELECT COUNT(*) c FROM gift WHERE title=?",
                             (migrations.S6_GIFT_TITLE,))["c"] == n_gift - 1, n_gift)

    print("\n" + "=" * 54)
    print("  합계  OK %d   FAIL %d" % (OK, FAIL))
    print("=" * 54)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
