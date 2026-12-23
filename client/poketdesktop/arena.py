# -*- coding: utf-8 -*-
"""투기장 — 서버가 계산해 둔 대전을 바탕화면에서 재생한다.

**아무것도 물어보지 않는다.** 판은 이미 서버에서 끝나 있고, 여기서는
이벤트 목록을 순서대로 그릴 뿐이다. 그래서 재생 도중 네트워크가 끊겨도,
앱을 꺼도, 두 사람이 다른 시각에 봐도 결과가 흔들리지 않는다.

진행:
    소집    내 팀이 자기 자리로 걸어 모인다
    입장    상대 팀이 화면 밖에서 한 마리씩 걸어 들어온다
    대결    앞선 둘이 링 가운데로 나와 싸운다. 쓰러지면 다음 선수가 나온다
    결과    이겼는지 졌는지
    해산    전부 원래 자리로 돌아가고, 상대는 화면 밖으로 나간다

**끝나면 반드시 원상 복귀해야 한다.** 사용자가 24시간 켜 두는 프로그램
이라, 여기서 화면을 망가뜨린 채 끝나면 재시작 말고는 푸는 방법이 없다.
그래서 cleanup() 은 몇 번을 불러도 안전하고, 중간에 무엇이 터지든
반드시 불린다.
"""
import time
import tkinter as tk
import traceback

from common import party_battle as PB

from . import arena_layout as L
from . import battle_fx as FX
from . import config
from . import fx_layer as FL
from . import mega_fx
from . import platform_os as PLAT
from . import tera_fx
from . import ui_common as U
from .overlay import Pet, work_area

# 단계별 시간(ms)
GATHER_MS = 1600           # 소집
ENTER_GAP = 130            # 상대가 한 마리씩 들어오는 간격
ENTER_MS = 1400            # 입장
GREET_MS = 700             # 마주 보고 인사
STEP_IN_MS = 700           # 링으로 걸어 나오기
RESULT_MS = 2000
LEAVE_MS = 1200

# 이벤트 하나당 기본 간격. 판이 길면 아래에서 줄인다.
EV_GAP = 240
HIT_GAP = 180
ROUND_GAP = 620

# 이벤트 재생을 이 시간 안에 끝내고 싶다(초). 넘치면 간격을 줄인다.
# 기술 이펙트가 도는 시간은 여기 안 들어간다 - 그것까지 더하면 실제로는
# 이보다 길어진다. 한 판이 1분을 넘으면 아무도 끝까지 안 본다.
TARGET_SECONDS = 26
MIN_SCALE = 0.35           # 아무리 길어도 이 아래로는 안 줄인다


class ArenaPet(Pet):
    """상대편 도트. overlay.pets 에 넣지 않는다.

    서버가 주는 '내 포켓몬 목록' 과 섞이면 sync 가 지워 버린다. 대신
    overlay.extra 에 넣어서 프레임만 같이 받는다.
    """

    def __init__(self, overlay, mon, anim=None):
        # Overlay.make 가 (overlay, mon, anim) 셋으로 부른다. 인자를 하나
        # 빠뜨렸더니 상대 도트가 통째로 안 만들어졌는데, 예외를 삼키고
        # 있어서 '상대가 안 나온다' 로만 보였다.
        Pet.__init__(self, overlay, mon, anim)
        self.battling = True          # 혼자 돌아다니지 않게
        self.state = "idle"
        self.down = False
        PLAT.raise_above(self.win)


# 못 움직인 이유를 머리 위에 짧게 띄운다. 원문은 문장이라 그대로 쓰면
# 도트를 다 가린다.
SKIP_TEXT = {
    "sleep": "쿨쿨...",
    "freeze": "얼었다!",
    "paralysis": "몸이 저리다!",
}


# 방금 쓴 기술 이름의 글자색. 다른 글씨(급소·효과·대미지)와 안 겹치는 흰색.
MOVE_COLOR = "#ffffff"


def move_text(ev):
    """기술 이벤트 하나 -> 머리 위에 띄울 글. 띄울 것이 없으면 빈 문자열.

    이름은 안 적는다 - 누가 썼는지는 글씨가 뜬 자리를 보면 안다.
    """
    move = ev.get("move")
    return "%s!" % move if move else ""


def plate_text(info):
    """링 위에 적는 상대 이름표의 글 (1.10.2 부터 두 줄).

        [길드명] 닉네임  ·  칭호
                 티어                    (첫 줄의 가운데에 온다 - _plate)

    길드가 없으면 [길드명] 이, 칭호가 없으면 '· 칭호' 가 빠진다. 티어가 없으면
    (배치를 안 마친 친구) 한 줄이다.
    """
    info = info or {}
    name = info.get("name") or "상대"
    if info.get("guild"):
        name = "[%s] %s" % (info["guild"], name)
    if info.get("title"):
        name = "%s  ·  %s" % (name, info["title"])
    if info.get("tierKr"):
        name = "%s\n%s" % (name, info["tierKr"])
    return name


def _short(text):
    """'○○ 은(는) ...' 에서 뒷부분만. 이름은 도트를 보면 안다."""
    t = (text or "").split(" 은(는) ")[-1]
    return t[:14] if len(t) > 14 else t


class StopPlate(object):
    """재생 위쪽에 뜨는 작은 '그만 보기 ×' 판 (테두리 없는 작은 창).

    투기장 레이어는 클릭이 통과해야 해서(바탕화면 작업을 안 가린다) 단추를 못 단다. 그래서 따로
    작은 창 하나를 띄운다 - 친선전 구경의 이름표(ui_spectate.DesktopDuel)와 같은 모양·같은 ×.
    누르면 on_stop() 을 부른다. 몇 번을 불러도 안전하다 (close).

    Esc 도 먹는다. 다만 이 프로그램은 전역 키보드 훅을 안 쓰므로(hotkey.py) 키는 이 판에 포커스가
    있을 때만 온다 - 마우스를 올리면 포커스를 가져온다 (남의 창에서 타이핑하는 중에 뺏지 않는다).
    """

    def __init__(self, root, rect, work, on_stop, label="대전 다시 보기", speed=None, on_speed=None):
        self.root = root
        self.on_stop = on_stop
        self.on_speed = on_speed
        self.alive = True
        win = self.win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.configure(bg=U.LINE2)
        row = tk.Frame(win, bg=U.BG)
        row.pack(padx=1, pady=1)
        tk.Label(row, text=label, bg=U.BG, fg=U.FG, font=U.FONT_S
                 ).pack(side="left", padx=(8, 4), pady=3)
        # 빠르기 (게시판 #1096): 누를 때마다 1배 -> 2배 -> 4배 -> 1배. on_speed(배수) 를 부른다
        self.speed_lbl = None
        if on_speed is not None:
            self.speed_lbl = tk.Label(row, text="", bg=U.BG2, fg=U.FG, font=U.FONT_S, cursor="hand2", padx=6)
            self.speed_lbl.pack(side="left", padx=(4, 2), pady=3)
            self.speed_lbl.bind("<Button-1>", lambda _e: self.next_speed())
            self.paint_speed(speed or 1)
        self.x = tk.Label(row, text="×", bg=U.BG, fg=U.FG_DIM, font=U.FONT_B,
                          cursor="hand2", padx=5)
        self.x.pack(side="left")
        self.x.bind("<Button-1>", lambda _e: self.stop())
        win.bind("<Escape>", lambda _e: self.stop())
        win.bind("<Enter>", lambda _e: self._focus())
        self.place(rect, work)

    def place(self, rect, work):
        """링 위쪽 가운데. 작업 영역 밖으로 나가지 않게 한다."""
        try:
            self.win.update_idletasks()
            w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
            x1, y1, x2, _y2 = rect
            wl, wt, wr, wb = work
            x = int(max(wl, min(wr - w - 4, (x1 + x2) / 2.0 - w / 2.0)))
            y = int(max(wt + 4, min(wb - h - 4, y1 - h - 4)))
            self.win.geometry("%dx%d+%d+%d" % (w, h, x, y))
            PLAT.raise_above(self.win)
        except tk.TclError:
            pass

    def _focus(self):
        try:
            self.win.focus_set()
        except tk.TclError:
            pass

    def paint_speed(self, n):
        self.speed = n
        if self.speed_lbl is None:
            return
        try:
            self.speed_lbl.configure(text="%d배속" % n, fg=U.ACCENT if n > 1 else U.FG)
        except tk.TclError:
            pass

    def next_speed(self):
        """빠르기 단추를 눌렀다 - 다음 배수로 (#1096)."""
        if not self.alive or self.on_speed is None:
            return
        speeds = config.ARENA_SPEEDS
        n = speeds[(speeds.index(self.speed) + 1) % len(speeds)] if self.speed in speeds else speeds[0]
        self.paint_speed(n)
        self.on_speed(n)

    def stop(self):
        """× 나 Esc. 한 번만 알린다."""
        if not self.alive:
            return
        cb, self.on_stop = self.on_stop, None
        self.close()
        if cb:
            cb()

    def close(self):
        if not self.alive:
            return
        self.alive = False
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class Arena(object):

    def __init__(self, app, view, on_done=None):
        self.app = app
        self.root = app.root
        self.view = view or {}
        self.plates = []          # 링 위에 적어 둔 이름표
        self.on_done = on_done
        self.closed = False
        self.jobs = []
        self.layer = None
        self.bars = {}
        self.texts = []
        self.fx = None
        self.hiding = FX.Hiding(self._pet_show)     # 공중날기·구멍파기 ... 로 숨은 쪽 (2.0)
        self.foes = []                # ArenaPet 6마리
        self.mine = []                # 내 Pet 6마리 (이미 화면에 있는 것)
        # 명단이 바탕화면 도트와 다를 때 새로 세운 내 쪽 도트, 그동안 숨긴
        # 바탕화면 도트 (_my_side)
        self.made_mine = []
        self.hidden = []
        self.home = {}                # 원래 자리 {id: (x, y)}
        self.active = {"me": None, "foe": None}
        self.slot = {"me": 0, "foe": 0}
        self.down = {"me": set(), "foe": set()}
        self.queue = []
        self.gap = EV_GAP
        self.bar_job = None
        # 이름표를 막아 둔 Overlay. _setup 이 막고 cleanup 이 한 번만 푼다.
        self._names_ov = None
        self.stop_plate = None        # 그만 보기 × 판 (_setup 이 띄우고 cleanup 이 닫는다)
        # 빠르기 (2026-12-02, 게시판 #1096 - 랭크전을 매일 스무 판씩 보는데 시간이 오래 걸린다): 1 · 2 · 4 배.
        # 기다리는 간격(after 의 60ms 넘는 것) · 걸음 · 기술 연출의 시계를 그 배수만큼 줄인다. 그림을 다시 그리는 틱
        # (33ms 걸음 한 칸 · 체력바)은 그대로라 빠르게 해도 CPU 가 늘지 않는다. 재생 중에 바꿔도 연출이 튀지 않게
        # 연출 시계는 바꾼 순간에 이어 붙인다 (_sclock).
        self.speed = config.arena_speed(getattr(app, "settings", None))
        self._clk_at = time.monotonic() * 1000.0
        self._clk_val = self._clk_at
        if self.speed > 1 and not hasattr(type(self), "fx_clock"):
            # 1배면 예전 그대로 (Effect 가 제 시계를 쓴다). 더블(ArenaDouble)은 제 fx_clock 이 _sclock 을 본다
            self.fx_clock = self._sclock

    # ---------------- 도구 ----------------
    def after(self, ms, fn):
        if self.closed:
            return None
        if self.speed > 1 and ms >= 60:
            ms = max(30, int(ms / self.speed))      # 기다리는 간격만 줄인다 (그리는 틱은 그대로, #1096)
        j = self.root.after(ms, fn)
        self.jobs.append(j)
        return j

    def _sclock(self):
        """빨리 감는 시계 (ms) - 빠르기를 바꾼 순간부터 그 배수로 간다 (기술 연출이 본다, #1096)."""
        now = time.monotonic() * 1000.0
        return self._clk_val + (now - self._clk_at) * self.speed

    def set_speed(self, n):
        """빠르기를 바꾼다 (그만 보기 판의 빠르기 단추). 다음 판도 이 빠르기로 (설정 arenaSpeed)."""
        n = config.arena_speed({"arenaSpeed": n})
        self._clk_val, self._clk_at = self._sclock(), time.monotonic() * 1000.0
        self.speed = n
        if n > 1 and "fx_clock" not in self.__dict__ and not hasattr(type(self), "fx_clock"):
            self.fx_clock = self._sclock
        st = getattr(self.app, "settings", None)
        if isinstance(st, dict) and st.get("arenaSpeed") != n:
            st["arenaSpeed"] = n
            try:
                config.save_settings(st)
            except Exception:                               # noqa: BLE001
                pass

    def _cancel_jobs(self):
        for j in self.jobs:
            try:
                self.root.after_cancel(j)
            except Exception:                               # noqa: BLE001
                pass
        self.jobs = []

    @property
    def cv(self):
        return self.layer.cv if self.layer else None

    def to_local(self, x, y):
        return self.layer.to_local(x, y) if self.layer else (x, y)

    def center(self, pet):
        sx = pet.x + pet.fw / 2.0
        sy = pet.y + pet.fh / 2.0
        return self.to_local(sx, sy)

    def find_move(self, ev):
        name = ev.get("move")
        dex = self.app.dex
        if dex and name:
            for m in (dex.moves or {}).values():
                if m.get("kr") == name:
                    return m
        return {"type": ev.get("moveType") or "NORMAL",
                "cat": ev.get("cat") or "physical", "flags": []}

    def float_over(self, pet, text, color):
        if not self.layer or not text or not pet:
            return
        self.texts.append(FL.FloatText(self.layer, pet.x + pet.fw / 2.0,
                                       pet.y - 6, text, color))

    # ---------------- 시작 ----------------
    def start(self):
        try:
            self._setup()
        except Exception as e:                              # noqa: BLE001
            config.log("투기장 준비 실패: %s\n%s" % (e, traceback.format_exc()))
            return self.cleanup()

    def _setup(self):
        ov = self.app.overlay
        if not ov:
            return self.cleanup()
        evs = list(self.view.get("events") or [])
        teams = next((e for e in evs if e.get("t") == "teams"), None)
        if not teams:
            config.log("투기장: 명단이 없는 로그다")
            return self.cleanup()

        # 화면을 빌린다. 이제부터 sync 가 도트를 재배치하지 않는다.
        ov.locked = True
        # 이름표도 치운다. 체력바·대미지 글자가 이름표 줄에 그려지고, 반원
        # 으로 늘어서면 왼쪽에 붙은 이름표가 옆 선수의 도트를 덮는다. 상대편
        # 도트는 막힌 동안 태어나서 처음부터 이름표가 없다. 여기서부터는
        # 무엇이 터져도 cleanup() 에 닿으므로 거기서 한 번 푼다.
        self._names_ov = ov
        ov.block_names()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        # 활동 영역이 있는 모니터의 작업 영역 (듀얼 모니터, #268). 모르면 주 화면의 것.
        try:
            self.work = L.work_for(ov.area(), PLAT.screens(sw, sh), PLAT.screen_works(sw, sh))
        except Exception:                                   # noqa: BLE001
            self.work = None
        self.work = self.work or work_area(sw, sh)
        # 평소 걸어다니는 자리에서 싸운다. 화면 한가운데로 끌어오지 않는다.
        rect = L.stage_rect(ov.area(), self.work, L.grow_for(ov.settings["targetHeight"]))
        self.ring = L.ring_of(rect, ov.settings["targetHeight"])
        # 클릭 통과를 못 걸면 레이어 없이 싸운다. 아래는 전부
        # self.layer 가 None 이어도 도는 길이 있다.
        self.layer = FL.open_layer(self.root, rect)
        # 언제든 끌 수 있게 (×, Esc). 끄는 길은 끝나는 다른 길들과 같은 cleanup 이다.
        try:
            self.stop_plate = StopPlate(self.root, rect, self.work, self.stop, speed=self.speed,
                                        on_speed=self.set_speed)
        except Exception as e:                              # noqa: BLE001
            self.stop_plate = None
            config.log("투기장 그만 보기 단추를 못 띄웠습니다: %s" % e)

        self.roster = {"me": teams.get("me") or [], "foe": teams.get("foe") or []}
        self._my_side(ov, self.roster["me"])

        try:
            self._name_plates()
        except Exception as e:                              # noqa: BLE001
            config.log("투기장 이름표를 못 그렸습니다: %s" % e)
        self.queue = FX.annotate([e for e in evs if e.get("t") != "teams"])  # 기술마다 다음 '맞음' 의 급소 · 효과를 달아 둔다 (연출이 세기를 정한다, 1.13.2)
        self._pace()
        self.bar_job = None
        self._tick_bars()
        self._gather()

    def _name_plates(self):
        """누구와 싸우는지 링 위에 적어 둔다.

        예전에는 끝난 뒤 알림에만 상대 이름이 떴다. 재생은 30초쯤 가는데
        그동안 누구랑 싸우는지 알 수가 없었다.

        투기장은 오른쪽 아래 활동 영역 안에서 벌어지고, 내 팀이 왼쪽·상대가
        오른쪽에 선다. 이름도 각자 자기 쪽 위에 둔다.
        """
        # 로그인 전이거나 시험용 앱이면 username 이 아예 없을 수 있다.
        # 이름표 때문에 재생 전체가 접히면 안 된다.
        # 내 이름은 안 적는다. 내가 누군지는 이미 알고 있다.
        info = self.view.get("foe") or {}
        # 길드·닉네임·칭호를 첫 줄에, 티어를 둘째 줄에 적는다. 명패를 단 사람은 그 색으로.
        foe = plate_text(info)
        _x1, _y1, x2, y2 = self.ring["rect"]
        self._plate(x2 - 10, y2 - 10, foe, info.get("frameColor") or "#ffb0b0",
                    anchor="se")
        # 왼쪽 아래의 '랭크 배틀 · Lv.50 상한' 글은 뺐다 (1.10.2). 상한 규칙은 그대로이고
        # 랭킹 탭의 규칙과 랭크 팀 화면에 적혀 있다.

    def _plate(self, sx, sy, text, color, anchor="center"):
        cv = self.cv
        if cv is None:
            return
        x, y = self.to_local(sx, sy)
        # 글자만 그리면 도트와 겹쳐 안 보인다. 뒤에 판을 깔고 그 위에 쓴다.
        # 여러 줄이면(상대 이름표의 둘째 줄 = 티어) 줄끼리는 가운데로 맞춘다.
        t = cv.create_text(x, y, text=text, fill=color, anchor=anchor,
                           justify="center",
                           font=(U.FAMILY, U.pt(10), "bold"))
        bx = cv.bbox(t)
        if bx:
            pad = 6
            r = cv.create_rectangle(bx[0] - pad, bx[1] - 3, bx[2] + pad,
                                    bx[3] + 3, fill="#11141c", outline="#2a3040")
            cv.tag_lower(r, t)
            self.plates.extend([r, t])
        else:
            self.plates.append(t)

    # ---------------- 방금 쓴 기술 ----------------
    def _show_move(self, ev):
        """방금 쓴 기술 이름을 **쓴 포켓몬 머리 위에** 띄운다 (1.9.2).

        이펙트만 보고는 무슨 기술인지 알 수 없었다. 불꽃이 튀면 불꽃 기술인
        줄은 알아도 화염방사인지 불대문자인지는 모른다 - 랜덤 배틀은 내가
        고른 기술이 아니라 더 그렇다.

        '효과가 별로...' 와 같은 글씨다 - 도트 바로 위에 떠올랐다 사라진다.
        따로 띠나 판을 깔지 않는다.
        """
        text = move_text(ev)
        pet = self.active.get(ev.get("who"))
        if text and pet and not getattr(pet, "down", False):
            self.float_over(pet, text, MOVE_COLOR)

    @staticmethod
    def same_team(pets, roster):
        """바탕화면 도트가 명단과 같은 포켓몬들인가 (자리 순서까지)."""
        if not roster or len(pets) < len(roster):
            return False
        return ([p.mon.get("num") for p in pets[:len(roster)]]
                == [m.get("num") for m in roster])

    def _my_side(self, ov, roster):
        """내 쪽 선수를 세운다.

        명단이 바탕화면에 걸어다니던 도트와 같으면 그 도트가 그대로 싸우러
        나온다 - 자리만 기억해 두면 복귀가 끝난다.

        **다르면 명단대로 새로 세운다.** 랜덤 배틀은 랭크 팀으로 싸워서
        바탕화면 파티와 다를 수 있고, 걸려온 판을 나중에 보면 그사이 파티를
        바꿨을 수도 있다. 예전에는 바탕화면 도트를 앞에서부터 가져다 써서,
        피카츄가 리자몽 자리에서 싸우거나 두 마리만 나오고 나머지 자리가
        비었다. 그동안 바탕화면 도트는 숨겨 둔다 (cleanup 에서 되살린다).
        """
        pets = list(ov.pets.values())
        if self.same_team(pets, roster):
            self.mine = pets[:len(roster)]
            for p in self.mine:
                self.home[id(p)] = (p.x, p.y)
                p.battling = True
            return
        for p in pets:
            try:
                p.battling = True
                p.win.withdraw()
                self.hidden.append(p)
            except Exception:                               # noqa: BLE001
                pass
        n = max(1, len(roster))
        for i, mon in enumerate(roster):
            try:
                pet = ov.make({
                    "id": -2000 - i,
                    "num": mon.get("num"),
                    "shiny": bool(mon.get("shiny")),
                    "tint": mon.get("tint"),     # 이로치가 고른 색 (1.8.0)
                    "info": {"name": mon.get("name"),
                             "species": mon.get("species"),
                             "level": mon.get("level"),
                             "types": []},
                }, cls=ArenaPet)
            except Exception as e:                          # noqa: BLE001
                config.log("내 쪽 도트 실패: %s" % e)
                pet = None
            if pet is None:
                continue
            ov.extra.append(pet)
            ex, ey = L.entry_point(self.ring, "me", i, n)
            pet.x, pet.y = L.feet_to_topleft(ex, ey, pet.fw, pet.fh)
            pet.place()
            self.made_mine.append(pet)
            self.mine.append(pet)

    def _pace(self):
        """판이 길면 간격을 줄인다. 짧으면 그대로 둔다.

        6:6 은 열 턴에 끝나기도 하고 백 턴을 가기도 한다. 같은 간격으로
        틀면 긴 판은 몇 분씩 걸려서 아무도 끝까지 안 본다.
        """
        n = max(1, len(self.queue))
        want = TARGET_SECONDS * 1000.0
        raw = n * EV_GAP
        self.scale = max(MIN_SCALE, min(1.0, want / raw)) if raw > want else 1.0
        self.gap = max(60, int(EV_GAP * self.scale))

    # ---------------- 소집 ----------------
    def _gather(self):
        n = len(self.mine)
        for i, p in enumerate(self.mine):
            sx, sy = L.seat_point(self.ring, "me", i, max(1, n))
            self._walk(p, sx, sy, GATHER_MS)
        self.after(GATHER_MS + 120, self._enter_foes)

    def _enter_foes(self):
        ov = self.app.overlay
        if self.closed or not ov:
            return
        team = self.roster["foe"]
        n = max(1, len(team))

        def one(i):
            if self.closed or i >= len(team):
                return self.after(ENTER_MS, self._greet)
            mon = team[i]
            try:
                # Pet 은 이름표와 툴팁을 mon["info"] 에서 읽는다.
                # id 는 음수로 둔다 - 서버가 준 내 포켓몬과 절대 안 겹친다.
                pet = ov.make({
                    "id": -1000 - i,
                    "num": mon.get("num"),
                    "shiny": bool(mon.get("shiny")),
                    "tint": mon.get("tint"),     # 이로치가 고른 색 (1.8.0)
                    "info": {"name": mon.get("name"),
                             "species": mon.get("species"),
                             "level": mon.get("level"),
                             "types": []},
                }, cls=ArenaPet)
            except Exception as e:                          # noqa: BLE001
                config.log("상대 도트 실패: %s / %s"
                           % (e, traceback.format_exc()))
                pet = None
            if pet is not None:
                ov.extra.append(pet)
                self.foes.append(pet)
                ex, ey = L.entry_point(self.ring, "foe", i, n)
                pet.x, pet.y = L.feet_to_topleft(ex, ey, pet.fw, pet.fh)
                pet.place()
                # 새 창은 '항상 위' 무리의 맨 위에 놓인다. 레이어를 그 위로
                # 다시 올려야 체력바와 대미지 글자가 도트 뒤로 안 숨는다.
                # 창이 생기는 순간이 순서를 맞출 유일한 자리다.
                if self.layer:
                    self.layer.raise_above()
                sx, sy = L.seat_point(self.ring, "foe", i, n)
                self._walk(pet, sx, sy, ENTER_MS)
            # 한 마리씩 만든다. 여섯을 한꺼번에 만들면 도트를 읽고 크기를
            # 바꾸느라 화면이 반 초쯤 얼어붙는데, 나눠 담으면 그 멈춤이
            # '한 마리씩 등장' 연출이 된다.
            self.after(ENTER_GAP, lambda: one(i + 1))
        one(0)

    def _greet(self):
        for p in self.mine:
            p.face_towards(self.ring["cx"] + 999)
        for p in self.foes:
            p.face_towards(self.ring["cx"] - 999)
        self.after(GREET_MS, self._next_round)

    # ---------------- 걷기 ----------------
    def _walk(self, pet, sx, sy, ms, done=None):
        """발밑 (sx, sy) 로 걸어간다.

        좌표를 옮기면서 걸은 거리를 같이 쌓아 준다. 도트는 시간이 아니라
        **걸은 거리**로 발을 바꾸기 때문에(overlay.Pet.advance), 이걸 안
        쌓으면 미끄러지듯 이동한다.
        """
        tx, ty = L.feet_to_topleft(sx, sy, pet.fw, pet.fh)
        x0, y0 = pet.x, pet.y
        steps = max(1, int(ms / 33 / self.speed))           # 빠르기만큼 걸음 수를 줄인다 (한 걸음 33ms 는 그대로, #1096)
        pet.state = "walk"

        def go(i):
            if self.closed:
                return
            k = min(1.0, i / float(steps))
            nx = x0 + (tx - x0) * k
            ny = y0 + (ty - y0) * k
            pet.walked += abs(nx - pet.x) + abs(ny - pet.y)
            if i == 1 or (i % 4 == 0 and k < 1.0):
                pet.turn_to(tx - pet.x, ty - pet.y)
            pet.x, pet.y = nx, ny
            pet.place()
            if k >= 1.0:
                pet.state = "idle"
                return done() if done else None
            self.after(33, lambda: go(i + 1))
        go(1)

    # ---------------- 라운드 ----------------
    def _seat_of(self, side, i):
        team = self.roster[side]
        return L.seat_point(self.ring, side, i, max(1, len(team)))

    def _pet_at(self, side, i):
        arr = self.mine if side == "me" else self.foes
        return arr[i] if 0 <= i < len(arr) else None

    def _next_round(self):
        """다음 round 이벤트까지 재생한다."""
        self._play()

    def _step_in(self, side, i, done):
        """반원에서 링 가운데로 걸어 나온다."""
        pet = self._pet_at(side, i)
        if pet is None:
            return done()
        mine_pt, foe_pt = L.duel_points(self.ring)
        sx, sy = mine_pt if side == "me" else foe_pt
        self.active[side] = pet
        self.slot[side] = i
        self._front(side, pet)
        self._walk(pet, sx, sy, STEP_IN_MS,
                   lambda: (pet.face_towards(self.ring["cx"] + (
                       999 if side == "me" else -999)), done()))

    def _front(self, key, pet):
        """링으로 나오는 선수를 대기하는 포켓몬들보다 앞에 그린다 (12/22 게시판 #1337 - 선봉이 겹쳐서 안 보인다).

        도트마다 창이 하나라 나중에 만든 창이 위다 - 그냥 두면 상대 대기 포켓몬이 늘 선봉을 덮는다. 창에 표시
        (_poket_front)를 달아 두면 쌓는 차례를 정하는 overlay.top_order 가 대기 도트와 연출 레이어 사이에 둔다 (3초마다
        다시 쌓을 때도). '다른 창 뒤로'(petBehind) 를 켠 사람은 keep_on_top 이 올리지 않는다.
        key = 자리 (싱글은 편, 더블은 네 자리) - 그 자리에 있던 앞 선수의 표시는 뗀다. pet=None 이면 떼기만.
        """
        fronts = self.__dict__.setdefault("_fronts", {})
        for w in fronts.pop(key, ()):
            w._poket_front = False
        if pet is None:
            return
        wins = [w for w in (getattr(pet, "win", None), getattr(pet, "name_win", None)) if w is not None]
        for w in wins:
            w._poket_front = True
        fronts[key] = wins
        ov = getattr(self.app, "overlay", None)
        try:
            if ov is not None:
                ov.keep_on_top()
        except Exception as e:                              # noqa: BLE001
            config.log("투기장 선봉 앞으로: %s" % e)

    def _step_out(self, side):
        """링에 서 있던 애를 자기 자리로 돌려보낸다."""
        pet = self.active.get(side)
        if pet is None or getattr(pet, "down", False):
            return
        mega_fx.untransform(getattr(self.app, "overlay", None), pet)    # 변신은 물러나면 풀린다
        sx, sy = self._seat_of(side, self.slot[side])
        self._walk(pet, sx, sy, STEP_IN_MS)

    # ---------------- 재생 ----------------
    def _play(self):
        if self.closed:
            return
        if not self.queue:
            return self._finish()
        ev = self.queue.pop(0)
        try:
            self._render(ev, lambda: self.after(self.gap, self._play))
        except Exception as e:                              # noqa: BLE001
            config.log("투기장 재생 오류(%s): %s" % (ev.get("t"), e))
            self.after(self.gap, self._play)

    def _tick_bars(self):
        """체력바를 도트 위에 따라다니게 그린다.

        만들고 값만 넣어서는 화면에 아무것도 안 나온다 - HpBar 는
        draw() 를 불러야 그려진다. 싸우는 둘이 링 안에서 움직이므로
        매 프레임 자리를 다시 잡아야 누구 체력인지 헷갈리지 않는다.
        """
        if self.closed or not self.layer:
            return
        # 여기서 창 순서를 올리지 않는다. 예전에는 몇 프레임마다
        # raise_above 를 불렀는데, 볼 고르는 메뉴가 떠 있는 동안에도
        # 레이어가 계속 맨 위로 올라와 메뉴 위에 체력바가 찍혔다.
        # 순서는 새 창이 생기는 순간(_enter_foes)에만 맞추고, 여기서는
        # 맥에서 풀리는 클릭 통과만 다시 건다.
        self._bar_n = getattr(self, "_bar_n", 0) + 1
        if self._bar_n % 15 == 1:
            self.layer.keep_alive()
        for side in ("me", "foe"):
            bar = self.bars.get(side)
            pet = self.active.get(side)
            if bar is None:
                continue
            if pet is None or getattr(pet, "down", False):
                bar.clear()
                continue
            bar.ease()
            try:
                bar.draw(int(pet.x) + pet.fw // 2, int(pet.y))
            except Exception:                               # noqa: BLE001
                pass
        self.bar_job = self.root.after(33, self._tick_bars)

    def _bar_for(self, side):
        b = self.bars.get(side)
        if b is None and self.layer:
            b = FL.HpBar(self.layer, lift=18 if side == "foe" else 0)
            self.bars[side] = b
        return b

    def _apply_hp(self, ev):
        if "hp" not in ev:
            return
        side = ev.get("target") if ev.get("t") == "hit" else ev.get("who")
        if side in ("me", "foe"):
            self._hp_now()[side] = ev["hp"]
            bar = self._bar_for(side)
            if bar:
                bar.set(ev["hp"], ev.get("maxhp") or 1)

    def _render(self, ev, done):
        t = ev.get("t")
        who = ev.get("who")
        self._apply_hp(ev)

        if t == "round":
            return self._on_round(ev, done)
        if t == "ko":
            return self._on_ko(ev, done)
        if t == "match":
            self.result_ev = ev
            return done()

        src = self.active.get(who)
        dst = self.active.get("foe" if who == "me" else "me")
        if t == "move":
            self._show_move(ev)
        if t == "move" and src and dst and self.layer:
            move = self.find_move(ev)
            # 기술 연출도 '포켓몬 투명도' 를 따른다 (게시판 #1083) - 체력바 · 글씨는 또렷하게
            stage = FX.faded(self, self.layer, FX.pet_alpha(self.app))
            self.fx = FX.Effect(stage, move, self.center(src), self.center(dst),
                                lambda: self.after(int(140 * self.scale), done),
                                who=who, ev=ev)
            return self.fx.play()
        if t == "hit":
            side = self.active.get(ev.get("target"))
            if side:
                if ev.get("crit"):
                    self.float_over(side, "급소!", "#ffd447")
                eff = ev.get("eff", 1)
                if eff and eff > 1:
                    self.float_over(side, "효과가 굉장하다!", "#7bffa0")
                elif eff and eff < 1:
                    self.float_over(side, "효과가 별로...", "#b0b0c0")
                return self._shake(side, done)
        if t == "ailment" and src:
            self.float_over(src, (ev.get("text") or "").split(" 은(는) ")[-1]
                            .replace(" 상태가 되었다!", ""), "#ff9d55")
        if t in ("chip", "recoil") and src:
            self.float_over(src, "-%d" % (ev.get("damage")
                                          or ev.get("amount") or 0), "#ff8a8a")
        if t == "heal" and src:
            self.float_over(src, "+%d" % (ev.get("amount") or 0), "#7bffa0")
        # 변신 (1.12.1). 상대의 모습으로 갈아입는다 - 물러나면(_step_out) 풀린다.
        # 글은 transform 이 '변신!' 으로 띄운다 - 아래의 줄인 글과 둘이 겹치지 않게 먼저 본다.
        if t == "msg" and (ev.get("transform") or ev.get("look")) and src:
            return mega_fx.transform(self, src, ev.get("transform") or ev["look"], done,
                                     None if ev.get("transform") else ev.get("label"))   # 배틀 중 폼 (1.13)
        # **못 움직인 턴을 보여준다.** 예전에는 이 셋을 그리지 않아서,
        # 잠들거나 마비돼서 한 턴을 쉬면 화면에는 아무것도 안 뜨고
        # 상대만 연달아 때리는 것처럼 보였다.
        if t in ("status", "msg") and src:
            self.float_over(src, SKIP_TEXT.get(ev.get("status"))
                            or _short(ev.get("text")), "#c9a0ff")
        if t == "cure" and src:
            self.float_over(src, _short(ev.get("text")), "#7bffa0")
        # 특성 발동 ("[갸라도스의 위협]"). 이 줄이 없는 옛 판은 이 이벤트를 그냥 넘긴다.
        if t == "ability" and src:
            self.float_over(src, ev.get("abilityKr") or _short(ev.get("text")), "#ffd66b")
        if t == "immune":
            side = self.active.get(who)
            if side:
                self.float_over(side, "효과가 없다...", "#9a9ab0")
        # 메가진화 (시즌 3). 무지갯빛이 모였다 터지고, 메가 폼의 도트가 있으면
        # 이 판 동안 그 모습으로 싸운다 (1.8.0). 끝나면 cleanup 이 되돌린다.
        if t == "mega" and src:
            return mega_fx.battle(self, src, ev.get("num"), done, ev.get("label"))
        # 일루전이 풀렸다 (2.6.3) - 둔갑한 도트에서 진짜 모습으로. 옛 앱은 이 일을 모르고 그냥 넘긴다.
        if t == "illusion" and src:
            return mega_fx.undisguise(self, src, done)
        # 테라스탈 (2.5.0) · Z기술 (시즌 4). 머리 위 글씨로 알린다 - 기술 자체는 뒤따르는 move 가 그린다.
        if t == "tera" and src:
            self.float_over(src, "테라스탈! %s" % (ev.get("typeKr") or ""), "#7fe3f2")
            return tera_fx.desk(self, src, ev.get("type"), done)     # 결정이 모였다 깨지는 연출
        if t == "zpower" and src:
            self.float_over(src, "Z기술!", "#ffd23c")
        if t == "faint":
            side = self.active.get(who)
            if getattr(self, "hiding", None):
                self.hiding.forget(who)      # 숨은 채 쓰러졌으면 나타나서 쓰러진다
            if side:
                return self._faint(side, done)
        return self.after(max(60, int(self.gap * 0.7)), done)

    def _on_round(self, ev, done):
        """새 선수가 링으로 나온다. 이미 서 있는 쪽은 그대로 둔다(연전)."""
        for side in ("me", "foe"):
            bar = self._bar_for(side)
            info = ev.get(side) or {}
            self._hp_now()[side] = info.get("hp", 1)
            if bar:
                bar.set(info.get("hp", 1), info.get("maxhp", 1))
                bar.shown = bar.ratio
        need = []
        for side in ("me", "foe"):
            cur = self.active.get(side)
            # **서버가 알려준 자리를 그대로 쓴다.** 예전에는 화면이
            # "쓰러지지 않은 첫 자리" 로 스스로 계산했는데, 서버가 상성을
            # 보고 순서를 바꿔 내보내면 다른 포켓몬이 나왔다. 오류도 안 났다.
            want = ev.get("mi" if side == "me" else "fi")
            if want is None:                    # 옛 로그에는 번호가 없다
                want = self._next_slot(side)
            elif not (0 <= want < len(self.roster[side])):
                want = self._next_slot(side)
            if want is None:
                continue
            self._disguise(side, want, (ev.get(side) or {}).get("disguise"))
            # 이미 그 자리가 링에 서 있으면 그대로 둔다(연전).
            if cur is not None and not getattr(cur, "down", False)                     and self._pet_at(side, want) is cur:
                continue
            if cur is None or getattr(cur, "down", False)                     or self._pet_at(side, want) is not cur:
                need.append((side, want))
        if not need:
            return done()
        left = [len(need)]

        def one():
            left[0] -= 1
            if left[0] <= 0:
                self.after(int(GREET_MS * 0.6), done)
        for side, i in need:
            if getattr(self, "hiding", None):
                self.hiding.forget(side)        # 숨은 채 물러나면 나타나서 물러난다 (2.0)
            # 살아 있는데 바뀌는 경우(상성 교체)에는 먼저 자기 자리로
            # 물러난다. 쓰러졌으면 _step_out 이 알아서 아무것도 안 한다.
            self._step_out(side)
            self._step_in(side, i, one)

    def _disguise(self, side, i, look):
        """일루전 (2.6.3): 링에 서는 선수가 둔갑했으면 그 모습으로 (걸어 나오기 전에 갈아입기 시작한다).

        연전이라 이미 서 있는 선수는 이미 입은 모습 그대로다. 옛 로그에는 disguise 가 없다 - 아무것도 안 한다.
        """
        pet = self._pet_at(side, i)
        if pet is None or getattr(pet, "down", False):
            return
        if not look:
            if getattr(pet, "disguise_num", None):      # 둔갑한 채였는데 이번에는 아니다 (물러났다 다시 섰다)
                mega_fx.untransform(getattr(self.app, "overlay", None), pet)
            return
        if getattr(pet, "disguise_num", None) == look.get("num"):
            return
        mega_fx.disguise(self, pet, look)

    def _next_slot(self, side):
        for i in range(len(self.roster[side])):
            if i not in self.down[side]:
                return i
        return None

    def _hp_now(self):
        """링에 선 쪽의 마지막으로 본 체력 {"me": hp, "foe": hp} (round · hit · chip ... 의 hp)."""
        d = getattr(self, "_hp_seen", None)
        if d is None:
            d = self._hp_seen = {}
        return d

    def _fell_silently(self, side):
        """체력이 0 인데 아직 링에 서 있다 = 'faint' 없이 쓰러졌다.

        나오자마자 스텔스록 · 압정에 쓰러지면 2.5.4 까지의 서버는 'faint' 를 안 냈다 (11/23 게시판 #800). 그 판을
        다시 보면 쓰러진 포켓몬이 링에 남아 다음 선수와 같이 서 있다가 같이 사라졌다. 턴 상한 무승부("both")는
        체력이 남아 있으니 여기에 안 걸린다 (쓰러진 게 아니다).
        """
        pet = self.active.get(side)
        return pet is not None and not getattr(pet, "down", False) and self._hp_now().get(side) == 0

    def _on_ko(self, ev, done):
        sides = [s for s in (("me", "foe") if ev.get("side") == "both" else (ev.get("side"),)) if s in ("me", "foe")]
        for side in sides:
            if getattr(self, "hiding", None):
                self.hiding.forget(side)    # (턴 제한으로 같이 끝났다 - 숨은 채면 링을 비우기 전에 보이게)
        fall = [s for s in sides if self._fell_silently(s)]

        def close():
            for side in sides:
                self.down[side].add(self.slot[side])
                self.active[side] = None
            self.after(int(ROUND_GAP * self.scale), done)
        if not fall:
            return close()
        left = [len(fall)]

        def one():
            left[0] -= 1
            if left[0] <= 0:
                close()
        for side in fall:
            self._faint(self.active[side], one)

    # ---------------- 숨는 기술 (2.0, battle_fx.Hiding · vanish_fx) ----------------
    # 링에 선 도트 창을 숨기고 옮긴다. 키는 "me"/"foe" - 라운드가 바뀌면 _on_round 가 forget 한다.
    def _pet_show(self, side, on):
        pet = self.active.get(side)
        if pet is None:
            return
        if on:
            PLAT.show_again(pet.win)
            if self.layer:
                self.layer.raise_above()     # 다시 뜬 도트 창 위로 연출 · 체력바가 오게
        else:
            pet.win.withdraw()

    def fx_shift(self, side, dx, dy):
        pet = self.active.get(side)
        if pet is not None:
            pet.x += dx
            pet.y += dy
            pet.place()

    def fx_box(self, side):
        pet = self.active.get(side)
        if pet is None:
            return None
        x0, y0 = self.to_local(pet.x, pet.y)
        return (x0, y0, x0 + pet.fw, y0 + pet.fh)

    # ---------------- 작은 연출 ----------------
    def _shake(self, pet, done):
        hx = pet.x
        seq = [-7, 7, -5, 5, -3, 3, 0]

        def go(i):
            if self.closed:
                return
            if i >= len(seq):
                pet.x = hx
                pet.place()
                return done()
            pet.x = hx + seq[i]
            pet.place()
            self.after(max(14, int(30 * self.scale)), lambda: go(i + 1))
        go(0)

    def _faint(self, pet, done):
        hy = pet.y

        def go(i):
            if self.closed:
                return
            if i > 10:
                pet.down = True
                try:
                    pet.win.withdraw()
                    if getattr(pet, "name_win", None):
                        pet.name_win.withdraw()
                except Exception:                           # noqa: BLE001
                    pass
                pet.y = hy
                return done()
            pet.y = hy + i * 4
            pet.place()
            self.after(28, lambda: go(i + 1))
        go(0)

    def lunge(self, who, done):
        """battle_fx 가 접촉기에서 부른다.

        desktop_battle 의 것을 베끼면 안 된다. 저쪽은 self.mine / self.foe
        를 직접 보는데, 여기서는 링에 서 있는 둘이 라운드마다 바뀐다.
        """
        pet = self.active.get(who)
        other = self.active.get("foe" if who == "me" else "me")
        if not pet or not other:
            return done()
        hx, hy = pet.x, pet.y
        dx = 26 if other.x > pet.x else -26
        n = 5

        def go(i):
            if self.closed:
                return
            if i > n * 2:
                pet.x, pet.y = hx, hy
                pet.place()
                return self.after(60, done)
            k = i if i <= n else n * 2 - i
            pet.x = hx + dx * k / float(n)
            pet.place()
            self.after(22, lambda: go(i + 1))
        go(1)

    # ---------------- 끝 ----------------
    def _finish(self):
        if self.closed:
            return
        res = self.view.get("result")
        msg = {"win": "이겼습니다!", "lose": "졌습니다...",
               "draw": "비겼습니다."}.get(res, "대전이 끝났습니다.")
        foe = (self.view.get("foe") or {}).get("name") or "상대"
        bits = []
        if self.view.get("reward"):
            bits.append("%s원" % format(self.view["reward"], ","))
        if self.view.get("rpDelta"):
            bits.append("RP %+d" % self.view["rpDelta"])
        if self.view.get("practice"):
            bits.append("연습판 · 점수 변화 없음")      # 하루 20판 뒤의 랜덤 배틀 (옛 서버는 이 칸이 없다)
        self.app.notify("%s 와(과)의 대전 — %s%s"
                        % (foe, msg, ("  (" + " · ".join(bits) + ")")
                           if bits else ""))
        center = self.active.get("me") or (self.mine[0] if self.mine else None)
        if center:
            self.float_over(center, msg,
                            "#7bffa0" if res == "win" else "#ff8a8a")
        self.after(RESULT_MS, self._leave)

    def _leave(self):
        """상대는 화면 밖으로, 내 팀은 원래 자리로."""
        if self.closed:
            return
        n = max(1, len(self.foes))
        for i, p in enumerate(self.foes):
            if getattr(p, "down", False):
                continue
            ex, ey = L.entry_point(self.ring, "foe", i, n)
            self._walk(p, ex, ey, LEAVE_MS)
        n = max(1, len(self.mine))
        for i, p in enumerate(self.mine):
            if p in self.made_mine:
                # 명단대로 새로 세운 도트는 들어온 쪽으로 나간다
                if not getattr(p, "down", False):
                    ex, ey = L.entry_point(self.ring, "me", i, n)
                    self._walk(p, ex, ey, LEAVE_MS)
                continue
            hx, hy = self.home.get(id(p), (p.x, p.y))
            self._walk(p, hx + p.fw / 2.0, hy + p.fh, LEAVE_MS)
        self.after(LEAVE_MS + 120, self.cleanup)

    def _release_names(self):
        """_setup 에서 막은 이름표를 푼다. 몇 번을 불러도 한 번만 푼다."""
        ov, self._names_ov = self._names_ov, None
        if ov is None:
            return
        try:
            ov.release_names()
        except Exception as e:                              # noqa: BLE001
            config.log("투기장 이름표를 되살리지 못했습니다: %s" % e)

    def stop(self):
        """사용자가 재생을 그만 본다 (× · Esc). 승패와 보상은 이미 확정되어 있어서 끊어도 된다.

        끝나는 다른 길(로그아웃·종료·예외)과 똑같이 cleanup() 으로 간다 - on_done 이 앱의
        close_arena 를 불러 바탕화면·미뤄 둔 랭킹 다시 읽기까지 원래대로 돌린다.
        """
        self.cleanup()

    def cleanup(self):
        """원상 복귀. **몇 번을 불러도 안전해야 한다.**

        로그아웃·종료·세션만료·재생 중 예외 — 끝나는 길이 여럿이라
        그 전부가 여기로 온다. 하나라도 빠지면 바탕화면이 잠긴 채로 남고,
        사용자는 재시작 말고는 푸는 방법이 없다.
        """
        if self.closed:
            return
        self.closed = True
        sp, self.stop_plate = getattr(self, "stop_plate", None), None
        if sp is not None:
            sp.close()
        if getattr(self, "fx", None) is not None:
            try:
                self.fx.stop()                  # 옮겨 둔 도트를 제자리로 (숨는 기술)
            except Exception:                   # noqa: BLE001
                pass
            self.fx = None
        # 숨긴 도트: 내 쪽은 아래에서 전부 다시 띄우고, 상대는 없앤다 - 기록만 비운다
        if getattr(self, "hiding", None):
            self.hiding.kind.clear()
            self.hiding.held.clear()
        if getattr(self, "bar_job", None):
            try:
                self.root.after_cancel(self.bar_job)
            except Exception:                               # noqa: BLE001
                pass
            self.bar_job = None
        self._cancel_jobs()

        ov = self.app.overlay
        for p in list(self.foes):
            try:
                if ov and p in ov.extra:
                    ov.extra.remove(p)
                p.destroy()
            except Exception:                               # noqa: BLE001
                pass
        self.foes = []

        # 정리는 어떤 상태에서 불려도 돌아야 한다. 준비가 반쯤에서 멈췄으면
        # (또는 시험용 껍데기면) 아래 두 목록이 아예 없을 수 있다.
        made = list(getattr(self, "made_mine", None) or [])
        hidden = list(getattr(self, "hidden", None) or [])
        # 판 중에 메가진화한 바탕화면 도트는 원래 입던 모습으로 되돌린다.
        # (명단대로 새로 세운 도트는 아래에서 없애므로 손댈 것이 없다.)
        mega_fx.release(ov, [p for p in self.mine if p not in made])
        for p in self.mine:
            if p in made:
                continue
            try:
                p.battling = False
                p.state = "idle"
                p.down = False
                hx, hy = self.home.get(id(p), (p.x, p.y))
                p.x, p.y = hx, hy
                PLAT.show_again(p.win)
                p.place()
            except Exception:                               # noqa: BLE001
                pass
        self.mine = []
        for p in made:
            try:
                if ov and p in ov.extra:
                    ov.extra.remove(p)
                p.destroy()
            except Exception:                               # noqa: BLE001
                pass
        self.made_mine = []
        # 명단과 달라서 숨겨 둔 바탕화면 도트를 제자리에 되살린다
        for p in hidden:
            try:
                p.battling = False
                p.state = "idle"
                if not getattr(ov, "hidden", False):   # 사용자가 도트를 숨겨 둔 중이면 그대로
                    PLAT.show_again(p.win)
                p.place()
            except Exception:                               # noqa: BLE001
                pass
        self.hidden = []

        for b in self.bars.values():
            try:
                b.clear()
            except Exception:                               # noqa: BLE001
                pass
        self.bars = {}
        for t in self.texts:
            try:
                t.destroy()
            except Exception:                               # noqa: BLE001
                pass
        self.texts = []
        if self.layer:
            try:
                self.layer.destroy()
            except Exception:                               # noqa: BLE001
                pass
            self.layer = None
        # 이름표는 내 팀이 제자리로 돌아온 뒤에 한 번만 푼다. 선수마다 따로
        # 다시 띄우던 것을 여기로 모았다 - 이름표를 띄울지는 Overlay 한
        # 곳에서 정한다(쓰러져 숨었던 도트는 위에서 창을 먼저 보였다).
        self._release_names()
        for key in list(self.__dict__.get("_fronts") or ()):
            self._front(key, None)
        if ov:
            ov.locked = False
        if self.on_done:
            try:
                self.on_done()
            except Exception:                               # noqa: BLE001
                pass


def flip_for_viewer(view):
    """서버가 a 시점으로 준 로그를 b 가 볼 때 뒤집는다.

    서버가 이미 뒤집어서 주므로 보통은 쓸 일이 없다. 저장해 둔 로그를
    파일에서 읽어 재생해 볼 때(스모크 테스트) 쓴다.
    """
    out = dict(view)
    out["events"] = PB.flip_log(view.get("events") or [])
    return out
