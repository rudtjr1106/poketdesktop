# -*- coding: utf-8 -*-
"""낚시 (다음 시즌, 2026-11-26) 바탕화면 검사 — 연못 · 던지기 · 입질 · 챔질 · 낚인 야생 · 메뉴 · 옮기기 · 숨기기.

    python client/test_fishing_ui.py
    python client/run_as_windows.py client/test_fishing_ui.py

**진짜 Overlay · 연못 창 · WildController 를 띄운다.** 서버는 안 띄운다 - 가짜 api 가 API 계약
(design-notes/2026-11-26-fishing-plan.md 'API 계약') 모양의 카드 · 챔질 응답을 준다. 판정은 서버가 하므로
여기서는 '카드대로 보여 주는가 · 눌렀을 때 무엇을 부르는가' 만 본다.

  1. 카드가 열려도 가방의 낡은낚싯대를 쓰기 전에는 연못이 없다 (옛 설정 showPond True 가 있어도 - 11/30 사용자 요청).
     쓰면(가방 BagWindow._use_no_target → place_tool → use_tool) 영역 왼쪽 아래(탐험 보따리 오른쪽, 바닥에 맞춰)에
     뜨고 idle 은 낚싯대가 눕는다. 다시 쓰면 넣어 두고, 또 쓰면 마지막에 둔 자리로. 서버가 거절하면 그대로.
  2. 누르고 떼면(안 끌고) fish_cast(lastBait) - 찌 그림 · 마우스 올림 글 (미끼: 오랭열매 ×11).
  3. 밀어 보낸 '입질 준비' → 막힌 것이 없으면 fish_bite → 콕콕 → 쭉 ('!' 깜빡임). 입질 동안만 앞으로 (petBehind).
  4. 콕콕 중 누르기 → '아직! …' 글.
  5. 쭉 중 누르기 → hooked → show_hooked → 연못 옆에 야생 · 무게 · '대물!' · '완벽한 챔질!'.
     쭉이 끝난 뒤 여유(late, 서버 FISH_GRACE) 동안 누르면 던지지 않고 챔질. 던지기 409 는 카드를 다시 묻는다.
     연못보다 먼저 아무 데나 선 낚인 야생은 카드가 오면 연못 옆으로 한 번 옮기고, 번호만 있고 도트가 없으면 띄운다.
  6. 풀숲을 꺼도(showGrass False) 낚인 야생은 보이고 check · set_enabled(False) · apply 가 안 지운다.
  7. 막힘(blocked 'visit')이면 bite 를 안 부르고, 풀린 뒤에 부른다. 공습 쪽 blocked() 는 입질 중이면 'fishing'.
  8. 맥 길: app._right_click_at 이 연못 메뉴를 연다 (창 번호 먼저 · 테두리 상자는 도트 다음). 미끼는 지닌 열매만.
  9. 옮기기 → 누른 곳으로 · pondPos 저장 · 영역이 바뀌면 다시 맞춘다 (_area_changed 없이 바뀌어도 스스로).
     옮기는 동안 맥 오른쪽 클릭은 그만두기 (밑의 도트에 안 넘긴다).
     끌기: 누른 채 5px 넘게 움직이면 연못이 따라오고 놓은 자리를 pondPos 로 (던지지 않는다). 문턱 안이면 떼서 던진다.
     입질 중에는 누르는 순간 챔질 (끌리지 않는다). 누르는 사이 입질이 열렸으면 그 뗌은 아무것도 안 한다.
     맥 길: '뗐다' · '움직였다' 를 잃어도 눌린 단추 · 커서를 물어 끌고 놓는다.
 10. 숨기기 → 창 없음 · 설정 저장 · 다시 켜면 돌아온다. 던져 둔(cast) 채 숨기면 줄을 거둔다 (입질 중이면 그대로).
 11. 정리 뒤 남는 창 · after 가 없다. 그리는 중 예외 없음. 풀숲 · 알은 연못 자리를 피한다.
 12. 1번 포켓몬이 낚싯대를 쥔다 (11/30 사용자 요청): 줄이 물에 있으면 바탕화면 파티의 맨 앞(자리 slot 순)이 가까운 쪽 둑으로
     걸어가 물을 보고 서고, 연못은 그 손에서 낚싯대를 그린다 (오는 동안은 둑에 선 낚싯대). 연못을 옮기면 따라간다.
     낚임 · 놓침 · 헛챔질 · 거두기 · 숨김 · 쉬는 중 · 시즌 닫힘 · 긴급 숨기기 · 배틀이면 놓아준다 (몰기 없음).
     끌거나 박스로 보내면 줄은 그대로, 이번 줄은 둑의 낚싯대. 크기를 바꿔 도트가 새로 서면 새 도트가 이어 쥔다.
     감춰 둠 · 다른 것이 몰고 있음 · 파티 없음이면 예전 그림. 몰다가 오류가 나도 놓아준다.
"""
import os
import random
import sys
import tempfile
import time

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-test-fishing-")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from PIL import Image                                       # noqa: E402

from poketdesktop import airraid as RC                      # noqa: E402
from poketdesktop import config, eggs_ui, sprites           # noqa: E402
from poketdesktop import fishing as FI                      # noqa: E402
from poketdesktop import fishing_art as ART                 # noqa: E402
from poketdesktop import overlay as OV                      # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import sprite_cache, walk_cache, wild_ui  # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import visit as visit_mod                 # noqa: E402
from poketdesktop.app import App                            # noqa: E402

HOME = os.environ["POKET_HOME"]
OK = FAIL = 0
AREA = (300, 200, 1000, 700)


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def settle(root, sec=0.15):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def pump(root, cond, sec=3.0):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def dot_path():
    p = os.path.join(HOME, "dot.png")
    im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    for x in range(8, 32):
        for y in range(6, 36):
            im.putpixel((x, y), (240, 120, 40, 255))
    im.save(p)
    return p


def card(state="idle", **kw):
    c = {"open": True, "state": state, "ready": False, "nibbleLeft": None, "strikeLeft": None,
         "bait": None, "baitLeft": 0, "wait": None, "wild": None, "ballOptions": None}
    c.update(kw)
    return c


BALLS = [{"id": "POKEBALL", "kr": "몬스터볼", "count": 5, "rate": 1.0}]


def fish_wild(wid=901, g=84200, ratio=1.31, badge="big", num=129):
    mon = {"id": 0, "num": num, "shiny": False, "fishG": g, "fishRatio": ratio, "fishSpecies": "MAGIKARP",
           "fishWeek": "2026-11-30", "fishBadge": badge,
           "info": {"name": "잉어킹", "species": "잉어킹", "level": 12, "types": ["물"]}}
    return {"id": wid, "state": "revealed", "src": "fish", "pokemon": mon, "expiresIn": 60, "expiresAt": None}


def hooked(wid=901, perfect=True, **kw):
    w = fish_wild(wid, **kw)
    return {"result": "hooked", "perfect": perfect, "src": "fish", "wild": w, "ballOptions": BALLS,
            "card": card("hooked", wild=w, ballOptions=BALLS)}


class Err(Exception):
    def __init__(self, status, message="오류"):
        Exception.__init__(self, message)
        self.status, self.message = status, message


class FakeApi(object):
    def __init__(self):
        self.calls = []
        self.card = card("idle")
        self.bite_card = card("bite", nibbleLeft=0.6, strikeLeft=4.0)
        self.hooks = []
        self.bag_r = {"bag": {"ORANBERRY": 12, "SITRUSBERRY": 3, "POMEGBERRY": 9, "POKEBALL": 5, "LEFTOVERS": 1},
                      "money": 0, "balls": 5}
        self.wild_r = {"wild": None, "nextInSeconds": 300, "balls": 5}
        self.cast_err = None        # 다음 fish_cast 한 번이 낼 오류 (409 - 다른 PC 에서 던짐 · 상자 가득)
        self.cast_delay = 0.0       # fish_cast 가 답하기까지 (요청이 오가는 중에 숨기기)
        self.use_err = None         # 다음 가방 쓰기 한 번이 낼 오류 (400 - 시즌이 안 열림)

    def use_item(self, item_id, pid=0, stat="", hour=-1, form="", tm_type="", name=""):
        """POST /api/bag/use - 바탕화면 도구는 시즌만 보고 place 를 돌려준다 (item_routes._use_place)."""
        self.calls.append(("use", item_id))
        if self.use_err is not None:
            err, self.use_err = self.use_err, None
            raise err
        place = {"OLDROD": "pond", "SPRAYDUCK": "garden"}[item_id]
        return {"ok": True, "keep": True, "place": place, "message": "꺼내 들었다.", "bag": {item_id: 1}, "money": 0}

    def fish(self):
        self.calls.append(("fish",))
        return self.card

    def fish_cast(self, bait=None):
        self.calls.append(("cast", bait))
        if self.cast_delay:
            time.sleep(self.cast_delay)
        if self.cast_err is not None:
            err, self.cast_err = self.cast_err, None
            raise err
        self.card = card("cast", bait=bait, baitLeft=11 if bait else 0)
        return self.card

    def fish_bite(self):
        self.calls.append(("bite",))
        self.card = self.bite_card
        return self.card

    def fish_hook(self):
        self.calls.append(("hook",))
        r = self.hooks.pop(0)
        self.card = r.get("card") or self.card
        return r

    def fish_reel(self):
        self.calls.append(("reel",))
        self.card = card("idle")
        return self.card

    def bag(self):
        self.calls.append(("bag",))
        return self.bag_r

    def wild(self, force=False):
        self.calls.append(("wild",))
        return self.wild_r

    def wild_flee(self, wid):
        self.calls.append(("flee", wid))
        return {}

    def n(self, name):
        return sum(1 for c in self.calls if c[0] == name)


class FakeVisit(object):
    def __init__(self):
        self.active = False
        self.guest = False


class MiniApp(object):
    def __init__(self, root, ov):
        self.root, self.overlay = root, ov
        self.settings = ov.settings
        self.api = FakeApi()
        self.balls = 5
        self.battle = self.arena = None
        self.visit = FakeVisit()
        self.focus = None
        self.olympics = None
        self.settings_win = None
        self.box_window = None
        self.raid_pillar = None
        self.notes = []
        self.floats = []
        self.wild = wild_ui.WildController(self)
        self.airraid = RC.AirRaidController(self)
        self.fishing = FI.FishingController(self)
        ov.avoid = self.fishing.rect

    def notify(self, m):
        self.notes.append(m)

    def refresh_tray(self):
        pass

    def request_sync(self):
        pass

    def on_session_lost(self):
        pass

    def float_at(self, sx, sy, text, color="#7bffa0", ms=1100):
        self.floats.append((sx, sy, text, color))
        return App.float_at(self, sx, sy, text, color, ms)

    def said(self, text):
        return any(text in f[2] for f in self.floats)

    # 설정 창이 만지는 것 (test_catch_pick_ui 의 껍데기와 같은 꼴)
    boss_key_error = ""

    def stealth_on(self):
        return False

    def boss_key(self):
        return ""

    def apply_boss_key(self, combo=None):
        return True, ""

    def set_size(self, px):
        pass

    on_fish_push = App.on_fish_push
    set_show_pond = App.set_show_pond
    toggle_pond = App.toggle_pond
    _area_changed = App._area_changed
    _right_click_at = App._right_click_at
    _pets = App._pets
    _hit = staticmethod(App._hit)


def mon(pid, name="피카츄"):
    return {"id": pid, "num": 25, "shiny": False,
            "info": {"name": name, "species": name, "level": 12, "types": ["전기"]}}


def top(w):
    return int(w.attributes("-topmost"))


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def pixels(im):
    fn = getattr(im, "get_flattened_data", None) or im.getdata
    return list(fn())


def put(app, c):
    """가짜 서버와 앱을 같은 카드로 맞춘다 (나중에 앱이 카드를 다시 물어도 같은 답이 오게)."""
    app.api.card = c
    app.fishing._apply(c)


def press(root, widget):
    """누르고 뗀다 (끌지 않음). 입질 중이면 누를 때, 아니면 뗄 때 받는다 (fishing.on_down · Drag)."""
    widget.event_generate("<Button-1>", x=40, y=30)
    widget.event_generate("<ButtonRelease-1>", x=40, y=30)
    settle(root, 0.05)


ROD = {"id": "OLDROD", "kr": "낡은낚싯대", "cat": "misc", "effect": {"kind": "place", "place": "pond"},
       "desc": "낡고 조잡한 낚싯대. 가방에서 쓰면 바탕화면에 작은 연못(낚시터)을 꺼내 놓고, 한 번 더 쓰면 넣어 둔다."}


class BagStub(object):
    """가방 창의 '쓰기' (ui_bag.BagWindow._use_no_target) 를 창 없이 부르는 껍데기."""

    def __init__(self, app):
        self.app, self.root, self.alive = app, app.root, True
        self._pending = None
        self.reloads = 0
        self.said = []
        self.use_btn = type("B", (), {"configure": lambda s, **k: None})()

    def say(self, text, color=None, fg=None):
        self.said.append(text)

    def reload(self, quiet=False):
        self.reloads += 1

    def _refresh_button(self):
        pass


def use_rod(root, app, item=None):
    """가방에서 낡은낚싯대를 쓴다 (서버 답 → place_tool → use_tool). 가방이 띄울 글 (거절이면 그 글)."""
    from poketdesktop import ui_bag as BAG
    bag = BagStub(app)
    n = len(app.api.calls)
    BAG.BagWindow._use_no_target(bag, item or ROD)
    pump(root, lambda: bag._pending is not None or len(bag.said) > 1, 3)
    settle(root, 0.1)
    chk("  (가방 쓰기가 서버에 갔다)", ("use", (item or ROD)["id"]) in app.api.calls[n:], app.api.calls[n:])
    return bag._pending[0] if bag._pending else (bag.said[-1] if bag.said else None)


# ---------------------------------------------------------------- 그림
def art_part():
    print("=== 그림 ===")
    key = (255, 0, 255)
    w, h = ART.size()
    chk("연못 창은 작다 (대략 96x40 연못 + 낚싯대 · 말풍선 자리)", 90 <= w <= 140 and 50 <= h <= 80, (w, h))
    states = ("idle", "cast", "nibble", "strike", "splash")
    ok = True
    for s in states:
        fr = ART.frames(s, key)
        ok = ok and len(fr) >= 2 and all(f.size == (w, h) and f.mode == "RGB" for f in fr)
    chk("상태마다 같은 크기의 RGB 그림 여러 장 (윈도우 색 열쇠 - 반투명 없음)", ok)
    chk("  2배 도트 (가로 두 칸씩 같은 색)", all(
        ART.frames("cast", key)[0].getpixel((x, y)) == ART.frames("cast", key)[0].getpixel((x + 1, y))
        for x in range(0, w, 2) for y in range(0, h, 7)))

    def red(fr):
        return sum(1 for px in pixels(fr) if px == ART.BOB_RED)
    chk("idle 은 낚싯대가 눕고 찌가 없다 · cast 는 찌가 뜬다",
        red(ART.frames("idle", key)[0]) == 0 and red(ART.frames("cast", key)[0]) > 0)
    st = ART.frames("strike", key)
    bang = [sum(1 for px in pixels(f) if px == ART.BANG) for f in st]
    chk("strike 는 '!' 가 깜빡인다 (있는 장 · 없는 장)", max(bang) > 0 and min(bang) == 0, bang)
    nb = ART.frames("nibble", key)
    chk("nibble 은 찌가 흔들린다 (장마다 다르다)", len(set(f.tobytes() for f in nb)) >= 2)
    chk("무게 글: 10kg 아래 소수 둘째 · 이상 첫째", FI.weight_text(84200) == "84.2kg"
        and FI.weight_text(400) == "0.40kg", (FI.weight_text(84200), FI.weight_text(400)))
    b = FI.baits({"bag": {"ORANBERRY": 12, "SITRUSBERRY": 3, "POMEGBERRY": 9, "POKEBALL": 5, "LEFTOVERS": 1,
                          "LUMBERRY": 0}})
    chk("미끼는 지닌 열매만 (노력치 열매 · 볼 · 다른 도구 · 0개 빼고) 많은 순",
        [i for i, _kr, _n in b] == ["ORANBERRY", "SITRUSBERRY"] and b[0][1] == "오랭열매", b)


# ---------------------------------------------------------------- 1~2. 연못 · 던지기
def pond_part(root, ov, app):
    print("=== 1. 연못은 가방의 낡은낚싯대를 써야 뜬다 ===")
    from poketdesktop import tray as TR
    from poketdesktop import ui_bag as BAG
    fz = app.fishing
    tray = type("T", (), {"call": lambda self, fn, *a: fn(*a)})()
    chk("기본 설정: pondOut None (아직 안 꺼냄) · 예전 열쇠 showPond 는 없다",
        config.DEFAULTS.get("pondOut", 1) is None and "showPond" not in config.DEFAULTS)
    chk("config.show_pond 는 pondOut 만 본다 (옛 showPond · showGrass 를 안 따른다)",
        config.show_pond({"showPond": True, "showGrass": True}) is False and config.show_pond({"pondOut": True})
        and config.show_pond({"pondOut": False, "showPond": True}) is False
        and not config.pond_used({"showPond": True}) and config.pond_used({"pondOut": False}))
    app.settings["showGrass"] = True
    app.settings["showPond"] = True              # 시험판에서 굳은 옛 값 - 이것으로는 안 뜬다
    fz.note(card("idle"))
    settle(root, 0.3)
    chk("시즌이 열려도(카드 open) 도구를 안 썼으면 연못이 없다", fz.open and fz.pond is None and fz.rect() is None,
        (fz.open, fz.pond))
    chk("  안내 말풍선도 없다", int(app.settings.get("pondHints") or 0) == 0)
    chk("  트레이에 '낚시터 보이기' 가 아직 없다 (도구로만 꺼낸다)", TR.pond_items(tray, app) == [])
    fz.owned = True                              # 다른 컴퓨터에서 쓰던 사람: 가방에 도구가 있다 (게시판 #1392)
    rows = TR.pond_items(tray, app)
    chk("  가방에 낡은낚싯대가 있으면 이 PC 에서 안 꺼냈어도 줄이 있다 (꺼짐) · 연못은 저절로 안 뜬다", len(rows) == 1
        and rows[0].checked() is False and fz.pond is None and config.pond_used(app.settings, fz))
    fz.owned = False
    chk("  설정에 값을 굳혀 두지 않는다", app.settings.get("pondOut") is None
        and config.load_settings().get("pondOut") is None)
    chk("가방: 바탕화면 도구(place)는 쓸 수 있고 대상이 없다", "place" in BAG.USABLE and "place" in BAG.NO_TARGET)
    chk("  설명은 서버 글 그대로", BAG.item_desc(ROD) == ROD["desc"], BAG.item_desc(ROD))
    app.api.use_err = Err(400, "낚시는 시즌 7에 열립니다.")
    said = use_rod(root, app)
    chk("서버가 거절하면(열리기 전) 그 글 · 연못은 그대로 없다", said == "낚시는 시즌 7에 열립니다." and fz.pond is None
        and app.settings.get("pondOut") is None, (said, fz.pond))
    said = use_rod(root, app)
    p = fz.pond
    chk("낡은낚싯대를 쓰면 연못이 뜬다 · 가방 글은 꺼냈다는 것", p is not None and said == FI.TOOL_OUT, said)
    chk("  꺼냈다고 저장 (pondOut True)", app.settings.get("pondOut") is True
        and config.load_settings().get("pondOut") is True)
    chk("  이제 트레이에 '낚시터 보이기' (켜짐)", len(TR.pond_items(tray, app)) == 1
        and TR.pond_items(tray, app)[0].checked() is True)
    said = use_rod(root, app)
    chk("다시 쓰면 넣어 둔다 (창 없음 · pondOut False)", fz.pond is None and said == FI.TOOL_IN
        and config.load_settings().get("pondOut") is False, said)
    chk("  넣어 둬도 트레이 줄은 남는다 (꺼짐)", len(TR.pond_items(tray, app)) == 1
        and TR.pond_items(tray, app)[0].checked() is False)
    said = use_rod(root, app)
    p = fz.pond
    chk("또 쓰면 다시 꺼낸다", p is not None and said == FI.TOOL_OUT, said)
    x1, y1, x2, y2 = AREA
    m = ov.settings["areaMargin"]
    bw = int(max(30, int(ov.settings["targetHeight"] * 0.9)) * 1.1)
    chk("영역 왼쪽 아래 - 탐험 보따리(%dpx) 오른쪽, 바닥에 맞춰" % bw,
        p.x >= x1 + m + 10 + bw and p.x < x1 + 260 and p.y + p.fh == y2 - m, (p.x, p.y, p.fw, p.fh))
    chk("  창이 그 자리에 있다", pump(root, lambda: abs(p.win.winfo_x() - p.x) <= 1 and abs(p.win.winfo_y() - p.y) <= 1),
        (p.win.winfo_x(), p.win.winfo_y(), p.x, p.y))
    chk("idle: 낚싯대가 눕는다", fz.phase == "idle" and p.state == "idle", (fz.phase, p.state))
    chk("rect() 는 연못 자리", fz.rect() == (p.x, p.y, p.x + p.fw, p.y + p.fh), fz.rect())
    chk("마우스 올림 글 (idle)", fz.tip_text().startswith("눌러서 찌 던지기 · 오른쪽 클릭: 미끼"), fz.tip_text())
    chk("처음 한 번 안내: 선두 포켓몬 말풍선", pump(root, lambda: int(app.settings.get("pondHints") or 0) >= 1, 3))
    chk("  안내 글", FI.HINT_FIRST == "연못을 눌러 찌를 던져 보세요")

    print("=== 2. 누르면 던진다 ===")
    app.settings["lastBait"] = "ORANBERRY"
    press(root, p.label)
    chk("누르고 떼면(<Button-1> · <ButtonRelease-1>, 안 끌고) fish_cast(lastBait)",
        pump(root, lambda: ("cast", "ORANBERRY") in app.api.calls), app.api.calls)
    chk("cast 그림 (찌)", pump(root, lambda: fz.phase == "cast" and p.state == "cast"), (fz.phase, p.state))
    chk("마우스 올림 글: 입질을 기다리는 중 · 미끼: 오랭열매 ×11",
        fz.tip_text().startswith("입질을 기다리는 중") and "미끼: 오랭열매 ×11" in fz.tip_text(), fz.tip_text())
    p.label.event_generate("<Enter>")
    settle(root, 0.05)
    chk("  올리면 글 창이 뜬다", fz.tip is not None and fz.tip.winfo_exists())
    p.label.event_generate("<Leave>")
    settle(root, 0.05)
    chk("  내리면 사라진다", fz.tip is None)
    n = app.api.n("cast")
    press(root, p.label)
    settle(root, 0.2)
    chk("던져 둔 동안 또 눌러도 다시 던지지 않는다", app.api.n("cast") == n)

    # 마지막 미끼가 떨어졌으면 미끼 없이 던진다
    put(app, card("idle", bait="ORANBERRY", baitLeft=0))
    chk("  미끼가 떨어졌으면(baitLeft 0) 미끼 없이 던진다", fz._bait() is None)
    # 마지막 하나를 달고 던졌으면 '×0' 이 아니라 '마지막 하나' (실제 앱 시험 11/27)
    put(app, card("cast", bait="ORANBERRY", baitLeft=0))
    tip = fz.tip_text()
    chk("  마지막 미끼를 달았으면 마우스 올림이 '(마지막 하나)'", "(마지막 하나)" in tip and "×0" not in tip, tip)
    put(app, card("cast", bait="ORANBERRY", baitLeft=11))


# ---------------------------------------------------------------- 3~5. 입질 · 챔질
def bite_part(root, ov, app):
    print("=== 3. 입질 준비 → 콕콕 → 쭉 ===")
    fz = app.fishing
    p = fz.pond
    ov.settings["petBehind"] = True
    settle(root, 0.4)
    chk("petBehind: 기다리는 동안 연못은 다른 창 뒤로", top(p.win) == 0 and getattr(p.win, "_poket_behind", False),
        top(p.win))
    stub = type("V", (), {"app": app, "active": False})()
    visit_mod.Visit.on_event(stub, {"t": "fish", "s": "ready"})          # 알림 소켓 → app.on_fish_push
    chk("밀어 보낸 '입질 준비' → 막힌 것이 없으면 fish_bite", pump(root, lambda: app.api.n("bite") == 1), app.api.calls)
    chk("콕콕 (찌가 흔들린다)", pump(root, lambda: fz.phase == "nibble" and p.state == "nibble"), (fz.phase, p.state))
    chk("  입질 동안은 앞으로 (항상 위)", pump(root, lambda: top(p.win) == 1), top(p.win))
    chk("  처음 입질 안내 (찌가 쏙 잠기면 그때 눌러요!)", int(app.settings.get("pondHints") or 0) >= 2
        and FI.HINT_BITE == "찌가 쏙 잠기면 그때 눌러요!")
    chk("  공습은 입질 중에 안 연다 (blocked 'fishing')", app.airraid.blocked() == "fishing", app.airraid.blocked())
    chk("  마우스 올림 글은 아직 '기다리는 중'", fz.tip_text().startswith("입질을 기다리는 중"), fz.tip_text())

    print("=== 4. 콕콕 중에 누르면 ===")
    app.api.hooks.append({"result": "early", "card": app.api.bite_card})
    press(root, p.label)
    chk("'아직! 찌가 쏙 잠기면 누르세요'", pump(root, lambda: app.said("아직! 찌가 쏙 잠기면 누르세요")),
        [f[2] for f in app.floats])
    chk("  그대로 입질 중", fz.phase in ("nibble", "strike"), fz.phase)

    chk("쭉: 찌가 잠기고 '!' 가 깜빡인다", pump(root, lambda: fz.phase == "strike" and p.state == "strike", 3),
        (fz.phase, p.state))
    seen = set()
    pump(root, lambda: (seen.add(p.frame_i % len(ART.frames("strike", ov.key))) or len(seen) >= 4), 2)
    chk("  장이 바뀐다 (깜빡임)", len(seen) >= 4, seen)
    chk("  마우스 올림 글: 지금 눌러!", fz.tip_text().startswith("지금 눌러!"), fz.tip_text())

    print("=== 5. 쭉 중에 누르면 낚인다 ===")
    app.api.hooks.append(hooked(901, perfect=True))
    press(root, p.label)
    chk("hooked → 낚인 야생이 뜬다", pump(root, lambda: app.wild.pet is not None, 4))
    pet = app.wild.pet
    chk("  야생의 출처는 낚시 · 그 번호", app.wild.src == "fish" and app.wild.wild_id == 901,
        (app.wild.src, app.wild.wild_id))
    ax, ay = fz.anchor()

    def landed():
        return pet.x + pet.fw / 2.0 > p.x + p.fw - 4 or pet.x + pet.fw / 2.0 < p.x + 4
    pump(root, lambda: landed() and abs(pet.y + pet.fh - ay) <= 2 and "hop" not in fz._jobs, 3)
    chk("  연못 옆에 내려앉는다 (발이 연못 바닥 줄)", landed() and abs(pet.y + pet.fh - ay) <= 2,
        ((pet.x, pet.y, pet.fw, pet.fh), (p.x, p.y, p.fw, p.fh), (ax, ay)))
    chk("  '완벽한 챔질!'", app.said("완벽한 챔질!"), [f[2] for f in app.floats])
    chk("  머리 위에 무게 · 1.3배 넘으면 금색 '대물!'", pump(root, lambda: app.said("대물!") and app.said("84.2kg")),
        [f[2] for f in app.floats])
    gold = [f for f in app.floats if "대물!" in f[2]]
    chk("    금색", gold and gold[-1][3] == FI.GOLD, gold)
    chk("  연못은 다시 낚싯대가 눕는다 (물보라 뒤)", pump(root, lambda: p.state == "idle", 3), p.state)
    chk("  낚인 야생이 있는 동안 busy · 공습 막힘", fz.busy() and app.airraid.blocked() == "fishing")
    chk("  입질이 끝나면 다시 뒤로 (petBehind)", pump(root, lambda: top(p.win) == 0), top(p.win))
    ov.settings["petBehind"] = False
    pump(root, lambda: top(p.win) == 1)
    chk("  설정을 끄면 다시 항상 위", top(p.win) == 1)
    n = app.api.n("cast")
    press(root, p.label)
    settle(root, 0.2)
    chk("  낚인 야생이 있는 동안 연못을 눌러도 안 던진다", app.api.n("cast") == n)

    print("=== 6. 풀숲을 꺼도 낚인 야생은 남는다 ===")
    app.settings["showGrass"] = False
    n_wild = app.api.n("wild")
    app.wild.check()
    settle(root)
    chk("check() 가 안 지운다", app.wild.pet is pet, app.wild.pet)
    app.wild.set_enabled(False)
    settle(root)
    chk("set_enabled(False) 가 안 지운다", app.wild.pet is pet)
    app.wild.apply({"balls": 5, "wild": fish_wild(901)})
    chk("apply 도 안 지운다", app.wild.pet is pet)
    chk("  풀숲을 껐으면 GET /api/wild 를 안 부른다 (거기는 풀숲을 돋운다)", app.api.n("wild") == n_wild,
        app.api.n("wild") - n_wild)
    # 배틀이 끝나 서버에서 야생이 사라졌다 - 낚시 카드로 알고 치운다
    app.api.card = card("idle")
    app.wild.check()
    chk("야생이 서버에서 끝났으면(카드 idle) 낚시 카드로 알고 치운다", pump(root, lambda: app.wild.pet is None, 3))
    chk("  연못은 다시 던질 수 있다", pump(root, lambda: fz.phase == "idle"), fz.phase)

    print("=== 재시작 되살리기 · 풀숲 폴링의 fish 야생 ===")
    w2 = fish_wild(902, g=4000, ratio=1.7, badge="huge")
    app.api.card = card("hooked", wild=w2, ballOptions=BALLS)
    app.wild.stop()
    chk("wild.stop() 이 낚시도 멈춘다 (연못을 걷는다)", fz.paused and fz.pond is None)
    app.wild.start()
    chk("wild.start() 가 낚시를 다시 연다 (카드를 묻는다)", pump(root, lambda: fz.pond is not None and not fz.paused))
    chk("hooked 카드 → 풀숲을 꺼도 낚인 야생을 되살린다", pump(root, lambda: app.wild.pet is not None
                                                     and app.wild.wild_id == 902, 4), app.wild.wild_id)
    p = fz.pond                                  # 멈췄다 다시 열면 연못 창도 새로 선다
    app.settings["showGrass"] = True
    app.wild.apply({"balls": 5, "wild": None}, asked=app.wild._fish_at - 1)
    app.wild.stop_polling()
    chk("낚기 전에 떠난 풀숲 확인의 '야생 없음' 은 방금 낚은 야생을 안 지운다", app.wild.pet is not None
        and app.wild.wild_id == 902)
    app.wild.apply({"balls": 5, "wild": None}, asked=time.time())
    app.wild.stop_polling()
    chk("  낚은 뒤에 떠난 답이면 지운다 (야생이 끝났다)", app.wild.pet is None)
    app.wild.clear()
    app.settings["showGrass"] = True
    app.wild.apply({"balls": 5, "wild": fish_wild(903), "ballOptions": BALLS})
    settle(root, 0.4)
    pet3 = app.wild.pet
    chk("풀숲 폴링(apply)에 온 fish 야생도 연못 옆", pet3 is not None and app.wild.src == "fish"
        and abs(pet3.y + pet3.fh - fz.anchor()[1]) <= 2, pet3 and (pet3.x, pet3.y))
    app.wild.clear()
    put(app, card("idle"))
    settle(root, 0.3)

    print("=== 입질 중에 멈췄다 다시 열면 ===")
    put(app, card("bite", nibbleLeft=0.3, strikeLeft=8.0))
    chk("콕콕", fz.phase == "nibble", fz.phase)
    app.wild.stop()
    chk("멈추면 입질 타이머를 걷고 바쁘지 않다 (공습 등이 막히지 않게)", not fz.busy() and "strike" not in fz._jobs,
        (fz.phase, list(fz._jobs)))
    app.api.card = card("bite", nibbleLeft=0.0, strikeLeft=0.5)
    app.wild.start()
    chk("다시 열면 카드대로 입질을 다시 시작한다 (타이머가 다시 걸린다)",
        pump(root, lambda: fz.phase == "strike" and "strike" in fz._jobs), (fz.phase, list(fz._jobs)))
    chk("  그 쭉도 끝나면 놓친다", pump(root, lambda: fz.phase == "idle", 3), fz.phase)
    app.api.card = card("idle")
    p = fz.pond

    print("=== 놓침 · 헛챔질 ===")
    put(app, card("bite", nibbleLeft=0.0, strikeLeft=0.4))
    chk("쭉이 이미면 바로 strike", fz.phase == "strike", fz.phase)
    chk("쭉이 지나면 '놓쳤다…'", pump(root, lambda: app.said("놓쳤다…") and fz.phase == "idle", 3), fz.phase)
    app.api.card = card("idle")                 # 서버도 여유 5초 뒤에는 idle
    put(app, card("bite", nibbleLeft=2.0, strikeLeft=6.0))
    app.api.hooks.append({"result": "spooked", "card": card("idle")})
    press(root, p.label)
    chk("헛챔질 → '너무 일찍 당겼다…' · idle", pump(root, lambda: app.said("너무 일찍 당겼다…") and fz.phase == "idle"),
        fz.phase)
    chk("  입질 타이머가 남지 않는다", "nibble" not in fz._jobs and "strike" not in fz._jobs, list(fz._jobs))


# ---------------------------------------------------------------- 쭉 뒤 여유 · 던지기 409
def late_part(root, ov, app):
    """서버는 쭉이 끝나고도 여유(FISH_GRACE 5초) 동안 bite 로 읽는다 - 그 사이 누름은 던지기가 아니라 챔질이다."""
    print("=== 쭉 뒤 여유 (late) ===")
    fz = app.fishing
    late_ms = fz.LATE_MS
    fz.LATE_MS = 3000
    try:
        put(app, card("bite", nibbleLeft=0.0, strikeLeft=0.3))
        app.api.card = card("idle")              # 여유 뒤 서버 (놓침 확인이 와도 다시 입질을 걸지 않게)
        chk("쭉이 끝나면 '놓쳤다…' · late (서버는 아직 bite 로 읽는다)",
            pump(root, lambda: fz.phase == "late" and app.said("놓쳤다…"), 3), fz.phase)
        n_cast, n_hook = app.api.n("cast"), app.api.n("hook")
        app.api.hooks.append({"result": "missed", "card": card("idle")})
        press(root, fz.pond.label)
        chk("  late 에 누르면 던지지 않고 챔질 (낚임 · 놓침은 서버가 정한다)",
            pump(root, lambda: app.api.n("hook") == n_hook + 1) and app.api.n("cast") == n_cast,
            app.api.calls[-3:])
        chk("  놓침 답 → idle · late 타이머가 남지 않는다", pump(root, lambda: fz.phase == "idle")
            and "late" not in fz._jobs, (fz.phase, list(fz._jobs)))
        put(app, card("bite", nibbleLeft=0.0, strikeLeft=0.2))
        app.api.card = card("idle")
        pump(root, lambda: fz.phase == "late", 3)
        app.api.hooks.append(hooked(907, perfect=False))
        press(root, fz.pond.label)
        chk("  late 에 눌러 서버가 낚였다고 하면 낚인 야생", pump(root, lambda: app.wild.pet is not None
                                                     and app.wild.wild_id == 907, 4), app.wild.wild_id)
        pump(root, lambda: "hop" not in fz._jobs, 2)
        app.wild.clear()
        put(app, card("idle"))
        settle(root, 0.2)
        # 다시 연 앱 · 멈췄다 다시 열기가 여유 안에 왔다 - 카드는 bite 인데 남은 초가 0
        put(app, card("bite", nibbleLeft=0.0, strikeLeft=0.0))
        chk("카드가 bite · 남은 초 0 이면 idle 이 아니라 late", fz.phase == "late", fz.phase)
        n_cast = app.api.n("cast")
        app.api.hooks.append({"result": "missed", "card": card("idle")})
        press(root, fz.pond.label)
        chk("  눌러도 던지지 않는다 (챔질)", pump(root, lambda: fz.phase == "idle") and app.api.n("cast") == n_cast,
            app.api.calls[-3:])
        fz.LATE_MS = 200
        put(app, card("bite", nibbleLeft=0.0, strikeLeft=0.2))
        app.api.card = card("idle")
        chk("late 가 끝나면 idle", pump(root, lambda: fz.phase == "idle", 3), fz.phase)
        n_cast = app.api.n("cast")
        press(root, fz.pond.label)
        chk("  그 뒤 누르면 다시 던진다", pump(root, lambda: app.api.n("cast") == n_cast + 1 and fz.phase == "cast"),
            app.api.calls[-3:])
    finally:
        fz.LATE_MS = late_ms
    put(app, card("idle"))

    print("=== 던지기 409 ===")
    app.api.card = card("cast", bait=None)       # 다른 PC 에서 던져 두었다 - 이 앱은 아직 idle
    app.api.cast_err = Err(409, "이미 찌를 던져 두었습니다.")
    n_fish, nf, nn = app.api.n("fish"), len(app.floats), len(app.notes)
    press(root, fz.pond.label)
    chk("던지기가 409 면 카드를 다시 물어 맞춘다 (cast)", pump(root, lambda: app.api.n("fish") > n_fish
                                                   and fz.phase == "cast"), (fz.phase, app.api.calls[-3:]))
    chk("  서버의 날 글을 띄우지 않는다", not any("이미 찌를" in f[2] for f in app.floats[nf:])
        and not any("이미 찌를" in m for m in app.notes[nn:]), ([f[2] for f in app.floats[nf:]], app.notes[nn:]))
    put(app, card("idle"))
    app.api.cast_err = Err(409, "포켓몬이 가득 차서 낚시를 할 수 없습니다.")
    n_fish = app.api.n("fish")
    press(root, fz.pond.label)
    chk("  다시 물어도 idle 이면 상태 탓이 아니다 (상자 가득) - 그 글은 띄운다",
        pump(root, lambda: app.said("가득 차서") and app.api.n("fish") > n_fish) and fz.phase == "idle",
        ([f[2] for f in app.floats[-3:]], fz.phase))
    put(app, card("idle"))
    settle(root, 0.2)


# ---------------------------------------------------------------- 재시작 되살리기 (연못보다 먼저 뜬 야생)
def restore_part(root, ov, app):
    print("=== 재시작: 연못보다 먼저 뜬 낚인 야생 ===")
    fz = app.fishing
    w = app.wild
    w.clear()
    app.settings["showGrass"] = True
    app.set_show_pond(False)                     # 연못이 아직 없다 (카드 · 설정이 늦게 왔다)
    settle(root)
    w.apply({"balls": 5, "wild": fish_wild(904), "ballOptions": BALLS})
    w.stop_polling()
    pet = w.pet
    chk("연못이 없으면 풀숲 폴링의 낚인 야생은 아무 데나 선다", pet is not None and w.src == "fish" and fz.pond is None,
        (pet, w.src))
    far = (AREA[0] + 420.0, AREA[1] + 30.0)
    pet.x, pet.y = far
    pet.place()
    app.set_show_pond(True)
    settle(root)
    a = fz.anchor()
    c = card("hooked", wild=fish_wild(904), ballOptions=BALLS)
    w.show_hooked(c, a)
    chk("연못이 생긴 뒤 카드가 오면 연못 옆으로 옮긴다", w.pet is pet and abs(pet.y + pet.fh - a[1]) <= 2
        and abs(pet.x + pet.fw / 2.0 - a[0]) <= 2, ((pet.x, pet.y, pet.fw, pet.fh), a))
    pet.x, pet.y = far
    pet.place()
    w.show_hooked(c, a)
    chk("  한 번만 (다음 동기화 카드가 또 끌어오지 않는다)", (pet.x, pet.y) == far, (pet.x, pet.y))
    w.clear()
    # 번호만 알고 도트가 없다 (apply 때 그림이 아직 없어 show_wild 가 그냥 돌아갔다)
    w.wild_id, w.src = 905, "fish"
    ok = w.show_hooked(card("hooked", wild=fish_wild(905), ballOptions=BALLS), fz.anchor())
    chk("같은 번호인데 도트가 없으면 받아서 띄운다", ok and pump(root, lambda: w.pet is not None and w.wild_id == 905, 4),
        (ok, w.pet, w.wild_id))
    chk("  연못 옆", w.pet is not None and abs(w.pet.y + w.pet.fh - fz.anchor()[1]) <= 2)
    w.clear()
    put(app, card("idle"))
    settle(root, 0.2)


# ---------------------------------------------------------------- 7. 막힘
def blocked_part(root, ov, app):
    print("=== 7. 막혀 있으면 입질을 미룬다 ===")
    fz = app.fishing
    fz.RETRY_MS = 150
    put(app, card("cast"))
    app.visit.active = True                      # 친구가 놀러 와 있다 (공습 쪽 blocked 'visit')
    chk("blocked() 가 visit", fz.blocked() == "visit", fz.blocked())
    n = app.api.n("bite")
    app.on_fish_push({"t": "fish", "s": "ready"})
    settle(root, 0.5)
    chk("막힌 동안 bite 를 안 부른다", app.api.n("bite") == n, app.api.calls[-3:])
    app.visit.active = False
    app.api.bite_card = card("bite", nibbleLeft=0.3, strikeLeft=1.0)
    chk("풀리면 부른다", pump(root, lambda: app.api.n("bite") == n + 1, 2), app.api.calls[-3:])
    chk("  콕콕", pump(root, lambda: fz.phase in ("nibble", "strike")), fz.phase)
    pump(root, lambda: fz.phase == "idle", 3)
    app.api.card = card("idle")
    # 화면에 야생이 있으면 미룬다 (서버도 wait 'wild')
    app.wild.grass = type("G", (), {"destroy": lambda self: None, "x": 0, "y": 0, "fw": 1, "fh": 1})()
    put(app, card("cast", ready=True))
    settle(root, 0.4)
    chk("화면에 풀숲 · 야생이 있으면 미룬다", fz.blocked() == "wild" and app.api.n("bite") == n + 1, fz.blocked())
    app.wild.grass = None
    app.api.bite_card = card("cast", wait="wild")
    pump(root, lambda: app.api.n("bite") == n + 2, 2)
    settle(root, 0.6)
    chk("서버가 wait 'wild' 면 한참 뒤에 다시 (바로 되묻지 않는다)", app.api.n("bite") == n + 2, app.api.n("bite"))
    # 그런데 화면의 야생이 사라지면(WildController.clear) 30초를 기다리지 않고 곧 다시 본다 (실제 앱 시험 11/27)
    app.api.bite_card = card("bite", nibbleLeft=0.3, strikeLeft=1.0)
    app.wild.clear()
    chk("  야생이 사라지면 3초 안에 다시 묻는다", pump(root, lambda: app.api.n("bite") == n + 3, 4.5), app.api.n("bite"))
    pump(root, lambda: fz.phase == "idle", 3)
    put(app, card("idle"))


# ---------------------------------------------------------------- 8. 메뉴 (맥 길)
def menu_part(root, ov, app):
    print("=== 8. 오른쪽 클릭 메뉴 (맥 길) ===")
    fz = app.fishing
    p = fz.pond
    opened = []
    real = U.PopupMenu

    class Spy(real):
        def __init__(self, root_, rows, x, y, **kw):
            opened.append(rows)
            real.__init__(self, root_, rows, x, y, **kw)
    U.PopupMenu = Spy
    for i, pet in enumerate(ov.pets.values()):     # 걸어다니는 도트는 연못에서 멀리 (테두리 상자 검사가 흔들리지 않게)
        pet.x, pet.y = AREA[2] - 60 - 50 * i, AREA[1] + 5
        pet.place()
    native = PLAT.NATIVE_MENU
    PLAT.NATIVE_MENU = False                       # 맥 흉내 (tk.Menu 를 안 쓴다)
    try:
        num = getattr(p.view, "win_number", None)
        cx, cy = p.x + p.fw // 2, p.y + p.fh - 6
        if num is not None:
            app._right_click_at(cx, cy, num)
            chk("창 번호로 연못을 찾아 메뉴를 연다", pump(root, lambda: len(opened) == 1, 2), opened)
            U.close_all()
            settle(root)
        app._right_click_at(cx, cy, -12345)
        chk("테두리 상자로도 찾는다 (번호가 어긋날 때)", pump(root, lambda: len(opened) == (2 if num is not None else 1), 2),
            len(opened))
        rows = opened[-1]
        texts = [r.get("text") for r in rows if r]
        chk("메뉴: 미끼 · 줄 거두기 · 낚시터 옮기기 · 낚시 기록 · 낚시터 숨기기",
            all(t in texts for t in ("미끼", "줄 거두기", "낚시터 옮기기", "낚시 기록", "낚시터 숨기기")), texts)
        bait_rows = [r for r in rows if r and r.get("indent")]
        chk("  미끼 줄: 지닌 열매만 많은 순 (노력치 열매 · 다른 도구 빼고) + 미끼 없이",
            [r["text"] for r in bait_rows] == ["오랭열매 ×12", "자뭉열매 ×3", "미끼 없이"], [r["text"] for r in bait_rows])
        chk("  지금 단 미끼에 표시", [r.get("checked") for r in bait_rows] == [True, False, False],
            [r.get("checked") for r in bait_rows])
        reel = next(r for r in rows if r and r.get("text") == "줄 거두기")
        chk("  안 던졌으면 줄 거두기는 못 누른다", reel.get("enabled") is False)
        U.close_all()
        settle(root)
        next(r for r in bait_rows if r["text"].startswith("자뭉"))["command"]()
        chk("미끼를 고르면 다음 던지기에 단다 (lastBait 저장)", app.settings["lastBait"] == "SITRUSBERRY"
            and config.load_settings()["lastBait"] == "SITRUSBERRY")
        # 도트가 연못 위에 겹쳐 있으면 (번호가 안 맞을 때) 도트가 먼저
        dot = type("D", (), {})()
        dot.x, dot.y, dot.fw, dot.fh = cx - 10, cy - 10, 20, 20
        dot.view = type("V", (), {"win_number": -1})()
        got = []
        dot.on_menu = lambda e: got.append(e)
        ov.extra.append(dot)
        try:
            n = len(opened)
            app._right_click_at(cx, cy, -999)
            settle(root, 0.3)
            chk("  테두리 상자로만 맞으면 그 위의 도트에게 양보한다", got and len(opened) == n, (got, len(opened)))
        finally:
            ov.extra.remove(dot)
        # 줄 거두기
        put(app, card("cast", bait="ORANBERRY", baitLeft=11))
        app._right_click_at(cx, cy, -12345)
        pump(root, lambda: len(opened) >= 3 and opened[-1] is not rows, 2)
        reel = next(r for r in opened[-1] if r and r.get("text") == "줄 거두기")
        U.close_all()
        reel["command"]()
        chk("던져 둔 동안 줄 거두기 → fish_reel → idle", pump(root, lambda: app.api.n("reel") == 1 and fz.phase == "idle"),
            fz.phase)
        recs = []
        import types
        import poketdesktop as pkg
        fake = types.SimpleNamespace(open_records=lambda a: recs.append(a))
        had_mod = sys.modules.get("poketdesktop.ui_fishing")
        had_attr = getattr(pkg, "ui_fishing", None)
        sys.modules["poketdesktop.ui_fishing"], pkg.ui_fishing = fake, fake      # 기록 창은 따로 만든다 (Task 4)
        try:
            fz.open_records()
        finally:
            if had_mod is not None:
                sys.modules["poketdesktop.ui_fishing"] = had_mod
            else:
                sys.modules.pop("poketdesktop.ui_fishing", None)
            if had_attr is not None:
                pkg.ui_fishing = had_attr
            else:
                delattr(pkg, "ui_fishing")
        chk("낚시 기록 → ui_fishing.open_records(app)", recs == [app], recs)
    finally:
        U.PopupMenu = real
        PLAT.NATIVE_MENU = native
        U.close_all()


# ---------------------------------------------------------------- 9~10. 옮기기 · 숨기기
def move_part(root, ov, app):
    print("=== 9. 낚시터 옮기기 ===")
    fz = app.fishing
    p = fz.pond
    fz.start_move()
    settle(root)
    chk("옮기기 덮개가 뜬다", fz.moving is not None and fz.moving.winfo_exists())
    tx, ty = 700, 400
    fz.moving.event_generate("<Button-1>", x=tx - AREA[0], y=ty - AREA[1], rootx=tx, rooty=ty)
    settle(root)
    chk("누른 곳으로 옮긴다 (가운데가 그 자리)", fz.moving is None and abs(p.x + p.fw // 2 - tx) <= 1
        and abs(p.y + p.fh // 2 - ty) <= 1, (p.x, p.y))
    pos = config.load_settings().get("pondPos")
    chk("  영역 안 비율로 저장 (pondPos)", isinstance(pos, list) and len(pos) == 2 and 0 <= pos[0] <= 1
        and 0 <= pos[1] <= 1, pos)
    chk("  창도 그 자리", pump(root, lambda: abs(p.win.winfo_x() - p.x) <= 1), (p.win.winfo_x(), p.x))
    new = (100, 100, 1500, 900)
    ov.area = lambda: new
    app._area_changed()
    m = ov.settings["areaMargin"]
    fx = (p.x - (new[0] + m)) / float((new[2] - m - p.fw) - (new[0] + m))
    chk("영역이 바뀌면 같은 비율로 다시 맞춘다", abs(fx - pos[0]) < 0.01 and new[0] <= p.x and p.x + p.fw <= new[2],
        (fx, pos))
    ov.area = lambda: AREA
    app._area_changed()

    print("=== 영역이 _area_changed 없이 바뀌어도 (모니터 빼기 · 해상도 · 작업 표시줄) ===")
    other = (200, 150, 1200, 800)
    ov.area = lambda: other
    chk("연못이 스스로 알아채 새 영역의 제자리로 (1초 남짓)", pump(root, lambda: (p.x, p.y) == fz.home(p.fw, p.fh), 3)
        and other[0] <= p.x and p.x + p.fw <= other[2] and other[1] <= p.y and p.y + p.fh <= other[3],
        ((p.x, p.y), fz.home(p.fw, p.fh)))
    ov.area = lambda: AREA
    chk("  돌아오면 다시 따라온다", pump(root, lambda: (p.x, p.y) == fz.home(p.fw, p.fh), 3),
        ((p.x, p.y), fz.home(p.fw, p.fh)))
    at = (p.x, p.y)
    settle(root, 1.2)
    chk("  영역이 그대로면 안 움직인다", (p.x, p.y) == at, ((p.x, p.y), at))

    print("=== 옮기는 동안 오른쪽 클릭 (맥 길) ===")
    fz.start_move()
    settle(root)
    dot = type("D", (), {})()
    dot.x, dot.y, dot.fw, dot.fh = AREA[0] + 300, AREA[1] + 100, 30, 30
    dot.view = type("V", (), {"win_number": -777})()
    got = []
    dot.on_menu = lambda e: got.append(e)
    ov.extra.append(dot)
    try:
        app._right_click_at(dot.x + 5, dot.y + 5, -777)
        settle(root)
        chk("옮기기 중 오른쪽 클릭은 그만두기 - 밑의 도트에 안 넘긴다", fz.moving is None and not got,
            (fz.moving, got))
    finally:
        ov.extra.remove(dot)

    fz.start_move()
    settle(root)
    fz.moving.focus_force()
    settle(root)
    fz.moving.event_generate("<Escape>", when="now")
    settle(root)
    chk("Esc 면 그만둔다", fz.moving is None)
    fz.start_move()
    fz._end_move()
    chk("  덮개 시간 제한도 지운다", "move" not in fz._jobs)

    print("=== 10. 낚시터 숨기기 ===")
    win = p.win
    fz.hide_pond()
    settle(root)
    chk("숨기면 창이 없다", fz.pond is None and not win.winfo_exists())
    chk("  설정에 저장 (pondOut False - 넣어 둠)", config.load_settings().get("pondOut") is False)
    app.set_show_pond(True)
    settle(root)
    chk("다시 켜면 돌아온다", fz.pond is not None)

    print("=== 숨기면 던져 둔 줄을 거둔다 ===")
    put(app, card("cast", bait="ORANBERRY", baitLeft=11))
    n, nf = app.api.n("reel"), len(app.floats)
    app.set_show_pond(False)
    chk("던져 둔 채(cast) 숨기면 fish_reel · 연못 없음", pump(root, lambda: app.api.n("reel") == n + 1
                                                    and fz.phase == "idle") and fz.pond is None,
        (app.api.n("reel") - n, fz.phase, fz.pond))
    settle(root, 0.3)
    chk("  한 번만 · 띄우는 글 없음", app.api.n("reel") == n + 1 and len(app.floats) == nf,
        (app.api.n("reel") - n, app.floats[nf:]))
    app.set_show_pond(True)
    settle(root)
    app.api.cast_delay = 0.3
    try:
        press(root, fz.pond.label)
        app.set_show_pond(False)                 # 던지는 요청이 오가는 중
        chk("던지는 중에 숨겨도 그 답이 오면 거둔다", pump(root, lambda: app.api.n("reel") == n + 2
                                                 and fz.phase == "idle", 3), (app.api.n("reel") - n, fz.phase))
    finally:
        app.api.cast_delay = 0.0
    app.set_show_pond(True)
    settle(root)
    put(app, card("bite", nibbleLeft=0.2, strikeLeft=0.3))
    app.api.card = card("idle")
    app.set_show_pond(False)
    settle(root, 0.3)
    chk("입질 중(콕콕 · 쭉)에 숨기면 거두지 않고 연못만 걷는다", app.api.n("reel") == n + 2 and fz.pond is None,
        (app.api.n("reel") - n, fz.pond))
    chk("  쭉이 끝나면 저절로 idle (서버 쪽 놓침)", pump(root, lambda: fz.phase == "idle", 3), fz.phase)
    app.set_show_pond(True)
    settle(root)
    chk("  다시 켜면 돌아온다", fz.pond is not None and app.api.n("reel") == n + 2)


# ---------------------------------------------------------------- 끌어서 옮기기
def drag_part(root, ov, app):
    """포켓몬처럼 누른 채 끌어 옮긴다 (11/30 사용자 요청). 사이에 이벤트 고리를 안 돌린다 - 맥의 단추 묻기가 끼지 않게."""
    print("=== 끌어서 옮기기 (포켓몬처럼) ===")
    fz = app.fishing
    put(app, card("idle"))
    app.settings["pondPos"] = None
    fz.reposition()
    settle(root, 0.2)
    p = fz.pond
    x0, y0 = p.x, p.y

    def ev(kind, rx, ry):
        p.label.event_generate(kind, x=int(rx - p.x), y=int(ry - p.y), rootx=int(rx), rooty=int(ry), when="now")

    chk("연못 창이 누름 · 끌기 · 뗌을 받는다", all(s in p.label.bind() for s in
                                         ("<Button-1>", "<B1-Motion>", "<ButtonRelease-1>")), p.label.bind())
    sx, sy = p.x + 40, p.y + 30
    n_cast = app.api.n("cast")
    ev("<Button-1>", sx, sy)
    ev("<B1-Motion>", sx + 3, sy - 2)
    chk("문턱(5px) 안에서는 안 움직인다", (p.x, p.y) == (x0, y0) and not fz.drag.moved, (p.x, p.y))
    ev("<B1-Motion>", sx + 120, sy - 90)
    chk("넘으면 연못이 커서를 따라간다 (잡은 자리 그대로)", (p.x, p.y) == (x0 + 120, y0 - 90), ((p.x, p.y), (x0, y0)))
    ev("<ButtonRelease-1>", sx + 120, sy - 90)
    settle(root, 0.3)
    chk("놓아도 던지지 않는다", app.api.n("cast") == n_cast and fz.phase == "idle", (app.api.n("cast"), fz.phase))
    pos = config.load_settings().get("pondPos")
    chk("놓은 자리를 영역 안 비율로 저장 (pondPos - 메뉴 옮기기와 같은 칸)", pos == fz._ratio(p.x, p.y, p.fw, p.fh), pos)
    chk("  창도 그 자리", pump(root, lambda: abs(p.win.winfo_x() - p.x) <= 1 and abs(p.win.winfo_y() - p.y) <= 1),
        (p.win.winfo_x(), p.win.winfo_y(), p.x, p.y))
    at = (p.x, p.y)
    settle(root, 1.3)
    chk("  제자리로 튕겨 가지 않는다 (영역 따라가기가 새 자리를 안다)", (p.x, p.y) == at, ((p.x, p.y), at))

    sx, sy = p.x + 40, p.y + 30
    ev("<Button-1>", sx, sy)
    ev("<B1-Motion>", sx + 5000, sy + 5000)
    ev("<ButtonRelease-1>", sx + 5000, sy + 5000)
    m = ov.settings["areaMargin"]
    chk("영역 밖으로 끌면 가장자리에서 멈춘다", p.x + p.fw == AREA[2] - m and p.y + p.fh == AREA[3] - m, (p.x, p.y))
    sx, sy = p.x + 40, p.y + 30
    ev("<Button-1>", sx, sy)
    ev("<B1-Motion>", sx - 300, sy - 150)
    ev("<ButtonRelease-1>", sx - 300, sy - 150)
    settle(root, 0.2)
    at = (p.x, p.y)
    use_rod(root, app)
    use_rod(root, app)
    p = fz.pond
    chk("넣었다 다시 꺼내면 마지막에 끌어 둔 자리", p is not None and abs(p.x - at[0]) <= 1 and abs(p.y - at[1]) <= 1,
        (p and (p.x, p.y), at))

    sx, sy = p.x + 40, p.y + 30
    n_cast = app.api.n("cast")
    ev("<Button-1>", sx, sy)
    ev("<B1-Motion>", sx + 2, sy + 1)
    ev("<ButtonRelease-1>", sx + 2, sy + 1)
    chk("손이 조금 떨려도(문턱 안) 떼면 던진다 · 안 움직인다", pump(root, lambda: app.api.n("cast") == n_cast + 1
                                                     and fz.phase == "cast") and (p.x, p.y) == at,
        (app.api.n("cast") - n_cast, fz.phase, (p.x, p.y)))
    n_reel, n_cast = app.api.n("reel"), app.api.n("cast")
    ev("<Button-1>", sx, sy)
    ev("<B1-Motion>", sx + 60, sy - 20)
    ev("<ButtonRelease-1>", sx + 60, sy - 20)
    settle(root, 0.3)
    chk("던져 둔 동안에도 끌어 옮긴다 (줄은 그대로 · 다시 안 던진다)", (p.x, p.y) == (at[0] + 60, at[1] - 20)
        and fz.phase == "cast" and app.api.n("reel") == n_reel and app.api.n("cast") == n_cast,
        ((p.x, p.y), fz.phase))

    print("=== 입질 중에는 누르는 순간 챔질 (끌리지 않는다) ===")
    put(app, card("bite", nibbleLeft=0.0, strikeLeft=4.0))
    app.api.card = card("idle")
    at = (p.x, p.y)
    sx, sy = p.x + 40, p.y + 30
    app.api.hooks.append({"result": "missed", "card": card("idle")})
    n_hook = app.api.n("hook")
    ev("<Button-1>", sx, sy)
    chk("쭉에 누르면 떼기 전에 바로 챔질", pump(root, lambda: app.api.n("hook") == n_hook + 1, 2), app.api.calls[-2:])
    ev("<B1-Motion>", sx + 100, sy - 50)
    ev("<ButtonRelease-1>", sx + 100, sy - 50)
    settle(root, 0.2)
    chk("  그 누름으로는 안 끌린다 · 뗌도 아무것도 안 한다", (p.x, p.y) == at and app.api.n("hook") == n_hook + 1
        and not fz.drag.active(), ((p.x, p.y), at, app.api.n("hook") - n_hook))
    put(app, card("cast"))
    settle(root, 0.2)
    n_hook, n_cast = app.api.n("hook"), app.api.n("cast")
    ev("<Button-1>", sx, sy)
    put(app, card("bite", nibbleLeft=1.0, strikeLeft=4.0))     # 누른 사이 입질이 열렸다
    ev("<ButtonRelease-1>", sx, sy)
    settle(root, 0.2)
    chk("누르는 사이 입질이 열렸으면 그 뗌은 챔질 · 던지기가 아니다 ('아직!' 경고를 안 받는다)",
        app.api.n("hook") == n_hook and app.api.n("cast") == n_cast and fz.phase == "nibble",
        (app.api.n("hook") - n_hook, app.api.n("cast") - n_cast, fz.phase))
    put(app, card("idle"))
    settle(root, 0.2)

    print("=== 잡은 채 걷히면 ===")
    sx, sy = p.x + 40, p.y + 30
    ev("<Button-1>", sx, sy)
    ev("<B1-Motion>", sx + 30, sy)
    app.set_show_pond(False)
    chk("숨기면 잡은 것을 놓는다 (남는 예약 없음)", not fz.drag.active() and "drag" not in fz._jobs)
    app.set_show_pond(True)
    settle(root, 0.2)
    p = fz.pond
    chk("  다시 꺼내면 마지막으로 놓은 자리 (끄는 중이던 자리는 안 남는다)", p is not None
        and abs(p.x - at[0]) <= 1 and abs(p.y - at[1]) <= 1, (p and (p.x, p.y), at))

    if not PLAT.NEEDS_HIT_TRACKING:
        return
    print("=== 맥: '뗐다' · '움직였다' 를 잃어도 ===")
    state = {"down": 1, "at": None}
    real_down = PLAT.mouse_buttons_down
    PLAT.mouse_buttons_down = lambda: state["down"]
    fz._pointer = lambda: state["at"]
    try:
        at = (p.x, p.y)
        sx, sy = p.x + 40, p.y + 30
        state["at"] = (sx, sy)
        n_cast = app.api.n("cast")
        ev("<Button-1>", sx, sy)
        state["at"] = (sx + 150, sy - 60)
        chk("맥: '움직였다' 를 못 받아도 커서를 물어 따라간다",
            pump(root, lambda: (p.x, p.y) == (at[0] + 150, at[1] - 60), 2), ((p.x, p.y), at))
        state["down"] = 0
        chk("맥: '뗐다' 를 못 받아도 단추가 없으면 놓는다 · 저장 · 안 던진다",
            pump(root, lambda: not fz.drag.active(), 2) and app.api.n("cast") == n_cast
            and config.load_settings().get("pondPos") == fz._ratio(p.x, p.y, p.fw, p.fh),
            (fz.drag.active(), app.api.n("cast") - n_cast))
        state["down"] = 1
        sx, sy = p.x + 40, p.y + 30
        state["at"] = (sx + 1, sy)
        ev("<Button-1>", sx, sy)
        settle(root, 0.15)
        chk("맥: 누르고 있는 동안은 아직 안 던진다", fz.drag.active() and app.api.n("cast") == n_cast)
        state["down"] = 0
        chk("  '뗐다' 를 못 받아도 단추가 없으면 그때 던진다", pump(root, lambda: app.api.n("cast") == n_cast + 1, 2)
            and not fz.drag.active(), app.api.n("cast") - n_cast)
    finally:
        PLAT.mouse_buttons_down = real_down
        del fz._pointer
    put(app, card("idle"))
    settle(root, 0.2)


# ---------------------------------------------------------------- 앱 이음
def wiring_part():
    print("=== 앱 이음 ===")
    import poketdesktop.app as appmod
    src = open(appmod.__file__, encoding="utf-8").read()
    chk("동기화: me['fish'] → fishing.note (옛 서버는 칸이 없다)",
        'if "fish" in me and getattr(self, "fishing", None) is not None:' in src
        and 'self.fishing.note(me.get("fish"))' in src)
    chk("start_ui: 낚시를 wild.start() 보다 먼저 만든다 (start 가 낚시를 연다)",
        src.index("FishingController(self)") < src.index("        self.wild.start()\n        self.resume_battle()"))
    chk("로그아웃 · 세션 끊김 · 종료가 낚시를 치운다", src.count("        self._clear_fishing()") == 3,
        src.count("        self._clear_fishing()"))
    vsrc = open(visit_mod.__file__, encoding="utf-8").read()
    chk("알림 소켓 t='fish' 는 놀러 가 있든 아니든 app.on_fish_push 로",
        vsrc.index('elif t == "fish":') < vsrc.index("elif not self.active:"))


# ---------------------------------------------------------------- 설정 · 트레이
def walk(w):
    yield w
    for c in w.winfo_children():
        for x in walk(c):
            yield x


def settings_part(root, ov, app):
    print("=== 설정 · 트레이 '낚시터 보이기' ===")
    from poketdesktop import tray as TR
    from poketdesktop import ui_settings as ST
    from poketdesktop.skins.dp import settings as DPS
    fz = app.fishing
    tray = type("T", (), {"call": lambda self, fn, *a: fn(*a)})()
    fz.open = False
    chk("트레이: 낚시가 열리기 전엔 줄이 없다", TR.pond_items(tray, app) == [])
    sw = ST.SettingsWindow(app)
    settle(root)
    labels = [w.cget("text") for w in walk(sw.win) if isinstance(w, tk.Checkbutton)]
    chk("설정(기본): 열리기 전엔 줄이 없다", "낚시터 보이기" not in labels and "풀숲 띄우기" in labels, labels)
    sw.close()
    fz.open = True
    was = app.settings.get("pondOut")
    app.settings["pondOut"] = None               # 열렸지만 이 PC 에서 아직 낡은낚싯대를 안 썼다
    sw = ST.SettingsWindow(app)
    settle(root)
    labels = [w.cget("text") for w in walk(sw.win) if isinstance(w, tk.Checkbutton)]
    chk("설정(기본): 열렸어도 도구를 안 썼으면 줄이 없다 (트레이도)", "낚시터 보이기" not in labels
        and TR.pond_items(tray, app) == [], labels)
    sw.close()
    dw = DPS.SettingsWindow(app)
    settle(root)
    chk("설정(DP): 도구를 안 썼으면 줄이 없다", "낚시터 보이기" not in [r["label"] for r in dw.rows])
    dw.close()
    app.settings["pondOut"] = was
    items = TR.pond_items(tray, app)
    chk("트레이 '바탕화면': 열리면 '낚시터 보이기' (켜짐 표시)", len(items) == 1 and items[0].text == "낚시터 보이기"
        and items[0].checked() is True)
    src = open(TR.__file__, encoding="utf-8").read()
    chk("  '바탕화면' 하위 메뉴에 붙는다 (맥 트레이도 같은 spec)", "] + pond_items(self, a))" in src)
    sw = ST.SettingsWindow(app)
    app.settings_win = sw
    settle(root)
    labels = [w.cget("text") for w in walk(sw.win) if isinstance(w, tk.Checkbutton)]
    chk("설정(기본): '풀숲 띄우기' 바로 아래 '낚시터 보이기'", "낚시터 보이기" in labels
        and labels.index("낚시터 보이기") == labels.index("풀숲 띄우기") + 1, labels)
    chk("  설명: 끄면 던져 둔 줄을 거둔다 (그대로 둔다고 하지 않는다)", "거둡니다" in ST.SettingsWindow.POND_NOTE
        and "그대로" not in ST.SettingsWindow.POND_NOTE, ST.SettingsWindow.POND_NOTE)
    items[0].action()
    settle(root)
    chk("트레이에서 끄면 연못이 걷히고 저장 · 설정 창 표시도 맞춘다", fz.pond is None
        and config.load_settings()["pondOut"] is False and sw.pond.get() is False)
    sw.pond.set(True)
    sw._toggle_pond("showPond", sw.pond)
    settle(root)
    chk("설정 창에서 켜면 바로 뜬다", fz.pond is not None and config.load_settings()["pondOut"] is True)
    said = use_rod(root, app)
    chk("  낡은낚싯대로 넣어 두면 열린 설정 창 표시 · 트레이도 꺼짐", fz.pond is None and said == FI.TOOL_IN
        and sw.pond.get() is False and TR.pond_items(tray, app)[0].checked() is False)
    use_rod(root, app)
    chk("  다시 꺼내면 켜짐", fz.pond is not None and sw.pond.get() is True)
    sw.close()
    app.settings_win = None
    dw = DPS.SettingsWindow(app)
    settle(root)
    names = [r["label"] for r in dw.rows]
    chk("설정(DP): '풀숲 띄우기' 바로 아래 '낚시터 보이기'", "낚시터 보이기" in names
        and names.index("낚시터 보이기") == names.index("풀숲 띄우기") + 1, names)
    row = dw.rows[names.index("낚시터 보이기")]
    row["put"](False)
    settle(root)
    chk("  DP 에서 끄기 · 켜기", fz.pond is None and row["get"]() is False)
    row["put"](True)
    settle(root)
    chk("  DP 에서 다시 켜면 뜬다", fz.pond is not None and row["get"]() is True)
    dw.close()
    settle(root)


# ---------------------------------------------------------------- 12. 1번 포켓몬이 낚싯대를 쥔다
def walk_pets(root, ov, app, cond, steps=500):
    """도트를 직접 움직인다 (검사는 Overlay 틱을 안 돌린다) - 한 걸음마다 연못 그림도 맞춘다. cond 가 되면 True."""
    for _ in range(steps):
        for pt in list(ov.pets.values()):
            pt.update(33)
        app.fishing._paint()
        root.update()
        if cond():
            return True
    return cond()


def rod_cols(im):
    """그림에서 낚싯대 빛깔(ROD_C)이 있는 원래 칸 x 들."""
    cols = set()
    for x in range(0, im.width, ART.SCALE):
        for y in range(0, im.height, ART.SCALE):
            if im.getpixel((x, y)) == ART.ROD_C:
                cols.add(x // ART.SCALE)
    return cols


def holder_part(root, ov, app):
    print("=== 12. 1번 포켓몬이 낚싯대를 쥔다 ===")
    fz = app.fishing
    key = ov.key
    base = ART.frames("cast", key)
    held_r = ART.held_frames("cast", "R", 56, 14, key)
    held_l = ART.held_frames("cast", "L", 8, 14, key)
    chk("그림: 쥔 낚싯대도 상태마다 같은 크기 · 장 수 (맥 클릭 자리)", all(
        len(ART.held_frames(s, "L", 8, 14, key)) == len(ART.frames(s, key))
        and all(f.size == ART.size() and f.mode == "RGB" for f in ART.held_frames(s, "R", 56, 9, key))
        for s in ART.HELD_STATES))
    chk("  둑에 선 낚싯대는 왼쪽에 있다 (예전 그림)", min(rod_cols(base[0])) < 10, sorted(rod_cols(base[0])))
    chk("  오른쪽에서 쥐면 둑에 선 낚싯대가 없고 오른쪽에서 뻗는다", rod_cols(held_r[0])
        and min(rod_cols(held_r[0])) >= 40, sorted(rod_cols(held_r[0])))
    chk("  왼쪽에서 쥐면 손(8, 14)에서 물 쪽 위로", 8 in rod_cols(held_l[0]) and held_l[0].getpixel((8 * 2, 14 * 2)) ==
        ART.ROD_C and held_l[0].tobytes() != base[0].tobytes())
    chk("  찌는 그대로 뜬다", any(px == ART.BOB_RED for px in pixels(held_l[0])))
    nb = ART.held_frames("nibble", "L", 8, 14, key)
    chk("  콕콕이면 낚싯대 끝이 까딱 (장마다 다르다) · 쭉은 '!'", len(set(f.tobytes() for f in nb)) >= 2
        and any(px == ART.BANG for px in pixels(ART.held_frames("strike", "R", 56, 14, key)[0])))
    chk("  손 자리는 창 안 · 물 밖으로 당긴다", ART.grip("L", 30, -9) == ("L", 9, 3)
        and ART.grip("R", 20.4, 99) == ("R", 54, 26) and ART.grip("X", 4.6, 10.2) == ("L", 5, 10))

    if fz.pond is None:
        app.set_show_pond(True)
    app.api.hooks[:] = []
    put(app, card("idle"))
    settle(root)
    p = fz.pond
    fz.place_at(AREA[0] + 200, AREA[3] - 40)      # 연못은 영역 왼쪽 아래 (앞 검사가 옮겨 두었다)
    a, b = ov.pets[1], ov.pets[2]
    slots = (a.mon.get("slot"), b.mon.get("slot"))
    a.mon["slot"], b.mon["slot"] = 1, 0           # 꼬부기(2)가 파티 맨 앞 - 도트 목록 차례(1 먼저)와 다르게
    a.x, a.y = AREA[2] - 70, AREA[1] + 10
    b.x, b.y = AREA[0] + 420, AREA[1] + 30        # 연못 오른쪽 위
    a.place()
    b.place()
    try:
        chk("줄이 없으면 아무도 안 쥔다 (둑에 눕는다)", fz.holder() is None and p.state == "idle"
            and a.drive is None and b.drive is None, (fz.holder(), p.state))
        chk("1번 = 바탕화면 파티의 맨 앞 (자리 slot 순 - 도트 목록 차례가 아니다)", fz.lead_pet() is b, fz.lead_pet())
        put(app, card("cast"))
        chk("던지면 1번에게 몰기 (Pet.drive) - 다른 포켓몬은 그대로", fz.holder() is b and b.drive is fz._hold
            and a.drive is None, (fz.holder(), b.drive, a.drive))
        chk("  오는 동안은 둑에 선 낚싯대 (예전 그림)", p.state == "cast", p.state)
        far = ((b.x - p.x) ** 2 + (b.y - p.y) ** 2) ** 0.5
        chk("둑까지 걸어간다", walk_pets(root, ov, app, lambda: fz._hold is not None and fz._hold.arrived),
            (b.x, b.y, far))
        h = fz._hold
        bx, foot, hw, _tall = FI.body_of(b)
        chk("  가까운 쪽(오른쪽) 둑에 서서 물(왼쪽)을 본다", h.side == "R" and b.facing == sprites.LEFT,
            (h.side, b.facing))
        water_r = p.x + ART.WATER[2] * ART.SCALE
        bob = (p.x + ART.bob_point()[0], p.y + ART.bob_point()[1])
        chk("  물 · 찌를 덮지 않는다 (몸 앞이 물가 밖 · 도트 창이 찌를 안 덮는다)", b.x + bx - hw >= water_r
            and not (b.x <= bob[0] <= b.x + b.fw and b.y <= bob[1] <= b.y + b.fh),
            ((b.x, b.y, b.fw, b.fh), water_r, bob))
        chk("  발은 둑 줄 (연못 위에서 STAND_Y 칸)", abs(b.y + foot - (p.y + ART.STAND_Y * ART.SCALE)) <= 1,
            (b.y + foot, p.y))
        chk("  다 오면 연못이 그 손에서 낚싯대를 그린다 (쥔 그림)", isinstance(p.state, tuple)
            and p.state[:2] == ("cast", "R") and p.state[1:] == fz._grip(), p.state)
        at = (b.x, b.y, b.facing)
        walk_pets(root, ov, app, lambda: False, steps=60)
        chk("  쥔 동안은 돌아다니지 않는다 · 잠들지 않는다", (b.x, b.y, b.facing) == at and b.calm_ms == 0
            and not b.sleeping, ((b.x, b.y, b.facing), at))
        put(app, card("bite", nibbleLeft=2.0, strikeLeft=6.0))
        chk("  콕콕 동안도 쥔다 (콕콕 그림)", fz.holder() is b and isinstance(p.state, tuple) and p.state[0] == "nibble",
            p.state)
        fz.place_at(b.x + bx + 200, p.y + p.fh // 2)    # 연못을 쥔 포켓몬 오른쪽으로 - 이제 왼쪽 둑이 가깝다
        chk("연못을 옮기면 새 둑으로 따라간다 (오는 동안은 둑에 선 낚싯대)", fz.holder() is b
            and walk_pets(root, ov, app, lambda: not fz._hold.arrived, steps=3)
            and not isinstance(p.state, tuple), p.state)
        chk("  다시 와서 쥔다", walk_pets(root, ov, app, lambda: fz._hold.arrived and isinstance(p.state, tuple)),
            (b.x, b.y, p.x, p.y))
        bx, foot, hw, _tall = FI.body_of(b)
        water_l = p.x + ART.WATER[0] * ART.SCALE
        bob = (p.x + ART.bob_point()[0], p.y + ART.bob_point()[1])
        chk("  이번엔 왼쪽 둑에서 오른쪽(물)을 본다 · 물 · 찌를 안 덮는다", fz._hold.side == "L"
            and b.facing == sprites.RIGHT and p.state[1] == "L" and b.x + bx + hw <= water_l
            and not (b.x <= bob[0] <= b.x + b.fw and b.y <= bob[1] <= b.y + b.fh),
            (fz._hold.side, b.facing, p.state, (b.x, b.fw), water_l))

        print("=== 12. 줄이 끝나면 놓아준다 ===")

        def released(why):
            chk("  %s → 놓아준다 (몰기 없음 · 쥔 그림 아님)" % why, fz.holder() is None and b.drive is None
                and not isinstance(p.state, tuple), (fz.holder(), b.drive, p.state))

        def hold_again():
            put(app, card("cast"))
            return walk_pets(root, ov, app, lambda: fz._hold is not None and fz._hold.arrived)

        # 낚임
        put(app, card("bite", nibbleLeft=0.0, strikeLeft=6.0))
        app.api.hooks.append(hooked(911, perfect=False))
        press(root, p.label)
        pump(root, lambda: fz.phase == "hooked", 3)
        released("낚였다 (hooked)")
        chk("    다시 스스로 돌아다닌다 (state idle · 타이머)", b.state == "idle" and b.timer > 0, (b.state, b.timer))
        pump(root, lambda: "hop" not in fz._jobs, 3)
        app.wild.clear()
        put(app, card("idle"))
        settle(root, 0.2)
        # 놓침 (쭉이 지나 late)
        chk("  (다시 쥔다)", hold_again())
        put(app, card("bite", nibbleLeft=0.0, strikeLeft=0.2))
        app.api.card = card("idle")                 # 여유 뒤 서버 (놓침 확인이 와도 다시 입질을 걸지 않게)
        pump(root, lambda: fz.phase in ("late", "idle"), 3)
        released("놓쳤다 (쭉이 지났다)")
        pump(root, lambda: fz.phase == "idle", 3)
        # 헛챔질
        hold_again()
        put(app, card("bite", nibbleLeft=2.0, strikeLeft=6.0))
        app.api.hooks.append({"result": "spooked", "card": card("idle")})
        press(root, p.label)
        pump(root, lambda: fz.phase == "idle", 3)
        released("너무 일찍 당겼다")
        # 줄 거두기 (메뉴)
        hold_again()
        fz.reel()
        pump(root, lambda: fz.phase == "idle", 3)
        released("줄 거두기")
        # 연못을 숨김 (줄도 거둔다)
        hold_again()
        app.set_show_pond(False)
        pump(root, lambda: fz.phase == "idle", 3)
        chk("  연못을 숨기면 → 놓아준다", fz.holder() is None and b.drive is None and fz.pond is None)
        app.set_show_pond(True)
        settle(root)
        p = fz.pond
        # 쉬는 중 (친구 집 · 집중 · 공습 - wild.stop)
        hold_again()
        n_reel = app.api.n("reel")
        app.wild.stop()
        chk("  쉬면(wild.stop - 친구 집 · 집중 …) → 놓아준다 · 줄은 그대로", fz.holder() is None and b.drive is None
            and fz.phase == "cast" and app.api.n("reel") == n_reel, (fz.holder(), fz.phase))
        app.wild.start()
        chk("    다시 열면 (줄이 아직 물에) 다시 쥐러 온다", pump(root, lambda: fz.pond is not None and fz.holder() is b))
        p = fz.pond
        app.wild.stop_polling()
        # 시즌이 닫힘
        put(app, None)
        chk("  시즌이 닫히면(카드 없음) → 놓아준다", fz.holder() is None and b.drive is None and fz.pond is None)
        put(app, card("idle"))
        settle(root)
        p = fz.pond
        # 긴급 숨기기
        hold_again()
        from poketdesktop import stealth
        real_active = stealth.active
        stealth.active = lambda: True
        try:
            fz._paint()
            released("긴급 숨기기")
        finally:
            stealth.active = real_active
        fz._paint()
        chk("    풀리면 (줄이 아직 물에) 다시 쥔다", fz.holder() is b)
        # 배틀 (몸을 배틀이 쥔다) - 끝나면 돌아온다
        b.battling = True
        fz._paint()
        chk("  배틀이 몸을 쥐면 → 놓는다 (배틀 동작을 덮지 않는다)", fz.holder() is None and b.drive is None)
        b.battling = False
        fz._paint()
        chk("    배틀이 끝나면 다시 쥐러 온다", fz.holder() is b)

        print("=== 12. 사용자 손과 싸우지 않는다 ===")
        walk_pets(root, ov, app, lambda: fz._hold.arrived)
        n_reel = app.api.n("reel")
        b.dragging = True                          # 끌어 옮기는 중 (설정 petDrag)
        fz._paint()
        b.dragging = False
        chk("끌면 → 놓는다 · 줄은 거두지 않는다 · 둑에 선 낚싯대", fz.holder() is None and b.drive is None
            and fz.phase == "cast" and app.api.n("reel") == n_reel and p.state == "cast", (fz.holder(), p.state))
        walk_pets(root, ov, app, lambda: False, steps=20)
        chk("  이번 줄은 다시 쥐러 오지 않는다", fz.holder() is None and b.drive is None)
        put(app, card("idle"))
        hold_again()
        chk("  다음 줄은 다시 쥔다", fz.holder() is b and fz._hold.arrived)
        b.x += 40                                  # 맥: '끈다' 표시 없이 몸만 옮겨졌다 (틱 사이)
        b.place()
        walk_pets(root, ov, app, lambda: False, steps=2)
        chk("  틱 사이 몸이 옮겨졌어도 → 놓는다 (옮긴 자리 그대로)", fz.holder() is None and b.drive is None
            and fz.phase == "cast", (fz.holder(), b.drive))
        put(app, card("idle"))
        hold_again()
        h_old = fz._hold
        ov.refresh_visuals()                      # 크기를 바꿨다 - 도트를 새로 만든다
        nb2 = ov.pets[2]
        nb2.mon["slot"] = 0
        ov.pets[1].mon["slot"] = 1
        fz._paint()
        chk("크기를 바꿔 도트가 새로 만들어지면 새 도트가 이어 쥔다 (옛 것은 몰기 없음)", fz.holder() is nb2
            and nb2 is not b and nb2.drive is fz._hold and h_old.pet.drive is None, (fz.holder(), nb2))
        b = nb2
        a = ov.pets[1]
        n_reel = app.api.n("reel")
        ov.sync([a.mon], {})                       # 박스로 보냈다
        fz._paint()
        chk("박스로 보내면 → 줄은 그대로 · 이번 줄은 다음 포켓몬도 안 쥔다 (둑에 선 낚싯대)", fz.holder() is None
            and a.drive is None and fz.phase == "cast" and app.api.n("reel") == n_reel and p.state == "cast",
            (fz.holder(), p.state))
        put(app, card("idle"))
        put(app, card("cast"))
        chk("  다음 줄은 남은 파티의 맨 앞이 쥔다", fz.holder() is a, fz.holder())

        print("=== 12. 1번이 못 서면 예전 그림 ===")
        put(app, card("idle"))
        ov.hidden = True                           # 배틀처럼 바탕화면 도트를 감춰 둔 동안
        put(app, card("cast"))
        chk("도트를 감춰 둔 동안 → 아무도 안 쥔다 · 둑에 선 낚싯대", fz.holder() is None and a.drive is None
            and p.state == "cast", (fz.holder(), p.state))
        ov.hidden = False
        put(app, card("idle"))
        other = object()
        a.drive = other                            # 집중하기(focus_act)가 몰고 있다
        put(app, card("cast"))
        chk("다른 것이 몰고 있으면 (집중하기) → 손대지 않는다", fz.holder() is None and a.drive is other)
        a.drive = None
        put(app, card("idle"))
        saved = ov.pets
        ov.pets = {}
        try:
            put(app, card("cast"))
            chk("바탕화면에 파티가 없으면 → 아무도 안 쥔다 · 둑에 선 낚싯대", fz.holder() is None and p.state == "cast",
                (fz.holder(), p.state))
        finally:
            ov.pets = saved
        put(app, card("idle"))

        print("=== 12. 오류가 나도 포켓몬을 붙잡지 않는다 ===")
        put(app, card("cast"))
        real_body = FI.body_of
        FI.body_of = lambda pet: 1 / 0
        try:
            a.update(33)
        finally:
            FI.body_of = real_body
        chk("몰다가 오류 → 놓아준다 · 이번 줄은 둑에 선 낚싯대", fz.holder() is None and a.drive is None
            and fz.phase == "cast", (fz.holder(), a.drive))
        put(app, card("idle"))
        put(app, card("cast"))
        chk("  다음 줄은 다시 쥔다", fz.holder() is a)
        put(app, card("idle"))
        chk("  줄이 끝나면 놓는다", fz.holder() is None and a.drive is None)
    finally:
        ov.hidden = False
        put(app, card("idle"))
        for pt in ov.pets.values():
            pt.battling = False
            if getattr(pt, "drive", None) is not None:
                pt.drive = None
        if 2 not in ov.pets:                       # 박스로 보낸 꼬부기를 되돌린다 (뒤 검사는 두 마리)
            ov.sync([pt.mon for pt in ov.pets.values()] + [mon(2, "꼬부기")], {})
        if 1 in ov.pets:
            ov.pets[1].mon["slot"] = slots[0]
        if 2 in ov.pets:
            ov.pets[2].mon["slot"] = slots[1]
        settle(root, 0.2)


# ---------------------------------------------------------------- 11. 피하기 · 정리
def avoid_part(root, ov, app):
    print("=== 11. 풀숲 · 알은 연못 자리를 피한다 ===")
    fz = app.fishing
    rect = fz.rect()
    seq = [rect[0] + 2, rect[1] + 2, AREA[0] + 400, AREA[1] + 20]
    real = wild_ui.random.randint
    wild_ui.random.randint = lambda a, b: max(a, min(b, seq.pop(0))) if seq else real(a, b)
    try:
        g = wild_ui.GrassPatch(app.wild, {"id": 1})
    finally:
        wild_ui.random.randint = real
    chk("풀숲은 연못과 안 겹친다", not overlaps((g.x, g.y, g.x + g.fw, g.y + g.fh), rect), (g.x, g.y, rect))
    g.destroy()
    path = dot_path()
    anim = sprites.load_animation(path, 40, 0.5, 4.0)
    egg = eggs_ui.EggPet(ov, {"id": 7, "kind": "legendary", "name": "알", "gotSec": 1, "needSec": 9, "leftSec": 8}, anim)
    egg.x, egg.y = rect[0] + 4, rect[1] + 4
    ov.dodge(egg)
    chk("알도 연못과 안 겹친다", not overlaps((egg.x, egg.y, egg.x + egg.fw, egg.y + egg.fh), rect), (egg.x, egg.y))
    egg.destroy()


def clean_part(root, ov, app, errors):
    print("=== 11. 정리 ===")
    fz = app.fishing
    put(app, card("bite", nibbleLeft=1.0, strikeLeft=5.0))
    p = fz.pond
    p.label.event_generate("<Enter>")
    fz.start_move()
    settle(root, 0.3)
    wins = [w for w in (p.win, fz.tip, fz.moving) if w is not None]
    ids = list(fz._jobs.values())
    chk("정리 전: 창 · 타이머가 있다", len(wins) >= 2 and ids, (len(wins), ids))
    fz.clear()
    settle(root, 0.2)
    chk("clear(): 연못 · 글 · 덮개 창이 남지 않는다", not any(w.winfo_exists() for w in wins))
    pending = str(root.tk.call("after", "info"))
    chk("  남은 after 가 없다", not fz._jobs and not any(str(i) in pending.split() for i in ids), (fz._jobs, ids))
    chk("  다시 카드가 오기 전에는 아무것도 안 띄운다", fz.pond is None and fz.phase == "off" and not fz.busy())
    fz.note(card("idle"))
    settle(root)
    chk("다시 로그인하면 다시 뜬다", fz.pond is not None)
    fz.note(None)
    settle(root)
    chk("카드가 없으면(열리기 전 · 옛 서버) 연못을 걷는다", fz.pond is None and not fz.open)
    chk("그리는 중 예외 없음", fz.errors == 0 and not errors, (fz.errors, errors[:2]))


def main():
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    errors = []

    def on_err(exc, val, tb):
        import traceback
        errors.append("".join(traceback.format_exception(exc, val, tb))[-600:])
    root.report_callback_exception = on_err
    U.init_fonts(root)
    U.apply_theme(root)
    settings = dict(config.DEFAULTS)
    settings["areaRect"] = list(AREA)
    ov = OV.Overlay(root, settings)
    ov.area = lambda: AREA
    path = dot_path()
    ov.paths[(25, False)] = path
    ov.paths[(129, False)] = path
    ov.sync([mon(1), mon(2, "꼬부기")], {})
    real_ensure, real_walk = sprite_cache.ensure, walk_cache.ensure
    sprite_cache.ensure = lambda api, num, shiny=False, back=False: path
    walk_cache.ensure = lambda *a, **k: (None, None)
    app = MiniApp(root, ov)
    app.fishing.HINT_MS = 50
    app.fishing.LATE_MS = 300            # 쭉 뒤 여유 (진짜는 5초) - 놓침을 기다리는 검사가 늘어지지 않게
    random.seed(3)
    try:
        art_part()
        pond_part(root, ov, app)
        bite_part(root, ov, app)
        late_part(root, ov, app)
        restore_part(root, ov, app)
        blocked_part(root, ov, app)
        menu_part(root, ov, app)
        move_part(root, ov, app)
        drag_part(root, ov, app)
        settings_part(root, ov, app)
        holder_part(root, ov, app)
        wiring_part()
        avoid_part(root, ov, app)
        clean_part(root, ov, app, errors)
    finally:
        sprite_cache.ensure, walk_cache.ensure = real_ensure, real_walk
        try:
            app.wild.stop()
            app.fishing.clear()
            app.airraid.clear()
        except Exception:                                   # noqa: BLE001
            pass
        settle(root, 0.2)
        root.destroy()
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
