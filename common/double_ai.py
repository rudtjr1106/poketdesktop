# -*- coding: utf-8 -*-
"""랭크 더블배틀 AI (2026-11-30) — 랜덤(랭크) 2:2 를 **AI 대 AI 로 한 번에** 계산한다.

싱글 랭크(party_battle.simulate)와 같은 틀이다. 매칭 순간 서버가 판 전체를 돌려 일 목록을 저장하고, 양쪽 앱은
그것을 재생한다. 판정은 더블 엔진(double_battle.DoubleBattle) 그대로이고, 여기서 정하는 것은 '무엇을 고르느냐' 뿐이다.

**같은 팀 · 같은 시드면 같은 로그**다 (한 글자도 안 다르다). 난수는 판의 rng 와 AI 의 rng (둘 다 시드에서 나온다)만
쓴다 - 전역 random 을 안 쓴다. 시간은 셈의 비상 상한에만 본다 (아래 '수읽기').

수는 두 층으로 고른다. 싱글 랭크 · 길드전 AI (trainer_battle._war_search) 와 같은 틀이다:

    어림 셈 (_ranked)   셈 없이 어림만 - 짝마다 값을 매긴다 (아래 '고르는 법'). 사본 안에서 양쪽이 두는 수이기도 하다.
    수읽기 (_search)    어림 셈의 위 몇 짝을 상대가 할 법한 수와 함께 **판의 사본에서 굴려 보고**, 끝난 형세를
                        poke-engine (github.com/pmariglia/poke-engine, MIT) 의 평가 식으로 잰다 (아래 '수읽기').

## 고르는 법 (셈 없이 어림만)

판에 앉힐 수 있는 짝(쓰는 쪽 · 맞는 쪽)마다 엔진의 기대 데미지(bt.estimate)를 한 번씩 센다. 단위는 늘 '맞는 포켓몬
최대 체력의 몇 할' 이다. estimate 는 난수 보정을 거의 가장 세게(0.977) 넣고 명중률을 곱한 값이라, 여기서 다시 푼다:
맞으면 들어갈 데미지(raw) · 맞을 확률 · 난수 폭(0.85~1.0)으로 **쓰러질 확률**을 센다 (_p_ko). 기합의띠 · 옹골참
(체력이 가득할 때)은 한 대로는 안 쓰러지는 것으로 본다. 평균 데미지는 난수 가운데(0.925) 값이다.

    상대의 위협   상대마다 가장 아픈 수(고른 하나 · 광역)를 하나 정하고, 그 수가 내 둘에게 줄 데미지를 센다.
                  나보다 먼저 움직이는 상대의 것으로 내가 쓰러질 확률만큼 내 이번 수를 덜 친다 (SURV_LOW).
    내 수         포켓몬마다 기술 x 대상 (+ Z기술 · 교체)을 늘어놓고, **두 마리의 짝을 통째로** 매긴다:
                    · 상대마다 받은 데미지를 더해 체력에서 자르고(넘친 데미지는 버린다), 둘이 함께 쓰러뜨릴 확률에
                      웃돈을 얹는다 - 둘이 한 상대에게 몰아 쓰러뜨리는 짝이 저절로 높게 나온다.
                      그 상대가 움직이기 전에 쓰러뜨리면 더 (FIRST_KO).
                    · 광역기(상대 전부 · 나 빼고 전부)는 맞는 자리마다 0.75배로 센다 (엔진과 같다).
                    · 지진 · 파도타기 · 방전 · 대폭발이 **아군을 때리면 크게 깎는다** (ALLY_HIT · ALLY_KO).
                      아군이 비행 · 부유(데미지 0) · 텔레파시면 안 깎고, 아군이 방어하는 짝이면 안 깎는다.
                    · 속이기 - 나온 첫 턴에 가장 위협적인 상대에게 (풀죽음 몫 = 그 상대의 위협).
                    · 방어 - 이번 턴에 쓰러질 것 같을 때 (짝이 대신 때린다). 두 턴 내리 안 쓴다.
                    · 날따름 · 분노가루 - 짝이 위태롭고 내가 버틸 때. 도우미 - 짝의 데미지 1.5배 (그래서 쓰러뜨리면 높다).
                    · 순풍 · 트릭룸 · 와이드가드는 스피드 · 광역기를 보고, 상태이상 기술은 걸리는 것만 단순한 값으로.
                    · 구애 도구는 묶이기 전에 공격기만, 안 듣는 기술에 묶였으면 교체를 본다.
                    · 교체는 지금 포켓몬이 크게 위태롭고 받아 줄 포켓몬이 있을 때만 (드물다).
    메가 · 테라 · Z  메가진화는 될 때 바로. 테라스탈은 엔진의 AI 셈(Battle._tera_worth)이 이득이라 할 때.
                  Z기술은 그 데미지를 세어 짝 셈에 넣는다 (한 판 한 번이라 조금 깎는다). 편마다 한 턴에 하나씩.

교체 차례(쓰러진 자리 · 유턴)에는 남은 포켓몬 가운데 지금 상대 둘에게 가장 잘 맞는 것(줄 것 - 받을 것)을 낸다.

## 지키는 것

  · choose() 가 내놓는 것은 엔진이 받는 것이다 - 엔진의 검사(_check_picks)에 미리 넣어 보고, 거절되거나 셈이 터지면
    엔진의 대신 고르기(auto_choice)로 둔다 (서버가 500 을 내지 않는다). 검사(test_double_ai)는 STRICT 로 터뜨린다.
  · 셈 중에 엔진에 둘을 앉혔다 놓는다 (_seat). 돌아가기 전에 늘 기본 짝으로 되돌린다 (view · auto_choice 와 같다).
  · 잰 값은 '수읽기' 절 끝에 (tools/double_ai_bench.py · tools/double_ai_eval.py).
"""
import itertools
import json
import random
import time

from . import abilities as A
from . import battle as B
from . import double_battle as D
from . import held as H
from . import movecalc as MC
from . import party_battle as PB
from . import statusmoves as SM
from . import zmoves as ZM

# 판의 턴 상한. 넘기면 엔진의 머릿수 판정(남은 마릿수 -> 남은 체력)으로 끝난다.
# 4:4 더블은 보통 8~15턴이면 끝난다 - 60턴이면 서로 방어 · 회복만 하는 판도 안에서 끝난다.
# 두 사람씩 8:8 (12/1) 도 그대로 둔다 - 잰 12판이 중앙값 13턴 · 가장 길게 21턴 (아래 '잰 값').
MAX_TURNS = 60

STRICT = False          # 검사에서만 켠다: AI 안의 오류를 삼키지 않고 터뜨린다
STATS = {"choices": 0, "fallback": 0, "error": 0,   # 대신 고르기로 둔 횟수 (검사 · 벤치가 본다)
         "searched": 0, "plain": 0, "cut": 0, "sims": 0, "sim_error": 0, "search_error": 0}   # 수읽기 (SEARCH)

# ---- 데미지 난수 (battle._EstRng 가 넣는 값 0.977 을 1 로 본 폭) ----
EST_ROLL = 0.85 + 0.15 * 0.8444218515250481
ROLL_LO, ROLL_HI = 0.85 / EST_ROLL, 1.0 / EST_ROLL
MEAN = 0.925 / EST_ROLL

# ---- 무게 (단위: 맞는 포켓몬 최대 체력의 몇 할) ----
KO_BASE = 0.35          # 쓰러뜨리면 얹는 웃돈 (x 쓰러질 확률)
KO_DANGER = 0.5         #   + 그 상대의 위협 x 이만큼
FIRST_KO = 0.35         # 그 상대가 움직이기 전에 쓰러뜨리면 (이번 턴 그 수가 사라진다) 위협 x 이만큼 더
ALLY_HIT = 1.6          # 아군을 때린 몫은 상대를 때린 몫보다 이만큼 무겁게 깎는다
ALLY_KO = 1.2           # 아군을 쓰러뜨리면 더 깎는다
SURV_LOW = 0.35         # 먼저 움직이는 상대에게 쓰러지면 이번 수는 이만큼만 친다 (쓰러질 확률만큼 섞는다)
SECOND_W = 0.3          # 상대가 고를 것 같지 않은 쪽(다른 대상)에게도 이만큼은 위협으로 센다
FLINCH_BASE = 0.12      # 속이기의 풀죽음 몫 = 이것 + 그 상대의 위협 x FLINCH_DANGER
FLINCH_DANGER = 0.8
PROTECT_W = 0.45        # 방어: 막아 낸 데미지 x 이만큼
PROTECT_KO = 0.3        #   + 이번 턴에 쓰러질 확률 x 이만큼
CENTER_W = 0.5          # 날따름 · 분노가루: 짝이 받을 데미지 x 이만큼
Z_COST = 0.12           # Z기술은 한 판 한 번 - 이만큼 아껴 둔다
SWITCH_W = 0.6          # 교체: 덜 받는 몫 x 이만큼
SWITCH_COST = 0.12
STATUS_W = 0.7          # 엔진의 변화기 셈(_status_score)을 이만큼만 믿는다 (1:1 셈이다)
SETUP_W = 0.6           # 능력 올리기는 더블에서 덜 값지다
SETUP_CAP = 0.35
REPLACE_TAKE = 0.7      # 교체 차례: 받을 데미지를 이만큼 무겁게 (줄 것 - 받을 것)
REPLACE_HP = 0.1        #   + 남은 체력 비율 x 이만큼
REPLACE_FAST = 0.3      #   + 먼저 때려 쓰러뜨릴 확률 x 이만큼
JITTER = 0.004          # 거의 같은 짝 사이에서는 AI 의 rng 로 고른다 (판마다 조금씩 다르게)

CENTER = ("FOLLOWME", "RAGEPOWDER")
GUARDS = ("WIDEGUARD", "QUICKGUARD")
NO_FLINCH = ("INNERFOCUS", "SHIELDDUST")
SPREAD_AIMS = ("foes", "all")
# 1:1 셈에 없는 아군 기술 가운데 따로 안 매기는 것 - 할 것이 없을 때만 (거의 0)
MINOR_ALLY = ("ALLYSWITCH", "AFTERYOU", "QUASH", "SPOTLIGHT", "INSTRUCT", "AROMATICMIST", "HOLDHANDS",
              "DRAGONCHEER", "COACHING")
AIL_VALUE = {"sleep": (0.2, 0.6), "paralysis": (0.12, 0.3), "poison": (0.12, 0.0), "confusion": (0.08, 0.15)}


# ---------------------------------------------------------------- 데미지 · 쓰러질 확률
def _frac(d, f):
    return min(d, f.hp) / float(f.maxhp or 1)


def _take(d, f):
    """받을 데미지의 무게 - 체력에서 자르지 않는다 (4배로 맞는 것과 겨우 버티는 것을 가른다). 쓰러지면 더."""
    return min(1.5, d / float(f.maxhp or 1)) + (0.3 if d >= f.hp else 0.0)


def _p_roll(total, hp):
    """맞은 데미지(estimate 의 난수로 센 것)의 합이 total 일 때 난수 폭 안에서 hp 를 넘길 확률."""
    if total <= 0:
        return 0.0
    x = hp / float(total)
    if x <= ROLL_LO:
        return 1.0
    if x >= ROLL_HI:
        return 0.0
    return (ROLL_HI - x) / (ROLL_HI - ROLL_LO)


def _guarded(f):
    """한 대로는 안 쓰러진다 - 기합의띠 · 옹골참 (체력이 가득할 때)."""
    return f.hp >= f.maxhp and (f.held == "FOCUSSASH" or (f.ability_on and A.has(f, "STURDY")))


def _p_ko(hits, f):
    """hits = [(raw, p, multi)] (맞으면 raw, 맞을 확률 p, 여러 번 때리나). f 가 이번에 쓰러질 확률."""
    if not hits:
        return 0.0
    hp = f.hp
    guard = _guarded(f)
    if len(hits) == 1:
        r, p, m = hits[0]
        return 0.0 if (guard and not m) else p * _p_roll(r, hp)
    hits = hits[:4]
    out = 0.0
    for mask in range(1, 1 << len(hits)):        # 맞고 빗나가는 경우를 다 센다 (많아야 넷)
        pr, s, n, multi = 1.0, 0.0, 0, False
        for i, (r, p, m) in enumerate(hits):
            if mask >> i & 1:
                pr *= p
                s += r
                n += 1
                multi = multi or m
            else:
                pr *= 1.0 - p
        if pr > 0 and not (guard and n == 1 and not multi):
            out += pr * _p_roll(s, hp)
    return out


def _mean(hits):
    return MEAN * sum(r * p for r, p, _m in hits)


# ---------------------------------------------------------------- 고를 것 하나
class _Opt(object):
    """내 포켓몬 하나의 할 것 하나와 그 몫."""
    __slots__ = ("pk", "kind", "key", "target", "slot", "z", "hits", "fast", "bonus", "surv", "attack",
                 "prot", "center", "help", "flinch", "flinch_v")

    def __init__(self, pk, kind="move", key=None, target=None, slot=None):
        self.pk = pk
        self.kind = kind
        self.key = key
        self.target = target            # "foe0" · "foe1" · None
        self.slot = slot
        self.z = False
        self.hits = {}                  # 자리 -> (맞으면 들어갈 데미지 - 광역 배율까지, 맞을 확률, 여러 번 때리나)
        self.fast = {}                  # 자리 -> 그 상대보다 먼저 움직이나
        self.bonus = 0.0
        self.surv = 1.0                 # 이 수를 쓰기 전에 안 쓰러질 확률 (쯤)
        self.attack = False
        self.prot = False
        self.center = 0.0               # 날따름: 짝이 받을 것을 끌어오는 몫 (짝 셈에서 더한다)
        self.help = False
        self.flinch = None              # 속이기로 풀죽일 자리
        self.flinch_v = 0.0

    def pick(self):
        pos = int(self.pk[1])
        if self.kind == "switch":
            return {"pos": pos, "kind": "switch", "slot": self.slot}
        out = {"pos": pos, "kind": "move", "move": self.key, "target": self.target}
        if self.z:
            out["z"] = True
        return out


# ---------------------------------------------------------------- 판을 읽는다
class _Ctx(object):
    """한 번 고르는 동안의 셈. 엔진에 앉히는 것은 seat() 로만 (같은 짝이면 다시 안 앉힌다)."""

    def __init__(self, db, who):
        self.db, self.bt, self.who = db, db.bt, who
        self.side = D.SIDE[who]
        self.mine = [pk for pk in ("%s0" % who, "%s1" % who) if db._live(pk)]
        self.foes = db._foes(who)
        self.mon = dict((pk, db.at(pk)) for pk in self.mine + self.foes)
        self.cur = None
        self.tr = bool(db.field.room("trickroom"))
        self.spe = dict((pk, db._speed(pk)) for pk in self.mine + self.foes)
        self.moves, self.pri, self.dmg, self.acc, self.multi = {}, {}, {}, {}, {}
        self.pref, self.fpri, self.danger, self.fbest, self.incoming = {}, {}, {}, {}, {}
        self.best_att = {}
        self.whiff = set()                      # (나, 숨은 상대, 기술) - 이번 턴에 먼저 움직여 안 닿는 것
        self.inc_hits, self.dead = {}, {}       # 내 자리 -> 상대들의 수 (hit 목록) · 그것으로 쓰러질 확률

    def seat(self, u, t):
        if self.cur != (u, t):
            self.db._seat(u, t)
            self.cur = (u, t)

    def ally(self, pk):
        a = "%s%d" % (pk[0], 1 - int(pk[1]))
        return a if a in self.mon and a[0] == pk[0] else None

    def first(self, u, pu, t, pt):
        """u (우선도 pu) 가 t (우선도 pt) 보다 먼저 움직이나. 같으면 아니라고 본다."""
        if pu != pt:
            return pu > pt
        su, st = self.spe[u], self.spe[t]
        return su < st if self.tr else su > st

    def hit(self, u, t, k, mult=1.0):
        """(맞으면 들어갈 데미지, 맞을 확률, 여러 번 때리나). estimate 는 명중률을 곱한 값이라 나눠 푼다."""
        a = self.acc[(u, k)]
        return (self.dmg.get((u, t, k), 0.0) / a * mult, a, self.multi[(u, k)])


def _move_info(md):
    acc = (md.get("acc") or 100) / 100.0
    hi = ((md.get("hits") or [1, 1]) + [1, 1])[1]
    return max(0.01, min(1.0, acc)), hi > 1


def _usable(ctx, pk):
    """그 자리가 지금 쓸 수 있는 기술 (엔진의 검사와 같은 자리에 앉혀서 본다)."""
    db, bt = ctx.db, ctx.bt
    f = ctx.mon[pk]
    ctx.seat(pk, db._facing(pk))
    locked = SM.locked_move(f, bt)
    if locked:
        return [locked]
    every = bt.usable(f)
    # 발버둥은 쓸 것이 하나도 없을 때만 받는다 (기술 칸에 발버둥이 적힌 포켓몬도 있다)
    keys = [k for k in every if k != B.STRUGGLE] or every
    if f.held:
        keys = H.lock_pool(f, keys)
        if keys == [B.STRUGGLE] and every != [B.STRUGGLE]:
            # 묶인 기술을 못 쓴다 - 엔진이 발버둥으로 바꾼다 (보내는 것은 엔진이 받는 기술)
            keys = [k for k in every if k != B.STRUGGLE][:1] or every
        # 구애 도구: 아직 안 묶였으면 공격기만 (순풍에 묶여 순풍만 쓴다 - 관장 AI 와 같은 까닭, held.choice_pool)
        keys = H.choice_pool(f, keys, lambda k: MC.attacks(bt.move_of(k)))
    return keys


def _move_type(f, md):
    return (A.move_type(f, md) if f.ability_on else None) or md.get("type")


def _read(ctx):
    """기대 데미지 · 우선도 · 상대의 위협을 센다."""
    db, bt = ctx.db, ctx.bt
    every = ctx.mine + ctx.foes
    for pk in every:
        ctx.moves[pk] = _usable(ctx, pk)
    for u in every:
        fu = ctx.mon[u]
        opp = ctx.foes if u[0] == ctx.who else ctx.mine
        for k in ctx.moves[u]:
            md = bt.move_of(k)
            ctx.pri[(u, k)] = SM.priority(bt, fu, md)
            ctx.acc[(u, k)], ctx.multi[(u, k)] = _move_info(md)
        for t in opp:
            ctx.seat(u, t)
            ft = ctx.mon[t]
            for k in ctx.moves[u]:
                if MC.attacks(bt.move_of(k)):
                    ctx.dmg[(u, t, k)] = bt.estimate(fu, ft, k)
    # 숨은 상대(고스트다이브 · 공중날기 …)에게 먼저 움직이면 안 닿는다 (12/27 게시판 #1359 - Battle.whiffs 와 같은 규칙).
    # 숨은 자리는 _usable 이 묶인 기술 하나만 준다.
    for u in every if bt.SEE_HIDDEN else ():
        fu = ctx.mon[u]
        for t in (ctx.foes if u[0] == ctx.who else ctx.mine):
            ft = ctx.mon[t]
            if not SM.hidden_spot(ft) or ((fu.ability_on or ft.ability_on) and A.always_hit(fu, ft)):
                continue
            pt = max([ctx.pri[(t, x)] for x in ctx.moves[t]] or [0])
            for k in ctx.moves[u]:
                md = bt.move_of(k)
                if SM.hidden_from(ft, MC.key(md)) and ctx.first(u, ctx.pri[(u, k)], t, pt):
                    ctx.whiff.add((u, t, k))
                    if (u, t, k) in ctx.dmg:
                        ctx.dmg[(u, t, k)] = 0.0
    # 내 광역기(나 빼고 전부)가 아군에게 주는 것. 텔레파시는 엔진처럼 안 맞는 것으로.
    for u in ctx.mine:
        a = ctx.ally(u)
        if a is None:
            continue
        fu, fa = ctx.mon[u], ctx.mon[a]
        for k in ctx.moves[u]:
            md = bt.move_of(k)
            if not MC.attacks(md) or db._aim(fu, k, md) != "all":
                continue
            if fa.ability_on and A.has(fa, "TELEPATHY") and not A.breaks(fu):
                ctx.dmg[(u, a, k)] = 0.0
                continue
            ctx.seat(u, a)
            ctx.dmg[(u, a, k)] = bt.estimate(fu, fa, k)
    _threat(ctx)


def _plan_of(ctx, u, targets):
    """u 가 targets(맞은편 자리들) 에게 둘 가장 아픈 수 하나: (값, 기술, {자리: hit})."""
    db, bt = ctx.db, ctx.bt
    fu = ctx.mon[u]
    best = (0.0, None, {})
    for k in ctx.moves[u]:
        md = bt.move_of(k)
        if not MC.attacks(md) or not targets:
            continue
        aim = db._aim(fu, k, md)
        if aim == "one":
            cands = [{t: ctx.hit(u, t, k)} for t in targets]
        elif aim in SPREAD_AIMS:
            n = len(targets) + (1 if aim == "all" and ctx.ally(u) else 0)
            m = 0.75 if n > 1 else 1.0
            cands = [dict((t, ctx.hit(u, t, k, m)) for t in targets)]
        elif aim == "random":
            cands = [dict((t, ctx.hit(u, t, k, 1.0)[:1] + (ctx.acc[(u, k)] / len(targets), ctx.multi[(u, k)]))
                          for t in targets)]
        else:
            cands = [{targets[0]: ctx.hit(u, targets[0], k)}]
        for dd in cands:
            v = 0.0
            for t, h in dd.items():
                ft = ctx.mon[t]
                v += _frac(_mean([h]), ft) + 0.3 * _p_ko([h], ft)
            if v > best[0]:
                best = (v, k, dd)
    return best


def _threat(ctx):
    """상대마다 가장 아픈 수 (pref) - 내 포켓몬마다 들어올 데미지 (incoming) · 상대의 위협 (danger)."""
    bt = ctx.bt
    for f in ctx.foes:
        v, k, dd = _plan_of(ctx, f, ctx.mine)
        ctx.pref[f] = dd
        ctx.fpri[f] = ctx.pri.get((f, k), 0) if k else 0
        ctx.danger[f] = min(1.5, v)
        for m in ctx.mine:
            ctx.fbest[(f, m)] = MEAN * max([ctx.dmg.get((f, m, x), 0.0) for x in ctx.moves[f]
                                            if MC.attacks(bt.move_of(x))] or [0.0])
    for m in ctx.mine:
        ctx.incoming[m] = sum(_mean([ctx.pref[f][m]]) if m in ctx.pref[f] else SECOND_W * ctx.fbest[(f, m)]
                              for f in ctx.foes)
        ctx.inc_hits[m] = [ctx.pref[f][m] for f in ctx.foes if m in ctx.pref[f]]
        ctx.dead[m] = _p_ko(ctx.inc_hits[m], ctx.mon[m])
    # 내 수의 몫을 정할 때 쓰는 것
    ctx.fw = dict((t, 0.85 + 0.3 * min(1.0, ctx.danger[t])) for t in ctx.foes)
    ctx.ko = dict((t, KO_BASE + KO_DANGER * min(1.2, ctx.danger[t])) for t in ctx.foes)


def _p_dead(ctx, u, faster_than=None):
    """u 가 이번 턴에 상대들에게 쓰러질 확률. faster_than = 우선도를 주면 그 기술보다 먼저 움직이는 상대의 것만."""
    hits = [ctx.pref[f][u] for f in ctx.foes if u in ctx.pref[f]
            and (faster_than is None or ctx.first(f, ctx.fpri[f], u, faster_than))]
    return _p_ko(hits, ctx.mon[u])


def _surv(ctx, u, pu):
    """u 가 우선도 pu 의 기술을 쓰기 전에 안 쓰러질 몫 (쓰러지면 SURV_LOW)."""
    return 1.0 - _p_dead(ctx, u, pu) * (1.0 - SURV_LOW)


# ---------------------------------------------------------------- 내 수 늘어놓기
def _attack_opts(ctx, u, k, md, aim, pri, surv):
    bt = ctx.bt
    fu = ctx.mon[u]
    out = []
    a = ctx.ally(u)
    if aim == "one":
        mt = _move_type(fu, md)
        rod = D.DRAWS.get(mt)
        for t in ctx.foes:
            o = _Opt(u, key=k, target="foe%s" % t[1])
            h = ctx.hit(u, t, k)
            # 피뢰침 · 마중물: 다른 상대나 내 아군이 가졌으면 그쪽으로 끌려간다 (엔진의 _drawn 과 같은 차례)
            if rod and h[0] > 0 and not A.breaks(fu) and k != "SNIPESHOT" \
                    and not A.has(fu, "STALWART", "PROPELLERTAIL") and not A.has(ctx.mon[t], rod):
                others = [p for p in ctx.foes if p != t] + ([a] if a else [])
                if any(A.has(ctx.mon[p], rod) for p in others):
                    h = (0.0, h[1], h[2])
                    o.bonus -= 0.05
            if h[0] > 0:
                o.hits[t] = h
            if MC.key(md) == "FAKEOUT" and h[0] > 0 and not SM.first_turn_spent(bt, fu, "FAKEOUT"):
                ft = ctx.mon[t]
                if not (ft.ability_on and A.has(ft, *NO_FLINCH)) and ft.held != "COVERTCLOAK":
                    o.flinch = t
                    o.flinch_v = FLINCH_BASE + FLINCH_DANGER * min(1.0, ctx.danger[t])
            out.append(o)
    elif aim in SPREAD_AIMS:
        o = _Opt(u, key=k)
        hit_ally = aim == "all" and a is not None
        tele = hit_ally and ctx.dmg.get((u, a, k)) == 0.0 and ctx.mon[a].ability_on \
            and A.has(ctx.mon[a], "TELEPATHY") and not A.breaks(fu)
        n = len(ctx.foes) + (1 if hit_ally and not tele else 0)
        m = 0.75 if n > 1 else 1.0
        for t in ctx.foes + ([a] if hit_ally else []):
            h = ctx.hit(u, t, k, m)
            if h[0] > 0:
                o.hits[t] = h
        out.append(o)
    elif aim == "random":
        o = _Opt(u, key=k)
        for t in ctx.foes:
            h = ctx.hit(u, t, k)
            if h[0] > 0:
                o.hits[t] = (h[0], h[1] / len(ctx.foes), h[2])
        out.append(o)
    else:
        # 카운터 · 미러코트(돌려주기) 같은 것 - 셈하기 어렵다. 할 것이 없을 때만.
        o = _Opt(u, key=k)
        o.bonus = 0.03
        out.append(o)
    for o in out:
        o.attack = True
        o.surv = surv
        o.fast = dict((t, ctx.first(u, pri, t, ctx.fpri[t])) for t in ctx.foes)
    return out


def _z_opts(ctx, u, k, md, pri, surv):
    """Z기술로 쓰는 것 (공격기만). 원래 기술이 광역기여도 고른 하나만 때린다."""
    bt, fu = ctx.bt, ctx.mon[u]
    out = []
    for t in ctx.foes:
        ft = ctx.mon[t]
        zc = ZM.convert(ctx.db.dex, fu.mon, fu._held, k, md, target_hp=ft.hp)
        if not zc or zc.get("status"):
            return []
        ctx.seat(u, t)
        keep = bt._zcur
        bt._zcur = (k, zc["move"])
        try:
            d = bt.estimate(fu, ft, k)
        finally:
            bt._zcur = keep
        if d <= 0:
            continue
        o = _Opt(u, key=k, target="foe%s" % t[1])
        o.z = True
        o.hits[t] = (d, 1.0, False)               # Z기술은 반드시 맞는다
        o.attack = True
        o.surv = surv
        o.bonus = -Z_COST
        o.fast = dict((x, ctx.first(u, pri, x, ctx.fpri[x])) for x in ctx.foes)
        out.append(o)
    return out


def _protect_value(ctx, u):
    f = ctx.mon[u]
    if f.cond.get("streak") or f.cond.get("lastMove") in SM.PROTECTS:
        return None                              # 두 턴 내리 안 쓴다
    inc = ctx.incoming[u]
    if inc < f.hp * 0.25:
        return 0.02                              # 막을 것이 없다
    v = PROTECT_W * _frac(inc, f) + PROTECT_KO * _p_dead(ctx, u)
    a = ctx.ally(u)
    if a is None or ctx.best_att.get(a, 0.0) < 0.12:
        v *= 0.5                                 # 막는 동안 대신 때려 줄 짝이 없다
    if _p_dead(ctx, u, 0) < 0.3:
        v *= 0.7                                 # 어차피 먼저 때린다 - 막는 값이 덜하다
    return v


def _speed_pairs(ctx):
    """(내가 느린 짝 수, 내가 빠른 짝 수, 순풍이면 뒤집히는 짝 수)."""
    slow = fast = flip = 0
    for m in ctx.mine:
        for f in ctx.foes:
            sm, sf = ctx.spe[m], ctx.spe[f]
            if sm < sf:
                slow += 1
                if sm * 2 > sf:
                    flip += 1
            elif sm > sf:
                fast += 1
    return slow, fast, flip


def _status_opts(ctx, u, k, md, aim, pri, surv):
    """변화기. 더블에서 따로 매기는 것 먼저, 나머지는 엔진의 1:1 셈(_status_score)을 줄여서."""
    db, bt = ctx.db, ctx.bt
    fu = ctx.mon[u]
    mk = MC.key(md) if k != B.STRUGGLE else k
    a = ctx.ally(u)
    o = _Opt(u, key=k)
    o.surv = surv
    if mk in SM.PROTECTS:
        v = _protect_value(ctx, u)
        if v is None:
            return []
        o.prot = True
        o.bonus = v
        return [o]
    if mk in CENTER:
        if a is None:
            return []
        p = ctx.mon[a]
        v = CENTER_W * _frac(ctx.incoming[a], p) + 0.2 * _p_dead(ctx, a)
        take = sum(ctx.fbest[(f, u)] for f in ctx.foes)
        if take >= fu.hp:
            v *= 0.3                             # 내가 다 받으면 쓰러진다
        if mk == "RAGEPOWDER" and any("GRASS" in ctx.mon[f].types() or A.has(ctx.mon[f], "OVERCOAT")
                                      or ctx.mon[f].held == "SAFETYGOGGLES" for f in ctx.foes):
            v *= 0.5
        o.center = v
        return [o]
    if mk == "HELPINGHAND":
        if a is None:
            return []
        o.help = True
        return [o]
    if mk in MINOR_ALLY:
        o.bonus = 0.01 if a is not None else 0.0
        if aim == "one":
            o.target = "ally" if a is not None else None
            if o.target is None:
                return []
        return [o]
    if mk == "TAILWIND":
        if db.field.side(ctx.side).get("tailwind") or ctx.tr:
            o.bonus = 0.0
        else:
            _slow, _fast, flip = _speed_pairs(ctx)
            o.bonus = (0.04 + 0.11 * flip) * surv
        return [o]
    if mk == "TRICKROOM":
        slow, fast, _flip = _speed_pairs(ctx)
        gain = (fast - slow) if ctx.tr else (slow - fast)        # 이미 트릭룸이면 걷어 내는 것
        o.bonus = max(0.0, 0.11 * gain) * surv
        return [o]
    if mk in GUARDS:
        v = 0.0
        for f in ctx.foes:
            dd = ctx.pref[f]
            if len(dd) > 1 or (mk == "QUICKGUARD" and ctx.fpri[f] > 0):
                v += sum(_frac(_mean([h]), ctx.mon[m]) for m, h in dd.items())
        v *= 0.7
        if fu.cond.get("streak"):
            v *= 0.5
        o.bonus = v
        return [o]
    # ---- 상태이상 · 그 밖: 대상마다 ----
    ail = md.get("ail")
    setup = md.get("statSelf") and not md.get("heal") and any(c > 0 for _s, c in (md.get("stat") or []))
    out = []
    targets = ctx.foes if aim == "one" else ctx.foes[:1]
    for t in targets:
        if (u, t, k) in ctx.whiff and A.aims_at_foe(md):
            continue                             # 숨은 상대보다 먼저 움직인다
        ft = ctx.mon[t]
        ctx.seat(u, t)
        best_d = max([ctx.dmg.get((u, t, x), 0.0) for x in ctx.moves[u]] or [0.0])
        g = bt._status_score(md, best_d, fu, ft)
        if g <= 0:
            continue
        dng = min(1.0, ctx.danger.get(t, 0.0))
        acc = (md.get("acc") or 100) / 100.0
        if aim == "one" and md.get("cat") == "status" and ail in AIL_VALUE:
            b0, b1 = AIL_VALUE[ail]
            v = (b0 + b1 * dng) * acc
        elif aim == "one" and md.get("cat") == "status" and ail == "burn":
            phys = ft.base.get("atk", 0) >= ft.base.get("spa", 0)
            v = (0.1 + (0.45 * dng if phys else 0.0)) * acc
        else:
            v = STATUS_W * g / float(ft.maxhp or 1)
            if setup:
                v = 0.0 if ctx.incoming[u] >= fu.hp * 0.6 else min(SETUP_CAP, v * SETUP_W)
        if aim == "one" and ft.hp < ft.maxhp * 0.3:
            v *= 0.4                             # 거의 쓰러졌다 - 때려서 끝내는 게 낫다
        x = _Opt(u, key=k, target=("foe%s" % t[1]) if aim == "one" else None)
        x.surv = surv
        x.bonus = v * surv
        out.append(x)
    if not out:
        o.bonus = 0.0
        if aim == "one":
            o.target = "foe%s" % ctx.foes[0][1]
        out.append(o)
    return out


def _stale_lock(ctx, u, keys_val):
    """구애 도구로 묶인 기술이 안 들어 손해를 보고 있나 - 묶이지 않았다면 낼 수 있었던 값과의 차이 (없으면 0)."""
    db, bt = ctx.db, ctx.bt
    f = ctx.mon[u]
    if not f.held or f.held not in H.CHOICE or H.choice_locked(f) is None:
        return 0.0
    best = 0.0
    for t in ctx.foes:
        ctx.seat(u, t)
        ft = ctx.mon[t]
        for k in f.moves:
            if f.pp.get(k, 0) > 0 and MC.attacks(bt.move_of(k)):
                best = max(best, _frac(MEAN * bt.estimate(f, ft, k), ft))
    return max(0.0, best - keys_val)


def _switch_opts(ctx, u, keys_val):
    """교체 - 지금 포켓몬이 크게 위태롭고 받아 줄 포켓몬이 있을 때 · 안 듣는 기술에 묶였을 때만 (드물다)."""
    db = ctx.db
    p = db.side(ctx.who)
    reserves = list(p.reserves(int(u[1])))           # 두 사람이 한 편이면 그 자리 주인의 남은 포켓몬만
    if not reserves or db._stuck(u):
        return []
    fu = ctx.mon[u]
    inc = ctx.incoming[u]
    stale = _stale_lock(ctx, u, keys_val)
    useless = keys_val < 0.05 or stale > 0.25
    if inc < fu.hp * 0.8 and not useless:
        return []
    if int(fu.cond.get("outTurns") or 0) < 1 and not useless:
        return []                                # 막 나왔다
    cur_take = _take(inc, fu)
    out = []
    for slot in reserves:
        r = p.team[slot]
        inc_r, off_r = _reserve_matchup(ctx, r, weights=u)
        new_take = _take(inc_r, r)
        if new_take >= 0.45 and not useless:
            continue
        v = SWITCH_W * (cur_take - new_take) + 0.15 * off_r - SWITCH_COST
        if useless:
            v = max(v, 0.1 + 0.4 * max(stale, 0.25 if keys_val < 0.05 else 0.0)
                    + 0.15 * off_r - 0.3 * new_take)
        o = _Opt(u, kind="switch", slot=slot)
        o.bonus = v
        out.append(o)
    return out


def _reserve_matchup(ctx, r, weights=None):
    """나와 있지 않은 포켓몬 r: (받을 평균 데미지, 줄 수 있는 가장 큰 몫). weights = 그 포켓몬이 설 자리 (위협 몫을 그 자리 것으로)."""
    db, bt = ctx.db, ctx.bt
    keep = (r.field, r.side_name)
    r.field, r.side_name = db.field, ctx.side         # 날씨 · 필드를 보게 (셈 동안만)
    try:
        inc = 0.0
        for f in ctx.foes:
            ff = ctx.mon[f]
            best = max([bt.estimate(ff, r, k) for k in ctx.moves[f] if MC.attacks(bt.move_of(k))] or [0.0])
            w = 1.0 if (weights is None or weights in ctx.pref.get(f, {})) else SECOND_W
            inc += MEAN * best * w
        off = 0.0
        rs = r.stat("spe") * (2 if db.field.side(ctx.side).get("tailwind") else 1)
        for t in ctx.foes:
            ft = ctx.mon[t]
            ts = ctx.spe.get(t) or ft.stat("spe")
            first = (rs < ts) if ctx.tr else (rs > ts)       # 먼저 때려 쓰러뜨리면 그 상대의 수가 사라진다
            for k in r.moves:
                md = bt.move_of(k)
                if r.pp.get(k, 0) <= 0 or not MC.attacks(md):
                    continue
                acc, multi = _move_info(md)
                d = bt.estimate(r, ft, k)
                h = (d / acc, acc, multi)
                ko = 0.3 + (REPLACE_FAST if first or (md.get("pri") or 0) > 0 else 0.0)
                off = max(off, _frac(_mean([h]), ft) + ko * _p_ko([h], ft))
        return inc, off
    finally:
        r.field, r.side_name = keep


def _options(ctx, u):
    db, bt = ctx.db, ctx.bt
    fu = ctx.mon[u]
    ctx.seat(u, db._facing(u))
    zkeys = bt.z_moves(ctx.side)
    out = []
    for k in ctx.moves[u]:
        md = bt.move_of(k)
        aim = db._aim(fu, k, md)
        pri = ctx.pri.get((u, k), 0)
        surv = _surv(ctx, u, pri)
        if MC.attacks(md):
            out += _attack_opts(ctx, u, k, md, aim, pri, surv)
            if k in zkeys:
                out += _z_opts(ctx, u, k, md, pri, surv)
        else:
            out += _status_opts(ctx, u, k, md, aim, pri, surv)
    best = max([_joint(ctx, o, None) for o in out] or [0.0])
    out += _switch_opts(ctx, u, best)
    if not out:                                   # 있을 수 없지만 - 첫 기술을 그냥
        k = ctx.moves[u][0]
        o = _Opt(u, key=k)
        if db._aim(fu, k, bt.move_of(k)) == "one":
            o.target = "foe%s" % ctx.foes[0][1]
        out.append(o)
    return out


# ---------------------------------------------------------------- 두 마리의 짝
def _joint(ctx, o1, o2):
    """두 수를 통째로 매긴다 (o2 = None 이면 혼자). 같이 둘 수 없는 짝이면 None."""
    if o2 is not None:
        if o1.kind == "switch" and o2.kind == "switch" and o1.slot == o2.slot:
            return None
        if o1.z and o2.z:
            return None
    pair = (o1,) if o2 is None else (o1, o2)
    per, slow = {}, {}
    v = 0.0
    flinched = None
    for o in pair:
        other = o2 if o is o1 else o1
        mult = 1.5 if (other is not None and other.help and o.attack) else 1.0
        surv = o.surv
        if other is not None and other.center > 0 and not o.prot:
            surv = 1.0                            # 짝이 끌어 준다
        for t, (r, p, m) in o.hits.items():
            if t[0] == ctx.who and other is not None and other.prot and other.pk == t:
                continue                          # 아군이 방어하고 있다 - 안 맞는다
            per.setdefault(t, []).append((r * mult, p * surv, m))
            if t in o.fast and not o.fast[t]:
                slow[t] = True
        v += o.bonus
        if o.center > 0 and other is not None and not other.prot and other.kind != "switch":
            v += o.center
        if o.help and (other is None or not other.attack):
            v -= 0.05                             # 도울 공격이 없다
        if o.flinch and o.flinch != flinched:
            flinched = o.flinch
            v += o.flinch_v * o.surv
    for t, hits in per.items():
        f = ctx.mon[t]
        if t[0] == ctx.who:
            # 아군: 상대들이 이번 턴에 줄 것 위에 내 광역기가 **더하는** 몫만 깎는다 - 상대에게 얻어맞아 체력이 얼마
            # 안 남은 아군을 내 지진이 마저 쓰러뜨리는 것까지 본다 (상대만 보면 '안 쓰러진다' 로 셌다)
            base = ctx.inc_hits.get(t) or []
            left = max(0.0, f.hp - _mean(base))
            gain = max(0.0, _p_ko(base + hits, f) - ctx.dead.get(t, 0.0))
            v -= ALLY_HIT * min(_mean(hits), left) / float(f.maxhp or 1) + ALLY_KO * gain
            continue
        pko = _p_ko(hits, f)
        v += ctx.fw[t] * _frac(_mean(hits), f)
        if pko > 0:
            v += pko * (ctx.ko[t] + (0.0 if slow.get(t) else FIRST_KO * min(1.0, ctx.danger[t])))
    return v


def _ranked(db, who, rng, k=1, meta=None):
    """어림 셈의 짝을 값 순서로 k 개: [(값, [pick ...]) ...]. 첫째가 어림 셈의 수 (_turn_picks).

    짝마다 rng 를 한 번씩 굴려 JITTER 를 얹는 차례 · 같은 값이면 앞의 짝 - 예전 _turn_picks 와 똑같이 고른다
    (SEARCH 를 끄면 한 글자도 안 다른 판이 나온다)."""
    ctx = _Ctx(db, who)
    if not ctx.mine or not ctx.foes:
        return []
    _read(ctx)
    # 짝이 대신 때려 줄 수 있나 (방어의 값) - 공격 몫만 먼저 본다
    for u in ctx.mine:
        best = 0.0
        for key in ctx.moves[u]:
            if MC.attacks(ctx.bt.move_of(key)):
                for t in ctx.foes:
                    best = max(best, _frac(MEAN * ctx.dmg.get((u, t, key), 0.0), ctx.mon[t]))
        ctx.best_att[u] = best
    opts = [_options(ctx, u) for u in ctx.mine]
    rows = []
    if len(opts) == 1:
        for o in opts[0]:
            rows.append((_joint(ctx, o, None) + rng.random() * JITTER, (o,)))
    else:
        for o1 in opts[0]:
            for o2 in opts[1]:
                v = _joint(ctx, o1, o2)
                if v is None:
                    continue
                rows.append((v + rng.random() * JITTER, (o1, o2)))
    if not rows:
        return []
    order = sorted(range(len(rows)), key=lambda i: -rows[i][0])      # 같은 값이면 앞의 짝 (안정 정렬)
    if meta is not None:
        meta["ctx"] = ctx
        meta["rows"] = [rows[i] for i in order]                     # 수읽기가 후보를 더 찾을 때 (_search)
    out = []
    for i in order[:max(1, k)]:
        v, combo = rows[i]
        out.append((v, _combo_picks(ctx, combo)))
        if meta is not None:
            meta.setdefault("combos", []).append(combo)
    return out


def _combo_picks(ctx, combo):
    picks = [o.pick() for o in combo]
    _gimmicks(ctx, combo, picks)
    return picks


def _turn_picks(db, who, rng):
    got = _ranked(db, who, rng, 1)
    return got[0][1] if got else None


def _gimmicks(ctx, chosen, picks):
    """메가진화 (될 때 바로) · 테라스탈 (엔진의 AI 셈이 이득이라 할 때). 편마다 한 턴에 하나씩."""
    db, bt = ctx.db, ctx.bt
    for o, p in zip(chosen, picks):
        if o.kind != "move":
            continue
        ctx.seat(o.pk, db._facing(o.pk))
        if bt.can_mega(ctx.side) is not None:
            p["mega"] = True
            break
    for o, p in zip(chosen, picks):
        if o.kind != "move" or p.get("mega") or o.prot:
            continue
        t = ("%s%s" % (db.other(ctx.who), o.target[3])) if o.target in ("foe0", "foe1") else None
        if t not in ctx.mon:
            t = db._facing(o.pk)
        ctx.seat(o.pk, t)
        if bt.can_tera(ctx.side) and bt._tera_worth(ctx.side):
            p["tera"] = True
            break


# ---------------------------------------------------------------- 교체 차례
def _switch_picks(db, who):
    """쓰러졌거나 물러난 자리에 낼 포켓몬: 지금 상대 둘에게 가장 잘 맞는 것 (줄 것 - 받을 것)."""
    p = db.side(who)
    ctx = _Ctx(db, who)
    if not ctx.foes:
        # 상대도 둘 다 비어 새로 고르는 중 - 상대 팀의 살아 있는 포켓몬을 상대로 본다
        o = db.side(db.other(who))
        for i in o.alive_slots():
            pk = "%s?%d" % (db.other(who), i)
            ctx.foes.append(pk)
            ctx.mon[pk] = o.team[i]
    for f in ctx.foes:
        ff = ctx.mon[f]
        ctx.moves[f] = [k for k in ff.moves if ff.pp.get(k, 0) > 0] or list(ff.moves)
    out, taken = [], set()
    for pos in p.need:
        left = [s for s in p.reserves(pos) if s not in taken]     # 두 사람이 한 편이면 그 자리 주인의 것만
        if not left:
            continue
        best, best_v = None, None
        for slot in left:
            r = p.team[slot]
            inc, off = _reserve_matchup(ctx, r)
            v = off - REPLACE_TAKE * _take(inc, r) + REPLACE_HP * r.hp / float(r.maxhp or 1)
            if best_v is None or v > best_v:
                best, best_v = slot, v
        taken.add(best)
        out.append({"pos": pos, "kind": "switch", "slot": best})
    return out


# ---------------------------------------------------------------- 형세 평가 (poke-engine 식)
# github.com/pmariglia/poke-engine (MIT) 의 src/genx/evaluate.rs 를 더블로 옮긴 것. 싱글 랭크 · 길드전의 _eval_pe
# (common/trainer_battle.py, WAR_PE_EVAL) 와 같은 값 · 같은 단위다 (그 값 / 100 = 체력 100% 한 마리가 1.0). 테라스탈 항목은
# 거기처럼 뺐다.
#   팀 전체      살아 있는 포켓몬마다 max(0, 체력 비율 + 상태이상 + 도구) + 살아 있음 + 깔린 것
#   나와 있는 것  대타출동 · 씨뿌리기 · 혼란 · 랭크 - **두 자리 다** (싱글은 한 마리)
#   편           벽 · 순풍 · 신비의부적 · 치유소원 (남은 턴마다)
# 더블에서 하나만 더한다: 트릭룸 (남은 턴마다 PE_TR, 나와 있는 둘의 스피드 합이 느린 편에). 순풍은 원래 식에 있는데
# 트릭룸은 없다 - 1:1 에서는 드물지만 더블에서는 판을 가르는 수이고, 굴려 보는 턴(SEARCH_DEPTH)이 짧아 5턴짜리 값을
# 사본이 다 못 본다. 크기는 순풍과 같게 뒀다.
PE_ALIVE = 0.30
PE_ITEM = 0.10
PE_SUB, PE_SEED, PE_CONFUSED = 0.75, -0.30, -0.20
PE_BOOST_W = {"atk": 0.30, "def": 0.15, "spa": 0.30, "spd": 0.15, "spe": 0.30}
PE_BOOST_MULT = {6: 3.3, 5: 3.15, 4: 3.0, 3: 2.5, 2: 2.0, 1: 1.0, 0: 0.0,
                 -1: -1.0, -2: -2.0, -3: -2.5, -4: -3.0, -5: -3.15, -6: -3.3}
PE_SIDE = {"reflect": 0.20, "lightscreen": 0.20, "auroraveil": 0.40, "safeguard": 0.05, "tailwind": 0.07,
           "healingwish": 0.30, "lunardance": 0.30}
PE_TR = 0.07
PE_WIN = 100.0          # 끝난 판: 이겼다 +100 · 졌다 -100 · 무승부 0


def _pe_n(v):
    """장 상태의 값 -> 수 (남은 턴 · 겹 수. 참/거짓이나 dict 면 0/1)."""
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    return 1.0 if v else 0.0


def _pe_status(dex, f):
    s = f.status
    if s == "burn":
        if A.has(f, "GUTS", "MARVELSCALE", "QUICKFEET"):
            return 0.50
        phys = sum(1 for k in f.moves if MC.attacks(dex.move(k) or {}) and (dex.move(k) or {}).get("cat") == "physical")
        v = -0.25 * phys
        return v / 2 if f.stat("spa", stages=False) > f.stat("atk", stages=False) else v
    if s == "freeze":
        return -0.40
    if s in ("sleep", "paralysis"):
        return -0.25
    if s == "poison":
        if A.has(f, "POISONHEAL"):
            return 0.15
        if A.has(f, "GUTS", "MARVELSCALE", "QUICKFEET", "TOXICBOOST", "MAGICGUARD"):
            return 0.10
        return -0.30 if f.cond.get("toxic") else -0.10
    return 0.0


def _pe_hazards(f, sd):
    """깔린 것이 이 포켓몬에게 매기는 값 - 겹 수에 비례, 상성은 안 본다 (poke-engine 그대로)."""
    if H.no_hazards(f):
        return 0.0
    v = 0.0
    ground = SM.grounded(f)
    if not A.has(f, "MAGICGUARD"):
        v -= 0.10 * _pe_n(sd.get("stealthrock"))
        if ground:
            v -= 0.07 * (_pe_n(sd.get("spikes")) + _pe_n(sd.get("toxicspikes")))
    if ground:
        v -= 0.25 * _pe_n(sd.get("stickyweb"))
    return v


def _pe_side(db, w):
    p = db.side(w)
    sd = db.field.side(D.SIDE[w])
    actives = [db.mon(w, pos) for pos in (0, 1)]
    v = 0.0
    for f in p.team:
        if not f.alive():
            continue
        x = f.hp / float(f.maxhp or 1) + _pe_status(db.dex, f) + (PE_ITEM if f._held else 0.0)
        v += max(0.0, x) + PE_ALIVE + _pe_hazards(f, sd)
        if any(f is a for a in actives):
            if f.cond.get("sub"):
                v += PE_SUB
            if f.seeded:
                v += PE_SEED
            if f.cond.get("confused"):
                v += PE_CONFUSED
            v += sum(wt * PE_BOOST_MULT[max(-6, min(6, int(f.stages.get(k, 0))))] for k, wt in PE_BOOST_W.items())
    return v + sum(wt * _pe_n(sd.get(k)) for k, wt in PE_SIDE.items())


def _pe_speed(db, w):
    return sum(db._speed("%s%d" % (w, pos)) for pos in (0, 1) if db._live("%s%d" % (w, pos)))


def _eval_pe(db, who):
    """판을 who 쪽에서 본 값 (poke-engine 식 + 트릭룸). 클수록 who 에게 좋다."""
    o = db.other(who)
    if db.over:
        return 0.0 if db.result == "draw" else (PE_WIN if db.result == who else -PE_WIN)
    v = _pe_side(db, who) - _pe_side(db, o)
    tr = _pe_n(db.field.rooms.get("trickroom"))
    if tr:
        mine, theirs = _pe_speed(db, who), _pe_speed(db, o)
        if mine != theirs:
            v += PE_TR * tr * (1.0 if mine < theirs else -1.0)
    return v


# ---------------------------------------------------------------- 수읽기 (사본에서 굴려 본다)
# 싱글 랭크 · 길드전 AI (trainer_battle._war_search · _war_pick, party_battle 의 WAR_MATCH_BUDGET) 와 같은 틀을 더블로:
#   내 후보   어림 셈(_ranked)의 짝 가운데 위의 SEARCH_K 개 (첫째가 어림 셈의 수). 후보가 다 '확실한 KO' 를 놓치면
#            그것을 쓰러뜨리는 다음 짝 하나를 더한다.
#   상대의 수 상대 쪽 어림 셈의 첫째 (무게 0.65) 와 엔진의 auto_choice - 가장 센 기술을 가장 아픈 상대에게 (0.35).
#            싱글의 WAR_REPLY ('가장 아픈 기술' · 둘째 · 교체) 와 같은 생각 - 사람이 할 법한 수 몇 개.
#   굴리기   후보 x 상대의 수 x 시드(SEARCH_SEEDS)마다 판을 떠서(dump -> json -> load) 그 턴을 돌리고, 양쪽 다 어림
#            셈으로 SEARCH_DEPTH 턴 더 둔 뒤(교체 차례도 어림 셈) _eval_pe 로 잰다. 시드는 후보끼리 같다 (같은 운으로 견준다).
#   점수     (1 - RISK) x 평균 + RISK x 최악 + (어림 셈의 수면 PRIOR) - 체감 감점 (_feel_pen: 효과 없는 공격 · 헛수 ·
#            아군을 크게 때리는데 아무도 못 쓰러뜨리는 광역기 · 확실한 KO 를 놓침 - 싱글의 WAR_NOEFFECT_PEN ·
#            WAR_WASTE_PEN · _secure_ko 와 같은 크기 0.3). 가장 높은 후보.
#   교체 차례 남은 포켓몬을 놓는 경우마다 같은 식으로 굴린다 (SEARCH_SWITCH - 싱글의 _war_pick).
# 판마다 사본 수(MATCH_SIMS)와 셈 시간(MATCH_BUDGET) 상한이 있다 - 쪽마다 절반. 다 쓰면 남은 수는 어림 셈 그대로 둔다.
# 한 수의 시간 상한(TURN_CAP)을 넘으면 그때까지 본 후보 중에서 고른다 (어림 셈의 수는 늘 먼저 본다). 셈 안에서 무엇이
# 터져도 그 수는 어림 셈이다. 끄면(SEARCH = False) 예전 AI (어림 셈) 와 한 글자도 안 다른 판이 나온다.
# 사본 수로 세는 상한은 기계와 상관없이 같은 판을 낸다. **시간 상한에 걸리면 그 수부터 기계마다 달라질 수 있다** -
# 싱글 랭크와 같은 사정이고, 로그를 저장해 재생하므로 괜찮다 (이 맥에서는 안 걸린다 - 아래 잰 값).
#
# 잰 값 (2026-11-30, 이 맥 - tools/double_ai_eval.py · tools/double_ai_bench.py, 팀은 쪽을 바꿔 두 번씩):
#   수읽기 대 어림 셈     관장 팀 800판 55.2% (95% 구간 53.2~57.3) · 검사 팀 400판 58.5% (54.9~62.1)
#   멍청해 보이는 수      판 100개당 21.6 대 36.0 (관장) · 23.0 대 36.5 (검사) - 아군을 때리는 광역기 · 확실한 KO 놓침 ...
#   auto_choice 상대      수읽기 68.0% · 60.9% / 어림 셈 65.2% · 60.5% (검사 · 관장 팀 400판씩 - 차이는 오차 안)
#   한 판 시간 (양쪽 셈)  관장 팀 중앙값 0.72초 · p95 1.09 · 최대 1.72 / 검사 팀 0.91 · 1.45 · 2.90 (어림 셈만은 0.02초)
#                         3배 느린 기계인 셈(--slow 3): 2.10 · 3.15 · 4.20 / 2.76 · 4.15 · 4.59 (셈 상한에 몇 번 걸린다)
#   더 본 것 (관장 팀 400판): 굴리는 턴 0 · 1 · 2 = 51.7 · 53.9 · 56.4%, 후보 3 -> 5 -> 8 은 오르지만 시간이 늘어 5 ·
#   시드 1 로 (시드 2 는 +1%p 에 시간 두 배). 체감 감점을 끄면 승률은 같고(오차 안) 멍청한 수만 20.0 -> 27.0 으로 는다.
#   두 사람씩 8:8 (12/1, 검사 팀 12판 · 한 프로세스): 한 판 중앙값 3.05초 · 최대 4.00 (판이 길어 셈 상한 MATCH_BUDGET 에
#   걸리는 판이 있다 - 그 뒤 수는 어림 셈이라 판 시간은 상한 + 0.05초쯤에서 멈춘다. 어림 셈만은 0.05초) · 13턴 · 최대 21턴.
SEARCH = True
SEARCH_K = 5            # 내 후보 짝 수
SEARCH_R = 2            # 상대의 수 (짝) 수
SEARCH_REPLY = (0.65, 0.35)
SEARCH_GREEDY = True    # 상대의 둘째 수를 auto_choice (가장 센 기술) 로
SEARCH_SEEDS = 1
SEARCH_DEPTH = 2        # 그 턴 뒤 양쪽 다 어림 셈으로 더 두는 턴
SEARCH_RISK = 0.35      # 싱글의 WAR2_RISK
SEARCH_PRIOR = 0.3      # 싱글의 WAR2_PRIOR - 셈이 이만큼 넘게 나아야 어림 셈의 수를 뒤집는다
SEARCH_GAP = 9.0        # 어림 셈의 첫째가 둘째보다 이만큼 넘게 높으면 굴리지 않는다 (끄려면 크게)
MATCH_SIMS = 700        # 판 하나에 굴리는 사본 수 상한 (양쪽 합 - 쪽마다 절반)
MATCH_BUDGET = 4.0      # 판 하나에 셈에 쓰는 시간 상한 (초, 양쪽 합 - 쪽마다 절반)
TURN_CAP = 0.35         # 한 수에 셈에 쓰는 시간 상한 (초)
ROLLOUT = "plain"       # 사본에서 더 굴리는 턴의 수: plain = 어림 셈 · auto = 엔진의 대신 고르기


class Budget(object):
    """한 쪽의 한 판 셈 상한 (simulate 가 쪽마다 만든다 - 판 상한의 절반씩, 한쪽이 다른 쪽 몫을 못 먹게).
    사본 수 · 시간 둘 다 본다."""

    def __init__(self, sims=None, secs=None):
        self.sims = MATCH_SIMS // 2 if sims is None else sims
        self.secs = MATCH_BUDGET / 2.0 if secs is None else secs
        self.used = 0
        self.spent = 0.0

    def out(self):
        return self.used >= self.sims or self.spent >= self.secs


def _quiet_picks(db, who, rng):
    """사본 안의 수 - 어림 셈 그대로 (검사 · 대신 고르기 없이, 엔진이 거절하면 부르는 쪽이 대신 고르기로).
    ROLLOUT = "auto" 면 엔진의 대신 고르기 (싸지만 서툴다 - 실험용)."""
    if db.phase() == "switch":
        return _switch_picks(db, who)
    if ROLLOUT == "auto":
        return db.auto_choice(who)[1]
    return _turn_picks(db, who, rng) or db.auto_choice(who)[1]


def _put(db, who, picks):
    try:
        db.choose(who, "picks", picks)
    except ValueError:
        try:
            db.choose(who, "picks", db.auto_choice(who)[1])
        except ValueError:
            pass                                   # 안 고른 채 두면 resolve 가 대신 고른다


def _roll(db, who, mine, theirs, seed, depth):
    """판(사본)에서 이번 턴을 mine / theirs 로 돌리고 depth 턴 더 굴려 who 쪽 값."""
    o = db.other(who)
    db.rng.seed(seed)
    rng = random.Random(seed ^ 0x5DEECE66D)
    _put(db, who, mine)
    if theirs is not None and db.can_act(o):
        _put(db, o, theirs)
    db.resolve()
    left, guard = depth, 0
    while not db.over and guard < 4 * depth + 6:
        guard += 1
        if db.phase() != "switch":
            if left <= 0:
                break
            left -= 1
        for w in ("a", "b"):
            if db.can_act(w):
                _put(db, w, _quiet_picks(db, w, rng))
                db._seat(*db._default_pair())
        db.resolve()
    return _eval_pe(db, who)


SEARCH_NOEFFECT_PEN = 0.3   # 고른 대상에게 아무것도 안 들어가는 공격 (싱글의 WAR_NOEFFECT_PEN)
SEARCH_WASTE_PEN = 0.3      # 지금 쓰면 아무 일도 없는 변화기 (싱글의 WAR_WASTE_PEN)
SEARCH_ALLY_PEN = 0.3       # 아군에게 15% 넘게 들어가는데 상대를 하나도 못 쓰러뜨리는 광역기 (더블 - 체감)
SEARCH_SECURE_PEN = 0.3     # 확실한 KO 를 두고 안 쓰러뜨리는 짝 (싱글의 _secure_ko 를 감점으로)
SECURE_P = 0.95             # 확실한 KO: 혼자 먼저 움직여 이만큼 넘게 쓰러뜨린다 · 그 상대의 위협이 SECURE_DANGER 넘게
SECURE_DANGER = 0.3


def _secure_targets(ctx):
    """확실히 쓰러뜨릴 수 있는 위협적인 상대 - 내 포켓몬 하나가 그 상대보다 먼저 움직여 혼자 SECURE_P 넘게."""
    out = []
    for u in ctx.mine:
        for k in ctx.moves[u]:
            md = ctx.bt.move_of(k)
            if not MC.attacks(md) or ctx.db._aim(ctx.mon[u], k, md) != "one":
                continue
            pri = ctx.pri.get((u, k), 0)
            for t in ctx.foes:
                if t in out or ctx.danger.get(t, 0) < SECURE_DANGER or not ctx.first(u, pri, t, ctx.fpri[t]):
                    continue
                if _p_ko([ctx.hit(u, t, k)], ctx.mon[t]) >= SECURE_P:
                    out.append(t)
    return out


def _combo_ko(ctx, combo):
    hits = {}
    for o in combo:
        for t, h in o.hits.items():
            if t[0] != ctx.who:
                hits.setdefault(t, []).append(h)
    return dict((t, _p_ko(hits.get(t, []), ctx.mon[t])) for t in ctx.foes)


def _misses(ctx, combo, secure):
    """확실한 KO 를 놓치는 짝인가 - 그 상대들을 절반도 못 쓰러뜨리고, 다른 상대도 90% 넘게 못 쓰러뜨린다."""
    if not secure:
        return False
    pko = _combo_ko(ctx, combo)
    return not any(v >= 0.9 for v in pko.values()) and all(pko[t] < 0.5 for t in secure)


def _feel_pen(ctx, combo, secure):
    """사람이 보면 '아 멍청하네' 할 짝의 감점 (싱글 _war_search 의 헛수 · 무효 감점과 같은 크기 - 비슷할 때 뒤로 민다)."""
    pen = 0.0
    for o in combo:
        if o.kind != "move" or not o.key or o.key == B.STRUGGLE:
            continue
        other = next((x for x in combo if x is not o), None)
        if o.attack:
            foe = dict((t, h) for t, h in o.hits.items() if t[0] != ctx.who)
            aim = "one" if o.z else ctx.db._aim(ctx.mon[o.pk], o.key, ctx.bt.move_of(o.key))
            if not foe and aim in ("one",) + SPREAD_AIMS:
                pen += SEARCH_NOEFFECT_PEN
            for t, h in o.hits.items():
                if t[0] != ctx.who or (other is not None and other.prot and other.pk == t):
                    continue
                f = ctx.mon[t]
                if _mean([h]) >= 0.15 * f.maxhp and all(_p_ko([fh], ctx.mon[ft]) <= 0 for ft, fh in foe.items()):
                    pen += SEARCH_ALLY_PEN
        elif not o.prot and not o.help and o.center <= 0 and o.bonus <= 0 and MC.key(ctx.bt.move_of(o.key)) not in MINOR_ALLY:
            pen += SEARCH_WASTE_PEN
    if _misses(ctx, combo, secure):
        pen += SEARCH_SECURE_PEN
    return pen


def _valid(db, who, picks):
    try:
        db._check_picks(who, [dict(x) for x in picks])
        return True
    except ValueError:
        return False
    finally:
        db._seat(*db._default_pair())


def _search(db, who, rng, budget):
    """(고른 짝, 셈했나). 어림 셈의 후보를 사본에서 굴려 본다 (위 설명)."""
    t0 = time.time()
    meta = {}
    ranked = _ranked(db, who, rng, SEARCH_K, meta=meta)
    if not ranked:
        return None, False
    ctx = meta["ctx"]
    secure = _secure_targets(ctx)
    cands = list(zip(ranked, meta["combos"]))
    if secure and all(_misses(ctx, c, secure) for _r, c in cands):
        # 후보가 다 확실한 KO 를 놓치면, 어림 셈의 순서에서 그것을 쓰러뜨리는 첫 짝을 후보에 더한다
        for v, combo in meta["rows"][len(cands):]:
            if not _misses(ctx, combo, secure):
                cands.append(((v, _combo_picks(ctx, combo)), combo))
                break
    mine = [(v, p, _feel_pen(ctx, c, secure)) for (v, p), c in cands if _valid(db, who, p)]
    if not mine:
        return None, False
    plain = mine[0][1]
    if len(mine) == 1 or mine[0][0] - mine[1][0] > SEARCH_GAP or budget.out():
        return plain, False
    o = db.other(who)
    theirs = []
    if db.can_act(o):
        theirs = [p for _v, p in _ranked(db, o, random.Random(rng.randrange(1 << 30)), SEARCH_R) if _valid(db, o, p)]
        if SEARCH_GREEDY and theirs:
            # 둘째 수는 '가장 센 기술을 가장 아픈 상대에게' (엔진의 auto_choice) - 사람이 흔히 두는 수 (싱글 WAR_REPLY 의
            # '가장 아픈 기술' 몫). 어림 셈의 첫째와 같으면 어림 셈의 둘째 그대로
            greedy = db.auto_choice(o)[1]
            db._seat(*db._default_pair())
            if greedy != theirs[0] and _valid(db, o, greedy):
                theirs = [theirs[0], greedy] + theirs[2:]
    if not theirs:
        theirs = [None]
    w = list(SEARCH_REPLY[:len(theirs)]) + [SEARCH_REPLY[-1]] * max(0, len(theirs) - len(SEARCH_REPLY))
    blob = json.dumps(db.dump())
    seeds = [[rng.randrange(1 << 30) for _s in range(SEARCH_SEEDS)] for _r in theirs]
    best, best_sc, seen = None, None, 0
    for ci, (_hv, picks, pen) in enumerate(mine):
        if ci > 0 and (budget.out() or time.time() - t0 > TURN_CAP):
            STATS["cut"] += 1
            break
        vals = []
        for wt, rep, ss in zip(w, theirs, seeds):
            for sd in ss:
                sim = D.DoubleBattle.load(db.dex, json.loads(blob))
                try:
                    vals.append((wt, _roll(sim, who, picks, rep, sd, SEARCH_DEPTH)))
                except Exception:                          # noqa: BLE001 - 그 사본은 셈에서 뺀다
                    if STRICT:
                        raise
                    STATS["sim_error"] += 1
                budget.used += 1
                STATS["sims"] += 1
        if not vals:
            continue
        seen += 1
        mean = sum(a * v for a, v in vals) / sum(a for a, _v in vals)
        sc = (1 - SEARCH_RISK) * mean + SEARCH_RISK * min(v for _a, v in vals) + rng.random() * 0.01
        if ci == 0:
            sc += SEARCH_PRIOR
        sc -= pen
        if best_sc is None or sc > best_sc:
            best, best_sc = picks, sc
    budget.spent += time.time() - t0
    return (best or plain), seen > 0


SEARCH_SWITCH = True        # 교체 차례(쓰러진 자리 · 유턴)의 고르기도 사본에서 굴려 본다 (싱글의 _war_pick)
SWITCH_SEEDS = 2


def _search_switch(db, who, rng, budget):
    """(낼 포켓몬, 셈했나) - 남은 포켓몬을 자리에 놓는 경우마다 사본에서 내보내고 굴려 본다. 상대도 고르는 중이면
    상대는 어림 셈의 고르기로 (싱글 _war_pick 과 같은 틀)."""
    t0 = time.time()
    p = db.side(who)
    plain = _switch_picks(db, who)
    need = list(p.need)
    # 자리마다 낼 수 있는 것(두 사람이 한 편이면 그 자리 주인의 것)의 짝 - 한 사람 편이면 예전 permutations 와 같은 차례다
    pools = [sorted(p.reserves(pos)) for pos in need]
    cands = [[{"pos": pos, "kind": "switch", "slot": s} for pos, s in zip(need, combo)]
             for combo in itertools.product(*pools) if len(set(combo)) == len(combo)]
    if len(cands) <= 1 or budget.out():
        return plain, False
    o = db.other(who)
    reply = _switch_picks(db, o) if db.can_act(o) else None
    db._seat(*db._default_pair())
    blob = json.dumps(db.dump())
    seeds = [rng.randrange(1 << 30) for _s in range(SWITCH_SEEDS)]
    cands.sort(key=lambda c: c != plain)                # 어림 셈의 고르기부터
    best, best_sc = None, None
    for ci, c in enumerate(cands):
        if ci > 0 and (budget.out() or time.time() - t0 > TURN_CAP):
            STATS["cut"] += 1
            break
        vals = []
        for sd in seeds:
            sim = D.DoubleBattle.load(db.dex, json.loads(blob))
            try:
                vals.append(_roll(sim, who, c, reply, sd, SEARCH_DEPTH))
            except Exception:                              # noqa: BLE001
                if STRICT:
                    raise
                STATS["sim_error"] += 1
            budget.used += 1
            STATS["sims"] += 1
        if not vals:
            continue
        sc = (1 - SEARCH_RISK) * sum(vals) / len(vals) + SEARCH_RISK * min(vals) + rng.random() * 0.01
        if c == plain:
            sc += SEARCH_PRIOR
        if best_sc is None or sc > best_sc:
            best, best_sc = c, sc
    budget.spent += time.time() - t0
    return (best or plain), best is not None


# ---------------------------------------------------------------- 입구
def choose(db, who, rng=None, search=None, budget=None):
    """그 사람(who = "a" / "b")이 지금 보낼 것 ([pick ...]). 엔진의 choose(who, "picks", ...) 가 늘 받는다.

    rng: AI 의 난수 (거의 같은 수 사이 · 사본의 시드). 안 주면 고정된 것.
    search: 수읽기를 하나 (None 이면 SEARCH). budget: 판의 셈 상한 (Budget, 없으면 이 수만의 상한).
    """
    if db.over or not db.can_act(who):
        return []
    rng = rng or random.Random(0)
    STATS["choices"] += 1
    picks = None
    try:
        on = SEARCH if search is None else search
        if db.phase() == "switch":
            picks = None
            if on and SEARCH_SWITCH:
                try:
                    picks, did = _search_switch(db, who, rng, budget or Budget())
                    STATS["searched" if did else "plain"] += 1
                except Exception:                          # noqa: BLE001 - 셈이 터지면 어림 셈의 고르기
                    if STRICT:
                        raise
                    STATS["search_error"] += 1
                    picks = None
            if picks is None:
                picks = _switch_picks(db, who)
            db._check_switches(who, [dict(x) for x in picks])
        elif on:
            try:
                picks, did = _search(db, who, rng, budget or Budget())
                STATS["searched" if did else "plain"] += 1
            except Exception:                              # noqa: BLE001 - 셈이 터지면 그 수는 어림 셈
                if STRICT:
                    raise
                STATS["search_error"] += 1
                picks = None
            if picks is None:
                picks = _turn_picks(db, who, rng)
            db._check_picks(who, [dict(x) for x in picks or []])
        else:
            picks = _turn_picks(db, who, rng)
            db._check_picks(who, [dict(x) for x in picks or []])
    except ValueError:
        if STRICT:
            raise
        STATS["fallback"] += 1
        picks = None
    except Exception:                                      # noqa: BLE001 - 서버가 터지면 안 된다
        if STRICT:
            raise
        STATS["error"] += 1
        picks = None
    finally:
        try:
            db.bt._zcur = None
        except Exception:                                  # noqa: BLE001
            pass
        db._seat(*db._default_pair())
    if picks is None:
        picks = db.auto_choice(who)[1]
    return picks


def _multi(mons):
    """두 사람이 한 편인 팀 ([첫 사람의 포켓몬, 둘째 사람의 포켓몬]) 인가 - 한 사람 팀은 포켓몬(dict)의 목록이다."""
    return isinstance(mons, (list, tuple)) and len(mons) > 0 and isinstance(mons[0], (list, tuple))


def _side_arg(uid, name, mons):
    """DoubleBattle 에 넘길 한 편. 두 사람이 한 편이면 이름도 둘 (("A", "P"))."""
    if not _multi(mons):
        return (uid, name, mons)
    two = list(name) if isinstance(name, (list, tuple)) else [name, "%s2" % name]
    return [(uid, two[0], mons[0]), (uid + 2, two[1] if len(two) > 1 else "?", mons[1])]


def simulate(dex, a_mons, b_mons, seed=None, keystone=None, zring=None, tera_orb=None, max_turns=MAX_TURNS,
             names=("A", "B"), search=None):
    """랭크 더블 한 판을 끝까지 돈다 (양쪽 다 이 AI). mon 은 이미 레벨을 맞춘 것 (편마다 넷, 앞의 둘이 먼저 나간다).

    keystone · zring · tera_orb = {"me": a 가 가졌나, "foe": b 가 가졌나} (party_battle.simulate 와 같은 꼴).
    search: 수읽기를 하나 (None 이면 SEARCH - 서버는 안 넘긴다).
    돌려주는 것: {"winner": "me"|"foe"|"draw", "turns", "events", "left": {"me", "foe"}, "seed"}.
    일 목록은 **a 시점** (who me/foe, 자리 a0..b1 - DoubleBattle 이 내는 그대로). 맨 앞에 teams, 맨 끝에 match.

    **두 사람이 한 편** (2:2 랭크, 12/1): a_mons = [A 의 포켓몬, P 의 포켓몬], b_mons = [B1 의 것, B2 의 것],
    names = (("A", "P"), ("B1", "B2")), keystone 들은 {"me": [A, P], "foe": [B1, B2]}. 자리마다 그 주인의 포켓몬만 내고
    (DoubleBattle 맨 위 설명), 고르기는 편마다 이 AI 하나가 두 자리를 함께 정한다. teams 에 trainers
    ({"me": [{"name", "slots"}, …], "foe": […]}) 가 붙고, left 는 편 전체의 남은 마릿수다.
    """
    seed = random.randrange(1 << 30) if seed is None else int(seed)
    multi = _multi(a_mons) or _multi(b_mons)
    # names = (a, b) 트레이너 이름 - 저장되는 글('○○ 님이 이겼다!')에 들어간다 (서버가 진짜 닉네임을 준다, 검토 11/30)
    if multi:
        db = D.DoubleBattle(dex, _side_arg(1, names[0], a_mons), _side_arg(2, names[1], b_mons),
                            rng=random.Random(seed), max_turns=max_turns)
        db.set_gimmicks(keystone, zring, tera_orb)
    else:
        db = D.DoubleBattle(dex, (1, names[0], a_mons), (2, names[1], b_mons), rng=random.Random(seed),
                            max_turns=max_turns)
        db.keystone["me"] = bool((keystone or {}).get("me"))
        db.keystone["foe"] = bool((keystone or {}).get("foe"))
        db.zring = {"me": bool((zring or {}).get("me")), "foe": bool((zring or {}).get("foe"))}
        db.bt.zring = db.zring
        db.tera_orb = {"me": bool((tera_orb or {}).get("me")), "foe": bool((tera_orb or {}).get("foe"))}
        db.bt.tera_orb = db.tera_orb
    ai_rng = random.Random(seed * 2 + 1)          # 판정의 난수와 따로 (셈이 바뀌어도 판정 쪽 순서는 그대로)
    budget = {"a": Budget(), "b": Budget()}        # 이 판의 셈 상한 (쪽마다 절반)
    events = [{"t": "teams", "me": [PB._side_view(f) for f in db.a.team],
               "foe": [PB._side_view(f) for f in db.b.team]}]
    if multi:
        events[0]["trainers"] = {"me": db.trainer_list("a"), "foe": db.trainer_list("b")}
    events += db.start()
    steps = 0
    cap = int(max_turns) * 8 + 40                  # 안전장치 - 교체 차례는 턴을 안 늘린다
    while not db.over and steps < cap:
        steps += 1
        for who in ("a", "b"):
            if not db.can_act(who):
                continue
            picks = choose(db, who, ai_rng, search=search, budget=budget[who])
            try:
                db.choose(who, "picks", picks)
            except ValueError:
                try:
                    db.choose(who, "picks", db.auto_choice(who)[1])
                except ValueError:
                    pass                           # 안 고른 채 두면 resolve 가 대신 고른다
        events += db.resolve()
    if not db.over:
        ev = []
        db._by_headcount(ev)                       # 엔진의 턴 상한 판정과 같은 것
        events += ev
    winner = {"a": "me", "b": "foe"}.get(db.result, "draw")
    events.append({"t": "match", "winner": winner, "turns": db.turn})
    return {"winner": winner, "turns": db.turn, "events": events,
            "left": {"me": db.left("a"), "foe": db.left("b")}, "seed": seed}
