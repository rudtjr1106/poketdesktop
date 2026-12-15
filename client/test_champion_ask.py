# -*- coding: utf-8 -*-
"""독도 도전 받기 (설정 championAsk, 12/13 게시판 '업무 중에 거절해도 독도 도전 창이 계속 뜬다') - 화면 없이.

    python client/test_champion_ask.py

  1. 기본은 켜짐 (예전과 같다)
  2. 끄면 독도 도전이 와도 묻는 창 없이 거절한다 · 같은 초대를 두 번 거절하지 않는다
  3. 켜 두면 예전처럼 묻는다 · 친구 실시간 배틀 초대는 설정과 상관없이 묻는다
  4. 설정 창 두 곳(기본 · DP 계열)에 같은 줄 · 바꾸면 저장하고 서버에 알린다 (PUT /api/champion/ask)
  5. 꺼 둔 채 켜면(로그인 뒤) 서버에 다시 알린다 · 켜 둔 것은 안 보낸다 (옛 서버를 두드리지 않게)
"""
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-champion-ask-")

from poketdesktop import app as APP                         # noqa: E402
from poketdesktop import config                             # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def _now(root, fn, on_done):
    """run_async 를 그 자리에서 (스레드 · Tk 없이)."""
    try:
        r, e = fn(), None
    except Exception as ex:                                 # noqa: BLE001
        r, e = None, ex
    on_done(r, e)


APP.run_async = _now


class Api(object):
    def __init__(self):
        self.calls = []

    def live_answer(self, mid, ok):
        self.calls.append(("answer", mid, ok))
        return {"id": mid, "state": "done"}

    def champion_ask(self, on):
        self.calls.append(("ask", on))
        return {"ask": on}


def make_app(on):
    a = APP.App.__new__(APP.App)
    a.root = None
    a.api = Api()
    a.settings = dict(config.DEFAULTS, championAsk=on)
    a._live_asking = False
    a._live_told = None
    a.live_battle = None
    a.notes = []
    a.notify = lambda text: a.notes.append(text)
    a.opened = []
    a.open_live_battle = lambda m: a.opened.append(m)
    return a


def main():
    print("=== 독도 도전 받기 (12/13)")
    chk("1. 기본은 켜짐", config.DEFAULTS.get("championAsk") is True)

    asked = []
    orig = APP.PLAT.activate
    APP.PLAT.activate = lambda: None
    from poketdesktop import ui_box
    orig_confirm = ui_box.confirm
    ui_box.confirm = lambda *a, **k: asked.append(a[1:3]) or False
    try:
        a = make_app(False)
        a._ask_live({"id": 7, "kind": "champion", "foeName": "가람"})
        chk("2. 끄면 묻는 창이 안 뜬다", asked == [], asked)
        chk("   서버에 거절을 보낸다", a.api.calls == [("answer", 7, False)], a.api.calls)
        a._ask_live({"id": 7, "kind": "champion", "foeName": "가람"})
        chk("   같은 초대를 또 받아도 한 번만", a.api.calls == [("answer", 7, False)], a.api.calls)
        chk("   알림 글도 없다", a.notes == [], a.notes)
        a._ask_live({"id": 8, "kind": "live", "foeName": "친구"})
        chk("3. 친구 실시간 배틀 초대는 꺼 두어도 묻는다", len(asked) == 1 and asked[0][0] == "실시간 배틀", asked)

        b = make_app(True)
        b._ask_live({"id": 9, "kind": "champion", "foeName": "나래"})
        chk("   켜 두면 예전처럼 묻는다", len(asked) == 2 and asked[1][0] == "챔피언리그 · 독도"
            and "나래" in asked[1][1], asked)
        chk("   (창에서 거절 -> 서버에 거절)", b.api.calls == [("answer", 9, False)], b.api.calls)
        c = make_app(None)
        del c.settings["championAsk"]
        c._ask_live({"id": 10, "kind": "champion", "foeName": "다솜"})
        chk("   설정 파일에 없으면(옛 설정) 켜짐으로 본다", len(asked) == 3, asked)
    finally:
        APP.PLAT.activate = orig
        ui_box.confirm = orig_confirm

    for rel in ("poketdesktop/ui_settings.py", "poketdesktop/skins/dp/settings.py"):
        s = open(os.path.join(HERE, rel), encoding="utf-8").read()
        chk("4. 설정 창 %s: '독도 도전 받기' · championAsk · _toggle_champion_ask" % rel.split("/")[-2 if "skins" in rel else -1],
            "독도 도전 받기" in s and '"championAsk"' in s and "self._toggle_champion_ask" in s
            and 's.get("championAsk", True) is not False' in s)
    from poketdesktop import ui_settings as US
    w = US.SettingsWindow.__new__(US.SettingsWindow)
    sapp = make_app(True)
    sapp.refresh_tray = lambda: None
    synced = []
    sapp.champion_ask_sync = lambda on=None: synced.append(on)
    w.app = sapp
    saved = []
    w._save = lambda: saved.append(dict(sapp.settings))
    w._toggle_champion_ask("championAsk", types.SimpleNamespace(get=lambda: False))
    chk("   끄면 저장하고 서버에 '받지 않음'", saved and saved[-1]["championAsk"] is False and synced == [False],
        (saved, synced))
    w._toggle_champion_ask("championAsk", types.SimpleNamespace(get=lambda: True))
    chk("   켜면 저장하고 서버에 '받음'", saved[-1]["championAsk"] is True and synced == [False, True], (saved, synced))

    d = make_app(False)
    d.champion_ask_sync()
    chk("   champion_ask_sync() 는 설정 값을 보낸다", d.api.calls == [("ask", False)], d.api.calls)
    d.api.champion_ask = lambda on: (_ for _ in ()).throw(RuntimeError("404"))
    try:
        d.champion_ask_sync(True)
        chk("   옛 서버(404)여도 조용히 넘어간다", d.notes == [], d.notes)
    except Exception as e:                                  # noqa: BLE001
        chk("   옛 서버(404)여도 조용히 넘어간다", False, e)

    src = open(os.path.join(HERE, "poketdesktop", "app.py"), encoding="utf-8").read()
    start = src[src.index("    def start_ui(self):"):]
    start = start[:start.index("\n    def ", 10)]
    chk("5. 꺼 둔 채 켜면 서버에 다시 알린다 (start_ui)",
        'self.settings.get("championAsk", True) is False' in start and "self.champion_ask_sync(False)" in start)
    api_src = open(os.path.join(HERE, "poketdesktop", "api.py"), encoding="utf-8").read()
    chk("   api.champion_ask -> PUT /api/champion/ask {on}",
        '"PUT", "/api/champion/ask", {"on": bool(on)}' in api_src)

    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
