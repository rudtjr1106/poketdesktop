# -*- coding: utf-8 -*-
"""더블배틀 창 검사 (독도, 2026-11-25).

    python client/test_live_double_ui.py

**창을 진짜로 띄운다.** 서버는 안 띄운다 - 가짜 api 가 서버와 **같은 엔진**(common/double_battle)을 이 프로세스에서
돌리고, 응답 모양은 server/app/live.py 의 public() 과 같다.

무엇을 못 박나:
  1. 실시간 배틀 판의 형식이 double 이면 앱이 더블 창을 연다 (싱글이면 지금 창 그대로).
  2. 네 자리에 포켓몬이 서고 이름표 넷이 채워진다. 상대의 0번은 내 오른쪽에 선다.
  3. 포켓몬마다 차례로 고른다: 기술 -> (고를 대상이 둘 이상이면) 대상. **둘 다 정해야 한 번에 간다** (두 번 안 간다).
     대상이 필요 없는 기술(나 · 상대 둘 다)은 묻지 않는다. [되돌리기] 로 앞의 것을 다시 고른다.
  4. 보낸 뒤에는 '기다리는 중' 이 뜬다. 상대가 고르면 턴이 재생되고 체력이 맞는다.
  5. 교체: 나와 있지 않은 포켓몬만, 둘이 같은 포켓몬으로는 못 바꾼다.
  6. 쓰러진 자리는 그 자리마다 다음 포켓몬을 고른다. 내가 고를 것이 없으면 기다린다고 말한다.
  7. 끝나면 결과 칸이 뜨고 결과를 봤다고 서버에 알린다. 글자가 잘린 위젯이 없다.
"""
import io
import json
import os
import random
import sys
import tempfile
import time

os.environ.setdefault("POKET_HOME", os.path.join(tempfile.gettempdir(), "poket-test-live-double"))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from PIL import Image, ImageDraw                            # noqa: E402

from common import double_battle as DB                      # noqa: E402
from common import live_battle as LB                        # noqa: E402
from common import pokelogic as P                           # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import ui_live_double as DUI              # noqa: E402
from test_learn_dialog import squeezed, texts               # noqa: E402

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
    ImageDraw.Draw(im).ellipse((20, 14, 76, 90), fill=(90, 160, 230, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def mon(dex, species, moves, mid, level=50):
    m = P.make_pokemon(dex.get(species), 100, random.Random(mid), shiny_rate=10 ** 9)
    m["id"] = mid
    m["ivs"] = dict((s, 31) for s in P.STATS)
    m["evs"] = dict((s, 0) for s in P.STATS)
    m["nature"] = "HARDY"
    m["held"] = None
    m["moves"] = list(moves)
    return LB.leveled(m, level)


class FakeApi(object):
    """서버 대신. 응답 모양은 server/app/live.py 의 public() 과 같다 (fmt = double)."""

    def __init__(self, dex, a=None, b=None):
        self.dex = dex
        self.png = fake_sprite()
        self.calls = []
        self.sent = []
        self.seen = 0
        a = a or [mon(dex, "SNORLAX", ["TACKLE", "EARTHQUAKE", "PROTECT", "SWIFT"], 1),
                  mon(dex, "PIKACHU", ["THUNDERBOLT", "TACKLE"], 2),
                  mon(dex, "MILTANK", ["TACKLE"], 3), mon(dex, "BLISSEY", ["TACKLE"], 4)]
        b = b or [mon(dex, "CHARIZARD", ["TACKLE"], 5), mon(dex, "BLASTOISE", ["TACKLE"], 6),
                  mon(dex, "VENUSAUR", ["TACKLE"], 7)]
        self.lb = DB.DoubleBattle(dex, (1, "나", a), (2, "상대", b), rng=random.Random(4))
        self.events = self.lb.start()
        self.state = "fighting"
        self.auto_foe = True
        self.rev = 1
        self.steps = []               # 앱이 보내온 '보고 고른 걸음'
        self.delay = 0.0              # 고른 것의 답이 이만큼 늦게 온다 (초)
        self.ahead = 0                # 고른 것을 받을 때만 걸음이 이만큼 앞서 있다 (늦게 고른 것의 거절)

    def match(self):
        out = {"id": 1, "state": self.state, "rev": self.rev, "turn": self.lb.turn, "step": self.lb.step,
               "me": "a", "mine": True, "foeId": 2, "foeName": "상대", "level": 50, "turnSec": 45,
               "inviteSec": 180, "kind": "champion", "fmt": "double",
               "battle": self.lb.view("a"), "events": self.lb.events_for("a", self.events), "deadlineIn": 45}
        if self.state == "done":
            out["result"], out["reason"], out["outcome"] = self.lb.result, self.lb.reason, self.lb.outcome("a")
        return out

    def _advance(self):
        if self.auto_foe and self.lb.can_act("b") and self.lb.side("b").picks is None:
            self.lb.choose("b", "picks", self.lb.auto_choice("b")[1])
        if self.lb.ready():
            self.events = self.lb.resolve()
            if self.lb.over:
                self.state = "done"
        self.rev += 1

    def live(self):
        self.calls.append("live")
        return {"match": self.match(), "unseen": 0}

    def live_act2(self, picks, step=None):
        self.calls.append("act2")
        self.sent.append([dict(p) for p in picks])
        self.steps.append(step)
        if self.delay:
            time.sleep(self.delay)
        if step is not None and int(step) != self.lb.step + self.ahead:      # server/app/live.py act() 와 같다
            raise Rejected("그사이 턴이 넘어갔습니다. 다시 골라 주세요.")
        self.lb.choose("a", "picks", picks)
        self._advance()
        return self.match()

    def timeout(self):
        """제한 시간이 지났다 - 서버가 안 고른 쪽 것을 대신 골라 턴을 넘긴다 (live.tick)."""
        self.events = self.lb.resolve()
        if self.lb.over:
            self.state = "done"
        self.rev += 1

    def live_act(self, kind, move="", slot=-1, **_kw):
        self.calls.append("act:%s" % kind)
        self.lb.choose("a", kind, None)
        self._advance()
        return self.match()

    def foe_moves(self):
        """상대가 (따로) 골랐다 - 다음 폴링에 턴이 넘어온다."""
        self.lb.choose("b", "picks", self.lb.auto_choice("b")[1])
        self._advance()

    def live_seen(self):
        self.seen += 1
        return {"ok": True}

    def sprite(self, num, shiny=False, back=False):
        return self.png, ".png"


class Rejected(Exception):
    def __init__(self, message):
        Exception.__init__(self, message)
        self.message = message
        self.status = 409


class FakeApp(object):
    def __init__(self, root, api, dex):
        self.root, self.api, self.dex = root, api, dex
        self.settings = {}
        self.live_battle = None
        self.notes = []

    def notify(self, m):
        self.notes.append(m)

    def request_sync(self):
        pass


def pump(root, cond, timeout=20.0):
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


def labels(win):
    return " | ".join(texts(win.left))


def click(win, text):
    """아래 칸에서 그 글자가 든 칸을 누른다. 눌렀으면 True."""
    def walk(w):
        for c in w.winfo_children():
            yield c
            for x in walk(c):
                yield x
    for w in walk(win.left):
        try:
            t = w.cget("text")
        except tk.TclError:
            continue
        if isinstance(t, str) and text in t and w.bind("<Button-1>"):
            w.event_generate("<Button-1>", x=2, y=2)
            return True
    return False


def main():
    with open(os.path.join(DATA, "pokedex.json"), encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    errors = []
    root.report_callback_exception = lambda *a: errors.append(a)
    DUI.STEP_MS = 30
    DUI.FX_ON = False
    DUI.POLL_MS = 150

    print("=== 앱이 형식을 보고 창을 고른다 ===")
    from poketdesktop import app as APP
    api = FakeApi(dex)
    app = FakeApp(root, api, dex)
    win = APP.App.open_live_battle(app, api.match())
    chk("fmt=double 이면 더블 창", isinstance(win, DUI.DoubleBattleWindow) and app.live_battle is win, type(win))
    chk("  한 번 더 불러도 같은 창", APP.App.open_live_battle(app, api.match()) is win)

    print("=== 장면 ===")
    pump(root, lambda: not win.busy and all(win.anims.get(k) for k in DUI.KEYS), 15)
    chk("네 자리에 포켓몬이 선다", all(win.shown.get(k) for k in DUI.KEYS) and all(win.anims.get(k) for k in DUI.KEYS),
        [k for k in DUI.KEYS if not win.anims.get(k)])
    names = dict((k, win.cv.itemcget(win.box[k]["name"], "text")) for k in DUI.KEYS)
    chk("이름표 넷", names["me0"].startswith("잠만보") and names["me1"].startswith("피카츄")
        and names["foe0"].startswith("리자몽") and names["foe1"].startswith("거북왕"), names)
    x = dict((k, win.cv.coords(win.sprite[k])[0]) for k in DUI.KEYS)
    chk("상대의 0번이 내 오른쪽 · 내 0번이 왼쪽", x["foe0"] > x["foe1"] > x["me1"] > x["me0"], x)
    chk("내 체력은 숫자로, 상대는 %로", "/" in win.cv.itemcget(win.box["me0"]["hp"], "text")
        and win.cv.itemcget(win.box["foe0"]["hp"], "text") == "100%")
    root.update_idletasks()
    sq = squeezed(win.win)
    chk("눌린 위젯이 없다 (기술 칸)", not sq, sq[:3])

    print("=== 고르기 ===")
    chk("첫 포켓몬의 차례 (1/2)", "잠만보의 행동" in labels(win) and "(1/2)" in labels(win), labels(win)[:80])
    chk("  되돌릴 것이 없다 · 교체는 된다", not win.undo_btn.enabled and win.switch_btn.enabled)
    click(win, "몸통박치기")
    root.update()
    chk("'고른 하나' 기술은 대상을 묻는다 (상대 둘 · 아군)", "누구에게" in labels(win) and win.await_target is not None
        and not api.sent, labels(win)[:60])
    win.undo()
    root.update()
    chk("  [되돌리기] 로 기술을 다시 고른다", win.await_target is None and "잠만보의 행동" in labels(win))
    click(win, "몸통박치기")
    root.update()
    win._pick_move(win.await_target, "foe1")
    root.update()
    chk("하나를 정하면 다음 포켓몬의 차례 (2/2) - 아직 안 보낸다", "피카츄의 행동" in labels(win) and "(2/2)" in labels(win)
        and not api.sent and len(win.picks) == 1, labels(win)[:60])
    win.undo()
    root.update()
    chk("  [되돌리기] 로 앞 포켓몬 것을 다시 고른다", "잠만보의 행동" in labels(win) and not win.picks)
    click(win, "방어")
    root.update()
    chk("대상을 고를 것이 없는 기술(나에게 쓰는 것)은 묻지 않는다", "피카츄의 행동" in labels(win)
        and win.picks == [{"pos": 0, "kind": "move", "move": "PROTECT", "target": None}], win.picks)
    api.auto_foe = False
    click(win, "10만볼트")
    root.update()
    win._pick_move(win.await_target, "foe0")
    pump(root, lambda: bool(api.sent) and win._panel == ("sent",), 5)
    chk("둘 다 정하면 한 번에 간다", api.sent == [[{"pos": 0, "kind": "move", "move": "PROTECT", "target": None},
                                            {"pos": 1, "kind": "move", "move": "THUNDERBOLT", "target": "foe0"}]],
        api.sent)
    chk("  보낸 뒤에는 기다린다고 말한다", "기다리는 중" in labels(win) and win.sent, labels(win)[:60])
    rest(root, 0.5)
    chk("  두 번 안 간다", api.calls.count("act2") == 1, api.calls)
    hp0 = api.lb.mon("b", 0).hp
    api.foe_moves()
    pump(root, lambda: win.view.get("turn") == 1 and not win.busy, 15)
    chk("상대가 고르면 턴이 재생된다", win.view.get("turn") == 1 and api.lb.turn == 1, win.view.get("turn"))
    chk("  체력이 서버와 맞는다", all((win.shown.get(k) or {}).get("hp") == api.lb.mon("a" if k[:2] == "me" else "b",
                                                                              int(k[-1])).hp
                                for k in DUI.KEYS if win.shown.get(k)) and api.lb.mon("b", 0).hp < hp0)
    chk("  다시 내 차례 - 고르던 것은 비어 있다", "잠만보의 행동" in labels(win) and not win.picks and not win.sent)

    print("=== 교체 ===")
    api.auto_foe = True
    win.open_switch()
    root.update()
    chk("교체 칸: 나와 있지 않은 포켓몬만", "누구로 바꿀까" in labels(win) and win.switching, labels(win)[:60])
    win.do_switch(0, 2)
    root.update()
    chk("  정하면 다음 포켓몬의 차례", "피카츄의 행동" in labels(win) and win.picks == [{"pos": 0, "kind": "switch", "slot": 2}])
    win.open_switch()
    root.update()
    cells = [w for w in win.left.winfo_children()[-1].winfo_children()]
    free = [i for i, c in enumerate(cells) if str(c.cget("cursor")) == "hand2"]
    chk("  둘이 같은 포켓몬으로는 못 바꾼다 (남은 것은 3번뿐)", free == [3], free)
    win.undo()
    root.update()
    click(win, "몸통박치기")
    root.update()
    win._pick_move(win.await_target, "foe0")
    pump(root, lambda: win.view.get("turn") == 2 and not win.busy, 15)
    chk("교체가 돌았다", (win.view["me"]["active"] == [2, 1]) and win.cv.itemcget(win.box["me0"]["name"], "text").startswith("밀탱크"),
        win.view["me"]["active"])
    win.close()
    chk("닫으면 앱의 걸이가 비워진다", app.live_battle is None and not win.alive)

    print("=== 쓰러진 자리 ===")
    weak = [mon(dex, "PIDGEY", ["TACKLE"], 11, level=3), mon(dex, "RATTATA", ["TACKLE"], 12, level=3),
            mon(dex, "MILTANK", ["TACKLE"], 13), mon(dex, "BLISSEY", ["TACKLE"], 14)]
    strong = [mon(dex, "GOLEM", ["SWIFT"], 15, level=100), mon(dex, "SNORLAX", ["TACKLE"], 16, level=100)]
    api = FakeApi(dex, a=weak, b=strong)
    app = FakeApp(root, api, dex)
    win = DUI.DoubleBattleWindow(app, api.match())
    pump(root, lambda: not win.busy, 15)
    click(win, "몸통박치기")
    root.update()
    win._pick_move(win.await_target, "foe0")
    root.update()
    click(win, "몸통박치기")
    root.update()
    win._pick_move(win.await_target, "foe0")
    pump(root, lambda: win.view.get("phase") == "switch" and not win.busy, 15)
    chk("둘 다 쓰러지면 자리마다 다음을 고른다", win.view["me"]["need"] == [0, 1] and "누구를 낼까" in labels(win), labels(win)[:60])
    win.do_switch(0, 2)
    root.update()
    chk("  첫 자리를 정하면 둘째 자리를 묻는다 (아직 안 보낸다)", "누구를 낼까" in labels(win) and len(api.sent) == 1)
    win.do_switch(1, 3)
    pump(root, lambda: win.view.get("phase") == "choose" and not win.busy, 15)
    chk("  둘 다 정하면 간다", api.sent[-1] == [{"pos": 0, "kind": "switch", "slot": 2}, {"pos": 1, "kind": "switch", "slot": 3}]
        and win.view["me"]["active"] == [2, 3], api.sent[-1])
    chk("  새 포켓몬이 그 자리에 선다", win.cv.itemcget(win.box["me0"]["name"], "text").startswith("밀탱크")
        and win.cv.itemcget(win.box["me1"]["name"], "text").startswith("해피너스"))
    win.close()

    api = FakeApi(dex, a=strong, b=weak)
    app = FakeApp(root, api, dex)
    win = DUI.DoubleBattleWindow(app, api.match())
    pump(root, lambda: not win.busy, 15)
    api.auto_foe = False
    click(win, "스피드스타")
    root.update()
    chk("상대 둘 다 때리는 기술도 대상을 안 묻는다", len(win.picks) == 1 and win.await_target is None, win.picks)
    click(win, "몸통박치기")
    root.update()
    win._pick_move(win.await_target, "foe0")
    rest(root, 0.3)
    api.foe_moves()
    pump(root, lambda: win.view.get("phase") == "switch" and not win.busy, 15)
    chk("상대만 고를 차례면 기다린다고 말한다", "다음 포켓몬을 고르고 있습니다" in labels(win)
        and not win.view.get("canAct"), labels(win)[:60])
    chk("  빈 자리는 이름표가 비고 도트가 없다", win.shown.get("foe0") is None and win.shown.get("foe1") is None
        and win.cv.itemcget(win.box["foe0"]["name"], "text") == "")
    api.foe_moves()                                # 상대가 다음 둘을 냈다
    pump(root, lambda: win.view.get("phase") == "choose" and not win.busy and win.shown.get("foe0"), 15)
    chk("상대가 내보내면 다시 내 차례", "의 행동" in labels(win) and win.shown["foe0"]["name"] == "밀탱크", labels(win)[:60])

    print("=== 검토에서 나온 것 (11/25) ===")
    # (아무도 안 다치는 판으로 본다 - 누가 쓰러지면 다음 차례가 '다음 포켓몬 고르기' 가 되어 보려는 것이 가려진다)
    api2 = FakeApi(dex, a=[mon(dex, "SNORLAX", ["PROTECT", "SPLASH"], 31), mon(dex, "PIKACHU", ["SPLASH"], 32),
                           mon(dex, "MILTANK", ["SPLASH"], 33)],
                   b=[mon(dex, "CHARIZARD", ["SPLASH"], 35), mon(dex, "BLASTOISE", ["SPLASH"], 36),
                      mon(dex, "VENUSAUR", ["SPLASH"], 37)])
    app2 = FakeApp(root, api2, dex)
    w2 = DUI.DoubleBattleWindow(app2, api2.match())
    pump(root, lambda: not w2.busy, 15)
    click(w2, "방어")
    root.update()
    chk("한 마리 몫만 골라 둔다", len(w2.picks) == 1 and "(2/2)" in labels(w2), w2.picks)
    api2.timeout()                                 # 그대로 제한 시간이 지났다 - 서버가 턴을 넘겼다
    pump(root, lambda: w2.view.get("turn") == 1 and not w2.busy, 15)
    chk("서버가 턴을 넘기면 고르다 만 것은 버린다 (다음 턴에 섞여 나가지 않는다)", w2.picks == []
        and w2.await_target is None and "(1/2)" in labels(w2) and not api2.sent, (w2.picks, labels(w2)[:40]))
    click(w2, "방어")
    root.update()
    api2.auto_foe = False
    click(w2, "튀어오르기")
    pump(root, lambda: bool(api2.sent) and w2._panel == ("sent",), 5)
    chk("보낼 때 보고 고른 걸음을 같이 보낸다", api2.steps == [api2.lb.step] and len(api2.sent[-1]) == 2, api2.steps)
    api2.foe_moves()
    pump(root, lambda: w2.view.get("turn") == 2 and not w2.busy, 15)

    # 답이 늦게 오는 동안 폴링이 돈다 - 고르는 칸이 다시 열리면 두 번 보내게 된다
    api2.delay = 0.9
    n0 = api2.calls.count("act2")
    polls0 = api2.calls.count("live")
    click(w2, "방어")
    root.update()
    click(w2, "튀어오르기")
    seen = []
    end = time.time() + 0.75
    while time.time() < end:
        root.update()
        seen.append(("의 행동" in labels(w2), w2.sent))
        time.sleep(0.01)
    chk("답을 기다리는 동안 폴링이 돌아도 고르는 칸이 다시 열리지 않는다", api2.calls.count("live") - polls0 >= 2
        and not any(opened for opened, _s in seen) and all(sent for _o, sent in seen),
        (api2.calls.count("live") - polls0, [x for x in seen if x[0] or not x[1]][:2]))
    pump(root, lambda: not getattr(w2, "_sending", False), 5)
    chk("  한 번만 간다", api2.calls.count("act2") == n0 + 1, api2.calls.count("act2") - n0)
    api2.delay = 0.0
    api2.foe_moves()
    pump(root, lambda: w2.view.get("turn") == 3 and not w2.busy, 15)

    # 지난 걸음을 보고 고른 것을 서버가 안 받았다 - 까닭을 띄우고 다시 고르게 한다
    click(w2, "방어")
    root.update()
    # (그사이 서버의 걸음이 넘어갔다. 걸음 자체를 올리면 폴링이 그 턴을 받아 와 까닭 위에 새 턴 글을 띄운다 - 거절과 폴링의 답이
    #  한꺼번에 오는 윈도우 CI 에서 이 검사가 늘 떨어졌다. 여기서는 거절만 본다)
    api2.ahead = 1
    click(w2, "튀어오르기")
    pump(root, lambda: "넘어갔습니다" in w2.msg.cget("text"), 5)
    chk("서버가 안 받으면 까닭을 띄우고 다시 고르게 한다", "넘어갔습니다" in w2.msg.cget("text") and not w2.sent
        and w2.picks == [] and "(1/2)" in labels(w2), (w2.msg.cget("text"), w2.sent))
    api2.ahead = 0
    w2.close()

    zteam = [mon(dex, "GARCHOMP", ["EARTHQUAKE", "TACKLE"], 21), mon(dex, "SNORLAX", ["TACKLE"], 22)]
    zteam[0]["held"] = "GROUNDIUMZ"
    api3 = FakeApi(dex, a=zteam)
    api3.lb.zring["me"] = True
    app3 = FakeApp(root, api3, dex)
    w3 = DUI.DoubleBattleWindow(app3, api3.match())
    pump(root, lambda: not w3.busy, 15)
    click(w3, "지진")
    root.update()
    chk("지진은 대상을 안 묻는다 (나 빼고 전부)", w3.await_target is None and len(w3.picks) == 1, w3.picks)
    w3.undo()
    root.update()
    w3._toggle("z")
    root.update()
    zname = next(z["name"] for z in w3._current()["zMoves"])
    chk("Z기술을 켜면 Z기술 이름으로 보인다", zname in labels(w3) and "● Z기술" in labels(w3), labels(w3)[:80])
    click(w3, zname)
    root.update()
    chk("Z기술로 쓰면 대상을 묻는다 (고른 하나만 때린다)", w3.await_target is not None and "누구에게" in labels(w3)
        and w3.await_target.get("targets") == ["foe0", "foe1", "ally"], w3.await_target and w3.await_target.get("targets"))
    w3._pick_move(w3.await_target, "foe1")
    root.update()
    chk("  고른 것에 Z 와 대상이 실린다", w3.picks == [{"pos": 0, "kind": "move", "move": "EARTHQUAKE", "target": "foe1",
                                                "z": True}], w3.picks)
    click(w3, "몸통박치기")
    root.update()
    w3._pick_move(w3.await_target, "foe0")
    pump(root, lambda: w3.view.get("turn") == 1 and not w3.busy, 15)
    chk("  서버가 받아서 Z기술이 한 상대에게만 나간다", w3.view["gimmick"]["zUsed"] is True
        and api3.lb.mon("a", 1).hp == api3.lb.mon("a", 1).maxhp - sum(
            e.get("damage", 0) for e in api3.events if e.get("t") == "hit" and e.get("to") == "a1" and e.get("at") != "a0"),
        w3.view["gimmick"])
    chk("  내 아군은 Z기술에 안 맞았다", not any(e.get("t") == "hit" and e.get("at") == "a0" and e.get("to") == "a1"
                                    for e in api3.events))
    w3.close()

    print("=== 끝 ===")
    api.auto_foe = True
    for _ in range(40):
        if api.state == "done":
            break
        if win.view.get("canAct") and not win.busy and not win.sent:
            act = win._current()
            if act is None:
                rest(root, 0.05)
                continue
            m = act["moves"][0]
            win._pick_move(m, (m.get("targets") or [None])[0] if m.get("aim") == "one" else None)
        pump(root, lambda: not win.busy and (api.state == "done" or (win.view.get("canAct") and not win.sent)), 15)
    pump(root, lambda: win._result_shown, 15)
    chk("끝나면 결과 칸이 뜬다", win._result_shown and "승리" in labels(win), labels(win)[:60])
    pump(root, lambda: api.seen >= 1, 5)
    chk("  결과를 봤다고 서버에 알린다 (한 번)", api.seen == 1, api.seen)
    root.update_idletasks()
    sq = squeezed(win.win)
    chk("  눌린 위젯이 없다 (결과 칸)", not sq, sq[:3])
    win.close()
    chk("오류 없이 돌았다", not errors, errors[:1])

    print("\n%d OK, %d FAIL" % (OK, FAIL))
    root.destroy()
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
