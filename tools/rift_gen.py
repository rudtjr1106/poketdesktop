# -*- coding: utf-8 -*-
"""시간의 균열 후보 전설을 **랜덤으로** 만든다 — 기술표 · 패턴 · 관측 기록 글.

    python tools/rift_gen.py OUT.json [--seed N] [--only 150,382]

12/13 사용자: "레이드는 2일에 1번 즉 7~8마리 정도로 하면 좋겠고 전부 랜덤으로" → 전설도 패턴도 랜덤.
균열이 열리는 순간 서버가 후보 중 하나를 뽑는다 (server/app/rift.py). 이 도구는 그 후보 묶음을 만든다:
도감의 전설(종족값 580 이상, 환상 · 패러독스 빼고)마다 타입 · 능력치 · 기술 · 폼을 보고 패턴을 랜덤으로 엮는다.
체력은 여기서 정하지 않는다 - tools/rift_calibrate.py 가 시뮬레이터로 전설마다 맞춘다.

**나온 파일(패턴)은 비공개다.** 저장소에는 이 생성기만 둔다 (어떤 전설이 어떤 패턴을 받았는지는 저장소에 없다).
패턴 스키마는 common/rift_battle.py 머리말.

틀: ★1 대기술(+빈틈) · 장치 하나 · (날씨/슬로스타트) / ★2 폼 체인지 또는 장치 / ★3 장치 하나 더 /
    ★4 분노 / ★5 보호막 · 가속 · 끊기 중 하나. ★ 가 오를수록 숫자(주기 · 예고 · 위력)도 거세진다.
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from common import korean as K                  # noqa: E402
from common import movecalc as MC               # noqa: E402
from common import pokelogic as P               # noqa: E402
from common import rift_battle as RF            # noqa: E402
from common import trainer_battle as TB         # noqa: E402

DATA = os.path.join(ROOT, "server", "data")

MIN_BST = 580
MYTHICAL = {151, 251, 385, 386, 489, 490, 491, 492, 493, 494, 647, 648, 649, 719, 720, 721, 801, 802, 807, 808,
            809, 893, 1025}
PARADOX = set(range(984, 996)) | {1005, 1006, 1009, 1010, 1020, 1021, 1022, 1023}

# 평소 기술표에 넣지 않는 기술 (자폭 · 되받기 · 조건이 붙는 것 · 묶이는 것 · 제 몸을 깎는 것). 모으기 · 반동 휴식은 flags 로 뺀다.
NOT_REGULAR = {
    "SELFDESTRUCT", "EXPLOSION", "MISTYEXPLOSION", "MEMENTO", "FINALGAMBIT", "HEALINGWISH", "LUNARDANCE",
    "DESTINYBOND", "PERISHSONG", "BIDE", "FOCUSPUNCH", "DREAMEATER", "SUCKERPUNCH", "FAKEOUT", "FIRSTIMPRESSION",
    "UPPERHAND", "BELCH", "LASTRESORT", "SYNCHRONOISE", "FLING", "NATURALGIFT", "FUTURESIGHT", "DOOMDESIRE",
    "OUTRAGE", "THRASH", "PETALDANCE", "RAGINGFURY", "UPROAR", "ROLLOUT", "ICEBALL", "MINDBLOWN", "STEELBEAM",
    "CHLOROBLAST", "SHELLTRAP", "BEAKBLAST", "SPITUP", "STOMPINGTANTRUM", "POLTERGEIST", "BURNUP", "DOUBLESHOCK",
    "STEELROLLER", "ICESPINNER", "RISINGVOLTAGE", "EXPANDINGFORCE", "GRASSYGLIDE", "TERRAINPULSE", "WEATHERBALL",
    "STRUGGLE", "HOLDBACK", "FALSESWIPE", "SNORE", "SLEEPTALK", "ELECTROSHOT", "JUDGMENT", "MULTIATTACK",
    "TECHNOBLAST", "REVELATIONDANCE", "AURAWHEEL", "IVYCUDGEL", "RAGINGBULL", "TERABLAST", "TERASTARSTORM",
    "FOULPLAY",
} | set(MC.COUNTERS)
# 대기술 · 표식에도 안 쓰는 것 (엔진이 직접 쏘아도 이상한 것)
NOT_SPECIAL = {"SELFDESTRUCT", "EXPLOSION", "MISTYEXPLOSION", "MEMENTO", "FINALGAMBIT", "HEALINGWISH",
               "LUNARDANCE", "DESTINYBOND", "PERISHSONG", "BIDE", "FLING", "NATURALGIFT", "STRUGGLE",
               "SKYDROP", "SPITUP", "SHELLTRAP", "BEAKBLAST", "FOCUSPUNCH", "SUCKERPUNCH", "DREAMEATER",
               "FAKEOUT", "FIRSTIMPRESSION", "UPPERHAND", "LASTRESORT", "BELCH", "SYNCHRONOISE", "FUTURESIGHT",
               "DOOMDESIRE", "MINDBLOWN", "STEELBEAM", "CHLOROBLAST", "JUDGMENT", "MULTIATTACK", "TERABLAST",
               "FOULPLAY"} \
    | set(MC.COUNTERS)
# 타입마다 기술이 모자랄 때 채울 것 (흔하고 엔진이 그대로 다룬다)
TYPE_FALLBACK = {
    "NORMAL": "HYPERVOICE", "FIRE": "FLAMETHROWER", "WATER": "SURF", "ELECTRIC": "THUNDERBOLT",
    "GRASS": "ENERGYBALL", "ICE": "ICEBEAM", "FIGHTING": "AURASPHERE", "POISON": "SLUDGEBOMB",
    "GROUND": "EARTHPOWER", "FLYING": "AIRSLASH", "PSYCHIC": "PSYCHIC", "BUG": "BUGBUZZ", "ROCK": "POWERGEM",
    "GHOST": "SHADOWBALL", "DRAGON": "DRAGONPULSE", "DARK": "DARKPULSE", "STEEL": "FLASHCANNON",
    "FAIRY": "MOONBLAST",
}
TYPE_FALLBACK_PHYS = {
    "NORMAL": "BODYSLAM", "FIRE": "FLAREBLITZ", "WATER": "WATERFALL", "ELECTRIC": "WILDCHARGE",
    "GRASS": "LEAFBLADE", "ICE": "ICICLECRASH", "FIGHTING": "CLOSECOMBAT", "POISON": "POISONJAB",
    "GROUND": "EARTHQUAKE", "FLYING": "BRAVEBIRD", "PSYCHIC": "ZENHEADBUTT", "BUG": "XSCISSOR",
    "ROCK": "STONEEDGE", "GHOST": "SHADOWCLAW", "DRAGON": "DRAGONCLAW", "DARK": "CRUNCH", "STEEL": "IRONHEAD",
    "FAIRY": "PLAYROUGH",
}
WEATHER_OF = {"WATER": "rain", "FIRE": "sun", "ROCK": "sand", "GROUND": "sand", "ICE": "hail"}
WEATHER_NAME = {"rain": ["폭우가 쏟아진다", "비구름이 몰려온다"], "sun": ["햇살이 이글거린다", "대지가 달아오른다"],
                "sand": ["모래바람이 몰아친다", "대지가 들끓는다"], "hail": ["싸라기눈이 내린다", "눈보라가 몰아친다"]}

# 폼 체인지 (도감 forms · megas 에 있는 것만): 종 번호 -> [(도감 열쇠, 폼 이름, 예고 글)]
FORMS = {
    150: [("MEWTWO_MEGA_X", "메가뮤츠X", "메가진화한다!"), ("MEWTWO_MEGA_Y", "메가뮤츠Y", "메가진화한다!")],
    380: [("LATIAS_MEGA", "메가라티아스", "메가진화한다!")],
    381: [("LATIOS_MEGA", "메가라티오스", "메가진화한다!")],
    382: [("KYOGRE_PRIMAL", "원시회귀", "원시의 힘으로 돌아간다")],
    383: [("GROUDON_PRIMAL", "원시회귀", "원시의 힘으로 돌아간다")],
    384: [("RAYQUAZA_MEGA", "메가레쿠쟈", "하늘이 갈라진다!")],
    483: [("DIALGA_ORIGIN", "오리진폼", "본모습을 드러낸다")],
    484: [("PALKIA_ORIGIN", "오리진폼", "본모습을 드러낸다")],
    485: [("HEATRAN_MEGA", "메가히드런", "메가진화한다!")],
    487: [("GIRATINA_ORIGIN", "오리진폼", "본모습을 드러낸다")],
    641: [("TORNADUS_THERIAN", "영물폼", "진짜 모습을 드러낸다")],
    642: [("THUNDURUS_THERIAN", "영물폼", "진짜 모습을 드러낸다")],
    645: [("LANDORUS_THERIAN", "영물폼", "진짜 모습을 드러낸다")],
    718: [("ZYGARDE_COMPLETE", "퍼펙트폼", "세포가 모여든다")],
    888: [("ZACIAN_CROWNED", "검왕", "녹슨 검이 빛난다")],
    889: [("ZAMAZENTA_CROWNED", "방패왕", "녹슨 방패가 빛난다")],
    905: [("ENAMORUS_THERIAN", "영물폼", "진짜 모습을 드러낸다")],
}

# ★ 별 숫자 묶음 (★1 ~ ★5)
EVERY_NUKE = [42, 40, 38, 35, 32]
TELE_NUKE = [4, 4, 3.5, 3.5, 3]
EVERY_MECH = [32, 30, 28, 26, 24]
TELE_MECH = [3.5, 3.5, 3, 3, 2.5]


def bst(sp):
    b = sp["base"]
    return sum(b.values()) if isinstance(b, dict) else sum(b)


def pool(raw):
    """후보 전설 (도감 순)."""
    out = []
    for s in raw["species"]:
        if s.get("legendary") and bst(s) >= MIN_BST and s["num"] not in MYTHICAL | PARADOX:
            out.append(s)
    return out


def eul(word, kind="을"):
    return word + K.josa(word, kind)


# ---------------------------------------------------------------- 기술
def _main_cat(sp):
    b = sp["base"]
    return "physical" if b["atk"] >= b["spa"] else "special"


def _mixed(sp):
    b = sp["base"]
    hi, lo = max(b["atk"], b["spa"]), min(b["atk"], b["spa"])
    return lo >= hi * 0.85


def _learn(sp, level):
    return [k for k in P.learnable_moves(sp, level)]


def _score(dex, sp, k, md):
    pw = md.get("power") or 0
    acc = md.get("acc") or 100
    stab = 1.5 if md["type"] in sp["types"] else 1.0
    cat = 1.0 if (md["cat"] == _main_cat(sp) or _mixed(sp)) else 0.7
    hits = md.get("hits") or [1, 1]
    nh = (hits[0] + hits[1]) / 2.0 if isinstance(hits, list) and len(hits) == 2 else 1.0
    return pw * nh * acc / 100.0 * stab * cat


def regular_ok(dex, k):
    md = dex.move(k)
    if not md or not md.get("power") or md.get("cat") == "status" or k in NOT_REGULAR:
        return False
    flags = md.get("flags") or []
    if "charge" in flags or "recharge" in flags:
        return False
    if (md.get("acc") or 100) < 70:
        return False
    hits = md.get("hits") or [1, 1]
    if (md.get("power") or 0) * (hits[-1] if isinstance(hits, list) else 1) < 50:
        return False
    return TB.works(md)


def special_ok(dex, k):
    md = dex.move(k)
    return bool(md and md.get("power") and md.get("cat") != "status" and k not in NOT_SPECIAL)


def boss_moves(dex, sp, level=100):
    """보스 기술 넷: 타입마다 가장 센 자속 하나씩 → 겹치지 않는 타입의 견제기 → 모자라면 타입 기본기."""
    learn = [k for k in _learn(sp, level) if regular_ok(dex, k)]
    scored = sorted(learn, key=lambda k: -_score(dex, sp, k, dex.move(k)))
    out, used = [], set()
    for t in sp["types"]:
        for k in scored:
            if dex.move(k)["type"] == t and k not in out:
                out.append(k)
                used.add(t)
                break
    for k in scored:
        if len(out) >= 4:
            break
        t = dex.move(k)["type"]
        if t not in used and k not in out:
            out.append(k)
            used.add(t)
    for k in scored:
        if len(out) >= 4:
            break
        if k not in out:
            out.append(k)
    phys = _main_cat(sp) == "physical"
    for t in sp["types"]:
        if len(out) >= 3:
            break
        fb = (TYPE_FALLBACK_PHYS if phys else TYPE_FALLBACK).get(t)
        if fb and fb not in out and dex.move(fb):
            out.append(fb)
    return out[:4]


RARE = {}          # 기술 -> 그 기술을 레벨업으로 배우는 종 수 (main 이 채운다). 둘 이하면 전용기로 본다


def signature(dex, sp, level=100, avoid=()):
    """대기술: 배우는 기술 중 가장 센 자속, 전용기(배우는 종이 둘 이하)는 x1.6 (모으기 · 반동 휴식이 붙어도 된다 -
    엔진이 바로 쏜다)."""
    def val(k):
        rare = 1.6 if RARE.get(k, 99) <= 2 else 1.0
        return (_score(dex, sp, k, dex.move(k)) * rare, dex.move(k).get("power") or 0)
    cands = [k for k in _learn(sp, level) if special_ok(dex, k) and dex.move(k)["type"] in sp["types"]
             and k not in avoid]
    if not cands:
        cands = [k for k in _learn(sp, level) if special_ok(dex, k) and k not in avoid]
    if not cands:
        return None
    return max(cands, key=val)


def weak_types(dex, sp):
    """보스를 세게 치는 공격 타입 (배율 큰 차례)."""
    out = []
    for t in RF_TYPES:
        e = dex.effectiveness(t, sp["types"])
        if e >= 2:
            out.append((e, t))
    out.sort(key=lambda x: -x[0])
    return [t for _, t in out]


RF_TYPES = ["NORMAL", "FIRE", "WATER", "ELECTRIC", "GRASS", "ICE", "FIGHTING", "POISON", "GROUND", "FLYING",
            "PSYCHIC", "BUG", "ROCK", "GHOST", "DRAGON", "DARK", "STEEL", "FAIRY"]


def _pw(power, base=(0.85, 0.95, 1.05, 1.15, 1.25)):
    """대기술 위력 배율: 기술 위력이 셀수록 낮춘다 (위력 130 언저리가 1.0)."""
    f = max(0.75, min(1.3, 130.0 / max(60, power or 100)))
    return [round(x * f, 2) for x in base]


# ---------------------------------------------------------------- 패턴
def generate(dex, sp, rng):
    """한 전설의 후보 자료 {num, name, species, moves, patterns, boardPost, gen}."""
    name = sp["kr"]
    types = list(sp["types"])
    b = sp["base"]
    fast, slow = b["spe"] >= 100, b["spe"] <= 85
    bulky = (b["def"] + b["spd"]) / 2.0 >= 110
    moves = boss_moves(dex, sp)
    sig = signature(dex, sp)
    sig_md = dex.move(sig)
    second = signature(dex, sp, avoid=(sig,)) or sig
    weak = weak_types(dex, sp)
    pats, kinds, hints = [], [], []

    def add(p, hint=None):
        pats.append(p)
        kinds.append(p["kind"])
        if hint and p.get("stars", 1) <= 2:
            hints.append(hint)

    # ★1 - 날씨 / 슬로스타트
    wtype = next((WEATHER_OF[t] for t in types if t in WEATHER_OF), None)
    if wtype and rng.random() < 0.8:
        add({"id": "w1", "kind": "weather", "name": rng.choice(WEATHER_NAME[wtype]), "stars": 1,
             "trigger": {"time": 0}, "tele": 0, "params": {"weather": wtype, "pulses": 8}},
            {"rain": "균열 너머로 비가 그치지 않습니다.", "sun": "균열 주변의 공기가 뜨겁게 달아올라 있습니다.",
             "sand": "균열 안쪽에서 모래바람이 끊임없이 불어옵니다.",
             "hail": "균열에 가까이 갈수록 손끝이 얼어붙습니다."}[wtype])
    elif slow and bst(sp) >= 660 and rng.random() < 0.5:
        add({"id": "wk", "kind": "wake", "name": "잠든 %s" % name, "stars": 1, "trigger": {"time": 0}, "tele": 0,
             "params": {"secs": [45, 45, 40, 35, 30], "slow": 0.5, "fast": [1.3, 1.3, 1.4, 1.5, 1.6],
                        "stats": {"atk" if _main_cat(sp) == "physical" else "spa": 1, "spe": 1}, "hp": 0.6}},
            "처음에는 잠든 듯 느리지만, 깨어나면 사납게 몰아친다고 합니다.")

    # ★1 - 대기술 (+ 빈틈)
    nuke_name = rng.choice(["%s 준비한다!" % eul(sig_md["kr"]), "%s의 기운이 차오른다" % sig_md["kr"],
                            "거대한 %s!" % sig_md["kr"]])
    add({"id": "n1", "kind": "nuke", "name": nuke_name, "stars": 1,
         "trigger": {"every": EVERY_NUKE, "from": rng.choice([25, 30, 35, 40])}, "tele": TELE_NUKE,
         "params": {"move": sig, "power": _pw(sig_md.get("power"))}},
        "때때로 모두를 덮치는 큰 공격이 옵니다. 이름이 먼저 보이니 놓치지 마세요.")
    if rng.random() < 0.6:
        add({"id": "g1", "kind": "gap", "name": rng.choice(["%s%s 숨을 고른다" % (name, K.josa(name, "이")),
                                                             "반동으로 움직이지 못한다", "빈틈이 생겼다!"]),
             "stars": 1, "trigger": {"after": "n1"}, "tele": 0,
             "params": {"secs": [6, 5, 5, 4, 4], "mult": 1.5}},
            "큰 공격 뒤에는 잠시 움직임이 멎는 듯합니다.")

    # 장치 후보 (무게)
    def mech(kind, star, trig=None):
        if kind == "mark":
            mv = second
            redirect = "GHOST" not in types or rng.random() < 0.5
            pick = rng.choice(["top", "top", "random", "low"])
            return ({"id": "m%d" % star, "kind": "mark",
                     "name": rng.choice(["%s 조준!" % dex.move(mv)["kr"], "%s의 시선이 꽂힌다" % name,
                                         "누군가를 노려본다…"]),
                     "stars": star, "trigger": trig or {"every": EVERY_MECH, "from": rng.choice([15, 20, 25, 30])},
                     "tele": TELE_MECH,
                     "params": {"move": mv, "power": [1.3, 1.45, 1.6, 1.8, 2.0], "pick": pick, "redirect": redirect}},
                    "한 사람만 노리는 공격이 있습니다." + ("" if redirect else " 대신 맞아 줄 수는 없다고 합니다."))
        if kind == "stance":
            return ({"id": "s%d" % star, "kind": "stance",
                     "name": rng.choice(["%s의 눈이 빛난다" % name, "거울 같은 기운", "기운이 몸을 감싼다"]),
                     "stars": star, "trigger": trig or {"every": [30, 28, 26, 24, 22], "from": rng.choice([15, 20])},
                     "tele": [3, 3, 2.5, 2, 2],
                     "params": {"cat": "alt", "first": rng.choice(["physical", "special"]),
                                "secs": [8, 8, 9, 10, 10], "ratio": [0.6, 0.8, 1.0, 1.0, 1.2]}},
                    "어떤 때에는 공격이 그대로 되돌아온다는 보고가 있습니다.")
        if kind == "absorb":
            t = weak[0] if star == 1 or len(weak) < 2 else weak[1]
            tk = dex.type_name(t)
            return ({"id": "a%d" % star, "kind": "absorb",
                     "name": rng.choice(["%s의 힘을 삼킨다" % tk, "%s 기술이 빨려 들어간다" % tk]),
                     "stars": star, "trigger": trig or {"every": 50, "from": rng.choice([20, 30, 40])}, "tele": 2,
                     "params": {"type": t, "secs": [10, 10, 12, 12, 14]}},
                    "약점이라고 믿었던 힘을 오히려 먹어 치운다고 합니다.")
        if kind == "freeze":
            return ({"id": "fz%d" % star, "kind": "freeze", "name": rng.choice(["얼음 표식", "냉기가 누군가를 감싼다"]),
                     "stars": star, "trigger": trig or {"every": EVERY_MECH, "from": 18}, "tele": [3, 3, 3, 2.5, 2.5],
                     "params": {"count": [1, 1, 1, 2, 2], "secs": [12, 12, 12, 14, 15], "guard": True}},
                    "동료가 얼어붙는 일이 있습니다. 불꽃이 필요할지도 모릅니다.")
        if kind == "channel":
            fail = rng.choice([{"kind": "nuke", "move": sig, "power": 1.3, "guard": True},
                               {"kind": "heal", "ratio": 0.2},
                               {"kind": "boost", "stats": {"atk": 1, "spa": 1}}])
            return ({"id": "c%d" % star, "kind": "channel",
                     "name": rng.choice(["기를 모은다", "%s 끌어모은다" % eul(dex.type_name(sp["types"][0]) + "의 기운"),
                                         "기운이 소용돌이친다"]),
                     "stars": star, "trigger": trig or {"hp": rng.choice([0.6, 0.5, 0.4])}, "tele": 2,
                     "params": {"secs": 10, "need": [2, 2, 3, 3, 4] if star >= 3 else [2, 2, 2, 3, 3], "fail": fail}},
                    "기를 모으는 동안에는 여러 갈래의 공격이 필요하다고 합니다.")
        if kind == "room":
            return ({"id": "r%d" % star, "kind": "room", "name": rng.choice(["세계가 뒤집힌다", "시공이 뒤틀린다"]),
                     "stars": star, "trigger": trig or {"hp": 0.5}, "tele": 2,
                     "params": {"secs": [12, 12, 14, 15, 16]}},
                    "세계가 뒤집힌 듯 느린 것이 빨라진다는 기록이 있습니다.")
        if kind == "haste":
            return ({"id": "h%d" % star, "kind": "haste",
                     "name": rng.choice(["%s%s 빨라진다" % (name, K.josa(name, "이")), "점점 빨라진다…"]),
                     "stars": star, "trigger": trig or {"hp": rng.choice([0.5, 0.4, 0.35])}, "tele": 2,
                     "params": {"every": 15, "step": 0.1, "max": [1.3, 1.3, 1.4, 1.5, 1.6]}},
                    "시간이 지날수록 빨라진다고 합니다.")
        if kind == "shield":
            return ({"id": "sh%d" % star, "kind": "shield",
                     "name": rng.choice(["보호막을 두른다", "단단한 껍질", "%s의 방벽" % name]),
                     "stars": star, "trigger": trig or {"hp": rng.choice([0.5, 0.4, 0.3])}, "tele": 2,
                     "params": {"secs": [15, 15, 15, 14, 13]}},
                    "단단한 막이 섭니다. 제때 깨지 못하면 큰일이 난다고 합니다.")
        if kind == "rewind":
            return ({"id": "rw%d" % star, "kind": "rewind", "name": "시간이 되감긴다…",
                     "stars": star, "trigger": trig or {"time": [90, 90, 80, 75, 70]}, "tele": 5,
                     "params": {"above": [0.5, 0.45, 0.4, 0.35, 0.3], "back": 30}},
                    "정해진 때가 되면 시간을 되돌리는 듯한 현상이 관측됐습니다.")
        raise ValueError(kind)

    def weights(star):
        w = {"mark": 3, "stance": 2, "absorb": 2 if weak else 0, "channel": 1.5}
        if "ICE" in types:
            w["freeze"] = 4
        if star >= 3:
            w["shield"] = 2 if bulky or "STEEL" in types or "ROCK" in types else 1
            w["room"] = 2 if slow else 0.5
            w["haste"] = 2 if fast else 0.7
            if any(t in types for t in ("PSYCHIC", "STEEL", "DRAGON")):
                w["rewind"] = 0.6
        for k in kinds:
            w.pop(k, None)
        return w

    def pick(star):
        w = weights(star)
        ks = list(w)
        return rng.choices(ks, weights=[w[k] for k in ks])[0]

    # ★1 장치
    p, h = mech(pick(1), 1)
    add(p, h)
    # ★2 폼 체인지 (있으면), 없으면 장치
    forms = FORMS.get(sp["num"])
    if forms:
        key, fname, tele = rng.choice(forms)
        add({"id": "f1", "kind": "form", "name": tele, "stars": 2, "trigger": {"hp": rng.choice([0.6, 0.5])},
             "tele": 3, "params": {"name": fname, "species": key}},
            "어느 순간 모습이 바뀐다는 기록이 있습니다.")
        if rng.random() < 0.5:
            k = pick(3)
            p, h = mech(k, 3, {"after": "f1", "delay": 2})
            add(p, h)
    else:
        p, h = mech(pick(2), 2)
        add(p, h)
    # ★3 장치 하나 더
    if sum(1 for q in pats if q.get("stars", 1) == 3) == 0:
        p, h = mech(pick(3), 3)
        add(p, h)
    # ★4 분노
    st = "atk" if _main_cat(sp) == "physical" else "spa"
    add({"id": "rg", "kind": "rage", "name": rng.choice(["%s의 분노" % name, "%s%s 격노한다" % (name, K.josa(name, "이"))]),
         "stars": 4, "trigger": {"hp": 0.25}, "tele": 0, "params": {"stats": {st: 2} if not _mixed(sp)
                                                                     else {"atk": 1, "spa": 1}}})
    # ★5 하나 더 (보호막 · 가속 · 끊기 중 아직 없는 것)
    left = [k for k in ("shield", "haste", "channel") if k not in kinds]
    if left:
        k = rng.choice(left)
        trig = {"hp": 0.45} if k in ("shield", "channel") else {"hp": 0.4}
        p, h = mech(k, 5, trig)
        add(p, h)
    out = {"num": sp["num"], "name": name, "species": sp["internal"], "moves": moves, "patterns": pats,
           "gen": {"kinds": kinds}}
    rng.shuffle(hints)
    out["boardPost"] = {"subtitle": _subtitle(dex, sp, rng),
                        "body": "\n".join(["균열 너머에서 %s의 모습이 관측되었습니다." % name, ""]
                                          + ["· " + x for x in hints[:3]]
                                          + ["", "더 깊은 균열(★)일수록 낯선 현상이 늘어난다고 합니다. "
                                                 "관측소는 여러분의 공략을 기다립니다.", "", "— 균열 관측소"])}
    return out


SUBTITLES = {
    "WATER": ["그치지 않는 비", "깊은 바다의 소리"], "FIRE": ["타오르는 하늘", "녹아내린 대지"],
    "ELECTRIC": ["번개가 머무는 곳", "찌릿한 공기"], "GRASS": ["숲의 숨결", "뻗어 나오는 뿌리"],
    "ICE": ["얼어붙은 시간", "하얀 침묵"], "FIGHTING": ["단련된 의지", "부딪히는 주먹"],
    "POISON": ["번지는 독", "탁한 안개"], "GROUND": ["갈라진 대지", "흔들리는 땅"],
    "FLYING": ["높은 하늘의 그림자", "몰아치는 바람"], "PSYCHIC": ["거울 같은 눈", "들리지 않는 목소리"],
    "BUG": ["작은 날갯짓"], "ROCK": ["굳어 버린 고대", "바위의 심장"], "GHOST": ["뒤집힌 세계", "그림자의 문"],
    "DRAGON": ["용의 숨", "오래된 비늘"], "DARK": ["밤의 날개", "빛을 삼키는 것"], "STEEL": ["강철의 고동", "멈춘 시계"],
    "FAIRY": ["반짝이는 꿈", "꽃이 피는 균열"], "NORMAL": ["잠든 거인", "거대한 발소리"],
}


def _subtitle(dex, sp, rng):
    t = rng.choice(sp["types"])
    return rng.choice(SUBTITLES.get(t) or ["이름 없는 그림자"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--only", default="", help="쉼표로 도감 번호 (그 전설만)")
    ap.add_argument("--variants", default="a", help="쉼표로 갈래 이름 - 전설마다 갈래 수만큼 따로 뽑는다 (서버가 하나를 고른다)")
    a = ap.parse_args()
    raw = json.load(open(os.path.join(DATA, "pokedex.json"), encoding="utf-8"))
    dex = P.Pokedex.load(os.path.join(DATA, "pokedex.json"))
    rng = random.Random(a.seed) if a.seed is not None else random.SystemRandom()
    for s in raw["species"]:
        for k in set(mv for _, mv in s.get("moves") or []):
            RARE[k] = RARE.get(k, 0) + 1
    only = {int(x) for x in a.only.split(",") if x.strip()}
    out, bad = [], 0
    for sp in pool(raw):
        if only and sp["num"] not in only:
            continue
        for v in [x.strip() for x in a.variants.split(",") if x.strip()]:
            leg = generate(dex, sp, rng)
            leg["v"] = v
            probs = RF.validate_legend(leg, dex)
            if probs:
                bad += 1
                print("%s %s %s" % (sp["kr"], v, probs))
                continue
            out.append(leg)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("%d 후보 (문제 %d) -> %s" % (len(out), bad, a.out))


if __name__ == "__main__":
    main()
