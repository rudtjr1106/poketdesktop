# -*- coding: utf-8 -*-
"""윈도우 트레이: 우클릭 메뉴 뒤 바탕화면 클릭이 안 먹는 문제 (게시판 #1130) - 고친 Icon 을 가짜 pystray 로 검사.

    python client/test_tray_win.py

윈도우 실기 없이 본다. 진짜 pystray 윈도우 판의 모양(_message_handlers · _on_notify · _hwnd)을 흉내 낸
가짜 Icon 과, DefWindowProc · PostMessage 를 적어 두는 가짜 win32 로:
  1. 활성화 메시지(WM_NCACTIVATE · WM_ACTIVATE · WM_ACTIVATEAPP)는 DefWindowProc 에 넘긴다 (0 을 돌려주지 않는다)
  2. 우클릭 메뉴가 끝나면 두 창에 WM_NULL 을 보낸다. 왼쪽 클릭에는 안 보낸다
  3. 원래 처리(_on_notify)는 그대로 부른다. 메뉴 동작이 예외를 내도 WM_NULL 은 보낸다
  4. 모양이 다른 Icon 이면 고치지 않고 그대로 쓴다
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from poketdesktop import tray as T             # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


class FakeW32(object):
    WM_RBUTTONUP = 0x0205
    WM_LBUTTONUP = 0x0202

    def __init__(self):
        self.calls = []

    def DefWindowProc(self, hwnd, msg, w, l):
        self.calls.append(("def", hwnd, msg, w, l))
        return 1

    def PostMessage(self, hwnd, msg, w, l):
        self.calls.append(("post", hwnd, msg, w, l))
        return 1


class FakeIcon(object):
    """pystray._win32.Icon 의 모양만."""

    def __init__(self, *a, **k):
        self._hwnd = None
        self._menu_hwnd = None
        self.notified = []
        self.boom = False
        self._message_handlers = {0x400 + 11: self._on_notify}

    def _on_notify(self, wparam, lparam):
        self.notified.append(lparam)
        if self.boom:
            raise RuntimeError("메뉴 동작이 터졌다")


def main():
    w = FakeW32()
    cls = T.fix_icon_class(FakeIcon, w)
    chk("고친 하위 클래스가 나온다", cls is not FakeIcon and issubclass(cls, FakeIcon), cls)
    ic = cls("poketdesktop", None, "t", None)
    for m in (T.WM_NCACTIVATE, T.WM_ACTIVATE, T.WM_ACTIVATEAPP):
        chk("활성화 메시지 0x%04X 를 받는 곳이 있다" % m, m in ic._message_handlers)
    chk("원래 처리는 그대로 둔다", ic._message_handlers.get(0x400 + 11) is not None)

    chk("창이 생기기 전에는 0 (DefWindowProc 를 안 부른다)",
        ic._message_handlers[T.WM_NCACTIVATE](0, 0) == 0 and not w.calls, w.calls)
    ic._hwnd, ic._menu_hwnd = 101, 202
    got = ic._message_handlers[T.WM_NCACTIVATE](0, 0)
    chk("WM_NCACTIVATE(FALSE) 는 DefWindowProc 의 답 (비활성화를 거절하지 않는다)",
        got == 1 and w.calls == [("def", 101, T.WM_NCACTIVATE, 0, 0)], (got, w.calls))

    w.calls[:] = []
    ic._message_handlers[0x400 + 11](0, w.WM_RBUTTONUP)
    posts = [c for c in w.calls if c[0] == "post"]
    chk("우클릭 메뉴 뒤 두 창에 WM_NULL", posts == [("post", 101, T.WM_NULL, 0, 0), ("post", 202, T.WM_NULL, 0, 0)],
        posts)
    chk("  원래 _on_notify 도 불렀다", ic.notified == [w.WM_RBUTTONUP], ic.notified)

    w.calls[:] = []
    ic._message_handlers[0x400 + 11](0, w.WM_LBUTTONUP)
    chk("왼쪽 클릭에는 안 보낸다", not w.calls, w.calls)

    w.calls[:] = []
    ic.boom = True
    try:
        ic._message_handlers[0x400 + 11](0, w.WM_RBUTTONUP)
        raised = False
    except RuntimeError:
        raised = True
    chk("메뉴 동작이 터져도 WM_NULL 은 보낸다 (예외는 그대로 올린다)",
        raised and len([c for c in w.calls if c[0] == "post"]) == 2, (raised, w.calls))

    class Odd(object):
        pass
    chk("모양이 다른 Icon 은 그대로", T.fix_icon_class(Odd, w) is Odd)
    chk("win32 가 모자라면 그대로", T.fix_icon_class(FakeIcon, object()) is FakeIcon)

    print("\n합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
