# -*- coding: utf-8 -*-
"""투기장 더블 (랭크 2:2 다시 보기, arena_double.ArenaDouble) - 진짜 Tk 창으로.

    python client/test_arena_double.py

엔진(common.double_battle)으로 판을 몇 개 돌려, 서버가 주는 것과 같은 로그(teams + 엔진의 일 + match 를
view_log 로 내 쪽으로 뒤집은 것)를 **끝까지** 재생한다. 진짜 Overlay 에 만든 도트 그림(점 하나)을 물려서
상대 · 내 쪽 도트가 진짜 창(ArenaPet)으로 선다. 시간 상수만 줄여서 빨리 돈다.

  1. 네 마리가 링 가운데의 서로 다른 자리(me0 · me1 · foe0 · foe1)에 선다 - 내 쪽은 왼쪽, 상대는 오른쪽
  2. 자리마다 이름표에 이름 · 체력이 적힌다 (캔버스 글자까지)
  3. 쓰러지면 도트가 숨고 이름표가 꺼진다 / 다음 선수가 **같은 자리**로 나온다
  4. 사이드체인지는 두 자리를 맞바꾼다
  5. 끝난 뒤의 체력이 로그의 마지막 체력과 같다 (자리 -> 명단 번호를 로그만 보고 따로 따라가서 견준다)
  6. on_done 은 한 번 / cleanup() 을 더 불러도 안전 / 화면 잠금 · 이름표 막음이 풀린다 /
     창 · after 예약이 안 남는다 / Tk 콜백 오류 · 재생 오류 기록이 없다
  7. b 시점 · 바탕화면 도트가 명단과 같은 판(그 도트가 싸우고 제자리로) · 턴 제한 무승부 · 도트를 못 만든 판 ·
     재생 중 × 로 끄기
"""
import json
import os
import random
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket-arena-double-"))

import tkinter as tk                                        # noqa: E402

from PIL import Image, ImageDraw                            # noqa: E402

from common import double_battle as D                       # noqa: E402
from common import live_battle as LB                        # noqa: E402
from common import party_battle as PB                       # noqa: E402
from common import pokelogic as P                           # noqa: E402
from poketdesktop import arena as A                         # noqa: E402
from poketdesktop import arena_double as AD                 # noqa: E402
from poketdesktop import battle_fx as FX                    # noqa: E402
from poketdesktop import config                             # noqa: E402
from poketdesktop import overlay as OV                      # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402

OK = FAIL = 0
DEX = None
LOGS = []          # config.log 로 남은 것 (재생 오류 · 연출 실패를 잡는다)
FX_RUNS = []       # 만들어진 기술 연출 (무대 이름, (쓴 자리, 맞는 자리))
ERRORS = []        # Tk 콜백 오류


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


# ---------------------------------------------------------------- 판 만들기 (엔진)
def mon(species, moves, bulky=False, level=50):
    m = P.make_pokemon(DEX.get(species), 100, random.Random(1), shiny_rate=10 ** 9)
    m["ivs"] = dict((s, 31) for s in P.STATS)
    m["evs"] = dict((s, 0) for s in P.STATS)
    if bulky:
        m["evs"].update({"hp": 252, "def": 252, "spd": 252})
    m["nature"] = "HARDY"
    m["held"] = None
    m["moves"] = list(moves)
    return LB.leveled(m, level)


def simulate(a, b, seed=5, turns=150):
    """서버(double_ai.simulate)와 같은 a 시점의 날 로그: teams + start() + resolve()... + match."""
    db = D.DoubleBattle(DEX, (1, "가", a), (2, "나", b), rng=random.Random(seed), max_turns=turns)
    ev = list(db.start())
    n = 0
    while not db.over and n < 500:
        for w in ("a", "b"):
            if db.can_act(w):
                db.choose(w, "picks", db.auto_choice(w)[1])
        ev += db.resolve()
        n += 1
    teams = {"t": "teams", "me": [PB._side_view(f) for f in db.side("a").team],
             "foe": [PB._side_view(f) for f in db.side("b").team]}
    winner = {"a": "me", "b": "foe"}.get(db.result, "draw")
    return [teams] + ev + [{"t": "match", "winner": winner, "turns": db.turn}]


def view_of(raw, who="a", rp=12):
    evs = D.view_log(raw, who)
    win = evs[-1].get("winner")
    return {"id": 77, "kind": "double", "result": {"me": "win", "foe": "lose"}.get(win, "draw"),
            "turns": evs[-1].get("turns"), "events": evs,
            "me": {"name": "가" if who == "a" else "나"},
            "foe": {"name": "나" if who == "a" else "가", "tierKr": "골드 II", "guild": "독도", "title": "새내기"},
            "reward": 0, "levelCap": 50, "rpDelta": rp if win == "me" else -rp, "rp": 1500, "practice": False}


def expected_hp(evs):
    """로그만 보고 (편, 명단 번호) -> 마지막 체력. 화면과 따로 자리를 따라간다."""
    at, out = {}, {}

    def put(key, hp):
        if key in at:
            out[(AD.side_of(key), at[key])] = hp
    for e in evs:
        t, k = e.get("t"), e.get("at")
        if t == "switch":
            at[k] = e["slot"]
            out[(AD.side_of(k), e["slot"])] = (e.get("mon") or {}).get("hp")
        elif t == "recall":
            at.pop(k, None)
        elif t == "swap" and e.get("to"):
            at[k], at[e["to"]] = at.get(e["to"]), at.get(k)
        elif t == "faint":
            put(k, 0)
            at.pop(k, None)
        elif t == "hit" and "hp" in e:
            put(e.get("to"), e["hp"])
        elif t in ("chip", "heal", "recoil") and "hp" in e:
            put(k, e["hp"])
    return out


def names_of(evs):
    return sorted(set((e.get("mon") or {}).get("num") for e in evs if e.get("t") == "switch")
                  | set(m.get("num") for e in evs if e.get("t") == "teams" for m in e["me"] + e["foe"]))


# ---------------------------------------------------------------- 가짜 앱 · 바탕화면
COLORS = [(220, 60, 60), (60, 160, 220), (90, 200, 90), (230, 190, 50), (180, 90, 220), (240, 130, 40)]


def dot(num):
    p = os.path.join(os.environ["POKET_HOME"], "dot%d.png" % num)
    if not os.path.exists(p):
        im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(im).rectangle([6, 4, 25, 27], fill=COLORS[num % len(COLORS)] + (255,))
        im.save(p)
    return p


class FakeApp(object):
    def __init__(self, root, ov):
        self.root = root
        self.dex = DEX
        self.api = None
        self.overlay = ov
        self.arena = None
        self.said = []

    def notify(self, m):
        self.said.append(m)


class NoPetOverlay(object):
    """도트를 하나도 못 만드는 바탕화면 (test_arena_close 의 것과 같다) - 그래도 끝까지 돌아야 한다."""

    def __init__(self):
        self.pets, self.extra = {}, []
        self.locked, self.hidden = False, False
        self.settings = {"targetHeight": 48}
        self._names_block = 0

    def area(self):
        return (900, 500, 1400, 760)

    def block_names(self):
        self._names_block += 1

    def release_names(self):
        self._names_block -= 1

    def make(self, mon, cls=None):
        return None


def overlay_with(root, nums, desk=None):
    """진짜 Overlay. 도트 그림은 점 하나짜리 (nums 전부). desk 는 바탕화면에 미리 세울 [(번호, 이름)]."""
    settings = dict(config.DEFAULTS)
    ov = OV.Overlay(root, settings)
    paths = dict(((n, False), dot(n)) for n in nums if n)
    mons = [{"id": i + 1, "num": n, "shiny": False,
             "info": {"name": name, "species": str(n), "level": 50, "types": []}}
            for i, (n, name) in enumerate(desk or [])]
    ov.sync(mons, paths)
    root.update()
    return ov


def pending(root):
    return len([x for x in root.tk.call("after", "info")])


def toplevels(root):
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]


def feet(pet):
    return (pet.x + pet.fw / 2.0, pet.y + pet.fh)


def near(a, b, tol=1.5):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


# ---------------------------------------------------------------- 재생 하나
def play(root, tag, view, desk=None, no_pets=False, stop_after=None, timeout=120):
    print("=== %s ===" % tag)
    evs = view["events"]
    ov = NoPetOverlay() if no_pets else overlay_with(root, names_of(evs), desk)
    app = FakeApp(root, ov)
    desk_pets = list(ov.pets.values())
    home = dict((id(p), (p.x, p.y)) for p in desk_pets)
    base_after, base_tops = pending(root), len(toplevels(root))
    n_logs, n_err = len(LOGS), len(ERRORS)
    calls = []
    ar = AD.ArenaDouble(app, view, on_done=lambda: calls.append(1))
    app.arena = ar
    seen = {"first": None, "faint": [], "faint_ok": [], "repl": [], "repl_ok": [], "swap": [], "swap_ok": [],
            "fin": None, "events": 0}
    pend = {"faint": [], "settle": []}
    keep_render, keep_finish = ar._render, ar._finish

    def at_spot(k, pet):
        return pet is not None and near(feet(pet), ar.spots[k])

    def render(ev, done):
        t = ev.get("t")
        seen["events"] += 1
        # 쓰러짐: 다음 일이 올 때는 도트가 숨어 있고 자리가 비어 있다
        for k, pet in pend["faint"]:
            ok = ar.active.get(k) is None and (pet is None or (pet.down and pet.win.state() == "withdrawn"))
            plate = ar.plates_at.get(k)
            seen["faint_ok"].append(ok and ar.plate_text(k) is None and (plate is None or not plate.on))
        pend["faint"] = []
        # 걸음이 끝난 뒤(걷는 일이 아닌 다음 일)에 자리를 본다
        if t not in ("switch", "recall", "swap"):
            for kind, k, pet in pend["settle"]:
                if kind == "repl":
                    seen["repl_ok"].append(ar.active.get(k) is pet and (pet is None or at_spot(k, pet)))
                else:
                    a, b, pa, pb = k
                    seen["swap_ok"].append(ar.active.get(a) is pb and ar.active.get(b) is pa
                                           and (pa is None or at_spot(b, pa)) and (pb is None or at_spot(a, pb)))
            pend["settle"] = []
        if t == "move" and seen["first"] is None:
            seen["first"] = {
                "pets": dict((k, ar.active.get(k)) for k in AD.KEYS),
                "feet": dict((k, feet(ar.active[k])) for k in AD.KEYS if ar.active.get(k) is not None),
                "plates": dict((k, ar.plate_text(k)) for k in AD.KEYS),
                "canvas": dict((k, (ar.cv.itemcget(p.items["name"], "text"), ar.cv.itemcget(p.items["hp"], "text"),
                                    p.on)) for k, p in ar.plates_at.items()) if ar.layer else None,
                "names": dict((k, (ev2.get("mon") or {}).get("name")) for k, ev2 in last_switch.items()),
            }
        if t == "switch":
            last_switch[ev["at"]] = ev
            if ev["at"] in fainted_keys:
                fainted_keys.discard(ev["at"])
                seen["repl"].append(ev["at"])
                new = ar._pet_for(AD.side_of(ev["at"]), ev["slot"])
                pend["settle"].append(("repl", ev["at"], new))
        if t == "swap":
            a, b = ev["at"], ev["to"]
            seen["swap"].append((a, b))
            pend["settle"].append(("swap", (a, b, ar.active.get(a), ar.active.get(b)), None))
        if t == "faint":
            seen["faint"].append(ev["at"])
            fainted_keys.add(ev["at"])
            pend["faint"].append((ev["at"], ar.active.get(ev["at"])))
        return keep_render(ev, done)
    last_switch, fainted_keys = {}, set()
    ar._render = render

    def finish():
        seen["fin"] = {
            "hp": dict(ar.hp_by_slot),
            "plates": dict((k, ar.plate_text(k)) for k in AD.KEYS),
            "canvas": dict((k, (ar.cv.itemcget(p.items["hp"], "text"), p.on))
                           for k, p in ar.plates_at.items()) if ar.layer else None,
            "active": dict((k, ar.slot.get(k)) for k in AD.KEYS),
        }
        return keep_finish()
    ar._finish = finish

    t0 = time.time()
    ar.start()
    stopped = False
    while not ar.closed and time.time() - t0 < timeout:
        root.update()
        if stop_after and not stopped and time.time() - t0 > stop_after:
            stopped = True
            chk("%s: 그만 보기 판이 떠 있다" % tag, ar.stop_plate is not None and ar.stop_plate.alive)
            ar.stop_plate.x.event_generate("<Button-1>")
        time.sleep(0.002)
    for _ in range(20):
        root.update()
    took = time.time() - t0
    print("     (%.1f초, 일 %d개 중 %d개 그림, scale %.2f, 연출 x%.1f)"
          % (took, len(evs), seen["events"], ar.scale, ar.fx_speed))

    # ---- 끝난 뒤 ----
    chk("%s: 끝나고 스스로 닫혔다" % tag, ar.closed)
    chk("%s: on_done 은 한 번" % tag, calls == [1], calls)
    ar.cleanup()
    ar.cleanup()
    app.arena = None
    for _ in range(5):
        root.update()
    chk("%s: cleanup 을 두 번 더 불러도 on_done 은 그대로 한 번" % tag, calls == [1], calls)
    chk("%s: 화면 잠금 · 이름표 막음이 풀렸다" % tag, not ov.locked and ov._names_block == 0,
        (ov.locked, ov._names_block))
    chk("%s: 상대 · 새로 세운 도트가 안 남는다 (overlay.extra 비었다)" % tag, ov.extra == [], ov.extra)
    chk("%s: 창이 안 남는다 (레이어 · 그만 보기 판 · 상대 도트)" % tag, len(toplevels(root)) == base_tops,
        (len(toplevels(root)), base_tops))
    chk("%s: after 예약이 안 남는다" % tag, pending(root) <= base_after, (pending(root), base_after))
    bad = [m for m in LOGS[n_logs:] if "오류" in m or "실패" in m or "끊었습니다" in m]
    chk("%s: 재생 오류 · 연출 실패 기록이 없다" % tag, not bad, bad[:3])
    chk("%s: Tk 콜백 오류가 없다" % tag, len(ERRORS) == n_err, ERRORS[n_err:][:2])
    if desk_pets:
        chk("%s: 바탕화면 도트가 제자리 · 보이고 · 다시 걸어다닐 수 있다" % tag,
            all(near((p.x, p.y), home[id(p)]) and p.win.state() == "normal" and not p.battling
                for p in desk_pets), [(p.x, p.y, home[id(p)], p.win.state()) for p in desk_pets])
    for p in desk_pets:
        p.destroy()
    if stop_after:
        chk("%s: 재생 중에 끊었다 (결과까지 안 갔다)" % tag, seen["fin"] is None)
        return ar, seen, app
    chk("%s: 결과 알림 (더블배틀 · RP · 레벨 상한)" % tag,
        any("더블배틀" in m and "RP" in m and "Lv.50 상한" in m for m in app.said), app.said)
    chk("%s: 모든 일을 재생했다" % tag, seen["events"] == len(evs) - 1, (seen["events"], len(evs)))

    first = seen["first"]
    if first is None:
        chk("%s: 첫 기술이 나왔다" % tag, False)
        return ar, seen, app
    if not no_pets:
        pets = first["pets"]
        chk("%s: 첫 기술 때 네 자리에 다 서 있다" % tag, all(pets[k] is not None for k in AD.KEYS), pets)
        chk("%s: 네 도트가 다 다르다" % tag, len(set(id(p) for p in pets.values())) == 4)
        fts = first["feet"]
        chk("%s: 네 자리가 다 다르다 (발밑끼리 30px 넘게 떨어진다)" % tag,
            all(abs(fts[a][0] - fts[b][0]) + abs(fts[a][1] - fts[b][1]) > 30
                for a in AD.KEYS for b in AD.KEYS if a < b), fts)
        chk("%s: 저마다 자기 자리에 섰다" % tag, all(near(fts[k], ar.spots[k]) for k in AD.KEYS),
            (fts, ar.spots))
        cx = ar.ring["cx"]
        chk("%s: 내 쪽은 왼쪽, 상대는 오른쪽" % tag,
            fts["me0"][0] < cx and fts["me1"][0] < cx and fts["foe0"][0] > cx and fts["foe1"][0] > cx, fts)
        chk("%s: 뒷줄(me0 · foe1)이 앞줄(me1 · foe0)보다 위" % tag,
            fts["me0"][1] < fts["me1"][1] and fts["foe1"][1] < fts["foe0"][1], fts)
    pl = first["plates"]
    chk("%s: 이름표에 이름이 적혔다 (내보낸 포켓몬 그대로)" % tag,
        all(pl[k] and pl[k][0].startswith(first["names"].get(k) or "?") for k in AD.KEYS), (pl, first["names"]))
    chk("%s: 이름표의 체력 - 내 쪽은 숫자, 상대는 %%" % tag,
        all("/" in pl[k][1] for k in ("me0", "me1")) and all(pl[k][1].endswith("%") for k in ("foe0", "foe1")), pl)
    if first["canvas"] is not None:
        cvp = first["canvas"]
        chk("%s: 캔버스의 이름표 글자가 같고 %s" % (tag, "꺼져 있다 (따라붙을 도트가 없다)" if no_pets else "켜져 있다"),
            all(k in cvp and cvp[k][0] == pl[k][0] and cvp[k][1] == pl[k][1] and cvp[k][2] == (not no_pets)
                for k in AD.KEYS), (cvp, pl))
    else:
        print("     (효과 레이어를 못 띄우는 환경 - 캔버스 글자는 못 봤다)")

    # 체력: 로그만 보고 따라간 마지막 체력과 같다
    want = expected_hp(evs)
    got = seen["fin"]["hp"] if seen["fin"] else {}
    diff = dict((k, (got.get(k), v)) for k, v in want.items() if (got.get(k) or [None])[0] != v)
    chk("%s: 끝난 뒤의 체력이 로그의 마지막 체력과 같다 (%d마리)" % (tag, len(want)), not diff and want, diff)
    fin = seen["fin"] or {}
    for k in AD.KEYS:
        s = (fin.get("active") or {}).get(k)
        if s is None:
            continue
        hp = want.get((AD.side_of(k), s))
        text = (fin["plates"].get(k) or (None, ""))[1]
        okp = text == ("%d/%d" % (hp, got[(AD.side_of(k), s)][1]) if k.startswith("me")
                       else "%d%%" % int(round(100.0 * hp / got[(AD.side_of(k), s)][1])))
        chk("%s: 끝까지 선 %s 의 이름표 체력이 마지막 체력이다 (%s)" % (tag, k, text), okp, (k, text, hp))
    if seen["faint"]:
        chk("%s: 쓰러지면 도트가 숨고 자리 · 이름표가 빈다 (%d번)" % (tag, len(seen["faint_ok"])),
            seen["faint_ok"] and all(seen["faint_ok"]), seen["faint_ok"])
    return ar, seen, app


def main():
    global DEX
    with open(os.path.join(ROOT, "server", "data", "pokedex.json"), encoding="utf-8") as fh:
        DEX = P.Pokedex(json.load(fh))
    keep_log = config.log
    config.log = lambda m, *a, **k: LOGS.append(str(m))
    FX.DEBUG = True                 # 연출 중의 예외를 삼키지 않는다 (Tk 콜백 오류로 잡힌다)
    real_effect = FX.Effect

    class Counted(real_effect):     # 기술 연출이 실제로 몇 편 돌았나 (광역기는 대상마다 한 편)
        def __init__(self, stage, *a, **kw):
            FX_RUNS.append((type(stage).__name__, kw.get("keys")))
            real_effect.__init__(self, stage, *a, **kw)
    FX.Effect = Counted
    # 시간을 줄인다 (모양 · 순서는 그대로)
    for name, v in (("GATHER_MS", 60), ("ENTER_GAP", 4), ("ENTER_MS", 60), ("GREET_MS", 20),
                    ("STEP_IN_MS", 80), ("RESULT_MS", 40), ("LEAVE_MS", 50)):
        setattr(A, name, v)
    AD.TARGET_SECONDS, AD.MIN_SCALE, AD.MIN_GAP, AD.FX_SPEED, AD.STEP_GAP = 1, 0.05, 4, 30.0, 20
    AD.QUICK_OVER = 1e9             # (시간을 줄여서 '너무 긴 판' 으로 잡히지 않게 - 판 6 에서만 켠다)

    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)

    def on_err(exc, val, tb):
        import traceback
        ERRORS.append("".join(traceback.format_exception(exc, val, tb))[-400:])
    root.report_callback_exception = on_err

    print("=== 명단 번호 맞추기 (fix_roster) ===")
    mega_view = {"events": [{"t": "teams", "me": [{"num": 10034, "name": "메가리자몽X", "mega": True}, {"num": 25}],
                             "foe": [{"num": 4}]},
                            {"t": "switch", "who": "me", "at": "me0", "slot": 0, "mon": {"num": 6, "name": "리자몽"}},
                            {"t": "switch", "who": "foe", "at": "foe0", "slot": 0, "mon": {"num": 4}}]}
    fixed = AD.fix_roster(mega_view)["events"][0]["me"][0]
    chk("명단이 메가 모습이면 처음 나온 모습(switch)으로 입장한다", fixed["num"] == 6 and "mega" not in fixed, fixed)
    kept = AD.fix_roster(mega_view, lambda m: False)["events"][0]["me"][0]
    chk("  그 모습의 도트를 못 받았으면 명단 그대로 (안 서는 것보다 낫다)", kept["num"] == 10034, kept)
    chk("  원래 view 는 그대로 둔다", mega_view["events"][0]["me"][0]["num"] == 10034)

    # 판 1: 광역기 · 쓰러짐 · 다음 선수 (a 가 이긴다)
    m1 = simulate([mon("GARCHOMP", ["EARTHQUAKE", "ROCKSLIDE"]), mon("TOGEKISS", ["DAZZLINGGLEAM", "AIRSLASH"]),
                   mon("SNORLAX", ["BODYSLAM"]), mon("PIKACHU", ["THUNDERBOLT"])],
                  [mon("TYRANITAR", ["ROCKSLIDE", "CRUNCH"]), mon("GYARADOS", ["WATERFALL"]),
                   mon("ROTOM", ["THUNDERBOLT"]), mon("SCIZOR", ["BULLETPUNCH"])])
    v1 = view_of(m1, "a")
    chk("판 1: 쓰러짐 · 교체 · 광역기가 들어 있다",
        any(e["t"] == "faint" for e in v1["events"]) and any(e.get("tos") for e in v1["events"])
        and len([e for e in v1["events"] if e["t"] == "switch"]) > 4)
    del FX_RUNS[:]
    _ar, s1, _app = play(root, "판 1 (a 시점, 명단과 다른 바탕화면)", v1,
                         desk=[(25, "피카츄 (바탕화면)"), (133, "이브이 (바탕화면)")])
    moves = [e for e in v1["events"] if e["t"] == "move"]
    spread = [r for r in FX_RUNS if r[0] == "_SpreadStage"]
    chk("판 1: 기술 연출이 돌았다 (기술 %d번, 연출 %d편, 광역기 몫 %d편)" % (len(moves), len(FX_RUNS), len(spread)),
        len(FX_RUNS) > len(moves) * 0.6 and spread, FX_RUNS[:6])
    chk("판 1: 광역기는 맞는 자리마다 쓴 자리에서 날아간다",
        all(r[1] and r[1][0] != r[1][1] and r[1][0][:2] in ("me", "fo") for r in FX_RUNS)
        and len(set(r[1][1] for r in spread)) >= 2, spread[:6])
    chk("판 1: 쓰러진 자리에 다음 선수가 같은 자리로 나왔다 (%d번)" % len(s1["repl_ok"]),
        s1["repl_ok"] and all(s1["repl_ok"]), (s1["repl"], s1["repl_ok"]))

    # 판 1 을 b 시점으로 - 바탕화면 도트가 b 의 명단과 같다 (그 도트가 싸우고 제자리로 간다)
    v1b = view_of(m1, "b")
    roster_b = next(e for e in v1b["events"] if e["t"] == "teams")["me"]
    chk("b 시점: 결과가 뒤집혔다", v1["result"] == "win" and v1b["result"] == "lose", (v1["result"], v1b["result"]))
    ar1b, s1b, _app = play(root, "판 1 (b 시점, 바탕화면 도트가 명단과 같다)", v1b,
                           desk=[(m["num"], m["name"]) for m in roster_b])
    chk("b 시점: 바탕화면 도트로 싸웠다 (새로 세운 내 도트 없음)", ar1b.made_mine == [] and ar1b.hidden == [],
        (ar1b.made_mine, ar1b.hidden))
    chk("b 시점: 자리가 a 와 반대 (a 의 me0 이 b 의 foe0)",
        (s1["first"]["plates"]["me0"] or ("",))[0] == (s1b["first"]["plates"]["foe0"] or ("",))[0],
        (s1["first"]["plates"], s1b["first"]["plates"]))

    # 판 2: 사이드체인지
    m2 = simulate([mon("ALAKAZAM", ["ALLYSWITCH"], bulky=True), mon("GARCHOMP", ["DRAGONCLAW"]),
                   mon("SNORLAX", ["BODYSLAM"])],
                  [mon("TYRANITAR", ["CRUNCH"]), mon("SCIZOR", ["BULLETPUNCH"]), mon("GYARADOS", ["WATERFALL"])],
                  seed=11)
    v2 = view_of(m2, "a")
    chk("판 2: 사이드체인지가 들어 있다", any(e["t"] == "swap" for e in v2["events"]))
    _ar, s2, _app = play(root, "판 2 (사이드체인지)", v2)
    chk("판 2: 사이드체인지 뒤 두 도트가 자리를 맞바꿔 섰다 (%d번)" % len(s2["swap_ok"]),
        s2["swap_ok"] and all(s2["swap_ok"]), (s2["swap"], s2["swap_ok"]))

    # 판 3: 턴 제한 무승부 (아무도 안 맞는다)
    side = [mon("SNORLAX", ["GROWL"], bulky=True), mon("BLISSEY", ["GROWL"], bulky=True)]
    m3 = simulate(side, [mon("SNORLAX", ["GROWL"], bulky=True), mon("BLISSEY", ["GROWL"], bulky=True)], turns=3)
    v3 = view_of(m3, "a")
    over = next((e for e in v3["events"] if e["t"] == "over"), {})
    chk("판 3: 턴 제한으로 비겼다", v3["result"] == "draw" and over.get("reason") == "turns", (v3["result"], over))
    _ar, s3, app3 = play(root, "판 3 (턴 제한 무승부)", v3)
    chk("판 3: '비겼습니다' 를 알린다", any("비겼습니다" in m for m in app3.said), app3.said)

    # 판 4: 도트를 하나도 못 만드는 바탕화면 - 재생 · 체력 · 정리는 그대로 돈다
    play(root, "판 4 (도트 없음)", view_of(m1, "a"), no_pets=True)

    # 판 5: 재생 중에 × 로 끈다
    play(root, "판 5 (재생 중 ×)", view_of(m1, "a"), desk=[(25, "피카츄 (바탕화면)")], stop_after=0.6)

    # 판 6: 너무 긴 판 - 흔한 기술은 연출 없이 (쓰러뜨린 · 효과가 굉장한 · 급소 기술만 연출)
    AD.QUICK_OVER = 0
    v6 = view_of(m1, "a")
    del FX_RUNS[:]
    ar6, _s6, _app = play(root, "판 6 (너무 긴 판 - 흔한 기술은 연출 없이)", v6)
    AD.QUICK_OVER = 1e9
    mv6 = [e for e in v6["events"] if e["t"] == "move"]
    quick = [e for e in mv6 if e.get("_quick")]
    keep = [e for e in mv6 if not e.get("_quick")]
    chk("판 6: 흔한 기술만 연출을 뺐다 (기술 %d번 중 %d번 뺌, 연출 %d편)" % (len(mv6), len(quick), len(FX_RUNS)),
        quick and keep and len(FX_RUNS) < len([1 for e in mv6 for _t in (e.get("tos") or [1])])
        and all(not ((e.get("_hit") or {}).get("crit") or ((e.get("_hit") or {}).get("eff") or 0) > 1)
                for e in quick), (len(quick), len(keep), len(FX_RUNS)))

    try:
        root.destroy()
    except Exception:                                       # noqa: BLE001
        pass
    config.log = keep_log
    print("\n합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
