# -*- coding: utf-8 -*-
"""랭크 시즌 — 티어 표시, 랭크 팀 고르기, 칭호·명패 달기.

랭킹·대전·친구 창이 같은 모양의 티어 칩과 이름 색을 쓰도록 여기에 모았다.
창마다 따로 그리면 같은 '마스터볼' 이 창마다 다른 색이 된다.

규칙(티어 경계 RP, 레벨 상한, 보상)은 **서버가 보내 준 값**을 그린다.
여기에 숫자를 박아 두면 서버에서 바꿨을 때 화면이 거짓말을 한다.
"""
import tkinter as tk
from tkinter import ttk

from common.korean import natural

from . import box_filter
from . import skins
from . import ui_common as U
from . import ui_loading
from .ui_common import run_async

# 볼 색을 따른다. 사천왕·챔피언은 볼이 아니라서 따로 정했다.
TIER_COLOR = {
    "monster": "#e8483f",
    "super": "#4f8cff",
    "hyper": "#f5c542",
    "master": "#b57bff",
    "elite": "#ff7a59",
    "champion": "#ffd447",
}
TIER_MARK = {"elite": "♛ ", "champion": "★ "}
NONE = "-"          # 칭호·명패 창의 '달지 않기' (RewardsWindow)


def tier_chip(parent, tier, tier_kr, bg=None, big=False):
    """티어 이름을 볼 색 칩으로. 모르는 티어면 빈 칸을 만들지 않는다."""
    if not tier or not tier_kr:
        return None
    color = TIER_COLOR.get(tier, U.BG3)
    font = (U.FAMILY, U.pt(11 if big else 8), "bold")
    lb = tk.Label(parent, text=TIER_MARK.get(tier, "") + tier_kr, bg=color,
                  fg="#14141a", font=font, padx=7 if big else 5,
                  pady=2 if big else 0)
    return lb


def name_color(row, default=U.FG):
    """명패를 달았으면 그 색으로 이름을 쓴다."""
    return row.get("frameColor") or default


def title_text(row):
    return row.get("title") or ""


# ---------------------------------------------------------------- 랭크 팀
# 팀 고르기 창의 아래 줄 (할 말이 없을 때, 두 마리 이상) - 게시판 #516
MOVE_HINT = "고른 자리를 끌어 다른 자리에 놓으면 순서가 바뀌고, 누르면 팀에서 빠집니다 (1번이 먼저 나갑니다)."
# 마릿수를 박은 팀 (spec size) 에서 먼저 나가는 마리가 여럿(lead > 1)일 때의 안내. 2:2 랭크(네 마리)는 2.6.0 부터 편마다
# 두 사람이 한 자리씩 맡아 사람마다 1번 한 마리가 먼저 나가므로(lead 1) MOVE_HINT 를 쓰고, 시즌 8 (한 사람이 여섯 마리로 두
# 자리 - 서버가 팀에 lead 2 를 싣는다) 은 이것을 쓴다
MOVE_HINT_LEAD = "고른 자리를 끌어 다른 자리에 놓으면 순서가 바뀌고, 누르면 팀에서 빠집니다 (%s번이 먼저 나갑니다)."


def open_team(app, key, make, button=None):
    """팀 고르기 창(랭크 1:1 · 2:2 · 독도 · 길드전 방어팀 · 공격팀)은 앱에 **하나만** 띄운다 (게시판 #1094). 그 창을 돌려준다.

    예전에는 단추를 누를 때마다 새 창을 띄웠다. 기본 테마의 목록은 포켓몬마다 위젯을 일고여덟 개씩 지었고, 윈도우는 위젯
    하나하나가 진짜 창이라 포켓몬 800마리면 창 하나에 5,600개 - 1:1 · 2:2 팀 창을 같이 열거나 안 뜨는 줄 알고 단추를 또
    누르면 프로세스의 창 수 한도(1만)를 넘어 검은 창이 뜨고 PC 가 멎었다. 목록은 이제 보이는 줄만 짓지만(TeamRow), 창을
    겹쳐 띄울 까닭도 없다:
      · 같은 팀(key)의 창이 떠 있으면 새로 열지 않고 그 창을 앞으로 올린다 (불러오는 중이어도)
      · 다른 팀(1:1 ↔ 2:2, 독도, 길드전)의 창이 떠 있으면 그것을 닫고 연다
      · button 을 주면 불러오는 동안 꺼 둔다. 다 불러오고 그사이 쌓인 클릭까지 지나간 뒤(idle) 다시 켠다
    make() 는 새 창을 만든다. app.team_window 에 지금 창을 둔다 (TeamWindow.close 가 비운다).
    """
    old = getattr(app, "team_window", None)
    alive = getattr(old, "alive", None)
    if old is not None and callable(alive) and alive():
        if getattr(old, "team_key", None) == key:
            old.focus()
            return old
        old.close()
    tw = make()
    tw.team_key = key
    try:
        app.team_window = tw
    except AttributeError:
        pass
    if button is not None and hasattr(tw, "when_ready"):
        _lock_until_ready(tw, button)
    return tw


def _lock_until_ready(tw, button):
    """팀 단추를 꺼 두었다가, 창이 다 불러오거나(또는 못 불러오거나) 닫히면 idle 에 다시 켠다 (#1094)."""
    try:
        button.configure(state="disabled")
    except tk.TclError:
        return
    button.team_lock = tw                           # 이 단추를 마지막으로 끈 창 - 앞 창의 늦은 '켜기' 가 새 창의 잠금을 풀지 않게

    def on():
        if getattr(button, "team_lock", None) is not tw:
            return
        button.team_lock = None
        try:
            button.configure(state="normal")
        except tk.TclError:
            pass                                    # 그사이 단추가 있던 창(랭킹)을 닫았다

    def unlock():
        try:
            tw.root.after_idle(on)
        except tk.TclError:
            on()
    tw.when_ready(unlock)


class TeamRow(object):
    """팀 고르기 창(기본 테마) 목록의 한 줄. **같은 줄이 여러 포켓몬을 돌아가며 보여 준다** (U.VirtualList, 게시판 #1094).

        [고른 차례] 이름  Lv.60  종(별명이면)                       전설·환상  데리고 다님

    예전에는 포켓몬마다 줄을 지어 800마리면 위젯이 5,600개였다 (윈도우는 그게 다 창이다). 이제 화면에 걸친 줄만큼이다.
    bind(pid) 가 그 포켓몬의 글(win.rows - row_info)과 고름(win.picked)을 칠한다 - 지난 포켓몬의 흔적이 남지 않게 다 칠한다.
    """
    SEP = "#1a1f2e"             # 줄 아래 금 (예전 목록과 같은 빛깔)

    def __init__(self, parent, win, height):
        self.win = win
        self.pid = None
        self._packs = (False, False, False)                         # 지금 담아 둔 (종, 데리고 다님, 전설·환상)
        self.f = tk.Frame(parent, bg=self.SEP)                     # 아래 한 줄이 금으로 남는다
        self.body = tk.Frame(self.f, bg=U.INK, cursor="hand2")
        self.body.place(x=0, y=0, relwidth=1.0, height=height)
        self.line = tk.Frame(self.body, bg=U.INK)
        self.line.pack(fill="x", expand=True, padx=10)
        self.mark = tk.Label(self.line, text="", bg=U.INK, fg=U.ACCENT, width=3, font=U.FONT_B)
        self.mark.pack(side="left")
        self.name = tk.Label(self.line, text="", bg=U.INK, fg=U.FG, font=U.FONT_B)
        self.name.pack(side="left")
        self.lv = tk.Label(self.line, text="", bg=U.INK, fg=U.FG_DIM, font=U.FONT_S)
        self.lv.pack(side="left", padx=(8, 0))
        # 있을 때만 담는 것 (종 · 데리고 다님 · 전설·환상) - bind 가 담았다 뺐다 한다
        self.species = tk.Label(self.line, text="", bg=U.INK, fg=U.FG_FAINT, font=U.FONT_XS)
        self.desk = tk.Label(self.line, text="데리고 다님", bg=U.INK, fg=U.INFO, font=U.FONT_XS)
        self.legend = tk.Label(self.line, text="전설·환상", bg=U.INK, fg=U.SHINY, font=U.FONT_XS)
        self.cells = (self.body, self.line, self.mark, self.name, self.lv, self.species, self.desk, self.legend)
        for w in self.cells:
            w.bind("<Button-1>", self._click)

    def _click(self, _e):
        if self.pid is not None:
            self.win.toggle(self.pid)

    def bind(self, pid):
        self.pid = pid
        win = self.win
        r = win.rows.get(pid) or {}
        on = pid in win.picked
        bg = U.ACCENT_SOFT if on else U.INK
        self.mark.configure(text=("%d" % (win.picked.index(pid) + 1)) if on else "")
        self.name.configure(text=r.get("name") or "?", fg=U.SHINY if r.get("shiny") else U.FG)
        self.lv.configure(text=r.get("lv") or "")
        self.species.configure(text=r.get("species") or "")
        # 예전 줄과 같은 차례로 담는다: 종은 레벨 뒤, 오른쪽은 데리고 다님 · 그 왼쪽에 전설·환상. 담을 것이 그대로면 그대로 둔다
        packs = (bool(r.get("species")), bool(r.get("desk")), bool(r.get("restricted")))
        if packs != self._packs:
            self._packs = packs
            for w in (self.species, self.desk, self.legend):
                w.pack_forget()
            if packs[0]:
                self.species.pack(side="left", padx=(8, 0))
            if packs[1]:
                self.desk.pack(side="right")
            if packs[2]:
                self.legend.pack(side="right", padx=(0, 8))
        for w in self.cells:
            w.configure(bg=bg)


@skins.skinnable
class TeamWindow(object):
    """랭크 팀을 고르는 창.

    랜덤 배틀에서 **걸 때도 걸려올 때도** 이 팀으로 싸운다. 등록하지 않으면
    바탕화면에 데리고 다니는 파티로 싸운다 - 그래서 처음 열면 지금 파티가
    골라져 있다.

    **길드전의 방어팀·공격팀도 이 창으로 짠다** (시즌 4, spec). 고르는 방식과 규칙(여섯 마리,
    레벨 상한, 전설·환상 한 마리)이 같아서다. spec 은 무엇이 다른지만 적는다:
        title     창 제목 ("길드전 방어팀")
        note      위에 적을 설명
        load      () -> (팀, 내 포켓몬)        팀은 /api/pvp/team 과 같은 꼴
        save      (ids) -> {"registered", "ids"}
        saved     저장했을 때 띄울 말
        unreg     등록 풀기 단추를 둘 때 풀고 나서 띄울 말 (2.5.8 독도 팀 - 풀면 랭크 팀으로 싸운다). 없으면 단추가 없다
        size      마릿수를 박은 팀 (시즌 7 2:2 랭크 = 4, 시즌 8 = 6). 꼭 그만큼 골라야 저장한다. 서버가 팀에 size 를 실으면
                  그것을 쓴다. 없으면 지금까지처럼 서버의 maxParty(6)까지 고르고, 한 마리 이상이면 저장한다
        lead      먼저 나가는 마릿수. 순서 바꾸기 안내 · '먼저 나갑니다' 에 쓴다. 없으면 1 (2:2 도 1 - 같은 편 한 명과
                  한 자리씩 맡아 사람마다 자기 1번이 먼저, 2.6.0). size 를 준 창은 서버가 팀에 lead 를 실으면 그것
                  (시즌 8 2:2 = 2 - 한 사람이 두 자리)
        stale     (창) -> 글. 서버가 팀에 staleTeam(못 쓰는 옛 팀의 마릿수 - 시즌 7 의 4마리 2:2 팀을 시즌 8 에)을 실으면
                  열 때 띄울 말 (open_warnings). 서버는 그때 랭크 팀의 앞 마리들을 골라 둔 채로 준다
        unset     정하지 않았을 때 머리에 적을 말 (없으면 '아직 안 짬 · 랭크 팀으로 나감')
        note 는 글 대신 (창) -> 글 도 받는다 - 서버가 준 규칙 값(레벨 상한 · 전설 수)을 그 자리에서 적을 때

    서버에서 받기 · 고르기 규칙 · 저장은 여기 것을 테마도 그대로 쓴다. 테마는 짓는 고리만 바꾼다:
    _build(창 안) · _row(줄 하나) · _repack(찾기로 바뀐 목록) · _paint_found · _paint_rows · _paint_slots ·
    _paint_state · _paint_note · _show_unreg · say.
    """
    SIZE = (560, 660, 460, 520)        # 창 크기 · 가장 작은 크기 (테마가 바꿔 쓴다)

    def __init__(self, app, on_saved=None, spec=None):
        self.app = app
        self.root = app.root
        self.on_saved = on_saved
        self.spec = spec or {}
        title = self.spec.get("title") or "랭크 팀"
        self.mons = []
        self.picked = []          # 고른 순서대로 포켓몬 id
        self._slot_from = None    # 자리를 끌기 시작한 자리 번호 (게시판 #516 - 끌어 놓아 순서를 바꾼다)
        self._slot_labels = []
        self.registered = False
        self.max = 6
        self.cap = 50
        self.rows = {}                 # id -> 줄에 적을 것 (row_info) - 줄 위젯은 보이는 만큼만 있다 (#1094)
        self.visible = []              # 지금 목록에 담긴 id, 화면 순서대로
        self.ready = False             # 다 불러왔나 (못 불러왔어도 True - 기다리는 것이 끝났다)
        self._on_ready = []            # 다 불러오거나 닫히면 부를 것 (when_ready - 연 쪽 단추를 다시 켠다, #1094)
        self.restricted = set()        # 전설·환상 도감 번호
        self.restricted_max = 1
        self.same_max = None           # 같은 종 상한 (10/22 서버만 준다)
        self.rank_min = None           # 랭크전 조건 {"count", "level"} (시즌 4 서버만 준다)
        self.held_max = None           # 같은 지닌 도구 상한 (시즌 5 서버만 준다, 랭크 팀만)
        self.server_lead = None        # 서버가 준 먼저 나가는 마릿수 (spec size 인 창만 - 시즌 8 2:2 = 2)
        self.stale = 0                 # 못 쓰는 옛 팀의 마릿수 (서버 staleTeam - 시즌 7 의 4마리 2:2 팀을 시즌 8 에)
        self.solo = False              # 서버가 한 사람 대 한 사람이라고 했나 (시즌 8 2:2 의 solo - 설명 글이 고른다)
        # 찾기 (1.10.0). 포켓몬이 수백 마리가 되면 레벨 순 목록을 끝까지 굴려야 했다.
        # 포켓몬 관리의 '이름 찾기' 와 같은 규칙이다 - 별명·종 이름·도감 번호를 다 본다.
        self.q = tk.StringVar()
        self.q.trace_add("write", lambda *_a: self._filter())

        w, h, minw, minh = self.SIZE
        self.win = U.panel(None, self.root, title, U.wide(w), U.wide(h), minw, minh, self.close)
        U.install_wheel(self.win)
        self._build(title)

        self._wait = ui_loading.Overlay(self.win, "포켓몬을 불러오는 중")

        def work():
            if self.spec.get("load"):
                return self.spec["load"]()
            return self.app.api.pvp_team(), self.app.api.pokemon()
        run_async(self.root, work, self._loaded)

    # ---------------- 짓기 (테마마다 짓는 곳) ----------------
    def _build(self, title):
        """창 안: 머리(제목 · 상태) · 설명 · 여섯 자리 · 찾기 · 목록 · 단추 · 아래 줄.

        self.state · note · slots · found · nomatch · cv · inner · fit · save_btn · unreg_btn · status 를 둔다."""
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)

        head = tk.Frame(self.win, bg=U.BG2, height=U.h(56))
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text=title, bg=U.BG2, fg=U.FG,
                 font=(U.FAMILY_BLACK, U.pt(14))).pack(side="left", padx=16)
        self.state = tk.Label(head, text="", bg=U.BG2, fg=U.FG_DIM,
                              font=U.FONT_XS)
        self.state.pack(side="left")
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

        self.note = tk.Label(
            self.win, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS,
            anchor="w", justify="left", wraplength=520)
        self.note.pack(fill="x", padx=16, pady=(10, 4))
        U.wrap_to_width(self.note)             # 창을 줄이면 그 폭에서 접는다 (520 으로 박아 두어 오른쪽이 잘렸다, 12/26)

        # 고른 여섯 자리
        self.slots = tk.Frame(self.win, bg=U.BG)
        self.slots.pack(fill="x", padx=16, pady=(4, 8))

        find = tk.Frame(self.win, bg=U.BG)
        find.pack(fill="x", padx=16, pady=(0, 8))
        tk.Label(find, text="포켓몬 찾기", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left")
        self.q_box = U.entry(find, self.q, width=18)
        self.q_box.pack(side="left", padx=(8, 0))
        self.found = tk.Label(find, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS)
        self.found.pack(side="left", padx=(10, 0))

        holder = tk.Frame(self.win, bg=U.BG)
        # 목록은 보이는 줄만 짓는다 (U.VirtualList, 게시판 #1094). 줄 높이는 예전 줄과 같게: 이름 글자 + 위아래 6px
        probe = tk.Label(holder, text="가", font=U.FONT_B)
        rh = probe.winfo_reqheight() + 12
        probe.destroy()
        box = U.framed(holder, bg=U.INK, border=U.LINE)
        box.pack(fill="both", expand=True)
        self.vl = U.VirtualList(box, {"mon": (rh + U.h(1), lambda p: TeamRow(p, self, rh))}, bg=U.INK)
        self.vl.pack(fill="both", expand=True)
        self.cv = self.vl.canvas
        self.nomatch = tk.Label(box, text="", bg=U.INK, fg=U.FG_FAINT, font=U.FONT_S)

        bar = tk.Frame(self.win, bg=U.BG)
        self.save_btn = U.PushButton(bar, "등록", self.save, height=34,
                                     font=U.FONT_B)
        self.save_btn.pack(side="right")
        U.ghost_button(bar, "바탕화면 파티로 채우기", self.fill_party,
                       height=34).pack(side="left")
        U.ghost_button(bar, "비우기", self.clear,
                       height=34).pack(side="left", padx=(8, 0))
        self.unreg_btn = U.ghost_button(bar, "등록 풀기", self.unregister,
                                        height=34)
        self.status = U.status_line(self.win, "")
        # 아래 줄 · 단추를 먼저 놓고 목록이 남은 높이를 쓴다. 목록을 먼저 놓으면 창이 낮을 때(1024x768) 맨 나중의 아래 줄이
        # 눌려, 두세 줄로 접힌 안내의 아랫줄이 잘렸다 (12/26)
        self.status.pack(side="bottom", fill="x", padx=16, pady=(4, 12))
        bar.pack(side="bottom", fill="x", padx=16, pady=(10, 4))
        holder.pack(fill="both", expand=True, padx=16)
        # 아래 줄은 창 폭에서 줄을 접는다 (2.7.1). 순서 바꾸기 안내 · '6마리로 다시 정해 주세요' 가 한 줄로는 길어서 윈도우
        # 맑은 고딕에서 오른쪽이 40~170px 잘렸다
        U.wrap_to_width(self.status._label)

    def say(self, text, color=U.GOOD):
        U.set_status(self.status, text, color)

    def _paint_note(self, text):
        """설명 칸의 글."""
        self.note.configure(text=text)

    def _show_unreg(self, on):
        """'등록 풀기' 단추를 보일까."""
        if on:
            self.unreg_btn.pack(side="left", padx=(8, 0))
        else:
            self.unreg_btn.holder.pack_forget()      # PushButton 은 틀(holder)을 담는다

    def _loaded(self, r, err):
        try:
            if not self.alive():
                return                  # 받는 사이 창을 닫았다 (다른 팀 창을 열어 닫혔다, #1094) - 없는 위젯을 만지지 않는다
            if self._wait:
                self._wait.close()
                self._wait = None
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            team, mons = r
            self._take(team or {}, mons)
            self._paint_note(natural(self.note_text()))
            if self.registered and self._can_unreg():
                self._show_unreg(True)
            for m in self.mons:
                self._row(m)
            self.visible = [m["id"] for m in self.mons]
            self._filter()
            self._paint()
            for text in self.open_warnings():
                self.say(text, U.ACCENT)
        finally:
            self._ready()

    # ---------------- 하나만 띄우기 (open_team, 게시판 #1094) ----------------
    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def focus(self):
        """이미 떠 있는 창을 앞으로 (같은 팀 단추를 또 눌렀다)."""
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
        except tk.TclError:
            pass

    def when_ready(self, fn):
        """다 불러오면(못 불러왔거나 닫혔어도) fn() 을 부른다. 이미 끝났으면 바로."""
        if self.ready:
            fn()
        else:
            self._on_ready.append(fn)

    def _ready(self):
        self.ready = True
        fns, self._on_ready = self._on_ready, []
        for fn in fns:
            try:
                fn()
            except Exception:                               # noqa: BLE001
                pass

    # ---------------- 자료 (테마도 그대로 쓴다) ----------------
    def _take(self, team, mons):
        """서버가 준 팀 · 포켓몬을 받아 둔다."""
        self.max = int(team.get("maxParty") or 6)
        # 마릿수를 박은 팀 (2:2 랭크 = 4). 서버가 size 를 실으면 그것 (규칙은 서버가 보낸 값을 그린다). 랭크전 조건은
        # 레벨만 본다 (마릿수가 곧 size) - 그 아래 포켓몬이 있으면 알린다. 조건 칸이 없는 서버면 0 (안 본다)
        self.min_level = 0
        if self.spec.get("size"):
            self.max = int(team.get("size") or self.spec["size"])
            self.min_level = int((team.get("rankMin") or {}).get("level") or 0)
            # 시즌 8 2:2 (한 사람이 여섯 마리로 두 자리): 먼저 나가는 마릿수 · 못 쓰는 옛 팀. 시즌 7 서버는 lead 1 · 칸 없음
            self.server_lead = int(team["lead"]) if team.get("lead") else None
            self.stale = int(team.get("staleTeam") or 0)
            self.solo = bool(team.get("solo"))
        self.cap = int(team.get("levelCap") or 50)
        self.restricted = set(int(n) for n in team.get("restrictedNums") or [])
        self.restricted_max = int(team.get("restrictedMax") or 1)
        # 같은 종 상한 (10/22). 옛 서버는 안 보낸다 - 그때는 막지 않는다 (서버가 본다).
        self.same_max = int(team["sameSpeciesMax"]) if team.get("sameSpeciesMax") else None
        self.rank_min = None if self.spec else team.get("rankMin")
        # 같은 지닌 도구 (시즌 5). 시즌 4·옛 서버는 안 보낸다 - 그때는 표시도 막기도 안 한다. 2.0.2 부터 길드전 팀(spec)
        # 에도 건다 (서버가 모든 팀 배틀에 건다 - 길드전 팀은 겹치면 저장을 거절한다).
        self.held_max = int(team["sameHeldMax"]) if team.get("sameHeldMax") else None
        self.registered = bool(team.get("registered"))
        self.picked = [int(i) for i in team.get("ids") or []]
        if self.spec.get("size"):
            self.picked = self.picked[:self.max]     # (서버가 미리 고른 것이 자리보다 많으면 앞에서부터 - 그 차례로 나간다)
        # 레벨 높은 순. 랭크 팀은 대개 제일 센 애들로 짠다.
        self.mons = sorted(mons or [], key=lambda m: (-int(m.get("level", 0)),
                                                      m.get("id", 0)))

    def note_text(self):
        """설명 칸에 적을 말 (spec 의 note, 아니면 랭크 팀 규칙)."""
        if self.spec.get("note"):
            note = self.spec["note"]
            if callable(note):
                note = note(self)
        elif self.rank_min:
            note = ("랜덤 배틀에서 걸 때도 걸려올 때도 이 팀으로 싸웁니다. "
                    "등록하지 않으면 바탕화면에 데리고 다니는 파티로 싸웁니다.\n"
                    "랭크전은 Lv.%d 이상 포켓몬 %d마리로 채워야 걸 수 있고, 상대로도 그런 팀만 뽑힙니다. "
                    "Lv.%d 넘는 포켓몬은 Lv.%d(으)로 싸웁니다. 전설·환상 포켓몬은 %d마리까지 넣을 수 있습니다."
                    % (int(self.rank_min.get("level") or 50), int(self.rank_min.get("count") or 6),
                       self.cap, self.cap, self.restricted_max))
        else:
            note = ("랜덤 배틀에서 걸 때도 걸려올 때도 이 팀으로 싸웁니다. "
                    "등록하지 않으면 바탕화면에 데리고 다니는 파티로 싸웁니다.\n"
                    "Lv.%d 넘는 포켓몬은 Lv.%d(으)로 싸웁니다. %d마리로 걸면 %d마리 "
                    "팀만 만나고, 받는 쪽도 거는 쪽보다 적은 팀이면 안 붙습니다. "
                    "전설·환상 포켓몬은 %d마리까지 넣을 수 있습니다."
                    % (self.cap, self.cap, self.max, self.max, self.restricted_max))
        if self.same_max and not self.spec.get("note"):
            note += " 같은 포켓몬은 %d마리까지 넣을 수 있습니다." % self.same_max
        if self.held_max:
            note += " 같은 지닌 도구는 %d마리만 지닐 수 있습니다 (메가스톤·Z크리스탈 포함)." % self.held_max
        return note

    def open_warnings(self):
        """열 때 알릴 것 (등록해 둔 팀이 규칙을 넘는다). 차례로 띄운다 - 뒤의 것이 남는다."""
        out = []
        if self.stale and callable(self.spec.get("stale")):
            out.append(self.spec["stale"](self))         # 시즌 8: 시즌 7 의 4마리 2:2 팀은 못 쓴다 - 다시 정하라고
        extra = self._restricted_count(self.picked) - self.restricted_max
        if extra > 0 and not self.spec:
            out.append("전설·환상이 %d마리 더 있어 랭크 배틀에는 앞의 %d마리만 나갑니다. "
                       "등록하려면 %d마리를 빼세요." % (extra, self.restricted_max, extra))
        same = self._same_extra(self.picked)
        if same and not self.spec:
            out.append("같은 포켓몬이 %d마리 더 있어 랭크 배틀에는 앞의 %d마리만 나갑니다. "
                       "등록하려면 %d마리를 빼세요." % (same, self.same_max, same))
        held = self.held_text(self._fighting(self.picked))
        if held:
            # 등록한 뒤 가방·박스에서 도구를 바꿨거나, 랭크 팀 없이 바탕화면 파티로 싸울 때 생긴다
            out.append(natural("같은 지닌 도구가 겹쳐 %s: %s. 하나만 남기고 도구를 바꾸거나 빼 주세요."
                               % ("이대로는 길드전 팀을 저장할 수 없습니다" if self.spec else "랜덤 배틀을 걸 수 없습니다",
                                  held)))
        return out

    def row_info(self, m):
        """목록 한 줄에 적을 것: 이름 · 이로치 · 레벨(상한을 넘으면 '→ Lv.50') · 종(별명이면) · 데리고 다님 · 전설·환상."""
        info = m.get("info") or {}
        lv = int(m.get("level", 0))
        lv_text = "Lv.%d" % lv
        if lv > self.cap:
            lv_text += " → Lv.%d" % self.cap       # 가방의 사탕 줄과 같은 꼴
        species = info.get("species") or ""
        return {"name": info.get("name") or "?", "shiny": bool(m.get("shiny")), "lv": lv_text,
                "species": species if species and species != info.get("name") else "",
                "desk": bool(m.get("onDesktop")), "restricted": self._is_restricted(m)}

    def slot_mons(self):
        """여섯 자리에 놓을 포켓몬 (고른 차례대로, 빈 자리는 None)."""
        by = dict((m["id"], m) for m in self.mons)
        n = len(self.picked)
        return [by.get(self.picked[i] if i < n else None) for i in range(self.max)]

    def state_parts(self):
        """머리에 적을 것: (등록 상태, 'n / 6마리')."""
        if self.spec:
            head = "짜 둠" if self.registered else (self.spec.get("unset") or "아직 안 짬 · 랭크 팀으로 나감")
        else:
            head = "등록됨" if self.registered else "등록 안 함 · 바탕화면 파티로 싸움"
        return head, "%d / %d마리" % (len(self.picked), self.max)

    def team_hint(self):
        """지금 고른 팀에 대해 아래 줄에 띄울 말 (글, 빛깔). 할 말이 없으면 두 마리 이상일 때 순서 바꾸는 법."""
        text, color = self._team_hint()
        if not text and len(self.picked) >= 2:
            lead = self.lead()
            if self.spec.get("size") and lead > 1:
                return MOVE_HINT_LEAD % "·".join(str(i + 1) for i in range(lead)), U.FG_FAINT
            return MOVE_HINT, U.FG_FAINT
        return text, color

    def lead(self):
        """먼저 나가는 마릿수 (서버가 준 lead, 없으면 spec lead). 지금까지의 팀과 2:2 팀(2.6.0 부터 사람마다 한 자리)은 하나,
        시즌 8 의 2:2 팀(한 사람이 여섯 마리로 두 자리)은 둘."""
        return max(1, int(getattr(self, "server_lead", None) or self.spec.get("lead") or 1))

    def low_level_text(self):
        """마릿수를 박은 팀(2:2)에서 조건 레벨(min_level) 아래인 고른 포켓몬 '이브이(Lv.30)'. 없거나 안 보면 빈 글."""
        if not getattr(self, "min_level", 0):
            return ""
        by = dict((m["id"], m) for m in self.mons)
        low = [by[i] for i in self.picked if i in by and int(by[i].get("level") or 1) < self.min_level]
        return ", ".join("%s(Lv.%d)" % ((m.get("info") or {}).get("name", "?"), int(m.get("level") or 1)) for m in low)

    def _team_hint(self):
        n = len(self.picked)
        if self.spec:
            # 길드전 팀: 같은 지닌 도구만 본다 (2.0.2 - 겹치면 서버가 저장을 거절한다)
            held = self.held_text(self._fighting(self.picked))
            if held:
                return natural("같은 지닌 도구가 겹칩니다: %s. 하나만 남기고 도구를 바꾸거나 빼야 저장할 수 있습니다."
                               % held), U.DANGER
            if self.spec.get("size") and n != self.max:
                # 마릿수를 박은 팀 (2:2 = 네 마리): 모자라면 몇 마리 더 (넘칠 수는 없다 - toggle 이 막는다)
                return ("%d마리를 꼭 채워야 저장할 수 있습니다 - 지금 %d마리." % (self.max, n)), U.ACCENT
            low = self.low_level_text()
            if low:
                return natural("Lv.%d 아래 포켓몬이 있으면 랜덤 배틀을 걸 수 없습니다: %s." % (self.min_level, low)), U.ACCENT
            return "", U.GOOD
        # 마릿수가 모자라 못 거는 것을 먼저 말한다 - 그게 진짜로 막는 까닭이면 도구 이야기에 가리면 안 된다
        if self.rank_min:
            need, lv = int(self.rank_min.get("count") or 6), int(self.rank_min.get("level") or 50)
            ready = self.rank_ready_count()
            if ready < need:
                return ("랭크전은 Lv.%d 이상 %d마리가 있어야 걸 수 있습니다 - 지금 %d마리."
                        % (lv, need, ready)), U.ACCENT
        held = self.held_text(self._fighting(self.picked))
        if held:
            return natural("같은 지닌 도구가 겹칩니다: %s. 하나만 남기고 도구를 바꾸거나 빼야 랜덤 배틀을 걸 수 있습니다."
                           % held), U.DANGER
        if self.rank_min:
            return "", U.GOOD
        if n and n < self.max:
            return ("%d마리 팀에는 %d마리 이하로 거는 사람만 걸어옵니다. "
                    "%d마리를 채우면 더 많은 상대와 붙습니다." % (n, n, self.max)), U.ACCENT
        return "", U.GOOD

    def found_text(self, q, want):
        """찾기 칸 옆의 마릿수."""
        return ("%d마리 중 %d마리" % (len(self.mons), len(want))) if q.strip() else "%d마리" % len(self.mons)

    @staticmethod
    def nomatch_text(q):
        return natural("'%s' 에 맞는 포켓몬이 없습니다." % q.strip())

    def _filter(self):
        """찾기 칸의 글에 맞는 포켓몬만 목록에 담는다. 고른 것은 안 보여도 고른 그대로다."""
        q = self.q.get()
        dex = getattr(self.app, "dex", None)
        want = [m["id"] for m in self.mons if box_filter.matches(m, dex, None, q)]
        if want != self.visible:
            old, self.visible = self.visible, want
            self._repack(old, want)
        self._paint_found(q, want)

    # ---------------- 칠하기 (테마마다 짓는 곳) ----------------
    def _repack(self, old, want):
        """찾기로 목록에 담길 줄이 바뀌었다 (old -> want, 화면 순서대로). 맨 위로 굴린다."""
        self._list_rows(top=True)

    def _list_rows(self, top=False):
        """목록에 담을 줄 = 찾기에 맞은 것 (self.visible). 보이는 줄만 위젯이 있다 (U.VirtualList, #1094).
        top 이면 맨 위로 굴린다 (찾기를 바꿨다). 아니면 보던 자리 그대로 - 같은 목록이면 다시 담지 않는다."""
        entries = [("mon", pid) for pid in self.visible]
        if top or entries != self.vl.entries:
            self.vl.set(entries, keep=not top)

    def _paint_found(self, q, want):
        """찾은 마릿수 · '맞는 포켓몬이 없다' (빈 목록 위에 적는다)."""
        if self.mons and not want:
            self.nomatch.configure(text=self.nomatch_text(q))
            self.nomatch.place(relx=0.5, y=22, anchor="n")
            self.nomatch.lift()
        else:
            self.nomatch.place_forget()
        self.found.configure(text=self.found_text(q, want))

    def _row(self, m):
        """줄에 적을 것만 받아 둔다. 줄 위젯은 목록이 보이는 만큼만 지어 돌려 쓴다 (TeamRow, #1094)."""
        self.rows[m["id"]] = self.row_info(m)

    def _paint(self):
        """고른 것이 바뀌었다 - 줄 · 여섯 자리 · 머리를 다시 칠하고 아래 줄에 할 말을 띄운다."""
        self._paint_rows()
        self._paint_slots()
        self._paint_state("  %s  ·  %s" % self.state_parts())
        self.say(*self.team_hint())

    def _paint_rows(self):
        """목록의 줄마다 골랐나 (바탕 · 고른 차례). 보이는 줄만 다시 칠한다 - 굴리면 들어오는 줄이 그때 칠한다."""
        self._list_rows()
        try:
            self.vl.refresh()
        except tk.TclError:
            pass

    def _paint_slots(self):
        """고른 여섯 자리."""
        for w in self.slots.winfo_children():
            w.destroy()
        dup = set(self.held_dup_ids(self._fighting(self.picked)))
        self._slot_labels = []
        # 한 줄에 셋. 먼저 나가는 마리가 여럿인 팀(lead > 1)은 그 마릿수씩 - 첫 줄이 같이 나가는 마리들이다
        cols = self.lead() if (self.spec.get("size") and self.lead() > 1) else 3
        for i, m in enumerate(self.slot_mons()):
            text = ("%d. %s" % (i + 1, (m.get("info") or {}).get("name", "?"))
                    if m else "%d. 빈 자리" % (i + 1))
            bad = bool(m) and m["id"] in dup
            if bad:
                text += " · 도구 겹침"           # 시즌 5: 앞의 포켓몬과 같은 도구 (held_dup_ids)
            lb = tk.Label(self.slots, text=text, bg=U.BG2 if m else U.BG,
                          fg=U.DANGER if bad else (U.FG if m else U.FG_FAINT), font=U.FONT_XS,
                          padx=6, pady=2, highlightthickness=1, highlightbackground=U.LINE,
                          cursor="fleur" if m else "")
            lb.grid(row=i // cols, column=i % cols, sticky="we", padx=2, pady=2)
            if m:                                    # 끌어서 다른 자리에 놓으면 순서가 바뀐다 (#516)
                lb.bind("<ButtonPress-1>", lambda _e, k=i: self._slot_press(k))
                lb.bind("<ButtonRelease-1>", self._slot_release)
            self._slot_labels.append(lb)
        for c in range(cols):
            self.slots.grid_columnconfigure(c, weight=1, uniform="slot")

    def _paint_state(self, text):
        """머리의 상태 글 (등록했나 · 몇 마리)."""
        self.state.configure(text=text)

    def rank_ready_count(self):
        """고른 팀에서 랭크전 조건(Lv.N 이상)에 드는 마릿수. 서버처럼 같은 종·전설·환상은 앞의 몇 마리만 나간다고 센다."""
        lv = int((self.rank_min or {}).get("level") or 50)
        by = dict((m["id"], m) for m in self.mons)
        legends = n = 0
        kinds = {}
        for pid in self.picked:
            m = by.get(pid)
            if not m:
                continue
            sp = self._species(m)
            if sp and self.same_max and kinds.get(sp, 0) >= self.same_max:
                continue
            if sp:
                kinds[sp] = kinds.get(sp, 0) + 1
            if self._is_restricted(m):
                legends += 1
                if legends > self.restricted_max:
                    continue
            if int(m.get("level") or 1) >= lv:
                n += 1
        return n

    def _is_restricted(self, m):
        return bool(m) and m.get("num") in self.restricted

    def _restricted_count(self, ids):
        by = dict((m["id"], m) for m in self.mons)
        return sum(1 for i in ids if self._is_restricted(by.get(i)))

    @staticmethod
    def _species(m):
        """종 (내부 이름). 옛 자료처럼 없으면 None - 그 포켓몬은 같은 종을 세지 않는다."""
        return (m or {}).get("species") or None

    def _same_count(self, ids, species):
        by = dict((m["id"], m) for m in self.mons)
        return sum(1 for i in ids if species and self._species(by.get(i)) == species)

    def _same_extra(self, ids):
        """같은 종이 상한보다 몇 마리 더 있나 (서버 pvp.split_restricted 처럼 뒤의 것이 빠진다)."""
        if not self.same_max:
            return 0
        by = dict((m["id"], m) for m in self.mons)
        count = {}
        for i in ids:
            sp = self._species(by.get(i))
            if sp:
                count[sp] = count.get(sp, 0) + 1
        return sum(max(0, n - self.same_max) for n in count.values())

    def _fighting(self, ids):
        """이 차례로 고른 것 가운데 랭크 배틀에 실제로 나가는 것 (서버 pvp.split_restricted 와 같은 차례 -
        같은 종은 앞의 것만, 그다음 전설·환상은 앞에서부터 몇 마리).

        같은 지닌 도구는 서버가 **나가는 팀**으로 센다. 쉬는 포켓몬이 같은 도구를 지녔는데 앱이 고른 것 전부로
        세면, 서버는 문제 삼지 않는데 앱만 '도구 겹침' 을 띄웠다 (10/29 검토). 길드전 팀(spec)은 그대로."""
        if self.spec:
            return list(ids)
        by = dict((m["id"], m) for m in self.mons)
        out, seen, kinds = [], 0, {}
        for i in ids:
            m = by.get(i)
            sp = self._species(m)
            if self.same_max and sp and kinds.get(sp, 0) >= self.same_max:
                continue
            if self._is_restricted(m):
                if seen >= self.restricted_max:
                    continue
                seen += 1
            if sp:
                kinds[sp] = kinds.get(sp, 0) + 1
            out.append(i)
        return out

    @staticmethod
    def _held(m):
        """지닌 도구 열쇠 (대문자). 안 지녔거나 옛 자료면 None - 그 포켓몬은 겹침을 세지 않는다."""
        return ((m or {}).get("held") or "").upper() or None

    def held_dup_ids(self, ids):
        """같은 도구를 앞의 포켓몬이 이미 지닌 것(뒤의 것)의 id. 규칙이 꺼졌으면(시즌 4·옛 서버) 빈 목록.

        서버(pvp.same_held_ids)처럼 고른 차례대로 보고, 앞의 한 마리는 그대로 둔다."""
        if not self.held_max:
            return []
        by = dict((m["id"], m) for m in self.mons)
        count, out = {}, []
        for i in ids:
            k = self._held(by.get(i))
            if not k:
                continue
            if count.get(k, 0) >= self.held_max:
                out.append(i)
            count[k] = count.get(k, 0) + 1
        return out

    def held_text(self, ids):
        """겹친 도구를 이름으로 '기합의띠(한카리아스·갸라도스)'. 겹친 게 없으면 빈 글."""
        if not self.held_max:
            return ""
        by = dict((m["id"], m) for m in self.mons)
        groups, order = {}, []
        for i in ids:
            m = by.get(i)
            k = self._held(m)
            if not k:
                continue
            if k not in groups:
                groups[k] = []
                order.append(k)
            groups[k].append(m)
        bits = []
        for k in order:
            ms = groups[k]
            if len(ms) > self.held_max:
                kr = ms[0].get("heldKr") or k
                bits.append("%s(%s)" % (kr, "·".join((x.get("info") or {}).get("name", "?") for x in ms)))
        return ", ".join(bits)

    def toggle(self, pid):
        if pid in self.picked:
            self.picked.remove(pid)
        elif len(self.picked) >= self.max:
            return self.say("%d마리까지입니다. 뺄 포켓몬을 먼저 누르세요."
                            % self.max, U.ACCENT)
        else:
            by = dict((m["id"], m) for m in self.mons)
            if (self._is_restricted(by.get(pid))
                    and self._restricted_count(self.picked) >= self.restricted_max):
                return self.say("전설·환상 포켓몬은 %d마리까지 넣을 수 있습니다."
                                % self.restricted_max, U.ACCENT)
            if self.same_max and self._same_count(self.picked, self._species(by.get(pid))) >= self.same_max:
                return self.say("같은 포켓몬은 %d마리까지 넣을 수 있습니다." % self.same_max, U.ACCENT)
            if self.held_dup_ids(self._fighting(self.picked + [pid]))[-1:] == [pid]:
                # 시즌 5: 이미 고른 포켓몬이 같은 도구를 지녔다 - 누가 지녔는지 알려 준다
                m = by.get(pid)
                holder = next(by[i] for i in self.picked if self._held(by.get(i)) == self._held(m))
                return self.say(natural("%s 은(는) %s 이(가) 이미 지니고 있습니다. 배틀에서는 같은 지닌 도구를 "
                                        "한 팀에 %d마리만 지닐 수 있어요 - 도구를 바꾼 뒤 넣으세요."
                                        % (m.get("heldKr") or self._held(m),
                                           (holder.get("info") or {}).get("name", "?"), self.held_max)),
                                U.ACCENT)
            self.picked.append(pid)
        self._paint()

    def move_slot(self, i, j):
        """i 번 자리의 포켓몬을 j 번 자리로 옮긴다 (사이의 것은 한 칸씩 밀린다). 빈 자리에 놓으면 맨 끝으로.
        게시판 #516 - 선두를 바꾸려면 여섯 마리를 다 빼고 다시 넣어야 했다. 옮겼으면 True."""
        n = len(self.picked)
        if i is None or j is None or not 0 <= i < n:
            return False
        j = max(0, min(int(j), n - 1))
        if i == j:
            return False
        pid = self.picked.pop(i)
        self.picked.insert(j, pid)
        self._paint()
        name = ((dict((m["id"], m) for m in self.mons).get(pid) or {}).get("info") or {}).get("name", "?")
        self.say(natural("%s 을(를) %d번 자리로 옮겼습니다%s." % (name, j + 1,
                                                               " - 먼저 나갑니다" if j < self.lead() else "")))
        return True

    def _slot_press(self, i):
        self._slot_from = i
        try:
            self._slot_labels[i].configure(highlightbackground=U.ACCENT, highlightthickness=2)
        except (tk.TclError, IndexError):
            pass

    def _slot_release(self, e):
        """끌던 자리를 놓았다 - 손가락 아래의 자리로 옮긴다. 같은 자리에서 떼면(누르기만 했으면) 그 포켓몬을
        뺀다 (게시판 #617 - 한 마리를 빼려고 '비우기' 로 다 비우고 다시 넣어야 했다. DP 테마와 같은 동작)."""
        i, self._slot_from = self._slot_from, None
        if i is None:
            return
        try:
            under = e.widget.winfo_containing(e.x_root, e.y_root)
        except tk.TclError:
            under = None
        j = next((k for k, lb in enumerate(self._slot_labels) if lb is under), None)
        if j == i and 0 <= i < len(self.picked):
            self.toggle(self.picked[i])
        elif not self.move_slot(i, j):
            self._paint_slots()                     # 끌기 표시를 거둔다

    def fill_party(self):
        party = [m for m in self.mons if m.get("onDesktop")]
        party.sort(key=lambda m: (m.get("slot") if m.get("slot") is not None
                                  else 99, m["id"]))
        picked, legends = [], 0
        for m in party:
            if self.same_max and self._same_count(picked, self._species(m)) >= self.same_max:
                continue                # 같은 종 두 마리째는 건너뛴다 (10/22)
            if self._is_restricted(m):
                if legends >= self.restricted_max:
                    continue            # 두 마리째 전설·환상은 건너뛴다
                legends += 1
            picked.append(m["id"])
        self.picked = picked[:self.max]
        self._paint()

    def clear(self):
        self.picked = []
        self._paint()

    def save(self):
        if self.spec.get("size") and len(self.picked) != self.max:
            # 마릿수를 박은 팀 (2:2 = 네 마리) - 서버도 400 으로 막는다. 보내기 전에 알린다
            return self.say("%d마리를 꼭 채워야 저장할 수 있습니다 - 지금 %d마리." % (self.max, len(self.picked)),
                            U.ACCENT)
        if not self.picked and self.spec:
            return self.say("포켓몬을 한 마리 이상 고르세요.", U.ACCENT)
        if not self.picked:
            return self.say("포켓몬을 한 마리 이상 고르세요. 등록을 풀려면 "
                            "'등록 풀기' 를 누르세요.", U.ACCENT)
        self._send(list(self.picked), self.spec.get("saved") or "랭크 팀을 등록했습니다.")

    def _can_unreg(self):
        """'등록 풀기' 를 둘까 - 랭크 팀 창과, spec 이 unreg 를 준 창 (독도 팀)."""
        return not self.spec or bool(self.spec.get("unreg"))

    def unregister(self):
        self._send([], self.spec.get("unreg") or "등록을 풀었습니다. 바탕화면 파티로 싸웁니다.")

    def _send(self, ids, done_text):
        self.say("저장하는 중...", U.FG_FAINT)

        def done(r, err):
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            r = r or {}
            self.registered = bool(r.get("registered"))
            self.picked = [int(i) for i in r.get("ids") or []]
            self._show_unreg(self.registered and self._can_unreg())
            self._paint()
            self.say(done_text)
            if self.on_saved:
                try:
                    self.on_saved()
                except Exception:                           # noqa: BLE001
                    pass
        save = self.spec.get("save") or self.app.api.pvp_set_team
        run_async(self.root, lambda: save(ids), done)

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if getattr(self.app, "team_window", None) is self:
            self.app.team_window = None
        self._ready()                   # 불러오는 중에 닫았어도 연 쪽 단추는 다시 켠다 (#1094)


# ---------------------------------------------------------------- 칭호 · 명패
@skins.skinnable
class RewardsWindow(object):
    """가진 칭호와 명패 중에서 하나씩 단다.

    받기 · 달기(save)는 여기 것을 테마도 그대로 쓴다 - 고른 것은 title_var · frame_var 에 둔다.
    테마는 짓는 고리만 바꾼다: _build(창 틀) · _fill(목록) · say.
    """

    def __init__(self, app, on_saved=None):
        self.app = app
        self.root = app.root
        self.on_saved = on_saved
        # '달지 않기' 를 빈 글자로 두지 않는다. Tk 라디오 단추는 변수가 빈
        # 글자이면 나머지 단추를 전부 '반쯤 골라짐' 으로 그린다(tristatevalue
        # 기본값이 빈 글자다). 명패 칸이 둘 다 골라진 것처럼 보였다.
        self.title_var = tk.StringVar(value=NONE)
        self.frame_var = tk.StringVar(value=NONE)
        self.cv = None
        self.fit = None
        self._radios = {}             # (변수 이름, 값) -> 라디오 단추

        self._build()
        # 칭호가 많으면(도감 업적으로 수십 개가 된다) 목록을 굴려서 본다
        U.install_wheel(self.win)
        self._wait = ui_loading.Overlay(self.win, "불러오는 중")
        run_async(self.root, self.app.api.rewards, self._loaded)

    # ---------------- 짓기 (테마마다 짓는 곳) ----------------
    def _build(self):
        """창 틀: self.win · body · status 를 둔다."""
        self.win, self.body = _dialog(self.root, "칭호 · 명패", 440, 520)
        self.status = U.status_line(self.win, "")
        self.status.pack(side="bottom", fill="x", padx=16, pady=(0, 10))

    def say(self, text, color=U.GOOD):
        U.set_status(self.status, text, color)

    def _loaded(self, r, err):
        if self._wait:
            self._wait.close()
            self._wait = None
        if err:
            return self.say(getattr(err, "message", str(err)), U.DANGER)
        r = r or {}
        eq = r.get("equipped") or {}
        self.title_var.set(eq.get("title") or NONE)
        self.frame_var.set(eq.get("frame") or NONE)
        self._fill(r.get("titles") or [], r.get("frames") or [])

    def _fill(self, titles, frames):
        """목록: 칭호 줄 · 명패 줄 ('달지 않기' 가 맨 위), 그 아래 '닫기 · 달기'. 달고 있는 칭호까지 굴려 둔다."""
        # **단추 줄을 먼저 아래에 붙인다.** 칭호가 수십 개면 목록이 창보다 길어서,
        # 목록 뒤에 담으면 '달기' 가 창 밖으로 밀려 누를 수가 없었다 (1.7.0 -
        # 도감 업적으로 칭호가 46개까지 늘었다). 목록은 그 위에서 굴린다.
        row = tk.Frame(self.body, bg=U.BG)
        row.pack(fill="x", side="bottom", pady=(10, 0))
        U.PushButton(row, "달기", self.save, height=34,
                     font=U.FONT_B).pack(side="right")
        U.ghost_button(row, "닫기", self.close, height=34).pack(
            side="right", padx=(0, 8))
        holder = tk.Frame(self.body, bg=U.BG)
        holder.pack(fill="both", expand=True)
        self.cv = tk.Canvas(holder, bg=U.BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        f = tk.Frame(self.cv, bg=U.BG)
        wid = self.cv.create_window((0, 0), window=f, anchor="nw")
        self.fit = U.scroll_fitter(self.cv, f, wid)
        U.scrollable(self.cv, 60)
        self._inner = f

        tk.Label(f, text="칭호", bg=U.BG, fg=U.FG, font=U.FONT_H).pack(anchor="w")
        tk.Label(f, text="랭킹·친구 목록·투기장에서 이름 옆에 붙습니다.",
                 bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS).pack(anchor="w")
        box = U.framed(f, bg=U.INK)
        box.pack(fill="x", pady=(6, 12), padx=(0, 8))
        self._radio(box, self.title_var, NONE, "달지 않기", U.FG_DIM)
        for t in titles:
            self._radios[("title", t["id"])] = self._radio(
                box, self.title_var, t["id"], t["name"], U.ACCENT_TEXT)
        if not titles:
            tk.Label(box, text="아직 받은 칭호가 없습니다. 시즌 보상이나 도감 업적으로 "
                               "받습니다.", bg=U.INK, fg=U.FG_FAINT,
                     font=U.FONT_XS, wraplength=340, justify="left").pack(
                anchor="w", padx=10, pady=6)

        tk.Label(f, text="명패", bg=U.BG, fg=U.FG, font=U.FONT_H).pack(anchor="w")
        tk.Label(f, text="이름이 명패 색으로 바뀝니다.", bg=U.BG, fg=U.FG_FAINT,
                 font=U.FONT_XS).pack(anchor="w")
        box = U.framed(f, bg=U.INK)
        box.pack(fill="x", pady=(6, 12), padx=(0, 8))
        self._radio(box, self.frame_var, NONE, "달지 않기", U.FG_DIM)
        for fr in frames:
            self._radio(box, self.frame_var, fr["id"], fr["name"],
                        fr.get("color") or U.FG)
        if not frames:
            tk.Label(box, text="아직 받은 명패가 없습니다.", bg=U.INK,
                     fg=U.FG_FAINT, font=U.FONT_XS).pack(anchor="w", padx=10,
                                                         pady=6)
        self.fit.fit_now()
        self._show_equipped()

    def _show_equipped(self):
        """달고 있는 칭호가 목록 아래쪽에 있으면 거기까지 굴려 둔다."""
        rb = self._radios.get(("title", self.title_var.get()))
        if rb is None or self.cv is None:
            return
        try:
            self.win.update_idletasks()
            total = self._inner.winfo_height()
            view = self.cv.winfo_height()
            y = rb.master.winfo_y() + rb.winfo_y()
            if total > view and y + rb.winfo_height() > view:
                self.cv.yview_moveto(max(0.0, (y - view // 3) / float(total)))
        except tk.TclError:
            pass

    def _radio(self, parent, var, value, text, color):
        rb = tk.Radiobutton(parent, text=text, variable=var, value=value,
                            bg=U.INK, fg=color, selectcolor=U.BG3,
                            activebackground=U.INK, activeforeground=color,
                            font=U.FONT_B, anchor="w", highlightthickness=0,
                            bd=0)
        rb.pack(fill="x", padx=10, pady=3)
        return rb

    def save(self):
        title, frame = self.title_var.get(), self.frame_var.get()
        title = "" if title == NONE else title      # 서버는 빈 글자를 '떼기' 로 읽는다
        frame = "" if frame == NONE else frame
        self.say("다는 중...", U.FG_FAINT)

        def done(r, err):
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            self.say("달았습니다.")
            if self.on_saved:
                try:
                    self.on_saved()
                except Exception:                           # noqa: BLE001
                    pass
        run_async(self.root, lambda: self.app.api.equip_reward(title, frame),
                  done)

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


def _dialog(root, title, w, h):
    win = tk.Toplevel(root)
    U.style_window(win, title, w, h)
    U.apply_theme(win)
    win.configure(bg=U.BG, highlightthickness=2, highlightbackground=U.LINE2)
    U.dialog_bar(win, title)
    body = tk.Frame(win, bg=U.BG)
    body.pack(fill="both", expand=True, padx=18, pady=14)
    return win, body
