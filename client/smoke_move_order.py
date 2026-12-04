# -*- coding: utf-8 -*-
"""기술 순서 바꾸기 (게시판 #1127 · #1132, 2.6.3) — 진짜 Tk 로 확인.

    python client/smoke_move_order.py                 # 기본 테마
    POKET_SKIN=dp python client/smoke_move_order.py   # DP (bw · pt 도 같은 길)

## 무엇을 못 박나

  1. 창: 아는 기술이 순서대로 나오고 ▲ ▼ 로 한 칸씩 옮긴다. 맨 위의 ▲ · 맨 아래의 ▼ 는 꺼져 있다.
     '저장' 은 새 순서를, 안 바꿨거나 닫으면 None 을 돌려준다.
  2. 포켓몬 관리 창: '기술 순서' 단추가 있고, 누르면 고른 순서를 서버에 보낸다. 결과 말이 남는다.
  3. 그림으로 그리는 테마(dp · bw · pt)는 기술 쪽에서 단추가 '기술 떠올리기' 왼쪽에, 겹치지 않게 놓인다.
"""
import os
import sys
import tempfile
import time

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-smoke-move-order-")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import json                                                 # noqa: E402
import tkinter as tk                                        # noqa: E402

from common import pokelogic as P                           # noqa: E402
from poketdesktop import ui_box, ui_move_order              # noqa: E402

import smoke_box_filter as SB                               # noqa: E402

OK = FAIL = 0
DEX_PATH = os.path.join(HERE, "..", "server", "data", "pokedex.json")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def settle(root, n=8):
    for _ in range(n):
        root.update()


def wait_for(root, cond, secs=5):
    end = time.time() + secs
    while time.time() < end and not cond():
        root.update()
        time.sleep(0.02)
    return cond()


MOVES = ["THUNDERSHOCK", "GROWL", "QUICKATTACK", "TAILWHIP"]


def dialog_checks(root, dex):
    print("\n=== 기술 순서 창")
    got = {}

    def act(d):
        got["names"] = [mv for mv, _u, _d in d.rows]
        got["first_up"] = d.rows[0][1].enabled
        got["last_down"] = d.rows[-1][2].enabled
        got["mid"] = (d.rows[1][1].enabled, d.rows[1][2].enabled)
        d.move(3, -1)                    # 꼬리흔들기를 한 칸 위로
        d.move(0, 1)                     # 전기쇼크를 한 칸 아래로
        got["after"] = list(d.order)
        d._ok()
    d = ui_move_order.MoveOrderAsk(root, "피카츄", MOVES, dex)
    root.after(300, lambda: act(d))
    res = d.show()
    chk("아는 기술이 순서대로 나온다", got.get("names") == MOVES, got.get("names"))
    chk("  맨 위의 ▲ 는 꺼져 있다", got.get("first_up") is False, got.get("first_up"))
    chk("  맨 아래의 ▼ 는 꺼져 있다", got.get("last_down") is False, got.get("last_down"))
    chk("  가운데는 둘 다 켜져 있다", got.get("mid") == (True, True), got.get("mid"))
    want = ["GROWL", "THUNDERSHOCK", "TAILWHIP", "QUICKATTACK"]
    chk("옮긴 대로 바뀐다", got.get("after") == want, got.get("after"))
    chk("  '저장' 은 새 순서를 돌려준다", res == want, res)

    d = ui_move_order.MoveOrderAsk(root, "피카츄", MOVES, dex)
    root.after(300, lambda: (d.move(0, 1), d.move(1, -1), d._ok()))
    chk("되돌려 놓고 저장하면 None (서버에 안 묻는다)", d.show() is None)

    d = ui_move_order.MoveOrderAsk(root, "피카츄", MOVES, dex)
    root.after(300, lambda: (d.move(0, 1), d._cancel()))
    chk("닫으면 None", d.show() is None)

    d = ui_move_order.MoveOrderAsk(root, "피카츄", MOVES, dex)
    root.after(300, lambda: (d.move(0, -1), d.move(3, 1), d._cancel()))
    chk("맨 끝에서 더 옮기면 그대로", d.show() is None and d.order == MOVES, d.order)


class Api(SB.FakeApi):
    def move_order(self, pid, moves):
        self.calls.append(("move_order", pid, list(moves)))
        m = next(x for x in self.mons if x["id"] == pid)
        if sorted(moves) != sorted(m["moves"]):
            from poketdesktop.api import ApiError
            raise ApiError("그사이 기술이 바뀌었습니다. 다시 열어 주세요.", 409)
        m["moves"] = list(moves)
        return {"ok": True, "moves": list(moves), "message": "기술 순서를 바꿨습니다."}


def box_checks(root, dex):
    skin = os.environ.get("POKET_SKIN") or "기본"
    print("\n=== 포켓몬 관리 창 (%s)" % skin)
    mon = SB.mon(dex, 25, 1, on=True)
    mon["moves"] = list(MOVES)
    mon["info"] = dex.describe(dict(mon, exp=mon["info"].get("exp", 0)))
    mon["info"]["name"] = dex.get(25)["kr"]
    mons = [mon]
    app = SB.FakeApp(root, dex, mons)
    app.api = Api(mons)
    real_ensure = ui_box.sprite_cache.ensure
    ui_box.sprite_cache.ensure = lambda api, num, shiny=False: None
    real_ask = ui_move_order.ask_move_order
    try:
        win = ui_box.BoxWindow(root, app)
        said = []
        real_say = win.say
        win.say = lambda msg, color=None: (said.append(msg or ""), real_say(msg, color))   # 테마마다 상태 줄이 다르다
        wait_for(root, lambda: getattr(win, "mons", None))
        SB.settle_rows(root, win)
        win.select(1)
        settle(root, 12)
        chk("'기술 순서' 단추가 있다", getattr(win, "btn_order", None) is not None)
        if hasattr(win, "_pick_dpage"):
            win._pick_dpage("moves")
            settle(root, 20)
            o, r = win.btn_order.box, win.btn_remember.box
            chk("  기술 쪽에 놓인다", bool(o) and bool(r), (o, r))
            if o and r:
                chk("  '기술 떠올리기' 왼쪽, 겹치지 않게", o[2] <= r[0] and o[1] == r[1], (o, r))
        asked = {}

        def fake(parent, name, moves, dex=None):
            asked.update(name=name, moves=list(moves))
            return ["TAILWHIP", "THUNDERSHOCK", "GROWL", "QUICKATTACK"]
        ui_move_order.ask_move_order = fake
        win.do_move_order()
        wait_for(root, lambda: any(c[0] == "move_order" for c in app.api.calls))
        wait_for(root, lambda: any("바꿨습니다" in t for t in said), 3)
        settle(root, 10)
        chk("창에 지금 기술을 준다", asked.get("moves") == MOVES, asked)
        chk("고른 순서를 서버에 보낸다",
            ("move_order", 1, ["TAILWHIP", "THUNDERSHOCK", "GROWL", "QUICKATTACK"]) in app.api.calls, app.api.calls)
        chk("  결과 말이 보인다", any("바꿨습니다" in t for t in said), said[-3:])

        ui_move_order.ask_move_order = lambda *a, **k: None
        app.api.calls[:] = []
        win.do_move_order()
        settle(root, 10)
        chk("닫으면 서버에 아무것도 안 보낸다", not any(c[0] == "move_order" for c in app.api.calls), app.api.calls)
        win.close()
    finally:
        ui_box.sprite_cache.ensure = real_ensure
        ui_move_order.ask_move_order = real_ask


def main():
    with open(DEX_PATH, encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    root = tk.Tk()
    root.withdraw()
    try:
        dialog_checks(root, dex)
        box_checks(root, dex)
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
    print("\n합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
