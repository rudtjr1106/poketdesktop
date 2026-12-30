# -*- coding: utf-8 -*-
"""WhiteSna 관장(시즌 7 개편)의 그림을 만든다.

    python tools/build_whitesna_art.py --kingambit 0983.gif --miraidon 1008.png [--sheet 미리보기.png]

재료: 지금 있는 whitesna-entry.png(등장 연출 56장) · whitesna-solo.png(서 있는 그림), 앱이 쓰는 대도각참 · 미라이돈 도트
(server/app/main.py 의 /api/sprite 가 주는 그 파일). 나오는 것 (server/data/trainer_sprites):

    whitesna-s7.png         관장 카드 - 대도각참과 함께
    whitesna-s7-scene.png   장면 연출의 재료 한 장 (client/poketdesktop/entry_scene.py)
    whitesna-s7-entry.png   옛 앱(장면 연출을 모르는 2.7.5 까지)이 트는 등장 연출 - 관장이 서는 자리에만

앱은 그림을 이름으로 남겨 두고 다시 받지 않으므로 옛 이름(whitesna · whitesna-entry)을 덮어쓰지 않는다.
끝에 찍히는 cells · foot · eyes · ball 이 tools/build_gyms.py 의 entryScene 값이다.
"""
import argparse
import json
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "server", "data", "trainer_sprites")
sys.path.insert(0, os.path.join(ROOT, "client"))
sys.path.insert(0, ROOT)

FOOT = (89.5, 190)                       # whitesna-entry 에서 발이 닿는 자리
BOX = (38, 4, 142, 196)                  # 장마다 이만큼 잘라 쓴다 (인물 + 불꽃)
IDLE = (14, 16, 18, 20)                  # 어둠을 두르고 서 있다
TOSS = (22, 24, 26, 28, 30, 33, 36, 38, 40, 41)      # 볼을 던졌다 받는다
GLOW = (42,)                             # 어둠을 떨치는 순간
EYES = ((84.5, 57.5), (92.5, 57.5))
BALL = (91, 109)


def frames(path):
    im = Image.open(path)
    out = []
    for i in range(im.n_frames):
        im.seek(i)
        out.append(im.convert("RGBA"))
    return out


def trimmed(path):
    im = Image.open(path)
    im.seek(0)
    im = im.convert("RGBA")
    return im.crop(im.getbbox())


def hard(im, h):
    """높이 h 로 줄이고 가장자리를 도트처럼 딱 끊는다."""
    im = im.resize((int(round(im.width * h / float(im.height))), h), Image.LANCZOS)
    im.putalpha(im.getchannel("A").point(lambda v: 255 if v > 110 else 0))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kingambit", required=True)
    ap.add_argument("--miraidon", required=True)
    a = ap.parse_args()
    fr = [f.crop(BOX) for f in frames(os.path.join(OUT, "whitesna-entry.png"))]
    king = trimmed(a.kingambit)
    king = king.resize((int(king.width * 1.25), int(king.height * 1.25)), Image.NEAREST)
    mira = hard(trimmed(a.miraidon), 172)

    # 재료 한 장
    groups = [("idle", [fr[i] for i in IDLE]), ("toss", [fr[i] for i in TOSS]), ("glow", [fr[i] for i in GLOW]),
              ("left", [king]), ("right", [mira])]
    cells, x, y, row, width = {}, 0, 0, 0, 1100
    spots = []
    for name, ims in groups:
        for im in ims:
            if x + im.width > width:
                x, y, row = 0, y + row, 0
            cells.setdefault(name, []).append([x, y, im.width, im.height])
            spots.append((im, (x, y)))
            x, row = x + im.width, max(row, im.height)
    sheet = Image.new("RGBA", (width, y + row), (0, 0, 0, 0))
    for im, at in spots:
        sheet.paste(im, at)
    sheet.save(os.path.join(OUT, "whitesna-s7-scene.png"), optimize=True)
    rel = lambda p: [p[0] - BOX[0], p[1] - BOX[1]]          # noqa: E731
    spec = {"cells": cells, "foot": rel(FOOT), "eyes": [rel(e) for e in EYES], "ball": rel(BALL)}

    # 카드: 대도각참(왼쪽 뒤) + 서 있는 관장. 옛 카드(드래펄트)와 같은 높이 150.
    solo = Image.open(os.path.join(OUT, "whitesna-solo.png")).convert("RGBA")
    pal = trimmed(a.kingambit)
    card = Image.new("RGBA", (pal.width + solo.width - 14, 150), (0, 0, 0, 0))
    card.alpha_composite(pal, (0, 150 - pal.height))
    card.alpha_composite(solo, (card.width - solo.width, 150 - solo.height))
    card.save(os.path.join(OUT, "whitesna-s7.png"), optimize=True)

    # 옛 앱용: 예전 연출 뒤에 대도각참의 그림자가 떠올랐다가 어둠과 함께 걷힌다. 인물 · 길이 · 발 자리는 예전 그대로.
    from poketdesktop.entry_scene import Stage
    dark, lit = Stage._shadow(king)
    old = frames(os.path.join(OUT, "whitesna-entry.png"))
    left = 62                                 # 왼쪽으로 넓힌 만큼 발 자리도 옮긴다
    out = []
    for i, f in enumerate(old):
        im = Image.new("RGBA", (f.width + left, f.height), (0, 0, 0, 0))
        k = 0 if i < 13 else min(1.0, (i - 12) / 6.0) if i < 42 else (1.0, 0.7, 0.35)[i - 42] if i < 45 else 0
        if k:
            pic = (lit if i >= 41 else dark).copy()
            pic.putalpha(pic.getchannel("A").point(lambda v, k=k: int(v * k)))
            im.alpha_composite(pic, (0, int(FOOT[1]) - pic.height + int(10 * (1 - k))))
        im.alpha_composite(f, (left, 0))
        out.append(im)
    path = os.path.join(OUT, "whitesna-s7-entry.png")
    out[0].save(path, save_all=True, append_images=out[1:], duration=55, loop=1, disposal=0, blend=0, optimize=True)
    got = frames(path)
    assert len(got) == len(old) and all(g.tobytes() == o.tobytes() for g, o in zip(got, out)), "장이 달라졌다"
    for n in ("whitesna-s7", "whitesna-s7-scene", "whitesna-s7-entry"):
        p = os.path.join(OUT, n + ".png")
        print("%-20s %s %dKB" % (n, Image.open(p).size, os.path.getsize(p) // 1024))
    print("entryFoot", [FOOT[0] + left, FOOT[1]])
    print(json.dumps(spec))


if __name__ == "__main__":
    main()
