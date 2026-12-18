# -*- coding: utf-8 -*-
"""꾸미기 부위 좌표 검사 그림 (설계: design-notes/2026-12-09-deco-anchors.md). 창을 띄우지 않는다 - 그림 파일만 쓴다.

종마다 가로 = 방향(좌우가 그대로 뒤집힌 쪽은 뺀다), 세로 = 네 줄:
    1. 부위 점 (기록의 자리 - 아래 LEGEND 색)     2. 차림 A: 금관 · 리본 · 선글라스 · 금메달
    3. 차림 B: 화관 · 별 머리핀 · 하트 선글라스 · 나비넥타이        4. 차림 C: 꽃핀 · 진주 목걸이
**앱이 그리는 길 그대로**(sprites.load_walk - 기본 설정 크기)로 그려서 키운다.

    .venv/bin/python tools/deco_anchors_sheet.py --nums 25,6,143          # 그 종들 (한 장에 --per 종씩)
    .venv/bin/python tools/deco_anchors_sheet.py --all                    # 전 종 -> tools/_cache/deco_review/page_####.png
    .venv/bin/python tools/deco_anchors_sheet.py --grid 25:down           # 한 방향을 크게 + 촘촘한 칸 눈금 (좌표 읽기)
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import deco_anchors_build as B                                  # noqa: E402  (경로 · POKET_HOME 을 잡는다)
from PIL import Image, ImageDraw                                # noqa: E402

from poketdesktop import deco_anchor as DA                      # noqa: E402
from poketdesktop import deco_place as DP                       # noqa: E402
from poketdesktop import sprites                                # noqa: E402

OUT = os.path.join(ROOT, "tools", "_cache", "deco_review")
OUTFITS = (("A", ("crown_gold", "bow", "shades", "medal_gold")),
           ("B", ("flower_crown", "star_pin", "heart_shades", "bowtie")),
           ("C", ("flower", "pearls")))
BG, BG2, INK = (58, 62, 72), (74, 80, 92), (235, 235, 235)
LEGEND = (("top", (255, 230, 0)), ("hair", (255, 120, 200)), ("hair2", (200, 60, 255)), ("eyes", (0, 255, 255)),
          ("lens", (60, 120, 255)), ("nose", (255, 150, 0)), ("mouth", (255, 40, 40)), ("neck", (255, 255, 255)),
          ("tie", (60, 230, 90)), ("chest", (255, 200, 80)), ("strap", (160, 30, 60)), ("center", (150, 150, 150)),
          ("feet", (150, 90, 40)), ("back", (150, 80, 255)), ("hp", (0, 0, 0)))
KEY_DIR = dict((v, k) for k, v in sprites.DIR_KEY.items())
_names = {}


def name_of(num):
    if not _names:
        with open(os.path.join(ROOT, "server", "data", "pokedex.json"), encoding="utf-8") as f:
            d = json.load(f)
        for m in d["species"] + d["forms"] + d["megas"]:
            _names[int(m["num"])] = (m.get("en") or "") + ((" " + m["form"]) if m.get("form") else "")
    return _names.get(int(num), "")


def rgba(frame, key):
    """load_walk 의 한 칸(투명색으로 칠한 RGB) -> RGBA."""
    im = frame.convert("RGBA")
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y][:3] == tuple(key):
                px[x, y] = (0, 0, 0, 0)
    return im


def views(meta, sheet):
    """볼 방향들: 다른 쪽을 그대로 뒤집은 그림인 왼쪽 방향은 뺀다 (기록도 뒤집어 적었다)."""
    rows = B.rows_of(meta, sheet)
    cells = dict((f, cs[0]) for f, _r, cs, _h, _c in rows)
    out = []
    for face, _r, cs, _h, _c in rows:
        src = B.MIRROR.get(face)
        if src in cells and cs[0].tobytes() == cells[src].transpose(Image.FLIP_LEFT_RIGHT).tobytes():
            continue
        out.append(face)
    return out, cells


def dot(d, x, y, col, z):
    r = max(1, z // 2)
    d.rectangle((x - r - 1, y - r - 1, x + r + 1, y + r + 1), fill=(0, 0, 0))
    d.rectangle((x - r, y - r, x + r, y + r), fill=col)


def block(num, folder, th=None, zoom=3, dots=True):
    """한 종의 검사 그림 (RGB). dots=False 면 부위 점 줄 없이 차림 세 줄만."""
    meta, sheet = B.read(folder)
    path = os.path.join(folder, "Walk.png")
    faces, cells = views(meta, sheet)
    size = dict(B.SIZE, targetHeight=th) if th else B.SIZE
    plain = B.walk(path, meta, num, size=size)
    anims = ([plain] if dots else []) + [B.walk(path, meta, num, deco=o, size=size) for _n, o in OUTFITS]
    left = int(max(a.ax for a in anims)) + 3
    top = int(max(a.ay for a in anims)) + 3
    cw = left + int(max(a.w - a.ax for a in anims)) + 3
    ch = top + int(max(a.h - a.ay for a in anims)) + 3
    head_h = 14
    im = Image.new("RGB", (cw * zoom * len(faces), head_h + ch * zoom * len(anims)), BG)
    d = ImageDraw.Draw(im)
    fw, fh = int(meta["frameW"]), int(meta["frameH"])
    apx = (DA.load().get("mons") or {}).get(str(num), {}).get("apx")
    d.text((3, 1), "%04d %s  %s  scale %.2f  apx %s" % (num, name_of(num), meta.get("src"), plain.scale, apx), fill=INK)
    for j, a in enumerate(anims):
        for i, face in enumerate(faces):
            x0, y0 = i * cw * zoom, head_h + j * ch * zoom
            if (i + j) % 2:
                d.rectangle((x0, y0, x0 + cw * zoom - 1, y0 + ch * zoom - 1), fill=BG2)
            fr = rgba(a.frames[KEY_DIR[face]][0], a.key)
            fr = fr.resize((fr.width * zoom, fr.height * zoom), Image.NEAREST)
            im.paste(fr, (x0 + int(round((left - a.ax) * zoom)), y0 + int(round((top - a.ay) * zoom))), fr)
            if j == 0:
                d.text((x0 + 2, y0 + 1), face, fill=(170, 176, 190))
            if j == 0 and dots:
                parts = DA.lookup(num, face, cells[face])
                if not parts:
                    d.text((x0 + 2, y0 + 12), "NO RECORD", fill=(255, 80, 80))
                    continue

                def scr(p):
                    return (x0 + int(round(((p[0] + 0.5) / DP.S - fw / 2.0) * a.scale * zoom + left * zoom)),
                            y0 + int(round(((p[1] + 0.5) / DP.S - fh / 2.0) * a.scale * zoom + top * zoom)))
                hb = parts.get("head")
                if hb:
                    d.rectangle(scr((hb[0], hb[1])) + scr((hb[2], hb[3])), outline=(255, 255, 255))
                if parts.get("neck"):
                    nx, ny, half = parts["neck"]
                    d.line(scr((nx - half, ny)) + scr((nx + half, ny)), fill=(255, 255, 255))
                for k, col in LEGEND:
                    v = parts.get(k)
                    if not v:
                        continue
                    for p in (v if k in DA.LISTS else [v]):
                        dot(d, scr(p)[0], scr(p)[1], col, zoom)
                if parts.get("eyes") and not parts.get("eyes_ok"):
                    d.text((x0 + 2, y0 + ch * zoom - 11), "eyes?", fill=(255, 120, 120))
    return im


def legend(width):
    im = Image.new("RGB", (width, 14), (30, 32, 38))
    d = ImageDraw.Draw(im)
    x = 3
    for k, col in LEGEND:
        d.rectangle((x, 3, x + 7, 10), fill=col, outline=(0, 0, 0))
        d.text((x + 10, 1), k, fill=INK)
        x += 16 + 6 * len(k) + 6
    return im


def page(blocks):
    w = max(b.width for b in blocks)
    lg = legend(w)
    im = Image.new("RGB", (w, lg.height + sum(b.height for b in blocks)), BG)
    im.paste(lg, (0, 0))
    y = lg.height
    for b in blocks:
        im.paste(b, (0, y))
        y += b.height
    return im


def grid(num, face, z=8):
    """한 방향을 크게: 촘촘한 칸 하나 = z 픽셀, 10칸마다 눈금 숫자. 부위 점과 이름."""
    folder = os.path.join(B.WALK, "%04d" % num)
    meta, sheet = B.read(folder)
    cell = dict((f, cs[0]) for f, _r, cs, _h, _c in B.rows_of(meta, sheet))[face]
    bb = cell.getbbox() or (0, 0, cell.width, cell.height)
    l, t = max(0, bb[0] - 4), max(0, bb[1] - 6)
    r, b = min(cell.width, bb[2] + 4), min(cell.height, bb[3] + 3)
    crop = cell.crop((l, t, r, b))
    W, H = (r - l) * DP.S, (b - t) * DP.S
    m = 26
    im = Image.new("RGB", (m + W * z + 4, m + H * z + 4), (40, 42, 50))
    big = crop.resize((W * z, H * z), Image.NEAREST)
    bgp = Image.new("RGB", big.size, (96, 100, 112))
    bgp.paste(big, (0, 0), big)
    im.paste(bgp, (m, m))
    d = ImageDraw.Draw(im)
    for fx in range(l * DP.S, r * DP.S + 1):
        x = m + (fx - l * DP.S) * z
        if fx % 10 == 0:
            d.line((x, m - 6, x, m + H * z), fill=(255, 255, 255))
            d.text((x - 6, 2), str(fx), fill=INK)
        elif fx % 2 == 0:
            d.line((x, m, x, m + H * z), fill=(70, 74, 86))
    for fy in range(t * DP.S, b * DP.S + 1):
        y = m + (fy - t * DP.S) * z
        if fy % 10 == 0:
            d.line((m - 6, y, m + W * z, y), fill=(255, 255, 255))
            d.text((1, y - 5), str(fy), fill=INK)
        elif fy % 2 == 0:
            d.line((m, y, m + W * z, y), fill=(70, 74, 86))
    parts = DA.lookup(num, face, cell) or {}
    for k, col in LEGEND:
        v = parts.get(k)
        if not v:
            continue
        for p in (v if k in DA.LISTS else [v]):
            x = m + int((p[0] - l * DP.S + 0.5) * z)
            y = m + int((p[1] - t * DP.S + 0.5) * z)
            d.rectangle((x - 3, y - 3, x + 3, y + 3), fill=col, outline=(0, 0, 0))
            d.text((x + 5, y - 5), k, fill=col)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nums", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--th", type=int, default=0, help="설정의 포켓몬 크기 (0 = 기본 48)")
    ap.add_argument("--zoom", type=int, default=3)
    ap.add_argument("--per", type=int, default=3)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--name", default="page")
    ap.add_argument("--grid", default="")
    ap.add_argument("--record", default="", help="이 기록으로 그린다 (기본 = 앱이 읽는 기록)")
    ap.add_argument("--no-dots", action="store_true", help="부위 점 줄 없이 차림 세 줄만")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.record:
        DA.load(a.record, force=True)
    if a.grid:
        for g in a.grid.split(","):
            num, face = g.split(":")
            p = os.path.join(a.out, "grid_%04d_%s.png" % (int(num), face))
            grid(int(num), face).save(p)
            print(p)
        return 0
    nums = [int(x) for x in a.nums.split(",") if x]
    todo = B.folders(set(nums) if nums else None)
    if nums:
        order = dict((n, i) for i, n in enumerate(nums))
        todo.sort(key=lambda t: order.get(t[0], 0))
    index = {}
    for i in range(0, len(todo), a.per):
        chunk = todo[i:i + a.per]
        im = page([block(n, f, a.th, a.zoom, dots=not a.no_dots) for n, f in chunk])
        fn = "%s_%04d.png" % (a.name, i // a.per + 1)
        im.save(os.path.join(a.out, fn))
        index[fn] = [n for n, _f in chunk]
        if not a.all:
            print(os.path.join(a.out, fn), im.size)
    with open(os.path.join(a.out, "%s_index.json" % a.name), "w", encoding="utf-8") as f:
        json.dump(index, f)
    print("%d장 (%d종) -> %s" % (len(index), len(todo), a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
