# -*- coding: utf-8 -*-
"""소드·실드 테마 - 가방의 지닌 포켓몬 칸 (게시판 #1147). 도구 칸 · 기술머신 칸과 같은 판 (_bagscene.SwScene):

    ┌ 가방  (전체)(지닌 도구) … (기술머신)(지닌 포켓몬)        ┌([새로고침]   10마리)┐ ┐  머리는 그대로
    │                                                        └ 도구 8종 · 벗기면 … ┘ │
    │ ┌ 흰 판: [남색 그림 칸] 지닌 포켓몬 · 10마리 (분홍 꼬리표: 도구 8종) · 설명 ──────┐ │
    │ └───────────────────────────────────────────────────────────────────────────────┘ │
    │ ┌ 흰 판 ────────────────────────────────────────────────────────────────────────┐ │
    │ │ (찾기: ________ )  도구 이름이나 포켓몬 이름                                   │ │
    │ │ 도트 이름 / Lv · 따라다님      그림 도구 이름 · 3마리                (벗기기)  │ │
    └───────────────────────────────────────────────────────────────────────────────────┘

목록 판이 창 폭 가득 (누구에게 판 · 큰 단추 자리가 없다). 동작은 DP 칸(skins/dp/bag_held.py) 그대로다.
"""
import tkinter as tk

from ... import ui_common as U
from ..dp import bag_held as DPH
from ..dp import font
from ..dp import kit as K
from ..dp.scene import T
from . import DIMK, LINE_P, NAVY, PAPER
from . import _sw as S
from ._bagscene import SwScene

HOVER = "#eceef8"            # 마우스를 올린 줄 (기술머신 줄과 같다)


class HeldWindow(SwScene, DPH.HeldWindow):
    HELD_BG = PAPER
    HELD_INK = NAVY
    HELD_DIM = DIMK
    HELD_HOVER = HOVER
    HELD_SEP = LINE_P
    HELD_LABEL = NAVY
    HELD_SHINY = "#b07a00"
    FIND_PX = 30

    def _build(self):
        DPH.HeldWindow._build(self)
        try:
            self.cv.configure(bg=NAVY)
            self.win.configure(bg=NAVY)
        except tk.TclError:
            pass
        S.flat_entry(self.find_box)
        S.paper_list(self.held_vl)

    # ---------------- SwScene 이 묻는 것 ----------------
    def _line_text(self):
        """돈 판 밑 줄 - 짧게 (좁은 창의 왼쪽 기둥에서 두 줄로 접히면 맨 아래 새로고침이 창 밖으로 밀린다)."""
        if self.state == "old":
            return "서버 업데이트 뒤에"
        return "지닌 도구 %d종" % len(self.dups)

    def _sw_desc(self):
        title, sub, body, item = self.held_info()

        def art(cv, x, y, sz):
            ph = self._info_art(item, sz)
            if ph is not None:
                cv.create_image(x + sz // 2, y + sz // 2, image=ph, tags=T)
        # 꼬리표는 짧게 ('도구 8종') - 나머지 작은 줄은 본문 첫 줄로
        tag, more = None, ""
        if sub:
            tag, _sep, more = sub.partition(" · ")
        return title, tag, (more + "\n" + body) if more else body, art if item else None

    # ---------------- 목록 자리 ----------------
    def _held_find(self, cv, x1, y, x2, h):
        """.find - 옅은 남회색 둥근 칸 안에 흐린 '찾기:' 와 입력칸."""
        s = U.h

        def place(a, b, c, d):
            ex = S.field(cv, a, b, a + c, b + d, "찾기:", tags=T)
            self._place("hfind", self.find_box, ex, b + s(4), max(s(60), a + c - ex - s(10)), d - s(8))
        self._held_entry_and_hint(cv, x1, y, x2, h, place=place)

    def _held_row_bg(self, cv, x, y, w, h, hov, tags):
        s = U.h
        if hov:
            K.rrect(cv, x + s(2), y + s(1), x + w - s(4), y + h - s(1), s(9), fill=HOVER, tags=tags)
        else:
            cv.create_line(x + s(10), y + h - 1, x + w - s(10), y + h - 1, fill=LINE_P, tags=tags)

    def _held_pill(self, cv, x1, y1, x2, y2, text, on, hot, tags):
        S.pill(cv, x1, y1, x2, y2, text, hover=hot, spec=font(10), tags=tags, dim=not on,
               off_fill="#ffffff" if on else "#e6e8f2")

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
        s = U.h
        cv.delete("scene")
        self._msg_ids = None
        S.backdrop(cv, 0, 0, W, H, tags=T)
        top, side = self._paint_head(cv, W, H)
        bottom = H - s(10)
        pad = s(self.PAD)
        x1 = s(16) + (side + s(14) if side else 0)
        x2 = W - s(16)
        dh = self._desc_height(cv, x2 - x1, H)
        S.card(cv, x1, top, x2, top + dh, tags=T)
        self._paint_desc(cv, x1, top, x2, top + dh)
        ly1 = top + dh + s(14)
        S.card(cv, x1, ly1, x2, bottom, tags=T)
        self._held_area(cv, x1 + pad + s(2), ly1 + pad, x2 - pad - s(2), bottom - pad + s(4))
        self._toast_box = (x1, top, x2, top + dh)
        self._paint_toast()
