# -*- coding: utf-8 -*-
"""관장 등장 연출 - 장면 전체 (entry_scene, WhiteSna 시즌 7 개편) 검사.

    python client/test_entry_scene.py            그림 + 배틀 창 (창을 진짜로 띄운다)
    python client/test_entry_scene.py --draw     그림만 (화면이 없어도 된다)
    POKET_SKIN=dp python client/test_entry_scene.py      화면 테마로 (gs · emerald · dp · pt · bw · swsh)

못 박는 것:

  1. 그림: 어느 창 크기 · 비율에서도 장면과 크기가 같고, 글이 장면 밖으로 나가거나 인물을 덮지 않는다.
     도는 동안은 장면을 다 덮고(이름표가 안 보인다), 끝날 때는 다 걷혀 배틀 장면이 드러난다.
  2. 다 돌면 관장이 서고 판이 시작된다. 누르면 바로 건너뛴다. 이어 하기에는 틀지 않는다.
  3. 도는 중에 창 크기를 바꿔도 이어 가고, 닫아도 조용하다.
  4. 재료를 못 받으면 예전 연출로, 그것도 못 받으면 연출 없이 배틀이 시작된다. 모르는 종류면 예전 연출로.
"""
import json
import os
import random
import sys
import tempfile
import time

os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket-test-entry-"))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

from PIL import Image, ImageChops, ImageStat                # noqa: E402

from poketdesktop import entry_scene as ES                  # noqa: E402

DATA = os.path.join(ROOT, "server", "data")
OK = FAIL = 0
GYMS = json.load(open(os.path.join(DATA, "gyms.json"), encoding="utf-8"))
WS = next(t for t in GYMS["trainers"] if t["id"] == "whitesna")
SPEC = WS["entryScene"]


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def art_file(key):
    return os.path.join(DATA, "trainer_sprites", "%s.png" % key)


def draw():
    print("=== 그림 ===")
    art = Image.open(art_file(SPEC["art"]))
    chk("관장 자료의 연출을 이 앱이 튼다", ES.supported(SPEC))
    chk("  모르는 종류 · 빠진 재료 · 없는 자료는 안 튼다",
        not ES.supported(dict(SPEC, style="later")) and not ES.supported(dict(SPEC, cells={}))
        and not ES.supported(None) and not ES.supported("abyss"))
    out = [c for cs in SPEC["cells"].values() for c in cs if c[0] + c[2] > art.width or c[1] + c[3] > art.height]
    chk("재료 칸이 그림 안에 있다", not out, out)
    st = ES.Stage(art, SPEC)

    sizes = [(856, 296), (1028, 355), (599, 180), (560, 700), (1900, 420), (300, 300)]
    times = [0.0, 0.2, ES.DARK, 0.6, 1.0, 1.36, 1.9, 2.3, 2.7, 3.3, 3.7, 4.12, 4.2, 4.4, 4.79]
    bad = [(s, t) for s in sizes for t in times if st.render(s[0], s[1], t).size != s]
    chk("어느 크기에서도 장면과 크기가 같다", not bad, bad[:3])
    holes = [(s, t) for s in sizes for t in times if ES.DARK <= t < ES.BURST
             and st.render(s[0], s[1], t).getchannel("A").getextrema()[0] != 255]
    chk("도는 동안은 장면을 빈틈없이 덮는다 (흔들릴 때도)", not holes, holes[:3])

    def clear(size, t):
        hist = st.render(size[0], size[1], t).getchannel("A").histogram()
        return hist[0] / float(size[0] * size[1])
    chk("시작할 때는 배틀 장면이 보인다", clear(sizes[0], 0.0) > 0.85, clear(sizes[0], 0.0))
    ends = [round(clear(s, ES.END - 0.005), 3) for s in sizes]
    chk("끝날 때는 어둠이 다 걷혔다 (갑자기 사라지지 않는다)", min(ends) > 0.97, ends)
    chk("같은 시각이면 같은 그림", st.render(856, 296, 3.0).tobytes() == st.render(856, 296, 3.0).tobytes())

    # 주인공은 제 크기 · 제자리에서 스르륵 드러난다 (작았다가 커지면 안 된다 - 2026-12-30).
    # 인물이 있는 장면과 없는 장면의 차이가 곧 인물이다.
    one, none = ES.Stage(art, SPEC), ES.Stage(art, SPEC)
    one.idle = one.idle[:1]
    none.idle = [Image.new("RGBA", one.idle[0].size, (0, 0, 0, 0))]
    seen = []
    for i in range(26):
        t = 1.15 + i * 0.05
        diff = ImageChops.difference(one.render(856, 296, t).convert("RGB"), none.render(856, 296, t).convert("RGB")).convert("L")
        box = diff.point(lambda v: 255 if v > 3 else 0).getbbox()
        seen.append((round(t, 2), box, ImageStat.Stat(diff).mean[0]))
    # 크기와 자리는 표식으로 잰다: 눈 위 · 아래로 24칸씩 떨어진 가로줄 둘 (진짜 그림은 머리 위 불꽃이 일렁여 끝이 흔들린다)
    ey, mark = int(SPEC["eyes"][0][1]), Image.new("RGBA", one.idle[0].size, (0, 0, 0, 0))
    for y in (ey - 24, ey + 24):
        mark.paste((255, 255, 255, 255), (36, y, 68, y + 2))
    bars = ES.Stage(art, SPEC)
    bars.idle = [mark]
    spans = []
    for i in range(20):
        t = 1.45 + i * 0.05
        diff = ImageChops.difference(bars.render(856, 296, t).convert("RGB"), none.render(856, 296, t).convert("RGB")).convert("L")
        b = diff.point(lambda v: 255 if v > 12 else 0).getbbox()
        spans.append((round(t, 2), b and (b[1], b[3])))
    end = spans[-1][1]
    chk("주인공은 처음부터 제 크기 · 제자리다 (눈 위아래 표식의 높이가 그대로)", end and end[1] - end[0] > 70
        and all(b and abs(b[0] - end[0]) <= 2 and abs(b[1] - end[1]) <= 2 for _t, b in spans), spans)
    lv = [m for _t, _b, m in seen]
    jump = max(b - a for a, b in zip(lv, lv[1:])) / max(lv)
    chk("  서서히 드러난다 (뒤로 가지 않고, 한 번에 확 나오지 않는다)",
        all(b >= a - 0.02 * max(lv) for a, b in zip(lv, lv[1:])) and jump < 0.12 and lv[0] < 0.1 * max(lv), (round(jump, 3), [round(v, 2) for v in lv]))
    chk("  나타나는 동안 화면이 흔들리지 않는다", all(one._shake(t) == (0, 0) for t, _b, _m in seen))

    worst = []
    for sw, sh in sizes:                              # 글이 놓이는 폭 (_draw_texts 와 같은 셈)
        w, _h = ES.logical(sw, sh)
        st._backdrop(w, _h)
        wide = w >= 470
        name = 12 + st.text(SPEC["name"], 33 if wide else 22, ES.WHITE).width
        line = 12 + 17 + max(st.text(s, 22 if wide else 11, ES.GOLD).width for s in SPEC["lines"])
        worst.append((w, name, line))
    chk("이름 · 우승 기록이 장면 안에 있고 인물(가운데)을 덮지 않는다",
        all(max(n, ln) <= w / 2.0 - 28 for w, n, ln in worst), worst)
    rows = [(s, len(SPEC["lines"]) * 29) for s in sizes]
    chk("  우승 기록 줄이 장면 높이 안에 있다", all(n <= ES.logical(*s)[1] - 30 for s, n in rows), rows)

    t0, slow = time.time(), 0.0
    for i in range(96):
        a = time.time()
        st.render(1028, 355, i * 0.05)
        slow = max(slow, time.time() - a)
    avg = (time.time() - t0) / 96
    chk("한 장을 한 틱(33ms) 안에 그린다", avg < 0.033, (round(avg * 1000, 1), round(slow * 1000, 1)))


def window():
    import tkinter as tk
    import test_gym_ui as G
    from common import pokelogic as P
    from common import trainer_battle as TB
    from poketdesktop import config, skins, ui_gym
    from poketdesktop import ui_common as U
    from poketdesktop import ui_gym_battle as GB

    print("\n=== 배틀 창 (테마 %s) ===" % skins.active())
    dex = P.Pokedex.load(os.path.join(DATA, "pokedex.json"))
    kmap = json.load(open(os.path.join(DATA, "korea_map.json"), encoding="utf-8"))
    party = [G.mon(dex, "MEWTWO", 100, ["PSYCHIC", "ICEBEAM"], "PRESSURE", 11)]
    api = G.FakeApi(dex, GYMS, kmap, party)
    root = tk.Tk()
    root.withdraw()
    U.apply_theme(root)
    app = G.FakeApp(root, api, dex)
    real = api.gym_sprite
    fetched, block = [], set()

    def sprite(key):
        fetched.append(key)
        return None if key in block else real(key)
    api.gym_sprite = sprite

    def pump(cond, sec):
        end = time.time() + sec
        while time.time() < end:
            if cond():
                return True
            if not root.tk.dooneevent(2):          # DONT_WAIT - 하나씩 (update() 는 도는 연출이 다 끝나야 돌아오기도 한다)
                time.sleep(0.004)
        return bool(cond())

    def forget():
        ui_gym._FILE_FAILED.clear()
        for k in (SPEC["art"], WS["entrySprite"]):
            p = os.path.join(config.data_dir(), "trainers", k + ".png")
            if os.path.exists(p):
                os.remove(p)
        del fetched[:]

    def fight(trainer=WS, events=True):
        api.region = WS["region"]
        api.tb = TB.TrainerBattle(dex, [dict(m) for m in party], trainer, random.Random(3))
        ev = api.tb.start()
        return GB.GymBattleWindow(app, api._out(ev if events else []))

    state = lambda b: b.cv.itemcget(b.trainer_item, "state")                    # noqa: E731
    on_top = lambda b: b.cv.find_all()[-1] == b._entry_scene.item               # noqa: E731

    # 1. 끝까지
    forget()
    b = fight()
    chk("열자마자 관장이 숨겨져 있고 고를 것이 없다", state(b) == "hidden" and b.busy, (state(b), b.busy))
    chk("장면 연출이 뜬다", pump(lambda: b._entry_scene.item is not None, 10))
    chk("  예전 연출 그림은 받지 않는다", WS["entrySprite"] not in fetched and SPEC["art"] in fetched, fetched)
    pump(lambda: b._entry_scene.now() > 0.7, 5)
    chk("  이름표까지 덮는다 (맨 위에 있다)", on_top(b))
    size0 = (b._entry_scene.photo.width(), b._entry_scene.photo.height())
    real0 = (b.cv.winfo_width(), b.cv.winfo_height())
    chk("  장면(캔버스)을 빈틈없이 덮는다 - 테마마다", size0[0] >= real0[0] and size0[1] >= real0[1], (size0, real0))
    w0, h0 = b.win.winfo_width(), b.win.winfo_height()
    b.win.geometry("%dx%d" % (w0 - 110, h0 - 60))
    old = (b.sw, b.sh)
    chk("도는 중에 창 크기를 바꾸면 새 크기로 이어 간다", pump(lambda: (b.sw, b.sh) != old and b._entry_scene.photo is not None
        and (b._entry_scene.photo.width(), b._entry_scene.photo.height()) == (b.sw, b.sh), 3), (old, b.sw, b.sh))
    now = b._entry_scene.now()
    chk("  여전히 맨 위 · 볼을 쥐기 전이면 관장은 숨은 채", b._entry_scene.done or now > ES.GRIP - 0.2
        or (on_top(b) and state(b) == "hidden"), (now, state(b)))
    chk("다 돌면 관장이 서고 판이 시작된다", pump(lambda: b._entry_scene.done, 8) and state(b) == "normal", state(b))
    chk("  연출 그림을 걷었다", b._entry_scene.item is None and b._entry_scene.photo is None)
    chk("  기술을 고르는 데까지 간다", pump(lambda: not b.busy, 30) and b.mode == "moves", (b.busy, b.mode))
    b.close()

    # 2. 건너뛰기 (한 번 받은 그림은 다시 안 받는다)
    del fetched[:]
    b = fight()
    pump(lambda: b._entry_scene.item is not None, 10)
    chk("다시 도전하면 남겨 둔 그림을 쓴다", SPEC["art"] not in fetched, fetched)
    chk("장면을 누르면 건너뛰게 묶여 있다", bool(b.cv.tag_bind(b._entry_scene.item, "<Button-1>")))
    starts = []
    play = b.play
    b.play = lambda *a: (starts.append(1), play(*a))[1]
    b._entry_scene.skip()
    b._entry_scene.skip()
    chk("  건너뛰면 바로, 한 번만 시작한다", b._entry_scene.done and state(b) == "normal" and starts == [1], (state(b), starts))
    b.close()

    # 3. 도는 중에 닫기 · 받는 중에 닫기 · 이어 하기
    errs = []
    root.report_callback_exception = lambda *a: errs.append(a[1])
    b = fight()
    pump(lambda: b._entry_scene.now() > 0.3, 10)
    b.close()
    forget()
    b = fight()
    b.close()
    pump(lambda: False, 0.5)
    chk("도는 중 · 받는 중에 닫아도 조용하다", not errs, errs)
    b = fight(events=False)
    root.update()
    chk("이어 하기에는 틀지 않는다", b._entry_scene is None and state(b) in ("", "normal") and not b.busy, state(b))
    b.close()

    # 4. 못 받았을 때
    forget()
    block.add(SPEC["art"])
    b = fight()
    chk("장면 그림을 못 받으면 예전 연출로", pump(lambda: b._entry is not None and b._entry["item"] is not None, 10), fetched)
    b.close()
    forget()
    block.add(WS["entrySprite"])
    b = fight()
    chk("  그것도 못 받으면 연출 없이 시작한다", pump(lambda: not b.busy, 30) and state(b) == "normal", (b.busy, state(b)))
    b.close()
    block.clear()
    forget()
    b = fight(dict(WS, entryScene=dict(SPEC, style="later")))
    ok = b._entry_scene is None and pump(lambda: b._entry is not None and b._entry["item"] is not None, 10)
    if not ok:                                        # 어디서 막혔나 - 작업 스레드가 그림을 지우는 중이면 __del__ 이 보인다
        import faulthandler
        sys.stdout.flush()
        faulthandler.dump_traceback(all_threads=True)
    chk("모르는 종류의 연출이면 예전 연출로", ok, (b._entry and (b._entry["done"], b._entry["src"] is not None), fetched, errs))
    b.close()
    chk("닫으면 그림을 다 놓는다 (작업 스레드의 GC 가 지우다 막히지 않게)", not b.photos, list(b.photos))
    root.destroy()


def main():
    draw()
    if "--draw" not in sys.argv:
        window()
    print("\n  합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
