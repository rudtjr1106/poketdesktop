# -*- coding: utf-8 -*-
"""기술머신 탭.

왼쪽에 기술머신 358개, 오른쪽에 그걸 배울 수 있는 내 포켓몬.

## 다른 탭과 다른 점

기술머신은 **살 수도 팔 수도 없고 써도 없어지지 않는다.** 그래서 개수도
가격도 안 보여준다. 있으면 쓸 수 있고, 없으면 잡아서 얻는 수밖에 없다.

**안 가진 것도 같이 보여준다.** 358개 중 무엇을 더 모아야 하는지 보이는
편이 모으는 재미가 있다. 안 가진 것은 흐리게 두고 고를 수 없게 한다.

배울 수 있는지는 **서버가 정한다.** 여기서 걸러 보여주는 것은 편의일
뿐이고, 실제 판정은 /api/tms/use 가 한다.

## 새 기술머신 (1.11.0)

받고 아직 안 본 기술머신은 줄 앞에 **노란 점**을 찍는다. 그 줄을 누르면 꺼진다 (서버에도
적는다 - /api/tms/seen). 358줄에서 점을 찾아 굴리지 않게, 아래 줄의 [새 기술머신 N개] 를
누르면 다음 새 것으로 가서 골라 준다. 가방 탭·[기술머신] 의 점은 app.note_tms 가 칠한다.

## 기술 이름으로 찾기 (2.2.1, 게시판 #458)

기술 이름은 생각나는데 번호를 몰라 358줄을 훑어야 했다. 목록 위 '기술 찾기' 칸에 적으면
이름(한글 · 영어)이나 번호가 맞는 줄만 남는다 (matches). 가방의 도구 찾기와 같은 칸 · 같은
방식이고, 가진 것만 · 타입 · 분류와 같이 걸린다. 화면 테마(skins/)도 같은 말(tm_q)을 쓴다.

## 빨리 그리기

줄은 358개를 **한 번 만들어 두고** '가진 것만/전부' 는 담았다 뺐다만
한다. 예전에는 누를 때마다 줄을 다 부수고 새로 만들어 2.5초씩 멈췄다.
처음 만들 때는 첫 화면만큼 먼저 만들고 나머지는 나눠 만든다(U.Chunked).
"""
import tkinter as tk

from PIL import ImageTk

from common import movetext as MT
from common import tint as T
from common.korean import natural

from . import sprite_cache, sprites
from . import box_filter
from . import skins
from . import ui_common as U
from . import ui_loading
from . import ui_monfind
from .ui_bag import _scroller, bag_title
from .ui_learn import ask_forget

LIST_W = 320
ROW_H = U.h(30)
MON_H = U.h(34)
THUMB = 22
# 도트 칸의 폭. **Label 의 width 로 잡으면 안 된다.** width 는 글자일 때는
# 글자 수인데 그림일 때는 픽셀이라, width=3 이 22px 도트를 3px(테두리까지
# 7px)로 잘랐다. 선물 창에서 한 번 겪은 함정이다. 고정 크기 칸(Frame)에
# 넣으면 그림이 오기 전과 후에 이름 자리도 안 흔들린다. 맥은 테두리를
# 1~2px 다르게 셀 수 있어서 넉넉히 잡는다.
SLOT_W = U.h(52)
# 칸에 넣을 도트의 최대 크기. 옆으로 긴 종은 높이를 덜 채우고 작아진다 -
# 잘려서 반만 보이는 것보다 낫다.
THUMB_MAX = (SLOT_W - 2, MON_H - 4)

TYPE_KR = {
    "NORMAL": "노말", "FIRE": "불꽃", "WATER": "물", "GRASS": "풀",
    "ELECTRIC": "전기", "ICE": "얼음", "FIGHTING": "격투", "POISON": "독",
    "GROUND": "땅", "FLYING": "비행", "PSYCHIC": "에스퍼", "BUG": "벌레",
    "ROCK": "바위", "GHOST": "고스트", "DRAGON": "드래곤", "DARK": "악",
    "STEEL": "강철", "FAIRY": "페어리", "STELLAR": "스텔라",
}
# 분류 이름은 common/movetext 가 갖고 있다. 화면마다 따로 적으면
# 한쪽만 고쳐지는 날이 온다.
CAT_KR = MT.CAT_KR

# 줄 세우기 (게시판 #1179) - 번호순만 있어서 같은 타입 · 같은 분류끼리 모아 보기 힘들었다. (열쇠, 메뉴 글)
SORTS = (("no", "번호순"), ("name", "이름순"), ("type", "타입순"), ("cat", "분류순"), ("power", "위력순"))
SORT_KR = dict(SORTS)
CAT_ORDER = {"physical": 0, "special": 1, "status": 2}


def sort_label(key):
    """정렬 단추 글 - '정렬: 번호순'."""
    return "정렬: %s" % SORT_KR.get(key, SORT_KR["no"])

# 찾는 말 앞에 붙여도 번호로 읽는 머리 ('기술머신24' · 'TM24', 빈칸 · 대소문자는 _norm 이 지운다)
NO_PREFIX = ("기술머신", "tm")


def matches(t, query):
    """기술머신 t 가 찾는 말에 맞나 (2.2.1, 게시판 #458).

    빈칸을 빼고 대소문자 없이 **한글 이름 · 영어 이름**(t["move"] - 'EARTHQUAKE' 는 'earth quake' 로도
    찾는다)에 들어 있으면 맞다. 숫자만 적으면 그 번호도 맞다 ('24' · '024' · 'TM24' · '기술머신24').
    번호는 **딱 맞을 때만** - '24' 가 124 · 240~249 까지 걸리면 번호로 찾는 뜻이 없다."""
    q = box_filter._norm(query)
    if not q:
        return True
    num = q
    for pre in NO_PREFIX:
        if num.startswith(pre):
            num = num[len(pre):]
            break
    if not num:
        return True                        # '기술머신' · 'tm' 만 적었다 - 아직 거를 것이 없다
    if num.isdecimal() and int(num) == t.get("no"):
        return True
    return any(q in box_filter._norm(s) for s in (t.get("kr"), t.get("move")) if s)


@skins.skinnable
class TmWindow(object):

    def __init__(self, root, app, parent=None, switch=None):
        self.root = root
        self.app = app
        self.alive = True
        self._switch = switch    # 가방 탭 안의 [도구 | 기술머신] (ui_bag_tabs)

        self.tms = []            # 서버가 준 전체 목록
        self.mons = []
        self.photos = {}         # {(도감 번호, 이로치): PhotoImage} — 종마다 한 장
        self.rows = {}           # {번호: (f, no, nm, ty, ct, have)} — 만들어 둔 줄 전부
        self.mon_rows = {}
        self.no = None           # 고른 기술머신 번호
        self.mon_id = None
        self.only_have = True    # 가진 것만 보기
        self.f_type = None       # 타입으로 거르기 (None = 전체)
        self.f_cat = None        # 분류로 거르기 (물리·특수·변화)
        self.sort_by = "no"      # 줄 세우기 (SORTS, 게시판 #1179)
        self._msg = None
        self._wait = None        # 불러오는 중 표시
        self._list_job = None    # 왼쪽 줄을 나눠 만드는 일
        self._list_key = None    # 지금 만들어 둔 줄이 어떤 목록인지
        self._build_vis = set()  # 줄을 만들기 시작할 때 보일 줄 (거르기 · 찾는 말까지 건 것)
        self._packed = set()     # 지금 담겨(pack) 있는 줄 번호
        self._show_job = None    # 새로 보일 줄을 나눠 담는 일
        self._empty = None       # '아직 하나도 없습니다'
        self._mon_job = None     # 오른쪽 줄을 나눠 만드는 일
        self._learners = None    # 고른 기술머신을 배울 수 있는 포켓몬 (서버의 답). None = 묻는 중
        self._mon_none = None    # '찾는 포켓몬이 없다' 안내
        self._mon_gen = 0        # 오른쪽 목록의 세대. 바뀌면 늦게 온 답은 버린다
        self.fresh = set()       # 받고 아직 안 본 기술머신 번호 (노란 점)
        self._seen_here = set()  # 여기서 눌러 본 것 - 서버에 적기 전에 다시 읽어도 점이 되살지 않게
        self.dots = {}           # {번호: 노란 점 Label} - 새 것만 만든다

        self.win = U.panel(parent, root, "포스크탑 — 기술머신",
                           1000, 664, 950, 600, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)
        if not U.is_embedded(self.win):
            U.install_wheel(self.win)
        # 기술 찾기 (2.2.1, 게시판 #458). 칸은 _build 가 (테마는 제 모양으로) 만들고, 말은 여기 하나다.
        # trace 로 듣는다 - 한글 조합 중인 글자를 놓치지 않게 (가방 찾기와 같다).
        self.tm_q = tk.StringVar(self.win)
        self.tm_q.trace_add("write", lambda *_a: self._query_changed())

        self._build()
        self.reload()

    # 화면 테마(skins/)는 _build 와 칠하는 자리(_paint_* · _show_* · _mons_* · _mark* · say)만 갈아 끼운다.
    def _build(self):
        self._header()
        self._bottom()
        body = tk.Frame(self.win, bg=U.BG)
        body.pack(fill="both", expand=True)
        self._list_pane(body)
        self._detail_pane(body)

        U.scrollable(self.list_canvas, 60)
        U.scrollable(self.mon_canvas, 60)

    # ---------------- 머리 ----------------
    def _header(self):
        if self._switch:
            # 가방 탭 안에 들어갈 때는 도구 칸(ui_bag)과 **같은 머리**를 그린다 -
            # 같은 높이, 같은 자리의 [도구 | 기술머신]. 다르면 오갈 때마다
            # 고르는 단추가 튄다.
            h = tk.Frame(self.win, bg=U.BG2, height=U.h(62))
            h.pack(fill="x")
            h.pack_propagate(False)
            bar = tk.Frame(h, bg=U.BG2)
            bar.pack(fill="both", expand=True, padx=16)
            bag_title(bar, self._switch)
            last_pad = 0
        else:
            bar = tk.Frame(self.win, bg=U.BG2, height=U.h(44))
            bar.pack(fill="x")
            bar.pack_propagate(False)
            tk.Frame(bar, bg=U.ACCENT, width=3, height=U.h(16)).pack(side="left",
                                                                padx=(14, 10))
            tk.Label(bar, text="기술머신", bg=U.BG2, fg=U.FG,
                     font=U.FONT_T).pack(side="left")
            last_pad = 14
        self.count_lbl = tk.Label(bar, text="", bg=U.BG2, fg=U.FG_DIM,
                                  font=U.FONT_S)
        self.count_lbl.pack(side="left", padx=(10 if not self._switch else 0, 0))

        self.filter_btn = U.ghost_button(bar, "가진 것만", self._toggle_filter,
                                         height=28)
        self.filter_btn.pack(side="right", padx=(0, last_pad))
        # 줄 세우기 (게시판 #1179) - 번호 · 이름 · 타입 · 분류 · 위력
        self.sort_btn = U.ghost_button(bar, sort_label(self.sort_by), self._open_sort_menu,
                                       height=28)
        self.sort_btn.pack(side="right", padx=(0, 8))
        # 타입·분류로 나눠 보기. 358줄이라 '가진 것만' 하나로는 찾기 힘들다.
        self.cat_btn = U.ghost_button(bar, "분류: 전체", self._open_cat_menu,
                                      height=28)
        self.cat_btn.pack(side="right", padx=(0, 8))
        self.type_btn = U.ghost_button(bar, "타입: 전체", self._open_type_menu,
                                       height=28)
        self.type_btn.pack(side="right", padx=(0, 8))
        self.shop_note = tk.Label(bar, text="상점에서 살 수 없습니다.",
                                  bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_XS)
        self.shop_note.pack(side="right", padx=(0, 12))
        self._head_need = {}
        # 배치가 끝난 뒤에 본다 - 머리줄 크기가 바뀌는 순간에는 안쪽 위젯 폭이 아직 옛 값이다
        self._head_later = lambda _e=None: bar.after_idle(lambda: self._fit_head(bar))
        bar.bind("<Configure>", self._head_later, add="+")
        for w in (self.shop_note, self.count_lbl, self.type_btn.holder):       # 글이 바뀌면 옆으로 밀리거나 폭이 바뀐다
            w.bind("<Configure>", self._head_later, add="+")
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

    # 머리줄이 모자랄 때 차례로 줄인다 (_fit_head): 0 그대로 · 1 '상점에서 살 수 없습니다.' 를 뺀다 ·
    # 2 '타입: 전체' -> '타입' · 3 모은 수를 뺀다. 테마(skins)는 제 판에 그리므로 늘 0 이다.
    _head_lv = 0

    def _head_later(self, _e=None):
        """머리줄을 다시 재라고 걸어 둔다 (기본 창만 - _build 가 갈아 끼운다)."""

    def _fit_head(self, bar):
        """머리줄에 다 안 들어가면 덜 급한 것부터 줄인다 (2.2.1 에는 '상점에서 …' 글만 뺐다). 글자를 '아주 크게' 하고 창이
        작으면 윈도우에서 그 글을 빼고도 '타입' 단추가 84px 에서 14px 로 눌렸다 (12/26 CI - 12/17 에 줄 세우기 단추가
        늘었다). pack 은 모자라면 나중에 담은 것부터 누른다. 글꼴은 줄이지 않는다. 줄이기 전의 폭을 기억했다가
        머리줄이 그만큼 넓어지면 한 칸씩 되돌린다."""
        try:
            w = bar.winfo_width()
            if w <= 1:
                return
            lv = self._head_lv
            need = self._head_need[lv] = sum(s.winfo_reqwidth() + U.pad_x(s) for s in bar.pack_slaves())
            if need > w and lv < 3:
                lv += 1
            elif lv and w >= self._head_need.get(lv - 1, 0):
                lv -= 1
            else:
                return
            self._head_lv = lv
            if lv >= 1:
                self.shop_note.pack_forget()
            else:
                self.shop_note.pack(side="right", padx=(0, 12))
            if lv >= 3:
                self.count_lbl.pack_forget()
            elif not self.count_lbl.winfo_manager():
                self.count_lbl.pack(side="left", padx=(10 if not self._switch else 0, 0))
            self._paint_filters()                   # 끝에 _head_later 로 다시 잰다
        except tk.TclError:
            pass

    def _paint_filters(self):
        """타입 · 분류 단추의 글. 머리줄이 좁으면 앞말을 뺀다 ('타입' · '불꽃')."""
        for b, what, v in ((self.type_btn, "타입", TYPE_KR.get(self.f_type, self.f_type)),
                           (self.cat_btn, "분류", CAT_KR.get(self.f_cat, self.f_cat))):
            b.configure(text=(v or what) if self._head_lv >= 2 else "%s: %s" % (what, v or "전체"))
        self._head_later()

    def _bottom(self):
        f = tk.Frame(self.win, bg=U.BG2, height=U.h(44))
        f.pack(fill="x", side="bottom")
        f.pack_propagate(False)
        self.status = tk.Label(f, text="", bg=U.BG2, fg=U.FG_FAINT,
                               font=U.FONT_S, anchor="w")
        self.status.pack(side="left", padx=14)
        # 위아래 여백은 5px: 단추는 그림자까지 34px 이라, 7px 이면 윈도우(줄 44px)에서
        # 그림자 아래 4px 가 잘렸다. 단추는 줄 가운데에 놓이므로 맥에서는 달라 보이지 않는다.
        self.use_btn = U.PushButton(f, "가르치기", self.teach, height=30,
                                    font=U.FONT_B)
        self.use_btn.pack(side="right", padx=14, pady=5)
        # 새 기술머신이 있을 때만 담는다 (_paint_fresh). 누르면 다음 새 것으로 간다.
        self.fresh_btn = U.ghost_button(f, "", self.next_fresh, height=30)
        tk.Frame(self.win, bg=U.LINE, height=U.h(1)).pack(fill="x", side="bottom")

    def say(self, msg, color=None):
        if not self.alive:
            return
        self.status.configure(text=natural(msg or ""),
                              fg=color or U.FG_FAINT)

    # ---------------- 목록 ----------------
    def _list_pane(self, body):
        left = tk.Frame(body, bg=U.BG, width=LIST_W)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        # 기술 찾기 (2.2.1, 게시판 #458) - 가방 '가진 도구' 위의 찾기 줄과 같은 칸. 오른쪽 '포켓몬 찾기' 와
        # 헷갈리지 않게 '기술 찾기' 라고 적는다.
        row = tk.Frame(left, bg=U.BG)
        row.pack(fill="x", padx=10, pady=(8, 6))
        tk.Label(row, text="기술 찾기", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left")
        self.tm_find = U.entry(row, self.tm_q, width=10)
        self.tm_find.pack(side="left", fill="x", expand=True, padx=(8, 0))
        tk.Frame(left, bg=U.LINE, height=U.h(1)).pack(fill="x")
        self.list_canvas, self.list_inner = _scroller(left, U.BG)

    def _detail_pane(self, body):
        right = tk.Frame(body, bg=U.BG2)
        right.pack(side="left", fill="both", expand=True)
        tk.Frame(right, bg=U.LINE, width=1).pack(side="left", fill="y")

        head = tk.Frame(right, bg=U.BG2)
        head.pack(fill="x", padx=18, pady=(16, 8))
        self.title_lbl = tk.Label(head, text="기술머신을 고르세요",
                                  bg=U.BG2, fg=U.FG, font=U.FONT_H,
                                  anchor="w")
        self.title_lbl.pack(anchor="w")
        self.sub_lbl = tk.Label(head, text="", bg=U.BG2, fg=U.FG_DIM,
                                font=U.FONT_S, anchor="w", justify="left",
                                wraplength=520)
        self.sub_lbl.pack(anchor="w", pady=(4, 0))
        # 무엇을 하는 기술인지가 어디에도 없었다. 타입과 분류만 보고
        # 가르칠지 말지를 정해야 했다. 설명은 도감에 이미 들어 있다
        # (t["move"] 가 내부 이름이라 그대로 찾아 쓴다. 서버가 다시
        # 실어 보낼 것이 없다).
        self.desc_lbl = tk.Label(head, text="", bg=U.BG2, fg=U.FG_DIM,
                                 font=U.FONT_S, anchor="w", justify="left",
                                 wraplength=520)
        self.desc_lbl.pack(anchor="w", pady=(6, 0), fill="x")
        U.wrap_to_width(self.desc_lbl)

        tk.Label(right, text="배울 수 있는 포켓몬", bg=U.BG2, fg=U.FG_FAINT,
                 font=U.FONT_XS, anchor="w").pack(anchor="w", padx=18,
                                                  pady=(10, 4))
        # 찾기·줄 세우기 (1.13.1, 가방과 같은 한 줄). 기술머신을 바꿔도 그대로다.
        self.find = ui_monfind.FindBar(right, U.BG2, self._arrange_mons)
        self.find.frame.pack(fill="x", padx=18, pady=(0, 6))
        holder = tk.Frame(right, bg=U.BG2)
        holder.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.mon_canvas, self.mon_inner = _scroller(holder, U.BG2)

    # ---------------- 불러오기 ----------------
    def reload(self):
        # 기다리는 동안 아무 표시가 없으면 고장 난 줄 안다. 가르친 뒤에
        # 다시 불러올 때는 덮지 않는다 - 결과는 아래 줄에 적는다(가방과 같다).
        if not self._msg and self._wait is None:
            self._wait = ui_loading.Overlay(self.win, "기술머신을 불러오는 중")

        def work():
            return self.app.api.tms()

        def done(r, err):
            w, self._wait = self._wait, None
            if not self.alive:
                if w:
                    w.close()
                return
            if err:
                if w:
                    w.close()
                return self.say("불러오지 못했습니다. %s" % err, U.RED)
            data = r
            self.tms = data.get("tms") or []
            self.fresh = set(t["no"] for t in self.tms
                             if t.get("have") and t.get("new")) - self._seen_here
            self._paint_count(data.get("haveCount", 0), data.get("total", 0))
            self._paint_list()
            self._paint_fresh()
            self._paint_detail()
            # 가방 탭의 점도 이 수에 맞춘다 (방금 받은 목록이 가장 새것이다). 다시 읽게 하지는 않는다.
            note = getattr(self.app, "note_tms", None)
            if note:
                note(len(self.fresh), reload=False)
            if self._msg:
                self.say(*self._msg)
                self._msg = None
            if w:
                # **첫 화면이 그려진 뒤에 걷는다.** 맨 앞에서 걷으면 줄을
                # 만드는 동안 아무 표시 없이 멈춘 것처럼 보인다.
                try:
                    self.root.after_idle(w.close)
                except tk.TclError:
                    w.close()

        U.run_async(self.root, work, done)

    def _paint_count(self, have, total):
        self.count_lbl.configure(text="%d / %d 개" % (have, total))

    def _toggle_filter(self):
        self.only_have = not self.only_have
        self.filter_btn.configure(
            text="가진 것만" if self.only_have else "전부")
        self._show_rows()

    def _visible(self):
        """지금 보일 기술머신 - 거르기 · 찾는 말을 통과한 것을 고른 차례(sort_by)로."""
        q = self.tm_q.get()
        return self._sorted([t for t in self.tms if self._passes(t, q, self.only_have)])

    # ---------------- 줄 세우기 (게시판 #1179) ----------------
    def _sorted(self, rows):
        """rows 를 sort_by 차례로. 번호순은 서버가 준 차례 그대로 (예전과 같다). 같으면 번호 차례."""
        k = self.sort_by
        if k == "name":
            return sorted(rows, key=lambda t: (t.get("kr") or "", t["no"]))
        if k == "type":
            # 타입은 도감 차례(노말 · 불꽃 · 물 ...) - 타입 거르기 메뉴와 같은 차례
            order = dict((ty, i) for i, ty in enumerate(self._type_order()))
            return sorted(rows, key=lambda t: (order.get(t.get("type"), len(order)), t.get("type") or "", t["no"]))
        if k == "cat":
            return sorted(rows, key=lambda t: (CAT_ORDER.get(t.get("cat"), 9), t["no"]))
        if k == "power":
            return sorted(rows, key=lambda t: (-self._power(t), t["no"]))
        return list(rows)

    def _type_order(self):
        return list(getattr(self.app.dex, "types", {}) or {}) if getattr(self.app, "dex", None) else []

    def _power(self, t):
        """위력 (도감). 변화 기술 · 위력이 정해지지 않은 기술은 0 - 위력순에서 맨 아래."""
        try:
            return int(self._move(t).get("power") or 0)
        except (TypeError, ValueError):
            return 0

    def _open_sort_menu(self):
        rows = [{"text": lb, "checked": self.sort_by == k, "command": (lambda x=k: self._set_sort(x))}
                for k, lb in SORTS]
        return self._menu(self.sort_btn, rows)

    def _set_sort(self, k):
        if k not in SORT_KR or k == self.sort_by:
            return
        self.sort_by = k
        self.sort_btn.configure(text=sort_label(k))
        self._resort()
        self._list_top()

    def _resort(self):
        """차례가 통째로 바뀌었다. _show_rows 는 보이던 줄을 제자리에 두고 새 줄만 끼우므로, 담긴 줄을 다 빼고
        새 차례로 다시 담는다 (줄은 다시 만들지 않는다). 테마는 _show_rows 가 목록을 통째로 다시 넣는다."""
        if self._list_job is not None and self._list_job.pending:
            self._list_job.flush()
        if self._show_job is not None:
            self._show_job.cancel()
            self._show_job = None
        for n in list(self._packed):
            self.rows[n][0].pack_forget()
        self._packed = set()
        self._show_rows()

    def _open_filter_menu(self, key):
        """테마의 타입 · 분류 · 정렬 탭을 눌렀다."""
        return {"type": self._open_type_menu, "cat": self._open_cat_menu, "sort": self._open_sort_menu}[key]()

    def _passes(self, t, q, only_have):
        """t 가 지금의 거르기(가진 것만 · 타입 · 분류)와 찾는 말 q 를 다 통과하나."""
        if only_have and not t.get("have"):
            return False
        if self.f_type and t.get("type") != self.f_type:
            return False
        if self.f_cat and t.get("cat") != self.f_cat:
            return False
        return matches(t, q)

    # ---------------- 기술 이름으로 찾기 (2.2.1, 게시판 #458) ----------------
    def _query_changed(self):
        """찾는 말이 바뀌었다. 거르기와 같이 줄을 담았다 뺐다만 하고, 목록은 맨 위부터 (가방과 같다).

        고른 기술머신은 가려져도 그대로 둔다 - 타입 · 분류로 가렸을 때와 같다. 오른쪽 설명과 '가르치기' 는
        그 기술머신으로 남고, 찾는 말을 지우면 고른 줄이 칠해진 채 돌아온다."""
        if not self.alive:
            return
        self._show_rows()
        self._list_top()

    def _list_top(self):
        try:
            self.list_canvas.yview_moveto(0)
        except tk.TclError:
            pass

    def _nomatch_note(self):
        """찾는 말에 맞는 기술머신이 없을 때 목록 자리에 적을 말. 찾는 말이 없으면 None.

        '가진 것만' 에 가려졌으면 그렇다고 적는다 - 안 가진 기술머신을 찾고 '없다' 만 보면 그런 기술머신이
        아예 없는 줄 안다."""
        q = self.tm_q.get().strip()
        if not box_filter._norm(q):
            return None
        if self.only_have and any(self._passes(t, q, False) for t in self.tms):
            return "'%s' 에 맞는 기술머신을 아직 안 가졌다.\n'전부' 를 누르면 안 가진 것도 보인다." % q
        return "'%s' 에 맞는 기술머신이 없다." % q

    # ---------------- 타입·분류로 거르기 ----------------
    def _menu(self, btn, rows):
        """단추 아래에 드롭다운. 맥에서는 tk.Menu 가 after 타이머와 부딪혀
        앱이 죽으므로 U.PopupMenu 를 쓴다 (ui_box 와 같은 갈림길)."""
        from . import platform_os as PLAT
        w = getattr(btn, "holder", None)
        try:
            x, y = w.winfo_rootx(), w.winfo_rooty() + w.winfo_height() + 2
        except Exception:                                   # noqa: BLE001
            x, y = self.win.winfo_rootx() + 80, self.win.winfo_rooty() + 80
        if not PLAT.NATIVE_MENU:
            return U.PopupMenu(self.root, rows, x, y, width=170)
        m = tk.Menu(self.root, tearoff=0, bg=U.BG2, fg=U.FG,
                    activebackground=U.BG4, activeforeground=U.FG, bd=0,
                    font=U.FONT_S)
        for row in rows:
            if row is None:
                m.add_separator()
                continue
            m.add_command(label=("✓ " if row.get("checked") else "    ")
                          + row["text"], command=row["command"])
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()
        return m

    def _types_present(self):
        """목록에 실제로 있는 타입만. 도감 순서를 따른다."""
        have = set(t.get("type") for t in self.tms
                   if t.get("have") or not self.only_have)
        order = self._type_order()
        seen = [t for t in order if t in have]
        return seen + sorted(x for x in have if x not in seen and x)

    def _open_type_menu(self):
        rows = [{"text": "전체", "checked": self.f_type is None,
                 "command": lambda: self._set_type(None)}, None]
        for t in self._types_present():
            rows.append({"text": TYPE_KR.get(t, t), "checked": self.f_type == t,
                         "command": (lambda x=t: self._set_type(x))})
        return self._menu(self.type_btn, rows)

    def _open_cat_menu(self):
        rows = [{"text": "전체", "checked": self.f_cat is None,
                 "command": lambda: self._set_cat(None)}, None]
        for c in ("physical", "special", "status"):
            rows.append({"text": CAT_KR.get(c, c), "checked": self.f_cat == c,
                         "command": (lambda x=c: self._set_cat(x))})
        return self._menu(self.cat_btn, rows)

    def _set_type(self, t):
        self.f_type = t
        self._paint_filters()
        self._show_rows()

    def _set_cat(self, c):
        self.f_cat = c
        self._paint_filters()
        self._show_rows()

    def _paint_list(self):
        """왼쪽 줄을 만든다.

        **목록이 그대로면 만들어 둔 줄을 그대로 쓴다.** 가르친 뒤에 다시
        불러와도 기술머신 목록은 안 바뀐다 - 358줄을 다시 만들 까닭이 없다.

        새로 만들 때는 **지금 보일 줄부터** 만든다. 그래야 처음 만드는
        묶음이 곧 첫 화면이다. 안 보일 줄은 만들어만 두고 담지 않는다.
        담지 않은 줄은 창(HWND)도 안 생겨서 싸다.
        """
        key = [(t["no"], t["kr"], t["type"], t["cat"], bool(t.get("have")))
               for t in self.tms]
        job = self._list_job
        if key == self._list_key and not (job is not None and job.pending):
            return
        if job is not None:
            job.cancel()            # 옛 목록의 남은 줄이 뒤에 붙지 않게
        self._list_job = None
        if self._show_job is not None:
            self._show_job.cancel()
            self._show_job = None
        for w in self.list_inner.winfo_children():
            w.destroy()
        self.rows = {}
        self.dots = {}
        self._packed = set()
        self._empty = None
        self._list_key = key
        # 담을지 말지는 **만들기 시작할 때의 거르기**로 정한다. 만드는 중에
        # 거르기를 바꾸면 남은 줄이 새 기준으로 끝에 붙어서 순서가 섞인다.
        # 바뀐 거르기는 _show_rows 가 다 만든 뒤에 맞춘다.
        # 타입 · 분류 · 찾는 말에 가려진 줄도 (담지 않고) 만들어 둔다 - 예전에는 '가진 것만' 만 보고
        # 나머지를 rest 로 돌려서, 거르기를 건 채 다시 그리면 가려진 가진 줄은 아예 안 만들어졌다 (2.2.1).
        vis = self._visible()
        self._build_vis = set(t["no"] for t in vis)
        rest = [t for t in self.tms if t["no"] not in self._build_vis]
        if not vis:
            self._show_empty(True)
        self._list_job = U.Chunked(self.win, vis + rest, self._row)

    def _wanted(self, t):
        return t["no"] in self._build_vis

    def _row(self, t):
        have = bool(t.get("have"))
        # 고름은 만들 때 칠한다. 다 만들고 358줄을 다시 칠하지 않는다.
        on = (t["no"] == self.no)
        bg = U.ACCENT_SOFT if on else U.BG
        f = tk.Frame(self.list_inner, bg=bg, height=ROW_H)
        f.pack_propagate(False)
        no = tk.Label(f, text="%03d" % t["no"], bg=bg,
                      fg=U.FG_FAINT if have else U.LINE2,
                      font=U.FONT_XS, width=4, anchor="w")
        no.pack(side="left", padx=(12, 4))
        nm = tk.Label(f, text=t["kr"], bg=bg,
                      fg=U.ACCENT_TEXT if on else (U.FG if have else U.FG_FAINT),
                      font=U.FONT if have else U.FONT_S, anchor="w")
        nm.pack(side="left")
        if t["no"] in self.fresh:
            self._add_dot(t["no"], f, nm, bg)
        ty = tk.Label(f, text=TYPE_KR.get(t["type"], t["type"]), bg=bg,
                      fg=U.FG_FAINT if have else U.LINE2,
                      font=U.FONT_XS, anchor="e")
        ty.pack(side="right", padx=(0, 12))
        # 358개를 훑을 때 타입만으로는 쓸 만한지 모른다. 공격이 높은
        # 포켓몬을 키우는 사람에게 특수기 기술머신은 소용이 없다.
        ct = tk.Label(f, text=CAT_KR.get(t["cat"], t["cat"]), bg=bg,
                      fg=MT.cat_color(t) if have else U.LINE2,
                      font=U.FONT_XS, anchor="e")
        ct.pack(side="right", padx=(0, 8))
        self.rows[t["no"]] = (f, no, nm, ty, ct, have)
        if have:
            for w in (f, no, nm, ty, ct):
                w.bind("<Button-1>", lambda _e, n=t["no"]: self.pick(n))
        # 보일 줄부터 차례로 만들므로 끝에 담으면 순서가 맞는다.
        if self._wanted(t):
            f.pack(fill="x")
            self._packed.add(t["no"])

    def _show_rows(self):
        """거르기를 바꿨다. 줄은 그대로 두고 담았다 뺐다만 한다.

        **보이던 줄은 건드리지 않는다.** 다 빼고 다시 담으면 계속 보일 줄까지
        숨었다 나타나며 깜빡인다. 안 보일 줄만 빼고, 새로 보일 줄은 제자리
        (순서상 바로 앞 줄의 뒤)에 끼운다.

        **새로 담는 것도 나눠 한다.** 줄을 다시 만들지 않아도, 처음 화면에
        나오는 줄은 창을 새로 붙이느라 한 줄에 몇 ms 씩 든다. '전부' 로
        바꾸면 239줄이라 한 번에 담으면 0.7~1.6초 멈췄다. 첫 화면만큼 먼저
        담고 나머지는 이어서 담는다. 도중에 또 바꾸면 남은 것은 버린다 -
        담긴 줄은 늘 고른 차례(정렬)라 거기서부터 다시 맞추면 된다. 정렬을 바꾸면 _resort.
        """
        if self._list_job is not None and self._list_job.pending:
            # 아직 안 만든 줄이 있다. 끼울 자리를 찾으려면 다 있어야 한다.
            self._list_job.flush()
        if self._show_job is not None:
            self._show_job.cancel()
            self._show_job = None
        want = [t["no"] for t in self._visible() if t["no"] in self.rows]
        wanted = set(want)
        for n in [n for n in self._packed if n not in wanted]:
            self.rows[n][0].pack_forget()
            self._packed.discard(n)
        first_kept = next((n for n in want if n in self._packed), None)
        adds = []
        prev = None
        for n in want:
            if n not in self._packed:
                adds.append((n, prev))
            prev = n
        self._show_empty(not want)
        # 스크롤 영역을 줄어든 목록에 맞춘다 (영역이 줄면 Tk 가 보던 자리를 그 안으로 당겨 온다). 아래로 굴린 채
        # 거르면 목록 틀이 통째로 보는 자리 위로 올라가 화면에서 내려지고 크기도 안 바뀌어서 <Configure> 가 안 온다 -
        # 그래서 기다리지 않고 부른다. 안 그러면 빈 칸만 보이고 그 뒤로 거르기를 바꿔도 계속 빈 화면이었다 (11/09 게시판 #500).
        self.list_canvas.scroll_fit.schedule()
        if adds:
            self._show_job = U.Chunked(
                self.win, adds, lambda a: self._pack_row(a[0], a[1], first_kept))

    def _pack_row(self, n, prev, first_kept):
        """n 번 줄을 제자리에 담는다. prev 는 순서상 바로 앞 줄(이미 담겼다)."""
        f = self.rows[n][0]
        if prev is not None:
            f.pack(fill="x", after=self.rows[prev][0])
        elif first_kept is not None:
            f.pack(fill="x", before=self.rows[first_kept][0])
        else:
            f.pack(fill="x")
        self._packed.add(n)

    def _show_empty(self, on):
        if on:
            if self._empty is None:
                self._empty = tk.Label(
                    self.list_inner, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S,
                    justify="left", wraplength=LIST_W - 50)
            # 찾는 말에 맞는 것이 없으면 그렇다고 (2.2.1, 게시판 #458). 긴 말은 칸 폭에서 접는다.
            self._empty.configure(text=self._nomatch_note()
                                  or "아직 하나도 없습니다.\n포켓몬을 잡으면 가끔 나옵니다.")
            self._empty.pack(anchor="w", padx=16, pady=16)
        elif self._empty is not None:
            self._empty.pack_forget()

    def _mark(self, n):
        """n 번 줄을 고름에 맞춰 칠한다."""
        got = self.rows.get(n)
        if got is None:
            return
        f, no, nm, ty, ct, have = got
        on = (n == self.no)
        bg = U.ACCENT_SOFT if on else U.BG
        for w in (f, no, nm, ty, ct):
            w.configure(bg=bg)
        if n in self.dots:
            self.dots[n].configure(bg=bg)
        nm.configure(fg=U.ACCENT_TEXT if on
                     else (U.FG if have else U.FG_FAINT))

    # ---------------- 새 기술머신의 노란 점 ----------------
    def _add_dot(self, n, f, nm, bg):
        """n 번 줄의 이름 앞에 노란 점. 누르면 그 줄을 누른 것과 같다."""
        dot = tk.Label(f, text="●", bg=bg, fg=U.ACCENT, font=U.FONT_XS)
        dot.pack(side="left", before=nm, padx=(0, 4))
        dot.bind("<Button-1>", lambda _e: self.pick(n))
        self.dots[n] = dot

    def _paint_fresh(self):
        """점을 지금의 '안 본 것' 에 맞춘다 (다시 읽었을 때). 아래 줄의 단추도."""
        for n in [n for n in self.dots if n not in self.fresh]:
            try:
                self.dots.pop(n).destroy()
            except tk.TclError:
                pass
        for n in self.fresh:
            got = self.rows.get(n)
            if got is not None and n not in self.dots:
                f, _no, nm = got[0], got[1], got[2]
                self._add_dot(n, f, nm, f.cget("bg"))
        if self.fresh:
            self.fresh_btn.configure(text="새 기술머신 %d개" % len(self.fresh))
            if not self.fresh_btn.holder.winfo_manager():
                self.fresh_btn.pack(side="right", padx=(0, 4), pady=5)
        else:
            self.fresh_btn.pack_forget()

    def _seen(self, n):
        """n 번을 봤다. 점을 끄고 서버에 적는다 (실패해도 다음에 또 뜰 뿐이다)."""
        if n not in self.fresh:
            return
        self.fresh.discard(n)
        self._seen_here.add(n)
        self._paint_fresh()
        note = getattr(self.app, "note_tms", None)
        if note:
            note(len(self.fresh), reload=False)
        api = self.app.api
        U.run_async(self.root, lambda: api.tms_seen([n]), lambda _r, _e: None)

    def next_fresh(self):
        """다음 새 기술머신으로 가서 고른다. 거르기 · 찾는 말에 가려져 있으면 그것을 푼다."""
        if not self.fresh:
            return
        n = min(self.fresh)
        if self.f_type or self.f_cat or self.tm_q.get():
            vis = set(t["no"] for t in self._visible())
            if n not in vis:
                self._set_type(None)
                self._set_cat(None)
                self.tm_q.set("")           # 찾는 말도 지운다 (2.2.1, 게시판 #458)
        self.pick(n)
        self._scroll_to(n)

    def _scroll_to(self, n):
        """n 번 줄이 목록 가운데쯤 오게 굴린다."""
        for job in (self._list_job, self._show_job):
            if job is not None and job.pending:
                job.flush()              # 아직 안 담은 줄이 있으면 자리가 안 나온다
        got = self.rows.get(n)
        if got is None:
            return
        try:
            self.list_inner.update_idletasks()
            total = max(self.list_inner.winfo_height(), 1)
            view = self.list_canvas.winfo_height()
            y = got[0].winfo_y() - max(0, (view - ROW_H) // 2)
            self.list_canvas.yview_moveto(max(0.0, y / float(total)))
        except tk.TclError:
            pass

    def pick(self, no):
        prev, self.no = self.no, no
        self.mon_id = None
        if (no not in self.rows and self._list_job is not None
                and self._list_job.pending):
            self._list_job.flush()      # 아직 안 만든 줄이면 먼저 다 만든다
        # 바뀐 두 줄만 칠한다. 고른 줄은 늘 하나다.
        for n in set((prev, no)):
            self._mark(n)
        self._seen(no)                  # 새 기술머신이었으면 이제 봤다 (1.11.0)
        self._paint_detail()

    # ---------------- 오른쪽 ----------------
    def _cur(self):
        for t in self.tms:
            if t["no"] == self.no:
                return t
        return None

    def _move(self, t):
        """이 기술머신이 가르치는 기술. 도감이 없으면 빈 것."""
        dex = getattr(self.app, "dex", None)
        if dex is None or not t.get("move"):
            return {}
        try:
            return dex.move(t["move"]) or {}
        except Exception:                                   # noqa: BLE001
            return {}

    def _paint_detail(self):
        # 세대를 올린다. 전에 물어 둔 답(배울 포켓몬·도트)이 늦게 와도
        # 새로 그린 목록에 섞이지 않는다. 같은 기술머신을 두 번 눌러도 그렇다.
        self._mon_gen += 1
        if self._mon_job is not None:
            self._mon_job.cancel()
            self._mon_job = None
        self._clear_mons()
        self._learners = None
        self._mon_none = None
        t = self._cur()
        self._paint_move(t)
        if t:
            self._fill_mons(t)

    def move_lines(self, t):
        """(제목, 타입·분류·위력… 한 줄, 설명) - 고른 기술머신이 없으면 None."""
        if not t:
            return None
        md = self._move(t)
        bits = [TYPE_KR.get(t["type"], t["type"]),
                CAT_KR.get(t["cat"], t["cat"])]
        # 위력·명중·PP 는 도감에서 온다. 없으면 타입과 분류만 적는다.
        bits += MT.stat_bits(md, with_cat=False) if md else []
        return t["label"], MT.SEP.join(b for b in bits if b), (MT.desc(md) if md else "")

    def _clear_mons(self):
        for w in self.mon_inner.winfo_children():
            w.destroy()
        self.mon_rows = {}

    def _paint_move(self, t):
        got = self.move_lines(t)
        if not got:
            self.title_lbl.configure(text="기술머신을 고르세요")
            self.sub_lbl.configure(text="")
            self.desc_lbl.configure(text="")
            return
        title, sub, desc = got
        self.title_lbl.configure(text=title)
        self.sub_lbl.configure(text=sub)
        self.desc_lbl.configure(text=desc)

    def _fill_mons(self, t):
        """이 기술머신을 배울 수 있는 내 포켓몬을 채운다.

        **서버에 한 번만 묻는다.** 마리마다 물어보면 예순 마리를 가진
        사람은 기술머신을 하나 고를 때마다 예순 번을 두드린다.
        """
        gen = self._mon_gen
        # 묻는 동안 칸이 비어 있으면 '배울 포켓몬이 없다' 로 읽힌다.
        self._mons_note("불러오는 중...")

        def work():
            return self.app.api.tm_learners(t["no"])

        def done(r, err):
            if not self.alive or gen != self._mon_gen or self._cur() is not t:
                return
            self._mons_note(None)
            if err:
                return self.say("포켓몬을 불러오지 못했습니다. %s" % err, U.RED)
            rows = (r or {}).get("learners") or []
            self._learners = rows
            if not rows:
                return self._mons_note("이 기술머신을 배울 수 있는 포켓몬이 없습니다.")
            self._thumbs(rows, t, gen)
            self._arrange_mons()

        U.run_async(self.root, work, done)

    def _mons_note(self, text):
        """오른쪽 목록 자리의 안내 글 ('불러오는 중...' · '없습니다'). None 이면 걷는다."""
        old = getattr(self, "_mons_wait", None)
        if old is not None:
            try:
                old.destroy()
            except tk.TclError:
                pass
            self._mons_wait = None
        if text:
            self._mons_wait = tk.Label(self.mon_inner, text=text, bg=U.BG2,
                                       fg=U.FG_FAINT, font=U.FONT_S)
            self._mons_wait.pack(anchor="w", padx=8, pady=12)

    def _arrange_mons(self):
        """오른쪽 줄을 찾는 말·고른 순서대로 담는다 (self.find, 1.13.1).

        **줄은 마리마다 한 번만 만든다.** 찾는 말을 칠 때마다 줄을 부수고 새로 만들면 수백 마리에서
        글자마다 멈춘다. 이미 만든 줄은 뺐다가 새 순서로 다시 담기만 하고, 아직 안 만든 줄은 담을
        차례에 만든다 (나눠 만들기, U.Chunked). 가려진 줄을 고르고 있었으면 고름을 푼다 -
        안 보이는 포켓몬에게 가르치지 않게.
        """
        if not self.alive or not self._learners:
            return                           # 아직 묻는 중이거나 배울 포켓몬이 없다 (안내가 그 자리에)
        if self._mon_job is not None:
            self._mon_job.cancel()           # 옛 순서의 남은 줄이 뒤에 붙지 않게
            self._mon_job = None
        view = self.find.view(self._learners, getattr(self.app, "dex", None))
        if self.mon_id is not None and not any(m["id"] == self.mon_id for m in view):
            self.pick_mon(None)
        self._show_mons(view)

    def _show_mons(self, view):
        """오른쪽 목록을 view(찾는 말 · 순서를 거친 배울 포켓몬) 대로 담는다."""
        for got in self.mon_rows.values():
            got[0].pack_forget()
        if self._mon_none is not None:
            self._mon_none.destroy()
            self._mon_none = None
        try:
            self.mon_canvas.yview_moveto(0)
        except tk.TclError:
            pass
        if not view:
            self._mon_none = tk.Label(self.mon_inner, text=self.find.empty_note(),
                                      bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_S)
            self._mon_none.pack(anchor="w", padx=8, pady=12)
            return
        self._mon_job = U.Chunked(self.win, view, self._place_mon)

    def _place_mon(self, m):
        got = self.mon_rows.get(m["id"])
        if got is None:
            self._mon_row(m, m.get("known"), m.get("moves") or [])     # 만들면서 담는다
        else:
            got[0].pack(fill="x", pady=1)

    def _mon_row(self, mon, known, moves):
        f = tk.Frame(self.mon_inner, bg=U.BG2, height=MON_H)
        f.pack(fill="x", pady=1)
        f.pack_propagate(False)
        # 도트는 고정 크기 칸에 넣는다 (SLOT_W 의 설명을 보라).
        slot = tk.Frame(f, bg=U.BG2, width=SLOT_W, height=MON_H)
        slot.pack(side="left", padx=(8, 4))
        slot.pack_propagate(False)
        holder = tk.Label(slot, bg=U.BG2, bd=0, padx=0, pady=0,
                          highlightthickness=0)
        holder.pack(expand=True)
        got = self.photos.get((mon.get("num"), T.skin(mon)))
        if got is not None:
            holder.configure(image=got)
        name = tk.Label(f, text="%s Lv.%s" % (mon.get("name", "?"),
                                              mon.get("level", "?")),
                        bg=U.BG2, fg=U.FG, font=U.FONT, anchor="w")
        name.pack(side="left")
        note = tk.Label(f, text="이미 배움" if known else "",
                        bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_XS, anchor="e")
        note.pack(side="right", padx=(0, 10))
        self.mon_rows[mon["id"]] = (f, holder, name, note, moves, known)
        if not known:
            for w in (f, slot, holder, name, note):
                w.bind("<Button-1>", lambda _e, i=mon["id"]: self.pick_mon(i))

    def _thumbs(self, learners, t, gen):
        """오른쪽 목록의 도트를 **한 번에** 만든다.

        예전에는 마리마다 스레드를 하나씩 띄우고(예순 마리면 예순 개),
        받은 GIF 를 Tk 스레드에서 풀었다. 22px 한 장을 보이려고 모든
        프레임을 파이썬으로 훑어서 한 마리에 25ms, 예순 마리짜리 기술머신을
        고르는 데 2.9초가 들었다.

        목록에는 첫 장만 쓰므로 첫 장만 읽고(max_frames=1), 칸에 맞춰
        줄이는 것까지(max_size) 작업 스레드 하나에서 끝낸다. Tk 스레드는
        PhotoImage 로 감싸기만 한다. 같은 종은 한 번만 만든다.
        """
        want = []
        for m in learners:
            k = (m.get("num"), T.skin(m))
            if k[0] and k not in self.photos and k not in want:
                want.append(k)
        if not want:
            return
        api = self.app.api

        def work():
            out = {}
            for num, shiny in want:
                try:
                    path = sprite_cache.ensure(api, num, shiny)
                    if not path:
                        continue
                    anim = sprites.load_animation(path, THUMB, 0.2, 2.0,
                                                  max_frames=1,
                                                  max_size=THUMB_MAX)
                    out[(num, shiny)] = sprites.to_rgba(
                        anim.frames[sprites.RIGHT][0], anim.key)
                except Exception:                          # noqa: BLE001
                    pass
            return out

        def done(imgs, err):
            if not self.alive or err or not imgs:
                return
            for k, img in imgs.items():
                if k not in self.photos:
                    try:
                        self.photos[k] = ImageTk.PhotoImage(img)
                    except Exception:                      # noqa: BLE001
                        pass
            # 그사이 다른 기술머신을 골랐으면 그 줄들은 이미 없다.
            # 만든 그림은 남겨 두고(다음에 그대로 쓴다) 줄에는 안 붙인다.
            if gen != self._mon_gen or self._cur() is not t:
                return
            self._thumbs_ready(learners)

        U.run_async(self.root, work, done)

    def _thumbs_ready(self, learners):
        """도트가 다 만들어졌다 - 이미 만든 줄에 붙인다."""
        for m in learners:
            got = self.mon_rows.get(m["id"])
            ph = self.photos.get((m.get("num"), T.skin(m)))
            if got is None or ph is None:
                continue          # 아직 안 만든 줄은 만들 때 붙는다
            try:
                got[1].configure(image=ph)
            except tk.TclError:
                pass

    def pick_mon(self, pid):
        prev, self.mon_id = self.mon_id, pid
        self._mark_mons(prev, pid)

    def _mark_mons(self, prev, pid):
        # 바뀐 두 줄만 칠한다.
        for i in set((prev, pid)):
            got = self.mon_rows.get(i)
            if got is None:
                continue
            f, holder, name, note, moves, known = got
            on = (i == pid)
            bg = U.ACCENT_SOFT if on else U.BG2
            for w in (f, holder.master, holder, name, note):
                w.configure(bg=bg)
            name.configure(fg=U.ACCENT_TEXT if on else U.FG)

    # ---------------- 가르치기 ----------------
    def teach(self):
        t = self._cur()
        if not t:
            return self.say("기술머신을 먼저 고르세요.")
        if not self.mon_id:
            return self.say("가르칠 포켓몬을 고르세요.")
        got = next((m for m in (self._learners or []) if m.get("id") == self.mon_id), None)
        moves = list(got.get("moves") or []) if got else []
        name = got.get("name", "?") if got else "포켓몬"

        forget = ""
        if len(moves) >= 4:
            pick = ask_forget(self.win, name, t["move"], moves,
                              getattr(self.app, "dex", None))
            if pick is None:
                return                       # 창을 닫았다
            if pick == "":
                return self.say("배우지 않았습니다.")
            forget = pick

        pid = self.mon_id

        def work():
            return self.app.api.tm_use(t["no"], pid, forget)

        # **끝날 때까지 창을 덮는다.** 상태줄 글씨만으로는 느린 인터넷에서 눌린
        # 건지 알 수 없었고, 15초에 끊기면 기술이 그냥 안 배워진 것처럼 보였다.
        wait = ui_loading.Overlay(self.win, "기술을 가르치는 중", slow=ui_loading.LEARN_SLOW)

        def done(r, err):
            wait.close()
            if not self.alive:
                return
            if err and not getattr(err, "status", 0):
                return self._teach_failed(t, pid, name, err)     # 응답이 안 왔다
            if err:
                return self.say("%s" % err, U.RED)              # 서버가 거절했다
            if r.get("needForget"):
                return self.say("기술이 네 개입니다. 다시 골라 주세요.")
            self._msg = (r.get("message") or "배웠다!", U.GOOD)
            self.reload()

        self.say("가르치는 중...")
        U.run_async(self.root, work, done)

    def _teach_failed(self, t, pid, name, err):
        """응답을 못 받았다. 서버에서는 배웠을 수도 있으니 먼저 확인한다."""
        wait = ui_loading.Overlay(self.win, "결과를 확인하는 중", slow=ui_loading.LEARN_SLOW)

        def done(r, e2):
            wait.close()
            if not self.alive:
                return
            row = next((m for m in (r or {}).get("learners") or [] if m.get("id") == pid), None)
            if not e2 and row and row.get("known"):
                self._msg = (natural("%s이(가) %s을(를) 배웠다!" % (name, t["kr"])), U.GOOD)
                return self.reload()
            # 고른 포켓몬은 그대로 둔다 - 바로 다시 누를 수 있게.
            self.say(natural("%s을(를) 가르치지 못했습니다. 다시 눌러 주세요. (%s)"
                             % (t["kr"], getattr(err, "message", err))), U.RED)

        U.run_async(self.root, lambda: self.app.api.tm_learners(t["no"]), done)

    # ---------------- 닫기 ----------------
    def close(self):
        self.alive = False
        for job in (self._list_job, self._show_job, self._mon_job):
            if job is not None:
                job.cancel()
        try:
            if not U.is_embedded(self.win):
                self.win.destroy()
        except Exception:                                  # noqa: BLE001
            pass
