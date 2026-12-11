# -*- coding: utf-8 -*-
"""배틀 이름표의 능력 변화 글 (게시판 #1183) - 올라간 것과 내려간 것을 다른 빛깔로.

예전에는 '독  공+2  방-1' 이 글 하나 · 빛깔 하나라 무엇이 오르고 내렸는지 한눈에 안 보였다. 상태 이상 · 테라 · 붙잡힘
같은 앞 글은 지금처럼 그 창의 글 하나(item)에 두고, 능력 변화만 그 오른쪽에 한 조각씩 이어 쓴다 (after). 레이드
보스처럼 가운데 맞춘 줄은 조각 전부를 묶어 가운데에 놓는다 (centered).

빛깔 짝은 기술 연출의 화살표(fx_status: 올라감 주황 · 내려감 파랑)와 같다. 이름표 바탕이 어두운 창(기본 테마 · BW
레이드)은 DARK, 밝은 창(DP 계열 테마)은 LIGHT - 밝은 창의 내려감은 예전 글 빛깔(#2860c0) 그대로다.
조각은 tag 하나로 묶어 다시 그릴 때마다 지우고 새로 쓴다 (이름표를 비울 때도 clear 로 지운다).
"""

KR = {"atk": "공", "def": "방", "spa": "특공", "spd": "특방", "spe": "스피드", "acc": "명중", "eva": "회피"}
DARK = ("#ff8a4c", "#6fb0ff")       # 어두운 이름표: 올라감 · 내려감
LIGHT = ("#d8401c", "#2860c0")      # 밝은 이름표 (DP 계열): 올라감 · 내려감
GAP = "  "                          # 조각 사이 (예전 '  '.join 과 같다)


def bits(stages, kr=None):
    """[(글, 올라갔나)] - 0 은 뺀다. 순서는 받은 그대로 (배틀 기록 · 서버가 준 차례)."""
    kr = kr or KR
    return [("%s%+d" % (kr.get(k, k), v), v > 0) for k, v in (stages or {}).items() if v]


def color(up, colors=DARK):
    return colors[0] if up else colors[1]


def _right(cv, item, x):
    """글 하나의 오른쪽 끝 x. 빈 글 · 못 재면 x 그대로."""
    try:
        if not cv.itemcget(item, "text"):
            return x
        b = cv.bbox(item)
    except Exception:                                       # noqa: BLE001
        b = None
    return b[2] if b else x


def clear(cv, tag):
    try:
        cv.delete(tag)
    except Exception:                                       # noqa: BLE001
        pass


def after(cv, item, lead, stages, colors=DARK, tag=None, kr=None):
    """item(anchor w 글)에 lead 를 쓰고, 그 오른쪽에 능력 변화를 한 조각씩 이어 쓴다. 만든 조각 id 목록."""
    tag = tag or "stage_%s" % item
    clear(cv, tag)
    cv.itemconfigure(item, text=lead)
    parts = bits(stages, kr)
    if not parts:
        return []
    x, y = cv.coords(item)[:2]
    font = cv.itemcget(item, "font")
    x = _right(cv, item, x)
    out = []
    for i, (t, up) in enumerate(parts):
        s = (GAP if (lead or i) else "") + t
        it = cv.create_text(x, y, anchor="w", text=s, fill=color(up, colors), font=font, tags=(tag,))
        out.append(it)
        x = _right(cv, it, x)
    return out


def centered(cv, item, cx, parts, tag=None):
    """가운데 맞춘 줄 (레이드 보스). parts = [(글, 빛깔 또는 None = item 의 빛깔)] 를 차례로 잇고 묶음째 cx 에 맞춘다
    (None 이면 item 의 x - 테마마다 줄 자리가 다르다). item 의 글은 비운다 (자리 · 글꼴 · 빛깔만 빌린다)."""
    tag = tag or "stage_%s" % item
    clear(cv, tag)
    cv.itemconfigure(item, text="")
    parts = [(t, c) for t, c in parts if t]
    if not parts:
        return []
    ix, y = cv.coords(item)[:2]
    cx = ix if cx is None else cx
    font = cv.itemcget(item, "font")
    base = cv.itemcget(item, "fill")
    x, out = 0, []
    for i, (t, c) in enumerate(parts):
        s = (GAP if i else "") + t
        it = cv.create_text(x, y, anchor="w", text=s, fill=c or base, font=font, tags=(tag,))
        out.append(it)
        x = _right(cv, it, x)
    b = cv.bbox(tag)
    if b:
        cv.move(tag, cx - (b[0] + b[2]) / 2.0, 0)
    return out


def stage_parts(stages, colors=DARK, kr=None):
    """centered 에 넘길 능력 변화 조각들 [(글, 빛깔)]."""
    return [(t, color(up, colors)) for t, up in bits(stages, kr)]


def text_of(cv, item, tag=None):
    """검사용: item 글과 이어 쓴 조각들을 한 줄로 (예전 한 글 덩이와 같은 꼴)."""
    tag = tag or "stage_%s" % item
    out = [cv.itemcget(item, "text")]
    out += [cv.itemcget(i, "text") for i in cv.find_withtag(tag)]
    return "".join(out)
