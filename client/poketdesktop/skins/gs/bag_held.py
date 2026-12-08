# -*- coding: utf-8 -*-
"""금·은 테마 - 가방의 지닌 포켓몬 칸 (게시판 #1147). 도구 칸 · 기술머신 칸과 같은 판 (_gbc.GSBag - 시안 G 의 가방):

    ┌ 왼쪽 위 상자 ──────────┐ ┌ 큰 상자 ──────────────────────────────────────┐
    │ ◀  지닌 포켓몬 ▾  ▶     │ │ 찾기 ________________  도구 이름이나 포켓몬 이름 │
    │      ( 도구 그림 )      │ │    도트 이름 / Lv · 따라다님  그림 도구 이름  [벗기기]│
    │  지닌 포켓몬 · 10마리   │ │    …                                          │
    │  도구 8종 · …           │ │                                               │
    └────────────────────────┘ │                                               │
    ┌ 왼쪽 아래 상자 ────────┐ │                                               │
    │ 도구별                  │ │                                               │
    │ 먹다남은음식        3   │ │                                               │
    │ 구애스카프          1   │ │                                               │
    └────────────────────────┘ └───────────────────────────────────────────────┘
    ┌ 아래 넓은 상자: 설명 ······································ ▶ 새로고침 ┐

왼쪽 아래 상자는 '누구에게' 대신 도구마다 몇 마리가 지녔나 (많은 것부터). 동작은 DP 칸(skins/dp/bag_held.py) 그대로다.
"""
import tkinter as tk

from ... import ui_bag_held as BH
from ... import ui_common as U
from ..dp import bag_held as DPH
from ..dp import font
from ..dp import kit as K
from ..dp.scene import T
from . import BROWN, DIM, G_BG, HOV, INK, PAPER, SEP
from ._gbc import GSBag, arrow, as_gs, dot_bg, entry, gbox, paper_list


class HeldWindow(GSBag, DPH.HeldWindow):
    HELD_BG = PAPER
    HELD_INK = INK
    HELD_DIM = BROWN
    HELD_HOVER = HOV
    HELD_SEP = SEP
    HELD_LABEL = INK
    ART_X, NAME_X = 26, 50

    def _build(self):
        DPH.HeldWindow._build(self)
        entry(self.find_box)                 # 밑줄 하나뿐인 찾기 칸 (도구 칸과 같다)
        paper_list(self.held_vl)
        self._reload_btn = as_gs(K.CButton(self.cv, "새로고침", self.reload, "gray", font(11)), "menu")
        try:
            self.cv.configure(bg=G_BG)
            self.win.configure(bg=G_BG)
        except tk.TclError:
            pass

    # ---------------- GSBag 이 묻는 것 ----------------
    def _gs_has_pick(self):
        return bool(self.mons)

    def _gs_card(self):
        title, sub, _body, item = self.held_info()

        def art(cv, cx, cy, d):
            ph = self._info_art(item, d)
            if ph is not None:
                cv.create_image(cx, cy, image=ph, tags=T)
        return title, sub, art if item else None

    def _gs_menu(self):
        return [self._reload_btn]

    def _gs_desc(self):
        _title, _sub, body, _item = self.held_info()
        return "도구를 지닌 포켓몬", body, ""

    # ---------------- 왼쪽 아래: 도구별 마릿수 ----------------
    def _gs_paint_counts(self, cv, x1, y1, x2, y2):
        ix1, iy1, ix2, iy2 = gbox(cv, x1, y1, x2, y2, tags=T)
        lx1, lx2 = ix1 + U.h(10), ix2 - U.h(10)
        y = iy1 + U.h(6)
        _a, tid = K.text(cv, lx1, y, "도구별", font(11), tags=T, width=lx2 - lx1)
        b = cv.bbox(tid)
        y = (b[3] if b else y + U.h(18)) + U.h(6)
        if not self.dups:
            return
        names = dict((m.get("held"), BH.item_name(m)) for m in self.mons)
        rows = sorted(self.dups.items(), key=lambda kv: (-kv[1], names.get(kv[0]) or ""))
        rh = K.tkfont_of(cv, font(10)).metrics("linespace") + U.h(6)
        fit = max(1, (iy2 - U.h(4) - y) // rh)
        if len(rows) > fit:
            rest = len(rows) - (fit - 1)
            rows = rows[:fit - 1] + [(None, rest)]
        for key, n in rows:
            if key is None:
                cv.create_text(lx1, y + rh // 2, text="… 외 %d종" % n, fill=DIM, font=font(10), anchor="w", tags=T)
                break
            cv.create_text(lx2, y + rh // 2, text="%d마리" % n, fill=BROWN, font=font(10), anchor="e", tags=T)
            label = self._fit(cv, names.get(key) or key, font(10), lx2 - lx1 - U.h(56))
            cv.create_text(lx1, y + rh // 2, text=label, fill=INK, font=font(10), anchor="w", tags=T)
            cv.create_line(lx1, y + rh - 1, lx2, y + rh - 1, fill=SEP, tags=T)
            y += rh

    # ---------------- 목록 줄 ----------------
    def _held_pill(self, cv, x1, y1, x2, y2, text, on, hot, tags):
        """칩 모양 (진한 테 2 의 종이빛 네모) - 올리면 옅은 금빛, 벗기는 중이면 흐리게."""
        cv.create_rectangle(x1 + 1, y1 + 1, x2 - 1, y2 - 1, fill=HOV if (hot and on) else PAPER,
                            outline=INK if on else DIM, width=2, tags=tags)
        cv.create_text((x1 + x2) // 2, (y1 + y2) // 2, text=text, fill=INK if on else DIM, font=font(10),
                       anchor="center", tags=tags)
        if hot and on:
            arrow(cv, x1 - U.h(10), (y1 + y2) // 2, U.h(4), tags=tags)

    # ---------------- 판 전체 ----------------
    def _paint(self):
        self._job = None
        if not getattr(self, "alive", True):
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
        pad, gap = U.h(10), U.h(8)
        dot_bg(cv, 0, 0, W, H, tags=T)
        LW = U.h(self.LW_PX)
        menu = self._gs_menu()
        BH_ = self._gs_bottom_h(cv, W - 2 * pad, menu, H)
        by1 = H - pad - BH_
        cy2 = self._gs_paint_card(cv, pad, pad, pad + LW, H < U.h(520))
        self._gs_paint_counts(cv, pad, cy2 + gap, pad + LW, by1 - gap)
        ix1, iy1, ix2, iy2 = self._gs_list_frame(cv, pad + LW + gap, pad, W - pad, by1 - gap)
        self._held_area(cv, ix1 + U.h(10), iy1 + U.h(6), ix2 - U.h(8), iy2 - 2)
        self._gs_paint_bottom(cv, pad, by1, W - pad, H - pad, menu)
        self._toast_box = (pad, by1, W - pad, H - pad)
        self._paint_toast()

    def _held_list_rect(self, x1, y1, x2, y2):
        return x1 - U.h(8), y1, x2 - x1 + U.h(14), max(U.h(40), y2 - y1)
