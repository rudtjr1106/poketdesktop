# -*- coding: utf-8 -*-
"""랜덤 배틀컵 뽑기 연출의 그림 (시즌 9) - 한 장면의 t 초 때를 그림 한 장(PIL)으로 그린다. 창 · 시계 · 서버는 모른다
(그것은 ui_cup_draw.py). 그래서 창 없이도 그대로 영상이 된다.

    intro   볼 여섯 개가 떨어져 늘어섰다가 아래 칸으로 들어간다 (처음 한 번)
    charge  볼이 튀어나와 흔들리며 힘을 모은다. 몬스터볼 -> 슈퍼볼 -> 하이퍼볼 -> 마스터볼로 승급하고 (등급까지), 열린다
    gen     세대 · 지방이 쾅
    type    그 타입의 빛과 알갱이가 화면을 채운다 (타입이 둘이면 두 번)
    sil     실루엣 (S 가 아닐 때)
    crack   S: 어두워졌다가 화면이 갈라져 깨진다
    walk    S: 조명 속에서 멀리서 걸어 나온다
    show    섬광 · 충격파와 함께 공개
    final   여섯 마리가 차례로 뛰어 들어와 한 화면에 선다

## 그리는 법

캔버스 도형만으로는 반투명도 빛 번짐도 없어서 밋밋했다 (2027-01-01 사용자 '연출도 좀 더 멋있게'). 배틀 기술 연출
(fx_raster)처럼 장마다 그림 한 장을 그린다:

    바탕(미리 그려 둔 것) + 빛(4분의 1 크기에 그려 흐린 뒤 더한다) + 도트 · 볼(그림) + 도형(2배로 그려 줄인다)

모든 것이 시간의 함수다 - 느린 PC 에서는 장을 건너뛸 뿐 길어지지 않는다.
"""
import colorsys
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 520, 600                          # 논리 px
CX, CY = 260, 236                        # 무대 가운데
FLOOR = 372                              # 발이 닿는 높이
SLOT_Y, SLOT = 486, 68
BTN = (170, 540, 350, 582)
TAU = 2 * math.pi
WHITE = (255, 255, 255)
GRADE = {"S": (255, 122, 200), "A": (255, 200, 66), "B": (79, 157, 255), "C": (176, 188, 210)}
LIGHT = {"S": (255, 226, 244), "A": (255, 242, 196), "B": (214, 232, 255), "C": (240, 244, 250)}
RAINBOW = [(255, 92, 128), (255, 170, 60), (255, 236, 96), (96, 232, 140), (86, 178, 255), (186, 120, 255)]
LADDER = {"S": "CBAS", "A": "CBA", "B": "CB", "C": "C"}     # 승급하는 차례. 볼은 C 몬스터 · B 슈퍼 · A 하이퍼 · S 마스터
BALL_LIGHT = {"C": (255, 132, 110), "B": (79, 157, 255), "A": (255, 200, 66)}       # 볼을 감싸는 빛 (S 는 무지개)
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")

TYPE_RGB = {
    "NORMAL": (196, 196, 180), "FIRE": (255, 120, 48), "WATER": (72, 150, 255), "GRASS": (110, 214, 92),
    "ELECTRIC": (255, 222, 64), "ICE": (140, 232, 240), "FIGHTING": (232, 84, 62), "POISON": (190, 96, 214),
    "GROUND": (226, 178, 96), "FLYING": (160, 184, 255), "PSYCHIC": (255, 104, 164), "BUG": (176, 206, 56),
    "ROCK": (202, 178, 104), "GHOST": (142, 110, 214), "DRAGON": (124, 96, 255), "DARK": (128, 104, 120),
    "STEEL": (170, 196, 220), "FAIRY": (255, 160, 210),
}
# 타입 -> 알갱이
KIND = {"FIRE": "ember", "WATER": "bubble", "GRASS": "leaf", "BUG": "leaf", "ELECTRIC": "bolt", "ICE": "shard",
        "STEEL": "shard", "ROCK": "rock", "GROUND": "rock", "FIGHTING": "rock", "FLYING": "wind", "NORMAL": "wind"}


# ---------------------------------------------------------------- 셈
def clamp(t):
    return 0.0 if t < 0 else 1.0 if t > 1 else t


def span(t, a, b):
    """a~b 초를 0~1 로."""
    return clamp((t - a) / (b - a)) if b > a else float(t >= b)


def out3(t):
    return 1 - (1 - clamp(t)) ** 3


def in3(t):
    return clamp(t) ** 3


def inout(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def back(t, s=2.2):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def lerp(a, b, t):
    return a + (b - a) * t


def noise(i):
    v = math.sin(i * 12.9898 + 78.233) * 43758.5453
    return v - math.floor(v)


def mix(a, b, t):
    return tuple(int(lerp(x, y, clamp(t))) for x, y in zip(a, b))


def dim(c, a):
    a = max(0.0, a)
    return tuple(min(255, int(x * a)) for x in c)


def hue(t):
    r, g, b = colorsys.hsv_to_rgb(t % 1.0, 0.62, 1.0)
    return int(r * 255), int(g * 255), int(b * 255)


def tint_of(grade, t, i=0):
    """등급 색. S 는 무지개가 흐른다."""
    return hue(t * 0.35 + i * 0.13) if grade == "S" else GRADE.get(grade, GRADE["C"])


# ---------------------------------------------------------------- 그림판
def _radial(n=128, power=1.8):
    im = Image.new("L", (n, n))
    c, px = (n - 1) / 2.0, im.load()
    for y in range(n):
        for x in range(n):
            d = math.hypot(x - c, y - c) / c
            px[x, y] = int(255 * (1 - d) ** power) if d < 1 else 0
    return im


class Board(object):
    """그림 한 장. k 는 화면 배율. 빛(glow · rays · beam · streak)은 add() 를 부를 때, 도형(poly · line · oval)은 put() 을
    부를 때 그림에 올라간다 - 부르는 차례가 곧 앞뒤다."""

    L = 4                                # 빛은 4분의 1 크기에 그린다
    SS = 2                               # 도형은 두 배로 그려 줄인다
    RADIAL = None
    _fonts = {}

    def __init__(self, k=1.0):
        self.k = float(k)
        self.size = (int(round(W * k)), int(round(H * k)))
        self.lsize = (self.size[0] // self.L, self.size[1] // self.L)
        self.lk = self.lsize[0] / float(W)
        if Board.RADIAL is None:
            Board.RADIAL = _radial()
        self.ground = self._ground()
        self.texts = {}
        self.said = []                   # 이번 장에 쓴 글 (검사가 본다)
        self.balls = {}
        self.under = None                # 아래 칸을 그리는 일 - 볼보다 뒤에 놓여야 하는 장면이 스스로 부른다 (floor)
        self.im = None
        self.dx = self.dy = 0.0
        self.begin()

    def _ground(self):
        """무대 바탕: 짙은 남보라, 가운데가 밝고 가장자리가 어둡다. 사선 무늬와 바닥."""
        w, h = self.lsize
        im = Image.new("RGB", (w, h))
        d = ImageDraw.Draw(im)
        for y in range(h):
            d.line([(0, y), (w, y)], fill=mix((13, 9, 34), (30, 18, 64), math.sin(math.pi * clamp(y / float(h) * 1.15))))
        fl = int(FLOOR * self.lk) - 14
        for y in range(fl, h):
            d.line([(0, y), (w, y)], fill=mix((26, 17, 58), (7, 5, 20), (y - fl) / float(h - fl) * 1.3))
        im = im.filter(ImageFilter.GaussianBlur(3)).resize(self.size, Image.BICUBIC)
        lay = Image.new("L", self.size, 0)
        d = ImageDraw.Draw(lay)
        step = int(26 * self.k)
        for i in range(-self.size[1] // step, self.size[0] // step + 1):
            x = i * step
            d.line([(x, FLOOR * self.k), (x + FLOOR * self.k * 0.6, 0)], fill=11, width=max(1, int(7 * self.k)))
        im.paste((150, 130, 255), (0, 0), lay)
        shade = _radial(64, 0.55).resize((int(self.size[0] * 1.5), int(self.size[1] * 1.4)), Image.BICUBIC)
        x, y = (shade.width - self.size[0]) // 2, (shade.height - self.size[1]) // 2
        shade = shade.crop((x, y, x + self.size[0], y + self.size[1]))
        return ImageChops.multiply(im, Image.merge("RGB", (shade,) * 3))

    # ---- 한 장 ----
    def begin(self, bright=1.0, shake=(0.0, 0.0)):
        """새 장. bright 는 바탕의 밝기 (S 의 암전), shake 는 흔들림 (논리 px)."""
        self.dx, self.dy = shake
        self.im = self.ground.copy() if bright >= 0.99 else self.ground.point([int(v * max(0, bright)) for v in range(256)] * 3)
        self.light = Image.new("RGB", self.lsize)
        self.ld = ImageDraw.Draw(self.light)
        self.hard = None
        self.said, self.bright = [], []
        return self

    def add(self, blur=1.6):
        """모은 빛을 더한다."""
        li = self.light.filter(ImageFilter.GaussianBlur(blur * self.k)) if blur else self.light
        self.im = ImageChops.add(self.im, li.resize(self.size, Image.BILINEAR))
        self.light = Image.new("RGB", self.lsize)
        self.ld = ImageDraw.Draw(self.light)

    def put(self):
        """모은 도형을 얹는다."""
        if self.hard is not None:
            small = self.hard.reduce(self.SS)
            self.im.paste(small, (0, 0), small)
            self.hard = None

    # ---- 빛 ----
    def _lp(self, pts):
        k, dx, dy = self.lk, self.dx, self.dy
        return [((pts[i] + dx) * k, (pts[i + 1] + dy) * k) for i in range(0, len(pts) - 1, 2)]

    def glow(self, x, y, r, col, a=1.0, sy=1.0):
        """가운데가 밝고 부드럽게 사라지는 빛."""
        k = self.lk
        rx, ry = int(r * k), int(r * sy * k)
        if rx < 1 or ry < 1 or a <= 0.01:
            return
        x0, y0 = int((x + self.dx) * k) - rx, int((y + self.dy) * k) - ry
        box = (max(0, x0), max(0, y0), min(self.lsize[0], x0 + 2 * rx), min(self.lsize[1], y0 + 2 * ry))
        if box[2] <= box[0] or box[3] <= box[1]:
            return
        mask = self.RADIAL.resize((2 * rx, 2 * ry), Image.BILINEAR).crop((box[0] - x0, box[1] - y0, box[2] - x0, box[3] - y0))
        col = dim(col, min(1.0, a))
        add = Image.merge("RGB", [mask.point([int(v * c / 255.0) for v in range(256)]) for c in col])
        self.light.paste(ImageChops.add(self.light.crop(box), add), box[:2])

    def rays(self, x, y, r, n, rot, cols, a=1.0, fat=0.5, sy=1.0):
        """(x, y) 에서 사방으로 뻗는 빛살. 멀수록 옅다."""
        if a <= 0.01:
            return
        buf = Image.new("RGB", self.lsize)
        d = ImageDraw.Draw(buf)
        for i in range(n):
            c = rot + TAU * i / n
            w = math.pi / n * fat * (0.6 + 0.8 * noise(i * 7 + 3))
            far = r * 1.1
            d.polygon(self._lp([x, y, x + math.cos(c - w) * far, y + math.sin(c - w) * far * sy, x + math.cos(c + w) * far,
                                y + math.sin(c + w) * far * sy]), fill=dim(cols[i % len(cols)], a))
        k = self.lk
        fade = Image.new("L", self.lsize)
        m = self.RADIAL.resize((max(2, int(2 * r * k)), max(2, int(2 * r * sy * k))), Image.BILINEAR)
        fade.paste(m, (int((x + self.dx) * k) - m.width // 2, int((y + self.dy) * k) - m.height // 2))
        self.light = ImageChops.add(self.light, ImageChops.multiply(buf, Image.merge("RGB", (fade,) * 3)))
        self.ld = ImageDraw.Draw(self.light)

    def beam(self, x0, x1, y1, w0, w1, col, a=1.0):
        """위(x0)에서 바닥(x1, y1)으로 내려오는 조명. 아래로 갈수록 넓고 옅다."""
        for j, (kw, ka) in enumerate(((1.0, 0.20), (0.62, 0.28), (0.3, 0.34))):
            n = 5
            for i in range(n):
                p, q = i / float(n), (i + 1) / float(n)
                xa, xb = lerp(x0, x1, p), lerp(x0, x1, q)
                wa, wb = lerp(w0, w1, p) * kw, lerp(w0, w1, q) * kw
                buf = self._lp([xa - wa, y1 * p, xa + wa, y1 * p, xb + wb, y1 * q, xb - wb, y1 * q])
                lay = Image.new("RGB", self.lsize)
                ImageDraw.Draw(lay).polygon(buf, fill=dim(col, a * ka * (1 - 0.72 * p)))
                self.light = ImageChops.add(self.light, lay)
        self.ld = ImageDraw.Draw(self.light)

    def streak(self, x0, y0, x1, y1, col, w=2.0, a=1.0):
        if a > 0.01:
            self.ld.line(self._lp([x0, y0, x1, y1]), fill=dim(col, a), width=max(1, int(round(w * self.lk))))

    def halo(self, x, y, r, col, w=6.0, a=1.0, sy=1.0):
        """빛나는 고리 (충격파)."""
        if a <= 0.01 or r < 1:
            return
        k = self.lk
        x, y = (x + self.dx) * k, (y + self.dy) * k
        self.ld.ellipse([x - r * k, y - r * sy * k, x + r * k, y + r * sy * k], outline=dim(col, a), width=max(1, int(round(w * k))))

    # ---- 도형 ----
    def _h(self):
        if self.hard is None:
            self.hard = Image.new("RGBA", (self.size[0] * self.SS, self.size[1] * self.SS))
            self.hd = ImageDraw.Draw(self.hard)
        return self.hd

    def _hp(self, pts):
        k = self.k * self.SS
        return [((pts[i] + self.dx) * k, (pts[i + 1] + self.dy) * k) for i in range(0, len(pts) - 1, 2)]

    def poly(self, pts, col, a=1.0):
        if a > 0.01:
            self._h().polygon(self._hp(pts), fill=tuple(col) + (int(255 * min(1, a)),))

    def line(self, pts, col, w=2.0, a=1.0):
        if a > 0.01:
            self._h().line(self._hp(pts), fill=tuple(col) + (int(255 * min(1, a)),), width=max(1, int(round(w * self.k * self.SS))),
                           joint="curve")

    def oval(self, x, y, rx, ry, col=None, a=1.0, edge=None, w=2.0):
        k = self.k * self.SS
        x, y = (x + self.dx) * k, (y + self.dy) * k
        al = (int(255 * clamp(a)),)
        self._h().ellipse([x - rx * k, y - ry * k, x + rx * k, y + ry * k], fill=tuple(col) + al if col else None,
                          outline=tuple(edge) + al if edge else None, width=max(1, int(round(w * k))) if edge else 0)

    def star(self, x, y, r, col=WHITE, a=1.0, rot=0.0):
        """네 갈래 반짝임."""
        pts = []
        for i in range(8):
            rr = r if i % 2 == 0 else r * 0.16
            pts += [x + math.cos(rot + i * TAU / 8) * rr, y + math.sin(rot + i * TAU / 8) * rr]
        self.poly(pts, col, a)

    # ---- 그림 · 글 ----
    def image(self, im, x, y, sx=1.0, sy=None, a=1.0, anchor="mm", pixel=True):
        """RGBA 그림. 배율은 논리 px 기준. anchor 'mb' 는 (x, y) 가 발밑이다."""
        sy = sx if sy is None else sy
        w, h = int(round(im.width * sx * self.k)), int(round(im.height * sy * self.k))
        if w < 1 or h < 1 or a <= 0.01:
            return
        if (w, h) != im.size:
            im = im.resize((w, h), Image.NEAREST if pixel and w >= im.width else Image.BILINEAR)
        mask = im.getchannel("A")
        if a < 0.99:
            mask = mask.point([int(v * a) for v in range(256)])
        px = int(round((x + self.dx) * self.k - w / 2.0))
        py = int(round((y + self.dy) * self.k - (h if anchor == "mb" else h / 2.0)))
        self.im.paste(im.convert("RGB") if im.mode != "RGB" else im, (px, py), mask)

    def lit_image(self, im, x, y, s, col, a=1.0, anchor="mb"):
        """그림의 모양대로 빛을 낸다 (실루엣 뒤의 후광)."""
        k = self.lk
        w, h = int(im.width * s * k), int(im.height * s * k)
        if w < 2 or h < 2 or a <= 0.01:
            return
        mask = im.getchannel("A").resize((w, h), Image.BILINEAR)
        px = int((x + self.dx) * k - w / 2.0)
        py = int((y + self.dy) * k - (h if anchor == "mb" else h / 2.0))
        lay = Image.new("RGB", self.lsize)
        lay.paste(dim(col, a), (px, py), mask)
        self.light = ImageChops.add(self.light, lay)
        self.ld = ImageDraw.Draw(self.light)

    def font(self, px, bold="Black"):
        key = (bold, max(6, int(px)))
        if key not in Board._fonts:
            try:
                Board._fonts[key] = ImageFont.truetype(os.path.join(FONT_DIR, "Pretendard-%s.otf" % bold), key[1])
            except Exception:                               # noqa: BLE001
                Board._fonts[key] = ImageFont.load_default()
        return Board._fonts[key]

    def text(self, s, x, y, size, col=WHITE, scale=1.0, a=1.0, bold="Black", anchor="mm", shadow=True, track=0):
        """글. 커졌다 줄어드는 글(scale)은 미리 그린 그림을 늘인다."""
        if not s or a <= 0.01:
            return
        self.said.append(s)
        key = (s, size, tuple(col), bold, shadow, track)
        im = self.texts.get(key)
        if im is None:
            f = self.font(size * self.k, bold)
            wide = sum(f.getlength(ch) for ch in s) + track * self.k * (len(s) - 1) if track else f.getlength(s)
            pad = int(6 * self.k) + 2
            im = Image.new("RGBA", (int(wide) + 2 * pad, int(size * self.k * 1.35) + 2 * pad), tuple(col) + (0,))
            d = ImageDraw.Draw(im)

            def write(ox, oy, c):
                if not track:
                    return d.text((pad + ox, im.height / 2.0 + oy), s, font=f, fill=c, anchor="lm")
                x_ = pad + ox
                for ch in s:
                    d.text((x_, im.height / 2.0 + oy), ch, font=f, fill=c, anchor="lm")
                    x_ += f.getlength(ch) + track * self.k
            if shadow:
                write(0, max(1, size * self.k * 0.06), (6, 4, 18, 220))
            write(0, 0, tuple(col) + (255,))
            if len(self.texts) > 200:
                self.texts.clear()
            self.texts[key] = im
        w = im.width / self.k * scale
        x = x + w / 2.0 - 6 if anchor == "lm" else x - w / 2.0 + 6 if anchor == "rm" else x
        self.image(im, x, y, scale / self.k, a=a, pixel=False)

    def flash(self, a, col=WHITE):
        """번쩍. 아래 칸까지 다 그린 뒤에(done) 한꺼번에 덮는다."""
        if a > 0.01:
            self.bright.append((min(1.0, a), col))

    def floor(self):
        """아래 칸을 지금 그린다 (한 장에 한 번)."""
        f, self.under = self.under, None
        if f is not None:
            f()

    def done(self):
        for a, col in self.bright:
            self.im = Image.blend(self.im, Image.new("RGB", self.size, col), a)
        self.bright = []
        return self.im

    def shade(self, a):
        """화면 전체를 어둡게."""
        if a > 0.01:
            self.im = self.im.point([int(v * (1 - min(1.0, a))) for v in range(256)] * 3)

    # ---- 볼 ----
    def ball(self, grade, size, part="all"):
        """지름이 size(논리 px)인 볼. part: all / top / bottom (열릴 때의 위 · 아래 반쪽). 크기는 네 픽셀 단위로 맞춰 둔다."""
        px = max(8, int(round(size * self.k / 4.0)) * 4)
        key = (grade, px, part)
        if key not in self.balls:
            if len(self.balls) > 160:
                self.balls.clear()
            im = ball_art(grade)
            if part != "all":
                im = im.copy()
                n = im.width
                keep = Image.new("L", im.size)
                ImageDraw.Draw(keep).rectangle([0, 0, n, n // 2] if part == "top" else [0, n // 2 + 1, n, n], fill=255)
                im.putalpha(ImageChops.multiply(im.getchannel("A"), keep))
            self.balls[key] = im.resize((px, px), Image.LANCZOS)
        return self.balls[key]

    def put_ball(self, grade, x, y, size, rot=0.0, part="all", a=1.0, sx=1.0):
        """볼을 놓는다. rot 은 라디안 (시계 방향), sx 는 눌린 정도."""
        im = self.ball(grade, size, part)
        if abs(rot) > 0.01:
            im = im.rotate(-math.degrees(rot), Image.BICUBIC)
        k = size / float(im.width)
        self.image(im, x, y, k * sx, k / max(0.2, sx), a, pixel=False)


_BALL = {}
BALL_RGB = {"C": (232, 52, 48), "B": (46, 122, 226), "A": (50, 50, 60), "S": (124, 62, 190)}


def ball_art(grade, n=480):
    """몬스터볼(C) · 슈퍼볼(B) · 하이퍼볼(A) · 마스터볼(S) 한 장 (RGBA, 한 번만 그린다)."""
    if grade in _BALL:
        return _BALL[grade]
    c, rad = n / 2.0, n * 0.47
    top = Image.new("RGB", (n, n), BALL_RGB[grade])
    d = ImageDraw.Draw(top)
    if grade == "B":                     # 양쪽의 빨간 띠
        for q in (-1, 1):
            d.polygon([(c + q * n * v, n * w) for v, w in ((0.20, 0.0), (0.34, 0.0), (0.52, 0.30), (0.52, 0.47), (0.40, 0.40))],
                      fill=(228, 54, 60))
    elif grade == "A":                   # 노란 H
        for q in (-1, 1):
            d.polygon([(c + q * n * v, n * w) for v, w in ((0.13, 0.0), (0.25, 0.0), (0.33, 0.5), (0.20, 0.5))], fill=(255, 204, 40))
        d.rectangle([c - n * 0.19, n * 0.15, c + n * 0.19, n * 0.245], fill=(255, 204, 40))
    elif grade == "S":                   # 분홍 점 둘과 M
        for q in (-1, 1):
            x, y, w = c + q * n * 0.29, n * 0.235, n * 0.115
            d.ellipse([x - w, y - w, x + w, y + w], fill=(244, 112, 190))
        pts = [(-0.085, 0.27), (-0.085, 0.135), (0.0, 0.225), (0.085, 0.135), (0.085, 0.27)]
        d.line([(c + n * x, n * y) for x, y in pts], fill=WHITE, width=int(n * 0.036), joint="curve")
    body = Image.new("RGB", (n, n), (240, 241, 248))
    body.paste(top.crop((0, 0, n, n // 2)), (0, 0))
    shade = Image.new("L", (n // 4, n // 4))                                  # 왼쪽 위에서 비추는 빛
    px = shade.load()
    for y in range(n // 4):
        for x in range(n // 4):
            u, v = (x * 4 - c * 0.72) / rad, (y * 4 - c * 0.62) / rad
            px[x, y] = int(255 * clamp(1.12 - 0.36 * (u * u + v * v)))
    body = ImageChops.multiply(body, Image.merge("RGB", (shade.resize((n, n), Image.BICUBIC),) * 3))
    d = ImageDraw.Draw(body)
    ink = (26, 24, 34)
    d.rectangle([0, c - n * 0.035, n, c + n * 0.035], fill=ink)
    for q, col in ((0.125, ink), (0.088, (236, 238, 246)), (0.062, (150, 154, 170)), (0.052, WHITE)):
        d.ellipse([c - n * q, c - n * q, c + n * q, c + n * q], fill=col)
    gloss = Image.new("L", (n, n))
    ImageDraw.Draw(gloss).ellipse([n * 0.20, n * 0.10, n * 0.43, n * 0.25], fill=150)
    body.paste(WHITE, (0, 0), gloss.filter(ImageFilter.GaussianBlur(n * 0.022)))
    mask = Image.new("L", (n * 2, n * 2))
    ImageDraw.Draw(mask).ellipse([(c - rad) * 2, (c - rad) * 2, (c + rad) * 2, (c + rad) * 2], fill=255)
    edge = Image.new("RGB", (n, n), ink)
    keep = Image.new("L", (n * 2, n * 2))
    q = (rad - n * 0.016) * 2
    ImageDraw.Draw(keep).ellipse([c * 2 - q, c * 2 - q, c * 2 + q, c * 2 + q], fill=255)
    edge.paste(body, (0, 0), keep.resize((n, n), Image.LANCZOS))
    edge.putalpha(mask.resize((n, n), Image.LANCZOS))
    _BALL[grade] = edge
    return edge


# ---------------------------------------------------------------- 한 마리의 재료
class Card(object):
    """연출할 포켓몬 한 마리: 서버가 준 카드와 도트. frames 가 비면 이름으로만 보여 준다."""

    def __init__(self, info, frames=(), durs=(), region="", slot=0):
        self.num = info.get("num")
        self.slot = slot                 # 몇 번째 볼인가 (그 칸에서 튀어나온다)
        self.grade = info.get("grade") if info.get("grade") in GRADE else "C"
        self.name = info.get("name") or info.get("species") or "?"
        self.gen = "%d세대" % info["gen"] if info.get("gen") else ""
        self.region = region
        self.types = list(zip(info.get("types") or [], info.get("typeIds") or []))
        self.set_art(frames, durs)

    def set_art(self, frames, durs=()):
        self.frames = list(frames)
        self.durs = list(durs) or [100] * len(self.frames)
        self.dark = []
        self.fit = 1.0
        if self.frames:
            w, h = self.frames[0].size
            self.fit = min(236.0 / max(1, h), 300.0 / max(1, w), 3.2)        # 무대에서의 배율 (논리 px)

    def frame(self, t):
        """t 초 때의 도트 (움직이는 그림)."""
        if not self.frames:
            return None
        ms = int(t * 1000) % max(1, sum(self.durs))
        for f, d in zip(self.frames, self.durs):
            if ms < d:
                return f
            ms -= d
        return self.frames[-1]

    def silhouette(self, t=0.0, col=(7, 5, 18)):
        f = self.frame(t)
        if f is None:
            return None
        out = Image.new("RGBA", f.size, tuple(col) + (0,))
        out.putalpha(f.getchannel("A"))
        return out

    def col(self, t, i=0):
        return tint_of(self.grade, t, i)

    def cols(self):
        return RAINBOW if self.grade == "S" else [GRADE[self.grade], LIGHT[self.grade], GRADE[self.grade]]


# ---------------------------------------------------------------- 장면
INTRO = 2.3
SEC = {"charge": 1.7, "gen": 0.85, "type": 0.7, "sil": 0.85, "show": 1.8}
SEC_A = {"charge": 2.5, "sil": 1.1, "show": 2.1}
SEC_S = {"charge": 3.3, "gen": 1.0, "type": 0.85, "crack": 1.35, "walk": 2.3, "show": 3.6}


def slot_x(i, size=6):
    return CX + (i - (size - 1) / 2.0) * (SLOT + 10)


def beats(grade, n_types):
    """[(장면, 초)]"""
    s = dict(SEC, **(SEC_S if grade == "S" else SEC_A if grade == "A" else {}))
    last = ("crack", "walk", "show") if grade == "S" else ("sil", "show")
    return [(b, s[b]) for b in ("charge", "gen") + ("type",) * max(1, n_types) + last]


def quake(t, hits, amp=9.0, life=0.28):
    """부딪힌 때(hits)마다 흔들렸다 잦아든다."""
    x = y = 0.0
    for i, h in enumerate(hits):
        if 0 <= t - h < life:
            a = amp * (1 - (t - h) / life) ** 2
            x += a * math.sin((t - h) * 95 + i)
            y += a * math.cos((t - h) * 121 + i * 2)
    return x, y


def shock(g, x, y, t, col, far=430, life=0.55, w=16, sy=1.0):
    """퍼지는 충격파."""
    u = t / life
    if 0 <= u < 1:
        r = far * out3(u)
        g.halo(x, y, r, col, w * (1 - u) + 2, (1 - u) ** 1.3, sy)
        g.halo(x, y, r * 0.8, WHITE, w * 0.4 * (1 - u) + 1, 0.6 * (1 - u) ** 2, sy)


def intro(g, t, T, size=6):
    """볼 여섯 개가 차례로 떨어져 튀고, 한꺼번에 반짝인 뒤 아래 칸으로 들어간다."""
    land = [0.30 + 0.11 * i for i in range(size)]
    shine, go = 1.28, 1.62
    sh = quake(t, land, 6, 0.16)
    g.begin(0.85, sh)
    lit = inout(span(t, shine - 0.1, shine + 0.12)) * (1 - span(t, go, T))
    cols = [(150, 90, 255), (255, 120, 210), (70, 120, 255)]
    g.rays(CX, 250, 460, 14, t * 0.4, cols, 0.3 + 0.45 * lit)
    g.glow(CX, 250, 300, (130, 96, 255), 0.4 + 0.3 * lit)
    for i in range(4):
        g.beam(60 + 133 * i, CX + 190 * math.sin(t * 1.5 + i * 1.7), 330, 6, 46, cols[i % 3], 0.6 * span(t, 0, 0.4))
    shock(g, CX, 282, t - shine, WHITE, 520, 0.55, 20, 0.5)
    spot = []
    for i in range(size):
        x = CX + (i - (size - 1) / 2.0) * 80
        v = t - (land[i] - 0.26)
        if v < 0:
            continue
        floor = 290
        if v < 0.26:
            y, sq = lerp(-60, floor, (v / 0.26) ** 2), 1.0
        else:
            w = v - 0.26                 # 두 번 튄다
            y = floor - (70 * math.sin(math.pi * w / 0.3) if w < 0.3 else 20 * math.sin(math.pi * (w - 0.3) / 0.18) if w < 0.48 else 0)
            sq = 1 + 0.22 * max(0.0, 1 - w / 0.09)
        u = inout(span(t, go + 0.035 * i, go + 0.035 * i + 0.42))
        x, y = lerp(x, slot_x(i, size), u), lerp(y, SLOT_Y, u) - 80 * math.sin(math.pi * u)
        spot.append((x, y, lerp(72, 46, u), sq, (v - 0.26) * 9 * (1 - span(v, 0, 0.75)) + TAU * u))
        g.glow(x, y, 64 * (1 - 0.3 * u), BALL_LIGHT["C"], 0.3 + 0.6 * lit)
        shock(g, x, floor + 34, t - land[i], (255, 236, 220), 74, 0.3, 7, 0.3)
    g.floor()
    g.add()
    for x, y, size_, sq, rot in spot:
        g.put_ball("C", x, y, size_, rot, sx=sq)
    for i in range(9):
        v = span(t, shine + 0.02 * i, shine + 0.02 * i + 0.4)
        g.star(70 + 380 * noise(i * 7), 226 + 110 * noise(i * 11), 15 * math.sin(math.pi * v), WHITE, 1.0, t)
    g.put()
    k = out3(span(t, 0.1, 0.42))
    g.text("포켓몬 뽑기", CX, 128, 50, WHITE, lerp(2.2, 1.0, k), k * (1 - span(t, go, go + 0.3)))
    g.flash(0.5 * (1 - span(t, shine, shine + 0.2)) if t >= shine else 0)


def charge(g, c, t, T):
    """볼이 제 칸에서 튀어나와 흔들리며 힘을 모은다. 등급까지 승급한 뒤 열린다."""
    ladder = LADDER[c.grade]
    first, open_ = 0.62, T - 0.42
    part = (open_ - first) / len(ladder)
    ups = [first + part * i for i in range(1, len(ladder))]
    at = sum(1 for x in ups if t >= x)
    now = ladder[at]
    col = hue(t * 0.35) if now == "S" else BALL_LIGHT[now]
    heat = clamp((at + 1.4) / 4.0) * inout(span(t, 0.3, first + 0.2))
    near = span(t, open_, T)
    sh = quake(t, [0.42] + ups, 6 + 4 * at)
    grow = span(t, open_ - 0.35, open_)
    fly = out3(span(t, 0, 0.46))
    g.begin(1.0 - 0.45 * heat, (sh[0] + 3.4 * heat * grow * math.sin(t * 90), sh[1] + 3.4 * heat * grow * math.cos(t * 77)))
    cols = RAINBOW if now == "S" else [col, mix(col, WHITE, 0.5)]
    g.rays(CX, CY, 420, 14, t * 0.5, cols, 0.75 * heat + 0.5 * near)
    g.glow(CX, CY, 150 + 90 * heat + 30 * math.sin(t * 9) * heat, col, (0.45 + 0.4 * heat) * fly)
    for i in range(46):                  # 빨려드는 빛줄기
        ph = (t * (0.9 + 0.7 * noise(i + 50)) + noise(i)) % 1.0
        an = TAU * noise(i * 3 + 1)
        r0 = lerp(370, 80, ph * ph)
        ln = (18 + 46 * ph) * (0.4 + heat)
        g.streak(CX + math.cos(an) * r0, CY + math.sin(an) * r0, CX + math.cos(an) * (r0 + ln), CY + math.sin(an) * (r0 + ln),
                 cols[i % len(cols)], 2.4, heat * (0.25 + 0.9 * ph) * (1 - near))
    shock(g, CX, CY, t - 0.42, mix(col, WHITE, 0.5), 260, 0.45, 10)
    for i, x in enumerate(ups):
        up = ladder[i + 1]
        shock(g, CX, CY, t - x, hue(t) if up == "S" else BALL_LIGHT[up], 460, 0.6, 24)
        shock(g, CX, CY, t - x - 0.08, WHITE, 380, 0.5, 8)
    size = lerp(46, 176, fly) * (1 + 0.04 * heat * math.sin(t * 11))
    x = lerp(slot_x(c.slot), CX, fly)
    y = lerp(SLOT_Y, CY, fly) - 90 * math.sin(math.pi * fly) * (1 - fly)
    rot = -(1 - fly) * 1.5 * TAU
    beat0 = max([0.5] + [q for q in ups if q <= t])
    w = t - beat0 - 0.10                 # 승급하고 나면 좌우로 까딱까딱 (잡을 때처럼). 높은 볼일수록 세게
    if 0 < w and t < open_:
        rot += (0.20 + 0.07 * at) * math.sin(w * TAU * 2.5) * (1 - 0.35 * math.cos(w * 3))
        x += 22 * rot
    for q in ups:                        # 승급하는 순간 한 바퀴 돌며 커졌다 돌아온다
        v = span(t, q - 0.04, q + 0.3)
        if 0 < v < 1:
            rot += TAU * out3(v)
            size *= 1 + 0.22 * math.sin(math.pi * v)
    g.glow(x, y, size * 0.72, col, 0.75 * heat + 0.25)
    g.glow(x, y, size * 0.58, WHITE, 0.35 * heat)
    g.floor()
    g.add(2.0)
    if near <= 0:
        g.put_ball(now, x, y, size, rot)
    else:                                # 열린다: 위아래가 벌어지고 틈에서 빛이 쏟아진다
        gap = out3(span(near, 0.0, 0.7))
        size *= 1 + 0.12 * gap
        g.glow(CX, y, 60 + 340 * gap, WHITE, 0.5 + 0.5 * gap, 0.3 + 0.7 * gap)
        g.rays(CX, y, 560 * gap + 40, 18, t, cols + [WHITE], 0.5 + 0.5 * gap, 0.7, 0.35 + 0.65 * gap)
        g.add(1.2)
        g.put_ball(now, CX - 14 * gap, y - 74 * gap, size, -0.5 * gap, "top")
        g.put_ball(now, CX, y + 30 * gap, size, 0.0, "bottom")
        g.streak(CX - 300 * gap, y - 12 * gap, CX + 300 * gap, y - 12 * gap, WHITE, 16 * (1 - gap) + 5, 1.0)
    for i in range(int(14 * heat)):
        ph = (t * 1.7 + noise(i * 5)) % 1.0
        an = TAU * noise(i * 11 + 2)
        g.glow(CX + math.cos(an) * (86 + 90 * ph), y + math.sin(an) * (86 + 80 * ph), 9 * (1 - ph) + 3, cols[i % len(cols)], 1 - ph)
    g.add(0.6)
    for q in ups:
        g.flash(0.85 * (1 - span(t, q, q + 0.22)) if t >= q else 0)
    g.flash(in3(span(t, T - 0.22, T)))


BAND = [(150, 90, 255), (255, 120, 210), (70, 120, 255), (120, 230, 255)]       # S 의 띠 (무지개는 어두우면 탁하다)


def stripes(g, t, col, a=1.0):
    """중계 화면처럼 지나가는 사선 띠."""
    for i, (y, h, v, k) in enumerate(((86, 30, 900, 0.34), (132, 8, 1250, 0.8), (352, 44, -820, 0.26), (326, 6, -1200, 0.8))):
        u = out3(span(t, 0.02 * i, 0.5))
        x = -620 + 620 * u if v > 0 else 620 - 620 * u
        drift = t * v * 0.03
        cc = (BAND[i] if col is None else col)
        g.poly([x + drift - 60, y + h, x + drift - 20, y, x + drift + 640, y, x + drift + 600, y + h], dim(cc, k), a * 0.9)


def gen(g, c, t, T):
    hit = 0.17
    sh = quake(t, [hit], 12, 0.32)
    g.begin(0.7, sh)
    col = c.col(t)
    u = span(t, 0, hit)
    g.rays(CX, CY - 8, 430, 10, 0.3 + t * 0.15, c.cols(), 0.34)
    g.glow(CX, CY - 8, 260, col, 0.5)
    if t >= hit:
        shock(g, CX, CY - 12, t - hit, LIGHT[c.grade], 460, 0.5, 20, 0.5)
        v = span(t, hit, hit + 0.5)
        g.streak(CX - 420 * out3(v), CY - 12, CX + 420 * out3(v), CY - 12, WHITE, 9 * (1 - v) + 1, 1 - v)
    g.add()
    num = "".join(ch for ch in c.gen if ch.isdigit())
    g.text(num, CX + 120 - 26 * t, CY - 6, 330, dim(BAND[0] if c.grade == "S" else col, 0.5), a=0.6 * out3(span(t, 0.05, 0.4)), shadow=False)
    stripes(g, t, None if c.grade == "S" else col)
    g.put()
    g.text(c.gen, CX, CY - 22, 82, WHITE, lerp(3.4, 1.0, in3(u)) * (1 + 0.05 * math.sin(span(t, hit, hit + 0.2) * math.pi)),
           0.25 + 0.75 * u)
    w = out3(span(t, hit + 0.04, hit + 0.3))
    g.text(c.region, CX + 60 * (1 - w), CY + 46, 30, LIGHT[c.grade], a=w, track=12)
    for i in range(20):                  # 부딪힌 자리에서 튀는 불티
        v = span(t, hit, hit + 0.35 + 0.35 * noise(i))
        if 0 < v < 1:
            an = math.pi * (noise(i * 3) * 2)
            r = 60 + 260 * out3(v) * (0.4 + noise(i * 9))
            g.glow(CX + math.cos(an) * r, CY - 12 + math.sin(an) * r * 0.5, 7 * (1 - v) + 2, LIGHT[c.grade], 1 - v)
    g.add(0.5)
    g.flash(0.9 * (1 - span(t, 0, 0.2)) ** 2)
    g.flash(0.35 * (1 - span(t, hit, hit + 0.12)) if t >= hit else 0)


# ---- 타입의 알갱이 (g, 색, 시간, 세기)
def _ember(g, col, t, a):
    for i in range(52):
        ph = (t * (0.55 + 0.7 * noise(i)) + noise(i * 3)) % 1.0
        x = W * noise(i * 7 + 1) + 26 * math.sin(t * 4 + i)
        g.glow(x, lerp(FLOOR + 60, 20, ph), (5 + 12 * noise(i * 5)) * (1 - ph * 0.7), mix((255, 240, 150), col, ph * 1.5), a * (1 - ph))
    for i in range(13):
        h = 70 + 60 * noise(i * 13) + 24 * math.sin(t * 11 + i * 1.7)
        g.glow(W * i / 12.0, FLOOR + 62, h, mix(col, (255, 210, 90), 0.25), a * 0.5, 1.2)


def _bubble(g, col, t, a):
    for i in range(7):
        g.glow(W * i / 6.0 + 30 * math.sin(t * 2 + i), FLOOR + 70 + 12 * math.sin(t * 5 + i * 2), 110, col, a * 0.5, 0.8)
    for i in range(36):
        ph = (t * (0.4 + 0.5 * noise(i)) + noise(i * 3)) % 1.0
        r = 4 + 13 * noise(i * 5)
        x, y = W * noise(i * 7 + 1) + 14 * math.sin(t * 5 + i), lerp(FLOOR + 80, 10, ph)
        g.oval(x, y, r, r, None, a * (1 - ph) * 0.9, edge=mix(col, WHITE, 0.55), w=1.6)
        g.oval(x - r * 0.35, y - r * 0.35, r * 0.2, r * 0.2, WHITE, a * (1 - ph))


def _leaf(g, col, t, a):
    for i in range(34):
        ph = (t * (0.35 + 0.4 * noise(i)) + noise(i * 3)) % 1.0
        an = TAU * noise(i * 7) + t * 2.2 + ph * 3
        r = 60 + 300 * noise(i * 5 + 1)
        x, y = CX + math.cos(an) * r, CY + math.sin(an) * r * 0.55 + 90 * (ph - 0.5)
        s, ro = 7 + 9 * noise(i * 11), t * 5 + i
        c, n = math.cos(ro), math.sin(ro)
        g.poly([x + c * s, y + n * s, x - n * s * 0.45, y + c * s * 0.45, x - c * s, y - n * s, x + n * s * 0.45, y - c * s * 0.45],
               mix(col, WHITE, 0.35 * noise(i)), a * math.sin(math.pi * ph))


def _bolt(g, col, t, a):
    beat = int(t * 15)
    for b in range(4):
        if noise(beat * 5 + b) < 0.35:
            continue
        x = W * noise(beat * 3 + b * 17)
        pts, y = [x, -10], -10
        i = 0
        while y < FLOOR + 30:
            y += 26 + 24 * noise(beat + b * 7 + i * 3)
            x += 74 * (noise(beat * 2 + b * 13 + i * 5) - 0.5)
            pts += [x, y]
            i += 1
        for q in range(0, len(pts) - 3, 2):
            g.streak(pts[q], pts[q + 1], pts[q + 2], pts[q + 3], col, 13, a * 0.8)
        g.line(pts, mix(col, WHITE, 0.8), 3, a)
        g.glow(pts[-2], FLOOR + 30, 90, col, a * 0.9, 0.5)


def _shard(g, col, t, a):
    for i in range(30):
        ph = (t * (0.5 + 0.5 * noise(i)) + noise(i * 3)) % 1.0
        an = TAU * noise(i * 7 + 2)
        r = lerp(40, 400, out3(ph))
        x, y = CX + math.cos(an) * r, CY + math.sin(an) * r * 0.8
        s, ro = 9 + 18 * noise(i * 5), an + 0.3 * math.sin(t * 6 + i)
        c, n = math.cos(ro), math.sin(ro)
        al = a * (1 - ph)
        g.poly([x + c * s, y + n * s, x - n * s * 0.28, y + c * s * 0.28, x - c * s * 0.7, y - n * s * 0.7], mix(col, WHITE, 0.55), al)
        g.poly([x + c * s, y + n * s, x + n * s * 0.28, y - c * s * 0.28, x - c * s * 0.7, y - n * s * 0.7], dim(col, 0.8), al)
    for i in range(8):
        v = (t * 1.3 + noise(i * 19)) % 1.0
        g.star(W * noise(i * 23), 30 + 340 * noise(i * 29), 15 * math.sin(math.pi * v), WHITE, a)


def _rock(g, col, t, a):
    for i in range(26):
        v = clamp((t - 0.05 * noise(i)) / 0.95)
        an = -math.pi * (0.08 + 0.84 * noise(i * 7 + 2))
        sp = 250 + 330 * noise(i * 3)
        x, y = CX + math.cos(an) * sp * v, FLOOR + 20 + math.sin(an) * sp * v * 1.5 + 620 * v * v
        s, ro, pts = 7 + 16 * noise(i * 5), t * 6 + i, []
        for q in range(6):
            rr = s * (0.7 + 0.5 * noise(i * 31 + q))
            pts += [x + math.cos(ro + q * TAU / 6) * rr, y + math.sin(ro + q * TAU / 6) * rr]
        g.poly(pts, dim(mix(col, WHITE, 0.25 * noise(i)), 0.9), a)
        g.poly(pts[:6], dim(col, 0.55), a)
    g.glow(CX, FLOOR + 30, 260, col, a * 0.6, 0.35)


def _wind(g, col, t, a):
    for i in range(26):
        ph = (t * (0.9 + 0.9 * noise(i)) + noise(i * 3)) % 1.0
        y = 20 + 380 * noise(i * 7)
        x, ln = lerp(-240, W + 60, ph), 90 + 160 * noise(i * 5)
        g.streak(x, y + 12 * math.sin(ph * 6 + i), x + ln, y + 12 * math.sin(ph * 6 + i + 0.8), mix(col, WHITE, 0.5), 4, a * 0.8 * math.sin(math.pi * ph))


def _wisp(g, col, t, a):
    for i in range(40):                  # 드래곤 · 에스퍼 · 고스트 · 악 · 독 · 페어리: 소용돌이치는 기운
        ph = (t * (0.45 + 0.4 * noise(i)) + noise(i * 3)) % 1.0
        an = TAU * noise(i * 7) + t * 3.4 + 4 * ph
        r = lerp(330, 50, ph)
        for q in range(4):
            aa = an - 0.1 * q
            g.glow(CX + math.cos(aa) * (r + 5 * q), CY + math.sin(aa) * (r + 5 * q) * 0.7, 13 - 2.4 * q, mix(WHITE, col, 0.35 + 0.2 * q),
                   a * math.sin(math.pi * ph) * (1 - 0.22 * q))


PARTICLE = {"ember": _ember, "bubble": _bubble, "leaf": _leaf, "bolt": _bolt, "shard": _shard, "rock": _rock, "wind": _wind, "wisp": _wisp}


def badge(g, x, y, text, col, size=40, scale=1.0, a=1.0):
    """타입 이름표 (비스듬한 네모)."""
    f = g.font(size * g.k)
    w, h, sl = (f.getlength(text) / g.k / 2 + size * 0.62) * scale, size * 0.72 * scale, size * 0.28 * scale
    g.poly([x - w - sl + 3, y + h + 5, x - w + sl + 3, y - h + 5, x + w + sl + 3, y - h + 5, x + w - sl + 3, y + h + 5], (6, 4, 18), 0.55 * a)
    g.poly([x - w - sl, y + h, x - w + sl, y - h, x + w + sl, y - h, x + w - sl, y + h], col, a)
    g.poly([x - w + sl * 0.1, y - h * 0.1, x - w + sl, y - h, x + w + sl, y - h, x + w + sl * 0.1, y - h * 0.1], mix(col, WHITE, 0.32), a * 0.6)
    g.put()
    g.text(text, x, y, size, WHITE, scale, a)


def typing(g, c, t, T, n):
    """n 번째 타입 (0부터)."""
    hit = 0.15
    g.begin(0.55, quake(t, [hit], 9, 0.26))
    if not c.types:
        return
    kr, tid = c.types[min(n, len(c.types) - 1)]
    col = TYPE_RGB.get(tid, GRADE["C"])
    flood = out3(span(t, 0, 0.3))
    old = TYPE_RGB.get(c.types[0][1], col) if n else None
    if old:
        g.glow(CX - 170, CY, 330, old, 0.4)
    g.glow(CX + (130 if old else 0), CY + 20, 420 * flood, col, 0.62)
    g.rays(CX, CY, 440, 12, t * 0.35, [col, mix(col, WHITE, 0.4)], 0.5 * flood)
    shock(g, CX, CY, t - hit, mix(col, WHITE, 0.5), 480, 0.5, 20)
    PARTICLE[KIND.get(tid, "wisp")](g, col, t, flood)
    g.add(0.9)
    g.put()
    two = len(c.types) > 1
    if n:
        badge(g, CX, CY - 44, c.types[0][0], TYPE_RGB.get(c.types[0][1], GRADE["C"]), 40)
    u = span(t, 0.02, hit)
    badge(g, CX, CY + (0 if not two else -44 if not n else 44), kr, col, 40 if two else 48, lerp(2.9, 1.0, in3(u)), 0.2 + 0.8 * u)
    g.text("%s  %s" % (c.gen, c.region), CX, 52, 17, LIGHT[c.grade], a=0.9)
    g.flash(0.4 * (1 - span(t, hit, hit + 0.13)) if t >= hit else 0, mix(col, WHITE, 0.6))


def _cracks():
    """가운데에서 뻗는 금: [[x, y, ...]] 열세 줄."""
    out = []
    for i in range(13):
        an = TAU * (i + 0.5 * noise(i * 3)) / 13
        pts, r = [CX, CY], 0
        while r < 470:
            r += 34 + 40 * noise(i * 17 + r)
            b = an + 0.34 * (noise(i * 29 + r) - 0.5)
            pts += [CX + math.cos(b) * r, CY + math.sin(b) * r]
        out.append(pts)
    return out


CRACKS = _cracks()


def _cut(pts, far):
    """금을 far 까지만."""
    n = max(4, int(len(pts) / 2 * clamp(far)) * 2)
    return pts[:n]


def crack(g, c, t, T):
    """S: 어두워졌다가 금이 가고 깨진다."""
    hits = (0.28, 0.56, 0.8)
    burst = 0.95
    far = sum(0.34 * out3(span(t, h, h + 0.09)) for h in hits)
    g.begin(0.16, quake(t, hits + (burst,), 13, 0.24))
    v = span(t, burst, T)
    g.glow(CX, CY, 60 + 26 * math.sin(t * 14) + 190 * far, c.col(t), 0.3 + 0.6 * far)
    if v <= 0:
        for i, p in enumerate(CRACKS):
            if far > 0:
                q = _cut(p, far)
                for j in range(0, len(q) - 3, 2):
                    g.streak(q[j], q[j + 1], q[j + 2], q[j + 3], RAINBOW[i % 6], 15, 0.7)
        g.add(1.4)
        for i, p in enumerate(CRACKS):
            if far > 0:
                q = _cut(p, far)
                g.line(q, WHITE, 3.2)
                if len(q) > 6:           # 곁가지
                    bx, by = q[4], q[5]
                    an = math.atan2(by - CY, bx - CX) + (0.7 if i % 2 else -0.7)
                    ln = 60 * far * (0.5 + noise(i))
                    g.line([bx, by, bx + math.cos(an) * ln, by + math.sin(an) * ln], WHITE, 1.8)
        g.put()
    else:
        g.rays(CX, CY, 620, 18, t * 1.2, RAINBOW, 1.0, 0.8)
        g.glow(CX, CY, 420, WHITE, 0.7 * out3(v))
        g.add()
        for i in range(13):              # 유리 조각
            p, q = CRACKS[i], CRACKS[(i + 1) % 13]
            an = TAU * (i + 0.6) / 13
            for ring, (a0, a1) in enumerate(((2, 6), (6, 10), (10, 14))):
                a1, b1 = min(a1, len(p) - 2), min(a1, len(q) - 2)
                a0 = min(a0, a1)
                mv = 560 * in3(v) * (0.7 + 0.5 * ring) + 30 * out3(v)
                pts = [p[a0], p[a0 + 1], p[a1], p[a1 + 1], q[b1], q[b1 + 1], q[min(a0, b1)], q[min(a0, b1) + 1]]
                mx, my = sum(pts[::2]) / 4, sum(pts[1::2]) / 4
                ro, ks = v * (1.6 * noise(i * 5 + ring) - 0.8) * 2, 1 - 0.25 * v
                co, si = math.cos(ro), math.sin(ro)
                moved = []
                for x, y in zip(pts[::2], pts[1::2]):
                    dx, dy = (x - mx) * ks, (y - my) * ks
                    moved += [mx + dx * co - dy * si + math.cos(an) * mv, my + dx * si + dy * co + math.sin(an) * mv]
                g.poly(moved, mix((20, 12, 46), RAINBOW[(i + ring) % 6], 0.16 + 0.2 * noise(i * 3 + ring)), 0.96)
                g.line(moved + moved[:2], mix(RAINBOW[(i + ring) % 6], WHITE, 0.6), 1.6)
        g.put()
    for h in hits:
        g.flash(0.32 * (1 - span(t, h, h + 0.12)) if t >= h else 0)
    g.flash(in3(span(t, T - 0.2, T)))


def spots(g, c, t, a=1.0, aim=0.0):
    """위에서 훑는 조명 넷. aim 이 1 이면 가운데로 모인다."""
    for i in range(4):
        x0 = 60 + 133 * i
        x1 = lerp(CX + 210 * math.sin(t * 1.3 + i * 1.7), CX, aim)
        g.beam(x0, x1, FLOOR + 14, 7, 62, c.cols()[i % len(c.cols())], a * 0.85)
    g.glow(CX, FLOOR + 6, 210, c.col(t), 0.55 * a, 0.26)


def walk(g, c, t, T):
    """S: 멀리서 걸어 나온다. 마지막에 멈춰 서고 조명이 모인다."""
    stop = T - 0.55
    u = span(t, 0.05, stop)
    near = inout(u)
    steps = 6
    hits = [0.05 + (stop - 0.05) * (i + 1) / steps for i in range(steps)]
    aim = inout(span(t, stop - 0.2, T - 0.1))
    push = in3(span(t, stop, T))
    g.begin(0.5 - 0.2 * aim, quake(t, hits, 2 + 6 * near, 0.2))
    spots(g, c, t, 0.9, aim)
    y = lerp(FLOOR - 74, FLOOR + 8, near)
    s = c.fit * lerp(0.26, 1.0, near) * (1 + 0.1 * push)
    for i, h in enumerate(hits):
        q = lerp(0.3, 1.0, (i + 1.0) / steps)
        shock(g, CX, lerp(FLOOR - 74, FLOOR + 8, inout((i + 1.0) / steps)), t - h, LIGHT["S"], 230 * q, 0.5, 9 * q, 0.24)
    im = c.silhouette(t)
    bob = abs(math.sin(math.pi * steps * u)) * 12 * near * (1 - push)
    mid = y - (im.height * s * 0.5 if im is not None else 100)
    g.glow(CX, mid, 120 + 130 * near, WHITE, 0.35 + 0.25 * near + 0.25 * aim)
    g.rays(CX, mid, 200 + 200 * near, 12, t * 0.4, RAINBOW, 0.5 * near + 0.3 * aim)
    if im is not None:
        g.lit_image(im, CX, y - bob + 2, s * 1.07, c.col(t), 1.0)
        g.add(1.2)
        g.image(im, CX, y - bob, s, anchor="mb")
    else:
        g.add(1.2)
        g.text("?", CX, mid, 150, (12, 9, 30), lerp(0.3, 1.0, near), shadow=False)
    for i in range(18):                  # 바닥 안개
        x = (W * noise(i * 7) + t * (14 + 30 * noise(i))) % (W + 160) - 80
        g.glow(x, FLOOR + 26 + 18 * noise(i * 3), 90, (120, 100, 190), 0.15, 0.3)
    g.add(1.0)
    g.flash(1 - out3(span(t, 0, 0.4)))
    g.flash(in3(span(t, T - 0.16, T)))


def sil(g, c, t, T):
    """S 가 아닐 때의 실루엣: 두근거리며 다가온다."""
    beat = abs(math.sin(t * 6.2)) ** 3
    push = in3(span(t, T - 0.3, T))
    g.begin(0.55)
    im = c.silhouette(t)
    s = c.fit * (0.86 + 0.1 * inout(t / T) + 0.03 * beat + 0.16 * push)
    y = FLOOR + 8
    mid = y - (im.height * s * 0.5 if im is not None else 100)
    spots(g, c, t, 0.5, 0.6)
    g.rays(CX, mid, 380, 12, t * 0.5, c.cols(), 0.45 + 0.25 * beat)
    g.glow(CX, mid, 170 + 40 * beat, c.col(t), 0.75)
    g.glow(CX, mid, 90, WHITE, 0.35)
    if im is not None:
        g.lit_image(im, CX, y + 2, s * 1.06, LIGHT[c.grade], 0.9)
        g.add(1.2)
        g.image(im, CX, y, s, anchor="mb")
    else:
        g.add(1.2)
        g.text("?", CX, mid, 150, (12, 9, 30), shadow=False)
    g.flash(0.9 * (1 - span(t, 0, 0.2)) ** 2)
    g.flash(in3(span(t, T - 0.14, T)))


def emblem(g, x, y, grade, t, scale=1.0, a=1.0):
    """등급 도장 (육각형)."""
    col, r = tint_of(grade, t), 31 * scale
    for rr, cc in ((r + 5, (8, 6, 22)), (r, col), (r * 0.8, (20, 14, 48))):
        g.poly([v for i in range(6) for v in (x + math.cos(TAU * i / 6 + math.pi / 6) * rr, y + math.sin(TAU * i / 6 + math.pi / 6) * rr)], cc, a)
    g.put()
    g.text(grade, x, y - 1, 36, mix(col, WHITE, 0.45), scale, a)


def show(g, c, t, T):
    """공개."""
    big = c.grade in "SA"
    stamp = 0.5
    g.begin(0.75, quake(t, [0.0, stamp], 14 if big else 8, 0.34))
    col, cols = c.col(t), c.cols()
    hot = 1 - 0.25 * out3(span(t, 0.1, 1.2))
    im = c.frame(t)
    pop = back(span(t, 0, 0.36))
    s = c.fit * lerp(1.5 if big else 1.25, 1.0, pop)
    y = FLOOR + 8 - 6 * abs(math.sin(span(t, 0.3, 0.55) * math.pi))
    mid = y - (im.height * c.fit * 0.5 if im is not None else 100)
    g.rays(CX, mid, 560, 16 if big else 12, t * 0.32, cols, (1.0 if big else 0.7) * hot, 0.62)
    if c.grade == "S":
        g.rays(CX, mid, 430, 11, -t * 0.45, [WHITE, LIGHT["S"]], 0.34 * hot, 0.3)
    g.glow(CX, mid, 290, col, 0.6 * hot)
    g.glow(CX, mid, 190, WHITE, 0.5 * (1 - span(t, 0, 0.8)) + (0.34 if big else 0.16))
    g.glow(CX, FLOOR + 8, 220, col, 0.7, 0.24)
    shock(g, CX, mid, t, WHITE, 560, 0.6, 26)
    shock(g, CX, mid, t - 0.12, col, 520, 0.7, 20)
    if big:
        shock(g, CX, FLOOR + 8, t - 0.2, LIGHT[c.grade], 420, 0.7, 14, 0.25)
    g.add()
    if im is not None:
        g.oval(CX, FLOOR + 8, im.width * c.fit * 0.36, 10, (4, 3, 14), 0.5)
        g.put()
        g.image(im, CX, y, s, anchor="mb")
        g.image(c.silhouette(t, WHITE), CX, y, s, a=1 - span(t, 0.05, 0.4), anchor="mb")
    n = {"S": 74, "A": 44, "B": 0, "C": 0}[c.grade]
    for i in range(n):                   # 색종이 (S) · 금가루 (A)
        life = t - 0.04 * noise(i * 3) - 0.9 * noise(i * 13)
        if life <= 0:
            continue
        x = W * noise(i * 7) + 26 * math.sin(life * 3 + i)
        yy = -20 + life * (150 + 130 * noise(i * 5))
        sz, ro = 4 + 5 * noise(i * 11), life * 7 + i
        w = sz * abs(math.cos(ro)) + 1
        cc = RAINBOW[i % 6] if c.grade == "S" else mix(GRADE["A"], WHITE, 0.5 * noise(i))
        g.poly([x - w, yy - sz, x + w, yy - sz + 2, x + w, yy + sz, x - w, yy + sz - 2], cc, 0.95 * (1 - span(yy, FLOOR - 20, FLOOR + 70)))
    for i in range({"S": 16, "A": 9, "B": 5, "C": 0}[c.grade]):
        v = (t * 0.9 + noise(i * 19)) % 1.0
        k = int(t * 0.9 + noise(i * 19))
        an = TAU * noise(i * 23 + k)
        r = 80 + 130 * noise(i * 29 + k * 3)
        g.star(CX + math.cos(an) * r, mid + math.sin(an) * r * 0.85, (9 + 13 * noise(i)) * math.sin(math.pi * v), WHITE, 0.95, t)
    g.put()
    plate(g, c, t, stamp)
    g.flash(1 - out3(span(t, 0, 0.42)))


def plate(g, c, t, stamp=0.5):
    """이름판: 비스듬한 띠가 미끄러져 들어오고, 등급 도장이 찍히고, 타입이 붙는다."""
    u = out3(span(t, 0.22, 0.52))
    if u <= 0:
        return
    col, y = c.col(t), 413
    x = lerp(W + 60, 0, u)
    g.poly([x + 40, y + 30, x + 62, y - 30, x + 600, y - 30, x + 600, y + 30], (10, 7, 28), 0.9)
    g.poly([x + 40, y + 30, x + 41.5, y + 26, x + 600, y + 26, x + 600, y + 30], col)
    g.poly([x + 60.5, y - 26, x + 62, y - 30, x + 600, y - 30, x + 600, y - 26], col, 0.55)
    v = span(t, 0.62, 1.05)              # 띠를 훑는 빛
    if 0 < v < 1:
        q = lerp(70, 520, v)
        g.poly([q, y + 26, q + 20, y - 26, q + 54, y - 26, q + 34, y + 26], WHITE, 0.26)
    g.put()
    size = 34 if len(c.name) <= 6 else 28 if len(c.name) <= 9 else 22
    g.text(c.name, x + 124, y, size, WHITE, anchor="lm")
    w = out3(span(t, 0.68, 0.9))
    px = W - 52
    for kr, tid in reversed(c.types):
        badge(g, px + 40 * (1 - w), y, kr, TYPE_RGB.get(tid, GRADE["C"]), 14, 1.0, w)
        px -= g.font(14 * g.k).getlength(kr) / g.k + 30
    k = span(t, stamp - 0.14, stamp)
    if k > 0:
        emblem(g, x + 86, y, c.grade, t, lerp(3.0, 1.0, in3(k)), 0.3 + 0.7 * k)


SCENES = {"charge": charge, "gen": gen, "sil": sil, "crack": crack, "walk": walk, "show": show}


LINE = ((112, 296, 104), (260, 282, 112), (408, 296, 104), (150, 430, 128), (370, 430, 128), (260, 446, 164))     # 발밑 x, y, 키


def final(g, cards, t):
    """다 열었다: 여섯 마리가 차례로 뛰어 들어온다. 마지막(가장 센 것)이 앞줄 가운데."""
    top = next((x for x in "SABC" if any(c.grade == x for c in cards)), "C")
    land = [0.28 + 0.17 * i + (0.12 if i == 5 else 0) for i in range(len(cards))]
    done = (land or [0])[-1] + 0.12
    col, cols = tint_of(top, t), RAINBOW if top == "S" else [GRADE[top], LIGHT[top]]
    g.begin(0.85, quake(t, land, 7, 0.2))
    lit = out3(span(t, done, done + 0.5))
    g.rays(CX, 300, 560, 16, t * 0.22, cols, 0.28 + 0.5 * lit)
    g.glow(CX, 300, 300, col, 0.4 + 0.25 * lit)
    for i in range(4):
        g.beam(60 + 133 * i, CX + 200 * math.sin(t * 0.9 + i * 1.7), 440, 7, 58, cols[i % len(cols)], 0.55)
    shock(g, CX, 330, t - done, WHITE, 620, 0.7, 26)
    for (x, y, _h), q, c in zip(LINE, land, cards):
        shock(g, x, y, t - q, LIGHT[c.grade], 120, 0.4, 10, 0.3)
        g.glow(x, y, 62, tint_of(c.grade, t), 0.75 * span(t, q - 0.05, q + 0.1), 0.28)
    g.add()
    for (x, y, tall), q in zip(LINE, land):      # 그림자는 한꺼번에 (도형 층은 만들 때마다 값이 든다)
        g.oval(x, y, tall * 0.42, 7, (4, 3, 14), 0.45 * span(t, q - 0.26, q))
    g.put()
    for i, ((x, y, tall), q, c) in enumerate(zip(LINE, land, cards)):
        v = span(t, q - 0.26, q)
        if v <= 0:
            continue
        side = (-1, 0, 1, -1, 1, 0)[i]
        xx, yy = x + side * 210 * (1 - v), y - (150 if side else 260) * (1 - v) ** 2 - 60 * math.sin(math.pi * v) * (1 - v)
        yy -= 10 * abs(math.sin(span(t, q + 0.02, q + 0.24) * math.pi))
        im = c.frame(t)
        if im is None:
            g.text(c.name, xx, yy - tall * 0.4, 18, a=v)
            continue
        s = min(tall / float(im.height), tall * 1.2 / im.width)
        g.image(im, xx, yy, s, anchor="mb")
        g.image(c.silhouette(t, WHITE), xx, yy, s, a=1 - span(t, q, q + 0.25), anchor="mb")
    for i in range(54 if top in "SA" else 0):
        life = t - done - 1.3 * noise(i * 13)
        if life > 0:
            x, yy, ro = W * noise(i * 7) + 26 * math.sin(life * 3 + i), -20 + life * (130 + 110 * noise(i * 5)), life * 7 + i
            sz = 4 + 4 * noise(i * 11)
            w = sz * abs(math.cos(ro)) + 1
            g.poly([x - w, yy - sz, x + w, yy - sz + 2, x + w, yy + sz, x - w, yy + sz - 2],
                   RAINBOW[i % 6] if top == "S" else mix(GRADE["A"], WHITE, 0.5 * noise(i)), 0.9 * (1 - span(yy, 420, 500)))
    g.put()
    k = span(t, done, done + 0.16)
    g.text("여섯 마리가 모였습니다", CX, 62, 36, WHITE, lerp(2.4, 1.0, in3(k)), k)
    n = [(x, sum(1 for c in cards if c.grade == x)) for x in "SABC"]
    n = [x for x in n if x[1]]
    a = out3(span(t, done + 0.2, done + 0.5))
    for i, (x, many) in enumerate(n):
        cx = CX + (i - (len(n) - 1) / 2.0) * 92
        emblem(g, cx - 15, 112, x, t, 0.56, a)
        g.text(str(many), cx + 20, 112, 22, WHITE, a=a)
    g.text("기술과 도구를 고르고 상대를 찾아 보세요", CX, 502, 15, (196, 186, 240), a=a, bold="Bold")
    g.flash(0.6 * (1 - span(t, done, done + 0.25)) if t >= done else 0)


TRAY = {"crack": 0.0, "walk": 0.0}       # 아래 칸과 단추를 감추는 장면 (S 의 암전)


def tray(g, slots, size=6, label="모두 열기", a=1.0, t=0.0, top="", busy=None, boxes=True, balls=True):
    """아래 여섯 칸과 단추. slots = [(등급, 도트 또는 None, 이름)] - 연 것만. busy 는 지금 여는 칸 (볼이 무대에 나가 있다).
    boxes 가 거짓이면 단추만, balls 가 거짓이면 아직 안 연 칸의 볼을 안 그린다."""
    for i in range(size if boxes else 0):
        x = slot_x(i, size)
        r = SLOT / 2.0
        have = slots[i] if i < len(slots) else None
        col = GRADE.get(have[0], GRADE["C"]) if have else (150, 130, 240) if i == busy else (58, 48, 104)
        cut = 9
        shape = [x - r + cut, SLOT_Y - r, x + r, SLOT_Y - r, x + r, SLOT_Y + r - cut, x + r - cut, SLOT_Y + r, x - r, SLOT_Y + r,
                 x - r, SLOT_Y - r + cut]
        g.poly(shape, mix((16, 11, 38), col, 0.2 if have else 0.06), 0.92 * a)
        g.line(shape + shape[:2], col, 2.4 if have else 1.6, a)
    x0, y0, x1, y1 = BTN
    g.poly([x0 + 10, y0, x1, y0, x1, y1 - 10, x1 - 10, y1, x0, y1, x0, y0 + 10], (52, 42, 108), 0.95 * a)
    g.line([x0 + 10, y0, x1, y0, x1, y1 - 10, x1 - 10, y1, x0, y1, x0, y0 + 10, x0 + 10, y0], (120, 104, 214), 1.8, a)
    g.put()
    for i in range(size if boxes else 0):
        x = slot_x(i, size)
        if i < len(slots):
            _grade, im, name = slots[i]
            if im is not None:
                g.image(im, x, SLOT_Y, min(60.0 / im.width, 60.0 / im.height), a=a, pixel=False)
            else:
                g.text(name[:4], x, SLOT_Y, 14, a=a)
        elif i != busy and balls:
            g.put_ball("C", x, SLOT_Y, 46, a=a)
    g.text(label, CX, (y0 + y1) / 2.0, 17, a=a, bold="Bold")
    if top:
        g.text(top, CX, 22, 13, (176, 166, 226), a=a, bold="Bold")


def compose(g, beat, t, T=1.0, card=None, nth=0, cards=(), size=6, slots=(), label="모두 열기", top=""):
    """한 장을 다 그려 그림(RGB)을 돌려준다. beat 가 None 이면 바탕과 칸만. nth 는 몇 번째 타입인가, cards 는 final 의 여섯."""
    busy = card.slot if card is not None and beat not in (None, "intro", "final") else None
    g.under = lambda: tray(g, slots, size, label, TRAY.get(beat, 1.0), t, top, busy, beat != "final", beat != "intro")
    if beat is None:
        g.begin()
    elif beat == "intro":
        intro(g, t, T, size)
    elif beat == "final":
        final(g, cards, t)
    elif beat == "type":
        typing(g, card, t, T, nth)
    else:
        SCENES[beat](g, card, t, T)
    g.floor()
    return g.done()
