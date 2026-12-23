# -*- coding: utf-8 -*-
"""배틀 창의 기술 1~4 키 (12/21 게시판 - 관장전 기술을 키보드로) 와 메가진화 5 키 (12/22 게시판).
관장 · 레이드 · 균열 · 실시간 1:1 창이 같이 쓴다.

    install(창, 창.win)     창을 지을 때 한 번 - 1~5 (숫자판의 1~5 도) 를 건다
    shown(창, 기술들)       show_commands 가 기술 칸을 그릴 때 - 그 넷을 적어 둔다
    clear(창)               기술 칸이 아닌 화면(교체 · 기다림 · 결과)으로 넘어갈 때

키를 누르면 적어 둔 n 번째 기술이 쓸 수 있을 때(PP 가 있고 막히지 않았다) **칸을 누른 것과 같이** 창.use_move(열쇠).
창이 바쁘면(보낸 답을 기다린다) 아무 일도 없다 - 두 번 보내지 않는 것은 칸과 같다. 글을 적는 칸(Entry · Text)에서
누른 숫자는 건드리지 않는다. 테마는 그리기(_paint_moves)만 바꾸므로 테마와 상관없이 같다.

5 는 '메가진화' 단추(창.mega - ui_mega.MegaToggle)를 누른 것과 같다: 단추가 보일 때만 켜고, 다시 누르면 끈다.
글자(M)가 아니라 숫자인 까닭 - 한글 입력 상태에서는 글자 키가 'ㅡ' 로 가서 안 먹는다.
"""
import tkinter as tk

KEYS = 4
MEGA_KEY = 5
TYPING = ("Entry", "TEntry", "Text", "Spinbox", "TSpinbox", "TCombobox")


def install(owner, win):
    owner._key_moves = None
    for n in range(1, KEYS + 1):
        for seq in ("<KeyPress-%d>" % n, "<KeyPress-KP_%d>" % n):
            try:
                win.bind(seq, lambda e, i=n - 1: press(owner, i, e), add="+")
            except tk.TclError:                         # 숫자판 이름을 모르는 Tk
                pass
    for seq in ("<KeyPress-%d>" % MEGA_KEY, "<KeyPress-KP_%d>" % MEGA_KEY):
        try:
            win.bind(seq, lambda e: press_mega(owner, e), add="+")
        except tk.TclError:
            pass


def shown(owner, moves):
    owner._key_moves = [m for m in (moves or [])][:KEYS]


def clear(owner):
    owner._key_moves = None


def usable(m):
    return isinstance(m, dict) and bool(m.get("key")) and (m.get("pp") or 0) > 0 and not m.get("blocked")


def _typing(e):
    w = getattr(e, "widget", None)
    try:
        return w is not None and w.winfo_class() in TYPING
    except (tk.TclError, AttributeError):
        return False


def press(owner, i, e=None):
    """i 번째 (0 부터) 기술. 쓴 키면 "break"."""
    if e is not None and _typing(e):
        return None
    moves = getattr(owner, "_key_moves", None)
    if not moves or not 0 <= i < len(moves) or getattr(owner, "busy", False) or not getattr(owner, "alive", True):
        return None
    m = moves[i]
    if not usable(m):
        return None
    owner.use_move(m["key"])
    return "break"


def press_mega(owner, e=None):
    """메가진화를 켜고 끈다. 단추가 보일 때만 (메가진화할 수 있고 명령을 고르는 때). 쓴 키면 "break"."""
    if e is not None and _typing(e):
        return None
    mega = getattr(owner, "mega", None)
    if mega is None or not mega.shown or getattr(owner, "busy", False) or not getattr(owner, "alive", True):
        return None
    mega.toggle()
    return "break"
