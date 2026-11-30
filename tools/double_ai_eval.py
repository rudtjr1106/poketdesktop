# -*- coding: utf-8 -*-
"""랭크 더블 AI 검증 - 수읽기(SEARCH) 대 어림 셈 맞대결 · auto_choice 와의 승률 · 멍청해 보이는 수 (2026-11-30).

    python tools/double_ai_eval.py --mode h2h --pairs 200 --jobs 6          # 수읽기 대 어림 셈 (같은 팀, 쪽을 바꿔 400판)
    python tools/double_ai_eval.py --mode versus --pairs 100 --jobs 6       # 수읽기 대 auto_choice
    python tools/double_ai_eval.py --mode versus --cand plain               # 어림 셈 대 auto_choice (비교 기준)
    python tools/double_ai_eval.py --mode h2h --teams strong                # 팀: gym(관장 팀 넷, 기본) / strong(검사의 팀)
    python tools/double_ai_eval.py --mode h2h --set SEARCH_K=4              # 실험: double_ai 의 상수 NAME=VALUE

맞대결은 같은 두 팀을 **쪽을 바꿔 두 번** 둔다 (a 가 먼저 고르는 몫 · 팀의 세기를 지운다). 승률의 95% 구간은 쌍 단위로
센다 (한 쌍의 두 판은 같은 팀이라 서로 묶여 있다). 멍청해 보이는 수(--feel 은 늘 켜져 있다)는 고르는 순간의 판을
보고 센다 - tools/eval_bench.py --feel 의 더블판:

    아군을 때리는 광역기   나 빼고 전부 기술이 아군(안 막고 · 안 무효)에게 최대 체력의 15% 넘게 들어가는데
                           상대를 하나도 못 쓰러뜨린다 (최대 난수로도)
    효과 없는 공격         고른 대상(광역기면 상대 전부)에게 데미지가 0 (타입 · 특성 · 불가사의부적)
    쓰면 실패하는 공격     속이기 둘째 턴 · 꿈먹기(안 잠든 상대) 같은 것 (엔진의 AI 셈이 0 으로 보는 것)
    방어를 연달아          지난 수가 방어류인데 또
    소용없는 변화기        깔기를 또 · 벽 · 순풍을 또 · 랭크가 꽉 찼는데 · 체력이 가득한데 회복 · 이미 걸린 상대에게 상태이상 ...
    확실한 KO 를 놓침      먼저 움직여 혼자 95% 넘게 쓰러뜨릴 수 있는 위협적인 상대가 있는데, 고른 짝이 그 상대를 절반도
                           못 쓰러뜨리고 다른 상대도 90% 넘게 못 쓰러뜨린다
    바꿔 넣자마자 쓰러짐   스스로 바꿔 넣은 포켓몬이 그 턴에 쓰러졌다
DB · 서버를 건드리지 않는다 (계산만).
"""
import argparse
import collections
import json
import math
import multiprocessing
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from common import abilities as A                     # noqa: E402
from common import double_ai as AI                    # noqa: E402
from common import double_battle as D                 # noqa: E402
from common import movecalc as MC                     # noqa: E402
from common import statusmoves as SM                  # noqa: E402
from common import battle as B                        # noqa: E402

_G = {}


def _setup(sets):
    if "dex" in _G:
        return
    import double_ai_bench as BE                      # noqa: E402
    from common import test_double_ai as T            # noqa: E402
    dex, teams = BE.load()
    T.DEX = dex
    _G.update(dex=dex, teams=teams, BE=BE, T=T)
    for kv in sets:
        k, v = kv.split("=", 1)
        cur = getattr(AI, k)
        setattr(AI, k, (v.lower() in ("1", "true", "yes")) if isinstance(cur, bool) else type(cur)(v))


def make_pair(kind, i):
    if kind == "strong":
        rng = random.Random(9000 + i)
        T = _G["T"]
        return T.strong_team(rng), T.strong_team(rng), 500 + i
    return _G["BE"].matchups(_G["teams"], i + 1, 1000)[i]


# ---------------------------------------------------------------- 멍청해 보이는 수
def _est(db, u, t, key):
    db._seat(u, t)
    return db.bt.estimate(db.at(u), db.at(t), key)


def _no_effect(db, u, t, key, md):
    """(효과 없음, 쓰면 실패) - 데미지 0 이 타입 · 특성 때문인가, 엔진의 AI 셈(ai_mult)이 0 이라서인가."""
    f, ft = db.at(u), db.at(t)
    db._seat(u, t)
    if f.ability_on and A.would_block(f, ft, md):
        return True, False
    d, _c, e = B.damage(db.dex, md, f, ft, B.EST_RNG, crit=False)
    if e == 0 or B.wonder_guarded(f, ft, e, md):
        return True, False
    from common import attackfx as AF                 # noqa: E402
    if AF.ai_mult(db.bt, MC.key(md), md, f, ft) <= 0:
        return False, True
    return False, False


def _useless_status(db, u, key, md, aim, target_pk):
    f = db.at(u)
    own = db.field.side(D.SIDE[u[0]])
    opp = db.field.side(D.SIDE[db.other(u[0])])
    if key in SM.HAZARD_MOVES:
        name, most = SM.HAZARD_MOVES[key]
        return (opp.get(name) or 0) >= most
    if key in SM.SCREENS or key in SM.SIDE_MOVES:
        name = SM.SCREENS.get(key) or SM.SIDE_MOVES[key][0]
        return bool(own.get(name))
    if md.get("statSelf") and not md.get("power") and md.get("stat") and \
            all(f.stages.get(s, 0) >= 6 for s, c in md["stat"] if c > 0) and any(c > 0 for _s, c in md["stat"]):
        return True
    if (md.get("heal") or 0) > 0 and aim == "self" and f.hp >= f.maxhp:
        return True
    if aim == "one" and target_pk and target_pk[0] != u[0] and md.get("cat") == "status":
        db._seat(u, target_pk)
        try:
            return db.bt._status_score(md, db.bt.best_damage(f, db.at(target_pk)), f, db.at(target_pk)) <= 0
        except Exception:                             # noqa: BLE001
            return False
    return False


def _target_pk(db, who, pick):
    t = pick.get("target")
    if t in ("foe0", "foe1"):
        pk = "%s%s" % (db.other(who), t[3])
        return pk if db._live(pk) else (db._foes(who) or [None])[0]
    if t == "ally":
        return "%s%d" % (who, 1 - int(pick["pos"]))
    return None


def _secure_miss(db, who, picks):
    """확실한 KO 를 놓쳤나 (위 설명). 어림 셈의 속(쓰러질 확률 · 위협)을 그대로 쓴다."""
    ctx = AI._Ctx(db, who)
    if not ctx.mine or not ctx.foes:
        return False
    AI._read(ctx)
    secure = set()
    for u in ctx.mine:
        for k in ctx.moves[u]:
            md = ctx.bt.move_of(k)
            if not MC.attacks(md) or db._aim(ctx.mon[u], k, md) != "one":
                continue
            pri = ctx.pri.get((u, k), 0)
            for t in ctx.foes:
                if ctx.danger.get(t, 0) < 0.3 or not ctx.first(u, pri, t, ctx.fpri[t]):
                    continue
                if AI._p_ko([ctx.hit(u, t, k)], ctx.mon[t]) >= 0.95:
                    secure.add(t)
    if not secure:
        return False
    hits = collections.defaultdict(list)
    for p in picks:
        if p.get("kind") != "move":
            continue
        u = "%s%d" % (who, p["pos"])
        k = p.get("move")
        if u not in ctx.mon or (u, k) not in ctx.acc:
            continue
        md = ctx.bt.move_of(k)
        if not MC.attacks(md):
            continue
        aim = "one" if p.get("z") else db._aim(ctx.mon[u], k, md)
        if aim == "one":
            t = _target_pk(db, who, p)
            if t in ctx.foes:
                hits[t].append(ctx.hit(u, t, k))
        elif aim in AI.SPREAD_AIMS:
            for t in ctx.foes:
                hits[t].append(ctx.hit(u, t, k, 0.75 if len(ctx.foes) > 1 else 1.0))
    pko = dict((t, AI._p_ko(hits.get(t, []), ctx.mon[t])) for t in ctx.foes)
    if any(v >= 0.9 for v in pko.values()):
        return False
    return all(pko[t] < 0.5 for t in secure)


class Feel(object):
    def __init__(self):
        self.n = collections.Counter()
        self.samples = {}
        self.pending = []

    def note(self, label, text):
        self.n[label] += 1
        box = self.samples.setdefault(label, [])
        if len(box) < 3:
            box.append(text)

    def choice(self, db, who, picks):
        """고르는 순간 (턴을 열기 전)의 판에서 센다."""
        if db.phase() != "choose":
            return
        try:
            self._choice(db, who, picks)
        finally:
            db._seat(*db._default_pair())

    def _choice(self, db, who, picks):
        bt = db.bt
        by = dict((p["pos"], p) for p in picks)
        for pos, p in sorted(by.items()):
            u = "%s%d" % (who, pos)
            f = db.at(u)
            if f is None or not f.alive():
                continue
            self.n["고른 수"] += 1
            tag = "T%d %s" % (db.turn + 1, f.name)
            if p.get("kind") == "switch":
                self.n["교체"] += 1
                self.pending.append((db.side(who).team[int(p["slot"])], "%s -> %s" % (tag, db.side(who).team[int(p["slot"])].name)))
                continue
            key = p.get("move")
            if f.status in ("sleep", "freeze") or not key or key == B.STRUGGLE:
                continue
            md = bt.move_of(key) or {}
            aim = db._aim(f, key, md)
            name = md.get("kr") or key
            if key in SM.PROTECTS:
                self.n["방어"] += 1
                if f.cond.get("streak"):
                    self.note("방어를 연달아", tag)
                continue
            if MC.attacks(md):
                foes = db._foes(who)
                if p.get("z"):
                    aim = "one"
                if aim == "one":
                    t = _target_pk(db, who, p)
                    if t and t[0] != who:
                        none, fail = _no_effect(db, u, t, key, md)
                        if none:
                            self.note("효과 없는 공격", "%s 의 %s -> %s" % (tag, name, db.at(t).name))
                        elif fail:
                            self.note("쓰면 실패하는 공격", "%s 의 %s" % (tag, name))
                elif aim in AI.SPREAD_AIMS and foes:
                    flags = [_no_effect(db, u, t, key, md) for t in foes]
                    if all(x[0] for x in flags):
                        self.note("효과 없는 공격", "%s 의 %s (광역)" % (tag, name))
                    if aim == "all":
                        ally = db._ally(u)
                        partner = by.get(1 - pos)
                        guarded = partner is not None and partner.get("move") in SM.PROTECTS
                        tele = ally and db.at(ally).ability_on and A.has(db.at(ally), "TELEPATHY") and not A.breaks(f)
                        hurt = _est(db, u, ally, key) * 0.75 * AI.MEAN if ally else 0.0
                        if ally and not guarded and not tele and hurt >= 0.15 * db.at(ally).maxhp:
                            m = 0.75
                            acc = AI._move_info(md)[0]
                            kos = any(_est(db, u, t, key) / acc * m * AI.ROLL_HI >= db.at(t).hp for t in foes)
                            if not kos:
                                self.note("아군을 때리는 광역기 (상대를 못 쓰러뜨리는데)",
                                          "%s 의 %s (아군 %s)" % (tag, name, db.at(ally).name))
                continue
            if key in AI.CENTER or key == "HELPINGHAND" or key in AI.GUARDS or key in AI.MINOR_ALLY:
                continue
            if _useless_status(db, u, key, md, aim, _target_pk(db, who, p)):
                self.note("소용없는 변화기", "%s 의 %s" % (tag, name))
        if _secure_miss(db, who, picks):
            self.note("확실한 KO 를 놓침", "T%d %s" % (db.turn + 1, picks))

    def turn_over(self):
        for f, text in self.pending:
            if not f.alive():
                self.note("바꿔 넣자마자 쓰러짐", text)
        self.pending = []


# ---------------------------------------------------------------- 한 판
def play(a, b, seed, pol, feel=True):
    """pol = {"a": 정책, "b": 정책} - search · plain · auto. 끝난 판과 쪽마다의 Feel."""
    dex = _G["dex"]
    db = D.DoubleBattle(dex, (1, "A", a), (2, "B", b), rng=random.Random(seed), max_turns=AI.MAX_TURNS)
    for k, box in _G["BE"].GIMMICKS.items():
        getattr(db, k).update(box)
    rng = {"a": random.Random(seed * 2 + 1), "b": random.Random(seed * 2 + 2)}
    budget = {"a": AI.Budget(), "b": AI.Budget()}      # simulate 와 같다: 쪽마다 판 상한의 절반
    feels = {"a": Feel(), "b": Feel()} if feel else None
    spent = {"a": 0.0, "b": 0.0}
    db.start()
    for _ in range(AI.MAX_TURNS * 8 + 40):
        if db.over:
            break
        for who in ("a", "b"):
            if not db.can_act(who):
                continue
            t0 = time.time()
            if pol[who] == "auto":
                picks = db.auto_choice(who)[1]
            else:
                picks = AI.choose(db, who, rng[who], search=pol[who] == "search", budget=budget[who])
            spent[who] += time.time() - t0
            if feels:
                feels[who].choice(db, who, picks)
            db.choose(who, "picks", picks)
        db.resolve()
        if feels:
            for fl in feels.values():
                fl.turn_over()
    return db, feels, spent


def one(args):
    sets, kind, i, cand, base = args
    _setup(sets)
    a, b, seed = make_pair(kind, i)
    out = []
    for cand_side in ("a", "b"):
        pol = {cand_side: cand, D.DoubleBattle.other(cand_side): base}
        db, feels, spent = play(a, b, seed, pol)
        res = "draw" if db.result == "draw" else ("win" if db.result == cand_side else "lose")
        other = D.DoubleBattle.other(cand_side)
        out.append({"pair": i, "cand_side": cand_side, "res": res, "turns": db.turn,
                    "feel_cand": dict(feels[cand_side].n), "feel_base": dict(feels[other].n),
                    "samples_cand": feels[cand_side].samples, "samples_base": feels[other].samples,
                    "spent_cand": spent[cand_side]})
    return out


def summarize(rows, cand, base, games_per_pair=2):
    win = sum(1 for r in rows if r["res"] == "win")
    lose = sum(1 for r in rows if r["res"] == "lose")
    draw = sum(1 for r in rows if r["res"] == "draw")
    n = len(rows)
    rate = (win + 0.5 * draw) / float(n)
    # 쌍 단위 95% 구간 (한 쌍의 두 판은 묶여 있다)
    pairs = collections.defaultdict(list)
    for r in rows:
        pairs[r["pair"]].append({"win": 1.0, "draw": 0.5, "lose": 0.0}[r["res"]])
    ps = [sum(v) / len(v) for v in pairs.values()]
    m = sum(ps) / len(ps)
    sd = math.sqrt(sum((x - m) ** 2 for x in ps) / max(1, len(ps) - 1))
    half = 1.96 * sd / math.sqrt(len(ps))
    fc, fb = collections.Counter(), collections.Counter()
    for r in rows:
        fc.update(r["feel_cand"])
        fb.update(r["feel_base"])
    per100 = lambda c: dict((k, round(v * 100.0 / n, 1)) for k, v in sorted(c.items()))   # noqa: E731
    dumb = [k for k in set(fc) | set(fb) if k not in ("고른 수", "교체", "방어")]
    out = {"cand": cand, "base": base, "games": n, "win": win, "lose": lose, "draw": draw,
           "rate": round(rate, 4), "ci95": [round(m - half, 4), round(m + half, 4)],
           "turns_mean": round(sum(r["turns"] for r in rows) / float(n), 2),
           "feel_per100_cand": per100(fc), "feel_per100_base": per100(fb),
           "dumb_per100_cand": round(sum(fc[k] for k in dumb) * 100.0 / n, 1),
           "dumb_per100_base": round(sum(fb[k] for k in dumb) * 100.0 / n, 1)}
    samples = {}
    for r in rows:
        for k, v in r["samples_cand"].items():
            samples.setdefault(k, [])
            if len(samples[k]) < 2:
                samples[k].extend(v[:1])
    out["samples_cand"] = samples
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("h2h", "versus"), default="h2h")
    ap.add_argument("--cand", default="search", choices=("search", "plain"))
    ap.add_argument("--pairs", type=int, default=200)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--teams", choices=("gym", "strong"), default="gym")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--json")
    a = ap.parse_args()
    base = "plain" if a.mode == "h2h" else "auto"
    work = [(a.set, a.teams, i, a.cand, base) for i in range(a.start, a.start + a.pairs)]
    t0 = time.time()
    if a.jobs > 1:
        with multiprocessing.Pool(a.jobs) as pool:
            parts = pool.map(one, work, chunksize=2)
    else:
        parts = [one(w) for w in work]
    rows = [r for p in parts for r in p]
    out = summarize(rows, a.cand, base)
    out.update({"mode": a.mode, "teams": a.teams, "set": a.set, "wall": round(time.time() - t0, 1)})
    print("%s 대 %s (%s 팀 %d판): %d승 %d패 %d무 - 승률 %.1f%% (95%% 구간 %.1f~%.1f%%) · 멍청한 수 판 100개당 %.1f 대 %.1f"
          % (a.cand, base, a.teams, out["games"], out["win"], out["lose"], out["draw"], out["rate"] * 100,
             out["ci95"][0] * 100, out["ci95"][1] * 100, out["dumb_per100_cand"], out["dumb_per100_base"]))
    print(json.dumps(out, ensure_ascii=False))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(dict(out, rows=rows), f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
