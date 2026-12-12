# -*- coding: utf-8 -*-
"""투기장 더블 (랭크 2:2 다시 보기, arena_double.ArenaDouble) - 진짜 Tk 창으로.

    python client/test_arena_double.py

엔진(common.double_battle)으로 판을 몇 개 돌려, 서버가 주는 것과 같은 로그(teams + 엔진의 일 + match 를
view_log 로 내 쪽으로 뒤집은 것)를 **끝까지** 재생한다. 진짜 Overlay 에 만든 도트 그림(점 하나)을 물려서
상대 · 내 쪽 도트가 진짜 창(ArenaPet)으로 선다. 시간 상수만 줄여서 빨리 돈다.

  1. 네 마리가 링 가운데의 서로 다른 자리(me0 · me1 · foe0 · foe1)에 선다 - 내 쪽은 왼쪽, 상대는 오른쪽
  2. 자리마다 이름표에 이름 · 체력이 적힌다 (캔버스 글자까지)
  3. 쓰러지면 도트가 숨고 이름표가 꺼진다 / 다음 선수가 **같은 자리**로 나온다
  4. 사이드체인지는 두 자리를 맞바꾼다
  5. 끝난 뒤의 체력이 로그의 마지막 체력과 같다 (자리 -> 명단 번호를 로그만 보고 따로 따라가서 견준다)
  6. on_done 은 한 번 / cleanup() 을 더 불러도 안전 / 화면 잠금 · 이름표 막음이 풀린다 /
     창 · after 예약이 안 남는다 / Tk 콜백 오류 · 재생 오류 기록이 없다
  7. b 시점 · 바탕화면 도트가 명단과 같은 판(그 도트가 싸우고 제자리로) · 턴 제한 무승부 · 도트를 못 만든 판 ·
     재생 중 × 로 끄기
  8. 편마다 두 사람 (2.6.0, 서버 약속: teams.trainers · switch/recall 의 tr · view 의 trainers/partner/you) -
     짠 로그(보는 사람이 짝 · 0번 사람은 두 마리뿐이라 다 쓰러지면 그 자리가 빈다 · 물러나기)와 엔진이 돌린 여덟 대
     여덟(엔진이 두 사람 판을 알면 - common.double_battle 의 멀티): 무리마다 위아래로 모이고 이름표가 한 번씩 ('나'),
     나오는 포켓몬은 주인의 무리에서 걸어 나오고, 자리 이름표 맨 위에 주인, 짝의 체력은 %, 결과는 같은 편 이름과
     '불려 간 판 · RP 변화 없음'. 열여섯 마리 판의 길이 어림 (목표 TARGET_SECONDS_MULTI)
  9. 시즌 8 (12/13): 다시 편마다 한 사람 · 여섯 대 여섯 - trainers 없는 옛 길로 끝까지 (반원에 여섯씩, 처음 나오는 둘은
     1 · 2번), 열두 마리 판은 재생 목표 TARGET_SECONDS_MULTI, 상대로 불려 간 사람(서버 started 거짓)은
     '불려 간 판 · RP 변화 없음'. started 가 없는 옛 한 사람 판 글은 그대로
"""
import json
import math
import os
import random
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket-arena-double-"))

import tkinter as tk                                        # noqa: E402

from PIL import Image, ImageDraw                            # noqa: E402

from common import double_battle as D                       # noqa: E402
from common import live_battle as LB                        # noqa: E402
from common import party_battle as PB                       # noqa: E402
from common import pokelogic as P                           # noqa: E402
from poketdesktop import arena as A                         # noqa: E402
from poketdesktop import arena_double as AD                 # noqa: E402
from poketdesktop import battle_fx as FX                    # noqa: E402
from poketdesktop import config                             # noqa: E402
from poketdesktop import overlay as OV                      # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402

OK = FAIL = 0
DEX = None
LOGS = []          # config.log 로 남은 것 (재생 오류 · 연출 실패를 잡는다)
FX_RUNS = []       # 만들어진 기술 연출 (무대 이름, (쓴 자리, 맞는 자리))
ERRORS = []        # Tk 콜백 오류


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


# ---------------------------------------------------------------- 판 만들기 (엔진)
def mon(species, moves, bulky=False, level=50):
    m = P.make_pokemon(DEX.get(species), 100, random.Random(1), shiny_rate=10 ** 9)
    m["ivs"] = dict((s, 31) for s in P.STATS)
    m["evs"] = dict((s, 0) for s in P.STATS)
    if bulky:
        m["evs"].update({"hp": 252, "def": 252, "spd": 252})
    m["nature"] = "HARDY"
    m["held"] = None
    m["moves"] = list(moves)
    return LB.leveled(m, level)


def simulate(a, b, seed=5, turns=150):
    """서버(double_ai.simulate)와 같은 a 시점의 날 로그: teams + start() + resolve()... + match."""
    db = D.DoubleBattle(DEX, (1, "가", a), (2, "나", b), rng=random.Random(seed), max_turns=turns)
    ev = list(db.start())
    n = 0
    while not db.over and n < 500:
        for w in ("a", "b"):
            if db.can_act(w):
                db.choose(w, "picks", db.auto_choice(w)[1])
        ev += db.resolve()
        n += 1
    teams = {"t": "teams", "me": [PB._side_view(f) for f in db.side("a").team],
             "foe": [PB._side_view(f) for f in db.side("b").team]}
    winner = {"a": "me", "b": "foe"}.get(db.result, "draw")
    return [teams] + ev + [{"t": "match", "winner": winner, "turns": db.turn}]


def view_of(raw, who="a", rp=12):
    evs = D.view_log(raw, who)
    win = evs[-1].get("winner")
    return {"id": 77, "kind": "double", "result": {"me": "win", "foe": "lose"}.get(win, "draw"),
            "turns": evs[-1].get("turns"), "events": evs,
            "me": {"name": "가" if who == "a" else "나"},
            "foe": {"name": "나" if who == "a" else "가", "tierKr": "골드 II", "guild": "독도", "title": "새내기"},
            "reward": 0, "levelCap": 50, "rpDelta": rp if win == "me" else -rp, "rp": 1500, "practice": False}


# ---------------------------------------------------------------- 편마다 두 사람 (2.6.0)
ME_TR = [{"name": "에이", "slots": [0, 1]}, {"name": "피", "slots": [2, 3, 4, 5]}]       # 에이는 두 마리뿐
FOE_TR = [{"name": "비일", "slots": [0, 1, 2, 3]}, {"name": "비이", "slots": [4, 5, 6, 7]}]


def _m(num, name, hp=100):
    return {"name": name, "species": name, "num": num, "level": 50, "shiny": False, "hp": hp, "maxhp": hp,
            "gender": "M"}


def multi_scripted():
    """짠 두 사람 판 - **피(1번 사람)가 보는** 로그 (서버가 보는 사람 쪽으로 뒤집어 준 꼴, 약속 그대로).

    에이(0번, 두 마리)가 다 쓰러져 me0 이 빈 뒤로 피 혼자 싸운다. 피는 한 번 물러났다 다시 나온다. 상대가 이긴다.
    """
    me = [_m(25, "피카츄"), _m(133, "이브이"), _m(7, "꼬부기", 105), _m(1, "이상해씨", 105), _m(4, "파이리"),
          _m(152, "치코리타")]
    foe = [_m(16, "구구"), _m(19, "꼬렛"), _m(10, "캐터피"), _m(13, "뿔충이"), _m(41, "주뱃", 90), _m(43, "뚜벅쵸"),
           _m(60, "발챙이"), _m(63, "캐이시")]

    def sw(at, slot, tr, side_mons):
        mon = dict(side_mons[slot], status=None)
        return {"t": "switch", "who": AD.side_of(at), "at": at, "slot": slot, "tr": tr, "say": "out",
                "name": mon["name"], "mon": mon, "text": "%s 님은 %s 을(를) 내보냈다!" % (
                    (ME_TR if at.startswith("me") else FOE_TR)[tr]["name"], mon["name"])}

    def mv(at, to, move, mtype="NORMAL"):
        return {"t": "move", "who": AD.side_of(at), "at": at, "to": to, "move": move, "moveType": mtype,
                "cat": "physical", "text": "%s!" % move}

    def hit(at, to, hp, mx, dmg):
        return {"t": "hit", "who": AD.side_of(at), "at": at, "to": to, "hp": hp, "maxhp": mx, "damage": dmg,
                "crit": False, "eff": 1}

    def faint(at):
        return {"t": "faint", "who": AD.side_of(at), "at": at, "text": "쓰러졌다!"}
    evs = [{"t": "teams", "me": me, "foe": foe, "trainers": {"me": ME_TR, "foe": FOE_TR}},
           {"t": "intro", "me": "에이 · 피", "foe": "비일 · 비이", "text": "더블배틀이 시작됐다!"},
           sw("me0", 0, 0, me), sw("me1", 2, 1, me), sw("foe0", 0, 0, foe), sw("foe1", 4, 1, foe),
           mv("foe0", "me0", "몸통박치기"), hit("foe0", "me0", 20, 100, 80),
           mv("me1", "foe1", "물대포", "WATER"), hit("me1", "foe1", 30, 90, 60),
           mv("foe1", "me0", "흡혈", "BUG"), hit("foe1", "me0", 0, 100, 20), faint("me0"),
           sw("me0", 1, 0, me),
           mv("me0", "foe0", "몸통박치기"), hit("me0", "foe0", 0, 100, 100), faint("foe0"),
           sw("foe0", 1, 0, foe),
           {"t": "recall", "who": "me", "at": "me1", "slot": 2, "tr": 1, "say": "back", "name": "꼬부기",
            "text": "꼬부기, 돌아와!"},
           sw("me1", 3, 1, me),
           mv("foe0", "me0", "전광석화"), hit("foe0", "me0", 0, 100, 100), faint("me0"),     # 에이는 이제 없다 - me0 이 빈다
           mv("me1", "foe0", "덩굴채찍", "GRASS"), hit("me1", "foe0", 10, 100, 90),
           mv("foe1", "me1", "흡혈", "BUG"), hit("foe1", "me1", 40, 105, 65),
           {"t": "over", "result": "b"},
           {"t": "match", "winner": "foe", "turns": 4}]
    return {"id": 91, "kind": "double", "result": "lose", "turns": 4, "events": evs,
            "trainers": {"me": [dict(ME_TR[0], title="새내기"), dict(ME_TR[1], you=True)],
                         "foe": [dict(FOE_TR[0], tierKr="골드 II", guild="독도", frameColor="#ffd700"),
                                 dict(FOE_TR[1])]},
            "me": {"name": "피"}, "foe": {"name": "비일 · 비이", "tierKr": "골드 II"}, "partner": {"name": "에이"},
            "reward": 0, "levelCap": 50, "rpDelta": 0, "rp": 1500, "practice": False}


def engine_multi():
    """엔진이 두 사람 판을 알면 (common.double_battle 의 멀티 - a · b 에 (uid, 이름, 포켓몬) 둘의 목록) 여덟 대 여덟 판의
    a 시점 날 로그. 모르면 None."""
    if not hasattr(D.DoubleBattle, "trainer_list"):
        return None
    a1 = [mon("GARCHOMP", ["EARTHQUAKE", "DRAGONCLAW"]), mon("SNORLAX", ["BODYSLAM"], bulky=True),
          mon("PIKACHU", ["THUNDERBOLT"]), mon("EEVEE", ["TACKLE"])]
    a2 = [mon("TOGEKISS", ["AIRSLASH", "DAZZLINGGLEAM"]), mon("GYARADOS", ["WATERFALL"]),
          mon("SCIZOR", ["BULLETPUNCH"]), mon("ROTOM", ["THUNDERBOLT"])]
    b1 = [mon("TYRANITAR", ["ROCKSLIDE", "CRUNCH"]), mon("ALAKAZAM", ["PSYCHIC"]), mon("MACHAMP", ["CROSSCHOP"]),
          mon("GENGAR", ["SHADOWBALL"])]
    b2 = [mon("DRAGONITE", ["DRAGONCLAW"]), mon("LAPRAS", ["SURF"]), mon("ARCANINE", ["FLAMETHROWER"]),
          mon("VENUSAUR", ["RAZORLEAF"])]
    db = D.DoubleBattle(DEX, [(1, "에이", a1), (3, "피", a2)], [(2, "비일", b1), (4, "비이", b2)],
                        rng=random.Random(9), max_turns=150)
    ev = list(db.start())
    n = 0
    while not db.over and n < 800:
        for w in ("a", "b"):
            if db.can_act(w):
                db.choose(w, "picks", db.auto_choice(w)[1])
        ev += db.resolve()
        n += 1
    teams = {"t": "teams", "me": [PB._side_view(f) for f in db.side("a").team],
             "foe": [PB._side_view(f) for f in db.side("b").team],
             "trainers": {"me": db.trainer_list("a"), "foe": db.trainer_list("b")}}
    winner = {"a": "me", "b": "foe"}.get(db.result, "draw")
    return [teams] + ev + [{"t": "match", "winner": winner, "turns": db.turn}]


def multi_view_of(raw, who="a", you=1, started=None):
    """엔진 날 로그 -> who 편의 you 번 사람이 보는 view (서버 약속의 꼴). 버튼은 a 편 0번 사람이 눌렀다."""
    teams = raw[0]
    tr = teams["trainers"]["me" if who == "a" else "foe"]
    try:
        evs = D.view_log(raw, who, mine=tr[you]["slots"])
    except TypeError:                                       # (mine 을 모르는 엔진)
        evs = D.view_log(raw, who)
    ts = next(e for e in evs if e.get("t") == "teams")["trainers"]
    win = evs[-1].get("winner")
    pressed = who == "a" and you == 0
    v = {"id": 92, "kind": "double", "result": {"me": "win", "foe": "lose"}.get(win, "draw"),
         "turns": evs[-1].get("turns"), "events": evs,
         "trainers": {"me": [dict(t, you=True) if i == you else dict(t) for i, t in enumerate(ts["me"])],
                      "foe": [dict(t) for t in ts["foe"]]},
         "me": {"name": ts["me"][you]["name"]}, "foe": {"name": " · ".join(t["name"] for t in ts["foe"])},
         "partner": {"name": ts["me"][1 - you]["name"]}, "reward": 0, "levelCap": 50,
         "rpDelta": (12 if win == "me" else -12) if pressed else 0, "rp": 1500, "practice": False}
    if started is not None:
        v["started"] = started
    return v


def expected_hp(evs):
    """로그만 보고 (편, 명단 번호) -> 마지막 체력. 화면과 따로 자리를 따라간다."""
    at, out = {}, {}

    def put(key, hp):
        if key in at:
            out[(AD.side_of(key), at[key])] = hp
    for e in evs:
        t, k = e.get("t"), e.get("at")
        if t == "switch":
            at[k] = e["slot"]
            out[(AD.side_of(k), e["slot"])] = (e.get("mon") or {}).get("hp")
        elif t == "recall":
            at.pop(k, None)
        elif t == "swap" and e.get("to"):
            at[k], at[e["to"]] = at.get(e["to"]), at.get(k)
        elif t == "faint":
            put(k, 0)
            at.pop(k, None)
        elif t == "hit" and "hp" in e:
            put(e.get("to"), e["hp"])
        elif t in ("chip", "heal", "recoil") and "hp" in e:
            put(k, e["hp"])
    return out


def names_of(evs):
    return sorted(set((e.get("mon") or {}).get("num") for e in evs if e.get("t") == "switch")
                  | set(m.get("num") for e in evs if e.get("t") == "teams" for m in e["me"] + e["foe"]))


# ---------------------------------------------------------------- 가짜 앱 · 바탕화면
COLORS = [(220, 60, 60), (60, 160, 220), (90, 200, 90), (230, 190, 50), (180, 90, 220), (240, 130, 40)]


def dot(num):
    p = os.path.join(os.environ["POKET_HOME"], "dot%d.png" % num)
    if not os.path.exists(p):
        im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(im).rectangle([6, 4, 25, 27], fill=COLORS[num % len(COLORS)] + (255,))
        im.save(p)
    return p


class FakeApp(object):
    def __init__(self, root, ov):
        self.root = root
        self.dex = DEX
        self.api = None
        self.overlay = ov
        self.arena = None
        self.said = []

    def notify(self, m):
        self.said.append(m)


class NoPetOverlay(object):
    """도트를 하나도 못 만드는 바탕화면 (test_arena_close 의 것과 같다) - 그래도 끝까지 돌아야 한다."""

    def __init__(self):
        self.pets, self.extra = {}, []
        self.locked, self.hidden = False, False
        self.settings = {"targetHeight": 48}
        self._names_block = 0

    def area(self):
        return (900, 500, 1400, 760)

    def block_names(self):
        self._names_block += 1

    def release_names(self):
        self._names_block -= 1

    def make(self, mon, cls=None):
        return None


def overlay_with(root, nums, desk=None):
    """진짜 Overlay. 도트 그림은 점 하나짜리 (nums 전부). desk 는 바탕화면에 미리 세울 [(번호, 이름)]."""
    settings = dict(config.DEFAULTS)
    ov = OV.Overlay(root, settings)
    paths = dict(((n, False), dot(n)) for n in nums if n)
    mons = [{"id": i + 1, "num": n, "shiny": False,
             "info": {"name": name, "species": str(n), "level": 50, "types": []}}
            for i, (n, name) in enumerate(desk or [])]
    ov.sync(mons, paths)
    root.update()
    return ov


def pending(root):
    return len([x for x in root.tk.call("after", "info")])


def toplevels(root):
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]


def feet(pet):
    return (pet.x + pet.fw / 2.0, pet.y + pet.fh)


def near(a, b, tol=1.5):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


# ---------------------------------------------------------------- 재생 하나
def play(root, tag, view, desk=None, no_pets=False, stop_after=None, timeout=120):
    print("=== %s ===" % tag)
    evs = view["events"]
    ov = NoPetOverlay() if no_pets else overlay_with(root, names_of(evs), desk)
    app = FakeApp(root, ov)
    desk_pets = list(ov.pets.values())
    home = dict((id(p), (p.x, p.y)) for p in desk_pets)
    base_after, base_tops = pending(root), len(toplevels(root))
    n_logs, n_err = len(LOGS), len(ERRORS)
    calls = []
    ar = AD.ArenaDouble(app, view, on_done=lambda: calls.append(1))
    app.arena = ar
    seen = {"first": None, "faint": [], "faint_ok": [], "repl": [], "repl_ok": [], "swap": [], "swap_ok": [],
            "fin": None, "events": 0, "sw_from": [], "back": [], "back_ok": []}
    pend = {"faint": [], "settle": []}
    keep_render, keep_finish = ar._render, ar._finish

    def at_spot(k, pet):
        return pet is not None and near(feet(pet), ar.spots[k])

    def render(ev, done):
        t = ev.get("t")
        seen["events"] += 1
        # 쓰러짐: 다음 일이 올 때는 도트가 숨어 있고 자리가 비어 있다
        for k, pet in pend["faint"]:
            ok = ar.active.get(k) is None and (pet is None or (pet.down and pet.win.state() == "withdrawn"))
            plate = ar.plates_at.get(k)
            seen["faint_ok"].append(ok and ar.plate_text(k) is None and (plate is None or not plate.on))
        pend["faint"] = []
        # 걸음이 끝난 뒤(걷는 일이 아닌 다음 일)에 자리를 본다
        if t not in ("switch", "recall", "swap"):
            for kind, k, pet in pend["settle"]:
                if kind == "repl":
                    seen["repl_ok"].append(ar.active.get(k) is pet and (pet is None or at_spot(k, pet)))
                elif kind == "back":            # 물러난 도트는 자기(주인의) 무리 자리로 돌아가 있다
                    side, slot = k
                    seen["back_ok"].append(pet is None or near(feet(pet), ar._seat_of(side, slot)))
                else:
                    a, b, pa, pb = k
                    seen["swap_ok"].append(ar.active.get(a) is pb and ar.active.get(b) is pa
                                           and (pa is None or at_spot(b, pa)) and (pb is None or at_spot(a, pb)))
            pend["settle"] = []
        if t == "move" and seen["first"] is None:
            seen["first"] = {
                "pets": dict((k, ar.active.get(k)) for k in AD.KEYS),
                "feet": dict((k, feet(ar.active[k])) for k in AD.KEYS if ar.active.get(k) is not None),
                "plates": dict((k, ar.plate_text(k)) for k in AD.KEYS),
                "canvas": dict((k, (ar.cv.itemcget(p.items["name"], "text"), ar.cv.itemcget(p.items["hp"], "text"),
                                    p.on)) for k, p in ar.plates_at.items()) if ar.layer else None,
                "names": dict((k, (ev2.get("mon") or {}).get("name")) for k, ev2 in last_switch.items()),
                # 두 사람 판: 자리 이름표 맨 위의 주인 · 무리 이름표 글 · 소집 자리에 앉아 있는 도트
                "owners": dict((k, ar.owner_tag(k)) for k in AD.KEYS),
                "owner_canvas": dict((k, (ar.cv.itemcget(p.items["owner"], "text"),
                                          ar.cv.itemcget(p.items["owner"], "state"),
                                          ar.cv.itemcget(p.items["bg"], "outline")))
                                     for k, p in ar.plates_at.items()) if ar.layer else None,
                "labels": [ar.cv.itemcget(i, "text") for i in ar.plates if ar.cv.type(i) == "text"]
                if ar.layer else None,
                "seated": dict([(("me", ar._slot_of_pet(p)), feet(p)) for p in ar.mine
                                if p not in ar.active.values()]
                               + [(("foe", -1000 - p.id), feet(p)) for p in ar.foes if p not in ar.active.values()]),
            }
        if t == "switch":
            new = ar._pet_for(AD.side_of(ev["at"]), ev["slot"])
            if new is not None and new not in ar.active.values():
                # 나오기 직전의 자리 = 그 포켓몬이 앉아 있던 소집 자리 (주인의 무리)
                seen["sw_from"].append((AD.side_of(ev["at"]), ev["slot"], ev.get("tr"), feet(new)))
            last_switch[ev["at"]] = ev
            if ev["at"] in fainted_keys:
                fainted_keys.discard(ev["at"])
                seen["repl"].append(ev["at"])
                new = ar._pet_for(AD.side_of(ev["at"]), ev["slot"])
                pend["settle"].append(("repl", ev["at"], new))
        if t == "recall" and ar.active.get(ev["at"]) is not None:
            side, slot = AD.side_of(ev["at"]), ar.slot.get(ev["at"])
            seen["back"].append((side, slot))
            pend["settle"].append(("back", (side, slot), ar.active.get(ev["at"])))
        if t == "swap":
            a, b = ev["at"], ev["to"]
            seen["swap"].append((a, b))
            pend["settle"].append(("swap", (a, b, ar.active.get(a), ar.active.get(b)), None))
        if t == "faint":
            seen["faint"].append(ev["at"])
            fainted_keys.add(ev["at"])
            pend["faint"].append((ev["at"], ar.active.get(ev["at"])))
        return keep_render(ev, done)
    last_switch, fainted_keys = {}, set()
    ar._render = render

    def finish():
        seen["fin"] = {
            "hp": dict(ar.hp_by_slot),
            "plates": dict((k, ar.plate_text(k)) for k in AD.KEYS),
            "canvas": dict((k, (ar.cv.itemcget(p.items["hp"], "text"), p.on))
                           for k, p in ar.plates_at.items()) if ar.layer else None,
            "active": dict((k, ar.slot.get(k)) for k in AD.KEYS),
            "own": dict((k, ar.plate_text(k) is not None and "/" in ar.plate_text(k)[1]) for k in AD.KEYS),
            "owners": dict((k, ar.owner_tag(k)) for k in AD.KEYS),
        }
        return keep_finish()
    ar._finish = finish

    t0 = time.time()
    ar.start()
    stopped = False
    while not ar.closed and time.time() - t0 < timeout:
        root.update()
        if stop_after and not stopped and time.time() - t0 > stop_after:
            stopped = True
            chk("%s: 그만 보기 판이 떠 있다" % tag, ar.stop_plate is not None and ar.stop_plate.alive)
            ar.stop_plate.x.event_generate("<Button-1>")
        time.sleep(0.002)
    for _ in range(20):
        root.update()
    took = time.time() - t0
    print("     (%.1f초, 일 %d개 중 %d개 그림, scale %.2f, 연출 x%.1f)"
          % (took, len(evs), seen["events"], ar.scale, ar.fx_speed))

    # ---- 끝난 뒤 ----
    chk("%s: 끝나고 스스로 닫혔다" % tag, ar.closed)
    chk("%s: on_done 은 한 번" % tag, calls == [1], calls)
    ar.cleanup()
    ar.cleanup()
    app.arena = None
    for _ in range(5):
        root.update()
    chk("%s: cleanup 을 두 번 더 불러도 on_done 은 그대로 한 번" % tag, calls == [1], calls)
    chk("%s: 화면 잠금 · 이름표 막음이 풀렸다" % tag, not ov.locked and ov._names_block == 0,
        (ov.locked, ov._names_block))
    chk("%s: 상대 · 새로 세운 도트가 안 남는다 (overlay.extra 비었다)" % tag, ov.extra == [], ov.extra)
    chk("%s: 창이 안 남는다 (레이어 · 그만 보기 판 · 상대 도트)" % tag, len(toplevels(root)) == base_tops,
        (len(toplevels(root)), base_tops))
    chk("%s: after 예약이 안 남는다" % tag, pending(root) <= base_after, (pending(root), base_after))
    bad = [m for m in LOGS[n_logs:] if "오류" in m or "실패" in m or "끊었습니다" in m]
    chk("%s: 재생 오류 · 연출 실패 기록이 없다" % tag, not bad, bad[:3])
    chk("%s: Tk 콜백 오류가 없다" % tag, len(ERRORS) == n_err, ERRORS[n_err:][:2])
    if desk_pets:
        chk("%s: 바탕화면 도트가 제자리 · 보이고 · 다시 걸어다닐 수 있다" % tag,
            all(near((p.x, p.y), home[id(p)]) and p.win.state() == "normal" and not p.battling
                for p in desk_pets), [(p.x, p.y, home[id(p)], p.win.state()) for p in desk_pets])
    for p in desk_pets:
        p.destroy()
    if stop_after:
        chk("%s: 재생 중에 끊었다 (결과까지 안 갔다)" % tag, seen["fin"] is None)
        return ar, seen, app
    chk("%s: 결과 알림 (더블배틀 · RP · 레벨 상한)" % tag,
        any("더블배틀" in m and "RP" in m and "Lv.50 상한" in m for m in app.said), app.said)
    chk("%s: 모든 일을 재생했다" % tag, seen["events"] == len(evs) - 1, (seen["events"], len(evs)))

    first = seen["first"]
    if first is None:
        chk("%s: 첫 기술이 나왔다" % tag, False)
        return ar, seen, app
    if not no_pets:
        pets = first["pets"]
        chk("%s: 첫 기술 때 네 자리에 다 서 있다" % tag, all(pets[k] is not None for k in AD.KEYS), pets)
        chk("%s: 네 도트가 다 다르다" % tag, len(set(id(p) for p in pets.values())) == 4)
        fts = first["feet"]
        chk("%s: 네 자리가 다 다르다 (발밑끼리 30px 넘게 떨어진다)" % tag,
            all(abs(fts[a][0] - fts[b][0]) + abs(fts[a][1] - fts[b][1]) > 30
                for a in AD.KEYS for b in AD.KEYS if a < b), fts)
        chk("%s: 저마다 자기 자리에 섰다" % tag, all(near(fts[k], ar.spots[k]) for k in AD.KEYS),
            (fts, ar.spots))
        cx = ar.ring["cx"]
        chk("%s: 내 쪽은 왼쪽, 상대는 오른쪽" % tag,
            fts["me0"][0] < cx and fts["me1"][0] < cx and fts["foe0"][0] > cx and fts["foe1"][0] > cx, fts)
        chk("%s: 뒷줄(me0 · foe1)이 앞줄(me1 · foe0)보다 위" % tag,
            fts["me0"][1] < fts["me1"][1] and fts["foe1"][1] < fts["foe0"][1], fts)
    pl = first["plates"]
    chk("%s: 이름표에 이름이 적혔다 (내보낸 포켓몬 그대로)" % tag,
        all(pl[k] and pl[k][0].startswith(first["names"].get(k) or "?") for k in AD.KEYS), (pl, first["names"]))
    # 두 사람 판이면 내 포켓몬만 숫자 (짝의 것은 상대처럼 %)
    nums = [k for k in ("me0", "me1") if not ar.trainers or (first["owners"][k] or ("",))[0] == "나"]
    chk("%s: 이름표의 체력 - 내 포켓몬은 숫자, 나머지(상대%s)는 %%" % (tag, " · 짝" if ar.trainers else ""),
        all("/" in pl[k][1] for k in nums) and all(pl[k][1].endswith("%") for k in AD.KEYS if k not in nums),
        (pl, nums))
    if first["canvas"] is not None:
        cvp = first["canvas"]
        chk("%s: 캔버스의 이름표 글자가 같고 %s" % (tag, "꺼져 있다 (따라붙을 도트가 없다)" if no_pets else "켜져 있다"),
            all(k in cvp and cvp[k][0] == pl[k][0] and cvp[k][1] == pl[k][1] and cvp[k][2] == (not no_pets)
                for k in AD.KEYS), (cvp, pl))
    else:
        print("     (효과 레이어를 못 띄우는 환경 - 캔버스 글자는 못 봤다)")

    # 체력: 로그만 보고 따라간 마지막 체력과 같다
    want = expected_hp(evs)
    got = seen["fin"]["hp"] if seen["fin"] else {}
    diff = dict((k, (got.get(k), v)) for k, v in want.items() if (got.get(k) or [None])[0] != v)
    chk("%s: 끝난 뒤의 체력이 로그의 마지막 체력과 같다 (%d마리)" % (tag, len(want)), not diff and want, diff)
    fin = seen["fin"] or {}
    for k in AD.KEYS:
        s = (fin.get("active") or {}).get(k)
        if s is None:
            continue
        hp = want.get((AD.side_of(k), s))
        text = (fin["plates"].get(k) or (None, ""))[1]
        mine = k.startswith("me") and (not ar.trainers or (fin["owners"].get(k) or ("",))[0] == "나")
        okp = text == ("%d/%d" % (hp, got[(AD.side_of(k), s)][1]) if mine
                       else "%d%%" % int(round(100.0 * hp / got[(AD.side_of(k), s)][1])))
        chk("%s: 끝까지 선 %s 의 이름표 체력이 마지막 체력이다 (%s)" % (tag, k, text), okp, (k, text, hp))
    if seen["faint"]:
        chk("%s: 쓰러지면 도트가 숨고 자리 · 이름표가 빈다 (%d번)" % (tag, len(seen["faint_ok"])),
            seen["faint_ok"] and all(seen["faint_ok"]), seen["faint_ok"])
    return ar, seen, app


def multi_checks(tag, ar, seen):
    """두 사람 판 재생 하나를 본다 (play 가 모아 둔 것으로): 무리 · 무리 이름표 · 주인 줄 · 주인의 무리에서 나오기."""
    first, tr = seen["first"], ar.trainers
    chk("%s: 두 사람 판으로 읽었다 (편마다 둘)" % tag, tr and len(tr["me"]) == 2 and len(tr["foe"]) == 2, tr)
    if not first:
        return
    cx, cy = ar.ring["cx"], ar.ring["cy"]
    seated, bad = first["seated"], []
    for (side, slot), ft in seated.items():
        g = ar.owner_of(side, slot)
        seat = ar._seat_of(side, slot)
        if not near(ft, seat) or (ft[1] < cy) != (g == 0) or (ft[0] < cx) != (side == "me"):
            bad.append((side, slot, g, ft, seat))
    chk("%s: 앉아 있는 %d마리가 저마다 주인의 무리에 (0번 사람 위 · 1번 사람 아래, 내 편 왼쪽 · 상대 오른쪽)"
        % (tag, len(seated)), seated and not bad, bad[:3])
    for side in ("me", "foe"):
        groups = [[ar._seat_of(side, s) for s in t["slots"]] for t in tr[side]]
        allp = groups[0] + groups[1]
        dmin = min(math.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(allp) for b in allp[i + 1:])
        gap = min(math.hypot(a[0] - b[0], a[1] - b[1]) for a in groups[0] for b in groups[1])
        intra = min([math.hypot(a[0] - b[0], a[1] - b[1]) for grp in groups for i, a in enumerate(grp)
                     for b in grp[i + 1:]] or [0])
        chk("%s: %s 편 %d마리 자리가 다 다르고 (가장 가까운 둘 %.0fpx) 두 무리 사이(%.0fpx)가 무리 안(%.0fpx)보다 넓다"
            % (tag, side, len(allp), dmin, gap, intra), dmin > 30 and gap > intra, (dmin, gap, intra))
        lo = ar.group_label_at(side, 0)
        hi = ar.group_label_at(side, 1)
        chk("%s: %s 편 무리 이름표는 위 무리의 머리 위 · 아래 무리의 발밑" % (tag, side),
            lo and hi and lo[1] < min(p[1] for p in groups[0]) - ar.ring["sprite"]
            and hi[1] > max(p[1] for p in groups[1]), (lo, hi))
    want = [ar.group_text(side, g) for side in ("me", "foe") for g in (0, 1)]
    if first["labels"] is not None:
        chk("%s: 무리 이름표가 사람마다 한 번 (보는 사람은 '나')" % tag,
            sorted(first["labels"]) == sorted(want) and first["labels"].count("나") == 1
            and want[ar.you()] == "나", (first["labels"], want))
    ow = first["owners"]
    exp = {"me0": ("me", 0), "me1": ("me", 1), "foe0": ("foe", 0), "foe1": ("foe", 1)}
    chk("%s: 자리 이름표 맨 위에 주인 (처음엔 0번 사람이 자리 0, 1번 사람이 자리 1 - 그 사람 빛깔)" % tag,
        all(ow[k] == (ar.owner_name(*exp[k]), ar.owner_color(*exp[k])) for k in AD.KEYS), ow)
    if first["owner_canvas"] is not None:
        oc = first["owner_canvas"]
        chk("%s: 캔버스의 주인 줄이 켜져 있고 테두리가 그 빛깔" % tag,
            all(oc[k][0] == ow[k][0] and oc[k][1] == "normal" and oc[k][2] == ow[k][1] for k in AD.KEYS), oc)
    sw = seen["sw_from"]
    badsw = [x for x in sw if not near(x[3], ar._seat_of(x[0], x[1]))
             or (x[3][1] < cy) != (ar.owner_of(x[0], x[1], x[2]) == 0)]
    chk("%s: 나오는 포켓몬은 저마다 주인의 무리 자리에서 걸어 나온다 (%d번)" % (tag, len(sw)), len(sw) >= 4 and not badsw,
        badsw[:3])
    if seen["back"]:
        chk("%s: 물러난 포켓몬은 주인의 무리 자리로 돌아간다 (%d번)" % (tag, len(seen["back_ok"])),
            seen["back_ok"] and all(seen["back_ok"]), (seen["back"], seen["back_ok"]))


def result_of(view):
    """재생하지 않고 결과 알림 한 줄만 (ArenaDouble.result_text)."""
    return AD.ArenaDouble(FakeApp(None, None), view).result_text()


def multi_main(root, real_target):
    print("=== 편마다 두 사람 (2.6.0) ===")
    chk("trainers 가 없으면 옛 판 (None)", AD.trainers_of({"events": [{"t": "teams", "me": [], "foe": []}]}) is None)
    chk("  명단(teams)의 trainers 위에 view 의 trainers(you · 장식)를 덮는다",
        AD.trainers_of(multi_scripted())["me"][1] == {"name": "피", "slots": [2, 3, 4, 5], "you": True}
        and AD.trainers_of(multi_scripted())["foe"][0]["guild"] == "독도", AD.trainers_of(multi_scripted()))

    # 판 7: 짠 로그 - 보는 사람은 짝(피, 1번), 에이(0번)는 두 마리뿐이라 다 쓰러지면 me0 이 빈다
    v7 = multi_scripted()
    ar7, s7, app7 = play(root, "판 7 (두 사람 - 짠 로그, 보는 사람은 짝)", v7)
    multi_checks("판 7", ar7, s7)
    fin = s7["fin"] or {}
    chk("판 7: 에이가 다 쓰러진 뒤 me0 은 빈 채 (이름표 · 주인 없음), 피 혼자 me1 에서 끝까지",
        fin.get("active", {}).get("me0") is None and fin.get("plates", {}).get("me0") is None
        and fin.get("owners", {}).get("me0") is None and fin.get("active", {}).get("me1") == 3
        and fin.get("owners", {}).get("me1") == ("나", AD.YOU_COLOR), fin)
    chk("판 7: 에이 쪽 me0 의 체력은 %, 내(피) 쪽 me1 은 숫자", s7["first"]["plates"]["me0"][1].endswith("%")
        and "/" in s7["first"]["plates"]["me1"][1], s7["first"]["plates"])
    chk("판 7: 결과 - 같은 편 이름 · 졌다 · 불려 간 판이라 RP 그대로",
        app7.said[-1:] == ["에이 님과 한 편, 비일 · 비이 와(과)의 더블배틀 — 졌습니다...  (%s · Lv.50 상한)"
                           % AD.PULLED_TEXT], app7.said)

    # 결과 글: 누가 보느냐에 따라 (재생 없이)
    pressed = dict(multi_scripted(), rpDelta=-11, trainers={"me": [dict(ME_TR[0], you=True), dict(ME_TR[1])],
                                                            "foe": FOE_TR}, me={"name": "에이"}, partner={"name": "피"})
    chk("결과 글: 버튼을 누른 사람은 RP 가 적히고 '불려 간 판' 이 없다",
        result_of(pressed) == "피 님과 한 편, 비일 · 비이 와(과)의 더블배틀 — 졌습니다...  (RP -11 · Lv.50 상한)",
        result_of(pressed))
    chk("  서버가 started 를 실으면 그것을 믿는다 (started=false 면 RP 칸이 0 이어도 불려 간 판)",
        AD.PULLED_TEXT in result_of(dict(multi_scripted(), started=False))
        and AD.PULLED_TEXT not in result_of(dict(multi_scripted(), started=True)))
    chk("  연습판이면 '연습판 · 점수 변화 없음' (불려 간 판 글은 안 겹친다)",
        "연습판 · 점수 변화 없음" in result_of(dict(pressed, rpDelta=0, practice=True))
        and AD.PULLED_TEXT not in result_of(dict(pressed, rpDelta=0, practice=True)))
    old = view_of(simulate([mon("PIKACHU", ["THUNDERBOLT"])], [mon("EEVEE", ["TACKLE"])], turns=3))
    chk("  옛 판은 예전 글 그대로 ('님과 한 편' 없음)", result_of(old).startswith("나 와(과)의 더블배틀 — ")
        and "한 편" not in result_of(old), result_of(old))

    # 판 8: 엔진이 돌린 여덟 대 여덟 (엔진이 두 사람 판을 알 때)
    try:
        raw8 = engine_multi()
    except Exception as e:                                  # noqa: BLE001
        raw8 = None
        print("  SKIP 엔진의 두 사람 판이 터졌다 (서버 쪽 작업 중일 수 있다): %r" % (e,))
    if raw8 is None:
        print("     (엔진이 두 사람 판을 모른다 - 여덟 대 여덟 재생은 건너뛴다)")
        return
    v8 = multi_view_of(raw8, "a", you=1)
    chk("판 8: 엔진 로그 - 편마다 여덟, switch 마다 tr",
        len(v8["events"][0]["me"]) == 8 and len(v8["events"][0]["foe"]) == 8
        and all(isinstance(e.get("tr"), int) for e in v8["events"] if e.get("t") == "switch"),
        [e for e in v8["events"] if e.get("t") == "switch" and not isinstance(e.get("tr"), int)][:2])
    ar8, s8, app8 = play(root, "판 8 (두 사람 - 엔진 8:8, 보는 사람은 짝)", v8, timeout=240)
    multi_checks("판 8", ar8, s8)
    chk("판 8: 결과에 같은 편 이름 · 불려 간 판", app8.said and app8.said[-1].startswith("에이 님과 한 편, 비일 · 비이 와(과)")
        and AD.PULLED_TEXT in app8.said[-1], app8.said)
    v8b = multi_view_of(raw8, "b", you=0)
    chk("  상대(비일)가 보면 편이 뒤집히고 그쪽 짝 이름 · 불려 간 판",
        result_of(v8b).startswith("비이 님과 한 편, 에이 · 피 와(과)의 더블배틀")
        and AD.PULLED_TEXT in result_of(v8b) and v8b["result"] != v8["result"], result_of(v8b))
    v8a = multi_view_of(raw8, "a", you=0)
    chk("  건 사람(에이)이 보면 RP 가 적힌다", "RP " in result_of(v8a) and AD.PULLED_TEXT not in result_of(v8a),
        result_of(v8a))
    # 판 길이 (진짜 목표로 어림) - 열여섯 마리 판이 목표 안에 드나
    tgt_old, tgt, mins = real_target
    est = ar8.est_ms / 1000.0
    sc = max(mins, min(1.0, tgt / est)) if est > tgt else 1.0
    sc_old = max(mins, min(1.0, tgt_old / est)) if est > tgt_old else 1.0
    print("     (판 8 길이: 일 %d개 · 어림 %.0f초 -> 목표 %d초: scale %.2f · 연출 x%.1f, 재생 %.0f초쯤"
          " / 예전 목표 %d초였다면 scale %.2f)" % (len(v8["events"]), est, tgt, sc,
                                               min(AD.FX_SPEED_MAX, 1 / sc), est * sc, tgt_old, sc_old))


def solo_main(root):
    """시즌 8: 편마다 한 사람 · 여섯 대 여섯 (서버 로그는 trainers 없는 옛 꼴 그대로)."""
    print("=== 시즌 8: 편마다 한 사람 · 여섯 마리 ===")
    six_a = [mon("GARCHOMP", ["EARTHQUAKE", "DRAGONCLAW"]), mon("TOGEKISS", ["AIRSLASH"]),
             mon("SNORLAX", ["BODYSLAM"], bulky=True), mon("PIKACHU", ["THUNDERBOLT"]),
             mon("GYARADOS", ["WATERFALL"]), mon("SCIZOR", ["BULLETPUNCH"])]
    six_b = [mon("TYRANITAR", ["ROCKSLIDE", "CRUNCH"]), mon("ALAKAZAM", ["PSYCHIC"]), mon("MACHAMP", ["CROSSCHOP"]),
             mon("GENGAR", ["SHADOWBALL"]), mon("LAPRAS", ["SURF"]), mon("ARCANINE", ["FLAMETHROWER"])]
    raw = simulate(six_a, six_b, seed=21)
    v = dict(view_of(raw, "a"), started=True)
    first = [(e["at"], e["slot"]) for e in v["events"] if e.get("t") == "switch"][:4]
    chk("6:6 로그: 명단 여섯 · 여섯 · trainers 없음 · 처음 나오는 둘은 1 · 2번",
        len(v["events"][0]["me"]) == 6 and len(v["events"][0]["foe"]) == 6 and AD.trainers_of(v) is None
        and sorted(first) == [("foe0", 0), ("foe1", 1), ("me0", 0), ("me1", 1)], first)
    ar, seen, app = play(root, "판 S8 (편마다 한 사람 · 6:6)", v)
    seated = seen["first"]["seated"]
    chk("판 S8: 한 사람 판 길 (주인 줄 · 무리 없음) · 첫 기술 때 네 자리 밖에 편마다 넷이 기다린다 (여섯씩)",
        ar.trainers is None and all(x is None for x in seen["first"]["owners"].values())
        and len(ar.roster["me"]) == 6 and len(ar.roster["foe"]) == 6
        and len([k for k in seated if k[0] == "me"]) == 4 and len([k for k in seated if k[0] == "foe"]) == 4,
        (ar.trainers, sorted(seated)))
    seats = [ar._seat_of(side, i) for side in ("me", "foe") for i in range(6)]
    chk("  소집 자리 열둘이 다 다르다", len(set((round(x), round(y)) for x, y in seats)) == 12, seats)
    chk("  건 사람이 보면 RP · '불려 간 판' 없음", "RP " in app.said[-1] and AD.PULLED_TEXT not in app.said[-1], app.said)

    # 재생 목표: 열두 마리 판은 TARGET_SECONDS_MULTI (4:4 옛 판은 TARGET_SECONDS 그대로)
    keep = (AD.TARGET_SECONDS, AD.TARGET_SECONDS_MULTI)
    AD.TARGET_SECONDS, AD.TARGET_SECONDS_MULTI = 1, 10 ** 6

    def paced(view):
        a = AD.ArenaDouble(FakeApp(None, None), view)
        teams = next(e for e in a.view["events"] if e.get("t") == "teams")
        a.roster = {"me": teams["me"], "foe": teams["foe"]}
        a.queue = [e for e in a.view["events"] if e.get("t") != "teams"]
        a._pace()
        return a.scale
    four = view_of(simulate([mon("PIKACHU", ["THUNDERBOLT"]), mon("EEVEE", ["TACKLE"]), mon("SNORLAX", ["BODYSLAM"]),
                             mon("GENGAR", ["SHADOWBALL"])],
                            [mon("MACHAMP", ["CROSSCHOP"]), mon("LAPRAS", ["SURF"]), mon("SCIZOR", ["BULLETPUNCH"]),
                             mon("ARCANINE", ["FLAMETHROWER"])], seed=3))
    s6, s4 = paced(v), paced(four)
    AD.TARGET_SECONDS, AD.TARGET_SECONDS_MULTI = keep
    chk("  재생 목표: 여섯 대 여섯은 TARGET_SECONDS_MULTI · 네 대 넷은 TARGET_SECONDS 그대로", s6 == 1.0 and s4 < 1.0,
        (s6, s4))

    # 결과 글: 서버의 started (상대로 불려 간 사람) - 편마다 한 사람인 판도
    pulled = dict(view_of(raw, "b", rp=0), started=False, rpDelta=0)
    chk("상대로 불려 간 사람이 보면 '불려 간 판 · RP 변화 없음' (같은 편 글은 없다)",
        result_of(pulled) == "가 와(과)의 더블배틀 — %s  (%s · Lv.50 상한)" % (
            {"win": "이겼습니다!", "lose": "졌습니다...", "draw": "비겼습니다."}[pulled["result"]], AD.PULLED_TEXT),
        result_of(pulled))
    old = view_of(raw, "b", rp=0)
    chk("  started 가 없는 옛 한 사람 판은 예전 글 그대로 (불려 간 판 글 없음)", AD.PULLED_TEXT not in result_of(old)
        and "한 편" not in result_of(old), result_of(old))


def main():
    global DEX
    with open(os.path.join(ROOT, "server", "data", "pokedex.json"), encoding="utf-8") as fh:
        DEX = P.Pokedex(json.load(fh))
    keep_log = config.log
    config.log = lambda m, *a, **k: LOGS.append(str(m))
    FX.DEBUG = True                 # 연출 중의 예외를 삼키지 않는다 (Tk 콜백 오류로 잡힌다)
    real_effect = FX.Effect

    class Counted(real_effect):     # 기술 연출이 실제로 몇 편 돌았나 (광역기는 대상마다 한 편)
        def __init__(self, stage, *a, **kw):
            FX_RUNS.append((type(stage).__name__, kw.get("keys")))
            real_effect.__init__(self, stage, *a, **kw)
    FX.Effect = Counted
    # 시간을 줄인다 (모양 · 순서는 그대로)
    for name, v in (("GATHER_MS", 60), ("ENTER_GAP", 4), ("ENTER_MS", 60), ("GREET_MS", 20),
                    ("STEP_IN_MS", 80), ("RESULT_MS", 40), ("LEAVE_MS", 50)):
        setattr(A, name, v)
    real_target = (AD.TARGET_SECONDS, AD.TARGET_SECONDS_MULTI, AD.MIN_SCALE)
    AD.TARGET_SECONDS, AD.MIN_SCALE, AD.MIN_GAP, AD.FX_SPEED, AD.STEP_GAP = 1, 0.05, 4, 30.0, 20
    AD.TARGET_SECONDS_MULTI = 1
    AD.QUICK_OVER = 1e9             # (시간을 줄여서 '너무 긴 판' 으로 잡히지 않게 - 판 6 에서만 켠다)

    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)

    def on_err(exc, val, tb):
        import traceback
        ERRORS.append("".join(traceback.format_exception(exc, val, tb))[-400:])
    root.report_callback_exception = on_err

    print("=== 명단 번호 맞추기 (fix_roster) ===")
    mega_view = {"events": [{"t": "teams", "me": [{"num": 10034, "name": "메가리자몽X", "mega": True}, {"num": 25}],
                             "foe": [{"num": 4}]},
                            {"t": "switch", "who": "me", "at": "me0", "slot": 0, "mon": {"num": 6, "name": "리자몽"}},
                            {"t": "switch", "who": "foe", "at": "foe0", "slot": 0, "mon": {"num": 4}}]}
    fixed = AD.fix_roster(mega_view)["events"][0]["me"][0]
    chk("명단이 메가 모습이면 처음 나온 모습(switch)으로 입장한다", fixed["num"] == 6 and "mega" not in fixed, fixed)
    kept = AD.fix_roster(mega_view, lambda m: False)["events"][0]["me"][0]
    chk("  그 모습의 도트를 못 받았으면 명단 그대로 (안 서는 것보다 낫다)", kept["num"] == 10034, kept)
    chk("  원래 view 는 그대로 둔다", mega_view["events"][0]["me"][0]["num"] == 10034)

    # 판 1: 광역기 · 쓰러짐 · 다음 선수 (a 가 이긴다)
    m1 = simulate([mon("GARCHOMP", ["EARTHQUAKE", "ROCKSLIDE"]), mon("TOGEKISS", ["DAZZLINGGLEAM", "AIRSLASH"]),
                   mon("SNORLAX", ["BODYSLAM"]), mon("PIKACHU", ["THUNDERBOLT"])],
                  [mon("TYRANITAR", ["ROCKSLIDE", "CRUNCH"]), mon("GYARADOS", ["WATERFALL"]),
                   mon("ROTOM", ["THUNDERBOLT"]), mon("SCIZOR", ["BULLETPUNCH"])])
    v1 = view_of(m1, "a")
    chk("판 1: 쓰러짐 · 교체 · 광역기가 들어 있다",
        any(e["t"] == "faint" for e in v1["events"]) and any(e.get("tos") for e in v1["events"])
        and len([e for e in v1["events"] if e["t"] == "switch"]) > 4)
    del FX_RUNS[:]
    ar1, s1, _app = play(root, "판 1 (a 시점, 명단과 다른 바탕화면)", v1,
                         desk=[(25, "피카츄 (바탕화면)"), (133, "이브이 (바탕화면)")])
    chk("판 1: trainers 가 없는 옛 판은 예전 그대로 (한 사람 판 - 주인 줄 없음 · 무리 없음)",
        ar1.trainers is None and all(v is None for v in s1["first"]["owners"].values())
        and all(c[0] == "" and c[1] == "hidden" for c in (s1["first"]["owner_canvas"] or {}).values()),
        (ar1.trainers, s1["first"]["owners"], s1["first"]["owner_canvas"]))
    moves = [e for e in v1["events"] if e["t"] == "move"]
    spread = [r for r in FX_RUNS if r[0] == "_SpreadStage"]
    chk("판 1: 기술 연출이 돌았다 (기술 %d번, 연출 %d편, 광역기 몫 %d편)" % (len(moves), len(FX_RUNS), len(spread)),
        len(FX_RUNS) > len(moves) * 0.6 and spread, FX_RUNS[:6])
    chk("판 1: 광역기는 맞는 자리마다 쓴 자리에서 날아간다",
        all(r[1] and r[1][0] != r[1][1] and r[1][0][:2] in ("me", "fo") for r in FX_RUNS)
        and len(set(r[1][1] for r in spread)) >= 2, spread[:6])
    chk("판 1: 쓰러진 자리에 다음 선수가 같은 자리로 나왔다 (%d번)" % len(s1["repl_ok"]),
        s1["repl_ok"] and all(s1["repl_ok"]), (s1["repl"], s1["repl_ok"]))

    # 판 1 을 b 시점으로 - 바탕화면 도트가 b 의 명단과 같다 (그 도트가 싸우고 제자리로 간다)
    v1b = view_of(m1, "b")
    roster_b = next(e for e in v1b["events"] if e["t"] == "teams")["me"]
    chk("b 시점: 결과가 뒤집혔다", v1["result"] == "win" and v1b["result"] == "lose", (v1["result"], v1b["result"]))
    ar1b, s1b, _app = play(root, "판 1 (b 시점, 바탕화면 도트가 명단과 같다)", v1b,
                           desk=[(m["num"], m["name"]) for m in roster_b])
    chk("b 시점: 바탕화면 도트로 싸웠다 (새로 세운 내 도트 없음)", ar1b.made_mine == [] and ar1b.hidden == [],
        (ar1b.made_mine, ar1b.hidden))
    chk("b 시점: 자리가 a 와 반대 (a 의 me0 이 b 의 foe0)",
        (s1["first"]["plates"]["me0"] or ("",))[0] == (s1b["first"]["plates"]["foe0"] or ("",))[0],
        (s1["first"]["plates"], s1b["first"]["plates"]))

    # 판 2: 사이드체인지
    m2 = simulate([mon("ALAKAZAM", ["ALLYSWITCH"], bulky=True), mon("GARCHOMP", ["DRAGONCLAW"]),
                   mon("SNORLAX", ["BODYSLAM"])],
                  [mon("TYRANITAR", ["CRUNCH"]), mon("SCIZOR", ["BULLETPUNCH"]), mon("GYARADOS", ["WATERFALL"])],
                  seed=11)
    v2 = view_of(m2, "a")
    chk("판 2: 사이드체인지가 들어 있다", any(e["t"] == "swap" for e in v2["events"]))
    _ar, s2, _app = play(root, "판 2 (사이드체인지)", v2)
    chk("판 2: 사이드체인지 뒤 두 도트가 자리를 맞바꿔 섰다 (%d번)" % len(s2["swap_ok"]),
        s2["swap_ok"] and all(s2["swap_ok"]), (s2["swap"], s2["swap_ok"]))

    # 판 3: 턴 제한 무승부 (아무도 안 맞는다)
    side = [mon("SNORLAX", ["GROWL"], bulky=True), mon("BLISSEY", ["GROWL"], bulky=True)]
    m3 = simulate(side, [mon("SNORLAX", ["GROWL"], bulky=True), mon("BLISSEY", ["GROWL"], bulky=True)], turns=3)
    v3 = view_of(m3, "a")
    over = next((e for e in v3["events"] if e["t"] == "over"), {})
    chk("판 3: 턴 제한으로 비겼다", v3["result"] == "draw" and over.get("reason") == "turns", (v3["result"], over))
    _ar, s3, app3 = play(root, "판 3 (턴 제한 무승부)", v3)
    chk("판 3: '비겼습니다' 를 알린다", any("비겼습니다" in m for m in app3.said), app3.said)

    # 판 4: 도트를 하나도 못 만드는 바탕화면 - 재생 · 체력 · 정리는 그대로 돈다
    play(root, "판 4 (도트 없음)", view_of(m1, "a"), no_pets=True)

    # 판 5: 재생 중에 × 로 끈다
    play(root, "판 5 (재생 중 ×)", view_of(m1, "a"), desk=[(25, "피카츄 (바탕화면)")], stop_after=0.6)

    # 판 6: 너무 긴 판 - 흔한 기술은 연출 없이 (쓰러뜨린 · 효과가 굉장한 · 급소 기술만 연출)
    AD.QUICK_OVER = 0
    v6 = view_of(m1, "a")
    del FX_RUNS[:]
    ar6, _s6, _app = play(root, "판 6 (너무 긴 판 - 흔한 기술은 연출 없이)", v6)
    AD.QUICK_OVER = 1e9
    mv6 = [e for e in v6["events"] if e["t"] == "move"]
    quick = [e for e in mv6 if e.get("_quick")]
    keep = [e for e in mv6 if not e.get("_quick")]
    chk("판 6: 흔한 기술만 연출을 뺐다 (기술 %d번 중 %d번 뺌, 연출 %d편)" % (len(mv6), len(quick), len(FX_RUNS)),
        quick and keep and len(FX_RUNS) < len([1 for e in mv6 for _t in (e.get("tos") or [1])])
        and all(not ((e.get("_hit") or {}).get("crit") or ((e.get("_hit") or {}).get("eff") or 0) > 1)
                for e in quick), (len(quick), len(keep), len(FX_RUNS)))

    multi_main(root, real_target)
    solo_main(root)

    try:
        root.destroy()
    except Exception:                                       # noqa: BLE001
        pass
    config.log = keep_log
    print("\n합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
