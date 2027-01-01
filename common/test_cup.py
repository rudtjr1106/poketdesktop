# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 뽑기와 세팅 자료 검사.

    python common/test_cup.py

누구나 이 세팅으로 시작하므로(기술 · 도구는 바꿀 수 있다), 한 종의 세팅이 망가지면 그걸 뽑은 사람만 억울하다.
그래서 종마다 규칙(기술 · 노력치 · 특성 · 도구)을 다 보고, 기술과 도구는 **판을 실제로 한 턴
돌려서** 무슨 일이 일어나는지까지 본다 (도감에 있다고 엔진이 하는 것은 아니다).
"""
import collections
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from common import abilities as A                            # noqa: E402
from common import battle as B                               # noqa: E402
from common import cup                                       # noqa: E402
from common import held as H                                 # noqa: E402
from common import live_battle as LB                         # noqa: E402
from common import movecalc as MC                            # noqa: E402
from common import pokelogic as P                            # noqa: E402
from common import tera as TR                                # noqa: E402
from common import trainer_battle as TB                      # noqa: E402
from common import zmoves as ZM                              # noqa: E402

import build_cup_sets as BC                                  # noqa: E402

DATA = os.path.join(ROOT, "server", "data")
OK = FAIL = 0

# 쓰면 내가 쓰러지는 기술 (멸망의노래 · 길동무도 - 한 마리를 버리는 기술이다)
SELF_KO = {"SELFDESTRUCT", "EXPLOSION", "MISTYEXPLOSION", "MEMENTO", "FINALGAMBIT", "HEALINGWISH",
           "LUNARDANCE", "DESTINYBOND", "PERISHSONG"}


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


def read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def learnset(sp, tms):
    """레벨업(전 레벨) + 기술머신."""
    nos = tms["learn"].get(str(sp["num"]), [])
    return set(m for _lv, m in sp["moves"]) | set(tms["tms"][str(n)]["move"] for n in nos)


# ---------------------------------------------------------------- 자료
def check_sets(sets, dex, tms, items):
    print("=== 세팅 자료 ===")
    final = [s["internal"] for s in dex.species if not s.get("evo")]
    chk("더 진화하지 않는 종 = 후보 + 제외 목록 (빠진 종이 없다)",
        sorted(final) == sorted(list(sets) + list(BC.EXCLUDE)),
        sorted(set(final) ^ (set(sets) | set(BC.EXCLUDE))))
    chk("제외한 종마다 까닭이 있다", all(str(v).strip() for v in BC.EXCLUDE.values()))

    bad = collections.defaultdict(list)
    for key, s in sets.items():
        sp = dex.get(key)
        if not sp or sp.get("evo"):
            bad["종"].append(key)
            continue
        moves = s["moves"]
        if len(moves) != 4 or len(set(moves)) != 4:
            bad["기술 넷"].append(key)
        if not all(TB.works(dex.move(m)) for m in moves):
            bad["동작하는 기술"].append(key)
        if sum(1 for m in moves if MC.attacks(dex.move(m))) < 2:
            bad["공격 기술 둘"].append(key)
        if set(moves) & SELF_KO:
            bad["자폭류"].append(key)
        if not set(moves) <= learnset(sp, tms):
            bad["배울 수 있는 기술"].append((key, sorted(set(moves) - learnset(sp, tms))))
        evs = s["evs"]
        if set(evs) != set(P.STATS) or sum(evs.values()) > 510 or not all(0 <= v <= 252 for v in evs.values()):
            bad["노력치"].append((key, evs))
        if s["nature"] not in P.NATURE_BY_NAME:
            bad["성격"].append(key)
        if s["ability"] not in list(sp.get("abil") or []) + [sp.get("hidden")]:
            bad["특성"].append((key, s["ability"]))
        its = s["items"]
        if len(its) != 3 or len(set(its)) != 3:
            bad["도구 셋"].append((key, its))
        for it in its:
            # 금속코트처럼 진화 도구(cat=stone)이면서 지닐 수 있는 것이 있다 - 지닐 수 있는지는 held.ALL 이 정한다
            if it not in items or it not in H.ALL:
                bad["지니는 도구"].append((key, it))
            if H.is_mega_stone(it) or ZM.is_crystal(it) or TR.is_shard(it) or it in ("REDORB", "BLUEORB"):
                bad["메가 · Z · 테라 · 원시회귀 도구"].append((key, it))
            if dex.form_for({"species": key, "held": it}):
                bad["모습이 바뀌는 도구"].append((key, it))
        # 구애 도구 · 돌격조끼는 변화기를 못 쓰거나 거기에 묶인다
        if any(it in H.CHOICE or it == "ASSAULTVEST" for it in its) \
                and not all(MC.attacks(dex.move(m)) for m in moves):
            bad["변화기와 구애 · 돌격조끼"].append(key)
        if s.get("gender") not in ("M", "F", "N"):
            bad["성별"].append(key)
    for name in ("종", "기술 넷", "동작하는 기술", "공격 기술 둘", "자폭류", "배울 수 있는 기술", "노력치", "성격",
                 "특성", "도구 셋", "지니는 도구", "메가 · Z · 테라 · 원시회귀 도구", "모습이 바뀌는 도구",
                 "변화기와 구애 · 돌격조끼", "성별"):
        chk("%d종: %s" % (len(sets), name), not bad[name], bad[name][:8])
    dead = [(k, s["ability"]) for k, s in sets.items() if s["ability"] not in A.IMPLEMENTED
            and any(a in A.IMPLEMENTED for a in list(dex.get(k)["abil"]) + [dex.get(k).get("hidden")])]
    chk("엔진이 하는 특성이 있으면 그것을 쓴다", not dead, dead[:8])


# ---------------------------------------------------------------- 엔진에서 한 턴
DUMMIES = ("SNORLAX", "GARCHOMP", "CLEFABLE", "STARMIE", "TYRANITAR", "GENGAR", "SKARMORY", "VENUSAUR")


def dummy(key, moves):
    return {"species": key, "level": 50, "ivs": dict((k, 31) for k in P.STATS),
            "evs": dict((k, 252 if k == "hp" else 0) for k in P.STATS), "nature": "HARDY", "ability": None,
            "moves": moves, "held": "ORANBERRY", "gender": "M", "happiness": 255}


def turn_does(dex, mon, move, foe_key, seed):
    """이 기술을 한 턴(모으는 기술은 두 턴) 써서 일어난 일이 있나."""
    foe = dummy(foe_key, ["TACKLE"])
    lb = LB.LiveBattle(dex, (1, "a", [mon, dummy("BLISSEY", ["TACKLE"])]),
                       (2, "b", [foe, dummy("BLISSEY", ["TACKLE"])]), random.Random(seed))
    lb.start()
    me, he = lb.a.mon, lb.b.mon
    me.hp = max(1, me.maxhp // 2) if (dex.move(move) or {}).get("heal") or move in ("REST", "STRENGTHSAP") else me.hp
    before = json.dumps([he.hp, he.status, he.stages, he.cond, he.seeded, me.stages, me.hp, me.status,
                         lb.field.dump()], sort_keys=True, default=str)
    attack = MC.attacks(dex.move(move))
    for _turn in range(2):
        if lb.over or lb.phase() != "choose":
            break
        lb.a.choice, lb.b.choice = ("move", move), ("move", "TACKLE")
        ev = lb.resolve()
        if attack:
            if any(e.get("t") == "hit" and e.get("who") == "me" for e in ev):
                return True
        else:
            # 상대의 몸통박치기가 한 일은 빼고 본다 - 내 체력은 회복기일 때만 센다
            used = [i for i, e in enumerate(ev) if e.get("t") == "move" and e.get("who") == "me"]
            if used and not any("실패" in (e.get("text") or "") or e.get("t") in ("miss", "immune")
                                for e in ev[used[0]:used[0] + 3]):
                after = json.dumps([he.hp, he.status, he.stages, he.cond, he.seeded, me.stages, me.hp, me.status,
                                    lb.field.dump()], sort_keys=True, default=str)
                if after != before:
                    return True
    return False


def check_engine(sets, dex):
    print("\n=== 엔진에서 실제로 ===")
    dead, n = [], 0
    for key in sorted(sets):
        for mv in sets[key]["moves"]:
            n += 1
            mon = cup.mon_of(key, sets, None)
            if not any(turn_does(dex, mon, mv, d, seed) for seed in (1, 2, 3) for d in DUMMIES):
                dead.append((key, mv))
    chk("기술 %d개를 하나씩 써 보면 다 무슨 일이 일어난다" % n, not dead, dead[:12])

    used = set(it for s in sets.values() for it in s["items"])
    chk("도구 %d가지 모두 엔진이 하는 것 (빌더의 WORKING)" % len(used), used <= set(BC.WORKING),
        sorted(used - set(BC.WORKING)))


# ---------------------------------------------------------------- 뽑기
def check_draw(sets, dex):
    print("\n=== 뽑기 ===")
    seen = collections.Counter()
    bad = collections.defaultdict(int)
    for seed in range(2000):
        team = cup.draw(sets, dex, random.Random(seed))
        kinds = [m["species"] for m in team]
        helds = [m["held"] for m in team]
        bsts = [sum(dex.get(k)["base"].values()) for k in kinds]
        bad["여섯 마리"] += len(team) != 6
        bad["같은 종이 없다"] += len(set(kinds)) != len(kinds)
        bad["같은 도구가 없다"] += len(set(helds)) != len(helds) or not all(helds)
        bad["종족값 오름차순"] += bsts != sorted(bsts)
        bad["id 가 없다"] += any("id" in m for m in team)
        bad["도구는 그 종의 후보"] += any(m["held"] not in sets[m["species"]]["items"] for m in team)
        seen.update(kinds)
    for name in ("여섯 마리", "같은 종이 없다", "같은 도구가 없다", "종족값 오름차순", "id 가 없다"):
        chk("씨앗 2,000개: %s" % name, not bad[name], bad[name])
    chk("씨앗 2,000개: 도구가 후보 밖에서 나온 판은 0.5%% 안 (%d판)" % bad["도구는 그 종의 후보"],
        bad["도구는 그 종의 후보"] <= 10)
    chk("모든 종이 한 번은 나온다", set(seen) == set(sets), sorted(set(sets) - set(seen))[:8])
    mean = 12000.0 / len(sets)
    # 고르게 뽑으면 카이제곱은 자유도(종 수 - 1) 쯤이다. 표준편차(루트 2k)의 넷을 넘으면 치우친 것이다.
    chi = sum((seen[k] - mean) ** 2 / mean for k in sets)
    dof = len(sets) - 1
    chk("어느 종도 더 자주 나오지 않는다 (카이제곱 %.0f, 자유도 %d)" % (chi, dof),
        abs(chi - dof) < 4 * (2.0 * dof) ** 0.5)
    same = [json.dumps(cup.draw(sets, dex, random.Random(7)), sort_keys=True) for _ in range(2)]
    chk("같은 씨앗이면 같은 파티", same[0] == same[1])
    chk("SystemRandom 으로도 뽑힌다", len(cup.draw(sets, dex, random.SystemRandom())) == 6)

    # 도구 후보가 똑같은 여섯 마리만 있어도 도구는 안 겹친다
    six = dict((k, dict(sets[k], items=["LIFEORB", "LEFTOVERS", "LUMBERRY"])) for k in sorted(sets)[:6])
    helds = [m["held"] for m in cup.draw(six, dex, random.Random(1))]
    chk("후보가 겹쳐도 도구는 안 겹친다", len(set(helds)) == 6 and all(helds), helds)

    before = json.dumps(sets, sort_keys=True)
    m = cup.mon_of(sorted(sets)[0], sets, "LIFEORB")
    m["moves"].append("X")
    m["evs"]["hp"] = 1
    chk("뽑힌 포켓몬을 고쳐도 자료는 그대로다", json.dumps(sets, sort_keys=True) == before)
    m = cup.mon_of(sorted(sets)[0], sets, "LIFEORB")
    chk("Lv.50 · 개체값 31 · 도구", m["level"] == 50 and set(m["ivs"].values()) == {31}
        and set(m["ivs"]) == set(P.STATS) and m["held"] == "LIFEORB", m)
    # 그대로 실시간 판에 들어가서 저장했다 되살아난다
    a, b = cup.draw(sets, dex, random.Random(1)), cup.draw(sets, dex, random.Random(2))
    lb = LB.LiveBattle(dex, (1, "a", a), (2, "b", b), random.Random(3))
    lb.start()
    for _ in range(3):
        lb.resolve()
    again = LB.LiveBattle.load(dex, json.loads(json.dumps(lb.dump())))
    chk("실시간 배틀에서 싸우고 저장했다 되살아난다",
        [f.hp for f in again.a.team] == [f.hp for f in lb.a.team] and len(again.b.team) == 6)


# ---------------------------------------------------------------- 등급 · 확률
def check_grade(sets, dex):
    print("\n=== 등급 ===")

    def sp(total, legendary=False):
        return {"base": {"hp": total - 5, "atk": 1, "def": 1, "spa": 1, "spd": 1, "spe": 1}, "legendary": legendary}
    for total, want in ((600, "S"), (599, "A"), (520, "A"), (519, "B"), (450, "B"), (449, "C")):
        chk("종족값 %d 은 %s" % (total, want), cup.grade(sp(total)) == want, cup.grade(sp(total)))
    chk("전설은 종족값과 상관없이 S", cup.grade(sp(300, True)) == "S")
    odds = cup.odds(sets, dex)
    chk("등급은 S · A · B · C 차례", list(odds) == ["S", "A", "B", "C"], list(odds))
    chk("등급마다 센 수를 더하면 후보 수", sum(n for n, _p in odds.values()) == len(sets), odds)
    chk("비율을 더하면 1", abs(sum(p for _n, p in odds.values()) - 1) < 1e-9, odds)
    chk("비율 = 수 / 후보 수", all(abs(p - n / float(len(sets))) < 1e-9 for n, p in odds.values()))


# ---------------------------------------------------------------- 직접 고르기
def err(fn, *a):
    try:
        fn(*a)
    except ValueError as e:
        return str(e)
    return ""


def check_build(sets, dex, tms, items):
    print("\n=== 기술 · 도구 직접 고르기 ===")
    pools = dict((k, BC.learnset(dex, dex.get(k), tms)) for k in sets)
    bad = collections.defaultdict(list)
    for k, s in sets.items():
        sp = dex.get(k)
        if not set(s["moves"]) <= set(pools[k]) or err(cup.check_moves, dex, pools[k], s["moves"]):
            bad["추천 기술을 고를 수 있다"].append(k)
        if cup.fit(dex, sp, s, list(reversed(s["moves"]))) != (s["evs"], s["nature"]):
            bad["추천 기술이면 추천 노력치 · 성격 그대로"].append(k)
        can = cup.items_for(items, k, s["ability"])
        if not set(s["items"]) <= set(can) or not set(cup.SPARE_ITEMS) <= set(can):
            bad["추천 도구를 고를 수 있다"].append((k, sorted(set(s["items"]) - set(can))))
        odd = [i for i in can if dex.form_for({"species": k, "held": i}) or H.is_mega_stone(i) or ZM.is_crystal(i)
               or TR.is_shard(i) or i in H.LOCKED - {"BOOSTERENERGY"}]
        if odd:
            bad["모습이 바뀌는 도구는 못 고른다"].append((k, odd))
        rng = random.Random(k)
        for _ in range(6):
            mv = rng.sample(pools[k], 4)
            evs, nature = cup.fit(dex, sp, s, mv)
            if sum(evs.values()) > 510 or max(evs.values()) > 252 or set(evs) != set(P.STATS) or nature not in P.NATURE_BY_NAME:
                bad["아무 기술이나 골라도 노력치 · 성격이 맞는 꼴"].append((k, mv, evs, nature))
            for stat, cat in (("atk", "physical"), ("spa", "special")):
                if evs[stat] and not any(cup._uses_stat(dex, m) and dex.move(m)["cat"] == cat for m in mv):
                    bad["안 쓰는 공격에 노력치를 안 준다"].append((k, mv, evs))
    for name in ("추천 기술을 고를 수 있다", "추천 기술이면 추천 노력치 · 성격 그대로", "추천 도구를 고를 수 있다", "모습이 바뀌는 도구는 못 고른다",
                 "아무 기술이나 골라도 노력치 · 성격이 맞는 꼴", "안 쓰는 공격에 노력치를 안 준다"):
        chk("%d종: %s" % (len(sets), name), not bad[name], bad[name][:4])
    chk("종마다 고를 것이 스무 개 넘는다", min(map(len, pools.values())) > 20, min(map(len, pools.values())))

    g, sp = sets["GARCHOMP"], dex.get("GARCHOMP")
    evs, nature = cup.fit(dex, sp, g, ["DRACOMETEOR", "FIREBLAST", "EARTHPOWER", "SURF"])
    chk("물리 추천을 특수로 바꾸면 특수공격으로 옮긴다", (evs["atk"], evs["spa"], evs["spe"], nature) == (0, 252, 252, "TIMID"), (evs, nature))
    evs, nature = cup.fit(dex, sp, g, ["EARTHQUAKE", "OUTRAGE", "STONEEDGE", "FIREBLAST"])
    chk("  특수를 하나 섞으면 물리 그대로, 특수공격은 안 내린다", evs["atk"] == 252 and nature not in ("ADAMANT", "JOLLY"), (evs, nature))
    evs, nature = cup.fit(dex, dex.get("BLISSEY"), sets["BLISSEY"], ["SEISMICTOSS", "TOXIC", "SOFTBOILED", "THUNDERWAVE"])
    chk("  내 공격을 안 쓰는 기술뿐이면 버티는 쪽", evs["hp"] == 252 and not evs["atk"] and not evs["spa"], (evs, nature))

    can = pools["GARCHOMP"]
    for name, mv, word in (("세 개", ["EARTHQUAKE", "OUTRAGE", "STONEEDGE"], "4개"), ("겹침", ["EARTHQUAKE"] * 2 + ["OUTRAGE", "STONEEDGE"], "4개"),
                           ("없음", None, "4개"), ("못 배우는 기술", ["EARTHQUAKE", "OUTRAGE", "STONEEDGE", "SPORE"], "버섯포자"),
                           ("없는 이름", ["EARTHQUAKE", "OUTRAGE", "STONEEDGE", "NOPE"], "쓸 수 없는"),
                           ("공격 기술 없음", ["SWORDSDANCE", "STEALTHROCK", "TOXIC", "PROTECT"], "공격 기술")):
        chk("거절: " + name, word in err(cup.check_moves, dex, can, mv), err(cup.check_moves, dex, can, mv))
    hold = lambda i, k="GARCHOMP", ab="ROUGHSKIN": cup.can_hold(i, k, ab)      # noqa: E731
    chk("못 지니는 것: 메가스톤 · 가면 · 육성 도구 · 휘석 · 남의 전용 · 없는 것", not any(map(hold, (
        "GARCHOMPITE", "WELLSPRINGMASK", "POWERBRACER", "LUCKYEGG", "EVIOLITE", "LIGHTBALL", "ADAMANTORB", "REDORB", "NOPE"))))
    chk("전용 도구는 그 종만, 플레이트는 아르세우스만 못 지닌다", hold("LIGHTBALL", "PIKACHU", "STATIC") and hold("ADAMANTORB", "DIALGA", "PRESSURE")
        and hold("FLAMEPLATE") and not hold("FLAMEPLATE", "ARCEUS", "MULTITYPE"))
    chk("부스트에너지는 고대활성 · 쿼크차지만", hold("BOOSTERENERGY", "GREATTUSK", "PROTOSYNTHESIS") and not hold("BOOSTERENERGY"))

    def team(*helds):
        return [dict(cup.mon_of(k, sets, h)) for k, h in zip(("GARCHOMP", "BLISSEY", "DIALGA"), helds)]
    t = team("LIFEORB", "LEFTOVERS", "ADAMANTORB")
    chk("동료의 도구를 고르면 바꿔 든다", cup.equip(t, 0, "LEFTOVERS", sets) == 1
        and [m["held"] for m in t] == ["LEFTOVERS", "LIFEORB", "ADAMANTORB"], [m["held"] for m in t])
    t = team("LIFEORB", "LEFTOVERS", "ADAMANTORB")
    cup.equip(t, 2, "LEFTOVERS", sets)
    chk("  내 전용 도구는 동료가 못 지니니 동료는 추천 도구를 받는다", t[2]["held"] == "LEFTOVERS" and t[1]["held"] in
        tuple(sets["BLISSEY"]["items"]) + cup.SPARE_ITEMS and len(set(m["held"] for m in t)) == 3, [m["held"] for m in t])
    t = team(None, "LEFTOVERS", "ADAMANTORB")
    cup.equip(t, 0, "LEFTOVERS", sets)
    chk("  빈손이었어도 동료는 빈손이 안 된다", t[1]["held"] and t[1]["held"] != "LEFTOVERS", [m["held"] for m in t])
    chk("  빈손으로 둘 수 있다", cup.equip(t, 0, None, sets) is None and t[0]["held"] is None)
    chk("  못 지니는 것은 까닭", "지닐 수 없는" in err(cup.equip, t, 0, "LIGHTBALL", sets))

    # 아무렇게나 골라도 판이 끝까지 돈다 (엔진이 안 터진다)
    boom = []
    for seed in range(60):
        rng = random.Random(seed)
        two = []
        for _side in range(2):
            mons = cup.draw(sets, dex, rng)
            for i, m in enumerate(mons):
                m["moves"] = rng.sample(pools[m["species"]], 4)
                m["evs"], m["nature"] = cup.fit(dex, dex.get(m["species"]), sets[m["species"]], m["moves"])
                cup.equip(mons, i, rng.choice(cup.items_for(items, m["species"], m["ability"])), sets)
            if len(set(m["held"] for m in mons)) != 6:
                boom.append((seed, "도구가 겹친다"))
            two.append(mons)
        try:
            lb = LB.LiveBattle(dex, (1, "a", two[0]), (2, "b", two[1]), random.Random(seed))
            lb.start()
            for _turn in range(160):
                if lb.over:
                    break
                lb.resolve()
        except Exception as e:                              # noqa: BLE001
            boom.append((seed, repr(e)))
    chk("아무 기술 · 도구로 짠 파티 60판이 탈 없이 돈다", not boom, boom[:3])


def main():
    dex = P.Pokedex.load(os.path.join(DATA, "pokedex.json"))
    H.register_megas(dex)
    sets = cup.load(os.path.join(DATA, "cup_sets.json"))
    chk("정해진 수", (cup.WIN_MAX, cup.LOSS_MAX, cup.LEVEL) == (10, 3, 50) and cup.NAME == "랜덤 배틀컵")
    check_sets(sets, dex, read("tms.json"), read("items.json")["items"])
    check_draw(sets, dex)
    check_grade(sets, dex)
    check_build(sets, dex, read("tms.json"), read("items.json")["items"])
    check_engine(sets, dex)
    print("\n%d 통과 / %d 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
