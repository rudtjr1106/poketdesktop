# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 탭 · 상대 발견 카드 · 잇기 검사 (ui_cup.py).

    bash deploy/ops/quiet_tk/run.sh client/test_cup_ui.py

  탭     상태마다 맞는 단추 (뽑기 / 이어서 열기 / 상대 찾기 / 그만 찾기 / 배틀로 / 데려가기 / 다음 뽑기까지) · 끌어서 바꾼 순서
  카드   입력 포커스를 안 뺏는다 · 수락 · × 는 거절 · 시간이 지나면 닫힌다 · 긴급 숨기기 중이면 안 뜨고 바로 거절
  잇기   기간 밖이면 탭 · 트레이 · 오른쪽 클릭 줄이 없다 · 소켓이 없으면 3초마다 묻는다 · 밀기마다 할 일 · 허브 탭
  배틀   창 제목 · 결과 글이 컵의 것이고, 친구 · 독도 판은 그대로
"""
import os
import sys
import tempfile
import time
from types import SimpleNamespace

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-test-cup-")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                                        # noqa: E402

import cup_fake as F                                        # noqa: E402
from poketdesktop import tray, ui_box, ui_cup as C, ui_hub, ui_live_battle as LB   # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import visit as visit_mod                 # noqa: E402
from test_learn_dialog import texts                         # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def pure():
    print("=== 글 · 상태 ===")
    chk("끝나는 날은 그 전날로 적는다", (C.day_text("2027-01-05T00:00:00+09:00"), C.day_text("2027-01-15T00:00:00+09:00", True))
        == ("1월 5일 0시", "1월 14일"))
    chk("끝난 까닭마다 글이 다르다", len(set(C.end_text({"why": w, "wins": 4, "losses": 3}) for w in
                                       ("clear", "loss", "giveup", "over"))) == 4)
    chk("순서 옮기기", (C.moved([0, 1, 2, 3], 0, 2), C.moved([0, 1, 2, 3], 3, 0)) == ([1, 2, 0, 3], [3, 0, 1, 2]))
    chk("남은 시간", (C.left_text(3700), C.left_text(125), C.left_text(9)) == ("1시간 1분", "2분", "9초"))


def pane(root):
    print("=== 탭 ===")
    api = F.Api()
    app = F.make_app(root, api)
    app.cup = C.CupController(app)
    app.cup.note({"name": "랜덤 배틀컵", "open": True, "active": False, "wins": 0, "losses": 0, "seek": False, "found": None,
                  "claim": False})
    p = C.CupPane(app)
    F.pump(root, lambda: p.data)

    def show(**kw):
        api.d.update(kw)
        p._busy = False
        p.reload(True)
        F.pump(root, lambda: not p._busy)
        return set(p.buttons), " ".join(texts(p.win))
    b, t = show()
    chk("뽑기 전: 뽑기 단추 · 보상 넷 · 확률", b == {"포켓몬 뽑기"} and "전설의 포켓몬 알" in t and "S 132종 23%" in t
        and "575종" in t, (b, t[-300:]))
    chk("  기간", "1월 5일 0시 ~ 1월 14일" in t)
    api.run(3)
    b, t = show()
    chk("세 장만 열었으면 이어서 열기, 안 연 것은 안 보인다", b == {"이어서 열기"} and "밀로틱" in t and "대검귀" not in t, b)
    api.run(6, 5, 1)
    b, t = show()
    chk("다 열면 상대 찾기 · 포기, 기록", b == {"상대 찾기", "도전 포기"} and "5승 1패" in t and "먹다남은음식" in t, b)
    row = [r for r in p.rows]
    p._grab(row[0])
    p._drop(row[3].winfo_rooty() + 2)
    F.pump(root, lambda: ("order", [1, 2, 3, 0, 4, 5]) in api.calls and not p._busy)
    chk("끌어다 놓은 순서가 그대로 간다", ("order", [1, 2, 3, 0, 4, 5]) in api.calls, api.calls[-2:])
    p._grab(p.rows[2])
    p._drop(p.rows[2].winfo_rooty() + 2)
    chk("  제자리에 놓으면 아무것도 안 보낸다", api.calls[-1][0] == "order" and not p._busy)
    p._drag = 1
    n = p.rows[0]
    show(waiting=9)
    chk("  끄는 동안에는 줄을 다시 안 짓는다", p.rows[0] is n)
    p._drag = None
    p.seek(True)
    F.pump(root, lambda: not p._busy)
    b, t = set(p.buttons), " ".join(texts(p.win))
    chk("찾는 중: 그만 찾기 · 기다린 시간 · 3초마다 묻는다", b == {"그만 찾기"} and "기다린 시간 0:0" in t and p.poll_ms == C.WAIT_POLL_MS,
        (b, p.poll_ms))
    b, t = show(seek=None, fighting=True)
    chk("싸우는 중이면 배틀로 돌아가기", b == {"배틀로 돌아가기"}, b)
    api.run(6, 4, 3, "done", "loss")
    b, t = show(fighting=False, nextDrawIn=3700, rewards=F.rewards((3,)))
    chk("끝나면 결과 · 다음 뽑기까지 · 받은 보상", not b and "4승 3패로 도전이 끝났습니다" in t and "다음 뽑기까지 1시간" in t
        and "받음" in t, t[:200])
    ui_box.confirm = lambda *_a, **_k: True
    b, t = show(claim={"team": [F.card(i) for i in range(6)], "until": "2027-01-16T00:00:00+09:00"})
    chk("완주하면 데려가기 (못 고르는 종은 단추가 없다)", sorted(p.claim_btns) == [1, 2, 3, 4, 5] and "데려갈 수 없음" in t, p.claim_btns)
    q = C.CupPane(app)                                      # 새로 연 탭 - 같은 종 여섯을 두 곳에서 한꺼번에 부른다
    F.pump(root, lambda: len(q.photos) == 6)
    F.pump(root, lambda: False, 0.4)
    arts, stack = [], [q.body]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        if isinstance(w, tk.Label) and w.cget("image"):
            arts.append(str(w.cget("image")))
    gone = set(arts) - set(root.tk.splitlist(root.tk.call("image", "names")))
    chk("  파티와 데려가기 칸 둘 다 도트가 살아 있다", len(arts) == 12 and not gone, (len(arts), len(gone)))
    q.close()
    p.claim(4, F.card(4))
    F.pump(root, lambda: ("claim", 4) in api.calls and not p._busy)
    chk("  고르면 보내고 동기화한다", ("claim", 4) in api.calls and "sync" in app.seen, app.seen)
    root.update()
    wide = [w for w in p.body.winfo_children() if w.winfo_reqwidth() > p.cv.winfo_width() + 2]
    chk("옆으로 넘치는 칸이 없다", not wide, [(w.winfo_reqwidth(), p.cv.winfo_width()) for w in wide])
    p.close()
    chk("닫으면 그림을 다 놓는다", not p.photos)


def link(root):
    print("=== 상대 발견 카드 · 잇기 ===")
    api = F.Api()
    api.run(6, 5, 1)
    app = F.make_app(root, api)
    c = app.cup = C.CupController(app)
    chk("카드가 없으면 탭 · 트레이 줄 · 오른쪽 클릭 줄이 없다", not C.tab_on(app) and tray.cup_items(None, app) == []
        and C.menu_row(app) is None and C.open_tab(app) is None)
    me = {"name": "랜덤 배틀컵", "open": True, "active": True, "wins": 5, "losses": 1, "seek": False, "found": None, "claim": False}
    c.note(dict(me))
    chk("있으면 있다", C.tab_on(app) and len(tray.cup_items(None, app)) == 1 and "5승 1패" in C.menu_row(app)["text"])
    ui_hub.gate_tabs(app)
    chk("허브의 이벤트 묶음에 들어간다", any(t[0] == "cup" for t in ui_hub.TABS) and "cup" in ui_hub.GROUP_TABS["event"])
    c.note(None)
    ui_hub.gate_tabs(app)
    chk("  꺼지면 빠진다", not any(t[0] == "cup" for t in ui_hub.TABS))
    c.note(dict(me))

    box = tk.Toplevel(root)
    e = tk.Entry(box)
    e.pack()
    e.focus_force()
    root.update()
    before = root.focus_get()
    api.d["found"] = {"left": 20, "accepted": False, "foeWins": 5}
    c.on_push({"t": "cup", "s": "found", "left": 20})
    root.update()
    chk("찾으면 카드가 뜨고 입력 자리는 그대로다", c.card is not None and root.focus_get() is before
        and c.card.win.overrideredirect(), root.focus_get())
    t = " ".join(texts(c.card.win))
    chk("  내 기록 · 수락 · 남은 초", "5승 1패" in t and "20초" in t and c.card.note_btn is not None, t)
    card = c.card
    c.on_push({"t": "cup", "s": "found", "left": 20})
    chk("  두 번 와도 카드는 하나", c.card is card)
    card.accept()
    card.accept()
    F.pump(root, lambda: ("answer", True) in api.calls)
    root.update()
    chk("수락은 한 번만 가고 기다린다고 알린다", api.calls.count(("answer", True)) == 1 and "기다리는 중" in c.card.note_text, api.calls)
    c.on_push({"t": "cup", "s": "open", "id": 3})
    chk("판이 열리면 카드가 닫히고 배틀 창을 띄운다", c.card is None and app.seen[-1] == "live" and not c.waiting)

    api.d["found"] = {"left": 20, "accepted": False, "foeWins": 5}
    c.on_push({"t": "cup", "s": "found", "left": 20})
    c.close_card()
    F.pump(root, lambda: ("answer", False) in api.calls)
    chk("× 를 누르면 안 받는다고 알린다", api.calls.count(("answer", False)) == 1 and c.card is None)
    c.on_push({"t": "cup", "s": "found", "left": 20})
    n = len(api.calls)
    c.card.step(time.monotonic() + 23)
    F.pump(root, lambda: len(api.calls) > n)
    chk("시간이 지나면 스스로 닫히고 상태를 묻는다", c.card is None and api.calls[-1] == ("get",), api.calls[-1])
    app.stealth_on = lambda: True
    n = api.calls.count(("answer", False))
    c.on_push({"t": "cup", "s": "found", "left": 20})
    F.pump(root, lambda: api.calls.count(("answer", False)) > n)
    chk("긴급 숨기기 중이면 카드 없이 바로 안 받는다", c.card is None and api.calls.count(("answer", False)) == n + 1)
    app.stealth_on = lambda: False
    F.pump(root, lambda: False, 0.3)                        # (보낸 답이 다 돌아올 때까지)

    api.d.update(found=None, seek={"waited": 3, "max": 600})
    c.on_push({"t": "cup", "s": "back"})
    chk("상대가 안 받으면 계속 찾는다", c.waiting and c._job is not None and "찾는 중" in c.label())
    api.d["found"] = {"left": 12, "accepted": False, "foeWins": 5}
    c._keep()
    F.pump(root, lambda: c.card is not None)
    chk("소켓이 없으면 물어서 같은 카드를 띄운다", c.card is not None and "12초" in " ".join(texts(c.card.win)),
        (c.card and texts(c.card.win), c._asking, c.waiting, api.calls[-3:]))
    c.close_found()
    api.d.update(found=None, seek=None, fighting=True)
    seen = len(app.seen)
    c.ask()
    F.pump(root, lambda: len(app.seen) > seen)
    chk("  판이 열린 것도 알아챈다", app.seen[-1] == "live" and not c.waiting)
    old = app.live_battle = SimpleNamespace(_result_shown=True, close=lambda: app.seen.append("closed"))
    c.on_push({"t": "cup", "s": "open"})
    chk("지난 판의 결과 창이 남아 있으면 치우고 연다", app.seen[-2:] == ["closed", "live"] and old is not None, app.seen[-2:])
    c.set_waiting(True)
    c.on_push({"t": "cup", "s": "out", "why": "live"})
    chk("빠지면 그만 묻는다", not c.waiting and c.card is None)

    # 탭을 닫고 기다리는 사람 - 대기열에서 빠진 것을 화면으로 알아야 한다
    api.d.update(found=None, seek=None, fighting=False)
    c.set_waiting(True)
    c.on_push({"t": "cup", "s": "out", "why": "time"})
    t = " ".join(texts(c.card.win)) if c.card else ""
    chk("10분이 지나 빠지면 카드로 알리고 다시 찾을 수 있다", "10분" in t and "다시 찾기" in t and not c.waiting, t)
    n = len(api.calls)
    c.card.note_btn.command()
    F.pump(root, lambda: c.waiting)
    chk("  [다시 찾기] 를 누르면 다시 찾는다", ("seek", True) in api.calls[n:] and c.waiting and c.card is None, api.calls[n:])
    api.d["seek"] = None                                    # 서버를 새로 올려 대기열이 비었다 (밀기는 없다)
    n = len(api.calls)
    c.note(dict(me))
    F.pump(root, lambda: not c.waiting)
    F.pump(root, lambda: c.card is not None)
    chk("서버가 새로 떠 대기열이 비면 다음 동기화에서 알아채고 알린다", not c.waiting and c.card is not None and api.calls[n:] == [("get",)],
        (c.waiting, api.calls[n:]))
    n = len(api.calls)
    c.close_card()
    F.pump(root, lambda: False, 0.2)
    chk("  이 카드의 × 는 서버에 아무것도 안 보낸다", c.card is None and len(api.calls) == n, api.calls[n:])
    c.set_waiting(True)
    c.on_socket_open()
    F.pump(root, lambda: not c.waiting)
    chk("소켓이 다시 붙으면 바로 묻는다", not c.waiting and c.card is not None)
    c.close_card()
    api.d["seek"] = {"waited": 5, "max": 600}
    c.set_waiting(True)
    c.note(dict(me))                                        # 누르기 전에 만들어진 답 - 물어보니 아직 찾는 중이다
    F.pump(root, lambda: False, 0.4)
    chk("  옛 동기화 답에 속아 그만두지 않는다", c.waiting and c.card is None)
    api.d["seek"] = None
    c.set_waiting(False)
    c.on_push({"t": "cup", "s": "sync"})
    chk("판을 세면 가방 · 알을 다시 받는다", app.seen[-1] == "sync")
    for ev in ({}, {"s": None}, {"s": "모르는 것"}, None):
        c.on_push(ev)
    chk("모르는 밀기에 안 터진다", True)
    got = []
    v = SimpleNamespace(app=SimpleNamespace(on_cup_push=got.append), active=False, guest=None)
    visit_mod.Visit.on_event(v, {"t": "cup", "s": "found", "left": 20})
    chk("소켓에서 앱까지 이어져 있다 (놀러 가 있지 않아도)", got == [{"t": "cup", "s": "found", "left": 20}], got)
    c.clear()
    chk("로그아웃하면 다 치운다", c.card is None and c._job is None and not C.tab_on(app))
    box.destroy()


def battle():
    print("=== 배틀 창의 글 ===")
    chk("창 제목", (LB.KIND_TITLE.get("cup"), LB.KIND_TITLE.get("champion"), LB.KIND_TITLE.get("live"))
        == ("랜덤 배틀컵", "챔피언리그 · 독도", None))

    def lines(kind, out, reason=None, wins=6, losses=1, state="active", why=None):
        got = []
        rec = {"wins": wins, "losses": losses, "state": state, "why": why, "next": 7} if kind == "cup" else None
        w = SimpleNamespace(room={"kind": kind, "outcome": out, "reason": reason, "cup": rec}, view={"turn": 7, "foe": {"name": "지우", "left": 0},
                            "me": {"left": 2}}, zoom_use=lambda: None, hide_commands=lambda: None, say=lambda _t: None,
                            _paint_result_panel=lambda _o, _t, ls: got.extend(ls))
        LB.LiveBattleWindow._paint_result(w)
        return " ".join(got)
    a, b, c = lines("cup", "win"), lines("cup", "lose", "timeout"), lines("champion", "win")
    chk("컵 판의 결과 글", "랜덤 배틀컵" in a and "6승 1패 · 7승까지 1승" in a and "전적" not in a, a)
    chk("  시간을 넘겨 진 까닭 · 무승부", "세 번 이어서 시간을 넘겨" in b and "1패" in b and "들어가지 않습니다" in lines("cup", "draw"), b)
    chk("  마지막 판이면 도전이 끝났다고", "2승 3패로 도전이 끝났습니다" in lines("cup", "lose", None, 2, 3, "done", "loss")
        and "완주했습니다" in lines("cup", "win", None, 10, 2, "done", "clear"))
    chk("친구 · 독도 판의 글은 그대로", "실시간 배틀" in c and "전적에 남습니다" in c, c)
    balls, src = [], {"ball": 1, "ball_none": 0, "ball_out": 2}
    w = SimpleNamespace(view={"me": {"team": []}, "foe": {"team": [{"num": 3, "fainted": True}, {"hidden": True, "fainted": False}]}},
                        box={"me": {"balls": []}, "foe": {"balls": [0, 1, 2]}}, photos=src,
                        cv=SimpleNamespace(itemconfigure=lambda i, image: balls.append((i, image))))
    LB.LiveBattleWindow._balls(w)
    chk("가려진 상대도 볼로 보인다", balls == [(0, 2), (1, 1), (2, 0)], balls)


def main():
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    pure()
    battle()
    link(root)
    pane(root)
    root.destroy()
    print("\n  합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
