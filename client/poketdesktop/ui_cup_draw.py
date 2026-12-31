# -*- coding: utf-8 -*-
"""랜덤 배틀컵의 뽑기 연출 (시즌 9) - 여섯 장을 한 장씩 연다. 탭(ui_cup.CupPane)이 띄운다.

    빛기둥(등급 색) -> 세대 · 지방 -> 타입(하나씩) -> 실루엣 -> 공개      한 장 4초쯤, S 등급은 더 끈다

종족값이 낮은 것부터 열려서 가장 센 카드가 마지막이다 (서버가 그 차례로 준다). 누르면 다음 단계로, [모두 열기] 는 한 번에
끝낸다. 결과는 뽑는 순간 서버가 정해 두었고, 앱은 **다음에 열 카드 한 장만** 받는다 (run.next). 공개할 때 서버에 '몇 장까지
열었다' 고 적고, 그 답으로 다음 카드를 받는다 - 그래서 보다 꺼도 그 자리부터 이어진다.

그리는 법은 랜덤 캡슐 창(ui_gacha.py)과 같다: 빛은 캔버스 도형, 그림은 도트 한 장과 그 실루엣 한 장뿐이다 (맥 Tk 는 움직이는
큰 그림이 느리다). 실루엣은 도트의 투명도로 만든다.
"""
import math
import time
import tkinter as tk

from PIL import Image, ImageTk

from . import sprite_cache, sprites
from . import ui_common as U
from .ui_common import run_async

W, H = 520, 600                          # 캔버스 (논리 px)
CX, CY = 260, 230                        # 카드 가운데
CARD = (110, 50, 410, 410)               # 카드 네모
FRAME_MS = 33
BG = "#0d0a1c"
INK = "#15112b"
GRADE = {"S": ("#ff7ac8", "#ffd1ec"), "A": ("#f4c542", "#fff0b8"), "B": ("#4f9dff", "#cfe4ff"), "C": ("#aab3c8", "#eef1f7")}
RAINBOW = ("#ff6e9f", "#ffb347", "#ffe66b", "#78dc8c", "#5aaaff", "#be78ff")
REGION = {1: "관동", 2: "성도", 3: "호연", 4: "신오", 5: "하나", 6: "칼로스", 7: "알로라", 8: "가라르", 9: "팔데아"}
HISUI = range(899, 906)                  # 8세대지만 히스이에서 처음 나온 종
SEC = {"beam": 0.9, "gen": 0.8, "type": 0.6, "sil": 0.8, "show": 1.3}
SEC_S = {"beam": 1.3, "sil": 1.7, "show": 2.0}      # S 등급은 한 박자 더


# ---------------------------------------------------------------- 순수 (검사가 바로 본다)
def region_of(num, gen):
    return "히스이" if num in HISUI else REGION.get(gen, "")


def steps_of(card):
    """[(단계, 초)] - 타입이 둘이면 하나씩 두 번."""
    s = dict(SEC, **(SEC_S if card.get("grade") == "S" else {}))
    return ([("beam", s["beam"]), ("gen", s["gen"])] + [("type", s["type"])] * max(1, len(card.get("types") or []))
            + [("sil", s["sil"]), ("show", s["show"])])


def silhouette(im, color=(8, 6, 18)):
    """도트의 모양대로 한 빛깔 (RGBA)."""
    out = Image.new("RGBA", im.size, color + (0,))
    out.putalpha(im.convert("RGBA").getchannel("A"))
    return out


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def mix(a, b, t):
    """두 '#rrggbb' 사이."""
    x, y = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b)]
    return "#%02x%02x%02x" % tuple(int(p + (q - p) * max(0.0, min(1.0, t))) for p, q in zip(x, y))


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
        self.arts = {}                   # 번호 -> 도트 (RGBA) / None = 못 받음
        self.photos = {}
        self.slots = []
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
        self.cv = tk.Canvas(self.win, width=int(W * s), height=int(H * s), bg=BG, highlightthickness=0, bd=0)
        self.cv.pack()
        self.cv.bind("<Button-1>", self._click)
        self.win.bind("<space>", lambda _e: self.skip())
        self.win.bind("<Return>", lambda _e: self.skip())
        self.win.bind("<Escape>", lambda _e: self.close())
        self._floor()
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

    # ---------------- 자리 ----------------
    def p(self, *v):
        return [x * self.s for x in v]

    def font(self, n, black=True):
        return (U.FAMILY_BLACK if black else U.FAMILY, -max(9, int(n * self.s)))

    def _floor(self):
        """움직이지 않는 것: 아래 여섯 칸과 단추."""
        cv = self.cv
        for i in range(self.size):
            x = CX + (i - (self.size - 1) / 2.0) * 76
            cv.create_rectangle(*self.p(x - 34, 436, x + 34, 504), fill=INK, outline="#2f2852", width=2, tags=("slot%d" % i,))
            cv.create_text(*self.p(x, 470), text=str(i + 1), fill="#443b70", font=self.font(18), tags=("slotno%d" % i,))
            self.slots.append(x)
        cv.create_rectangle(*self.p(170, 536, 350, 578), fill="#2a2350", outline="#5a4fa0", width=2, tags=("btn",))
        cv.create_text(*self.p(CX, 557), text="모두 열기", fill="#ffffff", font=self.font(15), tags=("btn", "btntext"))
        cv.create_text(*self.p(CX, 24), text="", fill="#9b92c8", font=self.font(13, False), tags=("top",))

    def _slot(self, i, c):
        """연 카드를 아래 칸에 넣는다."""
        color = GRADE.get(c.get("grade"), GRADE["C"])[0]
        self.cv.itemconfigure("slot%d" % i, outline=color)
        self.cv.delete("slotart%d" % i)
        ph = self._photo(c, 60, "slot")
        x, y = self.p(self.slots[i], 470)
        if ph is not None:
            self.cv.itemconfigure("slotno%d" % i, text="")
            self.cv.create_image(x, y, image=ph, tags=("slotart%d" % i,))
        else:
            self.cv.itemconfigure("slotno%d" % i, text=(c.get("name") or "?")[:4], fill=color, font=self.font(12))

    # ---------------- 그림 ----------------
    def _load(self, c):
        num = c.get("num")
        if not num or num in self.arts:
            return

        def work():
            path = sprite_cache.ensure(self.app.api, num, False)
            if not path:
                return None
            box = int(200 * self.s)
            anim = sprites.load_animation(path, box, 0.2, 6.0, max_frames=1, max_size=(int(230 * self.s), box))
            return sprites.to_rgba(anim.frames[sprites.LEFT][0], anim.key)

        def done(im, err):
            if not self.alive:
                return
            self.arts[num] = None if err else im
            for i, x in enumerate(self.done_cards):
                if x.get("num") == num:
                    self._slot(i, x)
        run_async(self.root, work, done)

    def _photo(self, c, box, kind):
        """도트 그림 (kind: show / sil / slot). 아직 없거나 못 받았으면 None."""
        num = c.get("num")
        im = self.arts.get(num)
        if im is None:
            return None
        key = (num, kind)
        if key not in self.photos:
            if kind == "slot":
                im = im.copy()
                im.thumbnail((int(box * self.s), int(box * self.s)), Image.LANCZOS)
            elif kind == "sil":
                im = silhouette(im)
            self.photos[key] = ImageTk.PhotoImage(im)
        return self.photos[key]

    # ---------------- 흐름 ----------------
    def begin(self, card):
        """카드 한 장을 처음부터."""
        self.card = card
        if not card:
            return self.finish()
        self._load(card)
        self.steps, self.at = steps_of(card), 0
        self.t0 = time.monotonic()
        self.cv.itemconfigure("top", text="%d / %d" % (len(self.done_cards) + 1, self.size))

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
                self.cv.itemconfigure("top", text="연결이 불안정합니다. 다시 시도하는 중입니다.")
                self._retry = self.root.after(2000, lambda: self.alive and self._opened(n))
                return
            self.state = r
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
        self._slot(len(self.done_cards) - 1, self.card)
        self.begin(((self.state or {}).get("run") or {}).get("next"))

    def open_all(self):
        """[모두 열기]"""
        if self.finished:
            return self.close()
        if self._all:
            return
        self._all, self.card = True, None
        self.cv.delete("fx")
        self.cv.itemconfigure("btntext", text="여는 중...")
        self._opened(self.size)

    def _all_open(self):
        self.done_cards = list(((self.state or {}).get("run") or {}).get("team") or [])
        for i, c in enumerate(self.done_cards):
            self._load(c)
            self._slot(i, c)
        self.finish()

    def finish(self):
        self.card, self.finished = None, True
        self.cv.delete("fx")
        self.cv.itemconfigure("top", text="")
        self.cv.itemconfigure("btntext", text="파티 보기")
        n = dict((g, sum(1 for c in self.done_cards if c.get("grade") == g)) for g in "SABC")
        self.cv.create_text(*self.p(CX, 190), text="여섯 마리가 모였습니다", fill="#ffffff", font=self.font(26), tags=("fx",))
        self.cv.create_text(*self.p(CX, 236), text="   ".join("%s %d" % (g, n[g]) for g in "SABC" if n[g]), fill="#cfc8f5",
                            font=self.font(18), tags=("fx",))
        self.cv.create_text(*self.p(CX, 272), text="순서를 정하고 상대를 찾아 보세요", fill="#9b92c8", font=self.font(14, False),
                            tags=("fx",))

    def _click(self, e):
        x, y = e.x / self.s, e.y / self.s
        if 170 <= x <= 350 and 536 <= y <= 578:
            return self.open_all()
        self.skip()

    # ---------------- 그리기 ----------------
    def _tick(self):
        self._job = None
        if not self.alive:
            return
        if self.card is not None:
            now = time.monotonic()
            if not self._waiting and now - self.t0 >= self.steps[self.at][1]:
                self._next()
            if self.card is not None:
                self.paint(now - self.t0)
        self._job = self.root.after(FRAME_MS, self._tick)

    def paint(self, t):
        """지금 단계의 t 초 때를 그린다. 도형 서른 개쯤을 지우고 다시 그린다."""
        cv, c, st = self.cv, self.card, self.stage()
        cv.delete("fx")
        main, light = GRADE.get(c.get("grade"), GRADE["C"])
        rainbow = c.get("grade") == "S"
        self._beam(t if st == "beam" else 9.0, main, rainbow)
        x0, y0, x1, y1 = CARD
        if st == "beam":
            return
        cv.create_rectangle(*self.p(x0, y0, x1, y1), fill=INK, outline=main, width=max(2, 3 * self.s), tags=("fx",))
        if rainbow:
            for i, col in enumerate(RAINBOW):
                a = x0 + (x1 - x0) * i / 6.0
                cv.create_line(*self.p(a, y0, a + 50, y0), fill=col, width=4 * self.s, tags=("fx",))
                cv.create_line(*self.p(a, y1, a + 50, y1), fill=RAINBOW[(i + 3) % 6], width=4 * self.s, tags=("fx",))
        gen = "%d세대" % c["gen"] if c.get("gen") else ""
        reg = region_of(c.get("num"), c.get("gen"))
        types = list(zip(c.get("types") or [], c.get("typeIds") or []))
        if st == "gen":
            k = ease(t / 0.3)
            cv.create_text(*self.p(CX, CY - 14 + (1 - k) * 40), text=gen, fill=mix(INK, "#ffffff", k), font=self.font(46),
                           tags=("fx",))
            cv.create_text(*self.p(CX, CY + 38 + (1 - k) * 40), text=reg, fill=mix(INK, light, k), font=self.font(24),
                           tags=("fx",))
            return
        cv.create_text(*self.p(CX, y0 + 24), text="%s  %s" % (gen, reg), fill=light, font=self.font(14), tags=("fx",))
        if st == "type":
            seen = sum(1 for n, _s in self.steps[:self.at] if n == "type") + 1
            for i, (kr, tid) in enumerate(types[:seen]):
                k = ease(t / 0.25) if i == seen - 1 else 1.0
                y = CY + (i - (len(types) - 1) / 2.0) * 74
                self._pill(CX, y, kr, U.TYPE_COLOR.get(tid, U.BG3), 1.6 - 0.6 * k, 26)
            return
        if st == "show":
            self._rays(t, main, rainbow)     # 글과 타입보다 뒤에
        for i, (kr, tid) in enumerate(types):
            self._pill(CX + (i - (len(types) - 1) / 2.0) * 84, y0 + 56, kr, U.TYPE_COLOR.get(tid, U.BG3), 1.0, 13)
        if st == "sil":
            r = 70 + 26 * abs(math.sin(t * 4))
            cv.create_oval(*self.p(CX - r, CY - r, CX + r, CY + r), fill=mix(INK, main, 0.75), outline="", tags=("fx",))
            ph = self._photo(c, 0, "sil")
            if ph is not None:
                cv.create_image(*self.p(CX, CY + 10), image=ph, tags=("fx",))
            else:
                cv.create_text(*self.p(CX, CY), text="?", fill=BG, font=self.font(90), tags=("fx",))
            return
        ph = self._photo(c, 0, "show")
        if ph is not None:
            cv.create_image(*self.p(CX, CY + 10), image=ph, tags=("fx",))
        cv.create_text(*self.p(CX, y1 - 46), text=c.get("name") or c.get("species") or "?", fill="#ffffff", font=self.font(26),
                       tags=("fx",))
        cv.create_text(*self.p(CX, y1 - 18), text="%s 등급" % (c.get("grade") or "?"), fill=light, font=self.font(14), tags=("fx",))
        if t < 0.22:                         # 열리는 순간의 흰 빛 - 카드 위를 덮었다 옆으로 걷힌다
            k = t / 0.22
            half = (x1 - x0) / 2.0 * (1 - k)
            cv.create_rectangle(*self.p(CX - half, y0, CX + half, y1), fill="#ffffff", outline="", tags=("fx",))

    def _beam(self, t, main, rainbow):
        """등급 색 빛기둥. 가늘게 서서 넓어진다 (S 는 여섯 빛깔로 갈라진다)."""
        k = ease(t / 0.7)
        half = 6 + 94 * k
        for i in range(6):
            w = half * (1 - i / 6.0)
            col = mix(BG, main, 0.12 + 0.13 * i)
            self.cv.create_polygon(*self.p(CX - w * 0.6, 0, CX + w * 0.6, 0, CX + w, 424, CX - w, 424), fill=col, outline="",
                                   tags=("fx",))
        if rainbow and t > 0.45:
            u = half / 3.0
            for i, col in enumerate(RAINBOW):
                x = CX + (i - 3) * u
                self.cv.create_polygon(*self.p(x * 0.6 + CX * 0.4, 0, (x + u) * 0.6 + CX * 0.4, 0, x + u, 424, x, 424),
                                       fill=mix(BG, col, 0.75), outline="", tags=("fx",))
        self.cv.create_line(*self.p(CX, 0, CX, 424), fill="#ffffff", width=max(1, (5 - 3 * k) * self.s), tags=("fx",))

    def _rays(self, t, main, rainbow):
        """공개 뒤에서 도는 빛살."""
        for i in range(10):
            a = t * 0.5 + i * math.pi / 5
            col = mix(INK, RAINBOW[i % 6] if rainbow else main, 0.38)
            pts = [CX, CY]
            for d in (-0.13, 0.13):
                pts += [CX + 140 * math.cos(a + d), CY + 140 * math.sin(a + d)]
            self.cv.create_polygon(*self.p(*pts), fill=col, outline="", tags=("fx",))

    def _pill(self, x, y, text, color, k, size):
        w, h = (len(text) * size * 0.62 + size) * k, size * 0.95 * k
        self.cv.create_rectangle(*self.p(x - w, y - h, x + w, y + h), fill=color, outline="#ffffff", width=max(1, 2 * self.s),
                                 tags=("fx",))
        self.cv.create_text(*self.p(x, y), text=text, fill="#14141a", font=self.font(size * k), tags=("fx",))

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
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.photos.clear()                  # 창이 없어진 뒤 여기서(Tk 스레드에서) 놓는다
        self.arts.clear()
        if self.on_done is not None:
            self.on_done(self.state)
