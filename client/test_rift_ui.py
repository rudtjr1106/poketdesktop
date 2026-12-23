# -*- coding: utf-8 -*-
"""시간의 균열 (시즌 8) 앱 화면 검사 — 이벤트 탭 · 판 창 · 잇기.

    bash deploy/ops/quiet_tk/run.sh client/test_rift_ui.py      (창이 화면에 안 보이고 포커스를 안 뺏는다)

서버는 안 띄운다 - 가짜 api 가 server/app/rift.py 의 꼴(overview · public · room_state · act · claim · throw · hall)과
common/rift_battle.py 의 view() 꼴로 답한다. 판 그림(view) · 밀기는 만들어 넣는다.

## 무엇을 못 박나

  탭     404 '시즌 8 부터' · 준비 중 · 잠긴 전설(여는 날) · 깬 ★ · 잡기 권리 / 잡음 / ★n로 잡기 · 오늘의 기운 ·
         집결 · ★4 는 집결 밖에서 못 섬 · 대기열(남은 초 · 3초 묻기) · 코드 방(코드 · 시작) · 첫 클리어(도구 없음) · 팀 창
  판 창  보스 · 자리 · 게이지(받은 {v, rate} 로 사이를 그림) · 예고 띠 · 표적 · 얼음 · 준비 빛 · 기술은 게이지가 차야
         (우선도 0.8) · 같은 묶음(seq)은 한 번만 · 늦은 일은 연출 없이 · 모르는 일 · 밀기에 안 터짐 ·
         소켓이 없으면 1초마다 묻기 (since) · 방이 사라지면 '판이 끊겼습니다' · 이기면 잡기 → 볼 → 잡음 · 지면 닫기
  잇기   visit 의 t: rift → app.on_rift_push · 허브 탭 켜고 끄기 · 트레이 줄 · 오른쪽 클릭 줄 · 빛기둥 · 같은 판은 한 번만 연다
"""
import copy
import io
import json
import os
import sys
import tempfile
import time
from types import SimpleNamespace

os.environ.setdefault("POKET_HOME", os.path.join(tempfile.gettempdir(), "poket-test-rift"))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from PIL import Image, ImageDraw                            # noqa: E402

from common import pokelogic as P                           # noqa: E402
from poketdesktop import api as api_mod                     # noqa: E402
from poketdesktop import ball_menu, config, guild_ws        # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import tray as tray_mod                   # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import ui_hub                             # noqa: E402
from poketdesktop import ui_rift                            # noqa: E402
from poketdesktop import ui_rift_battle as RBW              # noqa: E402
from poketdesktop import visit as visit_mod                 # noqa: E402
from poketdesktop.api import ApiError                       # noqa: E402
from test_learn_dialog import texts                         # noqa: E402

OK = FAIL = 0
DATA = os.path.join(ROOT, "server", "data")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def fake_sprite():
    im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((20, 14, 76, 90), fill=(150, 90, 230, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def pump(root, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.01)
    return False


def rest(root, sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def cv_texts(cv):
    out = []
    for it in cv.find_all():
        try:
            if cv.type(it) == "text" and cv.itemcget(it, "state") != "hidden":
                t = cv.itemcget(it, "text")
                if t:
                    out.append(t)
        except tk.TclError:
            pass
    return out


_BUTTONS = []


def track_buttons():
    """만든 단추를 모아 둔다 (단추는 위젯이 아니라 위젯 묶음이다). 테마가 단추 꼴을 바꿔 끼운 뒤에 부른다."""
    cls = U.PushButton
    real = cls.__init__
    if getattr(real, "_tracked", False):
        return

    def init(self, *a, **kw):
        real(self, *a, **kw)
        _BUTTONS.append(self)
    init._tracked = True
    cls.__init__ = init


def buttons(win):
    """창 안에 살아 있는 단추(PushButton · ghost_button) 글 -> 켜짐. 기본 · DP 단추 모두 holder · label.cget · enabled."""
    out = {}
    path = str(win)
    for pb in list(_BUTTONS):
        try:
            if not pb.holder.winfo_exists():
                _BUTTONS.remove(pb)
                continue
            if str(pb.holder).startswith(path + ".") or path == ".":
                out[pb.label.cget("text")] = bool(pb.enabled)
        except tk.TclError:
            pass
    return out


def on(btn):
    return btn is not None and bool(btn.enabled)


# ---------------------------------------------------------------- 자료 (서버 꼴)
KR = {486: "레지기가스", 150: "뮤츠", 382: "가이오가"}
SLOTS = 8                       # 12/16 · 18 · 20 · 22 · 24 · 26 · 28 · 30, 열릴 때 서버가 전설을 뽑는다


def legend(num, i, opened=True, cleared=(), catch=None, nxt=None):
    return {"slot": i + 1, "num": num, "name": KR[num], "kr": KR[num],
            "opensAt": "2026-12-%02dT15:00:00+00:00" % (15 + i * 2),
            "opened": opened, "open": opened, "locked": not opened, "ready": opened,
            "cleared": list(cleared), "best": dict((str(k), 150.0 + k) for k in cleared),
            "next": nxt if nxt is not None else (min(5, (max(cleared) + 1)) if cleared else 1), "catch": catch}


def secret(i, catch=None):
    """아직 안 열린 칸 - 서버는 어느 전설인지 안 준다 (num null · 이름 '???' · types 없음)."""
    return {"slot": i + 1, "num": None, "name": "???", "kr": "???",
            "opensAt": "2026-12-%02dT15:00:00+00:00" % (15 + i * 2),
            "opened": False, "open": False, "locked": True, "ready": False,
            "cleared": [], "best": None, "next": None, "catch": catch}


def overview(on=True, ready=True, rally_open=False, queue=None, room=None, legs=None):
    if legs is None:
        legs = [legend(486, 0, cleared=(1, 2), catch=None),
                legend(150, 1, cleared=(1, 2, 3), catch={"state": "right", "star": 2, "pokemonId": None,
                                                         "ballOptions": [{"id": "POKEBALL", "kr": "몬스터볼",
                                                                          "count": 10, "mult": 1.0, "why": "",
                                                                          "best": False}]}),
                legend(382, 2, cleared=(1,), catch={"state": "caught", "star": 1, "pokemonId": 77}),
                secret(3), secret(4, catch={"state": "none"})] + [secret(i) for i in range(5, SLOTS)]
    return {"on": on, "ready": ready, "now": "2026-12-18T03:00:00+00:00", "start": "2026-12-15T15:00:00+00:00",
            "end": "2026-12-30T15:00:00+00:00", "catchUntil": "2026-12-31T15:00:00+00:00",
            "message": None if (on and ready) else ("균열 관측소가 아직 준비 중입니다." if on else "시간의 균열은 12월 16일 0시에 열립니다."),
            "day": "2026-12-18", "mods": [{"kind": "boss_gauge", "name": "성급한 날"}, {"kind": "crit_up", "name": "날카로운 날"}],
            "rally": {"hours": [12, 21], "minutes": 60, "open": rally_open, "endsIn": 1800 if rally_open else None,
                      "next": "2026-12-18T12:00:00+00:00", "nextIn": 3 * 3600},
            "rules": {"min": 2, "max": 4, "wait": 60, "highStar": 4, "teamMax": 3, "teamLevel": 50,
                      "bossLevels": [60, 63, 66, 70, 74], "perfect": {"1": 3}},
            "legends": legs,
            "team": [{"id": 11, "species": "PIKACHU", "num": 25, "kr": "피카츄", "nickname": None, "level": 77,
                      "shiny": False, "form": None, "types": ["전기"]}],
            "teamSet": False, "queue": queue, "room": room,
            "hall": [{"legend": 486, "name": "레지기가스", "star": 1, "secs": 187.2, "at": "2026-12-16T00:05:00+00:00",
                      "members": [{"name": "지우", "team": [{"species": "PIKACHU", "num": 25, "kr": "피카츄",
                                                            "shiny": False,
                                                            "moves": [{"key": "THUNDERBOLT", "kr": "10만볼트"},
                                                                      {"key": "QUICKATTACK", "kr": "전광석화"}]}]}]}]}


def side(name, num, hp, maxhp, mid=None, fainted=False):
    out = {"species": name, "num": num, "name": name, "level": 50, "hp": hp, "maxhp": maxhp, "status": None,
           "statusKr": None, "gender": "M", "shiny": False, "types": ["노말"], "typeIds": ["NORMAL"], "stages": {},
           "fainted": fainted, "mega": False, "tera": None, "teraKr": None, "ability": None, "abilityKr": None}
    if mid is not None:
        out["id"] = mid
    return out


MOVES = [
    {"key": "THUNDERBOLT", "kr": "10만볼트", "type": "ELECTRIC", "typeKr": "전기", "cat": "special", "power": 90,
     "acc": 100, "pp": 15, "maxpp": 15, "desc": "", "blocked": None, "pri": 0, "gate": 1.0},
    {"key": "QUICKATTACK", "kr": "전광석화", "type": "NORMAL", "typeKr": "노말", "cat": "physical", "power": 40,
     "acc": 100, "pp": 30, "maxpp": 30, "desc": "", "blocked": None, "pri": 1, "gate": 0.8},
    {"key": "IRONTAIL", "kr": "아이언테일", "type": "STEEL", "typeKr": "강철", "cat": "physical", "power": 100,
     "acc": 75, "pp": 15, "maxpp": 15, "desc": "", "blocked": None, "pri": 0, "gate": 1.0},
    {"key": "PROTECT", "kr": "방어", "type": "NORMAL", "typeKr": "노말", "cat": "status", "power": 0,
     "acc": 0, "pp": 10, "maxpp": 10, "desc": "", "blocked": None, "pri": 4, "gate": 0.8},
]


def view(t=10.0, me=0, gauges=(0.5, 0.3), ready=(False, False), frozen=(), out=(), tele=None, over=None,
         boss_hp=3000, shield=None, stance=None, rate=0.0, n=2, blocked=False, **eff):
    players = []
    for k in range(n):
        g = gauges[k] if k < len(gauges) else 0.0
        players.append({
            "p": k, "uid": k + 1, "name": "참가자%d" % (k + 1), "slot": 0,
            "mon": side("피카츄" if k == 0 else "이브이", 25 if k == 0 else 133, 100, 120, mid=11 if k == me else None),
            "team": [side("피카츄", 25, 100, 120, 11), side("이브이", 133, 120, 120, 12)] if k == me else [],
            "gauge": {"v": g, "rate": rate}, "ready": bool(ready[k] if k < len(ready) else False),
            "frozen": k in frozen, "frozenLeft": 3.0 if k in frozen else 0, "waiting": False,
            "out": k in out, "left": False, "damage": 0, "alive": 2})
    b = side("레지기가스", 486, boss_hp, 5000)
    b.update({"shield": shield, "gauge": {"v": 0.4, "rate": 0.05}, "stance": stance, "absorb": None, "form": None,
              "raged": False})
    effects = {"room": 0, "trickroom": False, "inverted": False, "haste": 1.0, "bossMult": 1.0,
               "weather": None, "terrain": None, "channel": None, "gap": None, "wake": None, "center": None,
               "pulseIn": 3.0, "typeBonus": 1.0}
    effects.update(eff)
    return {"t": t, "timeLeft": 230.0, "limit": 240, "star": 2, "legend": {"num": 486, "name": "레지기가스"},
            "boss": b, "players": players, "me": me, "tele": tele,
            "mods": [{"kind": "boss_gauge", "name": "성급한 날", "params": {}}],
            "effects": effects,
            "over": over, "moves": moves_of(blocked), "switches": [1], "canAct": True, "canMega": False,
            "megaUsed": False, "gimmick": None}


def moves_of(blocked):
    out = copy.deepcopy(MOVES)
    if blocked:
        out[1]["blocked"] = True             # no_priority: 전광석화는 막히고 방어(자기에게)는 된다
    return out


def room(state="fighting", v=None, rid=7, **kw):
    out = {"id": rid, "legend": 486, "name": "레지기가스", "star": 2, "code": None, "host": 1, "isHost": True,
           "state": state, "result": None, "secs": None, "note": None, "seq": 1,
           "members": [{"uid": 1, "name": "참가자1", "p": 0, "left": False},
                       {"uid": 2, "name": "참가자2", "p": 1, "left": False}],
           "count": 2, "need": 2, "max": 4, "me": 0, "mods": []}
    if v is not None:
        out["view"] = v
    out.update(kw)
    return out


class FakeApi(object):
    def __init__(self):
        self.png = fake_sprite()
        self.calls = []
        self.data = overview()
        self.closed = False
        self.room_resp = None
        self.act_resp = None
        self.throws = []
        self.claim_resp = {"ok": True, "catch": {"legend": 486, "star": 2, "state": "right"}, "ballOptions": None}

    def sprite(self, num, shiny=False):
        return self.png, ".png"

    def rift(self):
        self.calls.append("rift")
        if self.closed:
            raise ApiError(api_mod.RIFT_CLOSED, 404)
        return copy.deepcopy(self.data)

    def rift_hall(self):
        return {"hall": self.data.get("hall") or []}

    def rift_queue(self, legend, star):
        self.calls.append(("queue", legend, star))
        q = {"legend": legend, "name": KR.get(legend), "star": star, "count": 2, "need": 2, "max": 4,
             "startsIn": 42.0}
        self.data["queue"] = q
        return {"queue": q}

    def rift_queue_leave(self):
        self.calls.append("queue_leave")
        self.data["queue"] = None
        return {"ok": True}

    def rift_code(self, legend, star):
        self.calls.append(("code", legend, star))
        r = room("lobby", code="AB12CD", canStart=False, startNote="2명부터 시작할 수 있습니다. (지금 1명)",
                 members=[{"uid": 1, "name": "참가자1", "p": 0, "left": False}], count=1)
        self.data["room"] = r
        return r

    def rift_code_join(self, code):
        self.calls.append(("join", code))
        return self.data.get("room")

    def rift_code_start(self):
        self.calls.append("start")
        return self.data.get("room")

    def rift_room(self, since=None):
        self.calls.append(("room", since))
        if self.room_resp is None:
            raise ApiError("들어가 있는 균열 방이 없습니다.", 404)
        return copy.deepcopy(self.room_resp)

    def rift_act(self, kind, move="", slot=-1, mega=False, z=False, tera=False):
        self.calls.append(("act", kind, move, slot))
        return copy.deepcopy(self.act_resp) if self.act_resp else {"seq": 2, "events": [], "view": None}

    def rift_leave(self):
        self.calls.append("leave")
        self.data["room"] = None
        return {"ok": True, "left": "lobby"}

    def rift_seen(self):
        self.calls.append("seen")
        return {"ok": True}

    def rift_claim(self, legend, star):
        self.calls.append(("claim", legend, star))
        return copy.deepcopy(self.claim_resp)

    def rift_throw(self, legend, ball):
        self.calls.append(("throw", legend, ball))
        r = self.throws.pop(0) if self.throws else {"caught": True, "shakes": 3}
        return dict(r, ball=ball, balls=9, legend=legend, star=2)

    def rift_set_team(self, ids):
        self.calls.append(("team", tuple(ids)))
        return {"team": self.data["team"], "teamSet": bool(ids)}

    def pvp_team(self):
        return {"restrictedNums": [150, 486]}

    def pokemon(self):
        return []


class FakeOverlay(object):
    def __init__(self, rect):
        self.key = (255, 0, 255)
        self.rect = rect
        self.settings = {}

    def area(self):
        return self.rect


class FakeApp(object):
    def __init__(self, root, api, dex, overlay=None):
        self.root = root
        self.api = api
        self.dex = dex
        self.overlay = overlay
        self.settings = {}
        self.balls = 10
        self.hub = None
        self.visit = None
        self.notes = []
        self.synced = 0
        self.tray_refreshed = 0
        self.rift = ui_rift.RiftController(self)
        self.tabs = []

    def notify(self, msg):
        self.notes.append(msg)

    def request_sync(self):
        self.synced += 1

    def refresh_tray(self):
        self.tray_refreshed += 1

    def bag_changed(self):
        pass

    def on_rift_push(self, ev):
        self.rift.on_push(ev)

    def _tab(self, key):
        self.tabs.append(key)
        return None

    def open_rift(self):
        return ui_rift.open_tab(self)


class HubFakeApp(FakeApp):
    """진짜 앱의 _tab 처럼: 허브를 만들고 그 탭으로 간다."""

    def _tab(self, key):
        self.tabs.append(key)
        if not self.hub:
            self.hub = ui_hub.make(self)
        self.hub.show(key)
        return self.hub.panes.get(key)


ARTS = []                                   # 탭이 도트를 물은 전설 번호


def fits(p, where):
    """균열 칸이 네 줄로 놓여도 눌리지 않는다 (칸의 바라는 폭 <= 받은 폭)."""
    root = p.root
    rest(root, 0.2)
    cells = list(p.cards.values())
    got = [(c.winfo_width(), c.winfo_reqwidth()) for c in cells]
    grid = p.leg_grid
    top = grid.winfo_toplevel()
    right = grid.winfo_rootx() + grid.winfo_width()
    edge = top.winfo_rootx() + top.winfo_width()
    ok = bool(cells) and all(w >= r - 2 for w, r in got) and grid.winfo_reqwidth() <= grid.winfo_width() + 2 \
        and right <= edge and top.winfo_width() > 200
    chk("%s: 여덟 칸이 4 x 2 로 들어간다 (창 폭 %d, 칸 줄 %d, 바라는 %d)"
        % (where, top.winfo_width(), grid.winfo_width(), grid.winfo_reqwidth()), ok,
        (grid.winfo_width(), grid.winfo_reqwidth(), right, edge, got[:2]))


def click(root, widget):
    """누르기 - 창이 안 보여도 바인딩을 부른다."""
    try:
        widget.event_generate("<Button-1>", x=5, y=5)
        rest(root, 0.1)
        return True
    except tk.TclError:
        return False


def live_socket(app, on):
    if on:
        guild_ws.available = lambda: True
        app.visit = SimpleNamespace(sock=SimpleNamespace(connected=True))
    else:
        guild_ws.available = lambda: False
        app.visit = None


# ---------------------------------------------------------------- 검사
def test_logic(dex):
    print("=== 계산 ===")
    chk("게이지: v + rate x 흐른 초", abs(RBW.gauge_at({"v": 0.5, "rate": 0.1}, 2) - 0.7) < 1e-9)
    chk("게이지: 1 을 넘지 않는다", RBW.gauge_at({"v": 0.9, "rate": 0.2}, 5) == 1.0)
    chk("게이지: 이상한 값은 0", RBW.gauge_at(None, 3) == 0.0 and RBW.gauge_at({"v": "x"}, 1) == 0.0)
    chk("문턱: 엔진의 gate 를 쓴다", RBW.move_need({"gate": 0.8}) == 0.8 and RBW.move_need({"gate": 1.0, "pri": 1}) == 1.0)
    chk("문턱: gate 가 없으면 우선도 +1 이상 0.8", RBW.move_need({"pri": 1}) == 0.8 and RBW.move_need({"pri": 0}) == 1.0)
    chk("문턱: 우선도도 없으면 도감의 pri", RBW.move_need({"key": "QUICKATTACK"}, dex) == 0.8
        and RBW.move_need({"key": "TACKLE"}, dex) == 1.0)
    v = view()
    chk("view_of: 방 밀기의 room.view", RBW.view_of({"room": room(v=v)}) is v)
    chk("view_of: sync 밀기의 view", RBW.view_of({"kind": "sync", "room": 7, "view": v}) is v)
    chk("view_of: 판 그림이 없으면 None", RBW.view_of({"room": room("lobby")}) is None)
    chk("표적: target + targets", RBW.tele_targets({"target": None, "targets": [0, 1]}) == [0, 1]
        and RBW.tele_targets({"target": 1, "targets": [1]}) == [1] and RBW.tele_targets(None) == [])
    chk("결과: view.over", RBW.result_of({"over": "won"}) == "won")
    chk("결과: over 밀기의 result (abandoned · cancelled 도)", RBW.result_of(None, {"result": "cancelled"}) == "cancelled"
        and RBW.result_of({}, {"result": "abandoned"}) == "abandoned")
    chk("결과: 끝나지 않았으면 None", RBW.result_of({"over": None}) is None)
    chk("자세 끝(cat None)은 상태 줄에서 뺀다", RBW.ind_label("stance", {"cat": None, "secs": 0}) is None)
    chk("흡수는 typeKr 로 적는다", RBW.ind_label("absorb", {"type": "WATER", "typeKr": "물", "left": 5})[0] == "흡수 · 물")
    chk("가속 1.0 은 안 적는다", RBW.ind_label("haste", 1.0) is None and RBW.ind_label("haste", 1.3)[0] == "가속 x1.3")
    pc = ui_rift.pillar_card({"open": False, "nextIn": 300, "next": "2026-12-18T03:00:00+00:00", "minutes": 60})
    chk("빛기둥: 집결 5분 전이면 카드 (그 집결의 열쇠)", pc and pc["leftSec"] == 300 and pc["session"] == "rift-2026-12-18-12",
        pc)
    chk("빛기둥: 한 시간 전이면 없다", ui_rift.pillar_card({"open": False, "nextIn": 3600}) is None)
    chk("빛기둥: 집결이 열리고 30분이면 없다", ui_rift.pillar_card({"open": True, "endsIn": 1800, "minutes": 60}) is None)
    chk("★ 문턱: 깬 다음 ★ 까지", ui_rift.star_ok({"next": 2}, 3, {}, False)[0] is False
        and ui_rift.star_ok({"next": 3}, 3, {}, False)[0] is True)
    chk("★ 문턱: ★4 는 집결에만", ui_rift.star_ok({"next": None}, 4, {"highStar": 4}, False)[0] is False
        and ui_rift.star_ok({"next": None}, 4, {"highStar": 4}, True)[0] is True)
    a = overview()
    b = copy.deepcopy(a)
    b["now"] = "2026-12-18T03:00:09+00:00"
    b["rally"]["nextIn"] -= 9
    chk("모양: 흐르는 값(now · nextIn)은 다시 그리지 않는다", ui_rift.shape_of(a) == ui_rift.shape_of(b))

    print("=== api ===")
    paths = []

    class _A(api_mod.Api):
        def __init__(self):
            pass

        def _call(self, method, path, body=None, timeout=None):
            paths.append((method, path, body))
            if path == "/api/rift":
                raise ApiError("요청이 거부되었습니다. (404)", 404)
            if path.startswith("/api/rift/room"):
                raise ApiError("들어가 있는 균열 방이 없습니다.", 404)
            return {"ok": True}
    a = _A()
    try:
        a.rift()
        got = None
    except ApiError as e:
        got = e
    chk("옛 서버의 404 는 '시즌 8 부터'", got is not None and got.status == 404 and "시즌 8" in got.message,
        getattr(got, "message", got))
    try:
        a.rift_room(since=5)
        got = None
    except ApiError as e:
        got = e
    chk("서버의 404 글은 그대로", got is not None and got.message == "들어가 있는 균열 방이 없습니다.")
    chk("방 묻기는 since 를 싣는다", paths[-1][1] == "/api/rift/room?since=5", paths[-1])
    a.rift_queue(486, "2")
    chk("대기열 서기 {legend, star}", paths[-1] == ("POST", "/api/rift/queue", {"legend": 486, "star": 2}), paths[-1])
    a.rift_act("move", "QUICKATTACK", -1)
    chk("행동 {kind, move, slot, mega, z} (테라는 켰을 때만)", paths[-1][1] == "/api/rift/act"
        and paths[-1][2].get("kind") == "move" and paths[-1][2].get("move") == "QUICKATTACK", paths[-1])
    a.rift_throw(486, "GREATBALL")
    chk("볼 {legend, ball, hour}", paths[-1][2].get("ball") == "GREATBALL" and "hour" in paths[-1][2], paths[-1])
    a.rift_seen()
    chk("결과를 봤다 /api/rift/seen", paths[-1][1] == "/api/rift/seen")


def test_pane(root, dex):
    print("=== 탭: 시즌 8 전 (404) ===")
    api = FakeApi()
    api.closed = True
    app = FakeApp(root, api, dex)
    p = ui_rift.RiftPane(app)
    pump(root, lambda: "rift" in api.calls and p.err is not None)
    rest(root, 0.2)
    t = " ".join(texts(p.win))
    chk("'시즌 8 부터' 를 적는다", "시즌 8 부터" in t, t[:120])
    chk("전설 칸은 없다", "균열 여섯" not in t)
    p.close()

    print("=== 탭: 첫 칸이 열리기 전 (모두 숨음) ===")
    api = FakeApi()
    api.data = overview(legs=[secret(i) for i in range(SLOTS)])
    api.data["hall"] = []
    app = FakeApp(root, api, dex)
    p = ui_rift.RiftPane(app)
    pump(root, lambda: p.data is not None)
    rest(root, 0.2)
    t = " ".join(texts(p.win))
    chk("여덟 칸 모두 '???' · 고른 전설 없음 · 대기열 · 코드 방 단추 없음", len(p.cards) == 8 and t.count("???") == 8
        and p.selected is None and p.queue_btn is None and p.code_btn is None and "0 / 8 열림" in t, t[:200])
    chk("  도트를 하나도 안 묻는다", not ARTS, ARTS)
    click(root, p.cards["slot1"])
    chk("  눌러도 안 터지고 여는 날", "12/16(수) 0시에 열립니다" in p.status._label.cget("text"),
        p.status._label.cget("text"))
    p.close()

    print("=== 탭: 준비 중 ===")
    api = FakeApi()
    api.data = overview(ready=False)
    app = FakeApp(root, api, dex)
    p = ui_rift.RiftPane(app)
    pump(root, lambda: p.data is not None)
    rest(root, 0.2)
    t = " ".join(texts(p.win))
    chk("'준비 중' 을 적는다", "준비 중" in t, t[:160])
    chk("대기열 서기는 못 누른다", p.queue_btn is not None and not on(p.queue_btn))
    p.close()

    print("=== 탭: 전설 · 기운 · 집결 · 기록 ===")
    api = FakeApi()
    app = FakeApp(root, api, dex)
    live_socket(app, False)
    p = ui_rift.RiftPane(app)
    app.hub = SimpleNamespace(panes={"rift": p}, frames={"rift": None})     # 앱이 밀기를 이 탭으로 넘긴다
    pump(root, lambda: p.data is not None)
    rest(root, 0.3)
    t = " ".join(texts(p.win))
    chk("균열 여덟 칸 (4 x 2)", len(p.cards) == 8 and "여덟 균열" in t and "3 / 8 열림" in t
        and [p.cards[k].grid_info().get("row") for k in ("slot4", "slot5")] == [0, 1]
        and p.cards["slot8"].grid_info().get("column") == 3,
        (len(p.cards), sorted(map(str, p.cards))))
    chk("숨은 칸: '???' · 여는 날 (KST)", t.count("???") == 5 and "12/22(화) 0시에 열립니다" in t
        and "12/30(수) 0시에 열립니다" in t, [x for x in texts(p.win) if "열립니다" in x][:6])
    chk("도트는 열린 전설만 묻는다 (num null 은 안 묻는다)", None not in ARTS and set(ARTS) <= {486, 150, 382}
        and len(ARTS) >= 1, ARTS)
    chk("숨은 칸에는 잡기 · 볼 단추가 없다 (catch: none 이어도)", buttons(p.cards["slot5"]) == {}
        and buttons(p.cards["slot4"]) == {} and "볼 던지기" in buttons(p.cards[150]), buttons(p.cards["slot5"]))
    fits(p, "탭 창(900)")
    sel0 = p.selected
    clicked = click(root, p.cards["slot6"])
    chk("숨은 칸을 누르면 고르지 않고 여는 날만 알려 준다", p.selected == sel0
        and "12/26(토) 0시에 열립니다" in p.status._label.cget("text")
        and "열려야 알 수 있습니다" in p.status._label.cget("text"), (clicked, p.status._label.cget("text")))
    p.select(None)
    chk("  번호 없는 고르기는 무시한다", p.selected == sel0)
    chk("열린 전설은 이름", "레지기가스" in t and "뮤츠" in t)
    chk("깬 ★ 와 최고 기록", "★2 최고 2분 32초" in t, [x for x in texts(p.win) if "최고" in x])
    chk("잡기 권리 ★2 · 볼 던지기", "잡기 권리 ★2" in t and "볼 던지기" in buttons(p.win), list(buttons(p.win))[:12])
    chk("잡은 전설은 '잡음 ★1'", "잡음 ★1" in t)
    chk("깼는데 아직 안 잡았으면 '★2로 잡기'", "★2로 잡기" in buttons(p.win), list(buttons(p.win)))
    chk("오늘의 기운 이름 · 풀이", "성급한 날" in t and "보스 게이지가 빨리 찬다" in t, t[:400])
    chk("집결 시각 · 다음 집결", "집결 12 · 21시" in t and "다음 집결" in (p.clock.cget("text") or ""),
        p.clock.cget("text"))
    chk("첫 클리어: 사람 · 포켓몬 · 기술 · 시간", "레지기가스 ★1" in t and "지우: 피카츄 (10만볼트 · 전광석화)" in t
        and "3분 07초" in t, [x for x in texts(p.win) if "지우" in x or "★1  ·" in x])
    chk("첫 클리어에 도구는 없다", "도구" not in t and "지닌" not in t)
    chk("팀: 바탕화면 파티 앞 3마리 안내", "바탕화면 파티 앞 3마리" in t and "피카츄 Lv.77" in t)
    chk("고른 전설은 열린 것 중 가장 늦게 열린 것", p.selected == 382, p.selected)
    chk("평소에는 30초마다 묻는다 (집결 경계 전)", p.poll_ms == ui_rift.IDLE_POLL_MS, p.poll_ms)

    p.select(150)
    rest(root, 0.1)
    chk("뮤츠(★3 까지 깸)를 고르면 다음 ★(4)가 골라진다", p.star == 4, p.star)
    t = " ".join(texts(p.win))
    chk("★4 는 집결 밖에서 못 선다", not on(p.queue_btn) and "집결 시각에만" in t, t[-400:])
    p.select(486)
    rest(root, 0.1)
    chk("레지기가스(★2 까지 깸)는 ★3", p.star == 3, p.star)
    p.pick_star(4)
    rest(root, 0.1)
    t = " ".join(texts(p.win))
    chk("깬 다음 ★ 보다 위는 못 선다 (까닭)", not on(p.queue_btn) and "★3 를 깬 뒤에" in t)
    p.pick_star(3)
    rest(root, 0.1)
    chk("★3 은 선다", on(p.queue_btn))
    t = " ".join(texts(p.win))
    chk("★ 줄: 보스 레벨 · 제한 시간", "보스 Lv.66" in t and "제한 4분 30초" in t, t[:300])

    print("=== 탭: 대기열 ===")
    p.queue_join()
    pump(root, lambda: ("queue", 486, 3) in api.calls and p.data.get("queue"))
    rest(root, 0.2)
    t = " ".join(texts(p.win))
    chk("대기열에 섰다 · 몇 명", "대기열에 서 있다" in t and "2 / 4명" in t, t[:200])
    chk("시작까지 남은 초를 센다", "초 뒤 판이 열린다" in (p.queue_clock.cget("text") or ""), p.queue_clock.cget("text"))
    chk("소켓이 없으면 3초마다 묻는다 (자리 지키기)", p.poll_ms == ui_rift.WAIT_POLL_MS, p.poll_ms)
    chk("앱이 기다리는 중으로 안다", app.rift.waiting)
    chk("기다리는 동안 다른 대기열은 못 선다", p.queue_btn is None or not on(p.queue_btn))
    app.rift.on_push({"t": "rift", "kind": "queue", "queue": None, "note": "한동안 소식이 없어 대기열에서 뺐습니다."})
    rest(root, 0.1)
    chk("밀기(queue: null)로 대기열 칸이 걷힌다", not p.data.get("queue") and "한동안 소식이 없어" in p.status._label.cget("text"),
        p.status._label.cget("text"))
    api.data["queue"] = {"legend": 486, "name": "레지기가스", "star": 3, "count": 2, "need": 2, "max": 4, "startsIn": 30}
    p.refresh()
    pump(root, lambda: bool(p.data.get("queue")))
    rest(root, 0.1)
    p.queue_leave()
    pump(root, lambda: "queue_leave" in api.calls and not p.data.get("queue"))
    chk("대기열에서 나가기", "queue_leave" in api.calls)

    print("=== 탭: 코드 방 ===")
    p.code_create()
    pump(root, lambda: ("code", 486, 3) in api.calls and p.data.get("room"))
    rest(root, 0.2)
    t = " ".join(texts(p.win))
    chk("방 코드가 보인다", "AB12CD" in t and "코드 방" in t, t[:200])
    chk("혼자면 시작을 못 누른다", p.start_btn is not None and not on(p.start_btn))
    chk("까닭을 적는다", "2명부터" in t)
    api.data["room"] = room("lobby", code="AB12CD", canStart=True, startNote="")
    app.rift.on_push({"t": "rift", "kind": "room", "room": api.data["room"]})
    rest(root, 0.2)
    chk("친구가 들어오면(밀기) 시작이 켜진다", on(p.start_btn))
    p.code_start()
    pump(root, lambda: "start" in api.calls)
    chk("시작을 누르면 서버로", "start" in api.calls)
    p.code_var.set(" ab12cd ")
    api.data["room"] = None
    p.refresh()
    pump(root, lambda: not p.data.get("room"))
    rest(root, 0.1)
    p.code_join()
    pump(root, lambda: any(c[0] == "join" for c in api.calls if isinstance(c, tuple)))
    chk("코드로 들어가기 (대문자로)", ("join", "AB12CD") in api.calls, [c for c in api.calls if isinstance(c, tuple)])

    print("=== 탭: 팀 창 ===")
    tw = p.open_team()
    pump(root, lambda: getattr(tw, "ready", False), 8)
    chk("팀 창이 균열 규칙으로 뜬다 (3마리 · Lv.50 · 전설 하나 · 같은 종 하나)",
        tw is not None and tw.max == 3 and tw.cap == 50 and tw.restricted_max == 1 and tw.same_max == 1
        and 486 in tw.restricted, (getattr(tw, "max", None), getattr(tw, "cap", None)))
    chk("바탕화면 파티 앞 3마리가 골라져 있다", tw.picked == [11], tw.picked)
    tw.close()

    print("=== 탭: 볼 던지기 (권리) ===")
    picked = {}
    real = ball_menu.popup

    def fake_popup(root_, event, options, on_pick, on_close=None, **kw):
        picked["opts"] = options
        on_pick("POKEBALL")
        return None
    ball_menu.popup = fake_popup
    try:
        api.throws = [{"caught": False, "shakes": 1, "message": "앗! 포켓몬이 튀어나와버렸다!"}]
        p.throw_menu(find(p.data, 150))
        pump(root, lambda: ("throw", 150, "POKEBALL") in api.calls and "튀어나와" in p.status._label.cget("text"))
        chk("놓치면 서버의 글", "튀어나와" in p.status._label.cget("text"), p.status._label.cget("text"))
        chk("볼 메뉴는 서버의 ballOptions", picked.get("opts") and picked["opts"][0]["count"] == 10)
        chk("볼 수를 맞춘다", app.balls == 9 and app.tray_refreshed >= 1)
        api.data["legends"][1]["catch"] = {"state": "caught", "star": 2, "pokemonId": 99}
        p.throw_menu(find(p.data, 150))
        pump(root, lambda: app.synced >= 1)
        chk("잡으면 동기화 · 탭을 다시 그린다", app.synced >= 1)
    finally:
        ball_menu.popup = real
    p.close()
    app.hub = None
    live_socket(app, False)


def find(d, num):
    return ui_rift.find_legend(d, num)


def open_window(root, app, v=None, rid=7):
    app.rift.on_push({"t": "rift", "kind": "room", "room": room("fighting", v or view(), rid=rid)})
    pump(root, lambda: app.rift.battle is not None)
    w = app.rift.battle
    rest(root, 0.3)
    return w


def item_state(cv, item):
    try:
        return cv.itemcget(item, "state") or "normal"
    except tk.TclError:
        return "?"


def test_battle(root, dex):
    print("=== 판 창: 그리기 ===")
    api = FakeApi()
    app = FakeApp(root, api, dex)
    live_socket(app, True)
    w = open_window(root, app)
    chk("방 밀기(fighting)로 판 창이 뜬다", w is not None and w.alive)
    cvt = cv_texts(w.cv)
    chk("보스 이름 · 체력", any("레지기가스" in x for x in cvt) and any("3,000 / 5,000" in x for x in cvt), cvt[:8])
    chk("자리 둘 · 내 자리 표시", any("참가자1 (나)" in x for x in cvt) and any("참가자2" == x for x in cvt), cvt)
    chk("★ · 인원", any("★2" in x and "2명" in x for x in cvt), cvt)
    chk("남은 시간", "남은 3:50" in w.timer.cget("text"), w.timer.cget("text"))
    chk("예고가 없으면 띠가 숨는다", item_state(w.cv, w.tele_box) == "hidden")
    x0, _y0, gw, _h = w.slots[0]["ggeom"]
    x1 = w.cv.coords(w.slots[0]["gbar"])[2]
    chk("내 게이지 0.5 를 그린다", abs((x1 - x0) / float(gw) - 0.5) < 0.03, (x1 - x0) / float(gw))
    chk("기술 넷", len(w._cells) == 4, list(w._cells))
    # 기술 1~4 키 (12/21 게시판) - 칸을 누른 것과 같이 use_move 를 부른다
    from poketdesktop import battle_keys as BK
    seen = []
    w.use_move = seen.append
    try:
        r_key = BK.press(w, 0)
    finally:
        del w.use_move
    chk("기술 1 키 = 첫 기술 칸 (12/21 게시판)", bool(w.win.bind("<KeyPress-1>")) and r_key == "break"
        and seen == [w._key_moves[0]["key"]], (seen, r_key))
    was = w.mega.shown
    w.mega.show(True)
    BK.press_mega(w)
    chk("5 키 = 메가진화 단추 (12/22 게시판)", bool(w.win.bind("<KeyPress-5>")) and w.mega.on, w.mega.on)
    BK.press_mega(w)
    w.mega.show(was)
    chk("게이지 0.5: 기술을 못 누른다", not w.move_ready("THUNDERBOLT") and not w.move_ready("QUICKATTACK"))
    w.use_move("THUNDERBOLT")
    rest(root, 0.1)
    chk("못 누르는 기술은 서버로 안 간다", not any(c[0] == "act" for c in api.calls if isinstance(c, tuple)))
    chk("  까닭을 말한다", "게이지" in (w.msg.cget("text") or ""), w.msg.cget("text"))
    chk("교체도 못 누른다", not on(w.switch_btn))

    print("=== 판 창: 게이지 사이 그리기 · 문턱 ===")
    w.on_push({"t": "rift", "kind": "sync", "room": 7, "seq": 1, "view": view(gauges=(0.7, 0.3), rate=0.1)})
    rest(root, 0.05)
    chk("0.7 에서는 아직 (우선도 0.8)", not w.move_ready("QUICKATTACK"))
    pump(root, lambda: w.move_ready("QUICKATTACK"), 3)
    chk("받은 rate 로 차 올라 0.8 이면 우선도 기술이 켜진다", w.move_ready("QUICKATTACK") and not w.move_ready("THUNDERBOLT"),
        w._gauge(0))
    chk("방어(우선도 +4)도 0.8", w.move_ready("PROTECT"))
    pump(root, lambda: w.move_ready("THUNDERBOLT"), 4)
    chk("1.0 이면 모든 기술", w.move_ready("THUNDERBOLT"))
    rest(root, 0.15)
    chk("준비 빛 · 교체가 켜진다", item_state(w.cv, w.slots[0]["glow"]) == "normal"
        and on(w.switch_btn))

    print("=== 판 창: 누르기 · 같은 묶음은 한 번 ===")
    hit_ev = [{"t": "move", "who": "me", "p": 0, "move": "10만볼트", "text": "피카츄의 10만볼트!", "at": 10.2},
              {"t": "hit", "target": "foe", "p": 0, "hp": 2500, "at": 10.2}]
    api.act_resp = {"seq": 5, "events": hit_ev, "view": view(t=10.3, gauges=(0.0, 0.4), boss_hp=2500), "over": None}
    count = {"n": 0}
    real_enqueue = w._enqueue

    def counting(evs):
        count["n"] += 1
        return real_enqueue(evs)
    w._enqueue = counting
    w.use_move("THUNDERBOLT")
    chk("누르면 바로 내 게이지를 0 부터 (두 번 안 눌리게)", not w.move_ready("THUNDERBOLT"))
    pump(root, lambda: any(c[:3] == ("act", "move", "THUNDERBOLT") for c in api.calls if isinstance(c, tuple)))
    pump(root, lambda: count["n"] >= 1)
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 5, "events": hit_ev})
    rest(root, 0.1)
    chk("행동 답 · 밀기의 같은 묶음(seq 5)은 한 번만 재생", count["n"] == 1, count["n"])
    pump(root, lambda: not w._playing, 4)
    rest(root, 0.1)
    chk("재생이 끝나면 보스 체력이 맞는다", any("2,500 / 5,000" in x for x in cv_texts(w.cv)), cv_texts(w.cv)[:5])
    w._enqueue = real_enqueue

    print("=== 판 창: 예고 · 표적 · 얼음 · 자세 ===")
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 6, "events": [
        {"t": "tele", "id": "m1", "kind": "mark", "name": "조준!", "secs": 3.0, "target": 1, "targets": [1],
         "at": 10.4, "text": "조준!"}]})
    rest(root, 0.15)
    chk("예고 띠가 뜬다 (패턴 이름)", item_state(w.cv, w.tele_box) == "normal"
        and w.cv.itemcget(w.tele_name, "text") == "조준!", w.cv.itemcget(w.tele_name, "text"))
    chk("  표식 · 표적 이름", "참가자2" in w.cv.itemcget(w.tele_kind, "text"), w.cv.itemcget(w.tele_kind, "text"))
    chk("  남은 초", w.cv.itemcget(w.tele_secs, "text").endswith("초"))
    chk("표적 자리에 테 · ▼ 표적", item_state(w.cv, w.slots[1]["ring"]) == "normal"
        and w.cv.itemcget(w.slots[1]["target"], "text") == "▼ 표적" and item_state(w.cv, w.slots[0]["ring"]) == "hidden")
    bx = w.cv.coords(w.tele_bar)
    rest(root, 0.5)
    bx2 = w.cv.coords(w.tele_bar)
    chk("예고 막대가 줄어든다", bx2[2] < bx[2], (bx, bx2))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 7, "events": [{"t": "teleEnd", "id": "m1", "at": 13.4}]})
    rest(root, 0.15)
    chk("예고 끝이면 띠 · 테가 걷힌다", item_state(w.cv, w.tele_box) == "hidden"
        and item_state(w.cv, w.slots[1]["ring"]) == "hidden")
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 8, "events": [
        {"t": "freeze", "p": 0, "secs": 5, "at": 13.5, "pat": "fz"}]})
    rest(root, 0.15)
    chk("얼음: 얼음 칸 · 기술이 잠긴다", item_state(w.cv, w.slots[0]["ice"]) == "normal" and w._locked())
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 9, "events": [{"t": "thaw", "p": 0, "by": 1, "at": 14}]})
    rest(root, 0.15)
    chk("녹으면 풀린다", item_state(w.cv, w.slots[0]["ice"]) == "hidden" and not w._mine().get("frozen"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 10, "events": [
        {"t": "stance", "cat": "physical", "secs": 8, "at": 14.1, "text": "거울 자세"}]})
    rest(root, 0.15)
    chk("반사 자세가 보스 상태 줄에", "반사 자세 · 물리" in w.cv.itemcget(w.status_text, "text"),
        w.cv.itemcget(w.status_text, "text"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 11, "events": [
        {"t": "stance", "cat": None, "secs": 0, "at": 15, "text": "반사 자세가 풀렸다."}]})
    rest(root, 0.15)
    chk("자세가 풀리면 지운다", "반사 자세" not in w.cv.itemcget(w.status_text, "text"))
    w.on_push({"t": "rift", "kind": "sync", "room": 7, "seq": 11,
               "view": view(t=15.0, gauges=(0.2, 0.2), shield={"hp": 400, "maxhp": 800, "left": 12.0})})
    rest(root, 0.15)
    sx0, _sy, sw_, _sh = w.shield_geom
    chk("보호막 {hp, maxhp, left} (초)", item_state(w.cv, w.shield_bar) == "normal"
        and abs((w.cv.coords(w.shield_bar)[2] - sx0) / float(sw_) - 0.5) < 0.03
        and "12초 안에" in w.cv.itemcget(w.shield_text, "text"), w.cv.itemcget(w.shield_text, "text"))

    print("=== 판 창: 엔진의 새 일 ===")
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 40, "events": [
        {"t": "tele", "id": "m2", "kind": "mark", "name": "조준!", "secs": 3.0, "target": 0, "targets": [0],
         "at": 15.1}]})
    rest(root, 0.15)
    chk("표식이 나를 찍었다", item_state(w.cv, w.slots[0]["ring"]) == "normal"
        and item_state(w.cv, w.slots[1]["ring"]) == "hidden")
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 41, "events": [
        {"t": "msg", "who": "me", "p": 1, "text": "이브이 은(는) 주목의 대상이 되었다! 표식이 옮겨 왔다!", "at": 15.6},
        {"t": "tele", "id": "m2", "kind": "mark", "name": "조준!", "secs": 2.5, "target": 1, "targets": [1],
         "redirect": True, "at": 15.6}]})
    rest(root, 0.15)
    chk("날따름(redirect): 같은 id 로 다시 오면 테가 옮겨 간다", item_state(w.cv, w.slots[1]["ring"]) == "normal"
        and item_state(w.cv, w.slots[0]["ring"]) == "hidden" and "참가자2" in w.cv.itemcget(w.tele_kind, "text"))
    chk("  예고 막대는 처음 길이 그대로 (3초 중 남은 만큼)", w._tele and abs(w._tele["total"] - 3.0) < 1e-6,
        w._tele and w._tele.get("total"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 42, "events": [
        {"t": "teleEnd", "id": "m2", "at": 18.1},
        {"t": "tele", "id": "fz", "kind": "freeze", "name": "얼음 표식", "secs": 3.0, "target": None,
         "targets": [0, 1], "at": 18.2}]})
    rest(root, 0.15)
    chk("얼음 표식 둘 (target 없이 targets)", item_state(w.cv, w.slots[0]["ring"]) == "normal"
        and item_state(w.cv, w.slots[1]["ring"]) == "normal")
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 43, "events": [
        {"t": "teleEnd", "id": "fz", "at": 21.2},
        {"t": "channel", "need": 4, "got": 0, "secs": 10, "at": 21.3, "pat": "c1",
         "text": "레지기가스 이(가) 기를 모으기 시작했다!"}]})
    rest(root, 0.15)
    chk("기 모으기 0/4 타입 (상태 줄)", "기 모으기 0/4 타입" in w.cv.itemcget(w.status_text, "text"),
        w.cv.itemcget(w.status_text, "text"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 44, "events": [
        {"t": "channel", "need": 4, "got": 2, "secs": 8, "type": "ELECTRIC", "typeKr": "전기", "at": 22.0}]})
    rest(root, 0.15)
    chk("  새 타입이 맞으면 2/4", "기 모으기 2/4 타입" in w.cv.itemcget(w.status_text, "text"),
        w.cv.itemcget(w.status_text, "text"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 45, "events": [{"t": "channelCut", "at": 22.5}]})
    rest(root, 0.15)
    chk("  끊으면 지운다", "기 모으기" not in w.cv.itemcget(w.status_text, "text"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 46, "events": [
        {"t": "shieldUp", "hp": 800, "maxhp": 800, "secs": 15, "at": 22.6, "pat": "sh", "text": "보호막이 섰다!"}]})
    pump(root, lambda: not w._playing, 3)
    rest(root, 0.1)
    sx0, _sy, sw_, _sh = w.shield_geom
    chk("보호막이 선다 (shieldUp: 가득 · 남은 초)", item_state(w.cv, w.shield_bar) == "normal"
        and abs((w.cv.coords(w.shield_bar)[2] - sx0) / float(sw_) - 1.0) < 0.03
        and "초 안에 깨야" in w.cv.itemcget(w.shield_text, "text"), w.cv.itemcget(w.shield_text, "text"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 47, "events": [
        {"t": "shieldHeld", "at": 37.6, "text": "보호막을 깨지 못했다!"},
        {"t": "roar", "who": "foe", "pat": "sh", "at": 37.6, "text": "레지기가스의 포효!"},
        {"t": "leave", "p": 1, "who": "me", "text": "참가자2 님이 균열에서 물러났다.", "at": 37.7}]})
    pump(root, lambda: not w._playing, 4)
    rest(root, 0.15)
    chk("못 깨면(shieldHeld) 막을 걷는다", item_state(w.cv, w.shield_bar) == "hidden")
    chk("나간 사람(leave) 자리는 '나감'", w.cv.itemcget(w.slots[1]["mark"], "text") == "나감"
        and w._player(1).get("left"), w.cv.itemcget(w.slots[1]["mark"], "text"))
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 48, "events": [
        {"t": "mods", "mods": [{"kind": "no_priority", "name": "느긋한 날"}], "at": 37.8},
        {"t": "over", "result": "won", "text": "다른 판의 끝", "at": 37.8, "pat": "zz"}]})
    pump(root, lambda: not w._playing, 3)
    chk("기운(mods) 일은 머리줄에", "느긋한 날" in " ".join(cv_texts(w.cv)) + " ".join(texts(w.win)),
        [x for x in cv_texts(w.cv) if "날" in x])
    chk("over 일만으로는 결과 칸을 안 연다 (over 밀기 · 판 그림이 연다)", not w._result_shown)
    v = view(t=38.0, gauges=(0.2, 0.2), trickroom=True, inverted=True)
    v["players"][1]["left"] = True
    w.on_push({"t": "rift", "kind": "sync", "room": 7, "seq": 48, "view": v})
    rest(root, 0.15)
    chk("트릭룸으로 뒤집힌 게이지 (effects.inverted)", "트릭룸 (느린 쪽이 빨리)" in w.cv.itemcget(w.status_text, "text"),
        w.cv.itemcget(w.status_text, "text"))
    v = view(t=38.5, gauges=(0.2, 0.2), trickroom=True, inverted=False, room=8.0)
    v["players"][1]["left"] = True
    w.on_push({"t": "rift", "kind": "sync", "room": 7, "seq": 48, "view": v})
    rest(root, 0.15)
    chk("  반전 + 트릭룸이면 그대로", "반전 + 트릭룸" in w.cv.itemcget(w.status_text, "text"),
        w.cv.itemcget(w.status_text, "text"))
    v = view(t=39.0, gauges=(0.2, 0.2), channel={"need": 3, "got": 1, "types": ["FIRE"], "left": 6.0})
    v["players"][1]["left"] = True
    w.on_push({"t": "rift", "kind": "sync", "room": 7, "seq": 48, "view": v})
    rest(root, 0.15)
    t_ = w.cv.itemcget(w.status_text, "text")
    chk("판 그림의 기 모으기 {need, got, types, left} · 반전이 풀리면 지운다", "기 모으기 1/3 타입" in t_
        and "트릭룸" not in t_ and "반전" not in t_, t_)

    print("=== 판 창: 짧게 · 안 터짐 ===")
    fast = {"n": 0}
    real_fast = w._apply_fast

    def counting_fast(ev):
        fast["n"] += 1
        return real_fast(ev)
    w._apply_fast = counting_fast
    stale = [{"t": "move", "who": "me", "p": 1, "move": "몸통박치기", "text": "이브이의 몸통박치기!", "at": 3.0},
             {"t": "hit", "target": "foe", "p": 1, "hp": 2400, "at": 3.0}] * 4
    t0 = time.time()
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 12, "events": stale})
    pump(root, lambda: not w._playing, 3)
    chk("늦은 일(판 시각보다 1.5초 넘게 뒤)은 연출 없이 바로", fast["n"] == len(stale) and time.time() - t0 < 1.0,
        (fast["n"], round(time.time() - t0, 2)))
    w._apply_fast = real_fast
    w.on_push({"t": "rift", "kind": "events", "room": 7, "seq": 13, "events": [{"t": "weird", "at": 15}, {"x": 1}]})
    w.on_push({"t": "rift", "kind": "zzz"})
    w.on_push({"t": "rift", "kind": "events", "room": 99, "seq": 14, "events": [{"t": "freeze", "p": 0}]})
    rest(root, 0.3)
    chk("모르는 일 · 모르는 kind 에 안 터진다", w.alive)
    chk("다른 방의 밀기는 버린다", not w._mine().get("frozen"))

    print("=== 판 창: 소켓이 있으면 안 묻는다 ===")
    n0 = sum(1 for c in api.calls if isinstance(c, tuple) and c[0] == "room")
    end = time.time() + 1.6
    while time.time() < end:
        w.on_push({"t": "rift", "kind": "sync", "room": 7, "seq": 48, "view": view(t=39.5)})
        rest(root, 0.4)
    n1 = sum(1 for c in api.calls if isinstance(c, tuple) and c[0] == "room")
    chk("밀기가 오는 동안은 방을 안 묻는다", n1 == n0, (n0, n1))

    print("=== 판 창: 소켓이 없으면 1초마다 묻는다 ===")
    live_socket(app, False)
    api.room_resp = {"room": room("fighting", view(t=40.0, gauges=(0.9, 0.1)), seq=49), "queue": None, "seq": 49,
                     "events": [{"t": "msg", "text": "보스가 으르렁거린다!", "at": 39.9}]}
    pump(root, lambda: sum(1 for c in api.calls if isinstance(c, tuple) and c[0] == "room") >= n1 + 2, 4)
    asked = [c for c in api.calls if isinstance(c, tuple) and c[0] == "room"]
    chk("소켓이 없으면 1초마다 GET /api/rift/room", len(asked) >= n1 + 2, len(asked))
    chk("  받은 가장 큰 묶음 번호를 since 로 (다른 방의 묶음은 안 셌다)", asked[n1][1] == 48, asked[n1:])
    pump(root, lambda: abs(w._gauge(0) - 0.9) < 0.05, 2)
    chk("  묻기 답으로 판을 맞춘다", abs(w._gauge(0) - 0.9) < 0.05, w._gauge(0))
    api.room_resp = None
    pump(root, lambda: w._result_shown, 5)
    chk("방이 사라지면 '판이 끊겼습니다'", w._result_shown and w._result == "cut")
    chk("  결과 칸 글", "판이 끊겼습니다" in " ".join(texts(w.win)))
    w.close()
    rest(root, 0.1)
    chk("닫으면 앱이 잊는다", app.rift.battle is None)
    app.rift.on_push({"t": "rift", "kind": "room", "room": room("fighting", view(), rid=7)})
    app.rift.on_push({"t": "rift", "kind": "sync", "room": 7, "seq": 20, "view": view()})
    rest(root, 0.2)
    chk("같은 판은 다시 저절로 안 뜬다 (사람이 닫았다)", app.rift.battle is None)


def test_over(root, dex):
    print("=== 판 창: 이겼다 → 잡기 → 볼 ===")
    api = FakeApi()
    app = FakeApp(root, api, dex)
    live_socket(app, True)
    w = open_window(root, app, rid=8)
    w.on_push({"t": "rift", "kind": "over", "room": 8, "result": "won", "secs": 123.4, "seq": 3,
               "view": view(t=123.4, over="won", boss_hp=0), "clear": True, "first": True, "new": True,
               "canClaim": True, "nextStar": 3})
    pump(root, lambda: w._result_shown, 4)
    t = " ".join(texts(w.win))
    b = buttons(w.win)
    chk("결과 칸: 균열을 닫았다 · 걸린 시간 · 첫 클리어", "균열을 닫았다!" in t and "2분 3초" in t and "첫 클리어" in t, t[:300])
    chk("'이 ★로 잡기 / 더 높은 ★에서 잡기'", b.get("이 ★로 잡기") and b.get("더 높은 ★에서 잡기") is not None, b)
    pump(root, lambda: "seen" in api.calls, 2)
    chk("결과를 봤다고 서버에 알린다", "seen" in api.calls)
    chk("끝나면 기술 · 교체 · 나가기를 못 누른다", not on(w.switch_btn)
        and not on(w.leave_btn))
    w.claim()
    pump(root, lambda: w.claim_state == "right", 3)
    chk("이 ★로 잡기 → /api/rift/claim {legend, star}", ("claim", 486, 2) in api.calls, api.calls[-3:])
    chk("  볼 던지기 단추", "볼 던지기" in buttons(w.win), buttons(w.win))
    real = ball_menu.popup
    picks = []

    def fake_popup(root_, event, options, on_pick, on_close=None, **kw):
        picks.append(options)
        on_pick("GREATBALL")
        return None
    ball_menu.popup = fake_popup
    try:
        api.throws = [{"caught": False, "shakes": 2, "message": "아앗! 조금만 더 하면 잡을 수 있었는데!",
                       "ballOptions": [{"id": "GREATBALL", "kr": "수퍼볼", "count": 4, "mult": 1.5, "why": "",
                                        "best": True}]},
                      {"caught": True, "shakes": 3, "mon": {"id": 501, "name": "레지기가스"}, "where": "party",
                       "message": "신난다! 레지기가스 을(를) 잡았다!"}]
        w.open_ball_menu()
        pump(root, lambda: ("throw", 486, "GREATBALL") in api.calls and not w._throwing, 6)
        chk("놓치면 서버의 글 · 다시 던질 수 있다", "조금만 더" in w.msg.cget("text")
            and on(w.throw_btn), w.msg.cget("text"))
        chk("볼 목록은 몬스터볼만 (서버가 안 줬다)", picks[0][0]["id"] == "POKEBALL")
        chk("볼 수 · 새 목록을 맞춘다", app.balls == 9 and w.ball_opts and w.ball_opts[0]["id"] == "GREATBALL")
        w.open_ball_menu()
        pump(root, lambda: w.claim_state == "caught", 8)
        chk("잡았다", w.claim_state == "caught" and "잡았다" in " ".join(texts(w.win)), w.claim_state)
        chk("  동기화", app.synced >= 1)
    finally:
        ball_menu.popup = real
    w.close()

    print("=== 판 창: 이겼는데 이미 권리가 있다 ===")
    api = FakeApi()
    api.data["legends"][0]["catch"] = {"state": "right", "star": 1, "pokemonId": None}
    app = FakeApp(root, api, dex)
    live_socket(app, True)
    w = open_window(root, app, rid=9)
    w.on_push({"t": "rift", "kind": "sync", "room": 9, "seq": 1,
               "view": view(gauges=(1.0, 0.3), ready=(True, False), blocked=True)})
    rest(root, 0.2)
    chk("막힌 우선도 기술(no_priority, blocked: true)은 게이지가 차도 못 누른다", not w.move_ready("QUICKATTACK")
        and w.move_ready("THUNDERBOLT") and w.move_ready("PROTECT"))
    chk("  '오늘은 못 씀'", "오늘은 못 씀" in w._cells["QUICKATTACK"]["el"].cget("text"),
        w._cells["QUICKATTACK"]["el"].cget("text"))
    w.use_move("QUICKATTACK")
    rest(root, 0.1)
    chk("  누르면 까닭 (서버로 안 간다 · True 를 글로 안 적는다)", "우선도 기술은 못 쓴다" in w.msg.cget("text")
        and not any(isinstance(c, tuple) and c[0] == "act" for c in api.calls), w.msg.cget("text"))
    w.on_push({"t": "rift", "kind": "over", "room": 9, "result": "won", "secs": 99, "seq": 3,
               "view": view(over="won", boss_hp=0), "clear": True, "first": False, "canClaim": False, "nextStar": 3})
    pump(root, lambda: w.claim_state == "has_right", 4)
    chk("canClaim 이 거짓이면 탭 자료로 본다 → 권리 ★1 · 볼 던지기", w.claim_state == "has_right"
        and "볼 던지기" in buttons(w.win), (w.claim_state, buttons(w.win)))
    w.close()

    print("=== 판 창: 졌다 ===")
    api = FakeApi()
    app = FakeApp(root, api, dex)
    live_socket(app, True)
    w = open_window(root, app, rid=10)
    w.on_push({"t": "rift", "kind": "events", "room": 10, "seq": 2, "events": [
        {"t": "faint", "who": "me", "p": 0, "text": "피카츄는 쓰러졌다!", "at": 10.1},
        {"t": "out", "p": 0, "at": 10.2, "text": "참가자1 님의 포켓몬이 모두 쓰러졌다..."}]})
    pump(root, lambda: not w._playing, 4)
    rest(root, 0.15)
    chk("내가 전멸(out)하면 구경으로: 기술 칸이 걷히고 까닭", not w._cells
        and "모두 쓰러졌습니다" in " ".join(texts(w.win)) and w.cv.itemcget(w.slots[0]["mark"], "text") == "전멸",
        (list(w._cells), w.cv.itemcget(w.slots[0]["mark"], "text")))
    w.on_push({"t": "rift", "kind": "over", "room": 10, "result": "lost", "secs": 80, "seq": 3,
               "view": view(over="lost", out=(0, 1)), "clear": False, "first": False, "canClaim": False})
    pump(root, lambda: w._result_shown, 4)
    t = " ".join(texts(w.win))
    chk("전멸 · 닫기", "전멸..." in t and "닫기" in buttons(w.win), buttons(w.win))
    chk("잡기 단추는 없다", "이 ★로 잡기" not in buttons(w.win))
    w.close()
    rest(root, 0.1)
    chk("닫으면 앱이 잊는다", app.rift.battle is None)


def test_wiring(root, dex):
    print("=== 잇기: visit · 허브 · 트레이 · 오른쪽 클릭 ===")
    api = FakeApi()
    app = FakeApp(root, api, dex)
    got = []
    app.on_rift_push = lambda ev: got.append(ev)
    fake_visit = SimpleNamespace(app=app, active=False)
    visit_mod.Visit.on_event(fake_visit, {"t": "rift", "kind": "queue", "queue": None})
    chk("놀러 가 있지 않아도 t: rift 는 앱으로", got and got[0]["kind"] == "queue", got)

    chk("이벤트가 꺼져 있으면 탭이 없다", not ui_rift.tab_on(app))
    chk("  트레이 줄도 없다", tray_mod.rift_items(SimpleNamespace(call=lambda f: f), app) == [])
    chk("  오른쪽 클릭 줄도 없다", ui_rift.menu_row(app, SimpleNamespace(id=5)) is None)
    ui_hub.gate_tabs(app)
    chk("  허브에도 안 넣는다", "rift" not in ui_hub.GROUP_TABS["event"] and "rift" not in ui_hub.GROUP_OF)

    app.rift.note({"on": True, "ready": True, "endsIn": 86400, "latest": 486, "latestAt": None,
                   "rally": {"hours": [12, 21], "minutes": 60, "open": True, "endsIn": 1200, "next": None,
                             "nextIn": None},
                   "room": None, "queue": False, "result": None, "rights": 1})
    chk("me 카드가 오면 켜진다", ui_rift.tab_on(app))
    items = tray_mod.rift_items(SimpleNamespace(call=lambda f: f()), app)
    label = items[0].text() if items and callable(items[0].text) else (items[0].text if items else "")
    chk("트레이 줄: 시간의 균열 (집결 중 · 잡기 권리 1)", items and "시간의 균열" in label and "집결 중" in label
        and "잡기 권리 1" in label, label)
    row = ui_rift.menu_row(app, SimpleNamespace(id=5))
    chk("오른쪽 클릭 줄", row and row["text"].startswith("시간의 균열"))
    chk("  남의 포켓몬(id <= 0)에는 없다", ui_rift.menu_row(app, SimpleNamespace(id=-3)) is None)
    row["command"]()
    chk("  누르면 균열 탭", app.tabs == ["rift"], app.tabs)
    ui_hub.gate_tabs(app)
    chk("허브를 지을 때 이벤트 묶음 맨 앞에 '시간의 균열'", ui_hub.GROUP_TABS["event"][0] == "rift"
        and ui_hub.GROUP_OF.get("rift") == "event"
        and any(t[0] == "rift" and t[2] is ui_rift.RiftPane for t in ui_hub.TABS))
    chk("  같은 목록 (GROUPS 도 바뀐다)", [k for g, _l, k in ui_hub.GROUPS if g == "event"][0][0] == "rift")
    chk("  마이페이지는 그대로 맨 끝", ui_hub.TABS[-1][0] == "my")
    ui_hub.gate_tabs(app)
    chk("  두 번 넣지 않는다", ui_hub.GROUP_TABS["event"].count("rift") == 1
        and sum(1 for t in ui_hub.TABS if t[0] == "rift") == 1)
    print("=== 잇기: 진짜 허브 ===")
    happ = HubFakeApp(root, api, dex)
    happ.rift.note(None)
    happ._tab("fishing")
    pump(root, lambda: happ.hub is not None)
    chk("꺼져 있을 때 지은 허브에는 균열 탭이 없다", "rift" not in happ.hub.frames)
    chk("  꺼져 있으면 open_tab 은 아무것도 안 한다", ui_rift.open_tab(happ) is None and "rift" not in happ.hub.frames)
    happ.rift.note({"on": True, "ready": True, "rally": {}, "room": None, "queue": False, "rights": 0})
    pane = ui_rift.open_tab(happ)
    pump(root, lambda: pane is not None and pane.data is not None)
    rest(root, 0.3)
    chk("켜진 뒤 open_tab 은 허브를 다시 지어 균열 탭으로", pane is not None and isinstance(pane, ui_rift.RiftPane)
        and happ.hub.current == "rift" and "rift" in happ.hub.frames and "fishing" in happ.hub.frames,
        getattr(happ.hub, "current", None))
    chk("  허브 안에 끼워진다 (따로 창이 아니다)", pane is not None and U.is_embedded(pane.win))
    if hasattr(happ.hub, "cells"):                  # 기본 테마의 하위 탭 줄 (DP 는 제 꼴)
        chk("  이벤트 묶음에 하위 탭 줄 (균열 · 낚시)", "rift" in happ.hub.cells and "fishing" in happ.hub.cells,
            list(happ.hub.cells))
    chk("  앱이 밀기를 이 탭으로 넘긴다", happ.rift.pane() is pane)
    top_ = pane.win.winfo_toplevel()
    mw, mh = ui_hub.MIN_W, ui_hub.MIN_H
    top_.geometry("%dx%d" % (mw, mh))
    rest(root, 0.4)
    fits(pane, "허브 가장 좁은 폭(%d)" % mw)
    happ.hub.close()
    rest(root, 0.1)
    chk("허브를 닫으면 탭도 닫힌다", pane is not None and not pane.alive and happ.rift.pane() is None)

    app.rift.note(None)
    ui_hub.gate_tabs(app)
    chk("이벤트가 끝나면 다음 허브에서 빠진다 (처음 모양)", ui_hub.GROUP_TABS["event"] == ["fishing"]
        and "rift" not in ui_hub.GROUP_OF and sorted(ui_hub.GROUP_OF) == sorted(t[0] for t in ui_hub.TABS))

    print("=== 잇기: 집결 빛기둥 ===")
    ov = FakeOverlay((100, 200, 900, 700))
    app = FakeApp(root, api, dex, overlay=ov)
    card = {"on": True, "ready": True, "endsIn": 86400,
            "rally": {"hours": [12, 21], "minutes": 60, "open": False, "endsIn": None,
                      "next": "2026-12-18T03:00:00+00:00", "nextIn": 240},
            "room": None, "queue": False, "result": None, "rights": 0}
    app.settings["eventPopups"] = False
    app.rift.note(card)
    rest(root, 0.1)
    chk("이벤트 화면을 끄면 빛기둥이 없다", app.rift.pillar is None)
    app.settings["eventPopups"] = True
    app.rift.note(card)
    rest(root, 0.3)
    chk("집결 4분 전이면 빛기둥", app.rift.pillar is not None)
    if app.rift.pillar is not None:
        chk("  안내판: 집결 남은 시간", "집결" in app.rift.pillar.title.cget("text")
            and "분" in app.rift.pillar.sub.cget("text"), app.rift.pillar.sub.cget("text"))
        app.rift._pillar_clicked()
        rest(root, 0.1)
        chk("  누르면 치우고 그 집결에는 다시 안 띄운다", app.rift.pillar is None
            and app.settings.get("riftPillarSeen") == "rift-2026-12-18-12" and app.tabs == ["rift"])
        app.rift.note(card)
        rest(root, 0.1)
        chk("  (다시 와도 안 뜬다)", app.rift.pillar is None)
    app.settings.pop("riftPillarSeen", None)
    app.rift.set_waiting(True)
    app.rift.note(dict(card, queue=True))
    rest(root, 0.1)
    chk("대기열에 서 있으면 빛기둥을 안 띄운다", app.rift.pillar is None)
    app.rift.clear()
    chk("로그아웃이면 치운다", app.rift.card is None and app.rift.pillar is None and not ui_rift.tab_on(app))

    print("=== 잇기: 소켓 없는 대기열 지키기 ===")
    api = FakeApi()
    app = FakeApp(root, api, dex)
    live_socket(app, False)
    app.rift.note({"on": True, "ready": True, "rally": {}, "room": None, "queue": True, "rights": 0})
    api.room_resp = {"room": None, "queue": {"legend": 486, "star": 1, "count": 1, "need": 2, "max": 4,
                                             "startsIn": None}, "seq": 0}
    pump(root, lambda: any(isinstance(c, tuple) and c[0] == "room" for c in api.calls), 5)
    chk("탭이 닫혀 있어도 대기열에 있으면 방을 묻는다 (45초에 빠지지 않게)",
        any(isinstance(c, tuple) and c[0] == "room" for c in api.calls))
    api.room_resp = {"room": room("fighting", view(), rid=12), "queue": None, "seq": 1}
    pump(root, lambda: app.rift.battle is not None, 6)
    chk("  판이 열린 것을 묻기로 알고 판 창을 연다", app.rift.battle is not None)
    if app.rift.battle is not None:
        app.rift.battle.close()
    app.rift.clear()
    live_socket(app, False)


def main():
    with open(os.path.join(DATA, "pokedex.json"), encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    track_buttons()
    real_ensure = ui_rift.sprite_cache.ensure

    def ensure(api, num, shiny=False, *a, **kw):
        ARTS.append(num)
        return real_ensure(api, num, shiny, *a, **kw)
    ui_rift.sprite_cache.ensure = ensure
    errors = []

    def on_err(exc, val, tb):
        import traceback
        errors.append("".join(traceback.format_exception(exc, val, tb))[-600:])
    root.report_callback_exception = on_err
    logged = []
    real_log = config.log
    config.log = lambda msg: (logged.append(msg), real_log(msg))
    real_avail = guild_ws.available
    try:
        test_logic(dex)
        test_pane(root, dex)
        test_battle(root, dex)
        test_over(root, dex)
        test_wiring(root, dex)
    finally:
        guild_ws.available = real_avail
        config.log = real_log
    rest(root, 0.3)
    chk("콜백에서 터진 곳 없음", not errors, errors[:2])
    rift_logs = [m for m in logged if "균열" in m]
    chk("균열 오류 로그 없음", not rift_logs, rift_logs[:2])
    try:
        root.destroy()
    except tk.TclError:
        pass
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
