# -*- coding: utf-8 -*-
"""투기장 좌표 계산.

창을 하나도 만들지 않는 순수 계산이라 따로 뒀다. 화면 크기가 제각각이라
(노트북 1366x768 부터 4K 까지) 숫자를 박아 두면 어딘가에서는 반드시
깨진다. 그래서 전부 작업 영역 크기에서 비율로 뽑는다.

좌표는 전부 **발밑 기준**이다. 창 왼쪽 위를 기준으로 두면 큰 포켓몬이
땅에 박힌 것처럼 보인다.

'원형으로 모인다' 를 정원으로 그리면 벽에 붙인 동그라미가 된다.
바탕화면은 위에서 내려다보는 평면이라, 세로를 눌러야 '바닥에 그린 링'
으로 읽힌다.
"""
import math

RING_FLATTEN = 0.58        # 원을 눕히는 정도. 1.0 이면 벽에 붙인 동그라미
ARC_SPREAD = 1.05          # 반원이 벌어지는 기본 각도 (약 ±60도)
ARC_SPREAD_MAX = 1.48      # 화면이 좁으면 여기까지 벌린다 (약 ±85도)
STAGE_PAD = 18
R_MIN, R_MAX = 90, 220
CLEAR = 0.85               # 대기 자리와 싸우는 자리가 도트 키의 이만큼은 떨어져야 선봉이 안 가린다


# 배틀 동안 평소 활동 범위를 이만큼 넓힌다.
# 크게 넓히면 무대가 화면을 다 차지해서 '구석에서 사는 애들' 이라는
# 느낌이 없어진다. 열두 마리가 들어갈 만큼만 조금 넓힌다.
GROW = 1.25
GROW_SPRITE = 72.0         # 도트 키가 이보다 크면 무대도 그 비율로 넓힌다 (grow_for) - 큰 도트 열둘은 1.25 배로는 겹친다
GROW_MAX = 2.1


def grow_for(sprite_h):
    """도트 키에 맞춘 무대 넓이. 기본 크기(72)까지는 GROW 그대로 (12/22 게시판 #1337)."""
    return min(GROW_MAX, GROW * max(1.0, float(sprite_h or 0) / GROW_SPRITE))


def work_for(area, screens, works):
    """활동 영역이 있는 모니터의 작업 영역 (작업표시줄·독을 뺀 자리). 못 찾으면 None.

    무대는 활동 영역의 **오른쪽 아래 모서리**를 붙박이로 두고 자라므로(stage_rect) 그 모서리가 든 화면을 본다.
    예전에는 늘 주 화면의 작업 영역을 써서, 활동 영역이 왼쪽 모니터에 있으면 무대가 주 화면 왼쪽 끝의 좁은
    자리로 끌려갔다 (게시판 #268, 듀얼 모니터). screens 와 works 는 같은 차례다 (PLAT.screens / screen_works).
    """
    x, y = area[2] - 1, area[3] - 1
    for s, w in zip(screens or [], works or []):
        if s and w and s[0] <= x < s[2] and s[1] <= y < s[3]:
            return w
    return None


def stage_rect(area, work, grow=GROW, pad=STAGE_PAD):
    """투기장이 쓸 영역.

    **포켓몬이 평소 걸어다니는 자리에서 싸운다.** 화면 한가운데로 끌어오면
    작업하던 창을 가리고, '바탕화면 구석에서 사는 애들' 이라는 느낌이
    깨진다.

    다만 평소 범위(기본 520x360)에 열두 마리는 안 들어가므로 배틀 동안만
    넓힌다. 넓힐 때 **오른쪽 아래 모서리는 붙박이로 두고** 왼쪽 위로만
    자란다 - 그래야 무대가 옆으로 미끄러지지 않고 '그 자리가 넓어진' 것으로
    보인다.

    area 는 평소 활동 범위, work 는 작업 영역(넘어가면 안 되는 한계).
    """
    ax1, ay1, ax2, ay2 = area
    wl, wt, wr, wb = work
    w = (ax2 - ax1) * grow
    h = (ay2 - ay1) * grow
    x2, y2 = ax2, ay2
    x1 = max(wl, x2 - w)
    y1 = max(wt, y2 - h)
    # 오른쪽 아래가 작업 영역을 넘지 않게(작업표시줄 위로)
    x2 = min(wr, max(x2, x1 + 200))
    y2 = min(wb, max(y2, y1 + 160))
    pad = min(pad, max(8, int(x2 - x1) // 12), max(8, int(y2 - y1) // 12))
    return x1 + pad, y1 + pad, x2 - pad, y2 - pad


def fit_height(rect, sprite_h, n=6):
    """자리를 벌리는 계산에 쓸 '가상의 도트 키'.

    640x400 화면에 120px 도트 열두 마리는 물리적으로 안 들어간다. 그런
    조합에서 실제 키로 계산하면 링이 화면 밖까지 커진다. 들어갈 만큼으로
    줄여서 계산하고, 겹치는 것은 받아들인다 - 겹치는 것보다 화면 밖으로
    나가서 아예 안 보이는 쪽이 훨씬 나쁘다.
    """
    _x1, y1, _x2, y2 = rect
    return max(20.0, min(float(sprite_h), (y2 - y1) / (n * 0.62 + 2.3)))


def ring_of(rect, sprite_h, n=6):
    """링(눌린 타원)의 중심과 반지름. sprite_h 는 도트 키(targetHeight).

    h    자리를 벌리는 데 쓰는 키 (화면이 작으면 줄어든다)
    sprite  실제 도트 키. 화면 밖으로 안 나가게 막을 때 쓴다.
    """
    x1, y1, x2, y2 = rect
    w, h = float(x2 - x1), float(y2 - y1)
    fit = fit_height(rect, sprite_h, n)
    # 세로는 눌린 만큼 자리를 덜 먹지만, 위아래 끝에 선 포켓몬의 키만큼은
    # 남겨 둬야 머리가 화면 밖으로 잘리지 않는다.
    ry = (h - float(sprite_h) * 2.3) / (2.0 * RING_FLATTEN)
    r = max(R_MIN, min(R_MAX, min(w * 0.34, ry)))
    # 아주 작은 화면에서는 R_MIN 도 안 들어간다. 그때는 들어가는 만큼만.
    r = max(24.0, min(r, w * 0.42, max(24.0, ry)))
    return {"cx": x1 + w / 2.0, "cy": y1 + h / 2.0, "r": r,
            "rect": (x1, y1, x2, y2), "h": fit, "sprite": float(sprite_h)}


def spread_for(n, r, sprite_h):
    """자리끼리 너무 붙으면 반원을 더 벌린다.

    작은 화면 대응이 여기 하나로 모여 있다. 다른 곳에서 또 손대면
    어디서 좁혀졌는지 알 수 없게 된다.
    """
    if n <= 1:
        return 0.0
    need = sprite_h * 0.62 * (n - 1)          # 세로로 이만큼은 벌어져야 한다
    half = max(1.0, r * RING_FLATTEN)
    want = math.asin(min(1.0, (need / 2.0) / half))
    return min(ARC_SPREAD_MAX, max(ARC_SPREAD, want))


def stagger_for(n, r, sprite_h):
    """자리를 번갈아 얼마나 바깥으로 내보낼지(px).

    반원을 최대로 벌려도 세로가 모자라는 화면이 있다(작은 노트북에 도트를
    크게 키운 경우). 각도로는 더 벌릴 수 없으니 앞뒤로 어긋나게 세운다 -
    실제로 사람들이 좁은 데 모여 설 때 하는 것과 같다.

    세로로 g 만큼 떨어져 있을 때 실제 거리가 d 가 되려면 가로로
    sqrt(d^2 - g^2) 만큼 어긋나면 된다.
    """
    if n <= 1:
        return 0.0
    sp = spread_for(n, r, sprite_h)
    # 자리는 세로로 고르게 놓이지 않는다. sin 이라 가운데가 넓고 양 끝이
    # 좁다. 가장 좁은 곳(맨 끝 두 자리)에 맞춰야 한다 - 평균이나 가운데
    # 간격으로 재면 정작 겹치는 데를 놓친다.
    ys = [math.sin(((i / float(n - 1)) - 0.5) * 2.0 * sp) * r * RING_FLATTEN
          for i in range(n)]
    g = min(abs(ys[i + 1] - ys[i]) for i in range(n - 1))
    d = sprite_h * 0.55                               # 이만큼은 떨어져야 한다
    if g >= d:
        return 0.0
    return math.sqrt(max(0.0, d * d - g * g))


def push_for(ring, n, spots=None):
    """가운데서 싸우는 자리(spots, 없으면 duel_points)에 안 가리게 한 편의 자리를 통째로 바깥으로 물릴 거리(px).

    링은 화면이 커도 R_MAX 라, 도트를 96 이상으로 키우면 가운데 선봉이 대기 자리와 겹쳐 안 보였다 (12/22 게시판 #1337).
    한 자리만 밀면 어긋나게 세운 이웃(stagger_for)과 다시 겹치므로 **모두 같은 만큼** 민다. 무대 밖으로는 안 민다 -
    모자라는 몫은 선봉을 앞에 그려서 (arena.Arena._front) 보이게 한다.
    """
    d = ring["sprite"] * CLEAR
    near = [(ring["cx"] - abs(x - ring["cx"]), y) for x, y in (spots or duel_points(ring))]     # 왼쪽 편으로 접어서
    seats = [_seat_raw(ring, i, n) for i in range(n)]
    want = 0.0
    for dx, sy in seats:
        x = ring["cx"] - dx
        for px, py in near:
            if abs(sy - py) < d and abs(x - px) < d:
                want = max(want, x - (px - d))
    x1, _y1, _x2, _y2 = ring["rect"]
    room = min(ring["cx"] - dx for dx, _sy in seats) - (x1 + ring["sprite"] / 2.0)
    push = max(0.0, min(want, room))
    if push >= want:
        return push

    # 자리가 모자라 다 못 민다 - 덜 밀면 오히려 싸우는 자리 위로 올라설 수 있어서, 덜 겹칠 때만 민다
    def hits(p):
        return sum(1 for dx, sy in seats
                   if any(abs(sy - py) < d and abs(ring["cx"] - dx - p - px) < d for px, py in near))
    return push if hits(push) < hits(0.0) else 0.0


def seat_point(ring, side, i, n, spots=None):
    """반원 위 i번째 자리의 발밑 좌표. i=0 이 맨 위, i=n-1 이 맨 아래.

    각도로 좌우를 뒤집지 않고 dx 부호만 바꾼다. 그래야 양쪽이 정확히
    거울처럼 서고, 자리 순서가 위에서 아래로 똑같이 읽힌다.
    spots 는 가운데서 싸우는 자리들 (더블은 넷) - 그 자리와 겹치지 않게 물린다 (push_for).
    """
    dx, sy = _seat_raw(ring, i, n)
    dx += push_for(ring, n, spots)
    cx = ring["cx"] + (dx if side == "foe" else -dx)

    # 마지막 안전장치. 여기까지 와서도 화면을 벗어나면 안으로 당긴다.
    # y 는 양쪽이 같은 값이라 당겨도 거울 관계가 깨지지 않는다.
    x1, y1, x2, y2 = ring["rect"]
    sp = ring["sprite"]
    sy = max(y1 + sp, min(sy, y2))
    cx = max(x1 + sp / 2.0, min(cx, x2 - sp / 2.0))
    return cx, sy


def _seat_raw(ring, i, n):
    """(가운데선에서 떨어진 거리, 발밑 y) - 물리거나 화면 안으로 당기기 전의 자리."""
    sp = spread_for(n, ring["r"], ring["h"])
    t = 0.0 if n <= 1 else (i / float(n - 1) - 0.5) * 2.0      # -1(위)~+1(아래)
    # 좁을 때만 홀수 자리를 바깥으로 밀어 앞뒤로 어긋나게 세운다.
    out = stagger_for(n, ring["r"], ring["h"]) if i % 2 else 0.0
    dx = math.cos(t * sp) * ring["r"] + out
    dy = math.sin(t * sp) * ring["r"] * RING_FLATTEN
    # 반원을 크게 벌리면 양 끝에서 cos 이 0 에 가까워져 좌우 자리가
    # 가운데로 몰린다. 우리 팀 맨 위와 상대 팀 맨 위가 겹치는 것인데,
    # 누가 어느 편인지가 안 보이면 투기장이 성립하지 않는다.
    # 가운데선에서 이만큼은 떨어져 있게 한다.
    keep = min(ring["r"] * 0.5, ring["h"] * 0.45)
    return max(dx, keep), ring["cy"] + dy


def duel_points(ring):
    """링 한가운데에서 마주 서는 두 자리. (내쪽, 상대쪽)

    도트 폭이 아니라 설정 크기로 고정 계산한다. 이긴 쪽이 링에 남는
    연전이라, 다음 상대의 덩치에 따라 서 있던 애가 옆으로 밀리면 이상하다.
    """
    # 여기는 계산용 키가 아니라 **실제 도트 키**로 벌린다. 반원의 자리는
    # 열둘이라 좁은 화면에서 겹치는 걸 받아들여야 하지만, 링 안은 둘뿐이고
    # 가로로 나란히 서므로 자리가 모자랄 일이 없다. 싸우는 두 마리가
    # 겹치면 그건 배틀이 안 보이는 것이다.
    gap = max(96.0, ring["sprite"] * 2.6)
    y = ring["cy"] + ring["r"] * RING_FLATTEN * 0.18      # 가운데보다 살짝 앞
    return (ring["cx"] - gap / 2.0, y), (ring["cx"] + gap / 2.0, y)


def entry_point(ring, side, i, n):
    """화면 밖 등장·퇴장 지점. 자기 자리와 같은 높이에서 옆으로 밀어 둔다."""
    _sx, sy = seat_point(ring, side, i, n)
    x1, _y1, x2, _y2 = ring["rect"]
    return ((x2 + 90.0) if side == "foe" else (x1 - 90.0)), sy


def feet_to_topleft(sx, sy, fw, fh):
    """발밑 좌표를 창 왼쪽 위로."""
    return sx - fw / 2.0, sy - fh


def clamp_topleft(x, y, fw, fh, work):
    """창이 화면 밖으로 나가지 않게. 등장·퇴장 지점에는 쓰지 않는다."""
    l, t, r, b = work
    return (max(l, min(x, r - fw)), max(t, min(y, b - fh)))
