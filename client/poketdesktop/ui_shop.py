# -*- coding: utf-8 -*-
"""프렌들리샵 — 도구를 사고파는 창.

돈이 오가는 곳이라 값은 하나도 여기서 정하지 않는다. 가격·잔고·가방은
서버가 준 것을 그대로 비추고, 사고팔 때 보내는 것도 '무엇을 몇 개' 뿐이다.
돈이 모자라거나 가진 게 없으면 서버가 400 으로 막아 주므로, 이 창이 할 일은
그 이유를 바닥 상태줄에 옮겨 적는 것뿐이다.

생김새는 ui_box 의 포켓몬 목록과 같은 꼴로 맞췄다.

    왼쪽    분류 (전체 / 몬스터볼 / 진화의돌 / 노력치 / 개체값 / 회복 / 기타)
    가운데  도구 목록 — 한 줄에 이름 · 등급 · 사는값 · 파는값 · 보유
    오른쪽  고른 도구의 설명, 개수 조절, [사기] [팔기]

effect 사전({"kind": "ev", "stat": "atk", "amount": 10})을 그대로 보여주면
아무도 못 읽는다. effect_text() 가 "공격 노력치가 10 오른다" 같은 한 줄로
바꾼다. 서버가 도구를 늘려도 여기 문장만 더하면 되도록 표로 만들어 뒀다.

등급은 색으로 읽는다. 줄 왼쪽 3px 막대와 등급 글자가 같은 색이라
목록을 훑기만 해도 귀한 물건이 눈에 걸린다 (회색 → 금색).
"""
import tkinter as tk
from tkinter import ttk

from common.korean import natural

from . import item_icons
from . import skins
from . import ui_common as U
from . import ui_loading

ROW_H = U.h(30)
CATS_W = 136
DETAIL_W = 348
ICON = 24                     # 줄 왼쪽 도구 그림 크기
# 설명 액자 안에서 줄을 접는 폭. **첫 값일 뿐이고 그린 뒤 U.wrap_to_width
# 가 실제 폭으로 다시 잡는다.**
#
# 상수로만 두면 안 맞는다. 이 칸에 세로 스크롤바가 붙으면서 안쪽이 15px
# 쯤 줄었는데 이 숫자는 그대로였다. 라벨 폭이 271인데 286에서 접으니
# **매 줄 18px 이 잘려 나갔다** - 맥에서 설명이 오른쪽에서 뭉텅 잘리던
# 것이 이것이다.
WRAP = DETAIL_W - 80
MAX_QTY = 999                 # 서버 item_routes.MAX_QTY 와 같은 값

PANEL = "#101623"             # 액자 안 (ui_box 상세와 같은 색)

# (분류 키, 보여줄 이름)
CATS = [("all", "전체"), ("held", "지닌 도구"), ("form", "폼 도구"), ("zcrystal", "Z크리스탈"), ("ball", "몬스터볼"),
        ("stone", "진화의돌"), ("ev", "노력치"), ("iv", "개체값"),
        ("misc", "기타")]

# (제목, x, 너비, 정렬)
ICON_X = 12                   # 줄 왼쪽 도구 그림 자리
COLS = [("도구", 40, 168, "w"), ("등급", 214, 64, "center"),
        ("사는 값", 284, 84, "e"), ("파는 값", 374, 72, "e"),
        ("보유", 452, 56, "center")]

RARITY_KR = {"common": "흔함", "uncommon": "조금귀함", "rare": "귀함",
             "epic": "진귀", "legendary": "전설"}
RARITY_COLOR = {"common": "#7b8399", "uncommon": U.GOOD, "rare": U.INFO,
                "epic": "#c08bff", "legendary": U.ACCENT}

STAT_KR = {"hp": "HP", "atk": "공격", "def": "방어",
           "spa": "특수공격", "spd": "특수방어", "spe": "스피드"}

# 볼의 조건. %s 자리에는 배율이 들어간다.
BALL_COND = {
    "water_or_bug": "물·벌레 타입에게 던지면 포획률 %s배",
    "low_level": "상대 레벨이 낮을수록 잘 잡힌다 (최대 %s배)",
    "many_turns": "턴이 길어질수록 잘 잡힌다 (최대 %s배)",
    "first_turn": "첫 턴에 던지면 포획률 %s배",
    "night": "밤(20시~새벽 4시)에 던지면 포획률 %s배",
    "level_gap": "내 포켓몬이 더 높은 레벨이면 최대 %s배",
    "moon_family": "달의돌로 진화하는 종에게 포획률 %s배",
    "fast_species": "스피드 종족값이 100 이상인 종에게 포획률 %s배",
    "heavy": "상대가 무거울수록 잘 잡힌다",
    "same_species_other_gender": "같은 종의 다른 성별에게 포획률 %s배",
    "asleep": "잠든 상대에게 포획률 %s배",
    "already_caught": "이미 잡아 본 종에게 포획률 %s배",
}


# ---------------------------------------------------------------- 글로 바꾸기
def won(n):
    """12345 -> '12,345'. 돈은 세 자리마다 끊어야 눈에 들어온다."""
    try:
        return "{:,}".format(int(n))
    except (TypeError, ValueError):
        return str(n)


def _num(v):
    """4.0 -> '4', 3.5 -> '3.5'. 배율에 붙는 소수점 0 이 지저분해서 지운다."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    return str(int(f)) if f == int(f) else ("%.1f" % f)


def effect_text(it):
    """effect 사전을 사람이 읽는 한 줄로 바꾼다."""
    eff = (it or {}).get("effect") or {}
    kind = eff.get("kind")

    if kind == "ball":
        mult = _num(eff.get("mult", 1.0))
        cond = eff.get("cond")
        if cond:
            fmt = BALL_COND.get(cond)
            if not fmt:
                return "특별한 조건에서 더 잘 잡힌다"
            return (fmt % mult) if "%s" in fmt else fmt
        if float(eff.get("mult", 1.0) or 1.0) > 1.0:
            return "포획률 %s배" % mult
        return "포획률은 몬스터볼과 같다"

    if kind == "ticket":
        pct = int(round(float(eff.get("chance") or 0) * 100))
        return "쓰면 %d%% 확률로 알을 받는다" % pct if pct else "쓰면 알을 받는다"

    # 랭크 시즌 보상 (1.13.1)
    if kind == "tmticket":
        if eff.get("pickType"):
            return "고른 타입의 기술머신 가운데 아직 없는 것 하나를 받는다"
        return "아직 없는 기술머신 하나를 무작위로 받는다"

    if kind == "ev":
        stat = STAT_KR.get(eff.get("stat"), eff.get("stat", ""))
        amount = int(eff.get("amount", 0) or 0)
        if amount < 0:
            return "%s 노력치가 %d 내려간다" % (stat, -amount)
        return "%s 노력치가 %d 오른다" % (stat, amount)

    if kind == "iv":
        count = int(eff.get("count", 1) or 1)
        if count >= 6:
            return "개체값 6개를 전부 31로 만든다"
        return "고른 능력 하나의 개체값을 31로 만든다"

    if kind == "level":
        return "레벨이 %d 오른다" % int(eff.get("amount", 1) or 1)

    if kind == "stone":
        names = (it or {}).get("evolves") or []
        if not names:
            return "아직 이 돌로 진화하는 포켓몬이 없다"
        return natural("%s 이(가) 진화한다" % ", ".join(names))

    if kind == "noevolve":
        return "이 표시를 켠 포켓몬은 진화하지 않는다 (다시 쓰면 풀린다)"

    if kind == "sell":
        return "팔아서 돈으로 바꾸는 물건"

    if kind == "held":
        # 본가 설명 그대로. 효과가 코드(common/held.py)에 있고 effect 사전은
        # {"kind": "held"} 뿐이라 이게 설명의 전부다.
        return (it or {}).get("desc") or "포켓몬에게 지니게 하면 배틀에서 효과가 난다"

    if kind == "form":
        # 폼 도구 (1.13). 누가 어떤 모습이 되는지는 덧말(effect_note)에 적는다.
        return (it or {}).get("desc") or "포켓몬에게 쓰면 모습이 바뀐다 (가방에서 쓴다)"

    if kind == "shiny":
        # 1.4.0 에서 이 칸이 빠져 있어서 상점 탭이 "아직 쓸 수 없는 물건" 이라고
        # 적었다. 가방에서는 멀쩡히 쓰이는데 막아 둔 것처럼 보였다.
        return "먹이면 몸 색이 바뀌어 이로치가 된다 (가방에서 포켓몬에게 쓴다)"

    # 풀숲 부스트 · 닉네임 변경권 (2.1.1) - 가방 설명과 같은 글
    if kind in ("lure", "burn"):
        from . import ui_bag
        return ui_bag.boost_text(it).rstrip(".")
    if kind == "rename":
        from . import ui_bag
        return ui_bag.RENAME_TEXT.rstrip(".") + " (가방에서 쓴다)"

    if kind == "arche":
        # 아르케의 여섯 봉인 (2.4.0) 이벤트 유물 - 상점에서 팔지 않고 선물로만 온다. 설명은 서버가 그 장 글로 채운다.
        return (it or {}).get("desc") or "고대 아르케 왕국의 유물이다 (가방에서 쓴다)"
    if kind == "place":
        # 바탕화면 도구 (시즌 7): 낡은낚싯대(연못) · 고라파덕물뿌리개(화단). 상점에서 팔지 않고 선물로만 온다.
        return (it or {}).get("desc") or "바탕화면에 꺼내 두는 도구 (가방에서 쓴다)"
    return "아직 쓸 수 없는 물건"


def effect_note(it):
    """설명 아래에 작게 붙는 덧말. 없으면 빈 글자."""
    eff = (it or {}).get("effect") or {}
    kind = eff.get("kind")
    if kind == "ball" and (it or {}).get("note"):
        # 볼은 종류마다 쓸모가 다르다. 조건을 아는 서버가 만들어 보낸
        # 한 줄을 그대로 쓴다("밤에 잘 통한다" 같은).
        return it["note"]
    note = eff.get("note") or ""
    if kind == "form":
        # 누가 어떤 모습이 되는지 (가방 설명과 같은 줄)
        from . import ui_bag
        return ui_bag.form_note(it or {})
    if (it or {}).get("heldNote"):
        # 지녔을 때 실제로 몇 배인지 (본가 설명에는 숫자가 없다). 설명과 같은 글이면 빈 글자 (ui_bag.held_note)
        from . import ui_bag
        return ui_bag.held_note(it)
    if kind in ("lure", "burn"):
        from . import ui_bag
        return ui_bag.boost_note(it)
    if kind == "rename":
        from . import ui_bag
        return ui_bag.RENAME_NOTE
    if kind == "shiny":
        note = note or "랭크 시즌 보상으로만 받는다. 겉모습만 바뀌고 능력은 그대로다"
    elif kind == "iv":
        note = note or "레벨이 어느 정도 오른 포켓몬만 단련할 수 있다"
    elif kind == "ev":
        note = note or "능력 하나에 252, 전부 합쳐 510 까지"
    elif kind == "stone" and not (it or {}).get("evolves"):
        note = note or ""
    return note


def _err(e):
    return natural(getattr(e, "message", None) or str(e))


# ---------------------------------------------------------------- 목록 한 줄
class Row(object):
    """도구 목록 한 줄. 아래에 금 하나.

    place 로 칸을 잡고, 마우스가 올라오거나 골라지면 바탕색을 칠한다. 왼쪽 3px 막대는 등급 색이다.

    **줄 하나가 여러 도구를 돌아가며 보여 준다** (U.VirtualList - 화면에 보이는 만큼만 만든다).
    무엇을 보여 줄지는 bind 가 정하고, 가진 개수와 고름은 상점 창(win)의 값을 읽는다.
    """

    def __init__(self, parent, win):
        self.win = win
        self.it = None
        self.iid = None
        self.have = 0
        self.selected = False
        self.base = U.BG
        self.rare = U.FG_FAINT

        self.f = tk.Frame(parent, bg="#181d2a")          # 아래 한 줄이 금으로 남는다
        self.body = tk.Frame(self.f, bg=self.base, cursor="hand2")
        self.body.place(x=0, y=0, relwidth=1.0, height=ROW_H)
        self.mark = tk.Frame(self.body, bg=self.rare, width=3)
        self.mark.place(x=0, y=0, relheight=1.0)

        self.cells = []
        # 도구 그림. 아직 안 받았으면 비워 둔다 (bind 가 채우거나 걷는다).
        self.icon = tk.Label(self.body, bg=self.base, bd=0)
        self.icon.place(x=ICON_X, rely=0.5, anchor="w", width=24, height=24)
        self.cells.append(self.icon)
        self.name_cell = self._cell(COLS[0], U.FONT_S)
        self.rare_cell = self._cell(COLS[1], U.FONT_XS)
        self.cost_cell = self._cell(COLS[2], U.FONT_XS)
        self.sell_cell = self._cell(COLS[3], U.FONT_XS)
        self.have_cell = self._cell(COLS[4], U.FONT_XS)

        for w in [self.body] + self.cells:
            w.bind("<Button-1>", self._click)
            w.bind("<Enter>", self._hover_in)
            w.bind("<Leave>", self._hover_out)

    def _cell(self, col, font):
        _title, x, w, anchor = col
        lb = tk.Label(self.body, text="", bg=self.base, fg=U.FG, font=font, anchor=anchor)
        lb.place(x=x, y=0, width=w, relheight=1.0)
        self.cells.append(lb)
        return lb

    def bind(self, it):
        self.it = it
        self.iid = it["id"]
        self.rare = RARITY_COLOR.get(it.get("rarity"), U.FG_FAINT)
        ph = item_icons.photo(self.iid, ICON)
        self.icon.configure(image=ph if ph is not None else "")
        self.icon.image = ph              # 참조를 놓으면 tk 가 그림을 지운다
        self.name_cell.configure(text=it.get("kr", self.iid))
        self.rare_cell.configure(text=RARITY_KR.get(it.get("rarity"), "-"), fg=self.rare)
        buyable = bool(it.get("buyable")) and int(it.get("cost") or 0) > 0
        self.cost_cell.configure(text=won(it.get("cost")) if buyable else "안 판다",
                                 fg=U.FG_DIM if buyable else U.FG_FAINT)
        sell = int(it.get("sell") or 0)
        self.sell_cell.configure(text=won(sell) if sell else "—",
                                 fg=U.FG_DIM if sell else U.FG_FAINT)
        n = self.have = int(self.win.bag.get(self.iid, 0) or 0)
        self.have_cell.configure(text=("%d개" % n) if n else "—",
                                 fg=U.ACCENT if n else U.FG_FAINT)
        self.selected = (self.iid == self.win.sel)
        self._look()

    def _click(self, _e):
        if self.iid is not None:
            self.win.select(self.iid)

    def _paint(self, bg, mark):
        self.body.configure(bg=bg)
        self.mark.configure(bg=mark)
        for w in self.cells:
            w.configure(bg=bg)

    def _look(self):
        if self.selected:
            self._paint("#2b2417", U.ACCENT)
            self.name_cell.configure(fg=U.ACCENT_TEXT, font=U.FONT_B)
        else:
            self._paint(self.base, self.rare)
            self.name_cell.configure(fg=U.FG, font=U.FONT_S)

    def _hover_in(self, _e):
        if not self.selected:
            self._paint(U.BG2, self.rare)

    def _hover_out(self, _e):
        if not self.selected:
            self._paint(self.base, self.rare)


# ---------------------------------------------------------------- 창
@skins.skinnable
class ShopWindow(object):
    def __init__(self, root, app, parent=None):
        self.root = root
        self.app = app
        self.items = []
        self.bag = {}
        self.money = 0
        self.sell_rate = 0.5
        self.capsule = None      # 랜덤 캡슐 띠 (2.1.2, 서버 /api/shop 의 capsule - 옛 서버면 None)
        self.capsule_banner = None
        self._banner_before = None   # 띠를 이 위젯 앞에 (머리와 몸통 사이)
        self._wait = None        # 불러오는 중 표시
        self.cat_btns = {}
        self.sel = None
        self.cat = "all"
        self.qty = 1
        self.busy = False

        # parent 가 있으면 탭 안의 한 칸으로, 없으면 지금까지처럼 창으로.
        self.win = U.panel(parent, root, "포스크탑 — 프렌들리샵",
                           1020, 664, 980, 600, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)
        if not U.is_embedded(self.win):
            # 탭으로 들어갈 때는 허브가 이미 걸어 두었다.
            U.install_wheel(self.win)

        self._build()
        self.reload()

    # 화면 테마(skins/)는 _build 와 칠하는 자리(_show_items · _repaint_rows · _paint_* · show_detail …)만 갈아 끼운다.
    def _build(self):
        self._header()
        self._bottom()

        body = tk.Frame(self.win, bg=U.BG)
        body.pack(fill="both", expand=True)
        self._banner_before = body           # 랜덤 캡슐 띠 (2.1.2)는 상점을 받은 뒤 머리와 몸통 사이에
        self._cats(body)
        self._detail(body)      # 오른쪽을 먼저 잡아야 가운데가 남은 폭을 다 먹는다
        self._list(body)

    # ---------------- 머리 ----------------
    def _header(self):
        h = tk.Frame(self.win, bg=U.BG2, height=U.h(68))
        h.pack(fill="x")
        h.pack_propagate(False)
        inner = tk.Frame(h, bg=U.BG2)
        inner.pack(fill="both", expand=True, padx=16)

        cv = tk.Canvas(inner, width=28, height=28, bg=U.BG2,
                       highlightthickness=0, bd=0)
        cv.pack(side="left", pady=20)
        cv.create_oval(2, 2, 26, 26, fill="#f4f6fb", outline=U.INK, width=3)
        cv.create_arc(2, 2, 26, 26, start=0, extent=180, fill=U.RED,
                      outline=U.INK, width=3)
        cv.create_rectangle(2, 12, 26, 16, fill=U.INK, outline="")
        cv.create_oval(10, 10, 18, 18, fill="#f4f6fb", outline=U.INK, width=2)

        title = tk.Frame(inner, bg=U.BG2)
        title.pack(side="left", padx=(12, 0))
        tk.Label(title, text="프렌들리샵", bg=U.BG2, fg=U.FG,
                 font=(U.FAMILY_BLACK, U.pt(15))).pack(anchor="w")
        self.sub = tk.Label(title, text="", bg=U.BG2, fg=U.FG_FAINT,
                            font=U.FONT_XS)
        self.sub.pack(anchor="w")

        U.ghost_button(inner, "새로고침", self.reload,
                       height=32).pack(side="right", pady=18)

        # 소지금은 이 창에서 가장 큰 글씨다. 사고팔 때마다 바로 갈아 끼운다.
        wallet = U.framed(inner, bg=U.INK, border=U.LINE)
        wallet.pack(side="right", padx=(0, 12), pady=15)
        tk.Label(wallet, text="소지금", bg=U.INK, fg=U.FG_FAINT,
                 font=U.FONT_XS).pack(side="left", padx=(13, 9), pady=6)
        self.money_lb = tk.Label(wallet, text="0", bg=U.INK, fg=U.ACCENT,
                                 font=(U.FAMILY_BLACK, U.pt(17)))
        self.money_lb.pack(side="left")
        tk.Label(wallet, text="원", bg=U.INK, fg=U.ACCENT_TEXT,
                 font=U.FONT_S).pack(side="left", padx=(4, 14), pady=(0, 2))

        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

        # **돈 버는 법을 여기서 알려 준다.** 이 게임에서 돈이 생기는 곳은
        # 배틀 상금과 도구 판매 둘뿐인데, 상점에 들어와서 가격만 보면
        # '살 돈이 없다' 까지만 알고 나가게 된다. 살 때든 아니든 늘
        # 보이도록 머리 바로 아래 한 줄로 둔다.
        tip = tk.Frame(self.win, bg=U.INK)
        tip.pack(fill="x")
        # 라벨을 셋으로 나눠 '가방' 만 색을 준다. **padx 를 0 으로 박아야
        # 한다** - Label 은 기본으로 양옆에 1px 씩 두는데, 그게 붙어서
        # '가방 에서' 처럼 한 칸 띈 것으로 읽힌다.
        tk.Label(tip, text="돈이 모자라면 ", bg=U.INK, fg=U.FG_FAINT,
                 font=U.FONT_XS, padx=0, bd=0,
                 highlightthickness=0).pack(side="left", padx=(16, 0),
                                            pady=6)
        tk.Label(tip, text="가방", bg=U.INK, fg=U.ACCENT,
                 font=U.FONT_XS, padx=0, bd=0,
                 highlightthickness=0).pack(side="left", pady=6)
        tk.Label(tip, text="에서 안 쓰는 도구를 팔아 보세요."
                          "   랜덤 대전에서 이겨도 돈이 들어옵니다.",
                 bg=U.INK, fg=U.FG_FAINT,
                 font=U.FONT_XS, padx=0, bd=0,
                 highlightthickness=0).pack(side="left", pady=6)
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

    # ---------------- 바닥 ----------------
    def _bottom(self):
        U.dot_footer(self.win, 1020,
                     "가격은 정식 도감 기준 · 도구는 포켓몬 관리 창에서 쓴다"
                     ).pack(fill="x", side="bottom")
        self.status = U.status_line(self.win, "", U.FG_FAINT)
        self.status.pack(fill="x", side="bottom")
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x", side="bottom")

    def say(self, msg, color=U.GOOD):
        U.set_status(self.status, natural(msg or ""), color)

    # ---------------- 분류 ----------------
    def _cats(self, parent):
        p = tk.Frame(parent, bg=U.BG2, width=CATS_W)
        p.pack(side="left", fill="y")
        p.pack_propagate(False)
        tk.Frame(p, bg=U.LINE2, width=2).place(relx=1.0, x=-2, y=0, relheight=1.0)

        U.marker_label(p, "분류", bg=U.BG2).pack(anchor="w", padx=14, pady=(15, 9))
        for key, label in CATS:
            b = tk.Label(p, text=label, bg=U.BG2, fg=U.FG_DIM, font=U.FONT_S,
                         anchor="w", padx=11, pady=7, cursor="hand2")
            b.pack(fill="x", padx=(10, 12), pady=1)
            b.bind("<Button-1>", lambda e, k=key: self.set_cat(k))
            b.bind("<Enter>", lambda e, k=key: self._cat_hover(k, True))
            b.bind("<Leave>", lambda e, k=key: self._cat_hover(k, False))
            self.cat_btns[key] = b
        self._paint_cats()

    def _cat_hover(self, key, on):
        if key == self.cat:
            return
        self.cat_btns[key].configure(bg=U.BG3 if on else U.BG2,
                                     fg=U.FG if on else U.FG_DIM)

    def _paint_cats(self):
        for key, w in self.cat_btns.items():
            on = (key == self.cat)
            w.configure(bg=U.ACCENT_SOFT if on else U.BG2,
                        fg=U.ACCENT_TEXT if on else U.FG_DIM,
                        font=U.FONT_B if on else U.FONT_S)

    def _paint_cat_counts(self):
        """분류마다 몇 개인지 이름 뒤에 적는다."""
        for key, label in CATS:
            n = len(self.items) if key == "all" else \
                len([i for i in self.items if i.get("cat") == key])
            self.cat_btns[key].configure(text="%s  %d" % (label, n))

    def set_cat(self, key):
        self.cat = key
        self._paint_cats()
        self.render()

    # ---------------- 목록 ----------------
    def _list(self, parent):
        wrap = tk.Frame(parent, bg=U.BG)
        wrap.pack(side="left", fill="both", expand=True)

        bar = tk.Frame(wrap, bg=U.BG2, height=U.h(46))
        bar.pack(fill="x")
        bar.pack_propagate(False)
        U.marker_label(bar, "이름으로 찾기", bg=U.BG2).pack(side="left",
                                                       padx=(14, 9))
        self.q = tk.StringVar()
        box = U.entry(bar, self.q, width=16)
        box.pack(side="left", pady=6)
        self.found = tk.Label(bar, text="", bg=U.BG2, fg=U.FG_FAINT,
                              font=U.FONT_XS)
        self.found.pack(side="right", padx=16)
        self.q.trace_add("write", lambda *a: self.render())
        tk.Frame(wrap, bg=U.LINE2, height=U.h(2)).pack(fill="x")

        head = tk.Frame(wrap, bg=U.INK, height=U.h(26))
        head.pack(fill="x")
        head.pack_propagate(False)
        for title, x, w, anchor in COLS:
            tk.Label(head, text=title, bg=U.INK, fg=U.FG_FAINT, font=U.FONT_XS,
                     anchor=anchor).place(x=x, y=0, width=w, relheight=1.0)
        tk.Frame(wrap, bg=U.LINE, height=U.h(2)).pack(fill="x")

        # **보이는 줄만 만든다** (U.VirtualList). 도구가 200종이 넘어도 위젯은 화면만큼이다 -
        # 줄을 전부 만들어 두던 때는 분류를 바꾸거나 굴릴 때마다 그 줄을 다 옮기느라 끊겼다.
        self.vl = U.VirtualList(wrap, {"item": (ROW_H + U.h(1), lambda p: Row(p, self))}, bg=U.BG)
        self.vl.pack(fill="both", expand=True)
        self.canvas = self.vl.canvas
        # 맞는 게 없을 때의 한 줄. 목록 위에 겹쳐 놓았다 걷는다.
        self._nomatch = tk.Label(self.canvas, text="찾는 도구가 없습니다.",
                                 bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S)

    # ---------------- 상세 ----------------
    def _detail(self, parent):
        d = tk.Frame(parent, bg=U.BG2, width=DETAIL_W)
        d.pack(side="right", fill="y")
        d.pack_propagate(False)
        tk.Frame(d, bg=U.LINE2, width=2).place(x=0, y=0, relheight=1.0)

        # 이 칸은 세로로 길다 - 이름, 태그, 설명, 값 세 칸, 개수, 빠른 수량,
        # 사기/팔기, 맨 아래 안내까지 들어간다. 노트북처럼 세로가 짧은
        # 화면에서는 아래가 그냥 잘려서 사기 단추가 안 보였다. 목록 쪽과
        # 똑같이 굴릴 수 있게 한다 (포켓몬 관리 창의 상세칸과 같은 방식).
        holder = tk.Frame(d, bg=U.BG2)
        holder.pack(fill="both", expand=True)
        self.d_canvas = tk.Canvas(holder, bg=U.BG2, highlightthickness=0, bd=0)
        dsb = ttk.Scrollbar(holder, orient="vertical",
                            command=self.d_canvas.yview)
        self.d_canvas.configure(yscrollcommand=dsb.set)
        dsb.pack(side="right", fill="y")
        self.d_canvas.pack(side="left", fill="both", expand=True)

        outer = tk.Frame(self.d_canvas, bg=U.BG2)
        self._dwin = self.d_canvas.create_window((0, 0), window=outer,
                                                 anchor="nw")
        # 캔버스 너비에 맞춰 안쪽도 같이 늘린다. 안 하면 폭이 1px 로 남는다.
        self.d_canvas.bind("<Configure>", lambda e: self.d_canvas.itemconfigure(
            self._dwin, width=e.width))
        outer.bind("<Configure>", lambda e: self.d_canvas.configure(
            scrollregion=self.d_canvas.bbox("all")))
        U.scrollable(self.d_canvas, 60)

        p = tk.Frame(outer, bg=U.BG2)
        p.pack(fill="both", expand=True, padx=(17, 15), pady=14)

        head = tk.Frame(p, bg=U.BG2)
        head.pack(fill="x")
        self.d_icon = tk.Label(head, bg=U.BG2, bd=0)
        self.d_icon.pack(side="left", padx=(0, 10))
        self.d_name = tk.Label(head, text="도구를 고르세요", bg=U.BG2, fg=U.FG_FAINT,
                               font=(U.FAMILY_BLACK, U.pt(16)), anchor="w")
        self.d_name.pack(side="left", fill="x", expand=True)
        self.d_en = tk.Label(p, text="", bg=U.BG2, fg=U.FG_FAINT,
                             font=U.FONT_XS, anchor="w")
        self.d_en.pack(fill="x", pady=(2, 0))
        self.d_tags = tk.Frame(p, bg=U.BG2)
        self.d_tags.pack(anchor="w", pady=(9, 0))

        eff = U.framed(p, bg=PANEL, border=U.LINE)
        eff.pack(fill="x", pady=(12, 0))
        self.d_eff = tk.Label(eff, text="", bg=PANEL, fg=U.FG, font=U.FONT_S,
                              wraplength=WRAP, justify="left", anchor="w")
        self.d_eff.pack(fill="x", padx=13, pady=(12, 0))
        U.wrap_to_width(self.d_eff, pad=4)
        self.d_note = tk.Label(eff, text="", bg=PANEL, fg=U.FG_FAINT,
                               font=U.FONT_XS, wraplength=WRAP, justify="left",
                               anchor="w")
        self.d_note.pack(fill="x", padx=13, pady=(5, 12))
        U.wrap_to_width(self.d_note, pad=4)

        price = tk.Frame(p, bg=U.BG2)
        price.pack(fill="x", pady=(12, 0))
        self.d_cost = self._price_cell(price, "사는 값", 0)
        self.d_sell = self._price_cell(price, "파는 값", 1)
        self.d_have = self._price_cell(price, "보유", 2)

        U.marker_label(p, "개수", bg=U.BG2).pack(anchor="w", pady=(15, 7))
        qrow = tk.Frame(p, bg=U.BG2)
        qrow.pack(fill="x")
        U.ghost_button(qrow, "-", lambda: self.add_qty(-1),
                       height=36).pack(side="left")
        self.qty_lb = tk.Label(qrow, text="1", bg=U.INK, fg=U.FG,
                               font=(U.FAMILY_BLACK, U.pt(14)), highlightthickness=2,
                               highlightbackground=U.LINE, highlightcolor=U.LINE)
        self.qty_lb.pack(side="left", fill="both", expand=True, padx=8, pady=2)
        U.ghost_button(qrow, "+", lambda: self.add_qty(1),
                       height=36).pack(side="left")

        quick = tk.Frame(p, bg=U.BG2)
        quick.pack(fill="x", pady=(8, 0))
        for i, n in enumerate((1, 10, 99)):
            U.ghost_button(quick, str(n), lambda v=n: self.set_qty(v), height=30
                           ).pack(side="left", fill="x", expand=True,
                                  padx=(0, 0 if i == 2 else 7))

        self.total = tk.Label(p, text="", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_S,
                              anchor="w")
        self.total.pack(fill="x", pady=(11, 0))

        brow = tk.Frame(p, bg=U.BG2)
        brow.pack(fill="x", pady=(12, 0))
        self.btn_buy = U.PushButton(brow, "사기", self.do_buy, height=42)
        self.btn_buy.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.btn_sell = U.ghost_button(brow, "팔기", self.do_sell, height=42)
        self.btn_sell.pack(side="left", fill="x", expand=True)
        self._paint_buttons()

    def _price_cell(self, parent, title, col):
        """사는 값 / 파는 값 / 보유 를 담는 작은 액자 하나."""
        box = U.framed(parent, bg=PANEL, border=U.LINE)
        # **셋에 똑같이 padx 를 준다.** 앞 두 칸에만 주면 그 칸만 6px 씩
        # 좁아진다 - 102/102/85 가 나와서 '보유' 만 눌려 보였다.
        # 마지막 칸 오른쪽 6px 은 그냥 여백으로 둔다. 셋이 같은 편이 낫다.
        box.grid(row=0, column=col, sticky="nsew", padx=(0, 6))
        parent.grid_columnconfigure(col, weight=1, uniform="price")
        tk.Label(box, text=title, bg=PANEL, fg=U.FG_FAINT,
                 font=U.FONT_XS).pack(pady=(8, 0))
        val = tk.Label(box, text="—", bg=PANEL, fg=U.FG, font=U.FONT_NUM)
        val.pack(pady=(1, 9))
        return val

    # ---------------- 데이터 ----------------
    def reload(self):
        # 세션이 끊기면 app.api 가 None 이 된다. 그대로 .shop 을 꺼내면
        # tk 스레드에서 AttributeError 가 터져 창이 아니라 프로그램이 죽는다.
        api = self.app.api
        if api is None:
            return self.say("로그인이 필요합니다.", U.DANGER)
        self.say("상점을 불러오는 중...", U.FG_FAINT)
        # 이미 떠 있으면 하나 더 띄우지 않는다. 겹쳐 띄우면 먼저 온 답이
        # 나중 것만 걷고, 먼저 띄운 것은 창을 덮은 채 남는다(가방과 같다).
        if self._wait is None:
            self._wait = ui_loading.Overlay(self.win, "상점을 불러오는 중")

        def work():
            data = api.shop()
            # 그림도 여기서 같이 받아 둔다. 목록을 그린 뒤에 받으면
            # 처음 한 번은 빈칸으로 보였다가 늦게 채워져서 어수선하다.
            # 줄 크기(ICON)로 풀어 두는 것까지 여기서 한다 - tk 스레드에서
            # 줄마다 풀면 목록 한 번에 0.3초가 들었다.
            item_icons.prefetch(api, [i["id"] for i in (data.get("items") or [])],
                                sizes=(ICON,))
            return data

        U.run_async(self.root, work, self._loaded)

    def _loaded(self, data, err):
        w, self._wait = self._wait, None
        if err:
            if w:
                w.close()
            return self.say(_err(err), U.DANGER)
        try:
            data = data or {}
            # 메가스톤(92종)은 유대 미션으로만 받고 사고팔 수 없다. 상점에 두면
            # '안 판다' 줄이 92개 쏟아진다 - 가방에서만 보인다 (시즌 3).
            # 운영자가 만든 도구(디아루가 알 뽑기권 등, 서버 custom 표시)도 같다 -
            # 선물·보상으로만 받는 것이라 '안 판다' 줄로 미리 보이면 안 된다.
            # (옛 서버는 custom 을 안 보낸다 -> 그대로 보인다)
            self.items = [it for it in (data.get("items") or [])
                          if it.get("cat") != "megastone" and not it.get("custom")]
            self.bag = data.get("bag") or {}
            self.money = int(data.get("money") or 0)
            self.capsule = data.get("capsule")
            self.sell_rate = float(data.get("sellRate") or 0.5)
            self._paint_sub("파는 값은 사는 값의 %d%%  ·  도구 %d종"
                            % (round(self.sell_rate * 100), len(self.items)))
            self._paint_money()
            self._paint_capsule()
            self._paint_cat_counts()
            self.render(keep=True)
            self.say("무엇을 사시겠습니까?", U.GOOD)
        finally:
            if w:
                # **첫 화면이 그려진 뒤에 걷는다.** 맨 앞에서 걷으면 줄을
                # 그리는 동안(3~4초) 아무 표시 없이 멈춘 것처럼 보였다.
                try:
                    self.root.after_idle(w.close)
                except tk.TclError:
                    w.close()

    # ---------------- 랜덤 캡슐 띠 (2.1.2) ----------------
    def _paint_capsule(self):
        """상점 맨 위 랜덤 캡슐 띠 - 돈으로 한 번 10,000원 · 10번 100,000원 (서버가 정한 값, ui_gacha 의 돈 모드).
        서버가 capsule 을 주면 한 번 깐다 (옛 서버면 안 깐다). 상품 · 확률은 길드 코인 상점의 랜덤 캡슐과 같다."""
        if not self.capsule or self.capsule_banner is not None:
            return
        from . import ui_gacha
        kw = dict(fill="x", padx=U.h(16), pady=(U.h(10), U.h(4)))
        if self._banner_before is not None:
            kw["before"] = self._banner_before
        self.capsule_banner = ui_gacha.Banner(self.win, self.app, self._capsule_shop, self._after_capsule,
                                              self.win["bg"], money=True).pack(**kw)

    def _capsule_shop(self):
        cap = self.capsule or {}
        return {"coin": self.money, "price": cap.get("price"), "slot": {"odds": cap.get("odds")}}

    def _after_capsule(self, money):
        """캡슐을 뽑았다 - 소지금 · 가방이 바뀌었으니 다시 받는다."""
        self.money = int(money or 0)
        self._paint_money()
        self.reload()

    def _match(self, it, q):
        if self.cat != "all" and it.get("cat") != self.cat:
            return False
        if not q:
            return True
        if q in (it.get("kr", "") + it.get("en", "") + it.get("id", "")).lower():
            return True
        # 진화시키는 포켓몬 이름으로도 찾는다. '윤겔라' 를 쳐도 연결의끈이
        # 안 나와서, 통신교환 진화가 도구로 바뀐 것을 상점에서 알 길이 없었다.
        return any(q in (n or "").lower() for n in it.get("evolves") or [])

    def render(self, keep=False):
        """분류·검색어에 맞는 도구만 목록에 올린다.

        줄을 만들거나 옮기지 않는다 - 무엇이 몇 번째인지만 넘긴다 (U.VirtualList). 분류를 누르거나
        검색어를 한 글자 칠 때마다 불리는데, 보이는 줄 스무 개 남짓을 다시 칠하는 것이 전부다.
        keep 이면 보던 자리 그대로 (다시 불러왔을 때), 아니면 맨 위로.
        """
        q = (self.q.get() or "").strip().lower()
        shown = [it for it in self.items if self._match(it, q)]
        wanted = set(it["id"] for it in shown)
        # 고름을 먼저 정한다 - 줄은 칠해질 때 self.sel 을 본다
        if self.sel not in wanted:
            self.sel = shown[0]["id"] if shown else None
            self.qty = 1
        self._show_items(shown, keep)
        if self.sel is not None:
            self.show_detail()
        else:
            self._clear_detail()

    def _paint_sub(self, text):
        self.sub.configure(text=text)

    def _show_items(self, shown, keep):
        """목록 자리: 분류 · 검색어에 맞는 도구들 (없으면 '찾는 도구가 없습니다')."""
        if shown:
            self._nomatch.place_forget()
        else:
            self._nomatch.place(relx=0.5, y=40, anchor="n")
        self.vl.set([("item", it) for it in shown], keep=keep)
        self.found.configure(text="%d개" % len(shown))

    def _repaint_rows(self):
        self.vl.refresh()

    def shown_rows(self):
        """화면에 걸친 줄들 [(도구 id, 줄)] (검사용)."""
        return [(row.iid, row) for _i, row in self.vl.shown()]

    def current(self):
        return next((i for i in self.items if i["id"] == self.sel), None)

    def select(self, iid, keep_qty=False):
        changed = (iid != self.sel)
        self.sel = iid
        if changed:
            self._repaint_rows()        # 보이는 줄만 다시 칠한다 (고름은 줄이 self.sel 을 본다)
        if changed and not keep_qty:
            self.qty = 1          # 다른 물건으로 옮겼는데 99개가 남아 있으면 위험하다
        self.show_detail()

    # ---------------- 상세 그리기 ----------------
    def _clear_detail(self):
        self.d_name.configure(text="도구를 고르세요", fg=U.FG_FAINT)
        self.d_icon.configure(image="")
        self.d_icon.image = None
        self.d_en.configure(text="")
        for w in self.d_tags.winfo_children():
            w.destroy()
        self.d_eff.configure(text="가운데 목록에서 도구를 고르면\n설명이 여기에 나옵니다.")
        self.d_note.configure(text="")
        self.d_note.pack_forget()
        self.d_eff.pack_configure(pady=(12, 12))
        for lb in (self.d_cost, self.d_sell, self.d_have):
            lb.configure(text="—", fg=U.FG)
        self.total.configure(text="")
        self._paint_buttons()

    def show_detail(self):
        it = self.current()
        if not it:
            return self._clear_detail()

        rare = RARITY_COLOR.get(it.get("rarity"), U.FG_FAINT)
        self.d_name.configure(text=it.get("kr", it["id"]), fg=U.ACCENT_TEXT)
        self.d_en.configure(text=it.get("en", ""))
        ph = item_icons.photo(it["id"], 48)
        self.d_icon.configure(image=ph if ph is not None else "")
        self.d_icon.image = ph

        for w in self.d_tags.winfo_children():
            w.destroy()
        U.chip(self.d_tags, RARITY_KR.get(it.get("rarity"), "등급 없음"), rare,
               padx=8, pady=2).pack(side="left", padx=(0, 5))
        cat_kr = dict(CATS).get(it.get("cat"), it.get("cat", ""))
        U.chip(self.d_tags, cat_kr, U.BG3, fg=U.FG,
               padx=8, pady=2).pack(side="left")

        # 덧말이 없으면 액자가 위아래로 찌그러지지 않게 여백을 옮겨 준다.
        self.d_eff.configure(text=effect_text(it))
        note = effect_note(it)
        self.d_note.configure(text=note)
        if note:
            self.d_note.pack(fill="x", padx=13, pady=(5, 12))
        else:
            self.d_note.pack_forget()
        self.d_eff.pack_configure(pady=(12, 0 if note else 12))

        buyable = bool(it.get("buyable")) and int(it.get("cost") or 0) > 0
        sell = int(it.get("sell") or 0)
        have = int(self.bag.get(it["id"], 0) or 0)
        self.d_cost.configure(text=won(it.get("cost")) if buyable else "안 판다",
                              fg=U.FG if buyable else U.FG_FAINT)
        self.d_sell.configure(text=won(sell) if sell else "—",
                              fg=U.FG if sell else U.FG_FAINT)
        self.d_have.configure(text=str(have),
                              fg=U.ACCENT if have else U.FG_FAINT)

        self._paint_totals()
        self._paint_buttons()

    def _paint_money(self):
        self.money_lb.configure(text=won(self.money))

    def _paint_totals(self):
        self.qty_lb.configure(text=str(self.qty))
        it = self.current()
        if not it:
            self.total.configure(text="")
            return
        bits = []
        buyable = bool(it.get("buyable")) and int(it.get("cost") or 0) > 0
        cost = int(it.get("cost") or 0) * self.qty
        if buyable:
            bits.append("사면 %s원" % won(cost))
        if int(it.get("sell") or 0):
            bits.append("팔면 %s원" % won(int(it["sell"]) * self.qty))
        short = buyable and cost > self.money
        if short:
            # **돈이 모자랄 때 무엇을 하면 되는지 말해 준다.** 그냥
            # 빨갛게만 두면 "못 산다" 까지만 알고 끝난다. 가방의
            # 도구를 파는 것이 이 게임에서 돈을 버는 주된 길이다.
            bits.append("%s원 모자랍니다 - 가방의 도구를 팔아 보세요"
                        % won(cost - self.money))
        self.total.configure(text="  ·  ".join(bits) or "사고팔 수 없는 물건",
                             fg=U.DANGER if short else U.FG_DIM)

    def _paint_buttons(self):
        it = self.current()
        have = int(self.bag.get(it["id"], 0) or 0) if it else 0
        can_buy = bool(it) and bool(it.get("buyable")) \
            and int((it or {}).get("cost") or 0) > 0 and not self.busy
        can_sell = bool(it) and int((it or {}).get("sell") or 0) > 0 \
            and have > 0 and not self.busy
        self.btn_buy.configure(state="normal" if can_buy else "disabled")
        self.btn_sell.configure(state="normal" if can_sell else "disabled")

    def _refresh_counts(self):
        """사고판 뒤 — 목록의 보유 개수와 상세를 다시 칠한다.

        보이는 줄만 다시 칠한다 - 나머지는 화면에 걸칠 때 그때의 개수로 칠해진다.
        """
        self._repaint_rows()
        self.show_detail()

    # ---------------- 개수 ----------------
    def set_qty(self, n):
        self.qty = max(1, min(MAX_QTY, int(n)))
        self._paint_totals()

    def add_qty(self, d):
        # 1 -> 10 -> 99 처럼 자릿수가 커지면 걸음도 커지게 한다.
        step = 1 if self.qty < 10 else (5 if self.qty < 50 else 10)
        self.set_qty(self.qty + d * step)

    # ---------------- 사고팔기 ----------------
    def _done(self):
        def cb(res, err):
            self.busy = False
            if err:
                self._paint_buttons()
                return self.say(_err(err), U.DANGER)
            res = res or {}
            self.money = int(res.get("money", self.money))
            if isinstance(res.get("bag"), dict):
                self.bag = res["bag"]
            self._paint_money()
            self._refresh_counts()
            self.say(res.get("message") or "됐습니다.", U.GOOD)
            changed = getattr(self.app, "bag_changed", None)
            if changed is not None:
                changed()                   # 열어 둔 가방도 새 개수로 (게시판 #711)
            # 트레이의 몬스터볼 수를 서버 값과 맞춘다.
            try:
                self.app.request_sync()
            except Exception:
                pass
        return cb

    def do_buy(self):
        it = self.current()
        if not it or self.busy or not it.get("buyable"):
            return
        if self.app.api is None:
            return self.say("로그인이 필요합니다.", U.DANGER)
        n = self.qty
        self.busy = True
        self._paint_buttons()
        self.say("%s %d개를 사는 중..." % (it["kr"], n), U.FG_FAINT)
        U.run_async(self.root, lambda: self.app.api.buy(it["id"], n),
                    self._done())

    def do_sell(self):
        it = self.current()
        if not it or self.busy or not int(it.get("sell") or 0):
            return
        if self.app.api is None:
            return self.say("로그인이 필요합니다.", U.DANGER)
        n = self.qty
        self.busy = True
        self._paint_buttons()
        self.say("%s %d개를 파는 중..." % (it["kr"], n), U.FG_FAINT)
        U.run_async(self.root, lambda: self.app.api.sell(it["id"], n),
                    self._done())

    # ---------------- 창 ----------------
    def close(self):
        self.app.shop_window = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def focus(self):
        if U.is_embedded(self.win):
            return          # 탭이면 허브가 앞으로 꺼내 준다
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
