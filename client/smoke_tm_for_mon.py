# -*- coding: utf-8 -*-
"""포켓몬별 기술머신 (게시판 #1182) — 포켓몬 관리 창의 '기술머신' 단추와 그 창을 진짜 Tk 로, 테마 일곱에서 본다.

    python client/smoke_tm_for_mon.py                      # 기본 테마 + dp · bw · pt · emerald · gs · swsh (따로 띄운다)
    POKET_TMM_SKIN=gs python client/smoke_tm_for_mon.py    # 한 테마만
    POKET_TMM_ONE=1 python client/smoke_tm_for_mon.py      # 기본 테마만

서버는 안 띄운다 (smoke_box_filter 의 가짜 api 에 /api/tms/{pid} · /api/tms/use 를 더한다 - 서버와 같은 모양 · 규칙:
이미 아는 기술은 거절, 네 개면 forget 없이는 needForget. 서버 쪽은 server/test_tms.py 가 본다).

## 무엇을 못 박나

  1. 창: 받은 usable 이 줄마다 번호 · 이름 · 분류 · 타입으로 나오고, 배울 수 있는 것이 위 · 이미 배운 것이 아래.
     이미 배운 것은 흐리게 '이미 배움', 눌러도 안 골라진다. 고르기 전에 '가르치기' 를 누르면 닫지 않고 까닭을 적는다.
     고르면 위력 · 설명이 아래에 나온다. 자리가 있으면 (번호, "") 를 돌려준다.
  2. 기술이 네 개면 '가르치기' 를 눌러도 **창이 안 닫히고 같은 창에서** 잊을 기술을 묻는다 (게시판 #1125 - 맥에서
     창을 닫고 바로 띄운 창이 안 보였다). 아는 기술 넷 + 새 기술. 고른 것을 돌려주고, 새 기술 쪽이면 False.
  3. 가진 것이 없으면 '이 포켓몬이 배울 수 있는 기술머신이 없습니다.' 와 '닫기' 만. 다 배웠으면 '닫기' 와 그 말.
  4. 포켓몬 관리 창: 상세 칸 기술 쪽에 '기술머신' 단추 - 포켓몬을 골라야 켜진다. 기본 테마는 머리줄에 셋이 안 들어가면
     바로 아랫줄 오른쪽 끝, 상세 칸을 넓히면 '기술 순서' 왼쪽 (글씨가 안 잘린다). 그림으로 그리는 테마는 '기술 순서'
     왼쪽에 겹치지 않게, 자리가 모자라면 다음 줄로.
  5. 누르면 /api/tms/{pid} 를 묻고 그 답과 지금 기술을 창에 준다 -> 고른 것을 /api/tms/use 로 (네 개면 고른 잊을 기술까지).
     배우면 결과 말이 남고 그 포켓몬을 다시 받아 기술 칸이 바뀐다 · 앱에 알린다 · 떠 있는 가방 기술머신 칸을 다시 읽는다.
     창을 닫으면 서버에 아무것도 안 보낸다. 서버가 거절하면 그 말을, 답이 끊기면 다시 물어서 배웠으면 배웠다고.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-smoke-tm-for-mon-")
SKIN = os.environ.get("POKET_TMM_SKIN", "default")
os.environ["POKET_SKIN"] = SKIN

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import tkinter as tk                                        # noqa: E402

from common import pokelogic as P                           # noqa: E402
from poketdesktop import api as A                           # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import skins, ui_box, ui_tm_for_mon       # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402

import smoke_box_filter as SB                               # noqa: E402
from test_learn_dialog import squeezed, texts               # noqa: E402

OK = FAIL = 0
DEX_PATH = os.path.join(ROOT, "server", "data", "pokedex.json")
SKINS = ("dp", "bw", "pt", "emerald", "gs", "swsh")
TFM = ui_tm_for_mon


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
    return bool(a and b) and a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# 서버 tms.json 의 번호 그대로 (가르치는 기술 · 타입 · 분류)
TMS = {126: "THUNDERBOLT", 166: "THUNDER", 7: "PROTECT", 25: "FACADE", 135: "ICEBEAM", 149: "EARTHQUAKE"}
LEARNS = {25: [166, 126, 25, 7], 221: [135, 149, 7, 25]}       # 종마다 배울 수 있고 가진 기술머신 (일부러 뒤섞어서)
PIKA = ["THUNDERSHOCK", "GROWL", "THUNDER"]                   # 자리 하나 - 번개는 이미 안다
SWINUB = ["ICEFANG", "ICYWIND", "FLAIL", "ICESHARD"]          # 네 개


def tm_entry(dex, no, known=False):
    mv = TMS[no]
    md = dex.move(mv)
    return {"no": no, "move": mv, "kr": dex.move_name(mv), "type": md["type"], "cat": md["cat"],
            "label": "기술머신%03d %s" % (no, dex.move_name(mv)), "known": known}


class Api(SB.FakeApi):
    """서버 /api/tms/{pid} · /api/tms/use 와 같은 모양. net = "late" 면 서버는 배우고 답만 끊긴다."""

    def __init__(self, mons, dex):
        SB.FakeApi.__init__(self, mons)
        self.dex = dex
        self.fail = None
        self.net = None

    def _mon(self, pid):
        return next(x for x in self.mons if x["id"] == pid)

    def tms_for(self, pid):
        self.calls.append(("tms_for", pid))
        m = self._mon(pid)
        nos = LEARNS.get(m["num"], [])
        usable = [tm_entry(self.dex, n, TMS[n] in m["moves"]) for n in sorted(nos)]
        return {"pokemon": pid, "moves": list(m["moves"]), "usable": usable,
                "canLearn": len(nos) + 3, "have": len(usable)}

    def tm_use(self, no, pid, forget=""):
        self.calls.append(("tm_use", no, pid, forget))
        if self.fail:
            raise A.ApiError(self.fail, 400)
        m = self._mon(pid)
        mv = TMS[no]
        kr = self.dex.move_name(mv)
        if mv in m["moves"]:
            raise A.ApiError("이미 %s을(를) 알고 있습니다." % kr, 400)
        if len(m["moves"]) < 4:
            m["moves"] = m["moves"] + [mv]
        elif not forget:
            return {"ok": False, "needForget": True, "moves": list(m["moves"])}
        else:
            m["moves"] = [mv if x == forget else x for x in m["moves"]]
        if self.net == "late":
            raise A.ApiError("서버 응답이 없습니다. 잠시 후 다시 시도해 주세요.")
        return {"ok": True, "moves": list(m["moves"]), "learned": kr,
                "message": "%s은(는) %s을(를) 배웠다!" % (m["info"]["name"], kr)}

    def pokemon_pick(self, ids):
        """서버처럼 그 포켓몬을 새로 그려 준다 (info 의 기술 이름도 지금 기술로)."""
        self.calls.append(("pick", sorted(ids)))
        out = []
        for m in self.mons:
            if m["id"] in ids:
                c = dict(m, moves=list(m["moves"]))
                c["info"] = self.dex.describe(dict(c, exp=m["info"].get("exp", 0)))
                c["info"]["name"] = m["info"]["name"]
                out.append(c)
        return {"pokemon": out}


class TmPane(object):
    """떠 있는 가방 기술머신 칸 (app._tm_pane 이 돌려준다) - 다시 읽기만 센다."""

    def __init__(self):
        self.alive = True
        self.reloads = 0

    def reload(self):
        self.reloads += 1


def box_mon(dex, num, pid, moves):
    m = SB.mon(dex, num, pid, on=True)
    m["moves"] = list(moves)
    m["info"] = dex.describe(dict(m, exp=m["info"].get("exp", 0)))
    m["info"]["name"] = dex.get(num)["kr"]
    return m


def btn_text(b):
    return b.label.cget("text") if hasattr(b, "label") else b.text


def shown_moves(win):
    """상세 칸에 그려진 기술 이름 (기본 = 기술 칸의 글, 테마 = 요약에 그릴 것)."""
    if SKIN == "default":
        return texts(win.d_moves)
    return [mv for mv, _md in (win._d or {}).get("moves") or []]


class patched_show(object):
    """창의 show 를 잠깐 바꿔 hold ms 뒤 action(창) 을 부른다 (ask_tm_for_mon · do_tms 가 만드는 창을 손으로 누른다)."""

    def __init__(self, root, action, hold=300):
        self.root, self.action, self.hold = root, action, hold

    def __enter__(self):
        cls = TFM.TmForMonAsk
        self.had = cls.__dict__.get("show")
        real = cls.show

        def show(d):
            self.root.after(self.hold, lambda: self.action(d))
            return real(d)
        cls.show = show
        return self

    def __exit__(self, *_a):
        if self.had is None:
            del TFM.TmForMonAsk.show
        else:
            TFM.TmForMonAsk.show = self.had


# ---------------------------------------------------------------- 창
def run_dialog(root, d, action, hold=300):
    box = {}

    def go():
        if not d.win.winfo_exists():
            return
        root.update_idletasks()
        box["sq"] = squeezed(d.win)
        box["texts"] = texts(d.win)
        action(d, box)
    root.after(hold, go)
    box["result"] = d.show()
    return box


def dialog_checks(root, dex):
    print("\n=== 기술머신 창 (%s)" % SKIN)
    ents = [tm_entry(dex, n, TMS[n] in PIKA) for n in sorted(LEARNS[25])]

    def look(d, b):
        b["order"] = list(d.tm_rows)
        b["row_texts"] = dict((n, [w.cget("text") for w in parts if "text" in w.keys()])
                              for n, (_f, parts, _nm, _k) in d.tm_rows.items())
        b["fg"] = dict((n, nm.cget("fg")) for n, (_f, _p, nm, _k) in d.tm_rows.items())
        d.pick_tm(166)                           # 이미 아는 번개 - 안 골라진다
        b["known_pick"] = d.tm
        d._ok()
        b["open"] = d.win.winfo_exists()
        b["hint"] = d.hint.cget("text")
        b["info0"] = d.info_stat.cget("text")
        d.pick_tm(126)
        b["info"] = (d.info_stat.cget("text"), d.info_desc.cget("text"))
        b["bg"] = (d.tm_rows[126][0].cget("bg"), d.tm_rows[25][0].cget("bg"))
        d._ok()
    d = TFM.TmForMonAsk(root, "피카츄", ents, PIKA, dex, 7)
    chk("이 테마의 창", (SKIN == "default" and type(d) is TFM.TmForMonAsk)
        or (SKIN != "default" and type(d).__module__.endswith("skins.dp.tm_for_mon")), type(d).__module__)
    got = run_dialog(root, d, look)
    chk("받은 기술머신이 다 줄로 (배울 수 있는 것 위, 이미 배운 것 아래)", got.get("order") == [7, 25, 126, 166],
        got.get("order"))
    rt = got.get("row_texts", {})
    chk("  줄: 번호 · 이름 · 분류 · 타입", all(x in rt.get(126, []) for x in ("126", "10만볼트", "특수", "전기"))
        and all(x in rt.get(7, []) for x in ("007", "방어", "변화", "노말")), rt.get(126))
    chk("  이미 배운 것에만 '이미 배움'", TFM.KNOWN in rt.get(166, []) and not any(TFM.KNOWN in v for n, v in rt.items()
                                                                              if n != 166), rt)
    fg = got.get("fg", {})
    chk("  이미 배운 것은 흐리게", fg.get(166) != fg.get(7), fg)
    chk("  이미 배운 것은 눌러도 안 골라진다", got.get("known_pick") is None, got.get("known_pick"))
    chk("고르기 전에 '가르치기' - 닫지 않고 까닭", got.get("open") and "고르세요" in got.get("hint", ""), got.get("hint"))
    chk("  고르기 전에는 안내 글", got.get("info0") == TFM.INFO_IDLE, got.get("info0"))
    st, desc = got.get("info", ("", ""))
    chk("고르면 위력 · 설명이 아래에", "위력 90" in st and "전기" in st and desc == dex.move("THUNDERBOLT").get("desc"),
        got.get("info"))
    chk("  고른 줄만 칠한다", got.get("bg", (1, 1))[0] != got.get("bg", (1, 1))[1], got.get("bg"))
    chk("자리가 있으면 고른 번호를 돌려준다 (잊을 것 없음)", got["result"] == 126 and d.forget == "", (got["result"], d.forget))
    chk("  눌린 것이 없다", not got["sq"], got["sq"][:4])
    tx = got["texts"]
    chk("  제목 · 몇 개 가졌나", any("피카츄가 배울 수 있는 기술머신" == t for t in tx)
        and any("7개 중 4개를 가졌습니다" in t for t in tx), tx[:4])

    print("-- 기술이 네 개: 같은 창에서 잊을 기술")
    ents4 = [tm_entry(dex, n) for n in sorted(LEARNS[221])]

    def four(d, b):
        n0 = len([w for w in root.winfo_children() if isinstance(w, tk.Toplevel)])
        d.pick_tm(135)
        b["pick_hint"] = d.hint.cget("text")
        d._ok()
        root.update()
        b["same"] = d.win.winfo_exists()
        b["step"] = d.step
        b["tops"] = (n0, len([w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]))
        b["rows"] = list(d.rows)
        b["btn"] = btn_text(d.ok_btn)
        b["title"] = d.title_lbl.cget("text")
        d._ok()
        b["hint"] = d.hint.cget("text")
        b["open"] = d.win.winfo_exists()
        b["sq"] = squeezed(d.win)
        d._pick("FLAIL")
        b["flail"] = d.hint.cget("text")
        d._ok()
    got = run_dialog(root, TFM.TmForMonAsk(root, "꾸꾸리", ents4, SWINUB, dex), four)
    chk("고르면 다음에 잊을 기술을 고른다고 적는다", "잊을 기술" in got.get("pick_hint", ""), got.get("pick_hint"))
    chk("'가르치기' 를 눌러도 창이 안 닫힌다 (같은 창)", got.get("same") and got.get("step") == "forget", got.get("step"))
    chk("  새 창을 띄우지 않는다", got.get("tops", (0, 1))[0] == got.get("tops", (0, 1))[1], got.get("tops"))
    chk("  아는 기술 넷 + 새 기술", got.get("rows") == SWINUB + ["ICEBEAM"], got.get("rows"))
    chk("  단추는 '결정', 제목이 바뀐다", got.get("btn") == "결정" and "냉동빔을 배우려 합니다" in got.get("title", ""),
        (got.get("btn"), got.get("title")))
    chk("  고르기 전에 '결정' - 닫지 않고 까닭", got.get("open") and "잊을 기술을 눌러서 고르세요" in got.get("hint", ""),
        got.get("hint"))
    chk("  눌린 것이 없다", not got.get("sq"), (got.get("sq") or [])[:4])
    chk("  고르면 무엇을 잊고 배우는지 적는다", "바둥바둥을 잊고 냉동빔을 배웁니다" in got.get("flail", ""), got.get("flail"))
    chk("  고른 잊을 기술과 번호", got["result"] == 135, got["result"])

    def four_fn(action):
        with patched_show(root, action):
            return TFM.ask_tm_for_mon(root, "꾸꾸리", ents4, SWINUB, dex)
    chk("ask_tm_for_mon: 잊을 기술을 고르면 (번호, 그 기술)",
        four_fn(lambda d: (d.pick_tm(149), d._ok(), d._pick("ICESHARD"), d._ok())) == (149, "ICESHARD"))
    chk("  새 기술 쪽을 고르면 False (안 가르친다)",
        four_fn(lambda d: (d.pick_tm(149), d._ok(), d._pick("EARTHQUAKE"), d._ok())) is False)
    chk("  잊을 기술 단계에서 닫으면 False", four_fn(lambda d: (d.pick_tm(149), d._ok(), d._cancel())) is False)
    chk("  처음 단계에서 닫으면 None", four_fn(lambda d: d._cancel()) is None)

    print("-- 가진 것이 없다 · 다 배웠다")

    def close_empty(d, b):
        b["btn"] = btn_text(d.ok_btn)
        d.ok_btn.command()
    got = run_dialog(root, TFM.TmForMonAsk(root, "잉어킹", [], ["SPLASH"], dex, 0), close_empty)
    chk("없다고 말한다", TFM.EMPTY in got["texts"], got["texts"][:6])
    chk("  단추는 '닫기', 닫으면 None", got.get("btn") == "닫기" and got["result"] is None, (got.get("btn"), got["result"]))
    chk("  눌린 것이 없다", not got["sq"], got["sq"][:4])
    allk = [tm_entry(dex, 166, True)]

    def close_all(d, b):
        b["btn"] = btn_text(d.ok_btn)
        b["hint"] = d.hint.cget("text")
        d._cancel()
    got = run_dialog(root, TFM.TmForMonAsk(root, "피카츄", allk, PIKA, dex, 7), close_all)
    chk("다 배웠으면 '닫기' 와 그 말", got.get("btn") == "닫기" and got.get("hint") == TFM.ALL_KNOWN,
        (got.get("btn"), got.get("hint")))


# ---------------------------------------------------------------- 포켓몬 관리 창
def default_layout(root, win):
    print("-- 기본 테마: 기술 머리줄")
    b = win.btn_tms
    hold = b.holder
    chk("단추 글씨 '기술머신'", btn_text(b) == "기술머신", btn_text(b))
    chk("  글씨가 안 잘린다", hold.winfo_width() >= b.label.winfo_reqwidth() + 8,
        (hold.winfo_width(), b.label.winfo_reqwidth()))
    rem, order = win.btn_remember.holder, win.btn_order.holder
    x2 = lambda w: w.winfo_rootx() + w.winfo_width()                       # noqa: E731
    one = win._mh_one
    if not one:
        chk("처음 폭에서 셋이 안 들어가면 바로 아랫줄 오른쪽 끝", hold.pack_info().get("in") == win._mh2
            and abs(x2(hold) - x2(rem)) <= 2 and hold.winfo_rooty() >= rem.winfo_rooty() + rem.winfo_height(),
            (str(hold.pack_info().get("in")), x2(hold), x2(rem)))
    chk("  머리줄 안에 다 보인다 (오른쪽이 넘치지 않는다)", x2(hold) <= x2(win._mh) + 1, (x2(hold), x2(win._mh)))
    win.set_detail_width(ui_box.DETAIL_W + 140)
    settle(root, 30)
    chk("상세 칸을 넓히면 '기술 순서' 왼쪽 같은 줄", win._mh_one is True and hold.pack_info().get("in") == win._mh
        and x2(hold) <= order.winfo_rootx() and hold.winfo_rooty() == order.winfo_rooty()
        and not win._mh2.winfo_manager(), (win._mh_one, x2(hold), order.winfo_rootx()))
    win.set_detail_width(ui_box.DETAIL_W)
    settle(root, 30)
    chk("다시 좁히면 아랫줄로 돌아간다 (처음 폭에서 한 줄에 안 들어갈 때)", win._mh_one is one, (win._mh_one, one))


def theme_layout(root, win):
    print("-- 그림 테마: 기술 쪽 단추 줄")
    from poketdesktop.skins.dp import box as DPB
    b = win.btn_tms
    chk("단추 글씨 '기술머신'", btn_text(b) == "기술머신", btn_text(b))
    win._pick_dpage("info")
    settle(root, 20)
    chk("  정보 쪽에서는 안 보인다", b.box is None, b.box)
    win._pick_dpage("moves")
    settle(root, 20)
    t, o, r = b.box, win.btn_order.box, win.btn_remember.box
    chk("  기술 쪽에 놓인다", bool(t) and bool(o) and bool(r), (t, o, r))
    if t and o and r:
        chk("  '기술 순서' 왼쪽, 같은 줄, 겹치지 않게", t[2] <= o[0] and t[1] == o[1] and not meets(t, o), (t, o))
        chk("  기술 칸 안 (왼쪽 밖으로 안 나간다)", t[0] >= 0, t)
        dy = DPB.lay_tms(win, o[0] - 4, r[2], o[1], o[3], U.h(20))          # 자리가 모자란 줄
        t2 = b.box
        chk("자리가 모자라면 다음 줄 오른쪽 끝 (겹치지 않게)", dy > 0 and t2[1] >= o[3] and t2[2] == r[2]
            and not meets(t2, o) and not meets(t2, r), (dy, t2, o, r))
        win._repaint_detail()
        settle(root, 20)


def box_checks(root, dex):
    print("\n=== 포켓몬 관리 창 (%s)" % SKIN)
    mons = [box_mon(dex, 25, 1, PIKA), box_mon(dex, 221, 2, SWINUB)]
    app = SB.FakeApp(root, dex, mons)
    api = app.api = Api(mons, dex)
    pane = TmPane()
    app._tm_pane = lambda: pane
    real_ensure = ui_box.sprite_cache.ensure
    ui_box.sprite_cache.ensure = lambda api, num, shiny=False: None
    real_ask = TFM.ask_tm_for_mon
    try:
        api.gate.clear()                     # 불러오기를 붙잡아 '고르기 전' 을 본다
        win = ui_box.BoxWindow(root, app)
        top = win.win.winfo_toplevel()
        top.geometry("950x620+20+20")                     # 가장 작은 창 (ui_box: 950 x 620)
        top.deiconify()
        said = []
        real_say = win.say
        win.say = lambda msg="", color=None: (said.append((msg or "", color)), real_say(msg, color))
        settle(root)
        chk("'기술머신' 단추가 있다", getattr(win, "btn_tms", None) is not None)
        chk("  포켓몬을 고르기 전에는 꺼져 있다", win.sel is None and not win.btn_tms.enabled, (win.sel, win.btn_tms.enabled))
        api.gate.set()
        wait_for(root, lambda: getattr(win, "mons", None))
        if SKIN == "default":
            SB.settle_rows(root, win)
        settle(root, 20)
        win.select(1)
        settle(root, 30)
        chk("  고르면 켜진다", win.btn_tms.enabled, win.btn_tms.enabled)
        if SKIN == "default":
            default_layout(root, win)
        else:
            theme_layout(root, win)

        print("-- 자리가 남은 피카츄: 목록 -> 고르기 -> 서버")
        seen = {}

        def fake(parent, name, usable, known, dex=None, can_learn=None):
            seen.update(name=name, nos=[t["no"] for t in usable], known=list(known), can=can_learn,
                        flags=dict((t["no"], t["known"]) for t in usable))
            return 126, ""
        TFM.ask_tm_for_mon = fake
        refreshed = []
        real_refresh = win.refresh_some
        win.refresh_some = lambda ids=(): (refreshed.append(list(ids)), real_refresh(ids))
        api.calls[:] = []
        synced = app.synced
        win.do_tms()
        wait_for(root, lambda: any(c[0] == "tm_use" for c in api.calls))
        wait_for(root, lambda: any("배웠다" in m for m, _c in said), 3)
        wait_for(root, lambda: any(c[0] == "pick" for c in api.calls), 3)
        settle(root, 30)
        chk("이 포켓몬의 기술머신을 서버에 묻는다", ("tms_for", 1) in api.calls, api.calls)
        chk("  받은 목록 · 지금 기술 · 이름을 창에 준다", seen.get("nos") == [7, 25, 126, 166]
            and seen.get("known") == PIKA and seen.get("name") == "피카츄" and seen.get("can") == 7, seen)
        chk("  이미 배운 표시도 그대로", seen.get("flags", {}).get(166) is True and seen.get("flags", {}).get(126) is False,
            seen.get("flags"))
        chk("고른 기술머신을 가르친다 (가방 기술머신 칸과 같은 /api/tms/use)", ("tm_use", 126, 1, "") in api.calls, api.calls)
        chk("  결과 말 (초록)", any("배웠다" in m and c == U.GOOD for m, c in said), said[-3:])
        chk("  그 포켓몬을 다시 받는다", refreshed and 1 in refreshed[-1] and any(c[0] == "pick" for c in api.calls),
            (refreshed, api.calls))
        chk("  상세 칸 기술이 바뀐다 (10만볼트)", "10만볼트" in shown_moves(win), shown_moves(win))
        chk("  앱에 알린다 · 떠 있는 가방 기술머신 칸을 다시 읽는다", app.synced > synced and pane.reloads == 1,
            (app.synced, pane.reloads))

        print("-- 기술이 네 개인 꾸꾸리: 진짜 창, 같은 창에서 잊을 기술")
        TFM.ask_tm_for_mon = real_ask
        win.select(2)
        settle(root, 20)
        box = {}

        def act(d):
            box["tops0"] = len([w for w in root.winfo_children() if isinstance(w, tk.Toplevel)])
            d.pick_tm(149)
            d._ok()
            root.update()
            box["same"] = (d.win.winfo_exists(), d.step)
            box["tops1"] = len([w for w in root.winfo_children() if isinstance(w, tk.Toplevel)])
            d._pick("FLAIL")
            d._ok()
        api.calls[:] = []
        del said[:]
        with patched_show(root, act, 400):
            win.do_tms()
            wait_for(root, lambda: any(c[0] == "tm_use" for c in api.calls), 8)
            wait_for(root, lambda: any("배웠다" in m for m, _c in said), 3)
            wait_for(root, lambda: "지진" in shown_moves(win), 3)
            settle(root, 20)
        chk("'가르치기' 뒤에도 같은 창 (잊을 기술 단계)", box.get("same") == (True, "forget"), box.get("same"))
        chk("  새 창을 안 띄운다", box.get("tops0") == box.get("tops1"), (box.get("tops0"), box.get("tops1")))
        chk("  고른 잊을 기술을 넘긴다", ("tm_use", 149, 2, "FLAIL") in api.calls, api.calls)
        chk("  배웠다 - 상세 칸에 지진, 바둥바둥은 빠진다", "지진" in shown_moves(win) and "바둥바둥" not in shown_moves(win),
            shown_moves(win))

        print("-- 도중에 그만두면 서버에 아무것도 안 보낸다")
        for ans, why in ((None, "창을 닫았다"), (False, "잊을 기술 단계에서 닫았거나 새 기술을 골랐다")):
            TFM.ask_tm_for_mon = lambda *a, _r=ans, **k: _r
            api.calls[:] = []
            win.do_tms()
            wait_for(root, lambda: ("tms_for", 2) in api.calls)
            settle(root, 20)
            chk(why, not any(c[0] == "tm_use" for c in api.calls), api.calls)

        print("-- 서버가 거절하면 그 말을 · 답이 끊기면 다시 물어서")
        win.select(1)
        settle(root, 20)
        TFM.ask_tm_for_mon = lambda *a, **k: (7, "")
        api.fail = "기술머신007 방어을(를) 갖고 있지 않습니다."
        del said[:]
        win.do_tms()
        wait_for(root, lambda: any("갖고 있지 않습니다" in m for m, _c in said))
        chk("거절 말 (빨강)", any("갖고 있지 않습니다" in m and c == U.DANGER for m, c in said), said[-2:])
        api.fail = None
        api.net = "late"
        TFM.ask_tm_for_mon = lambda *a, **k: (7, "THUNDERSHOCK")     # 이제 기술이 넷 - 전기쇼크를 잊고
        api.calls[:] = []
        del said[:]
        win.do_tms()
        wait_for(root, lambda: any("배웠다" in m for m, _c in said), 6)
        settle(root, 10)
        chk("서버는 배웠는데 답이 끊겼다 - 다시 물어서 배웠다고", api.calls.count(("tms_for", 1)) == 2
            and any("방어를 배웠다" in m and c == U.GOOD for m, c in said), (api.calls, said[-2:]))
        api.net = None
        win.close()
        settle(root, 5)
    finally:
        ui_box.sprite_cache.ensure = real_ensure
        TFM.ask_tm_for_mon = real_ask


# ---------------------------------------------------------------- 창 없이 (기본 테마 판에서만)
def plain_checks():
    print("\n=== 창 없이")
    a = A.Api("http://x")
    got = []
    a._call = lambda method, path, body=None, **_kw: got.append((method, path, body)) or {"usable": []}
    a.tms_for(5)
    chk("api.tms_for: GET /api/tms/5", got[-1] == ("GET", "/api/tms/5", None), got[-1:])
    chk("머리 글: 몇 개 중 몇 개", TFM.sub_text([1, 2], 9).startswith("배울 수 있는 기술머신 9개 중 2개를 가졌습니다."),
        TFM.sub_text([1, 2], 9))
    chk("  못 배우는 종", TFM.sub_text([], 0) == "기술머신으로 배울 수 있는 기술이 없는 포켓몬입니다.", TFM.sub_text([], 0))
    chk("  옛 서버 (canLearn 없음)", TFM.sub_text([1], None).startswith("가진 기술머신 중 1개를"), TFM.sub_text([1], None))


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
            plain_checks()
        dialog_checks(root, dex)
        box_checks(root, dex)
    finally:
        chk("그리는 중에 난 예외가 없다", not errors, errors[:2])
        try:
            root.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    main()
    if SKIN == "default" and not os.environ.get("POKET_TMM_ONE"):
        for key in SKINS:
            env = dict(os.environ, POKET_TMM_SKIN=key)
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
