# -*- coding: utf-8 -*-
"""창들이 같이 쓰는 것 — 색, 글꼴, 조각 위젯, 비동기 호출.

생김새는 '각진 게임 창' 이다. 둥근 모서리와 그림자 blur 는 쓰지 않는다.
tkinter 가 그대로 그릴 수 있는 것만 쓰기 위해서다.

    테두리      2px 단색 (highlightthickness)
    버튼        아래로 눌린 사각 그림자 (사각형 두 장)
    라벨        왼쪽에 금색 3px 막대
    강조        몬스터볼 빨강은 머리띠와 위험한 동작에만
"""
import bisect
import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk

from . import platform_os as PLAT
from . import skins

# ---------------------------------------------------------------- 색
INK = "#0d1017"          # 가장 어두운 바닥 (입력칸, 액자 안)
BG = "#131722"           # 창 바탕
BG2 = "#1b2030"          # 패널
BG3 = "#262d42"          # 올라온 요소 (보조 버튼)
BG4 = "#323b56"          # 눌림/호버
LINE = "#2a3147"         # 약한 경계
LINE2 = "#39415e"        # 진한 경계 (창 테두리)

FG = "#f2f4fb"
FG_DIM = "#8e97b3"
FG_FAINT = "#6f7794"

RED = "#e8483f"          # 몬스터볼 빨강
RED_DARK = "#c93a32"
RED_SHADOW = "#6e211c"
ACCENT = "#ffc043"       # 금색 (주 버튼, 라벨 마커)
ACCENT_DARK = "#2a1f08"
ACCENT_SHADOW = "#7a5410"
ACCENT_SOFT = "#241a08"  # 선택된 카드 바탕
ACCENT_TEXT = "#ffe6b8"

DANGER = "#ff6b6b"
DANGER_BG = "#2a1a1e"
DANGER_LINE = "#5a2f3a"
GOOD = "#5fd97a"
DISABLED_BG = "#2a2f3f"      # 못 누르는 버튼
DISABLED_SHADOW = "#1a1e2a"
DISABLED_FG = "#6a7183"
SHINY = "#ffd447"
INFO = "#6fb3ff"
PINK = "#ff8fb1"

TIP_BG = "#0e1219"
TIP_FG = "#f2f4fb"
TIP_SHINY = SHINY

# ---------------------------------------------------------------- 글꼴
# 이 OS 의 기본 한글 글꼴은 platform_os 가 뒤에 붙여 준다. 앞쪽은 어느
# OS 에서든 깔아 두면 더 나은 것들이라 순서를 안 바꾼다 - 윈도우에서
# 뽑히는 글꼴이 예전과 같아야 한다.
_FAMILY_CANDIDATES = (["Noto Sans KR", "Pretendard", "SUIT", "IBM Plex Sans KR",
                       "나눔고딕"]
                      + PLAT.font_candidates())
_LIGHT_CANDIDATES = ["Noto Sans KR DemiLight", "Noto Sans KR Light",
                     "맑은 고딕 Semilight"]
_BLACK_CANDIDATES = ["Noto Sans KR Black", "Black Han Sans"]
_MEDIUM_CANDIDATES = ["Noto Sans KR Medium", "Pretendard Medium"]

FAMILY = "맑은 고딕"
FAMILY_LIGHT = FAMILY
FAMILY_MEDIUM = FAMILY
FAMILY_BLACK = FAMILY

# 본문 크기. 나머지는 전부 여기서 몇 pt 위아래로만 잡는다.
#
# 맥은 한 단계 크게 간다. 같은 pt 라도 맥 글꼴이 눈에 더 작게 앉아서,
# 10pt 본문이 한글로는 확실히 작았다. 윈도우(맑은 고딕)는 지금 크기가
# 맞으므로 건드리지 않는다 - 거기서 키우면 반대로 넘친다.
PLATFORM_PT = 12 if sys.platform == "darwin" else 10

# 글자 크기 (2.0, 게시판 #359·#364 '글씨가 너무 작다'): 설정의 textSize - 0 보통 · 1 크게 · 2 아주 크게.
# 본문이 1.0 · 1.2 · 1.4 배가 된다 (윈도우 10 · 12 · 14pt, 맥 12 · 14 · 17pt). 글꼴은 전부 이 본문에서
# 몇 pt 위아래로 잡고(FONT_* · pt()), 글자가 든 칸도 같이 커지므로(h()) 본문 하나만 바꾸면 된다.
# **켤 때 한 번 정한다** - 화면 테마처럼 바꾸면 다시 켜서 적용한다 (이 모듈을 처음 불러올 때 읽으므로,
# 다른 모듈이 불러올 때 계산해 두는 크기까지 같이 맞는다). POKET_TEXT_SIZE 가 있으면 그것 (검사·캡처용).
TEXT_SIZES = (("보통", 1.0), ("크게", 1.2), ("아주 크게", 1.4))


def _saved_text_size():
    """설정 파일(settings.json)에 적힌 textSize. **config 를 불러오지 않고** 읽는다.

    config 는 불러오는 순간 설정 · 로그 경로를 그때의 POKET_HOME 으로 굳힌다. 이 모듈은 불러올 때 이 함수를
    부르므로, 여기서 config 를 불러오면 ui_common 을 먼저 불러온 뒤 POKET_HOME 을 임시 폴더로 바꾸는 검사
    (run_as_windows 로 돌리는 것)가 실제 앱의 설정 파일에 썼다. 자리는 config.data_dir 와 같은 규칙이다."""
    d = os.environ.get("POKET_HOME")
    if not d:
        d = PLAT.data_dir("poketdesktop") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                                                         "poketdesktop")
    with open(os.path.join(d, "settings.json"), encoding="utf-8") as f:
        return json.load(f).get("textSize", 0)


def text_size():
    """이번 실행의 글자 크기 단계 (0 보통 · 1 크게 · 2 아주 크게)."""
    raw = os.environ.get("POKET_TEXT_SIZE", "").strip()
    if not raw:
        try:
            raw = _saved_text_size()
        except Exception:                                   # noqa: BLE001
            raw = 0
    try:
        n = int(raw)
    except (TypeError, ValueError):
        n = 0
    return max(0, min(len(TEXT_SIZES) - 1, n))


def text_size_of(settings):
    """설정에 적힌 글자 크기 단계 (0 ~ 2)."""
    try:
        n = int((settings or {}).get("textSize", 0))
    except (TypeError, ValueError):
        n = 0
    return max(0, min(len(TEXT_SIZES) - 1, n))


def text_pt(level, platform_pt=None):
    """그 단계의 본문 크기 (pt)."""
    return int(round((platform_pt or PLATFORM_PT) * TEXT_SIZES[level][1]))


TEXT_SIZE = text_size()
BASE_PT = text_pt(TEXT_SIZE)


def text_ratio():
    """지금 글자가 보통 글자의 몇 배인가 (h() 가 키우는 배율과 같다). 보통 글자면 1.0.

    BASE_PT 를 그 자리에서 읽는다 - run_as_windows 처럼 켠 뒤에 BASE_PT 를 바꿔도 맞게."""
    base = max(1, int(round(BASE_PT / TEXT_SIZES[TEXT_SIZE][1])))
    return BASE_PT / float(base)


def wide(px):
    """창 폭을 글자를 키운 만큼 넓힌다 (보통 글자에서는 그대로). 폭을 박아 둔 창이 글자만 커지면
    글이 '…' 로 잘리거나 줄이 접힌다 - 글자를 줄이지 않고 창을 넓힌다."""
    return int(round(px * text_ratio()))

FONT = (FAMILY, BASE_PT)
FONT_B = (FAMILY, BASE_PT, "bold")
FONT_S = (FAMILY, BASE_PT - 1)
FONT_XS = (FAMILY, BASE_PT - 2)
FONT_T = (FAMILY, BASE_PT + 8, "bold")
FONT_H = (FAMILY, BASE_PT + 2, "bold")
FONT_TIP = (FAMILY, BASE_PT - 1)
FONT_NUM = (FAMILY, BASE_PT + 1, "bold")
FONT_BTN = (FAMILY, BASE_PT + 1, "bold")
FONT_LABEL = (FAMILY, BASE_PT - 2)


def _system_family(root):
    """아무 후보도 없을 때 쓸, 이 OS 가 실제로 쓰는 글꼴 이름."""
    try:
        import tkinter.font as tkfont
        return tkfont.nametofont("TkDefaultFont", root).actual("family")
    except Exception:                                       # noqa: BLE001
        return FAMILY


def init_fonts(root):
    """설치된 글꼴 중 가장 나은 것을 골라 전역 글꼴을 정한다."""
    global FAMILY, FAMILY_LIGHT, FAMILY_MEDIUM, FAMILY_BLACK
    global FONT, FONT_B, FONT_S, FONT_XS, FONT_T, FONT_H
    global FONT_TIP, FONT_NUM, FONT_BTN, FONT_LABEL
    try:
        import tkinter.font as tkfont
        have = set(tkfont.families(root))
    except Exception:
        have = set()

    def pick(cands, default):
        for c in cands:
            if c in have:
                return c
        return default

    # 후보를 하나도 못 찾으면 Tk 이 실제로 쓰는 글꼴을 그대로 쓴다.
    # 없는 이름을 주면 Tk 은 예외 없이 조용히 대체하는데, 그러면
    # "되는 것처럼 보이지만 못생긴" 상태가 되고 알아채기 어렵다.
    FAMILY = pick(_FAMILY_CANDIDATES, _system_family(root))
    FAMILY_LIGHT = pick(_LIGHT_CANDIDATES, FAMILY)
    FAMILY_MEDIUM = pick(_MEDIUM_CANDIDATES, FAMILY)
    FAMILY_BLACK = pick(_BLACK_CANDIDATES, FAMILY)

    # 크기는 한 곳에서 정한다. 여기저기 숫자를 박아 두면 하나만 고쳐도
    # 어긋나고, 무엇보다 "전부 한 단계 키우자" 를 할 수가 없다.
    #
    # **맥에서 한 단계 키운다.** 같은 pt 라도 맥 글꼴이 눈에 더 작게
    # 앉는다. 본문 10pt 는 한글로는 확실히 작았다.
    b = BASE_PT
    FONT = (FAMILY, b)
    FONT_B = ((FAMILY_MEDIUM, b) if FAMILY_MEDIUM != FAMILY
              else (FAMILY, b, "bold"))
    FONT_S = (FAMILY, b - 1)
    FONT_XS = (FAMILY_LIGHT, b - 2)
    FONT_LABEL = (FAMILY, b - 2)
    FONT_T = ((FAMILY_BLACK, b + 8) if FAMILY_BLACK != FAMILY
              else (FAMILY, b + 8, "bold"))
    FONT_H = (FAMILY, b + 3, "bold")
    FONT_TIP = (FAMILY, b - 1)
    FONT_NUM = (FAMILY, b + 1, "bold")
    FONT_BTN = ((FAMILY_BLACK, b + 1) if FAMILY_BLACK != FAMILY
                else (FAMILY, b + 1, "bold"))

    try:
        import tkinter.font as tkfont
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont",
                     "TkHeadingFont", "TkTooltipFont"):
            tkfont.nametofont(name, root).configure(family=FAMILY, size=b)
    except Exception:
        pass
    return FAMILY


TYPE_COLOR = {
    "NORMAL": "#9099a1", "FIRE": "#ff9d55", "WATER": "#5090d6", "ELECTRIC": "#f4d23c",
    "GRASS": "#63bc5a", "ICE": "#73cec0", "FIGHTING": "#ce4069", "POISON": "#aa6bc8",
    "GROUND": "#d97845", "FLYING": "#8fa9de", "PSYCHIC": "#fa7179", "BUG": "#90c12c",
    "ROCK": "#c5b78c", "GHOST": "#5269ac", "DRAGON": "#0b6dc3", "DARK": "#5a5465",
    "STEEL": "#5a8ea1", "FAIRY": "#ec8fe6", "UNKNOWN": "#68a090", "SHADOW": "#4a4a60",
}


# ---------------------------------------------------------------- 조각 위젯
def framed(parent, bg=BG2, border=LINE, bw=2, **kw):
    """각진 테두리를 두른 프레임."""
    return tk.Frame(parent, bg=bg, highlightthickness=bw,
                    highlightbackground=border, highlightcolor=border, bd=0, **kw)


def marker_label(parent, text, bg=None, color=FG_DIM, mark=ACCENT):
    """왼쪽에 금색 막대가 붙은 작은 라벨."""
    bg = bg or parent["bg"]
    row = tk.Frame(parent, bg=bg)
    tk.Frame(row, bg=mark, width=3, height=h(11)).pack(side="left")
    tk.Label(row, text=text, bg=bg, fg=color, font=FONT_LABEL).pack(side="left", padx=(6, 0))
    return row


# ---------------------------------------------------------------- 작은 그림
# 이모지(👍 ⚙)를 글자로 쓰지 않는다. 운영체제마다 모양과 색이 다르고, 맥의 Tk 는
# 색 이모지를 그리다 죽는 판이 있다. Canvas 에 선으로 그리면 어디서나 같다.
def draw_thumb(cv, x, y, size, color, filled=False, bg=None):
    """엄지척. (x, y) 가 왼쪽 위, size 가 한 변. 그린 것들의 id 를 돌려준다."""
    k = size / 20.0
    bg = bg or cv["bg"]
    hand = [7.5, 9, 10.5, 2.5, 12.5, 2.5, 13.2, 4, 12.3, 8, 17, 8, 18.2, 9.5,
            16.8, 17.5, 7.5, 17.5]
    pts = [(x + v * k) if i % 2 == 0 else (y + v * k) for i, v in enumerate(hand)]
    w = max(1, int(round(1.6 * k)))
    fill = color if filled else bg
    return [cv.create_polygon(pts, fill=fill, outline=color, width=w, joinstyle="round"),
            cv.create_rectangle(x + 2 * k, y + 9 * k, x + 5.6 * k, y + 17.5 * k,
                                fill=fill, outline=color, width=w)]


def thumb_icon(parent, size=18, color=FG_DIM, filled=False, bg=None):
    """엄지척 그림 하나 (Canvas)."""
    bg = bg or parent["bg"]
    cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
    draw_thumb(cv, 0, 0, size, color, filled, bg)
    return cv


def gear_icon(parent, size=22, color=FG_DIM, bg=None):
    """톱니바퀴 (Canvas). 이가 여덟 개, 가운데 구멍."""
    import math
    bg = bg or parent["bg"]
    cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
    c = size / 2.0
    r_out, r_in, r_hole = size * 0.46, size * 0.33, size * 0.15
    pts = []
    for i in range(8):
        a = math.pi * 2 * i / 8
        for da, r in ((-0.27, r_in), (-0.16, r_out), (0.16, r_out), (0.27, r_in)):
            pts += [c + r * math.cos(a + da), c + r * math.sin(a + da)]
    cv.gear = cv.create_polygon(pts, fill=color, outline=color)
    cv.hole = cv.create_oval(c - r_hole, c - r_hole, c + r_hole, c + r_hole,
                             fill=bg, outline=bg)
    return cv


def icon_button(parent, icon, command, tip=None, hover=None):
    """그림 하나짜리 단추. icon 은 gear_icon 같은 Canvas. 올리면 색이 밝아진다."""
    base = icon.itemcget(getattr(icon, "gear", 1), "fill")
    hover = hover or ACCENT

    def paint(col):
        try:
            icon.itemconfigure(icon.gear, fill=col, outline=col)
        except (tk.TclError, AttributeError):
            pass
    icon.configure(cursor="hand2")
    icon.bind("<Enter>", lambda _e: paint(hover))
    icon.bind("<Leave>", lambda _e: paint(base))
    icon.bind("<Button-1>", lambda _e: command())
    return icon


# ---------------- 작은 표시 그림: 탭의 점, 머리글의 화살표 ----------------
# 글자(●, ▲, ▾)로 쓰면 크기가 글꼴마다 제각각이다. 같은 10px 글줄에서 맑은 고딕·애플 고딕의
# ▲ 는 7px 인데 ▾ 는 그 글꼴에 없어서 다른 글꼴에서 빌려 와 3px 이 됐고, 탭의 ● 는 글자만큼
# 컸다. 그래서 **정한 크기로 직접 그린다** (글꼴 크기에 맞춰 같이 커진다 - em 의 몇 배).
MARK_DOT_EM = 0.55      # 탭·칸 이름 옆의 점 지름 (1.11.0: 글자 ● 는 0.7em 쯤이라 컸다)
MARK_TRI_W_EM = 0.5     # 머리글 화살표의 폭 (작던 ▾ 0.29em 과 크던 ▲ 0.71em 의 가운데)
MARK_TRI_H_EM = 0.43    #               높이 (정삼각형)
MARK_MID_EM = 0.37      # 한글 글자의 세로 가운데 (기준선 위). 여기에 맞춰야 글자와 나란히 앉는다
_MARK_SS = 4            # 크게 그려 줄인다 (가장자리를 부드럽게)


def _rgb(color):
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mark_pil(em, line, ascent, color, shape="dot", left=0, right=0):
    """mark_image 의 그림 (PIL RGBA). em·line·ascent 는 그 글꼴의 px 크기 - 검사도 이것으로 잰다."""
    from PIL import Image, ImageDraw
    # 크기와 자리는 **온 픽셀**로 맞춘다. 6px 남짓한 것이 픽셀 사이에 걸리면 한쪽만 흐려져서
    # 위·아래 화살표가 1px 씩 달라 보였다.
    if shape == "dot":
        w = hgt = max(3, int(round(em * MARK_DOT_EM)))
    else:
        w = max(3, int(round(em * MARK_TRI_W_EM)))
        hgt = max(2, int(round(w * MARK_TRI_H_EM / MARK_TRI_W_EM)))     # 폭에서 정한다 (늘 정삼각형 꼴)
        if shape == "right":
            w, hgt = hgt, w                 # 옆으로 누운 것 - 'down' 을 돌린 크기 (접힌 묶음 ▸ 와 펼친 ▾ 가 같은 크기)
    box_w = max(1, int(left) + w + int(right))
    line = max(1, int(line))
    top = int(round(ascent - em * MARK_MID_EM - hgt / 2.0))
    k = _MARK_SS
    im = Image.new("RGBA", (box_w * k, line * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0 = int(left) * k, top * k
    x1, y1 = x0 + w * k - 1, y0 + hgt * k - 1
    fill = _rgb(color) + (255,)
    if shape == "dot":
        d.ellipse((x0, y0, x1, y1), fill=fill)
    elif shape == "up":
        d.polygon([(x0, y1), (x1, y1), ((x0 + x1) / 2.0, y0)], fill=fill)
    elif shape == "right":
        d.polygon([(x0, y0), (x0, y1), (x1, (y0 + y1) / 2.0)], fill=fill)
    else:
        d.polygon([(x0, y0), (x1, y0), ((x0 + x1) / 2.0, y1)], fill=fill)
    return im.resize((box_w, line), Image.LANCZOS)


def font_px(widget, font):
    """그 글꼴의 (em, 글줄 높이, 기준선까지) px."""
    import tkinter.font as tkfont
    root = widget._root()
    f = tkfont.Font(root=root, font=font)
    size = f.actual("size")
    em = float(-size) if size < 0 else size * float(root.tk.call("tk", "scaling"))
    return em, f.metrics("linespace"), f.metrics("ascent")


def mark_image(widget, font, color, shape="dot", left=0, right=0):
    """글줄 하나 높이의 작은 그림: shape 는 'dot' · 'up' · 'down' · 'right'. left/right 는 양옆 빈칸(px).

    높이를 그 글꼴의 글줄 높이로 두고 그림을 한글 가운데 높이에 놓는다 - Label 이나 탭에
    compound 로 글자 옆에 붙이면 글자와 같은 줄에 앉는다. 같은 것은 한 번만 만든다 (Tk 마다).
    """
    from PIL import ImageTk
    root = widget._root()
    cache = root.__dict__.setdefault("_poket_marks", {})
    key = (tuple(font) if isinstance(font, (tuple, list)) else font, color, shape,
           int(left), int(right))
    if key not in cache:
        em, line, ascent = font_px(widget, font)
        cache[key] = ImageTk.PhotoImage(mark_pil(em, line, ascent, color, shape, left, right),
                                        master=root)
    return cache[key]


def space_px(widget, font, n=1):
    """그 글꼴의 빈칸 n 개 폭 (px). 점·화살표를 글자에서 띄울 때 쓴다."""
    import tkinter.font as tkfont
    return tkfont.Font(root=widget._root(), font=font).measure(" " * n)


class Segmented(object):
    """나란히 붙은 고르기 단추 ([도구 | 기술머신], [전체 | 공지 | 자유]).

    지금 고른 칸은 금색으로 칠한다. 다른 칸을 누르면 on_pick(열쇠) 를 부른다.
    칠을 바꾸는 것은 set() 이다 - 화면이 실제로 바뀐 뒤에 부르면, 실패했을 때
    단추만 넘어가 있는 일이 없다.

        seg = U.Segmented(parent, [("all", "전체"), ("notice", "공지")], "all", pick)
        seg.frame.pack(side="left")
    """

    def __init__(self, parent, items, current, on_pick):
        self.on_pick = on_pick
        self.current = current
        self.cells = {}
        self.dots = set()        # 이름 옆에 점이 찍힌 칸 (badge)
        self.padx = h(13)
        self.frame = tk.Frame(parent, bg=INK, highlightthickness=2,
                              highlightbackground=LINE2, bd=0)
        for key, label in items:
            lb = tk.Label(self.frame, text=label, font=FONT_B, padx=self.padx, pady=h(3),
                          compound="right")
            lb.pack(side="left")
            lb.bind("<Button-1>", lambda _e, k=key: self._click(k))
            lb.bind("<Enter>", lambda _e, k=key: self._hover(k, True))
            lb.bind("<Leave>", lambda _e, k=key: self._hover(k, False))
            self.cells[key] = lb
        self._paint()

    DOT_GAP = 2      # 글자와 점 사이 (그림의 앞 빈칸. Tk 가 padx 만큼 더 띄운다 - 아래)

    def _look(self, key, bg, fg, **kw):
        """그 칸을 칠한다. 점이 있으면 점도 (글자색과 같은 색).

        **점이 붙은 칸은 폭을 직접 정한다.** Tk 의 Label 은 글자 옆에 그림을 붙이면 그 사이에
        padx 를 한 번 더(맥은 두 번) 넣어서, 점 하나에 칸이 39px 넓어졌다 (사용자 지적, 1.11.0).
        그래서 점이 있을 때는 padx 를 1 로 줄이고, 폭을 '글자만일 때 + 점' 으로 맞춘다 - Tk 는
        정해 준 폭 안에 글자와 점을 가운데로 놓으니 양옆 여백은 그대로다.
        """
        lb = self.cells[key]
        if key not in self.dots:
            lb.configure(bg=bg, fg=fg, image="", padx=self.padx, width=0, **kw)
            return
        img = mark_image(lb, FONT_B, fg, "dot", left=self.DOT_GAP)
        lb.configure(bg=bg, fg=fg, image="", padx=self.padx, width=0, **kw)
        want = lb.winfo_reqwidth() + img.width()
        lb.configure(image=img, padx=1, width=want)
        got = lb.winfo_reqwidth()
        if got != want:                  # 정한 폭에 테두리를 더하는 OS 가 있다 - 그만큼 뺀다
            lb.configure(width=max(1, want - (got - want)))

    def _paint(self):
        for key, lb in self.cells.items():
            on = key == self.current
            self._look(key, ACCENT if on else INK, ACCENT_DARK if on else FG_DIM,
                       cursor="" if on else "hand2")

    def _hover(self, key, inside):
        if key != self.current:
            self._look(key, BG3 if inside else INK, FG if inside else FG_DIM)

    def _click(self, key):
        if key != self.current and self.on_pick:
            self.on_pick(key)

    def set(self, key):
        self.current = key
        self._paint()

    def badge(self, key, on):
        """그 칸 이름 옆에 점 (허브 탭의 set_badge 와 같은 모양). 켜고 끄는 것만 한다 - 이름은 그대로."""
        if key not in self.cells:
            return
        # 이미 같아도 다시 칠한다 - 그사이 칸 이름이 바뀌었으면(길드 '채팅 2' -> '채팅') 폭도 다시 잡아야 한다
        (self.dots.add if on else self.dots.discard)(key)
        try:
            self._paint()
        except tk.TclError:
            pass

    def has_badge(self, key):
        return key in self.dots

    def pack(self, **kw):
        self.frame.pack(**kw)
        return self


def chip(parent, text, bg, fg="#14141a", font=None, padx=6, pady=1):
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or FONT_XS,
                    padx=padx, pady=pady)


def type_chip(parent, name, type_id, small=True):
    return chip(parent, name, TYPE_COLOR.get(type_id, BG3),
                font=FONT_XS if small else FONT_S, padx=7 if small else 9)


class PushButton(object):
    """아래로 눌린 사각 그림자가 있는 버튼.

    tkinter 에는 그림자가 없으므로 같은 크기의 사각형을 4px 어긋나게 깔아
    같은 인상을 낸다. 누르면 그림자 쪽으로 살짝 내려앉는다.
    """

    def __init__(self, parent, text, command=None, fill=ACCENT, fg=ACCENT_DARK,
                 shadow=ACCENT_SHADOW, hover=None, height=40, font=None,
                 border=INK, bw=2):
        self.command = command
        self.fill = fill
        self._fg = fg
        self._shadow = shadow
        self.hover = hover or _lighten(fill)
        bg = parent["bg"]
        self.holder = tk.Frame(parent, bg=bg, height=height + 4)
        self.holder.pack_propagate(False)
        self.shadow = tk.Frame(self.holder, bg=shadow)
        self.shadow.place(x=4, y=4, relwidth=1.0, relheight=1.0, width=-4, height=-4)
        self.box = tk.Frame(self.holder, bg=fill, highlightthickness=bw,
                            highlightbackground=border, highlightcolor=border, bd=0)
        self.box.place(x=0, y=0, relwidth=1.0, relheight=1.0, width=-4, height=-4)
        self.label = tk.Label(self.box, text=text, bg=fill, fg=fg,
                              font=font or FONT_BTN, cursor="hand2")
        self.label.pack(expand=True)
        # **높이는 글자보다 낮아지지 않는다** (글자 크기 설정, 2.0). 부르는 쪽이 높이를 숫자로 주는데, 글자를
        # 키우면 글자만 커지고 단추는 그대로라 위아래가 잘렸다. 지금 크기에서 이미 들어가면 그대로다.
        # 보통 글자에서는 하지 않는다 - 라벨의 요청 높이에는 안 보이는 테두리 · pady(6px)가 들어 있어서, 윈도우의
        # 맑은 고딕처럼 줄 간격이 큰 글꼴이면 보통 크기에서도 24px 단추가 2px 커졌다 (보통 크기는 예전 그대로).
        need = self.label.winfo_reqheight() + 2 * bw
        if TEXT_SIZE and need > height:
            self.holder.configure(height=need + 4)
        # pack_propagate 를 꺼놔서 폭을 직접 정해줘야 한다.
        # fill="x" 로 담으면 이 값은 덮어써지고, side="left" 로 담으면 이게 쓰인다.
        #
        # **update_idletasks 를 부르지 않는다.** 라벨의 요청 폭은 글자를
        # 넣는 순간 이미 계산돼 있다(라벨 42개를 재 봤더니 부르기 전과
        # 후가 하나도 안 달랐다). 그런데 이걸 부르면 이 라벨만이 아니라
        # **앱 전체의 밀린 배치**를 그 자리에서 다 끝낸다. 단추 하나에
        # 25ms, 줄마다 단추가 붙은 친구·대전 목록에서는 그것만으로 2~3초,
        # 가방에서는 단추 글씨 한 번 바꾸는 데 4초가 들었다.
        self.holder.configure(width=max(72, self.label.winfo_reqwidth() + 34))
        for w in (self.box, self.label):
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)
            w.bind("<Button-1>", self._press)
            w.bind("<ButtonRelease-1>", self._release)
        self.enabled = True

    def pack(self, **kw):
        self.holder.pack(**kw)
        return self

    def grid(self, **kw):
        self.holder.grid(**kw)
        return self

    def pack_forget(self):
        self.holder.pack_forget()

    def configure(self, text=None, state=None):
        # 글씨가 그대로면 건드리지 않는다. 고를 때마다 같은 글씨로 다시
        # 칠하는 곳이 많은데(가방의 '쓰기'), 그때마다 폭을 다시 잡으면
        # 단추 둘레의 배치를 괜히 다시 한다.
        if text is not None and str(text) != self.label.cget("text"):
            self.label.configure(text=text)
            self.holder.configure(width=max(72, self.label.winfo_reqwidth() + 34))
        if state is not None:
            self.enabled = (state == "normal")
            # 글자만 흐리게 하면 금색 바탕이 그대로라 켜진 것처럼 보인다.
            # 못 누르는 버튼은 바탕과 그림자까지 죽여야 눈에 구분된다.
            if self.enabled:
                self.box.configure(bg=self.fill)
                self.shadow.configure(bg=self._shadow)
                self.label.configure(bg=self.fill, fg=self._fg, cursor="hand2")
            else:
                self.box.configure(bg=DISABLED_BG)
                self.shadow.configure(bg=DISABLED_SHADOW)
                self.label.configure(bg=DISABLED_BG, fg=DISABLED_FG, cursor="")

    def _enter(self, _e):
        if self.enabled:
            self._paint(self.hover)

    def _leave(self, _e):
        if not self.enabled:
            return
        self._paint(self.fill)
        self.box.place_configure(x=0, y=0)

    def _press(self, _e):
        if self.enabled:
            self.box.place_configure(x=3, y=3)

    def _release(self, _e):
        self.box.place_configure(x=0, y=0)
        if self.enabled and self.command:
            self.command()

    def _paint(self, c):
        self.box.configure(bg=c)
        self.label.configure(bg=c)


def ghost_button(parent, text, command=None, height=36, fg=FG, fill=BG3):
    return PushButton(parent, text, command, fill=fill, fg=fg, shadow="#171c2b",
                      hover=BG4, height=height, font=FONT_S, border=LINE2)


def danger_button(parent, text, command=None, height=36):
    return PushButton(parent, text, command, fill=RED, fg="#ffffff",
                      shadow=RED_SHADOW, hover="#f25c53", height=height,
                      font=FONT_BTN, border=INK)


def _lighten(hexcolor, amount=26):
    try:
        h = hexcolor.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return "#%02x%02x%02x" % (min(255, r + amount), min(255, g + amount),
                                  min(255, b + amount))
    except Exception:
        return hexcolor


def ball_header(parent, width, height, title, subtitle=None, tag=None):
    """몬스터볼이 반쯤 걸친 빨간 머리띠. Canvas 로 직접 그린다."""
    cv = tk.Canvas(parent, width=width, height=height, bg=RED,
                   highlightthickness=0, bd=0)
    r = int(height * 1.35)
    cx, cy = width - 26, -r // 3
    cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=RED_DARK, outline="")
    band = int(height * 0.36)
    cv.create_rectangle(width - 140, band, width + 10, band + 6, fill=BG, outline="")
    br = 17
    bx, by = width - 70, band + 3
    cv.create_oval(bx - br, by - br, bx + br, by + br, fill="#f4f6fb",
                   outline=BG, width=5)
    cv.create_text(22, 24, text=title, anchor="w", fill="#ffffff", font=FONT_T)
    if subtitle:
        cv.create_text(22, 50, text=subtitle, anchor="w", fill="#ffd9d5", font=FONT_S)
    if tag:
        cv.create_text(22, height - 14, text=tag, anchor="w", fill="#ffb9b3",
                       font=FONT_XS)
    return cv


def dot_footer(parent, width, note=""):
    """바닥의 네 점 + 안내문."""
    bar = tk.Frame(parent, bg=INK, height=h(34), highlightthickness=0)
    bar.pack_propagate(False)
    inner = tk.Frame(bar, bg=INK)
    inner.pack(fill="both", expand=True, padx=20)
    for c in (RED, ACCENT, GOOD, INFO):
        tk.Frame(inner, bg=c, width=6, height=h(6)).pack(side="left", padx=(0, 4),
                                                      pady=14)
    tk.Label(inner, text=note, bg=INK, fg="#4e566f",
             font=FONT_XS).pack(side="right", pady=10)
    return bar


def status_line(parent, text="", color=GOOD, bg=None):
    """왼쪽에 색 막대가 붙은 한 줄 상태 표시."""
    bg = bg or "#0f1420"
    box = tk.Frame(parent, bg=bg)
    bar = tk.Frame(box, bg=color, width=3)
    bar.pack(side="left", fill="y")
    lb = tk.Label(box, text=text, bg=bg, fg=FG_DIM, font=FONT_S,
                  anchor="w", justify="left", padx=10, pady=7)
    lb.pack(side="left", fill="both", expand=True)
    box._bar = bar
    box._label = lb
    return box


def set_status(box, text, color=GOOD, fg=None):
    box._bar.configure(bg=color)
    box._label.configure(text=text, fg=fg or FG_DIM)


_icon_photo = None


def window_icon(win):
    """창(작업표시줄)에 프로그램 아이콘을 붙인다.

    tk 는 이미지를 참조하지 않으면 지워버리므로 한 장을 만들어 두고
    모든 창이 같이 쓴다.
    """
    global _icon_photo
    try:
        from PIL import ImageTk
        from . import appicon
        if _icon_photo is None:
            _icon_photo = ImageTk.PhotoImage(appicon.make(64))
        win.iconphoto(False, _icon_photo)
    except Exception:                                   # noqa: BLE001
        pass


# 창 위쪽 제목 표시줄과 아래 여유. 작업 영역에서 이만큼은 빼고 잡는다.
CHROME_H = 44


@skins.skinnable_fn("dialogs")
def dialog_bar(win, title, danger=False):
    """작은 창 맨 위의 머리띠: 왼쪽 노란(위험하면 빨간) 막대와 제목, 그 아래 선. 띠(Frame)를 돌려준다.

    작은 창마다 똑같이 짓던 것을 한 군데로 모았다 - 화면 테마가 이것 하나로 작은 창들의 머리를 바꾼다.
    """
    bar = tk.Frame(win, bg=DANGER_BG if danger else BG2, height=h(34))
    bar.pack(fill="x")
    bar.pack_propagate(False)
    tk.Frame(bar, bg=DANGER if danger else ACCENT, width=3, height=h(13)).pack(side="left", padx=(12, 8))
    tk.Label(bar, text=title, bg=DANGER_BG if danger else BG2, fg="#ffb3b3" if danger else FG,
             font=FONT_B).pack(side="left")
    tk.Frame(win, bg=DANGER_LINE if danger else LINE2, height=h(2)).pack(fill="x")
    return bar


def _keep_tk_scaling(win):
    """화면 배율이 바뀐 직후(0.5초 안)에 여는 창도 켤 때 배율로 그리게 한 번 확인한다 (게시판 #707).

    PLAT.pin_tk_scaling 이 root 에 둔 확인 함수를 부른다. 없으면(맥 · 검사) 아무것도 안 한다.
    """
    try:
        fn = getattr(win._root(), "_pin_tk_scaling", None)
        if fn is not None:
            fn()
    except Exception:                                       # noqa: BLE001
        pass


def style_window(win, title, w=None, h=None):
    """창을 꾸미고 크기를 잡는다. **화면(작업 영역) 밖으로 나가지 않게 줄인다.**

    예전에는 받은 크기를 그대로 박았다. 그래서 화면이 작거나 배율이 높은
    PC 에서는 창 아래쪽이 화면 밖으로 나갔고, 아래에 붙여 둔 단추(가방
    '여러 개 팔기' 의 팔기 단추처럼)가 통째로 안 보였다. 굴러가는 칸이
    있어도 소용없다 - 안 보이는 것은 목록이 아니라 창 바닥이었다.

    자리도 작업 영역 기준으로 잡는다 - 맥 메뉴 막대·윈도우 작업 표시줄
    아래로 들어가지 않게.
    """
    _keep_tk_scaling(win)
    win.title(title)
    win.configure(bg=BG)
    window_icon(win)
    if w and h:
        place_window(win, w, h)
    return win


def work_rect(win):
    """창을 놓을 작업 영역 (x1, y1, x2, y2) - 작업표시줄 · 독을 뺀 자리.

    설정 '창을 띄울 화면' (게시판 #1060, 듀얼 모니터) 을 따른다: 앱이 root._poket_win_work 에 둔 함수
    (app.App._win_work → win_screen.pick) 가 고른 화면의 작업 영역을 주면 그것, None 이면 주 화면의 것.
    함수가 없으면(검사 · 앱이 아직 안 켜짐) 늘 주 화면 - 예전과 같다.
    """
    try:
        fn = getattr(win._root(), "_poket_win_work", None)
        got = fn() if fn is not None else None
        if got:
            return tuple(int(v) for v in got)
    except Exception:                                       # noqa: BLE001
        pass
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    try:
        return PLAT.work_area(sw, sh)
    except Exception:                                       # noqa: BLE001
        return 0, 0, sw, sh


_work_area = work_rect


def work_size(win):
    """창이 가질 수 있는 가장 큰 (폭, 높이) - place_window 가 줄이는 한계."""
    x1, y1, x2, y2 = _work_area(win)
    return max(320, (x2 - x1) - 16), max(320, (y2 - y1) - CHROME_H)


def place_window(win, w, h, keep_pos=False):
    """창 크기와 자리를 잡는다. 작업 영역보다 크면 거기까지 줄인다. 잡은 (w, h) 를 돌려준다.

    **받은 크기보다 키우지 않는다.** 처음에는 `max(320, min(h, ...))` 로 바닥을 뒀는데,
    그 바닥이 화면이 좁을 때만이 아니라 **늘** 걸려서 되묻는 창(196)·이름 묻는 창(216)
    같은 작은 창이 전부 320 으로 부풀었다 - 글 한 줄에 단추 둘인 창의 아래 절반이
    빈칸이었다. 바닥은 '작업 영역을 잘못 읽었을 때 너무 줄이지 않는다' 는 뜻으로만 쓴다.

    keep_pos=True 면 이미 떠 있는 창의 자리(왼쪽 위)를 그대로 두고 크기만 바꾼다 -
    내용을 받아 온 뒤 높이를 다시 맞출 때 창이 튀지 않게. 아래가 화면 밖으로 나가면
    그만큼만 올린다.
    """
    x1, y1, x2, y2 = _work_area(win)
    mw, mh = work_size(win)
    w = int(min(w, mw))
    h = int(min(h, mh))
    x = x1 + max(0, ((x2 - x1) - w) // 2)
    y = y1 + max(0, ((y2 - y1) - h - 30) // 3)
    if keep_pos:
        try:
            x = win.winfo_x()
            y = max(y1, min(win.winfo_y(), y2 - h - CHROME_H))
        except tk.TclError:
            pass
    win.geometry("%dx%d+%d+%d" % (w, h, x, y))
    return w, h


def fit_window(win, w, lo=0, hi=None, scroll=None, keep_pos=False):
    """창 높이를 **내용이 바라는 만큼**으로 다시 잡는다 (너비 w 는 그대로). 잡은 높이를 돌려준다.

    높이를 숫자로 박아 두면 둘 중 하나가 된다 - 글이 길어지거나 글꼴이 크면 아래 단추가
    잘리고, 그게 무서워 넉넉하게 잡으면 빈칸이 남는다. 그래서 내용을 다 담은 뒤에 재서 맞춘다.

        lo        이보다 작게는 안 한다. 원래 쓰던 높이를 주면 '모자랄 때만 늘린다' 가 된다
                  (그림이 나중에 와서 자리가 더 필요한 창은 이렇게 쓴다).
        hi        이보다 크게는 안 한다. 넘치는 내용은 창을 키우지 않고 **안쪽을 굴린다** -
                  scroll=(캔버스, 그 안의 틀) 로 굴러가는 칸을 알려 준다.
        keep_pos  이미 떠 있는 창이다 (내용을 받아 온 뒤 다시 맞춘다). 자리를 안 옮긴다.

    아직 안 뜬 창은 잠깐 숨겼다가 맞춘 뒤에 띄운다 - 안 그러면 처음 크기로 떴다가
    바로 크기가 바뀌어서 깜빡인다.
    """
    try:
        hide = not keep_pos and not win.winfo_ismapped()
        if hide:
            win.withdraw()
        win.update_idletasks()
        if scroll:
            cv, inner = scroll
            cv.configure(height=max(1, inner.winfo_reqheight()))
            win.update_idletasks()
        h = max(lo, win.winfo_reqheight())
        if hi:
            h = min(h, max(lo, hi))
        _w, h = place_window(win, w, h, keep_pos=keep_pos)
        if hide:
            win.deiconify()
        return h
    except tk.TclError:
        return None


def panel(parent, root, title, w=None, h=None,
          minw=None, minh=None, on_close=None):
    """창 하나, 또는 탭 안의 한 칸을 만들어 준다.

    parent 가 없으면 지금까지처럼 **창**을 띄운다.
    parent 가 있으면 그 안에 **Frame** 을 만든다 (탭 하나로 쓰인다).

    창에만 있는 것 - 제목, 크기, 닫기 단추, 최소 크기 - 은 창일 때만 부른다.
    Frame 에는 title() 도 protocol() 도 없어서 그냥 부르면 AttributeError 로
    즉사한다. 여섯 창이 전부 같은 네 가지에 걸려 있어서 여기 한 군데로 모았다.

    돌려주는 위젯에 `embedded` 를 붙여 둔다. 부르는 쪽에서 창일 때만 해야
    하는 일(띄우기, 포커스 주기)을 가려낼 때 쓴다.
    """
    if parent is None:
        win = tk.Toplevel(root)
        style_window(win, title, w, h)
        apply_theme(win)
        if minw and minh:
            win.minsize(minw, minh)
        if on_close:
            win.protocol("WM_DELETE_WINDOW", on_close)
        win.embedded = False
        return win
    f = tk.Frame(parent, bg=BG)
    f.embedded = True
    return f


def is_embedded(w):
    """이 위젯이 탭 안에 들어 있나. 창이면 False."""
    return bool(getattr(w, "embedded", False))


def install_wheel(top):
    """이 창의 휠을 **한 군데서** 받아서 알맞은 목록으로 보낸다.

    예전에는 창마다 제각각이었다. 어떤 창은 bind_all 로 걸고(창 전체를
    가로챈다), 어떤 창은 자기 창에 걸었다. 문제가 둘이었다:

      1. 닫을 때 부르던 unbind_all 이 **다른 창의 휠까지 통째로 지웠다.**
         포켓몬 관리 창을 열었다 닫으면 도감의 휠이 죽었다.
      2. 창에 건 바인딩은 탭(Frame) 안에서는 오지 않는다. tk 는 이벤트를
         위젯 -> 클래스 -> 창 -> all 순으로만 올려보내는데, 중간 Frame 은
         그 길에 없다. 그래서 탭으로 합치면 가방·상점 휠이 조용히 멎는다.

    그래서 창 하나에 하나만 건다. 목록 쪽은 캔버스에 `wheel_div` 만 붙여
    두면 된다 - 굴릴 게 없으면 굴리지 않는 것도 여기서 한 번에 처리한다.

    **한 칸이 얼마로 오는지는 OS 마다 다르다.** wheel_units 를 보라.
    """
    def on_wheel(e):
        try:
            w = top.winfo_containing(e.x_root, e.y_root)
        except Exception:                                   # noqa: BLE001
            return None
        while w is not None:
            # 굴리는 대신 제 일을 하는 캔버스 (관장 지도의 확대)
            handler = getattr(w, "wheel_handler", None)
            if handler:
                try:
                    handler(e)
                except Exception:                           # noqa: BLE001
                    pass
                return "break"
            div = getattr(w, "wheel_div", 0)
            if div:
                try:
                    lo, hi = w.yview()
                    if (hi - lo) < 0.999:      # 다 보이면 굴릴 게 없다
                        w.yview_scroll(wheel_units(e.delta, div), "units")
                    after = getattr(w, "wheel_after", None)
                    if after:
                        after()
                except Exception:                           # noqa: BLE001
                    pass
                return "break"
            w = getattr(w, "master", None)
        return None
    top.bind("<MouseWheel>", on_wheel)


def wheel_units(delta, div):
    """휠 이벤트 하나가 몇 줄인가.

    **한 칸이 얼마로 오는지가 OS 마다 다르다.** 윈도우는 120 으로 오는데,
    맥은 1~3 정도로 온다. 예전 코드는 `int(-delta / 60)` 이라 맥에서는
    몫이 0 이 되어 **휠이 아예 안 먹었다.** 화면은 멀쩡해 보이는데 굴러가지만
    않아서, 스크롤바를 손으로 끌기 전까지는 목록이 다인 줄 안다.

    그래서 먼저 '몇 칸인가' 로 바꾼 다음에 div 를 적용한다. 120 언저리로
    오면 윈도우 관례로 보고 나누고, 작게 오면 그대로 칸수로 친다.
    div 는 예전 그대로라 윈도우에서 굴러가는 정도가 안 바뀐다
    (120 / 60 = 2줄).

    트랙패드는 한 번에 잘게 여러 번 오는데, 그때도 **최소 한 줄은
    움직인다.** 0 으로 깎여서 아무 일도 안 일어나느니 조금 빠른 편이 낫다.
    """
    try:
        d = float(delta)
    except (TypeError, ValueError):
        return 0
    if d == 0:
        return 0
    notches = d / 120.0 if abs(d) >= 30 else d
    units = -notches * (120.0 / max(1, div))
    n = int(units)
    if n == 0:                       # 깎여서 0 이 되면 한 줄이라도 움직인다
        n = 1 if units > 0 else -1
    return n


def pt(n):
    """글꼴 크기. 본문(BASE_PT)에 맞춰 같이 커진다.

    창 제목이나 배틀 글자처럼 FONT_* 로 안 떨어지는 자리가 있다. 거기에
    숫자를 그대로 박아 두면 본문만 커지고 그것들만 작게 남는다.
    """
    return max(7, int(round(n * (BASE_PT / 10.0))))


def h(px):
    """글자가 든 칸의 높이. 글꼴이 커지면 같이 커진다.

    막대(bar)와 줄(row) 높이를 픽셀로 박아 두면, 글꼴을 한 단계만 키워도
    글이 세로로 눌린다. 맥에서 본문을 10 -> 12pt 로 올렸더니 헤더와 줄
    마흔 곳이 2~6px 씩 모자랐다.

    **글자를 줄여서 맞추지 않는다.** 칸을 늘린다. 그것이 이 함수다.

    도트나 능력치 막대처럼 글자가 없는 것에는 쓰지 마라 - 그건 커지면
    안 되고, 커지면 오히려 그림이 흐려진다.
    """
    return int(round(px * (BASE_PT / 10.0)))


def pad_x(w):
    """pack 으로 담긴 위젯의 좌우 여백 합 (padx=6 은 양쪽 12, padx=(0, 6) 은 6)."""
    try:
        p = w.pack_info().get("padx", 0)
    except tk.TclError:
        return 0
    try:
        bits = [int(float(x)) for x in (p if isinstance(p, (tuple, list)) else str(p).split())]
    except (TypeError, ValueError):
        return 0
    return 2 * bits[0] if len(bits) == 1 else sum(bits)


def wrap_to_width(label, pad=0):
    """라벨이 **자기 실제 폭**에 맞춰 줄을 접게 한다.

    wraplength 를 상수로 박아 두면 안 맞는다. 창 크기, 글꼴, 스크롤바가
    붙었는지에 따라 실제 폭이 달라지기 때문이다. 실제로 상점 상세에서
    라벨 폭이 271인데 286에서 접고 있어서 **매 줄 18px 이 잘려 나갔다** -
    스크롤바를 나중에 붙이면서 상수를 안 고친 탓이었다.

    그려진 뒤에 <Configure> 로 다시 잡으므로 창을 늘였다 줄여도 맞는다.

    **라벨 자신의 여백을 빼야 한다.** wraplength 는 글자가 차지할 폭이고,
    라벨이 실제로 먹는 폭은 거기에 padx 와 테두리가 더 붙는다. tk 기본값이
    padx=1, bd=2 라 좌우로 6px 이 더 든다. 그대로 두면 필요한 폭이 받은
    폭보다 6px 커져서 가장 긴 줄의 끝이 잘린다 - 기술 배우기 창에서
    설명 라벨이 389 를 원하는데 383 만 받아 실제로 잘려 있었다.
    """
    def chrome():
        try:
            return 2 * (int(label.cget("padx")) + int(label.cget("bd"))
                        + int(label.cget("highlightthickness")))
        except Exception:                                   # noqa: BLE001
            return 0

    def fit(e):
        w = e.width - pad - chrome()
        if w > 40 and int(label.cget("wraplength")) != w:
            label.configure(wraplength=w)
    label.bind("<Configure>", fit)
    return label


def scrollable(canvas, div=60, after=None):
    """이 캔버스를 휠로 굴릴 수 있다고 표시한다. install_wheel 이 찾아 쓴다."""
    canvas.wheel_div = div
    if after:
        canvas.wheel_after = after
    canvas.bind("<Map>", lambda _e, cv=canvas: redraw_canvas(cv), add="+")
    return canvas


def redraw_canvas(canvas):
    """가려졌다 다시 보인 캔버스가 **안에 든 창(create_window)** 을 다시 올리게 한다.

    캔버스는 다시 그릴 때에만 안에 든 창을 화면에 올린다. 맥의 Tk(8.6 aqua)는 pack_forget 했던 틀을
    같은 크기로 다시 담으면 캔버스에 <Map> 만 보내고 Expose 도 Configure 도 안 보낸다 - 다시 그릴
    일이 없으니 목록의 줄이 하나도 안 보이고, 굴리거나 내용을 바꿔야 그제야 나타난다 (관장 탭에서
    카드를 봤다가 목록으로 돌아오면 목록이 비어 있었다 - client/test_gym_ui.py 가 못 박는다).
    같은 값으로 configure 하면 통째로 다시 그린다.
    """
    try:
        canvas.configure(bg=canvas["bg"])
    except tk.TclError:
        pass


class ScrollFit(object):
    """굴러가는 목록의 스크롤 영역을 내용에 맞춘다 - **몰아서 한 번만.**

    ## 왜 따로 두나

    예전에는 창마다 fit_scroll 을 <Configure> 에 걸고, 그 안에서
    update_idletasks 로 밀린 배치를 억지로 끝낸 뒤 높이를 쟀다. 그런데
    update_idletasks 가 또 <Configure> 를 일으켜서 **자기 자신을 다시
    불렀다.** 줄을 담을 때마다 앱 전체를 다시 배치하는 셈이라, 포켓몬
    관리 창 한 번 여는 데 이것만 12초가 쌓였고(프로파일 누계) 기술머신
    358줄은 2.3초 중 거의 전부가 이 한 줄이었다.

    여기서는 <Configure> 가 와도 **예약만** 한다. 캔버스 하나에 예약은
    하나뿐이라 수백 번 와도 한 번 돈다. 예약은 Tk 가 밀린 배치를 끝낸
    뒤에(after_idle) 돌기 때문에 update_idletasks 없이 재도 맞는 값이다.

    ## 규칙은 그대로다

    내용이 화면보다 짧으면 **스크롤할 게 없어야 한다.** bbox 를 그대로
    넣으면 두 줄뿐인데도 스크롤바가 움직이고 빈 화면이 보인다. 그래서
    그때는 스크롤 영역을 화면 크기로 두고 맨 위로 되돌린다.

    ## 쓰는 법

        self.fit = U.scroll_fitter(canvas, inner, wid)

    canvas 는 굴러가는 Canvas, inner 는 그 위에 create_window 로 올린
    Frame, wid 는 create_window 가 돌려준 번호다(없으면 None). 이 한 줄이

      · inner 의 <Configure>  -> 예약
      · canvas 의 <Configure> -> inner 폭을 캔버스 폭에 맞추고(wid) 예약

    을 **덧붙여(add="+")** 건다. 이미 직접 건 핸들러를 살려야 하면
    bind=False 로 만들고 그 핸들러에서 fit.schedule() 을 부르면 된다.

        fit.schedule()   곧 맞춘다. 몇 번을 불러도 한 번만 돈다. 보통 이것.
        fit.fit_now()    지금 바로 맞춘다. 밀린 배치를 **여기서 한 번**
                         끝내므로(update_idletasks) 비싸다. 줄을 다 담고
                         곧바로 yview_moveto 로 어떤 줄까지 굴려야 할 때만
                         쓴다 - 예약을 기다리면 그 사이 스크롤 영역이 옛
                         값이라 엉뚱한 자리로 간다.
        fit.cancel()     걸려 있는 예약을 거둔다. 안 불러도 캔버스가
                         없어지면 예약은 조용히 아무 일도 안 한다.

    예약은 캔버스가 아니라 **Tk 루트에** 건다. 위젯에 건 예약은 그 위젯이
    부서질 때 소리 없이 사라진다. 여기서는 그래도 괜찮지만, 같은 방식을
    쓰는 Chunked 는 예약이 사라지면 '아직 남았다(pending)' 로 영영 멈춰
    있고 틀까지 부수는 retire 는 중간에 끊긴다. 그래서 한 곳(루트)으로 맞춘다.
    """

    def __init__(self, cv, inner, wid=None, bind=True):
        self.cv = cv
        self.inner = inner
        self.wid = wid
        self._tk = cv._root()
        self._job = None
        if bind:
            inner.bind("<Configure>", self.schedule, add="+")
            cv.bind("<Configure>", self._on_canvas, add="+")

    def _on_canvas(self, e):
        if self.wid is not None:
            try:
                self.cv.itemconfigure(self.wid, width=e.width)
            except tk.TclError:
                pass
        self.schedule()

    def schedule(self, _e=None):
        if self._job is not None:
            return
        try:
            self._job = self._tk.after_idle(self._run)
        except tk.TclError:
            self._job = None

    def _run(self):
        self._job = None
        self._fit()

    def cancel(self):
        if self._job is None:
            return
        try:
            self._tk.after_cancel(self._job)
        except Exception:                                   # noqa: BLE001
            pass
        self._job = None

    def fit_now(self):
        self.cancel()
        try:
            self.cv.update_idletasks()
        except tk.TclError:
            return
        self._fit()
        # 방금 끝낸 배치가 일으킨 <Configure> 가 또 예약을 걸었다.
        # 이미 맞췄으니 거둔다.
        self.cancel()

    def _fit(self):
        try:
            h = self.inner.winfo_reqheight()
            view = self.cv.winfo_height()
            w = self.cv.winfo_width()
            if h <= view:
                self.cv.configure(scrollregion=(0, 0, w, view))
                self.cv.yview_moveto(0)
            else:
                self.cv.configure(scrollregion=(0, 0, w, h))
        except Exception:                                   # noqa: BLE001
            pass


def scroll_fitter(cv, inner, wid=None, bind=True):
    """ScrollFit 을 만들어 돌려준다. 쓰는 법은 ScrollFit 을 보라."""
    return ScrollFit(cv, inner, wid, bind)


class VirtualList(object):
    """줄이 수백~수천이어도 **화면에 보이는 만큼만** 위젯을 두는 목록.

    ## 왜

    줄마다 Frame 하나에 Label 을 대여섯 개씩 얹으면 포켓몬 400마리의 가방은 위젯이 5,600개다.
    만드는 데 2초(끊어서 만들어도 그동안 바탕화면의 도트까지 같이 끊긴다), 굴릴 때마다 그 위젯을
    전부 옮기느라 한 번에 40ms, 그리고 도구를 하나 쓸 때마다 전부 부수고 다시 만드느라 3초였다.
    윈도우는 위젯 하나하나가 창이라 더 느리다.

    여기서는 화면에 걸친 줄(+ 위아래 몇 줄)만 만들어 두고, 굴리면 **화면 밖으로 나간 줄을 들어온
    자리에 다시 쓴다.** 목록이 몇 줄이든 위젯은 서른 개 남짓이다. 여는 것도, 굴리는 것도, 목록을
    통째로 갈아 끼우는 것도 줄 수와 상관없다.

    ## 쓰는 법

        vl = U.VirtualList(parent, {"item": (30, make_item), "head": (26, make_head)}, bg=U.BG)
        vl.pack(fill="both", expand=True)
        vl.set([("head", "지닌 도구"), ("item", {...}), ("item", {...}), ...])

    kinds 는 {종류: (줄 높이 px, make)}. 종류마다 높이는 하나다 (줄 사이의 금도 그 높이에 넣는다).
    make(parent) 는 줄 하나를 만들어 돌려준다. 그 줄은

        .f             바깥 틀 (tk.Frame)
        .bind(data)    이 줄에 그 자료를 보여 준다. **다른 자료로 몇 번이고 다시 불린다** -
                       지난 자료의 흔적(색, 그림, 고름)이 남지 않게 다 다시 칠해야 한다.

    를 갖춘다. 고름처럼 줄 밖에서 정해지는 것은 bind 가 읽어 가게 하고(창의 값을 본다),
    바뀌면 refresh() 를 부른다 - 보이는 줄만 다시 칠하므로 싸다.

        vl.set(entries, keep=True)   목록을 통째로 바꾼다. keep 이면 보던 자리 그대로
        vl.refresh()                 보이는 줄을 다시 칠한다
        vl.see(i)                    i 번째 줄이 보이게 굴린다
        vl.index(pred)               pred(종류, 자료) 가 참인 첫 줄의 번호 (없으면 None)
        vl.shown()                   지금 화면에 걸친 [(번호, 줄)] - 위에서부터
        vl.canvas                    굴러가는 캔버스 (휠은 걸어 뒀다 - install_wheel 이 찾는다)
        vl.holder                    통째로 숨기거나 다시 담을 때 쓰는 바깥 틀
    """
    MARGIN = 3                  # 화면 위아래로 이만큼 더 만들어 둔다 (굴리는 순간 빈칸이 안 보이게)

    def __init__(self, parent, kinds, bg=BG, wheel=60):
        self.kinds = kinds
        self.entries = []
        self.tops = [0]         # 줄마다의 위쪽 y. 끝에 전체 높이가 하나 더 있다
        self.live = {}          # {번호: (종류, 줄, 캔버스 창 번호)} - 지금 만들어 둔 줄
        self.free = {}          # {종류: [(줄, 창 번호)]} - 화면 밖으로 나가 쉬는 줄
        self.made = 0           # 지금까지 만든 줄 위젯 수 (목록이 몇 줄이든 화면만큼이다)
        self._w = 1
        self.holder = tk.Frame(parent, bg=bg)
        self.canvas = cv = tk.Canvas(self.holder, bg=bg, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(self.holder, orient="vertical", command=self._drag)
        cv.configure(yscrollcommand=self._scrolled)
        self.bar.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        cv.bind("<Configure>", self._resized, add="+")
        scrollable(cv, wheel, after=self.sync)

    def pack(self, **kw):
        self.holder.pack(**kw)
        return self

    # ---- 목록
    def set(self, entries, keep=True):
        self.entries = list(entries)
        tops, y = [], 0
        for kind, _data in self.entries:
            tops.append(y)
            y += self.kinds[kind][0]
        tops.append(y)
        self.tops = tops
        for i in list(self.live):
            self._release(i)
        self._region()
        if not keep:
            try:
                self.canvas.yview_moveto(0)
            except tk.TclError:
                pass
        self.sync()

    def refresh(self):
        for i, (_kind, row, _wid) in list(self.live.items()):
            row.bind(self.entries[i][1])

    def index(self, pred):
        for i, (kind, data) in enumerate(self.entries):
            if pred(kind, data):
                return i
        return None

    def see(self, i):
        if i is None or not (0 <= i < len(self.entries)):
            return
        cv = self.canvas
        try:
            top, h = cv.canvasy(0), cv.winfo_height()
            total = max(self.tops[-1], h, 1)
            y0, y1 = self.tops[i], self.tops[i + 1]
            if y0 < top:
                cv.yview_moveto(y0 / float(total))
            elif y1 > top + h:
                cv.yview_moveto((y1 - h) / float(total))
        except tk.TclError:
            return
        self.sync()

    def shown(self):
        cv = self.canvas
        try:
            top, h = cv.canvasy(0), cv.winfo_height()
        except tk.TclError:
            return []
        return [(i, self.live[i][1]) for i in sorted(self.live)
                if self.tops[i + 1] > top and self.tops[i] < top + h]

    # ---- 굴러갈 때
    def _drag(self, *a):
        self.canvas.yview(*a)
        self.sync()

    def _scrolled(self, lo, hi):
        self.bar.set(lo, hi)
        self.sync()

    def _resized(self, e):
        if e.width != self._w:
            self._w = e.width
            for rows in ([v[1:] for v in self.live.values()], [x for xs in self.free.values() for x in xs]):
                for _row, wid in rows:
                    try:
                        self.canvas.itemconfigure(wid, width=e.width)
                    except tk.TclError:
                        pass
        self._region()
        self.sync()

    def _region(self):
        """굴릴 범위. 내용이 화면보다 짧으면 굴릴 것이 없어야 한다 (맨 위로 되돌린다)."""
        cv = self.canvas
        try:
            h = cv.winfo_height()
            total = self.tops[-1]
            cv.configure(scrollregion=(0, 0, max(1, self._w), max(total, h)))
            if total <= h:
                cv.yview_moveto(0)
        except tk.TclError:
            pass

    def sync(self):
        """화면에 걸친 줄(+ 위아래 몇 줄)에만 위젯을 둔다. 나간 줄은 쉬게 하고 들어온 줄에 다시 쓴다."""
        cv = self.canvas
        try:
            top, h = cv.canvasy(0), cv.winfo_height()
        except tk.TclError:
            return
        n = len(self.entries)
        lo = max(0, bisect.bisect_right(self.tops, top) - 1 - self.MARGIN)
        hi = min(n, bisect.bisect_left(self.tops, top + max(h, 1)) + self.MARGIN)
        for i in [i for i in self.live if not (lo <= i < hi)]:
            self._release(i)
        for i in range(lo, hi):
            if i not in self.live:
                self._acquire(i)

    def _acquire(self, i):
        kind, data = self.entries[i]
        height, make = self.kinds[kind]
        cv = self.canvas
        pool = self.free.get(kind)
        try:
            if pool:
                row, wid = pool.pop()
                cv.coords(wid, 0, self.tops[i])
                cv.itemconfigure(wid, state="normal")
            else:
                row = make(cv)
                wid = cv.create_window(0, self.tops[i], window=row.f, anchor="nw",
                                       width=max(1, self._w), height=height)
                self.made += 1
            row.bind(data)
        except tk.TclError:
            return
        self.live[i] = (kind, row, wid)

    def _release(self, i):
        kind, row, wid = self.live.pop(i)
        try:
            self.canvas.itemconfigure(wid, state="hidden")
        except tk.TclError:
            return
        self.free.setdefault(kind, []).append((row, wid))


class Chunked(object):
    """긴 목록을 몇 줄씩 끊어서 만든다.

    줄마다 Frame 과 Label 을 몇 개씩 만드는 목록은 수백 줄이면 만드는
    동안 창이 몇 초씩 얼어붙는다. 같은 Tk 스레드에서 도는 바탕화면
    도트도 그동안 같이 멈춘다. 다 만드는 시간은 못 줄여도, **첫 화면만큼
    먼저 만들고** 나머지를 조금씩 끊어 만들면 그 사이사이에 Tk 가 그리고
    입력을 받는다.

        job = U.Chunked(widget, items, build, first=25, size=30)

    build(item) 를 items 순서대로 부른다. 처음 first 개는 **그 자리에서**
    만들고, 나머지는 size 개씩 widget.after(1) 로 이어 만든다. 만들 때
    줄의 상태(고름, 흐림)까지 같이 칠해야 한다 - 다 만든 뒤 전부 다시
    칠하면 끊어 만든 보람이 없다.

        job.pending     아직 안 만든 것이 남았나
        job.flush()     남은 것을 지금 다 만든다. **아직 안 만든 줄을 고르거나
                        찾아야 하는 코드는 먼저 이걸 부른다.**
        job.cancel()    남은 것을 버린다. 목록을 새로 그리기 전에(다시
                        불러오기, 거르기) 반드시 부른다 - 안 그러면 옛 목록의
                        줄이 새 목록 뒤에 이어 붙는다.

    취소는 세대 번호로 한다. 예약을 거둬도 이미 꺼내진 예약이 한 번 더
    불릴 수 있어서, 불렸을 때 세대가 다르면 아무것도 안 한다.

    ## 다음 묶음 전에 앞 묶음의 배치를 끝낸다

    줄을 만드는 것 자체는 싸다(30줄에 20ms). 비싼 것은 Tk 가 idle 에 하는
    배치와 창 붙이기인데, 이게 **한 층씩** 내려간다 - 목록이 줄을 붙이면
    다음 idle 에 줄이 칸을 붙이고, 그다음 idle 에 칸이 그림을 붙인다.
    그런데 다음 묶음의 after(1) 은 늘 그보다 먼저 때가 되어서, 아래층
    배치가 전부 뒤로 밀렸다가 마지막 묶음 뒤에 **한꺼번에** 터졌다(가방
    200마리에서 1.6초 한 덩어리). 그래서 묶음을 만들기 전에 앞 묶음의
    배치를 update_idletasks 로 끝낸다. 밀린 일이 한 묶음치뿐이라 짧고,
    묶음 사이에는 입력과 그리기가 돈다.

    예약은 Tk 루트에 건다(ScrollFit 과 같은 까닭).
    """

    def __init__(self, widget, items, build, first=25, size=30, on_done=None):
        self.widget = widget
        self._tk = widget._root()
        self.items = list(items)
        self.build = build
        self.size = max(1, int(size))
        self.on_done = on_done
        self.i = 0
        self.gen = 0
        self._job = None
        self._step(first)
        self._next()

    @property
    def pending(self):
        return self.gen >= 0 and self.i < len(self.items)

    def _step(self, n):
        end = min(len(self.items), self.i + max(0, int(n)))
        while self.i < end:
            it = self.items[self.i]
            self.i += 1
            self.build(it)

    def _next(self):
        if self.gen < 0:
            return
        if self.i >= len(self.items):
            self._job = None
            done, self.on_done = self.on_done, None
            if done:
                done()
            return
        gen = self.gen
        try:
            self._job = self._tk.after(1, lambda: self._tick(gen))
        except tk.TclError:
            self.gen = -1                    # 창이 없어졌다

    def _tick(self, gen):
        self._job = None
        if gen != self.gen:
            return
        try:
            self._tk.update_idletasks()      # 앞 묶음의 배치를 먼저 끝낸다
            if gen != self.gen:
                return                       # 그 사이에 누가 취소했다
            self._step(self.size)
        except tk.TclError:
            self.gen = -1                    # 만드는 도중에 창이 닫혔다
            return
        self._next()

    def _drop_job(self):
        if self._job is not None:
            try:
                self._tk.after_cancel(self._job)
            except Exception:                               # noqa: BLE001
                pass
            self._job = None

    def flush(self):
        if not self.pending:
            return
        self._drop_job()
        self.gen += 1
        self._step(len(self.items) - self.i)
        self._next()

    def cancel(self):
        self._drop_job()
        self.gen = -1


def retire(frame, size=30):
    """다 쓴 목록 틀을 **먼저 숨기고, 속은 조금씩 부순다.**

    다시 불러올 때 옛 줄 수백 개를 한 번에 destroy 하면 그것만으로 창이
    멈춘다 - 가방에서 0.8초였다. 틀을 화면에서 빼는 것은 한 번이면 되므로
    먼저 빼고, 속의 위젯은 Chunked 로 나눠 부순 뒤 마지막에 틀을 부순다.
    숨긴 위젯은 그리지 않으니 그동안 새 목록이 먼저 보인다.

        old = self.list_frame
        self.list_frame = tk.Frame(parent, ...)
        self.list_frame.pack(..., before=old)
        U.retire(old)

    돌려주는 것은 Chunked 다(다 부쉈나 보려면 .pending).

    **뒤에서부터 부순다.** 앞줄을 부수면 남은 줄이 전부 한 칸씩 올라가서,
    숨겨 둔 줄 수백 개를 묶음마다 다시 옮긴다(가방에서 한 묶음에 0.5초가
    더 들었다). 끝줄을 부수면 남은 줄은 제자리라 옮길 것이 없다.
    """
    try:
        how = frame.winfo_manager()
        if how == "pack":
            frame.pack_forget()
        elif how == "grid":
            frame.grid_forget()
        elif how == "place":
            frame.place_forget()
        kids = list(reversed(frame.winfo_children()))
    except tk.TclError:
        return None

    def smash(w):
        try:
            w.destroy()
        except tk.TclError:
            pass

    return Chunked(frame, kids, smash, first=0, size=size,
                   on_done=lambda: smash(frame))


# ---------------------------------------------------------------- 한글 자판에서 복사·붙여넣기
# Tk 는 붙여넣기를 '<Command-v>' (윈도우는 '<Control-v>') 로 걸어 둔다 - **글쇠 이름이
# v 일 때만** 맞는다. 자판이 한글이면 같은 자리의 글쇠가 'ㅍ' 으로 들어와서 아무
# 일도 안 일어난다. 게시판에 글을 붙여 넣을 수 없다는 제보로 알았다 (1.8.0) -
# 한글로 쓰다가 붙여 넣으려면 자판이 한글인 것이 당연하다.
#
# 글쇠 이름이 아니라 **자리**로 본다. 영문 자판이면 손대지 않는다 (Tk 가 한다).
_EDIT_BY_CHAR = {"ㅁ": "<<SelectAll>>", "ㅊ": "<<Copy>>", "ㅍ": "<<Paste>>",
                 "ㅌ": "<<Cut>>", "ㅋ": "<<Undo>>"}
_EDIT_BY_MAC_VK = {0: "<<SelectAll>>", 6: "<<Undo>>", 7: "<<Cut>>", 8: "<<Copy>>",
                   9: "<<Paste>>"}
_EDIT_BY_WIN_VK = {65: "<<SelectAll>>", 67: "<<Copy>>", 86: "<<Paste>>", 88: "<<Cut>>",
                   90: "<<Undo>>"}
_EDIT_CLASSES = ("Text", "Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox")


def edit_event_for(keysym, char, keycode, mac):
    """Cmd/Ctrl 과 같이 눌린 글쇠가 뜻하는 편집 동작. 영문 자판이거나 모르는 글쇠면 None.

    맥의 keycode 는 (자리 << 24) | 글자 다 (Tk 8.6.11 부터). 자리가 0 인 글쇠(A)는
    위쪽이 비어서 글자로 가른다.
    """
    ks = keysym or ""
    if len(ks) == 1 and ks.lower() in "acvxz":
        return None                      # 영문 자판. Tk 의 원래 바인딩이 처리한다
    for c in (char, ks):
        if c in _EDIT_BY_CHAR:
            return _EDIT_BY_CHAR[c]
    try:
        kc = int(keycode)
    except (TypeError, ValueError):
        return None
    if not mac:
        return _EDIT_BY_WIN_VK.get(kc)
    try:
        c = chr(kc & 0xFFFF)
    except ValueError:
        c = ""
    if c in _EDIT_BY_CHAR:
        return _EDIT_BY_CHAR[c]
    if kc >> 24:
        return _EDIT_BY_MAC_VK.get((kc >> 24) & 0xFF)
    return None


def install_edit_keys(root):
    """입력칸(Text·Entry)에서 한글 자판으로도 복사·붙여넣기·잘라내기·전체 선택이 되게."""
    try:
        mac = root.tk.call("tk", "windowingsystem") == "aqua"
    except tk.TclError:
        return

    def on_key(e):
        ev = edit_event_for(e.keysym, e.char, e.keycode, mac)
        if not ev:
            return None
        try:
            e.widget.event_generate(ev)
        except tk.TclError:
            return None
        return "break"
    seq = "<Mod1-KeyPress>" if mac else "<Control-KeyPress>"
    for cls in _EDIT_CLASSES:
        try:
            root.bind_class(cls, seq, on_key)
        except tk.TclError:
            pass


def apply_theme(root):
    install_edit_keys(root)
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure(".", background=BG, foreground=FG, font=FONT,
                borderwidth=0, focuscolor=BG)
    s.configure("TFrame", background=BG)
    s.configure("TLabel", background=BG, foreground=FG, font=FONT)
    s.configure("TEntry", fieldbackground=INK, foreground=FG, insertcolor=ACCENT,
                borderwidth=0, padding=9, relief="flat")
    s.map("TEntry", fieldbackground=[("focus", INK)])
    s.configure("TScrollbar", background=BG3, troughcolor=INK, borderwidth=0,
                arrowcolor=FG_DIM, relief="flat")
    s.map("TScrollbar", background=[("active", BG4)])

    # 허브 창의 탭. 여기서 안 정하면 clam 테마의 회색 탭에 회색 글씨가
    # 그대로 나와서 어느 탭에 있는지도, 무슨 탭인지도 안 읽혔다.
    # 고른 탭은 창 바탕색으로 이어 붙이고 글씨를 금색으로, 나머지는
    # 어두운 띠에 흐린 글씨로 두어 서로 확실히 갈린다.
    # clam 은 탭과 판 둘레에 밝은 회색 선을 그린다(bordercolor·lightcolor·
    # darkcolor). borderwidth=0 으로는 안 지워져서 색을 바탕색에 맞춘다.
    s.configure("TNotebook", background=BG, borderwidth=0,
                bordercolor=BG, lightcolor=BG, darkcolor=BG,
                tabmargins=[6, 6, 6, 0])
    s.configure("TNotebook.Tab", background=BG3, foreground=FG_DIM,
                padding=[12, 7], borderwidth=0, font=FONT,
                bordercolor=BG, darkcolor=BG)
    s.map("TNotebook.Tab",
          background=[("selected", BG), ("active", BG4)],
          foreground=[("selected", ACCENT), ("active", FG)],
          lightcolor=[("selected", BG), ("", BG3)],
          # clam 은 고른 탭만 padding 을 '6 4 6 2' 로 바꿔 다른 크기로
          # 그린다 (style map 은 덮어쓰지 않고 합쳐져서 그 항목이 남는다).
          # 그대로 두면 고른 탭이 좁고 낮아져 누를 때마다 줄이 흔들린다.
          # 전부 같은 값으로 못 박는다.
          padding=[("selected", [12, 7])])
    from . import skins
    skins.theme(root, s)             # 고른 화면 테마가 위젯의 빛깔을 바꾼다 (기본 테마는 아무것도 안 한다)
    return s


def entry(parent, textvariable, show=None, focus_border=LINE2, width=None):
    """각진 테두리를 두른 입력칸. 포커스가 오면 테두리가 금색이 된다."""
    box = tk.Frame(parent, bg=INK, highlightthickness=2,
                   highlightbackground=LINE, highlightcolor=ACCENT, bd=0)
    e = tk.Entry(box, textvariable=textvariable, show=show, bg=INK, fg=FG,
                 insertbackground=ACCENT, relief="flat", bd=0, font=FONT,
                 highlightthickness=0, width=width or 10)
    e.pack(fill="both", expand=True, padx=10, pady=9)

    def on_in(_e):
        box.configure(highlightbackground=ACCENT)

    def on_out(_e):
        box.configure(highlightbackground=LINE)
    e.bind("<FocusIn>", on_in)
    e.bind("<FocusOut>", on_out)
    box.entry = e
    return box


# ---------------------------------------------------------------- 도구
# 답을 Tk 스레드로 넘기는 간격(ms). 일이 남아 있을 때만 돈다.
DRAIN_MS = 15


def run_async(root, fn, on_done):
    """네트워크 호출을 딴 스레드로 돌리고 결과를 tk 스레드로 되돌린다.

    ## 되돌리는 길은 하나다

    예전에는 부를 때마다 그 일 전용 확인 고리를 걸어 50ms 뒤, 그다음
    60ms 마다 '끝났나' 를 물었다. 끝난 일도 최대 110ms 를 더 기다렸고,
    기술머신 창처럼 예순 개를 한꺼번에 던지면 예순 고리가 서로 뒤에
    줄을 서서 평균 1.4초씩 밀렸다.

    이제 일이 끝나면 **큐에 넣고**, Tk 쪽에서는 창(Tcl 인터프리터)마다
    고리 **하나**가 DRAIN_MS 마다 큐를 비운다. 기다리는 일이 있을 때만
    돈다 - 다 끝나면 멈추고, 새 일을 부를 때(Tk 스레드에서) 다시 건다.

    **인터프리터마다 따로 둔다.** 검사는 Tk 를 만들었다 부쉈다 한다.
    부서진 창에 남은 답이 새 창의 고리에서 불리면 없는 위젯을 만진다.
    예전처럼 부서진 창의 답은 그냥 안 불린다.

    **답 안에서 창을 띄우고 기다려도(wait_window) 다른 답은 온다.**
    진화 알림이 그렇다 - 답 안에서 창을 띄우고, 그 창의 도트는 또 다른
    답으로 온다. 고리가 그 답 하나를 끝내기만 기다리면 도트가 창을 닫을
    때까지 안 뜬다. 그래서 답을 부르기 전에, 남은 일이 있으면 다음 고리를
    먼저 걸어 둔다.
    """
    # 진짜 Tk 위젯이면 창(인터프리터)의 뿌리에 고리를 건다. 검사가 쓰는
    # 가짜 루트처럼 after 만 있는 것도 받는다 - 예전 run_async 는 after 만
    # 불렀으므로, 그걸 믿고 만든 검사(test_new_settings)가 여기서 죽었다.
    top = root._root() if hasattr(root, "_root") else root
    st = _async_state(top)

    def worker():
        try:
            item = (on_done, fn(), None)
        except Exception as e:                   # noqa: BLE001
            item = (on_done, None, e)
        st["q"].put(item)
        # 오류면 item -> 예외 -> 추적(traceback) -> 이 틀 -> item 으로 고리가 생겨, 답을 받은 창(on_done)까지 GC 를
        # 기다리게 된다 - GC 가 작업 스레드에서 돌면 그 창의 그림을 그 스레드에서 지우느라 막힌다 (2.1.3, ui_gacha._drop_images)
        del item

    with st["lock"]:
        st["n"] += 1
    threading.Thread(target=worker, daemon=True).start()
    if st["job"] is None:
        _pump(top, st)


def _async_state(top):
    st = getattr(top, "_poket_async", None)
    if st is None:
        st = {"q": queue.Queue(), "n": 0, "job": None,
              "lock": threading.Lock()}
        top._poket_async = st
    return st


def _pump(top, st):
    """다음 고리를 건다. 창이 부서졌으면 걸지 않는다(남은 답은 버린다)."""
    try:
        st["job"] = top.after(DRAIN_MS, lambda: _drain(top, st))
    except tk.TclError:
        st["job"] = None


def _drain(top, st):
    st["job"] = None
    while True:
        try:
            on_done, r, e = st["q"].get_nowait()
        except queue.Empty:
            break
        with st["lock"]:
            st["n"] -= 1
            more = st["n"] > 0
        if more and st["job"] is None:
            _pump(top, st)
        try:
            on_done(r, e)
        except tk.TclError as err:
            # 답이 오기 전에 창을 닫으면, 그리려던 위젯이 이미 없다.
            # ("invalid command name ...") 고칠 것이 없는 상황이라 조용히
            # 넘긴다 - 다만 무엇이었는지는 남긴다. 탭으로 합치면서 여섯
            # 화면이 한꺼번에 닫히다 보니 더 자주 만난다.
            from . import config
            config.log("창이 닫힌 뒤 도착한 응답을 버립니다: %s" % err)
        except Exception:                                   # noqa: BLE001
            # 하나가 터져도 뒤에 줄 선 답은 불러야 한다. 무엇이 터졌는지는
            # 예전과 같은 길(Tk 의 오류 보고)로 넘긴다.
            try:
                top.report_callback_exception(*sys.exc_info())
            except Exception:                               # noqa: BLE001
                pass
    with st["lock"]:
        more = st["n"] > 0
    if more and st["job"] is None:
        _pump(top, st)


def gender_mark(g):
    return {"M": "♂", "F": "♀"}.get(g, "")


def gender_color(g):
    return {"M": INFO, "F": PINK}.get(g, FG_DIM)


# ---------------------------------------------------------------- 뜨는 메뉴
@skins.skinnable
class PopupMenu(object):
    """tkinter 로 직접 그리는 메뉴.

    맥에서는 `tk.Menu` 를 쓸 수 없다. aqua 에서 그것은 NSMenu 이고, NSMenu 가
    열리면 macOS 가 중첩 런루프를 돌리는데 그 동안 Tk 의 `after` 타이머가
    발화하면서 파이썬이 통째로 죽는다(GIL 오류). 이 게임은 도트를 움직이려고
    `after` 를 쉬지 않고 도니 메뉴를 여는 순간이 곧 마지막이다.

    그래서 창으로 직접 그린다. 생김새는 이 게임의 다른 창과 같다.

    rows 는 이렇게 준다. None 은 구분선이다.

        [None,
         {"text": "정보 보기", "command": fn},
         {"text": "이름표 보이기", "command": fn, "checked": True},
         {"text": "버전 1.0.8", "enabled": False},
         {"text": "바로 가기", "header": True},
         {"text": "가방", "command": fn, "indent": 1},
         {"text": "배틀", "group": True, "open": False, "command": flip}]

    group 줄은 접고 펴는 묶음이다 (맥 트레이의 하위 메뉴 - tray_mac). 글 뒤에 ▸(접힘) / ▾(펼침)을 그리고,
    누르면 command 만 부르고 **메뉴를 닫지 않는다**. 펼친 줄을 넣어 다시 그리는 것은 부른 쪽이 redraw 로 한다.

    닫히는 규칙(바깥 누르기 · Esc · 감시 고리)과 놓는 자리는 여기 것을 그대로 쓴다. 테마는 창 안을
    짓는 고리(_paint · _row)와 줄 높이(_line_height · _rows_height)만 바꾼다.
    """

    W = 250
    _open = []          # 지금 떠 있는 것들. 새로 열 때 먼저 닫는다.

    def __init__(self, root, rows, x, y, width=None, anchor="nw", on_close=None):
        self.root = root
        self.win = self.catcher = None
        self.width = width or self.W
        self._width0 = self.width       # _paint 가 단 수만큼 늘리기 전 (redraw 가 되돌린다)
        self._at = (x, y, anchor)       # 놓은 자리 (redraw 가 같은 자리에 다시 맞춘다)
        self._watch_job = None
        self._on_close = on_close
        self._was_down = PLAT.mouse_buttons_down()
        close_all()
        self.cols = self._columns_for(rows, x, y)
        self._build(rows)
        self._place(x, y, anchor)
        PopupMenu._open.append(self)
        self._watch()

    # ---------------- 만들기 ----------------
    def _columns_for(self, rows, x, y):
        """몇 단으로 놓을까. 한 단으로 그 화면에 다 안 들어가면 옆으로 나눈다.

        박스 고르기는 서른두 줄이다 (1.9.2). 화면이 낮으면 아래 줄이 화면
        밖으로 나가 누를 수가 없다. 글자를 줄이지 않고 단을 늘린다.
        """
        try:
            line = self._line_height()
            _x1, sy1, _x2, sy2 = screen_at(self.root, x, y)
            room = max(line * 4, (sy2 - sy1) - 60)
        except Exception:                                   # noqa: BLE001
            return 1
        need = self._rows_height(rows, line)
        return max(1, -(-int(need) // int(room)))

    def _line_height(self):
        """보통 줄 하나의 높이 (몇 단으로 놓을지 셀 때 - 테마가 바꾼다)."""
        from tkinter import font as tkfont
        return tkfont.Font(root=self.root, font=FONT).metrics("linespace") + 5

    def _rows_height(self, rows, line):
        """줄들을 한 단에 놓았을 때의 높이 (구분선 · 위아래 여백까지)."""
        return sum(h(9) if r is None else line for r in rows) + 12

    def _split(self, rows):
        """단마다 나눈 줄들. 한 단이면 [rows]."""
        cols = max(1, min(getattr(self, "cols", 1), len(rows) or 1))
        if cols <= 1:
            return [rows]
        per = -(-len(rows) // cols)
        return [rows[i:i + per] for i in range(0, len(rows), per)]

    @staticmethod
    def _can_pick(row):
        """누를 수 있는 줄인가 - 꺼 두지 않았고 할 일이 있다."""
        return bool(row.get("enabled", True) and row.get("command") is not None)

    def _choose(self, fn):
        """줄을 골랐다. 메뉴를 먼저 닫는다 - 창이 메뉴 뒤로 들어가면 안 보인다."""
        self.close()
        fn()

    def _build(self, rows):
        cat = tk.Toplevel(self.root)
        cat.overrideredirect(True)
        # 바깥을 누르면 닫히게 화면을 덮는다. 거의 안 보이지만 클릭은 받는다.
        cat.attributes("-alpha", 0.01)
        cat.configure(bg="#000000")
        # **모니터 전체를 덮는다.** 주 화면만 덮으면 다른 모니터를 눌렀을
        # 때 메뉴가 안 닫힌다.
        bx1, by1, bx2, by2 = all_screens(self.root)
        cat.geometry("%dx%d+%d+%d" % (bx2 - bx1, by2 - by1, bx1, by1))
        cat.bind("<Button-1>", lambda e: self.close())
        for seq in ("<Button-2>", "<Button-3>"):
            cat.bind(seq, lambda e: self.close())
        if sys.platform.startswith("win"):
            PLAT.raise_above(cat)          # -topmost 를 직접 걸면 윈도우에서 (0, 0) 으로 튄다 (_place 와 같다)
        else:
            # 맥은 예전 그대로 - 만들자마자 걸면 씹혀서 덮개가 보통 층이고, 바깥 누름은 아래 창 · 다른 앱으로 간다
            # (닫기는 _watch 가 한다). raise_above 로 진짜 위로 올리면 바깥 첫 누름을 덮개가 먹는다
            cat.attributes("-topmost", True)
        self.catcher = cat

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.bind("<Escape>", lambda e: self.close())
        self.win = win
        self._paint(win, rows)

    def _paint(self, win, rows):
        """메뉴 창 안을 짓는다 (테마가 바꾼다). 단이 여럿이면 self.width 를 그만큼 늘린다."""
        win.configure(bg=BG2, highlightthickness=1, highlightbackground=LINE2)
        body = tk.Frame(win, bg=BG2)
        body.pack(fill="both", expand=True, padx=1, pady=6)
        groups = self._split(rows)
        if len(groups) > 1:
            # 단마다 같은 폭. 창 폭은 _place 가 width 로 못박으므로 여기서 늘린다.
            self.width = self.width * len(groups)
            holders = []
            for i, _g in enumerate(groups):
                body.columnconfigure(i, weight=1, uniform="col")
                col = tk.Frame(body, bg=BG2)
                col.grid(row=0, column=i, sticky="new")
                holders.append(col)
        else:
            holders = [body]
        for group, holder in zip(groups, holders):
            for row in group:
                if row is None:
                    tk.Frame(holder, bg=LINE, height=h(1)).pack(fill="x", padx=8, pady=4)
                    continue
                self._row(holder, row)

    def _row(self, body, row):
        text = row.get("text", "")
        indent = row.get("indent", 0)
        if row.get("header"):
            tk.Label(body, text=text, bg=BG2, fg=FG_FAINT, anchor="w",
                     font=FONT_XS, bd=0, highlightthickness=0,
                     width=1).pack(fill="x", padx=10 + indent * 12,
                                   pady=(4, 0))
            return
        enabled = self._can_pick(row)
        checked = row.get("checked")
        mark = "" if checked is None else ("✓ " if checked else "    ")
        font = FONT_B if row.get("bold") else FONT
        lab = tk.Label(body, text=mark + text, bg=BG2, anchor="w",
                       fg=FG if row.get("enabled", True) else DISABLED_FG,
                       font=font, bd=0, highlightthickness=0, width=1)
        lab.pack(fill="x", padx=8 + indent * 12, ipady=2)
        group = bool(row.get("group"))
        if group:
            # 접고 펴는 묶음: 글 뒤에 ▸ / ▾. 글자(▸ ▾)로 쓰면 한글 글꼴에 없어 크기가 제각각이라 그린다 (mark_image)
            try:
                lab.configure(image=mark_image(lab, font, FG_DIM, "down" if row.get("open") else "right",
                                               left=space_px(lab, font, 2)), compound="right")
            except Exception:                               # noqa: BLE001
                lab.configure(text="%s  %s" % (text, "▾" if row.get("open") else "▸"))
        if not enabled:
            return
        # **`pointinghand` 는 맥에만 있다.** 윈도우 Tk 은 그 이름을 모르고
        # `bad cursor spec` 으로 그 자리에서 죽는다. 이 메뉴가 그동안
        # 맥에서만 돌아서(윈도우는 tk.Menu 를 쓴다) 안 드러났을 뿐이다.
        # `hand2` 는 양쪽에 다 있다.
        try:
            lab.configure(cursor="pointinghand")
        except tk.TclError:
            lab.configure(cursor="hand2")
        lab.bind("<Enter>", lambda e, w=lab: w.configure(bg=BG4))
        lab.bind("<Leave>", lambda e, w=lab: w.configure(bg=BG2))
        if group:
            # 묶음은 메뉴를 닫지 않는다 - 펼친 줄을 그 자리에서 고를 수 있어야 한다 (다시 그리기는 부른 쪽이 redraw)
            lab.bind("<Button-1>", lambda _e, fn=row["command"]: fn())
            return
        lab.bind("<Button-1>", lambda _e, fn=row["command"]: self._choose(fn))

    def _place(self, x, y, anchor):
        win = self.win
        win.geometry("%dx10+0+0" % (self.width + 2))   # 너비를 먼저 못박는다
        win.update_idletasks()
        win.geometry("%dx%d+%d+%d" % self._spot(x, y, anchor))
        # **PLAT.raise_above 로 건다.** 윈도우에서 테두리 없는 창에 geometry 뒤 -topmost 를 직접 걸면 창이 화면 왼쪽
        # 위 (0, 0) 으로 튄다 (1.0.12 의 설명 말풍선과 같은 버그). 기본 화면은 윈도우에서 tk.Menu 를 써서 안 드러났고,
        # 늘 이 메뉴를 쓰는 화면 테마(박스 고르기 · 타입 · 옮기기 ...)에서 메뉴가 왼쪽 위에 떴다 (2026-11-01 사용자).
        PLAT.raise_above(win)
        win.lift()

    def _spot(self, x, y, anchor):
        """창의 (너비, 높이, x, y) - 안을 다 지은 뒤에 부른다."""
        w = self.width + 2
        h = self.win.winfo_reqheight()
        # **누른 그 화면 안에 가둔다.** 주 화면 크기로만 자르면, 모니터가
        # 두 대일 때 두 번째 화면에서 부른 메뉴가 첫 화면으로 끌려간다 -
        # 사용자 눈에는 "눌렀는데 아무 일도 안 일어난다" 로 보인다.
        sx1, sy1, sx2, sy2 = screen_at(self.root, x, y)
        if "e" in anchor:
            x -= w
        if "s" in anchor:
            y -= h
        x = max(sx1 + 4, min(int(x), sx2 - w - 4))
        y = max(sy1 + 2, min(int(y), sy2 - h - 8))
        return w, h, x, y

    def redraw(self, rows):
        """같은 창 · 같은 자리에서 줄만 새로 그린다 (맥 트레이에서 묶음을 접고 펼 때, 열린 채 갱신할 때).

        메뉴를 새로 띄우면 창이 사라졌다 다시 뜨며 깜박이고, 덮개 · 바깥 누르기 감시도 처음부터 다시 선다.
        여기서는 창 · 덮개 · 감시 고리를 그대로 두고 안만 바꾼다. 놓는 기준점(anchor)이 그대로라 위에서
        내려오는 메뉴는 누른 줄이 손 밑에 남는다. 닫힌 뒤에 부르면 아무 일도 안 한다.
        """
        win = self.win
        if win is None:
            return
        x, y, anchor = self._at
        self.width = self._width0           # _paint 가 단 수만큼 늘려 둔 것을 되돌린다
        self.cols = self._columns_for(rows, x, y)
        for c in win.winfo_children():
            c.destroy()
        self._paint(win, rows)
        win.update_idletasks()
        # **(0, 0) 을 거치지 않는다** (_place 의 첫 줄처럼). 떠 있는 창이라 한순간 왼쪽 위로 튀는 것이 보인다
        win.geometry("%dx%d+%d+%d" % self._spot(x, y, anchor))
        # 다시 그리게 한 누름(묶음 줄)은 바깥 누름이 아니다 - 접혀서 창이 줄면 손이 창 밖에 남을 수 있다 (__init__ 과 같다)
        self._was_down = PLAT.mouse_buttons_down()

    # ---------------- 닫기 ----------------
    # ---------------- 바깥을 누르면 닫는다 ----------------
    def _watch(self):
        """마우스가 메뉴 **밖에서** 눌리면 닫는다.

        화면을 덮는 catcher 만으로는 맥에서 부족했다. Tk 은 앱이 활성일
        때만 클릭을 받으므로, 다른 앱의 창을 누르면 그 클릭이 우리에게
        오지 않는다. 그래서 메뉴가 그대로 떠 있었다.

        여기서는 Tk 을 거치지 않고 **눌린 단추를 직접 물어본다**
        (NSEvent.pressedMouseButtons). 앱이 비활성이어도 답이 온다.
        우클릭을 받는 것과 같은 방식이다.

        윈도우에서는 mouse_buttons_down() 이 늘 0 이라 이 고리가 아무
        일도 안 한다 - 거기서는 catcher 가 이미 제 몫을 한다.
        """
        if self.win is None:
            return
        try:
            down = PLAT.mouse_buttons_down()
            if down and not self._was_down and not self._inside():
                return self.close()
            self._was_down = down
        except Exception:                                   # noqa: BLE001
            pass
        try:
            self._watch_job = self.root.after(60, self._watch)
        except Exception:                                   # noqa: BLE001
            self._watch_job = None

    def _inside(self):
        """마우스가 메뉴 위에 있나. 모르겠으면 True (섣불리 안 닫는다)."""
        try:
            x, y = self.root.winfo_pointerxy()
            w = self.win
            wx, wy = w.winfo_rootx(), w.winfo_rooty()
            return (wx <= x <= wx + w.winfo_width()
                    and wy <= y <= wy + w.winfo_height())
        except Exception:                                   # noqa: BLE001
            return True

    def close(self):
        if self._watch_job is not None:
            try:
                self.root.after_cancel(self._watch_job)
            except Exception:                               # noqa: BLE001
                pass
            self._watch_job = None
        for w in (self.win, self.catcher):
            try:
                if w is not None:
                    w.destroy()
            except Exception:                               # noqa: BLE001
                pass
        self.win = self.catcher = None
        try:
            PopupMenu._open.remove(self)
        except ValueError:
            pass
        # 닫힌 것을 알린다 (한 번만). 고른 줄의 명령보다 **먼저** 불린다 - click 이
        # 메뉴를 먼저 닫고 명령을 부르기 때문이다.
        fn, self._on_close = self._on_close, None
        if fn:
            try:
                fn()
            except Exception:                               # noqa: BLE001
                pass

    def alive(self):
        return self.win is not None


def close_all():
    """떠 있는 메뉴를 전부 닫는다."""
    for m in list(PopupMenu._open):
        m.close()


class ScrollMenu(PopupMenu):
    """줄이 많은 메뉴 - visible 줄 높이까지만 보이고 나머지는 휠 · 스크롤바로 굴린다 (2.5.9, 게시판 #1015).

        ScrollMenu(root, rows, x, y, width=220, head=[...], fixed=[...], focus=i)

    rows 가 굴러가는 줄들, head 는 그 위에 · fixed 는 그 아래에 늘 보이는 줄들 (구분선을 사이에 넣는다).
    열 때 focus 번째 줄이 가운데쯤 보이게 굴려 둔다.

    박스 고르기 · 박스 옮기기가 이것을 쓴다. PopupMenu 는 한 단에 안 들어가면 옆으로 단을 늘렸고 (1.9.2), 윈도우 기본 화면은
    tk.Menu 라 화면 높이만큼 길게 내려왔다 - 박스가 서른두 개만 돼도 '너무 길어서 잘 안 보인다' (11/27 #1015).
    휠은 install_wheel 로 받는다. 윈도우 Tk 은 휠을 포커스 창(박스 창)으로 보내는데, 그 창도 install_wheel 을 걸어
    두었고 그것이 마우스 밑의 위젯에서 캔버스를 찾아 올라가므로 여기 캔버스가 굴러간다.
    """
    VISIBLE = 12

    def __init__(self, root, rows, x, y, width=None, anchor="nw", on_close=None, head=None, fixed=None,
                 focus=None, visible=None):
        self.head = list(head or [])
        self.fixed = list(fixed or [])
        self.focus = focus
        self.visible = max(3, int(visible or self.VISIBLE))
        self.canvas = self.inner = None
        self._xy = (x, y)
        PopupMenu.__init__(self, root, rows, x, y, width=width, anchor=anchor, on_close=on_close)
        self._see_focus(len(rows))

    def _columns_for(self, rows, x, y):
        return 1                                        # 단을 늘리지 않고 굴린다

    def _paint(self, win, rows):
        win.configure(bg=BG2, highlightthickness=1, highlightbackground=LINE2)
        body = tk.Frame(win, bg=BG2)
        body.pack(fill="both", expand=True, padx=1, pady=6)
        top = self._block(body, self.head, sep_after=True)
        if top is not None:
            top.pack(fill="x")
        holder = tk.Frame(body, bg=BG2)
        holder.pack(fill="x")
        cv = tk.Canvas(holder, bg=BG2, highlightthickness=0, bd=0, width=1, height=1)
        inner = tk.Frame(cv, bg=BG2)
        wid = cv.create_window(0, 0, window=inner, anchor="nw")
        for row in rows:
            if row is None:
                tk.Frame(inner, bg=LINE, height=h(1)).pack(fill="x", padx=8, pady=4)
            else:
                self._row(inner, row)
        foot = self._block(body, self.fixed, sep_before=True)
        inner.update_idletasks()
        total = max(1, inner.winfo_reqheight())
        n = len(rows) or 1
        view = int(round(total * min(n, self.visible) / float(n)))
        # 화면이 낮으면 거기에 맞춘다 (아래 고정 줄 · 위아래 여백까지 들어가게)
        try:
            _sx1, sy1, _sx2, sy2 = screen_at(self.root, *self._xy)
            room = (sy2 - sy1) - 60 - 12 - sum(b.winfo_reqheight() for b in (top, foot) if b is not None)
            view = max(min(total, int(self._line_height()) * 3), min(view, room))
        except Exception:                                   # noqa: BLE001
            pass
        cv.configure(height=view, scrollregion=(0, 0, 1, total))
        if total > view + 1:                                # 다 들어가면 막대가 없다
            bar = ttk.Scrollbar(holder, orient="vertical", command=cv.yview)
            cv.configure(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")
        cv.pack(side="left", fill="x", expand=True)
        cv.bind("<Configure>", lambda e: cv.itemconfigure(wid, width=e.width), add="+")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)), add="+")
        if foot is not None:
            foot.pack(fill="x")
        scrollable(cv, 60)
        install_wheel(win)
        self.canvas, self.inner = cv, inner

    def _block(self, body, rows, sep_before=False, sep_after=False):
        """늘 보이는 줄 묶음 (head · fixed). 없으면 None. 아직 담지 않는다 - 차례는 _paint 가 정한다."""
        if not rows:
            return None
        f = tk.Frame(body, bg=BG2)
        if sep_before:
            tk.Frame(f, bg=LINE, height=h(1)).pack(fill="x", padx=8, pady=4)
        for row in rows:
            if row is None:
                tk.Frame(f, bg=LINE, height=h(1)).pack(fill="x", padx=8, pady=4)
            else:
                self._row(f, row)
        if sep_after:
            tk.Frame(f, bg=LINE, height=h(1)).pack(fill="x", padx=8, pady=4)
        f.update_idletasks()
        return f

    def _see_focus(self, n):
        """focus 번째 줄이 가운데쯤 오게 굴린다."""
        if self.canvas is None or self.focus is None or n <= self.visible:
            return
        try:
            self.canvas.update_idletasks()
            top = max(0, int(self.focus) - self.visible // 2)
            self.canvas.yview_moveto(top / float(n))
        except tk.TclError:
            pass


def screen_at(root, x, y):
    """그 점이 있는 화면의 Tk 좌표 (x1, y1, x2, y2).

    어느 화면에도 안 들어가면 주 화면을 준다.
    """
    from . import platform_os as PLAT
    got = PLAT.screens(root.winfo_screenwidth(), root.winfo_screenheight())
    for s in got:
        if s[0] <= x < s[2] and s[1] <= y < s[3]:
            return s
    return got[0]


def all_screens(root):
    """모든 화면을 덮는 사각형."""
    from . import platform_os as PLAT
    got = PLAT.screens(root.winfo_screenwidth(), root.winfo_screenheight())
    return (min(s[0] for s in got), min(s[1] for s in got),
            max(s[2] for s in got), max(s[3] for s in got))
