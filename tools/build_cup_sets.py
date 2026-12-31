# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 세팅 자료를 만든다 — 더 진화하지 않는 종마다 하나씩.

    python tools/build_cup_sets.py                 server/data/cup_sets.json (30초쯤, 프로세스 6개)
    python tools/build_cup_sets.py --show GARCHOMP 그 종의 세팅과 견준 기술만 보여 준다 (안 쓴다)

## 규칙

  · **같은 포켓몬은 누구에게나 같은 세팅이다.** 그래서 쓸모없는 기술 하나도 그 종을 뽑은 사람만의 손해다.
  · 기술은 레벨업(전 레벨) · 기술머신으로 배우는 것 가운데 `trainer_battle.works` 가 참인 것만. 조건이 맞아야
    되는 것(꿈먹기 · 비장의무기 · 카운터 ...)과 운에 거는 것(일격기), 쓰러지는 것(자폭류)은 뺀다 (NEVER).
  · 자속 공격 둘(타입이 둘이면 하나씩) + 견제 하나 + 변화기 또는 견제 하나.
  · 도구 후보 셋은 엔진(common/held.py)이 실제로 하는 것만 (WORKING). 메가스톤 · Z크리스탈 · 테라피스 ·
    모습이 바뀌는 도구는 안 넣는다.

## 기술을 어떻게 고르나

위력표가 아니라 **배틀 엔진의 데미지 셈**(battle.damage)으로 대표 상대 70종쯤을 한 번씩 때려 본다. 그래서 특성
(테크니션 · 우격다짐 · 천하장사 ...)과 몸무게 기술, 상대의 부유 · 저수까지 저절로 들어간다. 여기에 명중률을
곱하고, 두 턴 · 반동 · 내 능력을 깎는 기술은 PENALTY 만큼 깎는다. 견제 기술은 '자속 둘로 못 때리던 상대를
얼마나 더 때리나' 로 고른다.

## 역할

  fast  스피드 종족값 95 이상 - 공격 · 스피드에 252
  bulky 느린 공격 - HP · 공격에 252
  wall  공격이 낮고 단단한 쪽 - HP · 방어에 252, 회복 + 상태이상

손으로 고칠 종은 OVERRIDE, 못 갖추는 종은 까닭과 함께 EXCLUDE 에 적는다.
"""
import argparse
import collections
import json
import multiprocessing as mp
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from common import abilities as A             # noqa: E402
from common import attackfx as AF             # noqa: E402
from common import battle as B                # noqa: E402
from common import held as H                  # noqa: E402
from common import movecalc as MC             # noqa: E402
from common import pokelogic as P             # noqa: E402
from common import statusmoves as SM          # noqa: E402
from common import trainer_battle as TB       # noqa: E402

DATA = os.path.join(ROOT, "server", "data")
OUT_PATH = os.path.join(DATA, "cup_sets.json")
LEVEL = 50
PROCS = 6

# ---------------------------------------------------------------- 손으로 고치는 곳
# 후보에서 빼는 종: 까닭. 확률표는 뺀 뒤의 수로 센다.
EXCLUDE = {
    "DITTO": "배우는 기술이 변신 하나뿐이라 공격 기술 둘 · 기술 넷을 못 채운다",
    "UNOWN": "배우는 기술이 잠재파워 하나뿐이라 공격 기술 둘 · 기술 넷을 못 채운다",
    "SMEARGLE": "배우는 기술이 스케치 하나뿐이라 공격 기술 둘 · 기술 넷을 못 채운다",
    "WOBBUFFET": "공격 기술이 카운터 · 미러코트뿐이라 먼저 때릴 수가 없다 (맞은 만큼만 되갚는다)",
    "PYUKUMUKU": "공격 기술이 카운터 하나뿐이다",
}
# 자동으로 고른 것 위에 덮어쓰는 칸 (ability · nature · evs · moves · items 가운데 적은 것만)
OVERRIDE = {}

# ---------------------------------------------------------------- 기술
# 자동으로 안 고르는 공격 기술. 쓰러지는 것 · 조건이 맞아야 되는 것 · 운에 거는 것 · 한 번 쓰면 끝인 것.
NEVER = (set(MC.OHKO) | set(MC.COUNTERS) | set(MC.PER_USE) | AF.SELF_KO | set(AF.LOSE_TYPE) | AF.LEAVE_ONE
         | set(AF.DELAYED) | set(AF.CHAIN) | MC.LOW_HP | MC.HALF_HP | set(MC.TARGET_HP) | MC.UNHAPPY
         | {"BIDE", "FINALGAMBIT", "ENDEAVOR", "PSYWAVE", "DRAGONRAGE", "SONICBOOM", "DREAMEATER", "SNORE", "LASTRESORT",
            "BELCH", "FOCUSPUNCH", "SHELLTRAP", "STEELROLLER", "SKYDROP", "SYNCHRONOISE", "TRUMPCARD", "UPPERHAND",
            "RAGE", "UPROAR", "FELLSTINGER", "PUNISHMENT", "STOREDPOWER", "POWERTRIP", "HYPERSPACEFURY", "FEINT",
            "DESTINYBOND", "PERISHSONG", "HEALINGWISH", "LUNARDANCE", "REVENGE", "AVALANCHE", "CIRCLETHROW",
            "DRAGONTAIL", "VITALTHROW", "PAYBACK", "ASSURANCE", "VENOSHOCK", "RAZORWIND", "SKULLBASH"})
# 첫 턴에만 되거나 상대가 때릴 때만 되는 것 - 주력으로는 안 세고 넷째 칸에서만 본다
SITUATIONAL = {"FAKEOUT", "FIRSTIMPRESSION", "SUCKERPUNCH", "THUNDERCLAP"}
# 데미지 셈에 곱하는 값. 두 턴 · 쉬는 턴 · 반동은 아래 penalty() 가 도감을 보고 깎는다.
PENALTY = {
    "SUPERPOWER": 0.8, "CLOSECOMBAT": 0.92, "HEADLONGRUSH": 0.92, "ARMORCANNON": 0.92, "DRAGONASCENT": 0.95,
    "LEAFSTORM": 0.75, "OVERHEAT": 0.75, "DRACOMETEOR": 0.75, "PSYCHOBOOST": 0.75, "FLEURCANNON": 0.8,
    "MAKEITRAIN": 0.88, "HAMMERARM": 0.93, "ICEHAMMER": 0.95, "SPINOUT": 0.85, "VCREATE": 0.8, "CLANGINGSCALES": 0.95,
    "OUTRAGE": 0.72, "PETALDANCE": 0.72, "THRASH": 0.72, "RAGINGFURY": 0.72,     # 두세 턴 묶이고 혼란에 걸린다
    "HIGHJUMPKICK": 0.85, "AXEKICK": 0.8, "SUPERCELLSLAM": 0.8, "JUMPKICK": 0.8,  # 빗나가면 절반을 잃는다
    "MINDBLOWN": 0.55, "STEELBEAM": 0.5, "CHLOROBLAST": 0.5,                      # 쓰면 절반을 잃는다
    "ERUPTION": 0.65, "WATERSPOUT": 0.65, "DRAGONENERGY": 0.75,                   # 체력이 줄면 약해진다
    "GIGATONHAMMER": 0.68, "BLOODMOON": 0.68,                                     # 연달아 못 쓴다
    "POLTERGEIST": 0.9, "BEAKBLAST": 0.85, "HYDROSTEAM": 1.0, "TERABLAST": 0.85, "HIDDENPOWER": 0.8,
    "LASTRESPECTS": 2.2,                                                          # 쓰러진 동료마다 +50
    "GLAIVERUSH": 0.85, "TRIPLEAXEL": 1.7, "TRIPLEKICK": 1.7,    # 맞을 때마다 세지는 3연타
    "BOLTBEAK": 0.85, "FISHIOUSREND": 0.85,                                       # 먼저 움직였을 때만 두 배
    "NUZZLE": 1.3, "SCALESHOT": 1.05, "SALTCURE": 1.6, "RAPIDSPIN": 0.9,
}
# 이 날씨 · 필드를 저절로 부르는 특성이면 그 타입이 이만큼 세진다
FIELD_BOOST = {
    "DROUGHT": {"FIRE": 1.5, "WATER": 0.5}, "ORICHALCUMPULSE": {"FIRE": 1.5, "WATER": 0.5},
    "DRIZZLE": {"WATER": 1.5, "FIRE": 0.5}, "ELECTRICSURGE": {"ELECTRIC": 1.3}, "HADRONENGINE": {"ELECTRIC": 1.3},
    "GRASSYSURGE": {"GRASS": 1.3}, "PSYCHICSURGE": {"PSYCHIC": 1.3},
}
# 능력을 올리는 변화기: (주 공격, 값). 값이 큰 것부터 고른다.
SETUP = {
    "atk": (("SHIFTGEAR", 9), ("DRAGONDANCE", 9), ("VICTORYDANCE", 9), ("SHELLSMASH", 9), ("SWORDSDANCE", 8),
            ("NORETREAT", 8), ("TIDYUP", 8), ("CLANGOROUSSOUL", 7), ("COIL", 6), ("BULKUP", 6), ("GROWTH", 3),
            ("HONECLAWS", 4), ("WORKUP", 3), ("HOWL", 3)),
    "spa": (("QUIVERDANCE", 9), ("TAILGLOW", 9), ("SHELLSMASH", 9), ("NASTYPLOT", 8), ("TAKEHEART", 7),
            ("CLANGOROUSSOUL", 7), ("CALMMIND", 7), ("GROWTH", 4), ("WORKUP", 3)),
}
HEAL = ("RECOVER", "SOFTBOILED", "MILKDRINK", "SLACKOFF", "ROOST", "SHOREUP", "STRENGTHSAP", "LUNARBLESSING",
        "JUNGLEHEALING", "MOONLIGHT", "MORNINGSUN", "SYNTHESIS", "LIFEDEW")
# 상대에게 거는 것 (앞에서부터)
AILMENT = ("SPORE", "LOVELYKISS", "SLEEPPOWDER", "WILLOWISP", "GLARE", "THUNDERWAVE", "TOXIC", "LEECHSEED", "YAWN",
           "STUNSPORE", "HYPNOSIS", "ENCORE", "TAUNT")
PIVOT = ("UTURN", "VOLTSWITCH", "FLIPTURN")
PRIORITY = ("EXTREMESPEED", "SUCKERPUNCH", "THUNDERCLAP", "JETPUNCH", "FIRSTIMPRESSION", "ACCELEROCK", "BULLETPUNCH",
            "ICESHARD", "MACHPUNCH", "AQUAJET", "SHADOWSNEAK", "VACUUMWAVE", "QUICKATTACK", "FAKEOUT")

# ---------------------------------------------------------------- 특성
# 데미지 셈에 안 잡히는 특성의 값 (세팅 점수에 곱하는 1 + 값). 여기 없고 엔진이 하는 것은 0.01.
ABILITY_VALUE = {
    "SPEEDBOOST": .35, "INTIMIDATE": .2, "REGENERATOR": .22, "MULTISCALE": .25, "SHADOWSHIELD": .25, "MAGICGUARD": .2,
    "DISGUISE": .3, "MOXIE": .2, "BEASTBOOST": .2, "CHILLINGNEIGH": .2, "GRIMNEIGH": .2, "ASONEGLASTRIER": .2,
    "ASONESPECTRIER": .2, "LEVITATE": .15, "DROUGHT": .08, "DRIZZLE": .08, "ORICHALCUMPULSE": .1, "HADRONENGINE": .1,
    "SANDSTREAM": .08, "SNOWWARNING": .05, "PROTEAN": .2, "LIBERO": .2, "SERENEGRACE": .1, "STURDY": .1, "UNAWARE": .1,
    "NATURALCURE": .08, "FURCOAT": .35, "ICESCALES": .35, "FLUFFY": .2, "FILTER": .15, "SOLIDROCK": .15,
    "PRISMARMOR": .15, "THICKFAT": .14, "WATERABSORB": .12, "VOLTABSORB": .12, "EARTHEATER": .14, "FLASHFIRE": .1,
    "SAPSIPPER": .08, "LIGHTNINGROD": .1, "STORMDRAIN": .12, "MOTORDRIVE": .08, "DRYSKIN": .08, "WELLBAKEDBODY": .14,
    "MAGICBOUNCE": .12, "FLAMEBODY": .06, "STATIC": .06, "POISONPOINT": .04, "EFFECTSPORE": .05, "ROUGHSKIN": .1,
    "IRONBARBS": .1, "DEFIANT": .07, "COMPETITIVE": .07, "MIRRORARMOR": .05, "DOWNLOAD": .12, "TRACE": .05,
    "SHEDSKIN": .06, "STAMINA": .12, "GOODASGOLD": .15, "PURIFYINGSALT": .15, "WONDERGUARD": 1.0, "TOXICDEBRIS": .06,
    "SUPREMEOVERLORD": .12, "SWORDOFRUIN": .1, "BEADSOFRUIN": .1, "TABLETSOFRUIN": .2, "VESSELOFRUIN": .2,
    "ELECTRICSURGE": .05, "PSYCHICSURGE": .05, "GRASSYSURGE": .08, "MISTYSURGE": .04, "POISONTOUCH": .05,
    "TOXICCHAIN": .1, "CURSEDBODY": .06, "GOOEY": .05, "TANGLINGHAIR": .05, "QUEENLYMAJESTY": .05, "DAZZLING": .05,
    "ARMORTAIL": .05, "GALEWINGS": .12, "TRIAGE": .1, "PRANKSTER": .05, "MOODY": .1, "HARVEST": .05, "ILLUSION": .08,
    "BERSERK": .06, "ANGERSHELL": .06, "ELECTROMORPHOSIS": .06, "SEEDSOWER": .06, "SOULHEART": .15, "GUTS": .06,
    "CLEARBODY": .04, "WHITESMOKE": .04, "FULLMETALBODY": .04, "HYPERCUTTER": .03, "INNERFOCUS": .03,
    "BATTLEARMOR": .03, "SHELLARMOR": .03, "MARVELSCALE": .03, "OVERCOAT": .02, "PRESSURE": .03, "SCRAPPY": .03,
    "ICEFACE": .15, "POISONHEAL": 0.0, "UNBURDEN": .02, "NEUTRALIZINGGAS": .04, "STANCECHANGE": .3, "ZEROTOHERO": .4,
    "SHIELDSDOWN": .2, "SCHOOLING": .5, "BATTLEBOND": .1, "POWERCONSTRUCT": .2, "AFTERMATH": .02, "SUPERSWEETSYRUP": .02,
    "SHADOWTAG": .15, "ARENATRAP": .1, "MAGNETPULL": .05, "COMPOUNDEYES": .03, "SOUNDPROOF": .04, "BULLETPROOF": .05,
    "INNARDSOUT": .02, "COTTONDOWN": .04, "PERISHBODY": .02, "OPPORTUNIST": .04, "THERMALEXCHANGE": .05,
    # 손해인 것 - 다른 특성이 있으면 피한다
    "TRUANT": -.5, "SLOWSTART": -.5, "DEFEATIST": -.2, "KLUTZ": -.3, "STALL": -.1, "NORMALIZE": -.3, "HUSTLE": -.05,
    "GORILLATACTICS": -.05, "EMERGENCYEXIT": -.02, "WIMPOUT": -.02, "ZENMODE": -.1, "WEAKARMOR": 0.0, "HONEYGATHER": 0.0,
}

# ---------------------------------------------------------------- 도구
# 후보로 쓰는 도구와 그 일을 하는 자리 (common/held.py 를 읽고 적었다). test_cup 은 세팅이 여기 있는 것만 쓰는지 본다.
WORKING = {
    "CHOICEBAND": "stat_mult", "CHOICESPECS": "stat_mult", "CHOICESCARF": "stat_mult", "ASSAULTVEST": "stat_mult",
    "LIFEORB": "damage_mult", "EXPERTBELT": "damage_mult", "MUSCLEBAND": "damage_mult", "WISEGLASSES": "damage_mult",
    "PUNCHINGGLOVE": "damage_mult", "LOADEDDICE": "dice_hits", "SCOPELENS": "crit_stages",
    "LEFTOVERS": "end_of_turn", "BLACKSLUDGE": "end_of_turn", "SITRUSBERRY": "check_hp", "LUMBERRY": "on_status",
    "SHELLBELL": "after_hit", "FOCUSSASH": "on_incoming", "WEAKNESSPOLICY": "_react", "ROCKYHELMET": "on_each_hit",
    "AIRBALLOON": "floating", "WHITEHERB": "on_stat_drop", "THROATSPRAY": "after_move", "BOOSTERENERGY": "on_entry",
    "SOULDEW": "damage_mult", "ADAMANTORB": "damage_mult", "LUSTROUSORB": "damage_mult", "THICKCLUB": "stat_mult",
    "STICK": "crit_stages",
}
WORKING.update((k, "damage_mult") for k in H.TYPE_BOOST)
WORKING.update((k, "on_incoming") for k in H.RESIST_BERRY)
# 타입마다 같은 일(1.2배)을 하는 도구 둘 - 번갈아 써서 한 파티 안에서 덜 겹치게 한다
BOOSTERS = collections.defaultdict(list)
for _k in sorted(H.TYPE_BOOST, key=lambda k: (k.endswith("PLATE"), k)):
    if not _k.endswith("INCENSE"):
        BOOSTERS[H.TYPE_BOOST[_k]].append(_k)
RESIST = dict((t, k) for k, t in H.RESIST_BERRY.items())


def read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def learnset(dex, sp, tms):
    """레벨업(전 레벨) + 기술머신으로 배우고 이 엔진에서 동작하는 기술."""
    nos = tms["learn"].get(str(sp["num"]), [])
    keys = set(m for _lv, m in sp["moves"]) | set(tms["tms"][str(n)]["move"] for n in nos)
    return sorted(k for k in keys if TB.works(dex.move(k)))


def gender_of(sp):
    """늘 같은 성별 (암컷은 모습 · 기술이 다른 종이 있다). 암컷뿐이면 F, 성별이 없으면 N."""
    r = sp.get("femaleRatio")
    return "N" if r is None else ("F" if r >= 1 else "M")


# 셈할 때 쥐여 주는, 배틀에서 아무 일도 안 하는 도구 (평온의방울). 모두 도구를 들고 싸우므로 빈손이면 애크러뱃이
# 두 배로 세지고 탁쳐서떨구기 · 폴터가이스트가 거꾸로 약해진다.
DUD = "SOOTHEBELL"


def fighter(dex, sp, ability, nature, evs, moves=("TACKLE",)):
    f = B.Fighter(dex, {"species": sp["internal"], "level": LEVEL, "ivs": dict((k, 31) for k in P.STATS),
                        "evs": evs, "nature": nature, "ability": ability, "moves": list(moves), "held": DUD,
                        "gender": gender_of(sp), "happiness": 255})
    f.ability_on = True
    return f


def abilities_of(sp):
    """엔진이 하는 특성. 하나도 없으면 있는 것 그대로."""
    own = [a for a in list(sp.get("abil") or []) + [sp.get("hidden")] if a]
    return [a for a in own if a in A.IMPLEMENTED] or own


def targets_of(dex):
    """때려 볼 상대: 더 진화하지 않는 종을 번호 순으로 여덟에 하나씩."""
    final = [s for s in dex.species if not s.get("evo") and s["internal"] not in EXCLUDE]
    return [fighter(dex, s, abilities_of(s)[0], "HARDY", {"hp": 252}) for s in final[::8]]


def penalty(md, k, ability):
    """데미지 셈에 안 들어가는 손해."""
    v = PENALTY.get(k, 1.0)
    flags = md.get("flags") or []
    if ability == "CONTRARY" and md.get("statSelf") and any(c < 0 for _s, c in md.get("stat") or []):
        v = 1.25                                                  # 심술꾸러기: 깎일 것이 오른다
    if "charge" in flags:
        v *= 0.95 if (k in ("SOLARBEAM", "SOLARBLADE") and ability in ("DROUGHT", "ORICHALCUMPULSE")) else 0.35
    if "recharge" in flags:
        v *= 0.35
    back = md.get("drain") or 0
    if back < 0 and ability not in ("ROCKHEAD", "MAGICGUARD"):
        v *= 1.0 + back / 200.0                                   # 반동 33% 면 0.835
    elif back > 0:
        v *= 1.0 + back / 400.0
    if (md.get("pri") or 0) < 0:
        v *= 0.85
    if md.get("ail") in B.HANDLED_STATUS or md.get("flinch"):
        v *= 1.0 + max(md.get("ailChance") or 0, md.get("flinch") or 0) / 500.0
    if md.get("statSelf") and (md.get("statChance") or 0) >= 100 and all(c > 0 for _s, c in md.get("stat") or [[0, -1]]):
        v *= 1.15                                                 # 플레어송 · 아쿠아스텝 (때리면서 오른다)
    return v


def measure(dex, user, targets, k):
    """대표 상대마다 이 기술 한 번이 깎는 체력의 비율 (1 이 넘으면 1). 명중률 · 손해를 곱한 것."""
    md = dex.move(k)
    lo, hi = ((md.get("hits") or [1, 1]) + [1, 1])[:2]
    n = 1.0
    if hi > 1 and k not in MC.FIXED:
        n = B.HITS_AVG if (lo, hi) == (2, 5) else (lo + hi) / 2.0
        if user.ability == "SKILLLINK":
            n = hi
        if k == "POPULATIONBOMB":
            n = 6.0                                               # 한 대마다 명중을 본다 (0.9 씩)
    acc = 1.0 if user.ability == "NOGUARD" else (md.get("acc") or 100) / 100.0
    if user.ability == "COMPOUNDEYES":
        acc = min(1.0, acc * 1.3)
    if user.ability == "HUSTLE" and md.get("cat") == "physical":
        acc *= 0.8
    m = n * acc * acc ** 0.3 * penalty(md, k, user.ability)       # 빗나가는 것은 수치보다 조금 더 싫다
    crit = (md.get("crit") or 0) >= 3
    m *= FIELD_BOOST.get(user.ability, {}).get(A.move_type(user, md), 1.0)
    out = []
    for t in targets:
        if A.would_block(user, t, md):
            out.append(0.0)
            continue
        d, _c, _e = B.damage(dex, md, user, t, B.EST_RNG, crit=crit)
        out.append(min(1.0, d * m / float(t.maxhp)))
    return out


def mean(v):
    return sum(v) / float(len(v) or 1)


def join(a, b):
    return [max(x, y) for x, y in zip(a, b)]


CAT = {"atk": "physical", "spa": "special"}
OFF_MAIN = 0.85           # 노력치를 안 준 쪽(물리면 특수) 기술은 이만큼 깎는다 - 구애 도구 · 능력 올리기를 못 쓴다


def attack_plan(dex, sp, pool, ability, main, targets):
    """이 특성 · 이 공격 능력으로 고른 공격 기술 셋과 그 점수, 넷째 후보까지. 못 고르면 None."""
    user = fighter(dex, sp, ability, "LONELY" if main == "atk" else "MILD", {main: 252}, pool)
    table = {}
    for k in pool:
        if MC.attacks(dex.move(k)) and k not in NEVER and k not in SITUATIONAL:
            table[k] = measure(dex, user, targets, k)
            if dex.move(k)["cat"] != CAT[main] and k not in MC.FIXED:
                table[k] = [x * OFF_MAIN for x in table[k]]
    if len(table) < 2:
        return None
    types = dict((k, A.move_type(user, dex.move(k)) or dex.move(k).get("type")) for k in table)
    picks, cover = [], [0.0] * len(targets)
    stab = []
    for t in sp["types"]:
        own = [k for k in table if types[k] == t]
        if own:
            stab.append(max(own, key=lambda k: (mean(table[k]), k)))
    stab.sort(key=lambda k: -mean(table[k]))
    top = max(mean(v) for v in table.values())
    for k in stab:
        if mean(table[k]) >= 0.4 * top:
            picks.append(k)
            cover = join(cover, table[k])
    while len(picks) < 4:
        rest = [k for k in table if k not in picks and types[k] not in [types[p] for p in picks]] \
            or [k for k in table if k not in picks]
        if not rest:
            break
        k = max(rest, key=lambda x: (mean(join(cover, table[x])), mean(table[x]), x))
        picks.append(k)
        cover = join(cover, table[k])
    three = [0.0] * len(targets)
    for k in picks[:3]:
        three = join(three, table[k])
    return {"ability": ability, "main": main, "picks": picks, "table": table, "types": types, "user": user,
            "power": mean(three), "score": mean(three) * (1.0 + ABILITY_VALUE.get(ability, 0.01))}


def best_plan(dex, sp, pool, targets, ability=None):
    plans = []
    for ab in ([ability] if ability else abilities_of(sp)):
        for main in ("atk", "spa"):
            p = attack_plan(dex, sp, pool, ab, main, targets)
            if p:
                plans.append(p)
    return max(plans, key=lambda p: p["score"]) if plans else None


def bulk(sp):
    b = sp["base"]
    return (b["hp"] + 20) * (b["def"] + b["spd"]) / 2.0


# 80 · 65 · 95 만 견주었다. AI 끼리 6천 판씩 80 과 붙여 95 는 52.6% ±0.7, 65 는 50.3% ±0.6. 더 높은 값은 안 재 봤다.
FAST = 95


def role_of(sp, plan):
    b = sp["base"]
    if max(b["atk"], b["spa"]) <= 85 and plan["power"] < 0.42 and bulk(sp) >= 7500:
        return "wall"
    return "fast" if b["spe"] >= FAST else "bulky"


def pick_moves(dex, sp, pool, plan, role):
    """기술 넷."""
    main, picks, table, types = plan["main"], list(plan["picks"]), plan["table"], plan["types"]
    knows = set(pool)
    heal = next((k for k in HEAL if k in knows), None)
    ail = next((k for k in AILMENT if k in knows), None)
    setup = next(((k, v) for k, v in SETUP[main] if k in knows), (None, 0))
    if role == "wall":
        out = picks[:2]
        for k in (heal, ail):
            if k and k not in out:
                out.append(k)
        return (out + [k for k in picks if k not in out])[:4]
    out = picks[:3]
    if role == "bulky":
        order = [heal if bulk(sp) >= 8000 else None, setup[0] if setup[1] >= 6 else None,
                 ail if ail in AILMENT[:6] else None]
    else:
        order = [setup[0] if setup[1] >= 7 else None]
    extra = next((k for k in order if k and k not in out), None)
    if extra is None:
        # 넷째도 공격: 선공기 · 물러나는 기술 · 견제 가운데
        def worth(k):
            v = mean(table[k]) if k in table else mean(measure(dex, plan["user"], TARGETS, k)) * 0.8
            return v
        fast_hit = [k for k in PRIORITY if k in knows and k not in out
                    and dex.move(k).get("type") in sp["types"] and dex.move(k)["cat"] == dex.move(out[0])["cat"]]
        pivot = [k for k in PIVOT if k in knows and k not in out and role == "fast"]
        if fast_hit and worth(fast_hit[0]) >= 0.2:
            extra = fast_hit[0]
        elif pivot and worth(pivot[0]) >= 0.22:
            extra = pivot[0]
        elif len(picks) > 3:
            extra = picks[3]
        else:
            extra = ail or heal or setup[0]
    if extra:
        out.append(extra)
    for k in list(picks) + sorted(knows):
        if len(out) >= 4:
            break
        if k not in out and k not in NEVER:
            out.append(k)
    return out[:4]


UP = {("atk", "spa"): "ADAMANT", ("spe", "spa"): "JOLLY", ("spa", "atk"): "MODEST", ("spe", "atk"): "TIMID",
      ("atk", "def"): "LONELY", ("atk", "spd"): "NAUGHTY", ("spa", "def"): "MILD", ("spa", "spd"): "RASH",
      ("spe", "def"): "HASTY", ("spe", "spd"): "NAIVE", ("atk", "spe"): "BRAVE", ("spa", "spe"): "QUIET",
      ("def", "atk"): "BOLD", ("def", "spa"): "IMPISH", ("spd", "atk"): "CALM", ("spd", "spa"): "CAREFUL",
      ("def", "spe"): "RELAXED", ("spd", "spe"): "SASSY"}


def spread(dex, sp, moves, main, role):
    """(노력치, 성격). 안 쓰는 공격을 내리고, 둘 다 쓰면 약한 방어(느린 쪽은 스피드)를 내린다."""
    b = sp["base"]
    evs = dict((k, 0) for k in P.STATS)
    cats = set(dex.move(k)["cat"] for k in moves if MC.attacks(dex.move(k)) and k not in MC.FIXED
               and k not in AF.ATK_BY_DEF and k not in AF.ATK_BY_FOE)
    weak = "def" if b["def"] <= b["spd"] else "spd"
    other = "spa" if main == "atk" else "atk"
    unused = other if (("special" if main == "atk" else "physical") not in cats) else None
    if role == "wall":
        evs["hp"], evs[weak] = 252, 252
        evs["spd" if weak == "def" else "def"] = 6
        down = "atk" if "physical" not in cats else ("spa" if "special" not in cats else "spe")
        return evs, UP[(weak, down)]
    evs[main] = 252
    if role == "fast":
        evs["spe"], evs["hp"] = 252, 6
        up = "spe" if 80 <= b["spe"] <= 115 else main
        return evs, UP[(up, unused or weak)]
    evs["hp"], evs[weak] = 252, 6
    return evs, UP[(main, unused or ("spe" if b["spe"] <= 60 else weak))]


def weak_to(dex, sp, ability):
    """{타입: 배율} - 2배 넘게 맞는 타입."""
    f = fighter(dex, sp, ability, "HARDY", {})
    out = {}
    for t in dex.types:
        eff = B.effectiveness(dex, t, sp["types"])
        if eff > 1 and not A.would_block(f, f, {"type": t, "cat": "special", "power": 80, "target": 10, "en": "x"}):
            out[t] = eff
    return out


def item_scores(dex, sp, s, main, role):
    """이 세팅에 어울리는 도구 {도구: 점수}."""
    moves, ab = s["moves"], s["ability"]
    mds = dict((k, dex.move(k)) for k in moves)
    hits = [k for k in moves if MC.attacks(mds[k])]
    status = [k for k in moves if k not in hits]
    heals = any(k in HEAL for k in status)
    raises = any(k in dict(SETUP["atk"] + SETUP["spa"]) for k in status)
    weak = weak_to(dex, sp, ab)
    frail = bulk(sp) < 7600
    user = fighter(dex, sp, ab, "HARDY", {})
    hit_types = [A.move_type(user, mds[k]) or mds[k]["type"] for k in hits if k not in MC.FIXED]
    b = sp["base"]
    out = {}

    def put(k, v):
        out[k] = max(out.get(k, 0), v)
    if role == "wall":
        put("LEFTOVERS", 10)
        put("SITRUSBERRY", 9)
        put("ROCKYHELMET", 9 if s["evs"]["def"] >= s["evs"]["spd"] else 7.5)
        put("LUMBERRY", 7.5)
        put("SHELLBELL", 5)
    else:
        put("LIFEORB", 10 if ab in ("MAGICGUARD", "SHEERFORCE") else 9.3)
        put("EXPERTBELT", 8 if len(set(hit_types)) >= 3 else 6)
        put("SITRUSBERRY", 8.4 if not frail else 7)
        put("LUMBERRY", 8.3 if raises else 7.6)
        put("LEFTOVERS", 9 if (heals or not frail) and role == "bulky" else 6.5)
        put("FOCUSSASH", 9 if frail else 7)
        if not frail and not any(v >= 4 for v in weak.values()) and len(weak) >= 2:
            put("WEAKNESSPOLICY", 7.8)
        if not status:
            put({"atk": "CHOICEBAND", "spa": "CHOICESPECS"}[main], 9.2)
            if 60 <= b["spe"] <= 112:
                put("CHOICESCARF", 9)
            if not frail:
                put("ASSAULTVEST", 9 if role == "bulky" else 8)
    for i, k in enumerate(hits):
        t = A.move_type(user, mds[k]) or mds[k]["type"]
        if t in sp["types"] and k not in MC.FIXED and role != "wall":
            for item in BOOSTERS[t]:
                put(item, 8.6 - 0.5 * i)
    if "POISON" in sp["types"] and (role == "wall" or not frail):
        put("BLACKSLUDGE", 9)
    for t, eff in weak.items():
        if eff >= 4 and t in RESIST:
            put(RESIST[t], 9.1)
    if weak.get("GROUND", 0) >= 4:
        put("AIRBALLOON", 9)
    if "SHELLSMASH" in moves or any(k in ("OVERHEAT", "LEAFSTORM", "DRACOMETEOR") for k in moves) and ab != "CONTRARY":
        put("WHITEHERB", 9 if "SHELLSMASH" in moves else 7.4)
    if sum(1 for k in hits if (mds[k].get("hits") or [1, 1]) == [2, 5]) and ab != "SKILLLINK":
        put("LOADEDDICE", 9)
    if ab in ("PROTOSYNTHESIS", "QUARKDRIVE"):
        put("BOOSTERENERGY", 9.6)
    for item, (kinds, _t) in H.SPECIES_POWER.items():
        if sp["internal"] in kinds and item in WORKING:
            put(item, 9.8)
    if sp["internal"] in H.SPECIES_CRIT["STICK"]:
        put("STICK", 9.8)
    return out


def pick_items(scores, used, n=3):
    """점수가 높은 것 가운데 셋. 이미 많이 쓴 도구는 조금 뒤로 미뤄, 한 파티에서 후보가 덜 겹치게 한다."""
    out = []
    while len(out) < n:
        # 타입 강화 도구는 하나만 (같은 1.2배 둘이면 후보가 둘뿐인 셈이다)
        typed = any(x in H.TYPE_BOOST for x in out)
        k = max((k for k in scores if k not in out and not (typed and k in H.TYPE_BOOST)), key=lambda k: (scores[k] - used[k] / 60.0, k))
        out.append(k)
    return out


TARGETS = []


def make(dex, sp, tms):
    """(세팅, 주 공격, 역할, 셈표)."""
    pool = learnset(dex, sp, tms)
    fix = OVERRIDE.get(sp["internal"], {})
    plan = best_plan(dex, sp, pool, TARGETS, fix.get("ability"))
    if not plan:
        return None
    role = fix.get("role") or role_of(sp, plan)
    moves = list(fix.get("moves") or pick_moves(dex, sp, pool, plan, role))
    main = fix.get("main") or plan["main"]
    ability = plan["ability"]
    evs, nature = spread(dex, sp, moves, main, role)
    evs = dict(dict((k, 0) for k in P.STATS), **fix["evs"]) if fix.get("evs") else evs
    plan = dict((k, plan[k]) for k in ("table", "power", "score"))
    return {"ability": ability, "nature": fix.get("nature") or nature, "evs": evs, "moves": moves,
            "gender": gender_of(sp)}, main, role, plan


_W = {}


def _init():
    try:
        os.nice(10)                       # 옆에서 도는 일을 안 막게
    except OSError:
        pass
    _W["dex"], _W["tms"] = P.Pokedex(read("pokedex.json")), read("tms.json")
    TARGETS[:] = targets_of(_W["dex"])


def _make(key):
    """프로세스 하나가 맡는 종 하나."""
    return make(_W["dex"], _W["dex"].get(key), _W["tms"])


def build(dex, only=None):
    keys = [s["internal"] for s in dex.species if not s.get("evo") and s["internal"] not in EXCLUDE
            and (not only or s["internal"] in only)]
    with mp.get_context("spawn").Pool(min(PROCS, len(keys)), _init) as pool:
        made = dict(zip(keys, pool.map(_make, keys, 4)))
    sets, info, failed = {}, {}, []
    used = collections.Counter()
    for k in keys:
        sp, got = dex.get(k), made[k]
        if not got or len(got[0]["moves"]) != 4 or sum(1 for m in got[0]["moves"] if MC.attacks(dex.move(m))) < 2:
            failed.append(k)
            continue
        s, main, role, plan = got
        items = OVERRIDE.get(k, {}).get("items") or pick_items(item_scores(dex, sp, s, main, role), used)
        used.update(items)
        sets[k] = dict(s, items=list(items))
        info[k] = (main, role, plan)
    return sets, info, failed, used


def write(sets, path):
    """한 종이 한 줄 (고친 종만 diff 에 보이게)."""
    with open(path, "w", encoding="utf-8") as f:
        f.write("{\n")
        f.write(",\n".join("%s: %s" % (json.dumps(k), json.dumps(sets[k], ensure_ascii=False)) for k in sorted(sets)))
        f.write("\n}\n")


def show(dex, sets, info, k):
    s, (main, role, plan) = sets[k], info[k]
    sp = dex.get(k)
    print("%s %s %s 종족값 %d  %s/%s  %s" % (k, sp["kr"], "·".join(sp["types"]), P.Pokedex.bst(sp), role, main, sp["base"]))
    print("  특성 %s  성격 %s  노력치 %s" % (s["ability"], s["nature"], dict((a, b) for a, b in s["evs"].items() if b)))
    print("  기술 %s   도구 %s" % (" ".join(s["moves"]), " ".join(s["items"])))
    top = sorted(plan["table"].items(), key=lambda x: -mean(x[1]))[:14]
    print("  셈   " + "  ".join("%s %.2f" % (m, mean(v)) for m, v in top))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT_PATH)
    ap.add_argument("--show", nargs="*", help="이 종들만 보여 주고 끝낸다")
    a = ap.parse_args()
    dex = P.Pokedex(read("pokedex.json"))
    sets, info, failed, used = build(dex, set(a.show) if a.show else None)
    if a.show:
        for k in a.show:
            if k in sets:
                show(dex, sets, info, k)
        return 0
    if failed:
        print("  !! 세팅을 못 만든 종 (EXCLUDE 에 까닭을 적거나 OVERRIDE 로 채울 것): %s" % " ".join(failed))
        return 1
    write(sets, a.out)
    final = [s for s in dex.species if not s.get("evo")]
    print("  더 진화하지 않는 %d종 가운데 %d종 -> %s" % (len(final), len(sets), a.out))
    print("  역할: %s" % dict(collections.Counter(r for _m, r, _p in info.values())))
    print("  손질 %d종 · 뺀 %d종" % (len(OVERRIDE), len(EXCLUDE)))
    for k in sorted(EXCLUDE):
        print("    %s(%s): %s" % (dex.name(k), k, EXCLUDE[k]))
    print("  도구 %d가지, 많이 쓴 것: %s" % (len(used), " ".join("%s:%d" % x for x in used.most_common(24))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
