# -*- coding: utf-8 -*-
"""바탕화면 포켓몬의 크기 - 도감의 키를 반영한다 (2.6.4, 게시판 #1144 '밀로틱 · 삼삼드래가 푸크린보다 작다').

## 예전

설정의 '포켓몬 크기'(targetHeight) 한 높이에 **모든 종을 똑같이** 맞췄다. 게다가 그 높이는 걷기 그림의 장을 다
겹친 높이였다 - 날갯짓 · 몸을 젖히는 종은 몸이 위아래로 오르내린 만큼 몸이 작게 나왔다. 그래서 화면에서 몸 높이가
밀로틱 39 · 삼삼드래 37 · 갸라도스 36 · 피카츄 41px 로, 큰 포켓몬이 피카츄만 하거나 더 작았다.

## 이제

1. **한 장의 몸 높이**(sprites.body_height - 장마다 그림이 차지한 높이의 가운데 값)에 맞춘다. 배틀 도트는 2.5.8 에
   이미 그렇게 고쳤다 (게시판 #850 프테라).
2. 그 높이에 **키에 따른 배율**을 곱한다. 설정의 '포켓몬 크기'는 키 1m(푸크린)의 몸 높이가 된다. 키를 그대로
   비례시키면 고래왕(14.5m)이 피카츄(0.4m)의 36배라, 지수 0.3 으로 눌러 0.7 ~ 1.8 배 안에 둔다 (사용자 12/8).

        피카츄 0.4m 0.76 · 푸크린 1.0m 1.00 · 리자몽 1.7m 1.17 · 삼삼드래 1.8m 1.19
        밀로틱 6.2m 1.73 · 갸라도스 6.5m 1.75 · 고래왕 14.5m 1.80 (상한) · 약어리 0.2m 0.70 (하한)

키는 **보이는 모습**의 것 - 메가진화 · 폼은 그 모습의 키 (도감의 번호 찾기가 메가 · 폼 번호까지 담는다).
도감을 아직 못 받았거나 키를 모르면 1.0 (지금까지처럼).

바탕화면을 걷는 도트를 만드는 곳(내 포켓몬 overlay · 야생 wild_ui · 진화 연출 evolve_fx · 숨바꼭질 hide)은 모두
여기의 walk / battle_walker 로 만든다 - 한 곳만 크기를 바꾸면 진화하는 순간 몸이 줄었다 커진다.
"""
from . import sprites

REF_M = 1.0          # 이 키(m)가 설정의 '포켓몬 크기' 그대로
EXP = 0.3            # 키 차이를 누르는 정도 (1 이면 그대로 비례)
LO, HI = 0.7, 1.8    # 배율의 하한 · 상한

_dex = None


def set_dex(dex):
    """앱이 도감을 읽으면 넘겨 둔다 (overlay 는 도감을 들고 있지 않다)."""
    global _dex
    _dex = dex


def look_num(mon):
    """화면에 보이는 모습의 번호 (overlay.look_num 과 같은 순서)."""
    mon = mon or {}
    return mon.get("lookNum") or mon.get("formNum") or mon.get("num")


def height_m(mon, dex=None):
    """보이는 모습의 키(m). 모르면 None."""
    dex = dex if dex is not None else _dex
    if dex is None or not mon:
        return None
    sp = None
    try:
        num = look_num(mon)
        if num:
            sp = dex.get(int(num))
        if sp is None and mon.get("species"):
            sp = dex.get(mon.get("species"))
    except Exception:                                       # noqa: BLE001
        sp = None
    try:
        h = float((sp or {}).get("height") or 0)
    except (TypeError, ValueError):
        return None
    return h if h > 0 else None


def mult(mon, dex=None):
    """키에 따른 배율 (LO ~ HI). 키를 모르면 1.0."""
    h = height_m(mon, dex)
    if not h:
        return 1.0
    return max(LO, min(HI, (h / REF_M) ** EXP))


def target(settings, mon, dex=None):
    """이 포켓몬의 몸 높이(px) - 설정의 '포켓몬 크기' x 키 배율."""
    th = int(settings.get("targetHeight") or 48)
    return max(8, int(round(th * mult(mon, dex))))


def _max_scale(settings, mon, dex=None):
    # 키운 만큼 상한도 올린다 - 그대로 두면 도트가 작은 큰 포켓몬은 상한에 걸려 덜 커진다
    return max(2.5, float(settings.get("maxScale") or 2.0)) * max(1.0, mult(mon, dex))


def walk(settings, sheet, meta, mon, deco=(), dex=None):
    """바탕화면을 걷는 도트 (걷기 시트에서). 다른 동작은 이것의 scale 을 물려받는다 (overlay.Pet.base_scale)."""
    return sprites.load_walk(sheet, meta, target(settings, mon, dex), settings.get("minScale", 0.25),
                             _max_scale(settings, mon, dex), deco=deco, body=True)


def battle_walker(settings, path, mon, dex=None):
    """걷는 도트가 없는 종이 바탕화면을 걸을 때 쓰는 배틀 도트 - 같은 크기 규칙으로."""
    return sprites.load_battle_walker(path, target(settings, mon, dex), settings.get("minScale", 0.25),
                                      _max_scale(settings, mon, dex), body=True)
