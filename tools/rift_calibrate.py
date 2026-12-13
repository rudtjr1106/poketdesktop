# -*- coding: utf-8 -*-
"""시간의 균열 후보 전설마다 체력 배율(hp, ★1~★5)을 시뮬레이터로 맞춘다.

    python tools/rift_calibrate.py IN.json OUT.json [--games 40] [--jobs 7] [--only 150,382]
    python tools/rift_calibrate.py OUT.json OUT.json --redo 0.1 --iters 7      # 덜 맞은 ★ 만 다시 (지금 hp 에서)
    python tools/rift_calibrate.py OUT.json OUT.json --recheck --iters 6       # 엔진이 바뀌면: 모두 다시 (지금 hp 에서)

IN 은 tools/rift_gen.py 가 만든 후보 목록. 전설마다 ★1 · ★3 · ★4 · ★5 의 hp 를 따로 찾고 ★2 는 ★1 · ★3 의
기하 평균으로 둔다. 목표 (design-notes/2026-12-13-rift-raid.md · 12/13 맞춘 손 패턴과 같은 띠):

    ★1  dumb 봇 2인 (보통 · 키운 팀 섞어)       70%
    ★3  smart 봇 2인 · 4인 평균 (섞어)           58%
    ★4  smart 봇 4인 (키운 팀)                   45%
    ★5  smart 봇 4인 (키운 팀)                   28%

찾는 법: 깬 비율은 ln(hp) 에 거의 곧게 내려간다 (12/13 레지기가스 ★5: hp 3.0 -> 2.7 에 17% -> 31%, 기울기 -1.4).
처음 hp 에서 재고 그 기울기로 한 걸음, 두 점이 생기면 할선으로 (걸음은 ±35% 안). 판 수가 적어 7% 쯤 흔들린다.
"""
import argparse
import json
import math
import multiprocessing
import os
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from common import pokelogic as P              # noqa: E402
from common import rift_battle as RF           # noqa: E402

import sim_rift as S                           # noqa: E402

DATA = os.path.join(ROOT, "server", "data")
SLOPE = -1.4
# ★ -> (봇, 인원들, 팀 종류(None 이면 섞어), 목표)
TARGET = {1: ("dumb", (2,), None, 0.70), 3: ("smart", (2, 4), None, 0.58),
          4: ("smart", (4,), "trained", 0.45), 5: ("smart", (4,), "trained", 0.28)}
_dex = [None]


def dex():
    if _dex[0] is None:
        _dex[0] = P.Pokedex.load(os.path.join(DATA, "pokedex.json"))
    return _dex[0]


def rate(leg, star, h, games, tag):
    bot, heads, only, _ = TARGET[star]
    opt = types.SimpleNamespace(boss=None, only=only, no_protect=False, hp=None, pace=None, mods=[], boss_ev=192)
    lg = dict(leg, hp=h)
    won = n = 0
    for k in heads:
        for g in range(games):
            res = S.one(dex(), lg, star, k, bot, opt, "cal-%s%s-%d-%d-%d-%s" % (leg["num"], leg.get("v", ""), star, k, g, tag))[0]
            won += res == "won"
            n += 1
    return won / float(n)


def fit(leg, star, games, iters=4, start=None):
    target = TARGET[star][3]
    h = float(start or RF.HP_BASE_BY_STAR[star])
    pts = []
    for it in range(iters):
        r = rate(leg, star, h, games, "i%d" % it)
        pts.append((math.log(h), r))
        if abs(r - target) <= 0.05:
            break
        if len(pts) >= 2 and abs(pts[-1][1] - pts[-2][1]) > 0.04 and pts[-1][0] != pts[-2][0]:
            slope = (pts[-1][1] - pts[-2][1]) / (pts[-1][0] - pts[-2][0])
            slope = min(-0.4, max(-4.0, slope))
        else:
            slope = SLOPE
        step = (target - r) / slope
        step = max(-0.35, min(0.35, step))
        h = math.exp(math.log(h) + step)
    best = min(pts, key=lambda p: abs(p[1] - target))
    return round(math.exp(best[0]), 2), best[1]


def calibrate(leg, games=40, iters=4, redo=None):
    """redo 가 있으면 이미 맞춘 후보에서 목표와 redo 넘게 벗어난 ★ 만 지금 hp 에서 다시 맞춘다."""
    t0 = time.time()
    hp, got = {}, {}
    old = (leg.get("cal") or {}).get("rate") or {}
    for star in (1, 3, 4, 5):
        r = old.get(str(star))
        if redo is not None and r is not None and isinstance(leg.get("hp"), list) \
                and abs(r - TARGET[star][3]) <= redo:
            hp[star], got[star] = leg["hp"][star - 1], r
            continue
        start = leg["hp"][star - 1] if redo is not None and isinstance(leg.get("hp"), list) else None
        hp[star], got[star] = fit(leg, star, games, iters, start)
    hp[2] = round(math.sqrt(hp[1] * hp[3]), 2)
    out = dict(leg, hp=[hp[k] for k in (1, 2, 3, 4, 5)])
    out["cal"] = {"rate": dict((str(k), round(v, 2)) for k, v in got.items()), "secs": round(time.time() - t0)}
    return out


def _job(args):
    leg, games, iters, redo = args
    try:
        return calibrate(leg, games, iters, redo)
    except Exception as e:                       # noqa: BLE001
        return dict(leg, calError=repr(e))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--games", type=int, default=40)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--only", default="")
    ap.add_argument("--iters", type=int, default=4)
    ap.add_argument("--redo", type=float, default=None, help="이미 맞춘 파일에서 목표와 이만큼 넘게 벗어난 ★ 만 다시")
    ap.add_argument("--recheck", action="store_true", help="잰 비율을 버리고 모든 ★ 를 지금 hp 에서 다시 (엔진이 바뀌었을 때)")
    a = ap.parse_args()
    legs = json.load(open(a.src, encoding="utf-8"))
    if a.recheck:
        for l in legs:
            l.pop("cal", None)
        if a.redo is None:
            a.redo = 0.0
    only = {int(x) for x in a.only.split(",") if x.strip()}
    todo = [l for l in legs if not only or l["num"] in only]
    if a.redo is not None:
        def off(l):
            rate = (l.get("cal") or {}).get("rate") or {}
            return any(rate.get(str(k)) is None or abs(rate[str(k)] - t[3]) > a.redo for k, t in TARGET.items())
        todo = [l for l in todo if off(l)]
    t0 = time.time()
    done = []
    with multiprocessing.Pool(a.jobs) as pool:
        for out in pool.imap_unordered(_job, [(l, a.games, a.iters, a.redo) for l in todo]):
            done.append(out)
            c = out.get("cal") or {}
            print("%-8s %s hp %s  깬 비율 %s  (%ss)  %d/%d" % (out["name"], out.get("v", ""), out.get("hp"), c.get("rate"),
                                                         c.get("secs"), len(done), len(todo)),
                  out.get("calError") or "")
            sys.stdout.flush()
    key = lambda l: (l["num"], l.get("v", ""))                 # noqa: E731
    order = dict((key(l), i) for i, l in enumerate(legs))
    keep = dict((key(l), l) for l in legs)
    for l in done:
        keep[key(l)] = l
    final = sorted(keep.values(), key=lambda l: order[key(l)])
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(final, f, ensure_ascii=False, indent=1)
    print("끝 (%.0f초) -> %s" % (time.time() - t0, a.out))


if __name__ == "__main__":
    main()
