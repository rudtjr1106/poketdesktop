# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 뽑기 연출 검사 (ui_cup_draw.py).

    bash deploy/ops/quiet_tk/run.sh client/test_cup_draw.py

볼 여섯 개가 떨어진다(처음 한 번) → 볼이 승급하며 힘 모으기 → 세대 · 지방 → 타입(하나씩) → 실루엣 → 공개(S 는 갈라지고 걸어 나온다)의 차례와 길이, 누르면 다음 단계, 이어서 열기, 모두 열기, 도트 · 인터넷이
없을 때, 닫을 때 그림을 놓는지, 한 틀을 그리는 시간. 시계는 창의 t0 을 옮겨서 흐르게 한다 (기다리지 않는다).
"""
import os
import sys
import tempfile
import time

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-test-cupdraw-")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                                        # noqa: E402

import cup_fake as F                                        # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import ui_cup_draw as D                   # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def words(w, t=0.6):
    """지금 단계의 t 초 때 그림에 쓰인 글."""
    w.paint(t)
    return list(w.screen.board.said)


def opened(root, api, n=0):
    api.run(n)
    out = []
    w = D.DrawWindow(F.make_app(root, api), dict(api.d["run"]), out.append)
    F.pump(root, lambda: w.card is None or w.card["num"] in w.arts)
    return w, out


def main():
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    print("=== 순서 · 길이 ===")
    two, one = F.card(4), F.card(5)
    chk("단계의 차례 (타입이 둘이면 두 번)", [s for s, _n in D.steps_of(two)] == ["charge", "gen", "type", "type", "crack", "walk", "show"]
        and [s for s, _n in D.steps_of(F.card(3))] == ["charge", "gen", "type", "sil", "show"])
    sec = lambda c: sum(n for _s, n in D.steps_of(c))      # noqa: E731
    chk("보통 한 장은 5~7초, S 는 더 길다", 5 <= sec(F.card(0)) <= 7 and sec(F.card(3)) + 1 < sec(one), (sec(F.card(3)), sec(one)))
    chk("지방 이름 (히스이는 따로)", (D.region_of(445, 4), D.region_of(901, 8), D.region_of(1000, 9)) == ("신오", "히스이", "팔데아"))

    print("=== 한 장 ===")
    api = F.Api()
    w, out = opened(root, api)
    chk("처음 열 때만 볼 여섯 개가 떨어진다", w.stage() == "intro" and "포켓몬 뽑기" in words(w), w.stage())
    w.skip()
    seen, worst = [], 0.0
    for name, _sec in list(w.steps)[1:]:
        t = time.perf_counter()
        said = words(w)
        root.update_idletasks()
        worst = max(worst, time.perf_counter() - t)
        seen.append((w.stage(), " ".join(said)))
        if w.at < len(w.steps) - 1:
            w.skip()
    text = dict(seen)
    chk("힘을 모을 때는 아무것도 안 알려 준다", not any(x in text["charge"] for x in ("세대", "관동", "풀", "이상해꽃")), text["charge"])
    chk("세대 · 지방 다음에 타입이 하나씩", "1세대" in text["gen"] and "관동" in text["gen"] and "풀" not in text["gen"].split()
        and "독" not in seen[2][1].split() and "독" in seen[3][1].split(), seen[2:4])
    balls = [D.S.LADDER[g][-1] == g and D.S.LADDER[g].startswith("C") for g in "SABC"]
    chk("볼은 몬스터볼에서 시작해 등급의 볼까지 승급한다", all(balls), balls)
    chk("이름은 공개에서만", "이상해꽃" not in text["sil"] and "이상해꽃" in text["show"] and "B" in text["show"].split(), text["sil"])
    chk("한 장을 60ms 안에 그린다", worst < 0.060, round(worst * 1000, 1))
    F.pump(root, lambda: ("open", 1) in api.calls and w.state)
    chk("공개할 때 서버에 적는다", [c for c in api.calls if c[0] == "open"] == [("open", 1)], api.calls)
    w.skip()
    chk("다음 카드로 넘어간다", w.card["num"] == 131 and w.stage() == "charge" and len(w.done_cards) == 1, w.card)
    w.t0 -= 60
    F.pump(root, lambda: w.stage() == "gen")
    chk("가만히 두면 저절로 넘어간다", w.stage() == "gen", w.stage())
    w.close()
    chk("닫으면 탭에 상태를 넘기고 그림을 다 놓는다", len(out) == 1 and out[0]["run"]["opened"] == 1 and not w.arts
        and w.screen.photo is None and w.screen.layer is None)
    root.update()

    print("=== 이어서 · 모두 열기 ===")
    w, out = opened(root, api, 3)
    chk("세 장을 열어 뒀으면 넷째 장부터", w.card["num"] == 503 and len(w.done_cards) == 3 and "4 / 6" in words(w), words(w))
    w.open_all()
    w.open_all()
    F.pump(root, lambda: w.finished)
    chk("  다 열면 여섯 마리가 선다", len(w.faces) == 6 and "여섯 마리가 모였습니다" in words(w, 3.0), words(w, 3.0))
    chk("[모두 열기] 는 한 번에 끝나고 서버에도 6 이 적힌다", w.finished and api.calls.count(("open", 6)) == 1
        and len(w.done_cards) == 6, api.calls[-3:])
    w.skip()
    chk("  다 열고 누르면 닫힌다", not w.alive and out[-1]["run"]["opened"] == 6)
    w, out = opened(root, api, 5)
    for _ in range(9):
        w.skip()
        F.pump(root, lambda: not w._waiting, 1)
    chk("마지막 장까지 눌러서 끝낸다", (w.finished or not w.alive) and len(w.done_cards) == 6, (w.stage(), len(w.done_cards)))
    w.close()
    w, out = opened(root, api, 4)
    w.at = len(w.steps) - 2
    w.skip()
    w.open_all()
    F.pump(root, lambda: w.finished)
    chk("공개 도중에 모두 열기를 눌러도 여섯 장이다", w.finished and [c["num"] for c in w.done_cards] == [m[1] for m in F.MONS],
        [c["num"] for c in w.done_cards])
    w.close()

    print("=== 안 될 때 ===")
    bad = F.Api()
    bad.no_art = True
    D.sprite_cache.ensure, keep = (lambda *_a, **_k: None), D.sprite_cache.ensure
    w, out = opened(root, bad)
    for _ in range(len(w.steps) - 1):
        w.skip()
        w.paint(0.4)
    chk("도트를 못 받아도 이름으로 끝까지 간다", "이상해꽃" in words(w), words(w))
    real, fails = bad.cup_open, []

    def flaky(n):
        if not fails:
            fails.append(n)
            raise RuntimeError("끊김")
        return real(n)
    F.pump(root, lambda: w.state)
    w.skip()
    bad.cup_open = flaky
    for _ in range(len(w.steps) - 1):
        w.skip()
    F.pump(root, lambda: w.state is not None, 4)
    F.pump(root, lambda: w.card["num"] == 350, 3)
    chk("서버에 못 적으면 다시 적고 다음 카드로 이어 간다", fails == [2] and len(w.done_cards) == 2 and w.card["num"] == 350,
        (fails, len(w.done_cards)))
    w.close()
    scr = D.Screen(tk.Canvas(root), 1.0)
    for _ in range(10):
        scr.note(20)
    fast = scr.level
    for _ in range(40):
        scr.note(90)
    scr.show(scr.board.done())
    chk("느린 PC 에서는 작게 그려 늘린다", fast == 0 and scr.level == len(D.LEVELS) - 1 and scr.board.size[0] < 300
        and scr.photo.width() == D.W, (fast, scr.level, scr.board.size))
    scr.close()
    D.sprite_cache.ensure = keep
    F.pump(root, lambda: False, 0.2)
    chk("중간에 닫아도 오류가 없다", not w.alive)
    root.destroy()
    print("\n  합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
