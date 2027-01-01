# -*- coding: utf-8 -*-
"""랜덤 배틀컵 기술 · 도구 고르는 창 (ui_cup_build) 검사. 가짜 서버(cup_fake)에 진짜 도감 · 도구 자료.

    bash deploy/ops/quiet_tk/run.sh client/test_cup_build.py
"""
import os
import sys
import tkinter as tk

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]

import cup_fake as F                                            # noqa: E402
from common import cup as CUP                                   # noqa: E402
from poketdesktop import item_icons, ui_box                     # noqa: E402
from poketdesktop import ui_common as U                         # noqa: E402
from poketdesktop import ui_cup as C                            # noqa: E402
from poketdesktop import ui_cup_build as B                      # noqa: E402

OK = FAIL = 0


def chk(name, ok, got=""):
    global OK, FAIL
    OK, FAIL = OK + bool(ok), FAIL + (not ok)
    print(("  o " if ok else "  X ") + name + ("" if ok else "   -> %r" % (got,)))


def labels(w):
    out, stack = [], [w]
    while stack:
        x = stack.pop()
        if isinstance(x, tk.Label) and x.cget("text"):
            out.append(str(x.cget("text")))
        stack.extend(reversed(x.winfo_children()))
    return out


def pure():
    print("=== 차례 · 찾기 ===")
    dex = F.real()["dex"]
    keys = F.pool("GARCHOMP")
    by = B.sort_moves(dex, keys, "type", ("DRAGON", "GROUND"))
    ty = [dex.move(k)["type"] for k in by]
    chk("타입순: 자기 타입이 먼저, 같은 타입은 한데", ty[0] == "DRAGON" and ty.index("GROUND") == ty.count("DRAGON")
        and sorted(by) == sorted(keys), ty[:8])
    pw = [dex.move(k).get("power") or 0 for k in B.sort_moves(dex, keys, "power")]
    chk("위력순", pw == sorted(pw, reverse=True), pw[:8])
    chk("이름 · 영어 · 설명으로 찾는다", B.find_moves(dex, keys, "지 진") == ["EARTHQUAKE"] and B.find_moves(dex, keys, "earthq") == ["EARTHQUAKE"]
        and "SWORDSDANCE" in B.find_moves(dex, ["SWORDSDANCE", "EARTHQUAKE"], "크게"), B.find_moves(dex, keys, "지 진"))
    chk("타입 · 분류를 같이 건다", all(dex.move(k)["type"] == "GROUND" and dex.move(k)["cat"] == "physical"
                              for k in B.find_moves(dex, keys, "", "GROUND", "physical")))
    t = B.spread_text("TIMID", {"hp": 6, "spa": 252, "spe": 252})
    chk("성격 · 노력치 글", t == "성격 겁쟁이 (스피드↑ 공격↓)   노력치 특공 252 · 스피드 252 · HP 6", t)
    its = [{"id": "A", "by": 2}, {"id": "B", "by": None}]
    chk("추천 도구는 동료가 안 지닌 것", B.recommended_item({"items": ["A", "B"]}, its, None) == "B"
        and B.recommended_item({"items": ["A"]}, its, "Z") == "Z")


def window(root):
    print("=== 창 ===")
    api = F.Api()
    app = F.make_app(root, api)
    app.dex = F.real()["dex"]
    app.cup = C.CupController(app)
    api.run(6)
    api.d["run"]["team"] = F.real_team()
    item_icons.prefetch = lambda *_a, **_k: 0
    p = C.CupPane(app)
    F.pump(root, lambda: p.data)
    chk("줄마다 단추", sorted(p.build_btns) == list(range(6)), p.build_btns)
    b = p.build_btns[2]
    b.command, go = None, b.command
    stack = [b.holder]
    while stack:
        x = stack.pop()
        x.event_generate("<Button-1>", x=2, y=2)
        stack.extend(x.winfo_children())
    chk("  단추를 눌러도 줄이 끌리지 않는다", p._drag is None, p._drag)
    b.command = go
    b.command()
    w = p.build_win
    F.pump(root, lambda: w.ready)
    root.update()
    chk("뮤: 고를 기술이 많아도 만드는 줄은 화면만큼", len(w.can) > 150 and len(w.list.entries) == len(w.can) and w.list.made < 40,
        (len(w.can), w.list.made))
    chk("바뀐 것이 없으면 저장을 못 누른다", not w.ok_btn.enabled)
    before = list(w.moves)
    w.pick_move(before[2])
    chk("이미 든 기술을 누르면 그 칸을 고른다", w.slot == 2 and w.moves == before)
    w.recommend()
    new = [k for k in w.can if k not in before and app.dex.move(k)["cat"] == "physical"][:4]
    for i, k in enumerate(new):
        w.choose_slot(i)
        w.pick_move(k)
    want = CUP.fit(app.dex, app.dex.get("MEW"), w.rec, new)
    chk("고른 칸에 들어가고 성격 · 노력치가 서버와 같은 계산으로", w.moves == new and w.spread.cget("text") == B.spread_text(want[1], want[0]),
        w.spread.cget("text"))
    chk("  칸에 이름이 보인다", all(app.dex.move_name(k) in labels(w.slots_box) for k in new), labels(w.slots_box))
    w.q.set("없는기술이름")
    root.update()
    chk("못 찾으면 그렇다고", not w.list.entries and w.empty.winfo_manager() == "place")
    w.set_mode("items")
    root.update()
    chk("도구로 바꾸면 찾는 말이 비고 '도구 없음' 이 맨 위", w.q.get() == "" and w.list.entries[0][1]["id"] is None and len(w.list.entries) > 80,
        len(w.list.entries))
    mate = next(it for it in w.items if it["by"] is not None)
    w.pick_item(mate)
    chk("동료의 도구를 고르면 알려 준다", w.holder_name(mate) in w.status.cget("text") and w.held == mate["id"], w.status.cget("text"))
    status = [k for k in w.can if app.dex.move(k)["cat"] == "status"][:4]
    good, w.moves = list(w.moves), status
    w.save()
    chk("변화 기술만으로는 저장이 안 되고 까닭이 보인다", "공격 기술" in w.status.cget("text") and not any(c[0] == "build" for c in api.calls))
    w.moves = good
    api.refuse = "상대를 찾는 중에는 바꿀 수 없습니다."
    w.save()
    F.pump(root, lambda: not w._busy)
    chk("서버가 거절하면 까닭을 보이고 창은 그대로", w.alive and api.refuse in w.status.cget("text") and w.moves == good, w.status.cget("text"))
    asked = []
    ui_box.confirm = lambda *a, **_k: asked.append(a[1]) or False
    w.ask_close()
    chk("바꾼 채 닫으면 묻는다", asked and w.alive)
    api.refuse = None
    w.save()
    F.pump(root, lambda: p.build_win is None)
    root.update()
    call = api.calls[-1]
    chk("저장하면 보내고 닫힌다", call == ("build", 2, good, mate["id"]) and not w.alive, call)
    F.pump(root, lambda: app.dex.move_name(good[0]) in " ".join(labels(p.body)), 2)
    chk("  탭에 새 기술이 보인다", app.dex.move_name(good[0]) in " ".join(labels(p.body)))
    held = [m["held"] for m in api.d["run"]["team"]]
    chk("  같은 도구가 둘이 되지 않는다", len(set(held)) == 6, held)

    print("=== 글자 · 화면 크기 ===")
    for size in ((1366, 728), (1920, 1040)):
        U.work_size = lambda _w, s=size: s
        U.work_rect = lambda _w, s=size: (0, 0) + s
        v = p.open_build(1)
        F.pump(root, lambda: v.ready)
        root.update()
        bottom = v.ok_btn.holder.winfo_y() + v.ok_btn.holder.master.winfo_y() + v.ok_btn.holder.winfo_height()
        right = v.ok_btn.holder.winfo_x() + v.ok_btn.holder.winfo_width() + v.ok_btn.holder.master.winfo_x()
        chk("%dx%d: 저장 단추가 안 잘리고 목록이 보인다" % size, bottom <= v.win.winfo_height() and right <= v.win.winfo_width()
            and v.list.canvas.winfo_height() >= 2 * U.h(46) and v.win.winfo_height() <= size[1],
            (bottom, v.win.winfo_height(), right, v.win.winfo_width(), v.list.canvas.winfo_height()))
        tools = sum(x.winfo_reqwidth() for x in v.tools.winfo_children()) + 60
        chk("  찾기 · 거르기 단추가 한 줄에 들어간다", tools <= v.tools.winfo_width(), (tools, v.tools.winfo_width()))
        v.close()
    chk("찾는 중에는 단추가 없다", (api.d.update(seek={"waited": 0, "max": 600}), p.reload(True),
                             F.pump(root, lambda: p.data.get("seek") and not p.build_btns))[2])
    p.close()


def main():
    pure()
    root = tk.Tk()
    U.init_fonts(root)
    U.apply_theme(root)
    window(root)
    root.destroy()
    print("\n통과 %d  실패 %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
