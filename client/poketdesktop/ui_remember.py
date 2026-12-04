# -*- coding: utf-8 -*-
"""기술 떠올리기 창.

레벨업으로 배울 수 있었던 기술(지금 레벨 이하)을 늘어놓고 하나를 고르게
한다. 한 번에 5,000원이고, 레벨업 때 자리가 없어 못 배운 기술은 공짜다.
무엇을 떠올릴 수 있는지와 값은 **서버가 정한다** - 여기서는 받은 목록을
보여주고 고른 것을 돌려줄 뿐이다.

## 무엇을 버릴지 묻는 창(ui_learn.ForgetAsk)과 한 몸

창 크기 맞추기(_fit)는 OS 마다 몇 px 씩 어긋나서 여러 번 고친 코드다.
같은 것을 또 만들면 한쪽만 고쳐지는 날이 온다. 그래서 그 창을 물려받고
내용(줄)과 답만 바꾼다.

## 기술이 네 개면 같은 창에서 잊을 기술까지 묻는다 (게시판 #1125)

예전에는 이 창을 닫고 바로 '무엇을 버릴까' 창(ask_forget)을 새로 띄웠다.
**맥(Darwin 27)에서는 그 두 번째 창이 안 보였다** - 떠올릴 기술을 고르고 '떠올리기'
를 누르면 창만 사라지고 아무 일도 없었다 (#683 · #688 · #728 · #1125, 서버에는 목록만
여러 번 오고 떠올리기 요청은 한 번도 안 왔다). 모달 창이 닫힌 바로 그 차례에 새 창을
띄우면 맥이 다음 창(허브)을 늦게 앞으로 올리면서 새 창을 덮는 것으로 본다.
그래서 **창을 새로 띄우지 않는다.** '떠올리기' 를 누르면 이 창의 내용이 잊을 기술
고르기로 바뀐다 (step "forget"). 레벨업 뒤의 '기술 배우기' 창은 앞에 닫히는 창이
없어서 맥에서도 잘 뜬다 - 그쪽은 그대로다.

## 고르기 전에 누르면 까닭을 적는다

말없이 무시하면 고장으로 읽힌다. 돈이 모자랄 때도 창을 닫지 않고
얼마가 모자란지 적는다.
"""
import tkinter as tk

from common.korean import natural

from . import skins
from . import ui_common as U
from .ui_learn import MIN_H, SCREEN_PAD, W, ForgetAsk

# 창 높이 상한. **화면을 꽉 채우지 않는다.** 떠올릴 기술은 스무 개가 넘기도
# 해서 '무엇을 버릴까' 창처럼 화면 높이까지 키우면 창이 화면을 다 덮고,
# 맥에서는 아래 '떠올리기' 단추가 Dock 뒤로 들어갔다. 줄 네 개쯤 보이는
# 높이로 두고 나머지는 굴려서 본다(휠이 먹는다). 600 으로 잡았더니 900px
# 화면의 3/4 라 여전히 컸다. 화면이 작으면 화면의 65% 까지만 쓴다.
MAX_H = U.h(520)
SCREEN_SHARE = 0.65


def won(n):
    """12345 -> '12,345'."""
    try:
        return "{:,}".format(int(n))
    except (TypeError, ValueError):
        return str(n)


def tag_text(entry):
    """줄 오른쪽 꼬리표. 언제 배우는 기술인지와 공짜인지."""
    lv = entry.get("level")
    if entry.get("form"):
        when = entry["form"]          # 그 모습이 될 때 배우는 기술 (워시로토무 - 하이드로펌프, 게시판 #279)
    elif lv is None:
        when = "배우려던 기술"
    elif int(lv) == 0:
        when = "진화"
    else:
        when = "Lv.%d" % int(lv)
    return "%s · 무료" % when if entry.get("free") else when


@skins.skinnable
class RememberAsk(ForgetAsk):
    """떠올릴 기술 하나를 고르게 한다. result 는 기술 내부 이름, 안 고르면 None.

    known(지금 아는 기술)이 네 개면 '떠올리기' 를 눌렀을 때 창을 닫지 않고 같은 창에서
    잊을 기술을 묻는다 (step "forget"). 그 답은 self.forget - 잊을 기술, 또는 "" (떠올릴
    기술 쪽을 골랐다 = 안 떠올린다).
    """

    def __init__(self, parent, mon_name, entries, cost, money, dex=None, known=None):
        self.result = None
        self.new = None
        self.known = []
        self.known_now = list(known or [])
        self.step = "pick"
        self.forget = None
        self.mon_name = mon_name
        self.dex = dex
        self.picked = None
        self.rows = {}
        self.parent = parent
        self.entries = dict((e["move"], e) for e in entries)
        self.cost = int(cost or 0)
        self.money = int(money or 0)

        self.win = tk.Toplevel(parent)
        U.style_window(self.win, "기술 떠올리기", W, MIN_H)
        U.apply_theme(self.win)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)

        U.dialog_bar(self.win, "기술 떠올리기")

        f = tk.Frame(self.win, bg=U.BG)
        f.pack(fill="both", expand=True, padx=18, pady=(14, 14))

        self.title_lbl = tk.Label(f, text=natural("%s이(가) 떠올릴 수 있는 기술" % mon_name),
                                  bg=U.BG, fg=U.FG, font=U.FONT_B, wraplength=W - 60,
                                  justify="left")
        self.title_lbl.pack(anchor="w")
        self.wallet = tk.Label(
            f, text="한 번에 %s원  ·  가진 돈 %s원" % (won(self.cost), won(self.money)),
            bg=U.BG, fg=U.FG_DIM, font=U.FONT_S, wraplength=W - 60,
            justify="left")
        self.wallet.pack(anchor="w", pady=(4, 0))
        if any(e.get("free") for e in entries):
            note = "레벨업 때 자리가 없어 아직 기다리는 기술은 무료입니다."
            if any(e.get("form") for e in entries):
                note = "지금 모습의 기술과 레벨업 때 자리가 없어 아직 기다리는 기술은 무료입니다."
            self.free_note = tk.Label(f, text=note,
                                      bg=U.BG, fg=U.GOOD, font=U.FONT_XS, wraplength=W - 60,
                                      justify="left")
            self.free_note.pack(anchor="w", pady=(2, 0))
        # 무료 기술이 없어도 적는다 - 버린 기술이 왜 무료가 아닌지 여기서 알 수 있게 (게시판 #420)
        self.lost_note = tk.Label(f, text="기술 배우기 창에서 버린(안 배운) 새 기술은 무료가 아닙니다.",
                                  bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, wraplength=W - 60,
                                  justify="left")
        self.lost_note.pack(anchor="w", pady=(2, 0))
        tk.Frame(f, bg=U.BG, height=U.h(10)).pack(fill="x")

        # 단추를 먼저 담는다 (ForgetAsk 와 같은 까닭 - 굴러가는 칸이 자리를
        # 다 먹고 단추를 밀어내지 않게).
        row = tk.Frame(f, bg=U.BG)
        row.pack(side="bottom", fill="x", pady=(14, 0))
        if entries:
            self.ok_btn = U.PushButton(row, "떠올리기", self._ok, height=34,
                                       font=U.FONT_B)
        else:
            self.ok_btn = U.ghost_button(row, "닫기", self._cancel, height=34)
        self.ok_btn.pack(side="right")
        self._hint_label(row)

        from .ui_bag import _scroller
        self.canvas, self.box = _scroller(f, U.BG)
        self._wheel()
        if entries:
            for e in entries:
                self._entry_row(self.box, e)
        else:
            tk.Label(self.box,
                     text="떠올릴 수 있는 기술이 없습니다.\n"
                          "레벨이 오르면 떠올릴 수 있는 기술이 늘어납니다.",
                     bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S,
                     justify="left").pack(anchor="w", pady=8)

        self.win.protocol("WM_DELETE_WINDOW", self._cancel)
        self._fit()

    def _cap(self):
        sh = self.win.winfo_screenheight()
        return max(MIN_H, min(sh - SCREEN_PAD, MAX_H, int(sh * SCREEN_SHARE)))

    # ---------------- 그리기 ----------------
    def _entry_row(self, parent, entry):
        mv = entry["move"]
        return self._plate(parent, mv, entry.get("kr") or self._kr(mv), tag_text(entry),
                           U.GOOD if entry.get("free") else U.FG_FAINT)

    def _short(self, entry):
        """이 기술을 떠올리는 데 모자란 돈. 공짜거나 넉넉하면 0."""
        if entry.get("free"):
            return 0
        return max(0, self.cost - self.money)

    # ---------------- 잊을 기술 (같은 창, 게시판 #1125) ----------------
    def _to_forget(self, mv):
        """기술이 네 개다. 창을 닫지 않고 내용을 '무엇을 잊을까' 로 바꾼다."""
        e = self.entries[mv]
        self.step = "forget"
        self.new = mv
        self.picked = None
        self.rows = {}
        for w in self.box.winfo_children():
            w.destroy()
        kr = e.get("kr") or self._kr(mv)
        self.title_lbl.configure(text=natural("%s이(가) %s을(를) 떠올리려 합니다." % (self.mon_name, kr)))
        pay = "무료" if e.get("free") else "%s원" % won(self.cost)
        self.wallet.configure(text="기술은 네 개까지입니다. 잊을 기술을 고르세요.  (%s)" % pay)
        for lbl in (getattr(self, "free_note", None), self.lost_note):
            if lbl is not None:
                lbl.pack_forget()
        for m in self.known_now:
            self._row(self.box, m, is_new=False)
        tk.Frame(self.box, bg=U.LINE, height=U.h(1)).pack(fill="x", pady=6)
        self._plate(self.box, mv, kr, "떠올릴 기술", U.ACCENT)
        self.ok_btn.configure(text="결정")
        self._hint("")
        try:
            self.canvas.yview_moveto(0)
        except Exception:                                  # noqa: BLE001
            pass
        self._fit()

    def _ok_forget(self):
        if self.picked is None:
            return self._hint("잊을 기술을 눌러서 고르세요.", U.ACCENT)
        # 떠올릴 기술 쪽을 고르면 '안 떠올린다' 는 뜻이다 (돈을 안 낸다).
        self.forget = "" if self.picked == self.new else self.picked
        self.result = self.new
        self.win.destroy()

    # ---------------- 답 ----------------
    def _pick(self, mv):
        if self.step == "forget":
            self.picked = mv
            self._paint_pick(mv)
            if mv == self.new:
                self._hint("이 기술을 떠올리지 않습니다. 돈은 들지 않습니다.", U.ACCENT)
            else:
                self._hint(natural("%s을(를) 잊고 떠올립니다." % self._kr(mv)))
            return
        ForgetAsk._pick(self, mv)
        e = self.entries[mv]
        short = self._short(e)
        if short:
            self._hint("골드가 %s원 모자랍니다." % won(short), U.DANGER)
        elif e.get("free"):
            self._hint("무료로 떠올립니다.", U.GOOD)
        else:
            self._hint("%s원을 냅니다." % won(self.cost))

    def _ok(self):
        if self.step == "forget":
            return self._ok_forget()
        if self.picked is None:
            return self._hint("떠올릴 기술을 눌러서 고르세요.", U.ACCENT)
        short = self._short(self.entries[self.picked])
        if short:
            return self._hint("골드가 %s원 모자랍니다." % won(short), U.DANGER)
        if len(self.known_now) >= 4:
            return self._to_forget(self.picked)
        self.result = self.picked
        self.win.destroy()


def ask_remember(parent, mon_name, entries, cost, money, dex=None):
    """물어보고 답을 돌려준다.

      "TACKLE" 등  그 기술을 떠올린다
      None         창을 닫았다. 아무것도 하지 않는다.
    """
    return RememberAsk(parent, mon_name, entries, cost, money, dex).show()


def ask_remember_forget(parent, mon_name, entries, cost, money, known, dex=None):
    """떠올릴 기술과 (네 개면) 잊을 기술을 **한 창에서** 묻는다 (게시판 #1125).

      ("TAKEDOWN", "")       자리가 있다 - 그냥 떠올린다
      ("TAKEDOWN", "FLAIL")  FLAIL 을 잊고 떠올린다
      False                  잊을 기술 단계에서 닫았거나 떠올릴 기술 쪽을 골랐다 (안 떠올린다)
      None                   처음 단계에서 창을 닫았다. 아무것도 하지 않는다.
    """
    d = RememberAsk(parent, mon_name, entries, cost, money, dex, known=known)
    move = d.show()
    if d.step == "forget":
        if not move or not d.forget:
            return False
        return move, d.forget
    if not move:
        return None
    return move, ""
