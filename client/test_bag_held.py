# -*- coding: utf-8 -*-
"""가방의 [지닌 포켓몬] 칸 (게시판 #1147).

    python client/test_bag_held.py

**창을 진짜로 띄운다** (가짜 서버). 기본 테마와 DP 계열 테마 여섯을 하나씩 따로 띄워 본다 (test_bag_bottlecap 과 같은 식).
못 박는 것:

  1. 칸을 누르기 전에는 받지 않는다. 누르면 GET /api/pokemon/held 하나만 받고, 도구 이름 → 포켓몬 이름(같으면 레벨
     높은 것) 차례로 세운다. 줄에 이름(별명) · Lv · 따라다님 · 도구 이름 · 둘 이상이 지닌 도구의 'N마리' · [벗기기].
  2. 찾기: 도구 이름 · 도구 열쇠 · 별명 · 종 이름. 맞는 것이 없으면 안내 글, 지우면 다시 전부.
  3. [벗기기] 를 누르면 그 줄만 '넣는 중' (또 눌러도 한 번만 간다, 다른 줄은 이어 눌러도 된다) → 줄이 빠지고
     가방 도구 칸(bag_changed) · 포켓몬 관리 창(그 포켓몬만 refresh_some) · 바탕화면(request_sync) 을 맞춘다.
     서버가 거절하면 그 까닭을 적고 조용히 다시 받는다. 줄의 다른 곳을 눌러서는 벗기지 않는다.
  4. 손 모양은 [벗기기] 위에서만 (캔버스 테마).
  5. 다른 칸을 보다 돌아오면 · 허브에서 가방 탭을 다시 고르면 조용히 다시 받는다.
     DP 계열은 왼쪽 주머니로 세 칸을 오간다 (도구 칸 → 지닌 포켓몬 → 기술머신 → 지닌 포켓몬 → 도구 칸의 볼 주머니).
  6. 옛 서버(405) - '서버 업데이트 뒤에 볼 수 있습니다.' (서버가 올라가면 다시 볼 때 목록이 뜬다).
     지닌 것이 없으면 '도구를 지닌 포켓몬이 없습니다.' 조용히 다시 받다 끊기면 보던 목록 그대로.
  7. 줄의 글이 줄 밖으로 나가거나 서로 겹치지 않는다 (좁은 창에서도). 콜백 오류가 없다.
"""
import os
import subprocess
import sys
import tempfile
import threading
import time

os.environ.setdefault("POKET_HOME", tempfile.mkdtemp(prefix="poket-test-held-"))
SKIN = os.environ.get("POKET_HELD_SKIN", "default")
os.environ["POKET_SKIN"] = SKIN
THEMES = ("dp", "pt", "gs", "bw", "swsh", "emerald")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from common.korean import natural                           # noqa: E402
from poketdesktop import api as A                           # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import skins, ui_bag_held, ui_bag_tabs     # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
import smoke_box_filter as SB                               # noqa: E402
import smoke_tms as ST                                      # noqa: E402
import test_big_lists as BL                                 # noqa: E402

OK = FAIL = 0
SPRITES = os.path.join(ROOT, "server", "data", "item_sprites")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def settle(root, sec=0.25):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.005)


def held(pid, name, kr, level, num, item, item_kr, on=False, shiny=False, form=None):
    """서버 GET /api/pokemon/held 의 한 줄과 같은 모양."""
    return {"id": pid, "species": "X%d" % num, "speciesKr": kr, "name": name, "level": level, "num": num,
            "formNum": form, "shiny": shiny, "tint": "s090" if shiny else None, "held": item, "heldKr": item_kr,
            "onDesktop": on}


MONS = [
    held(1, "번개", "피카츄", 35, 25, "LEFTOVERS", "먹다남은음식", on=True),     # 별명
    held(2, "파이리", "파이리", 20, 4, "ORANBERRY", "오랭열매"),
    held(3, "기라티나", "기라티나", 70, 487, "GRISEOUSORB", "백금옥", form=10007),
    held(4, "이브이", "이브이", 25, 133, "LEFTOVERS", "먹다남은음식", shiny=True),
    held(5, "리자몽", "리자몽", 50, 6, "CHARIZARDITEX", "리자몽나이트X", on=True),
    held(6, "잠만보", "잠만보", 44, 143, "LEFTOVERS", "먹다남은음식"),
    held(7, "가디안", "가디안", 61, 282, "CHOICESCARF", "구애스카프"),
    held(8, "한카리아스", "한카리아스", 78, 445, "LIFEORB", "생명의구슬"),
    held(9, "루카리오", "루카리오", 55, 448, "FOCUSSASH", "기합의띠"),
    held(10, "메타몽", "메타몽", 40, 132, "QUICKPOWDER", "스피드파우더"),
    held(11, "잠만보", "잠만보", 30, 143, "LEFTOVERS", "먹다남은음식"),           # 같은 이름 - 레벨 높은 것이 먼저
    dict(held(12, "꼬렛", "꼬렛", 5, 19, "", ""), held=None),                  # 지닌 것이 없다 (빼야 한다)
]
# 도구 이름 가나다 → 포켓몬 이름 → 레벨 높은 것
ORDER = [7, 9, 5, 1, 4, 6, 11, 3, 8, 10, 2]


class Api(BL.Api):
    """지닌 포켓몬 목록 · 벗기기를 서버처럼 답한다. mode: ok | old(405) | down(인터넷 끊김)."""

    def __init__(self):
        BL.Api.__init__(self, [], [])
        self.held = [dict(m) for m in MONS]
        self.mode = "ok"
        self.held_calls = 0
        self.unhold_calls = []
        self.refuse = set()
        self.unhold_gate = threading.Event()     # 벗기기를 잠깐 붙잡는다 (느린 인터넷)
        self.unhold_gate.set()
        self.tm_api = ST.FakeApi(ST.load_tms()[:30], [])

    def held_pokemon(self):
        self.held_calls += 1
        if self.mode == "old":
            raise A.ApiError("Method Not Allowed", 405)
        if self.mode == "down":
            raise A.ApiError("서버에 연결할 수 없습니다.")
        return [dict(m) for m in self.held]

    def unhold(self, pid):
        self.unhold_calls.append(pid)
        self.unhold_gate.wait(10)
        m = next((x for x in self.held if x["id"] == pid), None)
        self.held = [x for x in self.held if x["id"] != pid]
        if pid in self.refuse or m is None:
            raise A.ApiError("지닌 도구가 없습니다.", 400)       # 그사이 관리 창에서 벗겼다
        return {"ok": True, "message": natural("%s의 %s을(를) 가방에 넣었다." % (m["name"], m["heldKr"]))}

    def item_sprite(self, item_id):
        return SB.FakeApi.item_sprite(self, item_id)

    def tms(self):
        return self.tm_api.tms()

    def tm_learners(self, no):
        return self.tm_api.tm_learners(no)


class Box(object):
    """열어 둔 포켓몬 관리 창 대신 - 무엇을 다시 받으라 했는지 적는다."""

    def __init__(self):
        self.refreshed = []

    def refresh_some(self, ids):
        self.refreshed.append(list(ids))


class App(BL.App):
    tm_new = 0

    def __init__(self, root, api, dex):
        BL.App.__init__(self, root, api, dex)
        self.bag_changes = 0
        self.syncs = 0
        self.box_window = Box()

    def note_tms(self, *_a, **_kw):
        pass

    def bag_changed(self):
        self.bag_changes += 1

    def request_sync(self):
        self.syncs += 1


class Ev(object):
    def __init__(self, x, y):
        self.x, self.y, self.widget = x, y, None


def norm(s):
    return "".join((s or "").split())


def canvas_texts(cv, tag=None):
    try:
        ids = cv.find_withtag(tag) if tag else cv.find_all()
        return [cv.itemcget(i, "text") for i in ids if cv.type(i) == "text"]
    except tk.TclError:
        return []


def rows_of(h):
    """화면에 그려진 줄 [{id, texts, art, icon, ...}] - 위에서부터."""
    out = []
    if SKIN == "default":
        for _i, row in h.vl.shown():
            if row.mon is None:
                continue
            out.append({"id": row.mon.get("id"), "row": row, "art": row.art.image is not None,
                        "icon": row.icon.image is not None, "on": row.btn.enabled,
                        "texts": [row.name.cget("text"), row.lv.cget("text"), row.sub.cget("text"),
                                  row.item.cget("text"), row.dup.cget("text"), row.btn.label.cget("text")]})
        return out
    vl = h.held_vl
    cv = vl.cv
    for i, (_hgt, m) in enumerate(vl.rows):
        ids = cv.find_withtag("row%d" % i)
        if not ids:
            continue
        imgs = [j for j in ids if cv.type(j) == "image"]
        out.append({"id": m.get("id"), "i": i, "art": len(imgs) >= 1, "icon": len(imgs) >= 2,
                    "texts": canvas_texts(cv, "row%d" % i)})
    return out


def row_for(h, pid):
    return next((r for r in rows_of(h) if r["id"] == pid), None)


def pill_spot(h, pid, where="pill"):
    """캔버스 테마: 그 포켓몬 줄의 [벗기기] (또는 이름) 가운데 - 화면 좌표."""
    vl = h.held_vl
    i = next((k for k, (_hgt, m) in enumerate(vl.rows) if m.get("id") == pid), None)
    if i is None:
        return None
    vl.see(i)
    vl.refresh()
    c = h._held_cols(vl.cv.winfo_width())
    x = (c["b1"] + c["b2"]) // 2 if where == "pill" else c["name"] + U.h(6)
    y = int(vl.tops[i] - vl.cv.canvasy(0) + h.ROW_H // 2)
    return x, y


def press(h, pid, where="pill"):
    """[벗기기] 를 누른다 (기본: 단추를 눌렀다 뗀다, 캔버스: 그 자리에 왼쪽 단추)."""
    if SKIN == "default":
        r = row_for(h, pid)
        if r is None:
            return False
        btn = r["row"].btn
        btn._press(None)
        btn._release(None)
        return True
    spot = pill_spot(h, pid, where)
    if spot is None:
        return False
    h.held_vl._click(Ev(*spot))
    return True


def overlaps(cv, tag):
    """그 줄의 글끼리 겹치는 것 (폭 · 높이 둘 다 겹쳐야)."""
    boxes = []
    for i in cv.find_withtag(tag):
        if cv.type(i) == "text" and cv.itemcget(i, "text"):
            b = cv.bbox(i)
            if b:
                boxes.append((b, cv.itemcget(i, "text")))
    bad = []
    for a in range(len(boxes)):
        for b in range(a + 1, len(boxes)):
            (x1, y1, x2, y2), ta = boxes[a]
            (u1, v1, u2, v2), tb = boxes[b]
            if x1 < u2 - 1 and u1 < x2 - 1 and y1 < v2 - 1 and v1 < y2 - 1:
                bad.append((ta, tb))
    return bad, boxes


def layout_ok(root, h, label):
    """보이는 줄의 글이 줄 안에 들고 서로 겹치지 않는가 (기본: 도구 이름 · 단추가 안 눌렸나)."""
    settle(root, 0.4)
    bad = []
    if SKIN == "default":
        for r in rows_of(h):
            row = r["row"]
            for w in (row.name, row.item, row.lv):
                if w.winfo_width() + 1 < w.winfo_reqwidth():
                    bad.append(("눌림", w.cget("text"), w.winfo_width(), w.winfo_reqwidth()))
            if row.btn.holder.winfo_width() + 1 < row.btn.holder.winfo_reqwidth():
                bad.append(("단추 눌림", row.btn.holder.winfo_width()))
            if row.dup.winfo_x() + row.dup.winfo_width() > row.btn.holder.winfo_x() + 1:
                bad.append(("단추와 겹침", r["id"]))
            if row.btn.holder.winfo_x() + row.btn.holder.winfo_width() > row.body.winfo_width():
                bad.append(("단추가 줄 밖", r["id"]))
        chk("%s: 줄 %d개 - 글 · 단추가 안 눌리고 안 겹친다" % (label, len(rows_of(h))), not bad and rows_of(h), bad)
        return
    cv = h.held_vl.cv
    W = cv.winfo_width()
    for r in rows_of(h):
        over, boxes = overlaps(cv, "row%d" % r["i"])
        bad += over
        bad += [("줄 밖", t, b) for b, t in boxes if b[0] < -1 or b[2] > W + 1]
    chk("%s: 줄 %d개 (폭 %d) - 글이 줄 안 · 서로 안 겹친다" % (label, len(rows_of(h)), W), not bad and rows_of(h), bad)


def wait_loaded(root, h, sec=10):
    return BL.wait(root, lambda: not h._loading and h._wait is None, sec)


def pure():
    print("0. 줄 세우기 · 찾기 · 옛 서버 (창 없이)")
    view = sorted([m for m in MONS if m.get("held")], key=ui_bag_held.sort_key)
    chk("도구 이름 → 포켓몬 이름 → 레벨 높은 것", [m["id"] for m in view] == ORDER, [m["id"] for m in view])
    m = MONS[0]
    chk("찾기: 도구 이름 · 열쇠(대소문자) · 별명 · 종 이름 · 빈칸 무시",
        all(ui_bag_held.matches(m, q) for q in ("먹다남은", "leftovers", "번개", "피카츄", "먹다 남은", "")),
        [q for q in ("먹다남은", "leftovers", "번개", "피카츄", "먹다 남은") if not ui_bag_held.matches(m, q)])
    chk("  맞지 않으면 빠진다", not ui_bag_held.matches(m, "구애"))
    chk("옛 서버는 405 · 404 - 거절(400) · 끊김(0)은 아니다",
        ui_bag_held.old_server(A.ApiError("x", 405)) and ui_bag_held.old_server(A.ApiError("x", 404))
        and not ui_bag_held.old_server(A.ApiError("x", 400)) and not ui_bag_held.old_server(A.ApiError("x")))

    class Bare(object):
        def _call(self, method, path):
            self.asked = (method, path)
            return {"pokemon": [dict(MONS[0])]}
    b = Bare()
    got = ui_bag_held.fetch_held(b)
    chk("held_pokemon 이 없는 api 는 길을 직접 부른다", b.asked == ("GET", "/api/pokemon/held") and got[0]["id"] == 1,
        getattr(b, "asked", None))


def behave(root):
    print("== 테마: %s" % SKIN)
    chk("이번 실행의 테마", skins.active() == SKIN, skins.active())
    errors = []
    root.report_callback_exception = lambda e, v, tb: errors.append("%s: %s" % (e.__name__, v))
    api = Api()
    app = App(root, api, None)
    top = tk.Toplevel(root)
    top.geometry("1040x640+30+30")
    tabs = ui_bag_tabs.BagTabs(root, app, top)
    tabs.win.pack(fill="both", expand=True)
    bag = tabs.bag
    BL.wait(root, lambda: bag._wait is None and not getattr(bag, "_loading", False), 15)
    settle(root, 0.5)

    print("1. 칸을 연다")
    chk("[도구 | 기술머신 | 지닌 포켓몬]", [k for k, _l in ui_bag_tabs.KINDS] == ["items", "tms", "holding"],
        ui_bag_tabs.KINDS)
    chk("누르기 전에는 받지 않는다", api.held_calls == 0 and tabs.held is None, api.held_calls)
    if SKIN != "default":
        txt = [norm(t) for t in canvas_texts(bag.cv)]
        if SKIN == "gs":             # 금은은 주머니를 펼침 목록으로 고른다 - 목록에 든 것을 본다
            from poketdesktop.skins.dp.scene import POCKETS
            chk("도구 칸의 주머니에 '지닌 포켓몬'", "holding" in [k for k, _l in POCKETS])
        else:
            chk("도구 칸의 주머니에 '지닌 포켓몬'", any("지닌포켓몬" in t for t in txt), txt)
    h = tabs.show("holding")
    want = "poketdesktop.ui_bag_held" if SKIN == "default" else "poketdesktop.skins.%s.bag_held" % SKIN
    chk("이 테마의 칸 (%s)" % want, type(h).__module__ == want, type(h).__module__)
    wait_loaded(root, h)
    BL.wait(root, lambda: all(r["art"] for r in rows_of(h)) and rows_of(h), 8)
    settle(root, 0.4)
    chk("한 번만 받는다", api.held_calls == 1, api.held_calls)
    chk("지닌 것만 · 도구 이름 → 포켓몬 이름 → 레벨", [m["id"] for m in h.view] == ORDER, [m["id"] for m in h.view])
    chk("세기: 11마리 · 도구 8종", h.count_text() == "11마리 · 도구 8종", h.count_text())
    rows = rows_of(h)
    chk("줄이 다섯 넘게 보인다", len(rows) >= 5 and [r["id"] for r in rows] == ORDER[:len(rows)],
        [r["id"] for r in rows])
    by = dict((r["id"], " | ".join(t for t in r["texts"] if t)) for r in rows)
    chk("첫 줄: 가디안 · Lv.61 · 구애스카프 · [벗기기]",
        all(s in by.get(7, "") for s in ("가디안", "Lv.61", "구애스카프", "벗기기")), by.get(7))
    chk("별명 · 따라다님 · 같은 도구 4마리", all(s in by.get(1, "") for s in ("번개", "Lv.35", "따라다님",
                                                                      "먹다남은음식", "4마리")), by.get(1))
    chk("이로치는 ★", "★ 이브이" in by.get(4, ""), by.get(4))
    chk("혼자 지닌 도구에는 'N마리' 가 없다", "마리" not in by.get(7, "x"), by.get(7))
    chk("도트가 다 붙었다", all(r["art"] for r in rows), [r["id"] for r in rows if not r["art"]])
    has_icon = [r["id"] for r in rows
                if os.path.exists(os.path.join(SPRITES, "%s.png" % next(m["held"] for m in MONS if m["id"] == r["id"])))]
    chk("도구 그림이 붙었다 (그림이 있는 도구 %d개)" % len(has_icon),
        has_icon and all(r["icon"] for r in rows if r["id"] in has_icon),
        [r["id"] for r in rows if r["id"] in has_icon and not r["icon"]])
    if SKIN != "default":
        scene = [norm(t) for t in canvas_texts(h.cv)]
        chk("칸 이름 '지닌 포켓몬' 이 판에", any("지닌포켓몬" in t for t in scene), scene[:12])
    layout_ok(root, h, "1040x640")

    print("2. 찾기")
    said = []
    real_say = h.say

    def say(text, color=U.GOOD):
        said.append(text)
        real_say(text, color)
    h.say = say
    for q, ids in (("먹다", [1, 4, 6, 11]), ("LEFTOVERS", [1, 4, 6, 11]), ("번개", [1]), ("피카", [1]),
                   ("구애 스카프", [7])):
        h.q.set(q)
        settle(root, 0.15)
        chk("'%s' → %s" % (q, ids), [m["id"] for m in h.view] == ids and h.state == "list",
            ([m["id"] for m in h.view], h.state))
    h.q.set("먹다")
    settle(root, 0.3)
    chk("찾은 마릿수", h.found_text() == "4마리", h.found_text())
    chk("  목록도 그 넷만", [r["id"] for r in rows_of(h)] == [1, 4, 6, 11], [r["id"] for r in rows_of(h)])
    h.q.set("없는도구")
    settle(root, 0.3)
    chk("맞는 것이 없으면 안내 글", h.state == "nomatch" and "없는도구" in h.note()[0], (h.state, h.note()))
    if SKIN == "default":
        chk("  목록 대신 글", h.vl.holder.winfo_manager() == "" and "없는도구" in h.note_lbl.cget("text"),
            h.note_lbl.cget("text"))
    else:
        chk("  목록 대신 글", h.cv.itemcget(h._wins["held"], "state") == "hidden"
            and any("없는도구" in t for t in canvas_texts(h.cv)), canvas_texts(h.cv)[:10])
    h.q.set("")
    settle(root, 0.3)
    chk("지우면 다시 전부", [m["id"] for m in h.view] == ORDER and h.state == "list", [m["id"] for m in h.view])
    if SKIN != "default":
        chk("  목록이 다시 보인다", h.cv.itemcget(h._wins["held"], "state") == "normal")

    print("3. 벗기기")
    if SKIN != "default":
        press(h, 6, where="name")
        settle(root, 0.3)
        chk("줄의 이름 쪽을 눌러서는 벗기지 않는다", api.unhold_calls == [], api.unhold_calls)
    api.unhold_gate.clear()
    chk("이브이 줄의 [벗기기] 를 누른다", press(h, 4))
    settle(root, 0.3)
    r = row_for(h, 4)
    chk("그 줄만 '넣는 중'", 4 in h.busy and r and "넣는 중" in r["texts"]
        and all("넣는 중" not in x["texts"] for x in rows_of(h) if x["id"] != 4), r and r["texts"])
    if SKIN == "default":
        chk("  단추가 꺼진다", r and not r["on"])
    press(h, 4)
    chk("번개 줄도 이어 누른다", press(h, 1))
    settle(root, 0.3)
    chk("또 눌러도 한 번만 간다 · 다른 줄은 따로 간다", sorted(api.unhold_calls) == [1, 4], api.unhold_calls)
    chk("  그동안 줄은 그대로", len(h.view) == 11 and h.busy == {1, 4}, (len(h.view), h.busy))
    api.unhold_gate.set()
    BL.wait(root, lambda: not h.busy, 8)
    settle(root, 0.3)
    ids = [m["id"] for m in h.view]
    chk("벗긴 줄이 빠진다", 1 not in ids and 4 not in ids and len(ids) == 9, ids)
    chk("  같은 도구 마릿수도 줄었다 (먹다남은음식 2)", h.dups.get("LEFTOVERS") == 2
        and h.count_text() == "9마리 · 도구 8종", (h.dups.get("LEFTOVERS"), h.count_text()))
    chk("  다시 받지 않는다 (그 줄만 뺀다)", api.held_calls == 1, api.held_calls)
    chk("  서버 말을 적는다", any("이브이의 먹다남은음식을 가방에 넣었다" in s for s in said)
        and any("번개의 먹다남은음식을 가방에 넣었다" in s for s in said), said)
    chk("  가방 도구 칸에 바뀌었다고 알린다 (두 번)", app.bag_changes == 2, app.bag_changes)
    chk("  관리 창은 그 포켓몬만 다시 받는다", sorted(app.box_window.refreshed) == [[1], [4]], app.box_window.refreshed)
    chk("  바탕화면을 맞춘다", app.syncs == 2, app.syncs)
    chk("  화면의 줄에서도 빠졌다", all(x["id"] not in (1, 4) for x in rows_of(h)), [x["id"] for x in rows_of(h)])

    api.refuse.add(8)
    n0 = api.held_calls
    chk("한카리아스 줄을 누른다 (그사이 관리 창에서 벗겼다)", press(h, 8))
    BL.wait(root, lambda: not h.busy and api.held_calls > n0 and not h._loading, 8)
    settle(root, 0.3)
    chk("서버가 거절하면 그 까닭을 적는다", said and said[-1] == "지닌 도구가 없습니다.", said[-1:])
    chk("  조용히 다시 받아 맞춘다", api.held_calls == n0 + 1 and 8 not in [m["id"] for m in h.view]
        and h.state == "list", (api.held_calls, [m["id"] for m in h.view]))
    chk("  벗긴 것이 아니라 다른 곳은 안 건드린다", app.bag_changes == 2 and app.syncs == 2, (app.bag_changes, app.syncs))

    if SKIN != "default":
        print("4. 손 모양")
        vl = h.held_vl
        x, y = pill_spot(h, 6)
        e = Ev(x, y)
        vl._motion(e)
        h._held_cursor(e)
        chk("[벗기기] 위에서는 손", vl.cv.cget("cursor") == "hand2", vl.cv.cget("cursor"))
        x2, y2 = pill_spot(h, 6, where="name")
        e = Ev(x2, y2)
        vl._motion(e)
        h._held_cursor(e)
        chk("이름 위에서는 손이 아니다", vl.cv.cget("cursor") == "", vl.cv.cget("cursor"))
        h.busy.add(6)
        e = Ev(x, y)
        vl._motion(e)
        h._held_cursor(e)
        chk("넣는 중인 단추 위에서도 손이 아니다", vl.cv.cget("cursor") == "", vl.cv.cget("cursor"))
        h.busy.discard(6)
        vl._left(None)

    print("5. 다시 볼 때")
    api.held.append(held(13, "피죤투", "피죤투", 36, 18, "LIFEORB", "생명의구슬"))
    tabs.show("items")
    settle(root, 0.3)
    n0 = api.held_calls
    chk("도구 칸에 갔다 오면 조용히 다시 받는다", tabs.show("holding") is h)
    wait_loaded(root, h)
    settle(root, 0.3)
    chk("  한 번 · 여는 중 표시 없이 · 새로 지닌 것이 보인다", api.held_calls == n0 + 1 and h._wait is None
        and 13 in [m["id"] for m in h.view], (api.held_calls, [m["id"] for m in h.view]))
    tabs.on_shown()
    wait_loaded(root, h)
    chk("허브에서 가방 탭을 다시 골라도", api.held_calls == n0 + 2, api.held_calls)
    api.mode = "down"
    h.reload(quiet=True)
    wait_loaded(root, h)
    settle(root, 0.2)
    chk("조용히 받다 끊기면 보던 목록 그대로", h.state == "list" and len(h.view) == 9, (h.state, len(h.view)))
    api.mode = "ok"
    tabs.badge_tms(True)
    settle(root, 0.2)
    if SKIN == "default":
        chk("새 기술머신 점이 이 칸 머리에도", len(tabs.segs) >= 2 and all("tms" in seg.dots for seg in tabs.segs),
            [sorted(seg.dots) for seg in tabs.segs])
    else:
        chk("새 기술머신 점이 이 칸 주머니에도", h._tm_badge is True, h._tm_badge)
    tabs.badge_tms(False)

    if SKIN != "default":
        print("6. 주머니로 오가기")
        h._pocket_click("holding")
        chk("지닌 포켓몬 주머니를 또 눌러도 그대로", tabs.current == "holding")
        h._pocket_click("tms")
        settle(root, 0.3)
        chk("기술머신 주머니 → 기술머신 칸", tabs.current == "tms", tabs.current)
        tm = tabs.tms
        BL.wait(root, lambda: tm is not None and not getattr(tm, "_loading", False), 10)
        settle(root, 0.3)
        n0 = api.held_calls
        tm._pocket_click("holding")
        wait_loaded(root, h)
        chk("기술머신 칸의 지닌 포켓몬 주머니 → 이 칸 (다시 받는다)", tabs.current == "holding"
            and api.held_calls == n0 + 1, (tabs.current, api.held_calls))
        h._pocket_click("ball")
        settle(root, 0.3)
        chk("볼 주머니 → 도구 칸의 볼", tabs.current == "items" and tabs.bag.pocket == "ball",
            (tabs.current, getattr(tabs.bag, "pocket", None)))
        tabs.bag._pocket_click("holding")
        wait_loaded(root, h)
        chk("도구 칸의 지닌 포켓몬 주머니 → 이 칸", tabs.current == "holding", tabs.current)
        chk("  도구 칸은 볼 주머니 그대로", tabs.bag.pocket == "ball", tabs.bag.pocket)
        settle(root, 0.3)

    print("7. 좁은 창")
    top.geometry("950x550")
    settle(root, 0.6)
    layout_ok(root, h, "950x550")
    top.geometry("1040x640")
    settle(root, 0.4)

    print("8. 옛 서버 · 빈 목록")
    api.mode = "old"
    tabs.close()
    settle(root, 0.2)
    tabs = ui_bag_tabs.BagTabs(root, app, top)
    tabs.win.pack(fill="both", expand=True)
    settle(root, 0.3)
    h = tabs.show("holding")
    wait_loaded(root, h)
    settle(root, 0.4)
    chk("405 면 '서버 업데이트 뒤에'", h.state == "old" and h.note()[0] == ui_bag_held.OLD_SERVER
        and h.count_text() == "", (h.state, h.note(), h.count_text()))
    if SKIN == "default":
        chk("  칸에 그 글", h.note_lbl.cget("text") == ui_bag_held.OLD_SERVER and h.vl.holder.winfo_manager() == "",
            h.note_lbl.cget("text"))
    else:
        chk("  칸에 그 글", any(norm(ui_bag_held.OLD_SERVER) in norm(t) for t in canvas_texts(h.cv)),
            canvas_texts(h.cv)[:10])
    h.q.set("먹다")
    settle(root, 0.2)
    chk("  찾는 말을 넣어도 그대로", h.state == "old", h.state)
    h.q.set("")
    api.mode = "ok"
    tabs.show("items")
    settle(root, 0.3)
    tabs.show("holding")
    wait_loaded(root, h)
    settle(root, 0.3)
    chk("서버가 올라간 뒤 다시 보면 목록", h.state == "list" and len(h.view) == 9, (h.state, len(h.view)))
    api.held = []
    h.reload()
    wait_loaded(root, h)
    settle(root, 0.4)
    chk("지닌 것이 없으면 안내 글", h.state == "empty" and h.note()[0] == ui_bag_held.EMPTY
        and h.count_text() == "0마리 · 도구 0종", (h.state, h.note(), h.count_text()))
    if SKIN == "default":
        chk("  칸에 그 글", h.note_lbl.cget("text") == ui_bag_held.EMPTY, h.note_lbl.cget("text"))
    else:
        chk("  칸에 그 글", any(norm(ui_bag_held.EMPTY) in norm(t) for t in canvas_texts(h.cv)),
            canvas_texts(h.cv)[:10])
    api.mode = "down"
    h.reload()
    wait_loaded(root, h)
    settle(root, 0.3)
    chk("처음 받다 끊기면 '불러오지 못했습니다.'", h.state == "error" and h.note()[0] == "불러오지 못했습니다."
        and h.note()[1] == "서버에 연결할 수 없습니다.", (h.state, h.note()))

    chk("콜백 오류가 없다", not errors, errors[:3])
    try:
        tabs.close()
        top.destroy()
    except tk.TclError:
        pass


def main():
    if SKIN == "default":
        pure()
    PLAT.before_tk()
    skins.register_fonts()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    behave(root)
    try:
        root.destroy()
    except tk.TclError:
        pass


if __name__ == "__main__":
    main()
    if SKIN == "default" and not os.environ.get("POKET_HELD_CHILD"):
        for key in THEMES:
            env = dict(os.environ, POKET_HELD_SKIN=key, POKET_HELD_CHILD="1",
                       POKET_HOME=os.path.join(os.environ["POKET_HOME"], key))
            out = subprocess.run([sys.executable, os.path.abspath(__file__)], env=env, capture_output=True, text=True)
            for line in out.stdout.splitlines():
                if line.startswith("  ") or line.startswith("==") or line[:2].rstrip(".").isdigit():
                    print(line)
                if line.startswith("합계"):
                    bits = line.split()
                    OK += int(bits[2])
                    FAIL += int(bits[4])
            if out.returncode != 0 or "합계" not in out.stdout:
                FAIL += 1
                print("  FAIL %s 검사가 끝나지 않았다\n%s" % (key, out.stderr[-1500:]))
    print("합계 OK %d FAIL %d" % (OK, FAIL))
    sys.exit(1 if FAIL else 0)
