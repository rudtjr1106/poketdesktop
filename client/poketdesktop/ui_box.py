# -*- coding: utf-8 -*-
"""포켓몬 관리 창.

목록은 ttk.Treeview 가 아니라 직접 그린다. 타입을 색칩으로 보여주고
'데리고 다니는 6마리' 와 'PC 박스' 사이에 구분선을 넣으려면 그래야 한다.

오른쪽 상세에는 **실제 도트**가 제자리에서 움직인다.

## 파티 프리셋 (1.10.3)

목록 맨 위에 [파티 1][파티 2] ... 다섯 칸이 있다. 누르면 데리고 다니는 파티가 그 번호의 것으로
바뀐다 (서버의 party.py). **저장 단추는 없다** - 지금 데리고 다니는 파티가 곧 지금 번호의 파티라,
다른 번호로 갈 때 서버가 알아서 적어 둔다. 이름은 '이름 바꾸기' 로 붙인다 ('랭크', '레이드' ...).
옛 서버(프리셋이 없다)에 붙으면 이 줄을 숨긴다.
"""
import tkinter as tk
import tkinter.font as tkfont
from collections import OrderedDict
from tkinter import ttk

from PIL import ImageTk

from common import legends as L
from common import movetext as MT
from common import pokelogic as P
from common import tint as T
from common.korean import natural

from . import box_filter, fish_text, item_icons, sprite_cache, sprites
from . import skins
from . import ui_common as U
from . import ui_loading
from .ui_bond import BondPanel

ROW_H = U.h(30)
DETAIL_W = 340
PARTY_TABS = 5               # 파티 프리셋 칸 수 (서버의 party.COUNT)
# PC 박스 한 쪽에 몇 마리. **한 쪽만 그린다.**
# 예전에는 거름망에 걸러진 것까지 가진 포켓몬 전부의 줄을 미리 만들어 뒀다
# (거르기를 풀 때 새로 안 만들려고). 줄 하나에 위젯이 열서너 개라, 수백
# 마리가 되면 창이 눈에 띄게 느려졌다 (사용자 제보).
BOX_SIZE = 30
# 목록을 나눠 만드는 크기(U.Chunked). 줄 하나에 위젯이 열서너 개라 무겁다.
# 첫 묶음은 첫 화면만큼(창 높이에 스무 줄 남짓)이면 된다.
FIRST_ROWS = 20
CHUNK_ROWS = 15
# **숨긴 줄을 이만큼까지만 들고 있는다** (1.10.4). 박스를 넘기면 지난 박스의 줄은 숨겨만 두는데
# (돌아올 때 다시 안 만들려고), 끝없이 들고 있으면 박스를 다 넘겨 본 사람은 가진 포켓몬 전부의 줄이
# 쌓인다 - 400마리에 위젯 5,200개, 그 창을 닫는 데만 0.7초가 걸렸다. 두 박스치면 방금 본 박스로는
# 바로 돌아간다. 넘친 것은 숨긴 지 오래된 것부터, 조금씩 끊어서 치운다 (KEEP_CHUNK).
ROW_KEEP = 2 * BOX_SIZE
KEEP_CHUNK = 12
# 상세 칸 도트의 높이, 그리고 만들어 둔 것을 몇 마리까지 들고 있을지.
# 방금 본 포켓몬을 다시 고르면 다시 풀지 않고 그대로 쓴다.
ART_H = 92
ART_KEEP = 8

# 여러 마리 고르기(1.10.6)로 고른 줄의 바탕. 고른 한 줄(금색)과 헷갈리지 않게 초록 쪽이다.
CHECK_BG = "#15261c"
# 머리글을 누르면 그 기준으로 줄 세워 본다 (1.10.6). 머리글 제목 -> 기준 (box_filter.SORTS)
SORT_OF = {"도감": "num", "이름": "name", "Lv": "level", "개체값": "bst"}
# 기준 -> (꺼져 있을 때의 머리글, 켜졌을 때의 머리글, 말로 부를 때의 이름, 켜졌을 때의 화살표)
# 화살표는 글자가 아니라 그림이다 (1.11.0, U.mark_image): 글자 ▾ 는 너무 작고 ▲▼ 는 너무 컸다.
SORT_HEAD = {"num": ("도감", "도감", "도감", "up"), "name": ("이름", "이름", "이름", "up"),
             "level": ("Lv", "Lv", "Lv", "down"), "bst": ("개체값", "종족값", "종족값", "down")}

# (제목, x, 너비, 정렬)
COLS = [("도감", 12, 50, "w"), ("이름", 66, 168, "w"), ("Lv", 240, 34, "center"),
        ("타입", 282, 118, "w"), ("성격", 404, 56, "center"),
        ("개체값", 464, 58, "center"), ("위치", 528, 74, "center")]

# ---- 칸 너비 조절 (2.5.0, 게시판 #543) ----
# 머리글의 칸 경계를 끌어서 칸 폭을 바꾼다 (엑셀처럼). 바꾼 폭은 설정 boxCols({제목: 폭})에 남아 껐다 켜도 그대로다.
# 글자를 크게 해서 이름 · 레벨이 칸에 안 들어가거나 겹칠 때 쓴다. 경계를 두 번 누르면 그 칸만 처음 폭으로.
# 칸 사이는 처음 배치(COLS)의 간격 그대로 두고 폭만 바꾼다 - 기본 폭이면 예전과 한 픽셀도 다르지 않다.
HELD_ICON = 16                      # 목록 이름 옆 지닌 도구 그림 (2.5.8, 게시판 #898)
COL_GAPS = [4, 6, 8, 4, 4, 6]       # 칸 사이 (COLS 의 x 에서 앞 칸 끝을 뺀 것)
COL_MIN = 24                        # 이보다 좁게는 안 줄인다
COL_MAX = 480
# 상세 칸 폭 (설정 boxDetailW). 목록과의 경계를 끌어 넓힌다. 0 이면 DETAIL_W.
DETAIL_MAX = 2 * 340

# ---- ★ 즐겨찾기 (게시판 #1147) ----
# 실수로 놓아주지 않게, ★ 붙은 것만 빨리 찾게. 서버가 ★ 붙은 포켓몬의 놓아주기를 막는다 (앱도 먼저 막는다).
# **★ 이로치 표시와 헷갈리지 않게** 목록 · 칸에서는 자리와 빛깔을 따로 둔다: 이로치는 이름 앞 · 칸 왼쪽 위의 노란 ★,
# 즐겨찾기는 도감 번호 칸 오른쪽 끝 · 칸 왼쪽 아래의 분홍 ★ (테마마다 그 테마의 하트 빛깔).
FAV_MARK = "★"
FAV_COLOR = U.PINK
FAV_OFF = "☆ 즐겨찾기"          # 상세 칸 단추 - 안 붙었다 (누르면 붙는다)
FAV_ON = "★ 즐겨찾기"           #               붙었다 (누르면 뗀다)
FAV_ONLY = "★만"                # 거르기 줄 - 켜면 박스를 넘어 ★ 붙은 것만
FAV_RELEASE = "즐겨찾기(★)한 포켓몬은 놓아줄 수 없습니다. ★를 먼저 풀어 주세요."   # 서버(main._FAV_RELEASE)와 같은 말


def fav_label(m):
    """상세 칸 ★ 단추의 글 (테마들도 쓴다)."""
    return FAV_ON if (m or {}).get("favorite") else FAV_OFF


def col_layout(widths=None):
    """칸 배치 [(제목, x, 폭, 맞춤)]. widths = {제목: 폭} (끌어서 바꾼 것). 없는 칸은 COLS 의 폭."""
    widths = widths if isinstance(widths, dict) else {}
    out, x = [], COLS[0][1]
    for i, (title, _x, w, anchor) in enumerate(COLS):
        try:
            w = int(widths.get(title, w))
        except (TypeError, ValueError):
            pass
        w = max(COL_MIN, min(COL_MAX, w))
        out.append((title, x, w, anchor))
        x += w + (COL_GAPS[i] if i < len(COL_GAPS) else 6)
    return out


def detail_width(settings):
    """상세 칸 폭 - 설정(boxDetailW)이 있으면 그것, 없으면 DETAIL_W. DETAIL_W 보다 좁게는 안 된다."""
    try:
        w = int((settings or {}).get("boxDetailW") or 0)
    except (TypeError, ValueError):
        w = 0
    return max(DETAIL_W, min(DETAIL_MAX, w)) if w else DETAIL_W

STAT_ROWS = [("hp", "HP"), ("atk", "공격"), ("def", "방어"),
             ("spa", "특수공격"), ("spd", "특수방어"), ("spe", "스피드")]

# 성별 기호 자리를 재는 글꼴. 줄마다 tkfont.Font 를 새로 만들면 200줄에
# 26ms 가 들었다(만들어 둔 것으로 재면 9ms). **Tk 인터프리터마다 따로
# 둔다** - 검사는 Tk 를 만들었다 부쉈다 하는데, 부서진 쪽 글꼴로 재면
# 오류가 나서 글자 수 어림으로 떨어진다.
_measure_fonts = {}


def _text_width(widget, text, font):
    key = (id(widget.tk), tuple(font))
    f = _measure_fonts.get(key)
    if f is None:
        f = tkfont.Font(root=widget, font=font)
        _measure_fonts[key] = f
    return f.measure(text)


def _pad_x(w):
    """pack 으로 담긴 위젯의 좌우 여백 합 (padx=6 은 양쪽 12, padx=(0, 6) 은 6)."""
    try:
        p = w.pack_info().get("padx", 0)
    except tk.TclError:
        return 0
    try:
        bits = [int(float(x)) for x in (p if isinstance(p, (tuple, list)) else str(p).split())]
    except (TypeError, ValueError):
        return 0
    return 2 * bits[0] if len(bits) == 1 else sum(bits)


def _species_of(dex, mon):
    """줄·상세 칸에 그릴 종 자료. 폼(1.13)이면 그 폼의 것 - 타입·종족값이 다르다 (스카이폼 쉐이미는 풀/비행)."""
    if not dex:
        return None
    key = mon.get("formKey")
    return (key and dex.get("%s_%s" % (mon["species"], key))) or dex.get(mon["species"])


def _row_sig(mon):
    """줄에 그려지는 값. 다시 불러왔을 때 이게 같으면 줄을 그대로 쓴다."""
    info = mon.get("info") or {}
    if mon.get("isEgg"):
        e = mon.get("egg") or {}
        return ("egg", e.get("kind"), info.get("name"), bool(mon.get("onDesktop")),
                box_filter.egg_progress(e))
    return (mon.get("num"), mon.get("species"), mon.get("formKey"), info.get("name"),
            bool(mon.get("shiny")), L.has_hidden(mon), mon.get("gender"), mon.get("level"),
            info.get("nature"), info.get("ivPercent"),
            bool(mon.get("onDesktop")), bool(mon.get("away")), mon.get("held"), bool(mon.get("favorite")))


# 알 (1.4.1). 목록의 타입 칸과 상세 칸에 적는다.
EGG_KIND = {"legendary": "전설", "mythical": "환상"}
EGG_SUB = {"legendary": "전설의 포켓몬이 들어 있는 알",
           "mythical": "환상의 포켓몬이 들어 있는 알"}


RIBBON_ORDER = ("oly_gold", "oly_silver", "oly_bronze", "oly_species", "oly_final", "oly_join")


def ribbon_text(m):
    """상세 칸 둘째 줄에 붙일 리본 (포스크탑 올림픽에서 처음 생겼다). 없으면 ''. 짧게 - 가장 귀한 것 하나와 개수."""
    rib = list(m.get("ribbons") or [])
    if not rib:
        return ""
    rib.sort(key=lambda r: RIBBON_ORDER.index(r["kind"]) if r.get("kind") in RIBBON_ORDER else 99)
    top = rib[0].get("name") or "리본"
    return "리본 %d개 · %s" % (len(rib), top) if len(rib) > 1 else top


def _egg_color(kind):
    from . import eggs_ui
    return eggs_ui.EGG_COLOR.get(kind, U.ACCENT)


def _hm(sec):
    """12시간 20분 / 48시간 / 5분."""
    sec = max(0, int(sec or 0))
    h, m = sec // 3600, (sec % 3600) // 60
    if h and m:
        return "%d시간 %d분" % (h, m)
    if h:
        return "%d시간" % h
    return "%d분" % m


def _local_day(iso):
    """서버 시각(UTC) -> 이 PC 날짜. 못 읽으면 앞 열 글자."""
    try:
        from datetime import datetime
        return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d")
    except Exception:                                       # noqa: BLE001
        return (iso or "")[:10]


# 진화 칸에 적는 조건. 시간은 서버(evolution._time_ok)가 실제로 보는 것만
# 적는다 - 도감에는 '보름달' 도 있지만 서버가 안 보므로 적으면 거짓말이 된다.
EVO_TIME = {"day": "낮에", "night": "밤에", "dusk": "해 질 녘에"}
EVO_GENDER = {"M": "수컷만", "F": "암컷만"}
EVO_STATS = {1: "공격이 방어보다 높을 때", -1: "공격이 방어보다 낮을 때",
             0: "공격과 방어가 같을 때"}
# 도구 고르기 창에서 이 포켓몬의 진화 도구 밑에 붙이는 한 줄.
HOLD_EVO_NOTE = "지니게 하면 진화에 쓸 수 없습니다. 진화시키려면 가방에서 쓰세요."


def evo_items(dex, mon):
    """이 포켓몬을 진화시키는 도구 id 들 (가방에서 쓰는 것)."""
    sp = dex.get(mon.get("species")) if (dex and mon) else None
    return set(b["item"] for b in ((sp or {}).get("evo") or [])
               if b.get("mode") == "stone" and b.get("item"))


def evo_lines(dex, mon, item_kr=None):
    """진화 갈래마다 한 줄 - 무엇을 하면 무엇이 되는지.

    **통신교환 진화가 도구로 바뀐 것을 여기서 말해 준다.** 이 게임에는
    교환이 없어서 통신교환은 연결의끈을(지닌 물건이 있던 교환은 그 물건을)
    가방에서 쓰는 것으로 바뀌어 있다 (tools/build_pokedex.py). 그런데 게임
    어디에도 그 말이 없어서, 윤겔라나 롱스톤을 어떻게 진화시키는지 알 길이
    없었다.

    도구 이름은 상점 목록에서 받은 것(item_kr)으로 적고, 아직 못 받았으면
    id 를 그대로 적는다.
    """
    sp = dex.get(mon.get("species")) if (dex and mon) else None
    names = item_kr or {}
    out = []
    for b in (sp or {}).get("evo") or []:
        mode = b.get("mode")
        if mode == "stone" and b.get("item"):
            what = "%s을(를) 가방에서 쓰면" % (names.get(b["item"]) or b["item"])
        elif mode == "level":
            lv = int(b.get("level") or 0)
            # Lv.1 은 '아무 레벨' 이다. 진화는 레벨이 오를 때 보므로
            # 기술 조건만 있는 갈래(내루미 등)는 다음 레벨업에 진화한다.
            what = ("Lv.%d" % lv) if lv > 1 else "레벨이 오르면"
        elif mode == "friend":
            # 얼마나 남았는지는 친밀도 칸이 따로 보여 준다.
            # **친밀도만 차서는 진화하지 않는다.** 서버는 레벨이 오를 때만
            # 진화를 본다 (deps.try_evolve). '차면' 이라고만 적었더니 바탕화면에
            # 두고 기다리기만 하는 사람이 생긴다.
            what = "친밀도가 찬 뒤 레벨이 오르면"
        else:
            continue
        notes = []
        if b.get("time") in EVO_TIME:
            notes.append(EVO_TIME[b["time"]])
        if b.get("gender") in EVO_GENDER:
            notes.append(EVO_GENDER[b["gender"]])
        if b.get("split") is not None:
            notes.append("개체마다 정해진 쪽으로")       # 개무소 - 실쿤·카스쿤 반반 (본가는 성격값)
        if b.get("move"):
            notes.append("%s을(를) 알 때" % dex.move_name(b["move"]))
        if b.get("moveType"):
            notes.append("%s 기술을 알 때" % dex.type_name(b["moveType"]))
        if b.get("stats") in EVO_STATS:
            notes.append(EVO_STATS[b["stats"]])
        if b.get("wasTrade"):
            notes.append("원래 통신교환")
        if mode in ("level", "friend") and mon.get("noEvolve"):
            # 변함없는돌을 쓴 포켓몬은 레벨 진화를 안 한다 (check_level).
            # 도구 진화는 그대로 되므로 그 줄에는 안 붙인다.
            notes.append("변함없는돌로 잠겨 있음")
        if mode == "stone" and mon.get("held") == b.get("item"):
            # 지니게 한 도구는 가방에서 빠져 있다. 서버는 가방에 있는 것만
            # 쓰므로, 본가 버릇대로 지니게 했다면 벗겨야 쓸 수 있다.
            notes.append("지금 지니고 있어 먼저 벗겨야 함")
        to_kr = dex.name(b.get("to"))
        if b.get("form"):
            # 진화하면서 정해지는 폼 (2.1.0) - 물의 족자 → 우라오스 (연격의 태세)
            f = dex.get("%s_%s" % (b.get("to"), b["form"])) or {}
            to_kr = "%s (%s)" % (to_kr, f.get("formKr") or b["form"])
        line = "%s → %s" % (what, to_kr)
        if notes:
            line += " (%s)" % ", ".join(notes)
        out.append(natural(line))
    return out


def tera_label(m):
    """상자 상세의 '테라' 칸 값: '풀 타입' · 정하지 않았으면 '없음' · 옛 서버면 '?' (테마 상자들도 쓴다)."""
    kr = (m or {}).get("teraKr")
    if not kr:
        return "?"
    return (kr + " 타입") if m.get("teraSet") else "없음"


def tera_note(m):
    """상자 상세의 '테라' 칸 설명 (2.5.0). 테마 상자들도 이 글을 쓴다."""
    if not (m or {}).get("teraKr"):
        return "서버를 새 판으로 올리면 보인다."
    if not m.get("teraSet"):
        # 2.5.1: 테라피스는 지니는 도구 - 지닌 포켓몬만 테라스탈한다 (11/16 사용자)
        return "테라피스를 지니지 않아 테라스탈하지 못한다. 테라피스를 지니게 하면 그 타입으로 테라스탈한다."
    return "지닌 테라피스의 타입이다. 테라스탈하면 이 타입 하나가 된다."


class Row(object):
    """목록 한 줄. 아래에 1px 선(line)이 붙어 다닌다.

    selected 를 주면 **만들 때 칠한다.** 목록을 나눠 만들기 때문에, 다 만든
    뒤 모든 줄을 다시 칠하면 줄 수만큼 도로 멈춘다.
    """

    def __init__(self, parent, mon, dex, on_pick, dnd=None, selected=False, cols=None):
        self.mon = mon
        self.dex = dex
        self.cols = cols or COLS      # 칸 배치 (2.5.0 - 창이 끌어서 바꾼 폭을 준다, col_layout)
        self._placed = []             # [(칸 위젯, 몇째 칸)] - relayout 이 다시 놓는다
        self.sig = _row_sig(mon)
        self.on_pick = on_pick
        # 끌어서 옮기기. 창이 넘겨준 세 가지를 그대로 부른다.
        # 누르자마자 고르지 않고 **놓을 때** 고른다 - 그래야 끌기 시작한
        # 것인지 그냥 누른 것인지 구분할 수 있다.
        self.dnd = dnd or {}
        self.selected = False
        self.checked = False          # 여러 마리 고르기로 골랐다 (1.10.6)
        self.iv_cell = None           # 개체값 칸 (알 줄에는 없다)
        self._bst_on = False
        info = mon.get("info", {})
        self.party = bool(mon.get("onDesktop"))
        # 알 줄 (1.4.1). 종·성별·성격이 없다. 그 칸에 종류·남은 시간·자란 정도.
        self.egg = mon.get("egg") if mon.get("isEgg") else None
        base = U.BG if self.party else "#10131c"
        self.base = base

        self.f = tk.Frame(parent, bg=base, height=ROW_H, cursor="hand2")
        self.f.pack_propagate(False)
        # 줄 사이 선. 줄과 같이 담고 같이 뺀다(pack/forget).
        self.line = tk.Frame(parent, bg="#1a1f2e" if self.party else "#161a24",
                             height=U.h(1))
        self.mark = tk.Frame(self.f, bg=base, width=3)
        self.mark.place(x=0, y=0, relheight=1.0)

        dim = U.FG_DIM if self.party else U.FG_FAINT
        name = info.get("name", mon["species"])
        if L.has_hidden(mon):
            name = L.HIDDEN_MARK + " " + name             # 숨은 특성 (2.1.3, 게시판 #435) - 이름 바로 앞
        shiny = mon.get("shiny")
        if shiny:
            name = "★ " + name
        # 전설·환상 표식. 알이 쓰는 색과 같게 해서 한눈에 같은 뜻으로 읽힌다.
        self.legend = None if self.egg else L.kind_of(mon.get("num"))
        if self.legend:
            name = ("◆ " if self.legend == "legendary" else "✦ ") + name
        g = None if self.egg else U.gender_mark(mon.get("gender"))

        self.cells = []
        self._num_text = "알" if self.egg else "%04d" % mon.get("num", 0)
        self.num_cell = self._cell(self._num_text, 0, U.FG_FAINT, U.FONT_XS)
        # ★ 즐겨찾기 (게시판 #1147): 도감 번호 칸 오른쪽 끝에 분홍 ★ (이로치의 노란 ★ 는 이름 앞이다)
        self.fav_cell = None
        if mon.get("favorite") and not self.egg:
            self.fav_cell = tk.Label(self.f, text=FAV_MARK, bg=base, fg=FAV_COLOR, font=U.FONT_XS, bd=0, padx=0)
            self.fav_cell.place(x=self._fav_x(), rely=0.5, anchor="e")
            self.cells.append(self.fav_cell)
        self.name_cell = self._cell(
            name, 1,
            self._egg_fg() or (U.SHINY if shiny else
                               (_egg_color(self.legend) if self.legend
                                else (U.FG if self.party else dim))),
            U.FONT_S)
        held = None if self.egg else mon.get("held")
        if g or held:
            # 글자 수로 어림하면 한글에서 어긋난다. 글꼴에 실제 폭을 물어본다.
            try:
                wpx = _text_width(self.f, name, U.FONT_S)
            except Exception:
                wpx = len(name) * 11
            self._name_px = wpx
        if g:
            self.gender = tk.Label(self.f, text=g, bg=base,
                                   fg=U.gender_color(mon.get("gender")),
                                   font=U.FONT_S)
            self.gender.place(x=self._gender_x(), rely=0.5, anchor="w")
            self.cells.append(self.gender)
        else:
            self.gender = None
        # 지닌 도구 (2.5.8, 게시판 #898 '누구에게 무슨 도구를 지니게 했는지 기억이 안 난다'): 이름 · 성별 뒤에 작은 그림.
        # 그림이 아직 없으면(처음 보는 도구 - reload 가 받아 둔다) 안 그린다. 마우스를 올리면 도구 이름은 상세 칸에서.
        self.held_icon = None
        if held:
            ph = None
            try:
                ph = item_icons.photo(held, U.h(HELD_ICON))
            except Exception:                               # noqa: BLE001
                ph = None
            if ph is not None:
                self.held_icon = tk.Label(self.f, image=ph, bg=base, bd=0)
                self.held_icon.image = ph
                self.held_icon.place(x=self._held_x(), rely=0.5, anchor="w")
                self.cells.append(self.held_icon)
        self._cell("-" if self.egg else str(mon.get("level", "")), 2,
                   U.FG if self.party else dim, U.FONT_B)

        self.types = tk.Frame(self.f, bg=base)
        self.types.place(x=self.cols[3][1], rely=0.5, anchor="w")
        if self.egg:
            kind = self.egg.get("kind")
            U.chip(self.types, EGG_KIND.get(kind, "알"), _egg_color(kind),
                   padx=6).pack(side="left")
        else:
            sp = _species_of(dex, mon)
            for i, t in enumerate((sp or {}).get("types", [])):
                U.chip(self.types, dex.type_name(t), U.TYPE_COLOR.get(t, U.BG3),
                       padx=6).pack(side="left", padx=(0, 3))
        self.cells.append(self.types)

        if self.egg:
            pct, hours = box_filter.egg_progress(self.egg)
            # 성격 칸에는 남은 시간, 개체값 칸에는 자란 정도.
            self._cell("%d시간" % hours if hours else "곧!", 4, dim, U.FONT_XS)
            self._cell("%d%%" % pct, 5,
                       U.GOOD if pct >= 90 else (U.FG if self.party else dim),
                       U.FONT_XS)
        else:
            self._cell(info.get("nature", ""), 4, dim, U.FONT_XS)
            iv = info.get("ivPercent", 0)
            # 이 칸은 종족값 순으로 볼 때 종족값 합계로 바뀐다 (show_bst). 두 쪽 글을 다 들고 있는다.
            self._iv_text = ("%.0f%%" % iv, U.GOOD if iv >= 75 else (U.FG if self.party else dim))
            bst = box_filter.bst_of(mon, dex)
            self._bst_text = ("%d" % bst, U.GOOD if bst >= 600 else (U.FG if self.party else dim))
            self.iv_cell = self._cell(self._iv_text[0], 5, self._iv_text[1], U.FONT_XS)
        # 탐험에 나가 있는 포켓몬 (1.10.4): 박스에 있지만 데리고 다닐 수 없다
        away = bool(mon.get("away")) and not self.party
        self._cell("따라다님" if self.party else ("탐험 중" if away else "박스"), 6,
                   U.GOOD if self.party else (U.INFO if away else U.FG_FAINT), U.FONT_XS)

        pid = self.mon["id"]
        press = self.dnd.get("press")
        move = self.dnd.get("move")
        release = self.dnd.get("release")
        for w in [self.f] + self.cells:
            if press:
                w.bind("<ButtonPress-1>", lambda e, i=pid: press(i, e))
                w.bind("<B1-Motion>", lambda e: move(e))
                w.bind("<ButtonRelease-1>", lambda e: release(e))
            else:
                w.bind("<Button-1>", lambda e, i=pid: self.on_pick(i))
            w.bind("<Enter>", self._hover_in)
            w.bind("<Leave>", self._hover_out)
        if selected:
            self.set_selected(True)

    def _egg_fg(self):
        """알 줄의 이름 색. 알이 아니면 None."""
        return _egg_color(self.egg.get("kind")) if self.egg else None

    def show_bst(self, on):
        """개체값 칸에 종족값 합계를 대신 적는다 (종족값 순으로 볼 때). 알 줄은 그대로다."""
        on = bool(on)
        if self.iv_cell is None or on == self._bst_on:
            return
        self._bst_on = on
        text, fg = self._bst_text if on else self._iv_text
        try:
            self.iv_cell.configure(text=text, fg=fg)
        except tk.TclError:
            pass

    def _cell(self, text, idx, fg, font):
        title, x, w, anchor = self.cols[idx]
        lb = tk.Label(self.f, text=text, bg=self.base, fg=fg, font=font,
                      anchor=anchor if anchor != "center" else "center")
        lb.place(x=x if anchor == "w" else x, y=0, width=w, relheight=1.0)
        self.cells.append(lb)
        self._placed.append((lb, idx))
        return lb

    def _gender_x(self):
        """성별 기호 자리 - 이름 바로 뒤, 단 레벨 칸을 넘지 않게."""
        return min(self.cols[1][1] + getattr(self, "_name_px", 0) + 6, self.cols[2][1] - 14)

    def _held_x(self):
        """지닌 도구 그림 자리 - 이름(과 성별 기호) 바로 뒤, 단 레벨 칸을 넘지 않게 (2.5.8)."""
        after = self._gender_x() + U.h(14) if self.gender is not None else self.cols[1][1] + getattr(self, "_name_px", 0) + 6
        return max(self.cols[1][1], min(after, self.cols[2][1] - U.h(HELD_ICON) - 2))

    def _fav_x(self):
        """★ 즐겨찾기 표시의 오른쪽 끝 - 도감 번호 칸의 끝 (#1147). 칸 폭을 끌어 바꾸면 따라간다."""
        return self.cols[0][1] + self.cols[0][2]

    def relayout(self, cols):
        """칸 폭이 바뀌었다 (머리글 경계를 끌었다, 2.5.0) - 칸들을 새 자리 · 폭으로 다시 놓는다. 줄을 다시 만들지 않는다."""
        self.cols = cols
        try:
            for lb, idx in self._placed:
                _t, x, w, _a = cols[idx]
                lb.place_configure(x=x, width=w)
            if self.gender is not None:
                self.gender.place_configure(x=self._gender_x())
            if self.held_icon is not None:
                self.held_icon.place_configure(x=self._held_x())
            if self.fav_cell is not None:
                self.fav_cell.place_configure(x=self._fav_x())
            self.types.place_configure(x=cols[3][1])
        except tk.TclError:
            pass

    def pack(self, **kw):
        """줄과 그 아래 선을 함께 담는다. after/before 는 줄에 건다."""
        self.f.pack(fill="x", **kw)
        self.line.pack(fill="x", after=self.f)
        return self

    def forget(self):
        self.f.pack_forget()
        self.line.pack_forget()

    def destroy(self):
        for w in (self.f, self.line):
            try:
                w.destroy()
            except tk.TclError:
                pass

    def _paint(self, bg, mark):
        self.f.configure(bg=bg)
        self.mark.configure(bg=mark)
        for w in self.cells:
            try:
                w.configure(bg=bg)
            except Exception:
                pass
        for c in self.types.winfo_children():
            pass

    def _hover_in(self, _e):
        if not self.selected:
            self._paint(U.BG2, U.GOOD if self.checked else U.LINE)

    def _hover_out(self, _e):
        if not self.selected:
            self._rest()

    def _rest(self):
        """마우스가 안 올라가 있을 때의 바탕: 고른 한 줄(금색) > 여러 마리로 고른 줄(초록) > 기본."""
        if self.selected:
            self._paint("#2b2417", U.GOOD if self.checked else U.ACCENT)
        elif self.checked:
            self._paint(CHECK_BG, U.GOOD)
        else:
            self._paint(self.base, self.base)

    def set_checked(self, on):
        """여러 마리 고르기의 표시 (1.10.6): 도감 번호 자리에 ✓, 왼쪽 막대와 바탕이 초록."""
        on = bool(on)
        if on == self.checked:
            return
        self.checked = on
        try:
            self.num_cell.configure(text="✓" if on else self._num_text, fg=U.GOOD if on else U.FG_FAINT,
                                    font=U.FONT_B if on else U.FONT_XS)
        except tk.TclError:
            return
        self._rest()

    def set_selected(self, on):
        self.selected = on
        if on:
            self._rest()
            self.name_cell.configure(fg=U.ACCENT_TEXT, font=U.FONT_B)
        else:
            self._rest()
            # 고르기를 풀 때도 **전설·환상 색을 잃지 않는다.**
            self.name_cell.configure(
                fg=self._egg_fg() or (U.SHINY if self.mon.get("shiny")
                                      else (_egg_color(self.legend) if self.legend
                                            else (U.FG if self.party else U.FG_DIM))),
                font=U.FONT_S)


@skins.skinnable
class BoxWindow(object):
    def __init__(self, root, app, parent=None):
        self.root = root
        self.app = app
        self.mons = []
        self.rows = {}           # {id: Row} — 만들어 둔 줄 (보이는 줄 + 숨겨 둔 줄. 숨긴 것은 ROW_KEEP 까지)
        self._shown = {"party": [], "box": []}   # 지금 담긴 줄 id, 화면 순서대로
        self._by_id = {}         # {id: 포켓몬} — 받은 목록
        self.box_no = 0          # 지금 보고 있는 PC 박스
        # 줄 세워 보기 (1.10.1 종족값, 1.10.6 도감 번호·이름·레벨). 켜면 **박스를 넘어 전부**를 그
        # 기준으로 줄 세워 한 박스 크기씩(rank_page) 보여 준다. 서버의 박스는 그대로다 - 보는 순서만
        # 바뀐다. None 이면 박스 순서다. 종족값으로 보는 동안은 '개체값' 칸에 종족값 합계를 적는다.
        self.sort = None
        self.rank_page = 0
        # 여러 마리 고르기 (1.10.6, 제보 #194: 열 마리를 옮기려면 쉰 번을 눌러야 했다). 켜면 줄을
        # 누를 때마다 고름이 붙었다 떨어지고, 고른 것을 한 박스로 한꺼번에 옮긴다. 고름은 박스를
        # 넘기거나 찾기·줄 세우기를 바꿔도 남는다 (id 로 든다).
        self.multi = False
        self.checked = set()
        self._last_check = None  # 방금 고른 줄 (Shift 로 사이를 한꺼번에 고를 때의 한쪽 끝)
        # 여러 마리 놓아주기 요청이 도는 중. 그동안 고르기 단추를 잠가 같은 요청이 두 번 나가지 않게 한다
        # (서버가 겹친 놓아주기를 막긴 하지만, 두 번째 답이 '없습니다' 로 와서 바닥 글이 헷갈린다).
        self._releasing = False
        # ★ 즐겨찾기 (게시판 #1147): f_fav = 거르기 '★만' 이 켜졌나, _fav_busy = ★ 를 바꾸는 요청이 도는 중
        self.f_fav = False
        self._fav_busy = False
        self._page_ids = []      # 지금 박스 칸에 보일 줄 (순서대로, 아직 안 만든 것도)
        self.boxes = {}          # 서버가 준 박스 정보 (size/count/names/used)
        self.party = None        # 서버가 준 파티 프리셋 (active/presets ...). 옛 서버면 None
        self._party_busy = False # 갈아타는 중 (답이 오기 전에 또 누르지 못하게)
        self._rows_job = None    # 줄을 나눠 만들고 담는 일 (U.Chunked)
        self._prune_job = None   # 넘치게 쌓인 숨긴 줄을 나눠 치우는 일 (ROW_KEEP)
        self._hide_seq = 0       # 줄을 숨긴 차례 (오래된 것부터 치우려고 센다)
        self._sep_on = False     # 'PC 박스' 머리가 담겨 있나
        self._wait = None        # 불러오는 중 표시
        self.sel = None
        # 칸 배치 (2.5.0, 게시판 #543 - 머리글 경계를 끌어서 바꾼 폭, 설정 boxCols) · 상세 칸 폭 (boxDetailW)
        self.cols = col_layout((getattr(app, "settings", None) or {}).get("boxCols"))
        self.detail_w = detail_width(getattr(app, "settings", None))
        self._col_drag = None
        self._col_job = None
        self._head_cells = []         # [(머리글, 몇째 칸)]
        self._handles = []            # [(경계 손잡이, 몇째 칸)]
        self.d_frame = None           # 상세 칸 (폭을 끌어서 바꾼다)
        # 놓아준 뒤에는 아무것도 고르지 않은 채 둔다 (게시판 #512) - 사용자가 직접 누를 때까지. clear_selection 참고
        self._keep_empty = False
        # 끌어서 옮기기 상태. Row 가 이 세 가지를 부른다.
        self._drag = None
        self._line = None
        self._dnd = {"press": self._drag_press,
                     "move": self._drag_move,
                     "release": self._drag_release}
        self.photos = []
        self.anim_durs = []
        self.anim_i = 0
        self.anim_job = None
        self._art = OrderedDict()   # {(도감 번호, 이로치, 높이): (PhotoImage 목록, 프레임 시간)}
        self._art_gen = 0           # 도트를 부탁한 차례. 늦게 온 답은 버린다
        self._kr_moves = None       # (dex.moves, {한글 이름: 기술})
        self._item_kr = None        # {도구: 한글 이름} — 진화 칸에 적는다. 창마다 한 번 받는다
        self._item_kr_busy = False  # 받는 중

        # parent 가 있으면 탭 안의 한 칸으로, 없으면 지금까지처럼 창으로.
        self.win = U.panel(parent, root, "포스크탑 — 포켓몬 관리",
                           990, 668, 950, 620, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)
        if not U.is_embedded(self.win):
            # 탭으로 들어갈 때는 허브가 이미 걸어 두었다.
            U.install_wheel(self.win)

        self._build()
        self.reload()

    # 화면 테마(skins/)는 _build 와 칠하는 자리(_show · _paint_* · show_detail …)만 갈아 끼운다.
    # 서버 호출 · 판정(박스 넘기기, 거르기, 줄 세우기, 여러 마리 고르기, 맞바꾸기)은 이 창의 것을 쓴다.
    def _build(self):
        self._header()
        self._bottom()

        body = tk.Frame(self.win, bg=U.BG)
        body.pack(fill="both", expand=True)
        self._list(body)
        self._detail(body)

    @property
    def sort_bst(self):
        """종족값 순으로 보는 중인가 (1.10.1 부터 있던 이름 - 지금은 self.sort 가 기준을 든다)."""
        return self.sort == "bst"

    @sort_bst.setter
    def sort_bst(self, on):
        self.sort = "bst" if on else (None if self.sort == "bst" else self.sort)

    # ---------------- 머리 ----------------
    def _header(self):
        h = tk.Frame(self.win, bg=U.BG2, height=U.h(62))
        h.pack(fill="x")
        h.pack_propagate(False)
        inner = tk.Frame(h, bg=U.BG2)
        inner.pack(fill="both", expand=True, padx=16)

        cv = tk.Canvas(inner, width=28, height=28, bg=U.BG2,
                       highlightthickness=0, bd=0)
        cv.pack(side="left", pady=17)
        cv.create_oval(2, 2, 26, 26, fill="#f4f6fb", outline=U.INK, width=3)
        cv.create_arc(2, 2, 26, 26, start=0, extent=180, fill=U.RED,
                      outline=U.INK, width=3)
        cv.create_rectangle(2, 12, 26, 16, fill=U.INK, outline="")
        cv.create_oval(10, 10, 18, 18, fill="#f4f6fb", outline=U.INK, width=2)

        tk.Label(inner, text="포켓몬 관리", bg=U.BG2, fg=U.FG,
                 font=(U.FAMILY_BLACK, U.pt(15))).pack(side="left", padx=(12, 12))
        self.count = tk.Label(inner, text="", bg=U.BG2, fg=U.FG_FAINT,
                              font=U.FONT_S)
        self.count.pack(side="left")

        U.ghost_button(inner, "새로고침", self.reload,
                       height=32).pack(side="right", pady=15)
        # **몬스터볼 개수는 여기 안 둔다.** 이 창에서 하는 일(고르기,
        # 별명, 데리고 다니기, 놓아주기)과 아무 상관이 없다. 볼은 던질
        # 때 필요한 것이고, 그건 가방과 상점에서 본다.
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

    # ---------------- 목록 ----------------
    def _list(self, parent):
        wrap = tk.Frame(parent, bg=U.BG)
        wrap.pack(side="left", fill="both", expand=True)

        # 파티 프리셋 (1.10.3). 서버가 프리셋을 줄 때만 담는다 (_paint_party).
        self.party_bar = pbar = tk.Frame(wrap, bg=U.BG2, height=U.h(40))
        pbar.pack_propagate(False)
        self._party_lbl = tk.Label(pbar, text="파티", bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS)
        self._party_lbl.pack(side="left", padx=(12, 8))
        self.party_seg = U.Segmented(pbar, [(i, "파티 %d" % i) for i in range(1, PARTY_TABS + 1)],
                                     1, self.use_party)
        self.party_seg.frame.pack(side="left")
        self.btn_party_name = U.ghost_button(pbar, "이름 바꾸기", self.rename_party, height=26)
        self.btn_party_name.pack(side="left", padx=(10, 0))
        self._party_two = False          # '이름 바꾸기' 를 둘째 줄로 내렸나 (_fit_party_bar)
        for w in (pbar, self.party_seg.frame):
            w.bind("<Configure>", lambda _e: self._fit_party_bar(), add="+")
        self.party_line = tk.Frame(wrap, bg=U.LINE, height=U.h(1))
        self._party_shown = False

        # 거르기. **PC 박스에만** 걸린다 - 데리고 다니는 여섯은 늘 보인다.
        # 타입은 드롭다운이다. 처음에는 칩으로 깔았는데 박스가 차면 타입이
        # 열댓 개가 되어 줄이 잘려 나갔다. 이름은 별명·종 이름·도감 번호를
        # 다 본다 (box_filter).
        self.filter_bar = bar = tk.Frame(wrap, bg=U.BG2, height=U.h(40))
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="PC 박스", bg=U.BG2, fg=U.FG_DIM,
                 font=U.FONT_XS).pack(side="left", padx=(12, 6))
        self.f_type = None
        self.type_choices = []
        self.btn_type = U.ghost_button(bar, "타입: 전체", self._open_type_menu,
                                       height=26)
        self.btn_type.pack(side="left", pady=7)
        # ★ 즐겨찾기만 (게시판 #1147). 켜면 박스를 넘어 ★ 붙은 것만 찾아 보인다 (파티는 늘 보인다). 막대가 꽉 차 있어
        # 단추를 글자만큼만 넓힌다 (PushButton 은 72 보다 좁게 안 잡는다 - 글을 안 바꾸므로 그대로 남는다)
        self.btn_fav_only = U.ghost_button(bar, FAV_ONLY, self.toggle_fav_only, height=26)
        self.btn_fav_only.holder.configure(width=self.btn_fav_only.label.winfo_reqwidth() + 18)
        self.btn_fav_only.pack(side="left", padx=(6, 0))
        # 박스 넘기기. **위아래 여백을 주지 않는다** - 막대가 U.h(40) 인데
        # 단추는 그림자까지 30 이라, 여백을 주면 윈도우에서 눌린다.
        self.btn_prev = U.ghost_button(bar, "◀", lambda: self._page(-1), height=26)
        self.btn_prev.pack(side="left", padx=(12, 0))
        self.lbl_page = tk.Label(bar, text="박스 1", bg=U.BG2, fg=U.FG,
                                 font=U.FONT_XS, width=16, anchor="center",
                                 cursor="hand2")
        self.lbl_page.pack(side="left")
        # 이름표를 누르면 **박스 고르기** 가 열린다 (1.9.2). 전에는 이름
        # 바꾸기가 떴는데 그건 옆 단추가 이미 한다 - 끝 박스까지 화살표를
        # 서른 번 누르게 해 놓고 정작 이름표는 엉뚱한 일을 했다.
        self.lbl_page.bind("<Button-1>", lambda _e: self.open_box_menu())
        self.btn_next = U.ghost_button(bar, "▶", lambda: self._page(1), height=26)
        self.btn_next.pack(side="left")
        # ◀ ▶ 는 글자만큼만 넓힌다 (PushButton 의 72 대신) - '★만'(#1147)이 들어와도 가장 작은 창에서 찾기 칸이 예전만큼 남게
        for arrow in (self.btn_prev, self.btn_next):
            arrow.holder.configure(width=arrow.label.winfo_reqwidth() + 26)
        self.btn_rename = U.ghost_button(bar, "이름 바꾸기", self.rename_box,
                                         height=26)
        self.btn_rename.pack(side="left", padx=(8, 0))
        self.f_query = tk.StringVar()
        self.f_query.trace_add("write", lambda *_a: self._query_changed())
        box = U.entry(bar, self.f_query, width=12)
        box.pack(side="right", padx=(6, 10), pady=3)
        tk.Label(bar, text="이름 찾기", bg=U.BG2, fg=U.FG_DIM,
                 font=U.FONT_XS).pack(side="right")
        tk.Frame(wrap, bg=U.LINE, height=U.h(1)).pack(fill="x")

        head = tk.Frame(wrap, bg=U.INK, height=U.h(26))
        head.pack(fill="x")
        head.pack_propagate(False)
        self.heads = {}          # 기준 -> 그 머리글 (누르면 그 기준으로 줄 세워 본다)
        for i, (title, x, w, anchor) in enumerate(self.cols):
            lb = tk.Label(head, text=title, bg=U.INK, fg=U.FG_FAINT, font=U.FONT_XS,
                          anchor=anchor if anchor != "center" else "center")
            lb.place(x=x, y=0, width=w, relheight=1.0)
            self._head_cells.append((lb, i))
            key = SORT_OF.get(title)
            if key:
                # 머리글을 누르면 박스를 넘어 그 기준으로 줄 세워 본다. 다시 누르면 박스로 돌아온다.
                # 위 막대에는 단추를 더 넣을 자리가 없다 (지금도 윈도우에서 꽉 찬다).
                self.heads[key] = lb
                lb.configure(cursor="hand2")
                lb.bind("<Button-1>", lambda _e, k=key: self.set_sort(k))
        self.head_iv = self.heads["bst"]     # (종족값 순으로 볼 때 이 칸에 종족값 합계가 적힌다)
        self._col_handles(head)
        self._paint_sort()
        tk.Frame(wrap, bg=U.LINE, height=U.h(2)).pack(fill="x")

        holder = tk.Frame(wrap, bg=U.BG)
        holder.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(holder, bg=U.BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=U.BG)
        self._win = self.canvas.create_window((0, 0), window=self.inner,
                                              anchor="nw")
        self.scroller = sb
        # 캔버스 폭에 안쪽을 맞추고 스크롤 영역을 내용에 맞추는 일은
        # U.scroll_fitter 가 **몰아서 한 번** 한다. 예전에는 <Configure> 마다
        # update_idletasks 로 배치를 억지로 끝내고 쟀는데, 그게 또
        # <Configure> 를 불러 제 발로 되돌아왔다 - 이 창 한 번 여는 데
        # 그것만 12초가 쌓였다(프로파일 누계).
        self.fit = U.scroll_fitter(self.canvas, self.inner, self._win)
        U.scrollable(self.canvas, 60)

        # 줄 사이에 끼는 것들. 한 번 만들어 두고 담았다 뺐다만 한다(_show).
        self._sep = tk.Frame(self.inner, bg=U.INK, height=U.h(28))
        self._sep.pack_propagate(False)
        head = U.marker_label(self._sep, "", bg=U.INK, mark=U.FG_FAINT)
        head.pack(side="left", padx=12, pady=7)
        self._sep_label = head.winfo_children()[-1]
        self._box_top = tk.Frame(self.inner, bg=U.LINE, height=U.h(2))
        self._nomatch = tk.Label(self.inner,
                                 text="거름망에 맞는 포켓몬이 박스에 없습니다.",
                                 bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S)

    # ---------------- 칸 너비 · 상세 칸 폭 (2.5.0, 게시판 #543) ----------------
    def _col_handles(self, head):
        """머리글의 칸 경계마다 끌 손잡이. 칸 오른쪽 끝(다음 칸과의 사이)에 둔다."""
        for i in range(len(self.cols)):
            hd = tk.Frame(head, bg=U.INK, width=U.h(7), cursor="sb_h_double_arrow")
            hd.bind("<ButtonPress-1>", lambda e, k=i: self._col_press(k, e))
            hd.bind("<B1-Motion>", self._col_move)
            hd.bind("<ButtonRelease-1>", self._col_release)
            hd.bind("<Double-Button-1>", lambda _e, k=i: self.reset_col(k))
            hd.bind("<Enter>", lambda _e, w=hd: w.configure(bg=U.LINE2))
            hd.bind("<Leave>", lambda _e, w=hd: w.configure(bg=U.INK))
            self._handles.append((hd, i))
        self._place_handles()

    def _place_handles(self):
        hw = U.h(7)
        for hd, i in self._handles:
            _t, x, w, _a = self.cols[i]
            gap = COL_GAPS[i] if i < len(COL_GAPS) else 6
            hd.place(x=x + w + gap // 2 - hw // 2, y=0, width=hw, relheight=1.0)
            hd.lift()

    def col_widths(self):
        """{제목: 폭} - 지금 칸 폭."""
        return dict((t, w) for t, _x, w, _a in self.cols)

    def set_col_width(self, i, w, save=False):
        """i 째 칸의 폭을 바꾸고 머리글 · 줄을 다시 놓는다. save 면 설정에 적는다."""
        widths = self.col_widths()
        widths[self.cols[i][0]] = w
        self.cols = col_layout(widths)
        self._apply_cols()
        if save:
            self._save_cols()

    def reset_col(self, i):
        """그 칸만 처음 폭으로 (경계를 두 번 눌렀다)."""
        self.set_col_width(i, COLS[i][2], save=True)

    def _apply_cols(self):
        try:
            for lb, i in self._head_cells:
                _t, x, w, _a = self.cols[i]
                lb.place_configure(x=x, width=w)
            self._place_handles()
        except tk.TclError:
            return
        for r in list(self.rows.values()):
            if r is not None and hasattr(r, "relayout"):      # DP 테마는 줄 대신 None (칸 폭 끌기는 기본 테마만)
                r.relayout(self.cols)

    def _save_cols(self):
        """기본 폭과 다른 칸만 적는다 (설정 boxCols). 다 기본이면 지운다."""
        s = getattr(self.app, "settings", None)
        if s is None:
            return
        base = dict((t, w) for t, _x, w, _a in COLS)
        changed = dict((t, w) for t, w in self.col_widths().items() if base.get(t) != w)
        if changed:
            s["boxCols"] = changed
        else:
            s.pop("boxCols", None)
        self._save_settings()

    def _save_settings(self):
        try:
            from . import config
            config.save_settings(self.app.settings)
        except Exception:                                   # noqa: BLE001
            pass

    def _col_press(self, i, e):
        self._col_drag = (i, e.x_root, self.cols[i][2])

    def _col_move(self, e):
        d = self._col_drag
        if d is None:
            return
        i, x0, w0 = d
        w = max(COL_MIN, min(COL_MAX, w0 + (e.x_root - x0)))
        if w == self.cols[i][2]:
            return
        widths = self.col_widths()
        widths[self.cols[i][0]] = w
        self.cols = col_layout(widths)
        # 끄는 동안 마우스 움직임마다 줄을 다 다시 놓으면 무겁다 - 한가할 때 한 번에
        if self._col_job is None:
            self._col_job = self.root.after_idle(self._col_flush)

    def _col_flush(self):
        self._col_job = None
        self._apply_cols()

    def _col_release(self, _e):
        if self._col_drag is None:
            return
        self._col_drag = None
        if self._col_job is not None:
            try:
                self.root.after_cancel(self._col_job)
            except Exception:                               # noqa: BLE001
                pass
            self._col_job = None
        self._apply_cols()
        self._save_cols()

    def set_detail_width(self, w, save=False):
        """상세 칸 폭을 바꾼다 (DETAIL_W ~ DETAIL_MAX, 목록이 너무 좁아지지 않게). save 면 설정 boxDetailW 에."""
        w = max(DETAIL_W, min(DETAIL_MAX, int(w)))
        try:
            room = self.win.winfo_width() - U.h(420)          # 목록 칸은 이만큼은 남긴다
            if room > DETAIL_W:
                w = min(w, room)
        except tk.TclError:
            pass
        self.detail_w = w
        if self.d_frame is not None:
            try:
                self.d_frame.configure(width=w)
            except tk.TclError:
                pass
        if save:
            s = getattr(self.app, "settings", None)
            if s is not None:
                if w == DETAIL_W:
                    s.pop("boxDetailW", None)
                else:
                    s["boxDetailW"] = w
                self._save_settings()
        return w

    def _sash_press(self, e):
        self._sash_drag = (e.x_root, self.detail_w)

    def _sash_move(self, e):
        d = getattr(self, "_sash_drag", None)
        if d is None:
            return
        x0, w0 = d
        self.set_detail_width(w0 - (e.x_root - x0))       # 왼쪽으로 끌면 넓어진다

    def _sash_release(self, _e):
        if getattr(self, "_sash_drag", None) is None:
            return
        self._sash_drag = None
        self.set_detail_width(self.detail_w, save=True)

    def fit_scroll(self):
        """스크롤 영역을 내용에 맞춘다.

        내용이 화면보다 짧으면 **스크롤할 게 없어야 한다.** 예전에는
        bbox 를 그대로 넣기만 해서, 목록이 줄어들어도 스크롤 위치가
        남아 있었다. 그러면 두 마리밖에 없는데 빈 화면이 보이고 스크롤바가
        움직인다.

        그 규칙은 U.ScrollFit 이 그대로 지킨다. 여기서는 **예약만** 한다 -
        배치가 끝난 뒤에 한 번 재므로 몇 번을 불러도 한 번 돈다.
        """
        self.fit.schedule()

    def _detail(self, parent):
        d = tk.Frame(parent, bg=U.BG2, width=getattr(self, "detail_w", DETAIL_W), highlightthickness=0)
        d.pack(side="right", fill="y")
        d.pack_propagate(False)
        self.d_frame = d
        # 목록과의 경계 (2.5.0, 게시판 #543) - 끌어서 상세 칸을 넓힌다. 두 번 누르면 처음 폭으로
        sash = tk.Frame(parent, bg=U.BG, width=U.h(5), cursor="sb_h_double_arrow")
        sash.pack(side="right", fill="y")
        sash.bind("<ButtonPress-1>", self._sash_press)
        sash.bind("<B1-Motion>", self._sash_move)
        sash.bind("<ButtonRelease-1>", self._sash_release)
        sash.bind("<Double-Button-1>", lambda _e: self.set_detail_width(DETAIL_W, save=True))
        sash.bind("<Enter>", lambda _e: sash.configure(bg=U.LINE2))
        sash.bind("<Leave>", lambda _e: sash.configure(bg=U.BG))
        self._sash = sash
        tk.Frame(d, bg=U.LINE2, width=2).place(x=0, y=0, relheight=1.0)

        # 이 칸은 세로로 길다 - 도트, 이름, 타입, 경험치, 종족값, 기술까지
        # 들어간다. 노트북처럼 세로가 짧은 화면에서는 아래가 그냥 잘려서
        # 기술을 볼 수가 없었다. 목록 쪽과 똑같이 굴릴 수 있게 한다.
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
        # 그것과 스크롤 영역 맞추기를 목록과 같은 U.scroll_fitter 에 맡긴다 -
        # 기술 설명을 펼칠 때 곧바로 굴려야 해서 fit_now 가 필요하다.
        self.d_fit = U.scroll_fitter(self.d_canvas, outer, self._dwin)
        U.scrollable(self.d_canvas, 60)

        p = tk.Frame(outer, bg=U.BG2)
        p.pack(fill="both", expand=True, padx=(16, 14), pady=12)

        # 도트 액자
        art = tk.Frame(p, bg="#101623", highlightthickness=2,
                       highlightbackground=U.LINE, height=U.h(112))
        art.pack(fill="x")
        art.pack_propagate(False)
        self.d_num = tk.Label(art, text="", bg="#101623", fg="#4e566f",
                              font=U.FONT_XS)
        self.d_num.place(x=8, y=6)
        self.d_art = tk.Label(art, bg="#101623", text="포켓몬을 고르세요",
                              fg=U.FG_FAINT, font=U.FONT_S)
        self.d_art.place(relx=0.5, rely=0.55, anchor="center")
        # ★ 즐겨찾기 (게시판 #1147) - 도트 액자 오른쪽 위 (왼쪽 위의 도감 번호와 마주 본다). 포켓몬을 골랐을 때만 보인다
        # (알 · 안 고름이면 뺀다 - _paint_fav). 붙으면 '★ 즐겨찾기' 가 분홍 글씨로, 누르면 뗀다
        self._fav_art = art
        self.btn_fav = U.ghost_button(art, FAV_OFF, self.toggle_favorite, height=24)

        row = tk.Frame(p, bg=U.BG2)
        row.pack(fill="x", pady=(12, 0))
        self.d_name = tk.Label(row, text="", bg=U.BG2, fg=U.ACCENT_TEXT,
                               font=(U.FAMILY_BLACK, U.pt(16)))
        self.d_name.pack(side="left")
        self.d_gender = tk.Label(row, text="", bg=U.BG2, fg=U.INFO, font=U.FONT_H)
        self.d_gender.pack(side="left", padx=(6, 0))
        self.d_lv = tk.Label(row, text="", bg=U.BG3, fg=U.FG, font=U.FONT_B,
                             padx=9, pady=2, highlightthickness=2,
                             highlightbackground=U.LINE2)
        self.d_lv.pack(side="right")

        self.d_sub = tk.Label(p, text="", bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_XS,
                              anchor="w", justify="left", wraplength=DETAIL_W - 40)
        self.d_sub.pack(fill="x", pady=(3, 0))
        # 낚아서 잡은 포켓몬의 잰 무게 (시즌 7 낚시) - 그런 포켓몬일 때만 분류 줄 아래에 담는다 (_fish_line)
        self.d_fish = tk.Label(p, text="", bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_XS,
                               anchor="w", justify="left", wraplength=DETAIL_W - 40)
        self.d_types = tk.Frame(p, bg=U.BG2)
        self.d_types.pack(anchor="w", pady=(8, 0))

        # 알을 고르면 (1.4.1) 이 아래 포켓몬 칸(특성 ~ 기술)을 통째로 빼고
        # 알 칸을 대신 담는다. 둘 다 상세 칸의 맨 끝이라 뺐다 담아도 순서가
        # 안 꼬인다.
        self._d_egg = tk.Frame(p, bg=U.BG2)
        self._egg_panel(self._d_egg)
        self._d_mon = tk.Frame(p, bg=U.BG2)
        self._d_mon.pack(fill="x")
        p = self._d_mon

        # 특성과 성격이 무슨 뜻인지. 이름만 있으면 알 수가 없다 - '고집'
        # 이 무엇을 올리는지, '맹화' 가 언제 발동하는지는 본가를 오래 한
        # 사람만 안다. 설명은 도감이 들고 온다 (pokelogic.describe 의
        # abilityNote / natureNote).
        tb = tk.Frame(p, bg="#101623", highlightthickness=2,
                      highlightbackground=U.LINE)
        tb.pack(fill="x", pady=(10, 0))
        self.d_trait = {}
        # 테라 타입 (2.5.0). 테라스탈하면 될 타입 = 지닌 테라피스의 타입 (2.5.1) - 안 지녔으면 '없음' (테라스탈 못 한다).
        for key, title in (("ability", "특성"), ("nature", "성격"), ("tera", "테라")):
            row = tk.Frame(tb, bg="#101623")
            row.pack(fill="x", padx=11, pady=(8 if key == "ability" else 4,
                                              8 if key == "tera" else 0))
            top = tk.Frame(row, bg="#101623")
            top.pack(fill="x")
            tk.Label(top, text=title, bg="#101623", fg=U.FG_FAINT,
                     font=U.FONT_XS, width=4, anchor="w").pack(side="left")
            name = tk.Label(top, text="", bg="#101623", fg=U.FG,
                            font=U.FONT_B, anchor="w")
            name.pack(side="left")
            note = tk.Label(row, text="", bg="#101623", fg=U.FG_DIM,
                            font=U.FONT_XS, anchor="w", justify="left",
                            wraplength=DETAIL_W - 60)
            note.pack(fill="x", padx=(34, 0))
            # 지닌 도구 칸과 같은 이유로 폭을 자리가 잡힌 뒤에 잰다.
            note.bind("<Configure>", self._fit_note)
            self.d_trait[key] = (name, note)

        # 지닌 도구 (1.1.0). 한 마리에 하나. 가방에서 골라 들리고, 벗기면
        # 가방으로 돌아간다. 효과는 배틀에서만 난다 (common/held.py).
        hb = tk.Frame(p, bg="#101623", highlightthickness=2,
                      highlightbackground=U.LINE)
        hb.pack(fill="x", pady=(10, 0))
        hrow = tk.Frame(hb, bg="#101623")
        hrow.pack(fill="x", padx=11, pady=(8, 4))
        U.marker_label(hrow, "지닌 도구", bg="#101623").pack(side="left")
        self.btn_unhold = U.ghost_button(hrow, "벗기기", self.do_unhold, height=24)
        self.btn_unhold.pack(side="right")
        self.btn_hold = U.ghost_button(hrow, "지니게 하기", self.do_hold, height=24)
        self.btn_hold.pack(side="right", padx=(0, 6))
        hline = tk.Frame(hb, bg="#101623")
        hline.pack(fill="x", padx=11, pady=(0, 8))
        self.d_held_icon = tk.Label(hline, bg="#101623")
        self.d_held_icon.pack(side="left")
        self.d_held = tk.Label(hline, text="없음", bg="#101623", fg=U.FG_DIM,
                               font=U.FONT_XS, anchor="w", justify="left",
                               wraplength=DETAIL_W - 76)
        self.d_held.pack(side="left", fill="x", expand=True, padx=(6, 0))
        # **줄바꿈 폭을 라벨의 진짜 폭에 맞춘다.** 붙박이 숫자
        # (DETAIL_W - 76 = 264)는 실제 라벨 폭(242)보다 커서 오른쪽
        # 끝 글자가 잘렸다. 상세 칸에는 스크롤바도 있고 안쪽 여백도
        # 있어서 미리 셈해 맞출 수가 없다 - 자리가 잡힌 뒤에 물어본다.
        self.d_held.bind("<Configure>", self._fit_held)
        self._held_photo = None

        # 경험치. 레벨 숫자만 있으면 방금 올랐는지 다음 레벨이 코앞인지
        # 알 수가 없다. 바로 한눈에, 숫자로 정확히, %로 그 둘을 잇는다.
        exp = tk.Frame(p, bg=U.BG2)
        exp.pack(fill="x", pady=(10, 0))
        er = tk.Frame(exp, bg=U.BG2)
        er.pack(fill="x")
        tk.Label(er, text="경험치", bg=U.BG2, fg=U.FG_DIM,
                 font=U.FONT_XS).pack(side="left")
        self.d_exp_num = tk.Label(er, text="", bg=U.BG2, fg=U.FG_FAINT,
                                  font=U.FONT_XS)
        self.d_exp_num.pack(side="right")
        self._exp_ratio = 0.0
        self.d_exp_bar = tk.Canvas(exp, height=8, bg="#232b3d",
                                   highlightthickness=0, bd=0)
        self.d_exp_bar.pack(fill="x", pady=(3, 0))
        # 너비가 fill="x" 로 정해지므로 처음 그릴 때는 아직 1px 이다.
        # 자리가 잡힐 때 다시 그린다.
        self.d_exp_bar.bind("<Configure>", lambda _e: self._draw_exp_bar())

        # 친밀도 (친밀도로 진화하는 종에만 뜬다)
        self.d_friend = tk.Frame(p, bg=U.BG2)

        # 진화. 갈래마다 무엇을 하면 무엇이 되는지 한 줄씩 (evo_lines 머리말).
        # 통신교환이 도구 쓰기로 바뀐 것을 알려 줄 곳이 이 게임에 없었다.
        # 진화하지 않는 종에서는 칸째 빼고, 보일 때 능력치 칸 앞에 담는다.
        self.d_evo = tk.Frame(p, bg="#101623", highlightthickness=2,
                              highlightbackground=U.LINE)
        erow = tk.Frame(self.d_evo, bg="#101623")
        erow.pack(fill="x", padx=11, pady=(8, 4))
        U.marker_label(erow, "진화", bg="#101623").pack(side="left")
        self.d_evo_lines = tk.Frame(self.d_evo, bg="#101623")
        self.d_evo_lines.pack(fill="x", padx=11, pady=(0, 8))

        # 메가진화 · 유대 미션 (시즌 3). 메가가 있는 종에만 진화 칸 아래에 뜬다.
        self.bond = BondPanel(self, p, DETAIL_W)

        # 능력치
        stats = tk.Frame(p, bg="#101623", highlightthickness=2,
                         highlightbackground=U.LINE)
        stats.pack(fill="x", pady=(11, 0))
        self._d_stats = stats
        self.bond.before = stats
        sh = tk.Frame(stats, bg="#101623")
        sh.pack(fill="x", padx=11, pady=(9, 6))
        U.marker_label(sh, "능력치", bg="#101623").pack(side="left")
        # 노력치 조정 (2.1.3, 게시판 #450): 맞출 값을 고르면 도구를 하나씩 쓸 때와 같은 값으로 한 번에 (ui_evs)
        self.btn_evs = U.ghost_button(sh, "노력치 조정", self.do_evs, height=24)
        self.btn_evs.pack(side="right")
        self.btn_evs.configure(state="normal" if self.sel else "disabled")
        # 종족값·개체값·노력치 요약. **머리줄 오른쪽에 붙이면 잘린다** -
        # 한 줄에 다 안 들어가서, 제 줄을 주고 창 폭에 맞춰 접는다.
        self.d_ivsum = tk.Label(stats, text="", bg="#101623", fg=U.GOOD,
                                font=U.FONT_XS, anchor="w", justify="left")
        self.d_ivsum.pack(fill="x", padx=11, pady=(0, 6))
        U.wrap_to_width(self.d_ivsum)

        grid = tk.Frame(stats, bg="#101623")
        grid.pack(fill="x", padx=11, pady=(0, 4))
        self.d_evsum = tk.Label(stats, text="", bg="#101623", fg=U.FG_DIM,
                                font=U.FONT_XS, anchor="w", justify="left")
        self.d_evsum.pack(fill="x", padx=11, pady=(0, 9))
        U.wrap_to_width(self.d_evsum)
        self.bars = {}
        for i, (k, label) in enumerate(STAT_ROWS):
            tk.Label(grid, text=label, bg="#101623", fg=U.FG_DIM, font=U.FONT_XS,
                     anchor="w", width=7).grid(row=i, column=0, sticky="w", pady=1)
            val = tk.Label(grid, text="-", bg="#101623", fg=U.FG, font=U.FONT_NUM,
                           anchor="e", width=4)
            val.grid(row=i, column=1, sticky="e")
            cv = tk.Canvas(grid, width=86, height=7, bg="#232b3d",
                           highlightthickness=0, bd=0)
            cv.grid(row=i, column=2, padx=(9, 8))
            # **글자 수로 폭을 잡지 않는다(width=6 이었다).** 그 폭은
            # 글꼴의 '평균 글자 너비' 로 계산되는데, 한글은 그보다 훨씬
            # 넓어서 글꼴이 바뀌면 어긋난다. 윈도우에서 '개체 31' 이
            # 막대에 딱 붙고 오른쪽 여백이 사라졌다.
            #
            # 폭을 안 주면 grid 가 그 열에서 가장 넓은 것에 맞춰 준다.
            # 여섯 줄이 같은 열이라 들쭉날쭉해지지도 않는다.
            iv = tk.Label(grid, text="", bg="#101623", fg=U.FG_DIM,
                          font=U.FONT_XS, anchor="e")
            iv.grid(row=i, column=3, sticky="e", padx=(0, 2))
            self.bars[k] = (val, cv, iv)

        # 기술 머리줄. 오른쪽에 '기술 떠올리기' - 바꾸는 것이 바로 아래
        # 기술 칸이라 그 옆에 둔다. 알을 고르면 이 칸째로 빠져서 같이 숨는다.
        mh = tk.Frame(p, bg=U.BG2)
        mh.pack(fill="x", pady=(11, 5))
        U.marker_label(mh, "기술", bg=U.BG2).pack(side="left")
        self.btn_remember = U.ghost_button(mh, "기술 떠올리기", self.do_remember,
                                           height=28)
        self.btn_remember.pack(side="right")
        self.btn_remember.configure(state="normal" if self.sel else "disabled")
        # 기술 순서 (게시판 #1127 · #1132) - 배틀의 기술 단추가 이 순서로 놓인다
        self.btn_order = U.ghost_button(mh, "기술 순서", self.do_move_order, height=28)
        self.btn_order.pack(side="right", padx=(0, 6))
        self.btn_order.configure(state="normal" if self.sel else "disabled")
        # 기술머신 (게시판 #1182) - 이 포켓몬이 배울 수 있는 가진 기술머신 (ui_tm_for_mon). '기술 순서' 왼쪽에 두는데,
        # 처음 폭(DETAIL_W)에서는 머리줄에 셋이 안 들어가서 그때는 바로 아랫줄 오른쪽 끝에 (_fit_move_head).
        # 두 줄을 오가야 해서 상세 칸(p)에 만들고 in_ 으로 담는다.
        self._mh = mh
        self._mh2 = tk.Frame(p, bg=U.BG2)
        self.btn_tms = U.ghost_button(p, "기술머신", self.do_tms, height=28)
        self.btn_tms.configure(state="normal" if self.sel else "disabled")
        self._mh_one = None
        self._fit_move_head()
        mh.bind("<Configure>", lambda _e: self._fit_move_head(), add="+")
        self.d_moves = tk.Frame(p, bg=U.BG2)
        self.d_moves.pack(fill="x")
        # 레벨업 때 자리가 없어 못 배운 기술. 있을 때만 기술 칸 바로 아래에
        # 담는다. 떠올리기에서 공짜로 배울 수 있다는 것까지 적는다 - 안
        # 적으면 5,000원을 내야 하는 줄 안다.
        self.d_pending = tk.Label(p, text="", bg=U.BG2, fg=U.GOOD,
                                  font=U.FONT_XS, anchor="w", justify="left",
                                  wraplength=DETAIL_W - 46)
        self.d_pending.bind("<Configure>", self._fit_note)

        # 기술을 누르면 여기에 설명이 뜬다. 본가에 실제로 실린 문장이다
        # (도감의 desc — tools/build_pokedex.py 가 PokeAPI 에서 가져온다).
        # 칸에는 타입과 위력만 적혀 있어서 무엇을 하는 기술인지는 알 수 없다.
        self.d_move_box = tk.Frame(p, bg="#101623", highlightthickness=2,
                                   highlightbackground=U.LINE)
        self.d_move_stat = tk.Label(self.d_move_box, text="", bg="#101623",
                                    fg=U.ACCENT, font=U.FONT_XS, anchor="w")
        self.d_move_stat.pack(fill="x", padx=11, pady=(7, 0))
        self.d_move_desc = tk.Label(self.d_move_box, text="", bg="#101623",
                                    fg=U.FG_DIM, font=U.FONT_XS, anchor="w",
                                    justify="left", wraplength=DETAIL_W - 46)
        self.d_move_desc.pack(fill="x", padx=11, pady=(2, 8))
        self._move_cells = []
        self._move_pick = None

    def _fit_move_head(self):
        """기술 머리줄의 '기술머신' 단추 자리 (게시판 #1182). '기술' · '기술 순서' · '기술 떠올리기' 와 한 줄에 들어가면
        '기술 순서' 왼쪽, 모자라면 바로 아랫줄 오른쪽 끝 - 글꼴 · 글자 크기 · 상세 칸 폭(끌어 넓힌다)마다 다르다.
        **한 줄에 억지로 담지 않는다** - pack 은 모자라면 나중에 담은 것부터 눌러서 단추 글씨가 잘린다."""
        mh, b = getattr(self, "_mh", None), getattr(self, "btn_tms", None)
        if mh is None or b is None:
            return
        try:
            w = mh.winfo_width()
            need = b.holder.winfo_reqwidth() + 6
            for s in mh.pack_slaves():
                if s is not b.holder:
                    need += s.winfo_reqwidth() + _pad_x(s)
            one = w > 1 and w >= need
            if one == self._mh_one:
                return
            self._mh_one = one
            if one:
                self._mh2.pack_forget()
                b.pack(in_=mh, side="right", padx=(0, 6))
            else:
                self._mh2.pack(fill="x", after=mh, pady=(0, 5))
                b.pack(in_=self._mh2, side="right")
        except tk.TclError:
            pass

    def _egg_panel(self, parent):
        """알 칸. 알의 상태(말 한 줄, 자란 막대, 켜 둔 시간, 남은 시간)와
        자라는 곳(데리고 다니는지)을 보여준다."""
        box_bg = "#101623"
        sb = tk.Frame(parent, bg=box_bg, highlightthickness=2,
                      highlightbackground=U.LINE)
        sb.pack(fill="x", pady=(10, 0))
        top = tk.Frame(sb, bg=box_bg)
        top.pack(fill="x", padx=11, pady=(8, 4))
        U.marker_label(top, "알의 상태", bg=box_bg).pack(side="left")
        self.d_egg_mood = tk.Label(sb, text="", bg=box_bg, fg=U.FG, font=U.FONT_XS,
                                   anchor="w", justify="left",
                                   wraplength=DETAIL_W - 60)
        self.d_egg_mood.pack(fill="x", padx=11)
        self.d_egg_mood.bind("<Configure>", self._fit_note)
        self._egg_ratio = 0.0
        self._egg_fill_color = U.ACCENT
        self.d_egg_bar = tk.Canvas(sb, height=8, bg="#232b3d",
                                   highlightthickness=0, bd=0)
        self.d_egg_bar.pack(fill="x", padx=11, pady=(8, 0))
        self.d_egg_bar.bind("<Configure>", lambda _e: self._draw_egg_bar())
        self.d_egg_time = tk.Label(sb, text="", bg=box_bg, fg=U.FG_DIM,
                                   font=U.FONT_XS, anchor="w")
        self.d_egg_time.pack(fill="x", padx=11, pady=(3, 0))
        self.d_egg_left = tk.Label(sb, text="", bg=box_bg, fg=U.ACCENT_TEXT,
                                   font=U.FONT_B, anchor="w")
        self.d_egg_left.pack(fill="x", padx=11, pady=(4, 8))

        wb = tk.Frame(parent, bg=box_bg, highlightthickness=2,
                      highlightbackground=U.LINE)
        wb.pack(fill="x", pady=(10, 0))
        top = tk.Frame(wb, bg=box_bg)
        top.pack(fill="x", padx=11, pady=(8, 4))
        U.marker_label(top, "자라는 곳", bg=box_bg).pack(side="left")
        self.d_egg_where = tk.Label(wb, text="", bg=box_bg, fg=U.FG, font=U.FONT_XS,
                                    anchor="w", justify="left",
                                    wraplength=DETAIL_W - 60)
        self.d_egg_where.pack(fill="x", padx=11)
        self.d_egg_where.bind("<Configure>", self._fit_note)
        self.d_egg_note = tk.Label(
            wb, text=natural("알도 데리고 다니는 여섯 자리 중 하나를 차지합니다. "
                             "알을 데리고 다니는 동안에는 포켓몬이 그만큼 적게 "
                             "따라다닙니다."),
            bg=box_bg, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w", justify="left",
            wraplength=DETAIL_W - 60)
        self.d_egg_note.pack(fill="x", padx=11, pady=(4, 0))
        self.d_egg_note.bind("<Configure>", self._fit_note)
        self.d_egg_day = tk.Label(wb, text="", bg=box_bg, fg=U.FG_FAINT,
                                  font=U.FONT_XS, anchor="w")
        self.d_egg_day.pack(fill="x", padx=11, pady=(4, 8))

    def _draw_egg_bar(self):
        cv = getattr(self, "d_egg_bar", None)
        if cv is None:
            return
        try:
            cv.delete("all")
            w = cv.winfo_width()
            if w <= 1:
                return
            fill = int(w * self._egg_ratio)
            if fill > 0:
                cv.create_rectangle(0, 0, fill, 8, fill=self._egg_fill_color,
                                    outline="")
        except Exception:                                   # noqa: BLE001
            pass

    # ---------------- 바닥 ----------------
    def _bottom(self):
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x", side="bottom")
        bar = tk.Frame(self.win, bg=U.INK, height=U.h(58))
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        inner = tk.Frame(bar, bg=U.INK)
        inner.pack(fill="both", expand=True, padx=16)
        # 단추(38) + 위아래 10 = 58 = 줄 높이. 11 이면 윈도우 배율에서 2px 눌린다.

        # 단추 묶음이 둘이다: 평소의 것과, 여러 마리 고르기를 켰을 때의 것 (1.10.6). 한쪽만 담긴다.
        self.bar_normal = normal = tk.Frame(inner, bg=U.INK)
        normal.pack(side="left", fill="y")
        self.btn_party = U.PushButton(normal, "데리고 다니기", self.toggle_party,
                                      height=34)
        self.btn_party.pack(side="left", pady=10)
        self.btn_nick = U.ghost_button(normal, "별명 짓기", self.do_nickname,
                                       height=34)
        self.btn_nick.pack(side="left", padx=8, pady=10)
        self.btn_move = U.ghost_button(normal, "박스 옮기기", self.move_box,
                                       height=34)
        self.btn_move.pack(side="left", padx=(0, 8), pady=10)
        # 이로치만 누를 수 있다 (1.8.0). 고른 색은 모든 사람의 화면에 보인다.
        self.btn_tint = U.ghost_button(normal, "색 고르기", self.do_tint,
                                       height=34)
        self.btn_tint.pack(side="left", padx=(0, 8), pady=10)
        self.btn_release = U.PushButton(normal, "놓아주기", self.do_release,
                                        fill=U.DANGER_BG, fg=U.DANGER,
                                        shadow="#1a1013", hover="#3a2028",
                                        height=34, border=U.DANGER_LINE,
                                        font=U.FONT_S)
        self.btn_release.pack(side="left", pady=10)

        self.bar_multi = multi = tk.Frame(inner, bg=U.INK)
        self.btn_multi_move = U.PushButton(multi, "옮기기 (0마리)", self.move_checked, height=34)
        self.btn_multi_move.pack(side="left", pady=10)
        # 고른 것을 한 번에 놓아준다. 평소의 '놓아주기' 와 같은 붉은 단추 - 되돌릴 수 없다.
        self.btn_multi_release = U.PushButton(multi, "놓아주기 (0마리)", self.release_checked,
                                              fill=U.DANGER_BG, fg=U.DANGER,
                                              shadow="#1a1013", hover="#3a2028",
                                              height=34, border=U.DANGER_LINE,
                                              font=U.FONT_S)
        self.btn_multi_release.pack(side="left", padx=(8, 0), pady=10)
        self.btn_multi_all = U.ghost_button(multi, "이 화면 전부", self.check_all_shown, height=34)
        self.btn_multi_all.pack(side="left", padx=8, pady=10)
        self.btn_multi_clear = U.ghost_button(multi, "고르기 풀기", self.clear_checks, height=34)
        self.btn_multi_clear.pack(side="left", padx=(0, 8), pady=10)
        self.btn_multi_done = U.ghost_button(multi, "그만", self.exit_multi, height=34)
        self.btn_multi_done.pack(side="left", pady=10)

        self.status = tk.Label(inner, text="", bg=U.INK, fg=U.FG_FAINT,
                               font=U.FONT_S, justify="right", anchor="e")
        self.status.pack(side="right")
        # 글자가 커지면 (글자 크기 '크게·아주 크게') 단추 옆 남은 자리보다 알림 글이 길다 - 글씨를
        # 줄이지 않고 남은 폭에서 줄을 바꾼다. 줄 높이(58)에는 두 줄이 들어간다.
        inner.bind("<Configure>", lambda _e: self._wrap_status(), add="+")
        self.set_buttons(False)

    def _wrap_status(self):
        """바닥 알림 글의 줄 바꿈 폭 = 바닥 줄 폭 - 지금 보이는 단추 묶음 - 띄움."""
        try:
            inner = self.status.master
            bar = self.bar_multi if self.multi else self.bar_normal
            room = inner.winfo_width() - bar.winfo_reqwidth() - 12
            if room <= 40:
                return
            if int(self.status.cget("wraplength") or 0) != room:
                self.status.configure(wraplength=room)
        except (tk.TclError, AttributeError):
            pass

    def set_buttons(self, on):
        # 떠올리기 단추는 상세 칸에 있어서 바닥보다 나중에 만들어진다.
        rem = getattr(self, "btn_remember", None)
        for b in (self.btn_party, self.btn_nick, self.btn_release, rem, getattr(self, "btn_order", None),
                  getattr(self, "btn_tms", None), getattr(self, "btn_evs", None),
                  getattr(self, "btn_move", None), getattr(self, "btn_tint", None)):
            if b is not None:
                b.configure(state="normal" if on else "disabled")

    # ---------------- 데이터 ----------------
    def say(self, msg, color=None):
        self.status.configure(text=natural(msg or ""), fg=color or U.FG_FAINT)
        self._wrap_status()

    def reload(self):
        self.say("불러오는 중...")
        # 서버가 자고 있으면 깨는 데 1분까지 걸린다. 빈 창을 보여주면
        # 고장으로 오해하고 다시 누르거나 닫아 버린다.
        # 이미 떠 있으면 하나 더 띄우지 않는다. 겹쳐 띄우면 먼저 온 답이
        # 나중 것만 걷고, 먼저 띄운 것은 창을 덮은 채 남는다(가방과 같다).
        if self._wait is None:
            self._wait = ui_loading.Overlay(self.win, "포켓몬을 불러오는 중")

        def work():
            from . import eggs_ui
            api = self.app.api
            mons, eggs, boxes = api.pokemon_boxes()
            sprite_cache.ensure_many(
                api, [(m.get("num"), T.skin(m)) for m in mons if m.get("onDesktop")])
            # 목록의 지닌 도구 그림 (2.5.8, #898) - 처음 보는 도구만 받는다 (있으면 디스크에서 바로)
            for held in sorted(set(m.get("held") for m in mons if m.get("held"))):
                try:
                    item_icons.raw(api, held)
                except Exception:                               # noqa: BLE001
                    pass
            eggs_ui.fetch_icons(api, eggs)
            # 파티 프리셋 (1.10.3). 옛 서버에는 없다 - 없으면 그 줄을 숨길 뿐이다.
            try:
                party = api.party()
            except Exception:                               # noqa: BLE001
                party = None
            # 알도 한 줄씩 (1.4.1). 파티는 자리 순서, 박스는 알이 먼저.
            return box_filter.merge_eggs(mons, eggs), boxes, party
        U.run_async(self.root, work, self._loaded)

    def _loaded(self, got, err):
        w, self._wait = self._wait, None
        if err:
            if w:
                w.close()
            return self.say(getattr(err, "message", str(err)), U.DANGER)
        try:
            got = got if isinstance(got, tuple) else (got, None)
            mons, boxes = got[0], got[1]
            if boxes:
                self.boxes = boxes
            self.party = got[2] if len(got) > 2 else None
            self._paint_party()
            self.mons = mons or []
            self._show_mons()
        finally:
            if w:
                # **첫 화면이 그려진 뒤에 걷는다.** 맨 앞에서 걷으면 줄을
                # 만드는 동안 아무 표시 없이 창이 멈춘 것처럼 보였다(3~4초).
                # 첫 묶음은 이미 만들었으니 그것이 그려진 뒤(idle)에 걷는다.
                try:
                    self.root.after_idle(w.close)
                except tk.TclError:
                    w.close()

    def _show_mons(self):
        """self.mons 가 바뀌었다 - 고름 · 거르기 줄 · 알림 · 목록을 맞춘다 (전체를 받았을 때도, 바뀐 것만 받았을 때도)."""
        if self.checked:
            # 고름에서 서버에 더는 없는 것을 뺀다 - 놓아주기가 오류로 끝났어도 일부는 놓아졌을 수 있다
            have = set(int(m.get("id") or 0) for m in self.mons)
            self.checked = set(i for i in self.checked if i in have)
            if self.multi:
                self._paint_multi()
        self._refresh_filter_bar()
        # 다시 불러온 까닭(떠올리기 결과 같은 것)이 있으면 지우지 않고 남긴다.
        note, self._note = getattr(self, "_note", None), None
        self.say(*(note or ("",)))
        self._render(self.sel)

    # ---------------- 바뀐 것만 다시 받기 (2.5.0) ----------------
    # 예전에는 옮기기 · 데리고 다니기 · 별명 하나에도 상자 전체(GET /api/pokemon - 800마리면 1MB 넘게, 서버에서
    # 0.3초 넘게)를 다시 받았다. 큰 상자를 가진 사람이 정리를 하면 그것만으로 서버가 바빴다 (11/14 새벽 14분 동안
    # 492번, 122초). 이제 건드린 포켓몬과 파티만 받아(POST /api/pokemon/pick) 그 줄만 고친다.
    PICK_MAX = 1000                  # 서버(main.PICK_MAX)와 같다. 넘으면 전체를 받는다

    def refresh_some(self, ids=()):
        """건드린 포켓몬(ids)과 파티만 다시 받아 고친다. 못 받으면(옛 서버 · 오류) 전체를 다시 받는다.

        **파티는 늘 같이 받는다** - 하나를 넣거나 빼면 다른 것의 자리 번호가 움직이고, 파티 바꾸기는 박스에
        있던 것을 올린다. 창이 알던 파티(내려간 것)는 번호로 묻고, 새로 올라온 것은 서버가 붙여 준다.
        알(음수 번호)은 묻지 않는다 - 서버가 늘 전부 준다.
        """
        want = set(int(i) for i in ids or () if i is not None)
        want |= set(int(m["id"]) for m in self.mons if m.get("onDesktop"))
        want = sorted(i for i in want if i > 0)
        if len(want) > self.PICK_MAX:
            return self.reload()

        def done(r, err):
            if not self._alive():
                return
            if err or not isinstance(r, dict) or not isinstance(r.get("pokemon"), list):
                return self.reload()
            self._apply_pick(set(want), r)
        U.run_async(self.root, lambda: self.app.api.pokemon_pick(want), done)

    def _apply_pick(self, asked, r):
        """받은 것으로 줄을 고친다. 물었는데 안 온 것은 지운다 (놓아줬다). 차례는 서버의 전체 목록과 같게."""
        got = dict((int(m["id"]), m) for m in r.get("pokemon") or [])
        touched = set(asked) | set(got)
        mons = [m for m in self.mons if not m.get("isEgg") and int(m["id"]) not in touched]
        mons.extend(got.values())
        mons.sort(key=box_filter.server_order)
        eggs = r.get("eggs")
        if eggs is None:
            eggs = [m.get("egg") or {} for m in self.mons if m.get("isEgg")]
        if r.get("boxes"):
            self.boxes = r["boxes"]
        self.mons = box_filter.merge_eggs(mons, eggs)
        self._show_mons()

    # ---------------- 파티 프리셋 (1.10.3) ----------------
    def party_presets(self):
        """서버가 준 프리셋 목록 (번호 순). 없으면 빈 목록."""
        return list((self.party or {}).get("presets") or [])

    def party_active(self):
        return int((self.party or {}).get("active") or 1)

    def _fit_party_bar(self):
        """프리셋 줄이 한 줄에 안 들어가면 '이름 바꾸기' 를 아래 줄로 내리고 줄을 높인다.

        글자 크기 '크게·아주 크게' 에서 다섯 칸 + 단추가 목록 폭(창을 가장 작게 하면 606px)을 넘어
        단추가 눌려 잘렸다. 글씨는 줄이지 않는다 - 줄을 하나 더 쓴다. 보통 크기는 한 줄 그대로.
        """
        try:
            pbar, btn = self.party_bar, self.btn_party_name
            need = (self._party_lbl.winfo_reqwidth() + 20 + self.party_seg.frame.winfo_reqwidth()
                    + 10 + btn.holder.winfo_reqwidth() + 4)
            two = pbar.winfo_width() > 1 and need > pbar.winfo_width()
            if two == self._party_two:
                return
            self._party_two = two
            btn.pack_forget()
            if two:
                bh = btn.holder.winfo_reqheight()
                btn.pack(side="bottom", anchor="w", padx=(12, 0), pady=(0, 6), before=self._party_lbl)
                pbar.configure(height=U.h(40) + bh + 6)
            else:
                btn.pack(side="left", padx=(10, 0))
                pbar.configure(height=U.h(40))
        except (tk.TclError, AttributeError):
            pass

    def _paint_party(self):
        """프리셋 줄을 서버가 준 대로 칠한다. 프리셋이 없는 서버면 줄을 숨긴다."""
        rows = self.party_presets()
        try:
            if not rows:
                if self._party_shown:
                    self.party_bar.pack_forget()
                    self.party_line.pack_forget()
                    self._party_shown = False
                return
            if not self._party_shown:
                self.party_bar.pack(fill="x", before=self.filter_bar)
                self.party_line.pack(fill="x", before=self.filter_bar)
                self._party_shown = True
            for p in rows:
                cell = self.party_seg.cells.get(p.get("no"))
                if cell is not None:
                    cell.configure(text=p.get("name") or "파티 %d" % p.get("no"))
            self.party_seg.set(self.party_active())
        except tk.TclError:
            pass

    def use_party(self, no):
        """그 번호의 파티로 갈아탄다. 지금 파티는 서버가 지금 번호에 적어 둔다."""
        if self._party_busy or no == self.party_active():
            return
        self._party_busy = True
        self.say("파티를 바꾸는 중...")
        api = self.app.api

        def done(r, err):
            self._party_busy = False
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            self.party = r or self.party
            self._paint_party()
            # 다시 불러온 뒤에도 '무엇으로 바꿨는지' 가 남게 한다 (_loaded 가 _note 를 적는다)
            self._note = ((r or {}).get("message") or "파티를 바꿨습니다.", U.GOOD)
            # 고른 줄의 모습(금색 바탕 · 굵고 큰 이름)도 푼다. 예전에는 sel 만 비워서 그 줄이 고른 모습으로 남았고,
            # 다른 것을 고르면 이름이 크게 나오는 줄이 둘이 됐다 (게시판 #543 '이름 글씨가 크고 작게 섞여')
            prev, self.sel = self.sel, None
            r0 = self.rows.get(prev)
            if r0 is not None:
                r0.set_selected(False)
            self.refresh_some()                   # 내려간 것(창이 알던 파티) + 올라온 것(서버가 붙인다)만
            self.app.request_sync()               # 바탕화면의 포켓몬이 바뀐다
        U.run_async(self.root, lambda: api.party_use(no), done)

    def rename_party(self):
        no = self.party_active()
        now = next((p for p in self.party_presets() if p.get("no") == no), None) or {}
        limit = int((self.party or {}).get("nameMax") or 4)
        name = ask_text(self.win, "파티 이름",
                        "지금 쓰는 파티(%d번)의 이름을 적어 주세요. 비우면 '파티 %d' 로 돌아갑니다." % (no, no),
                        hint="%d자까지. 예: 랭크, 레이드, 바탕화면" % limit,
                        initial=now.get("name") if now.get("named") else "")
        if name is None:
            return
        if len(name) > limit:
            return self.say("파티 이름은 %d자까지입니다." % limit, U.DANGER)
        api = self.app.api

        def done(r, err):
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            self.party = r or self.party
            self._paint_party()
            self.say((r or {}).get("message") or "", U.GOOD)
        U.run_async(self.root, lambda: api.party_rename(no, name), done)

    # ---------------- 거르기 ----------------
    def _refresh_filter_bar(self):
        """박스에 있는 타입만 고를 수 있게 한다. 고르던 타입이 사라졌으면 푼다."""
        dex = self.app.dex
        _party, box = box_filter.split(self.mons)
        self.type_choices = box_filter.types_present(box, dex)
        if self.f_type and self.f_type != box_filter.MEGA and self.f_type not in self.type_choices:
            self.f_type = None
        self._show_type()

    def _show_type(self):
        dex = self.app.dex
        if self.f_type == box_filter.MEGA:
            name = "메가진화"                 # (목록의 '메가진화 가능' - 단추는 좁아서 줄여 적는다)
        else:
            name = (dex.type_name(self.f_type) if (dex and self.f_type)
                    else (self.f_type or "전체"))
        self.btn_type.configure(text="타입: %s" % name)

    def _type_rows(self):
        """드롭다운 줄 목록. 맨 위가 '전체' · '메가진화 가능'(12/22 게시판 #1326), 그 아래 박스에 있는 타입."""
        dex = self.app.dex
        rows = [{"text": "전체", "checked": self.f_type is None,
                 "command": lambda: self._set_type(None)},
                {"text": box_filter.MEGA_KR, "checked": self.f_type == box_filter.MEGA,
                 "command": lambda: self._set_type(box_filter.MEGA)}]
        if self.type_choices:
            rows.append(None)
        for t in self.type_choices:
            rows.append({"text": dex.type_name(t) if dex else t,
                         "checked": self.f_type == t,
                         "command": (lambda x=t: self._set_type(x))})
        return rows

    def _open_type_menu(self):
        """타입 드롭다운.

        맥에서는 tk.Menu 를 쓰면 안 된다 - aqua 의 NSMenu 는 여는 순간
        Tk 의 after 타이머와 부딪혀 앱이 죽는다 (ui_common.PopupMenu 머리말).
        ball_menu 와 같은 갈림길을 쓴다.
        """
        from . import platform_os as PLAT
        # 단추 바로 아래에 연다. PushButton 의 바깥 틀이 holder 다.
        w = getattr(self.btn_type, "holder", None)
        try:
            x = w.winfo_rootx()
            y = w.winfo_rooty() + w.winfo_height() + 2
        except Exception:                                   # noqa: BLE001
            x, y = self.win.winfo_rootx() + 80, self.win.winfo_rooty() + 120
        rows = self._type_rows()
        if not PLAT.NATIVE_MENU:
            return U.PopupMenu(self.root, rows, x, y, width=180)
        m = tk.Menu(self.root, tearoff=0, bg=U.BG2, fg=U.FG,
                    activebackground=U.BG4, activeforeground=U.FG,
                    bd=0, font=U.FONT_S)
        for row in rows:
            if row is None:
                m.add_separator()
                continue
            mark = "✓ " if row.get("checked") else "    "
            m.add_command(label=mark + row["text"], command=row["command"])
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()
        return m

    def _set_type(self, t):
        self.f_type = t
        self._show_type()
        self._refilter()

    # ---------------- ★ 즐겨찾기만 (게시판 #1147) ----------------
    def toggle_fav_only(self):
        """거르기 '★만' 을 켜고 끈다. 켜면 타입 · 이름 찾기처럼 **박스를 넘어** ★ 붙은 것만 보인다 (_searching)."""
        self.f_fav = not self.f_fav
        self._show_fav_only()
        self._refilter()

    def _show_fav_only(self):
        """'★만' 단추를 켜짐 · 꺼짐 모습으로. 켜지면 금빛 바탕 · 글씨 (테마는 판을 다시 그리며 f_fav 를 본다)."""
        b = getattr(self, "btn_fav_only", None)
        if b is None or not hasattr(b, "holder"):
            return
        on = bool(self.f_fav)
        b.fill = U.ACCENT_SOFT if on else U.BG3
        b._fg = U.ACCENT if on else U.FG
        b.hover = U.ACCENT_DARK if on else U.BG4
        b.configure(state="normal")

    # ---------------- PC 박스 ----------------
    def box_size(self):
        return int(self.boxes.get("size") or BOX_SIZE)

    def box_count(self):
        return int(self.boxes.get("count") or 32)

    def box_name(self, no):
        names = self.boxes.get("names") or {}
        return names.get(str(no)) or "박스 %d" % (no + 1)

    def box_used(self, no):
        """그 박스에 든 마릿수. 서버가 준 값이 있으면 그것을 먼저 쓴다."""
        used = self.boxes.get("used") or {}
        if str(no) in used:
            return int(used[str(no)])
        return sum(1 for m in self.mons
                   if not m.get("onDesktop") and int(m.get("box") or 0) == no)

    def _searching(self):
        """거르기가 걸려 있으면 **박스를 넘어 다 뒤진다** (찾기). ★만(#1147)도 거르기다."""
        return bool(self.f_type or self.f_fav or self.f_query.get().strip())

    def toggle_sort(self):
        """'개체값' 머리글을 눌렀다: 종족값 높은 순 ↔ 박스 순서."""
        self.set_sort("bst")

    def set_sort(self, key):
        """머리글을 눌렀다: 그 기준으로 줄 세워 본다. 같은 머리글을 다시 누르면 박스 순서로 돌아간다."""
        if key not in SORT_HEAD:
            return
        self.sort = None if self.sort == key else key
        self.rank_page = 0
        self._paint_sort()
        self.say("PC 박스 전체를 %s으로 봅니다. '%s' 머리글을 다시 누르면 박스로 돌아갑니다."
                 % (box_filter.SORT_KR[key], SORT_HEAD[key][2]) if self.sort else "박스 순서로 돌아왔습니다.",
                 U.FG_DIM)
        self._show(self.sel)

    def _paint_sort(self):
        """머리글과 그 칸의 표시.

        누를 수 있는 머리글에는 흐린 아래 화살표가 붙는다. 켜면 금색이 되고 화살표가 차례를 가리킨다
        (위: 낮은 것부터, 아래: 높은 것부터). 종족값으로 볼 때는 '개체값' 칸이 '종족값' 이 되고 줄마다
        그 칸에 종족값 합계가 적힌다 - 머리글은 늘 그 칸에 적힌 것의 이름이다.

        화살표는 켜져 있든 꺼져 있든 **같은 크기**로 그린다 (U.mark_image). lb.arrow 에 무엇을
        그렸는지 적어 둔다: 'hint'(꺼짐, 흐린 아래) · 'up' · 'down'.
        """
        for key, lb in getattr(self, "heads", {}).items():
            on = self.sort == key
            arrow = SORT_HEAD[key][3] if on else "down"
            color = U.ACCENT if on else U.FG_FAINT
            try:
                lb.configure(text=SORT_HEAD[key][1 if on else 0], fg=color, compound="right",
                             image=U.mark_image(lb, U.FONT_XS, color, arrow, left=U.h(2)))
                lb.arrow = arrow if on else "hint"
            except tk.TclError:
                pass
        for row in list(getattr(self, "rows", {}).values()):
            row.show_bst(self.sort == "bst")

    def rank_pages(self, total):
        """줄 세워 볼 때의 쪽 수 (한 쪽 = 한 박스 크기)."""
        return max(1, -(-int(total) // self.box_size()))

    def _page(self, delta):
        if self.sort and not self._searching():
            total = sum(1 for m in self.mons if not m.get("onDesktop"))
            no = max(0, min(self.rank_page + delta, self.rank_pages(total) - 1))
            if no == self.rank_page:
                return
            self.rank_page = no
            return self._show(self.sel)
        no = max(0, min(self.box_no + delta, self.box_count() - 1))
        if no == self.box_no:
            return
        self.box_no = no
        self._show(self.sel)

    def _paint_page(self, total):
        """박스 이름표와 단추."""
        if self._searching():
            self.lbl_page.configure(text="찾는 중 · %d마리" % total)
            for b in (self.btn_prev, self.btn_next, self.btn_rename):
                b.configure(state="disabled")
            return
        if self.sort:
            # 박스 대신 차례로 넘긴다: "1~30위 / 412" (종족값), "1~30 / 412마리" (그 밖)
            size, pages = self.box_size(), self.rank_pages(total)
            first = self.rank_page * size + 1
            form = "%d~%d위 / %d" if self.sort == "bst" else "%d~%d / %d마리"
            self.lbl_page.configure(text=(form % (first, min(total, first + size - 1), total))
                                    if total else "0마리")
            self.btn_rename.configure(state="disabled")
            self.btn_prev.configure(state="normal" if self.rank_page > 0 else "disabled")
            self.btn_next.configure(state="normal" if self.rank_page < pages - 1 else "disabled")
            return
        # 끝의 ▾ 가 "누르면 고를 수 있다" 는 표시다.
        self.lbl_page.configure(text="%s  %d/%d ▾" % (self.box_name(self.box_no),
                                                      self.box_used(self.box_no),
                                                      self.box_size()))
        self.btn_rename.configure(state="normal")
        self.btn_prev.configure(state="normal" if self.box_no > 0 else "disabled")
        self.btn_next.configure(
            state="normal" if self.box_no < self.box_count() - 1 else "disabled")

    def _box_rows(self):
        """박스 고르기 줄 (박스들 + 구분선 + 박스 안 순서). 지금 보는 박스에 표시가 붙는다."""
        return self._box_pick_rows() + [None] + self._box_order_rows()

    def _box_pick_rows(self):
        """박스마다 한 줄. 메뉴에서는 이 줄들만 굴러간다 (2.5.9, #1015 - U.ScrollMenu)."""
        rows = []
        for no in range(self.box_count()):
            rows.append({
                "text": "%s  (%d/%d)" % (self.box_name(no), self.box_used(no),
                                         self.box_size()),
                "checked": no == self.box_no,
                "command": (lambda x=no: self.goto_box(x)),
            })
        return rows

    def _box_order_rows(self):
        """박스 안 순서 (2.5.7, 게시판 #830 '박스 안에서만 도감순 · 이름순'). 모든 박스에 같이, 이 PC 에 기억한다.
        메뉴에서는 박스 목록 아래에 늘 보인다 (굴러가지 않는다)."""
        cur = self.box_order()
        rows = [{"text": "박스 안 순서", "header": True}]
        for key, kr in box_filter.BOX_ORDERS:
            rows.append({"text": kr, "checked": key == cur,
                         "command": (lambda k=key: self.set_box_order(k))})
        return rows

    def box_order(self):
        """박스 안 순서 (설정 boxOrder): "" 잡은 순 · num · name · level. 모르는 값이면 잡은 순."""
        key = (getattr(self.app, "settings", None) or {}).get("boxOrder") or ""
        return key if key in dict(box_filter.BOX_ORDERS) else ""

    def set_box_order(self, key):
        """이름표 메뉴에서 박스 안 순서를 골랐다. 모든 박스에 같이 · 이 PC 에 기억 · 어느 박스에 누가 있는지는 그대로."""
        key = key if key in dict(box_filter.BOX_ORDERS) else ""
        s = getattr(self.app, "settings", None)
        if s is None:
            return
        if (s.get("boxOrder") or "") == key:
            return
        s["boxOrder"] = key
        self._save_settings()
        self.say("박스 안을 %s으로 봅니다 (모든 박스)." % dict(box_filter.BOX_ORDERS)[key], U.FG_DIM)
        self._show(self.sel)

    def open_box_menu(self):
        """이름표를 누르면 뜨는 박스 목록. 고르면 그 박스로 바로 간다."""
        if self._searching():
            return self.say("찾는 중에는 박스를 고를 수 없습니다. 거르기를 먼저 지워 주세요.",
                            U.DANGER)
        if self.sort:
            return self.say("%s으로 보는 중입니다. '%s' 머리글을 다시 누르면 박스로 돌아갑니다."
                            % (box_filter.SORT_KR[self.sort], SORT_HEAD[self.sort][2]), U.DANGER)
        # 박스 줄만 굴러가고 '박스 안 순서' 는 그 아래에 늘 보인다. 열면 지금 보는 박스가 보이게 (2.5.9, #1015)
        return self._menu(self.lbl_page, self._box_pick_rows(), below=True,
                          scroll={"fixed": self._box_order_rows(), "focus": self.box_no})

    def goto_box(self, no):
        self._page(int(no) - self.box_no)

    def rename_box(self):
        """박스 이름 바꾸기. 비우면 기본 이름으로 돌아간다."""
        if self._searching() or self.sort:
            return self.say("찾는 중이거나 줄 세워 보는 중에는 박스 이름을 바꿀 수 없습니다.",
                            U.DANGER)
        no = self.box_no
        cur = (self.boxes.get("names") or {}).get(str(no), "")
        name = ask_text(self.win, "박스 이름", "이 박스를 뭐라고 부를까요?",
                        "비우면 기본 이름(박스 %d)으로 돌아갑니다" % (no + 1), cur)
        if name is None:
            return
        name = name.strip()

        def work():
            return self.app.api.set_box_name(no, name)

        def done(r, err):
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            self.boxes["names"] = (r or {}).get("names") or {}
            self._paint_page(0)
            self.say("박스 이름을 %s 로 바꿨습니다."
                     % self.box_name(no) if name else "기본 이름으로 되돌렸습니다.",
                     U.GOOD)
        U.run_async(self.root, work, done)

    def move_box(self):
        """고른 포켓몬을 다른 박스로. 어디로 보낼지 물어본다.

        맨 위 줄은 '여러 마리 골라 옮기기 · 놓아주기' 다 (1.10.6) - 누르면 고르기가 켜진다.
        """
        m = self.current()
        if not m:
            return
        head = [{"text": "여러 마리 골라 옮기기 · 놓아주기…", "checked": False, "command": self.enter_multi}]
        if m.get("isEgg"):
            self.say("알은 박스를 옮길 수 없습니다.", U.DANGER)
            return self._menu(self.btn_move, head)
        pid = m["id"]
        here = int(m.get("box") or 0)
        rows = []
        for no in range(self.box_count()):
            used = self.box_used(no)
            full = used >= self.box_size() and no != here
            rows.append({
                "text": "%s  (%d/%d)%s" % (self.box_name(no), used,
                                           self.box_size(),
                                           "  가득 참" if full else ""),
                "checked": no == here and not m.get("onDesktop"),
                "command": (lambda x=no: None) if full
                else (lambda x=no: self._do_move(pid, x)),
            })
        # 박스 줄만 굴러가고 맨 위 '여러 마리' 는 늘 보인다. 지금 박스가 보이게 연다 (2.5.9, #1015 - 박스가 늘었다)
        self._menu(self.btn_move, rows, scroll={"head": head, "focus": here})

    def _do_move(self, pid, no):
        def work():
            return self.app.api.set_box(pid, no)

        def done(r, err):
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            self._note = ("%s 로 옮겼습니다." % self.box_name(no), U.GOOD)
            self.box_no = no
            self.refresh_some([pid])
        U.run_async(self.root, work, done)

    # ---------------- 여러 마리 고르기 (1.10.6) ----------------
    @staticmethod
    def _can_check(m):
        """여러 마리 고르기에 넣을 수 있나: 박스에 있는 포켓몬만 (알과 데리고 다니는 것은 안 된다).

        놓아주기도 같은 고름을 쓴다 - 데리고 다니는 애는 한 마리씩 놓아준다 (바탕화면이 한꺼번에 비지 않게).
        """
        return bool(m) and not m.get("isEgg") and not m.get("onDesktop") and int(m.get("id") or 0) > 0

    def enter_multi(self):
        if self.multi:
            return
        self.multi = True
        self._last_check = None
        self.bar_normal.pack_forget()
        self.bar_multi.pack(side="left", fill="y", before=self.status)
        self._paint_multi()
        self.say("옮기거나 놓아줄 포켓몬을 눌러 고르세요. Shift 를 누른 채 누르면 사이의 것까지 고릅니다.", U.FG_DIM)

    def exit_multi(self):
        if not self.multi:
            return
        self.multi = False
        self.checked = set()
        self._last_check = None
        self._sync_checks()
        self.bar_multi.pack_forget()
        self.bar_normal.pack(side="left", fill="y", before=self.status)
        self.say("")
        if self.sel is not None:
            self.select(self.sel)            # 평소 단추의 글·잠금을 고른 줄에 맞춘다

    def _sync_checks(self):
        """만들어 둔 줄의 표시를 고름(self.checked)에 맞춘다."""
        for pid, row in self.rows.items():
            row.set_checked(pid in self.checked)

    def _paint_multi(self):
        n = len(self.checked)
        # 놓아주는 동안은 고른 것을 바꾸는 단추를 다 잠근다 (답이 오면 done 이 다시 칠한다)
        on = "normal" if n and not self._releasing else "disabled"
        self.btn_multi_move.configure(text="옮기기 (%d마리)" % n, state=on)
        self.btn_multi_release.configure(text="놓아주기 (%d마리)" % n, state=on)
        self.btn_multi_clear.configure(state=on)
        self.btn_multi_all.configure(state="disabled" if self._releasing else "normal")
        self.btn_multi_done.configure(state="disabled" if self._releasing else "normal")

    def toggle_check(self, pid, shift=False):
        """여러 마리 고르기에서 줄을 눌렀다. shift 면 방금 고른 줄부터 이 줄까지를 한꺼번에 고른다."""
        m = self._by_id.get(pid)
        if not self._can_check(m):
            return self.say("알과 데리고 다니는 포켓몬은 여러 마리 고르기에 넣을 수 없습니다 (박스의 포켓몬만 고릅니다).",
                            U.DANGER)
        order = self._page_ids
        if shift and self._last_check in order and pid in order:
            a, b = sorted((order.index(self._last_check), order.index(pid)))
            for i in order[a:b + 1]:
                if self._can_check(self._by_id.get(i)):
                    self.checked.add(i)
        elif pid in self.checked:
            self.checked.discard(pid)
        else:
            self.checked.add(pid)
        self._last_check = pid
        self._sync_checks()
        self._paint_multi()
        self.say("%d마리를 골랐습니다. 박스를 넘기거나 찾아서 더 고를 수 있습니다." % len(self.checked)
                 if self.checked else "옮기거나 놓아줄 포켓몬을 눌러 고르세요.", U.FG_DIM)

    def check_all_shown(self):
        """지금 박스 칸에 보이는 것을 전부 고른다 (한 박스, 또는 찾은 것 전부)."""
        add = [i for i in self._page_ids if self._can_check(self._by_id.get(i))]
        if not add:
            return self.say("이 화면에는 고를 포켓몬이 없습니다.", U.DANGER)
        self.checked.update(add)
        self._sync_checks()
        self._paint_multi()
        self.say("%d마리를 골랐습니다." % len(self.checked), U.FG_DIM)

    def clear_checks(self):
        self.checked = set()
        self._last_check = None
        self._sync_checks()
        self._paint_multi()
        self.say("고르기를 풀었습니다.", U.FG_DIM)

    def move_checked(self):
        """고른 것들을 어느 박스로 보낼지 물어본다. 자리가 모자란 박스는 고를 수 없다."""
        ids = [i for i in self.checked if self._can_check(self._by_id.get(i))]
        if not ids:
            return self.say("옮길 포켓몬을 먼저 골라 주세요.", U.DANGER)
        rows = []
        for no in range(self.box_count()):
            used = self.box_used(no)
            # 이미 그 박스에 있는 것은 자리를 새로 먹지 않는다
            coming = sum(1 for i in ids if int(self._by_id[i].get("box") or 0) != no)
            room = self.box_size() - used
            if not coming:
                note, ok = "  이미 여기", False
            elif coming > room:
                note, ok = "  자리 부족 (%d칸)" % max(0, room), False
            else:
                note, ok = "", True
            rows.append({
                "text": "%s  (%d/%d)%s" % (self.box_name(no), used, self.box_size(), note),
                "checked": False,
                "command": (lambda x=no: self._do_move_many(ids, x)) if ok else (lambda: None),
            })
        self._menu(self.btn_multi_move, rows, scroll={"focus": self.box_no})     # 굴러간다 (2.5.9, #1015)

    def _do_move_many(self, ids, no):
        ids = list(ids)
        self.say("옮기는 중...")

        def work():
            return self.app.api.move_boxes(ids, no)

        def done(r, err):
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            # 고르기는 켜 둔 채로, 고름만 비운다 - 박스를 정리할 때는 이어서 또 고른다.
            # 보던 자리도 그대로다 (한 마리 옮기기와 달리 옮긴 박스로 넘어가지 않는다).
            self.checked = set()
            self._last_check = None
            self._sync_checks()
            self._paint_multi()
            self._note = ("%d마리를 %s 로 옮겼습니다." % (len(ids), self.box_name(no)), U.GOOD)
            self.refresh_some(ids)
        U.run_async(self.root, work, done)

    def release_checked(self):
        """고른 것들을 한 번에 놓아준다: 확인 창 한 번 → 서버 한 번.

        탐험에 나가 있는 것은 처음부터 빼고 확인 창에 그렇게 적는다 (서버도 막는다 - 그사이 보냈을 수 있다).
        ★ 즐겨찾기(#1147)도 처음부터 빼고 확인 창에 적는다 (서버도 뺀다). 뺀 것은 고름에 남는다.
        서버가 막은 것(탐험·배틀 중, 그사이 없어짐)은 고름에 남겨 두고 까닭을 바닥에 적는다.
        """
        if self._releasing:                  # 앞 요청의 답을 기다리는 중 (단추는 잠겨 있다 - 그래도 한 번 더 막는다)
            return
        mons = [self._by_id[i] for i in self._page_order(self.checked) if self._can_check(self._by_id.get(i))]
        if not mons:
            return self.say("놓아줄 포켓몬을 먼저 골라 주세요.", U.DANGER)
        fav = [m for m in mons if m.get("favorite")]
        away = [m for m in mons if m.get("away") and not m.get("favorite")]
        go = [m for m in mons if not m.get("away") and not m.get("favorite")]
        if not go:
            if fav and not away:
                return self.say("고른 포켓몬이 모두 ★ 즐겨찾기라 놓아줄 수 없습니다. ★를 먼저 풀어 주세요.", U.INFO)
            if fav:
                return self.say("고른 포켓몬이 모두 ★ 즐겨찾기이거나 탐험에 나가 있어 놓아줄 수 없습니다.", U.INFO)
            return self.say("고른 포켓몬이 모두 탐험에 나가 있어 놓아줄 수 없습니다.", U.INFO)
        # ★ 가 섞였을 때만 넘긴다 - 확인 창을 바꿔 끼운 옛 검사(parent, mons, away)도 그대로 받게
        kept = {"fav": fav} if fav else {}
        if not confirm_release_many(self.win, go, away, **kept):
            return
        self._do_release_many([m["id"] for m in go], kept_fav=len(fav))

    def _page_order(self, ids):
        """고른 번호들을 화면에 보이는 순서로 (확인 창의 이름 목록이 박스에서 본 차례대로 나오게)."""
        ids = set(ids)
        order = [i for i in self._page_ids if i in ids]
        return order + sorted(ids - set(order))

    def _do_release_many(self, ids, kept_fav=0):
        """kept_fav = 고르긴 했지만 ★ 즐겨찾기라 처음부터 뺀 수 (#1147) - 알림 글의 '★ N마리' 에 더한다."""
        ids = list(ids)
        self._releasing = True
        self._paint_multi()
        self.say("놓아주는 중...")

        def work():
            return self.app.api.release_many(ids)

        def done(r, err):
            self._releasing = False
            if err:
                # 오류로 끝나도 일부는 놓아졌을 수 있다 (200마리씩 나눠 보내다 중간에 끊겼다, 답만 못 받았다).
                # 그래서 여기서 끝내지 않고 목록·바탕화면을 서버에 맞춘다 - 고름에서 사라진 것은 reload 가 뺀다.
                gone = set()
                self._note = (getattr(err, "message", str(err)), U.DANGER)
            else:
                gone = set(int(x.get("id")) for x in (r.get("released") or []))
                failed = r.get("failed") or []
                # ★ 로 뺀 것(서버가 그사이 붙은 것을 뺐다)은 막힌 것과 따로 센다 - 까닭은 '★ N마리' 한 마디로 족하다
                others = [x for x in failed if not x.get("favorite")]
                msg = r.get("message") or "%d마리를 보내주었습니다." % len(gone)
                if kept_fav:
                    from .api import Api
                    msg = Api._release_msg(len(gone), len(others), len(r.get("heldToBag") or []),
                                           n_fav=kept_fav + len(failed) - len(others))
                if others:
                    why = others[0].get("reason") or ""
                    msg = "%s %s" % (msg, why) if why and why not in msg else msg
                self._note = (msg, U.INFO if (failed or kept_fav) else U.GOOD)
            # 놓아준 것을 고른 채면 아무것도 안 고른 모습으로 (#512 - 다시 불러온 뒤 파티 첫 칸이 저절로 골라지지 않게).
            # 오류로 끝났으면 어느 것이 놓아졌는지 모르니 보낸 것 중 하나였으면 비운다.
            if self.sel is not None and self.sel in (set(ids) if err else gone):
                self.clear_selection()
            # 놓아준 것만 고름에서 뺀다. 막힌 것은 남겨 두어 무엇이 남았는지 보이게.
            self.checked = set(i for i in self.checked if i not in gone)
            self._last_check = None
            self._sync_checks()
            self._paint_multi()
            # 보낸 것을 모두 묻는다 - 놓아진 것은 안 오므로 지워지고, 막힌 것은 그대로 온다 (오류로 끝났어도 맞는다)
            self.refresh_some(ids)
            self.app.request_sync()
        U.run_async(self.root, work, done)

    def _menu(self, btn, rows, below=False, scroll=None):
        """단추 아래 드롭다운. 맥에서는 tk.Menu 가 after 타이머와 부딪혀
        앱이 죽으므로 U.PopupMenu 를 쓴다 (_open_type_menu 와 같다).

        btn 은 PushButton(바깥 틀이 holder) 이거나 그냥 위젯이다. below 면
        그 바로 밑에 연다. scroll 을 주면({"fixed": 줄들, "focus": 번호}) 어느 OS 든
        U.ScrollMenu - rows 는 정해진 높이 안에서 굴러가고 fixed 는 그 아래에 (박스 고르기, #1015).
        """
        from . import platform_os as PLAT
        w = getattr(btn, "holder", None) or btn
        try:
            x = w.winfo_rootx()
            y = (w.winfo_rooty() + w.winfo_height() + 2 if below
                 else w.winfo_rooty() - U.h(20))
        except Exception:                                   # noqa: BLE001
            x, y = self.win.winfo_rootx() + 80, self.win.winfo_rooty() + 120
        if scroll is not None:
            return U.ScrollMenu(self.root, rows, x, y, width=220, **scroll)
        if not PLAT.NATIVE_MENU:
            return U.PopupMenu(self.root, rows, x, y, width=220)
        m = tk.Menu(self.root, tearoff=0, bg=U.BG2, fg=U.FG,
                    activebackground=U.BG4, activeforeground=U.FG, bd=0,
                    font=U.FONT_S)
        for row in rows:
            if row is None:
                m.add_separator()
                continue
            if row.get("header"):
                m.add_command(label=row["text"], state="disabled")
                continue
            m.add_command(label=("✓ " if row.get("checked") else "    ")
                          + row["text"], command=row["command"])
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()
        return m

    def _reveal(self, pid):
        """그 포켓몬이 있는 박스로 옮긴다 (거름망에 걸려 있으면 푼다).

        바탕화면 도트를 두 번 눌러 열면 그 포켓몬을 고른 채로 열리는데,
        한 박스만 그리므로 다른 박스에 있으면 줄이 없다.
        """
        if getattr(self, "_revealing", False) or pid not in self._by_id:
            return False
        m = self._by_id[pid]
        self._revealing = True
        try:
            if self._searching():
                self.f_type = None
                self.f_fav = False
                self.f_query.set("")
                self._show_type()
                self._show_fav_only()
            if self.sort:
                self.sort = None                 # 그 포켓몬이 든 박스를 보여 줘야 한다
                self._paint_sort()
            if not m.get("onDesktop"):
                self.box_no = int(m.get("box") or 0)
            self._show(pid)
            return True
        finally:
            self._revealing = False

    def _query_changed(self):
        self._refilter()

    def _refilter(self):
        if not hasattr(self, "inner"):
            return
        self._show(self.sel)

    # ---------------- 줄 ----------------
    def _render(self, keep=None):
        """새로 받은 목록에 줄을 맞춘다.

        **줄을 다 부수고 새로 만들지 않는다.** 예전에는 다시 불러올 때마다,
        거르기 글자를 하나 칠 때마다 이백 줄(위젯 2,500개)을 부수고 새로
        만들어서 1~5초씩 멈췄다. 이제 줄은 id 로 들고 있다가
          · 그대로인 포켓몬은 그 줄을 그대로 쓰고
          · 줄에 보이는 값(이름, 레벨, 파티/박스 ...)이 바뀐 것만 새로 만들고
          · 없어진 포켓몬의 줄만 부순다.
        무엇을 어디에 보여줄지는 _show 가 정한다.
        """
        self._stop_rows()
        dex = self.app.dex
        self._by_id = dict((m["id"], m) for m in self.mons)
        # 여러 마리 고르기: 없어졌거나 그사이 데리고 다니게 된 것은 고름에서 뺀다
        self.checked = set(i for i in self.checked if self._can_check(self._by_id.get(i)))
        for pid, row in list(self.rows.items()):
            m = self._by_id.get(pid)
            if m is None or row.dex is not dex or _row_sig(m) != row.sig:
                self._drop_row(pid)
            else:
                row.mon = m
        self._show(keep)

    def _show(self, keep=None):
        """거름망에 맞는 줄만 **순서대로** 담는다.

        보이던 줄은 건드리지 않는다. 안 보일 줄만 빼고, 새로 보일 줄은
        제자리(순서상 바로 앞 줄의 뒤)에 끼운다. 없는 줄은 그때 만든다.

        끼우는 것은 나눠 한다(U.Chunked). 처음 화면에 나오는 줄은 창을
        붙이느라 한 줄에 몇 ms 씩 들어서, 이백 줄을 한꺼번에 담으면 그것만으로
        몇 초 멈췄다. 안 보일 줄도 맨 끝에 만들어만 둔다 - 거름망을 풀 때
        새로 만들지 않고 담기만 하려고.

        담긴 줄은 늘 파티 순서, 박스 순서 그대로다. 그래서 담는 도중에 또
        거르기를 바꿔도 남은 일만 버리고 거기서부터 다시 맞추면 된다.
        """
        self._stop_rows()
        party, box, page_box, box_all, filtered = self._view_lists()
        want = {"party": [m["id"] for m in party],
                "box": [m["id"] for m in page_box]}

        for sec in ("party", "box"):
            order = self._shown[sec]
            stay = set(want[sec])
            for pid in [p for p in order if p not in stay]:
                self._hide_row(pid)
                order.remove(pid)
            # 다시 불러왔더니 앞뒤가 바뀌었다(파티를 끌어서 바꿨다). 끼워
            # 넣기로는 못 고치니 그 칸의 줄을 다 빼고 새 순서로 다시 담는다.
            packed = set(order)
            if order != [p for p in want[sec] if p in packed]:
                for pid in order:
                    self._hide_row(pid)
                del order[:]

        if box_all:
            self._sep_label.configure(
                # 이 박스에 몇 마리인지는 위 막대(박스 이름표)가 보여준다.
                text=("PC 박스 · %d마리 중 %d마리" % (box_all, len(box)) if filtered
                      else "PC 박스 · %d마리" % box_all)
                + (" · " + box_filter.SORT_KR[self.sort] if self.sort else ""))
            if not self._sep_on:
                # 박스가 비어 있었으니 담긴 박스 줄이 없다. 끝에 붙이면 된다.
                self._sep.pack(fill="x")
                self._box_top.pack(fill="x")
                self._sep_on = True
        elif self._sep_on:
            self._sep.pack_forget()
            self._box_top.pack_forget()
            self._sep_on = False
        if box_all and filtered and not box:
            # ★만 만 켰는데 없다 (#1147) - 거름망 말 대신 붙이는 법을 적는다
            only_fav = self.f_fav and not (self.f_type or self.f_query.get().strip())
            self._nomatch.configure(text=("★ 즐겨찾기한 포켓몬이 박스에 없습니다. 고른 포켓몬의 '%s' 를 누르면 붙습니다."
                                          % FAV_OFF) if only_fav else "거름망에 맞는 포켓몬이 박스에 없습니다.")
            self._nomatch.pack(pady=22)
        else:
            self._nomatch.pack_forget()

        # 할 일: (칸, id, 순서상 바로 앞 id). 앞 줄은 이미 담겨 있거나 이
        # 목록에서 먼저 담긴다. 칸이 None 이면 만들어만 둔다.
        plan = []
        for sec in ("party", "box"):
            packed = set(self._shown[sec])
            prev = None
            for pid in want[sec]:
                if pid not in packed:
                    plan.append((sec, pid, prev))
                prev = pid
        wanted = set(want["party"]) | set(want["box"])
        self._rows_job = U.Chunked(self.win, plan, self._place_row,
                                   first=FIRST_ROWS, size=CHUNK_ROWS,
                                   on_done=lambda: self._prune_rows(wanted))

        # 행이 줄었을 수 있다. 스크롤 위치가 남아 빈 화면이 보이지 않게
        # 여기서 다시 맞춘다.
        self.fit_scroll()
        self.count.configure(text=self.count_text(party))
        shown = want["party"] + want["box"]
        if keep and keep in wanted:
            self.select(keep)
        elif shown and not self._keep_empty:
            self.select(shown[0])

    def _view_lists(self):
        """지금 보일 것: (파티, 거름망에 맞는 박스 전부, 이 쪽에 보일 박스 것, 박스 전체 마릿수, 거르는 중인가).

        박스 이름표도 여기서 칠하고(_paint_page), 이 쪽의 순서(_page_ids - 여러 마리 고르기의 Shift)도 적는다.
        """
        # 거름망은 박스에만. 데리고 다니는 여섯은 늘 그대로 보인다.
        party, box = box_filter.apply_box(self.mons, self.app.dex, self.f_type,
                                          self.f_query.get(), self.f_fav)
        box_all = len(self.mons) - len(party)
        filtered = bool(self.f_type or self.f_fav or self.f_query.get().strip())
        if self.sort:
            box = box_filter.sort_by(box, self.app.dex, self.sort)
        # **한 박스만 그린다.** 줄 하나에 위젯이 열서너 개라 수백 마리를 다
        # 만들면 창이 느려진다. 거르기가 걸려 있으면 박스를 넘어 다 뒤진다.
        if self._searching():
            page_box = box
        elif self.sort:
            # 줄 세워 보기: 박스를 넘어 전부를 줄 세우되, 한 번에 한 박스 크기만큼만 그린다.
            size = self.box_size()
            self.rank_page = max(0, min(self.rank_page, self.rank_pages(len(box)) - 1))
            page_box = box[self.rank_page * size:(self.rank_page + 1) * size]
        else:
            page_box = box_filter.box_order(
                [m for m in box if int(m.get("box") or 0) == self.box_no], self.app.dex, self.box_order())
        self._paint_page(len(box))
        self._page_ids = [m["id"] for m in page_box]
        return party, box, page_box, box_all, filtered

    def count_text(self, party):
        """머리줄의 '보유 N마리 · 데리고 다니는 중 n마리'."""
        n_egg = sum(1 for m in self.mons if m.get("isEgg"))
        party_egg = sum(1 for m in party if m.get("isEgg"))
        if n_egg:
            return ("보유 %d마리 · 알 %d개  ·  데리고 다니는 중 %d마리 + 알 %d개"
                    % (len(self.mons) - n_egg, n_egg, len(party) - party_egg, party_egg))
        return "보유 %d마리  ·  데리고 다니는 중 %d마리" % (len(self.mons), len(party))

    def _place_row(self, item):
        """할 일 하나 - 줄이 없으면 만들고, 칸이 있으면 제자리에 담는다."""
        sec, pid, prev = item
        row = self.rows.get(pid)
        if row is None:
            m = self._by_id.get(pid)
            if m is None:
                return
            # 고름은 만들 때 칠한다. 다 만든 뒤 이백 줄을 다시 칠하지 않는다.
            row = Row(self.inner, m, self.app.dex, self.select, self._dnd,
                      selected=(pid == self.sel), cols=self.cols)
            row.show_bst(self.sort == "bst")    # 종족값 순으로 보는 중에 새로 만든 줄
            if pid in self.checked:
                row.set_checked(True)           # 여러 마리 고르기로 골라 둔 것 (다른 박스에 다녀왔다)
            self.rows[pid] = row
        if sec is None:
            return                          # 안 보일 줄. 만들어만 둔다
        order = self._shown[sec]
        if prev is not None:
            row.pack(after=self.rows[prev].line)
            order.insert(order.index(prev) + 1, pid)
            return
        # 칸의 맨 앞. 담긴 줄이 있으면 그 앞, 없으면 칸의 자리에.
        if order:
            row.pack(before=self.rows[order[0]].f)
        elif sec == "party" and self._sep_on:
            row.pack(before=self._sep)
        elif sec == "box":
            row.pack(after=self._box_top)
        else:
            row.pack()
        order.insert(0, pid)

    def _hide_row(self, pid):
        """줄을 목록에서 뺀다 (부수지는 않는다 - 다시 보일 때 담기만 한다)."""
        row = self.rows[pid]
        row.forget()
        self._hide_seq += 1
        row.hidden_at = self._hide_seq

    def _prune_rows(self, wanted):
        """숨긴 줄이 ROW_KEEP 보다 많으면 오래된 것부터 치운다 (조금씩 끊어서 - 넘기는 순간에 멈추지 않게).

        보이는 줄을 다 담은 뒤에 부른다. 치우는 도중에 목록이 다시 바뀌면 _stop_rows 가 남은 일을 버린다.
        """
        hidden = [pid for pid in self.rows if pid not in wanted]
        over = len(hidden) - ROW_KEEP
        if over <= 0:
            return
        hidden.sort(key=lambda pid: getattr(self.rows[pid], "hidden_at", 0))
        self._prune_job = U.Chunked(self.win, hidden[:over], self._drop_row, first=0, size=KEEP_CHUNK)

    def _drop_row(self, pid):
        row = self.rows.pop(pid, None)
        if row is None:
            return
        for order in self._shown.values():
            if pid in order:
                order.remove(pid)
        row.destroy()

    def _stop_rows(self):
        """남은 줄 일을 버린다. 새로 맞추기 전에 반드시 부른다 - 안 그러면
        옛 계획의 줄이 새 목록 사이에 끼어든다."""
        for name in ("_rows_job", "_prune_job"):
            job = getattr(self, name)
            if job is not None:
                job.cancel()
                setattr(self, name, None)

    def _ensure_built(self, pid):
        """아직 안 만든 줄을 고르면 남은 줄을 지금 다 만든다.

        나눠 만드는 동안에도 고를 수 있다 - 도트를 두 번 눌러 관리 창을
        열면 app.pet_open 이 목록이 오자마자 select 를 부른다. 고른 줄은
        늘 있어야 끌어서 옮기기나 칠하기가 그 줄을 찾는다.
        """
        job = self._rows_job
        if (pid in self.rows or pid not in self._by_id
                or job is None or not job.pending):
            return
        job.flush()

    # ---------------- 끌어서 옮기기 ----------------
    # 누른 채로 이만큼 움직여야 '끄는 것' 으로 본다. 이게 없으면 클릭할 때
    # 손이 조금만 떨려도 순서가 바뀐다.
    DRAG_SLOP = 6

    def _drag_press(self, pid, e):
        self._drag = {"pid": pid, "x": e.x_root, "y": e.y_root, "moved": False}

    def _drag_move(self, e):
        d = getattr(self, "_drag", None)
        if not d or self.multi:
            return                         # 여러 마리 고르기 중에는 끌어서 바꾸지 않는다
        if not d["moved"]:
            # 옆으로도 본다 - 테마 박스는 파티 칸이 박스 칸 옆이라 곧게 옆으로 끌면 세로로는 안 움직인다
            if max(abs(e.x_root - d["x"]), abs(e.y_root - d["y"])) < self.DRAG_SLOP:
                return
            d["moved"] = True
            try:
                self.win.configure(cursor="hand2")
            except Exception:                               # noqa: BLE001
                pass
        self._show_line(self._row_at(e))

    def _drag_release(self, e):
        d = getattr(self, "_drag", None)
        self._drag = None
        self._hide_line()
        try:
            self.win.configure(cursor="")
        except Exception:                                   # noqa: BLE001
            pass
        if not d:
            return
        if not d["moved"]:
            # 그냥 누른 것이다. 예전처럼 고르기만 한다.
            if self.multi:
                # 여러 마리 고르기: 고름을 붙였다 뗀다 (상세 칸도 그 포켓몬으로 바꾼다)
                self.toggle_check(d["pid"], shift=bool(getattr(e, "state", 0) & 0x0001))
            return self.select(d["pid"])
        dst = self._row_at(e)
        if dst is None or dst == d["pid"]:
            return
        self._apply_drop(d["pid"], dst)

    def _row_at(self, e):
        """지금 손가락이 올라가 있는 줄의 id. 없으면 None."""
        try:
            w = self.win.winfo_containing(e.x_root, e.y_root)
        except Exception:                                   # noqa: BLE001
            return None
        shown = self._shown["party"] + self._shown["box"]
        while w is not None:
            # **담긴 줄만 본다.** 거름망에 걸려 숨긴 줄도 self.rows 에는 남아
            # 있지만 화면에 없으니 그 위에 놓을 수도 없다.
            for pid in shown:
                row = self.rows[pid]
                if w is row.f or w in row.cells:
                    return pid
            w = getattr(w, "master", None)
        return None

    def _show_line(self, pid):
        """바꿀 상대를 짚어 준다.

        예전에는 줄 아래에 선을 그었는데, 그건 "여기 끼워 넣는다" 는
        뜻이다. 지금은 **맞바꾸기**라 그 줄 전체를 테두리로 감싼다 -
        누구와 바꾸는지가 보여야 한다.
        """
        self._hide_line()
        row = self.rows.get(pid)
        if not row or (self._drag or {}).get("pid") == pid:
            return                         # 자기 자신에게는 표시하지 않는다
        try:
            f = tk.Frame(row.f, bg=U.ACCENT)
            f.place(x=0, y=0, relwidth=1.0, relheight=1.0)
            f.lower()                      # 글자를 가리지 않게 뒤로
            inner = tk.Frame(f, bg=row.base)
            inner.place(x=2, y=2, relwidth=1.0, relheight=1.0,
                        width=-4, height=-4)
            self._line = f
        except Exception:                                   # noqa: BLE001
            self._line = None

    def _hide_line(self):
        ln = getattr(self, "_line", None)
        if ln is not None:
            try:
                ln.destroy()
            except Exception:                               # noqa: BLE001
                pass
        self._line = None

    def _apply_drop(self, src, dst):
        """src 와 dst 가 **자리를 맞바꾼다.**

        끼워 넣기가 아니라 맞바꾸기다. 두 마리를 집어서 서로 바꿔 든다고
        생각하면 된다.

          파티 안에서    -> 둘의 순서가 서로 바뀐다
          박스 것 -> 파티 -> 박스 것이 그 자리로, 파티에 있던 것이 박스로
          파티 것 -> 박스 -> 파티 것이 박스로, 박스에 있던 것이 그 자리로
          박스 안에서    -> 아무 일도 없다 (박스에는 순서가 없다)
        """
        a = next((m for m in self.mons if m["id"] == src), None)
        b = next((m for m in self.mons if m["id"] == dst), None)
        if not a or not b or src == dst:
            return
        a_party = bool(a.get("onDesktop"))
        b_party = bool(b.get("onDesktop"))
        party = [m["id"] for m in self.mons if m.get("onDesktop")]

        if a_party and b_party:
            # 둘 다 파티. 자리를 맞바꾼다.
            ia, ib = party.index(src), party.index(dst)
            party[ia], party[ib] = party[ib], party[ia]
            plan = [("order", party)]
            msg = "자리를 바꿨습니다."
        elif a_party != b_party:
            # 하나는 파티, 하나는 박스. 파티에 있던 것이 내려가고 그 자리로
            # 박스에 있던 것이 올라온다.
            # **내리고 나서 올려야** 한다 - 파티가 꽉 차 있으면 먼저
            # 올리려다 "최대 6마리" 로 막힌다.
            up, down = (src, dst) if b_party else (dst, src)
            at = party.index(down)
            order = list(party)
            order[at] = up                 # 내려간 자리에 올라온 것을 넣는다
            plan = [("down", down), ("up", up), ("order", order)]
            msg = "자리를 바꿨습니다."
        else:
            return                         # 박스끼리는 순서가 없다

        self.say("옮기는 중...")

        def work():
            api = self.app.api
            for kind, arg in plan:
                if kind == "down":
                    api.set_desktop(arg, False)
                elif kind == "up":
                    api.set_desktop(arg, True)
                elif kind == "order":
                    api.set_order(arg)

        U.run_async(self.root, work, self._after(msg, [src, dst]))

    def current(self):
        return next((m for m in self.mons if m["id"] == self.sel), None)

    def select(self, pid):
        self._keep_empty = False
        if pid not in self.rows and self._reveal(pid):
            return
        self._ensure_built(pid)
        prev, self.sel = self.sel, pid
        # 바뀐 두 줄만 칠한다. 고른 줄은 늘 하나라 나머지는 이미 안 고른
        # 모습이다 - 예전에는 누를 때마다 이백 줄을 전부 다시 칠했다.
        # 숨긴 줄도 칠해 둔다(다시 보일 때 맞는 모습으로 나온다).
        for i in set((prev, pid)):
            r = self.rows.get(i)
            if r is not None:
                r.set_selected(i == pid)
        # 고른 모습이 남은 다른 줄 (sel 만 바뀌고 칠이 안 풀린 줄 - #543). selected 만 보므로 Tk 를 부르지 않는다.
        # DP 테마는 rows 에 줄 대신 None 을 둔다 (줄을 캔버스에 그린다) - 그런 칸은 건너뛴다
        for i, r in list(self.rows.items()):
            if r is not None and getattr(r, "selected", False) and i != pid:
                r.set_selected(False)
        m = self.current()
        if m:
            self.show_detail(m)
            self.set_buttons(True)
            self.btn_party.configure(
                text="박스로 보내기" if m.get("onDesktop") else "데리고 다니기")
            if m.get("isEgg"):
                # 알에는 별명을 못 짓고 놓아줄 수도 없다.
                self.btn_nick.configure(state="disabled")
                self.btn_release.configure(state="disabled")
            elif m.get("away") and not m.get("onDesktop"):
                # 탐험에 나가 있다 (1.10.4). 돌아올 때까지 꺼낼 수도 놓아줄 수도 없다 - 단추가 까닭을 말한다.
                self.btn_party.configure(text="탐험 중", state="disabled")
                self.btn_release.configure(state="disabled")
            # 색 고르기는 이로치만
            self.btn_tint.configure(
                state="normal" if m.get("shiny") and not m.get("isEgg") else "disabled")

    # ---------------- 상세 그리기 ----------------
    def _draw_exp_bar(self):
        cv = getattr(self, "d_exp_bar", None)
        if cv is None:
            return
        try:
            cv.delete("all")
            w = cv.winfo_width()
            if w <= 1:
                return              # 아직 자리가 안 잡혔다. Configure 때 다시.
            fill = int(w * self._exp_ratio)
            if fill > 0:
                cv.create_rectangle(0, 0, fill, 8, fill=U.ACCENT, outline="")
        except Exception:                                   # noqa: BLE001
            pass

    def _exp(self, info):
        """다음 레벨까지 얼마나 남았는지."""
        got, need = info.get("expInLevel"), info.get("expToNext")
        if got is None or need is None:
            # 옛 서버는 이 값을 안 보낸다. 0/0 으로 그리면 "다 찼다" 처럼
            # 보이므로 아예 비운다 - 틀린 것을 보여주느니 낫다.
            self._exp_ratio = 0.0
            self.d_exp_num.configure(text="")
        elif not need:
            # 최대 레벨. 0/0 으로 두면 "0%" 가 되어 다 잃은 것처럼 보인다.
            self._exp_ratio = 1.0
            self.d_exp_num.configure(text="최대 레벨")
        else:
            self._exp_ratio = max(0.0, min(1.0, got / float(need)))
            self.d_exp_num.configure(
                text="%s / %s  ·  다음까지 %s  (%.0f%%)"
                     % (format(got, ","), format(need, ","),
                        format(max(0, need - got), ","), 100.0 * got / need))
        self._draw_exp_bar()

    def _friendship(self, m):
        """친밀도로 진화하는 종이면 얼마나 남았는지 보여준다.

        숫자만 있으면 그게 뭘 향해 가는지 알 수가 없다. 하트로 대강을
        보이고, 남은 시간을 함께 적는다 - 바탕화면에 데리고 다니는
        시간으로 오르기 때문에 '얼마나 더 켜 두면 되는지' 가 곧 답이다.
        """
        box = getattr(self, "d_friend", None)
        if box is None:
            return
        for w in box.winfo_children():
            w.destroy()
        f = m.get("friendship")
        if not f:
            box.pack_forget()
            return
        box.pack(fill="x", pady=(8, 0))
        now, need = f["now"], f["need"]
        hearts = int(round(5.0 * min(1.0, now / float(need or 1))))
        line = tk.Frame(box, bg=U.BG2)
        line.pack(fill="x")
        tk.Label(line, text="친밀도", bg=U.BG2, fg=U.FG_DIM,
                 font=U.FONT_XS).pack(side="left")
        tk.Label(line, text="  " + "♥" * hearts + "♡" * (5 - hearts),
                 bg=U.BG2, fg=U.PINK, font=U.FONT_S).pack(side="left")
        tk.Label(line, text="  %d / %d" % (now, need), bg=U.BG2,
                 fg=U.FG_FAINT, font=U.FONT_XS).pack(side="left")
        if now >= need:
            msg = "곧 진화합니다"
        elif f["hours"] >= 1:
            msg = "%.0f시간쯤 더 데리고 다니면 진화합니다" % f["hours"]
        else:
            msg = "조금만 더 데리고 다니면 진화합니다"
        if f.get("luxury"):
            msg += "  (럭셔리볼 2배)"
        if f.get("soothe"):
            msg += "  (평온의방울 1.5배)"
        tk.Label(box, text=msg, bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_XS,
                 anchor="w").pack(fill="x", pady=(2, 0))

    def _evolution(self, m):
        """진화 칸을 채운다. 진화하지 않는 종이면 칸째 뺀다.

        도구 이름을 아직 모르면 **기다리지 않는다.** id 로 먼저 적고 상점
        목록을 따로 받아 온 뒤 다시 적는다 (_load_item_names).
        """
        box = getattr(self, "d_evo", None)
        if box is None:
            return
        for w in self.d_evo_lines.winfo_children():
            w.destroy()
        dex = self.app.dex
        lines = evo_lines(dex, m, self._item_kr)
        if not lines:
            box.pack_forget()
            return
        if self._item_kr is None and evo_items(dex, m):
            self._load_item_names()
        for text in lines:
            lb = tk.Label(self.d_evo_lines, text=text, bg="#101623", fg=U.FG,
                          font=U.FONT_XS, anchor="w", justify="left",
                          wraplength=DETAIL_W - 60)
            lb.pack(fill="x", pady=(0, 2))
            # 특성 설명과 같은 이유로 폭을 자리가 잡힌 뒤에 잰다.
            lb.bind("<Configure>", self._fit_note)
        box.pack(fill="x", pady=(10, 0), before=self._d_stats)

    def _load_item_names(self):
        """도구 한글 이름을 상점 목록에서 **창마다 한 번** 받는다.

        도구 고르기 창도 같은 목록(/api/shop)을 받지만 가방 개수가 바뀌므로
        그건 열 때마다 새로 받는다. 이름은 안 바뀌니 여기서 한 번이면 된다.
        못 받으면 빈 표로 두고 id 로 적는다 - 고를 때마다 다시 물으면 서버가
        안 될 때 요청만 쌓인다. 창을 다시 열면 다시 받는다.
        """
        if self._item_kr_busy:
            return
        self._item_kr_busy = True
        api = self.app.api

        def work():
            r = api.shop() or {}
            return dict((it["id"], it.get("kr") or it["id"])
                        for it in (r.get("items") or []) if it.get("id"))

        def done(names, err):
            self._item_kr_busy = False
            self._item_kr = {} if err else (names or {})
            m = self.current()
            if m is None:
                return
            try:
                self._evolution(m)
            except tk.TclError:
                pass                    # 그사이 창을 닫았다
        U.run_async(self.root, work, done)

    def show_detail(self, m):
        self._fish_line(m)                          # 알 · 낚지 않은 포켓몬이면 그 줄을 뺀다
        if m.get("isEgg"):
            return self._show_egg(m)
        if self._d_egg.winfo_manager():
            self._d_egg.pack_forget()
        if not self._d_mon.winfo_manager():
            self._d_mon.pack(fill="x")
        info = m.get("info", {})
        dex = self.app.dex
        self.d_num.configure(text="No.%04d" % m.get("num", 0))
        self.d_name.configure(text=info.get("name", m["species"]),
                              fg=U.SHINY if m.get("shiny") else U.ACCENT_TEXT)
        g = U.gender_mark(m.get("gender"))
        self.d_gender.configure(text=g, fg=U.gender_color(m.get("gender")))
        self.d_lv.configure(text="Lv.%d" % m["level"])
        self._paint_fav(m)

        sp = _species_of(dex, m)
        # 특성·성격은 아래 칸에 설명과 함께 따로 둔다. 여기 또 적으면
        # 같은 말이 두 번 나온다.
        bits = [(sp or {}).get("kind", "")]
        if m.get("formKr"):
            bits.append(m["formKr"])
        if m.get("shiny"):
            bits.append("★ 색이 다른 개체")
        bits.append(ribbon_text(m))                 # 리본 (포스크탑 올림픽)
        self.d_sub.configure(text="  ·  ".join(x for x in bits if x.strip()))

        for w in self.d_types.winfo_children():
            w.destroy()
        for t in (sp or {}).get("types", []):
            U.chip(self.d_types, dex.type_name(t), U.TYPE_COLOR.get(t, U.BG3),
                   font=U.FONT_S, padx=10, pady=2).pack(side="left", padx=(0, 4))
        kind_ = L.kind_of(m.get("num"))
        if kind_:
            U.chip(self.d_types, EGG_KIND[kind_], _egg_color(kind_),
                   font=U.FONT_S, padx=10, pady=2).pack(side="left", padx=(6, 0))

        hidden = info.get("hiddenAbility")
        self._trait("ability",
                    (info.get("ability") or "?")
                    + ("  (숨은 특성)" if hidden else ""),
                    info.get("abilityNote"))
        self._trait("nature", (info.get("nature") or "?") + " 성격",
                    info.get("natureNote"))
        # 테라 타입 (2.5.0). 옛 서버는 이 칸을 안 준다 - 그때는 '?' 로 둔다.
        self._trait("tera", tera_label(m), tera_note(m))
        self.d_trait["tera"][0].configure(fg=U.TYPE_COLOR.get(m.get("teraType"), U.FG)
                                          if m.get("teraSet") else U.FG_FAINT)

        self._exp(info)
        self._show_held(m)

        stats = info.get("stats", {})
        # **info 의 개체값을 쓴다** (m["ivs"] 가 아니라). 병뚜껑을 쓴 능력은
        # 여기서 31 로 와서, 올라간 능력치와 숫자가 맞는다. 전에는 원래
        # 개체값을 그대로 보여줘서 "병뚜껑이 반영이 안 된다" 로 보였다.
        ivs = info.get("ivs") or m.get("ivs", {})
        evs = info.get("evs") or {}
        hyper = info.get("hyper") or {}
        mx = max(list(stats.values()) or [1])
        for k, _l in STAT_ROWS:
            val, cv, ivl = self.bars[k]
            v = stats.get(k, 0)
            iv = int(ivs.get(k, 0))
            ev = int(evs.get(k, 0))
            val.configure(text=str(v))
            cv.delete("all")
            col = U.GOOD if iv == 31 else (U.ACCENT if iv >= 26 else "#63637d")
            cv.create_rectangle(0, 0, int(86 * v / mx) if mx else 0, 7,
                                fill=col, outline="")
            ivl.configure(text="개체 %d%s" % (iv, "✦" if hyper.get(k) else ""),
                          fg=U.GOOD if iv == 31 else U.FG_DIM)
        # 종족값 합계를 같이 보여준다. 이게 없으면 "600족" 인지 아닌지
        # 화면에서 알 수가 없다 - 개체값(0~31 씩 굴리는 것)과 종족값(종마다
        # 정해진 것)은 다른 값인데, 능력치가 낮으면 둘 다 뭉뚱그려
        # "개체값이 낮다" 로 보인다.
        bst = sum((sp or {}).get("base", {}).get(k, 0)
                  for k in ("hp", "atk", "def", "spa", "spd", "spe"))
        note = "종족값 %d  ·  개체값 %d / 186" % (bst, info.get("ivTotal", 0))
        if any(hyper.values()):
            note += "   (✦ 병뚜껑으로 31 로 쳐줌)"
        self.d_ivsum.configure(text=note)
        # 노력치. **배틀로 조용히 쌓이는데 여태 볼 데가 없었다** - 능력치에는
        # (노력치 / 4) 만큼 그대로 들어간다. 줄마다 붙이면 칸을 넘겨서
        # 글자가 잘리므로 여기 한 줄로 모은다.
        got = [(lab, int(evs.get(k, 0))) for k, lab in STAT_ROWS if evs.get(k)]
        if got:
            self.d_evsum.configure(
                text="노력치 %d / %d   ·   %s"
                     % (info.get("evTotal", 0), P.EV_TOTAL_MAX,
                        "  ".join("%s %d" % (lab, v) for lab, v in got)))
        else:
            self.d_evsum.configure(
                text="노력치 0 / %d   ·   배틀에서 쓰러뜨리면 쌓입니다"
                     % P.EV_TOTAL_MAX)
        self._friendship(m)
        self._evolution(m)
        self.bond.show(m)

        for w in self.d_moves.winfo_children():
            w.destroy()
        self._move_cells = []
        moves = info.get("moves", [])
        kr_moves = self._moves_by_kr(dex)
        # 가면·플레이트처럼 지닌 것으로 타입이 바뀐 기술 (1.13.1, 게시판 #259). 서버가 실어 준다.
        shown = list(m.get("moveTypes") or [])
        for i, mv in enumerate(moves[:4]):
            md = kr_moves.get(mv) if dex else None
            if i < len(shown) and shown[i] and md:
                md = dict(md, type=shown[i])
            col = U.TYPE_COLOR.get((md or {}).get("type"), U.BG3)
            cell = tk.Frame(self.d_moves, bg=col, highlightthickness=2,
                            highlightbackground=col, cursor="hand2")
            cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=2, pady=2)
            name = tk.Label(cell, text=mv, bg=col, fg="#14141a",
                            font=U.FONT_B, cursor="hand2")
            name.pack(pady=(4, 0))
            # 타입만 적혀 있어서 물리인지 특수인지 알 수가 없었다.
            # 칸이 좁으니 `불꽃 · 특수 · 90` 까지만.
            sub = "%s · %s" % (dex.type_name((md or {}).get("type")) if dex else "",
                               MT.short_line(md))
            note = tk.Label(cell, text=sub, bg=col, fg="#2a2a35",
                            font=U.FONT_XS, cursor="hand2")
            note.pack(pady=(0, 4))
            # 칸 안쪽 글씨에도 같이 걸어야 한다. 클릭은 글씨가 먼저 받는다.
            for w in (cell, name, note):
                w.bind("<Button-1>",
                       lambda _e, n=i, d=md, t=mv: self.pick_move(n, d, t))
            self._move_cells.append((cell, col))
        for c in (0, 1):
            self.d_moves.grid_columnconfigure(c, weight=1)
        self._paint_pending(m, dex)
        # 포켓몬을 바꾸면 아까 고른 기술의 설명이 남아 있으면 안 된다.
        self.pick_move(None, None, None)

        self.load_art(m)

    def _show_egg(self, m):
        """알을 골랐다. 전설인지 환상인지, 얼마나 자랐는지, 부화까지 얼마나
        남았는지, 지금 자라고 있는지(데리고 다니는지)를 보여준다."""
        from . import eggs_ui
        e = m.get("egg") or {}
        kind = e.get("kind")
        color = _egg_color(kind)
        pct, _hours = box_filter.egg_progress(e)
        need = max(1, int(e.get("needSec") or 1))
        got = max(0, min(need, int(e.get("gotSec") or 0)))

        self.d_num.configure(text="알")
        self.d_name.configure(text=e.get("name") or "포켓몬 알", fg=color)
        self.d_gender.configure(text="")
        self.d_lv.configure(text="%d%%" % pct)
        self._paint_fav(None)                       # 알에는 ★ 가 없다 (놓아줄 수도 없다)
        self.d_sub.configure(text=EGG_SUB.get(kind, "무엇이 태어날까?"))
        for w in self.d_types.winfo_children():
            w.destroy()
        U.chip(self.d_types, EGG_KIND.get(kind, "알"), color, font=U.FONT_S,
               padx=10, pady=2).pack(side="left")

        if self._d_mon.winfo_manager():
            self._d_mon.pack_forget()
        if not self._d_egg.winfo_manager():
            self._d_egg.pack(fill="x")

        self.d_egg_mood.configure(text=eggs_ui.mood(e))
        self._egg_ratio = got / float(need)
        self._egg_fill_color = color
        self._draw_egg_bar()
        self.d_egg_time.configure(text="켜 둔 시간 %s / %s  (%d%%)"
                                       % (_hm(got), _hm(need), pct))
        self.d_egg_left.configure(text=eggs_ui.hours_text(e.get("leftSec")))
        if e.get("onDesktop"):
            self.d_egg_where.configure(
                text="데리고 다니는 중 - 게임을 켜 둔 시간만큼 자랍니다.", fg=U.GOOD)
        else:
            self.d_egg_where.configure(
                text=natural("박스에 있어 자라지 않습니다. 데리고 다녀야 "
                             "부화까지의 시간이 흐릅니다."), fg=U.DANGER)
        day = _local_day(e.get("createdAt"))
        self.d_egg_day.configure(text=("받은 날 %s" % day) if day else "")
        self._egg_art(kind)

    def _egg_art(self, kind):
        """상세 칸 그림 - 알 도구 그림을 크게. 받은 게 없으면 글자로."""
        from . import eggs_ui
        self.stop_anim()
        self._art_gen += 1          # 늦게 온 포켓몬 도트가 알 위에 붙지 않게
        try:
            ph = item_icons.photo(eggs_ui.EGG_ITEM.get(kind, "LEGENDEGG"), ART_H - 20)
        except Exception:                                   # noqa: BLE001
            ph = None
        if ph is None:
            self.d_art.configure(image="", text="알", fg=_egg_color(kind))
        else:
            self.d_art.configure(image=ph, text="")

    def _moves_by_kr(self, dex):
        """한글 기술 이름 -> 기술. 도감이 그대로면 한 번만 만든다.

        예전에는 기술 칸마다 919개를 처음부터 훑었다. 같은 이름이 둘이면
        예전처럼 먼저 나온 것을 쓴다.
        """
        moves = (dex.moves or {}) if dex else {}
        got = self._kr_moves
        if got is not None and got[0] is moves:
            return got[1]
        table = {}
        for x in moves.values():
            table.setdefault(x.get("kr"), x)
        self._kr_moves = (moves, table)
        return table

    def _paint_pending(self, m, dex):
        """레벨업 때 자리가 없어 못 배운 기술을 기술 칸 아래에 적는다."""
        pending = [dex.move_name(k) if dex else k for k in (m.get("pending") or [])]
        if not pending:
            self.d_pending.pack_forget()
            return
        self.d_pending.configure(text=natural(
            "배우려던 기술: %s  ·  기술 떠올리기에서 무료로 배울 수 있습니다."
            % ", ".join(pending)))
        self.d_pending.pack(fill="x", pady=(5, 0), after=self.d_moves)

    # ---------------- ★ 즐겨찾기 (게시판 #1147) ----------------
    def _paint_fav(self, m):
        """상세 칸의 ★ 단추를 이 포켓몬에 맞춘다. m 이 없거나 알이면 뺀다.
        테마(skins/)는 이 단추를 요약 칸 캔버스에 그리므로(_paint_detail) 여기서는 아무것도 안 한다."""
        b = getattr(self, "btn_fav", None)
        art = getattr(self, "_fav_art", None)
        if b is None or art is None or not hasattr(b, "holder"):
            return
        if not m or m.get("isEgg"):
            b.holder.place_forget()
            return
        b._fg = FAV_COLOR if m.get("favorite") else U.FG
        b.configure(text=fav_label(m), state="normal")
        b.holder.place(in_=art, relx=1.0, x=-8, y=6, anchor="ne")

    def toggle_favorite(self):
        """고른 포켓몬의 ★ 를 붙이거나 뗀다. 서버가 답한 값으로 줄 · 칸 · 상세를 다시 칠한다.

        옛 서버(이 길이 없다 - 앱을 먼저 내고 서버를 나중에 올리는 사이)면 api 가 '서버 업데이트 뒤에' 말로 올린다 -
        창은 그 말만 적고 그대로 쓴다. ★만 으로 보던 중에 떼면 그 포켓몬은 목록에서 빠지므로 고름을 비운다
        (다른 줄이 저절로 골라지지 않게 - 놓아준 뒤와 같다, #512).
        """
        m = self.current()
        if not m or m.get("isEgg") or self._fav_busy:
            return
        pid, want = m["id"], not m.get("favorite")
        self._fav_busy = True

        def done(r, err):
            self._fav_busy = False
            if not self._alive():
                return
            if err:
                from .api import FAV_OLD_SERVER
                msg = getattr(err, "message", str(err))
                return self.say(msg, U.INFO if msg == FAV_OLD_SERVER else U.DANGER)
            on = bool((r or {}).get("favorite", want))
            for x in self.mons:
                if x.get("id") == pid and not x.get("isEgg"):
                    x["favorite"] = on
            name = (m.get("info") or {}).get("name") or "포켓몬"
            if on:
                msg = "%s 에 ★ 즐겨찾기를 붙였습니다. ★를 풀기 전에는 놓아줄 수 없습니다." % name
            else:
                msg = "%s 의 ★ 즐겨찾기를 풀었습니다." % name
            gone = self.f_fav and not on and not m.get("onDesktop")      # ★만 으로 보던 박스 칸에서 빠진다
            if gone and self.sel == pid:
                self.clear_selection()
            self._note = (msg, U.GOOD)
            self._show_mons()
        U.run_async(self.root, lambda: self.app.api.favorite(pid, want), done)

    # ---------------- 기술 순서 (게시판 #1127 · #1132) ----------------
    def do_move_order(self):
        """아는 기술의 순서를 바꾼다. 순서만 바꾸므로 돈도 안 들고 서버에 다시 묻지도 않는다 -
        그사이 기술이 바뀌었으면 서버가 막고(409) 다시 열라고 한다."""
        m = self.current()
        if not m or m.get("isEgg"):
            return
        moves = list(m.get("moves") or [])
        if len(moves) < 2:
            return self.say("기술이 하나뿐이라 바꿀 순서가 없습니다.")
        from . import ui_move_order
        pid = m["id"]
        name = (m.get("info") or {}).get("name") or m.get("nickname") or "포켓몬"
        new = ui_move_order.ask_move_order(self.win, name, moves, getattr(self.app, "dex", None))
        if not new:
            return
        self.say("기술 순서를 바꾸는 중...")

        def done(res, err):
            if not self._alive():
                return
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            msg = (res or {}).get("message") or "기술 순서를 바꿨습니다."
            self.say(msg, U.GOOD)
            self._note = (msg, U.GOOD)
            self.refresh_some([pid])
            self.app.request_sync()

        U.run_async(self.root, lambda: self.app.api.move_order(pid, new), done)

    # ---------------- 기술머신 (게시판 #1182) ----------------
    def do_tms(self):
        """이 포켓몬이 배울 수 있는 가진 기술머신을 받아 와서 고르게 하고, 네 개면 잊을 기술도 같은 창에서 묻는다.

        목록은 **누를 때마다 서버에 묻는다** (/api/tms/{pid}) - 그사이 기술머신을 주웠거나 기술이 바뀌었을 수 있다.
        가르치기는 가방 기술머신 칸(ui_tms.teach)과 같은 /api/tms/use 다. 기술머신은 써도 없어지지 않는다.
        """
        m = self.current()
        if not m or m.get("isEgg"):
            return
        pid = m["id"]
        name = (m.get("info") or {}).get("name") or m.get("nickname") or "포켓몬"
        self.say("배울 수 있는 기술머신을 불러오는 중...")
        wait = ui_loading.Overlay(self.win, "배울 수 있는 기술머신을 불러오는 중", slow=ui_loading.LEARN_SLOW)

        def listed(r, err):
            wait.close()
            if not self._alive():
                return
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            cur = self.current()
            if not cur or cur["id"] != pid:
                return self.say("")          # 그사이 다른 포켓몬을 골랐다
            self.say("")
            self._ask_tms(pid, name, r or {}, list(m.get("moves") or []))

        U.run_async(self.root, lambda: self.app.api.tms_for(pid), listed)

    def _ask_tms(self, pid, name, r, moves):
        from . import ui_tm_for_mon

        usable = r.get("usable") or []
        known = r.get("moves") if r.get("moves") is not None else moves
        # 기술이 네 개면 잊을 기술도 **같은 창에서** 묻는다 (게시판 #1125 - 맥에서는 창을 닫고 바로 띄운 창이 안 보였다)
        got = ui_tm_for_mon.ask_tm_for_mon(self.win, name, usable, known, getattr(self.app, "dex", None),
                                           r.get("canLearn"))
        if got is None:
            return
        if got is False:
            return self.say("배우지 않았습니다.")
        no, forget = got
        t = next((x for x in usable if x.get("no") == no), {})
        kr = t.get("kr") or "기술머신"
        self.say("가르치는 중...")
        # **끝날 때까지 창을 덮는다** (가방 기술머신 칸 · 떠올리기와 같다 - 두 번 눌리지 않고, 느린 인터넷에서도 보인다)
        wait = ui_loading.Overlay(self.win, "기술을 가르치는 중", slow=ui_loading.LEARN_SLOW)

        def done(res, err):
            wait.close()
            if not self._alive():
                return
            if err and not getattr(err, "status", 0):
                return self._tms_failed(pid, name, no, kr, err)     # 응답이 안 왔다
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)   # 서버가 거절했다
            if (res or {}).get("needForget"):
                # 그사이 기술이 네 개가 됐다. 목록부터 다시 받는다.
                return self.say("기술이 네 개가 됐습니다. 다시 눌러 주세요.", U.DANGER)
            self._tms_taught(pid, (res or {}).get("message") or natural("%s이(가) %s을(를) 배웠다!" % (name, kr)))

        U.run_async(self.root, lambda: self.app.api.tm_use(no, pid, forget), done)

    def _tms_taught(self, pid, msg):
        """배웠다. 결과 말을 남기고 이 포켓몬의 기술 칸을 다시 받는다. 가방의 기술머신 칸이 떠 있으면 그것도 다시 읽는다
        (가르친 뒤 ui_tms 가 하듯 - 오른쪽 '배울 수 있는 포켓몬' 의 '이미 배움' 이 맞게). 기술머신은 안 줄어서 가방 개수는 그대로다."""
        self.say(msg, U.GOOD)
        self._note = (msg, U.GOOD)
        self.refresh_some([pid])
        self.app.request_sync()
        find = getattr(self.app, "_tm_pane", None)
        pane = find() if find else None
        if pane is not None:
            try:
                pane.reload()
            except Exception:                               # noqa: BLE001
                pass

    def _tms_failed(self, pid, name, no, kr, err):
        """응답을 못 받았다 (인터넷). 서버에서는 배웠을 수도 있으니 먼저 확인한다 (가방 기술머신 칸의 _teach_failed 와 같다)."""
        wait = ui_loading.Overlay(self.win, "결과를 확인하는 중", slow=ui_loading.LEARN_SLOW)

        def done(r, e2):
            wait.close()
            if not self._alive():
                return
            row = next((t for t in (r or {}).get("usable") or [] if t.get("no") == no), None)
            if not e2 and row and row.get("known"):
                return self._tms_taught(pid, natural("%s이(가) %s을(를) 배웠다!" % (name, kr)))
            self.say(natural("%s을(를) 가르치지 못했습니다. 다시 눌러 주세요. (%s)"
                             % (kr, getattr(err, "message", err))), U.DANGER)

        U.run_async(self.root, lambda: self.app.api.tms_for(pid), done)

    # ---------------- 기술 떠올리기 ----------------
    def do_remember(self):
        """떠올릴 기술을 받아 와서 고르게 하고, 네 개면 무엇을 잊을지도 묻는다.

        목록·값·가진 돈은 **누를 때마다 서버에 묻는다.** 상세 칸에 들고 있는
        것은 오래됐을 수 있다(그사이 배틀로 레벨이 올랐거나 돈이 들어왔다).
        """
        m = self.current()
        if not m or m.get("isEgg"):
            return
        pid = m["id"]
        self.say("떠올릴 수 있는 기술을 불러오는 중...")
        wait = ui_loading.Overlay(self.win, "떠올릴 수 있는 기술을 불러오는 중",
                                  slow=ui_loading.LEARN_SLOW)

        def listed(r, err):
            wait.close()
            if not self._alive():
                return
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            cur = self.current()
            if not cur or cur["id"] != pid:
                return self.say("")          # 그사이 다른 포켓몬을 골랐다
            self.say("")
            self._ask_remember(pid, r)

        U.run_async(self.root, lambda: self.app.api.remember_list(pid), listed)

    def _ask_remember(self, pid, r):
        from . import ui_remember

        dex = getattr(self.app, "dex", None)
        name = r.get("name") or "포켓몬"
        # 기술이 네 개면 잊을 기술도 **같은 창에서** 묻는다 (게시판 #1125 - 맥에서는 창을 닫고 바로 띄운
        # '무엇을 버릴까' 창이 안 보여서 떠올리기가 아무 반응이 없었다).
        got = ui_remember.ask_remember_forget(self.win, name, r.get("remember") or [],
                                              r.get("cost", 0), r.get("money", 0),
                                              r.get("moves") or [], dex)
        if got is None:
            return
        if got is False:
            # 잊을 기술을 고르다 닫았거나 떠올릴 기술 쪽을 골랐다 - 돈을 안 낸다.
            return self.say("떠올리지 않았습니다.")
        pick, forget = got
        self.say("떠올리는 중...")
        # **끝날 때까지 창을 덮는다.** 두 번 눌리지 않고, 느린 인터넷에서도 눌린 게 보인다.
        wait = ui_loading.Overlay(self.win, "기술을 떠올리는 중", slow=ui_loading.LEARN_SLOW)

        def done(res, err):
            wait.close()
            if not self._alive():
                return
            if err and not getattr(err, "status", 0):
                return self._remember_failed(pid, name, pick, err)
            if err:
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            if res.get("needForget"):
                # 그사이 기술이 네 개가 됐다. 목록부터 다시 받는다.
                return self.say("기술이 네 개가 됐습니다. 다시 눌러 주세요.", U.DANGER)
            msg = res.get("message") or "떠올렸습니다."
            if res.get("cost"):
                msg += "  (%s원)" % "{:,}".format(int(res["cost"]))
            self.say(msg, U.GOOD)
            self._note = (msg, U.GOOD)
            self.refresh_some([pid])
            self.app.request_sync()

        U.run_async(self.root, lambda: self.app.api.remember(pid, pick, forget), done)

    def _remember_failed(self, pid, name, pick, err):
        """응답이 안 왔다(인터넷). 서버에서는 떠올렸을 수도 있으니 먼저 확인한다.

        돈은 서버가 기술을 바꾸는 순간에만 받으므로, 기술이 안 바뀌었으면 돈도
        그대로다.
        """
        dex = getattr(self.app, "dex", None)
        kr = dex.move_name(pick) if dex else pick
        wait = ui_loading.Overlay(self.win, "결과를 확인하는 중", slow=ui_loading.LEARN_SLOW)

        def done(r, e2):
            wait.close()
            if not self._alive():
                return
            if not e2 and pick in ((r or {}).get("moves") or []):
                msg = natural("%s이(가) %s을(를) 떠올렸다!" % (name, kr))
                self._note = (msg, U.GOOD)
                self.say(msg, U.GOOD)
                self.refresh_some([pid])
                self.app.request_sync()
                return
            if e2:
                return self.say(natural("인터넷 연결이 불안정합니다. 기술 칸이 바뀌지 않았으면 "
                                        "다시 눌러 주세요. (%s)" % getattr(err, "message", err)),
                                U.DANGER)
            self.say(natural("%s을(를) 떠올리지 못했습니다. 돈은 나가지 않았습니다. 다시 눌러 주세요."
                             % kr), U.DANGER)

        U.run_async(self.root, lambda: self.app.api.remember_list(pid), done)

    def _alive(self):
        try:
            return bool(self.win.winfo_exists())
        except Exception:                                   # noqa: BLE001
            return False

    def pick_move(self, idx, md, name):
        """기술 하나를 골라 설명을 띄운다. idx 가 None 이면 접는다."""
        for i, (cell, col) in enumerate(self._move_cells):
            try:
                cell.configure(highlightbackground=U.FG if i == idx else col)
            except Exception:                               # noqa: BLE001
                pass
        self._move_pick = idx
        if idx is None:
            self.d_move_box.pack_forget()
            return
        md = md or {}
        self.d_move_stat.configure(text=MT.stat_line(md, name or "?"))
        self.d_move_desc.configure(text=MT.desc(md))
        self.d_move_box.pack(fill="x", pady=(7, 0))
        self._show_move_box()

    def _show_move_box(self):
        """설명이 화면 밖에 뜨면 누른 보람이 없다. 보이는 데까지 굴린다.

        기술 칸은 상세 칸 맨 아래라, 설명이 붙으면 그만큼 더 아래로
        밀려난다. 노트북처럼 세로가 짧은 화면에서는 눌러도 아무 일도
        안 일어난 것처럼 보인다.
        """
        try:
            # 설명을 붙인 자리까지 곧바로 굴려야 해서 예약을 기다리지 않고
            # 지금 맞춘다. fit_now 는 밀린 배치를 여기서 한 번 끝내므로
            # 비싸다 - 기술을 누를 때만 온다.
            self.d_fit.fit_now()
            total = max(1, self.d_canvas.bbox("all")[3])
            view = self.d_canvas.winfo_height()
            if total <= view:
                return          # 다 보인다. 굴릴 것이 없다
            # 기술 칸은 포켓몬 칸(_d_mon) 안에 있다. 그 칸의 자리만큼 더한다.
            bottom = (self._d_mon.winfo_y() + self.d_move_box.winfo_y()
                      + self.d_move_box.winfo_height())
            if bottom <= self.d_canvas.canvasy(0) + view:
                return          # 이미 보인다. 건드리면 오히려 튄다
            # 여유를 넉넉히 둔다. 딱 맞춰 굴리면 바깥 여백(pady) 때문에
            # 마지막 줄이 한 줄 잘린 채로 걸린다.
            self.d_canvas.yview_moveto(
                max(0.0, (bottom - view + 22) / float(total)))
        except Exception:                                   # noqa: BLE001
            pass

    def load_art(self, m):
        """상세 칸 도트를 붙인다.

        **푸는 일은 전부 작업 스레드에서 한다.** 예전에는 받은 GIF 를 Tk
        스레드에서 풀고 48프레임에 투명색을 입혀서, 고를 때마다 0.2초씩
        멈췄다. 이제 Tk 스레드는 다 풀린 그림을 PhotoImage 로 감싸기만 한다.
        만든 것은 최근 ART_KEEP 마리만큼 들고 있다가 다시 고르면 곧바로 쓴다.
        """
        self.stop_anim()
        # 늦게 온 답은 버린다. 같은 포켓몬을 빨리 두 번 고르면(거르기 글자를
        # 칠 때마다 다시 고른다) 답이 둘 오는데, 둘 다 붙이면 움직임 고리가
        # 둘 돌아서 두 배로 빨라진다.
        self._art_gen += 1
        gen = self._art_gen
        # **바탕화면에서 입고 있는 모습을 따른다** (1.10.6). 메가진화한 모습으로 걷는 중이면 여기도
        # 그 모습이다 - 바탕화면에서는 메가인데 이 창만 원래 모습이었다 (제보 #193).
        num = self.look_num(m)
        key = (num, T.skin(m), ART_H)
        got = self._art.get(key)
        if got is not None:
            self._art.move_to_end(key)
            return self._show_art(*got)
        self.d_art.configure(image="", text="...", fg=U.FG_FAINT)
        api = self.app.api

        def work():
            path = sprite_cache.ensure(api, num, T.skin(m))
            if not path and num != m.get("num"):
                # 메가 폼의 그림을 못 받았다. 원래 모습으로라도 보여 준다.
                path = sprite_cache.ensure(api, m.get("num"), T.skin(m))
            if not path:
                return None
            anim = sprites.load_animation(path, target_height=ART_H,
                                          min_scale=0.2, max_scale=3.0)
            return ([sprites.to_rgba(f, anim.key)
                     for f in anim.frames[sprites.RIGHT]], anim.durations)

        def done(r, err):
            if gen != self._art_gen:
                return                      # 그사이 다른 것을 골랐다
            if err or not r or not r[0]:
                self.d_art.configure(text="도트 없음")
                return
            try:
                photos = [ImageTk.PhotoImage(img) for img in r[0]]
            except Exception:
                self.d_art.configure(text="도트 없음")
                return
            self._art[key] = (photos, r[1])
            while len(self._art) > ART_KEEP:
                self._art.popitem(last=False)   # 가장 오래 안 본 것부터
            self._show_art(photos, r[1])
        U.run_async(self.root, work, done)

    def look_num(self, m):
        """상세 칸에 그릴 모습의 번호: 바탕화면에서 메가 모습으로 걷는 중이면 그 폼, 아니면 제 번호."""
        fn = getattr(self.app, "look_num", None)
        try:
            n = fn(m) if fn else None
        except Exception:                                   # noqa: BLE001
            n = None
        return n or m.get("formNum") or m.get("num")

    def refresh_look(self, pid=None):
        """바탕화면의 모습이 바뀌었다 (메가 모습으로 걷기를 켰다·껐다). 그 포켓몬을 보고 있으면 다시 그린다."""
        m = self.current()
        if m and not m.get("isEgg") and (pid is None or m.get("id") == pid):
            self.load_art(m)

    def _show_art(self, photos, durations):
        self.photos = photos
        self.anim_durs = durations
        self.anim_i = 0
        self.d_art.configure(text="", image=photos[0])
        self.play_anim()

    def play_anim(self):
        if not self.photos:
            return
        self.anim_i = (self.anim_i + 1) % len(self.photos)
        try:
            self.d_art.configure(image=self.photos[self.anim_i])
        except Exception:
            return
        d = self.anim_durs[self.anim_i % len(self.anim_durs)]
        self.anim_job = self.root.after(max(60, d), self.play_anim)

    def stop_anim(self):
        if self.anim_job:
            try:
                self.root.after_cancel(self.anim_job)
            except Exception:
                pass
            self.anim_job = None
        self.photos = []

    # ---------------- 동작 ----------------
    def _after(self, msg, ids=None):
        """동작이 끝났을 때. ids(건드린 포켓몬 번호)를 주면 그것과 파티만 다시 받는다 (2.5.0, refresh_some) -
        안 주면 예전처럼 전체를 다시 받는다. 알림 글은 다시 받은 뒤에도 남는다."""
        def done(_r, err):
            if err:
                self.say(getattr(err, "message", str(err)), U.DANGER)
            else:
                self.say(msg, U.GOOD)
                if ids is None:
                    self.reload()
                else:
                    self._note = (msg, U.GOOD)
                    self.refresh_some(ids)
                self.app.request_sync()
        return done

    def toggle_party(self):
        m = self.current()
        if not m:
            return
        on = not m.get("onDesktop")
        if on and m.get("away"):
            return self.say("탐험에 나가 있습니다. 돌아온 뒤에 데리고 다닐 수 있습니다.", U.INFO)
        self.say("적용하는 중...")
        if m.get("isEgg"):
            msg = ("알을 데리고 다닙니다. 이제부터 자랍니다." if on
                   else "알을 박스에 넣었습니다. 박스에서는 자라지 않습니다.")
        else:
            msg = "데리고 다닙니다." if on else "박스로 보냈습니다."
        U.run_async(self.root, lambda: self.app.api.set_desktop(m["id"], on),
                    self._after(msg, [m["id"]]))

    def do_evs(self):
        """노력치 조정 창 (2.1.3, 게시판 #450). 맞추고 나면 목록을 다시 받아 상세 칸의 노력치 · 능력치를 맞춘다.
        테마의 요약 칸 '노력치 조정 ›' 도 이것을 부른다 (skins/dp/box.py)."""
        m = self.current()
        if not m or m.get("isEgg"):
            return
        from . import ui_evs
        ui_evs.open_editor(self.app, self.win, m,
                           on_done=lambda r: self._after(r.get("message") or "노력치를 맞췄습니다.", [m["id"]])(r, None))

    def do_nickname(self):
        m = self.current()
        if not m or m.get("isEgg"):
            return
        val = ask_text(self.win, "별명 짓기",
                       "%s 의 별명을 지어주세요." % m["info"]["species"],
                       "비우면 원래 이름으로 돌아갑니다",
                       m.get("nickname") or "")
        if val is None:
            return
        U.run_async(self.root, lambda: self.app.api.set_nickname(m["id"], val),
                    self._after("별명을 바꿨습니다.", [m["id"]]))

    def do_tint(self):
        """이로치의 색을 고른다 (1.8.0). 고르면 목록과 바탕화면을 다시 맞춘다."""
        m = self.current()
        if not m or m.get("isEgg") or not m.get("shiny"):
            return
        from .ui_tint import TintPicker
        after = self._after("색을 바꿨습니다.", [m["id"]])
        TintPicker(self.app, m, parent=self.win, on_done=lambda _p: after(None, None))

    def do_release(self):
        m = self.current()
        if not m or m.get("isEgg"):
            return
        if m.get("favorite"):
            # ★ 즐겨찾기 (게시판 #1147) - 확인 창도 안 띄운다. 서버도 막는다 (옛 앱 · 그사이 붙인 것)
            return self.say(FAV_RELEASE, U.INFO)
        if m.get("away"):
            return self.say("탐험에 나가 있는 포켓몬은 놓아줄 수 없습니다.", U.INFO)
        if not confirm_release(self.win, self.app, m):
            return
        name = m["info"]["name"]
        after = self._after("%s 을(를) 보내주었습니다." % name, [m["id"]])

        def done(r, err):
            # 놓아준 포켓몬을 고른 채면 아무것도 안 고른 모습으로 (그사이 다른 것을 눌렀으면 그대로 둔다)
            if not err and self.sel == m["id"]:
                self.clear_selection()
            after(r, err)
        U.run_async(self.root, lambda: self.app.api.release(m["id"]), done)

    def clear_selection(self):
        """아무것도 고르지 않은 모습으로 둔다 - 놓아준 뒤에 쓴다 (게시판 #512).

        예전에는 고른 포켓몬이 목록에서 없어지면 _show 가 **맨 앞 줄(파티 첫 칸)을 저절로 골랐다.** 한 마리씩
        놓아주다 렉으로 '불러오는 중' 덮개가 다음 클릭을 먹으면, 다음 것을 골랐다고 믿고 [놓아주기]·[확인] 을
        같은 박자로 눌러 파티 첫 칸(메인 포켓몬)이 놓아졌다. 이제는 사용자가 다시 누를 때까지 아무것도 고르지
        않는다 - 단추가 꺼져 있어 잘못 눌러도 아무 일이 없다. 다음 select 가 _keep_empty 를 푼다.
        """
        prev, self.sel = self.sel, None
        self._keep_empty = True
        r = self.rows.get(prev)
        if r is not None:
            r.set_selected(False)
        self.set_buttons(False)
        self.stop_anim()
        self._art_gen += 1                          # 늦게 온 도트 답은 버린다
        self._clear_detail()

    def _clear_detail(self):
        """상세 칸을 창을 처음 열었을 때처럼 ('포켓몬을 고르세요'). 테마는 자기 칸을 비우게 바꿔 쓴다."""
        self.d_num.configure(text="")
        self.d_art.configure(image="", text="포켓몬을 고르세요", fg=U.FG_FAINT)
        self._paint_fav(None)
        for w in (self.d_name, self.d_gender, self.d_lv, self.d_sub):
            w.configure(text="")
        self._fish_line(None)
        for w in self.d_types.winfo_children():
            w.destroy()
        for f in (self._d_mon, self._d_egg):        # 특성 ~ 기술 · 알 칸 (다시 고르면 show_detail 이 담는다)
            if f.winfo_manager():
                f.pack_forget()

    def _fish_line(self, m):
        """낚아서 잡은 포켓몬이면 분류 줄 아래에 잰 무게 한 줄 (fish_text.line), 아니면 그 줄을 뺀다."""
        text = fish_text.line(m)
        if not text:
            self.d_fish.pack_forget()
            return
        self.d_fish.configure(text=text)
        self.d_fish.pack(fill="x", pady=(2, 0), after=self.d_sub)

    def _fit_note(self, e):
        """설명 폭을 라벨의 진짜 폭에 맞춘다 (지닌 도구 칸과 같은 이유)."""
        w = max(80, e.width - 4)
        if abs(int(e.widget.cget("wraplength")) - w) > 2:
            e.widget.configure(wraplength=w)

    def _trait(self, key, name, note):
        """특성/성격 한 칸. 설명이 없는 것도 있어서 그때는 빈 줄로 둔다."""
        lb, nb = self.d_trait[key]
        lb.configure(text=name)
        nb.configure(text=natural(note or "알려진 설명이 없습니다."))

    # ---------------- 지닌 도구 ----------------
    def _fit_held(self, e):
        """라벨 폭이 정해지면 그 폭으로 줄을 바꾼다."""
        w = max(80, e.width - 6)
        if abs(int(self.d_held.cget("wraplength")) - w) > 2:
            self.d_held.configure(wraplength=w)

    def _show_held(self, m):
        held = m.get("held")
        if held:
            text = m.get("heldKr") or held
            if m.get("heldDesc"):
                text += "\n" + m["heldDesc"]
            self.d_held.configure(text=text, fg=U.FG)
            try:
                self._held_photo = item_icons.photo(held, 28)
            except Exception:                               # noqa: BLE001
                self._held_photo = None
            self.d_held_icon.configure(image=self._held_photo or "")
        else:
            self.d_held.configure(text="없음. 가방의 도구를 지니게 하면 배틀에서 "
                                       "효과가 납니다.", fg=U.FG_DIM)
            self.d_held_icon.configure(image="")
            self._held_photo = None
        self.btn_unhold.configure(state="normal" if held else "disabled")

    def do_hold(self):
        m = self.current()
        if not m:
            return
        HeldPicker(self, m)

    def do_unhold(self):
        m = self.current()
        if not m or not m.get("held"):
            return
        after = self._after("%s을(를) 가방에 넣었습니다."
                            % (m.get("heldKr") or "도구"), [m["id"]])
        wait = ui_loading.Overlay(self.win, "가방에 넣는 중")

        def done(r, err):
            wait.close()
            after(r, err)
        U.run_async(self.root, lambda: self.app.api.unhold(m["id"]), done)

    def close(self):
        # 휠은 이제 창 하나가 받아서 나눠 준다(U.install_wheel). 예전에는
        # 여기서 unbind_all 을 불렀는데, 그건 **다른 창의 휠까지 지웠다.**
        self.stop_anim()
        self._stop_rows()
        self.app.box_window = None
        try:
            self.win.destroy()
        except Exception:                                   # noqa: BLE001
            pass

    def focus(self):
        if U.is_embedded(self.win):
            return          # 탭이면 허브가 앞으로 꺼내 준다
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()


# ---------------------------------------------------------------- 대화상자
@skins.skinnable
class HeldPicker(object):
    """가방에서 지니게 할 도구를 고르는 창.

    상점 목록(/api/shop)을 받는다 - 거기에 이름·설명·지닐 수 있는지가 다
    들어 있고 가방 개수도 같이 온다. 가진 것 중 지닐 수 있는 것만 보여준다.

    고르는 규칙 · 서버 호출은 여기 것을 그대로 쓴다. 테마는 짓는 고리(_build ·
    _paint_note · _paint_rows · _row)만 바꾼다.
    """

    def __init__(self, box, mon):
        self.box = box
        self.app = box.app
        self.root = box.root
        self.mon = mon
        self.photos = []
        # 이 포켓몬의 진화 도구. 지니게 하면 가방에서 빠지는데, 서버는 가방에
        # 있는 것만 진화에 쓴다. 본가 버릇대로 롱스톤에게 금속코트를 지니게
        # 하면 조용히 진화를 못 하게 된다 - 그 줄에 미리 한 줄 적는다(_row).
        self.evo_items = evo_items(self.app.dex, mon)
        self._build()
        U.install_wheel(self.win)

        # **기다리는 동안 빈 창을 보여주지 않는다.** 가방을 서버에서 받아야
        # 목록이 채워지는데, 그동안 아무 표시가 없어서 '안 열렸나' 싶었다.
        self._wait = ui_loading.Overlay(self.win, "가방을 보는 중")
        U.run_async(self.root, self.app.api.shop, self._loaded)

    def _build(self):
        """창을 짓는다 (테마가 바꾼다). self.win 과 안내 글 · 줄 자리를 만든다."""
        self.win = U.panel(None, self.root, "도구 지니게 하기", 460, 560,
                           380, 400, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)

        head = tk.Frame(self.win, bg=U.BG2, height=U.h(56))
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text="%s에게 지니게 할 도구" % self.mon["info"].get("name", ""),
                 bg=U.BG2, fg=U.FG, font=U.FONT_B).pack(side="left", padx=16,
                                                        pady=16)
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")
        self.note = tk.Label(self.win, text="가방을 여는 중...", bg=U.BG,
                             fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                             justify="left", wraplength=420)
        self.note.pack(fill="x", padx=16, pady=(8, 4))

        holder = tk.Frame(self.win, bg=U.BG)
        holder.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.cv = tk.Canvas(holder, bg=U.INK, highlightthickness=2,
                            highlightbackground=U.LINE, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.cv, bg=U.INK)
        self._wid = self.cv.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.cv.configure(
            scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(
            self._wid, width=e.width))
        U.scrollable(self.cv, 60)

    def _close_wait(self):
        w = getattr(self, "_wait", None)
        if w:
            w.close()
            self._wait = None

    def _loaded(self, r, err):
        self._close_wait()
        if err:
            return self._paint_note(getattr(err, "message", str(err)), U.DANGER)
        bag = (r or {}).get("bag") or {}
        rows = [it for it in (r or {}).get("items", [])
                if it.get("holdable") and bag.get(it["id"], 0) > 0]
        # 메가스톤은 이 포켓몬이 그 스톤으로 메가진화할 때만 (맞는 종 · 유대 미션을 마친 개체, 10/22 - 서버도 막는다)
        from .ui_bag import mega_fits               # ui_bag 이 이 모듈을 부르므로 여기서 늦게 부른다
        dex = getattr(self.app, "dex", None)
        rows = [it for it in rows if it.get("cat") != "megastone"
                or (mega_fits(dex, it, self.mon) and self.mon.get("bonded") is not False)]
        if not rows:
            self._paint_note("지닐 수 있는 도구가 가방에 없습니다. "
                             "상점의 '지닌 도구' 칸에서 살 수 있습니다.")
            return self._paint_rows([], bag)
        cur = self.mon.get("heldKr")
        self._paint_note(("지금은 %s을(를) 지니고 있습니다. 바꾸면 그건 "
                          "가방으로 돌아갑니다." % cur) if cur
                         else "하나를 고르면 바로 지닙니다.")
        rows.sort(key=lambda it: (it.get("cat") != "held", it.get("kr", "")))
        self._paint_rows(rows, bag)

    def _paint_note(self, text, fg=None):
        """안내 글 (테마가 바꾼다). fg 를 안 주면 빛깔은 그대로 둔다."""
        if fg is None:
            self.note.configure(text=text)
        else:
            self.note.configure(text=text, fg=fg)

    def _paint_rows(self, rows, bag):
        """고를 도구들을 줄로 짓는다 (테마가 바꾼다). rows 가 비면 지닐 것이 없다."""
        for it in rows:
            self._row(it, bag.get(it["id"], 0))

    def _row(self, it, count):
        f = tk.Frame(self.inner, bg=U.INK, cursor="hand2")
        f.pack(fill="x")
        line = tk.Frame(f, bg=U.INK)
        line.pack(fill="x", padx=10, pady=6)
        try:
            ph = item_icons.photo(it["id"], 24)
        except Exception:                                   # noqa: BLE001
            ph = None
        if ph is not None:
            self.photos.append(ph)
            tk.Label(line, image=ph, bg=U.INK).pack(side="left", padx=(0, 8))
        tk.Label(line, text=it["kr"], bg=U.INK, fg=U.FG,
                 font=U.FONT_B).pack(side="left")
        tk.Label(line, text="%d개" % count, bg=U.INK, fg=U.FG_FAINT,
                 font=U.FONT_XS).pack(side="right")
        extra = ()
        if it["id"] in self.evo_items:
            # **막지는 않는다.** 왕의징표석·금속코트·예리한손톱/이빨은 배틀
            # 효과가 있어서 일부러 지니게 할 수도 있다. 모르고 지니게 하는
            # 것만 막으려고 이름 바로 밑에 적는다.
            warn = tk.Label(f, text=HOLD_EVO_NOTE, bg=U.INK, fg=U.ACCENT,
                            font=U.FONT_XS, anchor="w", justify="left",
                            wraplength=380)
            warn.pack(fill="x", padx=10, pady=(0, 2))
            extra = (warn,)
        desc = tk.Label(f, text=it.get("desc") or "", bg=U.INK, fg=U.FG_DIM,
                        font=U.FONT_XS, anchor="w", justify="left",
                        wraplength=380)
        desc.pack(fill="x", padx=10, pady=(0, 6))
        tk.Frame(self.inner, bg="#1a1f2e", height=U.h(1)).pack(fill="x")
        for w in (f, line, desc) + extra + tuple(line.winfo_children()):
            w.bind("<Button-1>", lambda _e, i=it: self.pick(i))
            w.bind("<Enter>", lambda _e, fr=f: self._paint(fr, "#181d2b"))
            w.bind("<Leave>", lambda _e, fr=f: self._paint(fr, U.INK))

    def _paint(self, f, bg):
        try:
            f.configure(bg=bg)
            for c in f.winfo_children():
                c.configure(bg=bg)
                for cc in c.winfo_children():
                    cc.configure(bg=bg)
        except tk.TclError:
            pass

    def pick(self, it):
        pid = self.mon["id"]
        self._paint_note("%s을(를) 지니게 하는 중..." % it["kr"])
        done = self.box._after("%s에게 %s을(를) 지니게 했습니다."
                               % (self.mon["info"].get("name", ""), it["kr"]), [pid])

        def finish(r, err):
            self._close_wait()
            if err:
                return self._paint_note(getattr(err, "message", str(err)), U.DANGER)
            self.close()
            done(r, None)
        # 누르고 나서 서버가 답할 때까지 아무 일도 안 일어나 보였다.
        self._wait = ui_loading.Overlay(self.win, "지니게 하는 중")
        U.run_async(self.root, lambda: self.app.api.hold(pid, it["id"]), finish)

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


@skins.skinnable_fn("dialogs")
def _shell(parent, title, w, h, danger=False):
    win = tk.Toplevel(parent)
    U.style_window(win, title, w, h)
    U.apply_theme(win)
    win.configure(highlightthickness=2,
                  highlightbackground=U.DANGER_LINE if danger else U.LINE2)
    win.resizable(False, False)
    U.dialog_bar(win, title, danger)
    body = tk.Frame(win, bg=U.BG)
    body.pack(fill="both", expand=True, padx=18, pady=16)
    win.shell_w, win.shell_h = w, h
    return win, body


def fit(win, lo=0, hi=None, scroll=None, keep_pos=False):
    """_shell 로 만든 창의 높이를 내용에 맞춘다 (U.fit_window 를 보라)."""
    return U.fit_window(win, win.shell_w, lo=lo, hi=hi, scroll=scroll, keep_pos=keep_pos)


def grow(win):
    """_shell 로 만든 창이 내용보다 작으면 그만큼 늘린다. 넉넉하면 그대로 둔다."""
    return U.fit_window(win, win.shell_w, lo=win.shell_h)


def scroll_body(body):
    """_shell 이 준 칸 안에 굴러가는 칸을 만든다. (안쪽 틀, 캔버스) 를 돌려준다.

    내용이 다 보이면 스크롤바는 숨는다. fit(win, hi=..., scroll=(캔버스, 안쪽 틀)) 과 같이 쓴다.
    """
    wrap = tk.Frame(body, bg=U.BG)
    wrap.pack(fill="both", expand=True)
    cv = tk.Canvas(wrap, bg=U.BG, highlightthickness=0, bd=0, height=1)
    sb = tk.Scrollbar(wrap, orient="vertical", command=cv.yview)
    inner = tk.Frame(cv, bg=U.BG)
    wid = cv.create_window((0, 0), window=inner, anchor="nw")
    U.scroll_fitter(cv, inner, wid)

    def on_scroll(lo, hi):
        sb.set(lo, hi)
        try:
            if float(hi) - float(lo) >= 0.999:
                sb.pack_forget()                 # 다 보인다 - 막대를 숨긴다
            elif not sb.winfo_ismapped():
                sb.pack(side="right", fill="y", before=cv)
        except tk.TclError:
            pass
    cv.configure(yscrollcommand=on_scroll)
    cv.pack(side="left", fill="both", expand=True)
    U.scrollable(cv, 120)
    U.install_wheel(body.winfo_toplevel())
    return inner, cv


@skins.skinnable_fn("dialogs")
def ask_text(parent, title, message, hint="", initial=""):
    win, f = _shell(parent, title, 380, 216)
    out = {}
    tk.Label(f, text=natural(message), bg=U.BG, fg=U.FG, font=U.FONT_S,
             wraplength=320, justify="left").pack(anchor="w")
    if hint:
        tk.Label(f, text=hint, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS,
                 wraplength=320, justify="left").pack(anchor="w", pady=(3, 0))
    var = tk.StringVar(value=initial)
    box = U.entry(f, var)
    box.pack(fill="x", pady=(12, 0))

    def ok():
        out["v"] = var.get().strip()
        win.destroy()
    row = tk.Frame(f, bg=U.BG)
    row.pack(fill="x", pady=(16, 0))
    U.PushButton(row, "확인", ok, height=34, font=U.FONT_B).pack(side="right")
    U.ghost_button(row, "취소", win.destroy, height=34).pack(side="right",
                                                           padx=(0, 8))
    win.bind("<Return>", lambda ev: ok())
    win.after(60, lambda: box.entry.focus_set())
    fit(win)
    win.grab_set()
    parent.wait_window(win)
    return out.get("v")


@skins.skinnable_fn("dialogs")
def ask_choice(parent, title, message, options):
    """여럿 중 하나를 고른다 (1.13: 로토무카탈로그·운석의 모습). 고른 열쇠, 취소면 None.

    options = [(열쇠, 글, 덧붙임 글 또는 None)]. 줄이 많으면 창을 키우지 않고 안쪽이 굴러간다.
    """
    win, f = _shell(parent, title, 380, 240)
    out = {}
    tk.Label(f, text=natural(message), bg=U.BG, fg=U.FG_DIM, font=U.FONT_S,
             wraplength=320, justify="left").pack(anchor="w", pady=(0, 10))
    # 취소 줄을 먼저 아래에 붙인다 - 굴러가는 칸이 창을 다 차지해도 잘리지 않게.
    end = tk.Frame(f, bg=U.BG)
    end.pack(side="bottom", fill="x", pady=(8, 0))
    U.ghost_button(end, "취소", win.destroy, height=34).pack(side="right")
    many = len(options) > 7
    box, cv = scroll_body(f) if many else (f, None)

    def pick(k):
        out["v"] = k
        win.destroy()
    for key, label, sub in options:
        row = tk.Frame(box, bg=U.BG)
        row.pack(fill="x", pady=(0, 6))
        if sub:
            tk.Label(row, text=sub, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS).pack(side="right", padx=(10, 0))
        U.ghost_button(row, label, lambda k=key: pick(k), height=32).pack(side="left", fill="x", expand=True)
    win.bind("<Escape>", lambda ev: win.destroy())
    if many:
        fit(win, hi=U.h(520), scroll=(cv, box))
    else:
        fit(win)
    win.grab_set()
    parent.wait_window(win)
    return out.get("v")


@skins.skinnable_fn("dialogs")
def confirm(parent, title, message, danger=True, ok_text="확인"):
    """예/아니오 확인.

    danger=True 면 머리띠와 확인 버튼이 빨강이 된다. 되돌릴 수 없는 동작
    (회원탈퇴 같은)에만 쓴다. 그냥 되묻는 정도면 danger=False.
    """
    win, f = _shell(parent, title, 380, 196, danger=danger)
    out = {"v": False}
    tk.Label(f, text=natural(message), bg=U.BG, fg=U.FG_DIM, font=U.FONT_S,
             wraplength=320, justify="left").pack(anchor="w", pady=(0, 16))

    def ok():
        out["v"] = True
        win.destroy()
    row = tk.Frame(f, bg=U.BG)
    row.pack(fill="x")
    if danger:
        U.danger_button(row, ok_text, ok, height=34).pack(side="right")
    else:
        U.PushButton(row, ok_text, ok, height=34, font=U.FONT_B).pack(side="right")
    U.ghost_button(row, "취소", win.destroy, height=34).pack(side="right",
                                                           padx=(0, 8))
    fit(win)
    win.grab_set()
    parent.wait_window(win)
    return out["v"]


def confirm_release(parent, app, mon):
    """놓아주기 확인. 어떤 포켓몬인지 **실제 도트**를 같이 보여준다."""
    info = mon.get("info", {})
    win, f = _shell(parent, "놓아주기", 380, 232, danger=True)
    out = {"v": False}

    row = tk.Frame(f, bg=U.BG)
    row.pack(fill="x")
    art = tk.Label(row, bg=U.BG, width=8, height=4)
    art.pack(side="left", padx=(0, 12), anchor="n")
    txt = tk.Frame(row, bg=U.BG)
    txt.pack(side="left", fill="x", expand=True)
    tk.Label(txt, text="%s  Lv.%d" % (info.get("name", "?"), mon.get("level", 0)),
             bg=U.BG, fg=U.FG, font=U.FONT_B, anchor="w").pack(anchor="w")
    tk.Label(txt, text="%s · 개체값 %.0f%%" % (info.get("species", ""),
                                             info.get("ivPercent", 0)),
             bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w").pack(anchor="w")
    if info.get("hiddenAbility") or mon.get("hiddenAbility"):
        # 숨은 특성은 다시 얻기 어렵다 - 모르고 놓아주지 않게 한 번 더 알린다 (10/22 사용자)
        ab = info.get("ability")
        hid = tk.Label(txt, text="이 포켓몬은 숨은 특성%s을 가졌습니다!" % ("(%s)" % ab if ab else ""),
                       bg=U.BG, fg=U.SHINY, font=U.FONT_B, anchor="w", justify="left", wraplength=250)
        hid.pack(anchor="w", pady=(8, 0))
    tk.Label(txt, text="정말 놓아줄까요?\n되돌릴 수 없습니다.", bg=U.BG, fg=U.DANGER,
             font=U.FONT_S, justify="left").pack(anchor="w", pady=(8, 0))

    keep = {}

    def work():
        return (mon.get("formNum") and sprite_cache.ensure(app.api, mon["formNum"], T.skin(mon))) \
            or sprite_cache.ensure(app.api, mon.get("num"), T.skin(mon))

    def done(path, err):
        if err or not path:
            return
        try:
            anim = sprites.load_animation(path, target_height=62,
                                          min_scale=0.2, max_scale=3.0)
            keep["p"] = ImageTk.PhotoImage(
                sprites.to_rgba(anim.frames[sprites.RIGHT][0], anim.key))
            art.configure(image=keep["p"], width=0, height=0)
        except Exception:
            pass
    U.run_async(parent, work, done)

    def ok():
        out["v"] = True
        win.destroy()
    brow = tk.Frame(f, bg=U.BG)
    brow.pack(fill="x", pady=(16, 0))
    U.danger_button(brow, "놓아주기", ok, height=34).pack(side="right")
    U.ghost_button(brow, "취소", win.destroy, height=34).pack(side="right",
                                                            padx=(0, 8))
    grow(win)
    win.grab_set()
    parent.wait_window(win)
    return out["v"]


def release_many_text(mons, away=(), fav=()):
    """여러 마리 놓아주기 확인 창에 적을 것: (머리말, [(이름 줄, 표시)], [경고]).

    **한 마리 확인 창의 경고를 빠뜨리지 않는다** - 숨은 특성(10/22 사용자). 거기에 여러 마리라서 섞여
    들어가기 쉬운 것들도 한데 모아 적는다: 이로치, 지닌 도구(가방으로 돌아간다), 탐험 중이라 빠지는 것,
    ★ 즐겨찾기라 빠지는 것 (게시판 #1147).
    창을 띄우지 않고도 검사할 수 있게 따로 둔다.
    """
    rows, hidden, shiny, held = [], [], [], []
    for m in mons:
        info = m.get("info", {})
        name = info.get("name", "?")
        marks = []
        if info.get("hiddenAbility") or m.get("hiddenAbility"):
            ab = info.get("ability")
            hidden.append("%s(%s)" % (name, ab) if ab else name)
            marks.append("숨은 특성")
        if m.get("shiny"):
            shiny.append(name)
            marks.append("이로치")
        if m.get("held"):
            held.append(m.get("heldKr") or m["held"])
            marks.append("도구")
        rows.append(("%s  Lv.%d" % (name, m.get("level", 0)), " · ".join(marks)))
    warns = []
    if hidden:
        warns.append("숨은 특성을 가진 포켓몬이 %d마리 있습니다: %s" % (len(hidden), ", ".join(hidden)))
    if shiny:
        warns.append("이로치 포켓몬이 %d마리 있습니다: %s" % (len(shiny), ", ".join(shiny)))
    if held:
        warns.append("지니고 있는 도구 %d개(%s)는 가방으로 돌아갑니다." % (len(held), ", ".join(held)))
    if away:
        warns.append("탐험에 나가 있는 %d마리(%s)는 빼고 놓아줍니다."
                     % (len(away), ", ".join(m.get("info", {}).get("name", "?") for m in away)))
    if fav:
        warns.append("★ 즐겨찾기한 %d마리(%s)는 빼고 놓아줍니다."
                     % (len(fav), ", ".join(m.get("info", {}).get("name", "?") for m in fav)))
    head = "%d마리를 놓아줄까요?" % len(mons)
    return head, rows, warns


def confirm_release_many(parent, mons, away=(), fav=()):
    """여러 마리 놓아주기 확인. 몇 마리인지, 이름 전부, 경고 모음. 이름이 많으면 목록 칸이 굴러간다.
    fav = ★ 즐겨찾기라 빼는 것 (#1147) - mons 에는 없다."""
    head, rows, warns = release_many_text(mons, away, fav)
    win, f = _shell(parent, "놓아주기", 400, 260, danger=True)
    out = {"v": False}
    tk.Label(f, text=head, bg=U.BG, fg=U.FG, font=U.FONT_B, anchor="w").pack(anchor="w")
    # 단추와 경고는 아래에 먼저 붙인다 - 이름 목록이 길어도 창 밖으로 밀려나지 않게 (목록만 굴러간다).
    brow = tk.Frame(f, bg=U.BG)
    brow.pack(side="bottom", fill="x", pady=(16, 0))

    def ok():
        out["v"] = True
        win.destroy()
    U.danger_button(brow, "%d마리 놓아주기" % len(mons), ok, height=34).pack(side="right")
    U.ghost_button(brow, "취소", win.destroy, height=34).pack(side="right", padx=(0, 8))
    tk.Label(f, text="정말 놓아줄까요? 되돌릴 수 없습니다.", bg=U.BG, fg=U.DANGER,
             font=U.FONT_S, justify="left", anchor="w").pack(side="bottom", anchor="w", pady=(8, 0))
    for w in reversed(warns):
        # 숨은 특성·이로치는 한 마리 창처럼 금빛 굵은 글씨로, 나머지(도구·탐험)는 알림으로
        strong = w.startswith("숨은 특성") or w.startswith("이로치")
        tk.Label(f, text=natural(w), bg=U.BG, fg=U.SHINY if strong else U.FG_DIM,
                 font=U.FONT_B if strong else U.FONT_S, anchor="w", justify="left",
                 wraplength=350).pack(side="bottom", anchor="w", pady=(6, 0))
    lst = tk.Frame(f, bg=U.BG)
    lst.pack(fill="both", expand=True, pady=(8, 0))
    inner, cv = scroll_body(lst)
    for text, mark in rows:
        line = tk.Frame(inner, bg=U.BG)
        line.pack(fill="x")
        tk.Label(line, text=text, bg=U.BG, fg=U.FG_DIM, font=U.FONT_S, anchor="w").pack(side="left")
        if mark:
            tk.Label(line, text=mark, bg=U.BG, fg=U.SHINY, font=U.FONT_XS, anchor="e").pack(side="right", padx=(8, 4))
    # 이름이 많으면 창을 키우지 않고 목록만 굴린다 (화면이 낮은 노트북에서도 단추가 보이게)
    fit(win, hi=U.h(560), scroll=(cv, inner))
    win.grab_set()
    parent.wait_window(win)
    return out["v"]


_confirm = confirm
_ask_text = ask_text
