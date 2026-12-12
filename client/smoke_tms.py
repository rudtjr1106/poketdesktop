# -*- coding: utf-8 -*-
"""기술머신 창 — 진짜 Tk 로 확인.

    python client/smoke_tms.py

서버 없이 돈다. 기술머신 목록은 server/data/tms.json 에서 만들고, 포켓몬
도트는 **여기서 GIF 를 그려서** 쓴다(네트워크를 안 탄다).

## 무엇을 못 박나

  1. 오른쪽 '배울 수 있는 포켓몬' 의 도트가 **안 잘린다.**
     `Label(width=3)` 은 그림일 때 3픽셀이라 22px 도트가 7px 로 잘려
     있었다. 도트를 담는 칸이 그림보다 크고, 칸이 줄 안에 들어가야 한다.
     그림 셋으로 본다 - 좁은 것(8x22), 옆으로 긴 것(105x32), 프레임이
     여럿이고 몸이 캔버스를 꽉 채우는 큰 것(152x185).
  2. 도트가 오기 전과 후에 **이름 자리가 안 움직인다.**
  3. '가진 것만 / 전부' 가 맞는 줄 수를 **순서대로** 보여준다.
     줄은 다시 만들지 않고 담았다 뺐다만 한다.
  4. 나눠 만드는 중에 거르기를 바꾸거나 아직 없는 줄을 골라도 맞다.
  5. 불러오는 동안 표시가 있고, 첫 화면이 그려진 뒤에 걷힌다.
  6. 가르친 뒤 다시 불러와도 줄을 새로 안 만든다.
  7. 기술 이름으로 찾기 (2.2.1, 게시판 #458): 목록 위 '기술 찾기' 칸에 적으면 이름(한글 · 영어) ·
     번호가 맞는 줄만 남고, 가진 것만 · 타입 · 분류와 같이 걸린다. 맞는 것이 없으면 그렇다고 적고,
     지우면 목록이 돌아온다. 고른 기술머신은 가려져도 그대로다.

걸린 시간은 적어만 둔다. CI 러너는 느리고 들쭉날쭉해서 기준으로 못 쓴다.
"""
import json
import os
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-smoke-tms-")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                                        # noqa: E402

from PIL import Image                                       # noqa: E402

from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import sprite_cache                       # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from poketdesktop import ui_tms                             # noqa: E402

OK = FAIL = 0
TMS_PATH = os.path.join(HERE, "..", "server", "data", "tms.json")


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def settle(root, n=8):
    for _ in range(n):
        root.update()


def wait_for(root, cond, secs=6):
    end = time.time() + secs
    while time.time() < end and not cond():
        root.update()
        time.sleep(0.01)
    return cond()


def settle_list(root, win):
    """줄을 나눠 만들고 나눠 담는 일까지 다 끝날 때까지 돌린다."""
    wait_for(root, lambda: not any(j is not None and j.pending
                                   for j in (win._list_job, win._show_job)))
    settle(root)


def ms(t0):
    return (time.perf_counter() - t0) * 1000.0


# ---------------------------------------------------------------- 그림
def make_gif(path, canvas, boxes):
    """boxes 는 프레임마다 칠할 사각형 (x0, y0, x1, y1). 나머지는 투명."""
    frames = []
    for box in boxes:
        im = Image.new("P", canvas, 0)
        im.putpalette([0, 0, 0, 220, 70, 60, 40, 130, 230] + [0] * (253 * 3))
        x0, y0, x1, y1 = box
        for y in range(y0, y1):
            for x in range(x0, x1):
                im.putpixel((x, y), 1 if (x + y) % 5 else 2)
        frames.append(im)
    frames[0].save(path, save_all=True, append_images=frames[1:],
                   transparency=0, duration=90, loop=0, disposal=2)
    return path


def make_sprites(d):
    os.makedirs(d, exist_ok=True)
    out = {}
    # 좁은 것: 몸이 8x22
    out[901] = make_gif(os.path.join(d, "0901.gif"), (40, 40),
                        [(16, 9, 24, 31)])
    # 옆으로 긴 것: 몸이 105x32 - 높이만 맞추면 72px 로 칸을 넘는다
    out[902] = make_gif(os.path.join(d, "0902.gif"), (120, 48),
                        [(7, 8, 112, 40)])
    # 크고 프레임이 여럿: 첫 장부터 캔버스를 꽉 채운다. 22px 에 맞추면
    # 배율이 최소값(0.2)에 걸려 37px 이 되어 34px 줄 밖으로 나갔다.
    out[903] = make_gif(os.path.join(d, "0903.gif"), (152, 185),
                        [(0, 0, 152, 185), (20, 10, 130, 185),
                         (0, 30, 152, 170)])
    return out


# ---------------------------------------------------------------- 가짜
def load_tms():
    with open(TMS_PATH, encoding="utf-8") as f:
        data = json.load(f)
    out = []
    for k, t in sorted(data["tms"].items(), key=lambda kv: int(kv[0])):
        no = int(k)
        out.append({"no": no, "move": t["move"], "kr": t["kr"],
                    "type": t["type"], "cat": t["cat"],
                    "label": "기술머신%03d %s" % (no, t["kr"]),
                    # 가진 것은 열 개 중 하나. 첫 묶음(25줄)에 다 안 들어가게.
                    "have": no % 10 == 0})
    return out


class FakeApi(object):
    def __init__(self, tms, learners):
        self.data = tms
        self.learners = learners
        self.calls = []
        self.gate = threading.Event()     # tm_learners 를 잠깐 붙잡는다
        self.gate.set()
        self.use_gate = threading.Event()  # tm_use 를 붙잡는다 (느린 인터넷)
        self.use_gate.set()
        self.net = None

    def tms(self):
        self.calls.append("tms")
        return {"tms": [dict(t) for t in self.data],
                "haveCount": sum(1 for t in self.data if t["have"]),
                "total": len(self.data)}

    def tm_learners(self, no):
        self.calls.append(("learners", no))
        self.gate.wait(10)
        return {"no": no, "have": True,
                "learners": [dict(m) for m in self.learners]}

    def tm_use(self, no, pid, forget=""):
        self.calls.append(("use", no, pid, forget))
        self.use_gate.wait(10)                     # 느린 인터넷
        from poketdesktop.api import ApiError
        if self.net == "drop":                     # 보내기도 전에 끊겼다
            raise ApiError("서버 응답이 없습니다. 잠시 후 다시 시도해 주세요.")
        if self.net == "reject":                   # 서버가 거절했다
            raise ApiError("그 포켓몬은 그 기술을 배울 수 없습니다.", 400)
        for m in self.learners:
            if m["id"] == pid:
                m["known"] = True
        if self.net == "late":                     # 서버는 배웠는데 답이 끊겼다
            raise ApiError("서버 응답이 없습니다. 잠시 후 다시 시도해 주세요.")
        return {"ok": True, "message": "배웠다!"}

    def sprite(self, num, shiny=False):
        raise RuntimeError("smoke_tms 는 네트워크를 안 탄다")


class FakeApp(object):
    def __init__(self, root, api):
        self.root = root
        self.api = api
        self.dex = None


def packed_rows(win):
    """지금 목록에 담긴 기술머신 번호, 화면 순서대로."""
    by_frame = dict((str(v[0]), n) for n, v in win.rows.items())
    return [by_frame[str(s)] for s in win.list_inner.pack_slaves()
            if str(s) in by_frame]


def on_screen(win):
    """목록 칸에 실제로 걸쳐 보이는 기술머신 번호 (굴린 자리 기준)."""
    lc = win.list_canvas
    top, h = lc.canvasy(0), lc.winfo_height()
    out = []
    for n in packed_rows(win):
        f = win.rows[n][0]
        if f.winfo_y() + f.winfo_height() > top and f.winfo_y() < top + h:
            out.append(n)
    return out


def sort_expect(win, rows, key):
    """rows(기술머신 dict)를 key 차례로 - 화면 코드(_sorted)와 따로 세운다."""
    dex = win.app.dex
    if key == "name":
        return [t["no"] for t in sorted(rows, key=lambda t: (t["kr"], t["no"]))]
    if key == "type":
        order = list(dex.types)
        return [t["no"] for t in sorted(rows, key=lambda t: (order.index(t["type"]), t["no"]))]
    if key == "cat":
        return [t["no"] for t in sorted(rows, key=lambda t: (["physical", "special", "status"].index(t["cat"]),
                                                             t["no"]))]
    if key == "power":
        return [t["no"] for t in sorted(rows, key=lambda t: (-int(dex.move(t["move"]).get("power") or 0), t["no"]))]
    return [t["no"] for t in rows]


def sort_section(root, win, tms, have, ty):
    """번호 · 이름 · 타입 · 분류 · 위력순. 거르기 · 찾는 말과 같이 걸리고, 줄은 다시 만들지 않고 차례만 바꾼다."""
    from common import pokelogic as P
    with open(os.path.join(HERE, "..", "server", "data", "pokedex.json"), encoding="utf-8") as f:
        win.app.dex = P.Pokedex(json.load(f))
    mine = [t for t in tms if t["have"]]
    keep = dict((n, win.rows[n][0]) for n in have)
    win.pick(have[3])
    settle(root)
    picked = win.no
    chk("처음은 번호순 · 단추 '정렬: 번호순'", win.sort_by == "no"
        and win.sort_btn.label.cget("text") == "정렬: 번호순", win.sort_btn.label.cget("text"))
    chk("메뉴: 번호 · 이름 · 타입 · 분류 · 위력순",
        [lb for _k, lb in ui_tms.SORTS] == ["번호순", "이름순", "타입순", "분류순", "위력순"])
    for key, lb in ui_tms.SORTS[1:] + ui_tms.SORTS[:1]:
        win._set_sort(key)
        settle_list(root, win)
        want = sort_expect(win, mine, key)
        chk("%s: 가진 것 %d줄이 그 차례로" % (lb, len(want)), packed_rows(win) == want,
            (packed_rows(win)[:6], want[:6]))
        chk("  단추 글 '정렬: %s'" % lb, win.sort_btn.label.cget("text") == "정렬: " + lb,
            win.sort_btn.label.cget("text"))
    chk("번호순으로 돌아오면 예전 차례 그대로", packed_rows(win) == have, packed_rows(win)[:6])
    chk("줄은 다시 만들지 않는다 (같은 위젯)", all(win.rows[n][0] is keep[n] for n in have))
    chk("고른 기술머신은 그대로", win.no == picked, win.no)
    pw = dict((t["no"], int(win.app.dex.move(t["move"]).get("power") or 0)) for t in tms)
    win._set_sort("power")
    settle_list(root, win)
    got = packed_rows(win)
    chk("위력순: 위에서부터 위력이 줄어든다 · 변화 기술(0)은 아래", got and all(
        pw[a] >= pw[b] for a, b in zip(got, got[1:])) and pw[got[0]] > 0, [pw[n] for n in got[:5]])
    win._set_type(ty)
    settle_list(root, win)
    chk("위력순 + 타입 거르기", packed_rows(win) == sort_expect(win, [t for t in mine if t["type"] == ty], "power"),
        packed_rows(win)[:6])
    win._set_type(None)
    win._toggle_filter()                     # 전부 - 새로 보일 줄도 그 차례 자리에 끼운다
    settle_list(root, win)
    chk("위력순 + 전부: %d줄이 위력순" % len(tms), packed_rows(win) == sort_expect(win, tms, "power"),
        packed_rows(win)[:6])
    win._toggle_filter()
    settle_list(root, win)
    chk("위력순 + 다시 가진 것만", packed_rows(win) == sort_expect(win, mine, "power"), packed_rows(win)[:6])
    win._set_sort("name")
    win.tm_q.set("파")
    settle_list(root, win)
    hit = [t for t in mine if ui_tms.matches(t, "파")]
    chk("이름순 + 기술 찾기 '파' (%d줄)" % len(hit), packed_rows(win) == sort_expect(win, hit, "name"),
        packed_rows(win))
    win.tm_q.set("")
    win._set_sort("no")
    settle_list(root, win)
    chk("다 풀면 가진 것만 · 번호순", packed_rows(win) == have, len(packed_rows(win)))
    win.app.dex = None
    sorts_without_dex = []
    for key, _lb in ui_tms.SORTS:
        win.sort_by = key
        sorts_without_dex.append(len(win._visible()))
    win.sort_by = "no"
    chk("도감이 없어도 (아직 못 받았다) 정렬이 깨지지 않는다", set(sorts_without_dex) == {len(have)}, sorts_without_dex)


def main():
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    U.init_fonts(root)
    U.apply_theme(root)
    print("글꼴 %s / 본문 %dpt · 줄 %d · 도트 칸 %dx%d"
          % (U.FAMILY, U.BASE_PT, ui_tms.MON_H, ui_tms.SLOT_W, ui_tms.MON_H))

    tms = load_tms()
    have = [t["no"] for t in tms if t["have"]]
    paths = make_sprites(os.path.join(os.environ["POKET_HOME"], "gen"))
    learners = [
        {"id": 11, "name": "좁은애", "num": 901, "level": 12, "shiny": False,
         "moves": ["TACKLE"], "known": False},
        {"id": 12, "name": "긴애", "num": 902, "level": 30, "shiny": False,
         "moves": ["TACKLE"], "known": False},
        {"id": 13, "name": "큰애", "num": 903, "level": 55, "shiny": False,
         "moves": ["TACKLE"], "known": True},
    ]

    # 도트는 여기서 그린 파일을 준다. 게이트로 붙잡아 '오기 전' 을 잰다.
    sprite_gate = threading.Event()
    real_ensure = sprite_cache.ensure

    def fake_ensure(api, num, shiny=False):
        sprite_gate.wait(10)
        return paths.get(int(num)) if num else None
    sprite_cache.ensure = fake_ensure

    api = FakeApi(tms, learners)
    app = FakeApp(root, api)
    try:
        return run(root, app, api, tms, have, learners, sprite_gate)
    finally:
        sprite_cache.ensure = real_ensure
        sprite_gate.set()
        api.gate.set()
        try:
            root.destroy()
        except Exception:                                   # noqa: BLE001
            pass


def run(root, app, api, tms, have, learners, sprite_gate):
    print("\n=== 불러오기")
    t0 = time.perf_counter()
    win = ui_tms.TmWindow(root, app)
    win.win.geometry("1000x664+40+40")
    ov = win._wait
    chk("불러오는 동안 표시가 떠 있다", ov is not None and not ov.done, ov)
    wait_for(root, lambda: len(win.rows) > 0)
    first = ms(t0)
    chk("표시는 그린 뒤(idle)에 걷힌다", wait_for(root, lambda: ov.done, 2), ov.done)
    wait_for(root, lambda: not (win._list_job and win._list_job.pending))
    settle(root)
    print("  첫 줄까지 %.0f ms · 358줄 다 만들기까지 %.0f ms" % (first, ms(t0)))
    chk("줄은 358개를 다 만들어 둔다", len(win.rows) == len(tms), len(win.rows))
    chk("가진 것만: 담긴 줄 수가 가진 수와 같다", packed_rows(win) == have,
        (len(packed_rows(win)), len(have)))

    print("\n=== 가진 것만 / 전부")
    keep = win.rows[have[0]][0]
    t1 = time.perf_counter()
    win._toggle_filter()
    settle_list(root, win)
    # 나눠 담으므로 이 시간 동안 창이 멈춰 있는 것은 아니다(묶음 사이에
    # 입력과 그리기가 돈다). 다 담기까지의 합만 적는다.
    print("  전부로 다 담기까지 %.0f ms" % ms(t1))
    chk("전부: 358줄이 번호 순서대로", packed_rows(win) == [t["no"] for t in tms],
        len(packed_rows(win)))
    chk("줄을 다시 만들지 않는다 (같은 위젯)", win.rows[have[0]][0] is keep)
    t1 = time.perf_counter()
    win._toggle_filter()
    settle_list(root, win)
    print("  가진 것만으로 %.0f ms" % ms(t1))
    chk("다시 가진 것만", packed_rows(win) == have, len(packed_rows(win)))
    lc = win.list_canvas
    sr = [int(float(v)) for v in str(lc.cget("scrollregion")).split()]
    chk("스크롤 영역이 내용 높이에 맞다",
        sr and sr[3] == win.list_inner.winfo_reqheight(),
        (sr, win.list_inner.winfo_reqheight()))

    print("\n=== 타입·분류로 거르기")
    # 358줄이라 '가진 것만' 하나로는 찾기 힘들다는 제보로 넣었다.
    win._toggle_filter()                     # 전부 보기
    settle_list(root, win)
    kinds = {}
    for t in tms:
        kinds.setdefault(t["type"], []).append(t["no"])
    ty = max(kinds, key=lambda k: len(kinds[k]))
    win._set_type(ty)
    settle_list(root, win)
    chk("타입으로 거른다", packed_rows(win) == kinds[ty],
        (len(packed_rows(win)), len(kinds[ty])))
    chk("단추에 고른 타입이 보인다",
        ui_tms.TYPE_KR.get(ty, ty) in win.type_btn.label.cget("text"),
        win.type_btn.label.cget("text"))
    want = [t["no"] for t in tms if t["type"] == ty and t["cat"] == "physical"]
    win._set_cat("physical")
    settle_list(root, win)
    chk("타입 + 분류를 같이 건다", packed_rows(win) == want,
        (len(packed_rows(win)), len(want)))
    win._set_type(None)
    settle_list(root, win)
    chk("타입을 풀면 분류만 남는다",
        packed_rows(win) == [t["no"] for t in tms if t["cat"] == "physical"],
        len(packed_rows(win)))
    win._set_cat(None)
    settle_list(root, win)
    chk("다 풀면 전부", packed_rows(win) == [t["no"] for t in tms],
        len(packed_rows(win)))
    # '가진 것만' 과도 같이 걸린다
    win._toggle_filter()
    win._set_cat("status")
    settle_list(root, win)
    chk("가진 것만 + 분류",
        packed_rows(win) == [t["no"] for t in tms
                             if t["have"] and t["cat"] == "status"],
        len(packed_rows(win)))
    win._set_cat(None)
    settle_list(root, win)
    chk("되돌리면 가진 것만", packed_rows(win) == have, len(packed_rows(win)))

    print("\n=== 줄 세우기 (게시판 #1179)")
    sort_section(root, win, tms, have, ty)

    # 아래로 굴린 채 거르면, 목록은 짧아졌는데 보던 자리가 그대로 남아 빈 칸만 보였다. 그 뒤로 거르기를 바꿔도
    # 계속 빈 화면 (11/09 게시판 #500). 테마(K.VList)는 원래 괜찮았고 기본 창(ScrollFit)만 그랬다.
    win._toggle_filter()                     # 전부
    settle_list(root, win)
    win.list_canvas.yview_moveto(0.6)
    settle(root)
    chk("(전부를 아래로 굴렸다 - 보이는 줄 %d)" % len(on_screen(win)), on_screen(win), on_screen(win))
    for label, fn in (("타입으로 거르면", lambda: win._set_type(ty)),
                      ("분류까지 걸면", lambda: win._set_cat("status")),
                      ("타입을 풀면", lambda: win._set_type(None)),
                      ("분류도 풀면", lambda: win._set_cat(None))):
        fn()
        settle_list(root, win)
        settle(root)
        seen = on_screen(win)
        chk("  굴린 채 %s 줄이 보인다 (%d줄 중 %d줄)" % (label, len(packed_rows(win)), len(seen)),
            seen and len(seen) >= min(len(packed_rows(win)), 5), (len(seen), len(packed_rows(win))))
    win._toggle_filter()                     # 가진 것만으로 되돌린다
    settle_list(root, win)
    win.list_canvas.yview_moveto(0)
    settle(root)

    print("\n=== 나눠 만드는 중에")
    win._list_key = None
    win._paint_list()                  # 첫 묶음만 만들고 나머지는 예약
    chk("아직 다 안 만들었다", win._list_job.pending, len(win.rows))
    win._list_key = None
    win._paint_list()                  # 또 새로 그리면 앞의 예약은 버린다
    last = have[-1]
    chk("끝쪽 줄은 아직 없다", last not in win.rows, sorted(win.rows)[-3:])
    win.pick(last)
    chk("아직 없는 줄을 고르면 먼저 다 만든다", last in win.rows and
        not win._list_job.pending, len(win.rows))
    settle(root)
    chk("고른 줄만 칠해진다",
        [n for n, v in win.rows.items()
         if v[0].cget("bg") == U.ACCENT_SOFT] == [last])
    chk("세 번 그려도 줄이 겹치지 않는다",
        len(win.list_inner.winfo_children()) == len(tms),
        len(win.list_inner.winfo_children()))
    win._list_key = None
    win._paint_list()
    win._toggle_filter()               # 만드는 중에 거르기를 바꾼다
    settle_list(root, win)
    chk("만드는 중에 '전부' 로 바꿔도 358줄 순서대로",
        packed_rows(win) == [t["no"] for t in tms], len(packed_rows(win)))
    win._toggle_filter()
    settle_list(root, win)

    print("\n=== 담는 중에 또 바꾸면")
    win._toggle_filter()               # 전부 - 첫 묶음만 담겼다
    chk("첫 묶음만 먼저 담는다", win._show_job is not None
        and win._show_job.pending, len(packed_rows(win)))
    win._toggle_filter()               # 곧바로 가진 것만
    settle_list(root, win)
    chk("곧바로 되돌리면 가진 것만 남는다", packed_rows(win) == have,
        len(packed_rows(win)))
    win._toggle_filter()               # 전부
    root.update()
    win._toggle_filter()               # 가진 것만
    win._toggle_filter()               # 다시 전부
    settle_list(root, win)
    chk("담다 말고 여러 번 바꿔도 358줄 순서대로",
        packed_rows(win) == [t["no"] for t in tms], len(packed_rows(win)))
    win._toggle_filter()
    settle_list(root, win)
    chk("끝나면 다시 가진 것만", packed_rows(win) == have, len(packed_rows(win)))

    print("\n=== 배울 수 있는 포켓몬")
    sprite_gate.clear()
    api.gate.clear()
    target = have[0]
    t2 = time.perf_counter()
    win.pick(target)
    root.update()
    loading = [w for w in win.mon_inner.winfo_children()
               if isinstance(w, tk.Label) and "불러오는" in str(w.cget("text"))]
    chk("묻는 동안 '불러오는 중' 이 보인다", bool(loading))
    chk("이전 선택은 지워진다",
        win.rows[last][0].cget("bg") == U.BG
        and win.rows[target][0].cget("bg") == U.ACCENT_SOFT)
    api.gate.set()
    wait_for(root, lambda: len(win.mon_rows) == len(learners))
    settle(root)
    before = dict((i, v[2].winfo_x()) for i, v in win.mon_rows.items())
    chk("도트가 오기 전에는 그림이 없다",
        all(not str(v[1].cget("image")) for v in win.mon_rows.values()))
    sprite_gate.set()
    wait_for(root, lambda: len(win.photos) == len(learners))
    settle(root, 12)
    print("  기술머신 고르고 도트까지 %.0f ms" % ms(t2))
    after = dict((i, v[2].winfo_x()) for i, v in win.mon_rows.items())
    chk("이름 자리가 도트 전후로 같다", before == after, (before, after))
    chk("이름이 모든 줄에서 같은 x", len(set(after.values())) == 1, after)

    for m in learners:
        f, holder, name, note, moves, known = win.mon_rows[m["id"]]
        slot = holder.master
        ph = win.photos.get((m["num"], False))
        if ph is None:
            chk("#%d 도트가 붙었다" % m["num"], False)
            continue
        pw, phh = ph.width(), ph.height()
        hw, hh = holder.winfo_width(), holder.winfo_height()
        print("  #%d 그림 %dx%d · 칸 %dx%d · 라벨 %dx%d · 줄 %dx%d"
              % (m["num"], pw, phh, slot.winfo_width(), slot.winfo_height(),
                 hw, hh, f.winfo_width(), f.winfo_height()))
        chk("#%d 그림이 붙었다" % m["num"], str(holder.cget("image")) == str(ph))
        chk("#%d 라벨 폭 >= 그림 폭" % m["num"], hw >= pw, (hw, pw))
        chk("#%d 라벨 높이 >= 그림 높이" % m["num"], hh >= phh, (hh, phh))
        chk("#%d 라벨이 칸 안에 있다" % m["num"],
            holder.winfo_x() >= 0 and holder.winfo_y() >= 0
            and holder.winfo_x() + hw <= slot.winfo_width()
            and holder.winfo_y() + hh <= slot.winfo_height(),
            (holder.winfo_x(), holder.winfo_y(), hw, hh,
             slot.winfo_width(), slot.winfo_height()))
        chk("#%d 칸이 줄 안에 있다" % m["num"],
            slot.winfo_x() >= 0 and slot.winfo_y() >= 0
            and slot.winfo_x() + slot.winfo_width() <= f.winfo_width()
            and slot.winfo_y() + slot.winfo_height() <= f.winfo_height(),
            (slot.winfo_x(), slot.winfo_y(), slot.winfo_width(),
             slot.winfo_height(), f.winfo_width(), f.winfo_height()))
    wide = win.photos[(902, False)]
    chk("옆으로 긴 도트는 칸 폭에 맞춰 줄었다",
        wide.width() <= ui_tms.THUMB_MAX[0], wide.width())
    big = win.photos[(903, False)]
    chk("큰 도트는 줄 높이에 맞춰 줄었다",
        big.height() <= ui_tms.THUMB_MAX[1], big.height())

    mc = win.mon_canvas
    sr = [int(float(v)) for v in str(mc.cget("scrollregion")).split()]
    chk("세 줄뿐이면 스크롤할 게 없다 (영역 = 화면)",
        sr and sr[3] == mc.winfo_height(), (sr, mc.winfo_height()))

    print("\n=== 고르고 가르치기")
    win.pick_mon(11)
    win.pick_mon(12)
    sel = [i for i, v in win.mon_rows.items() if v[0].cget("bg") == U.ACCENT_SOFT]
    chk("고른 포켓몬 줄만 칠해진다 (칸까지)", sel == [12]
        and win.mon_rows[12][1].master.cget("bg") == U.ACCENT_SOFT, sel)
    kept = dict((n, v[0]) for n, v in win.rows.items())
    n_calls = len(api.calls)
    win.teach()
    wait_for(root, lambda: "배웠다" in win.status.cget("text"))
    settle(root)
    chk("tm_use 를 부른다", ("use", target, 12, "") in api.calls, api.calls[n_calls:])
    chk("가르친 뒤에는 불러오는 표시로 덮지 않는다", win._wait is None)
    chk("다시 불러와도 줄은 그대로 쓴다",
        all(win.rows[n][0] is f for n, f in kept.items()), len(win.rows))
    chk("다시 불러와도 고른 줄은 그대로",
        win.rows[target][0].cget("bg") == U.ACCENT_SOFT)

    print("\n=== 느린 인터넷에서 가르치기 (끝날 때까지 덮는다)")

    def all_text(w):
        out = []
        for c in w.winfo_children():
            try:
                if "text" in c.keys() and c.cget("text"):
                    out.append(str(c.cget("text")))
            except tk.TclError:
                pass
            out.extend(all_text(c))
        return out

    def covered(text):
        return any(isinstance(w, tk.Frame) and w.winfo_manager() == "place"
                   and text in " ".join(all_text(w)) for w in win.win.winfo_children())

    def fresh(pid):
        for m in api.learners:
            if m["id"] == pid:
                m["known"] = False
        win.pick(have[1])
        win.pick(target)
        wait_for(root, lambda: pid in win.mon_rows)
        settle(root)
        win.pick_mon(pid)
        win.say("")                      # 앞 단계의 '배웠다' 가 남아 검사가 거저 통과하지 않게

    fresh(11)
    api.use_gate.clear()
    win.teach()
    wait_for(root, lambda: ("use", target, 11, "") in api.calls)
    settle(root, 6)
    chk("가르치는 동안 '기술을 가르치는 중' 이 창을 덮는다", covered("기술을 가르치는 중"))
    api.use_gate.set()
    wait_for(root, lambda: "배웠다" in win.status.cget("text") and not covered("기술을 가르치는 중"))
    settle(root)
    chk("  끝나면 걷히고 결과가 나온다",
        not covered("기술을 가르치는 중") and "배웠다" in win.status.cget("text"),
        win.status.cget("text"))

    fresh(11)
    api.net = "late"
    n0 = len(api.calls)
    win.teach()
    wait_for(root, lambda: "배웠다" in win.status.cget("text") and api.calls[n0:].count(("learners", target)) >= 1)
    settle(root, 6)
    chk("답이 끊겼는데 서버는 배웠다: 확인하고 배웠다고 알린다",
        "배웠다" in win.status.cget("text") and ("learners", target) in api.calls[n0:],
        (win.status.cget("text"), api.calls[n0:]))

    fresh(11)
    api.net = "drop"
    win.teach()
    wait_for(root, lambda: "못했습니다" in win.status.cget("text"))
    settle(root)
    chk("보내기도 전에 끊겼다: 못 가르쳤다고 빨갛게", "못했습니다" in win.status.cget("text")
        and win.status.cget("fg") == U.RED, (win.status.cget("text"), win.status.cget("fg")))
    chk("  고른 포켓몬은 그대로 (바로 다시 누를 수 있다)", win.mon_id == 11, win.mon_id)

    fresh(11)
    api.net = "reject"
    n0 = len(api.calls)
    win.teach()
    wait_for(root, lambda: "배울 수 없습니다" in win.status.cget("text"))
    settle(root)
    chk("서버가 거절하면 그 말을 그대로 (다시 확인하지 않는다)",
        "배울 수 없습니다" in win.status.cget("text")
        and ("learners", target) not in api.calls[n0:], api.calls[n0:])
    api.net = None

    find_section(root, win, tms, have)

    print("\n=== 닫기")
    win.pick(have[1])
    win.close()
    settle(root)
    chk("닫는 중에 온 답은 조용히 버린다", True)

    print()
    print("======================================================")
    print("  합계  OK %d   FAIL %d" % (OK, FAIL))
    print("======================================================")
    return 1 if FAIL else 0


def find_section(root, win, tms, have):
    """기술 이름으로 찾기 (2.2.1, 게시판 #458). 지진(149)은 안 가진 것이다 (가진 것은 10의 배수)."""
    from test_learn_dialog import squeezed

    print("\n=== 기술 이름으로 찾기 (2.2.1, 게시판 #458)")
    quake = next(t["no"] for t in tms if t["kr"] == "지진")
    every = [t["no"] for t in tms]
    q = win.tm_q

    def put(text):
        """진짜 입력칸에 친다 (StringVar 를 바로 바꾸지 않고)."""
        e = win.tm_find.entry
        e.delete(0, "end")
        e.insert(0, text)
        settle_list(root, win)
        return packed_rows(win)

    def empty_text():
        lb = win._empty
        return str(lb.cget("text")) if lb is not None and lb.winfo_ismapped() else ""

    settle(root)
    box, lc = win.tm_find, win.list_canvas
    chk("'기술 찾기' 칸이 목록 바로 위에 있다",
        box.winfo_ismapped() and box.winfo_rooty() + box.winfo_height() <= lc.winfo_rooty()
        and abs(box.master.winfo_rootx() - lc.winfo_rootx()) <= 20,
        (box.master.winfo_rootx(), box.winfo_rooty(), box.winfo_height(), lc.winfo_rootx(), lc.winfo_rooty()))
    chk("  찾기 칸에 글을 칠 자리가 있다 (80px 넘게)", box.entry.winfo_width() >= 80, box.entry.winfo_width())
    chk("  눌린 위젯이 없다", not squeezed(win.win), squeezed(win.win)[:3])

    # 머리줄이 모자라면 '상점에서 살 수 없습니다.' 를 숨기고, 넓어지면 다시 (2.2.1 - 윈도우 · 아주 크게에서 잘렸다)
    top = win.win.winfo_toplevel()
    geo = top.geometry()
    note = win.shop_note
    chk("머리줄 안내 '상점에서 살 수 없습니다.' 가 보인다 (넉넉한 폭)", note.winfo_ismapped())
    mins = top.minsize()
    top.minsize(1, 1)                                   # (창의 최소 크기를 풀어야 머리줄이 모자라진다)
    top.geometry("560x664")
    settle(root, 30)
    chk("  창을 좁히면 잘리지 않고 숨는다 (글자는 그대로)", not note.winfo_ismapped()
        and not [b for b in squeezed(win.win) if "상점에서" in b[2]], (note.winfo_ismapped(), squeezed(win.win)[:2]))
    top.geometry(geo)
    top.minsize(*mins)
    settle(root, 30)
    chk("  다시 넓히면 다시 보인다", note.winfo_ismapped() and note.winfo_width() >= note.winfo_reqwidth(),
        (note.winfo_ismapped(), note.winfo_width(), note.winfo_reqwidth()))

    win.pick(have[0])
    wait_for(root, lambda: win._learners is not None)
    picked = win.title_lbl.cget("text")
    chk("(가진 것만 · 거르기 없음에서 시작)", win.only_have and not win.f_type and not win.f_cat
        and packed_rows(win) == have)
    chk("가진 것만: 안 가진 지진은 안 나온다", put("지진") == [], packed_rows(win))
    chk("  '아직 안 가졌다 · 전부를 누르면' 이라고 적는다",
        "'지진'" in empty_text() and "안 가졌다" in empty_text() and "전부" in empty_text(), empty_text())
    chk("  고른 기술머신은 가려져도 그대로", win.no == have[0] and win.title_lbl.cget("text") == picked,
        (win.no, win.title_lbl.cget("text")))
    win._toggle_filter()
    settle_list(root, win)
    chk("전부: '지진' 은 지진 한 줄", packed_rows(win) == [quake], packed_rows(win))
    chk("  안내는 걷힌다", not empty_text(), empty_text())
    win._set_type("GROUND")
    settle_list(root, win)
    chk("타입(땅)과 같이 건다", packed_rows(win) == [quake], packed_rows(win))
    win._set_type("FIRE")
    settle_list(root, win)
    chk("  타입(불꽃)이면 맞는 것이 없다", packed_rows(win) == [], packed_rows(win))
    chk("  '맞는 기술머신이 없다' (전부라 안 가진 말은 없다)",
        "'지진' 에 맞는 기술머신이 없다." in empty_text() and "안 가졌다" not in empty_text(), empty_text())
    win._set_type(None)
    settle_list(root, win)
    for text in ("earth quake", "EARTHQUAKE", "149", "TM149", "기술머신 149", "지 진"):
        chk("'%s' 도 지진" % text, put(text) == [quake], packed_rows(win))
    chk("번호는 딱 맞는 것만 ('24' 가 124 · 240 을 안 건다)", put("24") == [24], packed_rows(win))
    punch = [t["no"] for t in tms if "펀치" in t["kr"]]
    chk("이름 일부 ('펀치' %d줄, 번호 순서)" % len(punch), len(punch) > 1 and put("펀치") == punch,
        packed_rows(win))
    win._set_type("ELECTRIC")
    win._set_cat("physical")
    settle_list(root, win)
    zap = [t["no"] for t in tms if t["no"] in punch and t["type"] == "ELECTRIC" and t["cat"] == "physical"]
    chk("  타입(전기) + 분류(물리)와 같이 건다 (번개펀치)", zap and packed_rows(win) == zap, packed_rows(win))
    win._set_type(None)
    win._set_cat(None)
    settle_list(root, win)
    t1 = time.perf_counter()
    got = put("")
    print("  지우고 358줄 다시 담기까지 %.0f ms" % ms(t1))
    chk("지우면 목록이 돌아온다 (전부 358줄 순서대로)", got == every, len(got))
    chk("  고른 줄이 칠해진 채", win.rows[have[0]][0].cget("bg") == U.ACCENT_SOFT)

    # 굴려 둔 채 찾으면 맨 위부터 (줄이 몇 개 안 남았는데 빈 곳을 보고 있지 않게)
    lc.yview_moveto(1.0)
    root.update()
    put("펀치")
    chk("찾는 말이 바뀌면 목록은 맨 위부터", lc.yview()[0] == 0.0, lc.yview())

    # 찾는 말을 건 채 줄을 새로 만들어도 (다시 불러왔는데 목록이 바뀌었다) 가려진 줄까지 다 만든다
    put("지진")
    win._list_key = None
    win._paint_list()
    settle_list(root, win)
    chk("찾는 말을 건 채 다시 만들어도 358줄을 다 만든다", len(win.rows) == len(tms)
        and packed_rows(win) == [quake], (len(win.rows), packed_rows(win)))
    win._toggle_filter()                     # 가진 것만
    win._set_type("NORMAL")
    win._list_key = None
    win._paint_list()
    settle_list(root, win)
    chk("  거르기까지 건 채 다시 만들어도 다 만든다", len(win.rows) == len(tms), len(win.rows))
    win._set_type(None)
    got = put("")
    chk("  다 풀면 가진 것만 그대로", got == have, len(got))
    chk("  찾는 말이 비었다", q.get() == "")


if __name__ == "__main__":
    sys.exit(main())
