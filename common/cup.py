# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 뽑기 — 순수 계산 (DB · 시계 · 화면을 모른다).

세팅 자료(server/data/cup_sets.json)는 tools/build_cup_sets.py 가 만든다. **같은 포켓몬은
누구에게나 같은 세팅이다** - 뽑기 운은 '어떤 포켓몬인가' 까지만이고, 도구만 후보 셋 가운데
하나를 받는다 (한 파티 안에서 안 겹치게. 실시간 배틀은 같은 도구를 쥔 둘째 마리의 도구를 뺀다).

뽑힐 확률은 후보 전체에 고르다. 등급은 연출과 확률표에만 쓴다.
"""
import json

from . import pokelogic as P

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
