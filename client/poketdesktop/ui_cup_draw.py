# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 뽑기 연출 (시즌 9) - 볼 여섯 개를 하나씩 연다. 탭(ui_cup.CupPane)이 띄운다.

    볼이 승급한다 (몬스터 · 슈퍼 · 하이퍼 · 마스터볼) -> 세대 · 지방 -> 타입(하나씩) -> 실루엣 -> 공개      S 는 화면이 갈라지고 걸어 나온다

종족값이 낮은 것부터 열려서 가장 센 카드가 마지막이다 (서버가 그 차례로 준다). 누르면 다음 단계로, [모두 열기] 는 한 번에
끝낸다. 결과는 뽑는 순간 서버가 정해 두었고, 앱은 **다음에 열 카드 한 장만** 받는다 (run.next). 공개할 때 서버에 '몇 장까지
열었다' 고 적고, 그 답으로 다음 카드를 받는다 - 그래서 보다 꺼도 그 자리부터 이어진다.

여기에는 차례 · 서버 · 창만 있다. 그림은 cup_stage.py 가 장마다 한 장(PIL)으로 그리고, Screen 이 올린다: 맥은 CALayer
(fx_raster 의 길 - Tk 는 움직이는 큰 그림이 느리다), 나머지는 Tk 그림 항목. 그리는 데 오래 걸리는 PC 에서는 그림을 작게
그려 늘린다 (LEVELS) - 모든 장면이 시간의 함수라 느려도 길어지지는 않는다.
"""
import sys
import time
import tkinter as tk
from types import SimpleNamespace

from PIL import Image, ImageTk

from . import cup_stage as S
from . import fx_raster, sprite_cache, sprites
from . import ui_common as U
from .ui_common import run_async

W, H = S.W, S.H                          # 그림판 (논리 px)
FRAME_MS = 30
LEVELS = (1.0, 0.75, 0.55)               # 창 크기의 몇 배로 그리나
SLOW_MS = 42                             # 한 장에 이보다 걸리면 한 단계 작게
REST = 9.0                               # 다 연 뒤 이만큼 움직이고 멈춘다 (켜 두고 일하는 프로그램이다)
BG = "#0a0718"
REGION = {1: "관동", 2: "성도", 3: "호연", 4: "신오", 5: "하나", 6: "칼로스", 7: "알로라", 8: "가라르", 9: "팔데아"}
HISUI = range(899, 906)                  # 8세대지만 히스이에서 처음 나온 종


# ---------------------------------------------------------------- 순수 (검사가 바로 본다)
def region_of(num, gen):
    return "히스이" if num in HISUI else REGION.get(gen, "")


def steps_of(card):
    """[(단계, 초)] - 타입이 둘이면 하나씩 두 번."""
    return S.beats(card.get("grade"), len(card.get("types") or []))


def read_art(path):
    """도트 파일 -> (프레임, 프레임마다 ms). 빈 가장자리는 잘라 낸다."""
    frames, durs = sprites.read_frames(path)
    box = sprites.union_bbox(frames)
    return [f.crop(box) for f in frames], durs


# ---------------------------------------------------------------- 화면에 올리기
class Screen(object):
    """캔버스에 그림을 올린다. 재 보고 느리면 작게 그린다."""

    def __init__(self, cv, k):
        self.cv, self.k = cv, k
        self.size = (int(round(W * k)), int(round(H * k)))
        self.level = len(LEVELS) - 1 if fx_raster.HEALTH["off"] else 0      # 배틀 연출이 버거웠던 PC
        self.took = []
        self.board = S.Board(k * LEVELS[self.level])
        self.item = self.photo = None
        self.layer = None                # (올리기, 닫기) - 맥. 창이 뜬 뒤에 붙인다
        self.tried = False

    def _mac(self):
        """창이 떠 있으면 한 번만 레이어를 붙여 본다."""
        if not self.tried and self.cv.winfo_ismapped():
            self.tried = True
            if sys.platform == "darwin":
                self.layer = fx_raster._mac_layer(self.cv, SimpleNamespace(ox=0, oy=0, k=1.0, size=self.size, pixel=False))
        return self.layer

    def show(self, im):
        if self._mac() is not None:
            return self.layer[0](im.convert("RGBA"))             # 작게 그린 것은 레이어가 늘린다
        if im.size != self.size:
            im = im.resize(self.size, Image.BILINEAR)
        if self.photo is None:
            self.photo = ImageTk.PhotoImage(im, master=self.cv)
            self.item = self.cv.create_image(0, 0, image=self.photo, anchor="nw")
        else:
            self.photo.paste(im)

    def note(self, ms):
        """한 장에 걸린 시간. 열 장의 가운데 값이 느리면 한 단계 작게."""
        self.took.append(ms)
        if len(self.took) < 10:
            return
        mid, self.took = sorted(self.took)[5], []
        if mid > SLOW_MS and self.level + 1 < len(LEVELS):
            self.level += 1
            self.board = S.Board(self.k * LEVELS[self.level])

    def close(self):
        if self.layer is not None:
            self.layer[1]()
        self.layer = self.photo = None


# ---------------------------------------------------------------- 창
class DrawWindow(object):

    def __init__(self, app, run, on_done):
        self.app = app
        self.root = app.root
        self.on_done = on_done
        self.alive = True
        self.state = None                # 마지막으로 받은 GET /api/cup 꼴 (닫을 때 탭에 넘긴다)
        self.size = int(run.get("size") or 6)
        self.done_cards = list(run.get("team") or [])
        self.card = None
        self.steps, self.at = [], 0
        self.t0 = time.monotonic()
        self.arts = {}                   # 번호 -> (프레임, ms) / None = 못 받음
        self.face = None                 # 지금 카드의 그림 재료 (cup_stage.Card)
        self.faces = []                  # 다 연 뒤 한 화면에 세울 여섯
        self.top = ""                    # 맨 위의 한 줄
        self.warn = ""                   # 연결이 끊겼을 때 그 자리에
        self.button = "모두 열기"
        self.finished = False
        self._waiting = False            # 다음 카드를 서버에 묻는 중
        self._want = 0                   # 마지막으로 적어 달라고 한 장 수 (늦게 온 옛 답은 버린다)
        self._all = False                # [모두 열기] 를 눌렀다
        self._retry = None
        self._job = None
        self.win = tk.Toplevel(self.root)
        s = self.s = min(1.0, (U.work_size(self.win)[1] - 90) / float(U.h(H))) * U.h(1000) / 1000.0
        U.style_window(self.win, "포켓몬 뽑기", int(W * s), int(H * s))
        self.win.configure(bg=BG)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.cv = tk.Canvas(self.win, width=int(round(W * s)), height=int(round(H * s)), bg=BG, highlightthickness=0, bd=0)
        self.cv.pack()
        self.screen = Screen(self.cv, s)
        self.cv.bind("<Button-1>", self._click)
        self.win.bind("<space>", lambda _e: self.skip())
        self.win.bind("<Return>", lambda _e: self.skip())
        self.win.bind("<Escape>", lambda _e: self.close())
        for c in self.done_cards:
            self._load(c)
        self.begin(run.get("next"))
        self._tick()

    def focus(self):
        try:
            self.win.lift()
            self.win.focus_force()
        except tk.TclError:
            pass

    # ---------------- 도트 ----------------
    def _load(self, c):
        num = c.get("num")
        if not num or num in self.arts:
            return

        def work():
            path = sprite_cache.ensure(self.app.api, num, False)
            return read_art(path) if path else None

        def done(art, err):
            if not self.alive:
                return
            self.arts[num] = None if err else art
            if self.arts[num]:
                for f in [self.face] + self.faces:
                    if f is not None and f.num == num:
                        f.set_art(*self.arts[num])
        run_async(self.root, work, done)

    def _slots(self):
        """아래 칸에 넣을 것: 연 카드들의 (등급, 도트, 이름)."""
        out = []
        for c in self.done_cards:
            art = self.arts.get(c.get("num"))
            out.append((c.get("grade"), art[0][0] if art else None, c.get("name") or c.get("species") or "?"))
        return out

    # ---------------- 흐름 ----------------
    def begin(self, card):
        """카드 한 장을 처음부터."""
        self.card = card
        if not card:
            return self.finish()
        self._load(card)
        self.face = self._face(card, len(self.done_cards))
        self.steps, self.at = steps_of(card), 0
        if not self.done_cards:              # 맨 처음 한 번: 볼 여섯 개가 떨어진다
            self.steps.insert(0, ("intro", S.INTRO))
        self.t0 = time.monotonic()
        self.top = "%d / %d" % (len(self.done_cards) + 1, self.size)

    def _face(self, card, slot):
        num = card.get("num")
        return S.Card(card, *(self.arts.get(num) or ()), region=region_of(num, card.get("gen")), slot=slot)

    def stage(self):
        return self.steps[self.at][0] if self.card and self.at < len(self.steps) else None

    def skip(self):
        """다음 단계로 (누르기 · 스페이스). 다 열었으면 닫는다."""
        if self.finished:
            return self.close()
        if self.card and not self._waiting:
            self._next()

    def _next(self):
        if self.at + 1 < len(self.steps):
            self.at += 1
            self.t0 = time.monotonic()
            if self.stage() == "show":
                self._opened(len(self.done_cards) + 1)
            return
        if self.state is None:
            self._waiting = True             # 답이 아직이다 - _took 이 이어 간다
            return
        self._advance()

    def _opened(self, n):
        """n 장째를 열었다고 서버에 적고 다음 카드를 받는다."""
        self.state = None
        self._want = n

        def done(r, err):
            if not self.alive or n != self._want:
                return
            if err:
                self.warn = "연결이 불안정합니다. 다시 시도하는 중입니다."
                self._retry = self.root.after(2000, lambda: self.alive and self._opened(n))
                return
            self.state, self.warn = r, ""
            nxt = ((r or {}).get("run") or {}).get("next")
            if nxt:
                self._load(nxt)              # 그림을 미리
            if self._all:
                return self._all_open()
            if self._waiting:
                self._waiting = False
                self._advance()
        run_async(self.root, lambda: self.app.api.cup_open(n), done)

    def _advance(self):
        """공개까지 끝난 카드를 아래 칸에 넣고 다음 카드로."""
        self.done_cards.append(self.card)
        self.begin(((self.state or {}).get("run") or {}).get("next"))

    def open_all(self):
        """[모두 열기]"""
        if self.finished:
            return self.close()
        if self._all:
            return
        self._all, self.card = True, None
        self.top, self.button = "", "여는 중..."
        self._opened(self.size)

    def _all_open(self):
        self.done_cards = list(((self.state or {}).get("run") or {}).get("team") or [])
        for c in self.done_cards:
            self._load(c)
        self.finish()

    def finish(self):
        self.card, self.finished = None, True
        self.top, self.button = "", "파티 보기"
        self.faces = [self._face(c, i) for i, c in enumerate(self.done_cards)]
        self.t0 = time.monotonic()

    def _click(self, e):
        x, y = e.x / self.s, e.y / self.s
        if S.BTN[0] <= x <= S.BTN[2] and S.BTN[1] <= y <= S.BTN[3]:
            return self.open_all()
        self.skip()

    # ---------------- 그리기 ----------------
    def _tick(self):
        self._job = None
        if not self.alive:
            return
        start = time.perf_counter()
        try:
            self._step(start)
        finally:                             # 한 장이 잘못돼도 차례는 이어진다 - 창이 굳으면 카드를 못 연다
            if self.alive:
                spent = int((time.perf_counter() - start) * 1000)
                self._job = self.root.after(max(4, FRAME_MS - spent), self._tick)

    def _step(self, start):
        now = time.monotonic()
        if self.card is not None and not self._waiting and now - self.t0 >= self.steps[self.at][1]:
            self._next()
        if self.alive and not (self.finished and now - self.t0 > REST):
            self.paint(time.monotonic() - self.t0)
            self.screen.note((time.perf_counter() - start) * 1000)

    def paint(self, t):
        """지금 단계의 t 초 때를 그려 올린다."""
        st = self.stage()
        T = self.steps[self.at][1] if st is not None else 1.0
        nth = sum(1 for n, _s in self.steps[:self.at] if n == "type") if st is not None else 0
        self.screen.show(S.compose(self.screen.board, "final" if self.finished else st, t, T, self.face if st is not None else None,
                                   nth, self.faces, self.size, self._slots(), self.button, self.warn or self.top))

    # ---------------- 끝 ----------------
    def close(self):
        if not self.alive:
            return
        self.alive = False
        for j in (self._job, self._retry):
            if j is not None:
                try:
                    self.root.after_cancel(j)
                except Exception:                           # noqa: BLE001
                    pass
        self.screen.close()                  # 그림은 여기서(Tk 스레드에서) 놓는다
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.face, self.faces = None, []
        self.arts.clear()
        if self.on_done is not None:
            self.on_done(self.state)
