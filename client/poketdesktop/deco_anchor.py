# -*- coding: utf-8 -*-
"""꾸미기 부위 좌표 기록을 읽는다 (12/09). 설계: design-notes/2026-12-09-deco-anchors.md

걷는 도트가 있는 모든 종 · 폼 · 메가의 방향마다 머리 꼭대기 · 눈 · 코 · 입 · 목 · 몸통 · 발 · 등 자리를 적어 둔 파일
(`deco_anchors.json`, 이 폴더)이 있다. 도구(tools/deco_anchors_build.py)가 전 종의 걷기 첫 프레임을
`deco_place.measure` 로 재고, 눈으로 보고 고친 값(tools/deco_anchor_fixes.json)을 덮어 만든다. **손으로 안 고친다.**

    {"v": 1, "parts": [deco_place.PARTS 차례], "mons": {"25": {"src": "pmd", "fw": 32, "fh": 40, "apx": 1.29,
        "dirs": {"down": [crc, 부위 값 ...], "downright": [...], ...}}}}

  · 열쇠 = 도감 번호 (폼 · 메가는 10001~). 이로치 · 색 바꾼 도트는 모양이 같아서 같은 번호를 본다 - 이로치 시트의 모양이
    다른 종만 "25s" 로 따로 적는다.
  · 좌표는 그 방향 **걷기 첫 프레임의 촘촘한 칸** (원래 칸 x 2).
  · crc = 그 칸의 '칠한 곳' 그림의 crc32. 앱이 받은 시트의 그 칸과 같을 때만 기록을 쓴다 - 저쪽(SpriteCollab)이 도트를
    고쳤거나 서버가 예전 시트를 갖고 있으면 지금처럼 그림에서 잰다 (measure).

기록이 없거나 · 안 맞거나 · 파일이 깨졌으면 None 을 준다. **여기서 예외가 나가면 안 된다** - 장식 때문에 걷기가 멈춘다.
"""
import json
import os
import re
import zlib

from . import deco_place as DP

VERSION = 1
FILE = "deco_anchors.json"
POINTS = ("top", "hair", "hair2", "nose", "mouth", "hp", "tie", "chest", "center", "feet", "back")
BOXES = ("box", "head")
LISTS = ("eyes", "lens", "strap")
_data = None
_path = None


def default_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), FILE)


def _log(msg):
    try:
        from . import config
        config.log(msg)
    except Exception:                                   # noqa: BLE001
        pass


def load(path=None, force=False):
    """기록을 한 번 읽어 둔다 -> {"mons": {...}} 또는 {} (없음 · 깨짐 · 부위 차례가 앱과 다름)."""
    global _data, _path
    if _data is not None and not force and (path is None or path == _path):
        return _data
    _path = path or default_path()
    data = {}
    try:
        with open(_path, encoding="utf-8") as f:
            got = json.load(f)
        if (isinstance(got, dict) and got.get("v") == VERSION and list(got.get("parts") or ()) == list(DP.PARTS)
                and isinstance(got.get("mons"), dict)):
            data = got
        else:
            _log("꾸미기 부위 기록이 이 앱과 맞지 않습니다 - 그림에서 잽니다")
    except (OSError, ValueError, TypeError) as e:
        _log("꾸미기 부위 기록을 읽지 못했습니다: %s" % e)
    _data = data
    return _data


def alpha_crc(cell):
    """칸의 '칠한 곳' 서명. 색은 안 본다 (이로치 · 색 바꾼 도트도 같은 값)."""
    a = cell.split()[3].point(lambda v: 255 if v >= 128 else 0)
    return zlib.crc32(a.tobytes()) & 0xffffffff


def num_of(sheet_path):
    """시트 경로의 폴더 이름에서 (도감 번호, 이로치인가). walk_cache 가 정한 꼴: 0025 · 0025s · 0530s-h270 · 10038."""
    m = re.match(r"(\d+)(s?)", os.path.basename(os.path.dirname(sheet_path or "")))
    return (int(m.group(1)), bool(m.group(2))) if m else (None, False)


def pack(parts):
    return [parts.get(k) for k in DP.PARTS]


def unpack(row):
    return dict(zip(DP.PARTS, row))


def shift(parts, dx, dy):
    """부위를 (dx, dy) 만큼 옮긴 새 dict (걷기 기록을 다른 동작에 옮겨 쓸 때)."""
    out = dict(parts)
    for k in POINTS:
        if out.get(k):
            out[k] = [out[k][0] + dx, out[k][1] + dy]
    for k in BOXES:
        if out.get(k):
            l, t, r, b = out[k]
            out[k] = [l + dx, t + dy, r + dx, b + dy]
    for k in LISTS:
        if out.get(k):
            out[k] = [[p[0] + dx, p[1] + dy] for p in out[k]]
    if out.get("neck"):
        out["neck"] = [out["neck"][0] + dx, out["neck"][1] + dy, out["neck"][2]]
    return out


def lookup(num, face, cell, shiny=False):
    """그 번호 · 방향의 부위 기록. cell = 그 방향 걷기 첫 프레임 (원래 칸) - 기록 때의 그림과 같아야 쓴다."""
    if not num:
        return None
    mons = load().get("mons") or {}
    for key in ((("%ds" % num),) if shiny else ()) + ("%d" % num,):
        m = mons.get(key)
        if not isinstance(m, dict) or (m.get("fw"), m.get("fh")) != cell.size:
            continue
        dirs = m.get("dirs")
        row = dirs.get(face) if isinstance(dirs, dict) else None
        if isinstance(row, list) and len(row) == len(DP.PARTS) + 1 and row[0] == alpha_crc(cell):
            parts = unpack(row[1:])
            if not usable(parts):
                _log("꾸미기 부위 기록이 깨졌습니다 (%s %s) - 그림에서 잽니다" % (key, face))
                return None
            parts["apx"] = m.get("apx")               # 이 자리를 맞춘 장식 크기 - 더 작은 펫은 다시 맞춘다 (deco_place.refit)
            return parts
    return None


def usable(parts):
    """놓는 데 꼭 있어야 하는 부위가 숫자로 있나 - 깨진 기록 때문에 장식이 통째로 사라지지 않게."""
    def nums(v, n):
        return isinstance(v, list) and len(v) == n and all(isinstance(x, (int, float)) for x in v)
    return (all(nums(parts.get(k), 4) for k in BOXES) and all(nums(parts.get(k), 2) for k in ("mouth", "center", "top"))
            and all(parts.get(k) is None or nums(parts[k], 2) for k in POINTS)
            and all(parts.get(k) is None or (isinstance(parts[k], list) and all(nums(q, 2) for q in parts[k])) for k in LISTS)
            and (parts.get("neck") is None or nums(parts["neck"], 3)))


SAME = 0.8                  # 머리 상자에서 걷기 첫 프레임과 색까지 같은 칸의 몫이 이만큼 넘으면 같은 머리다
STAND = ("Idle", "Hop")     # 걷기와 같은 쪽을 보고 서 있는 동작 - 머리 점이 있으면 조금 다시 그렸어도 따른다 (표본 20종:
STAND_SAME = 0.35           #   겹침 0.9 위가 76%, 나머지는 0.4~0.8 - 숨 쉬는 몸 · 든 팔이 상자에 걸린 것. 누운 동작은 0.6 아래)
NEAR = 2                    # 머리 점이 동작마다 한두 칸 달리 찍혀 있다 - 이만큼 둘레에서 가장 잘 겹치는 자리를 찾는다
PMD_ROWS = ("down", "downright", "right", "upright", "up", "upleft", "left", "downleft")     # rowmap 이 없는 8줄 시트
_walks = {}                 # 걷기 시트 경로 -> (고친 때, {방향: 첫 프레임 칸})


def _walk_cells(folder):
    """그 폴더의 걷기 시트에서 방향마다 첫 프레임 (원래 칸). 없으면 {}."""
    png, js = os.path.join(folder, "Walk.png"), os.path.join(folder, "Walk.json")
    try:
        mt = os.path.getmtime(png)
    except OSError:
        return {}
    hit = _walks.get(png)
    if hit and hit[0] == mt:
        return hit[1]
    cells = {}
    try:
        from PIL import Image
        with open(js, encoding="utf-8") as f:
            meta = json.load(f)
        fw, fh = int(meta["frameW"]), int(meta["frameH"])
        im = Image.open(png).convert("RGBA")
        rowmap = meta.get("rowmap") or dict((f, i) for i, f in enumerate(PMD_ROWS))
        for face, r in rowmap.items():
            if fw <= im.width and (r + 1) * fh <= im.height:
                cells[face] = im.crop((0, r * fh, fw, (r + 1) * fh))
    except (OSError, ValueError, KeyError, TypeError):
        cells = {}
    if len(_walks) > 8:
        _walks.clear()
    _walks[png] = (mt, cells)
    return cells


def _overlap(walk, cell, box, dx, dy):
    """걷기 칸의 머리 상자와, (dx, dy) 옮긴 이 칸의 같은 자리에서 색까지 같은 칸의 몫 (둘 다 빈 칸은 안 센다)."""
    wp, cp = walk.load(), cell.load()
    n = same = 0
    for y in range(max(0, box[1]), min(walk.height, box[3])):
        for x in range(max(0, box[0]), min(walk.width, box[2])):
            p = wp[x, y]
            X, Y = x + dx, y + dy
            q = cp[X, Y] if (0 <= X < cell.width and 0 <= Y < cell.height) else (0, 0, 0, 0)
            if not p[3] and not q[3]:
                continue
            n += 1
            if p[3] and q[3] and p[:3] == q[:3]:
                same += 1
    return same / float(n) if n else 0.0


def follow(parts, walk, cell, hp=None, need=SAME):
    """걷기 기록(parts, 걷기 첫 프레임 walk)을 다른 동작의 첫 프레임(cell)에 옮겨 맞춘다 -> 부위 또는 None.

    hp = 그 동작의 머리 점 (원래 칸, 없으면 걷기와 같은 자리에서 찾는다). 머리 상자가 걷기와 **같은 그림**일 때만
    따른다 (겹침 need 위) - 눕거나 고개를 돌린 동작은 None 을 돌려 그 그림에서 재게 한다."""
    if not parts or walk is None or not parts.get("head"):
        return None
    l, t, r, b = parts["head"]
    box = (l // DP.S - 1, t // DP.S - 1, r // DP.S + 2, b // DP.S + 2)
    dx = dy = 0
    if hp and parts.get("hp"):
        dx, dy = int(hp[0]) - parts["hp"][0] // DP.S, int(hp[1]) - parts["hp"][1] // DP.S
    best, at = -1.0, (dx, dy)
    for oy in range(-NEAR, NEAR + 1):
        for ox in range(-NEAR, NEAR + 1):
            f = _overlap(walk, cell, box, dx + ox, dy + oy)
            if f > best or (f == best and abs(ox) + abs(oy) < abs(at[0] - dx) + abs(at[1] - dy)):
                best, at = f, (dx + ox, dy + oy)
    if best < need:
        return None
    return shift(parts, at[0] * DP.S, at[1] * DP.S)


def for_anim(sheet_path, meta, name, cut, faces):
    """sprites._decorate 가 부른다 -> {방향: 부위}. 없는 방향은 deco_place 가 그림에서 잰다.

    걷기는 기록 그대로. 다른 동작(Idle · Hop · Sleep ...)은 같은 폴더의 걷기 시트와 머리를 견줘, 같은 머리면 걷기 기록을
    머리가 옮겨진 만큼 옮겨 쓴다 (follow) - 손으로 고친 자리가 서 있을 때도 그대로 간다."""
    num, shiny = num_of(sheet_path)
    if not num or not (load().get("mons") or {}):
        return {}
    out, seen = {}, {}
    walk = heads = rowmap = None
    if name != "Walk":
        walk = _walk_cells(os.path.dirname(sheet_path))
        if not walk:
            return {}
        heads = meta.get("head") if meta.get("pts") and isinstance(meta.get("head"), list) else None
        rowmap = meta.get("rowmap") or dict((f, i) for i, f in enumerate(PMD_ROWS))
    for d, cells in cut.items():
        if not cells:
            continue
        face = faces[d]
        if face not in seen:
            if name == "Walk":
                seen[face] = lookup(num, face, cells[0], shiny)
            else:
                w = walk.get(face)
                parts = lookup(num, face, w, shiny) if w is not None else None
                r = rowmap.get(face)
                hp = heads[r][0] if (heads and r is not None and r < len(heads) and heads[r]) else None
                seen[face] = follow(parts, w, cells[0], hp, STAND_SAME if (name in STAND and hp) else SAME)
        if seen[face]:
            out[d] = seen[face]
    return out
