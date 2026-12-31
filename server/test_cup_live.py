# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 판 (kind='cup') 검사 - 실시간 1:1 에 얹은 규칙.

    python server/test_cup_live.py

서버를 띄우지 않는다 (임시 DB). 뽑은 팀은 여기서 정해 끼운다 (뽑기는 test_cup.py).

무엇을 못 박나:
  1. 컵 판에는 메가진화 · Z기술 · 테라스탈이 없다. 같은 사람의 친구 판에는 그대로 있다.
  2. 컵 판은 전적(battle_record)에 안 남고 길드 채팅 카드로도 안 나간다.
  3. 아직 안 나온 상대 포켓몬은 응답 어디에도 없다. 친구 판의 응답은 전과 같다.
  4. 세 번 잇달아 시간을 넘기면 기권패. 둘 다면 무승부. 친구 판은 몇 번을 넘겨도 이어진다.
"""
import datetime
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="poket-cuplive-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")

import test_live as TL                                              # noqa: E402  (유저 · 친구 만들기)
from app import config, db, friendly, gimmick, guild, live, mega    # noqa: E402
from common import trainer_battle as TB                             # noqa: E402

OK = FAIL = 0
MEWS = ("GARCHOMP", "GENGAR", "SNORLAX", "PIKACHU", "SCIZOR", "MILOTIC")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def team(species=MEWS):
    return [TB.trainer_mon({"species": s, "level": 50, "iv": 31, "ability": None, "moves": ["TACKLE", "REST"]})
            for s in species]


def late(row, n=1):
    """제한 시간을 n 번 넘긴다 (아무도 안 고르고)."""
    for _ in range(n):
        row = live.get(row["id"])
        if row["state"] != "fighting":
            break
        at = datetime.datetime.fromisoformat(row["deadline"]) + datetime.timedelta(seconds=1)
        row = live.tick(row, at)
    return live.get(row["id"])


def pick_and_late(row, uid, move="REST"):
    """uid 만 고르고 상대는 시간을 넘긴다."""
    at = datetime.datetime.fromisoformat(row["deadline"])
    lb = live._load(live.get(row["id"]))
    who = live.side_of(row, uid)
    if lb.can_act(who):
        if lb.phase() == "switch":
            live.act(uid, "switch", lb.valid_switches(who)[0], now=at - datetime.timedelta(seconds=1))
        else:
            live.act(uid, "move", move, now=at - datetime.timedelta(seconds=1))
    return late(row)


def main():
    db.init()
    real_team = live.team_of
    live.team_of = lambda uid, kind="live": team() if kind == "cup" else real_team(uid, kind)
    a, b = TL.mkuser("컵가"), TL.mkuser("컵나")
    TL.befriend(a, b)
    mega.has_keystone = lambda uid: True
    gimmick.flags = lambda x, y: {"me": True, "foe": True}
    gimmick.orbs = lambda x, y: {"me": True, "foe": True}

    print("=== 1. 규칙 ===")
    row = live.open_direct(a, b, kind="cup")
    lb = live._load(row)
    chk("컵 판이 열린다", row["state"] == "fighting" and live.kind_of(row) == "cup", dict(row)["state"])
    chk("  메가 · Z · 테라가 없다", not any(lb.keystone.values()) and not any(lb.zring.values())
        and not any(lb.tera_orb.values()), (lb.keystone, lb.zring, lb.tera_orb))
    chk("  팀 이름", live.team_label(a, "cup") == "뽑은 파티", live.team_label(a, "cup"))

    print("=== 2. 가리기 ===")
    text = json.dumps(live.public(row, a), ensure_ascii=False)
    foe = live.public(row, a)["battle"]["foe"]
    chk("상대는 나온 한 마리만 보인다", [bool(m.get("hidden")) for m in foe["team"]] == [False] + [True] * 5, foe["team"][1])
    chk("  안 나온 것은 볼 표시뿐이다", foe["team"][1] == {"hidden": True, "fainted": False} and foe["left"] == 6, foe["team"][1])
    foe_part = json.dumps([foe, live.public(row, a)["events"]], ensure_ascii=False)
    names = [live.deps.dex().get(s)["kr"] for s in MEWS[1:]] + list(MEWS[1:])
    chk("  응답의 상대 쪽 어디에도 이름 · 종이 없다", not [n for n in names if n in foe_part], [n for n in names if n in foe_part])
    chk("  내 여섯 마리는 다 보인다", all(s in text for s in MEWS))
    live.act(b, "switch", 2)
    live.act(a, "move", "REST")
    foe = live.public(live.get(row["id"]), a)["battle"]["foe"]
    chk("나왔다 들어간 것은 계속 보인다", [bool(m.get("hidden")) for m in foe["team"]] == [False, True, False, True, True, True],
        [bool(m.get("hidden")) for m in foe["team"]])

    print("=== 3. 시간 초과 ===")
    row = pick_and_late(pick_and_late(live.get(row["id"]), a), a)
    chk("두 번까지는 이어진다", row["state"] == "fighting", row["state"])
    n = live._load(row).b.idle
    chk("  잇달아 넘긴 수가 저장된다", n == 2, n)
    at = datetime.datetime.fromisoformat(row["deadline"]) - datetime.timedelta(seconds=1)
    live.act(b, "move", "REST", now=at)
    live.act(a, "move", "REST", now=at)
    row = live.get(row["id"])
    chk("  고르면 0부터 다시 센다", live._load(row).b.idle == 0, live._load(row).b.idle)
    for _ in range(3):
        row = pick_and_late(row, a)
    chk("세 번 잇달아 넘기면 그쪽이 진다", row["state"] == "done" and row["result"] == "a" and row["reason"] == "timeout",
        (row["state"], row["result"], row["reason"]))
    ev = live.public(row, b)["events"]
    chk("  까닭을 적는다", any("시간" in (e.get("text") or "") for e in ev), [e.get("text") for e in ev])
    row = late(live.open_direct(a, b, kind="cup"), 3)
    chk("둘 다 넘기면 무승부", (row["result"], row["reason"]) == ("draw", "timeout"), (row["result"], row["reason"]))
    row = live.open_direct(a, b, kind="cup")
    live.act(a, "forfeit", None)
    row = live.get(row["id"])
    chk("기권은 전과 같다", (row["result"], row["reason"]) == ("b", "forfeit"), (row["result"], row["reason"]))

    print("=== 4. 새지 않는다 ===")
    chk("컵 판은 전적에 안 남는다", not TL.records(a) and not TL.records(b), len(TL.records(a)))
    said = []
    guild._say = lambda gid, t, card=None, **k: said.append(t) or 1
    friendly._gid = lambda uid: 7
    friendly.on_live(live.open_direct(a, b, kind="cup"))
    chk("같은 길드원이어도 길드 채팅에 안 나간다", not said and not friendly._fights.get(7), said)
    live.act(a, "forfeit", None)

    print("=== 5. 친구 판은 그대로 ===")
    row = live.open_direct(a, b)
    lb = live._load(row)
    chk("메가 · Z · 테라가 켜져 있다", all(lb.keystone.values()) and all(lb.zring.values()) and all(lb.tera_orb.values()))
    foe = live.public(row, a)["battle"]["foe"]
    chk("상대 팀이 전처럼 다 온다", all(m.get("species") and not m.get("hidden") for m in foe["team"]), foe["team"][-1])
    row = late(row, 5)
    chk("시간을 다섯 번 넘겨도 기권패가 아니다", row["reason"] != "timeout", (row["state"], row["reason"]))
    if row["state"] == "fighting":
        live.act(a, "forfeit", None)
    chk("전적에 한 줄씩 남는다", len(TL.records(a)) == 1 and len(TL.records(b)) == 1, len(TL.records(a)))

    print("\n  합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
