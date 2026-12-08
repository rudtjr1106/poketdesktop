# -*- coding: utf-8 -*-
"""DP 테마 - 가방의 지닌 포켓몬 칸 (게시판 #1147).

도구 칸 · 기술머신 칸과 같은 판이다. 왼쪽은 같은 몬스터볼 다이얼 ('지닌 포켓몬' 주머니가 켜진 채 - 다른 주머니를
누르면 도구 칸의 그 주머니로, '기술머신' 은 기술머신 칸으로), 오른쪽은 위에 보라 띠, 그 아래 초록 칸의 흰 목록:

    ┌ 다이얼 ┐┌ 보라 띠: [그림] 지닌 포켓몬 · 10마리 ───────────────────────────┐
    │        ││ 도구 8종 · 가장 많은 것은 먹다남은음식 (3마리) …                   │
    │        │├ 초록 칸 ─────────────────────────────────────────────────────────┤
    │        ││ 찾기 [             ]  도구 이름이나 포켓몬 이름                     │
    │        ││ [도트] 가디안           [그림] 구애스카프                  (벗기기) │
    │        ││        Lv.61 · 따라다님                                            │

포켓몬 판이 없다 - 고를 것이 없고 줄마다 [벗기기] 하나라, 목록을 오른쪽 끝까지 넓게 한 칸으로 둔다.
단추는 목록이 줄과 함께 그린다 (보이는 줄만 그리는 목록이라 진짜 단추를 줄마다 둘 수 없다). 손 모양은 단추 위에서만.
알릴 말(벗겼다 · 못 벗겼다)은 보라 띠 위에 잠깐 (도구 칸과 같다).

다른 테마(pt · bw · emerald · gs · swsh)는 이 칸을 물려받아 _paint 와 빛깔(HELD_*) · 단추(_held_pill) · 찾기 칸
(_held_find) 만 바꾼다. 위 칸에 쓸 글은 held_info() 하나를 같이 쓴다. 받기 · 거르기 · 줄 세우기 · 벗기기는 기본 칸
(ui_bag_held.HeldWindow) 그대로다.
"""
import tkinter as tk

from common.korean import natural

from ... import item_icons
from ... import ui_bag_held as BH
from ... import ui_common as U
from . import DIM, HOVER, INK, SEP, font, tone
from . import kit as K
from .scene import PANES, T, Band, PocketDial, Scene, list_box

HELP = "같은 도구끼리 모아 보여 준다. [벗기기] 를 누르면 그 도구가 가방으로 돌아간다."


class HeldWindow(Scene, PocketDial, Band, BH.HeldWindow):
    ROW_PX = 40                  # 한 줄 (도트 · 이름 위 / Lv 아래 두 줄)
    FIND_PX = 26                 # 찾기 줄 높이
    ART_X, NAME_X = 24, 48       # 줄 안의 도트 가운데 · 이름 자리 (pt)
    # 테마가 바꾸는 빛깔 (목록 바탕 · 글 · 흐린 글 · 올린 줄 · 줄 사이 금 · 이로치 이름 · 찾기 글)
    HELD_BG = "#ffffff"
    HELD_INK = INK
    HELD_DIM = DIM
    HELD_HOVER = HOVER
    HELD_SEP = SEP
    HELD_SHINY = "#8a5a00"
    HELD_LABEL = INK

    def _build(self):
        self._tm_badge = bool(getattr(self.app, "tm_new", 0))
        self.ROW_H = U.h(self.ROW_PX)
        self._scene_init()
        # 찾는 말(q)은 기본 칸이 듣는다 - 여기서는 칸만 만든다 (테마가 제 모양으로 바꿔 끼운다)
        self.find_box = K.entry(self.cv, self.q, width=10)
        self.held_vl = K.VList(self.cv, self.HELD_BG, self._draw_held_row)
        self.held_vl.on_click = self._click_held
        self.held_vl.col_of = self._held_col              # 단추 위로 들고 날 때 다시 그린다 (단추가 밝아진다)
        self.held_vl.cv.bind("<Motion>", self._held_cursor, add="+")
        reg = getattr(self._switch, "register", None)
        if reg is not None:
            reg(self)                                       # 기술머신 주머니의 점 (badge)

    def badge(self, key, on):
        if key == "tms" and bool(on) != self._tm_badge:
            self._tm_badge = bool(on)
            self._soon()

    # ---------------- 칠하기 (기본 칸이 부른다) ----------------
    def say(self, text, color=U.GOOD):
        if not self.alive:
            return
        self._toast(natural(text or ""), color if color == U.DANGER else None)

    def _paint_count(self):
        self._soon()

    def _show(self, keep=True):
        self.held_vl.set([(self.ROW_H, m) for m in self.view], keep=keep)
        self._soon()

    def _repaint(self):
        self.held_vl.refresh()
        self._soon()                                        # 위 칸의 도구 그림이 이제 왔을 수 있다

    # ---------------- 위 칸의 글 (테마가 같이 쓴다) ----------------
    def held_info(self):
        """(제목, 작은 줄, 본문, 그림으로 쓸 도구 열쇠 또는 None)."""
        n = len(self.mons)
        if self.state == "old":
            return "지닌 포켓몬", "", BH.OLD_SERVER + " 도구 칸 · 기술머신 칸은 그대로 쓸 수 있다.", None
        if self.state == "error":
            return "지닌 포켓몬", "", "불러오지 못했습니다. " + (self.error or ""), None
        if not n:
            if self.state == "loading":
                return "지닌 포켓몬", "", "불러오는 중...", None
            return "지닌 포켓몬", "", BH.EMPTY + " " + BH.EMPTY_HINT, None
        top = max(sorted(self.dups), key=lambda k: self.dups[k])
        name = next((BH.item_name(m) for m in self.mons if m.get("held") == top), top)
        sub = "도구 %d종" % len(self.dups)
        if self.dups[top] > 1:
            sub += " · 가장 많은 것은 %s (%d마리)" % (name, self.dups[top])
        return "지닌 포켓몬 · %d마리" % n, sub, HELP, top

    def _info_art(self, item, size):
        """위 칸 그림: 도구 그림 (그 칸 크기에 맞는 것 - 32 또는 22)."""
        if not item:
            return None
        return item_icons.photo(item, 32 if size >= U.h(40) else 22)

    # ---------------- 왼쪽 다이얼 (scene.PocketDial 이 묻는다) ----------------
    def _lcd_text(self):
        return "%d마리" % len(self.mons)

    def _line_text(self):
        if self.state == "old":
            return "서버 업데이트 뒤에 볼 수 있다"
        return "도구 %d종 · 벗기면 가방으로" % len(self.dups)

    def _pocket_now(self):
        return "holding"

    def _pocket_label(self):
        return "지닌 포켓몬"

    def _pocket_count(self, key):
        return 1

    def _dial_buttons(self):
        return []

    def _pocket_click(self, key):
        """다른 주머니: 기술머신은 기술머신 칸으로, 나머지는 도구 칸의 그 주머니로 (기술머신 칸과 같다)."""
        if key == "holding":
            return
        show = getattr(self._switch, "show", None)
        if show is None:
            return
        if key in PANES:
            show(key)
            return
        pane = show("items")
        pick = getattr(pane, "_pick_pocket", None)
        if pick is not None:
            pick(key)

    # ---------------- 보라 띠 (scene.Band 가 묻는다) ----------------
    def _band_content(self):
        title, sub, body, item = self.held_info()

        def art(cv, x, y, s):
            ph = self._info_art(item, s)
            if ph is not None:
                cv.create_image(x + s // 2, y + s // 2, image=ph, tags=T)
        return title, (sub + "\n" + body) if sub else body, art if item else None

    # ---------------- 목록 자리 (찾기 줄 + 목록 또는 안내 글) ----------------
    def _held_area(self, cv, x1, y1, x2, y2):
        """x1..x2 · y1..y2 는 목록 상자의 안쪽."""
        s = U.h
        fh = s(self.FIND_PX)
        self._held_find(cv, x1, y1, x2, fh)
        ly = y1 + fh + s(8)
        if self.state == "list":
            self._place("held", self.held_vl.frame, *self._held_list_rect(x1, ly, x2, y2))
        else:
            self._hide("held")
            main, sub = self.note()
            K.text(cv, (x1 + x2) // 2, ly + s(36), main + ("\n" + sub if sub else ""), font(11),
                   fill=tone(U.DANGER) if self.state == "error" else self.HELD_DIM, anchor="n", justify="center",
                   width=max(40, x2 - x1 - 20), tags=T)

    def _held_list_rect(self, x1, y1, x2, y2):
        return x1, y1, x2 - x1, max(U.h(40), y2 - y1)

    def _held_find(self, cv, x1, y, x2, h):
        """'찾기 [    ]  도구 이름이나 포켓몬 이름' (찾는 중이면 오른쪽 끝에 찾은 마릿수)."""
        s = U.h
        K.text(cv, x1, y + h // 2, "찾기", font(10), fill=self.HELD_LABEL, anchor="w", tags=T)
        ex = x1 + K.tkfont_of(cv, font(10)).measure("찾기") + s(10)
        self._held_entry_and_hint(cv, ex, y, x2, h)

    def _held_entry_and_hint(self, cv, ex, y, x2, h, place=None):
        """입력칸(넓어도 s(300) 까지)과 그 오른쪽 흐린 안내 · 오른쪽 끝 찾은 마릿수. place(ex, y, w, h) 가 칸을 놓는다."""
        s = U.h
        f9 = K.tkfont_of(cv, font(9))
        found = self.found_text()
        fw = f9.measure(found) + s(12) if found else 0
        ew = max(s(80), min(s(300), x2 - fw - ex))
        (place or (lambda a, b, c, d: self._place("hfind", self.find_box, a, b, c, d)))(ex, y, ew, h)
        hint = "도구 이름이나 포켓몬 이름"
        hx = ex + ew + s(12)
        if hx + f9.measure(hint) <= x2 - fw:
            cv.create_text(hx, y + h // 2, text=hint, fill=self.HELD_DIM, font=font(9), anchor="w", tags=T)
        if found:
            cv.create_text(x2, y + h // 2, text=found, fill=self.HELD_DIM, font=font(9), anchor="e", tags=T)

    # ---------------- 목록 한 줄 ----------------
    def _held_cols(self, w):
        """줄 안의 자리 (줄 왼쪽에서의 x): 도트 가운데 · 이름 · 도구 그림 가운데 · 도구 이름 · 단추 (b1, b2)."""
        s = U.h
        f = K.tkfont_of(self.held_vl.cv, font(10))
        bw = max(s(72), f.measure("넣는 중") + s(28))
        b2 = w - s(12)
        item = max(s(190), min(s(320), int(w * 0.42)))
        return {"art": s(self.ART_X), "name": s(self.NAME_X), "icon": item + s(11), "item": item + s(28),
                "b1": b2 - bw, "b2": b2}

    @staticmethod
    def _fit(cv, text, spec, width):
        """폭에 안 들면 뒤를 잘라 '…'."""
        f = K.tkfont_of(cv, spec)
        if f.measure(text) <= width:
            return text
        t = text
        while len(t) > 1 and f.measure(t + "…") > width:
            t = t[:-1]
        return t + "…"

    def _draw_held_row(self, cv, m, x, y, w, h, tags, hover=None):
        s = U.h
        c = self._held_cols(w)
        self._held_row_bg(cv, x, y, w, h, hover is not None, tags)
        mid = y + h // 2
        ph = self.photo(m)
        if ph is not None:
            cv.create_image(x + c["art"], mid, image=ph, tags=tags)
        name = m.get("name") or m.get("speciesKr") or "?"
        shiny = bool(m.get("shiny"))
        if shiny:
            name = "★ " + name
        nw = c["icon"] - s(16) - c["name"]
        cv.create_text(x + c["name"], mid - s(1), text=self._fit(cv, name, font(11), nw),
                       fill=self.HELD_SHINY if shiny else self.HELD_INK, font=font(11), anchor="sw", tags=tags)
        cv.create_text(x + c["name"], mid + s(2), text=self._fit(cv, "Lv.%s" % m.get("level", "?") + (
            " · 따라다님" if m.get("onDesktop") else ""), font(9), nw), fill=self.HELD_DIM, font=font(9), anchor="nw",
            tags=tags)
        icon = item_icons.photo(m.get("held"), 22) if m.get("held") else None
        if icon is not None:
            cv.create_image(x + c["icon"], mid, image=icon, tags=tags)
        # 도구 이름 (+ 둘 이상이 지녔으면 'N마리') - 단추 앞까지. 안 들면 'N마리' 를 먼저 뺀다
        room = c["b1"] - s(12) - c["item"]
        label = BH.item_name(m)
        n = self.dup_count(m)
        dup = ("· %d마리" % n) if n > 1 else ""
        f11, f9 = K.tkfont_of(cv, font(11)), K.tkfont_of(cv, font(9))
        if dup and f11.measure(label) + s(8) + f9.measure(dup) > room:
            dup = ""
        label = self._fit(cv, label, font(11), room)
        cv.create_text(x + c["item"], mid, text=label, fill=self.HELD_INK, font=font(11), anchor="w", tags=tags)
        if dup:
            cv.create_text(x + c["item"] + f11.measure(label) + s(8), mid + s(1), text=dup, fill=self.HELD_DIM,
                           font=font(9), anchor="w", tags=tags)
        busy = m.get("id") in self.busy
        bh = s(26)
        hot = hover is not None and c["b1"] <= hover <= c["b2"] and not busy
        self._held_pill(cv, x + c["b1"], mid - bh // 2, x + c["b2"], mid + bh // 2, "넣는 중" if busy else "벗기기",
                        not busy, hot, tags)

    def _held_row_bg(self, cv, x, y, w, h, hov, tags):
        """줄 바탕: 올리면 옅게 칠하고, 아래에 금 하나."""
        if hov:
            cv.create_rectangle(x, y, x + w, y + h, fill=self.HELD_HOVER, outline="", tags=tags)
        cv.create_line(x + U.h(4), y + h - 1, x + w - U.h(4), y + h - 1, fill=self.HELD_SEP, tags=tags)

    def _held_pill(self, cv, x1, y1, x2, y2, text, on, hot, tags):
        """줄 끝의 [벗기기] (DP 회색 단추 - 올리면 밝게, 벗기는 중이면 꺼진 단추)."""
        body, hi, line, ink = K.KINDS["gray" if on else "off"]
        K.button_shape(cv, x1, y1, x2, y2, hi if hot else body, line, tags=tags)
        cv.create_text((x1 + x2) // 2, (y1 + y2 - 2) // 2, text=text, fill=ink, font=font(10), anchor="center",
                       tags=tags)

    def _held_hit(self, x, w):
        c = self._held_cols(w)
        return c["b1"] <= x <= c["b2"]

    def _held_col(self, x):
        try:
            w = self.held_vl.cv.winfo_width()
        except tk.TclError:
            return 0
        return 1 if self._held_hit(x, w) else 0

    def _held_cursor(self, e):
        """손 모양은 [벗기기] 위에서만 (줄의 나머지는 눌러도 아무 일 없다)."""
        vl = self.held_vl
        i = vl.index_at(e.y)
        on = i is not None and self._held_col(e.x) == 1 and vl.rows[i][1].get("id") not in self.busy
        try:
            vl.cv.configure(cursor="hand2" if on else "")
        except tk.TclError:
            pass

    def _click_held(self, m, x, y, w):
        if self._held_hit(x, w) and abs(y - self.ROW_H // 2) <= U.h(16):
            self.unhold(m.get("id"))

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
        x0 = self._paint_left(cv, H)
        BH_ = self._band_height(cv, x0, W, H)
        self._paint_band(cv, x0, W, 0, BH_)
        ix1, iy1, ix2, iy2 = list_box(self, cv, x0, W, H, top=BH_)
        self._held_area(cv, ix1, iy1, ix2, iy2)
        self._toast_box = (x0, 0, W, BH_)
        self._paint_toast()
