# -*- coding: utf-8 -*-
"""블랙·화이트 테마 - 가방의 지닌 포켓몬 칸 (게시판 #1147). 도구 칸 · 기술머신 칸과 같은 틀(bag.BWBag):

    ┌ 가방   (전체)(지닌)(메가) … (기술)(지닌 포켓몬)(새로)                     [ 10마리 ] ┐  ← 위 줄은 그대로
    │                                                          도구 8종 · 벗기면 가방으로 │
    │ ┌ 어두운 판: (◯ 도구 그림) 지닌 포켓몬 · 10마리 / 도구 8종 … · 설명 ──────────────┐ │
    │ └─────────────────────────────────────────────────────────────────────────────────┘ │
    │ ┌ 어두운 판 ──────────────────────────────────────────────────────────────────────┐ │
    │ │ 찾기: ____________  도구 이름이나 포켓몬 이름                                    │ │
    │ │ 도트 이름 / Lv · 따라다님      그림 도구 이름 · 3마리                  (벗기기) │ │
    └──────────────────────────────────────────────────────────────────────────────────────┘

포켓몬 카드 자리는 없다 - 목록이 창 폭 가득. 동작은 DP 칸(skins/dp/bag_held.py) 그대로다.
"""
import tkinter as tk

from ... import ui_common as U
from ..dp import bag_held as DPH
from ..dp import font
from ..dp import kit as K
from ..dp.scene import T
from . import BG, CARD, CYAN, DIMT, FAINT, LINE, PANEL, PANEL_HI, TEXT
from . import _art as A
from .bag import BWBag


class HeldWindow(BWBag, DPH.HeldWindow):
    HELD_BG = PANEL
    HELD_INK = TEXT
    HELD_DIM = DIMT
    HELD_HOVER = PANEL_HI
    HELD_SEP = LINE
    HELD_LABEL = DIMT
    HELD_SHINY = "#f0c75e"

    def _build(self):
        DPH.HeldWindow._build(self)
        try:
            self.cv.configure(bg=BG)
            self.win.configure(bg=BG)
            box = self.find_box              # 시안 .find - 밑줄만 있는 칸 (도구 칸 찾기 칸과 같다)
            box.configure(bg=PANEL, highlightthickness=0)
            box.entry.configure(bg=PANEL, fg=TEXT, insertbackground=TEXT)
        except tk.TclError:
            pass
        for w in (self.held_vl.frame, self.held_vl.cv, self.held_vl.sb):
            if w is not None:
                w.configure(bg=PANEL)

    # ---------------- BWBag 이 묻는 것 ----------------
    def _detail_content(self):
        title, sub, body, item = self.held_info()

        def art(cv, cx, cy):
            ph = self._info_art(item, 2 * self._ring_r())
            if ph is not None:
                cv.create_image(cx, cy, image=ph, tags=T)
        return title, sub, body, art if item else None

    # ---------------- 목록 자리 ----------------
    def _held_find(self, cv, x1, y, x2, h):
        """'찾기:' + 밑줄만 있는 칸 (시안 .find)."""
        s = U.h
        label = "찾기:"
        cv.create_text(x1 + s(2), y + h // 2, text=label, fill=DIMT, font=font(10), anchor="w", tags=T)
        ex = x1 + K.tkfont_of(cv, font(10)).measure(label) + s(10)

        def place(a, b, c, d):
            self._place("hfind", self.find_box, a, b, c, d - s(3))
            cv.create_line(x1, b + d, a + c, b + d, fill=LINE, tags=T)
        self._held_entry_and_hint(cv, ex, y, x2, h, place=place)

    def _held_row_bg(self, cv, x, y, w, h, hov, tags):
        s = U.h
        if hov:
            K.rrect(cv, x + 1, y + 2, x + w - s(4) - 1, y + h - 2, s(6), fill=PANEL_HI, tags=tags)
        cv.create_line(x + s(6), y + h - 1, x + w - s(10), y + h - 1, fill=CARD, tags=tags)

    def _held_pill(self, cv, x1, y1, x2, y2, text, on, hot, tags):
        A.pill(cv, x1, y1, x2, y2, hover=hot, fill=None if on else CARD, tags=tags)
        cv.create_text((x1 + x2) // 2, (y1 + y2) // 2, text=text, fill=(CYAN if hot else TEXT) if on else FAINT,
                       font=font(10), anchor="center", tags=tags)

    # ---------------- 판 전체 ----------------
    def _paint(self):
        self._job = None
        if not self.alive:
            return
        cv = self.cv
        try:
            W, H = cv.winfo_width(), cv.winfo_height()
        except tk.TclError:
            return
        if W < 200 or H < 200:
            return
        cv.delete("scene")
        self._msg_ids = None
        s = U.h
        m = s(14)
        A.backdrop(cv, 0, 0, W, H, tags=T)
        top = s(self.TOP_PX)
        self._paint_top(cv, W, top)
        dh = self._detail_height(cv, W - 2 * m, H - top)
        self._bw_detail(cv, m, top, W - m, top + dh)
        ly1 = top + dh + s(12)
        A.panel(cv, m, ly1, W - m, H - m, tags=T)
        self._held_area(cv, m + s(12), ly1 + s(10), W - m - s(12), H - m - s(8))
        self._toast_box = (m, top, W - m, top + dh)
        self._paint_toast()
