# -*- coding: utf-8 -*-
"""★ 즐겨찾기 (게시판 #1147) — 포켓몬 관리 창을 진짜 Tk 로 띄워 테마 일곱에서 본다.

    python client/smoke_favorite.py                      # 기본 테마 + dp · bw · pt · emerald · gs · swsh (따로 띄운다)
    POKET_FAV_SKIN=gs python client/smoke_favorite.py    # 한 테마만
    POKET_FAV_ONE=1 python client/smoke_favorite.py      # 기본 테마만

서버는 안 띄운다 (smoke_box_filter 의 가짜 api 에 ★ 를 더한다 - 규칙은 서버와 같다: ★ 는 놓아주기를 막고
여러 마리 놓아주기는 ★ 를 빼고 놓아준다. 서버 쪽은 server/test_favorite.py 가 본다).

## 무엇을 못 박나

  1. 상세(요약) 칸 도트 액자 오른쪽 위에 '☆ 즐겨찾기 / ★ 즐겨찾기' 단추. 왼쪽 위 도감 번호와 안 겹친다. 알이면 없다.
  2. 누르면 서버에 묻고 답대로 단추 글 · 목록(칸)의 분홍 ★ 가 바뀐다. 이로치 ★ 와 자리가 다르다 (안 겹친다).
     탐험 중 글과도 안 겹친다. 파티 자리에도 ★.
  3. 거르기 줄의 '★만': 박스를 넘어 ★ 붙은 것만, 파티는 늘 보인다. 켜면 모습이 바뀐다. 타입 · 찾기 칸과 안 겹친다.
     ★만 으로 보다가 ★ 를 떼면 그 포켓몬은 빠지고 아무것도 안 고른 채 (#512 - 다른 줄이 저절로 골라지지 않게).
  4. ★ 가 붙은 것은 한 마리 놓아주기를 확인 창도 없이 막는다 (서버에 안 간다).
  5. 여러 마리 놓아주기는 ★ 를 빼고 묻고 (확인 창에 fav 로 넘긴다), 뺀 것은 고름에 남고 알림에 '★ N마리'.
     다 ★ 면 묻지 않는다. 서버가 그사이 ★ 로 뺀 것도 '못 보냈습니다' 가 아니라 ★ 로 센다.
  6. 옛 서버(이 길이 없다)면 '서버 업데이트 뒤에' 말만 하고 그대로 (예외 없이).
  7. (기본 테마 판에서만) api.favorite 이 옛 서버의 404 · 405 를 그 말로 바꾸고 새 서버의 404 는 그대로 둔다,
     확인 창 글 · 거르기 계산.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-smoke-favorite-")
SKIN = os.environ.get("POKET_FAV_SKIN", "default")
os.environ["POKET_SKIN"] = SKIN

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from common import pokelogic as P                           # noqa: E402
from poketdesktop import api as A                           # noqa: E402
from poketdesktop import box_filter                         # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import skins, ui_box                      # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402

import smoke_box_filter as SB                               # noqa: E402

OK = FAIL = 0
DEX_PATH = os.path.join(ROOT, "server", "data", "pokedex.json")
SKINS = ("dp", "bw", "pt", "emerald", "gs", "swsh")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def settle(root, n=10):
    for _ in range(n):
        root.update()


def wait_for(root, cond, secs=5):
    end = time.time() + secs
    while time.time() < end and not cond():
        root.update()
        time.sleep(0.02)
    return cond()


def meets(a, b):
    """두 상자 (x1, y1, x2, y2) 가 겹치나."""
    return bool(a and b) and a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class Api(SB.FakeApi):
    """★ 를 아는 가짜 서버. old = 이 길이 없는 옛 서버 (api.favorite 이 올리는 말을 그대로 올린다).
    server_fav = 창은 모르는데 서버에서는 그사이 ★ 가 붙은 번호."""

    def __init__(self, mons):
        SB.FakeApi.__init__(self, mons)
        self.old = False
        self.server_fav = set()

    def favorite(self, pid, on):
        self.calls.append(("favorite", pid, bool(on)))
        if self.old:
            raise A.ApiError(A.FAV_OLD_SERVER, 404)
        m = next((x for x in self.mons if x["id"] == pid), None)
        if m is None:
            raise A.ApiError("그런 포켓몬이 없습니다.", 404)
        m["favorite"] = bool(on)
        return {"ok": True, "favorite": bool(on), "pokemon": dict(m)}

    def release(self, pid):
        self.calls.append(("release1", pid))
        raise A.ApiError("이 검사에서는 한 마리 놓아주기가 서버에 오면 안 된다", 500)

    def release_many(self, ids):
        ids = [int(i) for i in ids]
        self.calls.append(("release", list(ids)))
        done, failed = [], []
        for i in ids:
            m = next((x for x in self.mons if x["id"] == i), None)
            if m is None:
                failed.append({"id": i, "reason": "그런 포켓몬이 없습니다."})
            elif m.get("favorite") or i in self.server_fav:
                failed.append({"id": i, "name": m["info"]["name"], "reason": ui_box.FAV_RELEASE, "favorite": True})
            else:
                self.mons.remove(m)
                done.append({"id": i, "name": m["info"]["name"]})
        fav = sum(1 for x in failed if x.get("favorite"))
        return {"ok": True, "released": done, "failed": failed, "heldToBag": [], "skippedFavorite": fav,
                "message": A.Api._release_msg(len(done), len(failed) - fav, 0, n_fav=fav)}


def fixture(dex):
    """파티 둘 (★ 하나), 박스 1 에 알 하나와 여섯 (★ 셋 - 하나는 탐험 중, 하나는 이로치), 박스 2 에 ★ 하나."""
    def mk(num, pid, on=False, box=0, **kw):
        m = SB.mon(dex, num, pid, on=on)
        if not on:
            m["box"] = box
        m.update(kw)
        return m
    return [mk(25, 1, on=True, favorite=True),       # 피카츄 - 파티 ★
            mk(133, 8, on=True),                     # 이브이 - 파티
            mk(7, 2, favorite=True),                 # 꼬부기 ★
            mk(4, 3),                                # 파이리
            mk(1, 4, favorite=True, away=True),      # 이상해씨 ★ 탐험 중
            mk(129, 5),                              # 잉어킹
            mk(143, 6, favorite=True, shiny=True),   # 잠만보 ★ 이로치
            mk(94, 9),                               # 팬텀
            mk(150, 7, box=1, favorite=True)]        # 뮤츠 - 둘째 박스 ★


EGG = {"id": 77, "kind": "normal", "name": "포켓몬 알", "gotSec": 600, "needSec": 3600, "leftSec": 3000,
       "hatched": False, "onDesktop": False, "slot": None, "createdAt": "2026-12-01T00:00:00+00:00"}


# ---------------------------------------------------------------- 테마마다 다른 '보이는 것' 읽기
def shown_ids(win):
    """(파티 id 들, 박스 쪽 id 들) - 지금 보이는 것."""
    if SKIN == "default":
        ids = SB.shown(win)
        party = [i for i in ids if (win._by_id.get(i) or {}).get("onDesktop")]
        return party, [i for i in ids if i not in party]
    return [m["id"] for m in win._party_list], [m["id"] for m in win._page_mons]


def fav_button(win):
    """(보이나, 글, 상자) - 상세 칸의 ★ 단추."""
    b = win.btn_fav
    if SKIN == "default":
        on = bool(b.holder.winfo_ismapped())
        box = None
        if on:
            x, y = b.holder.winfo_rootx(), b.holder.winfo_rooty()
            box = (x, y, x + b.holder.winfo_width(), y + b.holder.winfo_height())
        return on, b.label.cget("text"), box
    return bool(b.box), b.text, b.box


def num_box(win):
    """상세 칸 도감 번호 글의 상자 (★ 단추와 겹치면 안 된다)."""
    if SKIN == "default":
        lb = win.d_num
        x, y = lb.winfo_rootx(), lb.winfo_rooty()
        return (x, y, x + lb.winfo_width(), y + lb.winfo_height())
    cv, num = win.dcv, (win._d or {}).get("num")
    for i in cv.find_all():
        if cv.type(i) == "text" and cv.itemcget(i, "text") == num:
            return cv.bbox(i)
    return None


def stars(cv, box):
    """상자 안에 통째로 든 '★' 글들의 bbox."""
    x1, y1, x2, y2 = box
    out = []
    for i in cv.find_overlapping(x1, y1, x2, y2):
        if cv.type(i) == "text" and cv.itemcget(i, "text") == ui_box.FAV_MARK and cv.itemcget(i, "state") != "hidden":
            bb = cv.bbox(i)
            if bb and x1 - 2 <= bb[0] and bb[2] <= x2 + 2 and y1 - 2 <= bb[1] and bb[3] <= y2 + 2:
                out.append(bb)
    return out


def fav_marked(win, pid):
    """목록 · 칸에 즐겨찾기 ★ 가 붙어 보이나. 기본 = 줄의 분홍 ★, 테마 = 칸의 아래쪽 ★ (이로치 ★ 는 위쪽) · 파티 자리의 ★."""
    if SKIN == "default":
        r = win.rows.get(pid)
        return r is not None and r.fav_cell is not None and r.fav_cell.cget("text") == ui_box.FAV_MARK
    if pid in win._cells:
        x1, y1, x2, y2 = win._cells[pid]
        return any((bb[1] + bb[3]) / 2.0 > (y1 + y2) / 2.0 for bb in stars(win.gcv, win._cells[pid]))
    if pid in win._pslots:
        return bool(stars(win.cv, win._pslots[pid]))
    return None


def filter_row(win):
    """테마의 거르기 줄: (★만 상자, 타입 상자, 찾기 칸 왼쪽 x, 오른쪽 x, 줄 세우기 왼쪽 x, ★만 글들)."""
    cv = win.cv
    fb, tb = win._boxes.get("favonly"), win._boxes.get("type")
    i = win._wins.get("find")
    fx = cv.coords(i)[0] if i else None
    fr = fx + float(cv.itemcget(i, "width")) if i else None
    xs = [cv.bbox(t)[0] for t in cv.find_withtag("bsort") if cv.bbox(t)]
    label = set(cv.itemcget(t, "text") for t in cv.find_withtag("favonly") if cv.type(t) == "text")
    return fb, tb, fx, fr, (min(xs) if xs else None), label


def text_box(cv, box, text):
    x1, y1, x2, y2 = box
    for i in cv.find_overlapping(x1, y1, x2, y2):
        if cv.type(i) == "text" and cv.itemcget(i, "text") == text:
            return cv.bbox(i)
    return None


# ---------------------------------------------------------------- 창
def box_checks(root, dex):
    print("\n=== 포켓몬 관리 창 (%s)" % SKIN)
    mons = fixture(dex)
    app = SB.FakeApp(root, dex, mons)
    api = app.api = Api(mons)
    api.eggs = [dict(EGG)]
    real_ensure = ui_box.sprite_cache.ensure
    ui_box.sprite_cache.ensure = lambda api, num, shiny=False: None
    real_confirm, real_many = ui_box.confirm_release, ui_box.confirm_release_many
    try:
        win = ui_box.BoxWindow(root, app)
        top = win.win.winfo_toplevel()
        top.geometry("950x620+20+20")                     # 가장 작은 창 (ui_box: 950 x 620)
        top.deiconify()
        said = []
        real_say = win.say
        win.say = lambda msg="", color=None: (said.append(msg or ""), real_say(msg, color))
        wait_for(root, lambda: getattr(win, "mons", None))
        if SKIN == "default":
            SB.settle_rows(root, win)
        settle(root, 20)
        chk("이 테마의 창", SKIN == "default" or type(win).__module__.endswith("%s.box" % SKIN), type(win).__module__)
        _detail(root, win, api, said)
        _marks(root, win)
        _toggle(root, win, api, said)
        _fav_only(root, win, api, said)
        _release(root, win, api, said)
        win.close()
        settle(root, 5)
    finally:
        ui_box.sprite_cache.ensure = real_ensure
        ui_box.confirm_release, ui_box.confirm_release_many = real_confirm, real_many


def _detail(root, win, api, said):
    print("-- 상세 칸의 ★ 단추")
    win.select(1)
    settle(root, 20)
    on, text, box = fav_button(win)
    chk("★ 붙은 포켓몬: '★ 즐겨찾기' 가 보인다", on and text == ui_box.FAV_ON, (on, text))
    nb = num_box(win)
    chk("  도감 번호와 안 겹치고, 번호보다 오른쪽", box and nb and not meets(box, nb) and box[0] >= nb[2], (box, nb))
    if SKIN == "default":
        chk("  분홍 글씨", win.btn_fav._fg == ui_box.FAV_COLOR, win.btn_fav._fg)
        art = win._fav_art
        ax2 = art.winfo_rootx() + art.winfo_width()
        chk("  액자 안 오른쪽 위", box and box[2] <= ax2 and box[1] - art.winfo_rooty() < 20, (box, ax2))
    else:
        w = win.dcv.winfo_width()
        chk("  요약 판 안, 맨 위 쪽", box and 0 <= box[0] and box[2] <= w and box[1] < U.h(40), (box, w))
        others = [b.box for b in (win.btn_hold, win.btn_unhold, win.btn_remember, win.btn_order, win.btn_bond)
                  if b.box]
        chk("  다른 단추와 안 겹친다", not any(meets(box, o) for o in others), (box, others))
    win.select(3)
    settle(root, 20)
    on, text, _box = fav_button(win)
    chk("안 붙은 포켓몬: '☆ 즐겨찾기'", on and text == ui_box.FAV_OFF, (on, text))
    win.select(-77)
    settle(root, 20)
    chk("알에는 단추가 없다", not fav_button(win)[0], fav_button(win))


def _marks(root, win):
    print("-- 목록 · 칸의 ★")
    party, box = shown_ids(win)
    want = dict((m["id"], bool(m.get("favorite"))) for m in win.mons if m["id"] in party + box and not m.get("isEgg"))
    got = dict((pid, fav_marked(win, pid)) for pid in want)
    chk("★ 붙은 것만 ★ 가 보인다 (파티 · 박스)", got == want, (got, want))
    if SKIN == "default":
        r = win.rows[6]
        chk("  이로치 ★ (이름 앞 노랑) 와 따로 - 즐겨찾기 ★ 는 번호 칸 끝 분홍",
            r.fav_cell.cget("fg") == ui_box.FAV_COLOR and r.fav_cell.winfo_x() + r.fav_cell.winfo_width()
            <= r.name_cell.winfo_x() + 2, (r.fav_cell.cget("fg"), r.fav_cell.winfo_x(), r.name_cell.winfo_x()))
        return
    cell = win._cells[6]
    bbs = stars(win.gcv, cell)
    chk("  이로치 칸: 이로치 ★ (위) 와 즐겨찾기 ★ (아래) 둘, 안 겹친다",
        len(bbs) == 2 and not meets(bbs[0], bbs[1]), bbs)
    cell = win._cells[4]
    away = text_box(win.gcv, cell, "탐험 중")
    fav = [bb for bb in stars(win.gcv, cell) if (bb[1] + bb[3]) / 2.0 > (cell[1] + cell[3]) / 2.0]
    chk("  탐험 중 글과 안 겹친다", away and fav and not meets(fav[0], away), (fav, away))
    b = win._pslots[1]
    chk("  파티 자리: 오른쪽 위", stars(win.cv, b) and stars(win.cv, b)[0][1] < (b[1] + b[3]) / 2.0, (stars(win.cv, b), b))


def _toggle(root, win, api, said):
    print("-- 붙이고 떼기")
    win.select(3)
    settle(root, 10)
    del said[:]
    win.toggle_favorite()
    ok = wait_for(root, lambda: any("붙였습니다" in t for t in said))
    settle(root, 20)
    chk("누르면 서버에 묻는다 (붙인다)", ("favorite", 3, True) in api.calls, api.calls[-3:])
    chk("  알림 말", ok and any("붙였습니다" in t and "놓아줄 수 없습니다" in t for t in said), said[-3:])
    chk("  단추가 '★ 즐겨찾기' 로", fav_button(win)[1] == ui_box.FAV_ON and win.sel == 3, (fav_button(win), win.sel))
    if SKIN == "default":
        SB.settle_rows(root, win)
    chk("  목록 · 칸에 ★", fav_marked(win, 3) is True, fav_marked(win, 3))

    print("-- 옛 서버")
    api.old = True
    del said[:]
    n = len(api.calls)
    win.toggle_favorite()
    wait_for(root, lambda: any(A.FAV_OLD_SERVER in t for t in said))
    settle(root, 10)
    chk("'서버 업데이트 뒤에' 말만 하고 그대로", said and said[-1] == A.FAV_OLD_SERVER
        and win._by_id[3].get("favorite") is True and len(api.calls) == n + 1, (said[-2:], api.calls[n:]))
    chk("  다시 누를 수 있다 (잠기지 않는다)", win._fav_busy is False)
    api.old = False

    print("-- 한 마리 놓아주기는 막는다")
    asked = []
    ui_box.confirm_release = lambda *a, **k: asked.append(a) or True
    del said[:]
    win.do_release()
    settle(root, 10)
    chk("★ 면 확인 창도 없이 막는다 (서버에 안 간다)", not asked and not any(c[0] == "release1" for c in api.calls)
        and said and said[-1] == ui_box.FAV_RELEASE and 3 in win._by_id, (asked, said[-2:]))

    del said[:]
    win.toggle_favorite()
    wait_for(root, lambda: any("풀었습니다" in t for t in said))
    settle(root, 20)
    if SKIN == "default":
        SB.settle_rows(root, win)
    chk("다시 누르면 뗀다", ("favorite", 3, False) in api.calls and fav_button(win)[1] == ui_box.FAV_OFF
        and fav_marked(win, 3) is False, (api.calls[-2:], fav_button(win), fav_marked(win, 3)))


def _fav_only(root, win, api, said):
    print("-- 거르기 '★만'")
    if SKIN == "default":
        b = win.btn_fav_only
        bar = win.filter_bar
        right = b.holder.winfo_x() + b.holder.winfo_width()
        chk("거르기 줄에 '★만' (타입 바로 옆, 가장 작은 창에서도 다 보인다)", b.holder.winfo_ismapped()
            and b.label.cget("text") == ui_box.FAV_ONLY and right <= bar.winfo_width()
            and b.holder.winfo_x() >= win.btn_type.holder.winfo_x() + win.btn_type.holder.winfo_width(),
            (b.holder.winfo_x(), right, bar.winfo_width()))
        entry = [w for w in bar.pack_slaves() if w.pack_info().get("side") == "right"][0]
        # 예전: ◀ ▶ 가 72px 씩 (PushButton 의 가장 작은 폭). 그만큼 줄인 것이 '★만' 과 그 앞 틈보다 넓어야
        # 가장 작은 창에서 이름 찾기 칸이 예전보다 좁아지지 않는다
        saved = 2 * 72 - win.btn_prev.holder.winfo_width() - win.btn_next.holder.winfo_width()
        need = b.holder.winfo_width() + 6
        chk("  이름 찾기 칸이 예전보다 좁아지지 않는다 (◀ ▶ 를 글자만큼 줄였다)", saved >= need
            and entry.winfo_width() >= 60, (saved, need, entry.winfo_width()))
        look = lambda: (b.fill, b._fg)                    # noqa: E731
    else:
        top = win.win.winfo_toplevel()
        for geo, full in (("950x620", False), ("1280x800", True)):
            top.geometry(geo + "+20+20")
            settle(root, 30)
            fb, tb, fx, fr, sl, label = filter_row(win)
            chk("%s: 거르기 줄에 '★만' (타입과 안 겹친다)" % geo, fb and tb and not meets(fb, tb)
                and label <= set([ui_box.FAV_ONLY, ui_box.FAV_MARK]) and label, (fb, tb, label))
            chk("  찾기 칸이 그 뒤, 줄 세우기보다 앞 (안 겹친다)", fx is not None and sl is not None
                and fx >= fb[2] and fr <= sl, (fx, fr, fb, sl))
            if full:
                chk("  넉넉한 창에서는 '★만' 다 적는다 (좁으면 '★')", label == set([ui_box.FAV_ONLY]), label)
        top.geometry("950x620+20+20")
        settle(root, 30)
        chk("  누르면 켜고 끈다 (판에 걸어 둔 손)", bool(win.cv.tag_bind("favonly", "<Button-1>")))
        look = lambda: [win.cv.itemcget(i, "fill") for i in win.cv.find_withtag("favonly")]  # noqa: E731
    before = look()
    win.toggle_fav_only()
    settle(root, 20)
    if SKIN == "default":
        SB.settle_rows(root, win)
    party, box = shown_ids(win)
    chk("켜면 박스를 넘어 ★ 만 (둘째 박스의 뮤츠도), 알 · 안 붙은 것은 빠진다", sorted(box) == [2, 4, 6, 7], box)
    chk("  파티는 늘 보인다", sorted(party) == [1, 8], party)
    chk("  켜진 모습", win.f_fav is True and look() != before, (before, look()))

    print("-- ★만 으로 보다가 떼기")
    win.select(2)
    settle(root, 10)
    del said[:]
    win.toggle_favorite()
    wait_for(root, lambda: any("풀었습니다" in t for t in said))
    settle(root, 20)
    if SKIN == "default":
        SB.settle_rows(root, win)
    party, box = shown_ids(win)
    chk("뗀 포켓몬은 빠지고, 아무것도 안 고른 채 (다른 줄이 저절로 골라지지 않는다)", 2 not in box and win.sel is None,
        (box, win.sel))
    win.select(2)                                         # 목록에 없다 - 거르기를 풀고 그 박스를 연다 (_reveal)
    settle(root, 20)
    chk("  목록에 없는 것을 고르면 ★만 도 풀린다", win.f_fav is False and win.sel == 2 and look() == before,
        (win.f_fav, win.sel))
    win.toggle_favorite()
    wait_for(root, lambda: ("favorite", 2, True) in api.calls and not win._fav_busy)
    settle(root, 20)
    party, box = shown_ids(win)
    chk("다시 붙였다 · 거르기 없이 다 보인다", win._by_id[2].get("favorite") is True and sorted(box) == [-77, 2, 3, 4, 5, 6, 9],
        box)


def _release(root, win, api, said):
    print("-- 여러 마리 놓아주기")
    asked = []

    def ask(parent, mons, away=(), fav=()):
        asked.append(([m["id"] for m in mons], [m["id"] for m in away], [m["id"] for m in fav]))
        return True
    ui_box.confirm_release_many = ask
    win.enter_multi()
    settle(root, 10)
    for pid in (2, 3, 5):
        win.toggle_check(pid)
    settle(root, 10)
    del said[:]
    win.release_checked()
    wait_for(root, lambda: any("보내주었습니다" in t for t in said) and not win._releasing)
    settle(root, 20)
    sent = [c for c in api.calls if c[0] == "release"]
    chk("★ 는 빼고 묻는다 (확인 창에 fav 로 넘긴다)", asked == [([3, 5], [], [2])], asked)
    chk("  서버에는 안 붙은 것만", sent == [("release", [3, 5])], sent)
    chk("  알림: 보낸 수 · ★ 수", any("2마리를 보내주었습니다." in t and "★ 1마리는 놓아주지 않았습니다." in t
                                     and "못 보냈습니다" not in t for t in said), said[-3:])
    chk("  ★ 는 고름에 남는다", win.checked == {2} and 2 in win._by_id and 3 not in win._by_id, win.checked)
    win.clear_checks()
    win.toggle_check(2)
    win.toggle_check(6)
    del asked[:]
    del said[:]
    n = len(api.calls)
    win.release_checked()
    settle(root, 10)
    chk("고른 것이 다 ★ 면 묻지 않고 까닭만", not asked and len(api.calls) == n
        and any("모두 ★ 즐겨찾기" in t for t in said), (asked, said[-2:]))

    print("-- 서버가 그사이 ★ 로 뺐다")
    api.server_fav = {9}
    win.clear_checks()
    win.toggle_check(9)
    del asked[:]
    del said[:]
    win.release_checked()
    wait_for(root, lambda: any("놓아주지" in t for t in said) and not win._releasing)
    settle(root, 20)
    chk("★ 로 센다 ('못 보냈습니다' 가 아니다)", asked == [([9], [], [])]
        and any(t == "한 마리도 놓아주지 못했습니다. ★ 1마리는 놓아주지 않았습니다." for t in said), (asked, said[-3:]))
    chk("  고름에 남는다", win.checked == {9}, win.checked)
    win.exit_multi()
    settle(root, 5)


# ---------------------------------------------------------------- 창 없이 (기본 테마 판에서만)
def plain_checks(dex):
    print("\n=== 창 없이")
    a = A.Api("http://x")
    got = []

    def server(status, message):
        def call(method, path, body=None, **_kw):
            got.append((method, path, body))
            if status:
                raise A.ApiError(message, status)
            return {"ok": True, "favorite": body["on"]}
        return call
    a._call = server(None, "")
    r = a.favorite(5, True)
    chk("api.favorite: POST /api/pokemon/5/favorite {on}", got[-1] == ("POST", "/api/pokemon/5/favorite", {"on": True})
        and r["favorite"] is True, got[-1:])
    for status, message in ((404, "Not Found"), (405, "Method Not Allowed")):
        a._call = server(status, message)
        try:
            a.favorite(5, False)
            e = None
        except A.ApiError as x:
            e = x
        chk("  옛 서버 %d -> '서버 업데이트 뒤에'" % status, e is not None and e.message == A.FAV_OLD_SERVER, e)
    a._call = server(404, "그런 포켓몬이 없습니다.")
    try:
        a.favorite(5, True)
        e = None
    except A.ApiError as x:
        e = x
    chk("  새 서버의 404 (없는 포켓몬) 는 그대로", e is not None and e.message == "그런 포켓몬이 없습니다.", e)

    mons = fixture(dex)
    by = dict((m["id"], m) for m in mons)
    head, rows, warns = ui_box.release_many_text([by[3], by[5]], [], [by[2], by[6]])
    w = " / ".join(warns)
    chk("확인 창 글: ★ 로 빼는 것을 이름과 함께", head == "2마리를 놓아줄까요?" and "★ 즐겨찾기한 2마리" in w
        and by[2]["info"]["name"] in w and by[6]["info"]["name"] in w and len(rows) == 2, (head, w))
    chk("  ★ 가 없으면 예전 그대로", ui_box.release_many_text([by[3]]) == ui_box.release_many_text([by[3]], (), ()))

    chk("거르기: ★만", [m["id"] for m in box_filter.apply(mons, dex, fav=True)] == [1, 2, 4, 6, 7])
    party, box = box_filter.apply_box(mons, dex, None, "", True)
    chk("  파티는 거르지 않는다", [m["id"] for m in party] == [1, 8] and [m["id"] for m in box] == [2, 4, 6, 7])
    chk("  타입과 함께 (★ 이면서 독)", [m["id"] for m in box_filter.apply(mons, dex, "POISON", "", True)] == [4], )
    chk("  이름과 함께", [m["id"] for m in box_filter.apply(mons, dex, None, "뮤츠", True)] == [7])

    chk("여러 마리 알림 글 (api 와 서버가 같은 말)", A.Api._release_msg(0, 0, 0, n_fav=2)
        == "한 마리도 놓아주지 못했습니다. ★ 2마리는 놓아주지 않았습니다."
        and A.Api._release_msg(1, 1, 0, n_fav=1) == "1마리를 보내주었습니다. ★ 1마리는 놓아주지 않았습니다. 1마리는 못 보냈습니다."
        and A.Api._release_msg(2, 0, 0) == "2마리를 보내주었습니다.")


def main():
    with open(DEX_PATH, encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))
    PLAT.before_tk()
    skins.register_fonts()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    errors = []

    def on_err(exc, val, tb):
        import traceback
        errors.append("".join(traceback.format_exception(exc, val, tb))[-800:])
    root.report_callback_exception = on_err
    print("== 테마: %s" % SKIN)
    chk("이번 실행의 테마", skins.active() == SKIN, skins.active())
    try:
        if SKIN == "default":
            plain_checks(dex)
        box_checks(root, dex)
    finally:
        chk("그리는 중에 난 예외가 없다", not errors, errors[:2])
        try:
            root.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    main()
    if SKIN == "default" and not os.environ.get("POKET_FAV_ONE"):
        for key in SKINS:
            env = dict(os.environ, POKET_FAV_SKIN=key)
            env.pop("POKET_HOME", None)
            env.pop("POKET_SKIN", None)
            out = subprocess.run([sys.executable, "-u", os.path.abspath(__file__)], env=env, capture_output=True,
                                 text=True)
            for ln in out.stdout.splitlines():
                if ln.startswith("  ") or ln.startswith("==") or ln.startswith("--"):
                    print(ln)
            m = re.search(r"(\d+)개 통과, (\d+)개 실패", out.stdout)
            if m:
                OK += int(m.group(1))
                FAIL += int(m.group(2))
            if not m or (out.returncode != 0 and int(m.group(2)) == 0):
                FAIL += 1
                print("  FAIL %s 테마 검사가 끝나지 않았다\n%s" % (key, out.stderr[-1500:]))
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    sys.exit(1 if FAIL else 0)
