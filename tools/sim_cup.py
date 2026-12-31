# -*- coding: utf-8 -*-
"""랜덤 배틀컵을 AI 끼리 많이 돌려 본다 — 뽑으면 지는 포켓몬이 있는지.

    python tools/sim_cup.py                       1분쯤 (프로세스 6개)
    python tools/sim_cup.py 20000                 판 수를 정해서
    python tools/sim_cup.py --species LUVDISC ABSOL --games 400
                                                  그 종이 꼭 든 파티로만 (세팅을 고쳐 가며 견줄 때)
    python tools/sim_cup.py --sets 다른.json --json 결과.json

서버와 같은 뽑기(cup.draw)로 두 파티를 뽑아 진짜 실시간 배틀 엔진(live_battle)에서 붙인다. 수는 관장 AI
(trainer_battle 의 _foe_move · _foe_wants_switch · _pick)가 실수 없이 둔다. 두 파티는 자리를 바꿔 두 번 붙는다.

표의 '승률' 은 **그 종이 든 파티** 가 이긴 비율이다. 여섯 가운데 하나라 50% 에서 크게 안 벗어난다. ± 는 표준오차이고
같은 두 파티의 두 판은 한 묶음으로 센다. 'KO' 는 한 판에 쓰러뜨린 수에서 쓰러진 수를 뺀 것 - 파티 운이 덜 섞여 판이
적어도 갈린다. 표시(!!)는 승률이 전체에서 3 표준오차 넘게 벗어난 종이다.
"""
import argparse
import collections
import copy
import json
import math
import multiprocessing as mp
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from common import cup                       # noqa: E402
from common import live_battle as LB         # noqa: E402
from common import pokelogic as P            # noqa: E402
from common import trainer_battle as TB      # noqa: E402

DATA = os.path.join(ROOT, "server", "data")
PROCS = 6
SECONDS = 50                 # 판 수를 안 정하면 이만큼 돈다


class Brain(TB.TrainerBattle):
    """실시간 판의 한쪽을 관장 AI 로 둔다. 관장 AI 는 늘 foe 자리라, a 쪽은 판을 뒤집어 보여 준다."""

    def __init__(self, live, who):
        self.live, self.who = live, who
        self.dex, self.rng = live.dex, live.rng
        self.trainer = {"level": 100}
        self.keystone = {"me": False, "foe": False}
        self.foe_switched_last = False
        self.look()

    # 실수 없이
    def mistake(self):
        return 0.0

    def smartness(self):
        return 1.0

    def look(self):
        live, own, opp = self.live, self.live.side(self.who), self.live.side(self.live.other(self.who))
        self.me_team, self.foe_team, self.mi, self.fi = opp.team, own.team, opp.slot, own.slot
        bt = live.bt
        if self.who == "a":
            bt = copy.copy(bt)
            bt._me, bt._foe = live.bt._foe, live.bt._me
            bt.field = copy.copy(bt.field)
            bt.field.sides = {"me": live.bt.field.sides["foe"], "foe": live.bt.field.sides["me"]}
            bt.teams = {"me": live.bt.teams["foe"], "foe": live.bt.teams["me"]}
        self.bt = bt

    def decide(self):
        live = self.live
        self.look()
        if live.phase() == "switch":
            left = live.valid_switches(self.who)
            slot = self._pick(self.foe_team, self.me)
            return "switch", slot if slot in left else left[0]
        slot = self._foe_wants_switch()
        self.foe_switched_last = slot is not None
        if slot is not None and slot in live.valid_switches(self.who):
            return "switch", slot
        return "move", self._foe_move()


def play(dex, a, b, seed):
    """한 판. (이긴 쪽, a 의 자리마다 KO 차, b 의 것, 턴 수)."""
    live = LB.LiveBattle(dex, (1, "a", a), (2, "b", b), random.Random(seed))
    live.start()
    brains = {"a": Brain(live, "a"), "b": Brain(live, "b")}
    score = {"a": [0] * len(a), "b": [0] * len(b)}
    up = {"a": set(range(len(a))), "b": set(range(len(b)))}
    guard = 0
    while not live.over and guard < 1200:
        guard += 1
        want = dict((w, brains[w].decide()) for w in ("a", "b") if live.can_act(w))
        for w, (kind, value) in want.items():
            try:
                live.choose(w, kind, value)
            except ValueError:
                live.choose(w, *live.auto_choice(w))
        front = {"a": live.a.slot, "b": live.b.slot}
        live.resolve()
        for w, o in (("a", "b"), ("b", "a")):
            now = set(live.side(w).alive_slots())
            for slot in up[w] - now:
                score[w][slot] -= 1
                score[o][front[o]] += 1
            up[w] = now
    return live.result, score["a"], score["b"], live.turn


_G = {}


def _init(path, species):
    try:
        os.nice(10)
    except OSError:
        pass
    _G["dex"] = P.Pokedex.load(os.path.join(DATA, "pokedex.json"))
    _G["sets"] = cup.load(path)
    _G["species"] = species


def _with(party, key, rng):
    """이 종이 꼭 든 파티 (없으면 아무 자리나 하나를 바꾼다)."""
    if key in [m["species"] for m in party]:
        return party
    i = rng.randrange(len(party))
    held = set(m["held"] for j, m in enumerate(party) if j != i)
    sets = _G["sets"]
    item = next((x for x in rng.sample(sets[key]["items"], 3) if x not in held), None) \
        or next(x for x in cup.SPARE_ITEMS if x not in held)
    party[i] = cup.mon_of(key, sets, item)
    return party


def pair(no):
    """파티 한 쌍을 자리를 바꿔 두 번. [(종, 이긴 몫, KO 차)] 와 턴 수들."""
    dex, sets = _G["dex"], _G["sets"]
    rng = random.Random(no * 7919 + 9)
    a, b = cup.draw(sets, dex, rng), cup.draw(sets, dex, rng)
    if _G["species"]:
        a = _with(a, _G["species"][no % len(_G["species"])], rng)
    win, ko_a, ko_b, turns, stuck = 0.0, [0] * len(a), [0] * len(b), [], 0
    for g in (0, 1):
        x, y = (a, b) if g == 0 else (b, a)
        res, kx, ky, t = play(dex, x, y, no * 2 + g)
        w = {"a": 1.0, "b": 0.0}.get(res, 0.5)
        win += w if g == 0 else 1.0 - w
        for i, v in enumerate(kx if g == 0 else ky):
            ko_a[i] += v
        for i, v in enumerate(ky if g == 0 else kx):
            ko_b[i] += v
        turns.append(t)
        stuck += res not in ("a", "b")
    rows = [(m["species"], win / 2, ko_a[i] / 2.0) for i, m in enumerate(a)]
    rows += [(m["species"], 1 - win / 2, ko_b[i] / 2.0) for i, m in enumerate(b)]
    return rows, turns, stuck


def run(path, games=None, species=None, procs=PROCS, seconds=SECONDS, quiet=False):
    """{종: [묶음 수, 승률, 표준오차, KO 차]} 와 판 수 · 걸린 시간 · 평균 턴."""
    t0 = time.time()
    acc = collections.defaultdict(list)
    kos = collections.defaultdict(float)
    n, turns, stuck = 0, 0, 0
    with mp.get_context("spawn").Pool(procs, _init, (path, species)) as pool:
        if games:
            for rows, t, s in pool.imap_unordered(pair, range((games + 1) // 2), 8):
                n, turns, stuck = n + 2, turns + sum(t), stuck + s
                for k, w, ko in rows:
                    acc[k].append(w)
                    kos[k] += ko
        else:
            no = 0
            while time.time() - t0 < seconds:
                for rows, t, s in pool.imap_unordered(pair, range(no, no + procs * 24), 4):
                    n, turns, stuck = n + 2, turns + sum(t), stuck + s
                    for k, w, ko in rows:
                        acc[k].append(w)
                        kos[k] += ko
                no += procs * 24
    out = {}
    for k, v in acc.items():
        m = sum(v) / len(v)
        # 묶음이 적을 때 우연히 0 이 되지 않게 전체 흩어짐(한 묶음 0.25 의 어림)과 섞는다
        var = (sum((x - m) ** 2 for x in v) + 0.2 * 4) / (len(v) + 4)
        out[k] = [len(v), m, math.sqrt(var / len(v)), kos[k] / len(v)]
    return out, {"games": n, "seconds": time.time() - t0, "turns": turns / float(n or 1), "draws": stuck}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("games", nargs="?", type=int, help="판 수 (안 적으면 1분쯤)")
    ap.add_argument("--games", dest="games2", type=int)
    ap.add_argument("--species", nargs="*", help="이 종이 꼭 든 파티로만")
    ap.add_argument("--sets", default=os.path.join(DATA, "cup_sets.json"))
    ap.add_argument("--procs", type=int, default=PROCS)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--all", action="store_true", help="모든 종의 표")
    ap.add_argument("--json", help="표를 이 파일에도 적는다")
    a = ap.parse_args()
    a.procs = max(1, min(PROCS, a.procs))
    table, info = run(a.sets, a.games2 or a.games, a.species, a.procs)
    dex = P.Pokedex.load(os.path.join(DATA, "pokedex.json"))
    print("  %d판 · %.0f초 · 프로세스 %d · 평균 %.1f턴 · 무승부 %d" % (
        info["games"], info["seconds"], a.procs, info["turns"], info["draws"]))

    def line(k):
        n, w, se, ko = table[k]
        sp = dex.get(k)
        mark = "!!" if abs(w - 0.5) > 3 * se else "  "
        return "  %s %5.1f%% ±%4.1f  KO %+.2f  %s %d  %s(%s)  %d" % (
            mark, w * 100, se * 100, ko, cup.grade(sp), P.Pokedex.bst(sp), sp["kr"], k, n)
    if a.species:
        for k in a.species:
            print(line(k))
        return 0
    order = sorted(table, key=lambda k: table[k][1])
    ws = [table[k][1] for k in order]
    mean = sum(ws) / len(ws)
    sd = math.sqrt(sum((w - mean) ** 2 for w in ws) / len(ws))
    noise = math.sqrt(sum(table[k][2] ** 2 for k in order) / len(order))
    print("  %d종 · 승률 %.1f%% ~ %.1f%% · 흩어짐 %.1f%%p (우연만으로도 %.1f, 뺀 진짜 흩어짐 %.1f)" % (
        len(order), ws[0] * 100, ws[-1] * 100, sd * 100, noise * 100,
        math.sqrt(max(0.0, sd * sd - noise * noise)) * 100))
    by = collections.defaultdict(list)
    for k in order:
        by[cup.grade(dex.get(k))].append(table[k][1])
    print("  등급별: " + " · ".join("%s %.1f%%" % (g, 100 * sum(by[g]) / len(by[g])) for g in "SABC" if by[g]))
    if a.all:
        print("\n".join(line(k) for k in order))
    else:
        print("  -- 낮은 %d" % a.top)
        print("\n".join(line(k) for k in order[:a.top]))
        print("  -- 높은 %d" % a.top)
        print("\n".join(line(k) for k in reversed(order[-a.top:])))
        print("  -- KO 차가 낮은 %d" % a.top)
        print("\n".join(line(k) for k in sorted(table, key=lambda k: table[k][3])[:a.top]))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"info": info, "table": table}, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
