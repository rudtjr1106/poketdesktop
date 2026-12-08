# -*- coding: utf-8 -*-
"""바탕화면 포켓몬 크기 - 도감의 키를 반영한다 (2.6.4, 게시판 #1144).

    python client/test_pet_size.py

  1. 키 배율: 피카츄 0.76 · 푸크린 1 · 삼삼드래 1.19 · 밀로틱 1.73 · 고래왕 1.8(상한) · 약어리 0.7(하한).
     보이는 모습(메가 · 폼)의 키를 본다. 도감이 없거나 키를 모르면 1.
  2. 걷기 시트를 **몸 한 장의 높이**에 맞춘다 (body=True) - 위아래로 오르내리는 종도 몸이 작아지지 않는다.
     body=False(예전)는 장을 다 겹친 높이에 맞춘다.
  3. 바탕화면 도트(overlay.build_walk) · 숨바꼭질(hide.load_look)이 같은 규칙으로 만든다 - 같은 시트라도 키가 큰
     종이 그만큼 크다.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket-pet-size-"))

from PIL import Image                                       # noqa: E402

from common import pokelogic as P                           # noqa: E402
from poketdesktop import pet_size, sprites                  # noqa: E402

OK = FAIL = 0
DEX_PATH = os.path.join(HERE, "..", "server", "data", "pokedex.json")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def near(a, b, tol=0.015):
    return abs(a - b) <= tol


def bob_sheet(tmp, body=20, rise=20, fw=40, fh=60, n=4):
    """몸 높이 body 인 네모가 장마다 0 ~ rise 만큼 오르내리는 8방향 걷기 시트 (겹친 높이 = body + rise)."""
    img = Image.new("RGBA", (fw * n, fh * 8), (0, 0, 0, 0))
    for row in range(8):
        for i in range(n):
            top = 5 + (rise * i) // (n - 1)
            for y in range(top, top + body):
                for x in range(i * fw + 10, i * fw + 30):
                    img.putpixel((x, row * fh + y), (200, 80, 60, 255))
    path = os.path.join(tmp, "Walk.png")
    img.save(path)
    meta = {"frameW": fw, "frameH": fh, "durations": [8] * n, "rows": 8}
    return path, meta


def mult_checks(dex):
    print("\n=== 키 배율")
    want = {25: 0.76, 40: 1.00, 635: 1.19, 350: 1.73, 321: 1.80, 746: 0.70, 6: 1.17}
    for num, m in sorted(want.items()):
        got = pet_size.mult({"num": num}, dex)
        chk("%s (%.1fm) -> %.2f" % (dex.get(num)["kr"], dex.get(num)["height"], m), near(got, m), round(got, 3))
    chk("삼삼드래가 푸크린보다 크다", pet_size.mult({"num": 635}, dex) > pet_size.mult({"num": 40}, dex) * 1.15)
    mega = next((m for m in dex.megas if m.get("height") and dex.get(m.get("megaOf") or "") and
                 abs(m["height"] - (dex.get(m["megaOf"]) or {}).get("height", 0)) > 0.5), None)
    if mega:
        base = dex.get(mega["megaOf"])
        a = pet_size.mult({"num": base["num"], "lookNum": mega["num"]}, dex)
        b = pet_size.mult({"num": base["num"]}, dex)
        chk("메가 모습(lookNum)은 메가의 키 (%s %.1fm / %s %.1fm)" % (mega["kr"], mega["height"], base["kr"], base["height"]),
            near(a, max(0.7, min(1.8, mega["height"] ** 0.3))) and a != b, (a, b))
    chk("도감이 없으면 1", pet_size.mult({"num": 350}, None) == 1.0 or pet_size._dex is not None)
    chk("모르는 번호면 1", pet_size.mult({"num": 99999}, dex) == 1.0)
    chk("빈 포켓몬이면 1", pet_size.mult({}, dex) == 1.0)
    s = {"targetHeight": 50}
    chk("몸 높이 = 설정 x 배율 (밀로틱 50 x 1.729 -> 86)", pet_size.target(s, {"num": 350}, dex) == 86,
        pet_size.target(s, {"num": 350}, dex))


def body_checks(tmp):
    print("\n=== 몸 한 장의 높이에 맞춘다")
    path, meta = bob_sheet(tmp)                 # 몸 20 · 겹친 높이 40
    old = sprites.load_walk(path, meta, 40, 0.25, 5.0)
    new = sprites.load_walk(path, meta, 40, 0.25, 5.0, body=True)
    chk("예전(겹친 높이 40 에 맞춤): 배율 1", near(old.scale, 1.0, 0.01), old.scale)
    chk("이제(몸 20 에 맞춤): 배율 2", near(new.scale, 2.0, 0.01), new.scale)
    chk("  캐시가 섞이지 않는다", old is not new)
    again = sprites.load_walk(path, meta, 40, 0.25, 5.0, scale=new.scale, name="Idle")
    chk("다른 동작은 걷기의 배율을 물려받는다 (body 와 상관없이)", near(again.scale, new.scale, 0.001), again.scale)


def overlay_checks(tmp, dex):
    print("\n=== 바탕화면 도트 · 숨바꼭질이 같은 규칙")
    from poketdesktop import overlay as O, hide
    path, meta = bob_sheet(tmp, body=20, rise=4)
    s = {"targetHeight": 48, "minScale": 0.25, "maxScale": 2.0}
    pet_size.set_dex(dex)
    try:
        pika = O.build_walk(s, path, meta, {"num": 25})
        milo = O.build_walk(s, path, meta, {"num": 350})
        ratio = milo.scale / pika.scale
        chk("같은 시트라도 밀로틱이 피카츄보다 키 배율만큼 크다 (%.2f)" % ratio,
            near(ratio, pet_size.target(s, {"num": 350}) / float(pet_size.target(s, {"num": 25})), 0.01), ratio)
        chk("  밀로틱 몸 높이 = 48 x 1.73 = 83", near(milo.scale * 20, 83, 1.0), milo.scale * 20)

        class Ov(object):
            settings = s
        look = hide.load_look(Ov(), 350, walk=(path, meta))
        chk("숨바꼭질의 모습도 같은 크기", look is not None and abs(look.height - round(milo.scale * 20)) <= 2,
            getattr(look, "size", None))
    finally:
        pet_size.set_dex(None)
    plain = O.build_walk(s, path, meta, {"num": 350})
    chk("도감을 아직 못 받았으면 설정 크기 그대로 (몸 48)", near(plain.scale * 20, 48, 1.0), plain.scale * 20)


def main():
    with open(DEX_PATH, encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    tmp = tempfile.mkdtemp(prefix="poket-pet-size-sheet-")
    mult_checks(dex)
    body_checks(tmp)
    overlay_checks(tmp, dex)
    print("\n합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
