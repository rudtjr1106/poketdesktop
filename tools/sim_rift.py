# -*- coding: utf-8 -*-
"""시간의 균열 난이도를 잰다 — ★ · 인원 · 봇마다 깨는 비율.

    python tools/sim_rift.py                          보기 전설(아래 DEMO)로 ★1~5 x 2 · 4인 x 두 봇, 20판씩
    python tools/sim_rift.py 40 --legend a.json       전설 자료 파일로 (한 전설 {} 또는 [전설, ...] 또는 {"legends": [...]})
    python tools/sim_rift.py 40 --stars 1,3,5 --players 2,4 --bots smart
    python tools/sim_rift.py 40 --mods '[{"kind": "boss_gauge", "name": "x"}]'
    python tools/sim_rift.py 40 --hp 6,6.5,7,7.5,8 --pace 1.0      체력 배율 · 보스 속도를 바꿔 본다

**실제 이벤트 패턴은 저장소에 없다** - 여기 DEMO 는 지어낸 것이다 (히드런, 이벤트 전설이 아니다).
실제 자료로 재려면 운영 볼륨의 비공개 파일을 --legend 로 준다 (그 전설의 "species" 열쇠나 --boss 로 보스 종).

팀은 sim_raid 처럼 '보통 유저'(아무 종, 노력치 0)와 '키운 유저'(종족값 상위 절반, 노력치 510, 기술 맞춤)를
섞는다 (--only casual|trained). 6마리 중 셋을 레이드 팀으로 들고 온다. 넷째 기술은 방어로 바꾼다 (예고를 보고
막는 이벤트라 챙겨 온다고 본다 - --no-protect 로 끈다. 두 봇이 같은 팀을 받는다 - dumb 은 방어를 안 쓴다).

봇 둘.
    smart   예고를 본다: 자기에게 오는 큰 한 방은 방어(끝나기 3초 안에), 방어가 없고 맞으면 쓰러질 판이면
            버틸 포켓몬으로 바꾼다. 반사 자세의 분류 · 흡수 타입은 피하고, 빈틈을 기다리고(대기술 예고 중에는
            쥐고 있다가), 끊기에는 아직 안 맞힌 타입을, 얼은 동료가 있으면 불꽃 기술을. 게이지가 차고 반응 0.3초.
    dumb    늘 제일 아픈 기술, 차자마자 누른다. 예고 · 자세 · 흡수를 안 본다.

결과: 깬 비율, 평균 시간(초, 깬 판), 평균 쓰러진 포켓몬 수(판마다 모두 합쳐), 시간 초과 · 전멸 비율, 진 판의 남은 체력.
설계 목표 (design-notes/2026-12-13-rift-raid.md): ★1 dumb 70% 안팎, ★3 smart 60%, ★5 smart 4인 25%.
"""
import argparse
import collections
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from common import movecalc as MC              # noqa: E402
from common import pokelogic as P              # noqa: E402
from common import raid_battle as R            # noqa: E402
from common import rift_battle as RF           # noqa: E402
from common import statusmoves as SM           # noqa: E402

import build_gyms as G                         # noqa: E402
import sim_gym as SG                           # noqa: E402

DATA = os.path.join(ROOT, "server", "data")
TICK = 0.1                     # 서버 시계와 같다 (10Hz)

# 보기 전설 - **지어낸 것.** 종류를 고루 써 본다 (★ 가 오를수록 패턴이 붙는다).
DEMO = {
    "num": 485, "name": "보기 전설 (히드런)", "species": "HEATRAN",
    "patterns": [
        {"id": "sun", "kind": "weather", "name": "작열하는 대지", "stars": 3, "trigger": {"hp": 0.7}, "tele": 2,
         "params": {"weather": "sun", "pulses": 5}},
        {"id": "erupt", "kind": "nuke", "name": "용암 분출!", "trigger": {"every": 35, "from": 25}, "tele": 4,
         "params": {"move": "LAVAPLUME", "power": [1.0, 1.1, 1.25, 1.4, 1.5], "weather": {"rain": 0.5}}},
        {"id": "cool", "kind": "gap", "name": "식어 굳는다", "trigger": {"after": "erupt"}, "tele": 0,
         "params": {"secs": 4, "mult": 1.5}},
        {"id": "aim", "kind": "mark", "name": "조준 열선", "trigger": {"every": 40, "from": 45}, "tele": 3,
         "params": {"move": "FLASHCANNON", "power": [1.4, 1.5, 1.7, 1.9, 2.1]}},
        {"id": "armor", "kind": "stance", "name": "강철 갑옷", "stars": 2, "trigger": {"every": 50, "from": 60},
         "tele": 2, "params": {"cat": "alt", "secs": 8}},
        {"id": "sink", "kind": "absorb", "name": "대지를 삼킨다", "stars": 2, "trigger": {"hp": 0.6}, "tele": 2,
         "params": {"type": "GROUND", "secs": 10}},
        {"id": "wall", "kind": "shield", "name": "마그마 껍질", "stars": 3, "trigger": {"hp": 0.5}, "tele": 2,
         "params": {"secs": 15}},
        {"id": "core", "kind": "channel", "name": "핵이 달아오른다", "stars": 4,
         "trigger": {"every": 60, "from": 75}, "tele": 2,
         "params": {"secs": 10, "need": 3, "fail": {"kind": "nuke", "move": "ERUPTION", "power": 1.2}}},
        {"id": "fast", "kind": "haste", "name": "끓어오른다", "stars": 5, "trigger": {"hp": 0.5}, "tele": 0,
         "params": {"every": 15, "step": 0.1, "max": 1.4}},
        {"id": "back", "kind": "rewind", "name": "시간 역류", "stars": 5, "trigger": {"time": 150}, "tele": 4,
         "params": {"above": 0.35, "back": 20}},
        {"id": "rage", "kind": "rage", "name": "분노", "trigger": {"hp": 0.25}, "tele": 0,
         "params": {"stats": {"atk": 1, "spa": 1}}},
    ],
}
GUARD_MOVES = ("PROTECT", "DETECT", "SPIKYSHIELD", "KINGSSHIELD", "BANEFULBUNKER", "SILKTRAP",
               "BURNINGBULWARK", "OBSTRUCT")


# ---------------------------------------------------------------- 팀 · 보스
def boss_mon(dex, name, level, rng, ev):
    sp = dex.get(name)
    m = P.make_pokemon(sp, level, rng, shiny_rate=10 ** 9)
    m["ivs"] = dict((s, 31) for s in P.STATS)
    m["evs"] = dict((s, ev) for s in P.STATS)
    m["nature"] = "HARDY"
    m["moves"] = G.moveset(dex, sp, level, None)
    m["held"] = None
    return m


def team_of(dex, kind, rng, protect):
    six = SG.casual_team(dex, 50, rng) if kind == "casual" else SG.trained_team(dex, dex, 50, rng)
    team = rng.sample(six, RF.TEAM_MAX)
    if protect:
        for m in team:
            mv = list(m.get("moves") or [])
            if not any(k in GUARD_MOVES for k in mv):
                mv = (mv + ["PROTECT"])[-4:] if len(mv) < 4 else mv[:3] + ["PROTECT"]
                m["moves"] = mv
    return [R.leveled(m, 50) for m in team]


# ---------------------------------------------------------------- 봇
def est(rf, i, key, f=None):
    """그 기술이 지금 보스에게 줄 데미지 (패턴 · 기운을 본 값)."""
    p = rf.players[i]
    bt = p.bt
    me = f or p.mon
    md = bt.move_of(key)
    if not MC.attacks(md):
        return 0.0
    d = SG.est(bt, me, rf.boss, key)
    if d <= 0:
        return 0.0
    mt = md.get("type")
    if rf.absorb and mt == rf.absorb["type"]:
        return -d
    if rf.stance and md.get("cat") == rf.stance["cat"]:
        return -d
    return d


def moves_ok(rf, i, f=None):
    p = rf.players[i]
    me = f or p.mon
    return [k for k in p.bt.usable(me) if not rf.mod_block(i, k)] or p.bt.usable(me)


def dumb(rf, i, t):
    s = rf.seats[i]
    if s.ready_at is None:
        return None
    p = rf.players[i]
    best = max((SG.est(p.bt, p.mon, rf.boss, k), k) for k in moves_ok(rf, i))
    return {"kind": "move", "move": best[1]}


def _danger(rf, i):
    """지금 예고가 i 를 칠까. (끝나는 시각, 기술, 위력 배율, 막을 수 있나) 또는 None."""
    tl = rf.tele
    if not tl:
        return None
    pat = tl["pat"]
    prm = pat.params
    if pat.kind == "nuke" or (pat.kind == "mark" and tl["target"] == i):
        return tl["until"], prm["move"], float(prm.get("power", 1.0)), bool(prm.get("guard", True))
    if pat.kind == "freeze" and i in tl["targets"] and prm.get("guard"):
        return tl["until"], None, 0.0, True
    return None


def _hurt(rf, i, key, power, f):
    """보스의 그 기술이 f 에게 줄 데미지 (대강)."""
    if not key:
        return 0.0
    bt = rf.players[i].bt
    md = rf.dex.move(key) or {}
    over = dict(md, power=int((md.get("power") or 0) * power) or md.get("power"))
    bt.move_over = {key: over}
    try:
        return SG.est(bt, rf.boss, f, key)
    finally:
        bt.move_over = None


def _gap_next(rf):
    tl = rf.tele
    if not tl:
        return False
    return any(p.kind == "gap" and p.trig.get("after") == tl["id"] for p in rf.pats)


def smart(rf, i, t, react=0.3):
    s = rf.seats[i]
    if s.ready_at is None or t < s.ready_at + react:
        return None
    p = rf.players[i]
    bt, me = p.bt, p.mon
    moves = moves_ok(rf, i)
    deadline = s.ready_at + RF.READY_WAIT - 0.5
    fill = RF.fill_secs(bt.speed("me"), rf._inverted())
    others = [k for k in p.alive_slots() if k != p.slot]
    can_switch = others and not SM.trapped(bt, me) and not SM.must_stay(me)
    guard = [k for k in moves if k in GUARD_MOVES]
    dz = _danger(rf, i)
    if dz:
        end, key, power, guardable = dz
        left = end - t
        if guardable and guard and not me.cond.get("streak"):
            if left <= RF.GUARD_SECS - 0.2:
                return {"kind": "move", "move": guard[0]}
            if t + fill >= end - 0.5 and t < deadline:
                return None                      # 쥐고 있다가 막는다
        elif key and can_switch and _hurt(rf, i, key, power, me) >= me.hp:
            alt = [(_hurt(rf, i, key, power, p.team[k]) / float(p.team[k].hp), k) for k in others]
            alt.sort()
            if alt and alt[0][0] < 0.9:
                return {"kind": "switch", "slot": alt[0][1]}
    # 대기술 뒤 빈틈이 오면 그때 때린다 (예고 중에는 보스가 안 움직인다)
    if _gap_next(rf) and t < deadline and t + fill < rf.tele["until"] + 4:
        if not dz:
            return None
    # 얼은 동료 -> 불꽃
    if any(k != i and rf.seats[k].frozen_until is not None for k in range(len(rf.players))):
        fire = [(est(rf, i, k), k) for k in moves if (bt.move_of(k) or {}).get("type") == "FIRE"
                and MC.attacks(bt.move_of(k))]
        if fire:
            return {"kind": "move", "move": max(fire)[1]}
    scored = [(est(rf, i, k), k) for k in moves]
    if rf.channel:
        fresh = [(d, k) for d, k in scored if d > 0 and (bt.move_of(k) or {}).get("type") not in rf.channel["got"]]
        if fresh:
            scored = fresh
    best = max(scored)
    if best[0] <= 0:
        # 다 막혔다 (자세 · 흡수): 풀릴 때까지 기다리거나, 칠 수 있는 동료로
        ends = [x["until"] for x in (rf.stance, rf.absorb) if x]
        if ends and min(ends) < deadline and t < deadline:
            return None
        if can_switch:
            alt = max((max(est(rf, i, k, p.team[s2]) for k in moves_ok(rf, i, p.team[s2])), s2) for s2 in others)
            if alt[0] > 0:
                return {"kind": "switch", "slot": alt[1]}
        attack = [(SG.est(bt, me, rf.boss, k), k) for k in moves]
        best = max(attack)
    # 한 방에 쓰러질 판이고 보스가 곧 움직이면 버틸 포켓몬으로 (sim_raid 와 같은 생각)
    if can_switch and rf.bg.at(t) >= 0.6 and not rf.tele:
        taken = max(SG.est(bt, rf.boss, me, k) for k in bt.usable(rf.boss))
        if taken >= me.hp:
            alt = []
            for k in others:
                f = p.team[k]
                hit = max(SG.est(bt, rf.boss, f, m) for m in bt.usable(rf.boss))
                if hit < f.hp:
                    alt.append((-max(est(rf, i, m, f) for m in moves_ok(rf, i, f)), k))
            if alt:
                return {"kind": "switch", "slot": min(alt)[1]}
    return {"kind": "move", "move": best[1]}


BOTS = {"smart": smart, "dumb": dumb}


# ---------------------------------------------------------------- 판
def one(dex, legend, star, n, bot, opt, seed):
    rng = random.Random(seed)
    sp = opt.boss or legend.get("species") or "HEATRAN"
    boss = boss_mon(dex, sp, RF.LEVEL_BY_STAR[star], rng, opt.boss_ev)
    kinds = ("casual", "trained") if not opt.only else (opt.only,)
    players = []
    for k in range(n):
        kind = kinds[k % len(kinds)] if not opt.only else opt.only
        players.append({"uid": k + 1, "name": "P%d" % (k + 1),
                        "team": team_of(dex, kind, rng, not opt.no_protect)})
    lg = dict(legend)
    if opt.hp:
        lg["hp"] = opt.hp
    if opt.pace is not None:
        lg["pace"] = opt.pace
    rf = RF.RiftBattle(dex, players, boss, star, lg, opt.mods, seed=rng.random())
    rf.start(0.0)
    fn = BOTS[bot]
    t = 0.0
    while not rf.over:
        t = round(t + TICK, 6)
        rf.advance(t)
        for i in range(n):
            if rf.over:
                break
            if not rf._active(i) or rf.seats[i].frozen_until is not None:
                continue
            ch = fn(rf, i, t)
            if ch is None:
                continue
            try:
                rf.act(i, ch, t)
            except ValueError:
                try:
                    rf.act(i, {"kind": "move", "move": rf.auto_choice(i)}, t)
                except ValueError:
                    pass
    deaths = sum(1 for p in rf.players for f in p.team if not f.alive())
    return rf.over, rf.t - rf.origin, deaths, rf.boss.hp / float(rf.boss.maxhp)


def load_legends(path):
    if not path:
        return [DEMO]
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "legends" in data:
        data = data["legends"]
    return data if isinstance(data, list) else [data]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("games", nargs="?", type=int, default=20)
    ap.add_argument("--legend", default=None, help="전설 자료 JSON (없으면 지어낸 DEMO)")
    ap.add_argument("--boss", default=None, help="보스 종 (전설 자료에 species 가 없을 때)")
    ap.add_argument("--stars", default="1,2,3,4,5")
    ap.add_argument("--players", default="2,4")
    ap.add_argument("--bots", default="dumb,smart")
    ap.add_argument("--mods", default="[]", help="기운 목록 JSON (글 또는 파일 경로)")
    ap.add_argument("--hp", default=None, help="인원 한 명당 체력 배율 (숫자 하나 또는 ★ 다섯 개 '6,6.5,7,7.5,8')")
    ap.add_argument("--pace", type=float, default=None, help="보스 게이지 배율")
    ap.add_argument("--boss-ev", type=int, default=192)
    ap.add_argument("--only", default=None, choices=("casual", "trained"))
    ap.add_argument("--no-protect", action="store_true")
    ap.add_argument("--seed", default="20261216")
    opt = ap.parse_args()
    mods = opt.mods
    if os.path.exists(mods):
        with open(mods, encoding="utf-8") as f:
            mods = f.read()
    opt.mods = json.loads(mods)
    if opt.hp:
        vals = [float(x) for x in opt.hp.split(",")]
        opt.hp = vals[0] if len(vals) == 1 else vals
    dex = P.Pokedex.load(os.path.join(DATA, "pokedex.json"))
    probs = RF.validate_mods(opt.mods, dex)
    for lg in load_legends(opt.legend):
        probs += RF.validate_legend(lg, dex)
    if probs:
        print("자료가 잘못되었습니다:\n  " + "\n  ".join(probs))
        return 1
    stars = [int(x) for x in opt.stars.split(",")]
    heads = [int(x) for x in opt.players.split(",")]
    bots = opt.bots.split(",")
    for lg in load_legends(opt.legend):
        print("\n== %s (%s) · 기운 %s · %d판씩 ==" % (lg.get("name"), opt.boss or lg.get("species") or "HEATRAN",
                                                 ", ".join(m["kind"] for m in opt.mods) or "없음", opt.games))
        print("   ★  인원  봇      깬 비율   평균 시간   쓰러진 수   시간 초과   전멸    진 판의 남은 체력")
        t0 = time.time()
        for star in stars:
            for n in heads:
                for bot in bots:
                    row = collections.Counter()
                    secs = deaths = left = 0.0
                    for g in range(opt.games):
                        res, tt, d, hp = one(dex, lg, star, n, bot, opt,
                                             "rift-%s-%d-%d-%d-%s" % (lg.get("num"), star, n, g, opt.seed))
                        row[res] += 1
                        deaths += d
                        if res == "won":
                            secs += tt
                        else:
                            left += hp
                    won = row["won"]
                    lost = opt.games - won
                    print("   %d  %d인   %-5s   %5.1f%%    %6.1f      %5.2f      %5.1f%%    %5.1f%%   %s"
                          % (star, n, bot, 100.0 * won / opt.games, secs / max(1, won), deaths / opt.games,
                             100.0 * row["timeout"] / opt.games, 100.0 * row["lost"] / opt.games,
                             ("%5.1f%%" % (100.0 * left / lost)) if lost else "   —"))
                    sys.stdout.flush()
        print("   (%.1f초)" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
