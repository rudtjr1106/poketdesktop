# -*- coding: utf-8 -*-
"""일루전 (조로아 · 조로아크) — 파티의 **마지막 포켓몬**의 모습으로 나온다 (2.6.3, 게시판 #1135).

판정(언제 씌우고 언제 풀리나)은 common/abilities.py 의 illusion_* 가 한다. 여기는 엔진과 화면이 같이 쓰는
작은 도구만 둔다 - 화면(클라이언트)은 abilities 를 안 불러도 되게 따로 뺐다.

## 누구로 둔갑하나 (쇼다운 · 본가 9세대)

나올 때 **파티 순서에서 맨 뒤의, 쓰러지지 않은, 자기가 아닌 포켓몬**. 쇼다운은 파티의 끝에서 자기 자리 쪽으로
훑는다 (자기 자리보다 앞은 안 본다). 그런 포켓몬이 없으면(혼자 남았다) 둔갑하지 않는다.

파티 순서는 **배틀 안에서 바뀐다** (본가 · 쇼다운 같다): 나와 있던 포켓몬과 들어오는 포켓몬이 순서에서 자리를
맞바꾼다 - 그래서 나와 있는 포켓몬이 늘 앞자리다. 엔진의 팀 목록(자리 번호)은 그대로 두고, 그 순서를 자리 번호의
목록(order)으로 따로 들고 다닌다 (swap · pick).

    팀 [A, B, C, D, E, Z], A 가 먼저 나왔다
    A -> Z 로 바꾸면 순서는 [Z, B, C, D, E, A] - 조로아크는 **A** 로 나온다 (맨 뒤였던 자리에 A 가 갔다)

## 화면에 실리는 것

판 상태의 포켓몬(엔진마다 side · view_mon · _side_view)은 **진짜 이름 · 번호 · 종을 그대로** 싣고, 둔갑했으면
`disguise` 에 겉모습을 **덧붙인다** (look). 옛 앱(2.6.2)은 disguise 를 몰라서 진짜 포켓몬을 그린다 - 판의 상태를
이름 · 자리로 맞추는 곳이 흔들리지 않는다. 새 앱은 shown() 으로 겉모습을 덧씌워 그린다.
겉모습에는 지닌 도구 · 특성을 안 싣는다 (흉내 낸 포켓몬의 도구가 상대에게 새면 안 된다).

풀리면 {"t": "illusion", "who", "mon": 진짜 겉모습, "text": "조로아크의 일루전이 풀렸다!"} 가 나온다. 옛 앱은 모르는
일이라 글만 띄운다 (관장 · 실시간 화면은 모르는 일의 text 를 그대로 띄운다).
"""

# 겉모습으로 덧씌우는 것 (판 상태 포켓몬의 같은 이름 칸)
LOOK_KEYS = ("name", "species", "num", "level", "gender", "shiny", "tint", "mega", "types", "typeIds")

END_TEXT = "%s의 일루전이 풀렸다!"


def look(f, dex=None):
    """포켓몬(Fighter) f 의 겉모습 - 일루전이 이것으로 둔갑한다. 도구 · 특성은 싣지 않는다."""
    sp = f.species or {}
    mon = f.mon or {}
    types = list(f.orig_types()) if hasattr(f, "orig_types") else list(sp.get("types") or [])
    out = {"name": getattr(f, "real_name", None) or f.name, "species": mon.get("species"),
           "num": sp.get("num") or mon.get("num"), "level": f.level, "gender": mon.get("gender"),
           "shiny": bool(mon.get("shiny")),
           "tint": mon.get("tint") if mon.get("shiny") else None,
           "mega": bool(getattr(f, "mega", None)),
           "typeIds": types}
    if dex is not None:
        out["types"] = [dex.type_name(t) for t in types]
    return out


def start_order(n, active=0):
    """판을 시작할 때의 파티 순서 - 먼저 나온 자리가 맨 앞 (앞자리와 맞바꾼다)."""
    order = list(range(n))
    swap(order, order[0] if order else 0, active)
    return order


def order_of(slots, actives=()):
    """slots(자리 번호들)의 파티 순서 - 나와 있는 자리(actives, 앞자리부터)를 앞으로 (더블 · 두 사람이 한 편인 판)."""
    out = [int(s) for s in slots]
    for pos, slot in enumerate(a for a in actives if a is not None and a in out):
        swap(out, out[pos], slot)
    return out


def swap(order, old, new):
    """나와 있던 자리(old)를 들어오는 자리(new)가 바꾼다 - 둘이 순서에서 자리를 맞바꾼다."""
    if old == new or old not in order or new not in order:
        return order
    i, j = order.index(old), order.index(new)
    order[i], order[j] = order[j], order[i]
    return order


def fix_order(order, n, actives=()):
    """저장된 순서가 없거나 어긋났으면 (옛 판) 새로 만든다 - 나와 있는 자리(들)를 앞으로."""
    if isinstance(order, list) and sorted(order) == list(range(n)):
        return list(order)
    out = list(range(n))
    for pos, slot in enumerate(actives):
        if slot is not None and 0 <= slot < n and pos < n:
            swap(out, out[pos], slot)
    return out


def pick(team, order, slot):
    """slot 자리의 포켓몬이 둔갑할 자리 번호. 없으면 None.

    파티 순서의 끝에서 slot 의 순서 자리 바로 뒤까지 훑어, 처음 만나는 살아 있는 포켓몬 (쇼다운 illusion.onBeforeSwitchIn).
    """
    if slot not in order:
        return None
    pos = order.index(slot)
    for i in range(len(order) - 1, pos, -1):
        s = order[i]
        if 0 <= s < len(team) and team[s] is not None and team[s].alive():
            return s
    return None


def shown(mon):
    """화면에 세울 모습. 둔갑한 동안이면 겉모습(disguise)을 덧씌운 사본 (disguise 칸은 뗀다), 아니면 그대로.

    체력 · 상태이상 · 랭크 · 테라스탈은 진짜 그대로다. 여러 번 불러도 같다.
    """
    d = (mon or {}).get("disguise") if isinstance(mon, dict) else None
    if not isinstance(d, dict):
        return mon
    out = dict(mon)
    out.pop("disguise", None)
    for k in LOOK_KEYS:
        if k in d:
            out[k] = d[k]
    return out


def unmask(mon, real):
    """풀렸다: 화면에 서 있던 모습(mon)에 진짜 겉모습(real - illusion 일의 mon)을 다시 입힌다."""
    out = dict(mon or {})
    out.pop("disguise", None)
    for k in LOOK_KEYS:
        if k in (real or {}):
            out[k] = real[k]
    return out
