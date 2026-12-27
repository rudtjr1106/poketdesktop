# -*- coding: utf-8 -*-
"""야생 조우 — 풀숲, 야생 포켓몬, 몬스터볼 던지기.

흐름
    1. 서버가 정한 시각이 되면 바탕화면에 풀숲이 돋는다 (흔들리는 애니메이션)
    2. 풀숲을 왼쪽 클릭하면 숨어 있던 야생 포켓몬이 튀어나온다
    3. 야생 포켓몬을 오른쪽 클릭하면 몬스터볼을 던진다
    4. 시간 안에 클릭하지 않거나 못 잡으면 사라진다

어떤 포켓몬이 나올지, 잡혔는지는 전부 서버가 정한다.
클라이언트는 보여주기만 한다.
"""
import random
import time
import tkinter as tk

from common.korean import natural

from . import ball_menu, chime, config, effects, item_icons, sprite_cache, sprites
from . import hide as HIDE
from . import pet_size
from . import platform_os as PLAT
from . import shiny_fx, walk_cache
from . import ui_common as U
from .overlay import Pet
from .ui_common import run_async

POLL_SAFETY = 300          # 아무 일 없어도 이 주기로는 한 번 확인 (초)
BADGE_BLINK = 500          # 야생 표식 깜빡임 (ms)


def _avoid_rects(app, ov):
    """풀숲이 피할 자리 - overlay.avoid 목록(연못 · 화단)에, 그것을 안 건 앱(검사의 가짜 앱)이면 앱의 연못 · 화단을 더한다."""
    fn = getattr(ov, "avoid_rects", None)
    out = list(fn()) if fn is not None else []
    for name in ("fishing", "garden"):
        ctl = getattr(app, name, None)
        try:
            r = ctl.rect() if ctl is not None else None
        except Exception:                                   # noqa: BLE001
            r = None
        if r and tuple(r) not in out:
            out.append(tuple(r))
    return out


class GrassPatch(object):
    """흔들리는 풀숲 창."""

    def __init__(self, ctl, wild):
        self.ctl = ctl
        self.wild = wild
        ov = ctl.app.overlay
        key = ov.key
        hexkey = "#%02x%02x%02x" % key

        size = max(28, int(ov.settings["targetHeight"]))
        # 이벤트 포켓몬이 숨어 있으면 꽃이 핀 판을 그린다. 서버가
        # 참/거짓만 알려주므로 **무엇이 있는지는 여기서도 모른다.**
        # 풀 배치와 흔들림은 한 픽셀도 안 바뀐다 - 같은 풀숲으로 읽힌다.
        frames, w, h = effects.grass_frames(
            size, 6, key, bloom=bool((wild or {}).get("bloom")))
        self.fw, self.fh = w, h
        self.frame = 0

        self.win = tk.Toplevel(ov.root)
        self.win.overrideredirect(True)
        bg = PLAT.transparent_window(self.win, hexkey)
        self.view = PLAT.SpriteView(self.win, bg, w, h, cursor="hand2")
        self.label = self.view.widget
        self.photos = self.view.frames(frames, key)
        self.label.bind("<Button-1>", lambda e: ctl.on_grass_click())
        PLAT.bind_right(self.label, lambda e: ctl.on_grass_click())
        self.label.bind("<Enter>", lambda e: ctl.show_hint(
            self, "풀숲이 흔들린다!\n눌러서 살펴보기"))
        self.label.bind("<Leave>", lambda e: ctl.hide_hint())

        x1, y1, x2, y2 = ov.area()
        m = ov.settings["areaMargin"]
        # 낚시터(연못) · 텃밭(화단) 자리는 피한다 (2026-11-26). 둘 다 없으면 예전과 똑같이 한 번만 고른다
        avoid = _avoid_rects(ctl.app, ov)
        for _ in range(12):
            self.x = random.randint(x1 + m, max(x1 + m, x2 - w - m))
            self.y = random.randint(y1 + m, max(y1 + m, y2 - h - m))
            if not any(self.x < r[2] + 6 and r[0] - 6 < self.x + w and self.y < r[3] + 6 and r[1] - 6 < self.y + h
                       for r in avoid):
                break
        self.win.geometry("+%d+%d" % (self.x, self.y))
        self.view.show(self.photos[0])
        PLAT.raise_above(self.win)
        self._job = None
        self.animate()

    def animate(self):
        self.frame = (self.frame + 1) % len(self.photos)
        self.view.show(self.photos[self.frame])
        if PLAT.NEEDS_HIT_TRACKING:
            # 풀숲 창은 절반 넘게 비어 있다. 그 자리가 바탕화면 클릭을
            # 먹지 않도록 커서를 좇는다 (맥에서만 할 일이 있다).
            try:
                cx, cy = self.ctl.app.root.winfo_pointerxy()
                self.view.update_hit(cx - int(self.x), cy - int(self.y))
            except Exception:                               # noqa: BLE001
                pass
        self._job = self.ctl.app.root.after(110, self.animate)

    def center(self):
        return self.x + self.fw // 2, self.y + self.fh // 2

    def destroy(self):
        if self._job:
            try:
                self.ctl.app.root.after_cancel(self._job)
            except Exception:
                pass
        try:
            self.win.destroy()
        except Exception:
            pass


def ball_mark(parent, bg):
    """야생 표식에 붙이는 작은 몬스터볼 (도감에 잡은 적 있는 종 - 12/17 게시판, 본가의 표시). 그림 파일 없이 그린다 -
    가방 그림을 아직 안 받은 PC 에서도 뜨게. 위 빨강 · 아래 하양 · 가운데 띠와 단추, 검은 테두리 (빨간 표식 위에서도 보이게)."""
    n = max(10, U.h(11))
    cv = tk.Canvas(parent, width=n, height=n, bg=bg, highlightthickness=0, bd=0)
    a, b = 1, n - 1
    cv.create_oval(a, a, b, b, fill="#ffffff", outline="#202020", width=1)
    cv.create_arc(a, a, b, b, start=0, extent=180, fill="#e83030", outline="#202020", width=1, style="pieslice")
    mid = n / 2.0
    cv.create_line(a, mid, b, mid, fill="#202020", width=1)
    r = max(2, n // 5)
    cv.create_oval(mid - r, mid - r, mid + r, mid + r, fill="#ffffff", outline="#202020", width=1)
    cv.mark = "ball"
    return cv


class WildPet(Pet):
    """야생 포켓몬. 내 포켓몬과 달리 표식이 붙고, 오른쪽 클릭이 볼 던지기다."""

    def __init__(self, ctl, mon, anim):
        self.ctl = ctl
        # Pet.__init__ 안에서 place() 가 불리고, 그게 place_badge() 를 부른다.
        # 그래서 배지 관련 값은 반드시 그 전에 만들어둬야 한다.
        self.badge_win = None
        self.badge_on = True
        self._blink = None
        Pet.__init__(self, ctl.app.overlay, mon, anim)
        self.make_badge()
        self.blink()

    def make_nameplate(self):
        """야생에는 이름표를 안 붙인다. **표식이 이미 그 자리에 있다.**

        표식('꼬부기 Lv.5')이 도트 바로 위 같은 줄에 뜬다. 이름표까지
        붙이면 두 글자가 거의 통째로 포개져서 둘 다 못 읽었고, 볼에 넣으면
        표식만 숨고 이름표는 허공에 남았다 (hide_wild_sprite).
        """
        return

    def badge_text(self):
        """표식의 글. **'야생' 이라고 적지 않는다** (1.10.4) - 빨간 바탕과 깜빡임이 이미 야생이라는
        뜻이고, 그 두 글자만큼 표식이 길어져 옆의 것을 가렸다. 색이 다른 개체는 별과 금빛 바탕."""
        info = self.mon.get("info", {})
        return "%s%s Lv.%s" % ("★ " if self.mon.get("shiny") else "",
                               info.get("species", "?"), info.get("level", "?"))

    def make_badge(self):
        bg = "#d6a828" if self.mon.get("shiny") else "#e24e4e"
        w = tk.Toplevel(self.ov.root)
        w.overrideredirect(True)
        w.configure(bg=bg)
        self.ball_mark = None
        if self.mon.get("dexCaught"):
            self.ball_mark = ball_mark(w, bg)          # 도감에 잡은 적 있는 종 (12/17 게시판) - 본가처럼 이름 앞에 볼
            self.ball_mark.pack(side="left", padx=(5, 0))
        tk.Label(w, text=self.badge_text(), bg=bg, fg="#ffffff", font=U.FONT_XS,
                 padx=6, pady=1).pack(side="left")
        PLAT.raise_above(w)
        self.badge_win = w
        self.place_badge()

    def place_badge(self):
        if not self.badge_win:
            return
        try:
            self.badge_win.update_idletasks()
            bw = self.badge_win.winfo_width()
            self.badge_win.geometry(
                "+%d+%d" % (int(self.x) + self.fw // 2 - bw // 2,
                            int(self.y) - self.badge_win.winfo_height() - 3))
        except Exception:
            pass

    def blink(self):
        """야생이라는 걸 알아채기 쉽게 표식을 깜빡인다."""
        if not self.badge_win:
            return
        try:
            self.badge_on = not self.badge_on
            self.badge_win.attributes("-alpha", 1.0 if self.badge_on else 0.45)
        except Exception:
            return
        self._blink = self.ov.root.after(BADGE_BLINK, self.blink)

    def place(self):
        Pet.place(self)
        self.place_badge()

    def tip_text(self):
        info = self.mon.get("info", {})
        t = "야생의 %s  Lv.%s" % (info.get("species", "?"), info.get("level", "?"))
        types = " / ".join(info.get("types", []))
        if types:
            t += "\n" + types
        if self.mon.get("dexCaught"):
            t += "\n도감: 잡은 적 있음"                    # 12/17 게시판 - 표식의 볼과 같은 뜻
        if self.mon.get("shiny"):
            t = "★ 색이 다른 개체!\n" + t
        return (t + "\n\n왼쪽 클릭 = 배틀"
                "\n오른쪽 클릭 = 볼 고르기"
                "\n두 번 클릭 = 바로 던지기")

    def can_drag(self):
        """야생은 들어서 옮기지 못한다 (1.9.1).

        풀숲에서 돋은 자리에 있어야 하고, 왼쪽 클릭이 배틀이라 끌다가 놓는
        순간 싸움이 걸리면 어리둥절하다.
        """
        return False

    def on_press(self, e):
        Pet.on_press(self, e)
        self._down = (e.x_root, e.y_root) if e is not None else None

    def on_release(self, e):
        d = getattr(self, "_down", None)
        # e 가 없으면 맥이 '뗐다' 를 못 받아서 app._unstick 이 대신 풀어 주는
        # 것이다. 사람이 누른 것이 아니므로 배틀을 걸지 않는다.
        moved = e is None or (bool(d) and (abs(e.x_root - d[0]) > 4
                                           or abs(e.y_root - d[1]) > 4))
        Pet.on_release(self, e)
        if moved:
            return
        # **두 번 클릭의 두 번째 '뗌' 은 따로 치지 않는다** (게시판 #222). 두 번 클릭은 on_double 이 이미
        # 볼을 던졌다. 이 뗌을 왼쪽 클릭으로 읽으면, 멈춰 있을 때(잡기 모드) '바로 다시 싸우기' 가 예약돼서
        # 볼이 날아가는 사이에 '끝까지 싸우기' 로 바뀌고 놓친 뒤에 그대로 쓰러뜨렸다.
        if time.time() - getattr(self, "_double_at", 0.0) < max(0.5, _double_ms() / 1000.0):
            return
        battle = self.ctl.app.battle
        if battle:
            # 잡기 모드로 멈춰 있으면 왼쪽 클릭 = 바로 다시 싸우기. 두 번 클릭(바로
            # 던지기)의 첫 클릭일 수 있으니 배틀 열기와 같이 조금 기다린다.
            if getattr(battle, "holding", False):
                self._cancel_battle_job()
                self._battle_job = self.ctl.app.root.after(_double_ms(), self._fight_on)
            return
        # **바로 배틀을 열면 두 번 클릭이 죽는다.** 첫 클릭이 배틀을
        # 시작하면서 throwing 을 잠그는데, 두 번째 클릭은 그때 도착해서
        # "이미 뭔가 하는 중" 으로 걸러진다. 아무 일도 안 일어나고
        # 배틀만 시작된 것처럼 보인다.
        # 두 번째 클릭이 올 만큼만 기다렸다가 연다.
        self._cancel_battle_job()
        self._battle_job = self.ctl.app.root.after(_double_ms(), self._go_battle)

    def _cancel_battle_job(self):
        job = getattr(self, "_battle_job", None)
        if job:
            try:
                self.ctl.app.root.after_cancel(job)
            except Exception:                               # noqa: BLE001
                pass
        self._battle_job = None

    def _fight_on(self):
        self._battle_job = None
        battle = self.ctl.app.battle
        if battle and getattr(battle, "holding", False):
            battle.fight_on()

    def _go_battle(self):
        self._battle_job = None
        if not self.ctl.app.battle:
            self.ctl.start_battle()

    def on_menu(self, e):
        # **왼쪽 클릭이 예약해 둔 배틀 열기를 먼저 취소한다** (1.10.4). 안 그러면 볼 메뉴가 떠 있는
        # 밑에서 배틀이 시작되고, 메뉴에서 고른 볼은 배틀 밖의 길로 나간다 (throw_ball 을 보라).
        self._cancel_battle_job()
        # 배틀 중이면 배틀 쪽으로 넘긴다 (체력이 깎여 있어 잘 잡힌다).
        # 이벤트를 같이 넘겨야 거기서도 볼 고르는 메뉴가 뜬다.
        if self.ctl.app.battle:
            return self.ctl.app.battle.throw_ball(e)
        self.ctl.ball_menu(e)

    def on_double(self, e):
        # 두 번 누르면 곧바로 마지막에 쓴 볼로 던진다. 한 마리씩 잡을 때
        # 메뉴를 매번 여는 건 번거롭다.
        # 첫 클릭이 예약해 둔 배틀 열기를 먼저 취소한다.
        self._double_at = time.time()                     # 이어서 오는 '뗌' 은 왼쪽 클릭이 아니다 (on_release)
        self._cancel_battle_job()
        if self.ctl.app.battle:
            return self.ctl.app.battle.throw_ball()
        self.ctl.throw_ball()

    def destroy(self):
        self._cancel_battle_job()
        if self._blink:
            try:
                self.ov.root.after_cancel(self._blink)
            except Exception:
                pass
        if self.badge_win:
            try:
                self.badge_win.destroy()
            except Exception:
                pass
            self.badge_win = None
        Pet.destroy(self)


def _double_ms():
    """이 PC 에서 두 번 클릭으로 치는 간격(ms).

    사람마다 다르게 맞춰 쓴다. 우리가 임의로 정하면 느리게 누르는 사람은
    두 번 클릭이 안 먹고, 빠르게 누르는 사람은 배틀이 늦게 열린다.
    """
    return PLAT.double_click_ms()


class BallThrow(object):
    """볼이 날아가서 흔들리는 연출. 결과는 서버가 이미 정해서 넘겨준다."""

    def __init__(self, ctl, start, target, shakes, caught, on_done,
                 ball="POKEBALL"):
        self.ctl = ctl
        ov = ctl.app.overlay
        key = ov.key
        hexkey = "#%02x%02x%02x" % key
        # 던진 볼에 따라 그림이 달라진다. 스무 가지를 던지는데 전부 같은
        # 빨간 볼이면 뭘 던졌는지 알 수가 없다.
        self.win = tk.Toplevel(ov.root)
        self.win.overrideredirect(True)
        bg = PLAT.transparent_window(self.win, hexkey)
        self.view = PLAT.SpriteView(self.win, bg, 26, 26)
        self.label = self.view.widget
        # 가방·상점에 뜨는 공식 그림을 그대로 쓴다. 아직 안 받아 뒀으면
        # (그림은 볼을 처음 보는 순간 뒤에서 받아 둔다) 직접 그린 볼로
        # 넘어간다 - 던지는 순간에 서버를 기다리면 화면이 얼어붙는다.
        sprite = item_icons.pil(ball)
        if sprite is not None:
            shake, open_img = effects.sprite_ball_frames(sprite, 26, key)
        else:
            shake = effects.ball_shake_frames(26, key, ball)
            open_img = effects.ball_image(26, key, open_top=True, ball=ball)
        self.shake_frames = self.view.frames(shake, key)
        self.open_photo = self.view.frames([open_img], key)[0]
        # 반짝임은 볼보다 크다(52px). show() 가 창 크기를 알아서 맞춘다.
        self.sparkles = self.view.frames(effects.sparkle_frames(52, 6, key), key)
        self.view.show(self.shake_frames[0])
        PLAT.raise_above(self.win)

        self.sx, self.sy = start
        self.tx, self.ty = target
        self.shakes = shakes
        self.caught = caught
        self.on_done = on_done
        self.step = 0
        self.jobs = []
        self.fly()

    def _after(self, ms, fn):
        self.jobs.append(self.ctl.app.root.after(ms, fn))

    def move(self, x, y):
        try:
            self.win.geometry("+%d+%d" % (int(x) - 13, int(y) - 13))
        except Exception:
            pass

    def fly(self):
        """포물선을 그리며 날아간다."""
        n = 16
        if self.step > n:
            return self.shake(0)
        t = self.step / float(n)
        x = self.sx + (self.tx - self.sx) * t
        y = self.sy + (self.ty - self.sy) * t - 70 * (t - t * t) * 4
        self.move(x, y)
        self.view.show(self.shake_frames[self.step % len(self.shake_frames)])
        self.step += 1
        self._after(22, self.fly)

    def shake(self, i):
        """볼에 들어간 뒤 흔들리는 구간. 흔들린 횟수가 곧 아까웠던 정도."""
        self.move(self.tx, self.ty)
        if i == 0:
            self.ctl.hide_wild_sprite()
        if i >= max(1, self.shakes) * len(self.shake_frames):
            return self.finish()
        self.view.show(self.shake_frames[i % len(self.shake_frames)])
        self._after(90, lambda: self.shake(i + 1))

    def finish(self):
        if self.caught:
            self.sparkle(0)
        else:
            self.view.show(self.open_photo)
            self._after(260, self.close)

    def sparkle(self, i):
        if i >= len(self.sparkles):
            return self.close()
        self.view.show(self.sparkles[i])
        self._after(70, lambda: self.sparkle(i + 1))

    def close(self):
        for j in self.jobs:
            try:
                self.ctl.app.root.after_cancel(j)
            except Exception:
                pass
        self.jobs = []
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.on_done:
            self.on_done()


class WildController(object):
    """야생 조우 전체를 맡는다."""

    def __init__(self, app):
        # 서버가 공개·던지기 응답에 실어 주는 볼 목록. 우클릭 메뉴가 이걸 쓴다.
        self.ball_options = []
        # 박스가 찼다는 말을 한 번만 하려고. 폴링마다 뜨면 성가시다.
        self._said_full = None
        self.app = app
        self.grass = None
        self.pet = None
        self.wild_id = None
        self.throwing = False
        self.auto_ball = None     # 잡힐 때까지 이어 던지는 볼 (2.1.1) - None 이면 이어 던지지 않는다
        self.auto_n = 0           # 이번에 이어 던진 수 (AUTO_MAX 에서 멈춘다)
        self._auto_job = None
        self.revealing = False    # 풀숲을 눌러 응답을 기다리는 중인가
        # 지금 야생이 어디서 왔나 - 'grass' · 'fish' (낚시, 2026-11-26). 낚인 야생은 풀숲 설정과 상관없이 보인다
        self.src = None
        self._hooking = None      # 낚인 야생의 도트를 받는 중인 번호 (show_hooked)
        self._fish_at = 0.0       # 낚인 야생을 띄우기 시작한 때
        self.hint = None
        self._job = None
        self._expire_job = None
        self._balls_fetched = set()
        # 숨바꼭질 (시즌 7, 2026-11-27) - 숨은 포켓몬(hide.Hider)은 풀숲 칸(self.grass)에 들어간다
        self._row = None           # 지금 야생의 서버 행 (숨바꼭질을 끄면 그 자리에 풀숲으로 바꿀 때)
        self._peeking = None       # 숨은 포켓몬의 도트를 받는 중인 번호
        self._hide_seen = False    # 숨은 포켓몬을 받아 봤다 (시즌 7 이 열렸다 - 설정 줄을 보인다)
        self._hide_jobs = {}       # 안내 예약 (처음 60초 · 그 뒤 2분 '?' · '숨겨진 특성!')
        self._leaping = None       # 찾아서 뛰어나오는 중인 Hider
        self._say = None           # '찾았다!' 글 창

    def set_ball_options(self, opts):
        """던질 수 있는 볼 목록을 받아 두고, 그림을 미리 받아 둔다.

        던지는 순간에는 이미 받아 둔 그림만 쓴다(item_icons.pil). 그때
        서버를 기다리면 그 사이 화면이 얼어붙기 때문이다. 그래서 볼 목록을
        처음 보는 이 자리에서 미리 받아 둔다 - 가방을 한 번도 안 열어 본
        사람도 던질 때는 공식 그림이 나오게.
        """
        if not opts:
            return
        self.ball_options = opts
        ids = [o.get("id") for o in opts if o.get("id")]
        want = [i for i in ids if i not in self._balls_fetched]
        if not want:
            return
        self._balls_fetched.update(want)
        run_async(self.app.root,
                  lambda: item_icons.prefetch(self.app.api, want),
                  lambda _r, _e: None)

    # ---------------- 켜짐/꺼짐 ----------------
    def enabled(self):
        """야생을 띄워도 되는가 (설정 '풀숲 띄우기').

        끈 사람은 바탕화면에서 포켓몬이 걸어다니는 것만 보려는 사람이다.
        그 사람에게 풀숲은 하던 일을 끊는 방해다. 그래서 화면에 안 띄우는
        데서 그치지 않고 **서버에 물어보지도 않는다** - 안 쓸 답을 받으려고
        90초마다 남의 서버를 두드릴 이유가 없다.
        """
        return bool(self.app.settings.get("showGrass", True))

    def _busy(self):
        """지금 야생을 걷어내면 안 되는 상황인가 (배틀 중).

        배틀 도중에 걷어내면 상대 도트만 사라지고 배틀은 계속 돈다.
        설정을 끄는 것은 급한 일이 아니니 배틀이 끝난 뒤에 반영한다.
        """
        b = self.app.battle
        return b is not None and not getattr(b, "closed", False)

    def _away(self):
        """친구 집에 놀러 가 있나 (1.11.0). 그동안 바탕화면은 친구 집이라 풀숲을 돋우지 않는다.

        놀러 갈 때 stop() 으로 끄지만, 그때 이미 물어보던 답이 늦게 오거나 설정에서 풀숲을 다시 켜면
        친구 집에 야생이 돋고 다시 예약까지 걸렸다. 돌아오면 visit 이 start() 를 부른다.
        """
        v = getattr(self.app, "visit", None)
        return bool(v is not None and getattr(v, "guest", False))

    def _focusing(self):
        """포켓몬과 집중하는 중인가. 그동안 풀숲은 안 뜬다 (사용자 결정 11/04) - 끝나면 focus_timer 가 start() 를 부른다.

        stop() 만으로는 모자란다: 배틀 · 놀러 가기가 끝날 때나 설정을 바꿀 때 check() 가 다시 불린다.
        """
        f = getattr(self.app, "focus", None)
        if f is not None and f.active():
            return True
        o = getattr(self.app, "olympics", None)          # 포스크탑 올림픽 중계 중에도 풀숲은 쉰다
        if o is not None and o.busy():
            return True
        r = getattr(self.app, "airraid", None)           # 공습을 막는 동안도 (2.3.0)
        return bool(r is not None and r.busy())

    def set_enabled(self, on):
        """설정이 바뀌었다. 지금 화면에 바로 반영한다.

        다음 폴링을 기다리게 하면 껐는데도 풀숲이 한참 남아 있고, 켰는데도
        한참 아무 일이 없다. 둘 다 고장으로 보인다.
        """
        if on:
            return self.check(force=False)
        if self._busy():
            return          # 배틀이 끝나면 desktop_battle 이 check() 를 부른다
        self.stop_polling()
        if not self.has_fish():
            self.clear()    # 낚인 야생은 풀숲이 아니다 - 끈 사람에게도 남는다

    def stop_polling(self):
        """다음 확인 예약만 끈다 (화면은 그대로 둔다)."""
        if self._job:
            try:
                self.app.root.after_cancel(self._job)
            except Exception:                                # noqa: BLE001
                pass
            self._job = None

    # ---------------- 서버와 맞추기 ----------------
    def start(self):
        self._freeze_hide()
        # 낚시도 같이 다시 연다 (2026-11-26) - 풀숲을 끈 사람도 낚시는 한다. 멈춘 사이 낚인 야생은 카드로 되살린다
        fz = getattr(self.app, "fishing", None)
        if fz is not None:
            fz.resume()
        gd = getattr(self.app, "garden", None)          # 텃밭(화단)도 - 쉬는 사이 바뀐 단계는 카드로 맞춘다
        if gd is not None:
            gd.resume()
        if not self.enabled():
            return
        self.check(force=False)

    def stop(self):
        for j in (self._job, self._expire_job):
            if j:
                try:
                    self.app.root.after_cancel(j)
                except Exception:
                    pass
        self._job = self._expire_job = None
        self.clear()
        # 풀숲을 멈추는 곳(친구 집 · 집중 · 올림픽 · 투기장 · 공습 · 로그아웃 · 종료)에서는 연못 · 화단도 걷는다
        fz = getattr(self.app, "fishing", None)
        if fz is not None:
            fz.pause()
        gd = getattr(self.app, "garden", None)
        if gd is not None:
            gd.pause()

    def check(self, force=False):
        """서버에 지금 상태를 물어본다.

        force 는 사용자가 '풀숲 찾아보기' 를 직접 눌렀다는 뜻이다.
        직접 눌렀는데 아무 일도 안 일어나면 고장으로 보이므로,
        그때는 얼마나 기다려야 하는지 알려준다.
        """
        if not self.app.api or self._away() or self._focusing():
            return
        if not self.enabled():
            # 껐다. 여기서 예약을 다시 걸지 않는 것이 중요하다 - 걸면
            # 꺼 놓은 채로도 90초마다 서버를 계속 두드린다.
            if not self._busy():
                if self.has_fish():
                    self._fish_check()
                else:
                    self.clear()
            if force:
                self.app.notify("풀숲을 껐습니다. 설정에서 다시 켤 수 있습니다.")
            return

        def done(r, err):
            if err:
                if getattr(err, "status", 0) == 401:
                    self.app.on_session_lost()
                    return
                if force:
                    self.app.notify("서버에 물어보지 못했습니다.")
                self.schedule(POLL_SAFETY)
                return
            self.apply(r, tell=force, asked=asked)
        asked = time.time()
        hide = self.can_hide()
        run_async(self.app.root, lambda: self._ask(force, hide), done)

    def _ask(self, force, hide):
        """GET /api/wild (작업 스레드). hide 면 '지금 숨은 포켓몬을 보여 줄 수 있다' (?hide=1, 숨바꼭질)."""
        api = self.app.api
        if not hide:
            return api.wild(force)
        try:
            return api.wild(force, hide=True)
        except TypeError:
            return api.wild(force)          # hide 를 모르는 api (검사의 가짜 api 들)

    def _say_wait(self, r):
        """아직 때가 아니면 얼마나 남았는지 알려준다."""
        left = r.get("nextInSeconds")
        if left is None:
            return self.app.notify("아직 풀숲이 돋지 않았습니다.")
        if left <= 0:
            return self.app.notify("곧 풀숲이 돋습니다.")
        if left < 60:
            when = "%d초" % left
        else:
            when = "%d분" % ((left + 59) // 60)
        self.app.notify("아직 풀숲이 돋지 않았습니다. %s 뒤에 다시 살펴보세요."
                        % when)

    def schedule(self, seconds):
        if self._job:
            try:
                self.app.root.after_cancel(self._job)
            except Exception:
                pass
        seconds = max(5, min(3600, int(seconds)))
        self._job = self.app.root.after(seconds * 1000, self.check)

    def apply(self, r, tell=False, asked=None):
        """서버가 알려준 상태대로 화면을 맞춘다.

        tell 이면 사용자가 직접 눌러서 온 응답이라 결과를 말로도 알려준다.
        asked 는 그 확인을 보낸 시각 - 낚기 전에 떠난 답이 방금 낚은 야생을 지우지 않게 (2026-11-26).
        """
        self.app.balls = r.get("balls", self.app.balls)
        badge = getattr(self.app, "boost_badge", None)
        if badge is not None and "boosts" in r:
            badge.note(r["boosts"])                        # 스프레이 · 버닝 남은 시간 (2.1.3 · 2.5.9, 오른쪽 아래 띠)
        if self._away() or self._focusing():
            return              # 집중 전에 보낸 확인의 답이 늦게 와도 풀숲을 돋우지 않는다 (독립 검토 #5)
        # 물어본 뒤 답이 오는 사이에 껐을 수 있다. 볼 개수만 챙기고
        # 화면은 건드리지 않는다.
        if not self.enabled():
            if not self._busy() and not self.has_fish():
                self.clear()
            return
        # 자리가 없어서 안 돋는 것이면 알려준다. 안 그러면 어느 날부터
        # 풀숲이 영영 안 돋는 고장으로만 보인다.
        full = r.get("boxFull")
        if full and full.get("message") != self._said_full:
            self._said_full = full.get("message")
            self.app.notify(full["message"])
        elif not full:
            self._said_full = None
        w = r.get("wild")
        if not w and self.has_fish() and asked is not None and asked < self._fish_at:
            # 낚기 전에 떠난 풀숲 확인의 답이다 - 방금 낚은 야생을 지우지 않고 곧 다시 본다
            self.schedule(10)
            return
        if not w:
            self.clear()
            if tell:
                self._say_wait(r)
            self.schedule(r.get("nextInSeconds") or POLL_SAFETY)
            return

        if w["id"] != self.wild_id:
            self.clear()
            self.wild_id = w["id"]
        self.src = w.get("src") or "grass"
        self._row = w

        if w["state"] == "grass":
            if self.src == "hide":
                self._hide_seen = True
            if not self.grass and self._peeking != w["id"]:
                if self.src == "hide" and (w.get("peek") or {}).get("num") and self.hide_on() and HIDE.kinds():
                    # 숨은 포켓몬 - 알림 없이 (설계 '알림 없이 발견하는 재미'). 도트를 먼저 받고 숨긴다
                    self._start_hide(w)
                else:
                    self.grass = GrassPatch(self, w)
                    chime.ring(self.app, "grass", w["id"])
                    self.app.notify("풀숲이 흔들리고 있습니다. 눌러보세요!")
        elif w.get("pokemon") and not self.pet and self._hooking != w["id"]:
            # 낚인 야생(src 'fish')은 연못 옆에 (2026-11-26). 다시 켠 앱이 풀숲 폴링으로 먼저 알 때
            self.show_wild(w["pokemon"], at=self._fish_spot() if self.src == "fish" else None)
        self.set_ball_options(r.get("ballOptions"))

        self.arm_expiry(w.get("expiresAt"), w.get("expiresIn"))
        self.schedule(POLL_SAFETY)

    def arm_expiry(self, expires_at, expires_in=None):
        """서버가 정한 만료 시각에 맞춰 스스로 정리한다.

        **서버가 센 남은 초(expires_in)를 먼저 쓴다** (2.2.1, 게시판 #472 나리나리). expiresAt 에서 이 컴퓨터의 시계를
        빼면, PC 시계가 1분만 빨라도(야생은 60초) 남은 시간이 0 아래가 되어 풀숲이 돋자마자 1초 만에 사라졌다.
        옛 서버(남은 초를 안 줌)면 예전처럼 시각으로 센다."""
        if self._expire_job:
            try:
                self.app.root.after_cancel(self._expire_job)
            except Exception:
                pass
            self._expire_job = None
        if expires_in is not None:
            try:
                left = float(expires_in)
            except (TypeError, ValueError):
                left = None
        else:
            left = None
        if left is None:
            if not expires_at:
                return
            import datetime
            try:
                dt = datetime.datetime.fromisoformat(expires_at)
            except ValueError:
                return
            left = (dt - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        self._expire_job = self.app.root.after(
            int(max(1.0, left + 1) * 1000), self.on_expired)

    def on_expired(self):
        # 싸우는 중이면 만료시키지 않는다.
        #
        # 배틀을 시작하면 서버가 야생의 시간을 넉넉히 늘려 준다
        # (battle_routes.py 의 start). 그런데 이 타이머는 배틀 전에
        # 받아 둔 짧은 시각으로 이미 걸려 있어서, 그대로 두면 싸우는
        # 도중에 터진다. 그러면 상대 도트만 사라지고 배틀은 계속 돌아서
        # "도망갔다는데 계속 싸운다" 가 된다. 게다가 wild_flee 까지
        # 불러서 서버의 야생을 지워 버린다.
        b = self.app.battle
        if b is not None and not getattr(b, "closed", False):
            # 배틀이 끝나면 그쪽에서 다시 맞춰 준다. 그때까지만 미뤄 둔다.
            self._expire_job = self.app.root.after(15000, self.on_expired)
            return
        if self.wild_id and not self.throwing:
            was_wild = self.pet is not None
            wid = self.wild_id
            g = self.grass
            hid = getattr(g, "is_hider", False) and not was_wild
            gx = g.center()[0] if hid else None
            self.clear()
            self.app.notify("야생 포켓몬이 도망가 버렸습니다..." if was_wild
                            else ("숨어 있던 포켓몬이 어디론가 가 버렸습니다." if hid else "풀숲이 잠잠해졌습니다."))
            if hid:
                self._hide_bubble(HIDE.HINT_MISS, HIDE.HINT_BIT_MISS, at_x=gx)    # 처음 놓쳤을 때만
            run_async(self.app.root, lambda: self.app.api.wild_flee(wid),
                      lambda r, e: self.check())
        else:
            self.check()

    # ---------------- 잡힐 때까지 계속 던지기 (2.1.1, 게시판 #425 레드 36세) ----------------
    # 볼 메뉴 맨 위 줄로 켜고 끈다 (설정 autoThrow). 켜 두면 볼을 던졌을 때(메뉴 · 두 번 클릭) 같은 볼로 잡힐 때까지
    # 이어 던진다. 여기는 배틀 밖 야생이다 - 배틀 중(멈춘 동안)은 desktop_battle 이 같은 설정으로 한다 (2.1.3). 서버는 여느 던지기와 같다
    # (한 번에 하나씩, 놓치면 throws+1 - 타이머볼 배율도 그대로). 멈추는 때: 잡힘 · 오류 · 그 볼이 떨어짐 ·
    # 야생이 사라짐(clear) · 배틀 시작 · 메뉴를 다시 엶 · 설정을 끔 · AUTO_MAX 번. 마스터볼은 이어 던지지 않는다.
    AUTO_GAP_MS = 350

    @property
    def AUTO_MAX(self):
        """한 번 이어 던지기의 최대 개수 - 볼 메뉴 '최대 N개까지' 로 고른다 (2.2.1, 게시판 #460). 기본 30."""
        return ball_menu.auto_max(getattr(self.app, "settings", None))

    def cycle_auto_max(self):
        """볼 메뉴 '최대 N개까지' 줄: 5 -> 10 -> 20 -> 30 -> 5. 배틀 중 메뉴도 이것을 부른다."""
        n = ball_menu.next_auto_max(self.AUTO_MAX)
        self.app.settings["autoThrowMax"] = n
        config.save_settings(self.app.settings)
        self.app.notify("잡힐 때까지 계속 던지기: 한 번에 최대 %d개까지 던집니다." % n)

    def auto_on(self):
        return bool((getattr(self.app, "settings", None) or {}).get("autoThrow"))

    def toggle_auto(self):
        on = not self.auto_on()
        self.app.settings["autoThrow"] = on
        config.save_settings(self.app.settings)
        if not on:
            self.stop_auto()
        self.app.notify("볼을 던지면 잡힐 때까지 같은 볼로 계속 던집니다." if on
                        else "잡힐 때까지 계속 던지기를 껐습니다.")

    def stop_auto(self):
        self.auto_ball = None
        job = getattr(self, "_auto_job", None)
        self._auto_job = None
        if job is not None:
            try:
                self.app.root.after_cancel(job)
            except Exception:                               # noqa: BLE001
                pass

    def _ball_left(self, ball):
        """그 볼이 몇 개 남았나 (몬스터볼은 app.balls, 나머지는 서버가 준 볼 목록)."""
        if ball == "POKEBALL":
            return int(self.app.balls or 0)
        for o in getattr(self, "ball_options", None) or ():
            if o.get("id") == ball:
                return int(o.get("count") or 0)
        return 0

    def _auto_more(self):
        """놓친 뒤: 이어 던질까. 이어 던지면 몇 번째인지 글을 돌려준다 (안 던지면 None)."""
        ball = getattr(self, "auto_ball", None)
        if not ball:
            return None
        why = None
        if not self.auto_on():
            why = ""                                        # 그사이 설정에서 껐다 (설정 초기화 등)
        elif self._ball_left(ball) <= 0:
            why = "볼이 떨어져 계속 던지기를 멈췄습니다."
        elif getattr(self, "auto_n", 0) + 1 >= self.AUTO_MAX:
            why = "%d번 던져 계속 던지기를 멈췄습니다." % self.AUTO_MAX
        elif not self.pet or not self.wild_id or self.app.battle:
            why = ""
        if why is not None:
            self.stop_auto()
            return why or None
        self._auto_job = self.app.root.after(self.AUTO_GAP_MS, self._auto_next)
        return "계속 던지는 중 (%d번째) · 멈추려면 오른쪽 클릭" % (self.auto_n + 2)

    def _auto_next(self):
        self._auto_job = None
        ball = getattr(self, "auto_ball", None)
        if not ball or not self.auto_on() or self.throwing or not self.pet or not self.wild_id or self.app.battle:
            return self.stop_auto()
        self.auto_n += 1
        self.throw_ball(ball, _auto=True)

    # ---------------- 화면 ----------------
    def clear(self):
        self.stop_auto()
        self.hide_hint()
        # 만료 타이머도 같이 끈다. 안 끄면 이미 사라진 야생을 두고
        # 나중에 한 번 더 깨어나 쓸데없이 서버를 부른다.
        self.arm_expiry(None)
        self._hide_cancel()
        if self._leaping is not None:
            self._leaping.destroy()             # 뛰어나오는 도중 (stop - 집중 · 놀러 가기 …)
            self._leaping = None
        self._say_close()
        self._peeking = None                    # 받는 중이던 도트의 답은 버린다 (done 이 번호로도 거른다)
        self._row = None
        if self.grass:
            self.grass.destroy()
            self.grass = None
        if self.pet:
            self.pet.destroy()
            self.pet = None
        self.wild_id = None
        self.src = None
        self._hooking = None
        # 야생이 사라졌으면 '보내는 중' 표시도 풀어야 한다.
        # 안 그러면 다음 풀숲을 눌러도 반응하지 않는다.
        self.revealing = False
        # 야생 때문에 미뤄 둔 낚시 입질이 있으면 곧 다시 보게 한다 (낚시 - 시즌 7)
        fz = getattr(self.app, "fishing", None)
        if fz is not None:
            try:
                fz.nudge()
            except Exception:                               # noqa: BLE001
                pass

    def hide_wild_sprite(self):
        """볼에 들어간 순간 포켓몬을 감춘다."""
        if self.pet:
            try:
                self.pet.win.withdraw()
                if self.pet.badge_win:
                    self.pet.badge_win.withdraw()
            except Exception:
                pass

    def show_wild_sprite(self):
        if self.pet:
            try:
                PLAT.show_again(self.pet.win)
                if self.pet.badge_win:
                    PLAT.show_again(self.pet.badge_win)
            except Exception:
                pass
            # 다시 보인 창은 '항상 위' 무리의 맨 위에 놓인다. 배틀 중이면
            # 체력바 층을 그 위로 올려야 대미지 글자가 도트 뒤로 안 숨는다.
            # (체력바 틱은 더 이상 순서를 올리지 않는다 - 메뉴 위로 체력바가
            # 올라오던 원인이라 뺐다. 창이 다시 보이는 여기서 맞춘다.)
            b = getattr(self.app, "battle", None)
            layer = getattr(b, "layer", None) if b else None
            if layer:
                try:
                    layer.raise_above()
                except Exception:                           # noqa: BLE001
                    pass

    def show_hint(self, near, text):
        self.hide_hint()
        try:
            w = tk.Toplevel(self.app.root)
            w.overrideredirect(True)
            w.configure(bg=U.TIP_BG)
            tk.Label(w, text=text, bg=U.TIP_BG, fg=U.GOOD,
                     font=U.FONT_TIP, justify="center",
                     padx=7, pady=3).pack()
            w.update_idletasks()
            at = getattr(near, "tip_at", None)          # 숨은 포켓몬은 보이는 칸 바깥 화면 쪽으로
            if at is not None:
                x, y = at(w.winfo_width(), w.winfo_height())
            else:
                x, y = near.x + near.fw // 2 - w.winfo_width() // 2, near.y - w.winfo_height() - 4
            w.geometry("+%d+%d" % (x, y))
            PLAT.raise_above(w)
            self.hint = w
        except Exception:
            self.hint = None

    def hide_hint(self):
        if self.hint:
            try:
                self.hint.destroy()
            except Exception:
                pass
            self.hint = None

    def show_wild(self, mon, at=None):
        """야생 도트를 세운다. at 은 발 자리 (x, y) - 낚인 야생은 연못 옆 (없으면 풀숲 자리 · 아무 데나)."""
        ov = self.app.overlay
        s = ov.settings
        # 걷는 도트를 먼저 쓴다. 내 포켓몬은 걸어다니는데 야생만 옛날
        # 배틀 도트로 서 있으면 둘이 다른 게임에서 온 것처럼 보인다.
        # (ov.make 가 하는 것과 같은 순서다)
        anim = None
        sheet, meta = (ov.walks.get(walk_cache.key(mon.get("num"), mon.get("shiny")))
                       or ov.walks.get(mon.get("num")) or (None, None))
        if sheet and meta:
            try:
                anim = pet_size.walk(s, sheet, meta, mon)        # 내 포켓몬과 같은 크기 규칙 (2.6.4, #1144)
            except Exception:                              # noqa: BLE001
                anim = None
        if anim is None:
            # 걷는 도트가 없는 종(43마리)은 배틀 도트로 대신한다.
            path = ov.path_for(mon)
            if not path:
                path = (sprite_cache.find_local(mon.get("num"),
                                                mon.get("shiny"))
                        or sprite_cache.find_local(mon.get("num"), False))
            if not path:
                return
            try:
                anim = pet_size.battle_walker(s, path, mon)
            except Exception:                              # noqa: BLE001
                return
        if self.grass:
            gx, gy = self.grass.x, self.grass.y
            self.grass.destroy()
            self.grass = None
        else:
            gx = gy = None
        # 어떤 경로로 들어오든 야생은 한 마리만 있어야 한다.
        # 그냥 덮어쓰면 옛 창이 주인 없이 화면에 남는다.
        if self.pet:
            try:
                self.pet.destroy()
            except Exception:                              # noqa: BLE001
                pass
            self.pet = None
        self.pet = WildPet(self, mon, anim)
        if at is not None:
            self.pet.x = at[0] - self.pet.fw / 2.0
            self.pet.y = at[1] - self.pet.fh
            self.pet.clamp()
            self.pet.place()
        elif gx is not None:
            self.pet.x, self.pet.y = gx, gy
            self.pet.clamp()
            self.pet.place()
        info = mon.get("info", {})
        msg = "야생의 %s (Lv.%s) 이(가) 나타났다!" % (info.get("species"),
                                             info.get("level"))
        if mon.get("shiny"):
            msg = "★ " + msg + " 색이 다르다!"
            self.sparkle()
        self.app.notify(msg)

    # ---------------- 숨바꼭질 (시즌 7, 2026-11-27) ----------------
    HIDE_PEEK_MS = 60000       # 처음 숨은 포켓몬이 나오고 이만큼 뒤 '어디선가 누가 훔쳐보고 있어…'
    HIDE_Q_MS = 120000         # 그 뒤로는 이만큼 뒤 선두 포켓몬의 '?' (이벤트 화면을 끈 사람은 없음)
    HIDE_BUBBLE_MS = 7000

    def hide_on(self):
        """숨바꼭질 설정이 켜져 있나 (풀숲 보이기도 켜져 있어야 - config.hide_seek)."""
        return config.hide_seek(self.app.settings)

    def hide_open(self):
        """설정 · 트레이에 '숨바꼭질' 줄을 보일 때. 앱은 시즌을 따로 모른다 - 숨바꼭질은 낚시 · 텃밭과 같은 시즌 7 에
        열리므로 (서버 HIDE_FROM = FISH_FROM = GARDEN_FROM = 7) 그 둘이 열렸거나, 숨은 포켓몬을 받아 봤으면 연다.
        이 OS 가 숨길 수 없으면(겹침 순서를 못 건다) 줄도 없다."""
        if not HIDE.kinds():
            return False
        if self._hide_seen:
            return True
        return any(getattr(getattr(self.app, n, None), "open", False) for n in ("fishing", "garden"))

    def can_hide(self):
        """지금 숨은 포켓몬을 **보여 줄 수 있나** - 그때만 서버에 hide=1 을 보낸다 (그래야 끄는 쪽이 이득이 아니다).
        설정 켬 · 놀러 가 있지 않음 · 집중/올림픽/공습 아님 · 긴급 숨기기 아님 · 전체 화면/발표 중 아님 · 이 OS 가 숨길 수 있음."""
        if not self.hide_on() or self._away() or self._focusing():
            return False
        if getattr(self.app, "overlay", None) is None or not HIDE.kinds():
            return False
        try:
            from . import stealth
            if stealth.active():
                return False
        except Exception:                                   # noqa: BLE001
            pass
        try:
            if HIDE.plat("fullscreen_busy", lambda: False)():
                return False
        except Exception:                                   # noqa: BLE001
            pass
        return True

    def _freeze_hide(self):
        """'숨바꼭질' 의 처음 값은 처음 켤 때의 '풀숲 보이기 · 이벤트 화면' 을 따른다 (둘 다 켜져 있으면 켬). 그 값으로 굳힌다."""
        s = self.app.settings
        if s.get("hideSeek") is None:
            s["hideSeek"] = config.hide_pref(s)
            try:
                config.save_settings(s)
            except Exception:                               # noqa: BLE001
                pass

    def set_hide(self, on):
        """설정이 바뀌었다 (저장은 부르는 쪽이 했다). 끄면 떠 있는 숨은 포켓몬을 그 서버 행의 풀숲으로 바꾼다 -
        야생은 그대로 있고 숨지만 않는다. 켜면 다음 확인부터 hide=1 을 보낸다."""
        g = self.grass
        if on or not getattr(g, "is_hider", False) or self._row is None:
            return
        row = self._row
        self._hide_cancel()
        self.hide_hint()
        g.destroy()
        self.grass = None
        if self.enabled() and not self._away() and not self._focusing():
            self.grass = GrassPatch(self, row)

    def _start_hide(self, w):
        """숨은 포켓몬 행이 왔다 - 종(peek)의 걷는 도트 · 배틀 도트를 작업 스레드에서 받고, 받으면 숨긴다.
        못 받았거나 숨을 자리가 없으면 그 자리에 풀숲처럼 (설계 '앱은 도트를 먼저 받고 보여 준다')."""
        wid = w["id"]
        num = int((w.get("peek") or {}).get("num") or 0)
        self._peeking = wid
        api = self.app.api

        def work():
            out = {}
            try:
                out["walk"] = walk_cache.ensure(api, num, shiny=False)
            except Exception:                               # noqa: BLE001
                out["walk"] = (None, None)
            try:
                out["path"] = sprite_cache.ensure(api, num, False)
            except Exception:                               # noqa: BLE001
                out["path"] = None
            return out

        def done(res, err):
            if self._peeking == wid:
                self._peeking = None
            if (self.wild_id != wid or self.grass is not None or self.pet is not None or self.revealing
                    or self._away() or self._focusing() or not self.enabled()):
                return                              # 받는 사이에 치웠다 · 다른 야생 · 놀러 갔다 · 껐다
            # 긴급 숨기기 중에는 겹침 순서를 걸 수 없다 (숨긴 창) - 풀숲으로 바꾸지 말고 풀릴 때까지 1초마다 기다린다
            # (실제 앱 시험 11/27: 숨긴 사이에 온 숨은 포켓몬이 풀숲이 되어 버렸다)
            try:
                from . import stealth
                hidden = stealth.active()
            except Exception:                               # noqa: BLE001
                hidden = False
            if hidden:
                self._peeking = wid
                try:
                    self.app.root.after(1000, lambda: done(res, err))
                except Exception:                           # noqa: BLE001
                    self._peeking = None
                return
            res = res or {}
            body = None
            if err is None:
                body = HIDE.load_look(self.app.overlay, num, res.get("walk"), res.get("path"))
            hider = None
            if body is not None and self.hide_on():
                try:
                    hider = HIDE.Hider.make(self, w, body)
                except Exception as e:                      # noqa: BLE001
                    config.log("숨은 포켓몬을 못 띄웠습니다: %s" % e)
                    hider = None
            if hider is None:
                self.grass = GrassPatch(self, w)
                chime.ring(self.app, "grass", wid)
                return
            self.grass = hider
            if not self._hints() & HIDE.HINT_BIT_PEEK:
                self._hide_after("hint", self.HIDE_PEEK_MS,
                                 lambda: self._hide_bubble(HIDE.HINT_PEEK, HIDE.HINT_BIT_PEEK, near=hider))
            elif self.app.settings.get("eventPopups", True):
                self._hide_after("hint", self.HIDE_Q_MS, lambda: self._hide_bubble(HIDE.HINT_Q, 0, near=hider))
        run_async(self.app.root, work, done)

    def _found(self, g, mon):
        """숨은 포켓몬을 찾았다 - '찾았다!', 숨은 자리에서 활동 영역 가장자리로 뛰어 들어와 평소 야생이 된다."""
        self._hide_cancel()
        self.hide_hint()
        ov = self.app.overlay
        wid = self.wild_id
        self._say_close()
        try:
            self._say = HIDE.Say(self.app.root, HIDE.SAY_FOUND, g.tip_at)
        except Exception as e:                              # noqa: BLE001
            config.log("'찾았다!' 를 못 띄웠습니다: %s" % e)
        target = HIDE.edge_point(ov.area(), ov.settings["areaMargin"], g.sprite_rect(), g.bw, g.bh)
        self.grass = None
        self._leaping = g
        hidden = bool(mon.get("hiddenAbility") or (mon.get("info") or {}).get("hiddenAbility"))

        def land():
            if self._leaping is g:
                self._leaping = None
            if self.wild_id != wid or self.pet is not None:
                return
            self.show_wild(mon, at=target)
            pet = self.pet
            if pet is not None and hidden:
                self._hide_after("ability", 450, lambda: self._say_hidden(pet))
            self._hide_bubble(HIDE.HINT_FOUND, HIDE.HINT_BIT_FOUND)
        g.leap(target, land)

    def _say_hidden(self, pet):
        """숨겨진 특성이면 찾은 포켓몬 머리 위(표식 위)에 '숨겨진 특성!' (이로치 반짝임처럼 찾은 뒤에 보인다)."""
        if self.pet is not pet:
            return
        fn = getattr(self.app, "float_at", None)
        if fn is not None:
            try:
                fn(pet.x + pet.fw / 2.0, pet.y - 26, HIDE.SAY_HIDDEN, HIDE.GOLD, ms=2200)
            except Exception:                               # noqa: BLE001
                pass

    def _say_close(self):
        s, self._say = self._say, None
        if s is not None:
            s.close()

    def _hints(self):
        try:
            return int(self.app.settings.get("hideHints") or 0)
        except (TypeError, ValueError):
            return 0

    def _hide_bubble(self, text, bit, near=None, at_x=None):
        """선두 포켓몬이 숨은 쪽을 보며 말풍선 (낚시 · 텃밭 안내와 같은 방식). bit 이 있으면 한 번만 - 설정 hideHints 에
        **말풍선이 뜬 뒤에** 남긴다."""
        if bit and self._hints() & bit:
            return False
        ov = self.app.overlay
        pet = next(iter(ov.pets.values()), None) if ov is not None else None
        if pet is None:
            return False
        if near is not None:
            try:
                at_x = near.center()[0]
            except Exception:                               # noqa: BLE001
                pass
        if at_x is not None:
            try:
                pet.face_towards(at_x)
            except Exception:                               # noqa: BLE001
                pass
        try:
            from .visit import Bubble
            Bubble(self.app.root, pet, text, ms=self.HIDE_BUBBLE_MS)
        except Exception as e:                              # noqa: BLE001
            config.log("숨바꼭질 안내 말풍선 실패: %s" % e)
            return False
        if bit:
            s = self.app.settings
            s["hideHints"] = self._hints() | bit
            try:
                config.save_settings(s)
            except Exception:                               # noqa: BLE001
                pass
        return True

    def _hide_after(self, name, ms, fn):
        self._hide_cancel(name)

        def run():
            self._hide_jobs.pop(name, None)
            fn()
        self._hide_jobs[name] = self.app.root.after(max(1, int(ms)), run)

    def _hide_cancel(self, *names):
        for name in (names or tuple(self._hide_jobs)):
            job = self._hide_jobs.pop(name, None)
            if job is not None:
                try:
                    self.app.root.after_cancel(job)
                except Exception:                           # noqa: BLE001
                    pass

    # ---------------- 낚인 야생 (낚시, 2026-11-26) ----------------
    def has_fish(self):
        """지금 화면의 야생이 낚인 포켓몬인가 (띄우는 중 포함). 풀숲 설정을 끄거나 확인할 때 지우지 않는다."""
        return self.src == "fish" and self.wild_id is not None

    def _fish_spot(self):
        fz = getattr(self.app, "fishing", None)
        return fz.anchor() if fz is not None else None

    def _fish_check(self):
        """풀숲을 끈 사람의 낚인 야생이 아직 서버에 있는지 - 낚시 카드로 본다 (배틀이 끝난 뒤 등).
        GET /api/wild 는 부르지 않는다 - 거기서는 풀숲이 돋는다."""
        fz = getattr(self.app, "fishing", None)
        if fz is not None:
            fz.refresh()

    def show_hooked(self, r, anchor=None, then=None):
        """낚인 포켓몬을 연못 옆(anchor = 발 자리)에 띄운다. r 은 챔질 응답이나 hooked 카드 ({wild, ballOptions}).

        풀숲 야생과 같은 야생(src 'fish')이라 그 뒤로는 똑같다 - 배틀 · 볼 · 두 번 클릭 · 만료.
        **풀숲 설정(showGrass)과 상관없이 보인다** (enabled 를 안 본다). 도트는 풀숲을 누를 때(on_grass_click)처럼
        작업 스레드에서 먼저 받아 둔다. then(pet) 은 도트가 선 뒤 한 번 (못 세웠으면 None).
        띄우기 시작했으면(이미 떠 있어도) True.
        """
        w = (r or {}).get("wild") or {}
        mon = w.get("pokemon")
        wid = w.get("id")
        if not mon or wid is None or self._away() or self._focusing():
            return False
        self.set_ball_options((r or {}).get("ballOptions"))
        if self.wild_id == wid and self.src == "fish":
            # 챔질 응답과 카드가 둘 다 실어 온다 - 한 번만 띄운다
            if self.pet is not None:
                b = getattr(self.app, "battle", None)
                if (anchor is not None and getattr(self, "_fish_placed", None) != wid and not self.throwing
                        and (b is None or getattr(b, "closed", False))):
                    # 다시 켠 앱: 연못이 서기 전에 풀숲 폴링(apply)이 먼저 아무 데나 세웠다. 이제 연못을 아니
                    # 그 옆으로 옮긴다 - **한 번만** (90초 동기화 카드마다 끌어오지 않게). 배틀 · 던지는 중엔 안 건드린다
                    self.pet.x = anchor[0] - self.pet.fw / 2.0
                    self.pet.y = anchor[1] - self.pet.fh
                    self.pet.clamp()
                    self.pet.place()
                    self._fish_placed = wid
                if then is not None:
                    then(self.pet)
                return True
            if self._hooking == wid:
                return True                # 도트를 받는 중이다 - 그 답(done)이 띄운다
            # 번호만 있고 도트가 없다 (apply 때 그림이 아직 없어 show_wild 가 그냥 돌아갔다) - 아래로 내려가
            # 그림을 받아서 띄운다. 여기서 True 만 돌려주면 그 야생은 만료까지 안 보인다
        if self.wild_id is not None:
            self.clear()                   # 한 번에 야생 하나 (서버도 그렇게 지킨다)
        self.wild_id, self.src, self._hooking = wid, "fish", wid
        self._fish_at = time.time()
        expires_at, expires_in = w.get("expiresAt"), w.get("expiresIn")
        t0 = time.time()

        def done(res, err):
            if self._hooking == wid:
                self._hooking = None
            if self.wild_id != wid or self.src != "fish":
                return                     # 받는 사이에 치웠다 (stop · 다른 야생)
            res = res or {}
            path = res.get("_spritePath")
            if path:
                self.app.overlay.paths[(mon.get("num"), bool(mon.get("shiny")))] = path
            sheet, meta = res.get("_walk") or (None, None)
            if sheet and meta:
                self.app.overlay.walks[walk_cache.key(mon.get("num"), mon.get("shiny"))] = (sheet, meta)
            if self.pet is None:
                self.show_wild(mon, at=anchor)
                if anchor is not None:
                    self._fish_placed = wid        # 연못 옆에 섰다 - 같은 번호의 카드가 다시 와도 안 옮긴다
            left = expires_in
            if left is not None:
                try:
                    left = max(1.0, float(left) - (time.time() - t0))    # 받는 동안 지난 시간을 뺀다
                except (TypeError, ValueError):
                    left = None
            self.arm_expiry(expires_at, left)
            if then is not None:
                then(self.pet)

        def work():
            out = {}
            if mon.get("num"):
                out["_spritePath"] = sprite_cache.ensure(self.app.api, mon["num"], mon.get("shiny"))
                try:
                    out["_walk"] = walk_cache.ensure(self.app.api, mon["num"], shiny=bool(mon.get("shiny")))
                except Exception:                          # noqa: BLE001
                    out["_walk"] = (None, None)
            return out
        run_async(self.app.root, work, done)
        return True

    def sparkle(self):
        """색이 다른 개체가 나왔다 - 도트 둘레에서 별이 터진다 (1.12.1, shiny_fx)."""
        pet = self.pet
        if pet is None:
            return
        try:
            shiny_fx.play(self.app.root, self.app.overlay.area(), pet,
                          alive=lambda: self.pet is pet)
        except Exception as e:                             # noqa: BLE001
            config.log("이로치 반짝임을 못 띄웠습니다: %s" % e)

    # ---------------- 조작 ----------------
    def on_grass_click(self):
        # 이 요청은 비동기다. 응답이 오기 전까지 self.pet 은 그대로 비어 있어서,
        # 이 조건만으로는 연타를 막지 못한다. 실제로 다섯 번 누르면 야생이
        # 다섯 마리 생겼다. 보내는 중인지도 같이 본다.
        if not self.wild_id or self.pet or self.revealing:
            return
        wid = self.wild_id
        self.revealing = True
        self.hide_hint()

        def done(r, err):
            self.revealing = False
            if err:
                self.clear()
                self.check()
                return
            # 던질 볼 목록. 배율이 여기서 처음 정해진다.
            self.set_ball_options((r or {}).get("ballOptions"))
            w = (r or {}).get("wild") or {}
            mon = w.get("pokemon")
            if mon:
                path = (r or {}).get("_spritePath")
                if path:
                    self.app.overlay.paths[(mon.get("num"),
                                            bool(mon.get("shiny")))] = path
                sheet, meta = (r or {}).get("_walk") or (None, None)
                if sheet and meta:
                    self.app.overlay.walks[walk_cache.key(
                        mon.get("num"), mon.get("shiny"))] = (sheet, meta)
                g = self.grass
                if getattr(g, "is_hider", False):
                    self._found(g, mon)
                else:
                    self.show_wild(mon)
                self.arm_expiry(w.get("expiresAt"), w.get("expiresIn"))

        def work():
            r = self.app.api.wild_reveal(wid)
            mon = ((r or {}).get("wild") or {}).get("pokemon") or {}
            if mon.get("num"):
                r["_spritePath"] = sprite_cache.ensure(
                    self.app.api, mon["num"], mon.get("shiny"))
                # 걷는 도트도 같이 받는다. overlay.walks 는 내 목록으로만
                # 채워지기 때문에, 이걸 안 하면 야생만 옛날 배틀 도트로
                # 서 있게 된다.
                try:
                    r["_walk"] = walk_cache.ensure(self.app.api, mon["num"],
                                                   shiny=bool(mon.get("shiny")))
                except Exception:                          # noqa: BLE001
                    r["_walk"] = (None, None)
            return r
        run_async(self.app.root, work, done)

    def start_battle(self):
        """야생 포켓몬을 눌렀다. 배틀 창을 연다."""
        self.stop_auto()
        if self.throwing or not self.pet or not self.wild_id:
            return
        if self.app.battle:
            return self.app.battle.focus()
        wid = self.wild_id
        self.hide_hint()
        self.throwing = True               # 여는 동안 중복 클릭 방지

        def done(r, err):
            self.throwing = False
            if err:
                self.app.notify(getattr(err, "message", str(err)))
                self.check()
                return
            # 바탕화면에서 그대로 싸우므로 야생 도트는 그 자리에 그대로 둔다
            self.app.open_battle(r.get("battle"), r.get("intro"),
                                 r.get("ballOptions"))
        run_async(self.app.root, lambda: self.app.api.battle_start(wid), done)

    def ball_menu(self, e):
        """어떤 볼을 던질지 고른다.

        목록은 서버가 공개·던지기 응답에 실어 준 것을 그대로 쓴다.
        누를 때마다 서버를 왕복하면 야생은 60초짜리라 그 시간을 깎아먹고,
        서버가 자다 깨는 중이면 메뉴가 아예 안 뜬다.
        """
        if getattr(self, "auto_ball", None):
            # 이어 던지는 동안 오른쪽 클릭 = 멈추기. 볼이 날아가고 흔들리는 동안(throwing)이 대부분이라 아래의
            # 막기보다 먼저 본다 - 안 그러면 던지기 사이 0.35초에만 멈출 수 있었다 (2.1.1 검토)
            self.stop_auto()
            self.app.notify("계속 던지기를 멈췄습니다.")
            return
        if self.throwing or not self.pet or not self.wild_id:
            return
        opts = self.ball_options
        if not opts:
            return self.throw_ball()          # 목록이 아직이면 예전처럼
        self.hide_hint()
        ball_menu.popup(self.app.root, e, opts, self.throw_ball, auto=self.auto_on(), on_auto=self.toggle_auto,
                        limit=self.AUTO_MAX, on_limit=self.cycle_auto_max)

    def last_ball(self):
        """마지막에 쓴 볼. 없으면 몬스터볼."""
        want = (self.app.settings.get("lastBall") or "POKEBALL")
        if want == ball_menu.MASTER:
            want = "POKEBALL"        # 마스터볼은 메뉴에서 골라 확인할 때만 나간다 (2.5.8, #909 - 두 개 이상 가졌을 때)
        for o in self.ball_options or ():
            if o["id"] == want and o["count"] > 0:
                return want
        return "POKEBALL"

    def _thrown(self, r):
        """방금 던진 볼의 **id 문자열**. 서버가 실어 보낸 것을 먼저 믿는다.

        설정의 lastBall 은 야생에서 던질 때만 갱신된다. 배틀 중에 던지면
        어긋날 수 있어서, 서버가 알려준 값이 있으면 그쪽을 쓴다.

        **문자열로 올 때도 있고 {"id":..,"kr":..} 로 올 때도 있다.**
        서버가 한동안 두 형태를 다 내보냈다(응답 dict 에 "ball" 키가 두 번
        들어가 있었다). 그대로 넘기면 그림을 고르는 자리에서
        `unhashable type: 'dict'` 로 볼 연출이 통째로 터진다.
        서버를 고쳤어도 옛 서버에 붙는 클라이언트가 있으니 여기서 버틴다.
        """
        got = (r or {}).get("ball")
        if isinstance(got, dict):
            got = got.get("id")
        return got or self.last_ball()

    NO_BALL_GAP = 1.0                 # 광클해도 같은 '볼이 없습니다' 는 이 초 안에 한 번만 (글씨가 겹쳐 쌓이지 않게)

    def _no_ball(self, text):
        """볼이 없다고 야생 머리 위에 띄운다 (게시판 #711). 배틀 밖이라 앱의 층(app.float_at)을 잠깐 연다."""
        now = time.time()
        last = getattr(self, "_no_ball_said", None)
        if last and last[0] == text and now - last[1] < self.NO_BALL_GAP:
            return
        self._no_ball_said = (text, now)
        pet = self.pet
        float_at = getattr(self.app, "float_at", None)
        if pet is None or float_at is None:
            return
        try:
            float_at(pet.x + pet.fw / 2.0, pet.y - 6, text, "#ff8a8a", ms=1600)
        except Exception:                                   # noqa: BLE001
            pass

    def throw_ball(self, ball=None, _auto=False):
        # **배틀이 걸려 있으면 배틀 안에서 던진다** (1.10.4, 게시판 #174 '퀵볼로 잡으면 전투 중
        # 판정이 유지된다'). 볼 메뉴를 연 뒤에 배틀이 시작됐을 때, 메뉴에서 고른 볼이 이 길
        # (배틀 밖의 /wild/catch)로 나갔다 - 야생은 잡혔는데 서버의 배틀은 안 끝나서 내 포켓몬이
        # 계속 '배틀 중' 으로 남았고, 화면의 배틀은 사라진 상대와 싸우다 멈췄다.
        battle = self.app.battle
        if battle is not None and not getattr(battle, "closed", False):
            return battle._do_throw(ball)
        if self.throwing or not self.pet or not self.wild_id:
            return
        ball = ball or self.last_ball()
        if ball == "POKEBALL" and self.app.balls <= 0:
            self.stop_auto()
            self.app.notify("몬스터볼이 없습니다.")
            # notify 는 화면에 안 뜬다 - 두 번 클릭을 거듭해도 아무 일도 없어 보였다 (게시판 #711). 야생 머리 위에 띄운다
            other = any(int(o.get("count") or 0) > 0 and o.get("id") != "POKEBALL" for o in self.ball_options or ())
            self._no_ball("몬스터볼이 없습니다" + (" · 오른쪽 클릭으로 다른 볼" if other else ""))
            return
        if not _auto:                         # 사람이 던졌다: 켜져 있으면 이 볼로 이어 던지기를 시작한다
            self.stop_auto()
            self.auto_n = 0
            if self.auto_on() and ball != ball_menu.MASTER:
                self.auto_ball = ball
        self.throwing = True
        self.hide_hint()
        wid = self.wild_id
        # 어떤 볼을 썼는지 기억해 둔다. 게임 상태가 아니라 취향이라
        # 서버에 둘 이유가 없다.
        self.app.settings["lastBall"] = ball
        config.save_settings(self.app.settings)

        def done(r, err):
            if err:
                self.throwing = False
                self.stop_auto()
                self.app.notify(getattr(err, "message", str(err)))
                from .desktop_battle import ball_gone
                if ball_gone(err):
                    # '○○ 이(가) 없습니다.' (409) 도 화면에 (게시판 #711)
                    self._no_ball(natural(getattr(err, "message", "") or "볼이 없습니다").rstrip("."))
                self.check()
                return
            self.app.balls = r.get("balls", self.app.balls)
            self.set_ball_options(r.get("ballOptions"))
            self.app.refresh_tray()
            changed = getattr(self.app, "bag_changed", None)
            if changed is not None:
                changed()                     # 열어 둔 가방의 볼 개수도 (게시판 #711)
            self.play_throw(r)
        run_async(self.app.root,
                  lambda: self.app.api.wild_catch(wid, ball), done)

    def play_catch(self, r, on_done=None):
        """볼 던지는 연출만 재생한다. 결과 처리는 부르는 쪽에서.

        배틀 중에 던질 때도 이걸 쓴다.
        """
        pet = self.pet
        if not pet:
            if on_done:
                on_done()
            return
        x1, y1, x2, y2 = self.app.overlay.area()
        start = (x2 - 30, y2 - 10)
        target = (pet.x + pet.fw // 2, pet.y + pet.fh // 2)

        def after():
            if r.get("caught"):
                self.clear()
            else:
                self.show_wild_sprite()
            if on_done:
                on_done()
        BallThrow(self, start, target, r.get("shakes", 1),
                  bool(r.get("caught")), after, self._thrown(r))

    def play_throw(self, r):
        pet = self.pet
        if not pet:
            self.throwing = False
            return
        x1, y1, x2, y2 = self.app.overlay.area()
        start = (x2 - 30, y2 - 10)
        target = (pet.x + pet.fw // 2, pet.y + pet.fh // 2)

        # 볼이 떨어지는 자리 (야생 가운데 위). 잡았으면 여기에 '○○을 잡았다!' 를 띄운다 - 야생은 치우고 나서다.
        spot = (pet.x + pet.fw / 2.0, pet.y - 6)

        def after():
            self.throwing = False
            if r.get("caught"):
                self.stop_auto()
                self.clear()
                info = (r.get("pokemon") or {}).get("info", {})
                # 잡아도 경험치를 받는다 (1.8.1). 싸우지 않고 볼만 던졌으니 파티 맨
                # 앞의 포켓몬이 받는다 - 그 머리 위에 띄운다.
                from .desktop_battle import exp_news, play_evolutions
                msgs, evolves, main = exp_news(self.app, r.get("exp"))
                text = r.get("message") or "잡았다!"
                if msgs:
                    text += "  " + " ".join(msgs)
                self.app.notify(text)
                # **잡았다고 화면에 적는다** (1.13.2, 게시판 #266 레드 36세). notify 는 화면에 안 뜨고 볼은 0.4초
                # 반짝이고 사라져서, 잡혔는지 알 길이 없었다.
                kr = info.get("species")
                float_at = getattr(self.app, "float_at", None)
                if float_at is not None:
                    float_at(spot[0], spot[1], natural("%s을(를) 잡았다!" % kr) if kr else "잡았다!", "#ffd447",
                             ms=1500)
                got_tm = getattr(self.app, "got_tm", None)
                if r.get("tmDrop") and got_tm:
                    got_tm()                 # 가방 탭에 새 기술머신 점 (1.11.0)
                if main:
                    self.app.float_over_pet(main.get("id"), "+%d exp" % main["gained"])
                if evolves:
                    # 진화 연출이 끝나면 스스로 동기화를 부른다
                    self.app.root.after(900, lambda: play_evolutions(self.app, evolves))
                else:
                    self.app.request_sync()
                if self.app.box_window:
                    self.app.box_window.reload()
                changed = getattr(self.app, "bag_changed", None)
                if changed is not None:
                    changed()                # 주운 도구 · 기술머신 - 열어 둔 가방에도 (게시판 #711)
                self.check()
            else:
                self.show_wild_sprite()
                left = "  (남은 볼 %d개)" % self.app.balls
                more = self._auto_more()           # 잡힐 때까지 계속 던지기 (2.1.1)
                self.app.notify((r.get("message") or "놓쳤다!") + left + ("  · " + more if more else ""))
                if self.app.balls <= 0:
                    self.app.notify("몬스터볼이 다 떨어졌습니다.")

        BallThrow(self, start, target, r.get("shakes", 1),
                  bool(r.get("caught")), after, self._thrown(r))
