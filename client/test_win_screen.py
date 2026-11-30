# -*- coding: utf-8 -*-
"""창을 띄울 화면 (게시판 #1060, 듀얼 모니터).

    python client/test_win_screen.py

제보 (Dohunpapa): 포켓몬이 돌아다니는 영역은 다른 모니터로 옮길 수 있는데, 설정 · 관장 · 배틀 창은 늘 주 모니터에만
뜬다. 창을 띄울 모니터를 따로 고르고 싶다.

모니터는 흉내 낸다 (PLAT.screens / screen_works 를 바꿔 끼운다 - 주 화면 왼쪽에 1920 짜리가 하나 더). 창은 진짜 Tk 로
만들되 띄우지 않고(withdraw) 잡힌 자리만 읽는다.

  1. 고를 것: 모니터가 한 대면 없다 · 둘이면 '주 화면 · 포켓몬이 돌아다니는 화면 · 왼쪽 화면' (주 화면은 한 번만)
  2. 고른 값 -> 작업 영역: 주 화면이면 None · 'pets' 는 활동 영역이 있는 화면 · 고른 화면 · 그 모니터를 뺐으면 None ·
     작업표시줄을 옮겨 작업 영역이 조금 바뀌어도 같은 화면
  3. 설정 화면에 칠할 값: 작업 영역이 조금 바뀌어도 그 화면 · 모르는 값은 주 화면
  4. 앱 (App._win_work): 기본값(main)이면 None - 예전과 같다 · 'pets' 는 overlay.area() 를 본다
  5. 창 자리 (ui_common.place_window): 고른 화면의 가운데 · 고르지 않았으면 주 화면 (예전 그대로)
  6. 배틀 창 (관장 · 레이드 · 실시간 - battle_zoom.zoom_open) 도 같은 화면
  7. 설정 화면 (기본 · DP 테마): 모니터가 둘이면 줄이 있고 고르면 저장 · 한 대면 줄이 없다 · 기본값으로 되돌리면 주 화면
"""
import os
import sys
import tempfile
import types

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-test-winscreen-")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                                        # noqa: E402

from poketdesktop import app as APP                         # noqa: E402
from poketdesktop import battle_zoom as BZ                  # noqa: E402
from poketdesktop import config                             # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import win_screen as WS                   # noqa: E402

OK = FAIL = 0

MAIN_S, MAIN_W = (0, 0, 1920, 1080), (0, 0, 1920, 1040)              # 주 화면 (작업표시줄 40)
LEFT_S, LEFT_W = (-1920, 0, 0, 1080), (-1920, 0, 0, 1040)            # 주 화면 왼쪽의 모니터
SCREENS, WORKS = [MAIN_S, LEFT_S], [MAIN_W, LEFT_W]
LEFT_KEY = WS.key_of(LEFT_W)


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def geo(win):
    """잡힌 자리 (w, h, x, y) - 'WxH+X+Y' (왼쪽 모니터면 '+-1920')."""
    win.update_idletasks()
    size, _sep, pos = win.geometry().partition("+")
    w, h = (int(v) for v in size.split("x"))
    x, _s, y = pos.replace("+-", "+~").partition("+")
    return w, h, int(x.replace("~", "-")), int(y.replace("~", "-"))


def inside(rect, x, y, w, h):
    return rect[0] <= x and rect[1] <= y and x + w <= rect[2] and y + h <= rect[3]


def pure():
    print("\n=== 1. 고를 것")
    chk("모니터가 한 대면 고를 것이 없다 (설정 줄도 없다)", WS.choices([MAIN_S], [MAIN_W]) == [],
        WS.choices([MAIN_S], [MAIN_W]))
    got = WS.choices(SCREENS, WORKS)
    chk("둘이면 주 화면 · 포켓몬이 돌아다니는 화면 · 왼쪽 화면", got == [
        ("main", "주 화면"), ("pets", "포켓몬이 돌아다니는 화면"), (LEFT_KEY, "왼쪽 화면")], got)
    right = [(0, 0, 1920, 1080), (1920, 0, 3840, 1080), (3840, 0, 5760, 1080)]
    got3 = WS.choices(right, right)
    chk("셋이면 주 화면을 뺀 둘을 '화면 2 · 화면 3' 으로", [n for _k, n in got3]
        == ["주 화면", "포켓몬이 돌아다니는 화면", "화면 2", "화면 3"], got3)

    print("\n=== 2. 고른 값 -> 작업 영역")
    on_left = (-900, 500, -380, 860)                 # 활동 영역 (왼쪽 모니터의 오른쪽 아래쯤)
    on_main = (1300, 600, 1820, 960)
    chk("주 화면이면 None (부르는 쪽이 늘 하던 대로)", WS.pick("main", on_left, SCREENS, WORKS) is None)
    chk("값이 없어도 None", WS.pick(None, on_left, SCREENS, WORKS) is None and WS.pick("", None, SCREENS, WORKS) is None)
    chk("'pets' - 활동 영역이 왼쪽이면 왼쪽 화면", WS.pick("pets", on_left, SCREENS, WORKS) == LEFT_W,
        WS.pick("pets", on_left, SCREENS, WORKS))
    chk("'pets' - 활동 영역이 주 화면이면 주 화면", WS.pick("pets", on_main, SCREENS, WORKS) == MAIN_W)
    chk("'pets' - 활동 영역을 모르면 None", WS.pick("pets", None, SCREENS, WORKS) is None)
    chk("고른 화면 그대로", WS.pick(LEFT_KEY, None, SCREENS, WORKS) == LEFT_W, WS.pick(LEFT_KEY, None, SCREENS, WORKS))
    chk("그 모니터를 뺐으면 None (주 화면)", WS.pick(LEFT_KEY, None, [MAIN_S], [MAIN_W]) is None)
    moved = [MAIN_W, (-1920, 0, 0, 1000)]            # 왼쪽 모니터의 작업표시줄이 두꺼워졌다
    chk("작업 영역이 조금 바뀌어도 같은 화면 (지금 작업 영역으로)", WS.pick(LEFT_KEY, None, SCREENS, moved)
        == (-1920, 0, 0, 1000), WS.pick(LEFT_KEY, None, SCREENS, moved))
    chk("이상한 값은 None", WS.pick("1,2", None, SCREENS, WORKS) is None and WS.pick("가,나,다,라", None, SCREENS, WORKS)
        is None and WS.pick("0,0,0,0", None, SCREENS, WORKS) is None)

    print("\n=== 3. 설정 화면에 칠할 값")
    opts = WS.choices(SCREENS, WORKS)
    chk("고를 것에 있으면 그대로", WS.current("pets", opts, SCREENS, WORKS) == "pets")
    chk("작업 영역이 바뀌어 글자가 달라도 같은 화면이면 그것", WS.current("-1920,0,0,1000", opts, SCREENS, WORKS)
        == LEFT_KEY, WS.current("-1920,0,0,1000", opts, SCREENS, WORKS))
    chk("모르는 값 · 뺀 모니터는 주 화면", WS.current("9000,0,9900,800", opts, SCREENS, WORKS) == "main"
        and WS.current(None, opts, SCREENS, WORKS) == "main")


def fake_app(root, value, area=None):
    ov = types.SimpleNamespace(area=lambda: area) if area else None
    return types.SimpleNamespace(root=root, settings={"winScreen": value}, overlay=ov)


def with_tk(root):
    real = (PLAT.screens, PLAT.screen_works, PLAT.work_area)
    PLAT.screens = lambda sw, sh: list(SCREENS)
    PLAT.screen_works = lambda sw, sh: list(WORKS)
    PLAT.work_area = lambda sw, sh: MAIN_W
    try:
        print("\n=== 4. 앱 (App._win_work)")
        on_left = (-900, 500, -380, 860)
        chk("기본값(main)이면 None - 예전과 같다", APP.App._win_work(fake_app(root, "main", on_left)) is None)
        chk("설정이 없어도 None", APP.App._win_work(fake_app(root, None, on_left)) is None)
        chk("'pets' 는 overlay.area() 가 있는 화면", APP.App._win_work(fake_app(root, "pets", on_left)) == LEFT_W)
        chk("'pets' 인데 아직 바탕화면이 없으면 None", APP.App._win_work(fake_app(root, "pets")) is None)
        chk("고른 화면", APP.App._win_work(fake_app(root, LEFT_KEY)) == LEFT_W)
        a = fake_app(root, "main")
        a.save = []
        chk("고를 것 (모니터 둘)", [k for k, _n in APP.App.win_screen_choices(a)] == ["main", "pets", LEFT_KEY])
        a.win_screen_choices = lambda: APP.App.win_screen_choices(a)
        a.settings["winScreen"] = "-1920,0,0,1000"
        chk("칠할 값 (작업 영역이 조금 다른 저장값도 그 화면)", APP.App.win_screen_now(a) == LEFT_KEY, APP.App.win_screen_now(a))

        print("\n=== 5. 창 자리 (place_window)")
        win = tk.Toplevel(root)
        win.withdraw()
        U.place_window(win, 600, 400)
        w, h, x, y = geo(win)
        chk("고르지 않았으면(앱 함수 없음) 주 화면 가운데 - 예전 그대로", inside(MAIN_W, x, y, w, h)
            and x == (1920 - 600) // 2, (w, h, x, y))
        root._poket_win_work = lambda: LEFT_W
        U.place_window(win, 600, 400)
        w, h, x, y = geo(win)
        chk("고른 화면(왼쪽) 가운데", inside(LEFT_W, x, y, w, h) and x == -1920 + (1920 - 600) // 2, (w, h, x, y))
        U.place_window(win, 3000, 2000)
        w, h, x, y = geo(win)
        chk("  그 화면보다 크면 그 화면 안으로 줄인다", inside(LEFT_W, x, y, w, h), (w, h, x, y))
        chk("work_size 도 고른 화면 기준", U.work_size(win)[0] == 1920 - 16, U.work_size(win))
        root._poket_win_work = lambda: None
        U.place_window(win, 600, 400)
        chk("앱 함수가 None(주 화면)이면 주 화면", inside(MAIN_W, *geo(win)[2:], *geo(win)[:2]), geo(win))

        def boom():
            raise RuntimeError("화면 목록을 못 읽었다")
        root._poket_win_work = boom
        U.place_window(win, 600, 400)
        chk("앱 함수가 터져도 주 화면에 뜬다 (창이 안 뜨는 일은 없다)", inside(MAIN_W, *geo(win)[2:], *geo(win)[:2]),
            geo(win))
        win.destroy()

        print("\n=== 6. 배틀 창 (battle_zoom.zoom_open)")

        class Z(BZ.Resizable):
            ZOOM_KIND = "gym"
            ZOOM_W, ZOOM_SCENE, ZOOM_MSG, ZOOM_CMD, ZOOM_MIN_SCENE = 640, 360, 60, 120, 200

            def __init__(self):
                self.root = root
                self.app = types.SimpleNamespace(settings={})

        root._poket_win_work = lambda: LEFT_W
        ww, wh, gx, gy = Z().zoom_open()
        chk("고른 화면(왼쪽) 안에 뜬다", inside(LEFT_W, gx, gy, ww, wh), (ww, wh, gx, gy))
        del root._poket_win_work
        ww, wh, gx, gy = Z().zoom_open()
        chk("고르지 않았으면 주 화면", inside(MAIN_W, gx, gy, ww, wh), (ww, wh, gx, gy))
    finally:
        PLAT.screens, PLAT.screen_works, PLAT.work_area = real
        if hasattr(root, "_poket_win_work"):
            del root._poket_win_work


class FakeApp(object):
    def __init__(self, root, choices):
        self.root = root
        self.settings = dict(config.DEFAULTS)
        self.overlay = None
        self.wild = None
        self.choices = choices
        self.set_to = []

    def screen_choices(self):
        return []

    def win_screen_choices(self):
        return self.choices

    def win_screen_now(self):
        return self.settings.get("winScreen") or "main"

    def set_win_screen(self, value):
        self.set_to.append(value)
        self.settings["winScreen"] = value

    def refresh_tray(self):
        pass

    def set_size(self, px):
        pass


def settings_ui(root):
    from poketdesktop import ui_settings
    from poketdesktop.skins.dp import settings as DPS
    two = WS.choices(SCREENS, WORKS)

    print("\n=== 7. 설정 화면 (기본 테마)")
    chk("기본값은 주 화면", config.DEFAULTS.get("winScreen") == "main", config.DEFAULTS.get("winScreen"))
    app = FakeApp(root, two)
    sw_ = ui_settings.SettingsWindow(app)
    root.update()
    chk("모니터가 둘이면 '창을 띄울 화면' 줄이 있다 (고를 것 셋)", sw_.win_screen is not None
        and [k for k, _n in sw_.win_screen_options] == ["main", "pets", LEFT_KEY], sw_.win_screen_options)
    chk("  처음에는 주 화면이 골라져 있다", sw_.win_screen.get() == "main", sw_.win_screen.get())
    sw_.win_screen.set("pets")
    sw_._set_win_screen()
    chk("  고르면 저장한다", app.set_to == ["pets"] and app.settings["winScreen"] == "pets", app.set_to)
    sw_.reset()
    chk("  기본값으로 되돌리면 주 화면", app.settings.get("winScreen") == "main" and sw_.win_screen.get() == "main",
        (app.settings.get("winScreen"), sw_.win_screen.get()))
    sw_.close()
    one = FakeApp(root, [])
    sw_ = ui_settings.SettingsWindow(one)
    root.update()
    chk("한 대면 줄이 없다", sw_.win_screen is None)
    sw_.close()
    old = types.SimpleNamespace(**{k: v for k, v in vars(FakeApp(root, two)).items()})
    old.screen_choices = lambda: []
    old.refresh_tray = old.set_size = lambda *a: None
    sw_ = ui_settings.SettingsWindow(old)
    root.update()
    chk("앱에 고를 함수가 없어도 (검사용 가짜 앱) 설정 창이 열린다 - 줄만 없다", sw_.win_screen is None)
    sw_.close()

    print("\n=== 7. 설정 화면 (DP 테마)")
    app = FakeApp(root, two)
    app.settings["winScreen"] = LEFT_KEY
    sw_ = DPS.SettingsWindow(app)
    root.update()
    rows = [r for r in sw_.rows if r.get("label") == "창을 띄울 화면"]
    chk("모니터가 둘이면 줄이 있다", len(rows) == 1 and [k for k, _n in rows[0]["choices"]]
        == ["main", "pets", LEFT_KEY], rows and rows[0]["choices"])
    if rows:
        chk("  저장한 화면이 골라져 있다", rows[0]["get"]() == LEFT_KEY, rows[0]["get"]())
        sw_._step(rows[0], 1)
        chk("  ▶ 로 넘기면 다음 것(맨 끝에서 처음으로 - 주 화면)을 저장", app.set_to == ["main"], app.set_to)
        rows[0]["put"]("pets")
        chk("  고르면 저장", app.settings["winScreen"] == "pets", app.settings["winScreen"])
    sw_.close()
    one = FakeApp(root, [])
    sw_ = DPS.SettingsWindow(one)
    root.update()
    chk("한 대면 줄이 없다", not [r for r in sw_.rows if r.get("label") == "창을 띄울 화면"])
    sw_.close()


def main():
    pure()
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    try:
        with_tk(root)
        settings_ui(root)
    finally:
        root.destroy()
    print("\n%d OK, %d FAIL" % (OK, FAIL))
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
