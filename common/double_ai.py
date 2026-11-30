# -*- coding: utf-8 -*-
"""랭크 더블배틀 AI (2026-11-30) — 랜덤(랭크) 2:2 를 **AI 대 AI 로 한 번에** 계산한다.

싱글 랭크(party_battle.simulate)와 같은 틀이다. 매칭 순간 서버가 판 전체를 돌려 일 목록을 저장하고, 양쪽 앱은
그것을 재생한다. 판정은 더블 엔진(double_battle.DoubleBattle) 그대로이고, 여기서 정하는 것은 '무엇을 고르느냐' 뿐이다.

**같은 팀 · 같은 시드면 같은 로그**다 (한 글자도 안 다르다). 난수는 판의 rng 와 AI 의 rng (둘 다 시드에서 나온다)만
쓴다 - 시간 · 전역 random 을 안 쓴다. 셈이 싸서(수읽기 없이 어림만 한다) 시간 상한(party_battle 의 WAR_MATCH_BUDGET)도
없다. 시간에 따라 수가 바뀌지 않으니 기계가 느려도 같은 판이 나온다.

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
  · 잰 값 (2026-11-30, 이 맥): 챔피언급 4:4 Lv.50 100판 한 판 중앙값 0.020초 · p95 0.030초 · 최대 0.045초
    (tools/double_ai_bench.py - 싱글 랭크는 0.8초). 엔진의 대신 고르기(auto_choice)와 같은 팀으로 쪽을 바꿔 붙여
    승률 67% (test_double_ai 의 200판) · 60% (관장 팀 300판). 무게(아래 상수)는 여럿 바꿔 봐도 1~2%p 안에서
    흔들려 손대지 않았다 - 판정을 가르는 것은 쓰러뜨릴 확률 셈(_p_ko)과 교체 차례의 고르기다.
"""
import random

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
MAX_TURNS = 60

STRICT = False          # 검사에서만 켠다: AI 안의 오류를 삼키지 않고 터뜨린다
STATS = {"choices": 0, "fallback": 0, "error": 0}     # 대신 고르기로 둔 횟수 (검사 · 벤치가 본다)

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
    reserves = list(p.reserves())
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


def _turn_picks(db, who, rng):
    ctx = _Ctx(db, who)
    if not ctx.mine or not ctx.foes:
        return None
    _read(ctx)
    # 짝이 대신 때려 줄 수 있나 (방어의 값) - 공격 몫만 먼저 본다
    for u in ctx.mine:
        best = 0.0
        for k in ctx.moves[u]:
            if MC.attacks(ctx.bt.move_of(k)):
                for t in ctx.foes:
                    best = max(best, _frac(MEAN * ctx.dmg.get((u, t, k), 0.0), ctx.mon[t]))
        ctx.best_att[u] = best
    opts = [_options(ctx, u) for u in ctx.mine]
    best, best_v = None, None
    if len(opts) == 1:
        for o in opts[0]:
            v = _joint(ctx, o, None) + rng.random() * JITTER
            if best_v is None or v > best_v:
                best, best_v = (o,), v
    else:
        for o1 in opts[0]:
            for o2 in opts[1]:
                v = _joint(ctx, o1, o2)
                if v is None:
                    continue
                v += rng.random() * JITTER
                if best_v is None or v > best_v:
                    best, best_v = (o1, o2), v
    picks = [o.pick() for o in best]
    _gimmicks(ctx, best, picks)
    return picks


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
    left = list(p.reserves())
    out = []
    for pos in p.need:
        if not left:
            break
        best, best_v = None, None
        for slot in left:
            r = p.team[slot]
            inc, off = _reserve_matchup(ctx, r)
            v = off - REPLACE_TAKE * _take(inc, r) + REPLACE_HP * r.hp / float(r.maxhp or 1)
            if best_v is None or v > best_v:
                best, best_v = slot, v
        left.remove(best)
        out.append({"pos": pos, "kind": "switch", "slot": best})
    return out


# ---------------------------------------------------------------- 입구
def choose(db, who, rng=None):
    """그 사람(who = "a" / "b")이 지금 보낼 것 ([pick ...]). 엔진의 choose(who, "picks", ...) 가 늘 받는다.

    rng: AI 의 난수 (거의 같은 수 사이에서만 쓴다). 안 주면 고정된 것.
    """
    if db.over or not db.can_act(who):
        return []
    rng = rng or random.Random(0)
    STATS["choices"] += 1
    picks = None
    try:
        if db.phase() == "switch":
            picks = _switch_picks(db, who)
            db._check_switches(who, [dict(x) for x in picks])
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


def simulate(dex, a_mons, b_mons, seed=None, keystone=None, zring=None, tera_orb=None, max_turns=MAX_TURNS,
             names=("A", "B")):
    """랭크 더블 한 판을 끝까지 돈다 (양쪽 다 이 AI). mon 은 이미 레벨을 맞춘 것 (편마다 넷, 앞의 둘이 먼저 나간다).

    keystone · zring · tera_orb = {"me": a 가 가졌나, "foe": b 가 가졌나} (party_battle.simulate 와 같은 꼴).
    돌려주는 것: {"winner": "me"|"foe"|"draw", "turns", "events", "left": {"me", "foe"}, "seed"}.
    일 목록은 **a 시점** (who me/foe, 자리 a0..b1 - DoubleBattle 이 내는 그대로). 맨 앞에 teams, 맨 끝에 match.
    """
    seed = random.randrange(1 << 30) if seed is None else int(seed)
    # names = (a, b) 트레이너 이름 - 저장되는 글('○○ 님이 이겼다!')에 들어간다 (서버가 진짜 닉네임을 준다, 검토 11/30)
    db = D.DoubleBattle(dex, (1, names[0], a_mons), (2, names[1], b_mons), rng=random.Random(seed), max_turns=max_turns)
    db.keystone["me"] = bool((keystone or {}).get("me"))
    db.keystone["foe"] = bool((keystone or {}).get("foe"))
    db.zring = {"me": bool((zring or {}).get("me")), "foe": bool((zring or {}).get("foe"))}
    db.bt.zring = db.zring
    db.tera_orb = {"me": bool((tera_orb or {}).get("me")), "foe": bool((tera_orb or {}).get("foe"))}
    db.bt.tera_orb = db.tera_orb
    ai_rng = random.Random(seed * 2 + 1)          # 판정의 난수와 따로 (셈이 바뀌어도 판정 쪽 순서는 그대로)
    events = [{"t": "teams", "me": [PB._side_view(f) for f in db.a.team],
               "foe": [PB._side_view(f) for f in db.b.team]}]
    events += db.start()
    steps = 0
    cap = int(max_turns) * 8 + 40                  # 안전장치 - 교체 차례는 턴을 안 늘린다
    while not db.over and steps < cap:
        steps += 1
        for who in ("a", "b"):
            if not db.can_act(who):
                continue
            picks = choose(db, who, ai_rng)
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
