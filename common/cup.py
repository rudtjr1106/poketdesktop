# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 뽑기 — 순수 계산 (DB · 시계 · 화면을 모른다).

세팅 자료(server/data/cup_sets.json)는 tools/build_cup_sets.py 가 만든다. 같은 포켓몬은 누구나 같은
세팅으로 시작하고(도구만 후보 셋 가운데 하나), 그 위에서 **기술과 도구를 직접 고른다** (2027-01-01 사용자 '포켓몬만
확정이고 기술들은 유저가 직접'). 가진 기술머신 · 도구와 상관없다 - 누구나 같은 것을 고를 수 있다.

    기술   그 종이 배우는 것 가운데 배틀에서 되는 것 전부 (pool). 서로 다른 넷, 공격 기술 하나 이상 (check_moves)
    도구   배틀에서 되는 지니는 도구 (items_for). 한 파티에 같은 것은 하나 - 동료 것을 고르면 바꿔 든다 (equip)
    성격 · 노력치   고른 기술에 맞춰 저절로 (fit). 추천 기술 그대로면 추천값 그대로. 특성은 안 바뀐다

뽑힐 확률은 후보 전체에 고르다. 등급은 연출과 확률표에만 쓴다.
"""
import json

from . import attackfx as AF
from . import held as H
from . import movecalc as MC
from . import pokelogic as P
from . import trainer_battle as TB

NAME = "랜덤 배틀컵"          # 이벤트 이름은 여기 한 곳에만 적는다
WIN_MAX = 10                  # 이만큼 이기면 완주
LOSS_MAX = 3                  # 이만큼 지면 끝
LEVEL = 50
TEAM = 6
IV = 31

GRADES = ("S", "A", "B", "C")
GRADE_FROM = (("S", 600), ("A", 520), ("B", 450))      # 종족값이 이 이상이면. 그 아래는 C

# 후보 셋이 다른 포켓몬과 다 겹쳤을 때 쥐여 주는 것. 어떤 세팅이 지녀도 손해가 없는 것만
# (구애 도구 · 돌격조끼처럼 기술을 가리는 것은 안 된다). 파티 수만큼 있어서 늘 하나는 남는다.
SPARE_ITEMS = ("SITRUSBERRY", "LUMBERRY", "FOCUSSASH", "LEFTOVERS", "EXPERTBELT", "SHELLBELL")


def load(path):
    """{"종": {"ability", "nature", "evs": {여섯 칸}, "moves": [넷], "items": [셋], "gender"}}"""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def grade(sp):
    """도감 한 줄 -> 등급. 전설 · 환상은 종족값과 상관없이 S."""
    if sp.get("legendary"):
        return "S"
    total = P.Pokedex.bst(sp)
    for g, at_least in GRADE_FROM:
        if total >= at_least:
            return g
    return "C"


def odds(sets, dex):
    """{"S": (후보 수, 한 장이 그 등급일 비율), "A": ..., "B": ..., "C": ...}"""
    count = dict((g, 0) for g in GRADES)
    for key in sets:
        count[grade(dex.get(key))] += 1
    total = float(len(sets) or 1)
    return dict((g, (count[g], count[g] / total)) for g in GRADES)


def draw(sets, dex, rng):
    """여섯 마리를 고르게, 같은 종 없이 뽑는다. 종족값이 낮은 것부터 (가장 센 카드가 마지막에 열린다)."""
    picked = rng.sample(sorted(sets), TEAM)
    picked.sort(key=lambda k: P.Pokedex.bst(dex.get(k)))
    return [mon_of(k, sets, item) for k, item in zip(picked, _deal_items(picked, sets, rng))]


def mon_of(species, sets, item):
    """Fighter 가 먹는 포켓몬. DB 의 포켓몬이 아니라서 id 가 없다."""
    s = sets[species]
    return {
        "species": species, "level": LEVEL,
        "ivs": dict((k, IV) for k in P.STATS), "evs": dict(s["evs"]),
        "nature": s["nature"], "ability": s["ability"], "moves": list(s["moves"]),
        "held": item, "gender": s.get("gender") or "N", "nickname": None, "shiny": False,
        "happiness": 255,
    }


def _deal_items(picked, sets, rng):
    """파티 안에서 안 겹치게 도구를 나눈다.

    저마다 후보를 섞은 차례로 받고, 이미 나간 도구면 그것을 받은 쪽이 다른 후보로 비켜 줄 수 있는지 본다
    (이분 매칭). 그래도 못 받으면 SPARE_ITEMS 에서 남은 것을 준다.
    """
    wants = [rng.sample(list(sets[k]["items"]), len(sets[k]["items"])) for k in picked]
    owner = {}                                       # 도구 -> 받은 자리

    def give(i, tried):
        for item in wants[i]:
            if item in tried:
                continue
            tried.add(item)
            if item not in owner or give(owner[item], tried):
                owner[item] = i
                return True
        return False

    for i in range(len(picked)):
        give(i, set())
    out = [None] * len(picked)
    for item, i in owner.items():
        out[i] = item
    spare = [it for it in SPARE_ITEMS if it not in owner]
    return [it or spare.pop(0) for it in out]


# ---------------------------------------------------------------- 직접 고르기: 기술
MOVES = 4
# (올리는 칸, 내리는 칸) -> 성격
UP = {("atk", "spa"): "ADAMANT", ("spe", "spa"): "JOLLY", ("spa", "atk"): "MODEST", ("spe", "atk"): "TIMID",
      ("atk", "def"): "LONELY", ("atk", "spd"): "NAUGHTY", ("spa", "def"): "MILD", ("spa", "spd"): "RASH",
      ("spe", "def"): "HASTY", ("spe", "spd"): "NAIVE", ("atk", "spe"): "BRAVE", ("spa", "spe"): "QUIET",
      ("def", "atk"): "BOLD", ("def", "spa"): "IMPISH", ("spd", "atk"): "CALM", ("spd", "spa"): "CAREFUL",
      ("def", "spe"): "RELAXED", ("spd", "spe"): "SASSY"}
FAST = 95                      # 스피드 종족값이 이 이상이면 스피드에 노력치를 준다 (build_cup_sets 의 잰 값)
VARIABLE_POWER = 70            # 위력이 공식으로 정해지는 기술(자이로볼 · 풀묶기 ...)을 견줄 때 쓰는 값


def pool(dex, sp, tm_moves):
    """이 종이 고를 수 있는 기술: 레벨업(전 레벨) + 기술머신(tm_moves) 가운데 배틀에서 되는 것."""
    return sorted(k for k in set(m for _lv, m in sp["moves"]) | set(tm_moves) if TB.works(dex.move(k)))


def check_moves(dex, can, moves):
    """고른 기술 넷을 본다. 안 되면 ValueError(까닭)."""
    moves = list(moves or [])
    if len(moves) != MOVES or len(set(moves)) != MOVES:
        raise ValueError("서로 다른 기술 %d개를 골라 주세요." % MOVES)
    bad = [m for m in moves if m not in can]
    if bad:
        raise ValueError("이 포켓몬이 쓸 수 없는 기술이 있습니다: %s" % ", ".join(dex.move_name(m) for m in bad if dex.move(m)))
    if not any(MC.attacks(dex.move(m)) for m in moves):
        raise ValueError("공격 기술이 하나는 있어야 합니다.")


def _uses_stat(dex, k):
    """내 공격 · 특수공격으로 때리는 기술인가 (정해진 데미지 · 바디프레스 · 속임수는 아니다)."""
    return MC.attacks(dex.move(k)) and k not in MC.FIXED and k not in AF.ATK_BY_DEF and k not in AF.ATK_BY_FOE


def spread(dex, sp, moves, main, role):
    """(노력치, 성격). 안 쓰는 공격을 내리고, 둘 다 쓰면 약한 방어(느린 쪽은 스피드)를 내린다."""
    b = sp["base"]
    evs = dict((k, 0) for k in P.STATS)
    cats = set(dex.move(k)["cat"] for k in moves if _uses_stat(dex, k))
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


def _role(evs):
    """세팅의 노력치 -> 역할 (spread 를 거꾸로)."""
    if evs["spe"] == 252:
        return "fast"
    return "bulky" if 252 in (evs["atk"], evs["spa"]) else "wall"


def fit(dex, sp, rec, moves):
    """고른 기술에 맞는 (노력치, 성격). rec 은 그 종의 추천 세팅 - 추천 기술 그대로면 추천값 그대로다.

    물리 · 특수 가운데 더 세게 때리는 쪽에 준다 (위력 x 자속 x 그 종족값의 합). 단단한 종은 변화기가 둘 이상이면 계속
    버티는 쪽으로, 아니면 때리는 쪽으로. 내 공격으로 때리는 기술이 하나도 없으면(나이트헤드 + 변화기 셋) 버티는 쪽이다.
    """
    if set(moves) == set(rec["moves"]):
        return dict(rec["evs"]), rec["nature"]
    score = {"atk": 0.0, "spa": 0.0}
    for k in moves:
        if _uses_stat(dex, k):
            md = dex.move(k)
            stat = "atk" if md["cat"] == "physical" else "spa"
            score[stat] += (md.get("power") or VARIABLE_POWER) * (1.5 if md["type"] in sp["types"] else 1.0) * sp["base"][stat]
    main = max(("atk", "spa"), key=lambda k: (score[k], sp["base"][k]))
    role = _role(rec["evs"])
    if not any(score.values()):
        role = "wall"
    elif role == "wall" and sum(1 for k in moves if not MC.attacks(dex.move(k))) < 2:
        role = "fast" if sp["base"]["spe"] >= FAST else "bulky"
    return spread(dex, sp, moves, main, role)


# ---------------------------------------------------------------- 직접 고르기: 도구
PARADOX = ("PROTOSYNTHESIS", "QUARKDRIVE")
NO_HOLD = {"EVIOLITE",          # 다 진화한 종뿐이라 아무 일도 없다
           "GRISEOUSORB"}       # 기라티나의 모습이 바뀐다 (뽑은 포켓몬이 달라진다)


def can_hold(item, species, ability):
    """이 포켓몬이 고를 수 있는 도구인가 (메가스톤 · Z크리스탈은 held.ALL 에 없다)."""
    if item not in H.ALL or item in NO_HOLD or not H.effect_note(item):
        return False
    if item == "BOOSTERENERGY":
        return ability in PARADOX
    for table in (H.SPECIES_STAT, H.SPECIES_CRIT, H.SPECIES_POWER):
        if item in table:
            own = table[item] if table is H.SPECIES_CRIT else table[item][0]
            return species in own and item not in H.LOCKED
    if item in H.LOCKED or H.LOCKED_FOR.get(item) == species:                # 지니면 모습이 바뀐다
        return False
    return H.group(item) not in ("species", "train", "tera")


def items_for(catalog, species, ability):
    """도구 목록(catalog) 가운데 고를 수 있는 것."""
    return [k for k in sorted(catalog) if can_hold(k, species, ability)]


def equip(mons, i, item, sets):
    """i 번째가 item 을 지닌다 (None 이면 빈손). 동료가 지니고 있었으면 서로 바꾼다 - 내 것을 못 지니는 동료와, 내가
    빈손이었을 때는 그 동료의 추천 도구 가운데 남은 것을 준다. mons 를 고치고, 바뀐 동료의 자리를 돌려준다 (없으면 None)."""
    me = mons[i]
    if item is not None and not can_hold(item, me["species"], me["ability"]):
        raise ValueError("이 포켓몬이 지닐 수 없는 도구입니다.")
    old, me["held"] = me.get("held"), item
    other = next((n for n, m in enumerate(mons) if n != i and item and m.get("held") == item), None)
    if other is not None:
        m = mons[other]
        m["held"] = None
        if old and can_hold(old, m["species"], m["ability"]):
            m["held"] = old
        else:
            have = set(x.get("held") for x in mons)
            m["held"] = next(k for k in tuple(sets[m["species"]]["items"]) + SPARE_ITEMS if k not in have)
    return other
