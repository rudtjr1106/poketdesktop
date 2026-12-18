# -*- coding: utf-8 -*-
"""꾸미기 부위 좌표 기록을 만든다 -> client/poketdesktop/deco_anchors.json  (설계: design-notes/2026-12-09-deco-anchors.md)

tools/deco_anchors_fetch.py 가 받아 둔 전 종의 걷기 시트에서, 방향마다 첫 프레임의 부위를 앱과 **같은 코드**
(deco_place.measure)로 재고, 눈으로 보고 고친 값(tools/deco_anchor_fixes.json)을 덮어 쓴다.

    .venv/bin/python tools/deco_anchors_build.py                 # 전 종
    .venv/bin/python tools/deco_anchors_build.py --nums 25,133   # 그 종만 다시 재서 기록에 끼운다

손질 파일 꼴 (좌표는 그 방향 걷기 첫 프레임의 촘촘한 칸 = 원래 칸 x 2, deco_anchors_sheet.py --grid 로 읽는다):

    {"25": {"down": {"head_top": 12, "eyes": [[24, 30], [40, 30]]},    <- 힌트: 준 것에서 나머지 부위를 다시 잰다
            "right": {"hp": [43, 31], "hair": [20, 22]},               <- 부위 값을 바로 (PARTS 의 이름)
            "left": {"mirror": "right"},                               <- 그 방향을 다른 방향의 좌우 뒤집기로
            "note": "귀 사이로"}}

힌트 (deco_place.measure 의 hints): hp [x, y] 머리 점(입 · 주둥이 끝) · center [x, y] 몸 가운데 · head_top y 머리 꼭대기 줄
(관 · 리본이 여기에 얹힌다 - 귀 · 뿔 · 뒤에 겹친 몸은 빼고 머리통의 꼭대기) · eyes [[x, y] ...] (정면 둘 · 옆 하나, [] = 눈 없음)
· chest [x, y] 메달 고리 (끈은 여기에 맞춰 다시 잰다).
부위를 바로 주는 것: top(관 자리) · hair · hair2 · lens(안경 - 눈 · 코 기록도 따라간다) · nose · neck · tie · strap · feet · back.
한 방향을 적으면 그 방향의 손질은 적은 것이 전부다. 고친 뒤: --nums 로 다시 재고 deco_anchors_sheet.py 로 본다.

좌우가 그대로 뒤집힌 그림인 방향 쌍(왼쪽 = 오른쪽을 뒤집은 것)은 한쪽만 재고 뒤집어 적는다 - 두 쪽 장식이 꼭 대칭이 된다.
"""
import argparse
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "client"))
sys.path.insert(0, ROOT)
os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket_anchors_"))

from PIL import Image                                           # noqa: E402

from poketdesktop import deco_anchor as DA                      # noqa: E402
from poketdesktop import deco_place as DP                       # noqa: E402
from poketdesktop import pet_size                               # noqa: E402
from poketdesktop import sprites                                # noqa: E402

WALK = os.path.join(ROOT, "tools", "_cache", "walk")
FIXES = os.path.join(ROOT, "tools", "deco_anchor_fixes.json")
OUT = DA.default_path()
SIZE = {"targetHeight": 48, "minScale": 0.25, "maxScale": 2.0}      # 기본 설정 (config.DEFAULTS)
MIRROR = {"left": "right", "downleft": "downright", "upleft": "upright"}
SWAP = dict(list(MIRROR.items()) + [(v, k) for k, v in MIRROR.items()])


def folders(nums=None):
    """받아 둔 번호들 (이로치 폴더 0025s 는 뺀다) -> [(번호, 폴더)]."""
    out = []
    for d in sorted(os.listdir(WALK)):
        if d.isdigit() and (not nums or int(d) in nums):
            out.append((int(d), os.path.join(WALK, d)))
    return out


def read(folder, name="Walk"):
    """-> (meta, 시트 RGBA) 또는 (None, None)."""
    try:
        with open(os.path.join(folder, "%s.json" % name), encoding="utf-8") as f:
            meta = json.load(f)
        if not meta.get("ok"):
            return None, None
        return meta, Image.open(os.path.join(folder, "%s.png" % name)).convert("RGBA")
    except (OSError, ValueError):
        return None, None


def rows_of(meta, sheet):
    """시트의 줄들 -> [(방향 이름, 줄 번호, [칸 ...], 머리 점 목록, 몸 가운데 목록)] (줄 번호 차례)."""
    fw, fh = int(meta["frameW"]), int(meta["frameH"])
    n = max(1, min(len(meta.get("durations") or [1]), sheet.width // fw))
    out = []
    for face, r in sorted((meta.get("rowmap") or {}).items(), key=lambda t: t[1]):
        if (r + 1) * fh > sheet.height:
            continue
        cells = [sheet.crop((i * fw, r * fh, (i + 1) * fw, (r + 1) * fh)) for i in range(n)]
        heads = cents = None
        if meta.get("pts") and isinstance(meta.get("head"), list) and r < len(meta["head"]):
            heads = meta["head"][r]
            cents = meta["center"][r] if isinstance(meta.get("center"), list) and r < len(meta["center"]) else None
        out.append((face, r, cells, heads, cents))
    return out


_dex = {}


def dex():
    """번호 -> 도감 한 줄 (메가 · 폼 번호까지). pet_size 가 키를 본다."""
    if not _dex:
        with open(os.path.join(ROOT, "server", "data", "pokedex.json"), encoding="utf-8") as f:
            d = json.load(f)
        for m in d["species"] + d["forms"] + d["megas"]:
            _dex[int(m["num"])] = m
    return _dex


def walk(path, meta, num, deco=(), size=None):
    """앱이 바탕화면에 그리는 그대로의 걷기 (pet_size - 도감의 키까지 본 크기)."""
    return pet_size.walk(size or SIZE, path, meta, {"num": int(num)}, deco=deco, dex=dex())


def apx_of(scale):
    """그 배율로 그릴 때 장식 그림 한 칸 = 촘촘한 칸 몇 (deco_place.decorate 의 셈)."""
    k = max(1, int(round(scale / 2.0)))
    return k * float(DP.S) / scale


def mirror_parts(parts, fw):
    """좌우로 뒤집은 그림의 부위. 촘촘한 칸의 폭 = fw * S, 칸 x 는 W - 1 - x 로 간다."""
    W = fw * DP.S
    out = dict(parts)

    def mx(x):
        return W - 1 - x
    for k in DA.POINTS:
        if out.get(k):
            out[k] = [mx(out[k][0]), out[k][1]]
    for k in DA.BOXES:
        if out.get(k):
            l, t, r, b = out[k]
            out[k] = ([W - r, t, W - l, b] if k == "box" else [mx(r), t, mx(l), b])   # box 의 r 은 '다음 칸', head 는 칸 자체
    for k in DA.LISTS:
        if out.get(k):
            out[k] = sorted([[mx(p[0]), p[1]] for p in out[k]])
    if out.get("neck"):
        out["neck"] = [mx(out["neck"][0]), out["neck"][1], out["neck"][2]]
    return out


def tidy(v):
    """기록에 적을 값: 소수는 둘째 자리까지 (메달 고리 · 끈 끝만 소수가 나온다)."""
    if isinstance(v, float):
        return int(v) if v == int(v) else round(v, 2)
    if isinstance(v, (list, tuple)):
        return [tidy(x) for x in v]
    return v


HINTS = {"hp": "hp", "center": "center", "head_top": "top", "eyes": "eyes",
         "chest": "chest"}      # 손질 파일의 이름 -> measure 의 힌트


def measure_mon(meta, sheet, scale, fixes=None):
    """한 종 -> (기록 한 벌, 통계). scale = 바탕화면에 그리는 배율, fixes = 그 종의 손질."""
    fixes = dict((f, fx) for f, fx in (fixes or {}).items() if isinstance(fx, dict))
    rows = rows_of(meta, sheet)
    apx = apx_of(scale)
    fw, fh = int(meta["frameW"]), int(meta["frameH"])
    cells = dict((face, cs[0]) for face, _r, cs, _h, _c in rows)
    parts = {}
    stat = {"mirrored": 0, "eyes_guess": 0, "fixed": 0}
    for face, _r, cs, heads, cents in sorted(rows, key=lambda t: t[0] in MIRROR):      # 오른쪽부터 - 왼쪽 줄이 먼저인 시트(ow)도 거울로
        src = MIRROR.get(face)
        alone = face in fixes and src not in fixes       # 왼쪽만 손질했다 - 왼쪽을 재고, 아래에서 오른쪽을 그 거울로 적는다
        if src in parts and not alone and cs[0].tobytes() == cells[src].transpose(Image.FLIP_LEFT_RIGHT).tobytes():
            parts[face] = mirror_parts(parts[src], fw)
            stat["mirrored"] += 1
            continue
        fx = fixes.get(face) or {}
        hints = dict((HINTS[k], v) for k, v in fx.items() if k in HINTS)
        parts[face] = DP.measure(cs[0], heads[0] if heads and heads[0] else None,
                                 cents[0] if cents and cents[0] else None, face, apx, hints=hints or None)
        if fx.get("lens") and "eyes" not in fx:      # 안경만 고친 방향: 눈 · 코 기록도 그 자리로 (다른 부위는 안 움직인다)
            seen = DP.measure(cs[0], heads[0] if heads and heads[0] else None, cents[0] if cents and cents[0] else None,
                              face, apx, hints=dict(hints, eyes=fx["lens"]))
            for k in ("eyes", "eyes_ok", "nose"):
                parts[face][k] = seen[k]
        for k, v in fx.items():
            if k in DP.PARTS and k not in HINTS:
                parts[face][k] = v
        if fx.get("top") and "head_top" not in fx:   # 관 자리만 손으로 준 방향: 머리 꼭대기도 그 줄이다
            parts[face]["head"] = parts[face]["head"][:1] + [int(fx["top"][1])] + parts[face]["head"][2:]
        if fx:
            DP.settle_head(parts[face])              # 바꾼 눈 · 관에 입 · 머리 상자를 맞춘다 (자리는 안 바뀐다)
        if fx:
            stat["fixed"] += 1
    for face, fx in sorted(fixes.items()):
        if face in parts and fx.get("mirror") in parts:
            parts[face] = mirror_parts(parts[fx["mirror"]], fw)
    for face in MIRROR:            # 손질한 쪽이 있으면 그대로 뒤집힌 짝에도 (짝을 따로 손질하지 않았을 때)
        src = MIRROR[face]
        for a, b in ((face, src), (src, face)):
            if (a in parts and b in parts and b in fixes and a not in fixes
                    and cells[a].tobytes() == cells[b].transpose(Image.FLIP_LEFT_RIGHT).tobytes()):
                parts[a] = mirror_parts(parts[b], fw)
    dirs = {}
    for face, p in parts.items():
        if p.get("eyes") and not p.get("eyes_ok"):
            stat["eyes_guess"] += 1
        dirs[face] = [DA.alpha_crc(cells[face])] + tidy(DA.pack(p))
    rec = {"src": meta.get("src", "pmd"), "fw": fw, "fh": fh, "apx": round(apx, 3), "dirs": dirs}
    return rec, stat


def load_fixes(path=None):
    try:
        with open(path or FIXES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nums", default="")
    ap.add_argument("--fixes", default="", help="손질 파일 (기본 tools/deco_anchor_fixes.json)")
    ap.add_argument("--out", default="", help="기록을 쓸 곳 (기본 client/poketdesktop/deco_anchors.json)")
    a = ap.parse_args()
    global OUT
    OUT = a.out or OUT
    nums = set(int(x) for x in a.nums.split(",") if x)
    fixes = load_fixes(a.fixes or None)
    data = {"v": DA.VERSION, "parts": list(DP.PARTS), "mons": {}}
    if nums and os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
        if old.get("v") == DA.VERSION and old.get("parts") == list(DP.PARTS):
            data = old
    tot = {"mons": 0, "dirs": 0, "mirrored": 0, "eyes_guess": 0, "fixed": 0}
    t0 = time.time()
    for num, folder in folders(nums):
        meta, sheet = read(folder)
        if not meta:
            continue
        scale = walk(os.path.join(folder, "Walk.png"), meta, num).scale
        sprites.clear_cache()
        rec, stat = measure_mon(meta, sheet, scale, fixes.get(str(num)))
        data["mons"][str(num)] = rec
        tot["mons"] += 1
        tot["dirs"] += len(rec["dirs"])
        for k in stat:
            tot[k] += stat[k]
    data["mons"] = dict(sorted(data["mons"].items(), key=lambda t: int(t[0].rstrip("s")) * 2 + t[0].endswith("s")))
    tmp = OUT + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print("종 %d · 방향 %d (뒤집어 적음 %d) · 눈을 어림한 방향 %d · 손질한 방향 %d · 기록 %d종 %.0f KB  (%.0fs)" % (
        tot["mons"], tot["dirs"], tot["mirrored"], tot["eyes_guess"], tot["fixed"], len(data["mons"]),
        os.path.getsize(OUT) / 1024.0, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
