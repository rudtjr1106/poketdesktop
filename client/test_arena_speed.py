# -*- coding: utf-8 -*-
"""대전 다시 보기 빠르기 (게시판 #1096 - 랭크전을 매일 스무 판씩 보는데 시간이 오래 걸린다).

    python client/test_arena_speed.py

재생 위의 '대전 다시 보기 ×' 판에 빠르기 단추가 붙는다. 누를 때마다 1배 -> 2배 -> 4배 -> 1배, 다음 판도 그 빠르기.

  1. 설정 값 (config.arena_speed): 기본 1 · 이상한 값은 1
  2. 판의 단추: '1배속' 으로 시작 · 누를 때마다 다음 배수 · on_speed 가 없으면 단추가 없다
  3. 투기장(1:1 · 2:2)이 빠르기를 쓴다: 기다리는 간격(60ms 넘는 after)만 줄이고 그리는 틱(33ms)은 그대로 · 걸음 수 ·
     기술 연출의 시계 (재생 중에 바꿔도 시계가 이어진다 - 연출이 튀지 않는다) · 1배면 예전과 똑같다
  4. 단추를 누르면 설정에 남는다 (다음 판도) · 진짜 투기장을 열고 닫아도 예약 · 창이 안 남는다
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket-arena-speed-"))

import tkinter as tk                                        # noqa: E402

from poketdesktop import arena as A                         # noqa: E402
from poketdesktop import arena_double as AD                 # noqa: E402
from poketdesktop import config                             # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
import test_arena_close as TC                               # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


class Clock(object):
    """arena 모듈이 보는 time 대신 (연출 시계를 정확히 잰다 - CI 기기는 sleep 이 늘어난다)."""

    def __init__(self):
        self.t = 1000.0                       # 초

    def monotonic(self):
        return self.t

    def tick(self, sec):
        self.t += sec


class SpeedApp(TC.FakeApp):
    def __init__(self, root, speed=None):
        TC.FakeApp.__init__(self, root)
        self.settings = {} if speed is None else {"arenaSpeed": speed}


def main():
    print("=== 1. 설정 값 ===")
    chk("기본은 1배", config.arena_speed({}) == 1 and config.arena_speed(None) == 1
        and config.DEFAULTS.get("arenaSpeed") == 1)
    chk("2배 · 4배", config.arena_speed({"arenaSpeed": 2}) == 2 and config.arena_speed({"arenaSpeed": "4"}) == 4)
    chk("이상한 값은 1배", config.arena_speed({"arenaSpeed": 3}) == 1 and config.arena_speed({"arenaSpeed": "x"}) == 1)

    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    try:
        print("\n=== 2. 그만 보기 판의 빠르기 단추 ===")
        got = []
        sp = A.StopPlate(root, (900, 500, 1400, 760), (0, 0, 1920, 1040), lambda: None, speed=1,
                         on_speed=got.append)
        chk("'1배속' 으로 시작", sp.speed_lbl is not None and sp.speed_lbl.cget("text") == "1배속",
            sp.speed_lbl and sp.speed_lbl.cget("text"))
        seq = []
        end = time.time() + 5                           # 떠서 그려진 뒤에 누른다 (안 뜬 창에 보낸 첫 클릭은 윈도우가 버린다)
        while time.time() < end and not sp.speed_lbl.winfo_viewable():
            root.update()
            time.sleep(0.01)
        root.update()
        for _ in range(3):
            sp.speed_lbl.event_generate("<Button-1>")
            root.update()
            seq.append(sp.speed_lbl.cget("text"))
        chk("누를 때마다 2배 -> 4배 -> 1배", seq == ["2배속", "4배속", "1배속"] and got == [2, 4, 1], (seq, got))
        sp.close()
        plain = A.StopPlate(root, (900, 500, 1400, 760), (0, 0, 1920, 1040), lambda: None)
        chk("on_speed 가 없으면 단추가 없다 (예전 판 그대로)", plain.speed_lbl is None)
        plain.close()

        print("\n=== 3. 투기장이 빠르기를 쓴다 ===")
        asked = []
        real_after = root.after

        def spy(ms, fn=None, *a):
            asked.append(ms)
            return real_after(ms, fn, *a) if fn else real_after(ms)
        one = A.Arena(SpeedApp(root), TC.VIEW)
        chk("1배: 연출 시계를 따로 안 둔다 (예전과 똑같다)", one.speed == 1 and "fx_clock" not in one.__dict__)
        four = A.Arena(SpeedApp(root, 4), TC.VIEW)
        chk("4배: 설정에서 읽는다 · 연출 시계를 둔다", four.speed == 4 and callable(four.__dict__.get("fx_clock")))
        root.after = spy
        try:
            del asked[:]
            one.after(240, lambda: None)
            one.after(33, lambda: None)
            four.after(240, lambda: None)
            four.after(33, lambda: None)
            four.after(80, lambda: None)
        finally:
            root.after = real_after
        chk("기다리는 간격만 줄인다 (240 -> 60, 80 -> 30) · 그리는 틱 33 은 그대로", asked == [240, 33, 60, 33, 30], asked)
        clock = Clock()
        A.time = clock                         # 연출 시계만 흉내 낸 시계로 (sleep 없이 정확히)
        try:
            four.set_speed(4)                  # 흉내 낸 시계에서 다시 잡는다
            t0 = four.fx_clock()
            clock.tick(0.05)
            d4 = four.fx_clock() - t0
            chk("4배: 연출 시계가 네 배로 간다 (50ms -> 200)", abs(d4 - 200) < 1e-6, d4)
            four.set_speed(1)
            t1 = four.fx_clock()
            chk("빠르기를 바꿔도 시계가 이어진다 (튀지 않는다)", abs(t1 - (t0 + d4)) < 1e-6, t1 - (t0 + d4))
            clock.tick(0.05)
            d1 = four.fx_clock() - t1
            chk("  1배로 돌리면 제 속도 (50ms -> 50)", abs(d1 - 50) < 1e-6, d1)
        finally:
            A.time = time
        chk("단추로 바꾸면 설정에 남는다 (다음 판도)", four.app.settings.get("arenaSpeed") == 1)
        four.set_speed(2)
        chk("  2배로 바꾸면 2", four.app.settings.get("arenaSpeed") == 2 and four.speed == 2)
        one.set_speed(4)
        chk("1배로 연 판도 도중에 빠르게 할 수 있다 (연출 시계가 그때 생긴다)", callable(one.__dict__.get("fx_clock"))
            and one.speed == 4)

        # 걸음: 빠르기만큼 걸음 수가 준다 (한 걸음 33ms 는 그대로)
        class Pet(object):
            fw = fh = 40
            x = y = 0.0
            walked = 0.0
            state = "idle"

            def turn_to(self, *_a):
                pass

            def place(self):
                pass
        steps = {}
        for n in (1, 4):
            ar = A.Arena(SpeedApp(root, n), TC.VIEW)
            p = Pet()
            cnt = [0]
            real = ar.after

            def counting(ms, fn, real=real, cnt=cnt):
                cnt[0] += 1
                return real(ms, fn)
            ar.after = counting
            done = []
            ar._walk(p, 400, 300, 1320, lambda: done.append(1))
            end = time.time() + 3
            while not done and time.time() < end:
                root.update()
            steps[n] = cnt[0]
        chk("걸음: 4배면 걸음 수가 4분의 1 (1320ms = 40걸음 -> 10걸음)", steps == {1: 39, 4: 9}, steps)

        print("\n=== 2:2 투기장 ===")
        dbl = AD.ArenaDouble(SpeedApp(root, 2), {"id": 2, "events": [{"t": "teams", "me": [], "foe": []}]})
        dbl.fx_speed = 1.5
        clock = Clock()
        A.time = clock
        try:
            dbl.set_speed(2)
            t0 = dbl.fx_clock()
            clock.tick(0.05)
            d = dbl.fx_clock() - t0
        finally:
            A.time = time
        chk("2:2: 연출 시계 = 빠르기 2 x 판 줄이기 1.5 (= 3배, 50ms -> 150)", abs(d - 150) < 1e-6, d)
        chk("  2:2 는 제 fx_clock 을 그대로 쓴다 (빠르기로 덮지 않는다)", "fx_clock" not in dbl.__dict__)

        print("\n=== 4. 진짜로 열고 닫는다 ===")
        base_after, base_tops = TC.pending(root), len(TC.toplevels(root))
        app = SpeedApp(root, 2)
        calls = []
        ar = A.Arena(app, TC.VIEW, on_done=lambda: calls.append(1))
        app.arena = ar
        ar.start()
        TC.spin(root)
        chk("판에 '2배속' 이 보인다", ar.stop_plate is not None and ar.stop_plate.speed_lbl.cget("text") == "2배속")
        ar.stop_plate.speed_lbl.event_generate("<Button-1>")
        root.update()
        chk("누르면 4배속 · 투기장도 4배", ar.speed == 4 and app.settings["arenaSpeed"] == 4)
        ar.stop_plate.x.event_generate("<Button-1>")
        TC.spin(root, 20)
        chk("닫으면 판 · 레이어 창이 안 남는다", len(TC.toplevels(root)) == base_tops, len(TC.toplevels(root)))
        chk("  after 예약도 안 남는다", TC.pending(root) <= base_after, (TC.pending(root), base_after))
        chk("  끝났다고 한 번만 알린다", calls == [1], calls)
    finally:
        root.destroy()
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
