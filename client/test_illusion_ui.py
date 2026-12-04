# -*- coding: utf-8 -*-
"""일루전 화면 검사 (2.6.3, 게시판 #1135).

    python client/test_illusion_ui.py

**창을 진짜로 띄운다** (관장 · 실시간 배틀 창). 서버는 안 띄운다 - 가짜 api 가 서버와 같은 엔진을 이 프로세스에서 돌린다
(test_gym_ui · test_live_ui 의 가짜를 그대로 빌린다).

  1. 관장 배틀 창: 조로아크가 둔갑한 이름 · 번호로 선다 (판 상태의 진짜 이름 칸 대신 disguise). 판 상태로 다시 맞춰도
     (sync_view) 둔갑이 안 풀린다. 맞으면 진짜 이름 · 번호 · 특성으로 돌아간다.
  2. 실시간 배틀 창: 같은 것 (서버 값으로 맞추기 sync 는 폴링마다 돈다).
  3. 투기장(랭크 다시 보기): 링에 서는 선수가 둔갑했으면 갈아입히고, 둔갑이 없는 판(옛 로그)에는 아무것도 안 한다.
"""
import json
import os
import random
import sys
import tempfile

os.environ.setdefault("POKET_HOME", os.path.join(tempfile.gettempdir(), "poket-test-illusion"))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from common import live_battle as LB                        # noqa: E402
from common import pokelogic as P                           # noqa: E402
from common import trainer_battle as TB                     # noqa: E402
from poketdesktop import arena as AR                        # noqa: E402
from poketdesktop import mega_fx                            # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import ui_gym_battle as GB                # noqa: E402
from poketdesktop import ui_live_battle as LUI              # noqa: E402
import test_gym_ui as TG                                    # noqa: E402
import test_live_ui as TL                                   # noqa: E402

DATA = os.path.join(ROOT, "server", "data")
OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def gym_mon(dex, species, moves, ability, mid):
    return TG.mon(dex, species, 50, moves, ability, mid)


def t_관장(root, dex):
    print("=== 관장 배틀 창 ===")
    gyms = {"trainers": [], "regions": {}}
    party = [gym_mon(dex, "ZOROARK", ["GROWL", "TACKLE"], "ILLUSION", 21),
             gym_mon(dex, "SNORLAX", ["TACKLE"], "THICKFAT", 22),
             gym_mon(dex, "GENGAR", ["LICK"], "CURSEDBODY", 23)]
    api = TG.FakeApi(dex, gyms, {"sgg": []}, party)
    app = TG.FakeApp(root, api, dex)
    trainer = {"id": "t", "name": "시험", "role": "관장", "sprite": "t", "level": 50,
               "team": [{"species": "BLISSEY", "level": 50, "moves": ["TACKLE"], "ability": "NATURALCURE",
                         "iv": 31, "evs": {}, "nature": "HARDY", "gender": "F"}]}
    api.tb = TB.TrainerBattle(dex, party, trainer, random.Random(3))
    api.region = "t"
    b = GB.GymBattleWindow(app, api._out(api.tb.start()))
    chk("시작 연출이 끝난다", TG.pump(root, lambda: not b.busy, 30), b.busy)
    me = b.shown.get("me") or {}
    chk("내 조로아크가 팬텀의 이름 · 번호로 선다", me.get("name") == "팬텀" and me.get("num") == 94
        and "disguise" not in me, (me.get("name"), me.get("num")))
    chk("이름표도 팬텀", b.cv.itemcget(b.box["me"]["name"], "text").startswith("팬텀"),
        b.cv.itemcget(b.box["me"]["name"], "text"))
    b.sync_view(api.tb.view())
    chk("판 상태로 다시 맞춰도 그대로 (sync_view)", (b.shown.get("me") or {}).get("name") == "팬텀")
    out = api.gym_act(1, "move", "GROWL")
    chk("이번 턴에 일루전이 풀린다 (엔진)", any(e.get("t") == "illusion" for e in out["events"]),
        [e.get("t") for e in out["events"]])
    b.play(out["events"], out)
    chk("재생이 끝난다", TG.pump(root, lambda: not b.busy, 30), b.busy)
    me = b.shown.get("me") or {}
    chk("진짜 모습으로 돌아간다 (조로아크 · 571)", me.get("name") == "조로아크" and me.get("num") == 571,
        (me.get("name"), me.get("num")))
    chk("특성이 보인다", me.get("abilityKr") == "일루전", me.get("abilityKr"))
    try:
        b.close()
    except Exception:                                       # noqa: BLE001
        pass


def t_실시간(root, dex):
    print("\n=== 실시간 배틀 창 ===")
    api = TL.FakeApi(dex)
    a = [TL.mon(dex, "ZOROARK", ["GROWL", "TACKLE"], 31), TL.mon(dex, "SNORLAX", ["TACKLE"], 32)]
    for m in a:
        m["ability"] = "ILLUSION" if m["species"] == "ZOROARK" else m.get("ability")
    bt = [TL.mon(dex, "BLISSEY", ["TACKLE"], 33)]
    api.lb = LB.LiveBattle(dex, (1, "나", a), (2, "상대", bt), rng=random.Random(4))
    api.events = api.lb.start()
    app = TL.FakeApp(root, api, dex)
    w = LUI.LiveBattleWindow(app, api.match())
    chk("시작 연출이 끝난다", TL.pump(root, lambda: not w.busy, 30), w.busy)
    me = w.shown.get("me") or {}
    chk("내 조로아크가 잠만보의 이름 · 번호로 선다", me.get("name") == "잠만보" and me.get("num") == 143,
        (me.get("name"), me.get("num")))
    w.sync(api.match())
    chk("폴링으로 다시 맞춰도 그대로 (sync)", (w.shown.get("me") or {}).get("name") == "잠만보")
    api.lb.choose("a", "move", "GROWL")
    api.lb.choose("b", "move", "TACKLE")
    api.events = api.lb.resolve()
    chk("이번 턴에 일루전이 풀린다 (엔진)", any(e.get("t") == "illusion" for e in api.events))
    # 창이 폴링(_poll)으로 새 일을 받아 재생한다
    TL.pump(root, lambda: not w.busy and (w.shown.get("me") or {}).get("name") == "조로아크", 40)
    me = w.shown.get("me") or {}
    chk("진짜 모습으로 돌아간다 (조로아크 · 571)", me.get("name") == "조로아크" and me.get("num") == 571,
        (me.get("name"), me.get("num")))
    try:
        w.close()
    except Exception:                                       # noqa: BLE001
        pass


def t_투기장():
    print("\n=== 투기장 (랭크 다시 보기) ===")
    calls = []
    orig = (mega_fx.disguise, mega_fx.untransform)
    mega_fx.disguise = lambda host, pet, look: (calls.append(("disguise", look.get("num"))),
                                                setattr(pet, "disguise_num", look.get("num")))
    mega_fx.untransform = lambda ov, pet: (calls.append(("untransform", None)), setattr(pet, "disguise_num", None))
    try:
        class Pet(object):
            down = False

        class Host(object):
            app = None

        pet = Pet()
        host = Host()
        host._pet_at = lambda side, i: pet
        AR.Arena._disguise(host, "me", 0, {"num": 94, "name": "팬텀"})
        chk("둔갑했으면 갈아입힌다", calls == [("disguise", 94)], calls)
        AR.Arena._disguise(host, "me", 0, {"num": 94, "name": "팬텀"})
        chk("연전: 이미 입었으면 다시 안 입는다", calls == [("disguise", 94)], calls)
        AR.Arena._disguise(host, "me", 0, None)
        chk("이번에는 둔갑이 없다 - 되돌린다", calls[-1] == ("untransform", None), calls)
        n = len(calls)
        AR.Arena._disguise(host, "me", 0, None)
        chk("옛 로그(disguise 없음)에는 아무것도 안 한다", len(calls) == n, calls)
    finally:
        mega_fx.disguise, mega_fx.untransform = orig


def main():
    with open(os.path.join(DATA, "pokedex.json"), encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    errors = []

    def on_err(exc, val, tb):
        import traceback
        errors.append("".join(traceback.format_exception(exc, val, tb))[-400:])
    root.report_callback_exception = on_err
    orig_later = GB.GymBattleWindow.later
    GB.GymBattleWindow.later = lambda self, ms, fn: orig_later(self, max(1, ms // 10), fn)
    t_관장(root, dex)
    t_실시간(root, dex)
    t_투기장()
    TG.pump(root, lambda: False, 0.5)
    chk("콜백 예외가 없다", not errors, errors[:2])
    try:
        root.destroy()
    except tk.TclError:
        pass
    print()
    print("======================================================")
    print("  합계  OK %d   FAIL %d" % (OK, FAIL))
    print("======================================================")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
