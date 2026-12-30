# -*- coding: utf-8 -*-
"""배틀 창에서 포켓몬 도트의 키를 도감의 실제 키로 정한다 (2.5.5, 11/23 게시판 #777 댕댕킴).

예전에는 관장 · 실시간 · 레이드 배틀 창이 모든 도트를 같은 높이(내 쪽 132px · 상대 108px ...)로 늘리거나 줄였다.
그래서 따라큐(0.2m, 도트 66px)는 두 배로 커지고 리자몽(1.7m, 127px)은 그대로라 키가 같아 보였다. 쇼다운 도트의
원래 크기도 실제 키와 잘 안 맞는다 (따라큐 66px > 피카츄 59px, 고래왕 80px < 리자몽 127px - 823종을 재 보니 상관
0.63) - 그래서 도트 크기가 아니라 **도감의 키**로 정한다.

키를 그대로 비율로 쓰면 0.1m ~ 14.5m 라 너무 벌어진다. 로그로 눌러서 SMALL_M 이하는 칸 높이의 MIN_RATIO,
BIG_M 이상은 칸을 다 쓰고 그 사이는 완만하게 커진다:

    따라큐 · 파쪼옥 0.55 · 피카츄 0.62 · 이상해씨 0.75 · 1m 0.84 · 리자몽 0.96 · 잠만보 · 그란돈 · 고래왕 1.0

2.5.8 (11/24 게시판 #850 댕댕킴 '전체적으로 축소된 느낌'): 처음 값(0.3m 이하 0.45 ~ 3.5m 이상 1.0)은 사람만 한
포켓몬(1~2m)까지 80% 대로 줄여 화면이 비어 보였다. 위계는 두고 줄이는 폭만 줄였다 - 2m 부터 칸을 다 쓴다.

떠 있는 포켓몬 (2.5.8, 같은 글 '비행 포켓몬이 바닥에 박혀 있다'): 도트는 발(가장 아래 점)을 바닥에 붙여 세우는데,
날거나 떠 있는 모습의 도트도 그렇게 세워져 꼬리 · 날개 끝이 받침에 박혔다. 비행 타입이거나 부유 특성이 있는 종은
칸 높이의 FLOAT_LIFT 만큼 띄우고 발밑에 옅은 그림자를 둔다 (place · lifted). 도트 파일에는 '얼마나 떠 있나' 가 없어
(823종을 재 보니 바닥 여백이 거의 다 0) 타입 · 특성으로 정한다.

2.7.6 (12/26 게시판 #1380 댕댕킴): 두 발로 서 있는 도트(부우부 · 테일로 · 니로우 …)까지 떠 보였다 - 비행 · 부유 172종의
앞모습을 다 펴 보고 **서 있는 모습은 STANDING 에 적어** 안 띄운다. 큰 비행 포켓몬(리자몽 · 레쿠쟈)은 띄우는 만큼 도트를
줄여서 작아 보였다 - 이제 도트를 두고 **덜 띄운다** (place). 날갯짓하는 종은 날개를 든 장까지 키로 쳐서 몸이 작았다 -
날개를 내린 장의 높이로 잰다 (BODY_Q), 날개 끝이 장면 위로 안 넘치는 만큼까지 (swing_cap).

도트는 지금처럼 발을 바닥에 붙여 세운다 (anchor "s") - 작아져도 떠 보이지 않는다. 메가 · 폼은 그 모습의 키
(도감 megas · forms 에 있다), 없으면 원래 종의 키. 키를 모르면 예전처럼 칸을 다 쓴다.
"""
import math

SMALL_M = 0.3           # 이 키(m) 이하는 가장 작게
BIG_M = 2.0             # 이 키 이상은 칸을 다 쓴다 (2.5.8: 3.5 -> 2.0)
MIN_RATIO = 0.55        # 가장 작은 포켓몬은 칸 높이의 이만큼 (2.5.8: 0.45 -> 0.55)
FLOAT_LIFT = 0.12       # 떠 있는 포켓몬을 띄우는 높이 (칸 높이의 몫)
LIFT_MIN = 0.05         # 칸을 다 쓰는 큰 비행 포켓몬은 이만큼만 띄운다 (2.7.6 - 도트를 줄이지 않으려고)
BODY_Q = 0.2            # 떠 있는 종의 몸 높이 = 장마다의 높이를 줄 세워 아래에서 이 몫째 (날개를 내린 장, 2.7.6)
SWING = 1.5             # 날갯짓 · 둥실거림으로 오르내리는 폭까지 합친 전체 높이의 한도 (몸 높이의 몫, 2.5.8 #850)
SWING_FOE = 1.65        # 상대 쪽은 위가 비어 있어 여기까지 (장면 위로는 안 넘친다 - swing_cap)
SHADOW = (0, 0, 0, 70)  # 띄운 포켓몬 발밑의 그림자 (옅은 검정)

# 비행 타입 · 부유 특성이지만 도트가 땅에 서 있는 종 (2.7.6, #1380). 도트를 바꾸거나 새 종이 오면 눈으로 보고 고친다.
STANDING = frozenset((
    16, 21, 83, 84, 85,                 # 구구 깨비참 파오리 두두 두트리오
    123, 163, 177, 187, 198, 225,       # 스라크 부우부 네이티 통통코 니로우 딜리버드
    276, 357, 373, 396, 441,            # 테일로 트로피우스 보만다 찌르꼬 페라페
    519, 566, 567, 580, 627, 629,       # 콩둘기 아켄 아케오스 꼬지보리 수리둥보 벌차이
    661, 701, 722, 723, 731, 733, 741,  # 화살꼬빈 루차불 나몰빼미 빼미스로우 콕코구리 왕큰부리 춤추새
    797, 821, 845, 973,                 # 철화구야 파라꼬 윽우지 꼬이밍고
    10006, 10021, 10123, 10124, 10125,  # 쉐이미(스카이) 랜드로스(영물) 춤추새 세 폼
    10249, 10300,                       # 러브로스(영물) 메가루차불
))


def ratio(height_m):
    """실제 키(m) -> 칸 높이에 곱할 몫 (MIN_RATIO ~ 1.0). 모르면 1.0 (예전과 같다)."""
    try:
        h = float(height_m)
    except (TypeError, ValueError):
        return 1.0
    if not h > 0:
        return 1.0
    t = (math.log(h) - math.log(SMALL_M)) / (math.log(BIG_M) - math.log(SMALL_M))
    t = max(0.0, min(1.0, t))
    return MIN_RATIO + (1.0 - MIN_RATIO) * t


def height_of(dex, num):
    """도감 번호의 키(m). 메가 · 폼에 키가 없으면 원래 종의 키. 모르면 None."""
    if dex is None or not num:
        return None
    try:
        sp = dex.get(int(num))
    except Exception:                                       # noqa: BLE001
        return None
    if not sp:
        return None
    h = sp.get("height")
    if h:
        return h
    base = sp.get("megaOf") or sp.get("formOf")
    if base:
        try:
            b = dex.get(base)
        except Exception:                                   # noqa: BLE001
            b = None
        if b and b.get("height"):
            return b["height"]
    return None


def fit(dex, num, size):
    """칸 높이 size(px) 를 이 포켓몬의 키에 맞춘 높이 (1px 이상)."""
    return max(1, int(round(size * ratio(height_of(dex, num)))))


def floats(dex, num):
    """떠 있는 모습으로 그릴 종인가: 비행 타입이거나 부유 특성이 있고, 도트가 서 있지 않다 (STANDING). 특성은 그 종이
    가질 수 있는 것 - 상대의 특성은 화면이 모를 수 있어 종으로 본다. 메가 · 폼은 그 모습의 타입 · 특성. 모르면 False."""
    if dex is None or not num:
        return False
    try:
        sp = dex.get(int(num))
    except Exception:                                       # noqa: BLE001
        return False
    if not sp:
        return False
    if int(num) in STANDING:
        return False
    if "FLYING" in (sp.get("types") or ()):
        return True
    return "LEVITATE" in (sp.get("abil") or ()) or sp.get("hidden") == "LEVITATE"


def place(dex, num, box):
    """칸 높이 box(px) 에 이 포켓몬을 세울 (도트 높이, 띄울 높이). 둘을 합쳐 칸을 안 넘는다 (이름표를 가리지 않게).
    칸을 다 쓰는 큰 비행 포켓몬(레쿠쟈 · 루기아 · 리자몽)은 도트를 줄이는 대신 덜 띄운다 - LIFT_MIN 까지 (2.7.6)."""
    size = fit(dex, num, box)
    if not floats(dex, num):
        return max(1, min(size, int(box))), 0
    low = max(1, int(round(box * LIFT_MIN)))
    lift = max(low, min(int(round(box * FLOAT_LIFT)), int(box) - size))
    return max(1, min(size, int(box) - lift)), lift


def body_share(lift):
    """sprites.load_animation 의 body 에 줄 값: 떠 있는 종은 날개를 내린 장의 높이(BODY_Q), 아니면 가운데 값(True)."""
    return BODY_Q if lift else True


def swing_cap(win, who, size, lift):
    """날갯짓까지 합친 전체 높이의 한도(px). 상대 쪽은 발 위로 빈 자리만큼 더 준다 - 창이 낮으면 그만큼 줄어 날개 끝이
    장면 위로 안 잘린다. 자리를 모르면 예전처럼 SWING 배."""
    cap = int(size * SWING)
    if who != "foe" or not lift:
        return cap
    try:
        feet = win.cv.coords(win.sprite["foe"])[1]
    except Exception:                                       # noqa: BLE001
        return cap
    return max(int(size), min(int(size * SWING_FOE), int(feet) - lift - 2))


def lifted(frames, lift):
    """RGBA 그림들을 lift(px) 만큼 띄운 새 그림들: 아래에 투명한 띠를 덧대고 그 바닥에 옅은 그림자를 그린다.

    그림 자체를 키워 두면 창은 지금처럼 **아래를 바닥에 붙여** 세우기만 하면 된다 - 흔들기 · 돌진 · 쓰러짐 · 볼에서
    나오기 같은 연출이 자리를 다시 셈하지 않아도 된다. lift 가 0 이면 받은 그대로.
    """
    if not lift or not frames:
        return frames
    from PIL import Image, ImageDraw
    w, h = frames[0].size
    sw = max(6, int(w * 0.5))
    sh = max(3, min(int(lift * 0.6), int(sw * 0.3)))
    base = Image.new("RGBA", (w, h + lift), (0, 0, 0, 0))
    x0, y1 = (w - sw) // 2, h + lift - 1
    ImageDraw.Draw(base).ellipse((x0, y1 - sh, x0 + sw, y1), fill=SHADOW)
    out = []
    for f in frames:
        im = base.copy()
        f = f if f.mode == "RGBA" else f.convert("RGBA")
        im.alpha_composite(f, (0, 0))
        out.append(im)
    return out


# ---------------------------------------------------------------- 내 포켓몬 뒷모습 (2.5.8, 게시판 #850)
def back_view(app):
    """관장 · 실시간 배틀에서 내 포켓몬을 뒷모습으로 세우나 (설정 battleBack, 기본 켜짐)."""
    s = getattr(app, "settings", None) or {}
    return bool(s.get("battleBack", True))


def bind_flip(win):
    """배틀 창의 내 포켓몬 그림에 '누르면 앞뒤가 바뀐다' 를 건다. 몇 번 불러도 하나만 걸린다 (tag_bind 는 갈아 끼운다) -
    장면을 다시 지어 그림 칸이 새로 생겨도(창 크기 · 테마) 포켓몬을 세울 때마다 불러 두면 된다."""
    try:
        win.cv.tag_bind(win.sprite["me"], "<Button-1>", lambda _e=None: flip_me(win))
    except Exception:                                       # noqa: BLE001
        pass


def flip_me(win):
    """내 포켓몬을 눌렀다: 뒷모습 ↔ 앞모습. 이 PC 에 기억하고(설정 battleBack) 지금 선 포켓몬을 바로 다시 세운다."""
    app = getattr(win, "app", None)
    s = getattr(app, "settings", None)
    if s is None:
        return
    s["battleBack"] = not back_view(app)
    try:
        from . import config
        config.save_settings(s)
    except Exception:                                       # noqa: BLE001
        pass
    mon = (getattr(win, "shown", None) or {}).get("me")
    if mon and not mon.get("fainted"):
        win.set_mon("me", mon)
