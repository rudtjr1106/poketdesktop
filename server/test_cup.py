# -*- coding: utf-8 -*-
"""랜덤 배틀컵 (시즌 9 이벤트) 검사 - 도전 · 매칭 · 승패 · 보상.

    python server/test_cup.py

서버를 띄우지 않는다 (임시 DB). 시계는 검사가 넣어 준다 (now = 벽시계, t = 대기열 시계). 판의 규칙은 test_cup_live.py.

무엇을 못 박나:
  1. 뽑기는 하루(KST) 한 번. 도전이 남아 있으면 다음 날도 못 뽑는다. 동시에 눌러도 하나. 다시 물어도 같은 여섯 마리.
  2. 순서는 0~5 를 한 번씩. 싸우는 중에는 순서도 포기도 안 된다. 다 열기 전에는 상대를 못 찾는다.
     기술 · 도구는 직접 고른다: 그 종이 쓸 수 있는 것만, 파티에 같은 도구는 하나, 찾는 중 · 배틀 중에는 안 된다.
  3. 매칭: 기다린 시간에 따라 승수 차이 0 → 1 → 3 → 누구나. 후보가 여럿이면 승수, 전력이 가까운 쪽. 같은 두 사람은
     하루 한 번. 막은 사이 · 앱을 끈 사람 · 10분 지난 사람은 안 붙는다.
  4. 둘 다 받아야 열린다. 안 받으면 패가 아니라 대기열에서 빠지고, 받은 쪽은 기다린 시간을 지닌 채 돌아간다.
     상대가 누구인지는 판이 열릴 때까지 안 나간다. 친구 판이 열리면 대기열에서 빠진다.
  5. 승패는 알림이 없어도 센다. 두 번 안 센다. 무승부 · 접힌 판은 안 센다. 3패 · 10승 · 기간 끝에서 닫힌다.
  6. 보상: 3 · 5승은 도전마다, 7 · 10승은 한 번. 두 요청이 겹쳐도 한 번, 주다가 터지면 다음에 마저 준다.
  7. 10승이면 여섯 마리 중 하나를 데려간다 (한 번, 박스가 차 있으면 권리가 남고, 끝난 뒤 하루까지).
"""
import datetime
import json
import os
import random
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="poket-cup-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")
os.environ["POKET_CUP_START"], os.environ["POKET_CUP_END"] = "2027-01-04", "2027-01-15"

import test_live as TL                                                    # noqa: E402
from app import achievements, config, cup, db, deps, eggs, items, live, season, social, visit   # noqa: E402
from common import cup as C                                               # noqa: E402

OK = FAIL = 0
KST = cup.KST
PUSHED, ON = [], set()
visit.push = lambda uid, p: PUSHED.append((uid, p))
visit.online = lambda uid: uid in ON
cup._schedule = lambda: None                    # 짝짓기는 검사가 pair 로 직접 부른다
CLOCK = [None]                                  # 알림(live.listeners)으로 셀 때의 벽시계
cup._now = lambda now=None: now or CLOCK[0]


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def at(day, hour=12, minute=0):
    return datetime.datetime(2027, 1, day, hour, minute, tzinfo=KST)


REAL_DATES = """
import datetime, sys
sys.path[:0] = [".", ".."]
from app import cup
t = lambda d, h=0, m=0, s=0: datetime.datetime(2027, 1, d, h, m, s, tzinfo=cup.KST)
print(cup.is_open(t(1, 23, 59, 59)), cup.is_open(t(2)), cup.is_open(t(14, 23, 59, 59)), cup.is_open(t(15)), cup._claim_until().isoformat())
"""


def err(fn, *a, **k):
    try:
        fn(*a, **k)
    except (ValueError, LookupError) as e:
        return str(e) or type(e).__name__
    return ""


N = [0]


def player(now, wins=0, losses=0, power=None):
    """뽑고 다 연 사람. wins · losses 만큼 이미 싸운 것으로 적는다."""
    N[0] += 1
    uid = TL.mkuser("컵%d" % N[0], mons=1)
    ON.add(uid)
    run = cup.draw(uid, now, random.Random(N[0]))
    cup.open_card(uid, 6)
    for i in range(wins + losses):
        db.run("INSERT INTO cup_game (run_id, user_id, foe_id, match_id, day, result, at) VALUES (?,?,?,?,?,?,?)",
               (run["id"], uid, -1, -(uid * 100 + i), "2026-01-01", "win" if i < wins else "lose", "x"))
    cup.settle(uid, now)
    if power is not None:
        POWER[uid] = power
    return uid


POWER = {}


def seek(uid, now, t):
    cup.seek(uid, True, now, t)
    if uid in POWER and uid in cup._wait:
        cup._wait[uid]["power"] = POWER[uid]


def clear():
    cup.reset()
    del PUSHED[:]


def fight(a, b, now, winner=None, how="forfeit", quiet=False):
    """둘이 만나 한 판. winner 가 이긴다 (None 이면 열어만 둔다)."""
    clear()
    seek(a, now, 0)
    seek(b, now, 0)
    assert cup.pair(200, now) == [(a, b)], cup.pair(200, now)
    cup.answer(a, True, now, 201)
    row = cup.answer(b, True, now, 201)
    if winner is not None:
        lose = b if winner == a else a
        keep = live.listeners[:]
        if quiet:
            live.listeners[:] = []
        live.act(lose, "forfeit", None)
        live.listeners[:] = keep
    return live.get(row["id"])


def run_of(uid):
    return db.q1("SELECT * FROM cup_run WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,))


def bag(uid, item):
    return items.bag_count(uid, item)


def egg_kinds(uid):
    return sorted(r["kind"] for r in db.q("SELECT kind FROM egg WHERE user_id=?", (uid,)))


def draws():
    print("=== 1. 뽑기 ===")
    u = TL.mkuser("뽑는이", mons=1)
    ON.add(u)
    print("=== 정한 날짜 (config 의 기본값) ===")
    env = dict((k, v) for k, v in os.environ.items() if not k.startswith("POKET_CUP_"))
    got = subprocess.run([sys.executable, "-c", REAL_DATES], cwd=HERE, env=env, capture_output=True, text=True)
    chk("1월 2일 0시에 열고 1월 14일 밤 12시에 닫는다", got.stdout.split()[:4] == ["False", "True", "True", "False"], (got.stdout, got.stderr[-400:]))
    chk("  완주한 포켓몬은 1월 16일 0시 전까지 데려간다", got.stdout.split()[4:] == ["2027-01-16T00:00:00+09:00"], got.stdout)

    chk("열리기 전에는 못 뽑고 카드도 없다", "기간이 아닙니다" in err(cup.draw, u, at(3)) and cup.me_card(u, at(3)) is None)
    st = cup.state(u, at(4))
    chk("열리면 뽑을 수 있다", st["canDraw"] and st["run"] is None and cup.me_card(u, at(4))["open"], st)
    chk("  확률의 수를 더하면 후보 수다", sum(v["n"] for v in st["odds"].values()) == len(cup.sets()), st["odds"])
    got, bad = [], []

    def go():
        try:
            got.append(cup.draw(u, at(4)))
        except Exception as e:                              # noqa: BLE001
            bad.append(str(e))
    ts = [threading.Thread(target=go) for _ in range(6)]
    [x.start() for x in ts]
    [x.join() for x in ts]
    chk("동시에 눌러도 도전은 하나다", len(got) == 1 and db.q1("SELECT COUNT(*) c FROM cup_run WHERE user_id=?", (u,))["c"] == 1, bad)
    a, b = cup._mons(cup.active(u)), cup._mons(cup.active(u))
    chk("다시 물어도 같은 여섯 마리", a == b and len(set(m["species"] for m in a)) == 6)
    st = cup.state(u, at(4))
    chk("안 연 카드는 다음 한 장만 온다", st["run"]["team"] == [] and st["run"]["next"]["species"] == a[0]["species"]
        and not [m["species"] for m in a[1:] if '"%s"' % m["species"] in json.dumps(st)], st["run"])
    chk("다 열기 전에는 상대를 못 찾는다", "모두 열어" in err(cup.seek, u, True, at(4), 0))
    cup.open_card(u, 4)
    cup.open_card(u, 2)
    chk("연 장 수는 줄지 않는다", cup.state(u, at(4))["run"]["opened"] == 4)
    cup.open_card(u, 99)
    chk("  여섯을 안 넘는다", cup.state(u, at(4))["run"]["opened"] == 6 and cup.state(u, at(4))["run"]["next"] is None)
    print("=== 2. 순서 · 포기 ===")
    chk("순서는 여섯 자리를 한 번씩", all(err(cup.reorder, u, o) for o in ([0, 1, 2], [0, 0, 1, 2, 3, 4], [1, 2, 3, 4, 5, 6])))
    cup.reorder(u, [5, 4, 3, 2, 1, 0])
    chk("  바꾼 순서로 나간다", [m["species"] for m in cup.team(u)] == [m["species"] for m in reversed(a)])
    chk("도전이 남아 있으면 다음 날도 못 뽑는다", "끝나지 않은" in err(cup.draw, u, at(5)))
    cup.give_up(u, at(5, 9))
    chk("포기한 날에 뽑은 적이 없으면 그날 뽑는다", cup.state(u, at(5, 9))["canDraw"] and cup.draw(u, at(5, 9)))
    cup.give_up(u, at(5, 10))
    st = cup.state(u, at(5, 23))
    chk("같은 날에는 다시 못 뽑는다", "오늘은 이미" in err(cup.draw, u, at(5, 23)) and not st["canDraw"] and st["nextDrawIn"] == 3600,
        st["nextDrawIn"])
    chk("  자정이 지나면 뽑는다", cup.state(u, at(6, 0, 1))["canDraw"])


def builds():
    print("=== 2-2. 기술 · 도구 고르기 ===")
    n = at(4)
    uid = player(n)
    was = cup._mons(run_of(uid))
    c = cup.choices(uid, 2, n)
    mine = was[2]
    chk("고를 것이 온다 (추천 · 지금 · 동료가 지닌 것)", c["mon"]["species"] == mine["species"] and set(mine["moves"]) <= set(c["moves"])
        and len(c["moves"]) > 20 and len(c["items"]) > 100 and set(c["rec"]["moves"]) == set(mine["moves"])
        and dict((i["id"], i["by"]) for i in c["items"]).get(was[0]["held"], 0) == 0
        and all(i["kr"] and i["note"] for i in c["items"]), (len(c["moves"]), len(c["items"])))
    hit = [m for m in c["moves"] if cup.C.MC.attacks(deps.dex().move(m)) and m not in mine["moves"]]
    new = hit[:2] + [m for m in c["moves"] if m not in hit and m not in mine["moves"]][:2]
    free = next(i["id"] for i in c["items"] if i["by"] is None and i["id"] != mine["held"])
    cup.build(uid, 2, new, free, n)
    now_ = cup._mons(run_of(uid))
    chk("바꾼 대로 저장되고 나머지 다섯은 그대로", now_[2]["moves"] == new and now_[2]["held"] == free
        and [m for i, m in enumerate(now_) if i != 2] == [m for i, m in enumerate(was) if i != 2])
    chk("성격 · 노력치가 따라오고 특성은 그대로", (now_[2]["evs"], now_[2]["nature"]) == C.fit(
        deps.dex(), deps.dex().get(mine["species"]), cup.sets()[mine["species"]], new) and now_[2]["ability"] == mine["ability"])
    chk("  상태에도 실린다", [m["key"] for m in cup.state(uid, n)["run"]["team"][2]["moves"]] == new
        and cup.state(uid, n)["run"]["team"][2]["evs"] == now_[2]["evs"])
    cup.build(uid, 2, new, now_[4]["held"], n)
    sw = cup._mons(run_of(uid))
    chk("동료가 지닌 도구를 고르면 겹치지 않는다", sw[2]["held"] == now_[4]["held"] and len(set(m["held"] for m in sw)) == 6,
        [m["held"] for m in sw])
    keep = run_of(uid)["team"]
    for name, args, word in (("못 배우는 기술", (2, new[:3] + ["NOPE"], free), "쓸 수 없는"), ("세 개", (2, new[:3], free), "4개"),
                             ("없는 도구", (2, new, "NOPE"), "지닐 수 없는"), ("없는 자리", (6, new, free), "여섯"),
                             ("음수 자리", (-1, new, free), "여섯")):
        chk("거절: " + name, word in err(cup.build, uid, *args, n), err(cup.build, uid, *args, n))
    chk("  거절하면 아무것도 안 바뀐다", run_of(uid)["team"] == keep)
    # 읽고 쓰는 사이에 다른 창이 바꿨다
    real, hits = C.fit, []

    def slow(*a):
        if not hits:
            hits.append(1)
            cup.build(uid, 3, sw[3]["moves"], "LEFTOVERS", n)
        return real(*a)
    cup.C.fit = slow
    cup.build(uid, 2, new, "LEFTOVERS", n)
    cup.C.fit = real
    both = cup._mons(run_of(uid))
    chk("두 창에서 같은 도구를 골라도 하나만 지닌다", both[2]["held"] == "LEFTOVERS" and len(set(m["held"] for m in both)) == 6,
        [m["held"] for m in both])

    shut = TL.mkuser("덜연이", mons=1)
    chk("도전이 없으면 못 고른다", bool(err(cup.choices, shut, 0, n)))
    cup.draw(shut, n, random.Random(1))
    chk("다 열기 전에는 못 고른다", "모두 열어" in err(cup.build, shut, 0, new, free, n))
    clear()
    seek(uid, n, 0)
    chk("상대를 찾는 중에는 못 바꾼다", "찾는 중" in err(cup.build, uid, 2, new, free, n))
    foe = player(n)
    row = fight(uid, foe, n)
    chk("배틀 중에는 못 바꾼다", "배틀 중" in err(cup.build, uid, 2, new, free, n), err(cup.build, uid, 2, new, free, n))
    d = json.loads(row["data"])
    text = json.dumps(d)
    chk("판에는 바꾼 기술 · 도구로 나간다", all(m in text for m in new) and "LEFTOVERS" in text)
    live.act(foe, "forfeit", None)
    chk("판이 끝나면 다시 바꿀 수 있다", err(cup.build, uid, 2, both[2]["moves"], free, n) == "")
    clear()


def match():
    print("=== 3. 매칭 ===")
    n = at(4)
    p0, p1, p3, p9 = player(n), player(n, 1), player(n, 3), player(n, 9)
    for gap, other, sec in ((1, p1, 20), (3, p3, 60), (9, p9, 120)):
        clear()
        seek(p0, n, 0)
        seek(other, n, 0)
        early, late = cup.pair(sec - 1, n), cup.pair(sec, n)
        chk("승수 차이 %d 은 %d초부터" % (gap, sec), (early, late) == ([], [(p0, other)]), (early, late))
    clear()
    twin, near, far = player(n, 0, 0, 105), player(n, 0, 0, 90), player(n, 1, 0, 100)
    POWER[p0] = 100
    for u in (p0, far, near, twin):
        seek(u, n, 0)
    chk("승수가 같은 쪽, 그다음 전력이 가까운 쪽", cup.pair(30, n)[0] == (p0, twin), cup._found)
    clear()
    old = player(n, 3)
    seek(old, n, 0)
    seek(p0, n, 59)
    chk("오래 기다린 쪽의 시간으로 본다", cup.pair(60, n) == [(old, p0)])
    clear()
    social_block = social.blocked_between
    social.blocked_between = lambda x, y: {x, y} == {p0, near}
    seek(p0, n, 0)
    seek(near, n, 0)
    chk("막은 사이는 안 붙는다", cup.pair(300, n) == [])
    ON.discard(near)
    cup.pair(302, n)
    chk("소켓이 잠깐 끊긴 것으로는 안 빠진다 (다시 붙는 데 1초 넘게 걸린다)", near in cup._wait)
    cup.pair(300 + cup.SOCK_GRACE + 1, n)
    chk("앱을 끈 사람은 빠진다", near not in cup._wait and (near, {"t": "cup", "s": "out", "why": "gone"}) in PUSHED, PUSHED)
    ON.add(near)
    social.blocked_between = social_block
    cup.pair(599, n)
    chk("10분이 되면 빠지고 까닭을 알린다", p0 in cup._wait and cup.pair(600, n) == [] and p0 not in cup._wait
        and (p0, {"t": "cup", "s": "out", "why": "time"}) in PUSHED, PUSHED)

    print("=== 4. 수락 ===")
    clear()
    a, b = player(n), player(n)
    seek(a, n, 0)
    seek(b, n, 5)
    cup.pair(6, n)
    text = json.dumps([cup.state(a, n, 6), PUSHED], ensure_ascii=False)
    chk("상대가 누구인지 안 나간다", "컵%d" % N[0] not in text and '"foeId"' not in text and cup.state(a, n, 6)["found"]["left"] == 20, text[:200])
    chk("한쪽만 받으면 안 열린다", cup.answer(a, True, n, 7) is None and live.my_match(a) is None)
    late = cup.state(a, n, 26.5)
    chk("  시간이 지나고 다음 바퀴 전에도 받은 쪽은 '찾는 중' 이다", late["found"] is None and late["seek"]
        and cup.state(b, n, 26.5)["seek"] is None, (late["seek"], late["found"]))
    cup.pair(26, n)
    chk("20초가 지나면 안 받은 쪽만 빠진다", a in cup._wait and b not in cup._wait and cup._wait[a]["since"] == 0, cup._wait)
    chk("  지나간 상대에는 답할 수 없다", bool(err(cup.answer, b, True, n, 27)))
    chk("  아무도 패가 아니다", run_of(a)["losses"] == run_of(b)["losses"] == 0)
    seek(b, n, 27)
    cup.pair(28, n)
    cup.answer(b, False, n, 29)
    chk("거절하면 상대는 기다린 시간을 지닌 채 돌아간다", cup._wait.get(a, {}).get("since") == 0 and b not in cup._wait)
    seek(b, n, 30)
    cup.pair(31, n)
    TL.befriend(b, near)
    m = live.open_direct(b, near)
    chk("친구 판이 열리면 대기열에서 빠지고 상대는 돌아간다", b not in cup._in and a in cup._wait and (b, {"t": "cup", "s": "out", "why": "live"}) in PUSHED)
    live.act(b, "forfeit", None)
    TL.befriend(a, near)
    live.invite(near, a, n)
    seek(b, n, 40)
    cup.pair(41, n)
    cup.answer(a, True, n, 42)
    chk("초대가 걸린 사람은 판을 못 열고 빠진다, 상대는 다시 기다린다", cup.answer(b, True, n, 42) is None
        and a not in cup._wait and cup._wait.get(b, {}).get("since") == 40)
    chk("  초대가 걸려 있으면 상대를 못 찾는다", "초대가 걸려" in err(cup.seek, a, True, n, 43))
    live.answer(a, live.my_match(a)["id"], False, n)
    chk("  친구 판은 컵의 승패가 아니다", run_of(b)["losses"] == 0 and not db.q("SELECT 1 FROM cup_game WHERE match_id=?", (m["id"],)))


def results():
    print("=== 5. 승패 ===")
    n = at(4)
    a, b = player(n), player(n)
    row = fight(a, b, n)
    chk("둘 다 받으면 판이 열린다", row["state"] == "fighting" and live.kind_of(row) == "cup" and row["a_id"] == a)
    chk("  뽑은 팀이 정한 순서로 나온다", live._load(row).a.team[0].mon["species"] == cup.team(a)[0]["species"])
    chk("싸우는 중에는 순서도 포기도 안 된다", "배틀 중" in err(cup.reorder, a, range(6)) and "배틀 중" in err(cup.give_up, a, n))
    chk("  상대도 못 찾는다", bool(err(cup.seek, a, True, n, 0)))
    live.act(b, "forfeit", None)
    chk("끝나는 순간 세어진다", (run_of(a)["wins"], run_of(b)["losses"]) == (1, 1), (run_of(a)["wins"], run_of(b)["losses"]))
    for _ in range(3):
        cup.settle(a, n)
        cup._on_live(live.get(row["id"]))
    chk("  두 번 세지 않는다", run_of(a)["wins"] == 1 and run_of(b)["losses"] == 1)
    clear()
    seek(a, n, 0)
    seek(b, n, 0)
    chk("같은 두 사람은 오늘 다시 안 만난다", cup.pair(300, n) == [])
    c = player(n)
    fight(a, c, n, a, quiet=True)
    chk("알림이 없어도 상태를 물으면 센다", run_of(c)["losses"] == 0 and cup.state(c, n)["run"]["losses"] == 1
        and cup.state(a, n)["run"]["wins"] == 2)
    d = player(n)
    row = fight(a, d, n)
    db.run("UPDATE live_match SET state='done', result='expired' WHERE id=?", (row["id"],))
    chk("접힌 판은 승도 패도 아니다", cup.state(a, n)["run"]["wins"] == 2 and cup.state(d, n)["run"]["losses"] == 0
        and db.q1("SELECT result FROM cup_game WHERE match_id=? AND user_id=?", (row["id"], a))["result"] == "void")
    e, f = player(n, 4, 2), player(n)
    fight(e, f, n, f)
    chk("3패면 끝난다", (run_of(e)["state"], run_of(e)["why"], run_of(e)["wins"]) == ("done", "loss", 4), dict(run_of(e)))
    chk("  더는 못 기다린다", "먼저 포켓몬을 뽑아" in err(cup.seek, e, True, n, 0))
    g, h = player(n), player(n)
    row = fight(g, h, at(14, 23, 59))
    st = cup.state(g, at(15, 0, 1))
    chk("기간이 끝나도 돌던 판은 이어진다", st["run"]["state"] == "active" and not st["open"])
    chk("  새로 기다릴 수는 없다", "기간이 아닙니다" in err(cup.seek, h, True, at(15), 0))
    CLOCK[0] = at(15, 0, 5)
    live.act(h, "forfeit", None)
    CLOCK[0] = at(4)
    chk("  끝나면 세고 도전을 닫는다", (run_of(g)["wins"], run_of(g)["why"]) == (1, "over"), dict(run_of(g))["why"])


def review():
    print("=== 5-2. 한 도전에서는 한 번 · 이벤트가 닫히는 순간 · 결과에 실리는 기록 ===")
    n = at(5)
    a, b = player(n, 2, 0), player(n, 2, 0)
    m = fight(a, b, n, winner=a)
    out = live.public(m, a, n)
    chk("끝난 판에 내 도전 기록이 실린다", out.get("cup") == {"wins": 3, "losses": 0, "state": "active", "why": None, "next": 5}, out.get("cup"))
    chk("  상대에게는 상대의 것", live.public(m, b, n)["cup"]["losses"] == 1)
    g = db.q1("SELECT waited FROM cup_game WHERE match_id=? AND user_id=?", (m["id"], a))
    chk("기다린 시간을 남긴다", g["waited"] == 200, g["waited"])
    clear()
    seek(a, at(6), 0)
    seek(b, at(6), 0)
    chk("다음 날에도 같은 도전에서는 다시 안 만난다", cup.pair(300, at(6)) == [])
    cup.give_up(b, at(6))
    clear()
    cup.draw(b, at(6), random.Random(1))
    cup.open_card(b, 6)
    seek(a, at(6), 0)
    seek(b, at(6), 0)
    chk("  한쪽의 도전이 그대로면 여전히 안 만난다", cup.pair(300, at(6)) == [])
    cup.give_up(a, at(6))
    cup.draw(a, at(6), random.Random(2))
    cup.open_card(a, 6)
    seek(a, at(6), 0)
    seek(b, at(6), 0)
    chk("  둘 다 새 도전이면 다른 날에는 만난다", cup.pair(300, at(6)) == [(b, a)], cup._found)

    c, d = player(n, 2, 0), player(n, 2, 0)
    m = fight(c, d, n)
    real, cup._fighting = cup._fighting, lambda uid: None    # 판이 '돌고 있다' 고 읽은 바로 뒤에 다른 요청이 끝냈다
    cup.settle(c, at(15))
    cup._fighting = real
    chk("닫히는 순간 끝난 판을 두고 도전을 닫지 않는다", run_of(c)["state"] == "active", run_of(c)["why"])
    live.act(d, "forfeit", None)
    cup.settle(c, at(15))
    got = run_of(c)
    chk("  그 승리까지 세고 닫힌다", (got["wins"], got["state"], got["why"]) == (3, "done", "over"), dict(got))


def rewards():
    print("=== 6. 보상 ===")
    n = at(4)
    a = player(n, 2)
    fight(a, player(n), n, a)
    chk("3승에 이상한사탕 하나", bag(a, "RARECANDY") == 1, bag(a, "RARECANDY"))
    ts = [threading.Thread(target=cup.settle, args=(a, n)) for _ in range(6)]
    [x.start() for x in ts]
    [x.join() for x in ts]
    chk("  겹쳐 불러도 하나", bag(a, "RARECANDY") == 1)
    db.run("UPDATE cup_run SET day='2027-01-01' WHERE user_id=?", (a,))
    cup.give_up(a, n)
    cup.draw(a, n, random.Random(1))
    cup.open_card(a, 6)
    rid = run_of(a)["id"]
    for i in range(6):
        db.run("INSERT INTO cup_game (run_id, user_id, foe_id, match_id, day, result, at) VALUES (?,?,?,?,?,?,?)",
               (rid, a, -1, -900 - i, "2026-01-01", "win", "x"))
    cup.settle(a, n)
    chk("3승 · 5승은 도전마다", bag(a, "RARECANDY") == 2 and bag(a, "BOTTLECAP") == 1, (bag(a, "RARECANDY"), bag(a, "BOTTLECAP")))
    real, boom = eggs.give, []

    def bad(*x, **k):
        boom.append(1)
        raise RuntimeError("검사용 오류")
    eggs.give = bad
    b = player(n)
    fight(a, b, n, a)
    chk("알을 주다 터져도 나머지는 주고 승수는 남는다", boom and run_of(a)["wins"] == 7 and egg_kinds(a) == []
        and bag(a, "GOLDBOTTLECAP") == 1 and bag(a, "RANKTICKETTM") == 1, (run_of(a)["wins"], bag(a, "GOLDBOTTLECAP")))
    eggs.give = real
    cup.state(a, n)
    cup.state(a, n)
    chk("  다음에 알만 마저 준다", egg_kinds(a) == ["mythical"] and bag(a, "GOLDBOTTLECAP") == 1, egg_kinds(a))
    fight(a, player(n), n, a)
    fight(a, player(n), n, a)
    chk("9승까지는 이어진다", run_of(a)["state"] == "active" and cup.state(a, n)["claim"] is None)
    fight(a, player(n), n, a)
    chk("10승이면 완주", (run_of(a)["state"], run_of(a)["why"], run_of(a)["wins"]) == ("done", "clear", 10))
    chk("  전설의 알 · 칭호", egg_kinds(a) == ["legendary", "mythical"]
        and "cup9_clear" in [t["id"] for t in season.owned(a)[0]], egg_kinds(a))
    chk("  도감의 칭호 목록에 나온다 (열리기 전에는 없다)", [(r["owned"], r["open"]) for r in book(a, n)] == [(True, True)]
        and book(a, at(3)) == [], book(a, n))

    u = player(at(7), 2, 0)
    f = player(at(7), 2, 0)
    real_add, real_run = items.bag_add, db.run

    def locked(*_a, **_k):
        raise RuntimeError("database is locked")

    def run_locked(sql, args=()):
        if sql.startswith("UPDATE cup_reward SET given=0"):
            raise RuntimeError("database is locked")
        return real_run(sql, args)
    items.bag_add, db.run = locked, run_locked
    fight(u, f, at(7), winner=u)
    cup.settle(u, at(7))
    items.bag_add, db.run = real_add, real_run
    before = bag(u, "RARECANDY")
    cup.settle(u, at(7))
    cup.settle(u, at(7))
    chk("DB 가 잠겨 주지도 되돌리지도 못했어도 다음에 한 번 준다", before == 0 and bag(u, "RARECANDY") > 0
        and db.q1("SELECT given FROM cup_reward WHERE user_id=?", (u,))["given"] == 1, (before, bag(u, "RARECANDY")))
    one = bag(u, "RARECANDY")
    cup.settle(u, at(7))
    chk("  두 번은 안 준다", bag(u, "RARECANDY") == one)

    print("=== 7. 데려가기 ===")
    st = cup.state(a, n)
    chk("고를 여섯 마리가 온다", len(st["claim"]["team"]) == 6)
    mons = cup._mons(run_of(a))
    keep = config.EVENT_SPECIES
    config.EVENT_SPECIES = mons[1]["species"]
    chk("이벤트 종은 못 고른다", "데려갈 수 없습니다" in err(cup.claim, a, 1, n) and not cup.state(a, n)["claim"]["team"][1]["canClaim"])
    config.EVENT_SPECIES = keep
    size, party = config.BOX_COUNT, config.MAX_PARTY
    config.BOX_COUNT, config.MAX_PARTY = 0, 0
    chk("자리가 없으면 까닭을 알리고 권리는 남는다", "가득" in err(cup.claim, a, 5, n) and cup.state(a, n)["claim"])
    config.BOX_COUNT, config.MAX_PARTY = size, party
    chk("끝나고 하루가 지나면 없다", bool(err(cup.claim, a, 5, at(16))) and cup.me_card(a, at(16)) is None)
    chk("  하루 안이면 카드가 남는다", cup.me_card(a, at(15, 12)) == {"name": C.NAME, "open": False, "claim": True})
    pid = cup.claim(a, 5, at(15, 12))
    m = db.row_to_mon(db.q1("SELECT * FROM pokemon WHERE id=?", (pid,)))
    src = mons[5]
    chk("뽑은 그대로 온다", (m["species"], m["level"], m["nature"], m["ability"], m["moves"])
        == (src["species"], 50, src["nature"], src["ability"], src["moves"]), m)
    chk("  최고 개체값 셋 이상 · 노력치 0 · 도구 없음", sum(v == 31 for v in m["ivs"].values()) >= 3
        and not any(m["evs"].values()) and not m.get("held"), (m["ivs"], m["evs"], m.get("held")))
    chk("  한 번뿐이다", bool(err(cup.claim, a, 4, at(15, 13))) and cup.me_card(a, at(15, 13)) is None)


def book(uid, now):
    """도감의 칭호 목록에서 컵의 줄 (그 시각에 연 것처럼)."""
    keep = cup.title_rows
    cup.title_rows = lambda _now=None: keep(now)
    try:
        return [r for r in achievements.titles(uid)["titles"] if r["id"] == "cup9_clear"]
    finally:
        cup.title_rows = keep


def main():
    db.init()
    season.SEASON = 9
    CLOCK[0] = at(4)
    draws()
    builds()
    match()
    results()
    review()
    rewards()
    print("\n  합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
