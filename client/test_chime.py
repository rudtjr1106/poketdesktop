# -*- coding: utf-8 -*-
"""알림 소리 (2.7.6, 게시판 #1366) - 화면도 소리도 없이.

    python client/test_chime.py

소리를 내는 함수(chime._sound)를 갈아 끼워 **무엇을 언제 틀라고 했는지**만 본다. 진짜 소리는 나지 않는다.

  1. 소리 파일: 만들어진다 · 1초 안쪽 · 너무 크지 않다 · 끝이 뚝 끊기지 않는다 · 두 번째에는 다시 안 만든다
  2. 기본은 꺼짐 · 켜면 울린다 · 같은 풀숲 · 같은 집결로는 한 번 · 겹치면 한 번 · 숨기기 중 · 전체 화면이면 조용
  3. 소리를 못 내도 오류가 안 난다 (기록은 한 번만)
  4. 풀숲 · 입질 · 집결 빛기둥이 실제로 부른다 · 숨은 포켓몬은 안 울린다
  5. 설정 줄: 기본 창 · 테마 창 · 켜면 한 번 들려준다
"""
import array
import os
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-chime-")

from poketdesktop import chime, config, fishing, stealth, ui_rift, wild_ui        # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


class App(object):
    def __init__(self, **s):
        self.settings = dict(config.DEFAULTS, **s)
        self.said = []
        self.balls = {}
        self.overlay = object()

    def notify(self, text):
        self.said.append(text)


def fresh():
    chime._last[0] = None
    chime._rang.clear()
    del PLAYED[:]


PLAYED = []
chime._sound = PLAYED.append
noop = lambda *a, **k: None                                             # noqa: E731


def main():
    print("=== 알림 소리 (#1366)")
    p = chime.path()
    w = wave.open(p, "rb")
    pcm = array.array("h", w.readframes(w.getnframes()))
    secs = w.getnframes() / float(w.getframerate())
    w.close()
    chk("1. 소리 파일: 1초 안쪽 · 16비트 한 줄", 0.3 < secs < 1.0 and w.getsampwidth() == 2 and w.getnchannels() == 1, secs)
    top = max(abs(v) for v in pcm) / 32767.0
    chk("   너무 크지 않다 (한도의 30%)", 0.25 < top <= 0.31, top)
    chk("   처음과 끝은 조용하다 (뚝 소리 없음)", abs(pcm[0]) < 50 and max(abs(v) for v in pcm[-20:]) < 50, pcm[-5:])
    at = os.path.getmtime(p)
    chk("   다음에는 만든 것을 쓴다", chime.path() == p and os.path.getmtime(p) == at)

    chk("2. 기본은 꺼짐", config.DEFAULTS["alertSound"] is False and not chime.ring(App(), "grass", 1) and not PLAYED)
    on = App(alertSound=True)
    chk("   켜면 울린다", chime.ring(on, "grass", 1) and PLAYED == [p], PLAYED)
    chime._last[0] -= 60
    chk("   같은 풀숲으로는 다시 안 울린다", not chime.ring(on, "grass", 1) and len(PLAYED) == 1)
    chk("   다음 풀숲은 울린다", chime.ring(on, "grass", 2) and len(PLAYED) == 2)
    chk("   바로 이어 온 입질은 안 울린다 (겹침)", not chime.ring(on, "bite") and len(PLAYED) == 2)
    chime._last[0] -= chime.GAP
    chk("   조금 뒤 입질은 울린다", chime.ring(on, "bite") and len(PLAYED) == 3)
    fresh()
    real = stealth.active, chime.PLAT.fullscreen_busy
    try:
        stealth.active = lambda: True
        chk("   긴급 숨기기 중에는 조용하다", not chime.ring(on, "grass", 5) and not PLAYED)
        stealth.active = lambda: False
        chk("   풀린 뒤에 지나간 것을 뒤늦게 울리지 않는다", not chime.ring(on, "grass", 5) and not PLAYED)
        chime.PLAT.fullscreen_busy = lambda: True
        chk("   전체 화면 앱 · 발표 중에도 조용하다", not chime.ring(on, "grass", 6) and not PLAYED)
    finally:
        stealth.active, chime.PLAT.fullscreen_busy = real

    logs, real_log = [], config.log
    config.log = logs.append

    def broken(_p):
        raise RuntimeError("장치 없음")
    chime._sound = broken
    try:
        chk("3. 소리를 못 내도 오류가 안 난다 · 기록은 한 번", chime.play() is False and chime.play() is False
            and len(logs) == 1, logs)
    finally:
        chime._sound, config.log = PLAYED.append, real_log

    # 4. 풀숲
    def wild(app, src="grass", **row):
        c = wild_ui.WildController.__new__(wild_ui.WildController)
        c.app = app
        c.grass = c.pet = c._said_full = c._peeking = c._hooking = None
        c.wild_id, c._fish_at, c.revealing = None, 0, False
        c._away = c._focusing = c.has_fish = lambda: False
        c.enabled = c.hide_on = lambda: True
        c.clear = c.set_ball_options = c.arm_expiry = c.schedule = noop
        hid = []
        c._start_hide = hid.append
        c.apply({"wild": dict({"id": 7, "state": "grass", "src": src}, **row)})
        return c, hid
    old = wild_ui.GrassPatch, wild_ui.HIDE.kinds
    wild_ui.GrassPatch = lambda *a: object()
    wild_ui.HIDE.kinds = lambda: ["창"]
    try:
        fresh()
        app = App(alertSound=True)
        c, _h = wild(app)
        chk("4. 풀숲이 돋으면 울린다", len(PLAYED) == 1 and c.grass is not None and app.said, (PLAYED, app.said))
        fresh()
        wild(App())
        chk("   꺼 두면 조용하다", not PLAYED)
        _c, hid = wild(App(alertSound=True), src="hide", peek={"num": 25})
        chk("   숨은 포켓몬은 울리지 않는다 (발견하는 놀이)", not PLAYED and len(hid) == 1, (PLAYED, hid))
    finally:
        wild_ui.GrassPatch, wild_ui.HIDE.kinds = old

    # 입질
    fresh()
    f = fishing.FishingController.__new__(fishing.FishingController)
    f.app, f.phase, f._want_bite = App(alertSound=True), "cast", True
    f._cancel = f._after = f._layer = f._hint = f._to_late = noop
    f._begin_bite({"nibbleLeft": 0, "strikeLeft": 0})
    chk("   이미 지나간 입질은 안 울린다", not PLAYED)
    f._begin_bite({"nibbleLeft": 2, "strikeLeft": 5})
    chk("   입질이 오면 울린다", len(PLAYED) == 1 and f.phase == "nibble", (PLAYED, f.phase))

    # 균열 집결
    fresh()
    r = ui_rift.RiftController.__new__(ui_rift.RiftController)
    r.app = App(alertSound=True)
    r.root = type("R", (), {"after": noop, "after_cancel": noop})()
    r.pillar = r.battle = r._pillar_job = None
    r.waiting, r.card, r._card_at = False, {"rally": {}}, 0
    made = type("Pillar", (), {"update": noop, "destroy": noop})
    old = ui_rift._pillar_cls, ui_rift.pillar_card
    ui_rift._pillar_cls = lambda: (lambda *a: made())
    ui_rift.pillar_card = lambda *a, **k: {"session": "rift-2026-12-28-11"}
    try:
        r.check_pillar()
        r.check_pillar()
        chk("   집결 빛기둥이 서면 한 번 울린다", len(PLAYED) == 1, PLAYED)
        chime._last[0] -= 60
        r._drop_pillar()
        r.check_pillar()
        chk("   같은 집결의 빛기둥이 다시 서도 안 울린다", len(PLAYED) == 1 and r.pillar is not None, PLAYED)
    finally:
        ui_rift._pillar_cls, ui_rift.pillar_card = old

    # 5. 설정 줄 (기본 창 · 테마 창이 같은 함수로 끼운다)
    import inspect
    import tkinter as tk
    from poketdesktop import ui_settings as US
    from poketdesktop.skins.dp import settings as DPS
    old_var = tk.BooleanVar
    tk.BooleanVar = lambda value=False: type("V", (), {"v": value, "get": lambda self: self.v,
                                                       "set": lambda self, v: setattr(self, "v", v)})()
    try:
        fresh()
        w = US.SettingsWindow.__new__(US.SettingsWindow)
        w.app = App()
        w.app.refresh_tray = w._save = noop
        rows = w._with_sound([(None, "풀숲", "showGrass", "", noop), (None, "알림", "notifyImportant", "", noop)])
        chk("5. '알림 소리' 줄이 알림 줄 바로 위에 끼워진다 · 처음은 꺼짐", [r[2] for r in rows]
            == ["showGrass", "alertSound", "notifyImportant"] and rows[1][0].get() is False, [r[2] for r in rows])
        var, _l, key, _n, how = rows[1]
        var.set(True)
        how(key, var)
        chk("   켜면 설정에 적고 한 번 들려준다", w.app.settings["alertSound"] is True and len(PLAYED) == 1, PLAYED)
        var.set(False)
        how(key, var)
        chk("   끄면 조용히 적기만", w.app.settings["alertSound"] is False and len(PLAYED) == 1, PLAYED)
    finally:
        tk.BooleanVar = old_var
    chk("   기본 창과 테마 창이 다 그 줄을 쓴다", "_with_sound(" in inspect.getsource(US.SettingsWindow._checks)
        and "_with_sound(" in inspect.getsource(DPS.SettingsWindow._rows))

    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
