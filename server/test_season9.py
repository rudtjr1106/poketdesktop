# -*- coding: utf-8 -*-
"""시즌 8 -> 9 전환 (손질 0410) 과 시즌 9 의 규칙표 (2027-01-01).

    python server/test_season9.py

서버를 띄우지 않는다. 임시 DB 에 모듈을 직접 붙인다. 못 박는 것:

  1. 1:1 시즌 8 순위(RP 순)를 명예의 전당(season_result)에 옮긴다. 배치를 마친 사람만.
  2. 보상은 **도달한 최고 티어**로, 챔피언·사천왕은 끝날 때의 자리로 준다 (선물함 '시즌 8 보상'). 맨 위 다섯 자리에는
     기술머신 뽑기권도 (1등 타입 확정 · 2~5등 랜덤, season.S8_ITEMS).
  3. 2:2 시즌 8 순위(rank2_stat, RP 순)를 season_result2 에 옮기고 맨 위 다섯 자리(마스터볼 안에서)에 칭호를 준다
     (선물함 '시즌 8 2:2 랭크 보상' - 1위 더블 챔피언 · 2~5위 더블 사천왕, #1374). **장부를 비우기 전에** 한다.
  4. 그다음에 두 장부 모두 RP 를 0, 숨은 점수를 1000 쪽으로 절반만 남긴다. 친구 전적 · 오늘 상금 · 오늘 판수는 그대로.
  5. 두 번 돌려도 아무것도 안 한다 (선물 · 순위표 · 숨은 점수 그대로). 중간에 터지면 통째로 되돌린다.
  6. 시즌 9 의 날짜 · 규칙표(1:1 · 2:2) · 칭호 목록이 시즌 9 것으로 나온다. 랭크 규칙은 시즌 8 그대로(rules_v5), 길드전은 1:1.
     시즌 8 에 바뀐 2:2 (한 사람 대 한 사람 · 6마리)도 그대로다.
  7. 랭킹 화면의 명예의 전당이 시즌 8 순위를 보인다 (1:1 season.hall · 2:2 season.hall2 - 2:2 도 자리와 칭호가 보인다).
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-season9-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")
# 2:2 랭크는 기본값(시즌 7 부터, 한 사람 대 한 사람은 시즌 8 부터)으로 본다 - 로컬에서 바꿔 둔 값이 남아 있어도 같은 답이 나오게.
for _k in ("POKET_DOUBLE_RANK_FROM", "POKET_DOUBLE_SOLO_FROM"):
    os.environ.pop(_k, None)

from app import achievements, db, guild_war as GW, items, migrations, pvp, pvp2, pvp2_routes, season  # noqa: E402

STARTS, ENDS = "2027-01-01", "2027-01-15"          # 12/30 사용자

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


def gifts_of(uid, title=None):
    return [(r["kind"], r["item_id"], r["count"]) for r in db.q(
        "SELECT kind, item_id, count FROM gift WHERE user_id=? AND title=? ORDER BY id",
        (uid, title or migrations.S8_GIFT_TITLE))]


def count(sql, args=()):
    return db.q1(sql, args)["c"]


def put2(uid, rating, rp, peak, games, wins, losses, ranked, fought=0, fought_day=""):
    """2:2 장부 한 줄 (시즌 8 이 끝난 상태)."""
    db.run("INSERT INTO rank2_stat (user_id, rating, games, wins, losses, draws, streak, best, ranked,"
           " fought_day, fought, rp, peak_rp, win_day, updated_at)"
           " VALUES (?,?,?,?,?,0,2,?,?,?,?,?,?,'2026-12-30','x')",
           (uid, rating, games, wins, losses, rating, ranked, fought_day, fought, rp, peak))


def stat2(uid):
    return db.q1("SELECT * FROM rank2_stat WHERE user_id=?", (uid,))


def rules_checks():
    print("=== 시즌 9 ===")
    chk("시즌 9 는 2027-01-01 ~ 01-15 (2주)", (season.SEASON, season.SEASON_STARTS, season.SEASON_ENDS) == (9, STARTS, ENDS),
        (season.SEASON, season.SEASON_STARTS, season.SEASON_ENDS))
    chk("랭크 규칙은 시즌 8 그대로 (양쪽 길드전 AI · 같은 도구 한 마리 · 연승 · 연패 ±3)", season.rules_v5()
        and season.rp_bounds() == (20, 3, 15, 3))
    chk("길드전은 1:1 맞대결 그대로", GW.match_mode() is True)
    chk("2:2 랭크는 한 사람 대 한 사람 · 6마리 그대로", pvp2.is_open() and pvp2.solo() and pvp2.team_size() == 6)
    chk("티어 경계는 그대로", [(k, rp) for k, _n, rp in season.TIERS] == migrations.S8_TIER_RP, season.TIERS)
    rules = season.rules_public()
    chk("규칙표가 시즌 9 것 (날짜 · 칭호)", rules["season"] == 9 and rules["startsAt"] == STARTS
        and rules["endsAt"] == ENDS
        and [r["title"] for r in rules["rewards"]]
        == ["시즌 9 챔피언", "시즌 9 사천왕", "시즌 9 마스터볼", "시즌 9 하이퍼볼", "시즌 9 슈퍼볼"],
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
    chk("S9 표는 S8 과 같은 틀 (칭호 이름만 s9)", [(t, f, n, e) for t, _ti, f, n, e in season.S9_REWARDS]
        == [(t, f, n, e) for t, _ti, f, n, e in season.S8_REWARDS]
        and season.S9_ITEMS == season.S8_ITEMS and season.S9_PERKS == season.S8_PERKS)
    chk("시즌 9 칭호가 정해져 있다 (1:1 다섯 · 2:2 둘, 길드전 칭호는 없다 - 1:1)",
        all(season.TITLES.get(k) == "시즌 9 " + kr for k, kr in
            (("s9_champion", "챔피언"), ("s9_elite", "사천왕"), ("s9_master", "마스터볼"),
             ("s9_hyper", "하이퍼볼"), ("s9_super", "슈퍼볼"),
             ("s9_dchampion", "더블 챔피언"), ("s9_delite", "더블 사천왕")))
        and "s9_guildwar" not in season.TITLES)
    rw = season.double_rewards_public()
    chk("2:2 화면의 보상표는 시즌 9 의 2:2 것 (칭호 둘 - 알 · 명패 · 도구 · 관장 등록 없음)",
        [(x["tier"], x["title"]) for x in rw] == [("champion", "시즌 9 더블 챔피언"), ("elite", "시즌 9 더블 사천왕")]
        and not any(x["egg"] or x["frame"] or x["shiny"] or x["items"] or x["perks"] for x in rw), rw)

    chk("손질의 시즌 8 보상표(S8_MIG_*)가 season.S8_* 와 같은 숫자 (규칙 2 - 손질에 따로 적었다)",
        all(migrations.S8_MIG_REWARDS[t] == (ti, f, n, e) for t, ti, f, n, e in season.S8_REWARDS)
        and len(migrations.S8_MIG_REWARDS) == len(season.S8_REWARDS)
        and dict((k, tuple((i, c) for i, c, _kr in v)) for k, v in migrations.S8_MIG_ITEMS.items())
        == season.S8_ITEMS
        and all(season.TITLES[k] == v for k, v in migrations.S8_TITLE_KR.items()),
        (migrations.S8_MIG_REWARDS, migrations.S8_MIG_ITEMS))
    chk("손질의 시즌 8 2:2 칭호도 season 표와 같다", migrations.S8_DOUBLE_TITLES
        == dict((t, (ti, season.TITLES[ti])) for t, ti, _f, _n, _e in season.S8_DOUBLE_REWARDS))
    seasonal = [o for o in migrations.ONCE if "season" in o[0]]
    chk("시즌 손질 가운데 맨 끝이 시즌 9 열기",
        seasonal[-1] == ("0410-season9-open", migrations._season9_open), seasonal[-1][0])
    names = [n for n, _f in migrations.ONCE]
    chk("시즌 9 열기는 시즌 8 열기(0400) 바로 다음에 돈다",
        names[names.index("0400-season8-open"):][:2] == ["0400-season8-open", "0410-season9-open"], names[-3:])
    howto = dict((t, (g, can)) for t, g, _how, can in achievements._season_titles())
    chk("칭호 목록: 시즌 9 (1:1 · 2:2)는 지금 얻을 수 있다",
        all(howto[t] == ("랭킹전 시즌 9", True) for t in ("s9_champion", "s9_super", "s9_dchampion", "s9_delite")),
        dict((k, howto.get(k)) for k in ("s9_champion", "s9_super", "s9_dchampion", "s9_delite")))
    chk("칭호 목록: 시즌 8 (1:1 · 2:2) · 시즌 7 은 지난 시즌",
        not any(howto[t][1] for t in ("s8_champion", "s8_super", "s8_dchampion", "s8_delite", "s7_champion")),
        dict((k, howto.get(k)) for k in ("s8_champion", "s8_dchampion", "s8_delite", "s7_champion")))


def main():
    db.init()
    rules_checks()

    print("\n=== 시즌 8 이 끝난 상태 ===")
    # 1:1: 마스터볼 여섯(자리는 다섯), 하이퍼·슈퍼·몬스터, 배치 못 마친 사람. 'fell' 은 한때 마스터볼(peak 620).
    s8 = {}
    plan = [("m1", 900, 900), ("m2", 800, 850), ("m3", 700, 700), ("m4", 650, 700),
            ("m5", 640, 640), ("m6", 610, 610), ("fell", 400, 620), ("hy", 360, 380),
            ("su", 200, 240), ("mo", 90, 120)]
    for i, (name, rp, peak) in enumerate(plan):
        u = mkuser("s8_" + name)
        pvp._rating_row(u)
        db.run("UPDATE rank_stat SET rating=?, best=?, games=30, wins=20, losses=10, ranked=1,"
               " rp=?, peak_rp=?, fr_wins=2, earned=500, earned_day='2026-12-30', streak=3,"
               " win_day='2026-12-30' WHERE user_id=?", (1300 - i * 10, 1300 - i * 10, rp, peak, u))
        s8[name] = u
    un = mkuser("s8_unranked")
    pvp._rating_row(un)
    db.run("UPDATE rank_stat SET rating=980, games=2, ranked=0, rp=0 WHERE user_id=?", (un,))
    low = mkuser("s8_low")
    pvp._rating_row(low)
    db.run("UPDATE rank_stat SET rating=801, games=9, ranked=1, rp=10, peak_rp=10 WHERE user_id=?", (low,))
    # 시즌 7 때 받은 선물 · 명예의 전당(1:1 · 2:2)이 남아 있어도 시즌 8 것과 헷갈리지 않는다
    db.run("INSERT INTO gift (user_id, kind, item_id, count, title, message, created_at)"
           " VALUES (?,?,?,?,?,?,?)", (s8["m1"], "title", "s7_champion", 1, migrations.S7_GIFT_TITLE, "", ""))
    for table, tier, title in (("season_result", "champion", "s7_champion"), ("season_result2", "master", None)):
        db.run("INSERT INTO %s (season, user_id, rank, name, rating, rp, tier, games, wins, losses,"
               " draws, title, at) VALUES (7,?,1,'s8_m1',1400,950,?,40,30,10,0,?,'x')" % table,
               (s8["m1"], tier, title))
    # 2:2: 마스터볼 여섯(자리는 다섯) - 셋째는 1:1 사천왕 m2. 하이퍼볼 하나(한때 650 이었다가 500), 배치 못 마친 사람은
    # RP 가 제일 높아도 순위에 없다. 오늘 이미 7판 건 사람도 있다 - 하루 판수는 그날의 한도라 그대로 남아야 한다.
    d = [mkuser("d8_%d" % i) for i in range(6)]
    d_un = mkuser("d8_unranked")
    top = [d[0], d[1], s8["m2"], d[2], d[3]]          # 다섯 자리
    put2(d[0], 1200, 1500, 1520, 25, 18, 7, 1, fought=7, fought_day="2026-12-31")
    put2(d[1], 1190, 1200, 1200, 25, 17, 8, 1)
    put2(s8["m2"], 1180, 900, 900, 20, 12, 8, 1)
    put2(d[2], 1170, 800, 800, 20, 12, 8, 1)
    put2(d[3], 1160, 700, 700, 20, 12, 8, 1)
    put2(d[4], 1150, 650, 650, 20, 12, 8, 1)          # 여섯째 마스터볼
    put2(d[5], 900, 500, 650, 15, 6, 9, 1)            # 하이퍼볼
    put2(d_un, 1040, 2000, 2000, 3, 2, 1, 0)
    n2 = count("SELECT COUNT(*) c FROM rank2_stat")

    print("\n=== 중간에 터지면 통째로 되돌린다 ===")
    # 2:2 보관 표가 없는 것처럼 - 1:1 보관 · 선물을 넣은 뒤에 터진다. run() 이 되돌리고 '끝났다' 도 안 적는다.
    db.run("ALTER TABLE season_result2 RENAME TO season_result2_off")
    keep_once = migrations.ONCE
    migrations.ONCE = [("0410-season9-open", migrations._season9_open)]
    try:
        migrations.run()
    finally:
        migrations.ONCE = keep_once
        db.run("ALTER TABLE season_result2_off RENAME TO season_result2")
    chk("선물이 남지 않았다", count("SELECT COUNT(*) c FROM gift WHERE title IN (?,?)",
                             (migrations.S8_GIFT_TITLE, migrations.S8_DOUBLE_GIFT_TITLE)) == 0)
    chk("1:1 순위표(시즌 8)도 남지 않았다", count("SELECT COUNT(*) c FROM season_result WHERE season=8") == 0)
    chk("점수도 그대로", (pvp._rating_row(s8["m1"])["rp"], pvp._rating_row(s8["m1"])["rating"],
                     stat2(d[0])["rp"]) == (900, 1300, 1500))
    chk("'끝났다' 는 안 적혔다 (다음에 다시 돈다)",
        db.q1("SELECT 1 FROM meta WHERE k IN ('mig:0410-season9-open', ?)", (migrations.S8_CLOSED_KEY,)) is None)

    print("\n=== 시즌 8 -> 9 전환 (1:1) ===")
    conn = db.connect()
    note = migrations._season9_open(conn)
    conn.commit()
    print("  (%s)" % note)
    res = dict((r["user_id"], r) for r in db.q("SELECT * FROM season_result WHERE season=8"))
    chk("배치를 마친 11명만 보관 (season=8)", len(res) == 11 and un not in res, len(res))
    chk("2:2 만 한 사람은 1:1 순위표에 없다", not any(u in res for u in d))
    chk("RP 1등이 1위 · 챔피언", res[s8["m1"]]["rank"] == 1 and res[s8["m1"]]["tier"] == "champion"
        and res[s8["m1"]]["title"] == "s8_champion", dict(res[s8["m1"]]))
    chk("2~5등은 사천왕 (자리는 넷)", all(res[s8[n]]["tier"] == "elite" for n in ("m2", "m3", "m4", "m5")),
        [res[s8[n]]["tier"] for n in ("m2", "m3", "m4", "m5")])
    chk("여섯째 마스터볼은 자리가 없어 마스터볼", res[s8["m6"]]["tier"] == "master", res[s8["m6"]]["tier"])
    chk("내려온 사람은 최고 티어(마스터볼)로, 순위는 지금 RP 로", res[s8["fell"]]["tier"] == "master"
        and res[s8["fell"]]["rp"] == 400 and res[s8["fell"]]["rank"] == 7, dict(res[s8["fell"]]))
    chk("하이퍼·슈퍼·몬스터", (res[s8["hy"]]["tier"], res[s8["su"]]["tier"], res[s8["mo"]]["tier"],
                          res[low]["tier"]) == ("hyper", "super", "monster", "monster"))
    chk("보관한 숫자 (판수 · 승 · 패 · 숨은 점수)", (res[s8["m1"]]["games"], res[s8["m1"]]["wins"],
                                         res[s8["m1"]]["losses"], res[s8["m1"]]["rating"]) == (30, 20, 10, 1300),
        dict(res[s8["m1"]]))
    old7 = db.q1("SELECT * FROM season_result WHERE season=7 AND user_id=?", (s8["m1"],))
    chk("시즌 7 명예의 전당은 그대로", old7 is not None and old7["rp"] == 950 and old7["title"] == "s7_champion")
    chk("챔피언: 전설의 알 + 칭호 + 금빛 명패 + 사탕 1 + 타입 확정 기술머신 뽑기권",
        gifts_of(s8["m1"]) == [("egg", "legendary", 1), ("title", "s8_champion", 1),
                               ("frame", "gold", 1), ("item", "SHINYCANDY", 1),
                               ("item", "RANKTICKETTMTYPE", 1)], gifts_of(s8["m1"]))
    chk("사천왕: 환상의 알 + 칭호 + 은빛 명패 + 사탕 1 + 랜덤 기술머신 뽑기권",
        all(gifts_of(s8[n]) == [("egg", "mythical", 1), ("title", "s8_elite", 1),
                                ("frame", "silver", 1), ("item", "SHINYCANDY", 1),
                                ("item", "RANKTICKETTM", 1)]
            for n in ("m2", "m3", "m4", "m5")), gifts_of(s8["m2"]))
    chk("마스터볼: 칭호 + 마스터볼 명패 + 사탕 1 (알 없음)",
        all(gifts_of(s8[n]) == [("title", "s8_master", 1), ("frame", "master", 1),
                                ("item", "SHINYCANDY", 1)] for n in ("m6", "fell")), gifts_of(s8["fell"]))
    chk("하이퍼볼·슈퍼볼: 칭호만", gifts_of(s8["hy"]) == [("title", "s8_hyper", 1)]
        and gifts_of(s8["su"]) == [("title", "s8_super", 1)], (gifts_of(s8["hy"]), gifts_of(s8["su"])))
    chk("몬스터볼·배치 못 마친 사람은 없음", gifts_of(s8["mo"]) == [] and gifts_of(un) == []
        and gifts_of(low) == [])
    n_s8 = count("SELECT COUNT(*) c FROM gift WHERE title=?", (migrations.S8_GIFT_TITLE,))
    chk("선물 제목은 '시즌 8 보상' · 보상 줄 수 (5 + 5x4 + 3x2 + 1 + 1 = 33)", migrations.S8_GIFT_TITLE == "시즌 8 보상"
        and n_s8 == 5 + 5 * 4 + 3 * 2 + 1 + 1, n_s8)
    chk("시즌 7 선물은 그대로 한 줄", gifts_of(s8["m1"], migrations.S7_GIFT_TITLE) == [("title", "s7_champion", 1)])
    msg = db.q1("SELECT message FROM gift WHERE user_id=? AND title=?",
                (s8["m1"], migrations.S8_GIFT_TITLE))["message"]
    chk("안내: 시즌 8, 자리와 순위, 알, 뽑기권, 관장 등록", "시즌 8" in msg and "챔피언 자리" in msg and "1위" in msg
        and "켜 둔 시간" in msg and "타입 확정 기술머신 뽑기권 1장" in msg and "관장 등록" in msg
        and "시즌 7" not in msg, msg)
    msg = db.q1("SELECT message FROM gift WHERE user_id=? AND title=?",
                (s8["fell"], migrations.S8_GIFT_TITLE))["message"]
    chk("안내: 최고 티어", "시즌 8 에서 마스터볼 티어까지" in msg and "7위" in msg, msg)

    print("\n=== 1:1 점수 ===")
    st = pvp._rating_row(s8["m1"])
    chk("숨은 점수는 1000 쪽으로 절반 (1300 -> 1150)", st["rating"] == 1150 and st["best"] == 1150,
        (st["rating"], st["best"]))
    chk("아래쪽도 절반 (801 -> 901)", pvp._rating_row(low)["rating"] == 901, pvp._rating_row(low)["rating"])
    chk("RP · 최고 RP · 판수 · 배치 · 연승 · 첫 승 날짜가 비었다",
        (st["rp"], st["peak_rp"], st["games"], st["wins"], st["losses"], st["ranked"], st["streak"],
         st["win_day"]) == (0, 0, 0, 0, 0, 0, 0, ""), dict(st))
    chk("배치 못 마친 사람의 점수도 같이 넘어간다 (980 -> 990)", pvp._rating_row(un)["rating"] == 990)
    chk("친구 전적·오늘 상금은 그대로", st["fr_wins"] == 2 and st["earned"] == 500)
    chk("자리가 비었다 (마스터볼이 없다)", season.seats() == {})

    print("\n=== 2:2 순위 보관 · 칭호 다섯 자리 (#1374) ===")
    r2 = dict((r["user_id"], r) for r in db.q("SELECT * FROM season_result2 WHERE season=8"))
    order = top + [d[4], d[5]]
    chk("배치를 마친 일곱만 보관 (RP 가 제일 높아도 배치 전이면 없다)", sorted(r2) == sorted(order) and d_un not in r2,
        sorted(r2))
    chk("RP 순 (비우기 전의 RP 그대로)", [(r2[u]["rank"], r2[u]["rp"]) for u in order]
        == [(1, 1500), (2, 1200), (3, 900), (4, 800), (5, 700), (6, 650), (7, 500)],
        [(r2[u]["rank"], r2[u]["rp"]) for u in order])
    chk("자리: 1위 챔피언 · 2~5위 사천왕 · 여섯째는 마스터볼 · 500 은 한때 650 이어도 하이퍼볼",
        [r2[u]["tier"] for u in order] == ["champion"] + ["elite"] * 4 + ["master", "hyper"],
        [r2[u]["tier"] for u in order])
    chk("보관한 숫자 (이름 · 숨은 점수 · 판수 · 승 · 패)",
        (r2[d[0]]["name"], r2[d[0]]["rating"], r2[d[0]]["games"], r2[d[0]]["wins"], r2[d[0]]["losses"])
        == ("d8_0", 1200, 25, 18, 7), dict(r2[d[0]]))
    got2 = [gifts_of(u, migrations.S8_DOUBLE_GIFT_TITLE) for u in order + [d_un]]
    chk("칭호 선물 다섯: 1위 더블 챔피언 · 2~5위 더블 사천왕, 나머지는 없음", got2
        == [[("title", "s8_dchampion", 1)]] + [[("title", "s8_delite", 1)]] * 4 + [[], [], []], got2)
    chk("2:2 만 한 사람에게 1:1 보상은 없다", not any(gifts_of(u) for u in d))
    msg = db.q1("SELECT message FROM gift WHERE user_id=? AND title=?",
                (d[0], migrations.S8_DOUBLE_GIFT_TITLE))["message"]
    chk("안내: 시즌 8 2:2, 자리와 순위, 칭호", "시즌 8 2:2 랭크를 챔피언 자리로" in msg and "최종 1위" in msg
        and "시즌 8 더블 챔피언" in msg, msg)
    old72 = db.q1("SELECT * FROM season_result2 WHERE season=7 AND user_id=?", (s8["m1"],))
    chk("시즌 7 의 2:2 명예의 전당은 그대로", old72 is not None and old72["rp"] == 950 and old72["title"] is None)

    print("\n=== 2:2 점수 ===")
    chk("2:2 장부 줄은 늘거나 줄지 않는다", count("SELECT COUNT(*) c FROM rank2_stat") == n2)
    t2 = stat2(d[0])
    chk("2:2 숨은 점수도 1000 쪽으로 절반 (1200 -> 1100) · best 도", (t2["rating"], t2["best"]) == (1100, 1100),
        (t2["rating"], t2["best"]))
    chk("2:2 RP · 최고 RP · 판수 · 승패 · 연승 · 배치 · 첫 승 날짜가 비었다",
        (t2["rp"], t2["peak_rp"], t2["games"], t2["wins"], t2["losses"], t2["draws"], t2["streak"], t2["ranked"],
         t2["win_day"]) == (0, 0, 0, 0, 0, 0, 0, 0, ""), dict(t2))
    chk("오늘 2:2 판수는 그대로 (하루 한도)", (t2["fought"], t2["fought_day"]) == (7, "2026-12-31"),
        (t2["fought"], t2["fought_day"]))
    chk("아래쪽 · 배치 못 마친 사람도 절반 (900 -> 950, 1040 -> 1020)",
        (stat2(d[5])["rating"], stat2(d_un)["rating"]) == (950, 1020))
    chk("m2 의 1:1 점수와 2:2 점수는 따로 넘어간다 (1290 -> 1145, 1180 -> 1090)",
        (pvp._rating_row(s8["m2"])["rating"], stat2(s8["m2"])["rating"]) == (1145, 1090))

    print("\n=== 두 번 돌려도 ===")
    n_gift = count("SELECT COUNT(*) c FROM gift")
    note2 = migrations._season9_open(conn)
    conn.commit()
    print("  (%s)" % note2)
    chk("선물을 또 넣지 않는다", count("SELECT COUNT(*) c FROM gift") == n_gift, n_gift)
    chk("순위표도 그대로다 (1:1 · 2:2)",
        count("SELECT COUNT(*) c FROM season_result WHERE season=8") == 11
        and count("SELECT COUNT(*) c FROM season_result2 WHERE season=8") == 7
        and db.q1("SELECT tier FROM season_result WHERE season=8 AND user_id=?", (s8["m1"],))["tier"] == "champion")
    chk("숨은 점수를 또 깎지 않는다 (1150 · 2:2 1100 그대로)",
        (pvp._rating_row(s8["m1"])["rating"], stat2(d[0])["rating"]) == (1150, 1100))

    print("\n=== 받기 · 명예의 전당 ===")
    kinds = [x["kind"] for x in items.gift_claim(s8["m1"])]
    chk("챔피언이 켜면 시즌 8 선물 다섯 줄을 받는다 (+ 남아 있던 시즌 7 칭호)", kinds.count("egg") == 1
        and "frame" in kinds and kinds.count("item") == 2 and kinds.count("title") == 2, kinds)
    owned = dict((t["id"], t["season"]) for t in season.owned(s8["m1"])[0])
    chk("칭호 '시즌 8 챔피언' 을 가진다", owned.get("s8_champion") == 8, owned)
    items.gift_claim(s8["m2"])
    owned = dict((t["id"], t["season"]) for t in season.owned(s8["m2"])[0])
    chk("1:1 사천왕이면서 2:2 3위인 사람은 칭호를 둘 다 가진다", owned == {"s8_elite": 8, "s8_delite": 8}, owned)
    hall = season.hall(8)
    chk("명예의 전당(시즌 8, 1:1)", hall[0]["name"] == "s8_m1" and hall[0]["rp"] == 900
        and hall[0]["tierKr"] == "챔피언" and hall[0]["title"] == "시즌 8 챔피언", hall[:1])
    view = pvp2_routes.ranking(50, {"user": {"id": d[0]}})
    chk("2:2 랭킹 화면의 명예의 전당이 시즌 8 2:2 순위 (자리 · 칭호까지)", view["hall"]["season"] == 8
        and [(h["tierKr"], h["title"]) for h in view["hall"]["rows"]]
        == [("챔피언", "시즌 8 더블 챔피언")] + [("사천왕", "시즌 8 더블 사천왕")] * 4 + [("마스터볼", None), ("하이퍼볼", None)]
        and view["ranking"] == [], view["hall"])
    chk("2:2 랭킹 화면의 시즌 번호 · 보상표가 시즌 9 것", view["season"] == 9
        and [x["title"] for x in view["rules"]["rewards"]] == ["시즌 9 더블 챔피언", "시즌 9 더블 사천왕"],
        view["rules"]["rewards"])

    print("\n=== 손질을 통째로 돌려도 ===")
    migrations.run()
    chk("끝났다고 적힌다", db.q1("SELECT v FROM meta WHERE k='mig:0410-season9-open'") is not None)
    chk("선물은 그대로다 (1:1 33줄 · 2:2 다섯 줄)",
        (count("SELECT COUNT(*) c FROM gift WHERE title=?", (migrations.S8_GIFT_TITLE,)),
         count("SELECT COUNT(*) c FROM gift WHERE title=?", (migrations.S8_DOUBLE_GIFT_TITLE,))) == (n_s8, 5))
    chk("2:2 순위표도 그대로다", count("SELECT COUNT(*) c FROM season_result2 WHERE season=8") == 7)

    print("\n=== 2:2 자리가 비는 시즌 ===")
    db.run("DELETE FROM rank2_stat")
    put2(d[5], 1000, 500, 500, 20, 9, 11, 1)
    n = [migrations._double_close(conn, 99, "x", migrations.S8_DOUBLE_TITLES, "시험") for _ in range(2)]
    conn.commit()
    chk("마스터볼이 없으면 자리가 비어 칭호도 없다 (보관은 한다)", n == [(1, 0), (1, 0)]
        and [(h["tierKr"], h["title"]) for h in season.hall2(99)] == [("하이퍼볼", None)], n)

    print("\n" + "=" * 54)
    print("  합계  OK %d   FAIL %d" % (OK, FAIL))
    print("=" * 54)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
