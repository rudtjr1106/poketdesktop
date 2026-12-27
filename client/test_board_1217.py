# -*- coding: utf-8 -*-
"""12/17 게시판 - 진짜 Tk 로 (조용한 실행기로 돌리면 창이 안 보인다).

    python client/test_board_1217.py

  1. DP 막대(skins/dp/kit.Scroll): 홈을 누르면 그 자리로 옮겨 가고 **그대로 끌린다** (예전에는 옮겨 가기만 했다)
     · 손잡이는 그려진 크기로 잡힌다 (긴 목록의 작은 손잡이 아래쪽을 눌러도 옮겨 가지 않고 잡힌다) · 가로 막대도 같다
  2. 야생 표식: 도감에 잡은 적 있는 종이면 이름 앞에 작은 몬스터볼 · 풍선 도움말에 '도감: 잡은 적 있음'.
     처음 만난 종 · 옛 서버(값 없음)는 예전 그대로
"""
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-board-1217-")

import tkinter as tk                                        # noqa: E402

from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def ev(x=0, y=0):
    return types.SimpleNamespace(x=x, y=y)


def scroll_part(root):
    from poketdesktop.skins.dp import kit as K
    print("=== 1. DP 막대: 누르고 끌기 ===")
    top = tk.Toplevel(root)
    top.geometry("240x220+30+30")
    fr = tk.Frame(top)
    fr.pack(fill="both", expand=True)
    cv = tk.Canvas(fr, width=200, height=200, highlightthickness=0, bd=0, yscrollincrement=1)
    sb = K.Scroll(fr, cv, "#ffffff")
    sb.pack(side="right", fill="y")
    cv.pack(side="left", fill="both", expand=True)
    cv.configure(scrollregion=(0, 0, 200, 2000), yscrollcommand=sb.set)   # 열 쪽 중 한 쪽이 보인다
    top.update()
    n = sb.winfo_height()
    lo0, hi0 = cv.yview()
    span = hi0 - lo0
    chk("(목록이 막대보다 길다)", n > 100 and span < 0.2, (n, span))
    sb._press(ev(y=150))
    top.update()
    lo1 = cv.yview()[0]
    chk("홈을 누르면 그 자리로 옮겨 간다 (손잡이 가운데가 150)", abs(lo1 - (150.0 / n - span / 2)) < 0.01 and lo0 == 0.0,
        (lo0, lo1, n, span))
    chk("  누른 채로 끌 수 있게 잡혀 있다", sb._drag is not None, sb._drag)
    sb._move(ev(y=110))
    top.update()
    lo2 = cv.yview()[0]
    chk("  그대로 위로 40 끌면 목록도 따라 올라간다", abs(lo2 - (lo1 - 40.0 / n)) < 0.01, (lo1, lo2))
    sb._drag = None
    cv.yview_moveto(0)
    top.update()
    sb._press(ev(y=10))
    top.update()
    chk("손잡이를 누르면 옮겨 가지 않고 잡는다", cv.yview()[0] == 0.0 and sb._drag == (10, 0.0), (cv.yview(), sb._drag))
    sb._drag = None

    cv.configure(scrollregion=(0, 0, 200, 20000))         # 백 쪽 - 손잡이 몫은 2px, 그림은 16px
    cv.yview_moveto(0)
    top.update()
    a, b = sb._thumb()
    chk("(긴 목록: 그려진 손잡이 2 ~ 18)", int(a) == 2 and int(b) == 18, (a, b))
    sb._press(ev(y=15))
    top.update()
    chk("작은 손잡이의 아래쪽(15)을 눌러도 옮겨 가지 않고 잡힌다 (예전에는 몫(4)을 넘어 옮겨 갔다)",
        cv.yview()[0] == 0.0 and sb._drag is not None, (cv.yview(), sb._drag))
    sb._move(ev(y=115))
    top.update()
    chk("  끌면 따라간다", cv.yview()[0] > 0.4, cv.yview())
    sb._drag = None

    cv.yview_moveto(0)
    top.update()
    sb._press(ev(y=n - 1))
    top.update()
    chk("맨 아래 홈을 눌러도 끝을 넘지 않는다", abs(cv.yview()[1] - 1.0) < 0.001, cv.yview())
    chk("  잡은 자리도 끝에 맞춘 값", sb._drag and abs(sb._drag[1] - cv.yview()[0]) < 0.001, (sb._drag, cv.yview()))
    sb._drag = None

    hcv = tk.Canvas(top, width=200, height=40, highlightthickness=0)
    hsb = K.Scroll(top, hcv, "#ffffff", orient="horizontal")
    hsb.pack(side="bottom", fill="x", before=fr)      # 목록(expand)보다 먼저 자리를 받는다 - 아니면 윈도우에서 폭이 1 이다
    hcv.configure(scrollregion=(0, 0, 2000, 40), xscrollcommand=hsb.set)
    top.update()
    hsb._press(ev(x=hsb.winfo_width() // 2))
    top.update()
    chk("가로 막대도 홈을 누르면 옮겨 가고 잡힌다", hcv.xview()[0] > 0.3 and hsb._drag is not None, (hcv.xview(), hsb._drag))
    top.destroy()


def badge_part(root):
    from poketdesktop import wild_ui as W
    print("=== 2. 야생 표식: 도감에 잡은 적 있음 ===")

    def fake(mon):
        f = types.SimpleNamespace(mon=mon, ov=types.SimpleNamespace(root=root), badge_win=None)
        f.badge_text = lambda: W.WildPet.badge_text(f)
        f.place_badge = lambda: None
        return f

    info = {"species": "구구", "level": 5, "types": ["노말", "비행"]}
    for label, mon, want in (("잡은 적 있음", {"info": info, "dexCaught": True}, True),
                             ("처음 만남", {"info": info, "dexCaught": False}, False),
                             ("옛 서버 (값 없음)", {"info": info}, False),
                             ("색이 다른 개체 · 잡은 적 있음", {"info": info, "shiny": True, "dexCaught": True}, True)):
        f = fake(mon)
        W.WildPet.make_badge(f)
        root.update()
        kids = f.badge_win.winfo_children()
        marks = [k for k in kids if getattr(k, "mark", None) == "ball"]
        texts = [k.cget("text") for k in kids if isinstance(k, tk.Label)]
        chk("%s: 볼 %s" % (label, "있음" if want else "없음"), bool(marks) == want and (f.ball_mark is not None) == want,
            (marks, texts))
        chk("  이름 · 레벨 글은 그대로", texts == [W.WildPet.badge_text(f)], texts)
        if want:
            chk("  볼이 글 앞(왼쪽)에", marks[0].winfo_x() < [k for k in kids if isinstance(k, tk.Label)][0].winfo_x())
            chk("  그림은 네 조각 (흰 몸 · 빨간 위 · 띠 · 단추)", len(marks[0].find_all()) == 4, marks[0].find_all())
            chk("  바탕은 표식과 같은 빛깔", marks[0].cget("bg") == f.badge_win.cget("bg"))
        tip = W.WildPet.tip_text(f)
        chk("  풍선 도움말 '도감: 잡은 적 있음' %s" % ("있음" if want else "없음"), ("도감: 잡은 적 있음" in tip) == want, tip)
        f.badge_win.destroy()


def main():
    PLAT.before_tk()
    root = tk.Tk()
    errs = []
    root.report_callback_exception = lambda e, v, tb: errs.append(repr(v))
    U.init_fonts(root)
    U.apply_theme(root)
    root.withdraw()
    scroll_part(root)
    badge_part(root)
    chk("Tk 오류 없음", not errs, errs)
    root.destroy()
    print("\n합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
