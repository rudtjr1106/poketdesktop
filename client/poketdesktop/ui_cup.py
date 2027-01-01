# -*- coding: utf-8 -*-
"""랜덤 배틀컵 (시즌 9 이벤트) - 이벤트 탭 · 상대 발견 카드 · 잇기. 서버는 server/app/cup.py.

    CupPane         허브의 탭: 뽑기 -> 순서 정하기 -> 상대 찾기 -> 배틀 -> 승 · 패, 데려가기, 보상 · 확률
    FoundCard       상대를 찾으면 오른쪽 아래에 뜨는 작은 카드 (키보드 입력을 안 뺏는다)
    CupController   app.cup - /api/me 의 cup 카드 · 소켓 밀기(t: cup) · 소켓이 없을 때 3초마다 묻기

볼 여섯 개를 여는 연출은 ui_cup_draw.py, 판은 실시간 배틀 창 그대로다 (ui_live_battle, kind='cup').

업무 중에 켜 두는 프로그램이다. 상대를 찾았다고 창을 띄우지 않는다 - 카드의 [수락] 을 눌러야 배틀 창이 열린다.
긴급 숨기기 중이면 카드도 안 띄우고 바로 '안 받는다' 고 알린다 (상대가 20초를 기다리지 않게).
"""
import datetime
import time
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from common import cup as CUP
from common.korean import natural

from . import sprite_cache, sprites
from . import ui_common as U
from .ui_common import run_async
from .ui_rift_battle import socket_live
from .ui_spectate import SpectateCard

NAME = CUP.NAME                         # 서버가 이름을 주면 그것을 쓴다
W, H = 900, 700
WAIT_POLL_MS = 3000                     # 기다리는데 소켓이 없다
WAIT_POLL_WS_MS = 8000                  # 소켓이 있다 (기다리는 사람 수만 고친다)
IDLE_POLL_MS = 60000
GRADE = {"S": "#ff9ad5", "A": "#f4c542", "B": "#6cb0ff", "C": "#b9c0d0"}
KST = datetime.timezone(datetime.timedelta(hours=9))


# ---------------------------------------------------------------- 순수 (검사가 바로 본다)
def day_text(iso, last=False):
    """'1월 5일 0시'. last 면 그 직전의 날 '1월 14일' (끝나는 때를 사람이 읽는 꼴로)."""
    try:
        t = datetime.datetime.fromisoformat(str(iso)).astimezone(KST)
    except ValueError:
        return ""
    if last:
        t -= datetime.timedelta(seconds=1)
        return "%d월 %d일" % (t.month, t.day)
    return "%d월 %d일 %d시" % (t.month, t.day, t.hour) + (" %d분" % t.minute if t.minute else "")


def left_text(sec):
    sec = max(0, int(sec or 0))
    if sec >= 3600:
        return "%d시간 %d분" % (sec // 3600, sec % 3600 // 60)
    return "%d분" % max(1, sec // 60) if sec >= 60 else "%d초" % sec


def clock_text(sec):
    return "%d:%02d" % divmod(max(0, int(sec or 0)), 60)


def record_text(wins, losses):
    return "%d승 %d패" % (int(wins or 0), int(losses or 0))


def stage_of(d):
    """탭이 지금 무엇을 보여 주나: none / draw / opening / ready / seeking / found / fighting / done."""
    d = d or {}
    run = d.get("run") or {}
    if run.get("state") == "active":
        if int(run.get("opened") or 0) < int(run.get("size") or 6):
            return "opening"
        if d.get("fighting"):
            return "fighting"
        if d.get("found"):
            return "found"
        return "seeking" if d.get("seek") else "ready"
    if d.get("canDraw"):
        return "draw"
    return "done" if run else "none"


def end_text(run, name=NAME):
    why, rec = run.get("why"), record_text(run.get("wins"), run.get("losses"))
    if why == "clear":
        return "%s! %s을 완주했습니다." % (rec, name)
    return {"loss": "%s로 도전이 끝났습니다.", "giveup": "%s에서 도전을 그만뒀습니다.",
            "over": "%s로 이벤트가 끝났습니다."}.get(why, "%s") % rec


def result_text(rec, out):
    """배틀 결과 창의 줄들: 이 판까지의 기록과 다음 보상 (rec = 끝난 판에 실려 온 cup)."""
    void = [] if out in ("win", "lose") else ["승패에 들어가지 않습니다."]
    if not rec:                              # 기록이 안 실려 왔다
        return void or [{"win": "1승을 더했습니다.", "lose": "1패가 늘었습니다."}[out]]
    if rec.get("state") == "done":
        return void + [end_text(rec)]
    text, need = record_text(rec.get("wins"), rec.get("losses")), rec.get("next")
    return void + [text + (" · %d승까지 %d승" % (need, need - int(rec.get("wins") or 0)) if need else "")]


def odds_text(odds):
    return "  ·  ".join("%s %d종 %d%%" % (g, odds[g]["n"], round(odds[g]["rate"] * 100)) for g in "SABC" if g in (odds or {}))


def moved(order, src, dst):
    """order 의 src 자리를 dst 자리로 옮긴 새 목록."""
    out = list(order)
    out.insert(dst, out.pop(src))
    return out


# ---------------------------------------------------------------- 켜짐 · 탭 열기
def _ctl(app):
    ctl = getattr(app, "cup", None)
    return ctl if callable(getattr(ctl, "on", None)) else None


def tab_on(app):
    """이벤트 탭 · 트레이 · 오른쪽 클릭 줄을 띄우나 - /api/me 의 cup 카드가 있을 때만."""
    ctl = _ctl(app)
    return bool(ctl is not None and ctl.on())


def open_tab(app):
    """배틀컵 탭을 연다. 이벤트가 켜지기 전에 지은 허브면 다시 짓는다 (ui_rift.open_tab 과 같다)."""
    if not tab_on(app):
        return None
    hub = getattr(app, "hub", None)
    if hub is not None and "cup" not in (getattr(hub, "frames", None) or {}):
        try:
            hub.close()
        except Exception:                                   # noqa: BLE001
            pass
        app.hub = None
    tab = getattr(app, "_tab", None)
    return tab("cup") if callable(tab) else None


def menu_row(app, pet=None):
    """포켓몬 오른쪽 클릭 메뉴의 줄 (이벤트가 켜져 있을 때만)."""
    if (pet is not None and getattr(pet, "id", 1) <= 0) or not tab_on(app):
        return None
    return {"text": _ctl(app).label(), "command": lambda: open_tab(app)}


# ---------------------------------------------------------------- 탭
class CupPane(object):

    def __init__(self, app, parent=None):
        self.app = app
        self.root = app.root
        self.alive = True
        self.data = None
        self.photos = {}
        self.blank = tk.PhotoImage(master=app.root, width=1, height=1)     # 도트가 오기 전 자리 (글이 안 밀리게)
        self.jobs = []
        self.poll_ms = None
        self._busy = False
        self._poll_job = None
        self._shape = None
        self._got_at = time.monotonic()
        self._drag = None               # 끌고 있는 줄 (order 의 자리)
        self.rows = []                  # 순서 줄들 (order 차례)
        self.draw_win = None
        self.build_win = None                # 기술 · 도구 고르는 창 (ui_cup_build)
        self.win = U.panel(parent, app.root, NAME, W, H, minw=720, minh=540, on_close=self.close)
        self.win.configure(bg=U.BG)
        if not U.is_embedded(self.win):
            U.install_wheel(self.win)
        self._header()
        self.status = U.status_line(self.win, "불러오는 중...", U.FG_DIM)
        self.status.pack(side="bottom", fill="x")
        holder = tk.Frame(self.win, bg=U.BG)
        holder.pack(fill="both", expand=True)
        self.cv = tk.Canvas(holder, bg=U.BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.cv, bg=U.BG)
        self._wid = self.cv.create_window((0, 0), window=self.body, anchor="nw")
        self.fit = U.scroll_fitter(self.cv, self.body, self._wid)
        U.scrollable(self.cv, 60)
        self.reload()
        self._clock()

    # ---------------- 틀 ----------------
    def _header(self):
        h = tk.Frame(self.win, bg=U.BG2, height=U.h(62))
        h.pack(fill="x")
        h.pack_propagate(False)
        inner = tk.Frame(h, bg=U.BG2)
        inner.pack(fill="both", expand=True, padx=16)
        self.head = tk.Label(inner, text=NAME, bg=U.BG2, fg=U.FG, font=(U.FAMILY_BLACK, U.pt(15)))
        self.head.pack(side="left")
        self.head_note = tk.Label(inner, text="", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS)
        self.head_note.pack(side="left", padx=(12, 0))
        U.ghost_button(inner, "새로고침", self.refresh, height=32).pack(side="right")
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

    def later(self, ms, fn):
        if not self.alive:
            return None
        j = self.root.after(ms, lambda: self.alive and fn())
        self.jobs.append(j)
        if len(self.jobs) > 200:
            del self.jobs[:-100]
        return j

    def _poll_later(self, ms):
        self.poll_ms = ms                     # 다음 묻기까지 (검사가 본다)
        if self._poll_job is not None:
            try:
                self.root.after_cancel(self._poll_job)
            except Exception:                               # noqa: BLE001
                pass
        self._poll_job = self.later(ms, lambda: self.reload(True))

    def say(self, text, color=U.FG_DIM):
        if self.alive:
            U.set_status(self.status, natural(text or ""), color)

    def _parent(self):
        return self.root if U.is_embedded(self.win) else self.win

    def on_shown(self):
        self.reload(True)

    # ---------------- 받아오기 ----------------
    def refresh(self):
        self._shape = None
        self.reload()

    def reload(self, quiet=False):
        if not self.alive or self._busy:
            return
        self._busy = True
        if not quiet:
            self.say("불러오는 중...")

        def done(r, err):
            self._busy = False
            if not self.alive:
                return
            if err:
                self.say(getattr(err, "message", str(err)), U.DANGER)
                return self._poll_later(10000)
            self.take(r)
            if not quiet:
                self.say("")
        run_async(self.root, lambda: self.app.api.cup(), done)

    def take(self, r):
        """GET /api/cup 답 (다른 요청의 답도 같은 꼴)을 받아 그린다."""
        self.data = r if isinstance(r, dict) else {}
        self._got_at = time.monotonic()
        shape = repr([self.data.get(k) for k in ("open", "canDraw", "run", "claim", "rewards", "fighting", "waiting")]
                     + [stage_of(self.data)])
        if self._drag is None and (shape != self._shape or not self.body.winfo_children()):
            self._shape = shape
            self.render()
        self._paint_clock()
        ctl = _ctl(self.app)
        if ctl is not None:
            ctl.took(self.data)
        if self.data.get("seek") or self.data.get("found"):
            self._poll_later(WAIT_POLL_WS_MS if socket_live(self.app) else WAIT_POLL_MS)
        else:
            self._poll_later(IDLE_POLL_MS)

    def _send(self, fn, ok_text="", after=None):
        if self._busy:
            return
        self._busy = True
        self.say("...")

        def done(r, err):
            self._busy = False
            if not self.alive:
                return
            if err:
                self.say(getattr(err, "message", str(err)), U.DANGER)
                return self._poll_later(1500)
            self.say(ok_text, U.GOOD)
            self.take(r)
            if after is not None:
                after(r)
        run_async(self.root, fn, done)

    # ---------------- 그리기 ----------------
    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.clock = None
        self.rows = []
        d = self.data or {}
        name = d.get("name") or NAME
        self.head.configure(text=name)
        self.head_note.configure(text="%s ~ %s" % (day_text(d["from"]), day_text(d["until"], True)) if d.get("from") else "")
        if d.get("claim"):
            self._claim(d["claim"])
        self._now(d, name)
        run = d.get("run") or {}
        if run.get("team") and stage_of(d) != "draw":
            self._team(run, stage_of(d))
        self._rewards(d)
        self._rules(d)

    def _box(self, title, border=None, sub=None):
        box = U.framed(self.body, bg=U.BG2, border=border or U.LINE)
        box.pack(fill="x", padx=16, pady=(10, 0))
        inner = tk.Frame(box, bg=U.BG2)
        inner.pack(fill="x", padx=16, pady=12)
        top = tk.Frame(inner, bg=U.BG2)
        top.pack(fill="x")
        tk.Label(top, text=title, bg=U.BG2, fg=U.FG, font=U.FONT_B).pack(side="left")
        if sub:
            tk.Label(top, text=sub, bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left", padx=(8, 0))
        return inner, top

    def _line(self, parent, text, fg=None, font=None, pady=(4, 0), bg=None):
        lab = tk.Label(parent, text=natural(text), bg=bg or U.BG2, fg=fg or U.FG_DIM, font=font or U.FONT_S, anchor="w",
                       justify="left")
        lab.pack(fill="x", pady=pady)
        U.wrap_to_width(lab)
        return lab

    def _now(self, d, name):
        """맨 위 칸: 지금 할 일 하나와 그 단추."""
        st, run = stage_of(d), d.get("run") or {}
        active = run.get("state") == "active"
        inner, top = self._box("내 도전" if active else "오늘의 뽑기", border=U.LINE2)
        if active and int(d.get("lossMax") or 3):
            self._score(inner, run, d)
        text, btns = "", []
        if st == "draw":
            if run:
                self._line(inner, "지난 도전: " + end_text(run, name))
            text = "포켓몬 여섯 마리를 랜덤으로 뽑아 다른 유저와 실시간으로 겨룹니다. 키운 포켓몬과 상관없이 모두 같은 조건입니다."
            btns = [("포켓몬 뽑기", self.draw, True)]
        elif st == "opening":
            text = "볼 %d개 가운데 %d개를 열었습니다." % (int(run.get("size") or 6), int(run.get("opened") or 0))
            btns = [("이어서 열기", self.open_draw, True)]
        elif st == "ready":
            text = "1번 포켓몬이 먼저 나갑니다. 아래에서 순서를 끌어서 바꾸고, 기술과 도구도 직접 고를 수 있습니다. 지금 기다리는 사람 %d명." % int(d.get("waiting") or 0)
            btns = [("상대 찾기", lambda: self.seek(True), True), ("도전 포기", self.give_up, False)]
        elif st == "seeking":
            text = "상대를 찾는 중입니다. 창을 닫아도 계속 찾고, 찾으면 화면 오른쪽 아래에 알려 드립니다. %d분이 지나면 대기열에서 나옵니다. 기다리는 사람 %d명." % (
                int((d.get("seek") or {}).get("max") or 600) // 60, int(d.get("waiting") or 0))
            btns = [("그만 찾기", lambda: self.seek(False), False)]
        elif st == "found":
            text = "상대를 찾았습니다. 화면 오른쪽 아래에서 수락해 주세요."
        elif st == "fighting":
            text = "배틀이 진행 중입니다."
            btns = [("배틀로 돌아가기", self.back_to_fight, True)]
        elif st == "done":
            text = end_text(run, name)
        else:
            text = "지금은 이벤트 기간이 아닙니다."
        self.main_text = self._line(inner, text, fg=U.FG, pady=(8, 0))
        if st in ("seeking", "done"):
            self.clock = self._line(inner, "", fg=U.ACCENT if st == "seeking" else U.FG_DIM)
        self.buttons = {}
        if btns:
            row = tk.Frame(inner, bg=U.BG2)
            row.pack(fill="x", pady=(10, 0))
            for label, cmd, main in btns:
                b = U.PushButton(row, label, cmd, height=U.h(38)) if main else U.ghost_button(row, label, cmd, height=U.h(38))
                b.pack(side="left", padx=(0, 10))
                self.buttons[label] = b

    def _score(self, parent, run, d):
        """이긴 칸 열 개와 진 칸 세 개."""
        row = tk.Frame(parent, bg=U.BG2)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text=record_text(run.get("wins"), run.get("losses")), bg=U.BG2, fg=U.FG,
                 font=(U.FAMILY_BLACK, U.pt(16))).pack(side="left", padx=(0, 14))
        for n, have, color in ((int(d.get("winMax") or 10), int(run.get("wins") or 0), U.ACCENT),
                               (int(d.get("lossMax") or 3), int(run.get("losses") or 0), U.DANGER)):
            for i in range(n):
                on = i < have                # 테두리: 빈 칸이 바탕과 같은 색인 테마가 있다 (에메랄드 · 금은)
                tk.Frame(row, bg=color if on else U.BG3, width=U.h(16), height=U.h(16), highlightthickness=1,
                         highlightbackground=color if on else U.LINE).pack(side="left", padx=(0, 4))
            tk.Frame(row, bg=U.BG2, width=U.h(12)).pack(side="left")

    # ---------------- 파티 ----------------
    def _team(self, run, st):
        order = [i for i in run.get("order") or [] if i < len(run["team"])]
        can = st in ("ready", "seeking") and len(order) == int(run.get("size") or 6)
        inner, _top = self._box("뽑은 포켓몬", sub="끌어서 순서를 바꿉니다" if can else None)
        self.list = tk.Frame(inner, bg=U.BG2)
        self.list.pack(fill="x", pady=(6, 0))
        self.build_btns = {}
        for pos, i in enumerate(order):
            self.rows.append(self._mon_row(self.list, pos, run["team"][i], can, i if can and st == "ready" else None))

    def _mon_row(self, parent, pos, m, can, idx=None):
        """idx 를 주면 기술 · 도구를 바꾸는 단추를 단다 (찾는 중 · 배틀 중에는 못 바꾼다)."""
        row = tk.Frame(parent, bg=U.BG3, highlightthickness=1, highlightbackground=U.LINE)
        row.pack(fill="x", pady=(0, 4))
        tk.Label(row, text=str(pos + 1), bg=U.BG3, fg=U.FG_DIM, font=U.FONT_B, width=3).pack(side="left")
        art = tk.Label(row, image=self.blank, bg=U.BG3, width=U.h(62), height=U.h(48))
        art.pack(side="left", padx=(0, 8), pady=3)
        self._art(art, m.get("num"))
        btn = None
        if idx is not None:
            btn = self.build_btns[idx] = U.ghost_button(row, "기술 · 도구", lambda: self.open_build(idx), height=U.h(30))
            btn.pack(side="right", padx=(6, 8))
        mid = tk.Frame(row, bg=U.BG3)
        mid.pack(side="left", fill="x", expand=True, pady=5)
        self._mon_text(mid, m)
        if can:
            self._bind_drag(row, row, btn.holder if btn is not None else None)
        return row

    def _mon_text(self, mid, m):
        top = tk.Frame(mid, bg=U.BG3)
        top.pack(fill="x")
        U.chip(top, m.get("grade") or "?", GRADE.get(m.get("grade"), U.BG2)).pack(side="left", padx=(0, 6))
        tk.Label(top, text=m.get("name") or m.get("species") or "?", bg=U.BG3, fg=U.FG, font=U.FONT_B).pack(side="left")
        for kr, tid in zip(m.get("types") or [], m.get("typeIds") or []):
            U.type_chip(top, kr, tid).pack(side="left", padx=(6, 0))
        bits = [m.get("abilityKr"), m.get("heldKr")]
        self._line(mid, "%s   %s" % (" · ".join(b for b in bits if b),
                                     " / ".join(mv.get("kr") or mv.get("key") or "?" for mv in m.get("moves") or [])),
                   font=U.FONT_XS, pady=(2, 0), bg=U.BG3)

    def _bind_drag(self, w, row, skip=None):
        """줄을 끌 수 있게 한다. skip(단추)은 뺀다 - 단추를 누르는데 줄이 끌리면 안 된다."""
        if w is skip:
            return
        try:
            w.configure(cursor="hand2")
        except tk.TclError:
            pass
        w.bind("<Button-1>", lambda _e: self._grab(row))
        w.bind("<B1-Motion>", lambda e: self._hover(e.y_root))
        w.bind("<ButtonRelease-1>", lambda e: self._drop(e.y_root))
        for c in w.winfo_children():
            self._bind_drag(c, row, skip)

    def _slot_at(self, y_root):
        """화면 높이 y 가 몇 번째 줄인가."""
        for i, r in enumerate(self.rows):
            if y_root < r.winfo_rooty() + r.winfo_height():
                return i
        return len(self.rows) - 1

    def _grab(self, row):
        self._drag = self.rows.index(row)
        row.configure(highlightbackground=U.ACCENT)

    def _hover(self, y_root):
        if self._drag is None:
            return
        at = self._slot_at(y_root)
        for i, r in enumerate(self.rows):
            r.configure(highlightbackground=U.ACCENT if i in (at, self._drag) else U.LINE)

    def _drop(self, y_root):
        src, self._drag = self._drag, None
        if src is None or not self.rows:
            return
        dst = self._slot_at(y_root)
        for r in self.rows:
            r.configure(highlightbackground=U.LINE)
        if dst != src:
            self.set_order(moved(self.data["run"]["order"], src, dst))

    def set_order(self, order):
        self._send(lambda: self.app.api.cup_order(order), "순서를 바꿨습니다.")

    def _art(self, label, num):
        if not num:
            return
        if num in self.photos:
            return label.configure(image=self.photos[num])

        def work():
            path = sprite_cache.ensure(self.app.api, num, False)
            if not path:
                return None
            anim = sprites.load_animation(path, U.h(44), 0.2, 4.0, max_frames=1, max_size=(U.h(60), U.h(48)))
            return sprites.to_rgba(anim.frames[sprites.LEFT][0], anim.key)

        def done(img, err):
            if not self.alive or err or img is None:
                return
            # 같은 종이 두 곳(파티 · 데려가기)에 있으면 답이 두 번 온다 - 새로 만들면 먼저 건 그림이 지워진다
            ph = self.photos.get(num)
            if ph is None:
                ph = self.photos[num] = ImageTk.PhotoImage(img)
            try:
                label.configure(image=ph)
            except tk.TclError:
                pass
        run_async(self.root, work, done)

    # ---------------- 데려가기 ----------------
    def _claim(self, c):
        inner, _top = self._box("완주 보상 · 한 마리 데려가기", border=U.ACCENT, sub="%s까지" % day_text(c.get("until")))
        self._line(inner, "뽑은 여섯 마리 가운데 한 마리를 내 포켓몬으로 데려갈 수 있습니다. 한 번만 고를 수 있습니다.")
        self.claim_btns = {}
        for i, m in enumerate(c.get("team") or []):
            row = tk.Frame(inner, bg=U.BG3)
            row.pack(fill="x", pady=(4, 0))
            if m.get("canClaim") is not False:
                b = self.claim_btns[i] = U.PushButton(row, "데려가기", lambda n=i, x=m: self.claim(n, x), height=U.h(32),
                                                      font=U.FONT_B)
                b.pack(side="right", padx=8, pady=6)
            else:
                tk.Label(row, text="데려갈 수 없음", bg=U.BG3, fg=U.FG_FAINT, font=U.FONT_XS).pack(side="right", padx=8)
            art = tk.Label(row, image=self.blank, bg=U.BG3, width=U.h(62), height=U.h(48))
            art.pack(side="left", padx=8, pady=3)
            self._art(art, m.get("num"))
            mid = tk.Frame(row, bg=U.BG3)
            mid.pack(side="left", fill="x", expand=True, pady=5)
            self._mon_text(mid, m)

    def claim(self, idx, m):
        from .ui_box import confirm
        name = m.get("name") or "이 포켓몬"
        if not confirm(self._parent(), "데려가기", natural("%s을(를) 내 포켓몬으로 데려갈까요? 한 번 고르면 바꿀 수 없습니다." % name),
                       danger=False, ok_text="데려가기"):
            return
        self._send(lambda: self.app.api.cup_claim(idx), "%s을(를) 데려왔습니다." % name, lambda _r: self._sync())

    def _sync(self):
        fn = getattr(self.app, "request_sync", None)
        if callable(fn):
            fn()

    # ---------------- 보상 · 규칙 ----------------
    def _rewards(self, d):
        inner, _top = self._box("승수 보상", sub="닿는 순간 받습니다")
        for r in d.get("rewards") or []:
            row = tk.Frame(inner, bg=U.BG2)
            row.pack(fill="x", pady=(5, 0))
            got = bool(r.get("got"))
            tk.Label(row, text="%d승" % r["wins"], bg=U.BG2, fg=U.ACCENT, font=U.FONT_B, width=5, anchor="w").pack(side="left")
            tk.Label(row, text="받음" if got else ("한 번" if r.get("once") else "도전마다"), bg=U.BG2,
                     fg=U.GOOD if got else U.FG_FAINT, font=U.FONT_XS).pack(side="right")
            lab = tk.Label(row, text=" + ".join(r.get("names") or []), bg=U.BG2, fg=U.FG, font=U.FONT_S, anchor="w",
                           justify="left")
            lab.pack(side="left", fill="x", expand=True)
            U.wrap_to_width(lab)

    def _rules(self, d):
        box = tk.Frame(self.body, bg=U.BG)
        box.pack(fill="x", padx=16, pady=(12, 16))
        total = sum(v["n"] for v in (d.get("odds") or {}).values())
        for ln in (
            "뽑기는 하루에 한 번입니다. %d패를 하거나 %d승을 하면 도전이 끝나고, 며칠에 걸쳐 이어 할 수 있습니다." % (
                int(d.get("lossMax") or 3), int(d.get("winMax") or 10)),
            "더 진화하지 않는 포켓몬 %d종이 모두 같은 확률로 나옵니다. 등급은 종족값으로 나눈 것입니다." % total,
            "등급별 확률: " + odds_text(d.get("odds")),
            "포켓몬은 뽑은 그대로 쓰고, 기술과 도구는 배틀 사이에 언제든 바꿀 수 있습니다. 기술머신이 없어도 됩니다.",
            "모두 Lv.%d이고 특성은 정해져 있습니다. 성격과 노력치는 고른 기술에 맞춰집니다. 메가진화 · Z기술 · 테라스탈은 쓸 수 없습니다." % int(
                d.get("level") or 50),
            "승수가 비슷한 사람끼리 만납니다. 같은 사람과는 하루에 한 번, 한 도전에서도 한 번만 만납니다.",
            "배틀에서 세 번 이어서 시간을 넘기면 기권패입니다. 무승부는 승패에 들어가지 않습니다.",
        ):
            self._line(box, "· " + ln, fg=U.FG_FAINT, font=U.FONT_XS, pady=(1, 0), bg=U.BG)

    # ---------------- 흐르는 시간 ----------------
    def _paint_clock(self):
        lab = getattr(self, "clock", None)
        d = self.data or {}
        if lab is None:
            return
        gone = time.monotonic() - self._got_at
        if d.get("seek"):
            text = "기다린 시간 %s" % clock_text(d["seek"].get("waited", 0) + gone)
        elif d.get("nextDrawIn") and d.get("open"):
            text = "다음 뽑기까지 %s" % left_text(d["nextDrawIn"] - gone)
        else:
            text = ""
        try:
            lab.configure(text=text)
        except tk.TclError:
            pass

    def _clock(self):
        d = self.data or {}
        self._paint_clock()
        if d.get("nextDrawIn") and time.monotonic() - self._got_at > d["nextDrawIn"] + 1:
            self.reload(True)                # 자정이 지났다
        self.later(1000, self._clock)

    # ---------------- 동작 ----------------
    def draw(self):
        self._send(lambda: self.app.api.cup_draw(), "", lambda _r: self.open_draw())

    def open_draw(self):
        from .ui_cup_draw import DrawWindow
        run = (self.data or {}).get("run") or {}
        if self.draw_win is not None and self.draw_win.alive:
            return self.draw_win.focus()
        if run.get("next") is None:
            return self.reload(True)
        self.draw_win = DrawWindow(self.app, run, self._drawn)
        return self.draw_win

    def _drawn(self, state):
        self.draw_win = None
        if self.alive:
            if state:
                self.take(state)
            else:
                self.reload(True)

    def open_build(self, idx):
        """한 마리의 기술 · 도구를 고르는 창."""
        from .ui_cup_build import BuildWindow
        run = (self.data or {}).get("run") or {}
        if self._busy or idx >= len(run.get("team") or []):
            return None
        if self.build_win is not None and self.build_win.alive:
            if self.build_win.idx == idx:
                return self.build_win.focus()
            self.build_win.ask_close()
            if self.build_win is not None:       # 안 닫겠다고 했다
                return None
        self.build_win = BuildWindow(self.app, idx, run["team"], self._built)
        return self.build_win

    def _built(self, state):
        self.build_win = None
        if self.alive and state:
            self.say("기술과 도구를 바꿨습니다.", U.GOOD)
            self.take(state)

    def seek(self, on):
        self._send(lambda: self.app.api.cup_seek(on), "" if on else "그만 찾습니다.")

    def give_up(self):
        from .ui_box import confirm
        if not confirm(self._parent(), "도전 포기", "이 여섯 마리로 하는 도전을 끝낼까요? 오늘 뽑았다면 내일 다시 뽑을 수 있습니다.",
                       danger=True, ok_text="포기"):
            return
        self._send(lambda: self.app.api.cup_giveup(), "도전을 끝냈습니다.")

    def back_to_fight(self):
        ctl = _ctl(self.app)
        if ctl is not None:
            ctl.open_fight()

    # ---------------- 끝 ----------------
    def close(self):
        if not self.alive:
            return
        self.alive = False
        for j in self.jobs:
            try:
                self.root.after_cancel(j)
            except Exception:                               # noqa: BLE001
                pass
        self.jobs = []
        for w in (self.draw_win, self.build_win):
            if w is not None:
                w.close()
        self.draw_win = self.build_win = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.photos.clear()                  # 창이 없어진 뒤 여기서(Tk 스레드에서) 놓는다
        self.blank = None


# ---------------------------------------------------------------- 상대 발견 카드
class FoundCard(SpectateCard):
    """'상대를 찾았습니다 · 5승 1패  [수락] 18'. 20초가 지나면 스스로 닫힌다 (서버가 대기열에서 뺀다)."""

    def __init__(self, ctl, title, text, left, on_accept):
        self.accepted = False
        self.left = None                     # (부모가 만들면서 step 을 한 번 부른다)
        self.until = time.monotonic() + left
        SpectateCard.__init__(self, ctl)
        self.title.configure(text=title)
        self.left = tk.Label(self.title.master, text="", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS)
        self.left.pack(side="right", padx=(0, 6))
        self._accept = on_accept
        self.notice(text, "수락", self.accept)
        self._gone = None                    # 닫는 때는 서버가 준 남은 시간으로
        self.step(time.monotonic())

    def accept(self):
        if self.accepted:
            return
        self.wait_foe()
        self._accept()

    def wait_foe(self):
        """나는 받았다 - 상대의 답을 기다린다."""
        self.accepted = True
        for c in self.body.winfo_children():
            c.destroy()
        self.note_btn = None
        self.note_text = "수락했습니다. 상대를 기다리는 중입니다."
        tk.Label(self.body, text=self.note_text, bg=U.BG, fg=U.FG, font=U.FONT_S, anchor="w").pack(fill="x")
        self._place()

    def step(self, now):
        left = self.until - now
        if left <= -2:                       # 알림이 안 왔다 - 스스로 닫고 다시 묻는다
            return self.ctl.found_over()
        if self.left is not None:
            self.left.configure(text="%d초" % max(0, int(left + 0.99)))


OUT_TEXT = {"time": "10분 동안 상대를 찾지 못해 대기열에서 나왔습니다.", "answer": "수락하지 않아 대기열에서 나왔습니다."}
OUT_QUIET = ("live", "over")             # 다른 배틀이 열렸다 · 이벤트가 끝났다 - 카드로 붙잡지 않는다


class OutCard(SpectateCard):
    """'대기열에서 나왔습니다 [다시 찾기]' - 탭을 닫고 기다리던 사람은 이것이 없으면 계속 찾는 줄 안다."""
    accepted = True                          # × 를 눌러도 서버에 보낼 답이 없다 (CupController.close_card)

    def __init__(self, ctl, title, text, again):
        SpectateCard.__init__(self, ctl)
        self.title.configure(text=title)
        self.notice(text, "다시 찾기", again)


# ---------------------------------------------------------------- 잇기
class CupController(object):
    """app.cup - 이벤트 켜짐 · 밀기 · 상대 발견 카드 · 소켓 없는 대기열 지키기."""

    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.info = None                     # /api/me 의 cup 카드
        self.card = None                     # FoundCard
        self.waiting = False
        self._job = None
        self._asking = False

    # ---------------- 켜짐 ----------------
    def note(self, card):
        self.info = card if isinstance(card, dict) else None
        if not self.on():
            self.waiting = False
            return self.close_found()
        if self.info.get("found"):
            self.show_found(self.info["found"])
        if self.info.get("seek") or self.info.get("found"):
            self.set_waiting(True)
        elif self.waiting:
            self.ask()                       # 서버를 새로 올리면 대기열이 빈다. 이 답이 누르기 전의 것일 수도 있어 물어본다

    def on_socket_open(self):
        """알림 소켓이 (다시) 붙었다. 끊긴 사이에 온 알림은 잃어버렸다."""
        if self.on() and (self.waiting or self.card is not None):
            self.ask()

    def on(self):
        return isinstance(self.info, dict)

    def label(self):
        c, bits = self.info or {}, []
        if self.waiting:
            bits.append("상대 찾는 중")
        elif c.get("active"):
            bits.append(record_text(c.get("wins"), c.get("losses")))
        if c.get("claim"):
            bits.append("데려가기")
        return (c.get("name") or NAME) + (" (%s)" % " · ".join(bits) if bits else "")

    def pane(self):
        hub = getattr(self.app, "hub", None)
        p = (getattr(hub, "panes", None) or {}).get("cup") if hub is not None else None
        return p if (p is not None and getattr(p, "alive", False)) else None

    def _reload(self):
        p = self.pane()
        if p is not None:
            p.reload(True)

    def _say(self, text, color=None):
        p = self.pane()
        if p is not None:
            p.say(text, color or U.FG_DIM)

    # ---------------- 밀기 ----------------
    def on_push(self, ev):
        s = (ev or {}).get("s")
        if s == "found":
            self.show_found({"left": ev.get("left") or 20})
            self._reload()
        elif s == "open":
            self.waiting = False
            self.close_found()
            self.open_fight()
            self._reload()
        elif s == "back":
            self.close_found()
            self.set_waiting(True)
            self._reload()
            self._say("상대가 받지 않아 다시 찾고 있습니다.")
        elif s == "out":
            was, self.waiting = self.waiting or self.card is not None, False
            self.close_found()
            if was:
                self.left_queue((ev or {}).get("why"))
        elif s == "sync":
            self._reload()
            fn = getattr(self.app, "request_sync", None)
            if callable(fn):
                fn()                         # 보상이 왔을 수 있다 (가방 · 알)

    def took(self, d):
        """탭이 받은 상태 (또는 스스로 물은 것)로 맞춘다."""
        d = d or {}
        if self.info is not None:
            run = d.get("run") or {}
            self.info.update(active=run.get("state") == "active", wins=run.get("wins") or 0,
                             losses=run.get("losses") or 0, claim=bool(d.get("claim")))
        if d.get("found"):
            self.show_found(d["found"])
        elif not isinstance(self.card, OutCard):
            self.close_found()
        if d.get("seek") or d.get("found"):
            self.set_waiting(True)
        else:
            was, self.waiting = self.waiting, False
            if d.get("fighting") and was:
                self.open_fight()            # 'open' 밀기를 놓쳤다

    def left_queue(self, why=None):
        """기다리던 사람이 대기열에서 빠졌다. 탭이 있으면 탭에, 없으면 화면 구석에 알린다."""
        text = OUT_TEXT.get(why, "대기열에서 나왔습니다.")
        if self.pane() is not None:
            self._reload()
            self._say(text + " 다시 하려면 상대 찾기를 눌러 주세요.")
        elif why not in OUT_QUIET and not self._hidden():
            self.card = OutCard(self, (self.info or {}).get("name") or NAME, text, self.seek_again)

    def seek_again(self):
        self.close_found()

        def done(r, err):
            if err:
                return open_tab(self.app)    # 왜 안 되는지는 탭이 보여 준다
            self.took(r)
        run_async(self.root, lambda: self.app.api.cup_seek(True), done)

    # ---------------- 상대 발견 ----------------
    def _hidden(self):
        fn = getattr(self.app, "stealth_on", None)
        return bool(callable(fn) and fn())

    def show_found(self, f):
        if self._hidden():
            if not f.get("accepted"):
                self.answer(False)
            return
        if isinstance(self.card, OutCard):
            self.close_found()
        if self.card is not None and self.card.alive:
            return
        rec = record_text((self.info or {}).get("wins"), (self.info or {}).get("losses"))
        self.card = FoundCard(self, (self.info or {}).get("name") or NAME, "상대를 찾았습니다 · 내 기록 %s" % rec,
                              float(f.get("left") or 20), lambda: self.answer(True))
        if f.get("accepted"):
            self.card.wait_foe()

    def answer(self, ok):
        def done(r, err):
            if err:
                self.close_found()
                self._reload()
                return self._say(getattr(err, "message", str(err)), U.DANGER)
            self.took(r)
            p = self.pane()
            if p is not None:
                p.take(r)
        run_async(self.root, lambda: self.app.api.cup_answer(ok), done)

    def close_card(self):
        """카드의 × - 안 받는다."""
        c = self.card
        said = c is not None and not c.accepted
        self.close_found()
        if said:
            self.answer(False)

    def close_found(self):
        c, self.card = self.card, None
        if c is not None:
            c.close()

    def found_over(self):
        """남은 시간이 다 됐는데 알림이 없다 - 카드를 치우고 상태를 묻는다."""
        self.close_found()
        self.ask()

    # ---------------- 판 ----------------
    def open_fight(self):
        """열린 판의 배틀 창을 띄운다. 끝난 판의 결과 창이 남아 있으면 치우고 연다."""
        b = getattr(self.app, "live_battle", None)
        if b is not None and getattr(b, "_result_shown", False):
            try:
                b.close()
            except Exception:                               # noqa: BLE001
                pass
        fn = getattr(self.app, "check_live", None)
        if callable(fn):
            fn()

    # ---------------- 소켓 없는 대기열 지키기 ----------------
    def set_waiting(self, on):
        self.waiting = bool(on)
        if self.waiting and self._job is None:
            self._job = self.root.after(WAIT_POLL_MS, self._keep)

    def _keep(self):
        """기다리는 동안: 탭이 닫혀 있고 소켓도 없으면 3초마다 묻는다 (서버가 자리를 안 빼게 · 상대를 찾은 것을 알게)."""
        self._job = None
        if not self.waiting or not self.on():
            return
        self._job = self.root.after(WAIT_POLL_MS, self._keep)
        if self.pane() is None and not socket_live(self.app):
            self.ask()

    def ask(self):
        if self._asking:
            return
        self._asking = True

        def done(r, err):
            self._asking = False
            if err:
                return
            was = self.waiting
            self.took(r)
            if was and not self.waiting and not (r or {}).get("fighting"):
                self.left_queue()            # 알림을 놓쳤다 (서버가 새로 떴거나 소켓이 끊겨 있었다)
        run_async(self.root, lambda: self.app.api.cup(), done)

    def clear(self):
        """로그아웃 · 세션 끊김."""
        self.info, self.waiting = None, False
        if self._job is not None:
            try:
                self.root.after_cancel(self._job)
            except Exception:                               # noqa: BLE001
                pass
            self._job = None
        self.close_found()
