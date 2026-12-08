# -*- coding: utf-8 -*-
"""에메랄드 테마 - 가방의 지닌 포켓몬 칸 (게시판 #1147). 도구 칸 · 기술머신 칸과 같은 시안 A 의 틀(bag.GBABag):

    ┌ 빨간 머리 띠 ─────────┐┌ 설명 창: [도구 그림] 지닌 포켓몬 · 10마리 ──────────────────┐
    │ ◀  지닌 포켓몬  ▶      ││          도구 8종 · 가장 많은 것은 …  / 설명                 │
    ├ 지닌 포켓몬 창 ───────┤└──────────────────────────────────────────────────────────────┘
    │ 지닌 포켓몬    10마리  │┌ 목록 창 ─────────────────────────────────────────────────────┐
    ├ 주머니 창 ────────────┤│ 찾기 [            ]  도구 이름이나 포켓몬 이름                 │
    │   전체                 ││ 도트 이름 / Lv · 따라다님    그림 도구 이름 · 3마리  [벗기기]  │
    │   …                    ││ …                                                            │
    │ ▶ 지닌 포켓몬 (연노랑) ││                                                              │
    └───────────────────────┘└──────────────────────────────────────────────────────────────┘

누구에게 창 자리는 없다 - 목록이 오른쪽 끝까지. 단추는 줄 세우기 칸과 같은 모양 (흰 바탕 · 남색 테).
동작은 DP 칸(skins/dp/bag_held.py) 그대로다.
"""
import tkinter as tk

from ... import ui_common as U
from ..dp import DIM, INK, INK2, font
from ..dp import bag_held as DPH
from ..dp.scene import T
from . import PAPER
from . import gba
from .bag import HOV, GBABag


class HeldWindow(GBABag, DPH.HeldWindow):
    HELD_BG = PAPER
    HELD_INK = INK
    HELD_DIM = INK2
    HELD_HOVER = HOV
    HELD_SEP = "#e4e4da"
    HELD_LABEL = INK
    ART_X, NAME_X = 22, 46

    def _build(self):
        DPH.HeldWindow._build(self)
        for w in (self.held_vl.frame, self.held_vl.cv, self.held_vl.sb):
            if w is not None:
                w.configure(bg=PAPER)

    # ---------------- GBABag 이 묻는 것 ----------------
    def _money_label(self):
        return "지닌 포켓몬"

    def _pocket_count_text(self, key):
        return ""                        # 이 칸에서는 다른 주머니에 든 수를 모른다 - 비운다 (기술머신 칸과 같다)

    def _em_info(self):
        title, sub, body, item = self.held_info()

        def art(cv, x, y, sz):
            ph = self._info_art(item, sz)
            if ph is not None:
                cv.create_image(x + sz // 2, y + sz // 2, image=ph, tags=T)
        return {"name": title, "chip": None, "sub": sub, "body": body, "art": art if item else None}

    # ---------------- 목록 줄 ----------------
    def _held_pill(self, cv, x1, y1, x2, y2, text, on, hot, tags):
        if on:
            gba.sort_box(cv, x1, y1, x2, y2, text, font(10), False, tags=tags, hover=hot)
            return
        b = max(2, U.h(2))
        cv.create_rectangle(x1, y1, x2, y2, fill="#b8bcc4", outline="", tags=tags)
        cv.create_rectangle(x1 + b, y1 + b, x2 - b, y2 - b, fill="#eceee8", outline="", tags=tags)
        cv.create_text((x1 + x2) // 2, (y1 + y2) // 2, text=text, fill=DIM, font=font(10), anchor="center", tags=tags)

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
        c1, c2, top = self._em_layout(W, H)
        self._paint_back(cv, W, H)
        self._paint_top(cv, W, c1, c2, top)
        self._paint_left(cv, H)
        g, m = s(4), s(10)
        rx1, rx2 = c1 + g, W - m
        iy1 = top + s(8)
        ih = self._info_fit(cv, rx1, rx2, H, int((H - m - iy1) * 0.40))
        self._paint_info(cv, rx1, iy1, rx2, iy1 + ih)
        ly1 = iy1 + ih + s(8)
        gba.frame(cv, rx1, ly1, rx2, H - m, tags=T)
        ins = gba.inset()
        self._held_area(cv, rx1 + ins + s(8), ly1 + ins + s(5), rx2 - ins - s(6), H - m - ins - s(4))
        self._toast_box = (rx1, iy1, rx2, iy1 + ih)
        self._paint_toast()

