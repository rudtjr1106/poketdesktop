# -*- coding: utf-8 -*-
"""플라티나 테마 - 가방의 지닌 포켓몬 칸 (게시판 #1147). 도구 칸 · 기술머신 칸과 같은 틀(bag.PtBag):

    ┌ 머리 띠: 지닌 포켓몬 · 도구 8종 · 벗기면 가방으로 ···················· [새로고침] (10마리) ┐
    │ ┌주머니┐ ┌ 옅은 판: 보라 머리 (도구 그림 · 지닌 포켓몬 · 10마리 / 도구 8종 …) · 설명 ───────┐ │
    │ │캡슐이│ └──────────────────────────────────────────────────────────────────────────────┘ │
    │ │세로로│ ┌ 옅은 판 ─────────────────────────────────────────────────────────────────────┐ │
    │ │ …    │ │ (찾기 ________ )  도구 이름이나 포켓몬 이름                                    │ │
    │ │지닌  │ │ (흰 캡슐 줄: 도트 이름 / Lv · 따라다님   그림 도구 이름 · 3마리     (벗기기))  │ │
    │ │포켓몬│ │ …                                                                            │ │
    └──────────────────────────────────────────────────────────────────────────────────────────────┘

포켓몬 판 자리는 없다 - 목록이 오른쪽 끝까지 넓게 한 칸. 동작은 DP 칸(skins/dp/bag_held.py) 그대로다.
"""
import tkinter as tk

from ... import ui_common as U
from ..dp import bag_held as DPH
from ..dp import font
from ..dp.scene import T
from . import DIM, INK, PANEL, STEEL
from . import _pt as P
from .bag import PtBag


class HeldWindow(PtBag, DPH.HeldWindow):
    HELD_BG = PANEL
    HELD_INK = INK
    HELD_DIM = DIM
    HELD_LABEL = INK
    HELD_SHINY = "#9a6a00"
    FIND_PX = 30
    ART_X, NAME_X = 30, 56

    def _build(self):
        DPH.HeldWindow._build(self)
        self.cv.configure(bg=STEEL)
        self.win.configure(bg=STEEL)
        self.find_box = P.Entry(self.cv, self.q, width=10)       # 도구 칸 찾기 칸과 같은 흰 캡슐 칸
        self._list_bg(self.held_vl)
        self._reload_btn = P.Capsule(self.cv, "새로고침", self.reload, "gray", font(10))

    # ---------------- PtBag 이 묻는 것 ----------------
    def _head_title(self):
        return "지닌 포켓몬"

    def _head_buttons(self):
        return [self._reload_btn]

    def _who(self):
        return "", "", None, ()          # 누구에게 판이 없다 (설명 판 높이 셈에만 쓴다)

    def _info(self):
        title, sub, body, item = self.held_info()

        def art(cv, x, y, sz):
            ph = self._info_art(item, sz)
            if ph is not None:
                cv.create_image(x + sz // 2, y + sz // 2, image=ph, tags=T)
        return title, sub, body, art if item else None

    # ---------------- 목록 자리 ----------------
    def _held_find(self, cv, x1, y, x2, h):
        self._held_entry_and_hint(cv, x1, y, x2, h, place=lambda a, b, c, d: P.entry_capsule(
            self, cv, "hfind", self.find_box, a, b, c, d, label="찾기"))

    def _held_list_rect(self, x1, y1, x2, y2):
        s = U.h
        return x1 - s(4), y1, x2 - x1 + s(8), max(s(40), y2 - y1)

    def _held_row_bg(self, cv, x, y, w, h, hov, tags):
        s = U.h
        P.row_capsule(cv, x + s(5), y + s(3), x + w - s(5), y + h - s(3), hover=hov, tags=tags)

    def _held_pill(self, cv, x1, y1, x2, y2, text, on, hot, tags):
        P.capsule(cv, x1, y1, x2, y2, "white" if on else "off", text, font(10), rim_w=2, tags=tags, hover=hot)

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
        HEAD = s(self.HEAD_PX)
        P.steel(cv, 0, HEAD, W, H, tags=T)
        self._paint_head(cv, W, HEAD)
        m = s(self.M)
        top, bot = HEAD + m, H - m
        lx2 = m + s(self.POCKET_PX)
        self._paint_pockets(cv, m, top, lx2, bot)
        rx1, rx2 = lx2 + s(12), W - m
        ih = self._info_height(cv, rx2 - rx1, bot - top)
        self._paint_info(cv, rx1, top, rx2, top + ih)
        ly1 = top + ih + s(10)
        P.panel(cv, rx1, ly1, rx2, bot, tags=T)
        self._held_area(cv, rx1 + s(12), ly1 + s(12), rx2 - s(12), bot - s(8))
        self._toast_box = (rx1, top, rx2, top + ih)
        self._paint_toast()
