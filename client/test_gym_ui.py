# -*- coding: utf-8 -*-
"""관장 탭과 관장 배틀 창 검사.

    python client/test_gym_ui.py

**창을 진짜로 띄운다.** 화면이 있어야 돌아간다(CI 의 맥·윈도우 잡).
서버는 안 띄운다 - 가짜 api 가 저장소의 gyms.json·korea_map.json 을 읽고,
배틀은 서버와 같은 엔진(common/trainer_battle)을 이 프로세스에서 돌린다.

## 무엇을 못 박나

  1. **배틀 장면이 창 밖으로 안 나간다.** 장면은 글꼴 배율(U.h)로 키웠는데
     창은 설계 크기 그대로여서, 맥에서 내 이름표·체력 숫자가 오른쪽 밖으로
     잘려 있었다.
  2. **교체 칸이 그림이 오기 전에도 제 크기다.** 빈 Label 의 width/height 는
     글자 수라서 칸이 화면을 다 먹고 이름·체력이 안 보였다.
  3. **결과의 '지도로 돌아가기' 가 안 눌린다.** 줄을 다 쌓고 붙였더니 남은
     높이만 받아 글자가 반쯤 잘렸다.
  4. 지도·트레이너 카드·기술 칸·교체 칸에 눌린 위젯이 없다.
  5. 휠로 키우고 끌어 옮긴다. **끌고 놓는 순간 그 자리를 고르지 않는다.**
  6. 한 판을 끝까지 두고(이기기·기권), 창을 닫으면 지도가 다시 불러온다.
  7. **전국 지도에서 서울을 누를 수 있다.** 고리가 바깥선뿐이라 경기도 도형이
     서울을 덮는데, 목록 순서대로 그렸더니 경기가 위에 올라가 서울이 안 눌렸다.
  8. 배틀 창이 독을 뺀 화면 안에 들어온다 (맥북에서 기술 칸 아랫줄이 독에 가렸다).
  9. 기술을 쓰면 연출이 돈다. 남은 포켓몬은 몬스터볼 그림으로 보인다.
 10. 이스터에그: 카드는 렌트라와 함께 선 그림, 배틀은 혼자 선 그림.
 11. **오른쪽에 그 안의 트레이너 목록이 선다 (1.10.5).** 레벨 순, 이름·역할·지역이 잘리지 않고,
     줄과 지도가 서로를 밝히고, 누르면 카드로 갔다가 '목록' 으로 보던 자리에 돌아온다.
 12. **오늘 완료가 보인다 (1.10.5).** 목록의 글, 지도의 초록 체크, 카드의 표식, 머리줄의 수.
     자정에 한 번 다시 불러온다.
"""
import io
import json
import os
import sys
import tempfile
import threading
import time

os.environ.setdefault("POKET_HOME", os.path.join(tempfile.gettempdir(), "poket-test-gym"))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import random                                               # noqa: E402
import tkinter as tk                                        # noqa: E402

from PIL import Image, ImageDraw                            # noqa: E402

from common import pokelogic as P                           # noqa: E402
from common import trainer_battle as TB                     # noqa: E402
from poketdesktop import config                             # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import ui_gym                             # noqa: E402
from poketdesktop import ui_gym_battle as GB                # noqa: E402
from test_learn_dialog import squeezed, texts               # noqa: E402

OK = FAIL = 0
DATA = os.path.join(ROOT, "server", "data")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def fake_sprite():
    """포켓몬 도트 대신 쓸 그림. 실제 도트처럼 가운데만 칠해진 RGBA."""
    im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((20, 14, 76, 90), fill=(90, 160, 230, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class FakeApi(object):
    """서버 대신. 응답 모양은 server/app/gym_routes.py 와 같다."""

    def __init__(self, dex, gyms, kmap, party):
        self.dex = dex
        self.gyms = gyms
        self.kmap = kmap
        self.by_region = {code: next(t for t in gyms["trainers"] if t["id"] == tid)
                          for code, tid in gyms["regions"].items()}
        self.cleared = set()
        self.today = set()               # 오늘 보상을 받은 곳 (1.10.5)
        self.party = party
        self.tb = None
        self.region = None
        self.rev = 0
        self.png = fake_sprite()
        self.calls = []
        self.megas = []                  # gym_act 에 실린 mega 값 (시즌 3)

    def _public(self, t):
        return {"id": t["id"], "name": t["name"], "role": t["role"], "sprite": t["sprite"],
                "level": t["level"], "type": t["type"], "typeKr": self.dex.type_name(t["type"]),
                "region": t["region"], "why": t.get("why") or "",
                "cleared": t["region"] in self.cleared, "wins": 1 if t["region"] in self.cleared else 0,
                "bestTurns": 9 if t["region"] in self.cleared else None,
                "today": t["region"] in self.today,
                **({"entrySprite": t["entrySprite"]} if t.get("entrySprite") else {})}   # 서버 gym.public 과 같게

    def gym(self):
        self.calls.append("gym")
        act = {"id": 1, "region": self.region} if self.tb and not self.tb.over else None
        return {"regions": [self._public(t) for t in self.by_region.values()],
                "cleared": len(self.cleared), "total": 256, "mapDigest": "test%d" % len(self.kmap["sgg"]),
                "today": len(self.today), "resetIn": 3600, "active": act}

    def gym_map(self):
        return self.kmap

    def gym_trainer(self, region):
        t = self.by_region[region]
        out = self._public(t)
        out["team"] = [{"species": m["species"], "num": (self.dex.get(m["species"]) or {}).get("num"),
                        "kr": (self.dex.get(m["species"]) or {}).get("kr"), "level": m["level"],
                        "types": [self.dex.type_name(x) for x in (self.dex.get(m["species"]) or {}).get("types", [])]}
                       for m in t["team"]]
        out["prize"] = t["level"] * (5 if out["cleared"] else 50)
        return out

    def gym_sprite(self, key):
        p = os.path.join(DATA, "trainer_sprites", "%s.png" % key)
        if not os.path.exists(p):
            return None
        with open(p, "rb") as f:
            return f.read()

    def sprite(self, num, shiny=False):
        return self.png, ".png"

    def _out(self, events, extra=None):
        self.rev += 1
        out = {"id": 1, "region": self.region, "rev": self.rev, "battle": self.tb.view(), "events": events}
        out.update(extra or {})
        return out

    def gym_start(self, region):
        if self.tb and not self.tb.over and self.region == region:
            return self._out([], {"resumed": True})
        self.region = region
        self.tb = TB.TrainerBattle(self.dex, [dict(m) for m in self.party], self.by_region[region],
                                   random.Random(7))
        return self._out(self.tb.start())

    def gym_battle(self):
        return self._out([])

    def gym_act(self, bid, kind, move="", slot=-1, mega=False):
        self.megas.append(bool(mega))
        if kind == "move":
            ev = self.tb.act("move", move, mega=mega)
        else:
            ev = self.tb.act(kind, slot) if kind != "forfeit" else self.tb.act("forfeit")
        extra = {}
        if self.tb.over and self.tb.result == "won":
            first = self.region not in self.cleared
            self.cleared.add(self.region)
            self.today.add(self.region)
            extra["reward"] = {"prize": self.tb.trainer["level"] * (50 if first else 5), "first": first,
                               "money": 12345, "cleared": len(self.cleared), "total": 256}
            extra["exp"] = [{"id": 11, "name": "뮤츠", "level": 100, "leveledUp": False}]
        return self._out(ev, extra)


class FakeApp(object):
    def __init__(self, root, api, dex):
        self.root = root
        self.api = api
        self.dex = dex
        self.gym_battle = None
        self.settings = {}
        self.synced = 0

    def notify(self, *_a):
        pass

    def want_learn(self, *_a):
        pass

    def request_sync(self):
        self.synced += 1


def mon(dex, species, level, moves, ability, mid):
    return {"id": mid, "species": species, "level": level, "nickname": None, "nature": "HARDY",
            "ability": ability, "gender": "M", "shiny": False, "held": None, "moves": moves,
            "ivs": dict((s, 31) for s in TB.STATS), "evs": dict((s, 85) for s in TB.STATS)}


def pump(root, cond, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.01)
    return False


def canvas_inside(cv, item):
    bb = cv.bbox(item)
    return bb is not None and bb[0] >= -1 and bb[2] <= cv.winfo_width() + 1, bb


def main():
    with open(os.path.join(DATA, "pokedex.json"), encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    with open(os.path.join(DATA, "gyms.json"), encoding="utf-8") as f:
        gyms = json.load(f)
    with open(os.path.join(DATA, "korea_map.json"), encoding="utf-8") as f:
        kmap = json.load(f)

    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    # 콜백 안에서 난 예외는 tk 가 찍기만 하고 넘어간다. 검사가 그걸 모르고 통과하지 않게
    # 모아 뒀다가 끝에서 본다 (창을 닫은 뒤 도는 기술 연출이 없어진 캔버스를 지우다 났다).
    callback_errors = []

    def on_callback_error(exc, val, tb):
        import traceback
        callback_errors.append("".join(traceback.format_exception(exc, val, tb))[-300:])
    root.report_callback_exception = on_callback_error
    print("글꼴 %s / 본문 %dpt (BASE_PT=%d) / 화면 %dx%d"
          % (U.FAMILY, U.FONT[1], U.BASE_PT, root.winfo_screenwidth(), root.winfo_screenheight()))

    party = [mon(dex, "MEWTWO", 100, ["PSYSTRIKE", "AURASPHERE", "ICEBEAM", "RECOVER"], "PRESSURE", 11),
             mon(dex, "GARCHOMP", 100, ["EARTHQUAKE", "DRAGONCLAW", "STONEEDGE", "SWORDSDANCE"], "ROUGHSKIN", 12),
             mon(dex, "GYARADOS", 100, ["WATERFALL", "ICEFANG", "CRUNCH", "DRAGONDANCE"], "INTIMIDATE", 13),
             mon(dex, "PIKACHU", 5, ["THUNDERSHOCK"], "STATIC", 14)]
    api = FakeApi(dex, gyms, kmap, party)
    app = FakeApp(root, api, dex)
    # 연출 대기를 1/10 로 (검사 시간을 줄인다 - 순서와 결과는 그대로)
    orig_later = GB.GymBattleWindow.later
    GB.GymBattleWindow.later = lambda self, ms, fn: orig_later(self, max(1, ms // 10), fn)

    name_of = {t["name"]: t["region"] for t in gyms["trainers"]}

    print("\n=== 지도 ===")
    gw = ui_gym.GymWindow(root, app)
    gw.win.geometry("1040x700+20+20")
    chk("요약과 지도가 온다", pump(root, lambda: gw.data is not None and gw.map is not None), gw.data)
    root.update_idletasks()
    chk("전국: 시·도 16곳", len([k for k in gw.items if k.startswith("s")]) == 16, len(gw.items))
    chk("전국 화면에 눌린 것이 없다", not squeezed(gw.win), squeezed(gw.win)[:4])

    def topmost_tag(x, y):
        items = gw.cv.find_overlapping(x - 1, y - 1, x + 1, y + 1)
        for it in reversed(items):
            tags = [t for t in gw.cv.gettags(it) if t[:1] in ("s", "g") and t[1:].isdigit()]
            if tags:
                return tags[0]
        return None

    pump(root, lambda: gw._redraw_job is None, 3)
    root.update()
    tf = gw.nation_fit()                     # 그리는 쪽과 같은 맞춤 (독도까지 넣는다 - 챔피언리그)
    small = [sd for sd in kmap["sido"] if sd["code"] in ("11", "30", "36", "26", "27", "31")]
    hit = {sd["name"]: topmost_tag(*tf(sd["center"])) for sd in small}
    chk("전국: 서울·대전·세종·부산·대구·울산 한가운데를 누르면 그곳이 잡힌다",
        all(hit[sd["name"]] == "s" + sd["code"] for sd in small), hit)
    gw._hover_sido("41", True)
    gw._hover_sido("41", False)
    chk("경기에 마우스를 올렸다 내려도 서울이 위에 있다", topmost_tag(*tf(small[0]["center"])) == "s11",
        topmost_tag(*tf(small[0]["center"])))
    btns = [t for t in texts(gw.head) if t in ("서울", "세종", "제주", "경기")]
    chk("옆 칸에 시·도 바로 가기", len(btns) == 4, btns)

    gw.enter_sido("41")
    root.update()
    n41 = len([d for d in kmap["sgg"] if d["sido"] == "41"])
    chk("경기: 시·군·구가 다 그려진다 (%d)" % n41, len([k for k in gw.items if k.startswith("g")]) == n41,
        len(gw.items))
    labels = [gw.cv.itemcget(i, "text") for i in gw.cv.find_withtag("label") if gw.cv.type(i) == "text"]
    chk("경기: 이름표가 있다", "가평군" in labels and any(x.startswith("Lv.") for x in labels), labels[:8])

    print("\n=== 트레이너 카드 ===")
    # 이유 문장이 가장 긴 트레이너도 넣는다 (두 줄로 접히면 카드가 길어진다)
    longest_why = max(gyms["trainers"], key=lambda t: len(t.get("why") or ""))["name"]
    api.cleared.add(name_of["난천"])            # 이긴 곳 줄이 가장 길다
    chk("요약에 '가장 센 트레이너' 가 없다", not any("가장 센 트레이너" in t for t in texts(gw.head)))
    for who in ("난천", "나여조경석", "담죽", "지우", longest_why):
        code = name_of[who]
        gw.select(code)
        ok = pump(root, lambda: any(isinstance(w, tk.Frame) for w in gw.card.winfo_children())
                  and any("데리고 있는 포켓몬" in t for t in texts(gw.card)))
        root.update()
        pump(root, lambda: False, 0.3)
        tx = texts(gw.card)
        chk("%s 카드가 뜬다" % who, ok and who in tx, tx[:6])
        t = next(t for t in gyms["trainers"] if t["name"] == who)
        kr = [(dex.get(m["species"]) or {}).get("kr") for m in t["team"]]
        chk("%s: 여섯 마리 이름이 다 있다" % who, all(k in tx for k in kr), kr)
        chk("%s: 창에 눌린 것이 없다" % who, not squeezed(gw.win), squeezed(gw.win)[:4])
        chk("%s: 카드 안에 눌린 것이 없다" % who, not squeezed(gw.card), squeezed(gw.card)[:4])
        btn = gw.go_btn.holder
        side_bottom = gw.side.winfo_rooty() + gw.side.winfo_height()
        chk("%s: 도전 단추가 다 보인다" % who,
            btn.winfo_ismapped() and btn.winfo_height() >= btn.winfo_reqheight()
            and btn.winfo_rooty() + btn.winfo_height() <= side_bottom,
            (btn.winfo_height(), btn.winfo_reqheight(), btn.winfo_rooty() + btn.winfo_height(), side_bottom))
        need, view = gw.card.winfo_reqheight(), gw.card_cv.winfo_height()
        # 글자를 크게 하면 카드가 길어져 굴려야 에이스가 보인다 - 보통 크기에서만 센다 (굴려지는지는 바로 아래에서 본다)
        if U.TEXT_SIZE == 0:
            chk("%s: 기본 크기(1040x700)에서는 굴리지 않아도 에이스까지 보인다" % who, need <= view, (need, view))
        chk("%s: 카드가 넘치면 굴릴 수 있다" % who,
            need <= view or float(gw.card_cv.cget("scrollregion").split()[3]) >= need,
            (need, view, gw.card_cv.cget("scrollregion")))
        imgs = [w for w in gw.card.winfo_descendants() if isinstance(w, tk.Label) and str(w.cget("image"))] \
            if hasattr(gw.card, "winfo_descendants") else None
        if imgs is None:
            imgs = []
            stack = list(gw.card.winfo_children())
            while stack:
                w = stack.pop()
                stack.extend(w.winfo_children())
                if isinstance(w, tk.Label) and str(w.cget("image")):
                    imgs.append(w)
        chk("%s: 트레이너 도트와 포켓몬 그림 일곱 장" % who, len(imgs) >= 7, len(imgs))
        if who == "담죽":
            chk("경로에 일반구가 띄어 써진다", "부천시 원미구" in texts(gw.crumb), texts(gw.crumb))
        if who == "지우":
            ph = gw.photos.get("trainer")
            # 시즌 5 챔피언 관장 지우 (동대문구): 연구실 그림 93x150 (따라큐 포함) 을 그대로 크기로
            chk("지우 카드: 새 도트를 그대로 크기로", ph and (ph.width(), ph.height()) == (93, 150),
                ph and (ph.width(), ph.height()))
        if who == "나여조경석":
            ph = gw.photos.get("trainer")
            chk("이스터에그 카드: 렌트라와 함께 선 그림을 그대로 크기로", ph and ph.width() == 112 and ph.height() == 134,
                ph and (ph.width(), ph.height()))
    # 허브 탭 안이나 창을 줄였을 때 - 가장 작은 크기
    gw.win.geometry("900x600")
    pump(root, lambda: False, 0.6)
    btn = gw.go_btn.holder
    side_bottom = gw.side.winfo_rooty() + gw.side.winfo_height()
    chk("가장 작은 창에서도 도전 단추가 보인다",
        btn.winfo_height() >= btn.winfo_reqheight() and btn.winfo_rooty() + btn.winfo_height() <= side_bottom,
        (btn.winfo_height(), btn.winfo_reqheight()))
    # 줄바꿈과 막대 붙이기가 몇 번 오갈 수 있어서, 자리가 잡힐 때까지 기다린다
    pump(root, lambda: bool(gw.card_sb.winfo_ismapped()) == (gw.card.winfo_reqheight() > gw.card_cv.winfo_height()), 3)
    need, view = gw.card.winfo_reqheight(), gw.card_cv.winfo_height()
    chk("가장 작은 창: 카드가 넘치면 스크롤 막대가 보인다 (안 넘치면 없다)",
        bool(gw.card_sb.winfo_ismapped()) == (need > view), (need, view, gw.card_sb.winfo_ismapped()))
    gw.win.geometry("1040x700")
    pump(root, lambda: False, 0.6)

    print("\n=== 목록과 오늘 완료 (1.10.5) ===")
    S = ui_gym

    def rows():
        return [r for _i, r in gw.vl.shown()]

    def row_trouble():
        """보이는 줄마다: 글이 줄 밖으로 나가거나 서로 겹치면 적는다."""
        bad = []
        for r in rows():
            h = r.body.winfo_height()
            for x in r.cells:
                if x.winfo_height() < x.winfo_reqheight() or x.winfo_width() < x.winfo_reqwidth() \
                        or x.winfo_y() < 0 or x.winfo_y() + x.winfo_height() > h:
                    bad.append(("칸 밖", x.cget("text"), x.winfo_y(), x.winfo_height(), h))
            # (역할은 이름 안에 놓았다 - 좌표가 이름 기준이라 화면 좌표로 잰다)
            if r.role.winfo_rootx() + r.role.winfo_width() > r.lv.winfo_rootx() - 2:
                bad.append(("윗줄 겹침", r.data[0]["name"]))
            if r.where.winfo_rootx() + r.where.winfo_width() > r.state.winfo_rootx() - 2:
                bad.append(("아랫줄 겹침", r.data[1]))
            if r.name.winfo_y() + r.name.winfo_height() > r.where.winfo_y() + 1:
                bad.append(("두 줄이 겹침", r.data[0]["name"], r.name.winfo_y(), r.name.winfo_height(),
                            r.where.winfo_y()))
        return bad

    gg = [d for d in kmap["sgg"] if d["sido"] == "41"]
    lv_of = {t["region"]: t["level"] for t in gyms["trainers"]}
    by_lv = sorted(gg, key=lambda d: lv_of[d["code"]])
    low, mid, high = by_lv[0]["code"], by_lv[len(by_lv) // 2]["code"], by_lv[-1]["code"]
    api.cleared = {name_of["난천"], low, mid}
    api.today = {low}
    gw.reload()
    calls = len(api.calls)
    pump(root, lambda: gw.by_region.get(low, {}).get("today") is True, 5)
    gw.enter_sido("41")
    pump(root, lambda: False, 0.4)
    chk("시·도에 들어가면 오른쪽이 목록이다", gw._mode == "list" and gw.list_box.winfo_ismapped()
        and not gw.card_wrap.winfo_ismapped() and not gw.action.winfo_ismapped(), gw._mode)
    chk("경기: 목록에 %d곳이 다 있다" % n41, len(gw.vl.entries) == n41, len(gw.vl.entries))
    lvs = [d[0]["level"] for _k, d in gw.vl.entries]
    chk("레벨 낮은 곳부터 선다", lvs == sorted(lvs), lvs[:8])
    chk("줄은 화면만큼만 만든다", 0 < gw.vl.made < n41, gw.vl.made)
    first = rows()[0]
    t0 = first.data[0]
    chk("줄에 이름·역할·레벨·지역·상태가 있다",
        [first.name.cget("text"), first.role.cget("text"), first.lv.cget("text")] ==
        [t0["name"], t0["role"], "Lv.%d" % t0["level"]]
        and first.where.cget("text") == S.sgg_name(next(d["name"] for d in gg if d["code"] == t0["region"]))
        and first.state.cget("text") in ("미도전", "오늘 남음", "오늘 완료"),
        [w.cget("text") for w in first.cells])
    chk("줄의 막대는 지도와 같은 레벨 색", first.bar["bg"] == S.level_color(t0["level"]), first.bar["bg"])
    chk("보이는 줄에 잘리거나 겹친 글이 없다", not row_trouble(), row_trouble()[:4])
    # 가장 긴 이름·역할·지역도 줄 안에 든다 (보이는 줄만이 아니라 256곳 전부를 글꼴로 잰다)
    import tkinter.font as tkfont
    fn, fsub, flv, fst = (tkfont.Font(root=root, font=f) for f in (S.ROW_NAME, S.ROW_SUB, S.ROW_LV, S.ROW_STATE))
    roww = first.body.winfo_width()
    sgg = {d["code"]: d for d in kmap["sgg"]}
    worst_top = max(fn.measure(t["name"]) + fsub.measure(t["role"]) for t in gyms["trainers"])
    worst_bot = max(fsub.measure("%s %s" % (S.short_sido(sgg[t["region"]]["sidonm"]), S.sgg_name(sgg[t["region"]]["name"])))
                    for t in gyms["trainers"])
    chk("256곳 어느 줄도 윗줄(이름+역할+레벨)이 줄 폭에 든다",
        U.h(13) + worst_top + U.h(7) + 8 + flv.measure("Lv.100") + U.h(8) <= roww, (worst_top, roww))
    chk("256곳 어느 줄도 아랫줄(지역+상태)이 줄 폭에 든다",
        U.h(13) + worst_bot + 8 + fst.measure("오늘 완료") + U.h(8) <= roww, (worst_bot, roww))
    # 글자가 작다는 말을 들었다 (2026-10-11): 이름은 본문보다 크게, 나머지도 본문에서 한 단계 안쪽으로
    sizes = [tkfont.Font(root=root, font=w.cget("font")).actual("size") for w in first.cells]
    chk("목록의 글자가 작지 않다 (이름 %dpt · 나머지 %dpt 이상, 본문 %dpt)" % (sizes[0], min(sizes[1:]), U.BASE_PT),
        sizes[0] > U.BASE_PT and min(sizes[1:]) >= U.BASE_PT - 1, sizes)
    chk("목록 화면에 눌린 것이 없다", not squeezed(gw.win), squeezed(gw.win)[:4])
    chk("목록이 옆 칸 바닥까지 찬다 (잘리지 않는다)",
        abs((gw.vl.holder.winfo_rooty() + gw.vl.holder.winfo_height())
            - (gw.side.winfo_rooty() + gw.side.winfo_height())) <= 2,
        (gw.vl.holder.winfo_rooty() + gw.vl.holder.winfo_height(), gw.side.winfo_rooty() + gw.side.winfo_height()))
    # 글자를 크게 하면 줄이 높아져 한 화면에 덜 든다 - 줄 수는 보통 크기에서만 센다 (나머지는 굴려서 본다)
    if U.TEXT_SIZE == 0:
        chk("목록이 다섯 줄 넘게 보인다", len(rows()) >= 6, len(rows()))

    state_of = {d[0]["region"]: S.region_state(d[0]) for _k, d in gw.vl.entries}
    chk("상태: 오늘 완료 · 오늘 남음 · 미도전", (state_of[low], state_of[mid], state_of[high]) == ("done", "left", "new"),
        (state_of[low], state_of[mid], state_of[high]))
    row_low = next(r for r in rows() if r.data[0]["region"] == low)
    chk("오늘 완료는 초록 글씨다", row_low.state.cget("text") == "오늘 완료" and row_low.state.cget("fg") == S.TODAY,
        (row_low.state.cget("text"), row_low.state.cget("fg")))
    chk("요약에 이긴 곳과 오늘 완료가 있다", "2 / %d" % n41 in texts(gw.head) and "1곳" in texts(gw.head),
        texts(gw.head))
    chk("머리줄에 오늘 완료한 수", "오늘 1곳 완료" in gw.sub.cget("text"), gw.sub.cget("text"))

    # 지도의 체크: 오늘 받은 곳은 초록, 이겼지만 오늘은 아직인 곳은 금색
    ovals = sorted(gw.cv.itemcget(i, "fill") for i in gw.cv.find_withtag("label") if gw.cv.type(i) == "oval")
    chk("지도: 체크가 이긴 두 곳에 하나씩, 초록 하나 금색 하나", ovals == sorted([S.TODAY, S.CLEAR]), ovals)
    marks = [gw.legend_cv.itemcget(i, "text") for i in gw.legend_cv.find_withtag("marktext")]
    chk("범례에 '이긴 곳' 과 '오늘 완료'", marks == ["이긴 곳", "오늘 완료"], marks)
    right = max(gw.legend_cv.bbox(i)[2] for i in gw.legend_cv.find_all())
    chk("범례가 칸 안에 든다", right <= gw.legend_cv.winfo_width(), (right, gw.legend_cv.winfo_width()))

    print("  -- 거르기")
    gw.set_filter("new")
    root.update()
    chk("미도전만: 이긴 두 곳이 빠진다", len(gw.vl.entries) == n41 - 2
        and all(S.region_state(d[0]) == "new" for _k, d in gw.vl.entries), len(gw.vl.entries))
    chk("  몇 곳 중 몇 곳인지 적는다", gw.list_note.cget("text") == "%d / %d곳" % (n41 - 2, n41),
        gw.list_note.cget("text"))
    gw.set_filter("left")
    root.update()
    chk("오늘 남음만: 이겼고 오늘은 아직인 한 곳", [d[0]["region"] for _k, d in gw.vl.entries] == [mid],
        [d[0]["name"] for _k, d in gw.vl.entries])
    api.today.add(mid)
    gw.reload()
    pump(root, lambda: gw.by_region.get(mid, {}).get("today") is True, 5)
    root.update()
    chk("오늘 남은 곳이 없으면 그렇게 말한다", not gw.vl.entries and gw.list_empty.winfo_ismapped()
        and "오늘 남은 곳이 없습니다" in gw.list_empty.cget("text"), gw.list_empty.cget("text"))
    api.today.discard(mid)
    gw.reload()
    pump(root, lambda: gw.by_region.get(mid, {}).get("today") is False, 5)
    gw.set_filter("all")
    root.update()
    chk("전체로 돌아오면 빈 글이 사라진다", len(gw.vl.entries) == n41 and not gw.list_empty.winfo_ismapped())

    print("  -- 목록과 지도")
    r1 = rows()[1]
    c1 = r1.data[0]["region"]
    gw.hover_row(c1, True)
    root.update()
    chk("줄에 올리면 그 줄이 밝아진다", r1.body["bg"] == U.BG3 and r1.name["bg"] == U.BG3, r1.body["bg"])
    chk("줄에 올리면 지도의 그곳에 흰 테두리", gw.cv.itemcget("g%s" % c1, "outline") == "#ffffff",
        gw.cv.itemcget("g%s" % c1, "outline"))
    chk("  아래 줄에 누구인지 적는다", r1.data[0]["name"] in gw.status.cget("text"), gw.status.cget("text"))
    gw.hover_row(c1, False)
    root.update()
    chk("내리면 둘 다 돌아온다", r1.body["bg"] == U.BG2 and gw.cv.itemcget("g%s" % c1, "outline") != "#ffffff",
        (r1.body["bg"], gw.cv.itemcget("g%s" % c1, "outline")))
    gw._hover_sgg(high, True)             # 지도에서 가장 센 곳(목록의 맨 아래)에 올린다
    root.update()
    hot = [r for r in rows() if r.data[0]["region"] == high]
    chk("지도에 올리면 목록이 그 줄까지 굴러가 밝아진다", bool(hot) and hot[0].body["bg"] == U.BG3,
        (gw.hot, [r.data[0]["name"] for r in rows()][-3:]))
    gw._hover_sgg(high, False)
    root.update()
    chk("내리면 밝던 줄이 꺼진다", gw.hot is None and all(r.body["bg"] == U.BG2 for r in rows()))
    top_before = gw.vl.canvas.canvasy(0)

    print("  -- 누르면 카드로, '목록' 으로 돌아온다")
    pick = rows()[-2]
    pcode, pname = pick.data[0]["region"], pick.data[0]["name"]
    pick._click(None)
    chk("줄을 누르면 그 트레이너의 카드가 뜬다",
        pump(root, lambda: pname in texts(gw.card) and any("데리고 있는 포켓몬" in t for t in texts(gw.card)))
        and gw.selected == pcode and gw._mode == "card", (gw.selected, gw._mode))
    chk("  카드로 넘어가면 목록은 내려가고 도전 단추가 선다",
        not gw.browse.winfo_ismapped() and gw.card_wrap.winfo_ismapped() and gw.action.winfo_ismapped()
        and gw.card.winfo_ismapped())
    chk("  경로 줄에 '목록' 단추가 붙는다", gw.back_link is not None and "목록" in texts(gw.crumb), texts(gw.crumb))
    chk("  카드 화면에 눌린 것이 없다", not squeezed(gw.win), squeezed(gw.win)[:4])
    back_lab = next(w for w in gw.back_link.winfo_children() if w.winfo_class() == "Label")
    back_cv = next(w for w in gw.back_link.winfo_children() if w.winfo_class() == "Canvas")
    crumb_size = max(tkfont.Font(root=root, font=w.cget("font")).actual("size")
                     for w in gw.crumb.winfo_children() if w.winfo_class() == "Label")
    chk("  '목록' 은 경로 글씨보다 크고 굵고, 꺾쇠는 선으로 그렸다 (글자보다 조금 작게)",
        tkfont.Font(root=root, font=back_lab.cget("font")).actual("size") > crumb_size
        and tkfont.Font(root=root, font=back_lab.cget("font")).actual("weight") == "bold"
        and back_cv.find_all() and U.h(10) <= back_cv.winfo_height() <= U.h(12)
        and gw.back_link.winfo_rootx() + gw.back_link.winfo_width() <= gw.side.winfo_rootx() + gw.side.winfo_width(),
        (back_lab.cget("font"), crumb_size, back_cv.winfo_height()))
    first_crumb = [w for w in gw.crumb.winfo_children() if w.winfo_class() == "Label"]
    chk("  경로 글씨와 '목록' 단추가 안 겹친다",
        max(w.winfo_rootx() + w.winfo_width() for w in first_crumb) <= gw.back_link.winfo_rootx(),
        (max(w.winfo_rootx() + w.winfo_width() for w in first_crumb), gw.back_link.winfo_rootx()))
    back = back_lab
    back.event_generate("<Button-1>")
    root.update()
    pump(root, lambda: False, 0.3)
    chk("'목록' 을 누르면 목록으로 돌아온다", gw._mode == "list" and gw.selected is None and gw.sido == "41"
        and gw.browse.winfo_ismapped(), (gw._mode, gw.selected, gw.sido))
    chk("  보던 자리 그대로다", abs(gw.vl.canvas.canvasy(0) - top_before) <= 1, (gw.vl.canvas.canvasy(0), top_before))
    # 맥의 Tk 는 가렸다 다시 담은 캔버스를 다시 그리지 않아서, 줄이 하나도 안 올라와 있었다
    # (여섯 줄은 보통 크기의 줄 수 - 글자를 크게 하면 덜 든다. 올라와 있는지·폭은 크기마다 본다)
    chk("  돌아온 목록의 줄이 화면에 올라와 있다 (폭도 제대로다)",
        len(rows()) >= (6 if U.TEXT_SIZE == 0 else 2) and all(r.f.winfo_ismapped() and r.body.winfo_width() > 100 for r in rows()),
        [(r.f.winfo_ismapped(), r.body.winfo_width()) for r in rows()][:3])
    chk("  돌아온 목록에 잘리거나 겹친 글이 없다", not row_trouble(), row_trouble()[:4])
    chk("  경로 줄에서 '목록' 단추가 빠진다", gw.back_link is None and "목록" not in texts(gw.crumb), texts(gw.crumb))

    print("  -- 카드의 오늘 표식")
    for code, want, line in ((low, "오늘 완료", "오늘 상금을 받았다"), (mid, "오늘 남음", "오늘 다시 이기면"),
                             (high, None, "처음 이기면 상금")):
        gw.select(code)
        pump(root, lambda: any("데리고 있는 포켓몬" in t for t in texts(gw.card))
             and gw.by_region[code]["name"] in texts(gw.card))
        root.update()
        tx = texts(gw.card)
        chips = [t.strip() for t in tx if t.strip() in ("오늘 완료", "오늘 남음")]
        chk("%s: 표식 %s" % (line, want or "없음"), chips == ([want] if want else []), chips)
        chk("  상금 줄: %s" % line, any(line in t for t in tx), [t for t in tx if "원" in t])
        chk("  카드 안에 눌린 것이 없다", not squeezed(gw.card), squeezed(gw.card)[:4])
        need, view = gw.card.winfo_reqheight(), gw.card_cv.winfo_height()
        # 보통 크기에서만 (글자를 크게 하면 굴려서 본다 - 굴려지는지는 위 카드 검사가 본다)
        if U.TEXT_SIZE == 0:
            chk("  굴리지 않아도 에이스까지 보인다", need <= view, (need, view))

    print("  -- 전국: 시·도 바로 가기와 256곳 목록")
    gw.to_nation()
    root.update()
    chk("전국은 시·도 바로 가기가 먼저다 (목록은 접혀 있다)",
        gw._mode == "list" and not gw.list_box.winfo_ismapped() and "시·도 바로 가기" in texts(gw.head))
    chk("  시·도 / 트레이너 로 바꿔 본다", {"시·도", "트레이너"} <= set(texts(gw.head)), texts(gw.head)[:8])
    chk("  전국 화면에 눌린 것이 없다", not squeezed(gw.win), squeezed(gw.win)[:4])
    gw.set_nation_view("trainer")
    root.update()
    pump(root, lambda: False, 0.3)
    chk("트레이너로 바꾸면 256곳 목록", gw.list_box.winfo_ismapped() and len(gw.vl.entries) == 256
        and "시·도 바로 가기" not in texts(gw.head), len(gw.vl.entries))
    chk("  지역 앞에 시·도가 붙는다", all(d[1].split(" ")[0] in
                                 [S.short_sido(sd["name"]) for sd in kmap["sido"]] for _k, d in gw.vl.entries),
        [d[1] for _k, d in gw.vl.entries][:3])
    chk("  256곳이어도 줄은 화면만큼", gw.vl.made < 40, gw.vl.made)
    chk("  잘리거나 겹친 글이 없다", not row_trouble(), row_trouble()[:4])
    chk("  눌린 것이 없다", not squeezed(gw.win), squeezed(gw.win)[:4])
    gw.set_filter("left")
    root.update()
    chk("  전국에서 오늘 남은 곳만: 두 곳 (난천, 경기 한 곳)",
        sorted(d[0]["region"] for _k, d in gw.vl.entries) == sorted([name_of["난천"], mid]),
        [d[0]["name"] for _k, d in gw.vl.entries])
    nr = rows()[0]
    gw.hover_row(nr.data[0]["region"], True)
    chk("  줄에 올리면 지도의 그 시·도가 밝아진다",
        gw.cv.itemcget("s%s" % sgg[nr.data[0]["region"]]["sido"], "outline") == "#ffffff")
    gw.hover_row(nr.data[0]["region"], False)
    ncode = nr.data[0]["region"]
    nr._click(None)
    chk("  줄을 누르면 그 시·도로 들어가 카드가 뜬다",
        pump(root, lambda: gw.by_region[ncode]["name"] in texts(gw.card)) and gw.sido == sgg[ncode]["sido"]
        and gw.selected == ncode, (gw.sido, gw.selected))
    gw.set_filter("all")
    gw.set_nation_view("sido")

    print("  -- 자정")
    chk("자정에 다시 불러올 예약이 걸려 있다", gw._reset_job is not None)
    calls = len(api.calls)
    gw._reset_day()
    # (불러온 답이 화면에 올라온 뒤에 다음 자정 예약이 걸린다 - 서버를 부른 순간만 보고 넘어가면 아직 없다.
    #  맥 CI 에서 그 틈에 걸려 떨어졌다.)
    chk("그때가 되면 다시 불러오고, 다음 자정을 또 예약한다",
        pump(root, lambda: len(api.calls) > calls and gw._reset_job is not None, 8), (api.calls[-2:], gw._reset_job))

    print("  -- 가장 작은 창")
    gw.win.geometry("900x600")
    gw.enter_sido("41")
    pump(root, lambda: False, 0.6)
    chk("가장 작은 창: 목록에 눌린 것이 없다", not squeezed(gw.win), squeezed(gw.win)[:4])
    # 줄 수는 보통 크기에서만 센다 (글자를 크게 하면 줄이 높아 덜 든다 - 굴려서 본다). 잘림·겹침은 크기마다 본다
    chk("가장 작은 창: 다섯 줄 넘게 보인다" if U.TEXT_SIZE == 0 else "가장 작은 창: 보이는 줄에 잘리거나 겹친 글이 없다",
        (len(rows()) >= 5 or U.TEXT_SIZE != 0) and not row_trouble(), (len(rows()), row_trouble()[:3]))
    right = max(gw.legend_cv.bbox(i)[2] for i in gw.legend_cv.find_all())
    chk("가장 작은 창: 범례가 칸 안에 든다", right <= gw.legend_cv.winfo_width(), (right, gw.legend_cv.winfo_width()))
    gw.to_nation()
    pump(root, lambda: False, 0.4)
    chk("가장 작은 창: 전국 요약이 옆 칸에 다 든다",
        gw.head.winfo_rooty() + gw.head.winfo_reqheight() <= gw.side.winfo_rooty() + gw.side.winfo_height(),
        (gw.head.winfo_reqheight(), gw.side.winfo_height()))
    gw.win.geometry("1040x700")
    api.cleared = {name_of["난천"]}
    api.today = set()
    gw.reload()
    pump(root, lambda: gw.by_region.get(low, {}).get("cleared") is False, 5)
    pump(root, lambda: False, 0.5)

    print("\n=== 확대와 끌기 ===")
    # 전국 지도도 휠로 키운다. **굴리는 순간** 그림이 커져야 한다 (다시 그리기 전에)
    gw.to_nation()
    root.update()
    b0 = gw.cv.bbox("s11")

    class E0(object):
        pass
    e0 = E0()
    sx, sy = tf(small[0]["center"])
    e0.x, e0.y, e0.delta = int(sx), int(sy), 120
    e0.x_root, e0.y_root = gw.cv.winfo_rootx() + e0.x, gw.cv.winfo_rooty() + e0.y
    gw._on_wheel(e0)
    b1 = gw.cv.bbox("s11")
    chk("전국: 휠을 굴린 즉시 커진다", (b1[2] - b1[0]) > (b0[2] - b0[0]) * 1.1, (b0, b1))
    pump(root, lambda: gw._redraw_job is None, 3)
    root.update()
    b2 = gw.cv.bbox("s11")
    chk("전국: 멈추면 같은 크기로 다시 그린다", abs((b2[2] - b2[0]) - (b1[2] - b1[0])) <= 3, (b1, b2))
    # 범례는 지도와 다른 캔버스다. 지도를 키우고 도형을 올려도 범례 자리를 못 덮는다.
    gw._hover_sido("41", True)
    root.update()
    map_bottom = gw.cv.winfo_rooty() + gw.cv.winfo_height()
    chk("범례는 지도 캔버스 아래 따로 있다", gw.legend_cv.winfo_rooty() >= map_bottom
        and gw.legend_cv.find_all(), (gw.legend_cv.winfo_rooty(), map_bottom))
    gw._hover_sido("41", False)
    gw.enter_sido("28")
    root.update()

    def extent():
        xs = []
        for i in gw.cv.find_withtag("region"):
            bb = gw.cv.bbox(i)
            if bb:
                xs.append(bb)
        return min(b[0] for b in xs), max(b[2] for b in xs)

    x0, x1 = extent()

    class E(object):
        def __init__(self, x, y, delta=0):
            self.x, self.y, self.delta = x, y, delta
            self.x_root = gw.cv.winfo_rootx() + x
            self.y_root = gw.cv.winfo_rooty() + y

    cw, ch = gw.cv.winfo_width(), gw.cv.winfo_height()
    for _ in range(3):
        gw._on_wheel(E(cw // 2, ch // 2, 120))
    pump(root, lambda: gw._redraw_job is None, 3)
    root.update()
    y0, y1 = extent()
    chk("휠로 키운다", gw.zoom > 1.45 and (y1 - y0) > (x1 - x0) * 1.4, (gw.zoom, x1 - x0, y1 - y0))
    chk("키우면 '원래 크기' 가 보인다",
        any(gw.cv.itemcget(i, "text") == "원래 크기" for i in gw.cv.find_withtag("reset")))
    sel_before = gw.selected
    code = next(d["code"] for d in kmap["sgg"] if d["name"] == "연수구")
    gw._drag_start(E(300, 300))
    gw._drag_move(E(360, 330))
    gw._drag_move(E(420, 340))
    moved = list(gw.pan)
    gw._click_region(code)          # 놓는 순간의 클릭
    gw._drag_end(E(420, 340))
    chk("끌면 옮겨진다", moved != [0.0, 0.0], moved)
    chk("끌고 놓은 자리를 고르지 않는다", gw.selected == sel_before, gw.selected)
    pump(root, lambda: not gw._dragged, 2)
    gw._click_region(code)
    chk("그냥 누르면 고른다", gw.selected == code, gw.selected)
    for _ in range(8):
        gw._on_wheel(E(cw // 2, ch // 2, -120))
    chk("줄이면 원래 크기에서 멈춘다", gw.zoom == 1.0 and gw.pan == [0.0, 0.0], (gw.zoom, gw.pan))
    gw._on_wheel(E(cw // 2, ch // 2, 120))
    gw.to_nation()

    # 윈도우처럼 휠이 창으로 가도, 창의 휠 처리가 포인터 밑의 지도를 찾아 키운다
    gw.enter_sido("28")
    root.update()
    U.install_wheel(gw.win)
    top = gw.win.winfo_toplevel()

    class TopE(object):
        pass
    te = TopE()
    te.x_root = gw.cv.winfo_rootx() + cw // 3
    te.y_root = gw.cv.winfo_rooty() + ch // 3
    te.x, te.y = te.x_root - top.winfo_rootx(), te.y_root - top.winfo_rooty()   # 창 기준
    te.delta = 120
    under = top.winfo_containing(te.x_root, te.y_root)
    handler = None
    w = under
    while w is not None and handler is None:
        handler = getattr(w, "wheel_handler", None)
        w = getattr(w, "master", None)
    chk("포인터 밑의 지도에 휠 처리가 붙어 있다", handler is not None, under)
    if handler:
        handler(te)
    chk("창을 거쳐 온 휠로도 키운다", gw.zoom > 1.0, gw.zoom)
    # 휠 아래 점이 제자리에 있다: 그 점의 지도 좌표가 키우기 전후로 같다
    gw._reset_view()
    cxp, cyp = cw / 2.0, gw.cv.winfo_height() / 2.0
    mx, my = cw // 3, ch // 3
    handler(te)
    z, (px, py) = gw.zoom, gw.pan
    back_x = (mx - cxp - px) / z + cxp
    back_y = (my - cyp - py) / z + cyp
    chk("휠 아래 점이 그 자리에 머문다", abs(back_x - mx) < 1.5 and abs(back_y - my) < 1.5,
        (back_x, back_y, mx, my))
    gw.to_nation()
    chk("전국으로 나가면 확대가 풀린다", gw.zoom == 1.0, gw.zoom)

    gw.enter_sido("47")
    root.update()
    dashed = [i for i in gw.cv.find_all() if gw.cv.type(i) == "rectangle" and gw.cv.itemcget(i, "dash")]
    chk("경북: 울릉군을 당겨 그리고 점선 상자를 두른다", len(dashed) == 1, len(dashed))

    print("\n=== 배틀 창 ===")
    region = name_of["담죽"]
    gw.select(region)
    pump(root, lambda: any("도전하기" in t for t in texts(gw.card)))
    gw.challenge(region)
    chk("배틀 창이 뜬다", pump(root, lambda: gw.battle is not None))
    b = gw.battle
    chk("시작 연출이 끝나고 기술을 고른다", pump(root, lambda: not b.busy and b.mode == "moves", 30), b.mode)
    root.update_idletasks()
    sh = root.winfo_screenheight()
    wx1, wy1, wx2, wy2 = PLAT.work_area(root.winfo_screenwidth(), sh)
    chk("창이 독·메뉴 막대를 뺀 화면 안에 들어온다",
        b.win.winfo_rooty() >= wy1 and b.win.winfo_rooty() + b.win.winfo_height() <= wy2,
        (b.win.winfo_rooty(), b.win.winfo_height(), wy1, wy2))
    balls = [cv_i for cv_i in b.box["me"]["balls"]]
    shown_balls = [i for i in balls if b.cv.itemcget(i, "image") == str(b.photos["ball"])]
    chk("내 남은 포켓몬 수만큼 몬스터볼 그림", len(shown_balls) == len(party), len(shown_balls))
    chk("상대는 여섯 개 볼", sum(1 for i in b.box["foe"]["balls"]
                            if b.cv.itemcget(i, "image") in (str(b.photos["ball"]), str(b.photos["ball_out"]))) == 6)
    cv = b.cv
    chk("장면 폭이 창 폭을 안 넘는다", cv.winfo_reqwidth() <= b.win.winfo_width(),
        (cv.winfo_reqwidth(), b.win.winfo_width()))
    for who in ("me", "foe"):
        inside, bb = canvas_inside(cv, b.box[who]["bg"])
        chk("%s 이름표가 장면 안에 있다" % who, inside, (bb, cv.winfo_width()))
    inside, bb = canvas_inside(cv, b.box["me"]["hp"])
    chk("내 체력 숫자가 장면 안에 있다", inside and cv.itemcget(b.box["me"]["hp"], "text"), bb)
    foe = b.shown.get("foe") or {}
    foe_hp = cv.itemcget(b.box["foe"]["hp"], "text")
    chk("상대 체력도 숫자로 보인다", foe_hp == "%d / %d" % (foe.get("hp", -1), foe.get("maxhp", -1)),
        (foe_hp, foe.get("hp"), foe.get("maxhp")))
    fb, hb = cv.bbox(b.box["foe"]["bg"]), cv.bbox(b.box["foe"]["hp"])
    chk("상대 체력 숫자가 이름표 안에 있다",
        hb and fb[0] <= hb[0] and hb[2] <= fb[2] and fb[1] <= hb[1] and hb[3] <= fb[3], (hb, fb))
    last_ball = cv.bbox(b.box["foe"]["balls"][-1])
    chk("상대 체력 숫자가 몬스터볼과 안 겹친다", last_ball and last_ball[2] < hb[0], (last_ball, hb))
    bar = cv.bbox(b.box["foe"]["bar"])
    chk("상대 체력 숫자가 체력 막대 아래", bar and bar[3] <= hb[1], (bar, hb))
    b._bar("foe", 7, foe.get("maxhp") or 1)
    chk("상대 체력 숫자가 막대와 같이 줄어든다",
        cv.itemcget(b.box["foe"]["hp"], "text") == "7 / %d" % (foe.get("maxhp") or 1))
    b._bar("foe", foe.get("hp", 0), foe.get("maxhp") or 1)
    chk("포켓몬 그림이 선다", pump(root, lambda: all(cv.itemcget(b.sprite[w], "image") for w in ("me", "foe")), 10))
    # 옆으로 긴 도트: 스토마(98x15)는 높이에 맞추면 392px 로 받침 밖까지 넘쳤다.
    wide = Image.new("RGBA", (98, 15), (0, 0, 0, 0))
    ImageDraw.Draw(wide).rectangle((0, 0, 97, 14), fill=(200, 160, 90, 255))
    buf = io.BytesIO()
    wide.save(buf, "PNG")
    keep_png, api.png = api.png, buf.getvalue()
    was = dict(b.shown["foe"])
    b.set_mon("foe", dict(was, num=9998))              # 다른 검사와 캐시가 안 겹치는 번호
    pump(root, lambda: b.anims.get("foe") and b.anims["foe"][0][0].width() > 200, 10)
    wbb = cv.bbox(b.sprite["foe"])
    cap = GB.U.h(GB.MON_W["foe"])                       # (배틀 창 크기 배율을 탄 값 - battle_zoom)
    chk("옆으로 긴 도트는 받침 폭(%dpx)을 안 넘는다" % cap,
        wbb is not None and wbb[2] - wbb[0] <= cap + 1, wbb)
    chk("  그래도 화면 안에 있다", canvas_inside(cv, b.sprite["foe"])[0], wbb)
    api.png = keep_png
    b.set_mon("foe", was)
    pump(root, lambda: b.anims.get("foe") and b.anims["foe"][0][0].width() < 200, 10)

    # 창을 끌어서 크기를 바꾼다 (1.10.3, battle_zoom). 자세한 것은 test_battle_zoom 이 실시간·레이드
    # 창으로 본다 - 여기서는 관장 창도 같은 길을 타는지만 본다.
    print("\n=== 배틀 창 크기 바꾸기 ===")
    chk("관장 배틀 창도 끌어서 크기를 바꿀 수 있다", tuple(bool(x) for x in b.win.resizable()) == (True, True)
        and tuple(b.win.minsize()) == b.zoom_min(), (b.win.resizable(), b.win.minsize()))
    size0 = (b.win.winfo_width(), b.win.winfo_height())
    zoom0, shown0, mode0 = b.zoom, (b.shown["me"]["name"], b.shown["foe"]["name"]), b.mode
    said0, moves0 = b.msg.cget("text"), [t for t in texts(b.left) if "PP" in t]
    lo_w, lo_h = b.zoom_min()
    b.win.geometry("%dx%d" % (lo_w, lo_h))
    pump(root, lambda: b._zoom_size == (lo_w, lo_h) and b._zoom_job is None, 8)
    pump(root, lambda: False, 0.4)
    b.win.update_idletasks()
    bad = squeezed(b.win)
    ins = [canvas_inside(b.cv, b.box[w_]["bg"])[0] and canvas_inside(b.cv, b.box[w_]["name"])[0] for w_ in ("me", "foe")]
    chk("  가장 작게 줄인다 (%d x %d, 배율 %.2f): 그 크기로 남고, 눌린 것 없이 이름표가 장면 안에 있다" % (lo_w, lo_h, b.zoom),
        (b.win.winfo_width(), b.win.winfo_height()) == (lo_w, lo_h) and b.zoom <= zoom0 and not bad and all(ins),
        (b.win.winfo_width(), b.win.winfo_height(), b.zoom, bad[:3], ins))
    pump(root, lambda: all(cv.itemcget(b.sprite[w_], "image") for w_ in ("me", "foe")), 10)

    def covered(sprite, box):
        a_, b_ = cv.bbox(sprite), cv.bbox(box)
        if not a_ or not b_:
            return 0
        return max(0, min(a_[2], b_[2]) - max(a_[0], b_[0])) * max(0, min(a_[3], b_[3]) - max(a_[1], b_[1]))
    cover = (covered(b.sprite["me"], b.box["foe"]["bg"]), covered(b.sprite["foe"], b.box["me"]["bg"]))
    chk("  **가장 작게 줄여도 포켓몬이 이름표에 가려지지 않는다** (내 포켓몬 ↔ 상대 이름표, 상대 포켓몬 ↔ 내 이름표)", cover == (0, 0),
        (cover, cv.bbox(b.sprite["me"]), cv.bbox(b.box["foe"]["bg"]), cv.bbox(b.sprite["foe"]), cv.bbox(b.box["me"]["bg"])))
    chk("  판은 그대로다: 나와 있는 포켓몬, 기술 칸, 마지막 말, 트레이너 그림", (b.shown["me"]["name"], b.shown["foe"]["name"]) == shown0
        and b.mode == mode0 and [t for t in texts(b.left) if "PP" in t] == moves0 and b.msg.cget("text") == said0
        and pump(root, lambda: b.photos.get("trainer") is not None and all(cv.itemcget(b.sprite[w_], "image") for w_ in ("me", "foe")), 10),
        (b.mode, b.msg.cget("text")))
    # 줄인 창에서는 교체·기권이 옆으로 나란히 서서, 아래의 기술 설명 칸이 다섯 줄(윈도우에서 가장 긴 설명)을 담는다
    long_desc = ("상대의 지닌 물건을 탁 쳐서 떨어뜨려 배틀이 끝날 때까지 사용할 수 "
                 "없게 한다. 물건을 가진 상대에게는 데미지를 더 준다.")
    keep_hint = b.hint.cget("text")
    b.hint.configure(text=long_desc)
    b.win.update_idletasks()
    hint_pt = abs(int(b.hint.tk.splitlist(b.hint.cget("font"))[1]))
    same_row = abs(b.switch_btn.holder.winfo_rooty() - b.forfeit_btn.holder.winfo_rooty()) <= 2
    chk("  줄인 창: 교체·기권 단추가 옆으로 나란히 서고, 기술 설명 칸이 가장 긴 설명을 담는다 (윈도우 글꼴로 다섯 줄 %d <= %d)"
        % (5 * 2 * hint_pt, b.hint.winfo_height()), same_row and b.hint.winfo_reqheight() <= b.hint.winfo_height()
        and b.hint.winfo_height() >= 5 * 2 * hint_pt and not squeezed(b.win),
        (same_row, b.hint.winfo_reqheight(), b.hint.winfo_height(), hint_pt, squeezed(b.win)[:2]))
    b.hint.configure(text=keep_hint)
    chk("  그 크기를 기억해 둔다 (관장 창의 것으로)", app.settings.get("battleSize", {}).get("gym") == [lo_w, lo_h], app.settings.get("battleSize"))
    b.win.geometry("%dx%d" % size0)
    pump(root, lambda: b._zoom_size == size0 and b._zoom_job is None, 8)
    pump(root, lambda: all(cv.itemcget(b.sprite[w_], "image") for w_ in ("me", "foe")), 10)
    pump(root, lambda: False, 0.3)
    bad = squeezed(b.win)
    chk("  처음 크기로 되돌리면 처음 배율이다", b.zoom == zoom0 and (b.win.winfo_width(), b.win.winfo_height()) == size0 and not bad,
        (b.zoom, zoom0, bad[:3]))
    app.settings.pop("battleSize", None)                # (뒤의 검사들은 기본 크기로 뜬 창을 본다)
    chk("트레이너 도트가 선다", pump(root, lambda: cv.itemcget(b.trainer_item, "image"), 10))
    cells = b.left.winfo_children()[0].winfo_children()
    chk("기술 네 칸", len(cells) == 4, len(cells))
    chk("기술 칸에 눌린 것이 없다", not squeezed(b.win), squeezed(b.win)[:4])
    chk("기술 칸에 위력·PP 가 보인다",
        any("PP" in t for t in texts(b.left)) and any("위력" in t for t in texts(b.left)), texts(b.left)[:8])

    b.open_switch()
    root.update()
    pump(root, lambda: False, 0.5)
    grid = b.left.winfo_children()[1]
    cells = grid.winfo_children()
    chk("교체 칸이 파티 수만큼", len(cells) == len(party), len(cells))
    tallest = max(c.winfo_height() for c in cells)
    chk("교체 칸이 제 크기 (그림 칸이 글자 수로 커지지 않는다)", tallest <= U.h(110), tallest)
    chk("교체 칸에 이름과 레벨", all(any(k in t for t in texts(grid)) for k in ("뮤츠", "Lv.100", "피카츄")),
        texts(grid))
    chk("교체 화면에 눌린 것이 없다", not squeezed(b.win), squeezed(b.win)[:4])
    chk("돌아가기가 있다", any("돌아가기" in t for t in texts(b.left)))
    b.open_switch(forced=True)
    root.update()
    chk("강제 교체에는 돌아가기가 없다", not any("돌아가기" in t for t in texts(b.left)))
    b.show_commands()

    played = []
    orig_play = GB.FX.Effect.play
    GB.FX.Effect.play = lambda self: (played.append(self.style), orig_play(self))[1]
    # 기술 1~4 키 (12/21 게시판) - 칸을 누른 것과 같이 use_move 를 부른다
    from poketdesktop import battle_keys as BK

    class _Ev(object):
        def __init__(self, widget):
            self.widget = widget
    seen = []
    b.use_move = seen.append
    entry = tk.Entry(b.win)
    try:
        b.open_switch()
        r_sw = BK.press(b, 0)
        b.show_commands()
        root.update()
        keys = [m["key"] for m in (b._key_moves or [])]
        r1, r2 = BK.press(b, 0, _Ev(b.win)), BK.press(b, 1)
        r_typing = BK.press(b, 2, _Ev(entry))
        b.busy = True
        r_busy = BK.press(b, 2)
        b.busy = False
        r_far = BK.press(b, len(keys))
    finally:
        del b.use_move
        entry.destroy()
    chk("1~4 · 숫자판 1~4 를 창에 건다", all(b.win.bind(s % n) for n in range(1, 5)
                                         for s in ("<KeyPress-%d>", "<KeyPress-KP_%d>")))
    chk("  교체 화면에서는 아무 일도 없다", r_sw is None and seen[:1] != [None] and len(keys) >= 2, (r_sw, seen))
    chk("  기술 칸에서 1 · 2 = 첫째 · 둘째 기술", r1 == r2 == "break" and seen == keys[:2], (seen, keys))
    chk("  글 칸에 적는 숫자 · 바쁠 때 · 없는 칸은 안 쓴다", r_typing is None and r_busy is None and r_far is None
        and seen == keys[:2], (r_typing, r_busy, r_far, seen))
    # 메가진화 5 키 (12/22 게시판) - '메가진화' 단추를 누른 것과 같다
    b.mega.show(False)
    r_hidden = BK.press_mega(b)
    b.mega.show(True)
    r_on, on1 = BK.press_mega(b, _Ev(b.win)), b.mega.on
    r_off, on2 = BK.press_mega(b), b.mega.on
    entry = tk.Entry(b.win)
    r_typing = BK.press_mega(b, _Ev(entry))
    entry.destroy()
    b.busy = True
    r_busy = BK.press_mega(b)
    b.busy = False
    chk("5 키 · 숫자판 5 로 메가진화를 켜고 끈다 (단추가 보일 때)", b.win.bind("<KeyPress-5>") and b.win.bind("<KeyPress-KP_5>")
        and r_on == r_off == "break" and on1 and not on2, (r_on, on1, r_off, on2))
    chk("  단추가 없을 때 · 글 칸에 적는 숫자 · 바쁠 때는 안 쓴다", r_hidden is None and r_typing is None and r_busy is None
        and not b.mega.on, (r_hidden, r_typing, r_busy))
    BK.press_mega(b)
    chk("  켜 두면 다음 기술에 실린다 (한 번 꺼내면 꺼진다)", b.mega.take() is True and not b.mega.on)
    b.mega.show(b.view.get("canMega"))
    turn0 = b.view["turn"]
    b.use_move("PSYSTRIKE")
    chk("한 턴이 돈다", pump(root, lambda: not b.busy and b.view["turn"] > turn0, 30), b.view["turn"])
    chk("기술을 쓰면 연출이 돈다", len(played) >= 1, played)

    # **물기류는 과녁 가운데에서 위아래로 맞물린다.** 예전에는 윗니·아랫니
    # 줄이 좌우로 갈라져 서로 반대쪽을 봐서 대각선으로 보였다 (사용자 제보).
    # 다 닫힌 순간(마무리 충격 바로 앞)의 진짜 캔버스를 찍어 본다.
    md = dex.moves["CRUNCH"]
    chk("깨물어부수기는 이빨 연출", GB.FX.style_of(md) == "bite", GB.FX.style_of(md))
    # 앞 기술에 맞아 흔들리던 것(_shake)이 멈춘 뒤에 잰다 - 흔들리는 도중에 시작하면 과녁이 6px 까지 어긋나 있다 (윈도우 CI)
    pump(root, lambda: not b.busy and abs(b.cv.coords(b.sprite["foe"])[0] - b.foe_pos[0]) < 0.5, 30)
    root.update()
    shot = {"center": b._center("foe")}
    orig_burst = GB.FX.Effect.burst

    def spy_burst(self):
        if self.style == "bite" and "polys" not in shot:
            shot["polys"] = [b.cv.coords(i) for i in self.items
                             if b.cv.type(i) == "polygon"]
        return orig_burst(self)
    GB.FX.Effect.burst = spy_burst
    b._pending_data = {"battle": b.view}
    b._play_fx({"t": "move", "who": "me", "move": md["kr"], "moveType": md["type"],
                "cat": md["cat"]}, "me", "foe")
    pump(root, lambda: "polys" in shot, 10)
    GB.FX.Effect.burst = orig_burst
    polys = shot.get("polys") or []
    cx, cy = shot.get("center") or (0, 0)
    xs = [c[k] for c in polys for k in range(0, len(c), 2)]
    mid = [sum(c[1::2]) / 3.0 for c in polys]
    chk("물기: 다 닫힌 순간 이빨 일곱 개", len(polys) == 7, len(polys))
    chk("물기: 이빨이 과녁 가운데에 선다 (대각선이 아니다)",
        xs and abs(sum(xs) / len(xs) - cx) < 3, (xs and sum(xs) / len(xs), cx))
    chk("물기: 윗니 넷은 위, 아랫니 셋은 아래",
        sum(1 for y in mid if y < cy) == 4 and sum(1 for y in mid if y > cy) == 3,
        [round(y - cy) for y in mid])
    chk("물기: 연출이 끝까지 돈다", pump(root, lambda: b.fx is None, 10))

    # 끝까지 둔다: 가장 센 기술로
    for _ in range(80):
        if b.view.get("over"):
            break
        pump(root, lambda: not b.busy, 30)
        v = b.view
        if v.get("over"):
            break
        if v.get("needSwitch"):
            slot = next(i for i, m in enumerate(v["me"]["team"]) if not m["fainted"])
            b.do_switch(slot)
        else:
            mm = v["me"]["team"][v["me"]["slot"]]
            k = max([m for m in mm["moves"] if m["pp"] > 0], key=lambda m: m.get("power") or 0)["key"]
            b.use_move(k)
        pump(root, lambda: b.busy is False, 30)
    pump(root, lambda: not b.busy, 30)
    root.update()
    pump(root, lambda: False, 0.3)
    chk("이긴다", b.view.get("result") == "won", b.view.get("result"))
    tx = texts(b.left)
    chk("결과: 승리와 상금", "승리!" in tx and any("상금 2,500원" in t for t in tx), tx)
    chk("결과 화면에 눌린 것이 없다 (지도로 돌아가기)", not squeezed(b.win), squeezed(b.win)[:4])
    chk("끝나면 교체·기권을 못 누른다", not b.switch_btn.enabled and not b.forfeit_btn.enabled,
        (b.switch_btn.enabled, b.forfeit_btn.enabled))
    calls = len(api.calls)
    b.close()
    chk("닫으면 앱에서 빠진다", app.gym_battle is None)
    chk("닫으면 지도가 다시 불러온다", pump(root, lambda: len(api.calls) > calls, 5), api.calls[-3:])
    won_region = name_of["담죽"]
    t0 = time.time()
    seen = pump(root, lambda: gw.data and gw.by_region.get(won_region, {}).get("cleared"), 20)
    print("       (지도를 다시 불러오는 데 %.1f초)" % (time.time() - t0))
    chk("이긴 곳이 지도에 반영된다", seen,
        (gw.data and gw.data["cleared"], len(api.cleared), gw.alive, gw._loading, gw.status.cget("text")))

    print("\n=== 판 처음의 안내 (전설·환상 한 마리, 시즌 3) ===")
    api.region = name_of["지우"]
    api.tb = TB.TrainerBattle(dex, [dict(m) for m in party], api.by_region[api.region], random.Random(3))
    evs = api.tb.start()
    note_text = "전설·환상 포켓몬은 한 팀에 1마리만 데려갈 수 있어서 루기아 은(는) 이번에 쉽니다."
    evs.insert(1, {"t": "note", "text": note_text})
    said = []
    real_say = GB.GymBattleWindow.say
    GB.GymBattleWindow.say = lambda self, text: (said.append(text), real_say(self, text))[1]
    try:
        nb = GB.GymBattleWindow(app, api._out(evs))
        pump(root, lambda: not nb.busy, 30)
    finally:
        GB.GymBattleWindow.say = real_say
    chk("인사 뒤에 안내 한 줄을 보여 준다", note_text in said, said[:4])
    chk("  그다음 기술을 고른다", nb.mode == "moves" and not nb.busy, (nb.mode, nb.busy))
    nb.close()
    api.tb = None

    print("\n=== 등장 연출: 서 있는 배틀 그림을 먼저 보이지 않는다 (11/19 지우) ===")
    # 지우는 연출 첫 장이 책상 앞에 앉은 모습이다. 연출 그림을 받는 동안 서 있는 배틀 그림이 보이면
    # '서 있다가 -> 연출 -> 다시 서 있기' 가 된다. 받아 둔 연출 그림을 지우고, 받기를 일부러 늦춘다.
    jt = api.by_region[name_of["지우"]]
    entry_key = jt.get("entrySprite")
    chk("지우에게 등장 연출이 있다", bool(entry_key), entry_key)
    entry_file = os.path.join(config.data_dir(), "trainers", "%s.png" % entry_key)
    if os.path.exists(entry_file):
        os.remove(entry_file)
    gate = threading.Event()
    real_sprite = api.gym_sprite
    fetched = []

    def slow_sprite(key):
        if key == entry_key:
            fetched.append(key)
            gate.wait(5.0)
        return real_sprite(key)
    api.gym_sprite = slow_sprite
    try:
        api.region = name_of["지우"]
        api.tb = TB.TrainerBattle(dex, [dict(m) for m in party], jt, random.Random(3))
        eb = GB.GymBattleWindow(app, api._out(api.tb.start()))
        st = lambda: eb.cv.itemcget(eb.trainer_item, "state")   # noqa: E731
        chk("창을 연 직후 배틀 그림이 숨겨져 있다", st() == "hidden", st())
        pump(root, lambda: bool(eb.cv.itemcget(eb.trainer_item, "image")), 5)
        chk("  배틀 그림이 먼저 와도 숨긴 채다", bool(eb.cv.itemcget(eb.trainer_item, "image")) and st() == "hidden",
            (eb.cv.itemcget(eb.trainer_item, "image"), st()))
        w0, h0 = eb.win.winfo_width(), eb.win.winfo_height()
        eb.win.geometry("%dx%d" % (w0 - 120, h0 - 80))         # 받는 중에 창 크기를 바꿔 장면을 새로 짓는다
        pump(root, lambda: False, 0.6)
        chk("  받는 중에 장면을 새로 지어도 숨긴 채다", st() == "hidden", st())
        gate.set()
        chk("연출이 시작된다", pump(root, lambda: eb._entry is not None and eb._entry["item"] is not None, 10))
        e = eb._entry
        chk("  장을 한꺼번에 만들지 않는다 (보일 때 한 장씩)", 0 < len(e["photos"]) < len(e["src"]),
            (len(e["photos"]), len(e["src"]) if e["src"] else None))
        chk("  재생 중에도 배틀 그림은 숨긴 채다", st() == "hidden", st())
        chk("  연출이 끝나고 판이 시작된다", pump(root, lambda: not eb.busy, 30), eb.busy)
        chk("  끝나면 배틀 그림이 다시 보인다", st() in ("normal", ""), st())
        chk("  연출 그림은 한 번만 받았다", fetched == [entry_key], fetched)
        eb.close()
    finally:
        gate.set()
        api.gym_sprite = real_sprite
        api.tb = None

    print("\n=== 등장 연출 그림 미리 받기 (카드를 볼 때) ===")
    # 미리 받는 중에 배틀 창이 같은 그림을 찾으면 두 번 받지 않고 앞의 받기를 기다린다 (그림 이름마다 잠금)
    if os.path.exists(entry_file):
        os.remove(entry_file)
    gate2 = threading.Event()
    calls2 = []

    def gated_sprite(key):
        calls2.append(key)
        gate2.wait(5.0)
        return real_sprite(key)
    api.gym_sprite = gated_sprite
    try:
        ui_gym.prefetch_trainer(root, api, entry_key)
        pump(root, lambda: bool(calls2), 3)
        got = []
        th = threading.Thread(target=lambda: got.append(ui_gym._trainer_file(api, entry_key)))
        th.start()
        pump(root, lambda: False, 0.3)
        gate2.set()
        th.join(10)
        pump(root, lambda: False, 0.3)
        chk("미리 받는 중에 또 찾아도 한 번만 받는다", calls2 == [entry_key], calls2)
        chk("  기다린 쪽도 받은 파일을 쓴다", got == [entry_file] and os.path.getsize(entry_file) > 0, got)
        ui_gym.prefetch_trainer(root, api, None)        # 연출이 없는 관장 - 아무것도 안 한다
        pump(root, lambda: False, 0.2)
        chk("  연출이 없으면 받지 않는다", calls2 == [entry_key], calls2)
    finally:
        gate2.set()
        api.gym_sprite = real_sprite

    # 미리 받기가 실패하면(느린 망 timeout 등) 기다리던 배틀 창은 또 받지 않고 바로 연출 없이 시작한다
    if os.path.exists(entry_file):
        os.remove(entry_file)
    gate3 = threading.Event()
    calls3 = []

    def failing_sprite(key):
        calls3.append(key)
        gate3.wait(5.0)
        return None
    api.gym_sprite = failing_sprite
    try:
        ui_gym.prefetch_trainer(root, api, entry_key)
        pump(root, lambda: bool(calls3), 3)
        got3 = []
        th = threading.Thread(target=lambda: got3.append(ui_gym._trainer_file(api, entry_key)))
        th.start()
        pump(root, lambda: False, 0.3)
        gate3.set()
        th.join(10)
        chk("미리 받기가 방금 실패했으면 기다린 쪽은 다시 받지 않는다", calls3 == [entry_key] and got3 == [None],
            (calls3, got3))
    finally:
        gate3.set()
        api.gym_sprite = real_sprite
        ui_gym._FILE_FAILED.clear()
    chk("카드 자료에 연출 그림 이름이 실린다", api.gym_trainer(name_of["지우"]).get("entrySprite") == entry_key)

    print("\n=== 쓰러진 채 닫았다가 이어 하기 ===")
    api.region = name_of["지우"]
    api.tb = TB.TrainerBattle(dex, [dict(m) for m in party], api.by_region[api.region], random.Random(3))
    api.tb.start()
    api.tb.me_team[api.tb.mi].hp = 0                # 내 선수가 쓰러졌고
    api.tb.need_switch = True                       # 서버는 교체를 기다린다
    rb = GB.GymBattleWindow(app, api._out([]))      # 이벤트 없음 = 이어 하기
    root.update()
    chk("이어 하면 교체 화면부터", rb.mode == "switch" and not any("돌아가기" in t for t in texts(rb.left)),
        (rb.mode, texts(rb.left)[:3]))
    chk("관장 판에는 '관전 N명' 을 안 적는다", not rb.cv.find_withtag("watchers"))
    rb.close()

    print("\n=== 관전 N명 (길드전 공격) ===")
    wb = GB.GymBattleWindow(app, dict(api._out([]), watchers=0))
    root.update()

    def badge(w_):
        return [w_.cv.itemcget(i, "text") for i in w_.cv.find_withtag("watchers") if w_.cv.type(i) == "text"]
    chk("길드전 판이면 장면 오른쪽 위에 '관전 0명'", badge(wb) == ["관전 0명"], badge(wb))
    wb.set_watchers("w%d" % wb.bid, 3)
    chk("  길드에서 '관전 3명' 이 밀려오면 고친다", badge(wb) == ["관전 3명"], badge(wb))
    wb.set_watchers("w%d" % (wb.bid + 1), 9)
    wb.set_watchers(wb.bid, 9)
    chk("  다른 판(친선전 번호 포함)의 것은 안 바꾼다", badge(wb) == ["관전 3명"], badge(wb))
    t_ = [i for i in wb.cv.find_withtag("watchers") if wb.cv.type(i) == "text"][0]
    inside_, bb_ = canvas_inside(wb.cv, t_)
    chk("  장면 안에 있다", inside_, bb_)
    wb._finish_play_data = None
    wb._pending_data = {"battle": wb.view, "watchers": 5}
    wb._finish_play()
    chk("  한 턴의 응답에 실린 수로도 고친다", badge(wb) == ["관전 5명"], badge(wb))
    wb.close()
    api.tb = None

    print("\n=== 기권 (이스터에그) ===")
    region = name_of["나여조경석"]
    gw.challenge(region)
    chk("다시 뜬다", pump(root, lambda: gw.battle is not None and not gw.battle.busy, 30))
    b = gw.battle
    chk("이스터에그 배틀: 혼자 선 그림", pump(root, lambda: b.photos.get("trainer") is not None, 10)
        and b.photos["trainer"].width() == int(round(47 * GB.Z.K)),      # (배틀 창 크기 배율만큼 늘린다)
        b.photos.get("trainer") and b.photos["trainer"].width())
    inside, bb = canvas_inside(b.cv, b.trainer_item)
    chk("이스터에그 배틀: 그림이 장면 안에 있다", inside and bb[1] >= 0, (bb, b.cv.winfo_width()))
    b._send("forfeit")
    chk("기권하면 결과로", pump(root, lambda: b.view.get("over") and not b.busy, 30), b.view.get("result"))
    root.update()
    pump(root, lambda: False, 0.3)
    chk("기권 결과에 눌린 것이 없다", not squeezed(b.win), squeezed(b.win)[:4])
    chk("기권은 상금이 없다", not any("상금" in t for t in texts(b.left)), texts(b.left))
    # 기술 연출이 도는 **도중에** 창을 닫는다. CI 러너가 느려서 실제로 났던 일이다 -
    # 안전 타이머가 먼저 넘어가 연출 참조를 놓치면 닫을 때 못 멈추고, 연출이 없어진
    # 캔버스를 지우다 TclError 를 냈다.
    md = dex.moves["FLAMETHROWER"]
    b._pending_data = {"battle": b.view}
    b._play_fx({"t": "move", "who": "me", "move": md["kr"], "moveType": md["type"], "cat": md["cat"]},
               "me", "foe")
    b.fx = None                              # 안전 타이머가 먼저 넘어간 것과 같은 상태
    b.close()

    gw.close()
    pump(root, lambda: False, 2.0)          # 닫은 뒤에도 남은 연출·예약이 다 돌 때까지
    chk("콜백에서 난 예외가 없다", not callback_errors, callback_errors[:2])
    root.destroy()
    print()
    print("합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
