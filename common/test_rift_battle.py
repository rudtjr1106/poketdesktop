# -*- coding: utf-8 -*-
"""시간의 균열 엔진 검사 — 실시간 게이지 레이드.

    python common/test_rift_battle.py

서버도 DB 도 없이 common/rift_battle.py 만 본다. **패턴은 여기서 지어낸 것만 쓴다** (실제 이벤트 내용은
저장소에 넣지 않는다 - 비공개 파일).

볼 것.
  · 게이지가 스피드대로 차고, 준비 · 자동 · 우선도 문턱 · 교체 · 쓰러짐의 시각이 맞는가
  · 방어 창이 3초 또는 보스의 다음 행동까지인가 (begin_turn 처럼 양쪽을 지우지 않는다)
  · 맥박(턴 끝)이 사람 수만큼 겹치지 않는가
  · 같은 시드 · 같은 입력이면 같은 판인가 - advance 를 얼마나 자주 부르든
  · 패턴 15종의 효과와 대응, 기운 10종, ★ 배율, 판 시간, 자료 검사의 글
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import pokelogic as P                     # noqa: E402
from common import raid_battle as R                   # noqa: E402
from common import rift_battle as RF                  # noqa: E402

DEX_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "server", "data", "pokedex.json")
OK = FAIL = 0
DEX = None
MOVES = ["TACKLE", "PROTECT", "EMBER", "QUICKATTACK"]


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


def mon(species, level, moves=None):
    sp = DEX.get(species)
    m = P.make_pokemon(sp, level, random.Random(1), shiny_rate=10 ** 9)
    m["ivs"] = dict((s, 31) for s in P.STATS)
    m["evs"] = dict((s, 0) for s in P.STATS)
    m["nature"] = "HARDY"
    m["held"] = None
    m["ability"] = None
    if moves:
        m["moves"] = list(moves)
    return m


def build(n=2, boss="SNORLAX", bmoves=("SPLASH",), team=("JOLTEON", "SNORLAX"), moves=MOVES,
          star=1, patterns=(), mods=(), seed=3, mult=1000.0, legend=None, blevel=60, teams=None):
    teams = teams or [team] * n
    players = [{"uid": k + 1, "name": "P%d" % (k + 1),
                "team": [R.leveled(mon(s, 50, moves), 50) for s in teams[k]]} for k in range(n)]
    lg = legend if legend is not None else {"num": 1, "name": "시험전설", "patterns": list(patterns)}
    return RF.RiftBattle(DEX, players, mon(boss, blevel, bmoves), star, lg, list(mods), seed=seed, mult=mult)


def full(rf, i):
    return rf.seats[i].g.full_at()


def go(rf, t):
    return rf.advance(t)


def act_ready(rf, i, choice, extra=0.0):
    """그 자리 게이지가 찰 때(+extra)까지 가서 누른다. (그 사이의 일, 누른 뒤의 일)"""
    t = full(rf, i) + extra
    before = rf.advance(t)
    return before, rf.act(i, choice, t)


def mv(key, **kw):
    d = {"kind": "move", "move": key}
    d.update(kw)
    return d


def of(ev, t, **kw):
    return [e for e in ev if e.get("t") == t and all(e.get(k) == v for k, v in kw.items())]


def raises(fn):
    try:
        fn()
    except ValueError as e:
        return str(e) or True
    return False


def pat(pid, kind, trigger, params=None, tele=0, name=None, stars=1):
    return {"id": pid, "kind": kind, "name": name or pid, "stars": stars, "trigger": trigger,
            "tele": tele, "params": params or {}}


def main():
    global DEX
    DEX = P.Pokedex.load(DEX_PATH)

    print("=== 게이지가 차는 시간 ===")
    chk("스피드 100 = 4.5초", abs(RF.fill_secs(100) - 4.5) < 1e-9, RF.fill_secs(100))
    chk("스피드 200 ≈ 3.0초", abs(RF.fill_secs(200) - 2.97) < 0.01, RF.fill_secs(200))
    chk("스피드 50 ≈ 6.8초", abs(RF.fill_secs(50) - 6.82) < 0.01, RF.fill_secs(50))
    chk("아주 빨라도 2.2초", RF.fill_secs(2000) == 2.2)
    chk("아주 느려도 9.0초", RF.fill_secs(3) == 9.0)
    chk("반전이면 느릴수록 빠르다", RF.fill_secs(50, True) < RF.fill_secs(200, True))
    rf = build(teams=[("JOLTEON", "SNORLAX"), ("SNORLAX", "JOLTEON")])
    ev = rf.start(0.0)
    spe = rf.players[0].bt.speed("me")
    v = rf.view(0, 1.0)
    chk("보기: 차는 중이면 rate 를 준다 (앱이 사이를 그린다)", v["players"][1]["gauge"]["rate"] > 0
        and 0 < v["players"][1]["gauge"]["v"] < 1, v["players"][1]["gauge"])
    chk("시작 일: 등장 · 자리 둘", of(ev, "intro") and len(of(ev, "switch")) == 2, [e["t"] for e in ev])
    chk("게이지 속도 = 1 / 찬 시간", abs(rf.seats[0].g.rate - 1.0 / RF.fill_secs(spe)) < 1e-9)
    ev = go(rf, full(rf, 0) - 0.01)
    chk("차기 전에는 준비 아님", not of(ev, "ready", p=0) and rf.seats[0].ready_at is None)
    want = RF.fill_secs(spe)
    ev = go(rf, want + 0.01)
    chk("스피드대로 찬 시각에 ready", of(ev, "ready", p=0) and abs(of(ev, "ready", p=0)[0]["at"] - want) < 0.002,
        (of(ev, "ready", p=0), want))
    v = rf.view(0, want + 0.5)
    chk("보기: 찬 게이지는 v 1 · rate 0 · ready", v["players"][0]["gauge"] == {"v": 1.0, "rate": 0.0}
        and v["players"][0]["ready"], v["players"][0]["gauge"])
    chk("느린 쪽은 더 늦게 찬다", full(rf, 1) > want + 1, full(rf, 1))

    print("=== 준비 · 자동 ===")
    ev = go(rf, want + 9.9)
    chk("10초가 안 됐으면 자동 없음", not of(ev, "auto", p=0))
    ev = go(rf, want + 10.05)
    chk("10초 지나면 자동 (가장 센 기술)", of(ev, "auto", p=0) and of(ev, "move", p=0, who="me"), [e["t"] for e in ev])
    chk("자동 뒤 게이지 0 부터", rf.seats[0].g.at(want + 10.0) < 0.01 and rf.seats[0].ready_at is None)
    chk("기여에 자동 횟수", rf.damage_by_player()[0]["auto"] == 1, rf.damage_by_player())

    print("=== 우선도 문턱 0.8 ===")
    rf = build()
    rf.start(0.0)
    t08 = full(rf, 0) - 0.15 * RF.fill_secs(rf.players[0].bt.speed("me"))
    go(rf, t08)
    chk("0.85 에서 몸통박치기는 안 된다", raises(lambda: rf.act(0, mv("TACKLE"), t08)))
    ev = rf.act(0, mv("QUICKATTACK"), t08)
    chk("0.85 에서 전광석화는 된다", of(ev, "move", p=0, who="me"), [e["t"] for e in ev])
    chk("쓰고 나면 0 부터", rf.seats[0].g.at(t08) == 0.0)
    rf = build(moves=["TACKLE", "PROTECT", "QUICKATTACK", "VITALTHROW"])
    rf.start(0.0)
    t = full(rf, 0) - 0.1
    go(rf, t)
    chk("우선도 음수(당수)는 1.0 그대로", raises(lambda: rf.act(0, mv("VITALTHROW"), t)))
    chk("방어(+4)도 0.8 에서", not raises(lambda: rf.act(0, mv("PROTECT"), t)))
    chk("틀린 기술은 ValueError", raises(lambda: rf.act(1, mv("HYPERBEAM"), full(rf, 1))))
    chk("모르는 행동은 ValueError", raises(lambda: rf.act(1, {"kind": "dance"}, full(rf, 1))))
    # Prankster 처럼 특성이 주는 우선도는 SM.priority 에 이미 있다 - 두 번 더하지 않는다
    rf = build(team=("SABLEYE",), moves=["CONFUSERAY", "TACKLE"])
    rf.players[0].mon.ability = "PRANKSTER"
    chk("짓궂은마음 변화기 우선도 +1 (한 번만)", rf.priority(0, "CONFUSERAY") == 1, rf.priority(0, "CONFUSERAY"))

    print("=== 교체 · 쓰러짐 ===")
    rf = build()
    rf.start(0.0)
    _b, ev = act_ready(rf, 0, {"kind": "switch", "slot": 1})
    t = full(rf, 0)
    chk("교체 일", of(ev, "switch", p=0) and rf.players[0].slot == 1)
    tsw = [e for e in ev if e["t"] == "switch"][0]["at"]
    chk("교체해 들어온 포켓몬은 0.5 에서", abs(rf.seats[0].g.at(tsw) - 0.5) < 1e-9, rf.seats[0].g.at(tsw))
    chk("같은 자리로는 못 바꾼다", raises(lambda: rf.act(0, {"kind": "switch", "slot": 1}, t + 20)))
    rf = build(bmoves=("TACKLE",), team=("PICHU", "SNORLAX"))
    rf.start(0.0)
    rf.players[0].mon.hp = 1
    ev = []
    t = 0.0
    while not of(ev, "faint", p=0, who="me") and t < 60:
        t += 0.05
        ev += go(rf, t)
    tf = of(ev, "faint", p=0, who="me")[0]["at"]
    chk("쓰러짐", tf > 0, tf)
    chk("기다리는 동안 행동 불가", raises(lambda: rf.act(0, mv("TACKLE"), tf + 0.5)))
    v = rf.view(0, tf + 0.5)
    chk("보기: waiting", v["players"][0]["waiting"] and not v["canAct"], v["players"][0])
    ev = go(rf, tf + 2.05)
    sw = of(ev, "switch", p=0)
    chk("2초 뒤 다음 포켓몬", sw and abs(sw[0]["at"] - (tf + 2.0)) < 0.002, sw)
    chk("다음 포켓몬은 게이지 0 에서", rf.gauge(0) < 0.03, rf.gauge(0))
    # 모두 쓰러지면 구경, 모두 구경이면 진다
    rf = build(n=1, bmoves=("TACKLE",), team=("PICHU",))
    rf.start(0.0)
    rf.players[0].mon.hp = 1
    ev = go(rf, 120)
    chk("혼자 다 쓰러지면 out · lost", of(ev, "out", p=0) and rf.over == "lost", rf.over)
    chk("끝난 판에는 행동 불가", raises(lambda: rf.act(0, mv("TACKLE"), 31)))

    print("=== 유턴 · 반동 ===")
    rf = build(moves=["UTURN", "HYPERBEAM", "TACKLE"])
    rf.start(0.0)
    _b, ev = act_ready(rf, 0, mv("UTURN"))
    t = ev[-1]["at"]
    chk("유턴으로 바뀌면 새 포켓몬은 0 에서", rf.players[0].slot == 1 and rf.seats[0].g.at(t) < 1e-9,
        (rf.players[0].slot, rf.seats[0].g.at(t)))
    for seed in range(1, 30):                 # 파괴광선이 맞는 판 (90%)
        rf = build(moves=["HYPERBEAM", "TACKLE"], seed=seed)
        rf.start(0.0)
        _b, ev = act_ready(rf, 1, mv("HYPERBEAM"))
        if rf.players[1].mon.cond.get("recharge"):
            break
    hb = of(ev, "hit", p=1, target="foe")
    ev = go(rf, full(rf, 1) + 0.01)
    chk("파괴광선 다음은 게이지가 차자마자 저절로 반동", any("반동" in (e.get("text") or "") for e in ev if e.get("p") == 1)
        and hb, [e.get("text") for e in ev if e.get("p") == 1])
    chk("반동은 자동(auto)으로 안 센다", not of(ev, "auto", p=1))

    print("=== 방어 창 ===")
    rf = build(bmoves=("TACKLE",), team=("JOLTEON",), n=1)
    rf.start(0.0)
    tb = rf.bg.full_at()
    chk("(보스가 사람보다 늦게 찬다)", tb > full(rf, 0) + 0.5, (tb, full(rf, 0)))
    go(rf, tb - 0.2)
    rf.act(0, mv("PROTECT"), tb - 0.2)
    ev = go(rf, tb + 0.01)
    chk("창 안의 보스 공격은 막힌다", any("지켰다" in (e.get("text") or "") for e in ev), [e.get("text") for e in ev])
    chk("보스가 한 번 움직이면 방어가 닫힌다", not rf.players[0].mon.cond.get("protect"))
    tb2 = rf.bg.full_at()
    ev = go(rf, tb2 + 0.01)
    chk("다음 보스 공격은 맞는다", of(ev, "hit", target="me"), [e["t"] for e in ev])
    rf = build(bmoves=("TACKLE",), team=("JOLTEON",), n=1, boss="SHUCKLE")
    rf.start(0.0)
    tb = rf.bg.full_at()
    tp = full(rf, 0)
    chk("(보스가 방어 창보다 늦게 움직인다)", tb > tp + 3.2, (tb, tp))
    go(rf, tp)
    rf.act(0, mv("PROTECT"), tp)
    ev = go(rf, tp + 3.01)
    chk("3초가 지나면 혼자서도 닫힌다", not rf.players[0].mon.cond.get("protect")
        and rf.seats[0].guard_until is None)
    ev = go(rf, tb + 0.01)
    chk("닫힌 뒤의 공격은 맞는다", of(ev, "hit", target="me"), [e["t"] for e in ev])
    # 보스 쪽 방어(begin_turn)가 사람 쪽을 지우지 않는다: 두 사람 중 하나만 방어
    rf = build(bmoves=("TACKLE",), team=("JOLTEON",), n=2)
    rf.start(0.0)
    tb = rf.bg.full_at()
    go(rf, tb - 0.3)
    rf.act(1, mv("PROTECT"), tb - 0.3)
    rf.act(0, mv("TACKLE"), tb - 0.2)
    chk("내가 때려도 남의 방어는 그대로", rf.players[1].mon.cond.get("protect") == "PROTECT")

    print("=== 날따름 (보통 공격) ===")
    rf = build(bmoves=("TACKLE",), team=("CLEFABLE",), n=2, moves=["FOLLOWME", "TACKLE"])
    rf.start(0.0)
    tb = rf.bg.full_at()
    go(rf, tb - 0.3)
    rf.players[0].damage = 10 ** 6            # 보통은 많이 때린 사람 쪽을 노린다
    ev = rf.act(1, mv("FOLLOWME"), tb - 0.3)
    chk("날따름은 1:1 처럼 실패하지 않는다", any("주목" in (e.get("text") or "") for e in ev),
        [e.get("text") for e in ev])
    ev = go(rf, tb + 0.01)
    hits = of(ev, "hit", target="me")
    chk("창 안의 보스 공격은 날따름 쓴 사람에게", hits and hits[0]["p"] == 1, [(e["t"], e.get("p")) for e in ev])

    print("=== 풀죽음 ===")
    rf = build(n=1, team=("JOLTEON",))
    rf.start(0.0)
    rf.players[0].mon.flinched = True
    _b, ev = act_ready(rf, 0, mv("TACKLE"))
    chk("풀죽은 채로 누르면 그 행동은 날아간다", any("풀이 죽어" in (e.get("text") or "") for e in ev))
    chk("행동 뒤 풀죽음은 풀린다 (영영 못 움직이지 않는다)", not rf.players[0].mon.flinched)
    _b, ev = act_ready(rf, 0, mv("TACKLE"))
    chk("다음 행동은 된다", of(ev, "hit", p=0, target="foe"))
    rf = build(n=1, team=("JOLTEON",), moves=["FAKEOUT", "TACKLE"])
    rf.start(0.0)
    _b, ev = act_ready(rf, 0, mv("FAKEOUT"))
    chk("보스 게이지가 낮을 때 속이기의 풀죽음은 안 붙는다", not rf.boss.flinched and rf.bg.at(rf.t) < 0.8)
    rf = build(n=1, team=("JOLTEON",), moves=["SUCKERPUNCH", "TACKLE"])
    rf.start(0.0)
    _b, ev = act_ready(rf, 0, mv("SUCKERPUNCH"))
    chk("기습은 '모른다' 로 보고 나간다", of(ev, "hit", p=0, target="foe"), [e.get("text") for e in ev])

    print("=== 맥박 (턴 끝) ===")
    for n in (1, 3):
        rf = build(n=n, team=("SNORLAX",), moves=["SPLASH"])
        rf.start(0.0)
        rf.boss.status = "burn"
        hp = rf.boss.hp
        ev = go(rf, 8.01)
        chip = [e for e in ev if e["t"] == "chip" and e.get("who") == "foe"]
        chk("%d명이어도 화상은 맥박 한 번에 한 번" % n, len(chip) == 1 and hp - rf.boss.hp == max(1, int(round(max(1, rf.boss.maxhp // 16) / rf.hp_mult))),
            (len(chip), hp - rf.boss.hp))
        chk("맥박은 8초마다", [e["at"] for e in of(ev, "pulse")] == [8.0], of(ev, "pulse"))
    rf = build(n=2, team=("SNORLAX",), moves=["SPLASH", "RAINDANCE"])
    rf.start(0.0)
    _b, ev = act_ready(rf, 0, mv("RAINDANCE"))
    chk("비바라기", rf.field.weather == "rain")
    ev = go(rf, 60)
    stop = [e for e in ev if e.get("text") == "비가 그쳤다!"]
    chk("날씨의 5턴은 맥박 5번", stop and abs(stop[0]["at"] - 40.0) < 0.01, [e["at"] for e in stop])

    print("=== 결정적 ===")

    def script(step, seed=11):
        rf = build(n=3, bmoves=("TACKLE", "BODYSLAM"), team=("JOLTEON", "SNORLAX"), seed=seed, mult=30,
                   patterns=[pat("n", "nuke", {"every": 20}, {"move": "HYPERVOICE"}, tele=2),
                             pat("m", "mark", {"every": 25}, {"move": "BODYSLAM", "pick": "random"}, tele=3),
                             pat("g", "gap", {"after": "n"}, {"secs": 3})])
        out = rf.start(0.0)
        plan = {}
        t = 0.0
        while not rf.over and t < 100:
            t = round(t + step, 6)
            out += rf.advance(t)
            for i in range(3):
                if rf.seats[i].ready_at is not None and rf._active(i) and rf.seats[i].frozen_until is None:
                    k = plan.get(i, 0)
                    plan[i] = k + 1
                    ch = mv(["TACKLE", "EMBER", "PROTECT"][k % 3])
                    try:
                        out += rf.act(i, ch, t)
                    except ValueError:
                        pass
        return out, rf
    a, ra = script(0.1)
    b, rb = script(0.1)
    chk("같은 시드 · 같은 입력이면 같은 판", json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True))
    c, rc = script(0.1, seed=12)
    chk("시드가 다르면 다른 판", json.dumps(a, sort_keys=True) != json.dumps(c, sort_keys=True))
    # advance 를 자주 부르든 드물게 부르든: 행동이 없는 판은 똑같다
    def idle(steps):
        rf = build(n=2, bmoves=("TACKLE",), seed=5, mult=50,
                   patterns=[pat("n", "nuke", {"every": 15}, {"move": "HYPERVOICE"}, tele=2)])
        out = rf.start(0.0)
        for t in steps:
            out += rf.advance(t)
        return out
    x = idle([k * 0.1 for k in range(1, 901)])
    y = idle([k * 7.3 for k in range(1, 13)] + [90.0])
    chk("advance 를 부르는 간격과 상관없다", json.dumps(x, sort_keys=True) == json.dumps(y, sort_keys=True),
        (len(x), len(y)))
    chk("일은 시각 순서대로", all(x[k]["at"] <= x[k + 1]["at"] for k in range(len(x) - 1)))
    chk("모든 일에 at", all("at" in e for e in a))

    print("=== 패턴: nuke (대기술) ===")
    lg = [pat("n1", "nuke", {"time": 5}, {"move": "HYPERVOICE"}, tele=2, name="대분화!")]
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 5.01)
    tl = of(ev, "tele", id="n1")
    chk("예고가 뜬다 (secs)", tl and tl[0]["secs"] == 2 and tl[0]["name"] == "대분화!", tl)
    chk("예고 중 보스 게이지는 멈춘다", rf.bg.rate == 0.0 and rf.view(None, 6)["tele"]["left"] == 1.0)
    rf.act(0, mv("PROTECT"), 6.5)
    ev = go(rf, 7.01)
    chk("예고 끝 teleEnd", of(ev, "teleEnd", id="n1"))
    chk("방어한 사람은 안 맞는다", not of(ev, "hit", p=0) and any("지켰다" in (e.get("text") or "")
                                                            for e in ev if e.get("p") == 0))
    chk("안 한 사람은 맞는다 (pat 표시)", of(ev, "hit", p=1, pat="n1"), [(e["t"], e.get("p")) for e in ev])
    chk("끝나면 보스 게이지가 다시 찬다", rf.bg.rate > 0)

    def nuke_dmg(mods):
        rf = build(patterns=[pat("n1", "nuke", {"time": 2}, {"move": "HYPERVOICE", "weather": {"sand": 2.0}})],
                   mods=mods, seed=4, team=("SNORLAX",))
        rf.start(0.0)
        ev = go(rf, 2.01)
        return sum(e["damage"] for e in of(ev, "hit", pat="n1"))
    d0, d1 = nuke_dmg([]), nuke_dmg([{"kind": "weather", "name": "모래", "params": {"weather": "sand"}}])
    chk("날씨 배율 (모래일 때 x2)", 1.8 < d1 / float(d0) < 2.2, (d0, d1))
    rf = build(patterns=[pat("n1", "nuke", {"time": 4}, {"move": "HYPERVOICE", "guard": False}, tele=1)])
    rf.start(0.0)
    rf.act(0, mv("PROTECT"), 3.9)
    ev = go(rf, 5.01)
    chk("guard false 면 방어로 못 막는다", of(ev, "hit", p=0, pat="n1"))

    print("=== 패턴: mark (표식) · 날따름 ===")
    lg = [pat("m1", "mark", {"time": 5}, {"move": "HYPERVOICE", "power": 2.0, "pick": "top"}, tele=3)]
    rf = build(patterns=lg, team=("CLEFABLE",), moves=["FOLLOWME", "TACKLE", "PROTECT"])
    rf.start(0.0)
    rf.players[0].damage = 999
    ev = go(rf, 5.01)
    tl = of(ev, "tele", id="m1")
    chk("가장 많이 때린 사람이 찍힌다", tl and tl[0]["target"] == 0, tl)
    ev = rf.act(1, mv("FOLLOWME"), 6.0)
    rd = of(ev, "tele", id="m1", redirect=True)
    chk("날따름으로 표식이 옮겨 온다", rd and rd[0]["target"] == 1 and rf.view(None, 6.0)["tele"]["target"] == 1, rd)
    ev = go(rf, 8.01)
    chk("옮겨 간 사람이 맞는다", of(ev, "hit", p=1, pat="m1") and not of(ev, "hit", p=0, pat="m1"))
    lg = [pat("m1", "mark", {"time": 5}, {"move": "HYPERVOICE", "pick": "top", "redirect": False}, tele=3)]
    rf = build(patterns=lg, team=("CLEFABLE",), moves=["RAGEPOWDER", "TACKLE", "PROTECT"])
    rf.start(0.0)
    rf.players[0].damage = 999
    go(rf, 5.01)
    rf.act(1, mv("RAGEPOWDER"), 6.0)
    ev = go(rf, 8.01)
    chk("redirect false 면 안 옮겨 간다", of(ev, "hit", p=0, pat="m1"))
    lg = [pat("m1", "mark", {"time": 5}, {"move": "HYPERVOICE", "pick": "top"}, tele=3)]
    rf = build(patterns=lg, team=("CLEFABLE",), moves=["SPOTLIGHT", "TACKLE", "PROTECT"])
    rf.start(0.0)
    rf.players[0].damage = 999
    go(rf, 5.01)
    rf.act(0, mv("PROTECT"), 7.5)
    ev = go(rf, 8.01)
    chk("찍힌 사람이 방어하면 안 맞는다", not of(ev, "hit", pat="m1"))
    rf = build(patterns=lg, team=("CLEFABLE",), moves=["SPOTLIGHT", "TACKLE"])
    rf.start(0.0)
    rf.players[0].damage = 999
    go(rf, 5.01)
    ev = rf.act(1, mv("SPOTLIGHT"), 6.0)
    chk("스포트라이트로도 옮겨 온다", rf.tele["target"] == 1, rf.tele and rf.tele["target"])

    print("=== 패턴: stance (반사 자세) ===")
    lg = [pat("s1", "stance", {"time": 1}, {"cat": "physical", "secs": 30})]
    rf = build(patterns=lg, moves=["TACKLE", "SWIFT"])
    ev = rf.start(0.0)
    ev = go(rf, 1.01)
    chk("자세 일 {cat, secs}", of(ev, "stance", cat="physical", secs=30.0), of(ev, "stance"))
    hp, mhp = rf.boss.hp, rf.players[0].mon.hp
    _b, ev = act_ready(rf, 0, mv("TACKLE"))
    chk("물리 공격은 보스를 못 깎는다", rf.boss.hp == hp, (hp, rf.boss.hp))
    chk("때린 쪽이 그대로 받는다", rf.players[0].mon.hp < mhp and of(ev, "chip", p=0, reflect=True))
    _b, ev = act_ready(rf, 1, mv("SWIFT"))
    chk("특수 공격은 들어간다", rf.boss.hp < hp)
    ev = go(rf, 31.5)
    chk("끝나면 cat None", of(ev, "stance", cat=None))
    lg = [pat("s1", "stance", {"every": 10, "from": 1}, {"cat": "alt", "secs": 5})]
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 22)
    chk("alt 는 물리 -> 특수 -> 물리", [e["cat"] for e in of(ev, "stance") if e["cat"]]
        == ["physical", "special", "physical"], [e["cat"] for e in of(ev, "stance")])

    print("=== 패턴: absorb (흡수) ===")
    lg = [pat("a1", "absorb", {"time": 1}, {"type": "NORMAL", "secs": 30})]
    rf = build(patterns=lg)
    rf.start(0.0)
    go(rf, 1.01)
    rf.boss.hp = rf.boss.maxhp // 2
    hp = rf.boss.hp
    _b, ev = act_ready(rf, 0, mv("TACKLE"))
    chk("그 타입 공격은 보스를 회복시킨다", rf.boss.hp > hp and of(ev, "heal", who="foe", absorb=True), (hp, rf.boss.hp))
    chk("흡수한 데미지는 기여로 안 센다", rf.players[0].damage == 0)
    hp = rf.boss.hp
    _b, ev = act_ready(rf, 1, mv("EMBER"))
    chk("다른 타입은 들어간다", rf.boss.hp < hp)
    chk("보기: absorb", rf.view(None, rf.t)["boss"]["absorb"]["type"] == "NORMAL")

    print("=== 패턴: weather (날씨 강제) ===")
    lg = [pat("w1", "weather", {"time": 1}, {"weather": "rain", "pulses": 2})]
    rf = build(patterns=lg, moves=["SUNNYDAY", "TACKLE"])
    rf.start(0.0)
    ev = go(rf, 1.01)
    chk("비를 깐다", rf.field.weather == "rain" and of(ev, "weather", weather="rain"))
    ev = go(rf, 17)
    chk("맥박 2번 뒤 그친다", rf.field.weather is None, rf.field.weather)
    rf = build(patterns=lg, moves=["SUNNYDAY", "TACKLE"])
    rf.start(0.0)
    go(rf, 1.01)
    act_ready(rf, 0, mv("SUNNYDAY"))
    chk("사람의 날씨 기술로 덮는다", rf.field.weather == "sun")

    print("=== 패턴: room (반전) ===")
    lg = [pat("r1", "room", {"time": 1}, {"secs": 10})]
    rf = build(patterns=lg, n=2, team=("JOLTEON", "SNORLAX"))
    rf.start(0.0)
    rf.players[1].slot = 1
    rf.players[1].bt.me = rf.players[1].mon
    rf._rerate(0.0)
    fast, slow = rf.seats[0].g.rate, rf.seats[1].g.rate
    chk("(평소엔 빠른 쪽이 빨리 찬다)", fast > slow, (fast, slow))
    ev = go(rf, 1.01)
    chk("room 일", of(ev, "room", secs=10.0))
    chk("반전 중에는 느린 쪽이 빨리 찬다", rf.seats[1].g.rate > rf.seats[0].g.rate or rf.seats[0].ready_at,
        (rf.seats[0].g.rate, rf.seats[1].g.rate))
    chk("보기: inverted", rf.view(None, 2)["effects"]["inverted"] and rf.view(None, 2)["effects"]["room"] > 0)
    ev = go(rf, 11.01)
    chk("끝나면 room 0", of(ev, "room", secs=0))
    rf = build(patterns=lg, moves=["TRICKROOM", "TACKLE"])
    rf.start(0.0)
    go(rf, 1.01)
    act_ready(rf, 0, mv("TRICKROOM"))
    chk("트릭룸을 겹치면 서로 지운다", not rf._inverted())

    print("=== 패턴: haste (가속) ===")
    lg = [pat("h1", "haste", {"time": 1}, {"every": 5, "step": 0.1, "max": 1.3})]
    rf = build(patterns=lg, n=2)
    rf.start(0.0)
    m0 = rf.boss_mult()
    ev = go(rf, 30)
    hs = [e["mult"] for e in of(ev, "haste")]
    chk("곧바로 한 칸, 5초마다 한 칸, 상한에서 멈춘다", hs == [1.1, 1.2, 1.3], hs)
    chk("보스 게이지 배율에 곱해진다", abs(rf.boss_mult() - m0 * 1.3) < 1e-9)

    print("=== 패턴: shield (보호막) ===")
    lg = [pat("sh", "shield", {"time": 1}, {"secs": 10, "size": 0.01}),
          pat("ok", "gap", {"after": "sh", "on": "cut"}, {"secs": 2}),
          pat("ng", "rage", {"after": "sh", "on": "held"})]
    rf = build(patterns=lg, mult=5)
    rf.start(0.0)
    ev = go(rf, 1.01)
    chk("막이 선다 (secs)", of(ev, "shieldUp", secs=10.0) and rf.view(None, 2)["boss"]["shield"]["left"] > 8.5)
    hp = rf.boss.hp
    ev = []
    for _ in range(4):
        _b, e2 = act_ready(rf, 0, mv("TACKLE"))
        ev += _b + e2
        if rf.rb.shield is None:
            break
    chk("막이 데미지를 받는다 (체력은 넘친 만큼만)", of(ev, "shield"))
    chk("깨면 shieldBreak · on cut 계기", of(ev, "shieldBreak") and rf.gap is not None, [e["t"] for e in ev])
    rf = build(patterns=lg, n=2, team=("SNORLAX",))
    rf.start(0.0)
    hp0 = [p.mon.hp for p in rf.players]
    ev = go(rf, 11.05)
    chk("못 깨면 shieldHeld · 모두 roar 만큼", of(ev, "shieldHeld") and of(ev, "roar")
        and all(p.mon.hp == h - int(p.mon.maxhp * 0.45) for p, h in zip(rf.players, hp0)),
        [(p.mon.hp, h) for p, h in zip(rf.players, hp0)])
    chk("on held 계기 (분노)", rf.raged)

    print("=== 패턴: channel (끊기) ===")
    lg = [pat("c1", "channel", {"time": 1}, {"secs": 10, "need": 2, "fail": {"kind": "heal", "ratio": 0.5}})]
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 1.01)
    chk("channel 일 {need, got 0, secs}", of(ev, "channel", need=2, got=0, secs=10.0))
    chk("기를 모으는 동안 보스 게이지 멈춤", rf.bg.rate == 0.0)
    _b, ev = act_ready(rf, 0, mv("TACKLE"))
    chk("한 타입 맞히면 got 1", of(ev, "channel", got=1))
    _b, ev = act_ready(rf, 0, mv("TACKLE"))
    chk("같은 타입은 또 안 센다", not of(ev, "channel"))
    _b, ev = act_ready(rf, 1, mv("EMBER"))
    chk("다른 타입으로 끊긴다", of(ev, "channelCut") and rf.channel is None)
    rf = build(patterns=lg)
    rf.start(0.0)
    rf.boss.hp = rf.boss.maxhp // 4
    ev = go(rf, 11.05)
    chk("못 끊으면 실패 효과 (회복)", of(ev, "heal", who="foe", pat="c1") and rf.boss.hp > rf.boss.maxhp // 2)
    lg = [pat("c1", "channel", {"time": 1}, {"secs": 5, "need": 3,
                                              "fail": [{"kind": "nuke", "move": "HYPERVOICE"},
                                                       {"kind": "boost", "stats": {"atk": 2}}]})]
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 6.05)
    chk("실패 효과 목록 (대기술 + 강화)", of(ev, "hit", pat="c1") and rf.boss.stages["atk"] == 2)

    print("=== 패턴: freeze (얼음 표식) ===")
    lg = [pat("fz", "freeze", {"time": 1}, {"count": 1, "secs": 12}, tele=1)]
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 2.01)
    fz = of(ev, "freeze")
    chk("한 사람이 언다", len(fz) == 1, fz)
    k = fz[0]["p"]
    o = 1 - k
    chk("언 동안 게이지 멈춤 · 행동 불가", rf.seats[k].g.rate == 0 and raises(lambda: rf.act(k, mv("TACKLE"), 2.5)))
    chk("보기: frozen", rf.view(None, 2.5)["players"][k]["frozen"])
    _b, ev = act_ready(rf, o, mv("TACKLE"))
    chk("불꽃이 아니면 안 녹는다", rf.seats[k].frozen_until is not None)
    _b, ev = act_ready(rf, o, mv("EMBER"))
    th = of(ev, "thaw", p=k)
    chk("동료의 불꽃 기술로 녹는다 (by)", th and th[0]["by"] == o and rf.seats[k].frozen_until is None, th)
    chk("불꽃 기술은 보스도 친다", of(ev, "hit", p=o, target="foe"))
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 2.01)
    k = of(ev, "freeze")[0]["p"]
    ev = go(rf, 14.05)
    th = of(ev, "thaw", p=k)
    chk("12초 뒤 저절로 녹는다", th and abs(th[0]["at"] - 14.0) < 0.01 and th[0]["by"] is None, th)

    print("=== 패턴: rewind (되감기) ===")
    lg = [pat("rw", "rewind", {"time": 20}, {"above": 0.3, "back": 10}),
          pat("ok", "rage", {"after": "rw", "on": "cut"})]
    rf = build(patterns=lg, mult=5)
    rf.start(0.0)
    go(rf, 9.0)
    hp10 = rf.boss.hp
    go(rf, 11.0)
    rf.boss.hp = int(rf.boss.maxhp * 0.6)
    ev = go(rf, 20.01)
    rw = of(ev, "rewind")
    chk("체력이 많으면 10초 전으로 되돌린다", rw and rf.boss.hp >= int(rf.boss.maxhp * 0.6), (rw, hp10))
    rf = build(patterns=lg, mult=5)
    rf.start(0.0)
    go(rf, 11.0)
    rf.boss.hp = int(rf.boss.maxhp * 0.25)
    ev = go(rf, 20.01)
    chk("above 아래로 몰아치면 안 되감긴다 (on cut)", not of(ev, "rewind") and rf.raged)

    print("=== 패턴: wake (슬로스타트) ===")
    lg = [pat("wk", "wake", {"time": 0}, {"secs": 10, "slow": 0.5, "fast": 1.4, "stats": {"atk": 1}})]
    rf = build(patterns=lg, n=2)
    base = rf.boss_mult()
    ev = rf.start(0.0)
    chk("처음엔 x slow", abs(rf.boss_mult() - base * 0.5) < 1e-9, rf.boss_mult())
    ev = go(rf, 10.01)
    chk("secs 뒤 깨어난다 (wake 일 · 능력)", of(ev, "wake") and rf.boss.stages["atk"] == 1)
    chk("깨면 x fast", abs(rf.boss_mult() - base * 1.4) < 1e-9)
    lg = [pat("wk", "wake", {"time": 0}, {"secs": 60, "hp": 0.5})]
    rf = build(patterns=lg, mult=5)
    rf.start(0.0)
    rf.boss.hp = rf.boss.maxhp // 3
    ev = go(rf, 5.0)                          # 체력은 일이 있을 때 본다 (사람 게이지가 찬다)
    chk("체력이 hp 밑이면 일찍 깬다", of(ev, "wake") and of(ev, "wake")[0]["at"] < 5, of(ev, "wake"))

    print("=== 패턴: gap (빈틈) ===")

    def gap_hit(mult):
        lg = [pat("n1", "nuke", {"time": 1}, {"move": "SPLASH"}),
              pat("g1", "gap", {"after": "n1"}, {"secs": 30, "mult": mult})]
        rf = build(patterns=lg, seed=8)
        rf.start(0.0)
        go(rf, 1.01)
        hp = rf.boss.hp
        _b, ev = act_ready(rf, 0, mv("TACKLE"))
        return hp - rf.boss.hp, rf, ev
    d1, rf1, _ = gap_hit(1.0)
    d2, rf2, ev = gap_hit(1.5)
    chk("대기술 뒤 빈틈 (after)", rf2.gap is not None)
    chk("빈틈에는 데미지 x mult", abs(d2 - d1 * 1.5) <= 1, (d1, d2))
    chk("빈틈 동안 보스 게이지 멈춤", rf2.bg.rate == 0.0)
    chk("보여주는 데미지도 x mult", of(ev, "hit", p=0)[0]["damage"] == d2, (of(ev, "hit", p=0), d2))

    print("=== 패턴: form (폼 체인지) ===")
    lg = [pat("f1", "form", {"time": 1}, {"name": "불꽃폼", "types": ["FIRE"], "base": {"spe": 200},
                                         "moves": ["EMBER"]}, tele=1),
          pat("r1", "rage", {"form": "불꽃폼"})]
    rf = build(patterns=lg)
    rf.start(0.0)
    spe0 = rf.boss.stat("spe")
    hp0 = (rf.boss.hp, rf.boss.maxhp)
    ev = go(rf, 2.01)
    f = of(ev, "form", name="불꽃폼")
    chk("form 일 {name, types}", f and f[0]["typeIds"] == ["FIRE"], f)
    chk("타입 · 능력치 · 기술표가 바뀐다", rf.boss.types() == ["FIRE"] and rf.boss.stat("spe") > spe0
        and rf.boss.moves == ["EMBER"])
    chk("체력은 그대로", (rf.boss.hp, rf.boss.maxhp) == hp0)
    chk("form 계기가 뒤따른다", rf.raged)
    chk("보기: form", rf.view(None, 3)["boss"]["form"] == "불꽃폼")
    lg = [pat("f1", "form", {"time": 1}, {"name": "본모습", "species": "GIRATINA_ORIGIN"})]
    rf = build(patterns=lg, boss="GIRATINA", bmoves=("SPLASH",))
    rf.start(0.0)
    go(rf, 1.01)
    chk("species 로 그 폼의 도트 · 특성", rf.view(None, 2)["boss"]["num"] == DEX.get("GIRATINA_ORIGIN")["num"]
        and rf.boss.ability == "LEVITATE", (rf.view(None, 2)["boss"]["num"], rf.boss.ability))

    print("=== 패턴: rage (분노) · 계기 ===")
    lg = [pat("rg", "rage", {"hp": 0.5}, {"stats": {"atk": 2, "spa": 1}})]
    rf = build(patterns=lg, mult=5)
    rf.start(0.0)
    go(rf, 1)
    chk("체력이 많으면 아직", not rf.raged)
    rf.boss.hp = rf.boss.maxhp // 2 - 1
    ev = go(rf, 5.0)
    chk("hp 계기 -> 랭크", of(ev, "rage") and rf.boss.stages["atk"] == 2 and rf.boss.stages["spa"] == 1)
    lg = [pat("e", "rage", {"every": 10, "from": 5, "max": 2}, {"stats": {"atk": 1}})]
    rf = build(patterns=lg)
    rf.start(0.0)
    go(rf, 60)
    chk("every · from · max", rf.boss.stages["atk"] == 2, rf.boss.stages)
    lg = [pat("a", "rage", {"time": 2}, {"stats": {"atk": 1}}),
          pat("b", "rage", {"after": "a", "delay": 3}, {"stats": {"def": 1}})]
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 4.9)
    chk("after delay: 아직", rf.boss.stages["def"] == 0)
    ev = go(rf, 5.05)
    chk("after delay: 3초 뒤", rf.boss.stages["def"] == 1)
    lg = [pat("n1", "nuke", {"time": 2}, {"move": "SPLASH"}, tele=3),
          pat("n2", "nuke", {"time": 3}, {"move": "SPLASH"}, tele=3)]
    rf = build(patterns=lg)
    rf.start(0.0)
    ev = go(rf, 12)
    tl = of(ev, "tele")
    chk("예고는 하나씩 - 겹치면 줄을 선다", [(e["id"], e["at"]) for e in tl] == [("n1", 2.0), ("n2", 5.0)],
        [(e["id"], e["at"]) for e in tl])

    print("=== 기운 ===")
    rf = build(mods=[{"kind": "weather", "name": "모래의 날", "params": {"weather": "sand"}}],
               moves=["RAINDANCE", "TACKLE"])
    ev = rf.start(0.0)
    chk("weather: 처음부터 모래", rf.field.weather == "sand" and of(ev, "mods") and of(ev, "weather"))
    act_ready(rf, 0, mv("RAINDANCE"))
    chk("weather: 사람이 덮을 수 있다", rf.field.weather == "rain")
    go(rf, 60)
    chk("weather: 사람 날씨가 끝나면 돌아온다", rf.field.weather == "sand", rf.field.weather)
    for mods, want in (([], 0.5), ([{"kind": "heal_mult", "name": "메마름", "params": {"mult": 0.5}}], 0.25)):
        rf = build(moves=["RECOVER", "TACKLE"], team=("SNORLAX",), mods=mods)
        rf.start(0.0)
        me = rf.players[0].mon
        me.hp = me.maxhp // 4
        hp = me.hp
        _b, ev = act_ready(rf, 0, mv("RECOVER"))
        got = me.hp - hp
        chk("heal_mult %s: 회복 %d%%" % (bool(mods), int(want * 100)), abs(got - int(me.maxhp * want)) <= 1,
            (got, me.maxhp))
        if mods:
            chk("heal_mult: 일의 amount · hp 도 깎인 값", of(ev, "heal", p=0)[0]["amount"] == got
                and of(ev, "heal", p=0)[0]["hp"] == me.hp)
    lg = [pat("m1", "mark", {"time": 2}, {"move": "SPLASH"}, tele=2)]
    rf = build(patterns=lg, mods=[{"kind": "mark_extra", "name": "겹표식", "params": {"n": 1}}])
    rf.start(0.0)
    ev = go(rf, 10)
    tl = of(ev, "tele", id="m1")
    chk("mark_extra: 한 번 더, 다른 사람에게", len(tl) == 2 and tl[0]["target"] != tl[1]["target"]
        and tl[1]["at"] == 4.0, [(e["at"], e["target"]) for e in tl])
    r0 = build(n=2)
    r1 = build(n=2, mods=[{"kind": "boss_gauge", "name": "성급", "params": {"mult": 1.2}}])
    r0.start(0.0)
    r1.start(0.0)
    chk("boss_gauge: 보스 게이지 x1.2", abs(r1.bg.rate / r0.bg.rate - 1.2) < 1e-9)
    r2 = build(n=2, mods=[{"kind": "gauge_all", "name": "바쁨"}])
    r2.start(0.0)
    chk("gauge_all: 사람 · 보스 모두 x1.15", abs(r2.bg.rate / r0.bg.rate - 1.15) < 1e-9
        and abs(r2.seats[0].g.rate / r0.seats[0].g.rate - 1.15) < 1e-9)
    rf = build(mods=[{"kind": "no_priority", "name": "느긋"}])
    rf.start(0.0)
    t = full(rf, 0)
    go(rf, t)
    why = raises(lambda: rf.act(0, mv("QUICKATTACK"), t))
    chk("no_priority: 전광석화 막힘", why and "우선도" in why, why)
    chk("no_priority: 방어는 된다", not raises(lambda: rf.act(0, mv("PROTECT"), t)))
    chk("no_priority: 기술 칸에 막힘 표시", any(m["key"] == "QUICKATTACK" and m["blocked"]
                                              for m in rf.view(0, t)["moves"]))
    for mods in ([], [{"kind": "boss_no_status", "name": "굳셈"}]):
        rf = build(moves=["WILLOWISP", "TACKLE"], mods=mods)
        rf.start(0.0)
        _b, ev = act_ready(rf, 0, mv("WILLOWISP"))
        if mods:
            chk("boss_no_status: 보스는 화상에 안 걸린다", rf.boss.status is None and not of(ev, "ailment"),
                rf.boss.status)
        else:
            chk("(기운이 없으면 걸린다)", rf.boss.status == "burn" or of(ev, "miss"), rf.boss.status)
    rf = build(mods=[{"kind": "crit_up", "name": "날카로움", "params": {"stages": 3}}])
    rf.start(0.0)
    crits = []
    for _ in range(4):
        _b, ev = act_ready(rf, 0, mv("TACKLE"))
        crits += [e["crit"] for e in of(ev, "hit", p=0, target="foe")]
    chk("crit_up: 급소 랭크가 붙는다 (+3 이면 늘 급소)", crits and all(crits), crits)
    chk("crit_up: 보스 기술에는 안 붙는다", rf.players[0].bt.crit_plus == 0
        and not rf.players[0].bt.move_of("TACKLE").get("crit"))

    def tb_hit(mods):
        rf = build(mods=mods, seed=21, team=("JOLTEON", "CHARIZARD"))
        rf.start(0.0)
        hp = rf.boss.hp
        act_ready(rf, 0, mv("TACKLE"))
        return hp - rf.boss.hp, rf
    a0, _ = tb_hit([])
    a1, rtb = tb_hit([{"kind": "type_bonus", "name": "어울림", "params": {"per": 0.1, "max": 2.0}}])
    # 번개(전기) + 리자몽(불꽃 · 비행) = 3 타입
    chk("type_bonus: 서로 다른 타입 수만큼", abs(rtb.type_mult - 1.3) < 1e-9, rtb.type_mult)
    chk("type_bonus: 데미지 x(1 + 0.1 x 3)", abs(a1 - a0 * 1.3) <= 1, (a0, a1))
    lg = [pat("n1", "nuke", {"time": 1}, {"move": "SPLASH"}, tele=3)]
    rf = build(patterns=lg, mods=[{"kind": "tele_short", "name": "급함", "params": {"secs": 1}}])
    rf.start(0.0)
    ev = go(rf, 1.01)
    chk("tele_short: 예고 -1초", of(ev, "tele", id="n1")[0]["secs"] == 2.0)
    lg = [pat("n1", "nuke", {"time": 1}, {"move": "SPLASH"}, tele=1)]
    rf = build(patterns=lg, mods=[{"kind": "tele_short", "name": "급함", "params": {"secs": 3}}])
    rf.start(0.0)
    ev = go(rf, 1.01)
    chk("tele_short: 0.5초 밑으로는 안", of(ev, "tele", id="n1")[0]["secs"] == 0.5)
    rf = build(mods=[{"kind": "mark_extra", "name": "x"}, {"kind": "crit_up", "name": "y"}])
    chk("보기: 기운 목록", [m["kind"] for m in rf.view(None, 0)["mods"]] == ["mark_extra", "crit_up"])

    print("=== ★ ===")
    one = R.leveled(mon("SNORLAX", 60), 60)
    from common import battle as B
    hp1 = B.Fighter(DEX, one).maxhp
    for star, n in ((1, 2), (3, 4), (5, 3)):
        rf = build(n=n, star=star, mult=None)
        want = hp1 * RF.HP_BASE_BY_STAR[star] * n
        chk("★%d %d명: 체력 = base(★) x 인원" % (star, n), abs(rf.boss.maxhp - want) <= 1, (rf.boss.maxhp, want))
        chk("★%d 판 시간 %d초" % (star, RF.TIME_BY_STAR[star]), rf.secs == RF.TIME_BY_STAR[star])
    rf = build(n=2, mult=3.0)
    chk("mult 를 주면 그대로", abs(rf.boss.maxhp - hp1 * 3.0) <= 1)
    lg = {"num": 1, "name": "x", "hp": [1, 2, 3, 4, 5], "time": [100, 100, 100, 100, 50], "patterns": []}
    rf = build(n=2, star=4, mult=None, legend=lg)
    chk("전설의 hp · time (★ 별 값)", abs(rf.boss.maxhp - hp1 * 8) <= 1 and rf.secs == 100)
    chk("보스 레벨 표", RF.LEVEL_BY_STAR == {1: 60, 2: 63, 3: 66, 4: 70, 5: 74})
    lg = [pat("lo", "rage", {"time": 1}), pat("hi", "haste", {"time": 1}, stars=3)]
    r2_, r3_ = build(patterns=lg, star=2), build(patterns=lg, star=3)
    chk("stars: 그 ★ 부터 붙는다", [p.id for p in r2_.pats] == ["lo"] and [p.id for p in r3_.pats] == ["lo", "hi"])
    lg = [pat("n1", "nuke", {"time": 1}, {"move": "SPLASH", "power": [1, 2, 3, 4, 5]}, tele=[1, 1, 2, 2, 4])]
    rf = build(patterns=lg, star=4)
    chk("★ 별 값 (params · tele)", rf.pats[0].params["power"] == 4 and rf.pats[0].tele == 2)

    print("=== 보스 평타 위력 · 체력 비율 기술 ===")

    def boss_hit(legend_power):
        lg = {"num": 1, "name": "x", "patterns": []}
        if legend_power is not None:
            lg["power"] = legend_power
        rf = build(n=1, bmoves=("BODYSLAM",), team=("SNORLAX",), moves=["SPLASH"], legend=lg, seed=2)
        rf.start(0.0)
        ev = go(rf, rf.bg.full_at() + 0.01)
        return sum(e["damage"] for e in of(ev, "hit", target="me"))
    full_pw, low_pw = boss_hit(1.0), boss_hit(None)
    chk("평타 위력 x BOSS_POWER (%.1f)" % RF.BOSS_POWER[1],
        0.25 < low_pw / float(full_pw) < 0.6, (full_pw, low_pw))
    chk("자료 검사: power", any("power" in x for x in RF.validate_legend({"power": 9, "patterns": []})))
    for key, frac in (("ENDEAVOR", 1.0), ("SUPERFANG", 0.5)):
        rf = build(n=1, team=("RATICATE",), moves=[key, "TACKLE"], mult=20.0)
        rf.start(0.0)
        rf.players[0].mon.hp = 1
        hp = rf.boss.hp
        _b, ev = act_ready(rf, 0, mv(key))
        one = rf.boss.maxhp / 20.0
        chk("%s 는 한 마리 몫 체력 x %.1f 까지만" % (key, frac), 0 < hp - rf.boss.hp <= int(one * frac) + 1,
            (hp - rf.boss.hp, one))
        chk("%s 보여주는 데미지도 같다" % key, sum(e["damage"] for e in of(ev, "hit", target="foe"))
            == hp - rf.boss.hp)

    print("=== 보스에게 안 통하는 것 (길동무 · 원념 · 멸망 · 비율 지속 피해) ===")
    rf = build(n=1, bmoves=("CRUNCH",), team=("GENGAR",), moves=["DESTINYBOND", "GRUDGE", "SHADOWBALL"], mult=20.0)
    rf.start(0.0)
    _b, ev = act_ready(rf, 0, mv("DESTINYBOND"))
    me = rf.players[0].mon
    chk("길동무: 걸리는 순간 풀린다 · 안 통한다고 알린다", "destinybond" not in me.cond
        and any("길동무" in (e.get("text") or "") and "통하지" in e["text"] for e in ev), ev[-3:])
    me.hp = 1
    ev = go(rf, rf.bg.full_at() + 0.01)
    chk("  그 포켓몬이 쓰러져도 보스는 그대로 (한 마리 팀이라 진다)", not me.alive() and rf.boss.alive() and rf.over == "lost"
        and not of(ev, "faint", who="foe"), (me.hp, rf.boss.hp, rf.over))
    rf = build(n=1, team=("GENGAR",), moves=["GRUDGE"], mult=20.0)
    rf.start(0.0)
    act_ready(rf, 0, mv("GRUDGE"))
    chk("원념도 풀린다", "grudge" not in rf.players[0].mon.cond)
    rf = build(n=1, team=("GENGAR", "SNORLAX"), moves=["PERISHSONG", "TACKLE"], mult=20.0)
    rf.start(0.0)
    act_ready(rf, 0, mv("PERISHSONG"))
    chk("멸망의노래: 보스에게는 카운트가 안 붙는다", "perish" not in rf.boss.cond, rf.boss.cond)
    go(rf, 40.0)
    chk("  다섯 번 턴 끝이 지나도 보스는 그대로", rf.boss.alive() and rf.over is None, (rf.boss.hp, rf.over))
    rf = build(n=1, team=("GENGAR",), moves=["CURSE", "TACKLE"], mult=20.0)
    rf.start(0.0)
    act_ready(rf, 0, mv("CURSE"))
    cursed = bool(rf.boss.cond.get("cursed"))
    hp = rf.boss.hp
    ev = go(rf, rf.next_pulse + 0.01 if hasattr(rf, "next_pulse") else RF.PULSE + 0.01)
    lost = hp - rf.boss.hp
    one = rf.boss.maxhp / 20.0
    chk("저주(1/4): 턴 끝 한 번에 한 마리 몫의 1/4 만", cursed and 0 < lost <= int(one / 4) + 1,
        (cursed, lost, int(one / 4), rf.boss.maxhp // 4))
    chk("  보여주는 데미지도 같다", sum(e["damage"] for e in of(ev, "chip", who="foe")) == lost,
        [e for e in of(ev, "chip", who="foe")])

    print("=== 판 시간 ===")
    rf = build(n=2, mult=10 ** 4)
    rf.start(0.0)
    ev = go(rf, 239.9)
    chk("시간 전에는 안 끝난다", rf.over is None)
    ev = go(rf, 240.1)
    chk("넘기면 timeout", rf.over == "timeout" and of(ev, "over", result="timeout")
        and of(ev, "over")[0]["at"] == 240.0)
    chk("보기: over · timeLeft", rf.view(None, 241)["over"] == "timeout" and rf.view(None, 241)["timeLeft"] == 0)

    print("=== 이기기 · 나가기 ===")
    rf = build(n=2, mult=0.05, moves=["HYPERBEAM", "TACKLE"])
    rf.start(0.0)
    _b, ev = act_ready(rf, 0, mv("HYPERBEAM"))
    chk("보스를 쓰러뜨리면 won", rf.over == "won" and of(ev, "over", result="won"), rf.over)
    chk("기여 = 깎은 체력", rf.damage_by_player()[0]["damage"] >= rf.boss.maxhp - 1)
    rf = build(n=2)
    rf.start(0.0)
    ev = rf.leave(0, 1.0)
    chk("나가기 일", of(ev, "leave", p=0) and rf.over is None)
    chk("나간 사람은 행동 불가", raises(lambda: rf.act(0, mv("TACKLE"), 20)))
    rf.leave(1, 2.0)
    chk("모두 나가면 lost", rf.over == "lost")

    print("=== 보기 ===")
    lg = [pat("m1", "mark", {"time": 1}, {"move": "SPLASH"}, tele=3)]
    rf = build(patterns=lg, mods=[{"kind": "crit_up", "name": "날"}])
    rf.start(0.0)
    go(rf, 1.5)
    v = rf.view(1, 2.0)
    for key in ("t", "timeLeft", "boss", "players", "me", "moves", "tele", "mods", "effects", "over"):
        chk("보기에 %s" % key, key in v)
    chk("boss: gauge {v, rate} · shield · stance · absorb · form", all(k in v["boss"] for k in
                                                                     ("gauge", "shield", "stance", "absorb", "form",
                                                                      "hp", "maxhp", "types", "status", "num", "name")))
    chk("players: name p mon team gauge ready frozen out", all(k in v["players"][0] for k in
                                                              ("name", "p", "mon", "team", "gauge", "ready",
                                                               "frozen", "out")))
    chk("tele: id kind name left target", v["tele"] and v["tele"]["left"] == 2.0 and "target" in v["tele"])
    chk("남의 도구는 안 보인다", "held" not in v["players"][0]["mon"] and "held" in v["players"][1]["mon"])
    chk("기술에 우선도 · 문턱", all("pri" in m and "gate" in m for m in v["moves"])
        and [m["gate"] for m in v["moves"] if m["key"] == "QUICKATTACK"] == [0.8])
    json.dumps(v)
    chk("보기는 JSON 으로 나간다", True)

    print("=== 자료 검사 ===")
    chk("맞는 자료는 빈 목록", RF.validate_legend({"patterns": [pat("a", "nuke", {"time": 1}, {"move": "TACKLE"})]},
                                                 DEX) == [])
    chk("빈 전설도 맞다", RF.validate_legend({"num": 1, "name": "x", "patterns": []}) == [])
    bad = {"patterns": [
        {"id": "a", "kind": "boom", "name": "x", "trigger": {"time": 1}},
        {"id": "b", "kind": "nuke", "name": "x", "trigger": {"time": 1, "hp": 0.5}, "params": {"move": "NOPE"}},
        {"id": "b", "kind": "mark", "name": "", "trigger": {"after": "zz"}, "params": {"move": "TACKLE", "pwr": 2}},
        {"id": "c", "kind": "stance", "name": "x", "trigger": {"every": 1}, "params": {"cat": "fire"}},
        {"id": "d", "kind": "channel", "name": "x", "trigger": {"time": 1}, "params": {"fail": {"kind": "x"}}},
        {"id": "e", "kind": "form", "name": "x", "trigger": {"time": 1}, "params": {"name": "f"}},
        {"id": "f", "kind": "absorb", "name": "x", "trigger": {"time": 1}, "params": {"type": "LAVA"}, "tele": 20},
        {"id": "g", "kind": "rage", "name": "x", "stars": 7, "trigger": {"after": "g", "delay": 0}, "tele": 0},
        {"id": "h", "kind": "nuke", "name": "x", "trigger": {"time": 1}, "params": {"move": "TACKLE",
                                                                                  "power": [1, 2, 3]}},
    ]}
    probs = RF.validate_legend(bad, DEX)
    text = "\n".join(probs)
    for want in ("모르는 종류 'boom'", "정확히 하나", "도감에 없는 기술 'NOPE'", "id 가 겹칩니다",
                 "없는 패턴 'zz'", "모르는 열쇠 'pwr'", "예고 글", "2초 이상", "physical / special / alt",
                 "nuke / heal / boost", "중 하나는 바꿔야", "도감에 없는 타입 'LAVA'", "tele: 0~10",
                 "stars: 1~5", "고리가 기다림 없이", "power: 0.05~10"):
        chk("검사: %s" % want, want in text, text)
    chk("검사: 필수 열쇠", any("'move' 가 꼭" in x for x in RF.validate_legend(
        {"patterns": [pat("a", "nuke", {"time": 1})]})))
    mprobs = "\n".join(RF.validate_mods([{"kind": "weather", "params": {}}, {"kind": "zap"},
                                         {"kind": "crit_up", "params": {"stages": 9}},
                                         {"kind": "crit_up"}, {"kind": "heal_mult", "params": {"who": "me"}}]))
    for want in ("weather: sun / rain", "모르는 기운 'zap'", "stages: 1~3", "같은 기운이 두 번", "all / players / boss"):
        chk("기운 검사: %s" % want, want in mprobs, mprobs)
    chk("기운 검사: 맞으면 빈 목록", RF.validate_mods([{"kind": "gauge_all", "name": "x", "params": {"mult": [1, 1, 1.1, 1.1, 1.2]}}]) == [])
    chk("틀린 자료로는 판을 안 연다", raises(lambda: build(patterns=[pat("a", "nuke", {"time": 1})])))

    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
