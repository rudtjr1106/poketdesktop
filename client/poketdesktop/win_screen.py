# -*- coding: utf-8 -*-
"""창을 띄울 화면 (게시판 #1060, 듀얼 모니터).

포켓몬이 돌아다닐 영역은 다른 모니터로 옮길 수 있는데, 관리 · 설정 · 관장 · 배틀 같은 창은 늘 주 화면 가운데에
떴다 (ui_common.place_window 가 주 화면의 작업 영역만 봤다). 이제 설정 winScreen 으로 고른다.

    "main"         주 화면 (기본 - 예전 그대로)
    "pets"         포켓몬이 돌아다니는 영역이 있는 화면. 영역을 옮기면 창도 따라간다
    "x1,y1,x2,y2"  그 화면 (고를 때의 작업 영역). 작업표시줄을 옮겨 작업 영역이 조금 바뀌어도 그 가운데가 든 화면을
                   찾는다. 그 모니터를 뺐으면 주 화면

판단만 한다 (Tk · 플랫폼을 부르지 않는다). 화면 목록은 부르는 쪽이 PLAT.screens / screen_works 로 넘긴다 -
둘은 같은 차례이고 첫째가 주 화면이다. 창을 놓는 쪽은 root._poket_win_work (app.App._win_work) 를 거쳐 여기를 부른다.
"""
MAIN = "main"
PETS = "pets"
PETS_NAME = "포켓몬이 돌아다니는 화면"


def key_of(rect):
    """화면 하나를 설정 값으로 ("x1,y1,x2,y2")."""
    return ",".join(str(int(v)) for v in rect)


def _rect_of(value):
    try:
        r = tuple(int(v) for v in str(value).split(","))
    except (TypeError, ValueError):
        return None
    return r if len(r) == 4 and r[2] > r[0] and r[3] > r[1] else None


def _inside(rect, x, y):
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]


def choices(screens, works):
    """설정에서 고를 것 [(값, 이름)]. 모니터가 한 대면 빈 목록 (고를 것이 없다 - 설정 줄도 안 그린다).

    '주 화면' · '포켓몬이 돌아다니는 화면' 다음에 주 화면이 아닌 화면을 놓인 자리 이름(왼쪽 화면 · 오른쪽 화면 …,
    overlay.screen_choices 와 같은 이름)으로 붙인다. 주 화면은 맨 앞에 이미 있어서 빼고 붙인다.
    """
    from .overlay import screen_choices          # 늦게 부른다 - overlay 가 ui_common 을 부른다
    named = screen_choices(screens, works)
    if not named:
        return []
    main = tuple(int(v) for v in works[0]) if works and works[0] else None
    out = [(MAIN, "주 화면"), (PETS, PETS_NAME)]
    for name, work in named:
        if tuple(work) != main:
            out.append((key_of(work), name))
    return out


def _find(rect, screens, works):
    """rect 의 가운데가 든 화면의 작업 영역. 없으면 None (그 모니터를 뺐다)."""
    cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    for s, w in zip(screens or [], works or []):
        if s and w and _inside(s, cx, cy):
            return tuple(int(v) for v in w)
    return None


def pick(value, area, screens, works):
    """창을 띄울 작업 영역 (x1, y1, x2, y2). 주 화면이면 None - 부르는 쪽이 늘 하던 대로 주 화면에 놓는다.

    area 는 포켓몬 활동 영역 (모르면 None). 'pets' 는 arena_layout.work_for 와 같게 영역의 오른쪽 아래 모서리가
    든 화면을 본다 - 배틀 무대 · 구경 장면이 서는 화면과 같아야 창과 장면이 다른 모니터로 갈라지지 않는다.
    """
    if not value or value == MAIN:
        return None
    if value == PETS:
        if not area:
            return None
        from . import arena_layout
        got = arena_layout.work_for(area, screens, works)
        return tuple(int(v) for v in got) if got else None
    rect = _rect_of(value)
    return _find(rect, screens, works) if rect else None


def current(value, options, screens, works):
    """설정 값을 지금 고를 것들 가운데 하나로 (설정 화면에 '고른 것' 으로 칠할 값). 맞는 것이 없으면 MAIN.

    작업표시줄을 옮겨 작업 영역이 조금 바뀌면 저장한 글자와 고를 것의 글자가 달라진다 - 같은 화면이면 그것으로 친다.
    """
    keys = [k for k, _n in options]
    if value in keys:
        return value
    rect = _rect_of(value)
    if rect:
        at = _find(rect, screens, works)
        for k in keys:
            r = _rect_of(k)
            if r and at and _find(r, screens, works) == at:
                return k
    return MAIN
