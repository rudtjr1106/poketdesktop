# -*- coding: utf-8 -*-
"""포켓몬별 기술머신 창 (게시판 #1182).

포켓몬 관리 창의 '기술머신' 단추로 연다. 가방의 기술머신 칸(ui_tms)은 기술머신을 먼저 고르고 배울 포켓몬을
보여 줘서, 한 마리에게 무엇을 가르칠 수 있는지 알려면 기술머신을 하나씩 눌러 봐야 했다. 이 창은 거꾸로 -
고른 포켓몬이 배울 수 있는 **가진** 기술머신만 늘어놓는다 (서버 /api/tms/{pid} 의 usable). 무엇을 배울 수
있는지는 서버가 정한다 - 여기서는 받은 목록을 보여 주고 고른 것을 돌려줄 뿐이다. 가르치기(/api/tms/use)는
부르는 쪽(ui_box.do_tms)이 한다.

## 줄은 가방 기술머신 칸과 같은 모양

번호 · 이름 · 분류 · 타입 - ui_tms 의 왼쪽 줄과 같은 글(TYPE_KR · CAT_KR)과 분류 빛깔(MT.cat_color)이다. 이미 아는
기술은 흐리게 '이미 배움' 을 달고 고를 수 없다 (가방의 오른쪽 목록과 같은 말). 배울 수 있는 것을 위에, 이미 배운
것을 아래에 둔다. 고른 기술머신의 위력 · 설명은 목록 아래 한 칸에 (가방의 오른쪽 머리와 같은 줄).

## 기술이 네 개면 같은 창에서 잊을 기술까지 묻는다 (게시판 #1125)

떠올리기 창(ui_remember)과 같다. 창을 닫고 바로 '무엇을 버릴까' 창을 띄우면 맥에서 그 두 번째 창이 안 보였다.
그래서 '가르치기' 를 누르면 창을 닫지 않고 이 창의 내용이 잊을 기술 고르기로 바뀐다 (step "forget"). 그 단계의
기술 판 · 창 크기 맞추기는 '무엇을 버릴까' 창(ui_learn.ForgetAsk)을 물려받는다 - 테마도 그 판을 바꾼다
(skins/dp/tm_for_mon.py, 떠올리기 창과 같은 판).

## 고르기 전에 누르면 까닭을 적는다

말없이 무시하면 고장으로 읽힌다 (떠올리기 · 버릴까 창과 같다).
"""
import tkinter as tk

from common import movetext as MT
from common.korean import natural

from . import skins
from . import ui_common as U
from . import ui_tms as TM
from .ui_learn import MIN_H, SCREEN_PAD, W, ForgetAsk
from .ui_remember import MAX_H, SCREEN_SHARE

TITLE = "기술머신"
EMPTY = "이 포켓몬이 배울 수 있는 기술머신이 없습니다."
KNOWN = "이미 배움"
ALL_KNOWN = "가진 기술머신은 모두 이미 배웠습니다."
INFO_IDLE = "기술머신을 누르면 위력과 설명이 여기에 나옵니다."


def sub_text(usable, can_learn=None):
    """제목 아래 한 줄: 배울 수 있는 것 중 몇 개를 가졌나 (can_learn = 서버의 canLearn, 안 가진 것까지)."""
    n = len(usable or [])
    if can_learn is not None and int(can_learn) >= n:
        if not int(can_learn):
            return "기술머신으로 배울 수 있는 기술이 없는 포켓몬입니다."
        head = "배울 수 있는 기술머신 %d개 중 %d개를 가졌습니다." % (int(can_learn), n)
    else:
        head = "가진 기술머신 중 %d개를 배울 수 있습니다." % n
    return (head + " 기술머신은 써도 없어지지 않습니다.") if n else head


@skins.skinnable
class TmForMonAsk(ForgetAsk):
    """가르칠 기술머신 하나를 고르게 한다. result 는 기술머신 번호, 안 고르면 None.

    known(지금 아는 기술)이 네 개면 '가르치기' 를 눌렀을 때 창을 닫지 않고 같은 창에서 잊을 기술을 묻는다
    (step "forget"). 그 답은 self.forget - 잊을 기술, 또는 "" (새 기술 쪽을 골랐다 = 안 가르친다).
    """

    def __init__(self, parent, mon_name, usable, known, dex=None, can_learn=None):
        self.result = None
        self.forget = None
        self.new = None              # 잊을 기술 단계에서 배울 기술 (내부 이름)
        self.known = []
        self.known_now = list(known or [])
        self.step = "pick"
        self.mon_name = mon_name
        self.dex = dex
        self.picked = None           # 잊을 기술 단계에서 고른 기술
        self.tm = None               # 고른 기술머신 번호
        self.rows = {}               # 잊을 기술 단계의 기술 판 (ForgetAsk._plate)
        self.tm_rows = {}            # {번호: (줄, 칠할 위젯들, 이름, 이미 배움)}
        self.parent = parent
        # 배울 수 있는 것을 위에, 이미 배운 것을 아래에 (각각 번호 차례)
        self.usable = sorted(usable or [], key=lambda t: (bool(t.get("known")), int(t["no"])))
        self.by_no = dict((t["no"], t) for t in self.usable)
        open_ = [t for t in self.usable if not t.get("known")]

        self.win = tk.Toplevel(parent)
        U.style_window(self.win, TITLE, W, MIN_H)
        U.apply_theme(self.win)
        self.win.configure(bg=U.BG, highlightthickness=2, highlightbackground=U.LINE2)

        U.dialog_bar(self.win, TITLE)

        f = tk.Frame(self.win, bg=U.BG)
        f.pack(fill="both", expand=True, padx=18, pady=(14, 14))

        self.title_lbl = tk.Label(f, text=natural("%s이(가) 배울 수 있는 기술머신" % mon_name),
                                  bg=U.BG, fg=U.FG, font=U.FONT_B, wraplength=W - 60, justify="left")
        self.title_lbl.pack(anchor="w")
        self.sub_lbl = tk.Label(f, text=sub_text(self.usable, can_learn), bg=U.BG, fg=U.FG_DIM,
                                font=U.FONT_S, wraplength=W - 60, justify="left")
        self.sub_lbl.pack(anchor="w", pady=(4, 0))
        tk.Frame(f, bg=U.BG, height=U.h(10)).pack(fill="x")

        # 단추를 먼저 담는다 (ForgetAsk 와 같은 까닭 - 굴러가는 칸이 자리를 다 먹고 단추를 밀어내지 않게).
        row = tk.Frame(f, bg=U.BG)
        row.pack(side="bottom", fill="x", pady=(14, 0))
        if open_:
            self.ok_btn = U.PushButton(row, "가르치기", self._ok, height=34, font=U.FONT_B)
        else:
            self.ok_btn = U.ghost_button(row, "닫기", self._cancel, height=34)
        self.ok_btn.pack(side="right")
        self._hint_label(row)

        # 고른 기술머신의 타입 · 분류 · 위력 ... / 설명 (가방 기술머신 칸 오른쪽 머리와 같은 줄)
        self.info = tk.Frame(f, bg=U.BG)
        self.info_stat = tk.Label(self.info, text=INFO_IDLE, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS,
                                  anchor="w", justify="left")
        self.info_stat.pack(fill="x")
        self.info_desc = tk.Label(self.info, text="", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS,
                                  anchor="w", justify="left")
        self.info_desc.pack(fill="x", pady=(2, 0))
        U.wrap_to_width(self.info_desc)
        if open_:
            self.info.pack(side="bottom", fill="x", pady=(10, 0))

        from .ui_bag import _scroller
        self.canvas, self.box = _scroller(f, U.BG)
        self._wheel()
        if self.usable:
            for t in self.usable:
                self._tm_row(self.box, t)
            if not open_:
                self._hint(ALL_KNOWN)
        else:
            tk.Label(self.box, text=EMPTY, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S,
                     justify="left").pack(anchor="w", pady=8)

        self.win.protocol("WM_DELETE_WINDOW", self._cancel)
        self._fit()

    def _cap(self):
        # 떠올리기 창과 같은 상한 - 기술머신이 수십 개여도 화면을 다 덮지 않고 굴려서 본다
        sh = self.win.winfo_screenheight()
        return max(MIN_H, min(sh - SCREEN_PAD, MAX_H, int(sh * SCREEN_SHARE)))

    # ---------------- 기술머신 줄 (ui_tms 의 왼쪽 줄과 같은 모양) ----------------
    def _tm_row(self, parent, t):
        known = bool(t.get("known"))
        f = tk.Frame(parent, bg=U.BG, height=TM.ROW_H)
        f.pack(fill="x")
        f.pack_propagate(False)
        no = tk.Label(f, text="%03d" % int(t["no"]), bg=U.BG, fg=U.LINE2 if known else U.FG_FAINT,
                      font=U.FONT_XS, width=4, anchor="w")
        no.pack(side="left", padx=(12, 4))
        nm = tk.Label(f, text=t.get("kr") or self._kr(t.get("move")), bg=U.BG,
                      fg=U.FG_FAINT if known else U.FG, font=U.FONT_S if known else U.FONT, anchor="w")
        nm.pack(side="left")
        ty = tk.Label(f, text=TM.TYPE_KR.get(t.get("type"), t.get("type") or ""), bg=U.BG,
                      fg=U.LINE2 if known else U.FG_FAINT, font=U.FONT_XS, anchor="e")
        ty.pack(side="right", padx=(0, 12))
        ct = tk.Label(f, text=TM.CAT_KR.get(t.get("cat"), t.get("cat") or ""), bg=U.BG,
                      fg=U.LINE2 if known else MT.cat_color(t), font=U.FONT_XS, anchor="e")
        ct.pack(side="right", padx=(0, 8))
        parts = [f, no, nm, ty, ct]
        if known:
            note = tk.Label(f, text=KNOWN, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w")
            note.pack(side="left", padx=(8, 0))
            parts.append(note)
        else:
            for w in parts:
                w.bind("<Button-1>", lambda _e, n=t["no"]: self.pick_tm(n))
                w.configure(cursor="hand2")
        self.tm_rows[t["no"]] = (f, parts, nm, known)
        return f

    def _mark_tm(self, n):
        """n 번 줄을 고름에 맞춰 칠한다 (가방 기술머신 칸의 _mark 와 같은 빛깔)."""
        got = self.tm_rows.get(n)
        if got is None:
            return
        f, parts, nm, known = got
        on = (n == self.tm)
        bg = U.ACCENT_SOFT if on else U.BG
        for w in parts:
            w.configure(bg=bg)
        nm.configure(fg=U.ACCENT_TEXT if on else (U.FG_FAINT if known else U.FG))

    def _show_info(self, t):
        md = self._md(t.get("move"))
        bits = [TM.TYPE_KR.get(t.get("type"), t.get("type") or ""), TM.CAT_KR.get(t.get("cat"), t.get("cat") or "")]
        bits += MT.stat_bits(md, with_cat=False) if md else []
        self.info_stat.configure(text=MT.SEP.join(b for b in bits if b))
        self.info_desc.configure(text=MT.desc(md) if md else "")

    def pick_tm(self, no):
        """기술머신 줄을 눌렀다. 이미 배운 것 · 잊을 기술 단계에서는 아무것도 안 한다."""
        t = self.by_no.get(no)
        if self.step != "pick" or t is None or t.get("known"):
            return
        prev, self.tm = self.tm, no
        for n in set((prev, no)):
            self._mark_tm(n)
        self._show_info(t)
        if len(self.known_now) >= 4:
            self._hint("기술이 네 개입니다. '가르치기' 를 누르면 잊을 기술을 고릅니다.")
        else:
            self._hint(natural("%s을(를) 가르칩니다." % (t.get("kr") or self._kr(t.get("move")))))

    # ---------------- 잊을 기술 (같은 창, 게시판 #1125) ----------------
    def _to_forget(self, no):
        """기술이 네 개다. 창을 닫지 않고 내용을 '무엇을 잊을까' 로 바꾼다 (떠올리기 창과 같다)."""
        t = self.by_no[no]
        mv = t["move"]
        self.step = "forget"
        self.new = mv
        self.picked = None
        self.rows = {}
        self.tm_rows = {}
        for w in self.box.winfo_children():
            w.destroy()
        kr = t.get("kr") or self._kr(mv)
        self.title_lbl.configure(text=natural("%s이(가) %s을(를) 배우려 합니다." % (self.mon_name, kr)))
        self.sub_lbl.configure(text="기술은 네 개까지입니다. 잊을 기술을 고르세요.")
        self.info.pack_forget()
        for m in self.known_now:
            self._row(self.box, m, is_new=False)
        tk.Frame(self.box, bg=U.LINE, height=U.h(1)).pack(fill="x", pady=6)
        self._plate(self.box, mv, kr, "기술머신%03d" % int(no), U.ACCENT)
        self.ok_btn.configure(text="결정")
        self._hint("")
        try:
            self.canvas.yview_moveto(0)
        except Exception:                                  # noqa: BLE001
            pass
        self._fit()

    def _pick(self, mv):
        """잊을 기술 단계의 기술 판을 눌렀다."""
        if self.step != "forget":
            return
        self.picked = mv
        self._paint_pick(mv)
        if mv == self.new:
            self._hint("이 기술을 배우지 않습니다.", U.ACCENT)
        else:
            self._hint(natural("%s을(를) 잊고 %s을(를) 배웁니다." % (self._kr(mv), self._kr(self.new))))

    def _ok_forget(self):
        if self.picked is None:
            return self._hint("잊을 기술을 눌러서 고르세요.", U.ACCENT)
        # 새 기술 쪽을 고르면 '안 가르친다' 는 뜻이다.
        self.forget = "" if self.picked == self.new else self.picked
        self.result = self.tm
        self.win.destroy()

    # ---------------- 답 ----------------
    def _ok(self):
        if self.step == "forget":
            return self._ok_forget()
        if self.tm is None:
            return self._hint("가르칠 기술머신을 눌러서 고르세요.", U.ACCENT)
        if len(self.known_now) >= 4:
            return self._to_forget(self.tm)
        self.forget = ""
        self.result = self.tm
        self.win.destroy()


def ask_tm_for_mon(parent, mon_name, usable, known, dex=None, can_learn=None):
    """가르칠 기술머신과 (네 개면) 잊을 기술을 **한 창에서** 묻는다.

      (24, "")         자리가 있다 - 그냥 가르친다
      (24, "FLAIL")    FLAIL 을 잊고 가르친다
      False            잊을 기술 단계에서 닫았거나 새 기술 쪽을 골랐다 (안 가르친다)
      None             처음 단계에서 창을 닫았다. 아무것도 하지 않는다.
    """
    d = TmForMonAsk(parent, mon_name, usable, known, dex, can_learn)
    no = d.show()
    if d.step == "forget":
        if no is None or not d.forget:
            return False
        return no, d.forget
    if no is None:
        return None
    return no, ""
