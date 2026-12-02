# -*- coding: utf-8 -*-
"""게시판 — 공지와 자유 글, 댓글과 답글 (1.8.0).

화면은 셋이고 한 칸(self.body)에서 갈아 끼운다.

  · **목록** — [전체 | 공지 | 자유 | Q&A | 패치노트]. '전체' 는 최근 공지 셋이
    맨 위에 붙는다. 아래 줄의 찾기 칸에 말을 넣으면 제목·내용·쓴 사람으로
    찾는다 (1.9.0).
  · **글** — 내용과 댓글. 댓글마다 '답글' 을 누르면 아래 입력칸이 그 댓글에
    다는 답글이 된다. 답글은 한 단계까지만 들여 쓴다.
  · **쓰기** — 제목과 내용. 공지는 운영자에게만 고르는 칸이 보인다.

## 누가 썼는지

글·댓글마다 이름을 적는다. 명패를 단 사람은 그 색으로, 칭호가 있으면 옆에
작게, 운영자는 '운영자' 표시를 붙인다. 표시는 **서버가 정한다** - 비슷한
이름으로 운영자를 흉내 내도 표시는 안 붙는다.

## 넘치면 굴린다

목록, 글과 댓글, 쓰는 칸 모두 길어지면 굴려서 본다. 댓글 입력칸과 단추
줄은 굴러가는 칸 밖(아래)에 붙여서, 댓글이 아무리 많아도 늘 보인다.

## 좋아요 (1.9.0)

글마다 엄지척 하나. 목록에는 댓글 수 옆에 수가 보이고, 글 안에서는 단추를
눌러 켜고 끈다. 누른 뒤에는 글을 다시 그리지 않고 단추만 고친다 - 읽던
자리가 맨 위로 튀지 않게.

## 패치노트 (1.9.0)

새 버전이 나오면 서버가 글을 올린다. 사람은 못 쓰고, 댓글과 좋아요는 된다.
업데이트한 뒤 뜨던 '새로운 기능' 창 대신 이 칸을 본다.

## 이미지 (버전 2)

글쓰기 아래 줄의 [사진 붙이기] 로 고르거나 내용 칸에 붙여 넣으면(Ctrl+V · Cmd+V, 캡처한 화면) 바로 올리고
작은 그림으로 보여 준다 - x 로 뺀다. 글에는 칸 폭에 맞춰 차례대로 놓고, 누르면 크게 본다 (움직이는 GIF 는
거기서 움직인다). 장수 · 크기는 서버가 정해 limits 로 알려 준다. 그리기는 board_images 가 한다.

## 판정은 서버가 한다

글자 수, 공지 권한, 도배(글 30초·댓글 5초), 지울 수 있는지 - 전부 서버가
본다. 여기서는 서버가 준 canNotice / canDelete / canEdit 대로 단추를 보이고,
거절당하면 그 말을 아래 줄에 그대로 적는다.
"""
import re
import tkinter as tk
from tkinter import ttk

from common.korean import ago, natural

from . import board_images as BI
from . import platform_os as PLAT
from . import skins
from . import ui_common as U
from .ui_common import run_async

W, H = 760, 660
ROW_BG = "#161b28"
PIN_BG = "#231d10"            # 공지 줄
REPLY_BG = "#10141e"
# 공략 (시즌 7, 게시판 #1053): 처음 하는 사람을 위한 공략 · 팁. 누구나 쓰고 '전체' 에도 흐른다 (서버 board.FLOW)
# 저장 (2026-12-02, 게시판 #1099): 글의 종류가 아니라 **내가 저장한 글** - 글을 열어 '저장' 을 누르면 여기에 모인다 (서버
# board.SAVED, 저장한 차례대로)
KINDS = [("all", "전체"), ("notice", "공지"), ("free", "자유"), ("qna", "Q&A"), ("guide", "공략"),
         ("ask", "문의/건의"), ("patch", "패치노트"), ("saved", "저장")]
KIND_COLOR = {"notice": U.ACCENT, "free": U.INFO, "qna": U.GOOD, "guide": "#3cc0b4", "patch": U.PINK, "ask": "#b48cff"}
# 문의/건의 (2.1.0): 운영진과 쓴 사람만 본다 (서버가 가린다 - 화면은 알려만 준다)
ASK_NOTE = "문의 · 건의는 운영진과 쓴 사람만 볼 수 있습니다."
ASK_NOTE_ADMIN = "문의 · 건의: 운영진이라 모든 사람의 글이 보입니다."
# 운영자만 올리는 글. 본문의 주소를 누르면 바로 열린다.
TRUSTED_KINDS = ("notice", "patch")
# 본문의 주소를 누를 수 있는 글 (2026-12-02, 게시판 #1104 - 공략 글에 영상 · 블로그 주소를 나누고 싶다). 공략은 누구나
# 쓰므로 누르면 **주소를 보여 주고 한 번 묻는다** (follow_link) - 비슷하게 꾸민 낚시 주소를 모르고 열지 않게. 자유 · Q&A ·
# 댓글은 예전처럼 그냥 글자다. 주소를 오른쪽 클릭하면 주소를 복사한다 (어느 글이든 주소가 링크로 보이는 곳이면).
LINK_KINDS = TRUSTED_KINDS + ("guide",)
LINK_ASK = ("다른 사람이 쓴 글에 있는 주소입니다. 아래 주소가 맞는지 확인한 뒤 여세요.\n\n%s\n\n"
            "(주소를 오른쪽 클릭하면 복사됩니다.)")
SAVE_ON = U.ACCENT            # 저장한 글 (#1099)
LIKE_ON = U.ACCENT            # 내가 누른 좋아요
# 글을 쓸 때 고르는 종류. 공지는 운영자에게만 보인다. 2.1.0 부터 **미리 골라 두지 않는다** - 자유 칸에
# 문의 · 건의가 쌓여서 (사용자 결정) 쓰는 사람이 꼭 하나를 고르게 한다.
WRITE_KINDS = [("free", "자유"), ("qna", "Q&A"), ("guide", "공략"), ("ask", "문의/건의")]
LIMITS = {"title": 40, "body": 2000, "comment": 300}


def _err(e):
    return getattr(e, "message", None) or str(e)


# ---------------------------------------------------------------- 공지의 링크
LINK = "#6fb7ff"
LINK_HOVER = "#a8d4ff"
# 주소에 쓸 수 있는 글자만 잇는다. 한글이 바로 붙어 있어도 ("…/releases에서")
# 주소가 거기서 끝난다.
_URL = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")
_URL_TAIL = ".,;:!?)]'"


def split_links(text):
    """글을 [("text", ..), ("link", 주소), ..] 로 가른다. 주소는 한 줄을 통째로 차지한다."""
    text = text or ""
    out, pos = [], 0
    for m in _URL.finditer(text):
        url = m.group(0).rstrip(_URL_TAIL)
        if len(url) <= len("https://"):
            continue
        before = text[pos:m.start()]
        if before.strip():
            out.append(("text", before.strip("\n")))
        out.append(("link", url))
        pos = m.start() + len(url)
    rest = text[pos:]
    if rest.strip() or not out:
        out.append(("text", rest.strip("\n") if out else rest))
    return out


def follow_link(parent, url, kind):
    """본문의 주소를 눌렀다 (#1104). 공지 · 패치노트(운영자 글)는 바로 열고, 공략처럼 누구나 쓰는 글은 주소를 보여 주고
    묻는다. 열었으면 True."""
    if kind not in TRUSTED_KINDS:
        from .ui_box import confirm
        if not confirm(parent, "링크 열기", LINK_ASK % url, danger=False, ok_text="열기"):
            return False
    return open_url(url)


def copy_link(widget, url):
    """주소를 클립보드에 (#1104 - 오른쪽 클릭). 복사했으면 True."""
    try:
        widget.clipboard_clear()
        widget.clipboard_append(url)
        return True
    except tk.TclError:
        return False


def open_url(url):
    """기본 브라우저로 연다. http·https 만."""
    if not (url or "").lower().startswith(("http://", "https://")):
        return False
    import webbrowser
    try:
        return bool(webbrowser.open(url))
    except Exception:                                       # noqa: BLE001
        return False


@skins.skinnable
class BoardWindow(object):

    def __init__(self, app, parent=None):
        self.app = app
        self.root = app.root
        self.alive = True
        self.kind = "all"
        self.page = 1
        self.q = ""               # 찾는 말 (비어 있으면 평소 목록)
        self.data = None          # 마지막으로 받은 목록
        self.post = None          # 열어 본 글 (댓글 포함)
        self.view = None          # list / post / write
        self.reply_to = None      # 답글을 달 댓글
        self.edit_id = None       # 고치는 중인 글 번호
        self.can_notice = False
        self.limits = dict(LIMITS)
        self._gen = 0             # 화면을 바꿀 때마다 오른다. 늦게 온 답은 버린다
        self.cv = None
        self.fit = None

        self.win = U.panel(parent, self.root, "포스크탑 — 게시판",
                           W, H, 560, 480, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)
        if not U.is_embedded(self.win):
            U.install_wheel(self.win)

        self._header()
        self.status = U.status_line(self.win, "")
        self.status.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        self.body = tk.Frame(self.win, bg=U.BG)
        self.body.pack(fill="both", expand=True)
        self.show_list()

    # ---------------- 머리 ----------------
    def _header(self):
        h = tk.Frame(self.win, bg=U.BG2, height=U.h(62))
        h.pack(fill="x")
        h.pack_propagate(False)
        inner = tk.Frame(h, bg=U.BG2)
        inner.pack(fill="both", expand=True, padx=16)
        # 게시판 그림 — 종이 한 장
        cv = tk.Canvas(inner, width=28, height=28, bg=U.BG2,
                       highlightthickness=0, bd=0)
        cv.pack(side="left")
        cv.create_rectangle(4, 3, 24, 25, fill="#f4f6fb", outline=U.INK, width=2)
        for y in (9, 14, 19):
            cv.create_line(8, y, 20, y, fill=U.INK, width=2)
        tk.Label(inner, text="게시판", bg=U.BG2, fg=U.FG,
                 font=(U.FAMILY_BLACK, U.pt(15))).pack(side="left", padx=(12, 12))
        self.count = tk.Label(inner, text="", bg=U.BG2, fg=U.FG_FAINT,
                              font=U.FONT_S)
        self.count.pack(side="left")
        self.write_btn = U.PushButton(inner, "글쓰기", self.show_write, height=32,
                                      font=U.FONT_B)
        self.write_btn.pack(side="right")
        U.ghost_button(inner, "새로고침", self.refresh,
                       height=32).pack(side="right", padx=(0, 8))
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

    def say(self, text, color=U.GOOD):
        if self.alive:
            U.set_status(self.status, natural(text or ""), color)

    # ---------------- 화면 갈아 끼우기 ----------------
    def _clear(self, view):
        self._gen += 1
        self.view = view
        self.cv = None
        self.fit = None
        for w in self.body.winfo_children():
            w.destroy()
        return self._gen

    def _scroll_area(self, parent, bg=U.BG):
        """굴러가는 칸 하나. 안쪽 틀을 돌려준다."""
        holder = tk.Frame(parent, bg=bg)
        holder.pack(fill="both", expand=True)
        cv = tk.Canvas(holder, bg=bg, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(cv, bg=bg)
        wid = cv.create_window((0, 0), window=inner, anchor="nw")
        self.fit = U.scroll_fitter(cv, inner, wid)
        U.scrollable(cv, 60)
        self.cv = cv
        return inner

    def refresh(self):
        if self.view == "post" and self.post:
            return self.open_post(self.post["id"])
        if self.view == "write":
            return
        self.load_list()

    # ---------------- 누가 썼는지 ----------------
    def _author(self, parent, item, bg, time=True):
        f = tk.Frame(parent, bg=bg)
        tk.Label(f, text=item.get("author") or "?", bg=bg,
                 fg=item.get("authorColor") or U.FG, font=U.FONT_B).pack(side="left")
        if item.get("authorAdmin"):
            U.chip(f, "운영자", U.ACCENT, font=U.FONT_XS, padx=5).pack(
                side="left", padx=(6, 0))
        if item.get("authorTitle"):
            tk.Label(f, text=item["authorTitle"], bg=bg, fg=U.ACCENT_TEXT,
                     font=U.FONT_XS).pack(side="left", padx=(6, 0))
        if time:
            bits = [ago(item.get("agoSec"))]
            if item.get("edited"):
                bits.append("고침")
            tk.Label(f, text="  ·  ".join(b for b in bits if b), bg=bg,
                     fg=U.FG_FAINT, font=U.FONT_XS).pack(side="left", padx=(8, 0))
        return f

    # ================================================================ 목록
    def show_list(self):
        gen = self._clear("list")
        self.post = None
        self.reply_to = None
        self.edit_id = None
        self.write_btn.configure(state="normal")
        self._build_list()
        if self.data and self.data.get("kind") == self.kind \
                and self.data.get("page") == self.page \
                and (self.data.get("q") or "") == self.q:
            self._fill_list(self.data)          # 보던 것을 먼저 그리고 새로 받는다
        else:
            self._list_loading()
        self.load_list(gen)

    def _build_list(self):
        """목록 화면의 틀 (테마마다 그리는 곳): 종류 탭 · 쪽 넘기기 · 찾기 줄 · 굴러가는 칸."""
        bar = tk.Frame(self.body, bg=U.BG)
        bar.pack(fill="x", padx=16, pady=(12, 8))
        self.seg = U.Segmented(bar, KINDS, self.kind, self.pick_kind)
        self.seg.pack(side="left")
        nav = tk.Frame(bar, bg=U.BG)
        nav.pack(side="right")
        self.prev_btn = U.ghost_button(nav, "◀", lambda: self.turn(-1), height=28)
        self.prev_btn.pack(side="left")
        self.page_lbl = tk.Label(nav, text="", bg=U.BG, fg=U.FG_DIM, font=U.FONT_S)
        self.page_lbl.pack(side="left", padx=10)
        self.next_btn = U.ghost_button(nav, "▶", lambda: self.turn(1), height=28)
        self.next_btn.pack(side="left")
        self._search_row()
        wrap = tk.Frame(self.body, bg=U.BG)
        wrap.pack(fill="both", expand=True, padx=16)
        self.list = self._scroll_area(wrap)

    def _list_loading(self):
        tk.Label(self.list, text="불러오는 중...", bg=U.BG, fg=U.FG_FAINT,
                 font=U.FONT_S).pack(pady=30)

    # ---------------- 찾기 ----------------
    def _search_row(self):
        row = tk.Frame(self.body, bg=U.BG)
        row.pack(fill="x", padx=16, pady=(0, 8))
        self.q_var = tk.StringVar(value=self.q)
        self.find_btn = U.ghost_button(row, "찾기", self.search, height=30)
        self.find_btn.pack(side="right")
        self.clear_btn = U.ghost_button(row, "전체 보기", self.clear_search, height=30)
        box = U.entry(row, self.q_var)
        box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.q_box = box
        self.q_entry = box.entry
        self.q_entry.bind("<Return>", lambda _e: (self.search(), "break")[1])
        self.q_entry.bind("<Escape>", lambda _e: (self.clear_search(), "break")[1])
        self.q_hint = tk.Label(self.q_entry, text="제목·내용·쓴 사람으로 찾기", bg=U.INK,
                               fg=U.FG_FAINT, font=U.FONT_S, cursor="xterm")
        self.q_hint.bind("<Button-1>", lambda _e: self.q_entry.focus_set())
        self.q_var.trace_add("write", lambda *_a: self._paint_search())
        self.q_entry.bind("<FocusIn>", lambda _e: self._paint_search(), add="+")
        self.q_entry.bind("<FocusOut>", lambda _e: self._paint_search(), add="+")
        self._paint_search()

    def _paint_search(self):
        """빈 칸에는 안내 글을, 찾는 중에는 '전체 보기' 단추를 보인다."""
        try:
            typing = bool(self.q_var.get()) or self.q_entry.focus_get() is self.q_entry
            if typing:
                self.q_hint.place_forget()
            else:
                self.q_hint.place(x=0, rely=0.5, anchor="w")
            if self.q:
                # 찾기 단추 왼쪽, 입력칸 오른쪽에 끼운다
                self.clear_btn.pack(side="right", padx=(0, 8), before=self.q_box)
            else:
                self.clear_btn.pack_forget()
        except (tk.TclError, KeyError):
            pass

    def search(self):
        q = " ".join(self.q_var.get().split())[:int(self.limits.get("search", 30))]
        if q == self.q:
            return self.load_list() if q else None
        self.q = q
        self.page = 1
        self._paint_search()
        self.load_list()

    def clear_search(self):
        self.q_var.set("")
        if self.q:
            self.q = ""
            self.page = 1
            self._paint_search()
            self.load_list()

    def pick_kind(self, kind):
        self.kind = kind
        self.page = 1
        self.seg.set(kind)
        self.load_list()

    def show_kind(self, kind):
        """밖에서 그 칸을 열어 달라고 할 때 (트레이의 '패치노트 보기')."""
        if kind not in [k for k, _l in KINDS]:
            return
        self.kind, self.page, self.q = kind, 1, ""
        self.show_list()

    def turn(self, delta):
        pages = (self.data or {}).get("pages") or 1
        page = max(1, min(pages, self.page + delta))
        if page != self.page:
            self.page = page
            self.load_list()

    def load_list(self, gen=None):
        gen = self._gen if gen is None else gen
        kind, page, q = self.kind, self.page, self.q
        api = self.app.api

        def done(r, err):
            if not self.alive or gen != self._gen or self.view != "list":
                return
            if err:
                return self.say(_err(err), U.DANGER)
            if (kind, page, q) != (self.kind, self.page, self.q):
                return                       # 그사이 다른 것을 골랐다
            self.data = r or {}
            self.data["q"] = q
            self.page = self.data.get("page") or page
            self._fill_list(self.data)
        run_async(self.root, (lambda: api.board(kind, page, q)) if q
                  else (lambda: api.board(kind, page)), done)

    def _fill_list(self, d):
        self.can_notice = bool(d.get("canNotice"))
        self.limits.update(d.get("limits") or {})
        pinned, posts = d.get("pinned") or [], d.get("posts") or []
        q = d.get("q") or ""
        empty = None
        if not pinned and not posts:
            empty = natural(("'%s' 이(가) 들어간 글이 없습니다." % q) if q else (
                "아직 패치노트가 없습니다." if d.get("kind") == "patch"
                else "저장한 글이 없습니다. 글을 열어 '저장' 을 누르면 여기에 모입니다." if d.get("kind") == "saved"
                else "아직 문의 · 건의가 없습니다." if d.get("kind") == "ask" and self.can_notice
                else "아직 쓴 문의 · 건의가 없습니다. 운영진과 나만 볼 수 있습니다." if d.get("kind") == "ask"
                else "아직 글이 없습니다. 첫 글을 써 보세요."))
        pages = d.get("pages") or 1
        self._paint_list(pinned, posts, empty, "%d / %d" % (d.get("page") or 1, pages),
                         self.page > 1, self.page < pages,
                         ("찾은 글 %d개" if q else "글 %d개") % (d.get("total") or 0))
        self.say("")
        if d.get("kind") == "ask":
            self.say(ASK_NOTE_ADMIN if self.can_notice else ASK_NOTE, U.FG_DIM)
        # 공지를 봤다 - 탭과 트레이의 '새 공지' 표시를 끈다
        seen = [p["id"] for p in pinned] + [p["id"] for p in posts
                                             if p.get("kind") == "notice"]
        mark = getattr(self.app, "mark_notice_seen", None)
        if seen and mark:
            try:
                mark(max(seen))
            except Exception:                               # noqa: BLE001
                pass
        # 패치노트 칸을 열어 봤다 - 새 패치노트 표시도 끈다
        patches = [p["id"] for p in posts if p.get("kind") == "patch"]
        mark = getattr(self.app, "mark_patch_seen", None)
        if patches and mark and d.get("kind") == "patch":
            try:
                mark(max(patches))
            except Exception:                               # noqa: BLE001
                pass

    def _paint_list(self, pinned, posts, empty, page_text, can_prev, can_next, count):
        """목록 (테마마다 그리는 곳). empty = 비었을 때의 말 (글이 있으면 None)."""
        for w in self.list.winfo_children():
            w.destroy()
        for p in pinned:
            self._row(p, pinned=True)
        for p in posts:
            self._row(p)
        if empty:
            tk.Label(self.list, text=empty,
                     bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S).pack(pady=40)
        self.page_lbl.configure(text=page_text)
        self.prev_btn.configure(state="normal" if can_prev else "disabled")
        self.next_btn.configure(state="normal" if can_next else "disabled")
        self.count.configure(text=count)
        try:
            self.cv.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _row(self, p, pinned=False):
        bg = PIN_BG if pinned else ROW_BG
        row = tk.Frame(self.list, bg=bg, highlightthickness=1,
                       highlightbackground=U.ACCENT_SHADOW if pinned else U.LINE,
                       cursor="hand2")
        row.pack(fill="x", pady=(0, 6), padx=(0, 8))
        top = tk.Frame(row, bg=bg)
        top.pack(fill="x", padx=12, pady=(9, 2))
        U.chip(top, p.get("kindKr") or "", KIND_COLOR.get(p.get("kind"), U.BG3),
               font=U.FONT_XS, padx=7).pack(side="left", anchor="n", pady=(2, 0))
        n = int(p.get("comments") or 0)
        if n:
            tk.Label(top, text="댓글 %d" % n, bg=bg, fg=U.ACCENT, font=U.FONT_XS).pack(
                side="right", anchor="n", padx=(8, 0), pady=(2, 0))
        pics = int(p.get("images") or 0)
        if pics:
            tk.Label(top, text="사진 %d" % pics, bg=bg, fg=U.INFO, font=U.FONT_XS).pack(
                side="right", anchor="n", padx=(8, 0), pady=(2, 0))
        likes = int(p.get("likes") or 0)
        extra = []
        if likes:
            # 댓글 수와 나란히: 엄지척 그림과 수. 내가 누른 글은 금색으로 채운다.
            col = LIKE_ON if p.get("liked") else U.FG_DIM
            lk = tk.Frame(top, bg=bg)
            lk.pack(side="right", anchor="n", padx=(8, 0), pady=(2, 0))
            icon = U.thumb_icon(lk, U.h(13), col, bool(p.get("liked")), bg)
            icon.pack(side="left")
            num = tk.Label(lk, text=str(likes), bg=bg, fg=col, font=U.FONT_XS)
            num.pack(side="left", padx=(3, 0))
            extra = [lk, icon, num]
        title = tk.Label(top, text=p.get("title") or "", bg=bg, fg=U.FG,
                         font=U.FONT_B, anchor="w", justify="left")
        title.pack(side="left", fill="x", expand=True, padx=(8, 0))
        U.wrap_to_width(title)
        who = self._author(row, p, bg)
        who.pack(anchor="w", padx=12, pady=(0, 9))
        for w in [row, top, title, who] + list(top.winfo_children()) \
                + list(who.winfo_children()) + extra:
            w.bind("<Button-1>", lambda _e, i=p["id"]: self.open_post(i))
        return row

    # ================================================================ 글
    def open_post(self, pid, bottom=False):
        gen = self._clear("post")
        self.reply_to = None
        self.write_btn.configure(state="normal")
        self._post_loading()
        api = self.app.api

        def done(r, err):
            if not self.alive or gen != self._gen:
                return
            if err:
                self.say(_err(err), U.DANGER)
                return self.show_list()
            self._show_post(r, bottom)
        run_async(self.root, lambda: api.board_post(pid), done)

    def _post_loading(self):
        tk.Label(self.body, text="불러오는 중...", bg=U.BG, fg=U.FG_FAINT,
                 font=U.FONT_S).pack(pady=30)

    def _show_post(self, p, bottom=False, keep=None):
        """글과 댓글을 그린다. keep 은 입력칸에 남길 글 (실패했을 때)."""
        self._clear("post")
        self.post = p
        self.reply_to = None                 # 입력칸을 새로 만든다 - 답글 상태도 처음부터
        bar = tk.Frame(self.body, bg=U.BG)
        bar.pack(fill="x", padx=16, pady=(12, 8))
        U.ghost_button(bar, "← 목록", self.show_list, height=28).pack(side="left")
        if p.get("canDelete"):
            U.ghost_button(bar, "삭제", self.delete_post, height=28,
                           fg=U.DANGER).pack(side="right")
        if p.get("canEdit"):
            U.ghost_button(bar, "수정", self.show_edit, height=28).pack(
                side="right", padx=(0, 8))

        # **입력칸을 먼저 아래에 붙인다.** 댓글이 많아도 늘 보인다.
        self._composer()

        wrap = tk.Frame(self.body, bg=U.BG)
        wrap.pack(fill="both", expand=True, padx=16)
        f = self._scroll_area(wrap)
        f.configure(padx=2)
        head = tk.Frame(f, bg=U.BG)
        head.pack(fill="x", padx=(0, 8))
        U.chip(head, p.get("kindKr") or "", KIND_COLOR.get(p.get("kind"), U.BG3),
               font=U.FONT_XS, padx=7).pack(side="left", anchor="n", pady=(4, 0))
        title = tk.Label(head, text=p.get("title") or "", bg=U.BG, fg=U.FG,
                         font=U.FONT_H, anchor="w", justify="left")
        title.pack(side="left", fill="x", expand=True, padx=(8, 0))
        U.wrap_to_width(title)
        self._author(f, p, U.BG).pack(anchor="w", pady=(6, 10))
        tk.Frame(f, bg=U.LINE, height=U.h(1)).pack(fill="x", padx=(0, 8))
        self._body(f, p)
        self._images(f, p)
        self._like_bar(f, p)
        tk.Frame(f, bg=U.LINE, height=U.h(1)).pack(fill="x", padx=(0, 8))
        U.marker_label(f, "댓글 %d" % int(p.get("comments") or 0),
                       bg=U.BG).pack(anchor="w", pady=(12, 8))
        comments = p.get("commentList") or []
        for c in comments:
            self._comment(f, c)
        if not comments:
            tk.Label(f, text="아직 댓글이 없습니다.", bg=U.BG, fg=U.FG_FAINT,
                     font=U.FONT_S).pack(anchor="w", pady=(0, 12))
        self.count.configure(text="")
        if keep:
            self.input.insert("1.0", keep)
            self._count_input()
        if bottom:
            self.fit.fit_now()
            try:
                self.cv.yview_moveto(1.0)
            except tk.TclError:
                pass

    def _body(self, parent, p):
        """본문. **공지 · 패치노트 · 공략은 주소(http·https)를 누를 수 있다** (1.8.1, 공략은 #1104).

        자유 글과 댓글은 그냥 글자다 - 아무나 쓰는 글의 주소를 누르게 하면
        낚시 링크를 걸 수 있다. 공지는 운영자만 쓴다 (서버가 kind 를 지킨다).
        공략은 누구나 쓰므로 누르면 주소를 보여 주고 묻는다 (follow_link). 주소를 오른쪽 클릭하면 복사한다.
        """
        box = tk.Frame(parent, bg=U.BG)
        box.pack(fill="x", pady=(12, 16), padx=(0, 8))
        text = p.get("body") or ""
        pk = p.get("kind")
        parts = split_links(text) if pk in LINK_KINDS else [("text", text)]
        for kind, chunk in parts:
            if kind == "link":
                lb = tk.Label(box, text=chunk, bg=U.BG, fg=LINK, font=self._link_font(),
                              anchor="w", justify="left", cursor="hand2")
                lb.bind("<Button-1>", lambda _e, u=chunk: follow_link(self.win.winfo_toplevel(), u, pk))
                # (PLAT.bind_right 는 맥에서 일부러 아무것도 안 건다 - 바탕화면 도트용이다. 창 안 글자는 직접 건다)
                for seq in PLAT.RIGHT_CLICK:
                    lb.bind(seq, lambda _e, u=chunk: self._copy_link(u))
                lb.bind("<Enter>", lambda _e, w=lb: w.configure(fg=LINK_HOVER))
                lb.bind("<Leave>", lambda _e, w=lb: w.configure(fg=LINK))
            else:
                lb = tk.Label(box, text=chunk, bg=U.BG, fg=U.FG, font=U.FONT,
                              anchor="w", justify="left")
            lb.pack(fill="x")
            U.wrap_to_width(lb)

    # ---------------- 이미지 (버전 2) ----------------
    def _images(self, parent, p):
        """본문 아래에 차례대로. 자리를 먼저 잡아 두고(크기를 서버가 알려 준다) 받는 대로 채운다."""
        imgs = p.get("images") or []
        if not imgs:
            return
        self.img_refs = {}
        box = tk.Frame(parent, bg=U.BG)
        box.pack(fill="x", pady=(0, 14), padx=(0, 8))
        max_w = U.h(660)
        for im in imgs:
            w, h, _sharp = BI.fit_size(im.get("w") or 1, im.get("h") or 1, max_w, U.h(460))
            cell = tk.Frame(box, bg=U.BG3, width=w, height=h, cursor="hand2")
            cell.pack(anchor="w", pady=(0, 8))
            cell.pack_propagate(False)
            lb = tk.Label(cell, text="불러오는 중...", bg=U.BG3, fg=U.FG_FAINT, font=U.FONT_XS, bd=0)
            lb.pack(fill="both", expand=True)
            if int(im.get("frames") or 1) > 1:
                tk.Label(box, text="움직이는 그림 · 눌러서 크게 보기", bg=U.BG, fg=U.FG_FAINT,
                         font=U.FONT_XS).pack(anchor="w", pady=(0, 8))
            self._load_image(im["id"], lb, w, h)

    def _load_image(self, iid, label, w, h):
        gen = self._gen

        def done(raw, err):
            if not self.alive or gen != self._gen:
                return
            try:
                if err or not raw:
                    return label.configure(text="이미지를 볼 수 없습니다.")
                ph = BI.photo(raw, w, h, bg=U.BG)
                if ph is None:
                    return label.configure(text="이미지를 열 수 없습니다.")
                self.img_refs[iid] = ph
                label.configure(image=ph, text="")
                for wdg in (label, label.master):
                    wdg.bind("<Button-1>", lambda _e, r=raw: BI.Viewer(self.root, r))
            except tk.TclError:
                pass
        run_async(self.root, lambda: self.app.api.board_image(iid), done)

    def _copy_link(self, url):
        """본문의 주소를 오른쪽 클릭했다 - 주소를 복사한다 (#1104)."""
        if copy_link(self.win, url):
            self.say("주소를 복사했습니다.")

    # ---------------- 좋아요 ----------------
    def _like_bar(self, parent, p):
        """본문 아래의 좋아요 단추. 엄지척 그림 + 수. 그 옆에 저장 단추 (#1099)."""
        bar = tk.Frame(parent, bg=U.BG)
        bar.pack(fill="x", pady=(0, 14), padx=(0, 8))
        btn = tk.Frame(bar, bg=U.BG2, highlightthickness=2, highlightbackground=U.LINE2,
                       cursor="hand2")
        btn.pack(side="left")
        size = U.h(18)
        self.like_cv = tk.Canvas(btn, width=size, height=size, bg=U.BG2,
                                 highlightthickness=0, bd=0, cursor="hand2")
        self.like_cv.pack(side="left", padx=(12, 6), pady=U.h(6))
        self.like_lbl = tk.Label(btn, text="", bg=U.BG2, fg=U.FG, font=U.FONT_B,
                                 cursor="hand2")
        self.like_lbl.pack(side="left", padx=(0, 14))
        self.like_btn = btn
        self.like_busy = False
        for w in (btn, self.like_cv, self.like_lbl):
            w.bind("<Button-1>", lambda _e: self.toggle_like())
        self._paint_like(p)
        # 저장 (#1099) - 나중에 다시 보려고. 목록의 '저장' 칸에 모인다. 남에게는 수가 보이지 않는다
        sbtn = tk.Frame(bar, bg=U.BG2, highlightthickness=2, highlightbackground=U.LINE2, cursor="hand2")
        sbtn.pack(side="left", padx=(8, 0))
        self.save_lbl = tk.Label(sbtn, text="", bg=U.BG2, fg=U.FG, font=U.FONT_B, cursor="hand2")
        self.save_lbl.pack(side="left", padx=14, pady=U.h(6))
        self.save_btn = sbtn
        self.save_busy = False
        for w in (sbtn, self.save_lbl):
            w.bind("<Button-1>", lambda _e: self.toggle_save())
        self._paint_save(p)

    def _paint_save(self, p):
        on = bool(p.get("saved"))
        try:
            self.save_lbl.configure(text="★ 저장됨" if on else "☆ 저장", fg=SAVE_ON if on else U.FG)
            self.save_btn.configure(highlightbackground=U.ACCENT_SHADOW if on else U.LINE2)
        except (tk.TclError, AttributeError):
            pass

    def toggle_save(self):
        """글을 저장하거나 저장을 푼다 (#1099). 글을 다시 그리지 않는다 - 단추만 고친다."""
        if not self.post or getattr(self, "save_busy", False):
            return
        pid = self.post["id"]
        gen = self._gen
        api = self.app.api
        self.save_busy = True

        def done(r, err):
            if not self.alive or gen != self._gen:
                return
            self.save_busy = False
            if err:
                return self.say(_err(err), U.DANGER)
            self.post["saved"] = bool((r or {}).get("saved"))
            self._paint_save(self.post)
            self.data = None                 # '저장' 칸 목록은 다음에 새로 받는다
            self.say("저장했습니다. 목록의 '저장' 칸에서 다시 볼 수 있습니다." if self.post["saved"]
                     else "저장을 풀었습니다.")
        run_async(self.root, lambda: api.board_save(pid), done)

    def _paint_like(self, p):
        on = bool(p.get("liked"))
        n = int(p.get("likes") or 0)
        col = LIKE_ON if on else U.FG_DIM
        try:
            self.like_cv.delete("all")
            U.draw_thumb(self.like_cv, 0, 0, U.h(18), col, on, U.BG2)
            self.like_lbl.configure(text="좋아요 %d" % n, fg=LIKE_ON if on else U.FG)
            self.like_btn.configure(highlightbackground=U.ACCENT_SHADOW if on else U.LINE2)
        except tk.TclError:
            pass

    def toggle_like(self):
        if not self.post or self.like_busy:
            return
        pid = self.post["id"]
        gen = self._gen
        api = self.app.api
        self.like_busy = True

        def done(r, err):
            if not self.alive or gen != self._gen:
                return
            self.like_busy = False
            if err:
                return self.say(_err(err), U.DANGER)
            # 글을 다시 그리지 않는다 - 읽던 자리가 맨 위로 튄다. 단추만 고친다.
            self.post["likes"], self.post["liked"] = r.get("likes"), r.get("liked")
            self._paint_like(self.post)
            self.data = None                 # 목록의 수는 다음에 새로 받는다
            self.say("좋아요를 눌렀습니다." if r.get("liked") else "좋아요를 취소했습니다.")
        run_async(self.root, lambda: api.board_like(pid), done)

    def _link_font(self):
        f = getattr(self, "_lf", None)
        if f is None:
            import tkinter.font as tkfont
            f = self._lf = tkfont.Font(family=U.FONT[0], size=U.FONT[1], underline=True)
        return f

    def _comment(self, parent, c, reply=False):
        bg = REPLY_BG if reply else ROW_BG
        box = tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=U.LINE)
        box.pack(fill="x", pady=(0, 6), padx=(U.h(28) if reply else 0, 8))
        if reply:
            tk.Frame(box, bg=U.ACCENT_SHADOW, width=3).pack(side="left", fill="y")
        inner = tk.Frame(box, bg=bg)
        inner.pack(fill="x", padx=11, pady=8)
        if c.get("deleted"):
            tk.Label(inner, text="삭제된 댓글입니다.", bg=bg, fg=U.FG_FAINT,
                     font=U.FONT_S, anchor="w").pack(fill="x")
        else:
            top = tk.Frame(inner, bg=bg)
            top.pack(fill="x")
            self._author(top, c, bg).pack(side="left")
            if c.get("canDelete"):
                self._link(top, "삭제", lambda cid=c["id"]: self.delete_comment(cid),
                           bg, U.DANGER).pack(side="right")
            self._link(top, "답글", lambda cc=c: self.set_reply(cc), bg,
                       U.INFO).pack(side="right", padx=(0, 10))
            body = tk.Label(inner, text=c.get("body") or "", bg=bg, fg=U.FG,
                            font=U.FONT, anchor="w", justify="left")
            body.pack(fill="x", pady=(5, 0))
            U.wrap_to_width(body)
        for r in c.get("replies") or []:
            self._comment(parent, r, reply=True)

    def _link(self, parent, text, cmd, bg, fg):
        lb = tk.Label(parent, text=text, bg=bg, fg=fg, font=U.FONT_XS, cursor="hand2")
        lb.bind("<Button-1>", lambda _e: cmd())
        return lb

    # ---------------- 댓글 쓰기 ----------------
    def _composer(self):
        box = tk.Frame(self.body, bg=U.BG2, highlightthickness=1,
                       highlightbackground=U.LINE)
        box.pack(side="bottom", fill="x", padx=16, pady=(8, 0))
        self.reply_bar = tk.Frame(box, bg=U.BG2)
        self.reply_lbl = tk.Label(self.reply_bar, text="", bg=U.BG2, fg=U.INFO,
                                  font=U.FONT_XS, anchor="w")
        self.reply_lbl.pack(side="left")
        self._link(self.reply_bar, "취소", lambda: self.set_reply(None), U.BG2,
                   U.FG_DIM).pack(side="left", padx=(10, 0))
        row = tk.Frame(box, bg=U.BG2)
        row.pack(fill="x", padx=10, pady=8)
        self.comp_row = row
        side = tk.Frame(row, bg=U.BG2)
        side.pack(side="right", fill="y", padx=(8, 0))
        self.send_btn = U.PushButton(side, "댓글 등록", self.send_comment, height=32,
                                     font=U.FONT_B)
        self.send_btn.pack()
        self.input_count = tk.Label(side, text="", bg=U.BG2, fg=U.FG_FAINT,
                                    font=U.FONT_XS)
        self.input_count.pack(pady=(4, 0))
        frame = tk.Frame(row, bg=U.INK, highlightthickness=2,
                         highlightbackground=U.LINE, highlightcolor=U.ACCENT)
        frame.pack(side="left", fill="x", expand=True)
        # **width=1.** Text 는 기본이 80자 폭을 달라고 해서, 그대로 두면 좁은
        # 창에서 입력칸이 창보다 넓게 잡힌다. 폭은 fill/expand 가 준다.
        self.input = tk.Text(frame, height=3, width=1, bg=U.INK, fg=U.FG,
                             insertbackground=U.ACCENT,
                             relief="flat", bd=0, font=U.FONT, wrap="word",
                             highlightthickness=0, undo=True)
        self.input.pack(fill="x", padx=8, pady=6)
        self.input.bind("<KeyRelease>", lambda _e: self._count_input())
        for seq in ("<Control-Return>", "<Command-Return>"):
            try:
                self.input.bind(seq, lambda _e: (self.send_comment(), "break")[1])
            except tk.TclError:
                pass
        self._count_input()

    def _count_input(self):
        n = len(self.input.get("1.0", "end-1c").strip())
        lim = self.limits.get("comment", 300)
        self.input_count.configure(text="%d / %d" % (n, lim),
                                   fg=U.DANGER if n > lim else U.FG_FAINT)

    def set_reply(self, c):
        self.reply_to = c
        if c is None:
            self.reply_bar.pack_forget()
            self.send_btn.configure(text="댓글 등록")
            return
        self.reply_lbl.configure(text=natural("%s 님의 댓글에 답글을 답니다"
                                              % (c.get("author") or "?")))
        self.reply_bar.pack(fill="x", padx=10, pady=(6, 0), before=self.comp_row)
        self.send_btn.configure(text="답글 등록")
        try:
            self.input.focus_set()
        except tk.TclError:
            pass

    def send_comment(self):
        if not self.post:
            return
        text = self.input.get("1.0", "end-1c").strip()
        if not text:
            return self.say("댓글을 적어 주세요.", U.DANGER)
        pid = self.post["id"]
        parent = (self.reply_to or {}).get("id") or 0
        gen = self._gen
        api = self.app.api
        self.send_btn.configure(state="disabled")

        def done(r, err):
            if not self.alive or gen != self._gen:
                return
            if err:
                self.send_btn.configure(state="normal")
                return self.say(_err(err), U.DANGER)
            self._show_post(r, bottom=not parent)
            self.say("답글을 달았습니다." if parent else "댓글을 달았습니다.")
        run_async(self.root, lambda: api.board_comment(pid, text, parent), done)

    def delete_comment(self, cid):
        from .ui_box import confirm
        if not confirm(self.win.winfo_toplevel(), "댓글 삭제", "이 댓글을 지울까요?",
                       danger=True, ok_text="삭제"):
            return
        gen = self._gen
        api = self.app.api
        keep = self.input.get("1.0", "end-1c")

        def done(r, err):
            if not self.alive or gen != self._gen:
                return
            if err:
                return self.say(_err(err), U.DANGER)
            self._show_post(r, keep=keep)
            self.say("댓글을 지웠습니다.")
        run_async(self.root, lambda: api.board_comment_delete(cid), done)

    def delete_post(self):
        from .ui_box import confirm
        if not self.post or not confirm(
                self.win.winfo_toplevel(), "글 삭제",
                "이 글을 지울까요? 댓글도 함께 보이지 않게 됩니다.",
                danger=True, ok_text="삭제"):
            return
        pid = self.post["id"]
        gen = self._gen
        api = self.app.api

        def done(_r, err):
            if not self.alive or gen != self._gen:
                return
            if err:
                return self.say(_err(err), U.DANGER)
            self.data = None
            self.show_list()
            self.say("글을 지웠습니다.")
        run_async(self.root, lambda: api.board_delete(pid), done)

    # ================================================================ 쓰기
    def show_write(self):
        self._write_form(None)

    def show_edit(self):
        if self.post:
            self._write_form(self.post)

    def _write_form(self, post):
        self._clear("write")
        self.edit_id = post["id"] if post else None
        # 붙인 그림: [{id, w, h, fmt, frames}] (고칠 때는 그 글의 것부터). 올리는 중인 수.
        self.attach = [dict(i) for i in (post or {}).get("images") or []]
        self.uploading = 0
        self.thumb_refs = {}
        self.thumb_busy = set()               # 받는 중인 작은 그림 (같은 것을 여러 번 받지 않게)
        self.write_btn.configure(state="disabled")
        self.count.configure(text="")
        self.kind_var = self._write_kind(post)
        self._paint_write(post)
        self._count_post()
        self.say("")
        try:
            (self.text if post else self.title_entry.winfo_children()[0]).focus_set()
        except Exception:                                   # noqa: BLE001
            pass

    def _write_kind(self, post):
        """쓰는 글의 처음 종류. 고칠 때는 그 글의 종류 그대로, 새 글은 **아무것도 안 고른 채** (2.1.0 -
        예전에는 '자유' 가 골라져 있어 문의 · 건의가 자유 칸으로 들어왔다)."""
        if post:
            return post.get("kind") or "free"
        return None

    def _write_kinds(self):
        """새 글의 종류 칸: ([(열쇠, 이름)], 옆에 붙는 말). 공지는 운영자에게만."""
        kinds = WRITE_KINDS + ([("notice", "공지")] if self.can_notice else [])
        return kinds, ("종류를 꼭 골라 주세요. 공지는 운영자만 씁니다." if self.can_notice
                       else "종류를 꼭 골라 주세요. 문의 · 건의는 운영진과 나만 봅니다.")

    def _paint_write(self, post):
        """쓰기 화면 (테마마다 그리는 곳)."""
        back = (lambda: self.open_post(post["id"])) if post else self.show_list
        bar = tk.Frame(self.body, bg=U.BG)
        bar.pack(fill="x", padx=16, pady=(12, 4))
        U.ghost_button(bar, "← 취소", back, height=28).pack(side="left")
        tk.Label(bar, text="글 고치기" if post else "새 글", bg=U.BG, fg=U.FG,
                 font=U.FONT_H).pack(side="left", padx=(12, 0))

        # 등록 줄을 먼저 아래에 붙인다 (내용 칸이 남은 자리를 다 쓴다)
        foot = tk.Frame(self.body, bg=U.BG)
        foot.pack(side="bottom", fill="x", padx=16, pady=(8, 0))
        self.post_btn = U.PushButton(foot, "고치기" if post else "등록", self.submit_post,
                                     height=34, font=U.FONT_B)
        self.post_btn.pack(side="right")
        self.body_count = tk.Label(foot, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS)
        self.body_count.pack(side="right", padx=(0, 12))

        form = tk.Frame(self.body, bg=U.BG)
        form.pack(fill="both", expand=True, padx=16)
        if not post:
            # 종류는 쓸 때만 고른다 (고칠 때는 못 바꾼다).
            kinds, note = self._write_kinds()
            row = tk.Frame(form, bg=U.BG)
            row.pack(fill="x", pady=(8, 0))
            tk.Label(row, text="종류", bg=U.BG, fg=U.FG_DIM, font=U.FONT_S,
                     width=5, anchor="w").pack(side="left")
            self.kind_seg = U.Segmented(row, kinds, self.kind_var, self._pick_post_kind)
            self.kind_seg.pack(side="left")
            # 안내는 단추 아래 줄에 (종류가 넷까지 늘어 옆에 두면 창 밖으로 잘린다)
            row = tk.Frame(form, bg=U.BG)
            row.pack(fill="x", pady=(4, 0))
            tk.Label(row, text="", bg=U.BG, font=U.FONT_S, width=5).pack(side="left")
            tk.Label(row, text=note, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS).pack(side="left")
        row = tk.Frame(form, bg=U.BG)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="제목", bg=U.BG, fg=U.FG_DIM, font=U.FONT_S,
                 width=5, anchor="w").pack(side="left")
        self.title_var = tk.StringVar(value=(post or {}).get("title") or "")
        self.title_count = tk.Label(row, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS)
        self.title_count.pack(side="right", padx=(8, 0))
        self.title_entry = U.entry(row, self.title_var)
        self.title_entry.pack(side="left", fill="x", expand=True)
        self.title_var.trace_add("write", lambda *_a: self._count_post())

        tk.Label(form, text="내용", bg=U.BG, fg=U.FG_DIM, font=U.FONT_S,
                 anchor="w").pack(fill="x", pady=(12, 4))
        frame = tk.Frame(form, bg=U.INK, highlightthickness=2,
                         highlightbackground=U.LINE, highlightcolor=U.ACCENT)
        frame.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(frame, orient="vertical")
        self.text = tk.Text(frame, bg=U.INK, fg=U.FG, insertbackground=U.ACCENT,
                            relief="flat", bd=0, font=U.FONT, wrap="word",
                            highlightthickness=0, undo=True, height=6, width=1,
                            yscrollcommand=sb.set)
        sb.configure(command=self.text.yview)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True, padx=8, pady=6)
        if post:
            self.text.insert("1.0", post.get("body") or "")
        self.text.bind("<KeyRelease>", lambda _e: self._count_post())
        self.text.bind("<<Paste>>", self.paste_image, add="+")
        self._attach_row(form).pack(fill="x", pady=(8, 0))

    # ---------------- 쓰기: 이미지 붙이기 (버전 2) ----------------
    def _attach_row(self, parent, bg=None):
        """[사진 붙이기] 단추 · 안내 · 붙인 그림들. 테마도 이 틀을 가져다 제자리에 놓는다."""
        bg = bg or U.BG
        row = tk.Frame(parent, bg=bg)
        top = tk.Frame(row, bg=bg)
        top.pack(fill="x")
        self.attach_btn = U.ghost_button(top, "사진 붙이기", self.pick_images, height=28)
        self.attach_btn.pack(side="left")
        self.attach_note = tk.Label(top, text="", bg=bg, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w")
        self.attach_note.pack(side="left", padx=(10, 0))
        self.thumbs = tk.Frame(row, bg=bg)
        self.thumbs.pack(fill="x", pady=(6, 0))
        self._attach_bg = bg
        self._paint_attach()
        return row

    def _img_max(self):
        return int(self.limits.get("images") or 4)

    def _paint_attach(self):
        box = getattr(self, "thumbs", None)
        if box is None:
            return
        try:
            for w in box.winfo_children():
                w.destroy()
        except tk.TclError:
            return
        bg = self._attach_bg
        n, top = len(self.attach), self._img_max()
        note = "%d / %d장 · 내용 칸에 붙여 넣어도 돼요 (캡처한 화면)" % (n, top)
        if self.uploading:
            note = "올리는 중... (%d장)" % self.uploading
        self.attach_note.configure(text=note)
        self.attach_btn.configure(state="normal" if n + self.uploading < top else "disabled")
        side = U.h(64)
        for im in self.attach:
            cell = tk.Frame(box, bg=bg)
            cell.pack(side="left", padx=(0, 8))
            frame = tk.Frame(cell, bg=U.BG3, width=side, height=side)      # 그림이 오기 전에도 자리는 같다
            frame.pack()
            frame.pack_propagate(False)
            pic = tk.Label(frame, bg=U.BG3, bd=0, text="...", fg=U.FG_FAINT, font=U.FONT_XS)
            ph = self.thumb_refs.get(im["id"])
            if ph is not None:
                pic.configure(image=ph, text="")
            pic.pack(fill="both", expand=True)
            x = tk.Label(cell, text="빼기", bg=bg, fg=U.DANGER, font=U.FONT_XS, cursor="hand2")
            x.pack(pady=(2, 0))
            x.bind("<Button-1>", lambda _e, i=im["id"]: self.remove_image(i))
            if ph is None:
                self._load_thumb(im["id"])
        self._attach_resized()

    def _attach_resized(self):
        """사진 줄 높이가 바뀌었다 (작은 그림이 왔다 · 뺐다). 기본 화면은 pack 이라 저절로 맞는다 - 테마가 다시 놓는다."""

    def _load_thumb(self, iid, raw=None):
        gen = self._gen
        busy = self.__dict__.setdefault("thumb_busy", set())
        if raw is None and iid in busy:
            return
        busy.add(iid)

        def done(data, err):
            busy.discard(iid)
            if not self.alive or gen != self._gen or err or not data:
                return
            ph = BI.thumb(data, U.h(64), bg=self._attach_bg)
            if ph is not None:
                self.thumb_refs[iid] = ph
                self._paint_attach()
        if raw is not None:
            return done(raw, None)
        run_async(self.root, lambda: self.app.api.board_image(iid), done)

    def pick_images(self):
        room = self._img_max() - len(self.attach) - self.uploading
        if room <= 0:
            return self.say("이미지는 글 하나에 %d장까지입니다." % self._img_max(), U.DANGER)
        paths = BI.pick_files(self.win)
        if len(paths) > room:
            self.say("이미지는 %d장까지라 앞의 %d장만 붙입니다." % (self._img_max(), room), U.DANGER)
        limit = int(self.limits.get("imageBytes") or BI.BYTES_MAX)
        for path in paths[:room]:
            try:
                raw = BI.read_file(path, limit)
            except ValueError as e:
                self.say(str(e), U.DANGER)
                continue
            self._upload(raw)

    def paste_image(self, _e=None):
        """내용 칸에 붙여 넣기: 클립보드에 그림**만** 있으면 올리고 글자 붙여 넣기는 막는다.

        글자도 같이 있으면(엑셀 칸 · 웹 글처럼 그림과 글을 같이 담는 앱) 글자를 붙인다 - 쓰려던 것은 대개 글이다.
        """
        try:
            if self.root.clipboard_get():
                return None
        except tk.TclError:
            pass                              # 글자가 없다
        raw = BI.clipboard_image()
        if raw is None:
            return None
        if len(self.attach) + self.uploading >= self._img_max():
            self.say("이미지는 글 하나에 %d장까지입니다." % self._img_max(), U.DANGER)
            return "break"
        self._upload(raw)
        return "break"

    def _upload(self, raw):
        gen = self._gen
        self.uploading += 1
        self._paint_attach()

        def done(r, err):
            if not self.alive or gen != self._gen:
                return
            self.uploading = max(0, self.uploading - 1)
            if err:
                self.say(_err(err), U.DANGER)
            elif r and r.get("id"):
                if len(self.attach) < self._img_max():
                    self.attach.append(r)
                    self._load_thumb(r["id"], raw)
            self._paint_attach()
        run_async(self.root, lambda: self.app.api.board_image_upload(raw), done)

    def remove_image(self, iid):
        self.attach = [i for i in self.attach if i["id"] != iid]
        self.thumb_refs.pop(iid, None)
        self._paint_attach()

    def _pick_post_kind(self, kind):
        self.kind_var = kind
        self.kind_seg.set(kind)

    def _count_post(self):
        try:
            t = len(self.title_var.get().strip())
            b = len(self.text.get("1.0", "end-1c").strip())
        except tk.TclError:
            return
        tl, bl = self.limits.get("title", 40), self.limits.get("body", 2000)
        self.title_count.configure(text="%d / %d" % (t, tl),
                                   fg=U.DANGER if t > tl else U.FG_FAINT)
        self.body_count.configure(text="%d / %d자" % (b, bl),
                                  fg=U.DANGER if b > bl else U.FG_FAINT)

    def submit_post(self):
        title = self.title_var.get().strip()
        body = self.text.get("1.0", "end-1c").strip()
        if not self.edit_id and not self.kind_var:
            return self.say("글의 종류(자유 · Q&A · 문의/건의)를 골라 주세요.", U.DANGER)
        if not title:
            return self.say("제목을 적어 주세요.", U.DANGER)
        if not body:
            return self.say("내용을 적어 주세요.", U.DANGER)
        if getattr(self, "uploading", 0):
            return self.say("이미지를 올리는 중입니다. 다 올라간 뒤에 등록해 주세요.", U.DANGER)
        gen = self._gen
        api = self.app.api
        pid, kind = self.edit_id, self.kind_var
        images = [i["id"] for i in getattr(self, "attach", [])]
        self.post_btn.configure(state="disabled")

        def work():
            if pid:
                return api.board_edit(pid, title, body, images)
            return api.board_write(kind, title, body, images)

        def done(r, err):
            if not self.alive or gen != self._gen:
                return
            if err:
                self.post_btn.configure(state="normal")
                return self.say(_err(err), U.DANGER)
            self.data = None                 # 목록은 다음에 새로 받는다
            self._show_post(r)
            self.say("글을 고쳤습니다." if pid else "글을 올렸습니다.")
        run_async(self.root, work, done)

    # ---------------- 끝 ----------------
    def close(self):
        self.alive = False
        self._gen += 1
        if getattr(self.app, "board_window", None) is self:
            self.app.board_window = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def focus(self):
        if U.is_embedded(self.win):
            return
        try:
            self.win.deiconify()
            self.win.lift()
        except tk.TclError:
            pass
