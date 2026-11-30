# -*- coding: utf-8 -*-
"""랭크 더블 AI 벤치마크 - 한 판에 걸리는 시간과 엔진의 대신 고르기(auto_choice)와의 승률 (2026-11-30).

    python tools/double_ai_bench.py                          # 100판 시간 (양쪽 다 이 AI - 서버가 랭크 더블에서 도는 그대로)
    python tools/double_ai_bench.py --matches 200 --slow 3   # 3배 느린 서버(t3.small)인 셈 치고 적는다
    python tools/double_ai_bench.py --mode versus            # 이 AI 대 auto_choice (같은 쌍, AI 쪽을 바꿔 가며)
    python tools/double_ai_bench.py --set KO_BASE=0.5        # 실험: double_ai 의 상수 NAME=VALUE
    python tools/double_ai_bench.py --teams strong           # 팀: gym (기본) / strong (test_double_ai 의 팀 - 판이 더 길다)
    python tools/double_ai_bench.py --plain                  # 수읽기 없이 (어림 셈만 - 예전 AI)

팀은 관장 자료(gyms.json)의 챔피언 · 사천왕 · 프런티어브레인 팀(여섯 마리)에서 넷을 골라 Lv.50 개체값 31 로
(tools/ranked_war_bench.py 와 같은 자료). 양쪽 다 키스톤 · Z링 · 테라오브가 있다.
--slow K: AI 가 보는 시계를 K 배로 빨리 가게 한다 = K 배 느린 기계에서 셈의 시간 상한(MATCH_BUDGET · TURN_CAP)이
걸리는 모양 (ranked_war_bench 의 --slow 와 같다). 나오는 시간도 K 배로 적는다.
DB · 서버를 건드리지 않는다 (계산만).
"""
import argparse
import json
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from common import double_ai as AI                    # noqa: E402
from common import double_battle as D                 # noqa: E402
from common import pokelogic as P                     # noqa: E402
from common import trainer_battle as TB               # noqa: E402

ROLES = ("챔피언", "사천왕", "프런티어브레인")
GIMMICKS = {"keystone": {"me": True, "foe": True}, "zring": {"me": True, "foe": True},
            "tera_orb": {"me": True, "foe": True}}


def load():
    data = os.path.join(ROOT, "server", "data")
    dex = P.Pokedex.load(os.path.join(data, "pokedex.json"))
    with open(os.path.join(data, "gyms.json"), encoding="utf-8") as f:
        gyms = json.load(f)
    teams = [t["team"] for t in gyms["trainers"] if t.get("role") in ROLES]
    return dex, teams


def team(teams, i, rng):
    """i 번 팀의 여섯 가운데 넷 (순서도 섞는다 - 앞의 둘이 먼저 나간다)."""
    entries = rng.sample(teams[i % len(teams)], min(4, len(teams[i % len(teams)])))
    return [TB.trainer_mon(dict(e, level=50, iv=31)) for e in entries]


def matchups(teams, n, base):
    out = []
    k = len(teams)
    for i in range(n):
        rng = random.Random(base + i)
        a, b = rng.randrange(k), rng.randrange(k)
        if a == b:
            b = (b + 1) % k
        out.append((team(teams, a, rng), team(teams, b, rng), base + i))
    return out


class _FastClock(object):
    """time 모듈 대신 - time() 만 K 배로 간다 (double_ai 의 셈 상한이 본다)."""

    def __init__(self, k):
        self.k = k
        self.t0 = time.time()

    def time(self):
        return self.t0 + (time.time() - self.t0) * self.k

    def __getattr__(self, name):
        return getattr(time, name)


def strong_matchups(dex, n, base):
    from common import test_double_ai as T             # noqa: E402
    T.DEX = dex
    out = []
    for i in range(n):
        rng = random.Random(base + i)
        out.append((T.strong_team(rng), T.strong_team(rng), base + i))
    return out


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else 0.0


def duel(dex, a, b, seed, ai_side):
    """ai_side 쪽만 이 AI, 다른 쪽은 엔진의 대신 고르기. 끝난 판."""
    db = D.DoubleBattle(dex, (1, "A", a), (2, "B", b), rng=random.Random(seed), max_turns=AI.MAX_TURNS)
    db.keystone.update(GIMMICKS["keystone"])
    db.zring.update(GIMMICKS["zring"])
    db.tera_orb.update(GIMMICKS["tera_orb"])
    rng = random.Random(seed * 2 + 1)
    db.start()
    for _ in range(AI.MAX_TURNS * 8 + 40):
        if db.over:
            break
        for who in ("a", "b"):
            if db.can_act(who):
                db.choose(who, "picks", AI.choose(db, who, rng) if who == ai_side else db.auto_choice(who)[1])
        db.resolve()
    return db


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("time", "versus"), default="time")
    ap.add_argument("--matches", type=int, default=100)
    ap.add_argument("--base", type=int, default=1000, help="팀 · 시드를 고르는 시작 번호")
    ap.add_argument("--slow", type=float, default=1.0)
    ap.add_argument("--set", action="append", default=[], help="실험: double_ai 의 상수 NAME=VALUE")
    ap.add_argument("--teams", choices=("gym", "strong"), default="gym")
    ap.add_argument("--plain", action="store_true", help="수읽기 없이 (SEARCH = False)")
    a = ap.parse_args()
    for kv in a.set:
        k, v = kv.split("=", 1)
        cur = getattr(AI, k)
        setattr(AI, k, (v.lower() in ("1", "true", "yes")) if isinstance(cur, bool) else type(cur)(v))
    if a.plain:
        AI.SEARCH = False
    if a.slow and a.slow != 1:
        AI.time = _FastClock(a.slow)
    dex, teams = load()
    games = matchups(teams, a.matches, a.base) if a.teams == "gym" else strong_matchups(dex, a.matches, a.base)
    before = dict(AI.STATS)
    if a.mode == "time":
        walls, turns, wins, draws = [], [], 0, 0
        for x, y, seed in games:
            t0 = time.time()
            res = AI.simulate(dex, x, y, seed=seed, **GIMMICKS)
            walls.append((time.time() - t0) * a.slow)
            turns.append(res["turns"])
            wins += res["winner"] == "me"
            draws += res["winner"] == "draw"
        out = {"mode": "time", "matches": len(walls), "slow": a.slow,
               "sec": {"median": round(pct(walls, 0.5), 3), "p95": round(pct(walls, 0.95), 3),
                       "max": round(max(walls), 3), "mean": round(sum(walls) / len(walls), 3)},
               "turns_mean": round(sum(turns) / float(len(turns)), 1), "turns_max": max(turns),
               "at_turn_cap": sum(1 for t in turns if t >= AI.MAX_TURNS),
               "a_win_rate": round(wins / float(len(walls)), 3), "draws": draws}
        st = dict((k, AI.STATS[k] - before.get(k, 0)) for k in AI.STATS)
        print("한 판 %.3f초 (중앙값) · p95 %.3f초 · 최대 %.3f초 · 평균 %.1f턴 (최대 %d) · 셈한 수 %d · 셈 없이 둔 수 %d · 끊긴 셈 %d%s"
              % (out["sec"]["median"], out["sec"]["p95"], out["sec"]["max"], out["turns_mean"], out["turns_max"],
                 st["searched"], st["plain"], st["cut"], " - %g배 느린 기계인 셈" % a.slow if a.slow != 1 else ""))
    else:
        win = lose = draw = 0
        for x, y, seed in games:
            for side in ("a", "b"):
                db = duel(dex, x, y, seed, side)
                if db.result == "draw":
                    draw += 1
                elif db.result == side:
                    win += 1
                else:
                    lose += 1
        n = float(win + lose + draw)
        out = {"mode": "versus", "games": int(n), "win": win, "lose": lose, "draw": draw,
               "ai_win_rate": round((win + 0.5 * draw) / n, 3)}
        print("이 AI 대 auto_choice: %d승 %d패 %d무 - 승률 %.1f%%" % (win, lose, draw, out["ai_win_rate"] * 100))
    out["ai_stats"] = dict((k, AI.STATS[k] - before.get(k, 0)) for k in AI.STATS)
    out["set"] = a.set
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
