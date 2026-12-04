# -*- coding: utf-8 -*-
"""기술 순서 바꾸기 창 (게시판 #1127 · #1132, 2.6.3).

배틀의 기술 단추는 포켓몬이 아는 기술의 순서대로 놓인다. 그 순서를 바꿀 길이 없어서,
떠올리기로 배운 기술이 늘 맨 뒤에 붙었다. 줄마다 ▲ ▼ 로 한 칸씩 옮기고 '저장' 하면
서버(/api/pokemon/moves/order)가 순서만 바꾼다 - 기술 자체는 그대로다.

창은 하나다. 떠올리기 창처럼 닫히자마자 다른 창을 띄우지 않는다 (맥에서 그 두 번째 창이
안 보였다, 게시판 #1125).
"""
import tkinter as tk

from common.korean import natural

from . import platform_os as PLAT
from . import ui_common as U

W = 380


class MoveOrderAsk(object):
    """result 는 새 순서(기술 내부 이름 목록). 닫거나 안 바꿨으면 None."""

    def __init__(self, parent, mon_name, moves, dex=None):
        self.parent = parent
        self.dex = dex
        self.start = list(moves)
        self.order = list(moves)
        self.result = None

        self.win = tk.Toplevel(parent)
        U.style_window(self.win, "기술 순서", W, None)
        U.apply_theme(self.win)
        self.win.configure(bg=U.BG, highlightthickness=2, highlightbackground=U.LINE2)
        U.dialog_bar(self.win, "기술 순서")

        f = tk.Frame(self.win, bg=U.BG)
        f.pack(fill="both", expand=True, padx=18, pady=(14, 14))
        tk.Label(f, text=natural("%s의 기술 순서" % mon_name), bg=U.BG, fg=U.FG, font=U.FONT_B,
                 anchor="w").pack(fill="x")
        tk.Label(f, text="배틀의 기술 단추가 이 순서로 놓입니다. ▲ ▼ 로 옮기세요.",
                 bg=U.BG, fg=U.FG_DIM, font=U.FONT_S, anchor="w", justify="left",
                 wraplength=U.h(W - 40)).pack(fill="x", pady=(4, 10))

        self.list = tk.Frame(f, bg=U.BG)
        self.list.pack(fill="x")

        row = tk.Frame(f, bg=U.BG)
        row.pack(fill="x", pady=(14, 0))
        self.ok_btn = U.PushButton(row, "저장", self._ok, height=34, font=U.FONT_B)
        self.ok_btn.pack(side="right")
        self.hint = tk.Label(row, text="", bg=U.BG, fg=U.FG_DIM, font=U.FONT_S, anchor="w")
        self.hint.pack(side="left", fill="x", expand=True)

        self.rows = []
        self._draw()
        self.win.protocol("WM_DELETE_WINDOW", self._cancel)

    # ---------------- 그리기 ----------------
    def _kr(self, mv):
        if self.dex is not None:
            try:
                return self.dex.move_name(mv)
            except Exception:                              # noqa: BLE001
                pass
        return mv

    def _type(self, mv):
        md = {}
        if self.dex is not None:
            try:
                md = self.dex.move(mv) or {}
            except Exception:                              # noqa: BLE001
                md = {}
        t = md.get("type")
        name = ""
        if t and self.dex is not None:
            try:
                name = self.dex.type_name(t)
            except Exception:                              # noqa: BLE001
                name = str(t)
        return t, name

    def _draw(self):
        for w in self.list.winfo_children():
            w.destroy()
        self.rows = []
        n = len(self.order)
        for i, mv in enumerate(self.order):
            t, tname = self._type(mv)
            col = U.TYPE_COLOR.get(t, U.LINE)
            r = tk.Frame(self.list, bg=U.BG2, highlightthickness=1, highlightbackground=U.LINE)
            r.pack(fill="x", pady=2)
            tk.Frame(r, bg=col, width=U.h(5)).pack(side="left", fill="y")
            tk.Label(r, text="%d" % (i + 1), bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_S,
                     width=2).pack(side="left", padx=(6, 0))
            tk.Label(r, text=self._kr(mv), bg=U.BG2, fg=U.FG, font=U.FONT_B,
                     anchor="w").pack(side="left", padx=(4, 0), pady=7)
            if tname:
                tk.Label(r, text=tname, bg=U.BG2, fg=col, font=U.FONT_XS).pack(side="left", padx=(8, 0))
            down = U.ghost_button(r, "▼", lambda k=i: self.move(k, 1), height=26)
            down.pack(side="right", padx=(2, 6), pady=4)
            up = U.ghost_button(r, "▲", lambda k=i: self.move(k, -1), height=26)
            up.pack(side="right", padx=(0, 2), pady=4)
            up.configure(state="normal" if i > 0 else "disabled")
            down.configure(state="normal" if i < n - 1 else "disabled")
            self.rows.append((mv, up, down))
        if n < 2:
            self._hint("기술이 하나뿐이라 바꿀 순서가 없습니다.")

    def _hint(self, text, color=None):
        self.hint.configure(text=natural(text or ""), fg=color or U.FG_DIM)

    # ---------------- 고치기 ----------------
    def move(self, i, step):
        """i 번째 기술을 step(-1 위, +1 아래) 만큼 옮긴다."""
        j = i + step
        if not (0 <= i < len(self.order) and 0 <= j < len(self.order)):
            return
        self.order[i], self.order[j] = self.order[j], self.order[i]
        self._draw()
        self._hint("" if self.order != self.start else "처음 순서와 같습니다.")

    def _ok(self):
        if self.order == self.start:
            # 안 바꿨다 - 서버에 묻지 않고 닫는다
            self.result = None
        else:
            self.result = list(self.order)
        self.win.destroy()

    def _cancel(self):
        self.result = None
        self.win.destroy()

    def show(self):
        # 내용에 맞춘 크기로 가운데에 (style_window 에 높이를 안 줬다 - 줄 수 · 글꼴로 정해진다)
        try:
            self.win.update_idletasks()
            U.place_window(self.win, max(U.h(W), self.win.winfo_reqwidth()), self.win.winfo_reqheight())
        except Exception:                                  # noqa: BLE001
            pass
        PLAT.own_dialog(self.win, self.parent)
        self.win.lift()
        try:
            self.win.focus_force()
        except Exception:                                  # noqa: BLE001
            pass
        PLAT.surface(self.win)
        self.parent.wait_window(self.win)
        return self.result


def ask_move_order(parent, mon_name, moves, dex=None):
    """새 순서(목록) 또는 None (닫았거나 그대로)."""
    return MoveOrderAsk(parent, mon_name, moves, dex).show()
