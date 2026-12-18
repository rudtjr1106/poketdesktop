# -*- coding: utf-8 -*-
"""꾸미기 부위 좌표 기록 (12/09 - deco_anchor): 기록 읽기 · 서명 · 번호 읽기 · 기록대로 놓기 · 기록이 없을 때.

실제 걷는 도트는 저장소에 없어서 test_deco_place 의 가짜 도트로 본다. 창을 띄우지 않는다 (그림만).

    python test_deco_anchor.py
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="poket_decoanchor_")
os.environ.setdefault("POKET_HOME", TMP)

from PIL import Image                                           # noqa: E402

from poketdesktop import config                                # noqa: E402
from poketdesktop import deco_anchor as A                       # noqa: E402
from poketdesktop import deco_place as P                        # noqa: E402
from poketdesktop import pet_size                              # noqa: E402
from poketdesktop import sprites                                # noqa: E402
import test_deco_place as T                                     # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import deco_anchors_build as B                                  # noqa: E402  (기록을 만드는 도구)

OK = FAIL = 0
FACES = ("down", "downright", "right", "upright", "up", "upleft", "left", "downleft")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def cell_of(face):
    return T.mon("down" if face.startswith("down") else ("up" if face.startswith("up") else face))


def sheet(folder, frames=2):
    """8줄 x frames 칸 걷기 시트를 <TMP>/<folder>/Walk.png 로 -> (경로, meta)."""
    d = os.path.join(TMP, folder)
    os.makedirs(d, exist_ok=True)
    im = Image.new("RGBA", (32 * frames, 32 * 8), (0, 0, 0, 0))
    for r, face in enumerate(FACES):
        for i in range(frames):
            im.paste(cell_of(face), (32 * i, 32 * r))
    path = os.path.join(d, "Walk.png")
    im.save(path)
    meta = {"ok": True, "frameW": 32, "frameH": 32, "durations": [8] * frames, "frames": frames, "rows": 8,
            "rowmap": dict((f, r) for r, f in enumerate(FACES)), "src": "pmd", "anim": "Walk", "pts": 1,
            "head": [[[16, 20]] * frames] * 8, "center": [[[16, 18]] * frames] * 8}
    with open(os.path.join(d, "Walk.json"), "w", encoding="utf-8") as f:      # 앱의 캐시처럼 시트 곁에 (다른 동작이 읽는다)
        json.dump(meta, f)
    return path, meta


def record(move=None, key="25", crc_off=0, only=None):
    """가짜 도트의 부위를 (화면에 그릴 크기 APX 로) 재서 기록 한 벌을 만든다. move = {부위: (dx, dy)} 만큼 옮겨 적는다."""
    dirs = {}
    for face in FACES:
        if only and face not in only:
            continue
        c = cell_of(face)
        parts = P.measure(c, (16, 20), (16, 18), face, APX)
        for k, (dx, dy) in (move or {}).items():
            if parts.get(k):
                parts[k] = [parts[k][0] + dx, parts[k][1] + dy] + list(parts[k][2:])
        dirs[face] = [A.alpha_crc(c) + crc_off] + A.pack(parts)
    return {"v": A.VERSION, "parts": list(P.PARTS), "mons": {key: {"src": "pmd", "fw": 32, "fh": 32, "dirs": dirs}}}


_P0, _M0 = sheet("0000")
APX = 2.0 / sprites.load_walk(_P0, _M0, 64, 0.25, 2.5).scale       # 시험의 크기(64)로 그릴 때 장식 한 칸 = 촘촘한 칸 몇


def use(data):
    p = os.path.join(TMP, "rec_%d.json" % (OK + FAIL))
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f)
    A.load(p, force=True)
    sprites._cache.clear()
    return p


def crown_box(anim, d=sprites.DOWN):
    """금관의 금빛(위 테두리 줄)이 처음 나오는 화면 자리 - 관이 어디 얹혔나."""
    im = anim.frames[d][0].convert("RGBA")
    px = im.load()
    gold = (112, 62, 14)
    pts = [(x, y) for y in range(im.height) for x in range(im.width) if px[x, y][:3] == gold]
    return (min(p[0] for p in pts) - anim.ax, min(p[1] for p in pts) - anim.ay) if pts else None


def t_번호_읽기():
    chk("0025/Walk.png -> 25", A.num_of("/x/walk/0025/Walk.png") == (25, False))
    chk("이로치 · 색 바꾼 폴더도 같은 번호 (0530s-h270)", A.num_of("/x/walk/0530s-h270/Idle.png") == (530, True)
        and A.num_of("/x/walk/0006-h225/Walk.png") == (6, False))
    chk("폼 · 메가 (10038)", A.num_of("/x/walk/10038/Walk.png") == (10038, False))
    chk("숫자 없는 폴더 = 모름", A.num_of("/x/walk/abc/Walk.png") == (None, False) and A.num_of("") == (None, False))


def t_담기():
    parts = P.measure(T.mon("down"), (16, 20), (16, 18), "down")
    row = A.pack(parts)
    chk("PARTS 차례의 목록으로 담고 그대로 꺼낸다", len(row) == len(P.PARTS) and A.unpack(row) == parts)
    chk("JSON 을 거쳐도 같다", A.unpack(json.loads(json.dumps(row))) == parts)
    moved = A.shift(parts, 4, -6)
    chk("shift: 점 · 상자 · 눈 · 목 · 끈을 다 옮긴다 (반폭 · 찾았나는 그대로)",
        moved["top"] == [parts["top"][0] + 4, parts["top"][1] - 6]
        and moved["eyes"][1] == [parts["eyes"][1][0] + 4, parts["eyes"][1][1] - 6]
        and moved["box"] == [parts["box"][0] + 4, parts["box"][1] - 6, parts["box"][2] + 4, parts["box"][3] - 6]
        and moved["neck"] == [parts["neck"][0] + 4, parts["neck"][1] - 6, parts["neck"][2]]
        and moved["strap"][0] == [parts["strap"][0][0] + 4, parts["strap"][0][1] - 6]
        and moved["eyes_ok"] is parts["eyes_ok"] and parts["top"] != moved["top"], moved)


def t_기록이_없을_때():
    use(record())
    c = cell_of("down")
    chk("없는 번호 -> None", A.lookup(99999, "down", c) is None)
    got = A.lookup(25, "down", c)
    chk("있는 번호 · 맞는 그림 -> 부위", dict((k, got[k]) for k in P.PARTS) == P.measure(c, (16, 20), (16, 18), "down", APX), got)
    chk("  그 자리를 맞춘 장식 크기도 함께 준다", "apx" in got, sorted(got))
    path, meta = sheet("9999")
    anim = sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",))
    chk("기록에 없는 도트도 관을 쓴다 (그림에서 잰다)", crown_box(anim) is not None)


def t_서명이_다르면():
    use(record(crc_off=1))
    chk("그림이 기록과 다르면(crc) 안 쓴다", A.lookup(25, "down", cell_of("down")) is None)
    use(record())
    big = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    big.paste(cell_of("down"), (0, 0))
    chk("칸 크기가 다르면 안 쓴다", A.lookup(25, "down", big) is None)
    use(record(only=("down",)))
    chk("기록에 없는 방향 -> None", A.lookup(25, "right", cell_of("right")) is None)


def t_깨진_파일():
    p = os.path.join(TMP, "broken.json")
    with open(p, "w") as f:
        f.write("{이건 json 이 아니다")
    chk("깨진 파일 -> 빈 기록, 예외 없음", A.load(p, force=True) == {} and A.lookup(25, "down", cell_of("down")) is None)
    chk("없는 파일 -> 빈 기록", A.load(os.path.join(TMP, "nope.json"), force=True) == {})
    old = record()
    old["parts"] = list(P.PARTS)[1:]
    use(old)
    chk("부위 차례가 앱과 다른 기록(옛 판)은 안 쓴다", A.lookup(25, "down", cell_of("down")) is None)
    path, meta = sheet("0025")
    sprites._cache.clear()
    anim = sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",))
    chk("그래도 걷는다 · 관도 쓴다", crown_box(anim) is not None)


def t_기록대로_놓는다():
    path, meta = sheet("0025")
    use(record())
    base = crown_box(sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",)))
    use(record(move={"top": (10, -6)}))                # 촘촘한 칸 - 배율 2 에서 화면 10 · 6 픽셀
    anim = sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",))
    got = crown_box(anim)
    chk("배율 2 로 그린다 (가짜 도트 키 26 -> 64 는 2.46, 위 2.5 아래)", 1.9 < anim.scale <= 2.5, anim.scale)
    chk("기록의 관 자리를 옮기면 화면의 관이 그만큼 옮겨진다",
        base and got and abs((got[0] - base[0]) - 10 * anim.scale / 2.0) <= 1.5
        and abs((got[1] - base[1]) + 6 * anim.scale / 2.0) <= 1.5, (base, got, anim.scale))
    right = crown_box(sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",)), sprites.RIGHT)
    chk("다른 방향도 제 기록대로", right is not None)
    spath, smeta = sheet("0025s-h090")
    shiny = crown_box(sprites.load_walk(spath, smeta, 64, 0.25, 2.5, deco=("crown_gold",)))
    chk("이로치 · 색 바꾼 폴더(0025s-h090)도 같은 번호의 기록을 쓴다", shiny == got, (shiny, got))
    use(record(move={"top": (10, -6)}, key="25s"))
    sh2 = crown_box(sprites.load_walk(spath, smeta, 64, 0.25, 2.5, deco=("crown_gold",)))
    plain = crown_box(sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",)))
    chk("이로치만 따로 적은 기록(25s)은 이로치 폴더만 쓴다", sh2 == got and plain == base, (sh2, plain, base))


def anim_sheet(folder, name, dx=0, dy=0, draw=None, pts=True, frames=2):
    """<TMP>/<folder>/<name>.png: 걷기와 같은 그림을 칸 안에서 (dx, dy) 옮겨 그린 시트 (머리 점도 같이 옮겨 적는다).
    draw = 방향 -> 칸 그림 (다른 자세). pts=False 면 위치 점 없는 meta."""
    d = os.path.join(TMP, folder)
    os.makedirs(d, exist_ok=True)
    im = Image.new("RGBA", (32 * frames, 32 * 8), (0, 0, 0, 0))
    for r, face in enumerate(FACES):
        c = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        c.paste((draw or cell_of)(face), (dx, dy))
        for i in range(frames):
            im.paste(c, (32 * i, 32 * r))
    path = os.path.join(d, "%s.png" % name)
    im.save(path)
    meta = {"ok": True, "frameW": 32, "frameH": 32, "durations": [8] * frames, "frames": frames, "rows": 8,
            "rowmap": dict((f, r) for r, f in enumerate(FACES)), "src": "pmd", "anim": name}
    if pts:
        meta.update({"pts": 1, "head": [[[16 + dx, 20 + dy]] * frames] * 8, "center": [[[16 + dx, 18 + dy]] * frames] * 8})
    return path, meta


def t_다른_동작은_걷기_기록을_따른다():
    sheet("0026")                                       # 걷기 시트가 같은 폴더에 있어야 견줄 수 있다
    moved, plain = record(move={"top": (10, -6)}, key="26"), record(key="26")

    def box(path, meta, rec, name="Idle"):
        use(rec)
        return crown_box(sprites.load_walk(path, meta, 64, 0.25, 2.5, name=name, deco=("crown_gold",)))
    ipath, imeta = anim_sheet("0026", "Idle", 2, 2)     # 같은 머리, 칸 안에서 2칸씩 옮겨 그린 동작
    base, got, none = box(ipath, imeta, plain), box(ipath, imeta, moved), box(ipath, imeta, {})
    chk("같은 머리의 다른 동작(Idle): 기록이 없을 때와 같은 자리에서 시작 (머리 점만큼 옮겨 따른다)",
        base and none and abs(base[0] - none[0]) <= 1 and abs(base[1] - none[1]) <= 1, (base, none))
    chk("  걷기 기록의 관 자리를 옮기면 그 동작의 관도 그만큼 옮겨진다",
        base and got and abs((got[0] - base[0]) - 10 * 1.25) <= 2 and abs((got[1] - base[1]) + 6 * 1.25) <= 2, (base, got))
    npath, nmeta = anim_sheet("0026", "Hop", 2, 2, pts=False)
    chk("  위치 점이 없는 동작도 머리가 2칸 안에서 겹치면 따른다", box(npath, nmeta, moved, "Hop") == got,
        (box(npath, nmeta, moved, "Hop"), got))
    spath, smeta = anim_sheet("0026", "Sleep", 0, 0, draw=lambda f: cell_of(f).transpose(Image.FLIP_TOP_BOTTOM))
    a, b = box(spath, smeta, moved, "Sleep"), box(spath, smeta, {}, "Sleep")
    chk("머리 모양이 다른 동작(누운 Sleep)은 따르지 않고 그 그림에서 잰다", a == b and a is not None, (a, b))
    def redrawn(face):                                  # 머리 아래쪽 절반을 다른 색으로 다시 그린 그림 (겹침 0.5 언저리)
        c = cell_of(face)
        px = c.load()
        for y in range(13, 32):
            for x in range(32):
                if px[x, y][3] and px[x, y][:3] == T.BODY[:3]:
                    px[x, y] = (240, 200, 50, 255)
        return c
    rpath, rmeta = anim_sheet("0026", "Idle", 2, 2, draw=redrawn)
    a, b = box(rpath, rmeta, moved), box(rpath, rmeta, plain)
    chk("서 있는 동작(Idle · Hop)은 머리를 조금 다시 그렸어도 머리 점으로 따른다",
        a and b and abs((a[0] - b[0]) - 10 * 1.25) <= 2, (a, b))
    hpath, hmeta = anim_sheet("0026", "Hurt", 2, 2, draw=redrawn)
    a, b = box(hpath, hmeta, moved, "Hurt"), box(hpath, hmeta, {}, "Hurt")
    chk("  다른 동작(Hurt)은 그만큼 달라지면 따르지 않는다", a == b and a is not None, (a, b))
    opath, ometa = anim_sheet("0027", "Idle", 2, 2)     # 걷기 시트가 없는 폴더
    a, b = box(opath, ometa, record(move={"top": (10, -6)}, key="27")), box(opath, ometa, {})
    chk("걷기 시트가 곁에 없으면 그 그림에서 잰다", a == b and a is not None, (a, b))


def t_도구는_앱과_같은_크기로_잰다():
    """기록의 자리는 '화면에 그릴 크기의 장식' 에 맞춘 것 - 도구가 다른 크기로 재면 전 종이 조금씩 어긋난다."""
    path, meta = sheet("size")
    seen, real = [], P.plan

    def spy(cells, heads, centers, face, items, apx=1.0, parts=None):
        seen.append(apx)
        return real(cells, heads, centers, face, items, apx, parts=parts)
    st = {k: config.DEFAULTS[k] for k in ("targetHeight", "minScale", "maxScale")}
    got = []
    for num, height in ((25, 0.4), (130, 6.5)):                  # 피카츄 · 갸라도스 (pet_size: 키가 크면 크게 그린다)
        del seen[:]
        P.plan = spy
        try:
            pet_size.walk(st, path, meta, {"num": num}, deco=["crown_gold"], dex={num: {"height": height}})
        finally:
            P.plan = real
        tool = B.apx_of(B.walk(path, meta, num).scale)
        got.append(tool)
        chk("%d번: 도구가 재는 장식 크기 = 앱이 그리는 장식 크기" % num, seen and abs(tool - seen[0]) < 1e-9, (tool, seen[:1]))
    chk("  키가 다르면 크기도 다르다 (한 크기로 재고 있지 않다)", abs(got[0] - got[1]) > 0.01, got)


def t_안경만_고친_방향도_눈_기록이_맞다():
    """손질에 안경 자리(lens)만 준 방향: 기록의 눈 · 코도 그 자리를 따른다 - 다음 아이템이 눈 자리를 쓸 때 맞게."""
    path, meta = sheet("lens")
    im = Image.open(path).convert("RGBA")
    scale = B.walk(path, meta, 25).scale
    plain = A.unpack(B.measure_mon(meta, im, scale)[0]["dirs"]["down"][1:])
    lens = [[x - 6, y + 4] for x, y in plain["lens"]]
    rec = B.measure_mon(meta, im, scale, {"down": {"lens": lens}})[0]["dirs"]["down"][1:]
    got = A.unpack(rec)
    chk("안경 자리는 준 대로", got["lens"] == lens, got["lens"])
    chk("눈 기록도 그 자리", got["eyes"] == lens, (got["eyes"], plain["eyes"]))
    chk("코는 새 눈 사이", abs(got["nose"][0] - (lens[0][0] + lens[1][0]) / 2.0) <= 1, (got["nose"], plain["nose"]))
    same = [k for k in ("top", "hair", "hair2", "tie", "chest", "mouth") if got[k] != plain[k]]
    chk("관 · 리본 · 넥타이 · 메달은 그대로 (안경만 고친 것이니까)", not same, same)
    rec = B.measure_mon(meta, im, scale, {"down": {"lens": lens, "eyes": plain["eyes"]}})[0]["dirs"]["down"][1:]
    chk("눈도 함께 준 손질은 준 눈 그대로", A.unpack(rec)["eyes"] == plain["eyes"], A.unpack(rec)["eyes"])


def t_메달만_옮기면_끈도_따라온다():
    """손질에 메달 고리(chest)만 준 방향: 끈 두 끝을 그 메달에 맞춰 다시 잰다 - 옛 자리에 남으면 긴 줄에 매달린 듯 보인다."""
    path, meta = sheet("chest")
    im = Image.open(path).convert("RGBA")
    scale = B.walk(path, meta, 25).scale
    for face, dx, dy in (("down", 6, -3), ("right", 0, -4)):
        plain = A.unpack(B.measure_mon(meta, im, scale)[0]["dirs"][face][1:])
        at = [plain["chest"][0] + dx, plain["chest"][1] + dy]
        got = A.unpack(B.measure_mon(meta, im, scale, {face: {"chest": at}})[0]["dirs"][face][1:])
        chk("%s: 메달은 준 자리 그대로" % face, got["chest"] == at, (got["chest"], at))
        chk("  끈은 다시 잰다", got["strap"] != plain["strap"], (got["strap"], plain["strap"]))
        chk("  끈 끝은 메달보다 위", all(y < at[1] for _x, y in got["strap"]), (got["strap"], at))
        if len(got["strap"]) == 2:
            xs = sorted(x for x, _y in got["strap"])
            chk("  메달은 끈 두 끝 사이에 있다", xs[0] < at[0] < xs[1], (got["strap"], at))
        same = [k for k in ("top", "hair", "hair2", "tie", "lens") if got[k] != plain[k]]
        chk("  나머지는 그대로", not same, same)
    strap = [[20, 40], [44, 40]]
    got = A.unpack(B.measure_mon(meta, im, scale, {"down": {"chest": [32, 46], "strap": strap}})[0]["dirs"]["down"][1:])
    chk("끈도 함께 준 손질은 준 끈 그대로", got["strap"] == strap, got["strap"])


def t_뒤집은_그림은_줄_차례와_상관없이_거울로_적는다():
    """왼쪽 줄이 오른쪽보다 먼저 오는 시트 (ow: 앞 · 왼 · 오른 · 뒤) - 따로 재면 두 쪽 장식이 대칭이 아니다 (기라티나 · 빈티나)."""
    right = cell_of("right").copy()
    px = right.load()
    for x, y in ((4, 14), (5, 14), (4, 15), (27, 22), (28, 22)):      # 좌우가 다른 몸 (혹 · 주둥이)
        px[x, y] = T.BODY
    faces = ("down", "left", "right", "up")
    im = Image.new("RGBA", (32, 32 * 4), (0, 0, 0, 0))
    for r, face in enumerate(faces):
        im.paste(right.transpose(Image.FLIP_LEFT_RIGHT) if face == "left" else right if face == "right" else cell_of(face), (0, 32 * r))
    meta = {"ok": True, "frameW": 32, "frameH": 32, "durations": [8], "rowmap": dict((f, r) for r, f in enumerate(faces)), "src": "ow"}
    dirs, stat = B.measure_mon(meta, im, 2.0)[0]["dirs"], B.measure_mon(meta, im, 2.0)[1]
    want = B.mirror_parts(A.unpack(dirs["right"][1:]), 32)
    got = A.unpack(dirs["left"][1:])
    bad = dict((k, (got[k], want[k])) for k in ("top", "hair", "hair2", "tie", "chest", "lens") if got[k] != want[k])
    chk("왼쪽 기록 = 오른쪽 기록의 거울", not bad, bad)
    chk("  뒤집어 적은 방향으로 센다", stat["mirrored"] == 1, stat)


def t_뒤집은_그림은_왼쪽만_고쳐도_두_쪽에_먹는다():
    """뒤집은 그림의 왼쪽만 손질한 종: 손질이 조용히 버려지지 않고, 오른쪽은 그 거울로 적힌다."""
    right, left = cell_of("right"), cell_of("right").transpose(Image.FLIP_LEFT_RIGHT)
    im = Image.new("RGBA", (32, 64), (0, 0, 0, 0))
    im.paste(right, (0, 0))
    im.paste(left, (0, 32))
    meta = {"ok": True, "frameW": 32, "frameH": 32, "durations": [8], "rowmap": {"right": 0, "left": 1}, "src": "ow"}
    plain = A.unpack(B.measure_mon(meta, im, 2.0)[0]["dirs"]["left"][1:])
    tie = [plain["tie"][0] + 3, plain["tie"][1] - 2]
    rec, stat = B.measure_mon(meta, im, 2.0, {"left": {"tie": tie}})
    chk("왼쪽은 준 자리", A.unpack(rec["dirs"]["left"][1:])["tie"] == tie, (A.unpack(rec["dirs"]["left"][1:])["tie"], tie))
    want = B.mirror_parts({"tie": tie}, 32)["tie"]
    chk("오른쪽은 그 거울", A.unpack(rec["dirs"]["right"][1:])["tie"] == want, (A.unpack(rec["dirs"]["right"][1:])["tie"], want))
    chk("손질한 방향으로 센다", stat["fixed"] == 1, stat)


def t_모양이_깨진_기록():
    """JSON 은 맞는데 모양이 틀린 기록: 예외 없이 그림에서 잰다 - 장식이 통째로 사라지면 안 된다."""
    path, meta = sheet("0025")
    use({"v": 0})
    want = crown_box(sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",)))
    crc = A.alpha_crc(cell_of("down"))
    n = len(P.PARTS)
    good = record()
    bads = {"parts 가 숫자": dict(good, parts=5), "mons 가 목록": dict(good, mons=[1])}
    for name, dirs in (("dirs 가 목록", [1]), ("줄이 숫자", {"down": 5}), ("부위가 다 빈 줄", {"down": [crc] + [None] * n}),
                       ("부위가 글자인 줄", {"down": [crc] + ["x"] * n})):
        bads[name] = dict(good, mons={"25": dict(good["mons"]["25"], dirs=dirs)})
    for name, data in bads.items():
        try:
            use(data)
            got = crown_box(sprites.load_walk(path, meta, 64, 0.25, 2.5, deco=("crown_gold",)))
        except Exception as e:                          # noqa: BLE001
            got = repr(e)
        chk("%s: 그래도 관을 쓴다" % name, got == want, (got, want))


def t_배포하는_기록이_쓸_만하다():
    """앱에 담기는 기록: 모든 방향에 머리 상자가 있고, 찾은 눈은 입보다 위에 있다 (다음 장식이 기댈 부위)."""
    with open(A.default_path(), encoding="utf-8") as f:
        data = json.load(f)
    flat, low, n = [], [], 0
    for num, m in data["mons"].items():
        for face, row in m["dirs"].items():
            p = A.unpack(row[1:])
            n += 1
            if p["head"][2] <= p["head"][0] or p["head"][3] - p["head"][1] < 2 * P.S:
                flat.append((num, face, p["head"]))
            if p["eyes"] and max(y for _x, y in p["eyes"]) >= p["mouth"][1]:
                low.append((num, face, p["eyes"], p["mouth"]))
    chk("기록이 있다 (%d 방향)" % n, n > 8000, n)
    chk("머리 상자가 비거나 뒤집힌 방향이 없다", not flat, (len(flat), flat[:3]))
    chk("입이 눈보다 위인 방향이 없다", not low, (len(low), low[:3]))


def t_손질한_관과_안경에_머리_기록도_맞는다():
    """관 자리 · 안경만 손으로 준 방향: 머리 상자의 꼭대기 · 입도 거기에 맞아야 다음 장식이 같은 머리를 본다."""
    path, meta = sheet("headfix")
    im = Image.open(path).convert("RGBA")
    scale = B.walk(path, meta, 25).scale
    got = A.unpack(B.measure_mon(meta, im, scale, {"down": {"top": [32, 20]}})[0]["dirs"]["down"][1:])
    chk("머리 꼭대기 = 손으로 준 관 자리의 줄", got["head"][1] == 20 and got["top"] == [32, 20], (got["head"], got["top"]))
    got = A.unpack(B.measure_mon(meta, im, scale, {"down": {"top": [32, 20], "head_top": 14}})[0]["dirs"]["down"][1:])
    chk("머리 꼭대기도 함께 주면 준 대로", got["head"][1] == 14, got["head"])
    got = A.unpack(B.measure_mon(meta, im, scale, {"down": {"lens": [[24, 46], [40, 46]]}})[0]["dirs"]["down"][1:])
    chk("안경을 입 아래로 내린 몸: 입은 그보다 아래", got["mouth"][1] > 46 and got["head"][3] >= got["mouth"][1], (got["mouth"], got["head"]))


def main():
    for name, fn in sorted(((k, v) for k, v in globals().items() if k.startswith("t_")), key=lambda t: t[0]):
        print("-- %s" % name[2:])
        fn()
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
