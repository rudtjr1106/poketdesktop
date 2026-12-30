# -*- coding: utf-8 -*-
"""랭크 더블배틀 AI 검사 (2026-11-30).

    python common/test_double_ai.py            # 전부 (1~2분)
    python common/test_double_ai.py quick      # 아무렇게나 판 · 승률 판 수를 줄여서

서버도 DB 도 없이 common/double_ai.py 만 본다. 못 박는 것:

  · AI 가 고른 것은 엔진이 늘 받는다 - 도감 전체에서 아무렇게나 뽑은 팀(기술 · 도구 · 특성도 아무렇게나)으로 300판 넘게.
    대신 고르기(auto_choice)로 빠진 적도, AI 안에서 오류가 난 적도 없다 (STRICT 로 터뜨린다).
  · 모든 판이 끝난다. 같은 시드 · 같은 팀이면 일 목록이 한 글자도 안 다르다 (다른 해시 시드의 프로세스에서도).
  · 일 목록은 teams 로 시작해 match 로 끝나고, 그 사이는 DoubleBattle 이 내는 그대로다 (a 시점 · 자리).
  · 엔진의 대신 고르기(auto_choice) 보다 확실히 세다 - 같은 팀으로 AI 쪽을 바꿔 가며 붙여 승률이 60% 를 넘는다.
  · 수읽기(SEARCH): 끄면 어림 셈 그대로 · 셈 상한을 다 쓰면 어림 셈 · 진짜 판을 안 건드린다 · 형세 평가의 부호.
    수읽기 대 어림 셈 맞대결 · 멍청해 보이는 수는 tools/double_ai_eval.py 가 잰다 (오래 걸린다).
  · 아군이 안 막는데 지진을 쓰지 않는다 · 나온 첫 턴에 속이기 · 방어를 두 턴 내리 안 쓴다.
  · 두 사람이 한 편 (2:2 랭크, 12/1): 편마다 넷씩 여덟으로 끝까지 · 고른 것은 엔진이 다 받는다 (바꾸기 · 쓰러진 자리는 그
    자리 주인의 것만) · teams 의 trainers · 일의 tr · 같은 시드면 같은 판 · left 는 편 전체.
"""
import hashlib
import json
import os
import random
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from common import double_ai as AI                    # noqa: E402
from common import double_battle as D                 # noqa: E402
from common import held as H                          # noqa: E402
from common import live_battle as L                   # noqa: E402
from common import pokelogic as P                     # noqa: E402
from common import statusmoves as SM                  # noqa: E402

DEX_PATH = os.path.join(ROOT, "server", "data", "pokedex.json")
OK = FAIL = 0
DEX = None


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


def load_dex():
    global DEX
    if DEX is None:
        with open(DEX_PATH, encoding="utf-8") as fh:
            DEX = P.Pokedex(json.load(fh))
    return DEX


def mon(species, moves=("TACKLE",), ability=None, held=None, level=50, evs=None, nature="HARDY"):
    m = P.make_pokemon(DEX.get(species), 100, random.Random(1), shiny_rate=10 ** 9)
    m["ivs"] = dict((s, 31) for s in P.STATS)
    m["evs"] = dict((s, 0) for s in P.STATS)
    m["evs"].update(evs or {})
    m["nature"] = nature
    m["held"] = held
    m["moves"] = list(moves)
    if ability:
        m["ability"] = ability
    return L.leveled(m, level)


def bulky(species="SNORLAX", **kw):
    return mon(species, evs={"hp": 252, "def": 252, "spd": 252}, **kw)


def build(a, b, seed=5, turns=60):
    return D.DoubleBattle(DEX, (1, "가", a), (2, "나", b), rng=random.Random(seed), max_turns=turns)


# ---------------------------------------------------------------- 아무렇게나 뽑은 팀 (도감 전체)
_POOL = {}


def pools():
    if not _POOL:
        _POOL["species"] = [s["internal"] for s in DEX.species]
        # Z기술 자체(자료에 부가효과 칸이 없는 것)는 배우는 기술이 아니다
        _POOL["moves"] = sorted(k for k, m in DEX.moves.items() if "ail" in m and k != "STRUGGLE")
        _POOL["items"] = [None, None, None] + sorted(H.ALL)
        _POOL["abilities"] = sorted(DEX.abilities)
    return _POOL


def random_team(rng, n=4, level=50):
    pl = pools()
    out = []
    for sp in rng.sample(pl["species"], n):
        out.append(mon(sp, rng.sample(pl["moves"], 4), ability=rng.choice(pl["abilities"]),
                       held=rng.choice(pl["items"]), level=level,
                       evs={"hp": 252, rng.choice(["atk", "spa", "spe", "def"]): 252}))
    return out


# 승률 판은 쓸 만한 팀끼리 (실제 랭크에 가깝게) - 기술은 그 포켓몬이 배우는 것 가운데 아무렇게나
STRONG = ["GARCHOMP", "GYARADOS", "TOGEKISS", "METAGROSS", "TYRANITAR", "SCIZOR", "VENUSAUR", "CLEFABLE",
          "DRAGONITE", "EXCADRILL", "AMOONGUSS", "INCINEROAR", "PELIPPER", "TORKOAL", "HATTERENE", "RHYPERIOR",
          "SALAMENCE", "LUCARIO", "GENGAR", "ROTOM", "CHARIZARD", "BLASTOISE", "SNORLAX", "MAMOSWINE",
          "VOLCARONA", "KINGDRA", "HYDREIGON", "GOODRA", "ARCANINE", "MILOTIC", "WHIMSICOTT", "INFERNAPE"]
DOUBLES_MOVES = ["PROTECT", "FAKEOUT", "EARTHQUAKE", "ROCKSLIDE", "HEATWAVE", "SURF", "DAZZLINGGLEAM", "HELPINGHAND",
                 "FOLLOWME", "RAGEPOWDER", "TAILWIND", "TRICKROOM", "WIDEGUARD", "ICYWIND", "SNARL", "SPORE",
                 "WILLOWISP", "THUNDERWAVE", "SWORDSDANCE", "DISCHARGE", "EXPLOSION", "UTURN", "DETECT",
                 "MUDDYWATER", "HYPERVOICE", "BLIZZARD", "DRACOMETEOR", "THUNDERBOLT", "FLAMETHROWER", "ICEBEAM",
                 "CLOSECOMBAT", "KNOCKOFF", "SHADOWBALL", "MOONBLAST", "FLAREBLITZ", "WATERFALL", "IRONHEAD",
                 "DRAGONCLAW", "BULLETPUNCH", "EXTREMESPEED", "SUCKERPUNCH", "RECOVER", "LEECHSEED", "TAUNT"]
STRONG_ITEMS = [None, "LIFEORB", "FOCUSSASH", "SITRUSBERRY", "CHOICESCARF", "CHOICEBAND", "CHOICESPECS",
                "LEFTOVERS", "ASSAULTVEST", "WEAKNESSPOLICY", "SAFETYGOGGLES", "ROCKYHELMET"]


def strong_team(rng, n=4, level=50):
    out = []
    for sp in rng.sample([s for s in STRONG if DEX.get(s)], n):
        s = DEX.get(sp)
        learn = set(x[1] for x in (s.get("moves") or []) if isinstance(x, (list, tuple)) and len(x) > 1)
        types = s.get("types") or []
        moves = [m for m in DOUBLES_MOVES if DEX.move(m)]
        hits = [m for m in moves if DEX.move(m).get("cat") != "status"
                and (DEX.move(m).get("type") in types or m in learn)] or \
            [m for m in moves if DEX.move(m).get("cat") != "status"]
        first = rng.sample(hits, min(2, len(hits)))           # 자속 · 배우는 공격기 둘
        rest = rng.sample([m for m in moves if m not in first], 4 - len(first))
        nat = rng.choice(["ADAMANT", "MODEST", "JOLLY", "TIMID", "BOLD", "CALM"])
        out.append(mon(sp, first + rest, held=rng.choice(STRONG_ITEMS), level=level, nature=nat,
                       evs={"hp": 252, rng.choice(["atk", "spa"]): 252, "spe": 4}))
    return out


# ---------------------------------------------------------------- 판 돌리기
def duel(a_mons, b_mons, seed, ai_side=("a", "b"), keystone=None, zring=None, tera_orb=None, turns=AI.MAX_TURNS):
    """ai_side 에 든 쪽은 이 AI, 나머지는 엔진의 대신 고르기(auto_choice). 끝난 판 (DoubleBattle)."""
    db = build(a_mons, b_mons, seed=seed, turns=turns)
    for k, box in (("keystone", keystone), ("zring", zring), ("tera_orb", tera_orb)):
        if box:
            getattr(db, k).update(box)
    db.bt.zring, db.bt.tera_orb = db.zring, db.tera_orb
    rng = random.Random(seed * 2 + 1)
    budget = {"a": AI.Budget(), "b": AI.Budget()}           # simulate 와 같은 셈 상한 (쪽마다 판 상한의 절반)
    db.start()
    for _ in range(turns * 8 + 40):
        if db.over:
            break
        for who in ("a", "b"):
            if db.can_act(who):
                picks = AI.choose(db, who, rng, budget=budget[who]) if who in ai_side else db.auto_choice(who)[1]
                db.choose(who, "picks", picks)
        db.resolve()
    return db


# ---------------------------------------------------------------- 검사
def soak(games):
    print("\n== 도감 전체에서 아무렇게나 뽑은 팀으로 %d판 (기술 · 도구 · 특성도 아무렇게나 - 넷에 하나는 수읽기를 켜고)"
          % games)
    AI.STRICT = True
    before = dict(AI.STATS)
    broke, turns, hit_cap, picks_checked = [], 0, 0, 0
    for g in range(games):
        rng = random.Random(7000 + g)
        a, b = random_team(rng), random_team(rng)
        gm = {"keystone": {"me": True, "foe": True}, "zring": {"me": True, "foe": True},
              "tera_orb": {"me": True, "foe": True}} if g % 3 == 0 else {}
        try:
            # 수읽기는 사본에서도 어림 셈을 그대로 굴린다 - 어림 셈만 도는 판을 많이, 수읽기 판은 넷에 하나 (시간)
            res = AI.simulate(DEX, a, b, seed=g, max_turns=AI.MAX_TURNS, search=(g % 4 == 0), **gm)
            ev = res["events"]
            assert ev[0]["t"] == "teams" and ev[-1]["t"] == "match", "teams/match"
            assert res["winner"] in ("me", "foe", "draw")
            turns += res["turns"]
            hit_cap += res["turns"] >= AI.MAX_TURNS
            picks_checked += sum(1 for e in ev if e.get("t") == "move")
        except Exception as e:                                # noqa: BLE001
            import traceback
            broke.append((g, repr(e)[:160], traceback.format_exc().strip().splitlines()[-3][-120:]))
    AI.STRICT = False
    fb = AI.STATS["fallback"] - before["fallback"]
    err = sum(AI.STATS[k] - before[k] for k in ("error", "sim_error", "search_error"))
    sims = AI.STATS["sims"] - before["sims"]
    chk("전부 끝까지 간다 · AI 가 고른 것은 엔진이 다 받는다 (STRICT - 거절 · 오류 · 사본 오류 0)",
        not broke and fb == 0 and err == 0 and sims > 0, (broke[:3], fb, err, sims))
    print("       평균 %.1f턴 · 턴 상한까지 간 판 %d · 기술 %d번" % (turns / float(games), hit_cap, picks_checked))


def deterministic():
    print("\n== 같은 시드 · 같은 팀이면 같은 판")
    rng = random.Random(41)
    a, b = strong_team(rng), strong_team(rng)
    gm = {"keystone": {"me": True, "foe": True}, "zring": {"me": True, "foe": True},
          "tera_orb": {"me": True, "foe": True}}
    r1 = AI.simulate(DEX, a, b, seed=77, **gm)
    r2 = AI.simulate(DEX, json.loads(json.dumps(a)), json.loads(json.dumps(b)), seed=77, **gm)
    r3 = AI.simulate(DEX, a, b, seed=78, **gm)
    d1, d2, d3 = (json.dumps(r["events"], ensure_ascii=False, sort_keys=True) for r in (r1, r2, r3))
    chk("두 번 돌려도 일 목록이 한 글자도 안 다르다", d1 == d2 and r1["winner"] == r2["winner"], len(d1))
    chk("  시드가 다르면 다른 판이다", d1 != d3)
    ev = r1["events"]
    chk("teams 로 시작해 match 로 끝난다", ev[0]["t"] == "teams" and len(ev[0]["me"]) == 4 and len(ev[0]["foe"]) == 4
        and ev[-1] == {"t": "match", "winner": r1["winner"], "turns": r1["turns"]}, (ev[0].get("t"), ev[-1]))
    chk("  teams 는 화면이 도트를 띄울 것을 담는다 (party_battle 과 같은 꼴)",
        all(k in ev[0]["me"][0] for k in ("name", "species", "num", "level", "hp", "maxhp")), sorted(ev[0]["me"][0]))
    body = ev[1:-1]
    chk("  사이는 엔진이 내는 그대로 (a 시점 · 자리 a0..b1 · intro 로 시작해 over 로 끝난다)",
        body[0]["t"] == "intro" and body[-1]["t"] == "over"
        and all(str(e.get("at", "a")).startswith(("a", "b")) for e in body)
        and all(e["at"][0] == ("a" if e["who"] == "me" else "b") for e in body
                if e.get("who") in ("me", "foe") and "at" in e),
        [(e.get("t"), e.get("who"), e.get("at")) for e in body if e.get("who") and "at" in e][:3])
    lm, lf = r1["left"]["me"], r1["left"]["foe"]
    chk("  winner · left 가 판과 맞다", (r1["winner"] == "me" and lm >= lf and lm > 0)
        or (r1["winner"] == "foe" and lf >= lm and lf > 0) or (r1["winner"] == "draw" and lm == lf),
        (r1["winner"], r1["left"]))

    # 다른 해시 시드의 프로세스에서도 같은가 (집합을 도는 차례가 바뀌어도)
    code = ("import sys, json, random, hashlib; sys.path.insert(0, %r)\n"
            "from common import test_double_ai as T, double_ai as AI\n"
            "T.load_dex(); rng = random.Random(41); a, b = T.strong_team(rng), T.strong_team(rng)\n"
            "gm = {'keystone': {'me': True, 'foe': True}, 'zring': {'me': True, 'foe': True},"
            " 'tera_orb': {'me': True, 'foe': True}}\n"
            "AI.TURN_CAP = AI.MATCH_BUDGET = 1e9\n"
            "r = AI.simulate(T.DEX, a, b, seed=77, **gm)\n"
            "print(hashlib.sha1(json.dumps(r['events'], ensure_ascii=False, sort_keys=True).encode()).hexdigest())\n"
            % ROOT)
    outs = []
    for hs in ("1", "12345"):
        env = dict(os.environ, PYTHONHASHSEED=hs)
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=ROOT)
        outs.append(p.stdout.strip() or p.stderr.strip()[-200:])
    me = hashlib.sha1(d1.encode()).hexdigest()
    chk("  다른 프로세스(해시 시드 1 · 12345)에서도 같은 일 목록", outs[0] == outs[1] == me, (outs, me))


def search_checks():
    print("\n== 수읽기 (사본에서 굴려 보기) · 형세 평가")
    AI.STRICT = True
    rng = random.Random(5)
    a, b = strong_team(rng), strong_team(rng)
    db = build(a, b, seed=12)
    db.start()
    va, vb = AI._eval_pe(db, "a"), AI._eval_pe(db, "b")
    chk("형세 평가는 양쪽에서 본 값이 부호만 다르다", abs(va + vb) < 1e-9, (va, vb))
    f = db.mon("b", 0)
    hp = f.hp
    f.hp = max(1, hp // 2)
    chk("  상대가 깎이면 내 값이 오른다", AI._eval_pe(db, "a") > va, (AI._eval_pe(db, "a"), va))
    f.hp = hp
    db.field.side("me")["tailwind"] = 3
    chk("  내 순풍은 내 값을 올린다 (poke-engine 의 편 항목)", AI._eval_pe(db, "a") > va)
    db.field.side("me").pop("tailwind", None)
    plain = AI._turn_picks(db, "a", random.Random(3))
    db._seat(*db._default_pair())
    got = AI.choose(db, "a", random.Random(3), search=False)
    chk("수읽기를 끄면 어림 셈의 수 그대로", got == plain, (got, plain))
    before = AI.STATS["sims"]
    got = AI.choose(db, "a", random.Random(3), search=True, budget=AI.Budget(sims=0))
    chk("  셈 상한을 다 썼으면 사본을 안 굴리고 어림 셈의 수", got == plain and AI.STATS["sims"] == before, got)
    got = AI.choose(db, "a", random.Random(3), search=True, budget=AI.Budget())
    db.choose("a", "picks", got)
    chk("  수읽기로 고른 수도 엔진이 받는다 · 사본을 굴렸다", AI.STATS["sims"] > before, AI.STATS["sims"] - before)
    db2 = build(a, b, seed=12)
    db2.start()
    blob = json.dumps(db2.dump())
    AI.choose(db2, "a", random.Random(3), search=True, budget=AI.Budget())
    chk("  셈은 진짜 판을 건드리지 않는다 (사본에서만)", json.dumps(db2.dump()) == blob)
    AI.STRICT = False


def versus(pairs):
    print("\n== 엔진의 대신 고르기(auto_choice)와 붙인다 (같은 팀으로 AI 쪽을 바꿔 가며 %d판)" % (pairs * 2))
    win = lose = draw = 0
    for i in range(pairs):
        rng = random.Random(9000 + i)
        x, y = strong_team(rng), strong_team(rng)
        for ai_side in ("a", "b"):
            db = duel(x, y, seed=500 + i, ai_side=(ai_side,))
            if db.result == "draw":
                draw += 1
            elif db.result == ai_side:
                win += 1
            else:
                lose += 1
    n = float(win + lose + draw)
    rate = (win + 0.5 * draw) / n
    print("       AI %d승 %d패 %d무 - 승률 %.1f%%" % (win, lose, draw, rate * 100))
    chk("AI 가 확실히 세다 (승률 60%% 넘게)", rate > 0.60, round(rate, 3))
    return rate


def first_pick(a, b, who="a", seed=3, **gm):
    db = build(a, b, seed=seed)
    for k, box in gm.items():
        getattr(db, k).update(box)
    db.bt.zring, db.bt.tera_orb = db.zring, db.tera_orb
    db.start()
    return db, AI.choose(db, who, random.Random(1))


def crafted():
    print("\n== 정해 둔 판")
    AI.STRICT = True
    # 고스트다이브로 숨은 상대에게 선공기는 안 닿는다 (12/27 게시판 #1359)
    got = {}
    for on in (False, True):
        AI.B.Battle.SEE_HIDDEN = on
        db = build([mon("MIMIKYU", ["SHADOWSNEAK", "TACKLE"], evs={"atk": 252}), bulky(moves=["SPLASH"])],
                   [mon("DRAGAPULT", ["PHANTOMFORCE"]), bulky("SNORLAX", moves=["TACKLE"])], seed=3)
        db.start()
        db.mon("b", 0).cond.update(invuln="vanish", charge2={"move": "PHANTOMFORCE"})
        got[on] = AI.choose(db, "a", random.Random(1), search=False)[0]
    AI.B.Battle.SEE_HIDDEN = True
    chk("숨은 상대에게 야습을 안 쓴다 (예전 셈은 썼다)", (got[False]["move"], got[False]["target"]) == ("SHADOWSNEAK", "foe0")
        and (got[True]["move"], got[True].get("target")) != ("SHADOWSNEAK", "foe0"), got)
    # 지진: 아군(땅에 약한 라이츄)이 맞는다 -> 안 쓴다. 비행 아군이면 쓴다.
    # (상대 둘이 4배라 둘 다 쓰러뜨리는 판이면 아군 하나와 바꾸는 것도 수다 - 여기서는 상대가 지진에 보통)
    a = [mon("GARCHOMP", ["EARTHQUAKE", "DRAGONCLAW"], evs={"atk": 252, "spe": 252}),
         mon("RAICHU", ["THUNDERBOLT", "QUICKATTACK"], evs={"spa": 252})]
    b = [bulky("SNORLAX", moves=["TACKLE"]), bulky("BLISSEY", moves=["TACKLE"])]
    db, picks = first_pick(a, b)
    eq = [p for p in picks if p["pos"] == 0]
    chk("아군이 맞는 지진은 안 쓴다", eq and eq[0]["move"] != "EARTHQUAKE", picks)
    a2 = [mon("GARCHOMP", ["EARTHQUAKE", "DRAGONCLAW"], evs={"atk": 252, "spe": 252}),
          mon("TOGEKISS", ["AIRSLASH", "DAZZLINGGLEAM"], evs={"spa": 252})]
    db, picks = first_pick(a2, b)
    eq = [p for p in picks if p["pos"] == 0]
    chk("  아군이 비행이면 지진을 쓴다", eq and eq[0]["move"] == "EARTHQUAKE", picks)
    a3 = [mon("GARCHOMP", ["EARTHQUAKE", "DRAGONCLAW"], evs={"atk": 252, "spe": 252}),
          mon("RAICHU", ["THUNDERBOLT", "PROTECT"], evs={"spa": 252})]
    db, picks = first_pick(a3, b)
    by = dict((p["pos"], p) for p in picks)
    chk("  아군이 방어할 때만 지진 (지진 + 방어 짝)",
        by[0]["move"] != "EARTHQUAKE" or by[1]["move"] == "PROTECT", picks)

    # 속이기: 나온 첫 턴에 가장 위협적인 상대에게
    # (둘이 몰아 쓰러뜨릴 수 있으면 그쪽이 낫다 - 짝은 약하게, 망나뇽은 튼튼하게)
    a = [mon("INCINEROAR", ["FAKEOUT", "FLAREBLITZ", "KNOCKOFF", "PROTECT"], evs={"hp": 252, "atk": 252}),
         mon("PELIPPER", ["TAILWIND", "HURRICANE", "PROTECT", "SCALD"], evs={"hp": 252, "spa": 252})]
    b = [bulky("BLISSEY", moves=["SOFTBOILED" if DEX.move("SOFTBOILED") else "TACKLE"]),
         mon("SALAMENCE", ["DRACOMETEOR", "DRAGONCLAW"], evs={"hp": 252, "spa": 252, "def": 4})]
    db, picks = first_pick(a, b)
    fo = dict((p["pos"], p) for p in picks).get(0)
    chk("나온 첫 턴에 속이기 - 위협적인 쪽(보만다)에게", fo and fo["move"] == "FAKEOUT" and fo["target"] == "foe1", picks)
    go_ai(db)
    picks = AI.choose(db, "a", random.Random(2))
    fo = dict((p["pos"], p) for p in picks).get(0)
    chk("  둘째 턴에는 속이기를 안 쓴다 (실패한다)", fo is None or fo["move"] != "FAKEOUT", picks)

    # 방어: 두 턴 내리 안 쓴다 (쓰러질 것 같은 판을 이어 가며)
    frail = mon("ALAKAZAM", ["PROTECT", "PSYCHIC"], evs={"spa": 252})
    a = [frail, mon("SNORLAX", ["BODYSLAM", "PROTECT"], evs={"hp": 252, "atk": 252})]
    b = [mon("TYRANITAR", ["CRUNCH", "ROCKSLIDE"], evs={"atk": 252}, level=60),
         mon("SCIZOR", ["BULLETPUNCH", "XSCISSOR"], evs={"atk": 252}, level=60)]
    db = build(a, b, seed=4)
    db.start()
    twice, protects, prev = [], 0, {}
    for turn in range(12):
        if db.over:
            break
        if db.can_act("a") and db.phase() == "choose":
            picks = AI.choose(db, "a", random.Random(turn))
            for p in picks:
                f = db.mon("a", p["pos"])
                key = (p["pos"], db.side("a").active[p["pos"]])
                is_p = p.get("move") in SM.PROTECTS
                protects += is_p
                if is_p and prev.get(key):
                    twice.append((turn, p))
                prev[key] = is_p and f is not None
            for pos in (0, 1):
                if not any(p["pos"] == pos for p in picks):
                    prev.pop((pos, db.side("a").active[pos]), None)
            db.choose("a", "picks", picks)
        elif db.can_act("a"):
            db.choose("a", "picks", AI.choose(db, "a", random.Random(turn)))
        if db.can_act("b"):
            db.choose("b", "picks", db.auto_choice("b")[1])
        db.resolve()
    chk("방어를 두 턴 내리 안 쓴다 (쓰기는 한다)", not twice and protects >= 1, (twice, protects))

    # 메가 · 테라 · Z: 될 때만, 한 턴에 하나씩
    a = [mon("GARCHOMP", ["EARTHQUAKE", "DRAGONCLAW", "PROTECT"], held="GARCHOMPITE", evs={"atk": 252, "spe": 252}),
         mon("LUCARIO", ["CLOSECOMBAT", "PROTECT"], held="LUCARIONITE", evs={"atk": 252, "spe": 252})]
    b = [bulky(), bulky("BLISSEY")]
    db, picks = first_pick(a, b, keystone={"me": True})
    chk("메가진화는 될 때 한 마리만", sum(1 for p in picks if p.get("mega")) == 1, picks)
    db, picks = first_pick(a, b)
    chk("  키스톤이 없으면 안 한다", not any(p.get("mega") for p in picks), picks)
    a = [mon("GARCHOMP", ["DRAGONCLAW", "PROTECT"], held="DRAGONIUMZ", evs={"atk": 252, "spe": 252}),
         mon("LUCARIO", ["CLOSECOMBAT", "PROTECT"], held="FIGHTINIUMZ", evs={"atk": 252, "spe": 252})]
    db, picks = first_pick(a, [bulky(), bulky("BLISSEY")], zring={"me": True})
    chk("  Z기술은 한 턴에 많아야 하나 (엔진이 받는다)", sum(1 for p in picks if p.get("z")) <= 1, picks)

    # 교체 차례: 남은 포켓몬 가운데 지금 상대에게 맞는 것
    a = [mon("PIDGEY", ["TACKLE"], level=5), bulky(), mon("MAGIKARP", ["SPLASH"], level=5),
         mon("GARCHOMP", ["EARTHQUAKE", "DRAGONCLAW"], evs={"atk": 252})]
    b = [mon("HEATRAN" if DEX.get("HEATRAN") else "ARCANINE", ["FLAMETHROWER"], evs={"spa": 252}, level=60),
         mon("MAGNEZONE", ["THUNDERBOLT"], evs={"spa": 252}, level=60)]
    db = build(a, b, seed=2)
    db.start()
    for _ in range(4):
        if db.phase() == "switch" and db.can_act("a"):
            break
        for who in ("a", "b"):
            if db.can_act(who):
                db.choose(who, "picks", [{"pos": 0, "kind": "move", "move": "TACKLE", "target": "foe0"},
                                         {"pos": 1, "kind": "move", "move": "TACKLE", "target": "foe0"}]
                          if who == "a" else db.auto_choice(who)[1])
        db.resolve()
    if db.phase() == "switch" and db.can_act("a"):
        picks = AI.choose(db, "a", random.Random(0))
        chk("쓰러진 자리에는 상대에게 맞는 포켓몬을 낸다 (잉어킹 말고 한카리아스)",
            picks and picks[0]["kind"] == "switch" and picks[0]["slot"] == 3, picks)
    else:
        chk("쓰러진 자리에는 상대에게 맞는 포켓몬을 낸다 (판이 안 만들어졌다)", False, db.phase())
    AI.STRICT = False


def multi_checks(games):
    print("\n== 두 사람이 한 편 (2:2 랭크, 12/1): 편마다 넷씩 여덟으로 %d판 (셋에 하나는 수읽기)" % games)
    AI.STRICT = True
    before = dict(AI.STATS)
    broke, turns = [], 0
    for g in range(games):
        rng = random.Random(8100 + g)
        t = [strong_team(rng) if g % 2 else random_team(rng) for _ in range(4)]
        gm = {"keystone": {"me": [True, False], "foe": [True, True]}, "zring": {"me": [False, True], "foe": [True, False]},
              "tera_orb": {"me": [True, True], "foe": [False, True]}} if g % 2 == 0 else {}
        try:
            res = AI.simulate(DEX, [t[0], t[1]], [t[2], t[3]], seed=g, names=(("가", "다"), ("나", "라")),
                              search=(g % 3 == 0), **gm)
            ev = res["events"]
            tr = ev[0].get("trainers") or {}
            assert ev[0]["t"] == "teams" and len(ev[0]["me"]) == 8 and len(ev[0]["foe"]) == 8, "teams 8 · 8"
            assert [x["slots"] for x in tr["me"]] == [[0, 1, 2, 3], [4, 5, 6, 7]] and \
                [x["name"] for x in tr["foe"]] == ["나", "라"], ("trainers", tr)
            for e in ev:
                if e.get("t") == "switch":
                    assert e["slot"] in tr["me" if e["at"][0] == "a" else "foe"][e["tr"]]["slots"], ("주인", e)
            assert ev[-1]["t"] == "match" and 0 <= res["left"]["me"] <= 8 and 0 <= res["left"]["foe"] <= 8
            assert (res["winner"] != "me" or res["left"]["me"] > 0) and (res["winner"] != "foe" or res["left"]["foe"] > 0)
            turns += res["turns"]
        except Exception as e:                                # noqa: BLE001
            import traceback
            broke.append((g, repr(e)[:160], traceback.format_exc().strip().splitlines()[-3][-120:]))
    fb = AI.STATS["fallback"] - before["fallback"]
    err = sum(AI.STATS[k] - before[k] for k in ("error", "sim_error", "search_error"))
    chk("전부 끝까지 간다 · AI 가 고른 것은 엔진이 다 받는다 (STRICT) · 내보낸 포켓몬은 늘 그 자리 주인의 것",
        not broke and fb == 0 and err == 0, (broke[:3], fb, err))
    print("       평균 %.1f턴" % (turns / float(max(1, games))))

    rng = random.Random(8200)
    t = [strong_team(rng) for _ in range(4)]
    r1 = AI.simulate(DEX, [t[0], t[1]], [t[2], t[3]], seed=3, names=(("가", "다"), ("나", "라")))
    r2 = AI.simulate(DEX, json.loads(json.dumps([t[0], t[1]])), json.loads(json.dumps([t[2], t[3]])), seed=3,
                     names=(("가", "다"), ("나", "라")))
    chk("  같은 시드 · 같은 팀이면 같은 판", json.dumps(r1["events"], sort_keys=True) == json.dumps(r2["events"], sort_keys=True))
    over = [e for e in r1["events"] if e.get("t") == "over"]
    chk("  이긴 글은 편의 두 사람", over and (r1["winner"] == "draw" or
                                     ("가 · 다" if r1["winner"] == "me" else "나 · 라") in over[-1]["text"]), over[-1:])

    db = D.DoubleBattle(DEX, [(1, "가", [bulky(), bulky("BLISSEY")]), (3, "다", [bulky("GOLEM"), bulky("MILTANK")])],
                        [(2, "나", [bulky(), bulky()]), (4, "라", [bulky(), bulky()])], rng=random.Random(4), max_turns=60)
    db.start()
    db.mon("a", 1).hp = 1
    db.choose("a", "picks", AI.choose(db, "a", random.Random(1), search=False))
    db.choose("b", "picks", [{"pos": 0, "kind": "move", "move": "TACKLE", "target": "foe1"},
                             {"pos": 1, "kind": "move", "move": "TACKLE", "target": "foe1"}])
    db.resolve()
    got = AI.choose(db, "a", random.Random(1), search=True, budget=AI.Budget()) if db.phase() == "switch" else None
    chk("  쓰러진 짝의 자리는 짝의 남은 포켓몬으로 (첫 사람의 것은 안 고른다)", db.side("a").need == [1]
        and got == [{"pos": 1, "kind": "switch", "slot": 3}], (db.side("a").need, got))
    AI.STRICT = False


def go_ai(db):
    for who in ("a", "b"):
        if db.can_act(who):
            db.choose(who, "picks", AI.choose(db, who, random.Random(5)) if who == "a" else db.auto_choice(who)[1])
    return db.resolve()


def main():
    quick = "quick" in sys.argv[1:]
    load_dex()
    # 수읽기의 시간 상한은 끈다 - 느린 CI 에서 시간에 걸리면 판이 기계마다 달라진다 (사본 수 상한 MATCH_SIMS 만 본다)
    AI.TURN_CAP = AI.MATCH_BUDGET = 1e9
    crafted()
    search_checks()
    deterministic()
    soak(60 if quick else 320)
    versus(20 if quick else 100)
    multi_checks(6 if quick else 30)
    print("\n%d OK, %d FAIL" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
