# -*- coding: utf-8 -*-
"""시간의 균열 (시즌 8, 12/16 ~ 12/30) — 이벤트 탭 · 앱 쪽 길잡이 (design-notes/2026-12-13-rift-raid.md).

## 탭 (RiftPane)

전부 서버(GET /api/rift)가 준 값으로만 그린다 - 열림 · ★ · 잡기 권리 · 집결 · 오늘의 기운 · 팀 · 대기열 · 코드 방 ·
첫 클리어. 시즌 8 전(404)은 '시즌 8 부터', ready 가 거짓이면 '준비 중', 기간 밖이면 서버의 message.

  · 균열 여덟 칸 (이틀마다 하나, 4 x 2): 열리기 전에는 어느 전설인지 아무도 모른다 - 서버가 그 칸이 열릴 때 뽑고,
    그 전에는 num 이 null · 이름 '???'. 앱도 '?' 그림과 여는 날만 보이고 도트를 묻지 않는다 (판 순서가 새지 않게).
    열린 칸: 깬 ★, 잡기 (권리 ★n → 볼 던지기 / 잡음). 깬 ★ 가 있고 아직 안 잡았으면
    '★n로 잡기' (전설마다 한 번, ★ 가 높을수록 좋은 개체).
  · 고른 전설: ★ 고르기 (깬 ★ 다음까지, ★4 · ★5 는 집결 창에서만) → 대기열 서기 / 코드 방 만들기, 코드로 들어가기.
  · 내 대기열 · 코드 방: 몇 명 · 시작까지 남은 초 · 방장 시작 · 나가기. 판이 열리면 판 창(ui_rift_battle)으로.
  · 레이드 팀 (1~3마리) - ui_season.TeamWindow 를 spec 으로. 첫 클리어 기록 (사람 · 포켓몬 · 기술 · 시간, 도구 없음).

## 앱 쪽 (RiftController, app.rift)

  · /api/me 의 rift 카드(note) - 이벤트 창 밖 · 시즌 전이면 None. 켜져 있을 때만 탭 · 트레이 줄 · 오른쪽 클릭 줄.
  · 밀기 {"t": "rift", "kind": room|events|sync|over|queue} (visit.on_event → app.on_rift_push → on_push):
    판이 열리면(room 의 state fighting) 판 창을 연다 - 같은 판은 한 번만 저절로 연다 (닫은 창을 다시 띄우지 않게).
  · 집결 빛기둥 (11시 · 21시 10분 전 ~ 열리고 5분): raid_fx.RaidPillar 를 쓴다. 이벤트 화면 설정(eventPopups)을 끄면,
    판 · 대기열 · 방에 있으면 안 띄운다. 누르면 탭을 열고 그 집결에는 다시 안 띄운다.
  · 소켓이 없으면 대기열 · 대기실에 있는 동안 3초마다 방을 묻는다 (서버는 45초 소식이 없으면 대기열에서 뺀다 ·
    판이 열린 것도 이걸로 안다). 판 창은 스스로 1초마다 묻는다.
"""
import datetime
import json
import time
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from common.korean import natural

from . import ball_menu, chime, config, sprite_cache, sprites
from . import ui_common as U
from . import ui_rift_battle as RBW
from .ui_common import run_async

W, H = 900, 700
KST = datetime.timezone(datetime.timedelta(hours=9))
DAYS = "월화수목금토일"

WAIT_POLL_MS = 3000          # 대기열 · 대기실에서 소켓이 없을 때 (서버는 45초 소식이 없으면 뺀다)
WAIT_POLL_WS_MS = 10000      # 소켓이 있을 때 (밀기가 오지만 혹시 놓쳐도)
IDLE_POLL_MS = 30000
PILLAR_CHECK_MS = 20000
SHOW_BEFORE = 600            # 집결 10분 전부터 빛기둥
SHOW_AFTER = 300             # 집결이 열리고 5분까지
GOLD = "#ffd23c"

# 시간이 흘러 저절로 바뀌는 값 - 다시 그릴지 따질 때 뺀다 (남은 시간은 시계가 1초마다 적는다)
TICKING = ("now", "endsIn", "nextIn", "startsIn", "leftSec", "seq", "view", "day")

# 오늘의 기운 - 서버는 이름만 준다 (세기는 비공개). 종류마다 짧은 풀이
MOD_DESC = {
    "weather": "하루 종일 날씨가 깔린다",
    "heal_mult": "회복량이 달라진다",
    "mark_extra": "표식이 한 번 더 온다",
    "boss_gauge": "보스 게이지가 빨리 찬다",
    "no_priority": "상대를 노리는 우선도 기술을 못 쓴다",
    "boss_no_status": "보스가 상태이상에 걸리지 않는다",
    "crit_up": "우리 쪽 급소율이 오른다",
    "type_bonus": "팀 타입이 다양할수록 세진다",
    "gauge_all": "모두의 게이지가 빨리 찬다",
    "tele_short": "예고가 짧아진다",
}


# ---------------------------------------------------------------- 자료 (검사도 쓴다)
def shape_of(d):
    def strip(o):
        if isinstance(o, dict):
            return dict((k, strip(v)) for k, v in o.items() if k not in TICKING)
        if isinstance(o, list):
            return [strip(v) for v in o]
        return o
    try:
        return json.dumps(strip(d or {}), sort_keys=True, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return None


def kst(iso):
    """ISO 시각 → KST datetime (못 읽으면 None)."""
    try:
        t = datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return t.astimezone(KST)


def day_text(iso, hour=True):
    t = kst(iso)
    if t is None:
        return ""
    s = "%d/%d(%s)" % (t.month, t.day, DAYS[t.weekday()])
    return s + (" %d시" % t.hour if hour else "")


def secs_text(secs):
    try:
        s = int(round(float(secs)))
    except (TypeError, ValueError):
        return ""
    return "%d분 %02d초" % (s // 60, s % 60)


def hm(sec):
    sec = max(0, int(sec))
    h, m = sec // 3600, (sec % 3600) // 60
    if h:
        return "%d시간 %d분" % (h, m)
    if m:
        return "%d분 %d초" % (m, sec % 60)
    return "%d초" % sec


LEG_COLS = 4                 # 균열 칸 줄마다 (여덟 = 4 x 2)
COUNT_KR = {6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉", 10: "열"}


def legend_id(card):
    """그 칸의 전설 번호 (대기열 · 방 · 잡기에 쓰는 num). 아직 안 열린 칸(num null)은 None."""
    if not isinstance(card, dict):
        return None
    if "num" in card:
        return card.get("num")
    for k in ("legend", "id", "key"):
        v = card.get(k)
        if v is not None:
            return v
    return None


def hidden(card):
    """아직 안 열려 어느 전설인지 모르는 칸 (num null)."""
    return isinstance(card, dict) and legend_id(card) is None


def card_key(card, i=0):
    """칸 열쇠 - 열린 칸은 전설 번호, 숨은 칸은 slot (숨은 칸끼리 겹치지 않게)."""
    num = legend_id(card)
    if num is not None:
        return num
    return "slot%s" % ((card or {}).get("slot") or (i + 1))


def open_text(iso):
    """'12/20(일) 0시에 열립니다'."""
    d = day_text(iso)
    return ("%s에 열립니다" % d) if d else "곧 열립니다"


def find_legend(d, num):
    """GET /api/rift 의 legends 에서 그 전설 칸 (숨은 칸은 번호가 없어 못 찾는다)."""
    if num is None:
        return None
    for c in (d or {}).get("legends") or []:
        if isinstance(c, dict) and legend_id(c) == num:
            return c
    return None


def catch_of(card):
    """그 전설의 잡기 상태 {state: right|caught, star, ballOptions?} (없으면 {})."""
    c = (card or {}).get("catch")
    if isinstance(c, dict):
        return c
    if isinstance(c, str):
        return {"state": c}
    return {}


def cleared_of(card):
    c = (card or {}).get("cleared")
    if isinstance(c, list):
        return sorted(int(x) for x in c if isinstance(x, (int, float)))
    if isinstance(c, int):
        return list(range(1, c + 1))
    return []


def star_ok(card, star, rules, rally_open):
    """(그 ★ 에 설 수 있나, 안 되면 까닭)."""
    high = int((rules or {}).get("highStar") or 4)
    nxt = card.get("next")
    top = int(nxt) if nxt else 5
    if star > top:
        return False, "★%d 는 ★%d 를 깬 뒤에 열립니다." % (star, star - 1)
    if star >= high and not rally_open:
        return False, "★%d · ★5 는 집결 시각에만, 4명이 다 차야 열립니다." % high
    return True, ""


def waiting_of(d):
    """대기열에 서 있거나 대기실(코드 방 · 매칭된 방)에 있나."""
    d = d or {}
    room = d.get("room") or {}
    return bool(d.get("queue")) or room.get("state") in ("lobby", "starting")


def _ctl(app):
    ctl = getattr(app, "rift", None)
    return ctl if callable(getattr(ctl, "on", None)) else None


def tab_on(app):
    """이벤트 탭 · 트레이 · 오른쪽 클릭 줄을 띄우나 - /api/me 의 rift 카드가 켜져 있을 때만."""
    ctl = _ctl(app)
    return bool(ctl is not None and ctl.on())


def open_tab(app):
    """균열 탭을 연다. 허브가 균열 탭 없이 지어졌으면(이벤트가 켜지기 전에 연 허브) 다시 짓는다."""
    if not tab_on(app):
        return None
    hub = getattr(app, "hub", None)
    if hub is not None and "rift" not in (getattr(hub, "frames", None) or {}):
        try:
            hub.close()
        except Exception:                                   # noqa: BLE001
            pass
        app.hub = None
    tab = getattr(app, "_tab", None)
    return tab("rift") if callable(tab) else None


def menu_row(app, pet=None):
    """포켓몬 오른쪽 클릭 메뉴의 줄 (이벤트가 켜져 있을 때만)."""
    if pet is not None and getattr(pet, "id", 1) <= 0:
        return None
    ctl = _ctl(app)
    if ctl is None or not ctl.on():
        return None
    return {"text": ctl.label(), "command": lambda: open_tab(app)}


def _socket_live(app):
    return RBW.socket_live(app)


# ---------------------------------------------------------------- 탭
class RiftPane(object):

    def __init__(self, app, parent=None):
        self.app = app
        self.root = app.root
        self.alive = True
        self.data = None
        self.err = None
        self.photos = {}
        self.jobs = []
        self._busy = False
        self._poll_job = None
        self._shape = None
        self.poll_ms = None
        self._got_at = time.monotonic()
        self.selected = None          # 고른 전설 번호
        self.star = 1
        self.code_var = tk.StringVar()
        self.win = U.panel(parent, app.root, "시간의 균열", W, H, minw=760, minh=560, on_close=self.close)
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
        tk.Label(inner, text="시간의 균열", bg=U.BG2, fg=U.FG, font=(U.FAMILY_BLACK, U.pt(15))).pack(side="left")
        self.head_note = tk.Label(inner, text="", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS)
        self.head_note.pack(side="left", padx=(12, 0))
        self.refresh_btn = U.ghost_button(inner, "새로고침", self.refresh, height=32)
        self.refresh_btn.pack(side="right")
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
                self.err = err
                if getattr(err, "status", 0) == 404:
                    self.data = None
                    self._shape = None
                    self.render()
                    return
                self.say(getattr(err, "message", str(err)), U.DANGER)
                return self._poll_later(10000)
            self.err = None
            self.take(r)
            if not quiet or self.status._label.cget("text") == "불러오는 중...":
                self.say("")
        run_async(self.root, lambda: self.app.api.rift(), done)

    def take(self, r):
        """GET /api/rift 답 (또는 밀기로 고친 자료)을 받아 그린다."""
        self.data = r if isinstance(r, dict) else {}
        self._got_at = time.monotonic()
        shape = shape_of(self.data)
        if shape is None or shape != self._shape or not self.body.winfo_children():
            self._shape = shape
            self.render()
        else:
            self._paint_clock()
        self._after_data()

    def _after_data(self):
        d = self.data or {}
        ctl = _ctl(self.app)
        room = d.get("room") or {}
        if ctl is not None:
            ctl.set_waiting(waiting_of(d))
            if room.get("state") == "fighting":
                ctl.open_battle({"room": room}, auto=True)
        self._schedule()

    def _schedule(self):
        d = self.data or {}
        if waiting_of(d):
            return self._poll_later(WAIT_POLL_WS_MS if _socket_live(self.app) else WAIT_POLL_MS)
        ms = IDLE_POLL_MS
        rally = d.get("rally") or {}
        for k in ("endsIn", "nextIn"):
            v = rally.get(k)
            if isinstance(v, (int, float)) and v >= 0:
                ms = min(ms, int(v * 1000) + 1500)
        self._poll_later(max(1500, ms))

    def on_push(self, ev):
        """controller 가 넘긴 queue · room 밀기 - 묻지 않고 그 자리에서 고친다."""
        if not self.alive or not isinstance(ev, dict) or self.data is None:
            return
        kind = ev.get("kind")
        d = dict(self.data)
        if kind == "queue":
            d["queue"] = ev.get("queue")
            if ev.get("note"):
                self.say(ev["note"], U.ACCENT)
        elif kind == "room" and isinstance(ev.get("room"), dict):
            room = ev["room"]
            d["room"] = room if room.get("state") != "done" else None
            if room.get("state") in ("fighting", "starting"):
                d["queue"] = None
        elif kind == "over":
            d["room"] = None
            if ev.get("note"):
                self.say(ev["note"], U.ACCENT)
            self.take(d)
            return self.reload(True)                    # 깬 ★ · 첫 클리어가 바뀌었다
        else:
            return
        self.take(d)

    # ---------------- 그리기 ----------------
    def _clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def render(self):
        self._clear()
        self.clock = None
        self.queue_clock = None
        if self.data is None:
            return self._closed()
        d = self.data
        self._banner(d)
        self._mine(d)
        self._legends(d)
        self._action(d)
        self._team(d)
        self._hall(d)
        self._rules(d)
        self._paint_clock()
        try:
            self.head_note.configure(text=("%s ~ %s" % (day_text(d.get("start"), False),
                                                        day_text(self._last_day(d), False))) if d.get("start") else "")
        except tk.TclError:
            pass

    @staticmethod
    def _last_day(d):
        e = kst(d.get("end"))
        if e is None:
            return None
        return (e - datetime.timedelta(seconds=1)).isoformat()

    def _closed(self):
        err = self.err
        msg = getattr(err, "message", None) or "시간의 균열은 시즌 8 부터 열립니다."
        box = U.framed(self.body, bg=U.BG2)
        box.pack(fill="x", padx=16, pady=(16, 0))
        tk.Label(box, text="시간의 균열", bg=U.BG2, fg=U.FG, font=U.FONT_H).pack(anchor="w", padx=16, pady=(14, 4))
        lab = tk.Label(box, text=natural(msg), bg=U.BG2, fg=U.FG_DIM, font=U.FONT_S, anchor="w", justify="left")
        lab.pack(fill="x", padx=16, pady=(0, 14))
        U.wrap_to_width(lab)
        self.say(msg)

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

    def _line(self, parent, text, fg=None, font=None, pady=(4, 0), bg=U.BG2):
        lab = tk.Label(parent, text=natural(text), bg=bg, fg=fg or U.FG_DIM, font=font or U.FONT_S, anchor="w",
                       justify="left")
        lab.pack(fill="x", pady=pady)
        U.wrap_to_width(lab)
        return lab

    def _banner(self, d):
        inner, top = self._box("균열 관측", border="#5a3f8a")
        if d.get("message"):
            self._line(inner, d["message"], fg=U.ACCENT if d.get("on") else U.FG_DIM, font=U.FONT_B)
        elif not d.get("ready", True):
            self._line(inner, "균열 관측소가 아직 준비 중입니다.", fg=U.ACCENT, font=U.FONT_B)
        self.clock = tk.Label(inner, text="", bg=U.BG2, fg=U.ACCENT, font=U.FONT_B, anchor="w")
        self.clock.pack(fill="x", pady=(4, 0))
        rally = d.get("rally") or {}
        hours = rally.get("hours") or [11, 21]
        self._line(inner, "집결 %s시 (%d분) - ★4 · ★5 는 이때만 열린다." % (
            " · ".join(str(h) for h in hours), int(rally.get("minutes") or 60)), pady=(2, 0))
        mods = [m for m in d.get("mods") or [] if isinstance(m, dict)]
        if mods:
            row = tk.Frame(inner, bg=U.BG2)
            row.pack(fill="x", pady=(8, 0))
            tk.Label(row, text="오늘의 기운", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left")
            for m in mods:
                U.chip(row, m.get("name") or m.get("kind") or "?", "#3b2c5c", fg="#e8dcff").pack(side="left",
                                                                                              padx=(8, 0))
            desc = [("%s: %s" % (m.get("name") or m.get("kind"), m.get("desc") or MOD_DESC.get(m.get("kind"), "")))
                    for m in mods if (m.get("desc") or MOD_DESC.get(m.get("kind")))]
            if desc:
                self._line(inner, "  ·  ".join(desc), fg=U.FG_FAINT, font=U.FONT_XS)
        elif d.get("on") and d.get("ready"):
            self._line(inner, "오늘의 기운: 없음", fg=U.FG_FAINT, font=U.FONT_XS)

    def _paint_clock(self):
        if not self.alive:
            return
        d = self.data or {}
        gone = time.monotonic() - self._got_at
        rally = d.get("rally") or {}
        if getattr(self, "clock", None) is not None:
            text, fg = "", U.ACCENT
            if rally.get("open") and rally.get("endsIn") is not None:
                left = rally["endsIn"] - gone
                if left > 0:
                    text, fg = "집결 중! ★4 · ★5 가 열렸다 - %s 남음" % hm(left), U.GOOD
            if not text and rally.get("nextIn") is not None:
                left = rally["nextIn"] - gone
                text = ("다음 집결 %s - %s 뒤" % (day_text(rally.get("next")), hm(left))) if left > 0 else "곧 집결"
            try:
                self.clock.configure(text=text, fg=fg)
            except tk.TclError:
                pass
        q = d.get("queue") or {}
        if getattr(self, "queue_clock", None) is not None:
            if q.get("startsIn") is not None:
                left = max(0, int(round(q["startsIn"] - gone)))
                text = ("%d초 뒤 판이 열린다 (그사이 %d명이 차면 바로)" % (left, int(q.get("max") or 4))) if left else \
                    "곧 판이 열린다..."
            else:
                text = "%d명이 모이면 %s" % (int(q.get("need") or 2),
                                          "바로 열린다" if int(q.get("need") or 2) >= int(q.get("max") or 4)
                                          else "%d초 뒤 열린다" % int((d.get("rules") or {}).get("wait") or 60))
            try:
                self.queue_clock.configure(text=text)
            except tk.TclError:
                pass

    def _clock(self):
        self._paint_clock()
        self.later(1000, self._clock)

    # ---------------- 내 대기열 · 방 ----------------
    def _mine(self, d):
        q = d.get("queue")
        room = d.get("room")
        if q:
            inner, top = self._box("대기열에 서 있다", border=U.ACCENT)
            tk.Label(top, text="%d / %d명" % (int(q.get("count") or 0), int(q.get("max") or 4)), bg=U.BG2,
                     fg=U.ACCENT, font=U.FONT_B).pack(side="right")
            self._line(inner, "%s ★%d" % (q.get("name") or "균열", int(q.get("star") or 1)), fg=U.FG, font=U.FONT_B)
            self.queue_clock = self._line(inner, "", fg=U.ACCENT)
            self._line(inner, "탭을 닫아도 자리는 남습니다. 판이 열리면 판 창이 저절로 뜹니다.", fg=U.FG_FAINT,
                       font=U.FONT_XS)
            btns = tk.Frame(inner, bg=U.BG2)
            btns.pack(fill="x", pady=(8, 0))
            self.queue_leave_btn = U.ghost_button(btns, "대기열에서 나가기", self.queue_leave, height=U.h(34))
            self.queue_leave_btn.pack(side="right")
            return
        if not room:
            return
        state = room.get("state")
        if state == "fighting":
            inner, top = self._box("판이 진행 중이다", border=U.GOOD)
            self._line(inner, "%s ★%d" % (room.get("name") or "균열", int(room.get("star") or 1)), fg=U.FG,
                       font=U.FONT_B)
            btns = tk.Frame(inner, bg=U.BG2)
            btns.pack(fill="x", pady=(8, 0))
            U.PushButton(btns, "판으로 돌아가기", self.back_to_fight, height=U.h(36)).pack(side="left")
            return
        title = "코드 방" if room.get("code") else "판을 여는 중"
        inner, top = self._box(title, border=U.ACCENT)
        tk.Label(top, text="%d / %d명" % (int(room.get("count") or len(room.get("members") or [])),
                                          int(room.get("max") or 4)),
                 bg=U.BG2, fg=U.ACCENT, font=U.FONT_B).pack(side="right")
        self._line(inner, "%s ★%d" % (room.get("name") or "균열", int(room.get("star") or 1)), fg=U.FG, font=U.FONT_B)
        if room.get("code"):
            cc = tk.Frame(inner, bg=U.BG2)
            cc.pack(fill="x", pady=(6, 0))
            tk.Label(cc, text="방 코드", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left")
            tk.Label(cc, text=room["code"], bg=U.BG2, fg=U.ACCENT,
                     font=(U.FAMILY_BLACK, U.pt(16))).pack(side="left", padx=(8, 0))
            U.ghost_button(cc, "복사", lambda: self._copy(room["code"]), height=28).pack(side="left", padx=(8, 0))
        names = []
        for m in room.get("members") or []:
            if m.get("left"):
                continue
            n = m.get("name") or "?"
            if m.get("uid") is not None and m.get("uid") == room.get("host"):
                n += " (방장)"
            names.append(n)
        if names:
            self._line(inner, "모인 사람: " + ", ".join(names), fg=U.FG)
        if state == "starting":
            self._line(inner, "판을 여는 중...", fg=U.ACCENT)
        elif room.get("isHost"):
            self._line(inner, "다 모였습니다. '시작' 을 누르면 바로 들어갑니다." if room.get("canStart")
                       else (room.get("startNote") or "사람을 기다리는 중입니다."), fg=U.FG_DIM)
        else:
            self._line(inner, "방장이 시작하기를 기다리는 중입니다. " + (room.get("startNote") or ""), fg=U.FG_DIM)
        btns = tk.Frame(inner, bg=U.BG2)
        btns.pack(fill="x", pady=(8, 0))
        self.start_btn = None
        if room.get("isHost") and state == "lobby":
            self.start_btn = U.PushButton(btns, "시작", self.code_start, height=U.h(36))
            self.start_btn.pack(side="left")
            if not room.get("canStart"):
                self.start_btn.configure(state="disabled")
        self.room_leave_btn = U.ghost_button(btns, "나가기", self.room_leave, height=U.h(36))
        self.room_leave_btn.pack(side="right")

    # ---------------- 균열 여덟 ----------------
    def _legends(self, d):
        legs = [c for c in d.get("legends") or [] if isinstance(c, dict)]
        if not legs:
            return
        usable = [c for c in legs if c.get("opened") and not hidden(c)]
        if self.selected is None or find_legend(d, self.selected) is None or \
                not find_legend(d, self.selected).get("opened", True):
            pick = next((c for c in reversed(usable) if c.get("ready", True)), None) or \
                next(iter(usable), None)
            self.selected = legend_id(pick) if pick else None
        n_open = len(usable)
        title = "%s 균열" % COUNT_KR.get(len(legs), "%d곳의" % len(legs))
        inner, top = self._box(title, sub=("이틀마다 하나씩 열린다 · %d / %d 열림" % (n_open, len(legs)))
                               + (" · 눌러서 고른다" if n_open else ""))
        grid = tk.Frame(inner, bg=U.BG2)
        grid.pack(fill="x", pady=(8, 0))
        self.leg_grid = grid
        self.cards = {}
        cols = min(LEG_COLS, len(legs))
        for i, c in enumerate(legs):
            cell = self._legend_card(grid, c, d, i)
            cell.grid(row=i // cols, column=i % cols, sticky="nsew", padx=3, pady=3)
        for col in range(cols):
            grid.grid_columnconfigure(col, weight=1, uniform="leg")

    def _legend_card(self, parent, c, d, i=0):
        num = legend_id(c)
        secret = num is None
        opened = bool(c.get("opened", c.get("open"))) and not secret
        sel = (not secret) and num == self.selected
        bg = U.BG3 if opened else U.INK
        cell = tk.Frame(parent, bg=bg, highlightthickness=2,
                        highlightbackground=U.ACCENT if sel else U.LINE, cursor="hand2" if opened else "")
        box = tk.Frame(cell, bg=bg, width=U.h(84), height=U.h(70))   # 그림 자리 (픽셀) - 글자 '?' 도 같은 크기
        box.pack_propagate(False)
        box.pack(pady=(8, 0))
        if opened:
            art = tk.Label(box, bg=bg)
            art.pack(expand=True)
            self._art(art, num)
        else:
            art = self._secret_art(box, bg)
        name = c.get("kr") or c.get("name") or "?"
        tk.Label(cell, text=name if opened else "???", bg=bg, fg=U.FG if opened else U.FG_FAINT,
                 font=U.FONT_B).pack()
        if not opened:
            state, sfg = open_text(c.get("opensAt")), U.FG_FAINT
        elif c.get("ready") is False:
            state, sfg = "준비 중", U.FG_DIM
        else:
            state, sfg = "열림", U.GOOD
        tk.Label(cell, text=state, bg=bg, fg=sfg, font=U.FONT_XS).pack()
        stars = tk.Frame(cell, bg=bg)
        stars.pack(pady=(2, 0))
        cleared = set(cleared_of(c))
        for k in range(1, 6):
            tk.Label(stars, text="★", bg=bg, fg=GOLD if k in cleared else "#4a5068",
                     font=(U.FAMILY, U.pt(11), "bold")).pack(side="left")
        best = c.get("best") or {}
        if cleared:
            top = max(cleared)
            t = best.get(str(top)) if isinstance(best, dict) else None
            tk.Label(cell, text=("★%d 최고 %s" % (top, secs_text(t))) if t else "★%d 까지 깸" % top, bg=bg,
                     fg=U.FG_DIM, font=U.FONT_XS).pack()
        ct = catch_of(c)
        foot = tk.Frame(cell, bg=bg)
        foot.pack(fill="x", padx=8, pady=(4, 8))
        if ct.get("state") == "caught":
            U.chip(foot, "잡음 ★%s" % (ct.get("star") or "?"), U.GOOD).pack()
        elif ct.get("state") == "right":
            U.chip(foot, "잡기 권리 ★%s" % (ct.get("star") or "?"), GOLD).pack()
            b = U.PushButton(foot, "볼 던지기", lambda c=c: self.throw_menu(c), height=U.h(30), font=U.FONT_S)
            b.pack(fill="x", pady=(4, 0))
            self._throw_btns = getattr(self, "_throw_btns", {})
            self._throw_btns[num] = b
        elif cleared and (d.get("on") or self._catch_open(d)):
            top = max(cleared)
            U.ghost_button(foot, "★%d로 잡기" % top, lambda c=c, s=top: self.claim(c, s),
                           height=U.h(28)).pack(fill="x")
        click = (lambda _e, n=num: self.select(n)) if opened else (lambda _e, cc=c: self._secret_note(cc))
        for w in [cell, box, art] + list(cell.winfo_children()) + list(stars.winfo_children()):
            if w in (foot,):
                continue
            w.bind("<Button-1>", click)
        self.cards[card_key(c, i)] = cell
        return cell

    @staticmethod
    def _secret_art(box, bg):
        """아직 모르는 전설 - 어두운 그림자 + '?' (도트는 묻지 않는다)."""
        w, h = U.h(84), U.h(70)
        cv = tk.Canvas(box, width=w, height=h, bg=bg, highlightthickness=0, bd=0)
        cv.pack(expand=True)
        cv.create_oval(w * 0.2, h * 0.12, w * 0.8, h * 0.94, fill="#1d2233", outline="#3a4160", width=2)
        cv.create_text(w / 2, h * 0.53, text="?", fill="#7a83a6", font=(U.FAMILY_BLACK, U.pt(22)))
        return cv

    def _secret_note(self, c):
        """숨은 칸을 누르면 - 고르지도, 대기열 · 코드 방을 열지도 않는다."""
        self.say("%s. 어느 전설이 나올지는 열려야 알 수 있습니다." % open_text((c or {}).get("opensAt")))

    @staticmethod
    def _catch_open(d):
        until = kst((d or {}).get("catchUntil"))
        now = kst((d or {}).get("now"))
        return bool(until and now and now < until)

    def _art(self, label, num):
        if not num:
            return
        key = "l%s" % num
        if key in self.photos:
            return label.configure(image=self.photos[key], width=0, height=0)

        def work():
            path = sprite_cache.ensure(self.app.api, num, False)
            if not path:
                return None
            anim = sprites.load_animation(path, U.h(70), 0.2, 4.0, max_frames=1, max_size=(U.h(84), U.h(70)))
            return sprites.to_rgba(anim.frames[sprites.LEFT][0], anim.key)

        def done(img, err):
            if not self.alive or err or img is None:
                return
            ph = ImageTk.PhotoImage(img)
            self.photos[key] = ph
            try:
                label.configure(image=ph, width=0, height=0)
            except tk.TclError:
                pass
        run_async(self.root, work, done)

    def select(self, num):
        if num is None or num == self.selected or find_legend(self.data, num) is None:
            return
        self.selected = num
        c = find_legend(self.data, num) or {}
        nxt = c.get("next")
        self.star = int(nxt) if nxt else 1
        self._shape = None
        self.render()

    # ---------------- 고른 전설로 서기 ----------------
    def _action(self, d):
        c = find_legend(d, self.selected) if self.selected is not None else None
        busy = waiting_of(d) or (d.get("room") or {}).get("state") == "fighting"
        on = bool(d.get("on")) and d.get("ready", True) is not False
        rally = bool((d.get("rally") or {}).get("open"))
        rules = d.get("rules") or {}
        title = ("%s 에 들어가기" % (c.get("kr") or c.get("name"))) if c else "들어가기"
        inner, top = self._box(title)
        self.star_cells = {}
        self.queue_btn = self.code_btn = None
        if c is not None:
            row = tk.Frame(inner, bg=U.BG2)
            row.pack(fill="x", pady=(8, 0))
            tk.Label(row, text="★ 고르기", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left")
            for k in range(1, 6):
                ok, _why = star_ok(c, k, rules, rally)
                picked = k == self.star
                lab = tk.Label(row, text="★%d" % k, bg=U.ACCENT if picked else (U.BG3 if ok else U.INK),
                               fg="#14141a" if picked else (U.FG if ok else U.FG_FAINT), font=U.FONT_B,
                               padx=10, pady=3, cursor="hand2")
                lab.pack(side="left", padx=(8, 0))
                lab.bind("<Button-1>", lambda _e, k=k: self.pick_star(k))
                self.star_cells[k] = lab
            ok, why = star_ok(c, self.star, rules, rally)
            if not c.get("opened", True):
                ok, why = False, "%s에 열립니다." % day_text(c.get("opensAt"))
            elif c.get("ready") is False:
                ok, why = False, "이 균열은 아직 준비 중입니다."
            if not on:
                ok, why = False, d.get("message") or "지금은 균열에 들어갈 수 없습니다."
            if busy:
                ok, why = False, "이미 대기열이나 방에 들어가 있습니다."
            self._line(inner, why or self._star_note(rules), fg=U.ACCENT if why else U.FG_DIM)
            btns = tk.Frame(inner, bg=U.BG2)
            btns.pack(fill="x", pady=(8, 0))
            self.queue_btn = U.PushButton(btns, "대기열 서기", self.queue_join, height=U.h(36))
            self.queue_btn.pack(side="left")
            self.code_btn = U.ghost_button(btns, "코드 방 만들기", self.code_create, height=U.h(36))
            self.code_btn.pack(side="left", padx=(8, 0))
            if not ok:
                self.queue_btn.configure(state="disabled")
                self.code_btn.configure(state="disabled")
        join = tk.Frame(inner, bg=U.BG2)
        join.pack(fill="x", pady=(10, 0))
        tk.Label(join, text="친구 방 코드", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left")
        self.code_entry = U.entry(join, self.code_var, width=10)
        self.code_entry.pack(side="left", padx=(8, 0))
        self.join_btn = U.ghost_button(join, "코드로 들어가기", self.code_join, height=U.h(32))
        self.join_btn.pack(side="left", padx=(8, 0))
        if busy or not on:
            self.join_btn.configure(state="disabled")

    def _star_note(self, rules):
        """고른 ★ 의 한 줄: 보스 레벨 · 제한 시간 · 몇 명."""
        lvs = rules.get("bossLevels") or []
        lv = lvs[self.star - 1] if len(lvs) >= self.star else None
        limit = {1: 240, 2: 240, 3: 270, 4: 300, 5: 300}.get(self.star)
        high = self.star >= int(rules.get("highStar") or 4)
        return "★%d%s · 제한 %s · %s" % (self.star, (" · 보스 Lv.%d" % lv) if lv else "", secs_text(limit),
                                        "집결 시각에 %d명" % int(rules.get("max") or 4) if high
                                        else "%d명부터 (%d명이면 바로)" % (int(rules.get("min") or 2),
                                                                     int(rules.get("max") or 4)))

    def pick_star(self, k):
        if k == self.star:
            return
        self.star = k
        self._shape = None
        self.render()

    # ---------------- 팀 ----------------
    def _team(self, d):
        team = [m for m in d.get("team") or [] if isinstance(m, dict)]
        rules = d.get("rules") or {}
        inner, top = self._box("레이드 팀", sub="%d마리 · Lv.%d 로 맞춰 싸운다" % (
            int(rules.get("teamMax") or 3), int(rules.get("teamLevel") or 50)))
        self.team_btn = U.ghost_button(top, "팀 정하기", self.open_team, height=U.h(30))
        self.team_btn.pack(side="right")
        if team:
            names = []
            for m in team:
                n = m.get("nickname") or m.get("kr") or m.get("species") or "?"
                names.append("%s Lv.%s" % (n, m.get("level") or "?"))
            self._line(inner, " · ".join(names), fg=U.FG)
        else:
            self._line(inner, "데려갈 포켓몬이 없습니다. 팀을 정해 주세요.", fg=U.DANGER)
        self._line(inner, "직접 짠 팀" if d.get("teamSet") else "아직 안 짬 · 바탕화면 파티 앞 3마리로 나감",
                   fg=U.FG_FAINT, font=U.FONT_XS)

    def open_team(self):
        from .ui_season import TeamWindow, open_team
        api = self.app.api

        def load():
            r = api.rift()
            rules = r.get("rules") or {}
            try:
                nums = (api.pvp_team() or {}).get("restrictedNums") or []
            except Exception:                               # noqa: BLE001
                nums = []
            ids = [m.get("id") for m in r.get("team") or [] if isinstance(m, dict) and m.get("id") is not None]
            team = {"maxParty": int(rules.get("teamMax") or 3), "levelCap": int(rules.get("teamLevel") or 50),
                    "restrictedNums": nums, "restrictedMax": 1, "sameSpeciesMax": 1,
                    "registered": bool(r.get("teamSet")), "ids": ids}
            return team, api.pokemon()

        def save(ids):
            r = api.rift_set_team(ids) or {}
            return {"registered": bool(r.get("teamSet")),
                    "ids": [m.get("id") for m in r.get("team") or [] if isinstance(m, dict)]}

        return open_team(self.app, ("rift",), lambda: TeamWindow(self.app, on_saved=self.refresh, spec={
            "title": "균열 레이드 팀", "load": load, "save": save, "saved": "균열 레이드 팀을 저장했습니다.",
            "unreg": "팀을 풀었습니다. 바탕화면 파티 앞 3마리로 나갑니다.",
            "unset": "아직 안 짬 · 바탕화면 파티 앞 3마리로 나감",
            "note": "시간의 균열에 데려갈 포켓몬 1~3마리. 모두 Lv.50 으로 맞춰 싸웁니다. 전설 · 환상은 한 마리, "
                    "같은 포켓몬은 한 마리까지. 1번이 먼저 나갑니다."}), button=self.team_btn)

    # ---------------- 첫 클리어 ----------------
    def _hall(self, d):
        rows = d.get("hall")
        if rows is None:
            return
        inner, top = self._box("첫 클리어 기록", sub="전설 · ★ 마다 서버에서 처음 깬 판")
        rows = [r for r in rows if isinstance(r, dict)]
        if not rows:
            self._line(inner, "아직 아무도 균열을 닫지 못했습니다.", fg=U.FG_FAINT)
            return
        for r in rows:
            row = tk.Frame(inner, bg=U.BG2)
            row.pack(fill="x", pady=(8, 0))
            head = "%s ★%s  ·  %s  ·  %s" % (r.get("name") or r.get("legend"), r.get("star"),
                                             secs_text(r.get("secs")), day_text(r.get("at")))
            tk.Label(row, text=head, bg=U.BG2, fg=GOLD, font=U.FONT_B, anchor="w").pack(fill="x")
            for m in r.get("members") or []:
                mons = []
                for x in m.get("team") or []:
                    moves = " · ".join((mv.get("kr") or mv.get("key") or "") if isinstance(mv, dict) else str(mv)
                                       for mv in x.get("moves") or [])
                    mons.append("%s%s" % (x.get("kr") or x.get("species") or "?", (" (%s)" % moves) if moves else ""))
                self._line(row, "%s: %s" % (m.get("name") or "?", ", ".join(mons) or "-"), fg=U.FG_DIM,
                           font=U.FONT_XS, pady=(1, 0))

    def _rules(self, d):
        rules = d.get("rules") or {}
        rally = d.get("rally") or {}
        box = tk.Frame(self.body, bg=U.BG)
        box.pack(fill="x", padx=16, pady=(12, 16))
        lines = [
            "%d명이 모이면 %d초 뒤, %d명이면 바로 판이 열립니다." % (
                int(rules.get("min") or 2), int(rules.get("wait") or 60), int(rules.get("max") or 4)),
            "★%d · ★5 는 집결 시각(%s시, %d분)에만, %d명이 다 차야 열립니다." % (
                int(rules.get("highStar") or 4), " · ".join(str(h) for h in rally.get("hours") or [11, 21]),
                int(rally.get("minutes") or 60), int(rules.get("max") or 4)),
            "게이지가 차면 기술을 고릅니다 (우선도 기술은 0.8 부터). 10초 안에 안 고르면 저절로 씁니다.",
            "보스는 큰 기술 전에 예고합니다 - 예고 띠의 패턴 이름과 표적을 보고 막거나 피하세요.",
            "깬 ★ 중 하나로 그 전설을 잡을 수 있습니다 (전설마다 한 번). ★ 가 높을수록 좋은 개체입니다.",
        ]
        if d.get("catchUntil"):
            lines.append("잡기 권리는 %s까지 쓸 수 있습니다." % day_text(d["catchUntil"]))
        for ln in lines:
            lab = tk.Label(box, text="· " + natural(ln), bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                           justify="left")
            lab.pack(fill="x", pady=(1, 0))
            U.wrap_to_width(lab)

    # ---------------- 동작 ----------------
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
                return self.reload(True)
            if ok_text:
                self.say(ok_text, U.GOOD)
            if after is not None:
                try:
                    after(r)
                except Exception:                           # noqa: BLE001
                    pass
            self.reload(True)
        run_async(self.root, fn, done)

    def _took_room(self, r):
        room = (r or {}).get("room") if isinstance(r, dict) and "room" in r else r
        if isinstance(room, dict) and room.get("state") == "fighting":
            ctl = _ctl(self.app)
            if ctl is not None:
                ctl.open_battle({"room": room}, auto=True)
        ctl = _ctl(self.app)
        if ctl is not None:
            ctl.set_waiting(True)

    def queue_join(self):
        num, star = self.selected, self.star
        if num is None:
            return
        self._send(lambda: self.app.api.rift_queue(num, star), "대기열에 섰습니다.", self._took_room)

    def queue_leave(self):
        self._send(lambda: self.app.api.rift_queue_leave(), "대기열에서 나왔습니다.")

    def code_create(self):
        num, star = self.selected, self.star
        if num is None:
            return
        self._send(lambda: self.app.api.rift_code(num, star), "방을 만들었습니다. 코드를 친구에게 알려 주세요.",
                   self._took_room)

    def code_join(self):
        code = (self.code_var.get() or "").strip().upper()
        if not code:
            return self.say("방 코드를 입력하세요.", U.DANGER)
        self._send(lambda: self.app.api.rift_code_join(code), "방에 들어갔습니다.", self._took_room)

    def code_start(self):
        self._send(lambda: self.app.api.rift_code_start(), "판을 엽니다!", self._took_room)

    def room_leave(self):
        from .ui_box import confirm
        if not confirm(self.win if not U.is_embedded(self.win) else self.root, "나가기", "이 방에서 나갈까요?",
                       danger=True, ok_text="나가기"):
            return
        self._send(lambda: self.app.api.rift_leave(), "방에서 나왔습니다.")

    def back_to_fight(self):
        ctl = _ctl(self.app)
        if ctl is not None:
            ctl.resume()

    def _copy(self, text):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.say("방 코드를 복사했습니다: %s" % text, U.GOOD)
        except tk.TclError:
            pass

    # ---------------- 잡기 ----------------
    def claim(self, card, star):
        from .ui_box import confirm
        num = legend_id(card)
        name = card.get("kr") or card.get("name") or "전설"
        if not confirm(self.win if not U.is_embedded(self.win) else self.root, "잡기",
                       "%s 은(는) 한 번만 잡을 수 있습니다. ★%d 개체로 잡을까요? 더 높은 ★ 를 깨면 더 좋은 개체가 "
                       "나옵니다." % (name, star), danger=False, ok_text="★%d로 잡기" % star):
            return
        self._send(lambda: self.app.api.rift_claim(num, star), "잡기 권리를 받았습니다! 볼을 던지세요.")

    def throw_menu(self, card):
        num = legend_id(card)
        opts = RBW.ball_options(catch_of(card).get("ballOptions"), self.app)
        btn = (getattr(self, "_throw_btns", None) or {}).get(num)
        at = RBW.at_below(btn) if btn is not None else RBW._At(0, 0)
        return ball_menu.popup(self.root, at, opts, lambda ball, c=card: self.throw(c, ball))

    def throw(self, card, ball):
        num = legend_id(card)
        ball = ball or "POKEBALL"

        def done(r, err):
            self._busy = False
            if not self.alive:
                return
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            r = r or {}
            RBW.took_ball(self.app, r, ball, None)
            if r.get("caught"):
                self.say(r.get("message") or RBW.CAUGHT_TEXT % (card.get("kr") or card.get("name")), U.GOOD)
                sync = getattr(self.app, "request_sync", None)
                if callable(sync):
                    try:
                        sync()
                    except Exception:                       # noqa: BLE001
                        pass
                self._shape = None
                return self.reload(True)
            self.say(r.get("message") or RBW.MISS_TEXT, U.ACCENT)
            if r.get("ballOptions") is not None:
                c = catch_of(find_legend(self.data, num))
                if c:
                    c["ballOptions"] = r["ballOptions"]
        if self._busy:
            return
        self._busy = True
        self.say("볼을 던졌다!")
        run_async(self.root, lambda: self.app.api.rift_throw(num, ball), done)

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
        ctl = _ctl(self.app)
        if ctl is not None and self.data is not None:
            ctl.set_waiting(waiting_of(self.data))          # 대기열에 선 채 탭을 닫았다 - 앱이 대신 묻는다
        if not U.is_embedded(self.win):
            try:
                self.win.destroy()
            except Exception:                               # noqa: BLE001
                pass


# ---------------------------------------------------------------- 집결 빛기둥
def _pillar_cls():
    from . import raid_fx

    class RiftPillar(raid_fx.RaidPillar):
        """레이드 빛기둥 그대로, 글만 균열 집결."""

        def count(self):
            if not self.alive:
                return
            left = max(0, self.left - int(time.time() - self.at))
            head = "시간의 균열 — 집결"
            if self.card.get("open") or left <= 0:
                tail = "지금 집결 중! ★4 · ★5 · 눌러서 보기"
            elif left < 60:
                tail = "%d초 뒤 집결 · 눌러서 보기" % left
            else:
                tail = "%d분 %d초 뒤 집결" % (left // 60, left % 60)
            try:
                self.title.configure(text=head)
                self.sub.configure(text=tail)
            except tk.TclError:
                return
            self._place_badge()
            self._tick_job = self.root.after(1000, self.count)
    return RiftPillar


def pillar_card(rally, gone=0.0, now=None):
    """집결 카드에서 빛기둥 카드 (띄울 때가 아니면 None). gone = 카드를 받고 흐른 초.
    {"revealed", "typeIds", "leftSec", "open", "session"} - session 은 그 집결의 KST 날짜 · 시 (한 번 누르면 그 집결에는 끝)."""
    if not isinstance(rally, dict):
        return None
    now = now if now is not None else datetime.datetime.now(KST)
    minutes = int(rally.get("minutes") or 60)
    if rally.get("open") and rally.get("endsIn") is not None:
        ends = float(rally["endsIn"]) - gone
        since = minutes * 60 - ends
        if 0 <= since <= SHOW_AFTER and ends > 0:
            start = (now - datetime.timedelta(seconds=since)).astimezone(KST)
            return {"revealed": True, "typeIds": ["DRAGON"], "leftSec": 0, "open": True,
                    "session": "rift-%s-%02d" % (start.date().isoformat(), start.hour)}
        return None
    if rally.get("nextIn") is None:
        return None
    left = float(rally["nextIn"]) - gone
    if left <= -SHOW_AFTER or left > SHOW_BEFORE:
        return None
    start = kst(rally.get("next")) or (now + datetime.timedelta(seconds=left)).astimezone(KST)
    return {"revealed": True, "typeIds": ["DRAGON"], "leftSec": int(max(0, left)), "open": left <= 0,
            "session": "rift-%s-%02d" % (start.date().isoformat(), start.hour)}


# ---------------------------------------------------------------- 앱 쪽
class RiftController(object):
    """app.rift - 이벤트 켜짐 · 밀기 · 판 창 · 집결 빛기둥 · 소켓 없는 대기열 지키기."""

    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.card = None
        self._card_at = time.monotonic()
        self.battle = None
        self.pillar = None
        self.waiting = False
        self._opened = set()          # 저절로 연 판 (방 번호) - 사람이 닫으면 다시 띄우지 않는다
        self._pillar_job = None
        self._wait_job = None
        self._wait_busy = False
        self._resuming = False

    # ---------------- 켜짐 ----------------
    def note(self, card):
        """/api/me 의 rift 카드. None 이면 꺼짐 (이벤트 창 밖 · 시즌 전)."""
        self.card = card if isinstance(card, dict) else None
        self._card_at = time.monotonic()
        if not self.on():
            self._drop_pillar()
            return
        if self.card.get("queue") or self.card.get("room") is not None:
            self.set_waiting(True)
        room = self.card.get("room")
        if room is not None and room not in self._opened and self.battle is None:
            self._peek_room()                  # 앱을 다시 켰는데 판이 돌고 있다 - 그 판으로
        self.check_pillar()

    def on(self):
        c = self.card
        return isinstance(c, dict) and c.get("on", True) is not False

    def label(self):
        c = self.card or {}
        bits = []
        if (c.get("rally") or {}).get("open"):
            bits.append("집결 중")
        if c.get("rights"):
            bits.append("잡기 권리 %d" % int(c["rights"]))
        if c.get("queue"):
            bits.append("대기 중")
        return "시간의 균열" + ((" (" + " · ".join(bits) + ")") if bits else "")

    def pane(self):
        hub = getattr(self.app, "hub", None)
        p = (getattr(hub, "panes", None) or {}).get("rift") if hub is not None else None
        return p if (p is not None and getattr(p, "alive", False)) else None

    # ---------------- 밀기 ----------------
    def on_push(self, ev):
        if not isinstance(ev, dict):
            return
        kind = ev.get("kind")
        if kind not in ("room", "events", "sync", "over", "queue"):
            return
        pane = self.pane()
        if kind == "queue":
            self.waiting = bool(ev.get("queue"))
            if pane is not None:
                pane.on_push(ev)
            return
        if kind == "room":
            room = ev.get("room") if isinstance(ev.get("room"), dict) else {}
            if room.get("state") == "fighting":
                self.waiting = False
                if self.battle is not None and self.battle.alive:
                    self.battle.on_push(ev)
                else:
                    self.open_battle(ev, auto=True)
            elif room.get("state") == "done" and self.battle is not None and self.battle.alive:
                self.battle.on_push(ev)
            if pane is not None:
                pane.on_push(ev)
            return
        rid = ev.get("room") if not isinstance(ev.get("room"), dict) else ev["room"].get("id")
        if self.battle is not None and self.battle.alive:
            self.battle.on_push(ev)
        elif kind == "over":
            self.waiting = False
            if ev.get("result") == "cancelled" and ev.get("note"):
                self._toast(ev["note"])
        elif rid is not None and rid not in self._opened:
            self._peek_room()                  # 판의 밀기가 오는데 창이 없다 (처음 연 room 밀기를 놓쳤다)
        if kind == "over" and pane is not None:
            pane.on_push(ev)

    def _toast(self, text):
        fn = getattr(self.app, "notify", None)
        if callable(fn):
            try:
                fn(text)
            except Exception:                              # noqa: BLE001
                pass

    # ---------------- 판 창 ----------------
    def open_battle(self, data, auto=False):
        """판 창을 연다 (이미 있으면 앞으로). auto 면 같은 판은 한 번만 (사람이 닫은 창을 다시 안 띄운다)."""
        room = RBW.room_of(data) if isinstance(data, dict) else {}
        rid = room.get("id")
        if self.battle is not None and self.battle.alive:
            if not auto:
                self.battle.focus()
            return self.battle
        if auto and rid is not None and rid in self._opened:
            return None
        if RBW.view_of(data) is None:
            return None
        if rid is not None:
            self._opened.add(rid)
        try:
            self.battle = RBW.RiftBattleWindow(self.app, data, on_close=self._battle_closed)
        except Exception:                                   # noqa: BLE001
            import traceback
            config.log("균열 판 창을 못 열었습니다:\n%s" % traceback.format_exc())
            self.battle = None
            return None
        self.waiting = False
        self._drop_pillar()
        return self.battle

    def _battle_closed(self):
        self.battle = None
        pane = self.pane()
        if pane is not None:
            pane.reload(True)

    def fight_over(self, result):
        self.waiting = False
        pane = self.pane()
        if pane is not None:
            pane.reload(True)

    def resume(self):
        """'판으로 돌아가기' - 지금 방을 물어 판 창을 연다 (없으면 탭)."""
        if self.battle is not None and self.battle.alive:
            return self.battle.focus()
        self._peek_room(force=True)

    def _peek_room(self, force=False):
        if self._resuming:
            return
        self._resuming = True

        def done(r, err):
            self._resuming = False
            if err or not isinstance(r, dict):
                return
            room = RBW.room_of(r)
            if room.get("state") == "fighting":
                self.open_battle(r, auto=not force)
            elif force:
                open_tab(self.app)
        run_async(self.root, lambda: self.app.api.rift_room(), done)

    def close_battle(self):
        b, self.battle = self.battle, None
        if b is not None:
            try:
                b.close()
            except Exception:                              # noqa: BLE001
                pass

    # ---------------- 소켓 없는 대기열 지키기 ----------------
    def set_waiting(self, on):
        self.waiting = bool(on)
        if self.waiting and self._wait_job is None:
            self._wait_job = self.root.after(WAIT_POLL_MS, self._keep)

    def _keep(self):
        """대기열 · 대기실에 있는 동안: 탭이 닫혀 있고 소켓도 없으면 3초마다 방을 묻는다 (서버가 자리를 안 빼게 ·
        판이 열린 것을 알게)."""
        self._wait_job = None
        if not self.waiting or not self.on():
            return
        self._wait_job = self.root.after(WAIT_POLL_MS, self._keep)
        if self._wait_busy or self.pane() is not None or _socket_live(self.app) or \
                (self.battle is not None and self.battle.alive):
            return
        self._wait_busy = True

        def done(r, err):
            self._wait_busy = False
            if err:
                if getattr(err, "status", 0) == 404:
                    self.waiting = False             # 대기열에서 빠졌다 (또는 방이 접혔다)
                return
            r = r or {}
            room = RBW.room_of(r) if isinstance(r.get("room"), dict) else {}
            if room.get("state") == "fighting":
                self.open_battle(r, auto=True)
            elif not r.get("queue") and room.get("state") not in ("lobby", "starting"):
                self.waiting = False
        run_async(self.root, lambda: self.app.api.rift_room(), done)

    # ---------------- 집결 빛기둥 ----------------
    def check_pillar(self):
        if self._pillar_job is not None:
            try:
                self.root.after_cancel(self._pillar_job)
            except Exception:                               # noqa: BLE001
                pass
            self._pillar_job = None
        if not self.on():
            return self._drop_pillar()
        self._pillar_job = self.root.after(PILLAR_CHECK_MS, self.check_pillar)
        card = pillar_card((self.card or {}).get("rally"), time.monotonic() - self._card_at)
        busy = self.waiting or (self.battle is not None and self.battle.alive) or \
            (self.card or {}).get("room") is not None
        if card is None or busy or not config.events_shown(self.app) or \
                getattr(self.app, "overlay", None) is None or \
                (getattr(self.app, "settings", None) or {}).get("riftPillarSeen") == card["session"]:
            return self._drop_pillar()
        if self.pillar is None:
            try:
                self.pillar = _pillar_cls()(self.app, card, self._pillar_clicked)
                chime.ring(self.app, "rift", card["session"])
            except Exception:                               # noqa: BLE001
                import traceback
                config.log("균열 빛기둥을 못 세웠습니다:\n%s" % traceback.format_exc())
                self.pillar = None
            return
        self.pillar.update(card)

    def _pillar_clicked(self):
        key = (self.pillar.card or {}).get("session") if self.pillar is not None else None
        s = getattr(self.app, "settings", None)
        if key and s is not None:
            s["riftPillarSeen"] = key
            try:
                config.save_settings(s)
            except Exception:                               # noqa: BLE001
                pass
        self._drop_pillar()
        open_tab(self.app)

    def _drop_pillar(self):
        p, self.pillar = self.pillar, None
        if p is not None:
            try:
                p.destroy()
            except Exception:                               # noqa: BLE001
                pass

    def reposition(self):
        if self.pillar is not None:
            try:
                self.pillar.reposition()
            except Exception:                               # noqa: BLE001
                pass

    # ---------------- 끝 ----------------
    def clear(self):
        """로그아웃 · 세션 끊김: 빛기둥 · 판 창 · 예약을 치운다."""
        self.card = None
        self.waiting = False
        for name in ("_pillar_job", "_wait_job"):
            j = getattr(self, name)
            if j is not None:
                try:
                    self.root.after_cancel(j)
                except Exception:                           # noqa: BLE001
                    pass
            setattr(self, name, None)
        self._drop_pillar()
        self.close_battle()
