# -*- coding: utf-8 -*-
"""꾸미기 그림 (버전 2, 시안 4 - 사용자 '좋다 좋아 아주 좋아', 10/30). 목록 · 규칙은 common/deco.py.

장식은 **도트보다 두 배 촘촘한 칸**으로 그렸다. 바탕화면 포켓몬은 도트를 두 배쯤 키워 그리므로 촘촘한 칸 하나가
화면 픽셀 하나다 - 그래서 왕관 루비 구슬의 하이라이트, 꽃잎 사이 선, 진주알의 빛이 산다 (deco_place 가 얹는다).
효과(발자국 · 별가루 · 꽃잎 · 하트 · 발밑 빛)도 같은 칸으로 그렸다 (deco_fx 가 그린다).

꽃은 꽃잎 다섯 장을 계산으로 찍고 사이를 선으로 나눈 것(시안의 flower5.flower(11, 0.3, 0.18))을 격자로 굳혔다.
꽃핀의 파란 핀은 뺐다 (사용자 '오히려 더 이상하다').

사이트 안내서의 꾸미기 장(docs/guide/#deco)도 이 그림을 쓴다 - 고치면 tools/make_site_deco.py 를 다시 돌린다.

2.1.0 에 더한 것 (랜덤 캡슐): 화관 · 별 머리핀 · 선글라스 · 하트 선글라스 · 나비넥타이, 효과 비눗방울 · 음표 ·
눈송이. 선글라스는 렌즈 한 알만 그려 두고 **눈 사이 거리에 맞춰 부르는 쪽이 이어 붙인다**(glasses) - 종마다 눈
간격이 달라서 한 장짜리 그림으로는 눈에 안 맞았다(사용자 '눈 위치 · 머리 위치가 제대로 착용하지 않은 것 같다').
"""
import functools

from PIL import Image

T = (0, 0, 0, 0)


def grid(rows, pal):
    w = max(len(r) for r in rows)
    im = Image.new("RGBA", (w, len(rows)), T)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                im.putpixel((x, y), pal[ch])
    return im


def scaled(im, k):
    """정수 배로 키운다 (도트가 살게 NEAREST). 1 이면 그대로."""
    k = max(1, int(k))
    return im if k == 1 else im.resize((im.width * k, im.height * k), Image.NEAREST)


# ---------------------------------------------------------------- 왕관 (17 x 10) - 뾰족한 끝 셋 위에 루비 구슬
CROWN = [
    ".ooo...ooo...ooo.",
    "oWRRo.oWRRo.oWRRo",
    "oRRDo.oRRDo.oRRDo",
    ".oYo...oYo...oYo.",
    "oLYDo.oLYDo.oLYDo",
    "oLLYDoLLYDDoLYYDo",
    "oLWLLLLLLLLLLLLLo",
    "oYYRYYYYBYYYYRYYo",
    "oDDDDDDDDDDDDDDDo",
    ".ooooooooooooooo.",
]
METALS = {
    "gold": {"o": (112, 62, 14, 255), "L": (255, 232, 132, 255), "Y": (248, 190, 46, 255),
             "D": (200, 122, 24, 255), "W": (255, 255, 236, 255)},
    "silver": {"o": (66, 74, 98, 255), "L": (246, 249, 255, 255), "Y": (200, 210, 228, 255),
               "D": (128, 140, 168, 255), "W": (255, 255, 255, 255)},
    "bronze": {"o": (88, 44, 18, 255), "L": (250, 200, 150, 255), "Y": (212, 132, 72, 255),
               "D": (148, 82, 40, 255), "W": (255, 236, 214, 255)},
}
GEM = {"R": (232, 38, 76, 255), "B": (64, 156, 255, 255)}

# 반짝임 (7 x 7) - 왕관 오른쪽 구슬 위에서 가끔 (작은 점 -> 십자 -> 별 -> 십자 -> 점)
_S = {"W": (255, 255, 255, 255), "Y": (255, 246, 176, 255), "y": (255, 236, 120, 255)}
GLINT = [
    [".......", ".......", ".......", "...W...", ".......", ".......", "......."],
    [".......", ".......", "...Y...", "..YWY..", "...Y...", ".......", "......."],
    ["...y...", "...Y...", "...W...", "yYWWWYy", "...W...", "...Y...", "...y..."],
    [".......", "...y...", "...Y...", ".yYWYy.", "...Y...", "...y...", "......."],
    [".......", ".......", "...y...", "..yWy..", "...y...", ".......", "......."],
]

# ---------------------------------------------------------------- 리본 (11 x 8)
BOW = [
    ".oo.....oo.",
    "oprooooorpo",
    "oprRoKoRrpo",
    "oRRRoKoRRDo",
    "oRRDoooDRDo",
    ".oDo.o.oDo.",
    "..o.oRo.o..",
    "....oDo....",
]
BOW_PAL = {"o": (150, 40, 86, 255), "p": (255, 236, 244, 255), "r": (255, 176, 206, 255),
           "R": (246, 120, 168, 255), "D": (204, 72, 128, 255), "K": (232, 92, 148, 255)}

# ---------------------------------------------------------------- 꽃핀 (꽃 13 x 12 + 잎)
FLOWER = [
    ".....ooo.....",
    "....oppPo....",
    "...oopPPoo...",
    "..opPPPDDpo..",
    ".opPPPDDpPPo.",
    "oPPPDocoPPPDo",
    ".oPDDCCCPDDo.",
    "..oppPCppDo..",
    "..opPPppPPo..",
    "..oPPDDPPDo..",
    "..oPDDoPDDo..",
    "...ooo.ooo...",
]
FLOWER_PAL = {"p": (255, 238, 246, 255), "P": (255, 176, 210, 255), "D": (240, 122, 172, 255),
              "C": (255, 210, 60, 255), "c": (255, 248, 196, 255), "o": (190, 64, 124, 255)}
LEAF = [
    "..oo",
    ".oGo",
    "oGgo",
    "oGo.",
    ".o..",
]
LEAF_PAL = {"o": (40, 104, 56, 255), "G": (96, 196, 104, 255), "g": (180, 236, 160, 255)}

# ---------------------------------------------------------------- 목걸이 (진주 2 x 2 + 하트 펜던트 7 x 6)
PEARL = ["Wp", "pS"]
PEARL_PAL = {"W": (255, 255, 255, 255), "p": (240, 234, 248, 255), "S": (182, 170, 204, 255)}
HEART = [
    ".oo.oo.",
    "oWRoRRo",
    "oRRRRDo",
    ".oRRDo.",
    "..oDo..",
    "...o...",
]
HEART_PAL = {"o": (120, 10, 40, 255), "W": (255, 220, 228, 255), "R": (236, 48, 92, 255),
             "D": (170, 22, 60, 255)}

# ---------------------------------------------------------------- 2.1.0 장식
# 화관 (18 x 7) - 작은 꽃 다섯 송이를 잎 줄기에 엮었다. 왕관 자리에 얹는다
FLOWER_CROWN = [
    "..pp....yy....pp..",
    ".pCPp..yWYy..pCPp.",
    ".pPPp..yYYy..pPPp.",
    "Gg.pbbGGyyGGbbp.gG",
    "oGGbCBbGGGGbCBbGGo",
    ".oGGbbGGGGGGbbGGo.",
    "..oooooooooooooo..",
]
FLOWER_CROWN_PAL = {"p": (255, 170, 204, 255), "P": (255, 120, 170, 255), "C": (255, 226, 110, 255),
                    "y": (255, 214, 92, 255), "Y": (255, 186, 40, 255), "W": (255, 250, 220, 255),
                    "b": (150, 196, 255, 255), "B": (255, 255, 255, 255),
                    "G": (96, 184, 92, 255), "g": (170, 230, 140, 255), "o": (44, 104, 56, 255)}
# 별 머리핀 (10 x 9)
STAR_PIN = [
    "....o.....",
    "...oYo....",
    "...oYo....",
    "ooooWYoooo",
    "oYYWWYYYo.",
    ".oYYYYYo..",
    "..oYYYo...",
    ".oYYoYYo..",
    ".oo...oo..",
]
STAR_PIN_PAL = {"o": (150, 92, 10, 255), "Y": (255, 206, 52, 255), "W": (255, 248, 196, 255)}
# 나비넥타이 (11 x 6)
BOWTIE = [
    "oo.......oo",
    "oRRo.o.oRRo",
    "oRWRoKoRRDo",
    "oRRRoKoRRDo",
    "oDDo.o.oDDo",
    "oo.......oo",
]
BOWTIE_PAL = {"o": (90, 10, 24, 255), "R": (226, 44, 64, 255), "D": (170, 24, 44, 255), "W": (255, 170, 176, 255),
              "K": (200, 30, 50, 255)}
# 올림픽 메달 (9 x 10, 2.3.0) - 맨 윗줄 고리를 빨간 끈(strap)에 걸어 가슴에 단다. 가운데 + = 새긴 무늬, 왼쪽 위 = 빛
MEDAL = [
    "...oDo...",
    "..ooooo..",
    ".oLLMMMo.",
    "oLLMMMMDo",
    "oLMMDMMDo",
    "oMMDDDMDo",
    "oMMMDMMDo",
    "oMMMMMDDo",
    ".oMMMDDo.",
    "..ooooo..",
]
MEDAL_TONES = {
    "gold": {"o": (150, 92, 10, 255), "L": (255, 248, 196, 255), "M": (255, 206, 52, 255), "D": (214, 146, 22, 255)},
    "silver": {"o": (84, 90, 108, 255), "L": (255, 255, 255, 255), "M": (206, 212, 226, 255),
               "D": (150, 158, 176, 255)},
    "bronze": {"o": (104, 52, 22, 255), "L": (255, 210, 168, 255), "M": (214, 130, 74, 255), "D": (166, 90, 44, 255)},
}
STRAP = (222, 40, 60, 255)
STRAP_DARK = (130, 14, 32, 255)
# 선글라스 렌즈 한 알 - 윗테(선글라스) · 다리는 glasses 가 긋는다. EYE_ROW = 렌즈 안에서 눈이 오는 줄
LENS = {
    "shades": (["oLLLLLLo", "oKWKKKKo", "oKKKKKKo", ".oKKKKo.", "..oooo.."],
               {"o": (14, 14, 20, 255), "L": (70, 84, 120, 255), "K": (30, 34, 52, 255), "W": (220, 236, 255, 255)}),
    "heart_shades": ([".oo.oo.", "oRWoRRo", "oRRRRRo", ".oRRDo.", "..oDo..", "...o..."],
                     {"o": (120, 16, 60, 255), "R": (255, 96, 156, 255), "D": (214, 52, 112, 255),
                      "W": (255, 230, 242, 255)}),
}
LENS_EYE_ROW = 2
ARM = 6                          # 옆모습 안경다리 길이


@functools.lru_cache(maxsize=None)
def lens(kind):
    rows, pal = LENS[kind]
    return grid(rows, pal)


@functools.lru_cache(maxsize=None)
def glasses(kind, dist=None, face_right=None):
    """안경 한 장 -> (그림, 첫 렌즈 가운데 x, 눈 줄 y).

    정면(dist = 두 눈 가운데 사이 칸 수): 렌즈 두 알의 가운데가 dist 만큼 떨어지게 잇는다. 눈이 붙어 있으면 렌즈가
    겹치지 않게 벌린다. 옆모습(dist None, face_right): 보는 쪽 끝에 렌즈 한 알, 뒤로 다리."""
    ln = lens(kind)
    lw, lh = ln.size
    o = LENS[kind][1]["o"]
    bar = 1 if kind == "shades" else 0           # 선글라스는 굵은 윗테 한 줄을 따로 긋는다
    hinge = bar + (0 if kind == "shades" else 1)
    if dist is not None:
        dist = max(lw + 1, int(dist))
        w = dist + lw
        im = Image.new("RGBA", (w, lh + bar), T)
        im.alpha_composite(ln, (0, bar))
        im.alpha_composite(ln, (dist, bar))
        for x in range(lw - 1, dist + 1):        # 가운데 다리
            im.putpixel((x, hinge), o)
        if bar:
            for x in range(w):
                im.putpixel((x, 0), o)
        return im, lw // 2, LENS_EYE_ROW + bar
    w = lw + ARM
    im = Image.new("RGBA", (w, lh + bar), T)
    lx = ARM if face_right else 0
    im.alpha_composite(ln, (lx, bar))
    for i in range(ARM + 1):
        x = lx - i if face_right else lw - 1 + i
        if 0 <= x < w:
            im.putpixel((x, hinge), o)
    if bar:
        for x in range(lx, lx + lw):
            im.putpixel((x, 0), o)
    return im, lx + lw // 2, LENS_EYE_ROW + bar


# ---------------------------------------------------------------- 효과
PAW = [
    ".X.X.X.",
    ".X.X.X.",
    ".......",
    "..XXX..",
    ".XXXXX.",
    ".XXXXX.",
    "..XXX..",
]
PAW_COLOR = (255, 238, 214, 255)
STAR_ROWS = {
    1: ["X"],
    3: [".Y.", "YWY", ".Y."],
    5: ["..Y..", "..Y..", "YYWYY", "..Y..", "..Y.."],
    7: ["...y...", "...Y...", "..YWY..", "yYWWWYy", "..YWY..", "...Y...", "...y..."],
}
STAR_TONES = {
    "gold": {"W": (255, 255, 230, 255), "Y": (255, 214, 64, 255), "y": (230, 160, 30, 255),
             "X": (255, 240, 160, 255)},
    "silver": {"W": (255, 255, 255, 255), "Y": (206, 222, 246, 255), "y": (150, 168, 200, 255),
               "X": (240, 246, 255, 255)},
    "bronze": {"W": (255, 236, 210, 255), "Y": (232, 150, 86, 255), "y": (170, 96, 46, 255),
               "X": (250, 210, 170, 255)},
}
PETAL_FRAMES = [
    [".oo.", "oPpo", "oPPo", ".oo."],
    ["..oo", ".oPo", "oPpo", "oo.."],
    ["....", "oooo", "oPpo", "oooo"],
    ["oo..", "oPo.", "opPo", "..oo"],
]
PETAL_PAL = {"o": (230, 120, 170, 255), "P": (255, 186, 214, 255), "p": (255, 236, 244, 255)}
HEART_FX = [
    ".oo.oo.",
    "oWPoPPo",
    "oPPPPPo",
    ".oPPPo.",
    "..oPo..",
    "...o...",
]
HEART_FX_PAL = {"o": (214, 60, 120, 255), "W": (255, 255, 255, 255), "P": (255, 140, 182, 255)}
# 2.1.0 효과: 비눗방울(테두리 원 + 빛, 크기 넷) · 음표(한 개 · 두 개, 네 색 + 짙은 테) · 눈송이
BUBBLE = {
    9: ["..ooooo..", ".oWW...o.", "oW......o", "oW......o", "o.......o", "o......bo", "o.....bbo", ".o....bo.", "..ooooo.."],
    7: [".ooooo.", "oW...bo", "oW....o", "o.....o", "o.....o", "ob...bo", ".ooooo."],
    5: [".ooo.", "oW..o", "o...o", "o..bo", ".ooo."],
    3: [".o.", "oWo", ".o."],
}
BUBBLE_PAL = {"o": (170, 222, 255, 255), "W": (255, 255, 255, 255), "b": (210, 170, 255, 255)}
NOTE = ["...N..", "...NN.", "...N.N", "...N..", ".NNN..", "NWNN..", ".NN..."]
NOTE2 = ["..NNNNN", "..N...N", "..N...N", ".NN..NN", "NWN.NWN", ".N...N."]
NOTE_TONES = ((255, 120, 170), (120, 200, 255), (255, 210, 90), (150, 230, 140))
SNOW = ["...W...", ".W.w.W.", "..www..", "WwwWwwW", "..www..", ".W.w.W.", "...W..."]
SNOW_PAL = {"W": (255, 255, 255, 255), "w": (196, 226, 255, 255)}


# 기준 점 (그림 칸, 왼쪽 위에서): 이 점이 부위의 자리 점에 온다 (deco_place.place). 화면에서 그림이 커져도 이 점이 그 자리에
# 붙어 있다. 부위 자리는 deco_anchors.json 에 종 · 방향마다 적혀 있다 (만드는 법: tools/deco_anchors_build.py).
#
# **새 장식 더하기** - 넷을 적으면 모든 종 · 방향에 맞게 들어간다 (빠지면 test_deco_place 의 '새 장식은 그림과 기준 점만' 이 잡는다):
#   1. common/deco.py 의 DECOS 에 이름 · 칸(slot)      2. 아래쪽에 그림 함수를 만들고 맨 아래 DRAW 에
#   3. 여기 HOT 에 기준 점                               4. deco_place 의 묶음에 (머리 HEADS · 머리 장식 HAIR · 턱 밑 TIES)
#   안경(FACE) · 줄 목걸이 · 메달은 그리는 법이 달라 deco_place.place 에 따로 있다.
#
#   머리 칸 (자리 top = 머리 꼭대기 가운데): 아래 가운데에서 걸치는 줄 수만큼 위 - 관은 세 줄, 화관은 네 줄이 머리에 걸친다
#   머리 장식 (자리 hair): 그림의 가운데 - 꽃핀은 잎을 뺀 꽃의 가운데. 왼쪽에 달 때는 뒤집어 쓴다 (hot 의 flip)
#   넥타이 (자리 tie): 매듭
HOT = {"crown_gold": (8, 7), "crown_silver": (8, 7), "crown_bronze": (8, 7), "flower_crown": (9, 3),
       "bow": (5, 4), "flower": (9, 6), "star_pin": (4, 4), "bowtie": (5, 3)}


def hot(key, a=1.0, flip=False, w=None):
    """기준 점을 화면 크기(그림 한 칸 = a 촘촘한 칸)로 -> (x, y) 촘촘한 칸. flip 이면 뒤집은 그림의 것 (w = 그 폭)."""
    hx, hy = HOT[key]
    x, y = int(round(hx * a)), int(round(hy * a))
    return ((w - 1 - x) if flip else x), y


@functools.lru_cache(maxsize=None)
def crown(metal="gold"):
    return grid(CROWN, dict(METALS[metal], **GEM))


@functools.lru_cache(maxsize=None)
def glint(i):
    return grid(GLINT[i % len(GLINT)], _S)


@functools.lru_cache(maxsize=None)
def bow():
    return grid(BOW, BOW_PAL)


@functools.lru_cache(maxsize=None)
def flower_pin():
    """꽃 + 왼쪽 아래 작은 잎. 오른쪽 가장자리에 다는 모양 - 왼쪽에 달 때는 부르는 쪽이 뒤집는다."""
    fl, lf = grid(FLOWER, FLOWER_PAL), grid(LEAF, LEAF_PAL)
    im = Image.new("RGBA", (fl.width + 2, fl.height + 1), T)
    im.alpha_composite(lf, (0, 7))
    im.alpha_composite(fl, (2, 0))
    return im


@functools.lru_cache(maxsize=None)
def pearl():
    return grid(PEARL, PEARL_PAL)


@functools.lru_cache(maxsize=None)
def heart():
    return grid(HEART, HEART_PAL)


@functools.lru_cache(maxsize=None)
def paw():
    return grid(PAW, {"X": PAW_COLOR})


@functools.lru_cache(maxsize=None)
def star(size, tone="gold"):
    return grid(STAR_ROWS[size], STAR_TONES.get(tone) or STAR_TONES["gold"])


@functools.lru_cache(maxsize=None)
def petal(i):
    return grid(PETAL_FRAMES[i % 4], PETAL_PAL)


@functools.lru_cache(maxsize=None)
def heart_fx():
    return grid(HEART_FX, HEART_FX_PAL)


@functools.lru_cache(maxsize=None)
def flower_crown():
    return grid(FLOWER_CROWN, FLOWER_CROWN_PAL)


@functools.lru_cache(maxsize=None)
def star_pin():
    return grid(STAR_PIN, STAR_PIN_PAL)


@functools.lru_cache(maxsize=None)
def bowtie():
    return grid(BOWTIE, BOWTIE_PAL)


@functools.lru_cache(maxsize=None)
def medal(metal="gold"):
    return grid(MEDAL, MEDAL_TONES[metal])


@functools.lru_cache(maxsize=512)
def strap(pts):
    """메달 끈: pts(메달 고리 = (0, 0) 기준 점들)를 잇는 두 칸 너비 빨간 끈 + 아래 그림자 한 칸.
    (그림, 그림 왼쪽 위의 x, y - 같은 기준)."""
    from PIL import ImageDraw
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0 = min(xs) - 2, min(ys) - 2
    im = Image.new("RGBA", (max(xs) - x0 + 3, max(ys) - y0 + 4), T)
    d = ImageDraw.Draw(im)
    rel = [(x - x0, y - y0) for x, y in pts]
    d.line([(x, y + 1) for x, y in rel], fill=STRAP_DARK, width=2)
    d.line(rel, fill=STRAP, width=2)
    return im, x0, y0


def medal_icon(metal="gold"):
    """꾸미기 창 칸 그림: V 자 끈에 건 메달."""
    m = medal(metal)
    st, sx, sy = strap(((-5, -7), (0, 0), (5, -7)))
    im = Image.new("RGBA", (max(st.width, m.width), st.height + m.height), T)
    ox, oy = -sx, -sy                             # 고리 자리
    im.alpha_composite(st, (0, 0))
    im.alpha_composite(m, (ox - m.width // 2, oy))
    return im


@functools.lru_cache(maxsize=None)
def bubble(size):
    return grid(BUBBLE.get(size) or BUBBLE[5], BUBBLE_PAL)


def ring(im, col):
    """1px 짙은 테 (밝은 효과가 밝은 바탕에서도 보이게 - 음표)."""
    from PIL import ImageFilter
    big = Image.new("RGBA", (im.width + 2, im.height + 2), T)
    big.paste(im, (1, 1))
    a = big.split()[3].filter(ImageFilter.MaxFilter(3))
    out = Image.new("RGBA", big.size, T)
    out.paste(Image.new("RGBA", big.size, col), (0, 0), a)
    out.alpha_composite(big)
    return out


@functools.lru_cache(maxsize=None)
def note(i, two=False):
    c = NOTE_TONES[i % len(NOTE_TONES)] + (255,)
    im = grid(NOTE2 if two else NOTE, {"N": c, "W": (255, 255, 255, 255)})
    return ring(im, tuple(max(0, v - 90) for v in c[:3]) + (255,))


@functools.lru_cache(maxsize=None)
def snow():
    return grid(SNOW, SNOW_PAL)


GLOW_RIM = ((255, 226, 120), (255, 234, 150), (255, 242, 182), (255, 250, 214))


@functools.lru_cache(maxsize=None)
def glow_ring(w, phase=1):
    """발밑 빛 고리: 밝은 금빛 테 한 줄 + 아주 옅은 안쪽 (시안: 테 알파 210 · 안쪽 70).

    투명색 창이라 반투명이 안 된다 - 안쪽은 성긴 점(12칸에 하나)으로 옅게, 빛나는 것은 테 색을 밝혔다 낮췄다 (phase 0~3).
    """
    w = max(10, int(w))
    h = max(6, w // 3)
    rim = GLOW_RIM[max(0, min(3, int(phase)))] + (255,)
    im = Image.new("RGBA", (w, h), T)
    px = im.load()
    for y in range(h):
        for x in range(w):
            d = ((x + 0.5 - w / 2.0) / (w / 2.0)) ** 2 + ((y + 0.5 - h / 2.0) / (h / 2.0)) ** 2
            if d <= 1:
                if d > 0.62:
                    px[x, y] = rim
                elif y % 2 == 1 and (x + y // 2 * 2) % 6 == 0:
                    px[x, y] = (255, 240, 170, 255)
    return im


@functools.lru_cache(maxsize=None)
def necklace():
    """진주 목걸이 미리보기 (꾸미기 창): 진주 일곱 알을 반원으로 + 가운데 하트."""
    pr, ht = pearl(), heart()
    w, h = 21, 14
    im = Image.new("RGBA", (w, h), T)
    for i in range(7):
        t = i / 6.0
        x = int(round(1 + t * (w - 4)))
        y = int(round(1 + 5 * (1 - (2 * t - 1) ** 2)))
        im.alpha_composite(pr, (x, y))
    im.alpha_composite(ht, ((w - ht.width) // 2, h - ht.height))
    return im


# ---------------------------------------------------------------- 깃발 들기 (2.5.0) - 깃대에 우리 길드 깃발
# 효과 창(deco_fx)이 포켓몬 등 뒤에 세운다. 깃발 그림은 common/flag.py 꼴 (24 x 24, 한 글자가 촘촘한 칸 하나) - 길드
# 마스터 · 부마스터가 그린 그대로 (뒤집지 않는다 - 깃대가 어느 쪽에 있든 그린 쪽이 보이게).
POLE = (96, 62, 30, 255)
POLE_HI = (156, 108, 58, 255)
KNOB = (248, 190, 46, 255)
KNOB_D = (176, 110, 22, 255)
FLAG_W = 24
KNOB_H = 3


def _wave(x, wave):
    """깃발 칸 줄 x 의 위아래 흔들림 (-1 · 0 · 1). 깃대 쪽 네 줄은 안 흔들린다."""
    if x < 4:
        return 0
    import math
    return int(round(math.sin(x / 24.0 * 2 * math.pi - wave * math.pi / 2)))


@functools.lru_cache(maxsize=48)
def banner(pixels, pole, side=1, wave=0):
    """깃대 + 깃발 (촘촘한 칸, RGBA). pixels = common/flag.py 꼴, pole = 깃대 길이(꼭대기 구슬 아래부터). 그릴 수
    없는 그림이면 None. side 1 = 깃대가 왼쪽 · 깃발이 오른쪽으로 날린다, -1 = 반대. wave 0~3 = 펄럭임.
    그림의 아래 끝 = 깃대 아래 끝 (부르는 쪽이 발 쪽에 맞춘다)."""
    from common import flag as F
    if not pixels or not F.valid(pixels) or F.is_blank(pixels):
        return None
    pole = max(F.SIZE + 4, int(pole))
    w, h = 2 + FLAG_W + 1, KNOB_H + pole
    im = Image.new("RGBA", (w, h), T)
    px = im.load()
    px0 = 0 if side >= 0 else w - 2                      # 깃대 칸 (2칸 폭)
    for y in range(KNOB_H - 1, h):
        px[px0, y] = POLE_HI if side >= 0 else POLE
        px[px0 + 1, y] = POLE if side >= 0 else POLE_HI
    for x in range(-1, 3):                               # 꼭대기 금빛 구슬 (깃대보다 한 칸씩 넓게)
        xx = px0 + x
        if 0 <= xx < w:
            px[xx, 0] = KNOB if 0 <= x <= 1 else T
            px[xx, 1] = KNOB if x in (0, 1) else KNOB_D
    for fy in range(F.SIZE):
        for fx in range(F.SIZE):
            c = F.color_at(pixels, fx, fy)
            if c is None:
                continue
            if side >= 0:
                x, dist = 2 + fx, fx                     # 깃대 오른쪽에, 깃대에서 fx 칸
            else:
                x, dist = w - 3 - (F.SIZE - 1) + fx, F.SIZE - 1 - fx      # 깃발은 뒤집지 않고 깃대 왼쪽에
            y = KNOB_H + fy + _wave(dist, wave)
            if 0 <= x < w and 0 <= y < h:
                r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
                px[x, y] = (r, g, b, 255)
    return im


def flag_icon():
    """깃발 들기 칸 그림 (꾸미기 창 · 가방 · 코인 상점): 깃대에 빨간 삼각 깃발 - 어느 길드 깃발인지는 바탕화면에서."""
    rows = ["oo" + "." * 13,
            "YYRRRRRRRRRRR..",
            "YYRWWRRRRRRR...",
            "PPRRRRRRRRR....",
            "PPRRRRRRRR.....",
            "PPRRRRRRR......",
            "PPrrrrrr.......",
            "PP.............",
            "PP.............",
            "PP.............",
            "PP.............",
            "PP............."]
    return grid(rows, {"o": KNOB_D, "Y": KNOB, "P": POLE, "R": (222, 64, 64, 255), "r": (170, 40, 46, 255),
                       "W": (255, 236, 236, 255)})


def pick_deco_icon():
    """꾸미기 선택권: 별 머리핀 · 선글라스 · 음표를 겹친 꾸러미."""
    im = Image.new("RGBA", (19, 16), T)
    im.alpha_composite(star_pin(), (0, 0))
    lens = glasses("shades", 11)[0]
    im.alpha_composite(lens, (min(19 - lens.width, 5), min(16 - lens.height, 8)))
    return im


def icon(key):
    """꾸미기 창의 칸 그림 (촘촘한 칸 그대로 - 창이 정수 배로 키운다). 모르는 열쇠면 None."""
    if key == "guild_flag":
        return flag_icon()
    if key.startswith("crown_"):
        return crown(key[len("crown_"):])
    if key.startswith("fx_stars_"):
        tone = key[len("fx_stars_"):]
        im = Image.new("RGBA", (15, 13), T)
        im.alpha_composite(star(7, tone), (0, 0))
        im.alpha_composite(star(5, tone), (10, 8))
        im.alpha_composite(star(3, tone), (10, 1))
        im.alpha_composite(star(1, tone), (4, 10))
        return im
    if key in LENS:
        return glasses(key, 11)[0]
    if key.startswith("medal_"):
        return medal_icon(key[len("medal_"):])
    if key == "fx_bubbles":
        im = Image.new("RGBA", (14, 13), T)
        im.alpha_composite(bubble(9), (0, 4))
        im.alpha_composite(bubble(5), (9, 0))
        im.alpha_composite(bubble(3), (10, 9))
        return im
    if key == "fx_notes":
        a, b = note(0), note(1, True)
        im = Image.new("RGBA", (a.width + b.width - 1, max(a.height, b.height) + 2), T)
        im.alpha_composite(a, (0, 2))
        im.alpha_composite(b, (a.width - 1, 0))
        return im
    if key == "fx_snow":
        im = Image.new("RGBA", (13, 12), T)
        im.alpha_composite(snow(), (0, 0))
        im.alpha_composite(snow(), (6, 5))
        return im
    got = {"bow": bow, "flower": flower_pin, "pearls": necklace, "fx_paw": paw,
           "fx_hearts": heart_fx, "fx_glow": lambda: glow_ring(18), "flower_crown": flower_crown,
           "star_pin": star_pin, "bowtie": bowtie}.get(key)
    if got is not None:
        return got()
    if key == "fx_petals":
        im = Image.new("RGBA", (12, 12), T)
        im.alpha_composite(petal(0), (0, 1))
        im.alpha_composite(petal(1), (7, 0))
        im.alpha_composite(petal(3), (4, 7))
        return im
    return None


# ---------------------------------------------------------------- 가방 · 꾸미기 창의 칸 그림
OUTLINE = (112, 120, 140, 255)
ITEM_PREFIX = "deco:"                # 가방에서 꾸미기를 도구처럼 다루는 이름 (ui_bag · item_icons)


def outlined(im, force=False):
    """밝은 그림(발자국 · 별 · 발밑 빛 · 진주)은 둘레에 1px 테를 두른다 - 밝은 테마(DP ...)의 흰 칸에서도 보이게.
    키운 뒤에 두른다 (촘촘한 칸에서 두르면 발가락 사이가 메워진다). 칸 바탕을 어둡게 깔면 테마가 위젯 빛깔을
    밝게 다시 칠해서(skins/dp/widgets.py) 그림 쪽에서 맞춘다."""
    from PIL import ImageFilter
    a = im.split()[3]
    px = [p for p, al in zip(im.convert("RGB").getdata(), a.getdata()) if al]
    if not px or (not force and sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px) / len(px) < 170):
        return im                   # 이미 짙다 (왕관 · 리본 · 꽃 · 하트 펜던트)
    big = Image.new("RGBA", (im.width + 2, im.height + 2), T)
    big.paste(im, (1, 1))
    ring = big.split()[3].filter(ImageFilter.MaxFilter(3))
    out = Image.new("RGBA", big.size, T)
    out.paste(Image.new("RGBA", big.size, OUTLINE), (0, 0), ring)
    out.alpha_composite(big)
    return out


def pick_icon():
    """참가 묶음 선택권: 리본 · 꽃 · 진주를 겹친 작은 꾸러미."""
    im = Image.new("RGBA", (17, 15), T)
    im.alpha_composite(flower_pin(), (0, 0))
    im.alpha_composite(bow(), (6, 7))
    return im


@functools.lru_cache(maxsize=None)
def item_icon(key, size):
    """size x size 칸 그림 (RGBA). 정수 배로 키우고 테를 두른 뒤 가운데에 놓는다. 모르는 열쇠면 None."""
    im = pick_icon() if key == "pick_join" else (pick_deco_icon() if key == "pick_deco" else icon(key))
    if im is None:
        return None
    k = max(1, (int(size) - 2) // max(im.width, im.height))
    im = outlined(scaled(im, k), force=(key == "pearls"))     # 진주는 하트가 짙어도 알이 옅다
    if im.width > size or im.height > size:
        f = float(size) / max(im.width, im.height)
        im = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.NEAREST)
    out = Image.new("RGBA", (int(size), int(size)), T)
    out.alpha_composite(im, ((int(size) - im.width) // 2, (int(size) - im.height) // 2))
    return out


# 장식 이름 -> 그림 (한 장짜리 장식만 - 왕관은 빛깔, 안경은 눈 간격, 메달은 끈이 있어 deco_place.place 가 따로 그린다)
DRAW = {"flower_crown": flower_crown, "bow": bow, "flower": flower_pin, "star_pin": star_pin, "bowtie": bowtie}
