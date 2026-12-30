# -*- coding: utf-8 -*-
"""관장 등장 연출 — 배틀 장면 전체에 그리는 것 (WhiteSna 시즌 7 개편).

예전 등장 연출(entrySprite, ui_gym_battle)은 관장이 서는 자리에만 도는 움직이는 그림이었다. 이것은 장면을 통째로
덮는다: 어둠이 내리고 → 큰 포털과 눈빛 → 그 자리에서 얼굴부터 발끝까지 스르륵 드러나고(크기 · 자리는 처음부터 그대로)
뒤로 두 포켓몬의 그림자가 떠오른다 → 이름과 우승 기록이 하나씩 새겨지고 → 볼을 쥐는 순간 어둠이 터지며 배틀이 드러난다. 누르면 건너뛴다.

  · `Stage(art, spec).render(sw, sh, t)` 는 시각 t(초)의 한 장(RGBA)을 준다. **창도 Tk 도 모른다** - 같은 t 면 늘 같은
    그림이다 (검사와 미리보기가 창 없이 본다).
  · `Player` 가 배틀 창의 캔버스에 튼다. 시계를 보고 그리므로 느린 PC 에서는 장을 건너뛸 뿐 길어지지 않는다.

그리는 칸은 장면 크기와 상관없이 높이 LH 칸이고, 마지막에 장면 크기로 키운다 (도트 느낌 · 늘 같은 셈).

spec 은 서버의 관장 자료(tools/build_gyms.py FIXED 의 entryScene)다:

    {"style": "abyss", "art": 그림 이름, "foot": [x, y], "eyes": [[x, y], [x, y]], "ball": [x, y],
     "cells": {"idle": [[x, y, w, h], ...], "toss": [...], "glow": [...], "left": [...], "right": [...]},
     "name": "WhiteSna", "role": "트레이너의 정점", "lines": ["시즌 2 챔피언", ...]}

모르는 style 이면 틀지 않는다 (supported) - 나중에 새 연출이 생겨도 이 판의 앱은 예전 연출로 돈다.
"""
import math
import random
import time
import tkinter as tk

from PIL import Image, ImageChops, ImageDraw, ImageTk

from . import arche_art, config
from .ui_common import run_async

STYLES = ("abyss",)

LH = 184                    # 그리는 칸의 높이 (인물 150칸 + 머리 위 불꽃)
MIN_LW = 360                # 이보다 좁아지면 글이 인물과 겹친다 - 대신 높이를 늘린다
FRAME_MS = 33

# 시각표 (초)
DARK = 0.34                 # 어둠이 다 내렸다
PORTAL = (0.28, 0.95)       # 포털이 열린다
EYES = 0.88                 # 포털 안에서 눈빛
APPEAR = (1.08, 2.45)       # 눈빛이 뜬 자리에서 주인공이 스르륵 드러난다
SHADOWS = (1.75, 2.05)      # 뒤의 두 포켓몬이 떠오르기 시작한다 (하나에 SHADOW_FADE 초)
SHADOW_FADE = 0.75
NAME = 2.55
LINES = (2.80, 3.62)        # 우승 기록이 새겨지는 동안
TOSS = (2.95, 4.10)         # 볼을 던졌다 받는다
GRIP = 4.16                 # 볼을 쥔다 - 어둠이 터진다
BURST = 4.24
END = 4.80

VOID = (7, 4, 14)
DEEP = (26, 13, 52)
MID = (91, 43, 184)
RING = (155, 92, 255)
LILAC = (214, 190, 255)
WHITE = (255, 255, 255)
GOLD = (255, 211, 96)
SHADE = (13, 8, 24)

HINT = "누르면 건너뜁니다"
CROWN = ("x....x....x", "xx..xxx..xx", "xxxxxxxxxxx", "xxxxxxxxxxx", ".xxxxxxxxx.", "...........", ".xxxxxxxxx.")


def supported(spec):
    """이 앱이 틀 수 있는 연출인가 (모르는 종류 · 재료가 빠진 자료는 예전 연출로)."""
    return (isinstance(spec, dict) and spec.get("style") in STYLES and bool(spec.get("art"))
            and all((spec.get("cells") or {}).get(k) for k in ("idle", "toss", "glow", "left", "right")))


def _span(t, a, b):
    return 0.0 if t <= a else 1.0 if t >= b else (t - a) / float(b - a)


def _out(k):
    return 1.0 - (1.0 - k) ** 3


def _soft(k):
    return k * k * (3.0 - 2.0 * k)


def _mix(a, b, k):
    return tuple(int(round(x + (y - x) * k)) for x, y in zip(a, b))


def logical(sw, sh):
    """장면 크기 → 그리는 칸 (폭, 높이). 비율은 그대로."""
    sw, sh = max(1, sw), max(1, sh)
    lw = int(round(LH * sw / float(sh)))
    return (lw, LH) if lw >= MIN_LW else (MIN_LW, max(LH, int(round(MIN_LW * sh / float(sw)))))


class Stage(object):
    """연출 하나의 재료를 들고 있다가 시각마다 한 장을 그린다."""

    def __init__(self, art, spec):
        art = art.convert("RGBA")
        self.spec = spec
        cut = lambda c: art.crop((c[0], c[1], c[0] + c[2], c[1] + c[3]))      # noqa: E731
        cells = spec["cells"]
        self.idle = [cut(c) for c in cells["idle"]]
        self.toss = [cut(c) for c in cells["toss"]]
        self.glow = [cut(c) for c in cells["glow"]]
        self.foot = tuple(spec.get("foot") or (self.idle[0].width / 2.0, self.idle[0].height))
        self.eyes = [tuple(e) for e in spec.get("eyes") or ()]
        self.ball = tuple(spec.get("ball") or (self.foot[0], self.foot[1] * 0.5))
        self.veil = self._veil(self.idle[0].size)
        self.shadows = [self._shadow(cut(cells[k][0])) for k in ("left", "right")]
        self.swirl = [self._swirl(i / 12.0) for i in range(12)]
        rnd = random.Random(7)
        self.sparks = [(rnd.random(), rnd.random(), rnd.random(), rnd.random()) for _ in range(70)]
        self.jag = [rnd.uniform(-1, 1) for _ in range(64)]
        self._bg = {}
        self._texts = {}

    # ---------------- 재료 ----------------
    @staticmethod
    def _shadow(im):
        """(그림자, 원래 빛깔). 그림자는 거의 검고 가장자리에만 보랏빛이 돈다."""
        a = im.getchannel("A").point(lambda v: 255 if v > 110 else 0)
        w, h = im.width + 4, im.height + 4
        big = Image.new("L", (w, h), 0)
        big.paste(a, (2, 2))
        edge = big
        for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1)):
            edge = ImageChops.lighter(edge, ImageChops.offset(big, dx, dy))
        dark = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dark.paste(_mix(MID, RING, 0.6) + (255,), (0, 0), edge)
        inner = Image.new("RGBA", (w, h), SHADE + (255,))
        pic = Image.new("RGBA", (w, h), SHADE + (255,))
        pic.paste(im, (2, 2), im)
        dark.paste(Image.blend(inner, pic, 0.22), (0, 0), big)
        lit = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        lit.paste(LILAC + (255,), (0, 0), edge)
        lit.paste(pic, (0, 0), big)
        return dark, lit

    def _veil(self, size):
        """드러나는 차례 (0 먼저 ~ 255 나중). 눈에서 시작해 머리와 몸을 지나 발끝이 마지막이다."""
        w, h = size
        ey = sum(e[1] for e in self.eyes) / len(self.eyes) if self.eyes else h * 0.3
        far = max(ey, self.foot[1] - ey, 1.0)
        im = Image.new("L", size)
        im.putdata([min(255, int(255 * math.hypot((x - self.foot[0]) * 0.6, y - ey) / far)) for y in range(h) for x in range(w)])
        return im

    @staticmethod
    def _swirl(phase, n=120, arms=5):
        """포털 안의 소용돌이 (정사각, phase 0~1 이 한 바퀴의 1/arms)."""
        im = Image.new("RGB", (n, n), VOID)
        d = ImageDraw.Draw(im)
        c = n / 2.0
        for k in range(arms):
            base = 2 * math.pi * (k + phase) / arms
            for col, wide in ((DEEP, 0.62), (_mix(DEEP, MID, 0.55), 0.26)):
                a, b = [], []
                for i in range(13):
                    r = c * 1.05 * (0.16 + 0.84 * i / 12.0)
                    ang = base + 2.3 * i / 12.0
                    half = wide * (i / 12.0) ** 0.8 * 0.5
                    a.append((c + r * math.cos(ang - half), c + r * math.sin(ang - half)))
                    b.append((c + r * math.cos(ang + half), c + r * math.sin(ang + half)))
                d.polygon(a + b[::-1], fill=col)
        return im

    def _backdrop(self, w, h):
        """어둠 바탕 (가운데 뒤에서 번지는 보랏빛, 바닥)."""
        im = self._bg.get((w, h))
        if im is None:
            im = Image.new("RGB", (w, h), VOID)
            d = ImageDraw.Draw(im)
            cx, cy = w / 2.0, h * 0.50
            for i in range(9):
                k = 1.0 - i / 9.0
                rx, ry = w * 0.52 * k, h * 0.72 * k
                d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=_mix(VOID, DEEP, (i + 1) / 9.0 * 0.95))
            fy = h - 22
            d.rectangle((0, fy, w, h), fill=_mix(VOID, DEEP, 0.25))
            for i in range(5):
                k = 1.0 - i / 5.0
                d.ellipse((cx - w * 0.40 * k, fy + 8 - 15 * k, cx + w * 0.40 * k, fy + 8 + 15 * k),
                          fill=_mix(VOID, MID, 0.10 + 0.08 * i))
            self._bg = {(w, h): im}                    # 창 크기를 바꾸면 새로 (하나만 든다)
            self._texts = {}
        return im

    def text(self, s, px, color, edge=VOID):
        """테두리를 두른 도트 글자 (RGBA). 같은 글은 한 번만 그린다."""
        key = (s, px, color)
        im = self._texts.get(key)
        if im is None:
            f = arche_art.font(px)
            x1, y1, x2, y2 = f.getbbox(s)
            o = max(1, px // 11)
            im = Image.new("RGBA", (x2 - x1 + 2 * o, y2 - y1 + 2 * o), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.fontmode = "1"                           # 뭉개지지 않게 (도트 글꼴)
            for dx in (-o, 0, o):
                for dy in (-o, 0, o):
                    d.text((o - x1 + dx, o - y1 + dy), s, font=f, fill=edge + (255,))
            d.text((o - x1, o - y1), s, font=f, fill=color + (255,))
            self._texts[key] = im
        return im

    # ---------------- 한 장 ----------------
    def render(self, sw, sh, t):
        """시각 t 의 장면 (sw x sh, RGBA). 비어 있는 곳(알파 0)으로 진짜 배틀 장면이 비친다."""
        w, h = logical(sw, sh)
        if t < DARK:
            out = self._falling(w, h, t)
        else:
            world = self._world(w, h, min(t, GRIP))
            dx, dy = self._shake(t)
            out = Image.new("RGBA", (w, h), VOID + (255,))
            out.paste(world, (dx, dy))
            if t >= GRIP:
                self._burst(out, w, h, t)
        return out.resize((max(1, sw), max(1, sh)), Image.NEAREST)

    def _shake(self, t):
        """볼을 쥐어 어둠이 터질 때만 흔들린다."""
        k = 1.0 - _span(t, GRIP, GRIP + 0.4)
        if t < GRIP or k <= 0:
            return 0, 0
        n = int((t - GRIP) / 0.04)
        return int(round(6 * k * (1 if n % 2 else -1) * 0.7)), int(round(6 * k * (-1 if n % 2 else 1)))

    def _falling(self, w, h, t):
        """위아래에서 어둠이 내려와 닫힌다."""
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        reach = (h / 2.0 + 14) * _out(_span(t, 0.0, DARK * 0.9))
        for col, lag in ((MID, 5), (VOID, 0)):
            r = reach + lag - 6
            top, bot = [(0, 0)], [(0, h)]
            for i in range(33):
                x = w * i / 32.0
                j = self.jag[i] * 7
                top.append((x, r + j))
                bot.append((x, h - r + self.jag[63 - i] * 7))
            d.polygon(top + [(w, 0)], fill=col + (255,))
            d.polygon(bot + [(w, h)], fill=col + (255,))
        return im

    def _world(self, w, h, t):
        im = self._backdrop(w, h).copy()
        d = ImageDraw.Draw(im)
        cx, floor = w / 2.0, h - 6
        flash = _span(t, GRIP - 0.10, GRIP)            # 볼을 쥐기 직전 - 모든 것이 밝아진다
        self._draw_portal(im, d, cx, h, t)
        self._draw_sparks(d, w, h, t)
        self._draw_shadows(im, cx, w, floor, t, flash)
        k = _span(t, APPEAR[1] - 0.25, APPEAR[1] + 0.45)     # 다 드러나면 발밑에서 파문이 한 번 번진다
        if 0 < k < 1:
            rx, fy = 40 + 130 * _out(k), self._foot_y(h)
            d.ellipse((cx - rx, fy - rx * 0.13, cx + rx, fy + rx * 0.13), outline=_mix(RING, DEEP, k), width=2)
        self._draw_body(im, cx, h, t, flash)
        self._draw_mist(d, w, h, t)
        self._draw_texts(im, d, w, h, t)
        if flash:
            bx, by = self._ball_at(cx, h)
            r = 2 + 15 * flash
            for rr, col in ((r, LILAC), (r * 0.55, WHITE)):
                d.ellipse((bx - rr, by - rr, bx + rr, by + rr), fill=col)
            for i in range(8):
                a = math.pi * i / 4.0 + 0.2
                d.line((bx, by, bx + math.cos(a) * r * 3.4, by + math.sin(a) * r * 3.4), fill=WHITE)
        for y in (0, h - 5):                           # 위아래 검은 띠
            d.rectangle((0, y, w, y + 5), fill=(0, 0, 0))
        hint = self.text(HINT, 11, (150, 138, 178))
        im.paste(hint, (w - hint.width - 6, h - hint.height - 7), hint)
        return im

    def _draw_portal(self, im, d, cx, h, t):
        k = _out(_span(t, *PORTAL))
        if k <= 0:
            return
        beat = math.sin(math.pi * _span(t, APPEAR[0] - 0.1, APPEAR[1] + 0.3)) ** 2     # 드러나는 동안 천천히 밝아졌다 잦아든다
        rx, ry = 62 * k + 5 * beat, (h * 0.485) * k + 3 * beat
        cy = h * 0.49
        for grow, col in ((5, _mix(MID, RING, beat)), (2, _mix(RING, LILAC, beat)), (-2, MID)):
            d.ellipse((cx - rx - grow, cy - ry - grow, cx + rx + grow, cy + ry + grow), fill=col)
        rx, ry = rx - 5, ry - 5
        if rx < 3 or ry < 3:
            return
        size = (int(rx * 2), int(ry * 2))
        tex = self.swirl[int(t * 14) % len(self.swirl)].resize(size, Image.NEAREST)
        mask = Image.new("L", size, 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size[0] - 1, size[1] - 1), fill=255)
        im.paste(tex, (int(cx - rx), int(cy - ry)), mask)

    def _draw_sparks(self, d, w, h, t):
        cx, cy = w / 2.0, h * 0.49
        pull = t < APPEAR[0]
        for a, b, c, e in self.sparks:
            if pull:                                   # 포털로 빨려 든다
                k = (t * (0.7 + 0.6 * b) + c) % 1.0
                ang, r = a * 2 * math.pi, (1.0 - k) * w * 0.46
                x, y = cx + r * math.cos(ang), cy + r * 0.6 * math.sin(ang)
            else:                                      # 바닥에서 피어오른다
                k = (t * (0.35 + 0.5 * b) + c) % 1.0
                x, y = w * a + 5 * math.sin(t * 3 + e * 6), h * (1.02 - k * 0.95)
            col = _mix(RING, VOID, k * 0.8 if not pull else 0.75 - k * 0.75)
            x, y, s = int(x), int(y), 1 if e < 0.7 else 2
            d.rectangle((x, y, x + s - 1, y + s - 1), fill=col)

    def _draw_shadows(self, im, cx, w, floor, t, flash):
        gap = min(w * 0.225, 128)
        for i, (dark, lit) in enumerate(self.shadows):
            k = _soft(_span(t, SHADOWS[i], SHADOWS[i] + SHADOW_FADE))
            if k <= 0:
                continue
            pic = Image.blend(dark, lit, min(1.0, flash * 0.9)) if flash else dark
            if k < 1:
                pic = pic.copy()
                pic.putalpha(pic.getchannel("A").point(lambda v, k=k: int(v * k)))
            x = cx + (gap if i else -gap) - pic.width / 2.0
            im.paste(pic, (int(x), int(floor - pic.height)), pic)

    @staticmethod
    def _foot_y(h):
        """발이 닿는 높이."""
        return h - 7

    def _ball_at(self, cx, h):
        return cx + self.ball[0] - self.foot[0], self._foot_y(h) + self.ball[1] - self.foot[1]

    def _draw_body(self, im, cx, h, t, flash):
        """주인공. 눈빛이 먼저 뜨고, 그 자리에서 얼굴부터 발끝까지 스르륵 드러난다 (크기와 자리는 바뀌지 않는다)."""
        x0, y0 = cx - self.foot[0], self._foot_y(h) - self.foot[1]
        k = _span(t, *APPEAR)
        if k > 0:
            fr = self.idle[int(t * 11) % len(self.idle)]
            if TOSS[0] <= t:
                fr = self.toss[min(len(self.toss) - 1, int(_span(t, *TOSS) * len(self.toss)))]
            if t >= GRIP - 0.05:
                fr = self.glow[0]
            a = fr.getchannel("A")
            bright = max(0.80 * _soft(_span(t, APPEAR[0] - 0.10, APPEAR[1])), flash)     # 윤곽이 먼저, 빛깔이 뒤따른다
            if bright < 1:
                fr = Image.blend(Image.new("RGBA", fr.size, SHADE + (255,)), fr, bright)
            if k < 1:                                  # 걷히는 끝이 넓게 번져서 선이 보이지 않는다
                edge = 1.9 * k
                a = ImageChops.multiply(a, self.veil.point(
                    lambda v, e=edge: int(255 * _soft(min(1.0, max(0.0, (e - v / 255.0) / 0.9))))))
            if bright < 1 or k < 1:
                fr = fr.copy()
                fr.putalpha(a)
            im.paste(fr, (int(round(x0)), int(round(y0))), fr)
        glint = _span(t, EYES, EYES + 0.10) * (1.0 - _span(t, APPEAR[1] - 0.15, APPEAR[1] + 0.25))
        if glint > 0:
            d = ImageDraw.Draw(im)
            flare = 1.0 - _span(t, EYES + 0.05, EYES + 0.40)     # 처음 뜰 때 옆으로 길게 번쩍인다
            for ex, ey in self.eyes:
                x, y = x0 + ex, y0 + ey
                d.line((x - 2 - 26 * flare, y, x + 2 + 26 * flare, y), fill=_mix(DEEP, RING, glint))
                d.line((x - 2, y, x + 2, y), fill=_mix(DEEP, WHITE, glint))

    def _draw_mist(self, d, w, h, t):
        """바닥에서 일렁이는 검보라 불길."""
        k = _span(t, APPEAR[0], APPEAR[1])
        if k <= 0:
            return
        for col, tall, sp, seed in ((_mix(VOID, MID, 0.42), 24, 2.1, 0.0), (_mix(VOID, DEEP, 0.75), 15, 3.0, 1.7)):
            pts = [(0, h)]
            x = 0
            while x <= w + 6:
                far = min(1.0, abs(x - w / 2.0) / (w * 0.5))      # 가운데(인물)는 낮게
                v = (math.sin(x * 0.11 + t * sp * 2 + seed) + math.sin(x * 0.053 - t * sp + seed * 2) + 2) / 4.0
                pts.append((x, h - 5 - tall * k * v * (0.25 + 0.75 * far)))
                x += 6
            d.polygon(pts + [(w, h)], fill=col)

    def _draw_texts(self, im, d, w, h, t):
        spec = self.spec
        wide = w >= 470
        if t >= NAME and spec.get("name"):
            k = _out(_span(t, NAME, NAME + 0.22))
            hot = 1.0 - _span(t, NAME, NAME + 0.30)
            name = self.text(spec["name"], 33 if wide else 22, _mix(WHITE, LILAC, 0.0 if hot > 0.5 else 0.25))
            x, y = int(12 - 26 * (1 - k)), int(h * 0.30)
            role = self.text(spec.get("role") or "", 11, GOLD) if spec.get("role") else None
            if role:
                im.paste(role, (x + 1, y - role.height - 4), role)
            im.paste(name, (x, y), name)
            ly = y + name.height + 3
            d.line((x + 1, ly, x + (name.width + 18) * _out(_span(t, NAME + 0.08, NAME + 0.45)), ly), fill=RING, width=2)
        lines = list(spec.get("lines") or ())
        px = 22 if wide else 11
        row = px + 7
        top = int(h * 0.52 - row * len(lines) / 2.0)
        for i, s in enumerate(lines):
            at = LINES[0] + (LINES[1] - LINES[0]) * i / float(max(1, len(lines) - 1))
            if t < at:
                break
            k = _out(_span(t, at, at + 0.16))
            hot = 1.0 - _span(t, at, at + 0.26)
            color = _mix(GOLD, WHITE, 1.0 if hot > 0.6 else 0.5 if hot > 0.2 else 0.0)
            im_s = self.text(s, px, color)
            y = top + row * i
            x = int(w - 12 - im_s.width + 22 * (1 - k))
            if hot > 0:                                # 새겨지는 순간의 빛줄기
                d.line((w * (0.62 + 0.38 * (1 - hot)), y + im_s.height / 2, w, y + im_s.height / 2),
                       fill=_mix(DEEP, LILAC, hot), width=2)
            im.paste(im_s, (x, y), im_s)
            self._crown(d, x - (17 if wide else 14), y + im_s.height // 2 - 4, color)

    @staticmethod
    def _crown(d, x, y, color):
        d.rectangle((x - 1, y - 1, x + 11, y + 7), fill=VOID)
        for r, line in enumerate(CROWN):
            for c, v in enumerate(line):
                if v == "x":
                    d.point((x + c, y + r), fill=color)

    def _burst(self, out, w, h, t):
        """볼 자리에서 어둠이 찢겨 나간다. 구멍(알파 0)으로 진짜 배틀 장면이 드러난다."""
        d = ImageDraw.Draw(out)
        bx, by = self._ball_at(w / 2.0, h)
        if t < BURST:
            d.rectangle((0, 0, w, h), fill=WHITE + (255,))
            return
        k = _span(t, BURST, END)
        far = math.hypot(max(bx, w - bx), max(by, h - by)) + 40
        r = 14 + far * _out(k)
        n = len(self.jag)
        for grow, jag, col in ((26, 1.0, MID + (255,)), (15, 0.8, RING + (255,)), (7, 0.6, WHITE + (255,)),
                               (0, 0.6, (0, 0, 0, 0))):
            pts = []
            for i in range(n):
                a = 2 * math.pi * i / n
                rr = r + grow * (1 - k * 0.6) + self.jag[i] * jag * (6 + 0.09 * r)
                pts.append((bx + rr * math.cos(a), by + rr * math.sin(a)))
            d.polygon(pts, fill=col)


class Player(object):
    """배틀 창(ui_gym_battle.GymBattleWindow)의 장면 위에 연출을 튼다.

    한 장을 그리는 데 4ms, 맥의 Tk 가 창을 다시 그리는 데 25~45ms 가 든다 (무엇이 바뀌든 창 전체를 그린다 -
    플라티나 테마가 가장 느리다). 그래서 초당 20~30장이다. 캔버스 위에 덮개를 따로 얹어도 같았다 (2026-12-30 잼).

    end()  다 돌았거나 건너뛰었다 - 판을 시작한다 (한 번만)
    fail() 재료를 못 받았거나 못 읽었다 - 예전 연출로 (한 번만)
    """

    def __init__(self, win, spec, load, end, fail):
        self.win, self.end, self.fail = win, end, fail
        self.stage = self.photo = self.item = self.t0 = None
        self.done = False
        run_async(win.root, lambda: Stage(load(), spec), self._ready)

    def _ready(self, stage, err):
        if self.done or not self.win.alive:
            return
        if err or stage is None:
            return self._finish(self.fail)
        self.stage = stage
        self.place()
        self._step()

    def now(self):
        return 0.0 if self.t0 is None else time.monotonic() - self.t0

    def place(self):
        """장면을 새로 지었다(창 크기를 바꿨다) - 새 크기로 맨 위에 다시 얹는다."""
        if self.done or self.stage is None:
            return
        cv = self.win.cv
        self.item = cv.create_image(0, 0, anchor="nw")
        cv.tag_bind(self.item, "<Button-1>", lambda _e: self.skip())
        self._draw()

    def _draw(self):
        win, cv, t = self.win, self.win.cv, self.now()
        # 어둠이 터질 때 드러나는 장면에 관장이 서 있어야 한다
        cv.itemconfigure(win.trainer_item, state="normal" if t >= GRIP else "hidden")
        self.photo = ImageTk.PhotoImage(self.stage.render(win.sw, win.sh, t))
        cv.itemconfigure(self.item, image=self.photo)
        cv.tag_raise(self.item)

    def _step(self):
        if self.done or not self.win.alive:
            return
        if self.t0 is None:
            self.t0 = time.monotonic()
        if self.now() >= END:
            return self._finish(self.end)
        began = time.monotonic()
        try:
            self._draw()
        except Exception as e:                              # noqa: BLE001 - 연출이 틀렸다고 배틀을 막지 않는다
            config.log("등장 연출을 그리지 못했습니다: %s" % e)
            return self._finish(self.end)
        self.win.later(max(8, FRAME_MS - int((time.monotonic() - began) * 1000)), self._step)

    def skip(self):
        self._finish(self.end)

    def _finish(self, cont):
        if self.done:
            return
        self.stop()
        if self.win.alive:
            cont()

    def stop(self):
        """그림을 놓는다 (창을 닫을 때도 - Tk 스레드에서)."""
        self.done = True
        try:
            if self.item is not None:
                self.win.cv.delete(self.item)
        except tk.TclError:                                 # 창이 이미 없어졌다
            pass
        self.photo = self.stage = self.item = None
