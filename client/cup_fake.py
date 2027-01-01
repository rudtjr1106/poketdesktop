# -*- coding: utf-8 -*-
"""랜덤 배틀컵 화면 검사가 같이 쓰는 가짜 서버 (test_cup_ui.py · test_cup_draw.py). 꼴은 server/app/cup.py state()."""
import copy
import io
import json
import os
import sys
import time
from types import SimpleNamespace

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from common import cup as CUP                                  # noqa: E402
from common import held as H                                  # noqa: E402

MONS = [("이상해꽃", 3, 1, "B", ("GRASS", "풀"), ("POISON", "독")), ("라프라스", 131, 1, "A", ("WATER", "물"), ("ICE", "얼음")),
        ("밀로틱", 350, 3, "A", ("WATER", "물")), ("대검귀", 503, 5, "A", ("WATER", "물")),
        ("한카리아스", 445, 4, "S", ("DRAGON", "드래곤"), ("GROUND", "땅")), ("뮤츠", 150, 1, "S", ("PSYCHIC", "에스퍼"))]


def card(i):
    name, num, gen, grade = MONS[i][:4]
    ty = MONS[i][4:]
    return {"species": "MON%d" % num, "num": num, "name": name, "gen": gen, "grade": grade, "typeIds": [t[0] for t in ty],
            "types": [t[1] for t in ty], "nature": "TIMID", "ability": "PRESSURE", "abilityKr": "프레셔", "held": "LEFTOVERS",
            "heldKr": "먹다남은음식", "canClaim": i != 0,
            "moves": [{"key": "M%d" % k, "kr": "기술%d" % k, "type": "WATER", "power": 90} for k in range(4)]}


def sprite():
    im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((20, 14, 76, 90), fill=(150, 90, 230, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def rewards(got=()):
    names = {3: ["이상한사탕"], 5: ["은색병뚜껑"], 7: ["환상의 포켓몬 알", "금색병뚜껑", "랜덤 기술머신 뽑기권"],
             10: ["전설의 포켓몬 알", "뽑은 포켓몬 1마리", "칭호 '랜덤 배틀컵 완주'"]}
    return [{"wins": w, "names": n, "once": w >= 7, "got": w in got} for w, n in names.items()]


REAL = {}


def real():
    """진짜 도감 · 세팅 · 도구 (기술 · 도구 고르는 창 검사용). 서버의 choices 와 같은 꼴로 준다."""
    if not REAL:
        from common import pokelogic
        data = os.path.join(ROOT, "server", "data")
        REAL["dex"] = pokelogic.Pokedex(json.load(open(os.path.join(data, "pokedex.json"), encoding="utf-8")))
        REAL["sets"] = CUP.load(os.path.join(data, "cup_sets.json"))
        items = json.load(open(os.path.join(data, "items.json"), encoding="utf-8"))
        items = items.get("items", items)
        REAL["tms"] = json.load(open(os.path.join(data, "tms.json"), encoding="utf-8"))
        REAL["items"] = items if isinstance(items, dict) else dict((it["id"], it) for it in items)
    return REAL


def pool(sid):
    """그 종이 고를 수 있는 기술 (서버의 _moves_for 와 같다)."""
    R = real()
    sp, tm = R["dex"].get(sid), R["tms"]
    return CUP.pool(R["dex"], sp, [tm["tms"][str(n)]["move"] for n in tm["learn"].get(str(sp["num"]), []) if str(n) in tm["tms"]])


def real_team():
    """한카리아스 · 디아루가 · 뮤 ... 추천 세팅 그대로인 여섯 마리 (서버의 card 꼴)."""
    R = real()
    dex, out, used = R["dex"], [], set()
    for sid in ("GARCHOMP", "DIALGA", "MEW", "GYARADOS", "MELMETAL", "SNORLAX"):
        rec, sp = R["sets"][sid], dex.get(sid)
        held = next(k for k in tuple(rec["items"]) + CUP.SPARE_ITEMS if k not in used)
        used.add(held)
        out.append({"species": sid, "num": sp["num"], "name": sp["kr"], "gen": 4, "grade": CUP.grade(sp), "typeIds": list(sp["types"]),
                    "types": [dex.type_name(t) for t in sp["types"]], "nature": rec["nature"], "evs": dict(rec["evs"]),
                    "ability": rec["ability"], "abilityKr": dex.ability_name(rec["ability"]), "held": held, "heldKr": H.name(held),
                    "canClaim": True, "moves": [dict(key=k, kr=dex.move_name(k), type=dex.move(k)["type"]) for k in rec["moves"]]})
    return out


class Api(object):
    def __init__(self):
        self.calls, self.png, self.no_art, self.refuse = [], sprite(), False, None
        self.d = {"name": "랜덤 배틀컵", "open": True, "from": "2027-01-05T00:00:00+09:00", "until": "2027-01-15T00:00:00+09:00",
                  "winMax": 10, "lossMax": 3, "level": 50, "canDraw": True, "fighting": False, "nextDrawIn": 0,
                  "odds": {"S": {"n": 132, "rate": 0.23}, "A": {"n": 91, "rate": 0.158}, "B": {"n": 280, "rate": 0.487},
                           "C": {"n": 72, "rate": 0.125}},
                  "run": None, "claim": None, "rewards": rewards(), "waiting": 3, "seek": None, "found": None}

    def run(self, opened=6, wins=0, losses=0, state="active", why=None):
        self.d["canDraw"] = False
        self.d["run"] = {"id": 1, "state": state, "why": why, "wins": wins, "losses": losses, "opened": opened, "size": 6,
                         "order": [0, 1, 2, 3, 4, 5], "team": [card(i) for i in range(opened)],
                         "next": card(opened) if opened < 6 else None}

    def _say(self, *call):
        self.calls.append(call)
        return copy.deepcopy(self.d)

    def sprite(self, num, shiny=False):
        if self.no_art:
            raise RuntimeError("도트를 못 받는다")
        return self.png, ".png"

    def cup(self):
        return self._say("get")

    def cup_draw(self):
        self.run(0)
        return self._say("draw")

    def cup_open(self, n):
        r = self.d["run"]
        self.run(max(n, r["opened"]), r["wins"], r["losses"])
        return self._say("open", n)

    def cup_order(self, order):
        self.d["run"]["order"] = list(order)
        return self._say("order", list(order))

    def cup_choices(self, idx):
        self.calls.append(("choices", idx))
        if self.refuse:
            raise RuntimeError(self.refuse)
        R, team = real(), self.d["run"]["team"]
        m = team[idx]
        by = dict((x["held"], i) for i, x in enumerate(team) if i != idx and x["held"])
        rec = R["sets"][m["species"]]
        return {"idx": idx, "mon": copy.deepcopy(m), "moves": pool(m["species"]),
                "rec": dict((k, rec[k]) for k in ("moves", "items", "evs", "nature")),
                "items": [{"id": k, "kr": H.name(k), "note": H.effect_note(k), "group": H.group(k), "by": by.get(k)}
                          for k in CUP.items_for(R["items"], m["species"], m["ability"])]}

    def cup_build(self, idx, moves, held):
        self.calls.append(("build", idx, list(moves), held))
        if self.refuse:
            raise RuntimeError(self.refuse)
        R, team = real(), self.d["run"]["team"]
        m, dex = team[idx], R["dex"]
        CUP.equip(team, idx, held, R["sets"])
        m["moves"] = [dict(key=k, kr=dex.move_name(k), type=dex.move(k)["type"]) for k in moves]
        m["evs"], m["nature"] = CUP.fit(dex, dex.get(m["species"]), R["sets"][m["species"]], moves)
        for x in team:
            x["heldKr"] = H.name(x["held"]) if x["held"] else None
        return copy.deepcopy(self.d)

    def cup_seek(self, on):
        self.d["seek"] = {"waited": 0, "max": 600} if on else None
        return self._say("seek", on)

    def cup_answer(self, ok):
        self.d["found"] = dict(self.d["found"] or {}, accepted=True) if ok else None
        return self._say("answer", ok)

    def cup_giveup(self):
        r = self.d["run"]
        self.run(6, r["wins"], r["losses"], "done", "giveup")
        self.d["nextDrawIn"] = 3700
        return self._say("giveup")

    def cup_claim(self, idx):
        self.d["claim"] = None
        return self._say("claim", idx)


def make_app(root, api):
    app = SimpleNamespace(root=root, api=api, settings={}, hub=None, live_battle=None, overlay=None, visit=None, seen=[])
    app.stealth_on = lambda: False
    app.check_live = lambda: app.seen.append("live")
    app.request_sync = lambda: app.seen.append("sync")
    app._tab = lambda key: app.seen.append("tab " + key)
    return app


def pump(root, cond, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.005)
    return False
