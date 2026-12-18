# -*- coding: utf-8 -*-
"""꾸미기 자리 (2.1.0 - deco_place 의 눈 찾기 · 자리 고르기, 새 장식 · 효과).

실제 걷는 도트(SpriteCollab)는 저장소에 없어서, 눈 · 흰 빛 · 색깔 눈동자를 그린 작은 가짜 도트로 규칙만 본다.
표본 69종 x 앞 · 옆 · 뒤로 픽셀을 센 것은 deco_place 머리말에 적었다 (그 셈의 기준을 여기 그대로 쓴다).

    python test_deco_place.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket_decoplace_"))

from PIL import Image                                           # noqa: E402

from common import deco as C                                    # noqa: E402
from poketdesktop import deco_art as ART                        # noqa: E402
from poketdesktop import deco_fx as FX                          # noqa: E402
from poketdesktop import deco_place as P                        # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


BODY, EDGE, CHEEK = (250, 210, 60, 255), (20, 20, 24, 255), (230, 80, 70, 255)
WHITE, PUPIL = (255, 255, 255, 255), (16, 16, 20, 255)


def mon(face="down", eye=None, eye_y=13):
    """32x32 칸에 둥근 머리(위 5~입 20) + 몸. eye = (눈동자 색, 빛 색) - None 이면 짙은 눈동자 + 흰 빛."""
    pupil, light = eye or (PUPIL, WHITE)
    im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    px = im.load()
    for y in range(4, 30):
        half = 9 if y < 22 else 7
        for x in range(16 - half, 16 + half):
            px[x, y] = BODY
    for y in range(4, 30):                      # 테두리
        for x in range(32):
            if px[x, y][3] and any(not (0 <= x + dx < 32 and 0 <= y + dy < 32) or px[x + dx, y + dy][3] == 0
                                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                px[x, y] = EDGE
    if face == "up":
        return im
    xs = (12, 19) if face == "down" else ((21,) if face == "right" else (10,))
    for ex in xs:
        for dy in (0, 1):
            px[ex, eye_y + dy] = pupil
        px[ex + 1, eye_y] = light               # 눈빛
    px[8, eye_y + 3] = CHEEK                     # 볼은 눈이 아니다
    px[23, eye_y + 3] = CHEEK
    for x in (15, 16):                           # 입
        px[x, 20] = EDGE
    return im


def spot(im, face, head=(16, 20)):
    big = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
    return P.Spot(big, head, (16, 18), face)


def t_목록():
    new = ("flower_crown", "star_pin", "shades", "heart_shades", "bowtie", "fx_bubbles", "fx_notes", "fx_snow")
    chk("새 꾸미기 8개가 목록에", all(k in C.DECOS for k in new))
    chk("얼굴 칸이 새로", "face" in C.SLOTS and C.slot_of("shades") == "face")
    chk("슬롯 후보에 왕관 · 순위 효과 없음", not set(C.RANK_ONLY) & set(C.slot_pool()))
    chk("슬롯 후보에 새 꾸미기 전부", all(k in C.slot_pool() for k in new))
    chk("parts: 얼굴은 장식 쪽", C.parts({"face": "shades", "trail": "fx_snow"}) == (("shades",), ("fx_snow",)))
    chk("모든 꾸미기에 칸 그림이 있다", all(ART.item_icon(k, 40) is not None for k in C.DECOS))
    chk("새 장식은 그릴 장식으로 친다", P.accessories(new) == new[:5])


def t_눈_찾기():
    im = mon("down")
    sp = spot(im, "down")
    eyes = P.find_eyes(im, sp)
    chk("정면: 눈 둘", len(eyes) == 2, len(eyes))
    xs = sorted(round(e[0]) for e in eyes)
    chk("정면: 왼눈 · 오른눈 자리 (볼을 잡지 않는다)", xs[0] in (12, 13) and xs[1] in (19, 20), xs)
    im = mon("right")
    eyes = P.find_eyes(im, spot(im, "right"))
    chk("옆(오른쪽): 보는 쪽 눈 하나", len(eyes) == 1 and eyes[0][0] >= 20, eyes[:1] and eyes[0][:2])
    im = mon("up")
    chk("뒤: 눈 없음", P.find_eyes(im, spot(im, "up")) == [])
    red = ((210, 30, 50, 255), (210, 30, 50, 255))   # 블래키처럼 빨간 눈동자, 흰 빛 없음
    im = mon("down", eye=red)
    eyes = P.find_eyes(im, spot(im, "down"))
    chk("색깔 눈동자도 드문 색 쌍으로 찾는다", len(eyes) == 2 and sorted(round(e[0]) for e in eyes)[0] in (12, 13),
        [e[:2] for e in eyes])
    plain = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    for y in range(4, 30):
        for x in range(8, 24):
            plain.putpixel((x, y), BODY)
    sp = spot(plain, "down")
    pts, found = P.eye_points(plain, sp)
    want_y = int(round(sp.top + (sp.hy - sp.top) * P.FRONT_EYE))
    chk("눈이 안 보이면 예상 높이(64%)에 둘", not found and len(pts) == 2 and pts[0][1] == want_y, (pts, want_y))


def _draw(face, items, eye=None):
    im = mon(face, eye=eye)
    frames, _crowns = P.plan([im], [(16, 20)], [(16, 18)], face, items)
    big = im.resize((64, 64), Image.NEAREST)
    sp = spot(im, face)
    eyes, _f = P.eye_points(im, sp)
    return big, frames[0], eyes, sp


def t_선글라스():
    big, draws, eyes, _sp = _draw("down", ("shades",))
    chk("정면 선글라스 한 장", len(draws) == 1)
    im, x, y = draws[0]
    chk("렌즈가 두 눈을 다 덮는다", all(P._covers(im, (x, y), [e], r=0) for e in eyes), (x, y, eyes))
    chk("렌즈 80% 이상이 도트 위 (허공에 안 뜸)", P._over(big, im, (x, y)) >= 0.8, P._over(big, im, (x, y)))
    big, draws, eyes, _sp = _draw("right", ("heart_shades",))
    im, x, y = draws[0]
    chk("옆모습 하트 선글라스가 보는 쪽 눈을 덮는다", P._covers(im, (x, y), eyes, r=0), (x, y, eyes))
    _b, draws, _e, _s = _draw("up", ("shades",))
    chk("뒤를 보면 선글라스를 안 그린다", draws == [])
    im, cx, ey = ART.glasses("shades", 14)
    chk("눈 간격에 맞춰 렌즈를 잇는다 (두 렌즈 가운데 사이 14)", im.width == 14 + ART.lens("shades").width and cx == 4)
    im2, _cx, _ey = ART.glasses("shades", 3)
    chk("눈이 붙어 있어도 렌즈가 안 겹친다", im2.width >= 2 * ART.lens("shades").width + 1)


def t_관_핀_넥타이():
    for face in ("down", "right"):
        big, draws, eyes, _sp = _draw(face, ("flower_crown",))
        im, x, y = draws[0]
        rows = set(range(im.height - 3, im.height))
        chk("%s 화관: 아래 세 줄이 머리에 걸친다" % face, P._over(big, im, (x, y), rows) >= 0.35)
        chk("%s 화관: 눈을 안 가린다" % face, not P._covers(im, (x, y), eyes))
        big, draws, eyes, _sp = _draw(face, ("crown_gold",))
        im, x, y = draws[0]
        chk("%s 금관도 눈을 안 가린다 (2.1.0 부터 같은 규칙)" % face, not P._covers(im, (x, y), eyes))
        big, draws, eyes, _sp = _draw(face, ("star_pin",))
        im, x, y = draws[0]
        chk("%s 별핀: 절반 이상 머리 위 · 눈을 안 가린다" % face,
            P._over(big, im, (x, y)) >= 0.5 and not P._covers(im, (x, y), eyes))
        big, draws, eyes, sp = _draw(face, ("bowtie",))
        im, x, y = draws[0]
        chk("%s 나비넥타이: 80%% 이상 몸 위 · 눈 아래 · 입 줄 아래" % face,
            P._over(big, im, (x, y)) >= 0.8 and not P._covers(im, (x, y), eyes, r=1) and y + im.height // 2 > sp.hy,
            (x, y, P._over(big, im, (x, y))))
    _b, draws, _e, _s = _draw("down", ("flower_crown", "star_pin", "shades", "bowtie"))
    chk("다 같이 쓰면 넷 다 그린다", len(draws) == 4)


def t_메달():
    keys = ("medal_gold", "medal_silver", "medal_bronze")
    chk("올림픽 메달 셋이 목 장식으로", all(C.slot_of(k) == "neck" for k in keys)
        and [C.name(k) for k in keys] == ["금메달", "은메달", "동메달"])
    chk("메달은 랜덤 캡슐에서 안 나온다", not set(keys) & set(C.slot_pool()))
    chk("메달은 그릴 장식으로 친다", P.accessories(keys) == keys)
    for face in ("down", "right"):
        big, draws, eyes, sp = _draw(face, ("medal_gold",))
        chk("%s 메달: 끈 + 메달이 그려진다" % face, len(draws) >= 2, len(draws))
        im, x, y = draws[-1]                        # 마지막 = 메달 (끈 위에 얹는다)
        chk("%s 메달: 눈을 안 가리고 입 줄 아래 · 80%% 이상 몸 위" % face,
            not any(P._covers(i, (a, b), eyes, r=1) for i, a, b in draws) and y > sp.hy
            and P._over(big, im, (x, y)) >= 0.8, (x, y, sp.hy, P._over(big, im, (x, y))))
    _b, draws, _e, _s = _draw("up", ("medal_gold",))
    chk("뒤를 보면 메달을 안 그린다", draws == [])
    # 끈 모양: 목걸이처럼 목 양옆(턱 줄)에서 넓고 얕게 - 턱 위(얼굴)로 올라가면 빨간 입처럼 보인다 (11/08 사용자 '더 이상')
    for face in ("down", "right"):
        big, draws, eyes, sp = _draw(face, ("medal_gold",))
        st, sx, sy = draws[0]
        med, mx, my = draws[-1]
        chk("%s 끈이 턱(%d) 위 얼굴로 안 올라간다 (끈 꼭대기 %d)" % (face, sp.hy, sy), sy >= sp.hy - 1, (sy, sp.hy))
        if face == "down":
            nx, ny, half = sp.neck()
            chk("  정면 끈은 목 폭만큼 넓다 (끈 폭 >= 목 폭의 80%%, 메달보다 넓다)",
                st.width >= max(med.width + 4, int(1.6 * half)), (st.width, med.width, half))
        chk("  메달은 끈 아래 가슴에 (메달 위 > 끈 꼭대기 + 2)", my >= sy + 3, (my, sy))
    a, b = ART.medal("gold"), ART.medal("bronze")
    chk("금 · 동 메달은 빛깔이 다르다", a.size == b.size and a.tobytes() != b.tobytes())


def _edge(im):
    px = im.load()
    W, H = im.size
    for y in range(H):
        for x in range(W):
            if px[x, y][3] and any(not (0 <= x + dx < W and 0 <= y + dy < H) or px[x + dx, y + dy][3] == 0
                                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                px[x, y] = EDGE
    return im


def _eyes(im, xs, y):
    px = im.load()
    for ex in xs:
        for dy in (0, 1):
            px[ex, y + dy] = PUPIL
        px[ex + 1, y] = WHITE
    return im


def ball(dy=0, eye_y=19, eye_dx=0, r2=100, eye_xs=(12, 19)):
    """붐볼 꼴: 목이 없는 공 (반지름 10). 턱(머리 점 16,23)이 몸 아래 끝(26) 가까이. dy = 아래로 옮긴 만큼,
    eye_dx = 걸으며 표정이 바뀌어 눈만 옆으로 (몸 테두리는 그대로)."""
    im = Image.new("RGBA", (32, 40), (0, 0, 0, 0))
    px = im.load()
    for y in range(40):
        for x in range(32):
            if (x - 16) ** 2 + (y - 16 - dy) ** 2 <= r2:
                px[x, y] = BODY if y < eye_y + dy + 3 else CHEEK      # 아래 반은 빨강 (붐볼) - 경계도 얼굴과 같이
    return _eyes(_edge(im), tuple(e + eye_dx for e in eye_xs), eye_y + dy)


def giant():
    """코라이돈 꼴: 큰 도트(64칸) - 화면에서는 줄여 그린다. 몸통 타원 + 목 높이에 양팔이 넓게."""
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    px = im.load()
    for y in range(64):
        for x in range(64):
            if ((x - 32) / 13.0) ** 2 + ((y - 36) / 26.0) ** 2 <= 1 or (30 <= y <= 34 and 4 <= x <= 60):
                px[x, y] = BODY
    return _eyes(_edge(im), (27, 37), 20)


def _colors(canvas, cols):
    px = canvas.load()
    return [(x, y) for y in range(canvas.height) for x in range(canvas.width) if px[x, y] in cols]


def t_메달_자리():
    im = ball()
    frames, _c = P.plan([im], [(16, 23)], [(16, 16)], "down", ("medal_gold",))
    big = im.resize((64, 80), Image.NEAREST)
    eyes, _f = P.eye_points(im, P.Spot(big, (16, 23), (16, 16), "down"))
    med, x, y = frames[0][-1]
    chk("목 없는 공(붐볼): 메달이 몸 밖에 매달리지 않는다 (90% 이상 몸 위)", P._over(big, med, (x, y)) >= 0.9,
        (x, y, round(P._over(big, med, (x, y)), 2)))
    chk("목 없는 공: 메달 · 끈이 눈을 안 가린다", not any(P._covers(i, (a, b), eyes, r=1) for i, a, b in frames[0]))
    st, sx, sy = frames[0][0]
    chk("목 없는 공: 끈도 몸 위", P._over(big, st, (sx, sy)) >= 0.85, round(P._over(big, st, (sx, sy)), 2))
    # 가슴이 짧아 메달이 끈 끝 가까이 올라오면 끈도 좁혀 V 로 (넓은 수평 끈 = 허리띠처럼 보인다)
    im = Image.new("RGBA", (32, 40), (0, 0, 0, 0))         # 카르마돈 앞 꼴: 어깨까지 넓고 그 아래는 가는 다리
    px = im.load()
    for y in range(4, 36):
        hw = 10 if y < 25 else 2
        for x in range(16 - hw, 16 + hw):
            px[x, y] = BODY
    im = _eyes(_edge(im), (12, 19), 12)
    fr, _c = P.plan([im], [(16, 20)], [(16, 18)], "down", ("medal_gold",))
    st, sx, sy = fr[0][0]
    med, mx, my = fr[0][-1]
    rise = my - (sy + 2)
    chk("메달이 끈 끝 가까이면 끈 폭도 좁다 (반폭 <= 높이 x 2.5 · 메달 반폭 + 2)",
        (st.width - 4) / 2.0 <= max(med.width / 2.0 + 2, 2.5 * max(rise, 0)) + 1, (st.width, rise, med.width))
    # 실제 붐볼(반지름 9): 눈이 낮아 눈 아래가 메달 높이만큼밖에 없다 - 그래도 몸 밖으로 매달지 말고 눈을 피해 몸 위에
    im = ball(eye_y=20, r2=81, eye_xs=(13, 19))
    frames, _c = P.plan([im], [(16, 23)], [(16, 16)], "down", ("medal_gold",))
    big = im.resize((64, 80), Image.NEAREST)
    eyes, _f = P.eye_points(im, P.Spot(big, (16, 23), (16, 16), "down"))
    med, x, y = frames[0][-1]
    chk("눈이 낮은 공: 메달이 몸 위 (90%) · 눈은 안 가린다", P._over(big, med, (x, y)) >= 0.9
        and not any(P._covers(i, (a, b), eyes, r=0) for i, a, b in frames[0]),
        (x, y, eyes, round(P._over(big, med, (x, y)), 2)))
    # 걸으며 표정만 바뀌면(눈이 옆으로) 메달은 옆으로 튀지 않는다 - 몸 테두리가 그대로니까
    fr, _c = P.plan([ball(), ball(eye_dx=1), ball(eye_dx=-1)], [(16, 23)] * 3, [(16, 16)] * 3, "down",
                    ("medal_gold",))
    xs = [f[-1][1] - fr[0][-1][1] for f in fr]
    chk("표정이 바뀌어도 메달이 옆으로 안 튄다", xs == [0, 0, 0], xs)
    # 위치 점이 없는 도트(어림 머리 점 = 그림 위쪽 40%): 메달은 얼굴이 아니라 입 줄 아래 가슴에
    im = mon("down")
    frames, _c = P.plan([im], None, None, "down", ("medal_gold",))
    med, x, y = frames[0][-1]
    chk("위치 점이 없어도 메달은 입 줄(20) 아래 · 끈은 눈 아래", y >= 20 * 2 - 2
        and all(b > 13 * 2 + 1 for _i, _a, b in frames[0]), [(a, b) for _i, a, b in frames[0]])
    # 붐볼처럼 튀며 얼굴(눈)이 몸보다 더 움직여도 메달은 몸(테두리)을 따라간다
    fr, _c = P.plan([ball(), ball(dy=2, eye_y=21), ball(dy=3, eye_y=22)], [(16, 23)] * 3, [(16, 16)] * 3, "down",
                    ("medal_gold",))
    ys = [f[-1][2] - fr[0][-1][2] for f in fr]
    chk("튈 때 얼굴이 따로 움직여도 메달은 몸을 따라간다", ys == [0, 4, 6], ys)
    # 옆으로 걸으며 가슴 앞이 한 프레임만 뒤로 들어가도(그루돈 4번째 칸) 메달은 그 프레임에서도 몸 위
    def chest(cut):
        im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        px = im.load()
        for y in range(6, 34):
            for x in range(6, 30 - (cut if y >= 22 else 0)):
                px[x, y] = BODY
        return _eyes(_edge(im), (24,), 12)
    for cut in (4, 10):
        cells = [chest(0), chest(0), chest(cut)]
        fr, _c = P.plan(cells, [(26, 18)] * 3, [(16, 20)] * 3, "right", ("medal_gold",))
        ons = []
        for c, f in zip(cells, fr):
            big = c.resize((80, 80), Image.NEAREST)
            im, x, y = f[-1]
            ons.append(round(P._over(big, im, (x, y)), 2))
        chk("가슴 아래가 %d칸 들어간 프레임: 메달이 몸 위 (90%%)" % cut, min(ons) >= 0.9, ons)
        dy = [f[-1][2] - fr[0][-1][2] for f in fr]
        if cut == 4:                      # 10칸(다리 하나만큼)이 빠지면 몸 위에 남는 게 먼저 - 그만큼은 옮긴다
            chk("  머리 · 가슴 윗부분은 그대로라 메달이 위아래로 튀지 않는다 (원래 칸 2칸 = 촘촘한 칸 4 안)",
                max(abs(d) for d in dy) <= 4, dy)
    # 걸을 때: 몸이 2 · 4칸 내려가면 메달도 그만큼 (촘촘한 칸 4 · 8)
    fr, _c = P.plan([ball(0), ball(2), ball(4)], [(16, 23)] * 3, [(16, 16)] * 3, "down", ("medal_gold",))
    ys = [f[-1][2] - fr[0][-1][2] for f in fr]
    chk("걸을 때 메달이 몸을 따라간다 (튀지 않는다)", ys == [0, 4, 8], ys)
    # 화면에서 줄여 그리는 큰 포켓몬 - 장식 그림은 1픽셀 아래로 못 줄인다. 그래도 끈 끝 · 메달이 몸 위에
    g = giant()
    for scale in (0.8, 1.3):
        fs = g.resize((int(round(64 * scale)), int(round(64 * scale))), Image.NEAREST)
        new, pad, _sp, _k = P.decorate({"d": [fs]}, {"d": [g]}, {"d": "down"}, {"d": ([(32, 26)], [(32, 36)])},
                                       (0, 0), scale, ("medal_gold",))
        cv = new["d"][0]
        body = Image.new("L", cv.size, 0)
        body.paste(fs.split()[3], (pad[0], pad[1]))
        bp = body.load()
        med = _colors(cv, set(ART.MEDAL_TONES["gold"].values()))
        strap = _colors(cv, {ART.STRAP, ART.STRAP_DARK})
        on_m = sum(1 for p in med if bp[p]) / float(len(med) or 1)
        on_s = sum(1 for p in strap if bp[p]) / float(len(strap) or 1)
        chk("큰 포켓몬 배율 %.1f: 메달 90%% · 끈 85%% 이상이 몸 위 (끈이 허공으로 안 뻗는다)" % scale,
            med and strap and on_m >= 0.9 and on_s >= 0.85, (round(on_m, 2), round(on_s, 2)))
    # 실제처럼 여러 방향 · 머리 장식과 같이 - 방향마다 다 그려진다 (둘째 방향부터 빠지면 안 된다)
    fs = g.resize((51, 51), Image.NEAREST)
    new, _pad, _sp, _k = P.decorate({"d": [fs], "r": [fs], "dl": [fs]}, {"d": [g], "r": [g], "dl": [g]},
                                    {"d": "down", "r": "right", "dl": "downleft"},
                                    dict((k, ([(32, 26)], [(32, 36)])) for k in ("d", "r", "dl")),
                                    (0, 0), 0.8, ("bow", "medal_gold"))
    got = dict((d, bool(_colors(new[d][0], set(ART.MEDAL_TONES["gold"].values())))) for d in ("d", "r", "dl"))
    chk("여러 방향 + 리본: 방향마다 메달이 그려진다", all(got.values()), got)


def t_효과():
    for kind, kw in (("bubble", {"size": 9}), ("note", {"rot": 2, "two": True, "dir": -1}), ("snow", {})):
        p = FX.Particle(kind, 100, 100, 1000, **kw)
        p.age = 500
        got = FX.draws(p, 1)
        chk("효과 %s 가 그려진다 (그림 · 자리 · 보이는 정도)" % kind, got is not None and got[3] > 0, got and got[1:])
    p = FX.Particle("bubble", 100, 100, 1000, size=5)
    p.age = 600
    chk("비눗방울은 떠오른다", FX.draws(p, 1)[2] < 100)
    p = FX.Particle("snow", 100, 100, 1000)
    p.age = 600
    chk("눈송이는 내린다", FX.draws(p, 1)[2] > 100 - ART.snow().height)
    p = FX.Particle("note", 100, 100, 1000, rot=0, dir=-1)
    p.age = 900
    chk("음표는 뒤로 흘러간다", FX.draws(p, 1)[1] < 100)


# ---------------------------------------------------------------- 부위 재기 · 놓기 (부위 좌표 기록, 12/09)
OUTFIT_A = ("crown_gold", "bow", "shades", "medal_gold")
OUTFIT_B = ("flower_crown", "star_pin", "heart_shades", "bowtie")
OUTFIT_C = ("flower", "pearls")


def _boxes(face, items, **kw):
    fr, _c = P.plan([mon(face)], [(16, 20)], [(16, 18)], face, items, **kw)
    return [(i.width, i.height, x, y) for i, x, y in fr[0]]


def t_부위_재기():
    m = P.measure(mon("down"), (16, 20), (16, 18), "down")
    chk("부위를 다 준다 (PARTS)", set(m) == set(P.PARTS), sorted(set(P.PARTS) ^ set(m)))
    chk("머리 상자: 꼭대기 줄 8 ~ 입 줄 41", m["head"][1] == 8 and m["head"][3] == 41, m["head"])
    chk("관 자리 = 머리 꼭대기 가운데", m["top"] == [32, 8], m["top"])
    chk("눈 둘 - 그린 눈(12 · 19 열, 13~14 줄) 위", m["eyes_ok"] and len(m["eyes"]) == 2
        and all(abs(e[0] / 2.0 - x) <= 1.5 and 12.5 <= e[1] / 2.0 <= 15 for e, x in zip(sorted(m["eyes"]), (12.5, 19.5))),
        m["eyes"])
    chk("입 = 머리 점 · 머리 점 원본도 같이", m["mouth"] == [33, 41] and m["hp"] == [33, 41], (m["mouth"], m["hp"]))
    chk("코는 눈과 입 사이", m["eyes"][0][1] < m["nose"][1] < m["mouth"][1] and abs(m["nose"][0] - 32.5) <= 1.5, m["nose"])
    chk("몸통 가운데 = 몸 가운데 점", m["center"] == [33, 37], m["center"])
    chk("발 = 몸 바닥 가운데", m["feet"][1] == 60 and abs(m["feet"][0] - 32) <= 1, m["feet"])
    chk("목 · 넥타이 · 메달 자리가 입 아래", m["neck"][1] > 41 and m["tie"][1] > 41 and m["chest"][1] > 41,
        (m["neck"], m["tie"], m["chest"]))
    chk("정면의 등 = 몸 가운데 줄", m["back"][0] == m["center"][0], m["back"])
    r = P.measure(mon("right"), (16, 20), (16, 18), "right")
    chk("옆: 눈 하나 · 코는 보는 쪽 끝 · 등은 반대쪽", len(r["eyes"]) == 1 and r["nose"][0] > r["eyes"][0][0]
        and r["back"][0] < r["center"][0], (r["eyes"], r["nose"], r["back"]))
    u = P.measure(mon("up"), (16, 20), (16, 18), "up")
    chk("뒤: 얼굴 · 목 부위는 없다 (None), 머리 자리는 있다",
        all(u[k] is None for k in ("eyes", "lens", "nose", "neck", "tie", "chest", "strap")) and u["top"] and u["hair"],
        dict((k, u[k]) for k in ("eyes", "neck", "top")))
    g = P.measure(mon("down"), None, None, "down")
    chk("머리 점이 없으면 원본 점은 None - 그래도 부위는 잰다", g["hp"] is None and g["top"] and len(g["eyes"]) == 2, g["hp"])


def t_예전_자리_그대로():
    """부위로 갈라도 apx = 1 에서는 2.6.1 까지의 자리 그대로. 머리 장식 자리는 리본으로 한 번만 재므로 둘만 다르다:
    별 머리핀 정면은 한 칸 바깥(기준 점을 옆모습에 맞췄다), 꽃핀 옆 · 뒤는 두 칸 안쪽(꽃의 가운데가 리본의 가운데에)."""
    want = {
        ("down", OUTFIT_A): [(25, 12, 21, 40), (9, 10, 28, 48), (17, 10, 24, 1), (11, 8, 43, 13), (22, 6, 22, 25)],
        ("down", OUTFIT_B): [(11, 6, 28, 42), (18, 7, 23, 5), (10, 9, 44, 13), (21, 6, 23, 26)],
        ("right", OUTFIT_A): [(15, 12, 20, 40), (9, 10, 28, 48), (17, 10, 24, 1), (11, 8, 10, 11), (14, 6, 34, 25)],
        ("right", OUTFIT_B): [(11, 6, 28, 42), (18, 7, 23, 5), (10, 9, 10, 11), (13, 6, 35, 26)],
        ("up", OUTFIT_A): [(17, 10, 24, 1), (11, 8, 43, 11)],
        ("up", OUTFIT_C): [(15, 13, 36, 3)],
    }
    for (face, items), w in sorted(want.items()):
        got = _boxes(face, items)
        chk("%s %s" % (face, "+".join(items)), got == w, got)
    got = _boxes("down", OUTFIT_C)
    chk("down 꽃핀 + 진주: 진주 11알 · 하트 · 꽃핀", got[:2] == [(2, 2, 22, 42), (2, 2, 24, 43)] and len(got) == 13
        and got[-2:] == [(7, 6, 30, 47), (15, 13, 36, 5)], got)
    got = _boxes("right", OUTFIT_C)
    chk("right 꽃핀 + 진주", got[0] == (2, 2, 22, 40) and got[-2:] == [(7, 6, 32, 46), (15, 13, 13, 3)], got)
    im = mon("down")
    a = P.plan([im], [(16, 20)], [(16, 18)], "down", OUTFIT_A)
    b = P.plan([im], [(16, 20)], [(16, 18)], "down", OUTFIT_A, parts=P.measure(im, (16, 20), (16, 18), "down"))
    chk("기록(parts)을 주면 재지 않고 그대로 놓는다 - 같은 부위면 같은 자리",
        [(x, y) for _i, x, y in a[0][0]] == [(x, y) for _i, x, y in b[0][0]] and a[1] == b[1])


def t_기준_점이_자리_점에():
    """화면 크기(apx)가 달라도 장식의 기준 점이 부위의 자리 점에 온다 (예전: 왼쪽 위 모서리에서 커져 오른쪽 아래로 밀렸다)."""
    parts = P.measure(mon("down"), (16, 20), (16, 18), "down")
    lx = sorted(e[0] for e in parts["lens"])
    for a in (1.0, 1.33, 2.0, 4.0, 8.0):
        head, neck, _medal, _cr = P.place(parts, "down", ("crown_gold", "shades", "bowtie"), a)
        (cim, cx, cy), (gim, gx, gy) = head
        chk("apx %.2f 관: 아래 가운데(세 줄 위)가 관 자리에" % a,
            abs(cx + cim.width * a / 2.0 - parts["top"][0]) <= max(1, a) and abs(cy + (cim.height - 3) * a - parts["top"][1]) <= max(1, a),
            (cx, cy, parts["top"]))
        chk("apx %.2f 선글라스: 두 렌즈의 가운데가 두 눈의 가운데에" % a,
            abs(gx + gim.width * a / 2.0 - (lx[0] + lx[1]) / 2.0) <= max(1, a), (gx, gim.width, lx))
        (tim, tx, ty), = neck
        chk("apx %.2f 넥타이: 매듭이 넥타이 자리에" % a,
            abs(tx + tim.width * a / 2.0 - parts["tie"][0]) <= max(1, a) and abs(ty + tim.height * a / 2.0 - parts["tie"][1]) <= max(1, a),
            (tx, ty, parts["tie"]))
    head, _n, _m, _c = P.place(parts, "down", ("shades",), 2.0)
    one = P.place(parts, "down", ("shades",), 1.0)[0]
    chk("apx 2: 렌즈 간격을 그림 칸으로 줄여 잇는다 (화면에서는 같은 눈 간격)", head[0][0].width < one[0][0].width,
        (head[0][0].width, one[0][0].width))
    back = P.measure(mon("up"), (16, 20), (16, 18), "up")
    h2, n2, m2, _c = P.place(back, "up", OUTFIT_A, 1.0)
    chk("뒤: 얼굴 · 목 장식은 안 놓는다", len(h2) == 2 and n2 == [] and m2 == [], (len(h2), n2, m2))


def _tall(face="down", ear=None, wing=None):
    """mon() 을 넓고 높은 칸(64 x 48) 가운데 아래에 놓고(머리 꼭대기 20 줄 · 입 (32, 36)), 귀 · 날개를 덧그린다.
    ear = (왼, 오른, 위) 열 · 줄 - 머리 꼭대기까지 내려오는 몸 색 기둥. wing = (위, 아래) 줄 - 칸 끝에서 끝까지."""
    im = Image.new("RGBA", (64, 48), (0, 0, 0, 0))
    im.paste(mon(face), (16, 16))
    px = im.load()
    if ear:
        for y in range(ear[2], 21):
            for x in range(ear[0], ear[1] + 1):
                px[x, y] = EDGE if x in (ear[0], ear[1]) or y == ear[2] else BODY
    if wing:
        for y in range(wing[0], wing[1] + 1):
            for x in range(2, 62):
                if not px[x, y][3]:
                    px[x, y] = BODY
    return im


def t_머리_꼭대기_귀_날개():
    plain = P.measure(_tall(), (32, 36), (32, 34), "down")
    chk("귀가 없으면 머리 꼭대기 = 그림 꼭대기 (40 줄)", plain["head"][1] == 40, plain["head"])
    eared = P.measure(_tall(ear=(29, 35, 4)), (32, 36), (32, 34), "down")       # 입 위로 솟은 폭 7 칸짜리 귀 (머리 폭 18)
    chk("굵은 귀가 입 줄 위로 솟아도 머리 꼭대기는 귀 밑 (40 줄 언저리)", 38 <= eared["head"][1] <= 42, eared["head"])
    chk("  관도 귀 끝이 아니라 머리에", abs(eared["top"][1] - plain["top"][1]) <= 4, (eared["top"], plain["top"]))
    side = P.measure(_tall("right", ear=(29, 35, 4)), (32, 36), (32, 34), "right")
    chk("  옆모습도", 38 <= side["head"][1] <= 42, side["head"])
    back = P.measure(_tall("up", ear=(29, 35, 4)), (32, 36), (32, 34), "up")
    chk("  뒷모습도 (눈이 없어도)", 38 <= back["head"][1] <= 42, back["head"])
    winged = P.measure(_tall(wing=(22, 27)), (32, 36), (32, 34), "down")         # 머리 윗부분 높이로 칸 끝까지 뻗은 날개
    h = winged["mouth"][1] - winged["head"][1]
    chk("날개가 머리 옆으로 뻗어도 머리 상자는 머리 폭 언저리", winged["head"][2] - winged["head"][0] <= 2.6 * h + 2,
        winged["head"])
    lim = winged["mouth"][0] + P.HEAD_HALF * h            # 머리 점에서 머리 높이의 1.3 배까지가 머리 (날개 끝은 122)
    chk("  리본은 날개 끝이 아니라 머리 옆에", winged["hair"][0] <= lim and winged["hair2"][0] <= lim,
        (winged["hair"], winged["hair2"], lim))
    chk("  관은 그대로 머리 가운데", abs(winged["top"][0] - plain["top"][0]) <= 1, (winged["top"], plain["top"]))


def t_손질_힌트():
    base = P.measure(_tall(), (32, 36), (32, 34), "down")
    low = P.measure(_tall(), (32, 36), (32, 34), "down", hints={"top": 50})
    chk("top 힌트: 머리 꼭대기 줄을 정해 주면 머리 상자 · 관 · 리본이 따라 내려온다",
        low["head"][1] == 50 and low["top"][1] > base["top"][1] and low["hair"][1] > base["hair"][1],
        (low["head"], low["top"], base["top"]))
    ey = P.measure(_tall(), (32, 36), (32, 34), "down", hints={"eyes": [[50, 60], [70, 60]]})
    chk("eyes 힌트: 눈을 정해 주면 렌즈 · 코가 따라간다", ey["eyes"] == [[50, 60], [70, 60]] and ey["eyes_ok"]
        and ey["lens"] == [[50, 60], [70, 60]] and ey["nose"][0] == 60, (ey["eyes"], ey["lens"], ey["nose"]))
    g = P.measure(_tall(), None, None, "down", hints={"hp": [65, 73], "center": [65, 69]})
    chk("hp · center 힌트: 위치 점이 없는 도트에 머리 점 · 몸 가운데를 준다 (원본 점 hp 는 그대로 None)",
        g["mouth"] == [65, 73] and g["center"] == [65, 69] and g["hp"] is None
        and abs(g["top"][1] - base["top"][1]) <= 1, (g["mouth"], g["center"], g["hp"], g["top"], base["top"]))
    no = P.measure(_tall("right"), (32, 36), (32, 34), "right", hints={"eyes": []})
    chk("eyes 힌트가 빈 목록이면 눈 없는 몸 - 렌즈 없음", no["eyes"] == [] and no["lens"] is None, (no["eyes"], no["lens"]))


def _small_head(face="down"):
    """몸은 큰데 머리는 작은 새 꼴 (48 x 48): 머리 8 x 6 칸(꼭대기 6 줄 · 입 (24, 11)), 그 아래 폭 20 칸 몸통."""
    im = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
    px = im.load()
    for y in range(6, 44):
        half = 4 if y < 13 else 10
        for x in range(24 - half, 24 + half):
            px[x, y] = BODY
    return im


def _bow_box(m, face, items, a):
    """놓인 리본의 상자 (촘촘한 칸): (왼, 위, 오른, 아래)."""
    im, x, y = P.place(m, face, items, a)[0][-1]
    return x, y, x + P._sz(im.width, a), y + P._sz(im.height, a)


def t_리본은_머리_곁에():
    for face in ("down", "right", "up"):
        m = P.measure(_small_head(), (24, 11), (24, 26), face, apx=2.0)
        l, t, r, b = _bow_box(m, face, ("crown_gold", "bow"), 2.0)
        chk("작은 머리 + 왕관 (%s): 리본이 입 줄 아래 가슴으로 안 처진다" % face, (t + b) / 2.0 <= m["mouth"][1] + 2,
            ((t + b) / 2.0, m["mouth"], m["hair2"]))
    big = P.measure(_tall(), (32, 36), (32, 34), "down")
    chk("큰 머리에서는 왕관 아래로 여섯 칸 내려 단다 (그대로)", big["hair2"][1] - big["hair"][1] == 6, (big["hair"], big["hair2"]))
    wing = P.measure(_tall(wing=(20, 25)), (32, 36), (32, 34), "down")          # 머리 꼭대기 줄에만 붙은 날개
    plain = P.measure(_tall(), (32, 36), (32, 34), "down")
    for items in (("bow",), ("crown_gold", "bow")):
        l, t, r, b = _bow_box(wing, "down", items, 1.0)
        chk("머리 꼭대기 줄에서 뻗은 날개 (%d개 착용): 리본이 날개로 안 가고 머리에 닿는다" % len(items),
            l <= plain["head"][2] + 1, (l, plain["head"], wing["hair"], wing["hair2"]))


def t_관과_같이_단_리본은_얼굴을_안_가린다():
    eyes = [[54, 58], [74, 58]]
    ms = dict((f, P.measure(_tall(), (32, 36), (32, 34), f, hints={"eyes": eyes})) for f in P.FRONT)
    for f, m in sorted(ms.items()):
        chk("%s: 관과 같이면 리본을 바깥(화면 오른쪽)으로 벌린다" % f, m["hair2"][0] > m["hair"][0], (m["hair"], m["hair2"]))
    chk("좌우가 같은 머리면 두 대각선의 리본 자리가 같다", abs(ms["downright"]["hair2"][0] - ms["downleft"]["hair2"][0]) <= 1,
        (ms["downright"]["hair2"], ms["downleft"]["hair2"]))
    high = [[54, 52], [74, 52]]                                  # 눈이 높은 얼굴 (주둥이가 길다)
    for f in P.FRONT:
        m = P.measure(_tall(), (32, 36), (32, 34), f, 2.0, hints={"eyes": high})
        l, t, r, b = _bow_box(m, f, ("crown_gold", "bow"), 2.0)
        chk("%s: 리본이 눈 줄 아래 볼 · 턱으로 안 처진다" % f, (t + b) / 2.0 <= 52 + 3, ((t + b) / 2.0, m["hair2"], m["mouth"]))


def t_관과_같이_단_리본은_머리에서_안_떨어진다():
    """둥근 얼굴의 눈이 화면 오른쪽 가장자리에 붙은 대각선 (발챙이 downright): 눈을 피하다 허공에 떴다."""
    im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    px = im.load()
    for y in range(40):
        for x in range(40):
            if (x - 19.5) ** 2 + (y - 19.5) ** 2 <= 81:         # 반지름 9 칸
                px[x, y] = BODY
    big = im.resize((80, 80), Image.NEAREST)
    eyes = [[41, 32], [53, 32]]
    for a in (1.0, 1.5, 2.0):
        m = P.measure(im, (22, 22), (20, 20), "downright", a, hints={"eyes": eyes})
        art, x, y = P.place(m, "downright", ("crown_gold", "bow"), a)[0][-1]
        it = P._sized(art, a)
        chk("장식 크기 %.1f: 리본의 1/4 은 머리에 걸친다" % a, P._over(big, it, (x, y)) >= 0.25,
            (round(P._over(big, it, (x, y)), 2), m["hair2"], m["head"]))
        chk("  눈은 안 가린다", not P._covers(it, (x, y), eyes), (m["hair2"], eyes))


def t_정면_넥타이는_가운데():
    im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))               # 머리만 크고 그 아래는 다리 둘 (니드리나 · 파라섹트 정면)
    px = im.load()
    for y in range(8, 34):
        for x in range(8, 32):
            if y < 23 or x < 18 or x >= 22:                      # 23 줄부터는 가운데가 비고 양옆 다리만
                px[x, y] = BODY
    m = P.measure(im, (20, 22), (20, 22), "down")
    chk("입 아래가 다리 사이 빈 곳이어도 넥타이가 한쪽 다리로 안 밀린다", abs(m["tie"][0] - m["neck"][0]) <= 2, (m["tie"], m["neck"]))
    chk("  입 줄에서 멀리 올라가지도 않는다", abs(m["tie"][1] - m["mouth"][1]) <= 6, (m["tie"], m["mouth"]))


def t_정면_메달은_가운데():
    im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))               # 얼굴 바로 아래가 다리 둘 (켄타로스 · 스이쿤 정면)
    px = im.load()
    for y in range(8, 36):
        for x in range(8, 32):
            if y < 23 or x < 17 or x >= 23:
                px[x, y] = BODY
    m = P.measure(im, (20, 22), (20, 22), "down", hints={"eyes": [[30, 36], [50, 36]]})
    chk("입 아래가 다리 사이 빈 곳이어도 메달이 한쪽 다리로 안 간다", abs(m["chest"][0] - m["neck"][0]) <= 3,
        (m["chest"], m["neck"]))
    chk("  얼굴 위로 올라가지도 않는다", m["chest"][1] >= m["mouth"][1] - 8, (m["chest"], m["mouth"]))


def _moved(im, dx, dy):
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (dx, dy))
    return out


def _walked(cells, heads, parts, items=("crown_gold",)):
    """첫 프레임에서 관이 얼마나 옮겨 갔나 (원래 칸, 프레임마다)."""
    cents = [(16, 18)] * len(cells) if heads else None
    frames, _cr = P.plan(cells, heads, cents, "down", items, 1.0, parts=parts)
    x0, y0 = frames[0][-1][1:]
    return [((f[-1][1] - x0) / float(P.S), (f[-1][2] - y0) / float(P.S)) for f in frames]


def t_걷는_동안_관이_머리를_따라간다():
    base = mon("down")
    parts = P.measure(base, (16, 20), (16, 18), "down")
    go = [(0, 0), (1, 1), (0, 2), (-1, 1)]
    cells = [_moved(base, dx, dy) for dx, dy in go]
    chk("머리가 옮겨 간 만큼 관도", _walked(cells, None, parts) == go, _walked(cells, None, parts))
    l, t, r, b = parts["head"]
    for name, head in (("뒤집힌", [l, b, r, b - 4]), ("귀퉁이만 한", [r - 2, b - 2, r, b])):
        got = _walked(cells, None, dict(parts, head=head))
        chk("기록의 머리 상자가 %s 상자여도 따라간다 (피죤 · 누리레느)" % name, got == go, got)
    # 둘째 프레임: 머리를 다른 빛깔로 다시 그렸고 (한 칸 내려감), 첫 프레임과 거의 같은 머리 그림이 엉뚱한 데 하나 더 있다
    dark = _moved(base, 0, 1)
    px = dark.load()
    for y in range(32):
        for x in range(32):
            if px[x, y][3]:
                px[x, y] = (90, 40, 110 + (x * 7 + y * 13) % 90, 255)
    dark.paste(base.crop((6, 4, 26, 22)), (11, 9))
    for x in range(14, 22):
        px[x, 14] = CHEEK
    got = _walked([base, dark], [(16, 20), (16, 21)], parts)
    chk("그림이 엉뚱한 데서 맞아도 머리 점에서 멀리 안 튄다", max(abs(got[1][0] - 0), abs(got[1][1] - 1)) <= 3, got)


def t_걷는_동안_넥타이가_목을_안_떠난다():
    """목 둘레만 다시 그린 프레임에서, 비슷한 무늬가 있는 다리 쪽으로 넥타이 · 목걸이가 튀던 것."""
    base = mon("down")
    px = base.load()
    for x in range(10, 22):                                   # 목에 줄무늬
        px[x, 22] = CHEEK if x % 2 else EDGE
    parts = P.measure(base, (16, 20), (16, 18), "down")
    nxt = _moved(base, 0, 1)
    strip = base.crop((8, 18, 24, 26))
    q = nxt.load()
    for y in range(19, 28):
        for x in range(8, 24):
            if q[x, y][3]:
                q[x, y] = (60, 60, 200, 255)
    nxt.paste(strip, (12, 23))
    q[16, 25] = WHITE
    for items in (("bowtie",), ("pearls",)):
        got = _walked([base, nxt], [(16, 20), (16, 21)], parts, items)
        chk("%s: 머리(0, 1)에서 두 칸 안" % items[0], max(abs(got[1][0]), abs(got[1][1] - 1)) <= 2, got)


def t_작은_펫에서도_몸_위에():
    """기록은 기본 크기에 맞춘 자리다. 펫을 작게 하면 장식이 몸에 비해 커지므로 그 크기로 다시 맞춘다."""
    cell, hp, ce = mon("down"), (16, 20), (16, 18)
    big = cell.resize((64, 64), Image.NEAREST)
    rec = dict(P.measure(cell, hp, ce, "down", 1.0), apx=1.0)
    items = ("crown_gold", "bow", "medal_gold")
    for a in (1.0, 1.05):
        got = P.plan([cell], [hp], [ce], "down", items, a, parts=rec)[0]
        want = P.place(rec, "down", items, a)
        chk("크기 %.2f: 기록 그대로 놓는다" % a, [d[1:] for d in got[0]] == [d[1:] for d in want[1] + want[2] + want[0]], got[0])
    for a in (2.0, 3.0):
        row = P.plan([cell], [hp], [ce], "down", items, a, parts=rec)[0][0]
        best = P.measure(cell, hp, ce, "down", a)
        (md, mx, my), (bd, bx, by) = row[1], row[-1]
        wm = P.place(best, "down", items, a)[2][-1]
        on, top = P._over(big, P._sized(md, a), (mx, my)), P._over(big, P._sized(wm[0], a), wm[1:])
        chk("크기 %.1f: 메달이 그 크기로 잰 것만큼 몸 위에" % a, on >= top - 0.05, (round(on, 2), round(top, 2)))
        chk("  관과 같이 단 리본이 눈을 안 가린다", not P._covers(P._sized(bd, a), (bx, by), [tuple(e) for e in rec["eyes"]]),
            (bx, by, rec["eyes"]))
    low = [[22, 38], [44, 38]]                                                        # 눈이 입 바로 위에 있는 얼굴
    rec2 = dict(P.measure(cell, hp, ce, "down", 1.0, hints={"eyes": low}), apx=1.0)
    for a in (2.0, 3.0):
        art, x, y = P.plan([cell], [hp], [ce], "down", ("bowtie",), a, parts=rec2)[0][0][0]
        chk("크기 %.1f: 커진 나비넥타이가 눈을 안 가린다" % a, not P._covers_at(art, (x, y), low, a), (x, y, rec2["tie"]))
        chk("  몸 위에 있다", P._over(big, P._sized(art, a), (x, y)) >= 0.6, round(P._over(big, P._sized(art, a), (x, y)), 2))
    hand = dict(rec, hair=[rec["hair"][0] - 5, rec["hair"][1] + 1])                  # 손으로 조금 안쪽에 단 리본
    row = P.plan([cell], [hp], [ce], "down", ("bow",), 1.3, parts=hand)[0][0]
    want = P.place(hand, "down", ("bow",), 1.3)[0]
    chk("그 크기에서도 멀쩡한 자리는 손으로 고친 그대로", row[0][1:] == want[0][1:], (row[0][1:], want[0][1:]))


def t_새_장식은_그림과_기준_점만():
    """다음 장식을 더할 때: 목록(common/deco) · 칸 묶음 · 그림(DRAW) · 기준 점(HOT) 이 빠짐없이 이어져 있다."""
    parts = P.measure(mon("down"), (16, 20), (16, 18), "down")
    for key, d in sorted(C.DECOS.items()):
        if d["slot"] in ("head", "hair", "face", "neck"):
            head, neck, medal, _c = P.place(parts, "down", (key,))
            chk("%s: 그려진다" % key, P.accessories((key,)) == (key,) and head + neck + medal, d["slot"])
    art = Image.new("RGBA", (6, 5), (9, 9, 9, 255))
    for group, seat, n in (("HEADS", "top", 0), ("HAIR", "hair", 0), ("TIES", "tie", 1)):
        old = getattr(P, group)
        ART.DRAW["test_item"], ART.HOT["test_item"] = (lambda: art), (2, 3)
        setattr(P, group, old + ("test_item",))
        try:
            got = P.place(parts, "down", ("test_item",))[n]
            chk("%s 에 더한 새 장식이 제 그림으로, 기준 점이 %s 자리에" % (group, seat),
                len(got) == 1 and got[0][0] is art and [got[0][1] + 2, got[0][2] + 3] == parts[seat], got)
        finally:
            setattr(P, group, old)
            del ART.DRAW["test_item"], ART.HOT["test_item"]


def t_머리_기록은_늘_쓸_만하다():
    """머리 점이 이마 · 주둥이 끝에 찍힌 도트: 입은 눈 아래에, 머리 상자는 뒤집히지 않게 적는다 (다음 장식이 쓸 자리)."""
    for face, eyes in (("down", [[24, 28], [40, 28]]), ("right", [[42, 28]])):
        plain = P.measure(mon(face), (16, 11), (16, 18), face, hints={"eyes": eyes})
        chk("%s: 입이 눈보다 아래" % face, plain["mouth"][1] > 28, (plain["mouth"], eyes))
        l, t, r, b = plain["head"]
        chk("%s: 머리 상자가 눈과 입을 담는다" % face, l < r and t < 28 < plain["mouth"][1] <= b, plain["head"])
    m = P.measure(mon("up"), (16, 8), (16, 18), "up", hints={"top": 18})
    chk("뒤: 머리 꼭대기가 머리 점보다 낮아도 상자가 안 뒤집힌다", m["head"][3] - m["head"][1] >= P.HEAD_MIN, m["head"])


def main():
    for name, fn in sorted(((k, v) for k, v in globals().items() if k.startswith("t_")), key=lambda t: t[0]):
        print("-- %s" % name[2:])
        fn()
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
