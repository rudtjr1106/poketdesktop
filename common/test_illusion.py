# -*- coding: utf-8 -*-
"""일루전 (2.6.3, 게시판 #1135 '관장 배틀에서 조로아크가 둔갑을 안 한다'). 서버도 화면도 없이 엔진만.

    python common/test_illusion.py

예전에는 일루전이 SINGLES_NOTHING('1:1 에서는 원작도 아무 일 없다')에 들어 있어서 아무 판에서도 아무것도 안 했다.

  1. 파티 순서: 맨 뒤의 살아 있는 동료로 둔갑한다. 순서는 바꿀 때마다 맞바꾼다 (본가 · 쇼다운).
  2. 관장 배틀 (trainer_battle)
       먼저 나올 때 · 바꿔 나올 때 둔갑한다 ('가랏! 팬텀!', 판 상태의 이름은 진짜 이름 + disguise).
       혼자 남았으면 안 한다. 공격 기술에 맞으면 풀린다 (illusion 일). 변화기 · 대타출동이 맞은 것으로는 안 풀린다.
       위액으로 특성이 꺼지면 풀린다. 물러나면 풀리고 다시 나올 때 그때의 파티로 다시 고른다. 저장했다 되살려도 같다.
  3. 랭크 (party_battle): round 의 선수에 disguise, 맞으면 illusion 일. 뒤집어도 맞다. 같은 시드면 같은 로그.
  4. 실시간 (live_battle): 상대에게 가는 일에도 disguise (도구 · 특성은 없다). 저장했다 되살려도 같다.
  5. 더블 (double_battle): 내보내는 글이 둔갑한 이름 (보는 사람 시점의 글도), name 칸은 진짜 이름.
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from common import abilities as A                            # noqa: E402
from common import double_battle as DB                       # noqa: E402
from common import illusion as IL                            # noqa: E402
from common import live_battle as L                          # noqa: E402
from common import party_battle as PB                        # noqa: E402
from common import pokelogic as P                            # noqa: E402
from common import trainer_battle as TB                      # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


class Sure(random.Random):
    """데미지 난수가 늘 같은 쪽으로 가는 rng (test_pivot 과 같다)."""

    def uniform(self, a, b):
        return a


with open(os.path.join(ROOT, "server", "data", "pokedex.json"), encoding="utf-8") as _f:
    DEX = P.Pokedex(json.load(_f))

ZOROARK, GENGAR, SNORLAX, BLISSEY = (DEX.get(k)["kr"] for k in ("ZOROARK", "GENGAR", "SNORLAX", "BLISSEY"))


def mon(species, moves, level=50, ability=None, held=None):
    m = P.make_pokemon(DEX.get(species), level, random.Random(1), shiny_rate=10 ** 9,
                       ivs=dict((s, 31) for s in P.STATS))
    m["nature"] = "HARDY"
    m["moves"] = list(moves)
    m["held"] = held
    m["evs"] = dict((s, 0) for s in P.STATS)
    if ability:
        m["ability"] = ability
    return m


def zoroark(moves=("GROWL", "SUBSTITUTE", "TACKLE")):
    return mon("ZOROARK", moves, ability="ILLUSION")


def gym(team, party, seed=3, before=None):
    """관장 판. before(tb) 를 시작 전에 부른다 (쓰러진 동료 만들기). (판, 시작 일) 을 돌려준다."""
    trainer = {"id": "t", "name": "시험", "role": "관장", "sprite": "t", "level": 50,
               "team": [{"species": m["species"], "level": m["level"], "moves": m["moves"],
                         "ability": m["ability"], "held": m.get("held"), "iv": 31, "evs": {},
                         "nature": "HARDY", "gender": m.get("gender") or "M"} for m in team]}
    tb = TB.TrainerBattle(DEX, party, trainer, Sure(seed))
    if before:
        before(tb)
    return tb, tb.start()


def switch_of(ev, who):
    return next((e for e in ev if e.get("t") == "switch" and e.get("who") == who), None)


def ill_events(ev, who=None):
    return [e for e in ev if e.get("t") == "illusion" and (who is None or e.get("who") == who)]


def texts(ev):
    return " | ".join(e.get("text", "") for e in ev if e.get("text"))


# ---------------------------------------------------------------- 1. 파티 순서
def t_순서():
    print("== 파티 순서")

    class F(object):
        def __init__(self, alive=True):
            self.hp = 1 if alive else 0

        def alive(self):
            return self.hp > 0

    team = [F() for _ in range(6)]
    order = IL.start_order(6, 0)
    chk("처음 나온 자리가 맨 앞", order == [0, 1, 2, 3, 4, 5], order)
    chk("맨 뒤의 살아 있는 동료", IL.pick(team, order, 0) == 5)
    IL.swap(order, 0, 5)                       # A(0) -> Z(5)
    chk("바꾸면 순서에서 맞바꾼다 [Z, B, C, D, E, A]", order == [5, 1, 2, 3, 4, 0], order)
    chk("맨 뒤였던 조로아크는 방금 물러난 A 로 둔갑한다", IL.pick(team, order, 5) == 0)
    team[0].hp = 0
    chk("쓰러진 동료는 건너뛴다", IL.pick(team, order, 5) == 4)
    one = [F(), F(False)]
    chk("혼자 남았으면 없다", IL.pick(one, [0, 1], 0) is None)
    chk("더블: 나와 있는 두 자리가 앞", IL.order_of([0, 1, 2, 3], [2, 3]) == [2, 3, 0, 1])
    chk("옛 판 (순서 없음): 나와 있는 자리를 앞으로", IL.fix_order(None, 4, [2]) == [2, 1, 0, 3])
    chk("특성 목록: 이제 동작한다 (1:1 에서 아무 일 없는 것이 아니다)",
        "ILLUSION" in A.IMPLEMENTED and "ILLUSION" not in A.SINGLES_NOTHING)
    shown = IL.shown({"name": "조로아크", "num": 571, "hp": 10, "disguise": {"name": "팬텀", "num": 94}})
    chk("화면: 겉모습을 덧씌운다 (체력은 그대로, disguise 는 뗀다)",
        shown == {"name": "팬텀", "num": 94, "hp": 10}, shown)


# ---------------------------------------------------------------- 2. 관장 배틀
def t_관장():
    print("\n== 관장 배틀: 먼저 나올 때")
    tb, ev = gym([mon("BLISSEY", ["GROWL"])], [zoroark(), mon("SNORLAX", ["TACKLE"]), mon("GENGAR", ["LICK"])])
    e = switch_of(ev, "me")
    d = (e.get("mon") or {}).get("disguise") or {}
    chk("맨 뒤의 팬텀으로 둔갑한다", d.get("name") == GENGAR and d.get("num") == 94, d)
    chk("이름 칸은 진짜 이름 (옛 앱이 포켓몬을 맞춰 보는 값)", e["mon"]["name"] == ZOROARK and e["mon"]["num"] == 571,
        e["mon"].get("name"))
    chk("글은 둔갑한 이름: '가랏! 팬텀!'", e["text"] == "가랏! %s!" % GENGAR, e["text"])
    chk("겉모습에 도구 · 특성은 없다", not set(d) & {"held", "heldKr", "ability", "abilityKr", "id"}, sorted(d))
    v = tb.view()["me"]["team"][0]
    chk("판 상태에도 disguise (체력은 진짜)", v.get("disguise", {}).get("name") == GENGAR
        and v["hp"] == tb.me.hp and v["name"] == ZOROARK, v.get("disguise"))

    print("-- 변화기에는 안 풀린다")
    ev = tb.act("move", "TACKLE")
    chk("울음소리를 맞아도 그대로", not ill_events(ev) and tb.me.cond.get("illusion"), texts(ev))
    chk("기술을 쓰는 글도 둔갑한 이름", any(e.get("t") == "move" and e.get("who") == "me" and GENGAR in e["text"]
                                   for e in ev), texts(ev))

    print("-- 공격 기술에 맞으면 풀린다")
    tb, ev = gym([mon("BLISSEY", ["TACKLE"])], [zoroark(), mon("SNORLAX", ["TACKLE"]), mon("GENGAR", ["LICK"])])
    ev = tb.act("move", "GROWL")
    got = ill_events(ev, "me")
    hit_i = next((i for i, e in enumerate(ev) if e.get("t") == "hit" and e.get("target") == "me"), None)
    chk("맞은 뒤에 illusion 일", len(got) == 1 and hit_i is not None and ev.index(got[0]) > hit_i,
        [e.get("t") for e in ev])
    g = got[0] if got else {}
    chk("글: '조로아크의 일루전이 풀렸다!'", g.get("text") == "%s의 일루전이 풀렸다!" % ZOROARK, g.get("text"))
    chk("진짜 모습을 싣는다", (g.get("mon") or {}).get("num") == 571 and g["mon"].get("name") == ZOROARK, g.get("mon"))
    v = tb.view()["me"]["team"][0]
    chk("판 상태에서 disguise 가 빠진다", "disguise" not in v and tb.me.name == ZOROARK)
    chk("특성이 드러났다", tb.me.ab.get("shown"))

    print("-- 대타출동이 맞으면 안 풀린다")
    tb, ev = gym([mon("BLISSEY", ["TACKLE"])], [zoroark(), mon("SNORLAX", ["TACKLE"])])
    ev = tb.act("move", "SUBSTITUTE")
    chk("대타가 대신 맞았다 - 그대로", tb.me.cond.get("sub") and tb.me.cond.get("illusion") and not ill_events(ev),
        texts(ev))

    print("-- 위액으로 특성이 꺼지면 풀린다")
    tb, ev = gym([mon("BLISSEY", ["GASTROACID"])], [zoroark(), mon("SNORLAX", ["TACKLE"])])
    ev = tb.act("move", "GROWL")
    chk("위액 -> illusion 일", tb.me.cond.get("gastro") and len(ill_events(ev, "me")) == 1
        and not tb.me.cond.get("illusion"), texts(ev))

    print("\n== 관장 배틀: 바꿔 나올 때 · 파티 순서")
    tb, ev = gym([mon("BLISSEY", ["GROWL"])], [mon("SNORLAX", ["TACKLE"]), mon("GENGAR", ["LICK"]), zoroark()])
    chk("잠만보가 먼저 - 둔갑 없음", "disguise" not in switch_of(ev, "me")["mon"])
    ev = tb.act("switch", 2)
    e = switch_of(ev, "me")
    d = (e.get("mon") or {}).get("disguise") or {}
    chk("맨 뒤였던 조로아크는 방금 물러난 잠만보로 (순서 [Z, 팬텀, 잠만보])", d.get("name") == SNORLAX
        and tb.order["me"] == [2, 1, 0], (d.get("name"), tb.order))
    chk("'가랏! 잠만보!'", e["text"] == "가랏! %s!" % SNORLAX, e["text"])

    print("-- 혼자 남았으면 안 한다")
    tb, ev = gym([mon("BLISSEY", ["GROWL"])], [zoroark()])
    chk("한 마리뿐", "disguise" not in switch_of(ev, "me")["mon"] and not tb.me.cond.get("illusion"))

    def down(tb):
        tb.me_team[1].hp = 0
    tb, ev = gym([mon("BLISSEY", ["GROWL"])], [zoroark(), mon("SNORLAX", ["TACKLE"])], before=down)
    chk("뒤의 동료가 쓰러져 있다", "disguise" not in switch_of(ev, "me")["mon"], switch_of(ev, "me")["mon"].get("disguise"))

    print("-- 물러나면 풀리고, 다시 나올 때 다시 고른다")
    tb, ev = gym([mon("BLISSEY", ["GROWL"])], [zoroark(), mon("SNORLAX", ["TACKLE"]), mon("GENGAR", ["LICK"])])
    z = tb.me_team[0]
    ev = tb.act("switch", 1)
    chk("물러나는 글은 둔갑한 이름 ('팬텀, 돌아와!')", any(e.get("t") == "recall" and GENGAR in e["text"] for e in ev),
        texts(ev))
    chk("물러나면 풀린다", not z.cond.get("illusion") and z.name == ZOROARK)
    tb.me_team[2].hp = 0                       # 팬텀이 쓰러졌다 치고
    ev = tb.act("switch", 0)
    d = (switch_of(ev, "me") or {}).get("mon", {}).get("disguise") or {}
    chk("다시 나오면 그때의 맨 뒤 (잠만보)", d.get("name") == SNORLAX, d)

    print("-- 저장했다 되살려도 같다")
    tb2 = TB.TrainerBattle.load(DEX, json.loads(json.dumps(tb.dump())))
    chk("둔갑 · 파티 순서가 남는다", tb2.me.name == SNORLAX and tb2.order == tb.order
        and tb2.view()["me"]["team"][0].get("disguise", {}).get("name") == SNORLAX, (tb2.me.name, tb2.order))
    d = tb.dump()
    d.pop("order")
    tb3 = TB.TrainerBattle.load(DEX, d)
    chk("옛 판(순서 없음)도 열린다 - 나와 있는 자리가 앞", tb3.order["me"][0] == tb3.mi, tb3.order)

    print("\n== 관장 배틀: 상대의 조로아크")
    tb, ev = gym([zoroark(("GROWL",)), mon("BLISSEY", ["GROWL"])], [mon("SNORLAX", ["TACKLE"])])
    e = switch_of(ev, "foe")
    chk("'상대는 해피너스 을(를) 내보냈다!'", e["text"] == "상대는 %s 을(를) 내보냈다!" % BLISSEY, e["text"])
    v = tb.view()["foe"]["team"][0]
    chk("상대 판 상태: disguise, 특성은 안 보인다", v.get("disguise", {}).get("name") == BLISSEY and "ability" not in v, v)


# ---------------------------------------------------------------- 3. 랭크 (party_battle)
def t_랭크():
    print("\n== 랭크 (party_battle)")
    a = [mon("ZOROARK", ["TACKLE"], ability="ILLUSION"), mon("SNORLAX", ["TACKLE"])]
    b = [mon("SNORLAX", ["TACKLE"]), mon("BLISSEY", ["TACKLE"])]
    out = PB.simulate(DEX, a, b, seed=11)
    ev = out["events"]
    teams = next(e for e in ev if e["t"] == "teams")
    chk("명단에는 disguise 가 없다", not any("disguise" in m for m in teams["me"] + teams["foe"]))
    r1 = next(e for e in ev if e["t"] == "round")
    d = r1["me"].get("disguise") or {}
    chk("첫 라운드: 조로아크가 잠만보로", r1["me"]["name"] == ZOROARK and d.get("name") == SNORLAX
        and r1["mi"] == 0, (r1["me"].get("name"), d))
    chk("겉모습에 도구 · 특성은 없다", not set(d) & {"held", "ability", "abilityKr"}, sorted(d))
    got = ill_events(ev, "me")
    chk("맞으면 illusion 일", len(got) >= 1 and got[0]["mon"]["num"] == 571, texts(ev)[:300])
    fl = PB.flip_log(ev)
    chk("b 시점으로 뒤집으면 foe 쪽 일", any(e.get("t") == "illusion" and e.get("who") == "foe" for e in fl)
        and next(e for e in fl if e["t"] == "round")["foe"].get("disguise", {}).get("name") == SNORLAX)
    again = PB.simulate(DEX, a, b, seed=11)["events"]
    chk("같은 시드면 같은 로그", json.dumps(again, sort_keys=True) == json.dumps(ev, sort_keys=True))


# ---------------------------------------------------------------- 4. 실시간 (live_battle)
def t_실시간():
    print("\n== 실시간 (live_battle)")
    lb = L.LiveBattle(DEX, (1, "가", [zoroark(), mon("GENGAR", ["LICK"])]), (2, "나", [mon("BLISSEY", ["TACKLE"])]),
                      rng=Sure(5), max_turns=150)
    ev = lb.resolve()
    e = switch_of(ev, "me")
    chk("시작: 조로아크가 팬텀으로 ('가랏! 팬텀!')", e and e["mon"].get("disguise", {}).get("name") == GENGAR
        and e["mon"]["name"] == ZOROARK and e["text"] == "가랏! %s!" % GENGAR, e)
    eb = switch_of(lb.events_for("b", ev), "foe")
    chk("상대에게 가는 일: disguise 는 오고 도구 · 특성은 없다",
        eb and eb["mon"].get("disguise", {}).get("name") == GENGAR and "held" not in eb["mon"]
        and "ability" not in eb["mon"] and GENGAR in eb["text"] and ZOROARK not in eb["text"], eb)
    fv = lb.view("b")["foe"]["team"][0]
    chk("상대 판 상태: disguise, 특성은 안 보인다", fv.get("disguise", {}).get("name") == GENGAR and "ability" not in fv,
        fv)
    lb2 = L.LiveBattle.load(DEX, json.loads(json.dumps(lb.dump())))
    chk("저장했다 되살려도 둔갑 · 순서가 남는다", lb2.a.mon.name == GENGAR and lb2.a.order == lb.a.order)
    lb.choose("a", "move", "GROWL")
    lb.choose("b", "move", "TACKLE")
    ev = lb.resolve()
    chk("맞으면 풀린다", len(ill_events(ev, "me")) == 1 and "disguise" not in lb.view("a")["me"]["team"][0],
        texts(ev))
    chk("드러난 특성은 상대에게도 보인다", lb.view("b")["foe"]["team"][0].get("ability") == "ILLUSION")


# ---------------------------------------------------------------- 5. 더블 (double_battle)
def t_더블():
    print("\n== 더블 (double_battle)")
    a = [zoroark(), mon("SNORLAX", ["TACKLE"]), mon("GENGAR", ["LICK"])]
    b = [mon("BLISSEY", ["TACKLE"]), mon("SNORLAX", ["TACKLE"])]
    db = DB.DoubleBattle(DEX, (1, "가", [L.leveled(m) for m in a]), (2, "나", [L.leveled(m) for m in b]),
                         rng=random.Random(5), max_turns=150)
    ev = db.start()
    e = next(x for x in ev if x.get("t") == "switch" and x.get("at") == "a0")
    chk("a0 의 조로아크가 맨 뒤의 팬텀으로", e["name"] == ZOROARK and e["mon"].get("disguise", {}).get("name") == GENGAR,
        (e["name"], e["mon"].get("disguise")))
    va = DB.view_log(ev, "a")
    vb = DB.view_log(ev, "b")
    ta = next(x for x in va if x.get("t") == "switch" and x.get("at") == "me0")["text"]
    tbb = next(x for x in vb if x.get("t") == "switch" and x.get("at") == "foe0")["text"]
    chk("보는 사람 시점의 글도 둔갑한 이름", ta == "가랏! %s!" % GENGAR and tbb == "상대는 %s 을(를) 내보냈다!" % GENGAR,
        (ta, tbb))
    db2 = DB.DoubleBattle.load(DEX, json.loads(json.dumps(db.dump())))
    chk("저장했다 되살려도 둔갑 · 순서가 남는다", db2.at("a0").name == GENGAR and db2.a.orders == db.a.orders,
        (db2.at("a0").name, db2.a.orders))
    d = db.dump()
    for k in ("a", "b"):
        d[k].pop("orders")
    chk("옛 판(순서 없음)도 열린다", DB.DoubleBattle.load(DEX, d).a.orders == [[0, 1, 2]])
    db.choose("a", "picks", [{"pos": 0, "kind": "move", "move": "GROWL", "target": None},
                             {"pos": 1, "kind": "move", "move": "TACKLE", "target": "foe0"}])
    db.choose("b", "picks", [{"pos": 0, "kind": "move", "move": "TACKLE", "target": "foe0"},
                             {"pos": 1, "kind": "move", "move": "TACKLE", "target": "foe0"}])
    ev = db.resolve()
    got = [x for x in ev if x.get("t") == "illusion"]
    chk("맞으면 a0 에서 풀린다", len(got) == 1 and got[0].get("at") == "a0" and db.at("a0").name == ZOROARK,
        [(x.get("t"), x.get("at")) for x in ev])
    vb = [x for x in DB.view_log(ev, "b") if x.get("t") == "illusion"]
    chk("b 시점: foe0 에서 풀린다", vb and vb[0].get("at") == "foe0" and vb[0].get("who") == "foe", vb)


def main():
    t_순서()
    t_관장()
    t_랭크()
    t_실시간()
    t_더블()
    print()
    print("======================================================")
    print("  합계  OK %d   FAIL %d" % (OK, FAIL))
    print("======================================================")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
