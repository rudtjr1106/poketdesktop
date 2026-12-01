# -*- coding: utf-8 -*-
"""기술 연출도 '포켓몬 투명도' 를 따른다 (게시판 #1083).

    python client/test_fx_fade.py

제보 (선언): 바탕화면 포켓몬을 투명도로 흐리게 해 두고 쓰는데, 2.6.0 의 새 기술 연출은 또렷하게 터져서 눈에 띈다.
연출도 같이 흐리게 할 수 있으면 좋겠다.

바탕화면 배틀(야생 · 투기장 · 더블 투기장)은 이펙트 레이어 하나에 기술 연출 · 체력바 · 글씨를 같이 그렸다. 레이어를
통째로 흐리게 하면 체력바 · 글씨도 흐려진다 (이름표 · 체력바는 읽어야 해서 포켓몬 투명도를 안 따른다). 그래서 기술
연출만 같은 자리의 흐린 쌍둥이 레이어에 그린다. 진짜 Tk 창을 띄운다.

  1. 투명도가 그대로(100%)면 쌍둥이를 안 연다 - 예전과 똑같다
  2. 흐리게 해 두면 같은 자리에 그만큼 비치는 쌍둥이를 한 번 열고 · 투명도를 바꾸면 다시 연다 · 레이어를 닫으면 같이 닫는다
  3. 무대 감싸개 (battle_fx.faded): 연출만 쌍둥이 캔버스에, 나머지(달려들기 · 숨기 · 그림 바탕)는 원래 무대 그대로
  4. 연출이 정말 쌍둥이 캔버스에 그려지고 원래 레이어(체력바 · 글씨)에는 안 그려진다
  5. 야생 배틀 · 투기장이 연출을 만들 때 감싼 무대를 넘긴다
"""
import os
import sys
import tempfile
import time
import types

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-test-fxfade-")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                                        # noqa: E402

from poketdesktop import arena as AR                        # noqa: E402
from poketdesktop import battle_fx as FX                    # noqa: E402
from poketdesktop import desktop_battle as DB               # noqa: E402
from poketdesktop import fx_layer as FL                     # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402

OK = FAIL = 0
AREA = (200, 200, 700, 560)


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def alive(win):
    try:
        return bool(win.winfo_exists())
    except tk.TclError:
        return False


def win_alpha(win):
    try:
        return float(win.attributes("-alpha"))
    except (tk.TclError, ValueError):
        return None


def layer_twin(root):
    print("\n=== 1. 투명도가 그대로면 예전과 똑같다")
    layer = FL.FxLayer(root, AREA)
    chk("100% (1.0) 면 레이어 자신의 캔버스", layer.faded(1.0) is layer.cv and layer.twin is None)
    chk("값이 없어도 (None) 자신의 캔버스", layer.faded(None) is layer.cv and layer.twin is None)

    print("\n=== 2. 흐리게 해 두면 흐린 쌍둥이 레이어")
    cv = layer.faded(0.4)
    if not layer.click_through:
        # 이 컴퓨터에서 클릭 통과를 못 건다 (리눅스 등) - 쌍둥이도 못 건다. 덮는 창을 띄우지 않고 예전처럼 그린다
        chk("클릭 통과를 못 거는 곳: 쌍둥이 없이 자신의 캔버스 (화면을 덮지 않는다)", cv is layer.cv and layer.twin is None)
        layer.destroy()
        return False
    tw = layer.twin
    chk("쌍둥이를 열고 그 캔버스를 준다", tw is not None and cv is tw.cv and cv is not layer.cv)
    chk("  같은 자리 · 같은 크기 (좌표가 그대로 맞는다)", tw is not None and (tw.x, tw.y) == (layer.x, layer.y)
        and tw.cv.cget("width") == layer.cv.cget("width") and tw.cv.cget("height") == layer.cv.cget("height"),
        tw and ((tw.x, tw.y), (layer.x, layer.y)))
    a = win_alpha(tw.win) if tw else None
    chk("  그만큼 비친다 (-alpha 0.4)", tw is not None and tw.alpha == 0.4 and a is not None and abs(a - 0.4) < 0.02, a)
    chk("  클릭은 통과한다", tw is not None and tw.click_through)
    chk("  원래 레이어(체력바 · 글씨)는 또렷한 그대로", layer.alpha == 1.0 and (win_alpha(layer.win) or 1.0) > 0.99,
        win_alpha(layer.win))
    chk("다시 물어도 같은 쌍둥이 (연출마다 새 창을 안 연다)", layer.faded(0.4) is cv and layer.twin is tw)
    old = tw
    cv2 = layer.faded(0.7)
    chk("투명도를 바꾸면 그 값으로 다시 연다 · 옛 쌍둥이는 닫는다", layer.twin is not old and layer.twin.alpha == 0.7
        and cv2 is layer.twin.cv and not alive(old.win), (layer.twin and layer.twin.alpha, alive(old.win)))
    item = layer.twin.cv.create_line(0, 0, 10, 10)
    layer.raise_above()
    layer.keep_alive()
    layer.clear()
    chk("레이어를 비우면 쌍둥이도 비운다", not layer.twin.cv.find_all(), item)
    tw = layer.twin
    layer.destroy()
    chk("레이어를 닫으면 쌍둥이도 닫는다", layer.twin is None and not alive(tw.win))
    return True


class Stage(object):
    """바탕화면 배틀 무대 흉내 (Effect 의 약속만)."""

    def __init__(self, root, layer):
        self.root = root
        self.layer = layer
        self.cv = layer.cv
        self.hiding = "숨기"
        self.lunged = []

    def lunge(self, who, done):
        self.lunged.append(who)
        done()


class SpreadLike(Stage):
    fx_raster = False


def stage_wrap(root, twin_ok):
    print("\n=== 3. 무대 감싸개 (battle_fx.faded)")
    chk("포켓몬 투명도: 설정 그대로 (60% 비침 = 0.4)", abs(FX.pet_alpha(types.SimpleNamespace(settings={"petOpacity": 40}))
                                                   - 0.4) < 1e-9)
    chk("  설정이 없으면 1.0", FX.pet_alpha(types.SimpleNamespace(settings={})) == 1.0 and FX.pet_alpha(None) == 1.0)
    layer = FL.FxLayer(root, AREA)
    st = Stage(root, layer)
    chk("100% 면 무대를 그대로", FX.faded(st, layer, 1.0) is st)
    chk("레이어가 없으면 무대를 그대로", FX.faded(st, None, 0.4) is st)
    w = FX.faded(st, layer, 0.4)
    if not twin_ok:
        chk("쌍둥이를 못 열면 무대를 그대로", w is st)
        layer.destroy()
        return
    chk("흐리게 해 두면 연출 캔버스만 쌍둥이 것", w is not st and w.cv is layer.twin.cv and st.cv is layer.cv)
    chk("  나머지는 원래 무대 그대로 (root · hiding · lunge)", w.root is root and w.hiding == "숨기"
        and w.lunge.__self__ is st)
    chk("  그림 바탕 말이 없는 무대는 없는 그대로 (캔버스를 보고 정한다)", not hasattr(w, "fx_raster"))
    sp = FX.faded(SpreadLike(root, layer), layer, 0.4)
    chk("  광역기 무대의 '그림 바탕 끔' 은 그대로 따른다", sp.fx_raster is False and sp.cv is layer.twin.cv)

    print("\n=== 4. 연출이 정말 쌍둥이에 그려진다")
    from poketdesktop import fx_raster
    move = {"kr": "화염방사", "type": "FIRE", "cat": "special", "power": 90, "flags": ["protect"]}
    st.hiding = None                            # (숨는 기술 흉내는 없다 - 감싸개는 그때그때 원래 무대를 읽는다)
    chk("그림 바탕을 쓸지는 쌍둥이도 원래 레이어와 같게 정한다 (맥: 창에 얹는 층 · 윈도우: 도형)",
        fx_raster.for_canvas(layer.twin.cv) == fx_raster.for_canvas(layer.cv), fx_raster.for_canvas(layer.twin.cv))
    fx = FX.Effect(w, move, (150, 300), (500, 280), lambda: None, who="me", ev={"t": "move"})
    chk("Effect 의 캔버스가 쌍둥이 것 - 그림 바탕(맥 CALayer)도 그 캔버스의 창(쌍둥이 · 비치는 창)에 붙는다",
        fx.cv is layer.twin.cv and str(fx.cv.winfo_toplevel()) == str(layer.twin.win), str(fx.cv.winfo_toplevel()))
    fx.stop()
    # 도형 바탕으로 끝까지 돌려 본다 (윈도우의 바탕화면 연출이 이 길이다) - 그림 항목이 쌍둥이 캔버스에만 생긴다
    st.fx_raster = None
    got = []
    before = set(layer.cv.find_all())
    fx = FX.Effect(w, move, (150, 300), (500, 280), lambda: got.append(1), who="me", ev={"t": "move"})
    fx.play()
    seen = 0
    t_end = time.time() + 4.0
    while time.time() < t_end and not got:
        root.update()
        seen = max(seen, len(layer.twin.cv.find_all()))
        time.sleep(0.01)
    chk("  쌍둥이 캔버스에 그림이 생겼다가 · 연출이 끝난다", seen > 0 and got == [1], (seen, got))
    chk("  원래 레이어(체력바 · 글씨)에는 아무것도 안 그렸다", set(layer.cv.find_all()) == before,
        len(layer.cv.find_all()) - len(before))
    layer.destroy()


def stages_pass_wrapped(root, twin_ok):
    print("\n=== 5. 야생 배틀 · 투기장이 감싼 무대를 넘긴다")
    made = []

    class Catch(object):
        def __init__(self, stage, *a, **kw):
            made.append(stage)

        def play(self):
            return None

    real = FX.Effect
    FX.Effect = Catch
    layer = FL.FxLayer(root, AREA)
    try:
        pet = types.SimpleNamespace(x=300, y=300, fw=40, fh=40)
        app = types.SimpleNamespace(settings={"petOpacity": 50}, dex=None)
        db = types.SimpleNamespace(layer=layer, cv=layer.cv, app=app, mine=pet, foe=pet, fx=None, closed=False)
        db.apply_hp = lambda ev: None
        db.after = lambda ms, fn: None
        db.find_move = lambda ev: {"type": "FIRE", "cat": "special", "flags": []}
        db.center = lambda p: (10, 10)
        DB.DesktopBattle.render(db, {"t": "move", "who": "me", "move": "불꽃세례"}, lambda: None)
        ar = types.SimpleNamespace(layer=layer, cv=layer.cv, app=app, active={"me": pet, "foe": pet}, scale=1.0,
                                   fx=None)
        ar._apply_hp = lambda ev: None
        ar._show_move = lambda ev: None
        ar.after = lambda ms, fn: None
        ar.find_move = db.find_move
        ar.center = db.center
        AR.Arena._render(ar, {"t": "move", "who": "me", "move": "불꽃세례"}, lambda: None)
        if twin_ok:
            chk("야생 배틀: 연출 무대가 쌍둥이 캔버스 (포켓몬 투명도 50%)", len(made) >= 1
                and getattr(made[0], "cv", None) is layer.twin.cv, made[:1])
            chk("투기장: 연출 무대가 쌍둥이 캔버스", len(made) == 2 and getattr(made[1], "cv", None) is layer.twin.cv,
                made[1:])
        else:
            chk("쌍둥이를 못 여는 곳: 무대 그대로", made == [db, ar], made)
        made[:] = []
        app.settings["petOpacity"] = 100
        DB.DesktopBattle.render(db, {"t": "move", "who": "me", "move": "불꽃세례"}, lambda: None)
        chk("투명도 그대로(100%)면 야생 배틀 무대를 그대로 넘긴다 - 예전과 같다", made == [db], made)
    finally:
        FX.Effect = real
        layer.destroy()


def main():
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    try:
        ok = layer_twin(root)
        stage_wrap(root, ok)
        stages_pass_wrapped(root, ok)
    finally:
        root.destroy()
    print("\n%d OK, %d FAIL" % (OK, FAIL))
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
