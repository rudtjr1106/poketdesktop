# -*- coding: utf-8 -*-
"""글자 크기 '크게 · 아주 크게' 에서 글이 겹치거나 잘리지 않는지 (2.8.1, 게시판 문의).

    python client/test_big_font.py

**창을 진짜로 띄운다** (가짜 서버). 테마 (기본 + DP 계열 여섯) x 글자 크기 셋을 하나씩 따로 띄워, 윈도우와 같은
글자 배율(본문 10pt)로 본다. 보는 창은 둘:

  1. 여러 개 팔기 - 줄의 이름 · 개수 글이 옆 칸(별 · 단추)이나 아래 줄을 덮지 않는다. 아래의 합계 · 가진 돈이
     단추를 덮지 않는다 (돈이 많고, 판매 제외가 여럿이고, 많이 골라 단추가 넓어졌을 때도).
  2. 탐험 - '① 어디로' 와 안내, '② 얼마나' 와 시간 셋이 안 겹치고, 타입 꼬리표와 물건 수 글이 가운데 단 밖으로
     안 나간다. 허브가 기본 크기일 때와 가장 작을 때, 그리고 1366x768 화면에 맞춰 줄었을 때.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHILD = os.environ.get("POKET_BIGFONT_CHILD")
THEMES = ("default", "dp", "bw", "gs", "pt", "emerald", "swsh")
OK = FAIL = 0

if CHILD:
    os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-test-bigfont-")
    os.environ["POKET_SKIN"] = CHILD
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


# ---------------------------------------------------------------- 재는 도구
def text_boxes(cv):
    """캔버스에 보이는 글 [(글, (x1, y1, x2, y2), 꼬리표)]."""
    out = []
    for i in cv.find_all():
        if cv.type(i) == "text" and cv.itemcget(i, "state") != "hidden" and cv.itemcget(i, "text").strip():
            b = cv.bbox(i)
            if b:
                out.append((cv.itemcget(i, "text"), b, cv.gettags(i)))
    return out


def hits(a, b, slack=2):
    """두 상자가 겹친 만큼이 가로 · 세로 다 slack 을 넘나 (글꼴 상자의 여백은 봐 준다)."""
    return (min(a[2], b[2]) - max(a[0], b[0]) > slack) and (min(a[3], b[3]) - max(a[1], b[1]) > slack)


def overlaps(boxes):
    """서로 겹친 글 [(글, 글)]."""
    return [(s, t) for i, (s, a, _g) in enumerate(boxes) for t, b, _h in boxes[i + 1:] if hits(a, b)]


def outside(boxes, x1, x2):
    """[x1, x2] 밖으로 나간 글."""
    return [(t, b[0], b[2]) for t, b, _g in boxes if b[0] < x1 - 1 or b[2] > x2 + 1]


# ---------------------------------------------------------------- 여러 개 팔기
ITEMS = [{"id": i, "kr": k, "cat": c, "sell": p, "cost": p * 2} for i, k, c, p in (
    ("ROTOMCATALOG", "로토무카탈로그", "form", 15000), ("TERAESPER", "테라피스(에스퍼)", "held", 10000),
    ("TERAROCK", "테라피스(바위)", "held", 10000), ("TERAFAIRY", "테라피스(페어리)", "held", 10000),
    ("ORANBERRY", "오랭열매", "held", 40), ("POMEGBERRY", "유석열매", "ev", 40), ("GREATBALL", "슈퍼볼", "ball", 300),
    ("PROTEIN", "타우린", "ev", 5000), ("BOTTLECAP", "은색병뚜껑", "iv", 10000), ("STARDUST", "별가루", "misc", 1500),
    ("WEAKNESSPOLICY", "약점보험", "held", 2000), ("LEAFSTONE", "리프의돌", "stone", 1500))]
BAG = dict((it["id"], 1 + 137 * (k % 3)) for k, it in enumerate(ITEMS))


def sell_window(root, host, tag):
    from poketdesktop import ui_common as U, ui_sell
    d = ui_sell.SellMany(host, root, ITEMS, BAG, money=12345678, keep={"ROTOMCATALOG", "TERAESPER", "TERAROCK"})
    for _ in range(4):
        root.update()
    for when in ("처음", "많이 고른 뒤"):
        if when != "처음":
            d._all()
            for _ in range(4):
                root.update()
        if CHILD == "default":
            from test_learn_dialog import squeezed
            bad = [w for w in squeezed(d.win) if w[0] == "가로"]
            chk("%s 팔기 · %s: 가로로 눌린 글이 없다" % (tag, when), not bad, bad[:4])
            f = d.rows["TERAESPER"][0]
            kids = [w for w in f.winfo_children() if w.winfo_ismapped()]
            out = [w for w in kids if w.winfo_x() < 0 or w.winfo_x() + w.winfo_width() > f.winfo_width()]
            chk("%s 팔기 · %s: 줄의 칸이 다 보인다" % (tag, when), len(kids) == len(f.winfo_children()) and not out,
                (len(kids), len(f.winfo_children()), out))
            continue
        row = text_boxes(d.vl.cv)
        chk("%s 팔기 · %s: 줄의 글이 안 겹친다" % (tag, when), not overlaps(row), overlaps(row)[:4])
        head = text_boxes(d.head)
        chk("%s 팔기 · %s: 위쪽 글이 안 겹친다" % (tag, when), not overlaps(head), overlaps(head)[:4])
        foot = text_boxes(d.foot)
        chk("%s 팔기 · %s: 아래 글이 안 겹친다" % (tag, when), not overlaps(foot), overlaps(foot)[:4])
        tot = [b for _t, b, g in foot if "tot" in g]
        left = min(b.box[0] for b in (d.ok_btn, d.cancel_btn)) if hasattr(d.ok_btn, "box") else None
        chk("%s 팔기 · %s: 합계 · 가진 돈이 단추를 안 덮고 다 보인다" % (tag, when),
            tot and max(b[2] for b in tot) <= (left if left is not None else d.foot.winfo_width())
            and max(b[3] for b in tot) <= d.foot.winfo_height() + 1, (tot, left, d.foot.winfo_height()))
        names = [t for t, _b, _g in row if t.startswith("테라피스(")]
        chk("%s 팔기 · %s: 도구 이름이 '…' 로 안 잘린다" % (tag, when), names and not [t for t in names if "…" in t], names)
    snap(d.win, "sell")
    d._cancel()
    root.update()


# ---------------------------------------------------------------- 탐험
def expedition_window(root, host, tag):
    import test_expedition_ui as TE
    from poketdesktop import ui_common as U, ui_expedition as E, ui_hub
    app, api = TE_app(TE, root)
    sizes = [("기본", ui_hub.W, ui_hub.H), ("가장 작게", ui_hub.MIN_W, ui_hub.MIN_H)]
    r = U.text_ratio()
    sizes = [(n, int(w * r), int(h * r)) for n, w, h in sizes] + [("1366x768 화면", min(1350, int(ui_hub.W * r)),
                                                                min(700, int(ui_hub.H * r))),
                                                               ("1280x720 화면", min(1264, int(ui_hub.W * r)),
                                                                min(652, int(ui_hub.H * r)))]
    for k in range(3):
        m = api.mons[8 + k]
        api.out.append({"id": 50 + k, "pid": m["id"], "place": "ruins", "hours": 2, "grade": "good", "score": 3,
                        "ends": 6840, "took": 7200})
    frame = tk.Frame(host)
    frame.place(x=0, y=0)
    w = E.ExpeditionWindow(app, frame)
    w.win.pack(fill="both", expand=True)
    frame.pack_propagate(False)
    for name, ww, hh in sizes:
        hh -= U.h(44)                                       # 허브의 머리 · 탭 줄
        host.geometry("%dx%d" % (ww, hh))
        frame.place_configure(width=ww, height=hh)
        for _ in range(8):
            root.update()
            TE.time.sleep(0.02)
        what = "%s 탐험 · %s (%dx%d)" % (tag, name, ww, hh)
        cv = w.cv
        for pid in ("forest", "mine") if name == "기본" else ("forest",):
            if w.place != pid and pid in [p["id"] for p in E.X.places()]:
                w.set_place(pid)
                root.update()
            box = text_boxes(cv)
            chk("%s · %s: 글이 안 겹친다" % (what, pid), not overlaps(box), overlaps(box)[:5])
            x1, x2 = mid_range(w, E)
            mid = [b for b in box if x1 <= (b[1][0] + b[1][2]) // 2 < x2]
            chk("%s · %s: 가운데 글이 단 안에 있다" % (what, pid), mid and not outside(mid, x1, x2), outside(mid, x1, x2)[:5])
            chips = [cv.bbox(i) for i in cv.find_withtag("place")]
            chk("%s · %s: 타입 꼬리표가 줄 밖으로 안 나간다" % (what, pid), max(b[2] for b in chips) <= x2, (chips[-1], x2))
            low = max(b[1][3] for b in mid)
            chk("%s · %s: '② 얼마나' 와 물건 수가 아래로 안 잘린다" % (what, pid), low <= cv.winfo_height(),
                (low, cv.winfo_height()))
        snap(w.win, "exp-%d" % ww)
    w.close()


def mid_range(w, E):
    lw, mw = w._widths(w.cv.winfo_width())
    return lw, lw + mw


def TE_app(TE, root):
    with open(os.path.join(TE.DATA, "pokedex.json"), encoding="utf-8") as f:
        dex = TE.P.Pokedex(TE.json.load(f))
    api = TE.FakeApi(dex)
    return TE.FakeApp(root, api, dex), api


def snap(win, name):
    """POKET_BIGFONT_SNAP=폴더 면 캔버스를 그림으로 남긴다 (사람이 볼 때만)."""
    d = os.environ.get("POKET_BIGFONT_SNAP")
    if d:
        import canvas_snap
        canvas_snap.save(win, os.path.join(d, "%s-%s-%s.png" % (CHILD, os.environ.get("POKET_TEXT_SIZE"), name)))


def like_windows(U):
    """윈도우처럼 글자만 1.33배로 (1pt = 1.33px). 맥의 Tk 는 1pt 를 1px 로 그리고 tk scaling 도 안 따라서, 본문을
    10pt 로 낮추기만 하면 (run_as_windows) 글이 윈도우보다 좁게 나와 겹침을 놓친다. 칸의 크기(U.h)는 그대로 둔다."""
    k, was = 96 / 72.0, U.pt
    U.pt = lambda n: int(round(was(n) * k))
    for name in [n for n in dir(U) if n.startswith("FONT")]:
        f = getattr(U, name)
        if isinstance(f, tuple) and len(f) > 1 and isinstance(f[1], int):
            setattr(U, name, (f[0], int(round(f[1] * k))) + tuple(f[2:]))


def child():
    from poketdesktop import platform_os as PLAT, skins, ui_common as U
    U.BASE_PT = U.text_pt(U.TEXT_SIZE, 10)                  # 윈도우와 같은 배율 (run_as_windows 와 같다)
    PLAT.before_tk()
    skins.register_fonts()
    root = tk.Tk()
    errs = []
    root.report_callback_exception = lambda e, v, tb: errs.append(repr(v))
    U.init_fonts(root)
    if sys.platform != "win32":
        like_windows(U)
    U.apply_theme(root)
    host = tk.Toplevel(root)
    host.geometry("300x200+20+20")
    root.update()
    tag = "%s · %s" % (CHILD, U.TEXT_SIZES[U.TEXT_SIZE][0])
    sell_window(root, host, tag)
    if CHILD != "default":                                  # 기본 테마의 탐험은 test_expedition_ui 가 본다
        expedition_window(root, host, tag)
    chk("%s: 도는 동안 오류가 없다" % tag, not errs, errs[:3])
    root.destroy()


def main():
    global OK, FAIL
    from concurrent.futures import ThreadPoolExecutor
    jobs = [(k, z) for k in THEMES for z in ("0", "1", "2")]

    def run(job):
        env = dict(os.environ, POKET_BIGFONT_CHILD=job[0], POKET_TEXT_SIZE=job[1])
        env.pop("POKET_HOME", None)
        return job, subprocess.run([sys.executable, os.path.abspath(__file__)], env=env, capture_output=True, text=True)

    with ThreadPoolExecutor(3) as ex:
        for job, out in ex.map(run, jobs):
            for line in out.stdout.splitlines():
                if line.startswith("  "):
                    print(line)
                    OK += line.startswith("  OK")
                    FAIL += line.startswith("  FAIL")
            if out.returncode not in (0, 1) or "합계" not in out.stdout:
                FAIL += 1
                print("  FAIL %s · 글자 %s 검사가 끝나지 않았다\n%s" % (job + (out.stderr[-1500:],)))


if __name__ == "__main__":
    if CHILD:
        import tkinter as tk
        child()
    else:
        main()
    print("합계 OK %d / FAIL %d" % (OK, FAIL))
    sys.exit(1 if FAIL else 0)
