# -*- coding: utf-8 -*-
"""랜덤 배틀컵: 뽑은 포켓몬의 기술 · 도구를 고르는 창 (시즌 9, 2027-01-01 사용자 '포켓몬만 확정이고 기술들은 유저가 직접').

    위      포켓몬 · 성격과 노력치 (기술에 맞춰 저절로 바뀐다 - common/cup.py fit, 서버와 같은 계산)
    가운데  기술 네 칸 + 도구 한 칸. 칸을 누르면 그 칸이 금색이 되고, 아래 목록에서 누른 것이 그 칸에 들어간다
    아래    [기술 | 도구] 목록 - 찾기 · 타입 · 분류 · 정렬. 보이는 줄만 만든다 (뮤는 기술이 335개)

저장을 눌러야 서버에 간다 (POST /api/cup/build). 안 되면 까닭을 적고 창은 그대로 둔다.
"""
import tkinter as tk

from common import cup as CUP
from common import held as H
from common import movetext as MT
from common import pokelogic as P
from common.korean import natural

from . import box_filter, item_icons, sprite_cache, sprites
from . import ui_common as U
from .ui_common import run_async

TITLE = "기술 · 도구 바꾸기"
W, HEIGHT = 900, 700
ICON = 28
SORTS = (("type", "타입순"), ("power", "위력순"), ("name", "이름순"), ("cat", "분류순"))
SORT_KR = dict(SORTS)
CATS = (("physical", "물리"), ("special", "특수"), ("status", "변화"))
CAT_ORDER = dict((k, i) for i, (k, _kr) in enumerate(CATS))
SHORT = {"hp": "HP", "atk": "공격", "def": "방어", "spa": "특공", "spd": "특방", "spe": "스피드"}


# ---------------------------------------------------------------- 순수 (검사가 바로 본다)
def spread_text(nature, evs):
    """'성격 겁쟁이 (스피드↑ 공격↓)   노력치 특공 252 · 스피드 252 · HP 6'."""
    n = P.NATURE_BY_NAME.get(nature) or ("", None, None, nature or "?")
    up = " (%s↑ %s↓)" % (SHORT[n[1]], SHORT[n[2]]) if n[1] and n[2] and n[1] != n[2] else ""
    pts = sorted(((v, k) for k, v in (evs or {}).items() if v), key=lambda x: (-x[0], list(SHORT).index(x[1])))
    return "성격 %s%s   노력치 %s" % (n[3], up, " · ".join("%s %d" % (SHORT[k], v) for v, k in pts) or "없음")


def sort_moves(dex, keys, how, own=(), rec=()):
    """기술 목록의 차례. 타입순은 이 포켓몬의 타입이 맨 앞이다."""
    types = list(own) + [t for t in getattr(dex, "types", {}) if t not in own]

    def power(m):
        return -(m.get("power") or 0) if not MT.is_status(m) else 1

    def key(k):
        m = dex.move(k)
        name = m.get("kr") or k
        if how == "power":
            return power(m), name
        if how == "name":
            return (name,)
        if how == "cat":
            return CAT_ORDER.get(m.get("cat"), 9), power(m), name
        t = m.get("type")
        return types.index(t) if t in types else 99, power(m), name
    return sorted((k for k in keys if dex.move(k)), key=key)


def find_moves(dex, keys, q="", type_=None, cat=None):
    """찾는 말 · 타입 · 분류에 맞는 기술. 이름에 없으면 설명에서 찾는다 ('회복' · '선제')."""
    q = box_filter._norm(q)
    out = [k for k in keys if (not type_ or dex.move(k).get("type") == type_) and (not cat or dex.move(k).get("cat") == cat)]
    if not q:
        return out
    named = [k for k in out if q in box_filter._norm(dex.move(k).get("kr")) or q in k.lower()]
    return named or [k for k in out if q in box_filter._norm(dex.move(k).get("desc"))]


def find_items(items, q="", group=None):
    q = box_filter._norm(q)
    out = [it for it in items if not group or it.get("group") == group]
    if not q:
        return out
    named = [it for it in out if q in box_filter._norm(it.get("kr")) or q in it["id"].lower()]
    return named or [it for it in out if q in box_filter._norm(it.get("note"))]


def recommended_item(rec, items, now):
    """추천 도구 가운데 동료가 안 지닌 첫 번째. 다 지니고 있으면 지금 것 그대로."""
    by = dict((it["id"], it.get("by")) for it in items)
    return next((k for k in rec.get("items") or [] if k in by and by[k] is None), now)


# ---------------------------------------------------------------- 목록의 줄
class _Row(object):
    """누를 수 있는 두 줄짜리 칸."""

    def __init__(self, parent, pick):
        self.data = None
        self.f = tk.Frame(parent, bg=U.BG)
        self.box = tk.Frame(self.f, bg=U.BG2, highlightthickness=1, highlightbackground=U.LINE)
        self.box.pack(fill="both", expand=True, pady=(0, 3), padx=(0, 4))
        self.side = tk.Label(self.box, text="", bg=U.BG2, fg=U.ACCENT, font=U.FONT_XS, anchor="e")
        self.side.pack(side="right", padx=(6, 10))
        self.build()
        self._hook(self.f, pick)

    def _hook(self, w, pick):
        w.bind("<Button-1>", lambda _e: pick(self.data))
        try:
            w.configure(cursor="hand2")
        except tk.TclError:
            pass
        for c in w.winfo_children():
            self._hook(c, pick)

    def paint(self, on, side="", side_fg=None):
        bg = U.ACCENT_SOFT if on else U.BG2
        self.box.configure(bg=bg, highlightbackground=U.ACCENT if on else U.LINE)
        for w in self.plain:
            w.configure(bg=bg)
        self.name.configure(fg=U.ACCENT_TEXT if on else U.FG)
        self.side.configure(bg=bg, text=side, fg=U.ACCENT_TEXT if on else (side_fg or U.FG_FAINT))


class MoveRow(_Row):
    def __init__(self, parent, win):
        self.win = win
        _Row.__init__(self, parent, win.pick_move)

    def build(self):
        self.type = tk.Label(self.box, text="", font=U.FONT_XS, width=6, fg="#14141a")
        self.type.pack(side="left", padx=(8, 10))
        mid = tk.Frame(self.box, bg=U.BG2)
        mid.pack(side="left", fill="both", expand=True, pady=3)
        top = tk.Frame(mid, bg=U.BG2)
        top.pack(fill="x")
        self.name = tk.Label(top, text="", bg=U.BG2, fg=U.FG, font=U.FONT_B, anchor="w")
        self.name.pack(side="left")
        self.cat = tk.Label(top, text="", bg=U.BG2, font=U.FONT_XS)
        self.cat.pack(side="left", padx=(8, 0))
        self.stat = tk.Label(top, text="", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS)
        self.stat.pack(side="left", padx=(6, 0))
        self.desc = tk.Label(mid, text="", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS, anchor="w")
        self.desc.pack(fill="x")
        self.plain = (mid, top, self.name, self.cat, self.stat, self.desc)

    def bind(self, key):
        self.data = key
        w, m = self.win, self.win.dex.move(key)
        self.type.configure(text=w.dex.type_name(m["type"]), bg=U.TYPE_COLOR.get(m["type"], U.BG3))
        self.name.configure(text=m.get("kr") or key)
        self.cat.configure(text=MT.cat_name(m), fg=MT.cat_color(m))
        self.stat.configure(text=MT.SEP.join(MT.stat_bits(m, with_cat=False)))
        self.desc.configure(text=MT.desc(m))
        at = w.moves.index(key) + 1 if key in w.moves else 0
        self.paint(bool(at), "%d번 칸" % at if at else ("추천" if key in w.rec["moves"] else ""), U.GOOD)


class ItemRow(_Row):
    def __init__(self, parent, win):
        self.win = win
        _Row.__init__(self, parent, win.pick_item)

    def build(self):
        self.icon = tk.Label(self.box, bg=U.BG2, image=self.win.blank, width=U.h(ICON) + 4, height=U.h(ICON))
        self.icon.pack(side="left", padx=(6, 8))
        mid = tk.Frame(self.box, bg=U.BG2)
        mid.pack(side="left", fill="both", expand=True, pady=3)
        top = tk.Frame(mid, bg=U.BG2)
        top.pack(fill="x")
        self.name = tk.Label(top, text="", bg=U.BG2, fg=U.FG, font=U.FONT_B, anchor="w")
        self.name.pack(side="left")
        self.group = tk.Label(top, text="", bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_XS)
        self.group.pack(side="left", padx=(8, 0))
        self.note = tk.Label(mid, text="", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS, anchor="w")
        self.note.pack(fill="x")
        self.plain = (self.icon, mid, top, self.name, self.group, self.note)

    def bind(self, it):
        self.data = it
        w = self.win
        none = it["id"] is None
        self.icon.configure(image=(None if none else item_icons.photo(it["id"], U.h(ICON))) or w.blank)
        self.name.configure(text=it["kr"])
        self.group.configure(text="" if none else H.group_kr(it.get("group")))
        self.note.configure(text=it.get("note") or "")
        on, who = it["id"] == w.held, w.holder_name(it)
        side = "고름" if on else natural("%s이(가) 지님" % who) if who else "추천" if it["id"] in w.rec["items"] else ""
        self.paint(on, side, U.FG_DIM if who else U.GOOD)


# ---------------------------------------------------------------- 창
class BuildWindow(object):

    def __init__(self, app, idx, team, on_done):
        self.app = app
        self.root = app.root
        self.dex = app.dex
        self.idx, self.team = int(idx), list(team)
        self.on_done = on_done
        self.alive = True
        self.ready = False               # 서버의 답을 받아 칸을 그렸다
        self._busy = False
        self.mode = "moves"
        self.slot = 0                    # 고른 기술 칸
        self.moves, self.held = [], None
        self.rec, self.items, self.can = {"moves": [], "items": []}, [], []
        self.f_type = self.f_cat = self.f_group = None
        self.sort_by = "type"
        self.photo = None
        self.win = tk.Toplevel(self.root)
        U.style_window(self.win, TITLE, U.wide(W), U.h(HEIGHT))
        U.apply_theme(self.win)
        self.win.configure(bg=U.BG, highlightthickness=2, highlightbackground=U.LINE2)
        self.win.protocol("WM_DELETE_WINDOW", self.ask_close)
        self.win.bind("<Escape>", lambda _e: self.ask_close())
        U.install_wheel(self.win)
        self.blank = tk.PhotoImage(master=self.win, width=1, height=1)
        self.q = tk.StringVar(self.win)
        self.q.trace_add("write", lambda *_a: self._fill(top=True))
        U.dialog_bar(self.win, TITLE)
        self._footer()                   # 단추를 먼저 담는다 - 화면이 낮거나 글자가 커도 목록만 줄어든다
        self._head()
        self.slots_box = tk.Frame(self.win, bg=U.BG)
        self.slots_box.pack(fill="x", padx=16, pady=(10, 0))
        self.tools = tk.Frame(self.win, bg=U.BG)
        self.tools.pack(fill="x", padx=16, pady=(12, 6))
        self.empty = tk.Label(self.win, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S)
        height = U.h(46)
        self.list = U.VirtualList(self.win, {"move": (height, lambda p: MoveRow(p, self)),
                                             "item": (height, lambda p: ItemRow(p, self))}, bg=U.BG)
        self.list.pack(fill="both", expand=True, padx=(16, 8), pady=(0, 4))
        self.load()

    # ---------------- 짓기 ----------------
    def _footer(self):
        bar = tk.Frame(self.win, bg=U.BG)
        bar.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        self.ok_btn = U.PushButton(bar, "저장", self.save, height=U.h(38))
        self.ok_btn.pack(side="right")
        self.ok_btn.configure(state="disabled")
        self.rec_btn = U.ghost_button(bar, "추천으로", self.recommend, height=U.h(38))
        self.rec_btn.pack(side="right", padx=(0, 10))
        self.status = tk.Label(bar, text="불러오는 중...", bg=U.BG, fg=U.FG_DIM, font=U.FONT_S, anchor="w", justify="left")
        self.status.pack(side="left", fill="x", expand=True, padx=(0, 12))
        U.wrap_to_width(self.status)

    def _head(self):
        m = self.team[self.idx]
        row = tk.Frame(self.win, bg=U.BG)
        row.pack(fill="x", padx=16, pady=(10, 0))
        self.art = tk.Label(row, bg=U.BG, image=self.blank, width=U.h(72), height=U.h(60))
        self.art.pack(side="left", padx=(0, 12))
        mid = tk.Frame(row, bg=U.BG)
        mid.pack(side="left", fill="x", expand=True)
        top = tk.Frame(mid, bg=U.BG)
        top.pack(fill="x")
        tk.Label(top, text=m.get("name") or m.get("species") or "?", bg=U.BG, fg=U.FG, font=U.FONT_H).pack(side="left")
        for kr, tid in zip(m.get("types") or [], m.get("typeIds") or []):
            U.type_chip(top, kr, tid).pack(side="left", padx=(8, 0))
        tk.Label(top, text="특성 %s" % (m.get("abilityKr") or "?"), bg=U.BG, fg=U.FG_DIM, font=U.FONT_S).pack(side="left", padx=(10, 0))
        self.spread = tk.Label(mid, text=spread_text(m.get("nature"), m.get("evs")), bg=U.BG, fg=U.FG, font=U.FONT_S, anchor="w",
                               justify="left")
        self.spread.pack(fill="x", pady=(4, 0))
        U.wrap_to_width(self.spread)
        tk.Label(mid, text="성격과 노력치는 고른 기술에 맞춰 저절로 바뀝니다.", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS,
                 anchor="w").pack(fill="x")

        def work():
            path = sprite_cache.ensure(self.app.api, m.get("num"), False)
            if not path:
                return None
            an = sprites.load_animation(path, U.h(58), 0.2, 4.0, max_frames=1, max_size=(U.h(70), U.h(58)))
            return sprites.to_rgba(an.frames[sprites.LEFT][0], an.key)

        def done(img, err):
            if self.alive and not err and img is not None:
                from PIL import ImageTk
                self.photo = ImageTk.PhotoImage(img, master=self.win)
                self.art.configure(image=self.photo)
        run_async(self.root, work, done)

    def _slot_plate(self, col, on, pick, number, name, fill_sub):
        f = tk.Frame(self.slots_box, bg=U.ACCENT_SOFT if on else U.BG2, highlightthickness=2,
                     highlightbackground=U.ACCENT if on else U.LINE)
        f.grid(row=0, column=col, sticky="nsew", padx=(0, 8 if col < 4 else 0))
        bg = f["bg"]
        tk.Label(f, text=number, bg=bg, fg=U.ACCENT_TEXT if on else U.FG_FAINT, font=U.FONT_XS, anchor="w").pack(
            fill="x", padx=10, pady=(6, 0))
        lab = tk.Label(f, text=name, bg=bg, fg=U.FG, font=U.FONT_B, anchor="w", justify="left")
        lab.pack(fill="x", padx=10)
        U.wrap_to_width(lab)
        sub = tk.Frame(f, bg=bg)
        sub.pack(fill="x", padx=10, pady=(2, 8))
        fill_sub(sub, bg)
        stack = [f]
        while stack:
            w = stack.pop()
            w.bind("<Button-1>", lambda _e: pick())
            w.configure(cursor="hand2")
            stack.extend(w.winfo_children())
        return f

    def _paint_slots(self):
        for w in self.slots_box.winfo_children():
            w.destroy()
        for c in range(5):
            self.slots_box.grid_columnconfigure(c, weight=1, uniform="slot")
        self.plates = []
        for i, k in enumerate(self.moves):
            m = self.dex.move(k) or {}

            def sub(box, bg, m=m):
                U.type_chip(box, self.dex.type_name(m.get("type")), m.get("type")).pack(side="left")
                tk.Label(box, text=MT.short_line(m), bg=bg, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left", padx=(6, 0))
            self.plates.append(self._slot_plate(i, self.mode == "moves" and i == self.slot, lambda n=i: self.choose_slot(n),
                                                "기술 %d" % (i + 1), m.get("kr") or k, sub))
        it = self._item(self.held)

        def item_sub(box, bg):
            ph = item_icons.photo(self.held, U.h(20)) if self.held else None
            if ph is not None:
                tk.Label(box, image=ph, bg=bg).pack(side="left", padx=(0, 6))
            tk.Label(box, text=H.group_kr(it.get("group")) if self.held else "눌러서 고르기", bg=bg, fg=U.FG_DIM,
                     font=U.FONT_XS).pack(side="left")
        self.plates.append(self._slot_plate(4, self.mode == "items", lambda: self.set_mode("items"), "도구", it["kr"], item_sub))

    def _paint_tools(self):
        for w in self.tools.winfo_children():
            w.destroy()
        self.seg = U.Segmented(self.tools, [("moves", "기술"), ("items", "도구")], self.mode, self.set_mode)
        self.seg.frame.pack(side="left")
        box = U.entry(self.tools, self.q, width=14)
        box.entry.pack_configure(pady=4)
        tk.Label(self.tools, text="찾기", bg=U.BG, fg=U.FG_DIM, font=U.FONT_S).pack(side="left", padx=(14, 6))
        box.pack(side="left")
        self.find = box.entry
        self.btns = {}
        todo = (("sort", self._sort_menu), ("cat", self._cat_menu), ("type", self._type_menu)) if self.mode == "moves" else (
            ("group", self._group_menu),)
        for key, cmd in todo:
            b = self.btns[key] = U.ghost_button(self.tools, self._tool_text(key), cmd, height=U.h(30))
            b.pack(side="right", padx=(8, 0))

    def _tool_text(self, key):
        return {"sort": "정렬: %s" % SORT_KR[self.sort_by],
                "cat": "분류: %s" % dict(CATS).get(self.f_cat, "전체"),
                "type": "타입: %s" % (self.dex.type_name(self.f_type) if self.f_type else "전체"),
                "group": "종류: %s" % (H.group_kr(self.f_group) if self.f_group else "전체")}[key]

    # ---------------- 메뉴 ----------------
    def _menu(self, key, attr, rows):
        def put(v):
            setattr(self, attr, v)
            if self.alive:
                self.btns[key].configure(text=self._tool_text(key))
                self._fill(top=True)
        w = self.btns[key].holder
        return U.ScrollMenu(self.root, [{"text": text, "checked": getattr(self, attr) == v, "command": lambda x=v: put(x)}
                                        for v, text in rows], w.winfo_rootx(), w.winfo_rooty() + w.winfo_height() + 2)

    def _sort_menu(self):
        return self._menu("sort", "sort_by", SORTS)

    def _cat_menu(self):
        return self._menu("cat", "f_cat", ((None, "전체"),) + CATS)

    def _type_menu(self):
        own = self.team[self.idx].get("typeIds") or []
        have = set(self.dex.move(k).get("type") for k in self.can)
        order = list(own) + [t for t in self.dex.types if t not in own]
        return self._menu("type", "f_type", [(None, "전체")] + [(t, self.dex.type_name(t)) for t in order if t in have])

    def _group_menu(self):
        have = set(it.get("group") for it in self.items)
        return self._menu("group", "f_group", [(None, "전체")] + [(k, kr) for k, kr in H.GROUPS if k in have])

    # ---------------- 서버 ----------------
    def load(self):
        def done(r, err):
            if not self.alive:
                return
            if err or self.dex is None:
                return self.say(getattr(err, "message", str(err)) if err else "도감을 아직 못 받았습니다. 잠시 뒤에 다시 열어 주세요.", U.DANGER)
            self.can = [k for k in r["moves"] if self.dex.move(k)]
            self.rec, self.items = r["rec"], r["items"]
            self.moves = [m["key"] for m in r["mon"]["moves"]]
            self.held = r["mon"].get("held")
            self._was = (set(self.moves), self.held)
            self._was_order = list(self.moves)
            self.ready = True
            self._paint_tools()
            self._changed()
            self._fill(top=True)
            self._icons()
        run_async(self.root, lambda: self.app.api.cup_choices(self.idx), done)

    def _icons(self):
        """도구 그림을 받아 둔다. 오면 보이는 줄만 다시 칠한다."""
        ids = [it["id"] for it in self.items]

        def done(_r, _err):
            if self.alive:
                self._paint_slots()
                self.list.refresh()
        run_async(self.root, lambda: item_icons.prefetch(self.app.api, ids, (U.h(ICON), U.h(20))), done)

    def save(self):
        if not self.ready or self._busy:
            return
        try:
            CUP.check_moves(self.dex, set(self.can), self.moves)
        except ValueError as e:
            return self.say(str(e), U.DANGER)
        self._busy = True
        self.say("저장하는 중...")
        moves, held = list(self.moves), self.held

        def done(r, err):
            self._busy = False
            if not self.alive:
                return
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            self.close(r)
        run_async(self.root, lambda: self.app.api.cup_build(self.idx, moves, held), done)

    # ---------------- 고르기 ----------------
    def set_mode(self, mode):
        if not self.ready or mode == self.mode:
            return
        self.mode = mode
        if self.q.get():
            self.q.set("")
        self._paint_tools()
        self._paint_slots()
        self._fill(top=True)

    def choose_slot(self, i):
        self.slot = i
        if self.mode != "moves":
            return self.set_mode("moves")
        self._paint_slots()

    def pick_move(self, key):
        """목록의 기술을 눌렀다: 고른 칸에 넣는다. 이미 든 기술이면 그 칸을 고른다."""
        if key in self.moves:
            return self.choose_slot(self.moves.index(key))
        self.moves[self.slot] = key
        self._changed()
        self.list.refresh()

    def pick_item(self, it):
        self.held = it["id"]
        self._changed()
        self.list.refresh()
        who = self.holder_name(it)
        if who:
            self.say(natural("%s이(가) 지닌 도구입니다. 저장하면 %s은(는) 다른 도구를 지닙니다." % (who, who)), U.ACCENT)

    def recommend(self):
        if not self.ready:
            return
        self.moves = list(self.rec["moves"])
        self.held = recommended_item(self.rec, self.items, self.held)
        self._changed()
        self.list.refresh()

    def dirty(self):
        return self.ready and (self._was_order != self.moves or self._was[1] != self.held)

    def _changed(self):
        """고른 것이 바뀌었다: 칸 · 성격과 노력치 · 저장 단추."""
        self._paint_slots()
        m = self.team[self.idx]
        sp = self.dex.get(m["species"])
        if sp is not None and len(self.moves) == CUP.MOVES:
            evs, nature = CUP.fit(self.dex, sp, self.rec, self.moves)
            self.spread.configure(text=spread_text(nature, evs))
        self.ok_btn.configure(state="normal" if self.dirty() else "disabled")
        self.say("저장을 누르면 다음 배틀부터 씁니다." if self.dirty() else "칸을 고르고 아래 목록에서 눌러 바꿉니다.")

    # ---------------- 목록 ----------------
    def _fill(self, top=False):
        if not self.ready or not self.alive:
            return
        q = self.q.get()
        if self.mode == "moves":
            own = self.team[self.idx].get("typeIds") or ()
            keys = find_moves(self.dex, sort_moves(self.dex, self.can, self.sort_by, own), q, self.f_type, self.f_cat)
            rows = [("move", k) for k in keys]
        else:
            rows = [("item", it) for it in find_items(self._items_in_order(), q, self.f_group)]
            if not q.strip() and not self.f_group:
                rows.insert(0, ("item", self._item(None)))
        self.list.set(rows, keep=not top)
        if rows:
            self.empty.place_forget()
        else:
            self.empty.configure(text="맞는 것이 없습니다.")
            self.empty.place(in_=self.list.holder, relx=0.5, y=U.h(40), anchor="n")

    def _items_in_order(self):
        """추천 도구가 먼저, 그다음은 종류별."""
        rec = self.rec["items"]
        groups = [k for k, _kr in H.GROUPS]
        return sorted(self.items, key=lambda it: (rec.index(it["id"]) if it["id"] in rec else 99,
                                                  groups.index(it["group"]) if it.get("group") in groups else 99, it["kr"]))

    def _item(self, item_id):
        if item_id is None:
            return {"id": None, "kr": "도구 없음", "note": "아무것도 지니지 않습니다.", "group": None, "by": None}
        return next((it for it in self.items if it["id"] == item_id),
                    {"id": item_id, "kr": self.team[self.idx].get("heldKr") or item_id, "note": "", "group": H.group(item_id), "by": None})

    def holder_name(self, it):
        by = it.get("by")
        return None if by is None or not 0 <= by < len(self.team) else self.team[by].get("name")

    # ---------------- 끝 ----------------
    def say(self, text, fg=None):
        try:
            self.status.configure(text=text, fg=fg or U.FG_DIM)
        except tk.TclError:
            pass

    def focus(self):
        try:
            self.win.lift()
            self.win.focus_force()
        except tk.TclError:
            pass

    def ask_close(self):
        if self.dirty() and not self._busy:
            from .ui_box import confirm
            if not confirm(self.win, "저장 안 함", "바꾼 기술과 도구를 저장하지 않고 닫을까요?", danger=False, ok_text="닫기"):
                return
        self.close()

    def close(self, state=None):
        if not self.alive:
            return
        self.alive = False
        U.close_all()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.photo = self.blank = None
        self.on_done(state)
