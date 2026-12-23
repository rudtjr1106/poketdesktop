# -*- coding: utf-8 -*-
"""실시간 배틀 창 검사.

    python client/test_live_ui.py

**창을 진짜로 띄운다.** 화면이 있어야 돌아간다(CI 의 맥·윈도우 잡).
서버는 안 띄운다 - 가짜 api 가 서버와 **같은 엔진**(common/live_battle)을
이 프로세스에서 돌리고, 응답 모양은 server/app/live.py 의 public() 과 같다.

## 무엇을 못 박나

  1. 창이 화면(독·작업표시줄을 뺀 자리) 안에 들어온다. 좁은 화면도.
  2. 눌린 위젯이 없다 - 글자가 잘리면 안 된다.
  3. 기술을 누르면 서버로 가고 **두 번 안 간다**.
  4. 보낸 뒤에는 '상대를 기다리는 중' 이 뜨고 기술 칸이 사라진다.
  5. **교체 단계에서는 고를 쪽만 고른다.** 상대 차례면 기다린다고 말한다.
  6. 끝나면 결과 칸이 뜨고 결과를 봤다고 서버에 알린다.
"""
import io
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("POKET_HOME", os.path.join(tempfile.gettempdir(), "poket-test-live"))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import random                                               # noqa: E402
import tkinter as tk                                        # noqa: E402

from PIL import Image, ImageDraw                            # noqa: E402

from common import live_battle as LB                        # noqa: E402
from common import pokelogic as P                           # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import ui_live_battle as LUI              # noqa: E402
from test_learn_dialog import squeezed, texts               # noqa: E402

# 기술 설명 중 가장 긴 것(68자). 안내 칸이 이만큼은 담아야 한다.
LONGEST_DESC = ("상대의 지닌 물건을 탁 쳐서 떨어뜨려 배틀이 끝날 때까지 사용할 수 "
                "없게 한다. 물건을 가진 상대에게는 데미지를 더 준다.")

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


def mon(dex, species, moves, mid):
    m = P.make_pokemon(dex.get(species), 50, random.Random(mid), shiny_rate=10 ** 9)
    m["id"] = mid
    m["ivs"] = dict((s, 31) for s in P.STATS)
    m["evs"] = dict((s, 0) for s in P.STATS)
    m["nature"] = "HARDY"
    m["held"] = None
    m["moves"] = list(moves)
    return m


class FakeApi(object):
    """서버 대신. 응답 모양은 server/app/live.py 의 public() 과 같다."""

    def __init__(self, dex):
        self.dex = dex
        self.png = fake_sprite()
        self.calls = []
        self.seen = 0
        a = [mon(dex, "SNORLAX", ["TACKLE", "BODYSLAM", "REST", "YAWN"], 1),
             mon(dex, "PIKACHU", ["THUNDERBOLT"], 2)]
        b = [mon(dex, "CHARIZARD", ["FLAMETHROWER", "SLASH"], 3),
             mon(dex, "BLASTOISE", ["SURF"], 4)]
        self.lb = LB.LiveBattle(dex, (1, "나", a), (2, "상대", b),
                                rng=random.Random(4))
        self.events = self.lb.start()
        self.turn = 0
        self.state = "fighting"
        self.auto_foe = True          # 상대가 알아서 고른다

    def match(self):
        # server/app/live.py public() 과 같은 모양이어야 한다. step 은 교체처럼
        # 턴이 안 오르는 진행까지 세므로 화면이 이걸 보고 다시 그린다.
        out = {"id": 1, "state": self.state, "rev": self._rev_now(), "turn": self.turn,
               "step": self.lb.step,
               "me": "a", "mine": True, "foeId": 2, "foeName": "상대",
               "level": 50, "turnSec": 30, "inviteSec": 180,
               "battle": self.lb.view("a"),
               "events": self.lb.events_for("a", self.events),
               "deadlineIn": 30}
        if self.state == "done":
            out["result"] = self.lb.result
            out["reason"] = self.lb.reason
            out["outcome"] = self.lb.outcome("a")
        return out

    def _rev_now(self):
        """서버의 rev 처럼 **상태가 바뀔 때마다 오른다.** 늘 1 이면 화면이
        옛 응답을 가려낼 수 없다 (검사가 엔진을 직접 바꾸므로 상태로 잰다)."""
        cur = json.dumps([self.state, self.lb.dump(), len(self.events)],
                         sort_keys=True, default=str)
        if cur != getattr(self, "_rev_key", None):
            self._rev_key = cur
            self._rev = getattr(self, "_rev", 0) + 1
        return self._rev

    def live(self):
        self.calls.append("live")
        return {"match": self.match(), "unseen": 0}

    def live_act(self, kind, move="", slot=-1, mega=False):
        self.calls.append("act:%s" % (move or slot or kind))
        value = move if kind == "move" else (slot if kind == "switch" else None)
        self.lb.choose("a", kind, value, mega=mega)
        if self.auto_foe and self.lb.can_act("b"):
            self.lb.choose("b", *self.lb.auto_choice("b"))
        if self.lb.ready():
            self.events = self.lb.resolve()
            self.turn = self.lb.turn
            if self.lb.over:
                self.state = "done"
        return self.match()

    def live_seen(self):
        self.seen += 1
        return {"ok": True}

    def sprite(self, num, shiny=False):
        return self.png, ".png"


class FakeApp(object):
    def __init__(self, root, api, dex):
        self.root = root
        self.api = api
        self.dex = dex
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


def rest(root, sec=0.35):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def inside(cv, item):
    bb = cv.bbox(item)
    return bb is not None and bb[0] >= -1 and bb[2] <= cv.winfo_width() + 1, bb


def main():
    with open(os.path.join(DATA, "pokedex.json"), encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))

    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    errors = []

    def on_err(exc, val, tb):
        import traceback
        errors.append("".join(traceback.format_exception(exc, val, tb))[-300:])
    root.report_callback_exception = on_err
    print("글꼴 %s / 본문 %dpt / 화면 %dx%d"
          % (U.FAMILY, U.FONT[1], root.winfo_screenwidth(), root.winfo_screenheight()))

    print("=== 창 ===")
    api = FakeApi(dex)
    app = FakeApp(root, api, dex)
    w = LUI.LiveBattleWindow(app, api.match())
    from poketdesktop import enter_fx as EF
    dark = [i for i in w.cv.find_all() if w.cv.type(i) == "rectangle" and w.cv.itemcget(i, "fill") == EF.BLACK]
    covered = sum((c[2] - c[0]) * (c[3] - c[1]) for c in (w.cv.coords(i) for i in dark
                                                          if w.cv.itemcget(i, "state") != "hidden"))
    chk("창이 불쑥 뜨지 않는다 (1.10.3): 비치는 데서 시작하고, 장면은 검은 띠로 덮여 있다",
        float(w.win.attributes("-alpha")) < 0.5 and len(dark) == EF.ROWS and covered >= w.sw * w.sh * 0.99,
        (w.win.attributes("-alpha"), len(dark), covered, w.sw * w.sh))
    pump(root, lambda: not w.busy, timeout=25)
    rest(root, 0.4)
    chk("  곧 또렷해지고 띠가 걷힌다 (띠는 지운다)", float(w.win.attributes("-alpha")) == 1.0
        and not [i for i in w.cv.find_all() if w.cv.type(i) == "rectangle" and w.cv.itemcget(i, "fill") == EF.BLACK
                 and i in dark], w.win.attributes("-alpha"))
    w.win.update_idletasks()
    sw_, sh_ = root.winfo_screenwidth(), root.winfo_screenheight()
    try:
        ax1, ay1, ax2, ay2 = PLAT.work_area(sw_, sh_)
    except Exception:                                       # noqa: BLE001
        ax1, ay1, ax2, ay2 = 0, 0, sw_, sh_
    chk("창이 화면 안에 들어온다",
        w.win.winfo_width() <= (ax2 - ax1)
        and w.win.winfo_height() <= (ay2 - ay1) + 44,
        (w.win.winfo_width(), w.win.winfo_height()))
    for who in ("me", "foe"):
        ok, bb = inside(w.cv, w.box[who]["name"])
        chk("%s 이름표가 캔버스 안" % who, ok, bb)
    chk("상대 이름이 보인다", "상대" in w.cv.itemcget(w.box["foe"]["who"], "text"),
        w.cv.itemcget(w.box["foe"]["who"], "text"))
    chk("내 쪽은 '나'", "나" in w.cv.itemcget(w.box["me"]["who"], "text"))
    t = " ".join(texts(w.win))
    chk("기술 칸이 뜬다", "PP" in t, t[:150])
    chk("남은 시간이 뜬다", "초" in w.timer.cget("text"), w.timer.cget("text"))
    chk("몇 대 몇인지 뜬다", ":" in w.turn_lbl.cget("text"), w.turn_lbl.cget("text"))
    bad = squeezed(w.win)
    chk("눌린 위젯 없음", not bad, bad[:3])

    # 안내 칸은 기술에 마우스를 올리면 **기술 설명**으로 바뀐다. 기본 안내만
    # 재면 짧아서 늘 통과하지만, 실제로 거기 들어가는 가장 긴 글은 훨씬 길다.
    # 칸 폭이 좁은 윈도우에서는 줄 수가 늘어 눌린다 - 그래서 여기서 잰다.
    keep = w.hint.cget("text")
    w.hint.configure(text=LONGEST_DESC)
    w.win.update_idletasks()
    need, got = w.hint.winfo_reqheight(), w.hint.winfo_height()
    chk("가장 긴 기술 설명도 안 눌린다", need <= got, (need, got))
    w.hint.configure(text=keep)
    w.win.update_idletasks()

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

    print("=== 고르고 보내기 ===")
    before = len([c for c in api.calls if c.startswith("act")])
    w.use_move("TACKLE")
    w.use_move("TACKLE")
    pump(root, lambda: len([c for c in api.calls if c.startswith("act")]) > before,
         timeout=15)
    rest(root, 0.3)
    chk("한 번만 보낸다",
        len([c for c in api.calls if c.startswith("act")]) == before + 1, api.calls)
    pump(root, lambda: not w.busy, timeout=30)
    rest(root, 0.4)
    chk("턴이 올라간다", w.view["turn"] >= 1, w.view["turn"])

    print("=== 상대를 기다릴 때 ===")
    api.auto_foe = False
    w.sent = False
    w.use_move("TACKLE")
    pump(root, lambda: not w.busy and w.sent, timeout=20)
    rest(root, 0.4)
    t = " ".join(texts(w.win))
    chk("기다린다고 말한다", "기다리는 중" in t, t[:200])
    chk("기술 칸은 사라진다", "PP" not in t, t[:200])
    chk("상대 이름표에 '고름' 이 안 뜬다 (아직)",
        "고름" not in w.cv.itemcget(w.box["foe"]["who"], "text"))
    bad = squeezed(w.win)
    chk("눌린 위젯 없음", not bad, bad[:3])
    # 상대가 고르면 턴이 돈다
    api.lb.choose("b", *api.lb.auto_choice("b"))
    api.events = api.lb.resolve()
    api.turn = api.lb.turn
    if api.lb.over:
        api.state = "done"
    pump(root, lambda: w.view.get("turn") == api.turn or w.busy, timeout=20)
    pump(root, lambda: not w.busy, timeout=30)
    rest(root, 0.4)
    chk("상대가 고르면 이어진다", w.view["turn"] == api.turn, (w.view["turn"], api.turn))
    api.auto_foe = True

    print("=== 교체 단계 ===")
    # 내 포켓몬을 쓰러뜨려 교체 차례로 만든다
    api.lb.a.mon.hp = 0
    api.lb.a.mon.ab["fainted"] = True
    api.lb._settle([])
    api.events = []
    w.sync(api.match())
    w.show_commands()
    rest(root, 0.3)
    t = " ".join(texts(w.win))
    chk("다음 포켓몬을 고르라고 한다", "다음 포켓몬" in t, t[:200])
    chk("기술 칸은 없다", "PP" not in t, t[:200])
    bad = squeezed(w.win)
    chk("눌린 위젯 없음", not bad, bad[:3])
    w.sent = False
    w.do_switch(1)
    pump(root, lambda: not w.busy and not w.view.get("phase") == "switch", timeout=20)
    rest(root, 0.4)
    chk("바뀐다", api.lb.a.slot == 1, api.lb.a.slot)

    print("=== 상대가 고르는 중일 때 ===")
    api.lb.b.mon.hp = 0
    api.lb.b.mon.ab["fainted"] = True
    api.lb._settle([])
    api.events = []
    w.sync(api.match())
    w.show_commands()
    rest(root, 0.3)
    t = " ".join(texts(w.win))
    chk("상대가 고르고 있다고 말한다", "고르고 있습니다" in t, t[:200])
    chk("내가 누를 것은 없다", "PP" not in t and "다음 포켓몬을 고르세요" not in t,
        t[:200])
    # **상대가 다 골라서 나온 뒤에는 내 화면이 따라와야 한다.**
    # 교체는 turn 을 안 올린다(_do_switches). 화면이 turn 만 보고 있으면
    # 여기서 아무 일도 안 일어나, "고르고 있습니다" 를 띄운 채 제한 시간
    # 30초를 다 기다리게 된다 - 실제로 그랬다. 폴링이 step 을 보고
    # 따라잡는지 여기서 본다.
    api.lb.choose("b", "switch", 1)
    api.events = api.lb.resolve()
    caught = pump(root, lambda: not w.busy and "PP" in " ".join(texts(w.win)),
                  timeout=15)
    rest(root, 0.3)
    t = " ".join(texts(w.win))
    chk("상대가 골라 나오면 기다리지 않고 따라온다", caught, t[:200])
    chk("'고르고 있습니다' 가 남아 있지 않다", "고르고 있습니다" not in t, t[:200])

    print("=== 끝 ===")
    # 상대를 전멸시킨다
    for f in api.lb.b.team:
        f.hp = 0
    api.lb._settle([])
    api.state = "done"
    api.turn = api.lb.turn
    api.events = [{"t": "over", "result": "a", "text": "이겼다!"}]
    pump(root, lambda: w._result_shown, timeout=30)
    rest(root, 0.5)
    t = " ".join(texts(w.win))
    chk("결과 칸이 뜬다", "승리" in t or "패배" in t or "무승부" in t, t[:200])
    chk("상금·점수가 없다고 알린다", "상금" in t, t[:250])
    chk("결과를 봤다고 알린다", api.seen >= 1, api.seen)
    bad = squeezed(w.win)
    chk("결과 칸에 눌린 위젯 없음", not bad, bad[:3])
    w.close()
    chk("창이 닫힌다", not w.alive)

    print("=== 기권: 상대가 교체를 고르는 중에도 (1.9.2) ===")
    # 제보: 기권을 눌러도 창이 안 꺼지고, 껐다 켜도 다시 떴다. 상대가 다음
    # 포켓몬을 고르는 동안은 내가 '고를 차례' 가 아니라서 서버가 기권까지
    # 거절했다 - 판이 안 끝나니 창을 닫아도 확인(check_live)이 다시 열었다.
    from poketdesktop import ui_box
    api3 = FakeApi(dex)
    app3 = FakeApp(root, api3, dex)
    w3 = LUI.LiveBattleWindow(app3, api3.match())
    pump(root, lambda: not w3.busy, timeout=25)
    api3.auto_foe = False             # 상대는 고르지 않고 있다
    api3.lb.b.mon.hp = 0
    api3.lb.b.mon.ab["fainted"] = True
    api3.lb._settle([])
    api3.events = []
    w3.sync(api3.match())
    w3.show_commands()
    rest(root, 0.3)
    chk("상대가 고르는 중이라 내 차례가 아니다",
        not api3.lb.can_act("a") and api3.lb.can_act("b"),
        (api3.lb.can_act("a"), api3.lb.can_act("b")))
    keep_confirm = ui_box.confirm
    ui_box.confirm = lambda *a, **k: True
    try:
        w3.forfeit()
    finally:
        ui_box.confirm = keep_confirm
    gone = pump(root, lambda: not w3.alive, timeout=15)
    chk("기권이 서버에 받아들여진다", any(c.startswith("act:") for c in api3.calls)
        and api3.state == "done" and api3.lb.reason == "forfeit",
        (api3.calls[-3:], api3.state, api3.lb.reason))
    chk("졌다고 기록된다", api3.lb.outcome("a") == "lose", api3.lb.outcome("a"))
    chk("결과를 봤다고 먼저 알린다 (안 그러면 확인이 창을 다시 연다)",
        api3.seen == 1, api3.seen)
    chk("'닫기' 를 누르지 않아도 창이 닫힌다", gone and not w3.alive, w3.alive)
    chk("결과 칸을 따로 그리지 않았다", w3._result_shown and not errors, errors[:1])

    print("=== 이미 끝난 판을 다시 열면 (게시판 #822) ===")
    # 제보 (11/23 나루디루): 친선전 중 창을 닫아 둔 사이 상대가 기권했다. 확인(check_live)이 '안 본 결과' 로 창을
    # 다시 열었는데, 끝난 판을 처음부터 여는 길은 결과 칸 대신 명령 칸('상대를 기다리는 중입니다' · 기권)을 그렸고
    # 봤다고 알리지도 않았다 - 폴링도 view.over 가 이미 참이라 결과를 안 틀었다. 서버에는 끝내 '안 봄' 으로 남아
    # 무엇을 누를 때마다(어느 PC 에서든) 같은 창이 다시 떴다.
    api6 = FakeApi(dex)
    api6.live_act("move", "TACKLE")                # 한 턴 지나 있다 (처음 여는 판이 아니다 - step > 0)
    ev6 = []
    api6.lb._give_up("b", ev6)                     # 창이 닫혀 있는 동안 상대가 기권
    api6.state, api6.events = "done", ev6
    chk("(준비) 끝난 판 · 이겼다 · 한 턴 이상 지났다",
        api6.match()["outcome"] == "win" and api6.lb.reason == "forfeit" and api6.lb.step > 0,
        (api6.match().get("outcome"), api6.lb.reason, api6.lb.step))
    w6 = LUI.LiveBattleWindow(FakeApp(root, api6, dex), api6.match())
    shown = pump(root, lambda: w6._result_shown and api6.seen >= 1, timeout=15)
    rest(root, 0.4)
    t = " ".join(texts(w6.win))
    chk("결과 칸이 뜬다 (승리)", shown and "승리" in t, t[:200])
    chk("  '상대를 기다리는 중' 명령 칸이 아니다", "기다리는 중" not in t and "PP" not in t, t[:200])
    chk("  결과를 봤다고 서버에 알린다 (다시 안 뜨게)", api6.seen == 1, api6.seen)
    rest(root, 2.0)                                # 폴링이 몇 번 돌아도
    t = " ".join(texts(w6.win))
    chk("  폴링이 돌아도 결과 칸 그대로 · 한 번만 알린다", "승리" in t and "기다리는 중" not in t and api6.seen == 1,
        (api6.seen, t[:120]))
    w6.close()
    chk("  '닫기' 로 닫힌다", not w6.alive)

    print("=== 관전 N명 (친선전) ===")
    api4 = FakeApi(dex)
    app4 = FakeApp(root, api4, dex)
    w4 = LUI.LiveBattleWindow(app4, dict(api4.match(), watchers=1))
    pump(root, lambda: not w4.busy, timeout=25)
    rest(root, 0.3)

    def badge(w_):
        return [w_.cv.itemcget(i, "text") for i in w_.cv.find_withtag("watchers") if w_.cv.type(i) == "text"]
    chk("길드원끼리의 판이면 장면 오른쪽 위에 '관전 1명'", badge(w4) == ["관전 1명"], badge(w4))
    w4.set_watchers(w4.room["id"], 4)
    chk("  길드에서 밀려오면 고친다", badge(w4) == ["관전 4명"], badge(w4))
    w4.set_watchers("w%d" % w4.room["id"], 7)
    chk("  다른 판(길드전 번호)의 것은 안 바꾼다", badge(w4) == ["관전 4명"], badge(w4))
    w4.sync(dict(api4.match(), watchers=2))
    chk("  서버에 물어 받은 판에 실린 수로도 고친다", badge(w4) == ["관전 2명"], badge(w4))
    chk("  장면 안에 있다", inside(w4.cv, [i for i in w4.cv.find_withtag("watchers") if w4.cv.type(i) == "text"][0])[0])
    w4.close()

    print("=== 창 투명도와 함께 (#566) ===")
    from poketdesktop import win_alpha as WA
    look = {"winOpacity": 60}
    WA.install(root, lambda: look)
    api5 = FakeApi(dex)
    w5 = LUI.LiveBattleWindow(FakeApp(root, api5, dex), api5.match())
    # 시간에 기대지 않는다 (느린 윈도우 CI 에서 0.05초가 연출 시간을 넘길 수 있다): 떠오르는 동안 문지기가 비켜 있고,
    # 어느 순간에도 창 투명도(0.6)보다 또렷하지 않다.
    chk("떠오르는 동안에는 창 투명도가 연출을 덮지 않는다 (_own_alpha · 0.6 을 넘지 않음)",
        w5.win._own_alpha is True and not WA.eligible(w5.win)
        and float(w5.win.attributes("-alpha")) <= 0.6 + 0.01, w5.win.attributes("-alpha"))
    pump(root, lambda: not w5.busy, timeout=25)
    rest(root, 0.4)
    chk("  다 떠오르면 1.0 이 아니라 창 투명도 (60% 또렷)", round(float(w5.win.attributes("-alpha")), 2) == 0.6,
        w5.win.attributes("-alpha"))
    look["winOpacity"] = 100
    WA.apply_all(root)
    chk("  그 뒤에 손잡이를 움직이면 이 창도 따라간다", round(float(w5.win.attributes("-alpha")), 2) == 1.0,
        w5.win.attributes("-alpha"))
    w5.close()
    chk("길드원끼리가 아닌 판에는 안 적는다", not w.cv.find_withtag("watchers") if w.alive else True)

    print("=== 좁은 화면 ===")
    real_area = PLAT.work_area
    try:
        PLAT.work_area = lambda a, b: (0, 0, 1024, 677)
        api2 = FakeApi(dex)
        app2 = FakeApp(root, api2, dex)
        w2 = LUI.LiveBattleWindow(app2, api2.match())
        pump(root, lambda: not w2.busy, timeout=25)
        rest(root, 0.4)
        w2.win.update_idletasks()
        chk("좁은 화면에도 들어간다", w2.win.winfo_width() <= 1024,
            w2.win.winfo_width())
        for who in ("me", "foe"):
            chk("%s 이름표가 안에" % who, inside(w2.cv, w2.box[who]["name"])[0])
        bad = squeezed(w2.win)
        chk("눌린 위젯 없음", not bad, bad[:3])
        w2.close()
    finally:
        PLAT.work_area = real_area

    rest(root, 0.3)
    chk("콜백에서 터진 곳 없음", not errors, errors[:1])
    try:
        root.destroy()
    except tk.TclError:
        pass
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
