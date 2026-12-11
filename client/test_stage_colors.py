# -*- coding: utf-8 -*-
"""배틀 이름표의 능력 변화를 올라감 · 내려감 빛깔로 (게시판 #1183, 12/11). 진짜 Tk 로 본다.

    python client/test_stage_colors.py

예전에는 '독  공+2  방-1' 이 글 하나 · 빛깔 하나(기본 주황 · DP 계열 파랑)라 무엇이 오르고 내렸는지 한눈에 안 보였다.

  1. stage_text: 0 은 빼고 받은 차례대로, 올라감 · 내려감 빛깔. after 는 앞 글 뒤에 한 조각씩 겹치지 않게 잇고,
     centered 는 묶음째 가운데에. 다시 그리면 옛 조각을 지우고, clear 로 다 지운다. 이어 읽으면 예전 글과 같다.
  2. 관장 · 실시간 배틀 창: 이름표의 능력 변화 조각이 올라감 · 내려감 빛깔. 앞 글(상태 · 테라 · 붙잡힘)은 예전 자리
     그대로. 능력 변화가 없어지면 조각도 없다. 포켓몬이 없으면 조각을 지운다.
  3. 레이드 보스 줄: 상태 · 능력 변화 · 분노가 한 줄 가운데에, 능력 변화만 빛깔.

기본 화면을 본 뒤 DP 계열 테마(dp · pt · bw · emerald · swsh · gs)로 한 번씩 더 돈다 (자식 프로세스).
밝은 이름표(DP · Pt · 에메랄드 · 소드실드 · 금은)는 LIGHT, 어두운 이름표(기본 · BW)는 DARK.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket-test-stage-"))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from common import pokelogic as P                           # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import skins                              # noqa: E402
from poketdesktop import stage_text as STG                  # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402

OK = FAIL = 0
ERRORS = []
SKINS = ("dp", "pt", "bw", "emerald", "swsh", "gs")
DATA = os.path.join(ROOT, "server", "data")
STAGES = {"atk": 2, "def": -1, "spe": 0, "spa": 1}          # 0 은 안 나온다


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def pump(root, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.01)
    return False


def rest(root, sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def texts_fills(cv, ids):
    return [(cv.itemcget(i, "text").strip(), cv.itemcget(i, "fill")) for i in ids
            if cv.type(i) == "text" and cv.itemcget(i, "text").strip()]


# ---------------------------------------------------------------- 1. stage_text
def unit_part(root):
    print("=== 1. stage_text ===")
    chk("bits: 0 은 빼고 받은 차례대로 · 올라감 표시",
        STG.bits(STAGES) == [("공+2", True), ("방-1", False), ("특공+1", True)], STG.bits(STAGES))
    chk("bits: 없거나 비면 빈 목록", STG.bits(None) == [] and STG.bits({}) == [])
    chk("빛깔 짝: 어두운 판 · 밝은 판 모두 올라감 ≠ 내려감, 밝은 판 내려감은 예전 파랑",
        STG.DARK[0] != STG.DARK[1] and STG.LIGHT[0] != STG.LIGHT[1] and STG.LIGHT[1] == "#2860c0")
    cv = tk.Canvas(root, width=600, height=200)
    item = cv.create_text(20, 50, anchor="w", text="", fill="#ffc043", font=(U.FAMILY, U.pt(8), "bold"))
    ids = STG.after(cv, item, "독", STAGES, STG.DARK, tag="t1")
    got = texts_fills(cv, ids)
    chk("after: 앞 글은 item 에 그대로", cv.itemcget(item, "text") == "독" and cv.itemcget(item, "fill") == "#ffc043")
    chk("after: 조각마다 올라감 · 내려감 빛깔",
        got == [("공+2", STG.DARK[0]), ("방-1", STG.DARK[1]), ("특공+1", STG.DARK[0])], got)
    boxes = [cv.bbox(item)] + [cv.bbox(i) for i in ids]
    chk("after: 왼쪽에서 오른쪽으로 겹치지 않게 잇는다",
        all(boxes[k][2] <= boxes[k + 1][0] + 6 and boxes[k][0] < boxes[k + 1][0] for k in range(len(boxes) - 1)), boxes)
    chk("after: 같은 줄 (y 가 같다)", len(set(round(cv.coords(i)[1]) for i in [item] + ids)) == 1)
    chk("이어 읽으면 예전 한 덩이 글과 같다", STG.text_of(cv, item, "t1") == "독  공+2  방-1  특공+1",
        STG.text_of(cv, item, "t1"))
    ids2 = STG.after(cv, item, "", {"def": -2}, STG.DARK, tag="t1")
    chk("다시 그리면 옛 조각은 지우고, 앞 글이 없으면 띄우지 않고 item 자리에서 시작",
        len(cv.find_withtag("t1")) == 1 and cv.itemcget(ids2[0], "text") == "방-2"
        and abs(cv.coords(ids2[0])[0] - 20) < 1, (len(cv.find_withtag("t1")), cv.coords(ids2[0])))
    STG.after(cv, item, "마비", {}, STG.DARK, tag="t1")
    chk("능력 변화가 없으면 조각 없음 · 앞 글만", not cv.find_withtag("t1") and cv.itemcget(item, "text") == "마비")
    STG.after(cv, item, "독", STAGES, STG.DARK, tag="t1")
    STG.clear(cv, "t1")
    chk("clear 로 조각을 다 지운다", not cv.find_withtag("t1"))
    mid = cv.create_text(300, 120, text="", fill="#2860c0", font=(U.FAMILY, U.pt(9)))
    parts = [("독", None)] + STG.stage_parts({"atk": 1, "def": -1}, STG.LIGHT) + [("분노", None)]
    ids3 = STG.centered(cv, mid, None, parts, tag="t2")
    got3 = texts_fills(cv, ids3)
    chk("centered: 차례 · 빛깔 (없는 것은 item 빛깔)",
        got3 == [("독", "#2860c0"), ("공+1", STG.LIGHT[0]), ("방-1", STG.LIGHT[1]), ("분노", "#2860c0")], got3)
    b = cv.bbox("t2")
    chk("centered: 묶음 가운데가 item 의 x", abs((b[0] + b[2]) / 2.0 - 300) <= 2, b)
    chk("centered: item 글은 비운다", cv.itemcget(mid, "text") == "")
    STG.centered(cv, mid, None, [("", None)] + STG.stage_parts({}) + [("", None)], tag="t2")
    chk("centered: 쓸 것이 없으면 조각 없음", not cv.find_withtag("t2"))
    cv.destroy()


# ---------------------------------------------------------------- 2. 관장 · 실시간
def plate(w, who):
    """그 이름표의 능력 변화 조각 [(글, 빛깔)] - 기본은 stg_<who>, DP 계열은 st_<who> 가운데 능력 변화 글."""
    cv = w.cv
    ids = list(cv.find_withtag("stg_" + who)) or list(cv.find_withtag("st_" + who))
    want = ("공", "방", "특공", "특방", "스피드", "명중", "회피")
    return [(t, f) for t, f in texts_fills(cv, ids) if t.startswith(want) and t[-2:-1] in "+-"]


def colors_of(w):
    return getattr(w, "STAGE_COLORS", STG.DARK)


def _rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def warm(c):
    """올라감 빛깔 꼴 - 붉은 기가 푸른 기보다 세다 (테마가 빛깔을 옮겨도 뜻은 남는다: 소드실드는 남색 판에 맞게 밝힌다)."""
    r, _g, b = _rgb(c)
    return r > b + 40


def cool(c):
    r, _g, b = _rgb(c)
    return b > r + 40


def same_meaning(got, want, pal):
    """[(글, 빛깔)] 이 want [(글, 올라갔나)] 와 같은 차례 · 같은 뜻의 빛깔인가. 기본 화면은 빛깔까지 그대로."""
    if [t for t, _f in got] != [t for t, _u in want]:
        return False
    if not os.environ.get("POKET_SKIN"):
        return [f for _t, f in got] == [STG.color(u, pal) for _t, u in want]
    return all((warm(f) if u else cool(f)) for (_t, f), (_t2, u) in zip(got, want))


def plate_checks(name, w, who, root):
    pal = colors_of(w)
    mon = w.shown.get(who)
    chk("%s: 이름표에 포켓몬이 있다" % name, mon is not None)
    if mon is None:
        return
    # 칠한 바로 뒤에 읽는다 - root.update() 를 끼우면 실시간 창의 폴링이 그사이 이름표를 서버 view 로 다시 칠한다
    mon["stages"] = dict(STAGES)
    w._paint_box(who)
    got = plate(w, who)
    chk("%s: 공+2 · 특공+1 은 올라감, 방-1 은 내려감 빛깔" % name,
        same_meaning(got, [("공+2", True), ("방-1", False), ("특공+1", True)], pal), (got, pal))
    mon["stages"] = {}
    w._paint_box(who)
    chk("%s: 능력 변화가 없어지면 조각도 없다" % name, plate(w, who) == [], plate(w, who))
    mon["stages"] = {"spe": -2}
    w._paint_box(who)
    got = plate(w, who)
    chk("%s: 내려감만 있어도" % name, same_meaning(got, [("스피드-2", False)], pal), got)
    mon["stages"] = {}
    w._paint_box(who)


def gym_part(root, dex):
    import test_gym_ui as TG
    from poketdesktop import ui_gym_battle as GB
    print("\n=== 2. 관장 배틀 (%s) ===" % skins.active())
    orig_later = GB.GymBattleWindow.later
    GB.GymBattleWindow.later = lambda self, ms, fn: orig_later(self, max(1, ms // 10), fn)
    gyms = json.load(open(os.path.join(DATA, "gyms.json"), encoding="utf-8"))
    party = [TG.mon(dex, "CHARIZARD", 50, ["FLAMETHROWER", "DRAGONCLAW", "AIRSLASH", "ROOST"], "BLAZE", 11),
             TG.mon(dex, "GARCHOMP", 62, ["EARTHQUAKE", "DRAGONCLAW", "STONEEDGE", "SWORDSDANCE"], "ROUGHSKIN", 12)]
    api = TG.FakeApi(dex, gyms, {"sido": [], "sgg": []}, party)
    app = TG.FakeApp(root, api, dex)
    region = next(t["region"] for t in gyms["trainers"] if t["name"] == "난천")
    b = GB.GymBattleWindow(app, api.gym_start(region))
    pump(root, lambda: not b.busy, 30)
    rest(root, 0.2)
    plate_checks("관장 · 내 이름표", b, "me", root)
    plate_checks("관장 · 상대 이름표", b, "foe", root)
    if not hasattr(b, "_said"):           # 기본 화면: 포켓몬이 없으면 조각을 지운다
        b.shown["me"]["stages"] = dict(STAGES)
        b._paint_box("me")
        keep = b.shown.pop("me")
        b._paint_box("me")
        chk("관장: 이름표가 비면 능력 변화 조각도 지운다", not b.cv.find_withtag("stg_me"))
        b.shown["me"] = keep
        keep["stages"] = {}
        b._paint_box("me")
    try:
        b.close()
    except Exception:                                       # noqa: BLE001
        pass
    GB.GymBattleWindow.later = orig_later


def live_part(root, dex):
    import test_live_ui as TL
    from poketdesktop import ui_live_battle as LUI
    print("\n=== 2. 실시간 배틀 (%s) ===" % skins.active())
    orig_later = LUI.LiveBattleWindow.later
    LUI.LiveBattleWindow.later = lambda self, ms, fn: orig_later(self, max(1, ms // 10), fn)
    api = TL.FakeApi(dex)
    app = TL.FakeApp(root, api, dex)
    w = LUI.LiveBattleWindow(app, api.match())
    pump(root, lambda: not w.busy, 25)
    rest(root, 0.2)
    plate_checks("실시간 · 내 이름표", w, "me", root)
    plate_checks("실시간 · 상대 이름표", w, "foe", root)
    try:
        w.close()
    except Exception:                                       # noqa: BLE001
        pass
    LUI.LiveBattleWindow.later = orig_later


# ---------------------------------------------------------------- 3. 레이드
def raid_part(root, dex):
    import test_raid_ui as TR
    from poketdesktop import ui_raid_battle as RUI
    print("\n=== 3. 레이드 보스 줄 (%s) ===" % skins.active())
    api = TR.FakeApi(dex, n=6, revealed=True)
    room = api.begin()
    app = TR.FakeApp(root, api, dex)
    bw = RUI.RaidBattleWindow(app, room)
    pump(root, lambda: not bw.busy, timeout=25)
    rest(root, 0.2)
    pal = bw.STAGE_COLORS
    target = bw.shown.get(RUI.BOSS) or bw.view.get("boss") or {}
    target["stages"] = {"atk": 1, "def": -1, "acc": 0}
    target["statusKr"] = "독"
    target["raged"] = True
    bw._paint(RUI.BOSS)
    root.update()
    cv = bw.cv
    got = texts_fills(cv, cv.find_withtag("stg_boss"))
    base = cv.itemcget(bw.status_text, "fill")
    chk("보스 줄: 독 · 공+1 · 방-1 · 분노 차례, 능력 변화만 빛깔",
        [t for t, _f in got] == ["독", "공+1", "방-1", "분노"] and got[0][1] == base == got[3][1]
        and same_meaning(got[1:3], [("공+1", True), ("방-1", False)], pal), (got, pal, base))
    b = cv.bbox("stg_boss")
    cx = cv.coords(bw.status_text)[0]
    chk("보스 줄: 묶음 가운데가 그 테마의 줄 자리", b and abs((b[0] + b[2]) / 2.0 - cx) <= 2, (b, cx))
    target["stages"], target["statusKr"], target["raged"] = {}, "", False
    bw._paint(RUI.BOSS)
    chk("보스 줄: 다 풀리면 조각 없음", not cv.find_withtag("stg_boss"))
    try:
        bw.close()
    except Exception:                                       # noqa: BLE001
        pass


def main():
    print("=== 테마: %s ===" % skins.active())
    with open(os.path.join(DATA, "pokedex.json"), encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()

    def on_err(exc, val, tb):
        import traceback
        ERRORS.append("".join(traceback.format_exception(exc, val, tb))[-400:])
    root.report_callback_exception = on_err
    U.init_fonts(root)
    U.apply_theme(root)
    if not os.environ.get("POKET_SKIN"):
        unit_part(root)
    gym_part(root, dex)
    live_part(root, dex)
    raid_part(root, dex)
    rest(root, 0.3)
    chk("화면 콜백 오류 없음", not ERRORS, ERRORS[:2])
    root.destroy()
    print("\n[%s] %d개 통과, %d개 실패" % (skins.active(), OK, FAIL))
    bad = 1 if FAIL else 0
    if not os.environ.get("POKET_SKIN"):
        for key in SKINS:
            env = dict(os.environ, POKET_SKIN=key, POKET_HOME=tempfile.mkdtemp(prefix="poket-test-stage-%s-" % key))
            bad |= subprocess.call([sys.executable, os.path.abspath(__file__)], env=env)
    return bad


if __name__ == "__main__":
    sys.exit(main())
