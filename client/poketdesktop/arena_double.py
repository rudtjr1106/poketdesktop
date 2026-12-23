# -*- coding: utf-8 -*-
"""투기장 더블 — 서버가 계산해 둔 랭크 2:2 (더블) 대전을 바탕화면에서 재생한다 (2026-11-30).

**투기장(arena.Arena)과 같은 무대 · 같은 약속이다.** 겉 약속(ArenaDouble(app, view, on_done) · start() ·
cleanup() 몇 번이든 · 끝나면 on_done 한 번)도, 소집 · 입장 · 결과 · 해산 · 정리도 Arena 의 것을 그대로 쓴다.
다른 것은 링 가운데에 **편마다 두 마리가 함께 선다**는 것 하나다.

    소집 · 입장   Arena 그대로 (내 팀은 왼쪽 반원, 상대는 오른쪽 반원)
    대결          앞선 넷이 링 가운데의 자기 자리로 걸어 나온다. 자리는 me0 · me1 · foe0 · foe1 로 판 내내
                  그대로다 - 쓰러지면 다음 선수가 **그 자리로** 나오고, 사이드체인지는 두 자리를 맞바꾼다.
    결과 · 해산   Arena 그대로 (알림 한 줄 + 머리 위 글씨, RP · 연습판 · 레벨 상한)

링 가운데 (위에서 내려다본 바닥, 본가 더블처럼 내 0번과 상대 0번이 대각선으로 마주 본다 - 실시간 더블 창
ui_live_double 과 같은 배치. b 가 봐도 자기 0번이 같은 자리다):

        me0 ◆                       ◇ foe1        <- 뒷줄: 이름표가 머리 위
              me1 ◆           ◇ foe0              <- 앞줄: 이름표가 발밑

로그는 서버가 내 쪽으로 뒤집어서 준다 (common.double_battle.view_log): 첫 줄 teams, 그다음 더블 엔진의 일
(at · to · tos 가 자리), 끝줄 match. 일마다의 뜻은 실시간 더블 창(ui_live_double._apply)과 같다.

**판이 길어도 끝까지 볼 만해야 한다.** 더블은 한 턴에 기술이 넷이라 같은 간격으로 틀면 싱글의 두 배가
넘는다. 그래서 (1) 엔진의 잔말(효과가 굉장했다 · 고르는 중 ...)은 기다리지 않고 넘기고, (2) 간격은 Arena 의
_pace 와 같은 틀로 줄이고, (3) 기술 연출은 시계를 빨리 돌려(fx_clock) 최대 FX_SPEED_MAX 배로 당긴다.

**편마다 두 사람** (2.6.0, 시즌 7 - "실제 사람도 2:2"): 한 편 = 두 사람, 사람마다 자기 2:2 팀 네 마리 (한 편에
여덟, 모두 열여섯). 사람마다 자리 하나를 맡는다 - 0번 사람이 me0 · foe0, 1번 사람이 me1 · foe1 에서 시작하고,
쓰러지면 **그 포켓몬 주인의 팀에서만** 다음이 나온다. 한 사람이 다 쓰러지면 그 자리는 빈 채로 같은 편 혼자 싸운다.
판은 서버가 계산하고 여기서는 다시 볼 뿐이다. 보는 사람은 건 사람 · 같은 편 · 상대 누구든 된다 (서버가 보는
사람 쪽으로 뒤집어 준다). 무엇이 다른지:

    명단        teams 에 trainers {me: [사람, 사람], foe: [...]} (사람 = {name, slots}) - 대전 view 의 trainers 는
                보는 사람 칸에 you, 장식(칭호 · 명패 · 티어 · 길드)까지 싣는다 (trainers_of)
    소집 · 입장  반원을 위아래 두 무리로 나눈다: 0번 사람(자리 0 = 뒷줄)의 네 마리가 위, 1번 사람(자리 1 = 앞줄)의
                네 마리가 아래 (multi_seat). 무리마다 그 사람 이름을 한 번 적는다 - 보는 사람 자신은 '나' (_name_plates)
    대결        switch · recall 에 tr (그 편 안의 주인 번호). 나오는 포켓몬은 주인의 무리에서 걸어 나오고, 자리
                이름표 맨 위에 주인 이름을 작게 그 사람 빛깔로 (Plate.owner)
    결과        같은 편 이름까지 적는다. RP 는 버튼을 누른 사람만 바뀐다 - 불려 간 사람은 'RP 변화 없음'

trainers 가 없는 옛 더블 판(편마다 한 사람, 네 마리)은 예전 그대로 재생한다.

**시즌 8 부터 다시 편마다 한 사람** (12/13): 나 대 상대 한 명, 편마다 자기 여섯 마리 (앞의 둘이 먼저). 서버 로그는 위의
'옛 판' 꼴 그대로라 (trainers 없음) 소집 · 입장 · 자리는 예전 길로 간다 - 반원에 여섯이 선다 (Arena 의 자리). 다른 것은
둘뿐: 열두 마리 판이라 재생 목표를 TARGET_SECONDS_MULTI 로 (_pace), 상대로 불려 간 사람이 보면 서버의 started 로
'불려 간 판 · RP 변화 없음' (pulled_in). 시즌 7 의 네 사람 판은 그대로 네 사람 판으로 재생한다.
"""
import math
import time
import tkinter.font as tkfont
import traceback

from . import arena as A
from . import arena_layout as L
from . import battle_fx as FX
from . import config
from . import mega_fx
from . import stage_text as STG
from . import tera_fx
from . import ui_common as U

KEYS = ("me0", "me1", "foe0", "foe1")
BACK_ROW = ("me0", "foe1")            # 뒷줄 (화면 위쪽) - 이름표를 머리 위에. 앞줄은 발밑에

# 간격 (ms). 소집 · 입장 · 결과 · 해산의 시간은 arena 의 것을 그대로 쓴다.
STEP_GAP = 110                        # 교체 · 물러나기 · 자리 바꾸기 뒤 (걷는 동안 다음 교체가 같이 걷는다)
# 일 재생(소집 · 입장 · 결과 · 해산 빼고)을 이 안에. 넘치면 줄인다 (_pace). 앞뒤 연출까지 더하면 50초 안쪽.
TARGET_SECONDS = 38
# 편마다 두 사람(열여섯 마리)인 판. 쓰러뜨릴 것이 두 배라 일도 두 배 가까이 된다 - 38초에 맞추면 MIN_SCALE 에
# 걸려 빨리 감기만 보인다. 조금 늘려 잡는다 (소집 · 입장 · 결과 · 해산 8초쯤을 더해도 1분 안쪽).
# 시즌 8 의 여섯 대 여섯(열두 마리, 한 사람씩)도 이것 - 잰 어림(검사 팀 30판, 줄이기 전) 4:4 중앙값 49초 · 6:6 77초 ·
# 8:8 98초. 38초면 6:6 이 8:8 을 50초에 맞춘 만큼(0.5배) 줄어든다
TARGET_SECONDS_MULTI = 50
BIG_SIDE = 5                          # 한 편 명단이 이만큼 넘으면(시즌 8 의 여섯 마리) 큰 판 - TARGET_SECONDS_MULTI
MIN_SCALE = 0.3                       # 아무리 길어도 이 아래로는 안 줄인다
MIN_GAP = 60                          # 아무리 줄여도 이만큼은 쉰다
# 일 하나가 (줄이기 전에) 걸리는 시간의 어림 (ms) - 실제로 재 본 값 (11턴 판: 기술 평균 1.28초, 맞음 0.47초 ...)
EST_MS = {"move": 1280, "hit": 450, "faint": 570, "switch": 400, "recall": 300, "swap": 400, "immune": 250}
EST_FLOAT_MS = 390                    # 머리 위 글씨만 띄우는 일 (특성 · 날씨 · 상태이상 ...)

# 기술 연출 (battle_fx.Effect). 판이 길면 시계를 빨리 돌려서 당긴다 (fx_clock - 1 / scale 배, 이만큼까지)
FX_SPEED_MAX = 3.3
FX_SPEED = None                       # 검사가 박아 둔다 (None 이면 판 길이로 정한다)
FX_SAFE_MS = 4500                     # 연출이 이만큼 끝나지 않으면 끊고 다음으로 (바탕화면을 잡아 두지 않게)
QUICK_OVER = 1.25                     # 가장 줄여도 목표의 이만큼을 넘는 판은 흔한 기술을 연출 없이 (_mark_quick)

# 기다리지 않고 넘기는 일 - 화면에 그릴 것이 없다 (승패는 결과에서, 고르는 중은 재생에 없다)
NOISE = ("intro", "choose", "over", "miss", "teams")
STATUS_KR = {"burn": "화상", "paralysis": "마비", "poison": "독", "toxic": "맹독", "sleep": "잠듦",
             "freeze": "얼음"}
STAGE_KR = {"atk": "공격", "def": "방어", "spa": "특공", "spd": "특방", "spe": "스피드",
            "acc": "명중", "eva": "회피"}

# ---- 편마다 두 사람 (2.6.0) ----
GROUP_N = 4                           # 한 사람 몫 (2:2 팀 네 마리). 모자라면 무리의 끝(반원 끝)부터 채운다
MULTI_SPREAD = 1.2                    # 여덟 마리가 서는 반원의 벌어짐 (라디안, 위아래로 약 69도)
MULTI_GAP = 0.25                      # 위 무리와 아래 무리 사이에 비우는 몫 (반원의 -1~1 중 가운데 ±이만큼)
# 사람 빛깔 - 무리 이름표의 테두리 · 자리 이름표의 주인 글씨 · 테두리. 보는 사람과 같은 편은 푸른 쪽, 상대는 붉은 쪽
YOU_COLOR = "#7fd7ff"
MATE_COLOR = "#9be37b"
FOE_COLORS = ("#ff9a9a", "#ffc46b")
PULLED_TEXT = "불려 간 판 · RP 변화 없음"      # 버튼을 누른 사람만 RP 가 바뀐다


def side_of(key):
    return "me" if str(key).startswith("me") else "foe"


def trainers_of(view):
    """편마다 두 사람인 판(2.6.0)이면 {"me": [사람, 사람], "foe": [사람, 사람]}, 옛 판(편마다 한 사람)이면 None.

    사람 = {name, slots(그 사람 포켓몬의 명단 번호), you?(보는 사람), title · frameColor · tierKr · guild ...}.
    명단(teams)의 trainers 가 바탕이고, 대전 view 의 trainers(you · 장식이 있다)를 같은 차례로 덮는다. 한쪽에만
    있어도 된다. 어느 편이든 두 사람 이상이어야 두 사람 판으로 친다.
    """
    view = view or {}
    teams = next((e for e in (view.get("events") or []) if isinstance(e, dict) and e.get("t") == "teams"), {})
    tv, te = view.get("trainers") or {}, teams.get("trainers") or {}
    if not isinstance(tv, dict) or not isinstance(te, dict):
        return None
    out = {}
    for side in ("me", "foe"):
        base = [dict(t) for t in (te.get(side) or []) if isinstance(t, dict)]
        over = [t for t in (tv.get(side) or []) if isinstance(t, dict)]
        rows = []
        for i in range(max(len(base), len(over))):
            row = dict(base[i]) if i < len(base) else {}
            row.update(over[i] if i < len(over) else {})
            if not row.get("slots") and i < len(base):
                row["slots"] = base[i].get("slots")            # (view 쪽이 slots 를 빠뜨려도 명단 것을)
            row["slots"] = [s for s in (row.get("slots") or []) if isinstance(s, int)]
            rows.append(row)
        out[side] = rows
    if not any(len(out[s]) >= 2 for s in out):
        return None
    return out


def multi_seat(ring, side, g, j, n=GROUP_N):
    """편마다 두 사람인 판의 소집 자리 (발밑). g = 그 편 안의 사람 번호, j = 그 사람 몫 안의 차례, n = 그 사람 몫.

    반원(arena_layout.seat_point 와 같은 링 · 같은 눌림)을 위아래 둘로 나눈다. 0번 사람은 위 무리, 1번 사람은 아래
    무리 - 0번이 맡는 자리 0 은 뒷줄(위), 1번의 자리 1 은 앞줄(아래)이라 저마다 자기 자리에서 가까운 쪽에 모인다.
    무리 안은 반원의 끝(위 무리는 맨 위, 아래 무리는 맨 아래 - 링 가운데에 가장 가까운 자리)부터 j 차례로, 두 무리가
    위아래로 거울처럼 선다. 먼저 나가는 j=0 의 자리가 끝이라, 싸우는 동안 그 자리가 비어 앞줄 이름표(발밑)가 아래
    무리 끝 도트의 머리를 덮지 않는다. 몫이 넷보다 적어도 넷 자리로 재고 끝부터 채운다 (사람마다 같은 자리).
    가운데(MULTI_GAP)를 비워 두 무리가 갈라져 보이게 한다. 가운데선에서 떨어지는 것 · 화면 밖으로 안 나가게 당기는
    것은 seat_point 와 같다. 다만 좁은 화면이라고 반원을 더 벌리지는 않는다 (spread_for) - 여덟이면 거의 늘 끝까지
    벌어져서, 양 끝 자리가 가운데선으로 몰려 내 위 무리와 상대 위 무리가 맞붙었다. 좁으면 무리 안에서 겹치는 것을
    받아들인다 (어느 편 누구의 것인지는 무리가 갈라져 있어야 보인다).

        기본 무대(r 209, 도트 48): 무리 안 이웃끼리 42px 넘게, 두 무리 사이 72px, 맨 위 자리는 가운데에서 76px
    """
    n = max(GROUP_N, int(n or 0))
    r, rf = ring["r"], ring["r"] * L.RING_FLATTEN
    sp = MULTI_SPREAD
    k = max(0, min(n - 1, int(j))) / float(n - 1)
    t = (-1.0 + (1.0 - MULTI_GAP) * k) if not g else (1.0 - (1.0 - MULTI_GAP) * k)
    dx = max(math.cos(t * sp) * r, min(r * 0.5, ring["h"] * 0.45))
    cx = ring["cx"] + (dx if side == "foe" else -dx)
    sy = ring["cy"] + math.sin(t * sp) * rf
    x1, y1, x2, y2 = ring["rect"]
    s = ring["sprite"]
    return max(x1 + s / 2.0, min(cx, x2 - s / 2.0)), max(y1 + s, min(sy, y2))


def duel_spots(ring):
    """링 가운데 네 자리의 발밑 좌표 {me0: (x, y), ...}.

    arena_layout.duel_points 와 같은 틀(실제 도트 키 기준, 가운데보다 살짝 앞)에서 편마다 두 줄로 나눈다.
    가로는 반원(자기 반원의 자리들)에 너무 붙지 않게 링 반지름으로도 묶는다 - 좁은 화면에서는 겹치는 것을
    받아들인다 (arena_layout 과 같은 판단: 화면 밖으로 나가는 것보다 낫다).
    """
    sp, r = ring["sprite"], ring["r"]
    cx = ring["cx"]
    half = max(48.0, min(sp * 0.9, r * 0.42))         # 가운데선 ~ 앞줄
    st = sp * 0.4                                     # 뒷줄이 바깥으로 물러서는 만큼
    sep = max(40.0, min(sp * 0.95, r * L.RING_FLATTEN * 1.1))   # 앞줄과 뒷줄의 높이 차
    y0 = ring["cy"] + r * L.RING_FLATTEN * 0.18
    yb, yf = y0 - sep / 2.0, y0 + sep / 2.0
    out = {"me0": (cx - half - st, yb), "me1": (cx - half, yf),
           "foe1": (cx + half + st, yb), "foe0": (cx + half, yf)}
    x1, y1, x2, y2 = ring["rect"]
    for k, (x, y) in out.items():
        out[k] = (max(x1 + sp / 2.0, min(x, x2 - sp / 2.0)), max(y1 + sp, min(y, y2)))
    return out


def fix_roster(view, has_sprite=None):
    """명단(teams)의 번호를 **처음 나올 때의 모습**으로 맞춘 view 사본.

    명단을 판이 끝난 뒤의 선수로 적으면(party_battle._side_view 는 메가진화한 선수를 메가 번호로 적는다)
    메가 모습으로 입장했다가 판 중에 또 메가진화한다. 처음 내보낼 때(switch) 의 mon 이 그 자리의 원래
    모습이다. 한 번도 안 나온 선수는 명단 그대로 둔다.

    has_sprite(mon) 를 주면 그 모습의 도트가 받아져 있을 때만 바꾼다 - 앱은 명단의 번호로만 도트를 미리
    받아 두므로(app.watch_match), 못 받은 모습으로 바꾸면 그 선수가 아예 안 선다. 메가 모습으로 서 있는 편이 낫다.
    """
    evs = list((view or {}).get("events") or [])
    ti = next((i for i, e in enumerate(evs) if isinstance(e, dict) and e.get("t") == "teams"), None)
    if ti is None:
        return view or {}
    teams = dict(evs[ti])
    first = {"me": {}, "foe": {}}
    for e in evs:
        if not (isinstance(e, dict) and e.get("t") == "switch" and isinstance(e.get("slot"), int)):
            continue
        who = e.get("who") if e.get("who") in first else (side_of(e["at"]) if e.get("at") else None)
        if who in first:
            first[who].setdefault(e["slot"], e.get("mon") or {})
    for side in ("me", "foe"):
        roster = [dict(m or {}) for m in (teams.get(side) or [])]
        for slot, mon in first[side].items():
            if 0 <= slot < len(roster) and mon.get("num") and mon.get("num") != roster[slot].get("num"):
                fixed = dict(roster[slot], num=mon["num"])
                fixed.pop("mega", None)
                if has_sprite is None or has_sprite(fixed):
                    roster[slot] = fixed
        teams[side] = roster
    evs[ti] = teams
    return dict(view, events=evs)


class Plate(object):
    """자리마다 도트에 붙는 작은 이름표 - 이름 · 체력 글자 · 체력 막대 (이펙트 레이어에 그린다).

    뒷줄은 머리 위, 앞줄은 발밑에 붙는다 - 두 줄이 위아래로 붙어 서서, 앞줄 이름표를 머리 위에 달면 뒷줄
    도트의 발을 덮는다. 체력 막대는 fx_layer.HpBar 처럼 스르륵 줄고 같은 색 신호를 쓴다.
    도형은 한 번 만들고 자리만 옮긴다 (프레임마다 새로 만들지 않는다).

    편마다 두 사람인 판(2.6.0)은 맨 위에 작은 줄이 하나 더 있다 - 그 포켓몬 주인의 이름('나' · 같은 편 · 상대)을
    그 사람 빛깔로, 테두리도 그 빛깔로 (owner). 옛 판은 owner 가 없어 예전 모양 그대로다.
    폭 · 높이는 글꼴로 잰다 - 숨긴 글자는 bbox 가 비어서, 처음 붙을 때(숨긴 채 set) 크기를 못 쟀다.
    """

    PAD = 4
    BAR_H = 4
    MIN_W = 84
    EDGE = "#2a3040"

    def __init__(self, layer, below):
        self.layer = layer
        self.below = below
        self.ratio = self.shown = 1.0
        self.name = self.hp = ""
        self.owner = None                   # (글, 빛깔) - 편마다 두 사람인 판의 주인. 없으면 줄이 없다
        self.oh = 0                         # 주인 줄의 높이 (없으면 0)
        self.size = (self.MIN_W, 24)
        self.on = False
        cv = layer.cv
        self.fonts = {"name": (U.FAMILY, U.pt(8), "bold"), "hp": (U.FAMILY, U.pt(8)),
                      "owner": (U.FAMILY, U.pt(7), "bold")}
        self.items = {
            "bg": cv.create_rectangle(0, 0, 0, 0, fill="#11141c", outline=self.EDGE, state="hidden"),
            "owner": cv.create_text(0, 0, anchor="nw", text="", fill="#c9cfdf", font=self.fonts["owner"],
                                    state="hidden"),
            "name": cv.create_text(0, 0, anchor="nw", text="", fill="#f2f4fb", font=self.fonts["name"],
                                   state="hidden"),
            "hp": cv.create_text(0, 0, anchor="ne", text="", fill="#c9cfdf", font=self.fonts["hp"],
                                 state="hidden"),
            "bar_bg": cv.create_rectangle(0, 0, 0, 0, fill="#2a3147", outline="", state="hidden"),
            "bar": cv.create_rectangle(0, 0, 0, 0, fill="#4cd964", outline="", state="hidden"),
        }

    @staticmethod
    def color(r):
        return "#4cd964" if r > 0.5 else "#ffcc33" if r > 0.2 else "#ff4d4d"

    def _measure(self, which, text):
        """(폭, 줄 높이) - 글꼴로 잰다. 못 재면 어림."""
        try:
            cache = self.__dict__.setdefault("_fobj", {})
            f = cache.get(which)
            if f is None:
                f = cache[which] = tkfont.Font(root=self.layer.cv, font=self.fonts[which])
            return f.measure(text or ""), f.metrics("linespace")
        except Exception:                                   # noqa: BLE001
            return 7 * len(text or ""), 12

    def set(self, name, hp, ratio, owner=None):
        cv = self.layer.cv
        owner = (str(owner[0]), owner[1]) if owner and owner[0] else None
        if name != self.name or hp != self.hp or owner != self.owner:
            self.name, self.hp, self.owner = name, hp, owner
            try:
                cv.itemconfigure(self.items["name"], text=name)
                cv.itemconfigure(self.items["hp"], text=hp)
                cv.itemconfigure(self.items["owner"], text=owner[0] if owner else "",
                                 fill=owner[1] if owner else "#c9cfdf")
                cv.itemconfigure(self.items["bg"], outline=owner[1] if owner else self.EDGE)
                if self.on:
                    cv.itemconfigure(self.items["owner"], state="normal" if owner else "hidden")
                nw, nh = self._measure("name", name)
                hw, hh = self._measure("hp", hp)
                ow, oh = self._measure("owner", owner[0]) if owner else (0, 0)
                th = max(nh, hh)
                self.oh = (oh + 1) if owner else 0
                self.size = (max(self.MIN_W, nw + hw + 10 + 2 * self.PAD, ow + 2 * self.PAD),
                             self.oh + th + 3 + self.BAR_H + 2 * self.PAD)
                self.th = th
            except Exception:                               # noqa: BLE001
                pass
        self.ratio = max(0.0, min(1.0, ratio))

    def snap(self):
        self.shown = self.ratio

    def ease(self):
        d = self.ratio - self.shown
        if abs(d) < 0.005:
            self.shown = self.ratio
        else:
            self.shown += d * 0.25

    def place(self, cx, top, feet):
        """도트의 (가운데 x, 머리 y, 발 y) - 화면 좌표."""
        cv = self.layer.cv
        w, h = self.size
        x, _ = self.layer.to_local(cx, 0)
        _, yt = self.layer.to_local(0, top)
        _, yf = self.layer.to_local(0, feet)
        x0 = x - w / 2.0
        try:
            cw = int(cv.cget("width"))
            x0 = max(2, min(x0, cw - w - 2))            # 화면 끝의 도트라도 이름표가 잘리지 않게
        except Exception:                               # noqa: BLE001
            pass
        y0 = (yf + 3) if self.below else (yt - h - 8)
        p, th, oh = self.PAD, getattr(self, "th", 12), self.oh
        it = self.items
        try:
            cv.coords(it["bg"], x0, y0, x0 + w, y0 + h)
            cv.coords(it["owner"], x0 + p, y0 + p - 1)
            cv.coords(it["name"], x0 + p, y0 + p + oh)
            cv.coords(it["hp"], x0 + w - p, y0 + p + oh)
            by = y0 + p + oh + th + 2
            cv.coords(it["bar_bg"], x0 + p, by, x0 + w - p, by + self.BAR_H)
            fill = (w - 2 * p) * self.shown
            cv.coords(it["bar"], x0 + p, by, x0 + p + max(0.0, fill), by + self.BAR_H)
            cv.itemconfigure(it["bar"], fill=self.color(self.shown),
                             state="normal" if fill >= 1 else "hidden")
            if not self.on:
                for k in ("bg", "name", "hp", "bar_bg"):
                    cv.itemconfigure(it[k], state="normal")
                cv.itemconfigure(it["owner"], state="normal" if self.owner else "hidden")
                self.on = True
        except Exception:                               # noqa: BLE001
            pass

    def hide(self):
        if not self.on:
            return
        self.on = False
        for i in self.items.values():
            try:
                self.layer.cv.itemconfigure(i, state="hidden")
            except Exception:                           # noqa: BLE001
                pass

    def destroy(self):
        self.on = False
        for i in self.items.values():
            try:
                self.layer.cv.delete(i)
            except Exception:                           # noqa: BLE001
                pass
        self.items = {}


class _SpreadStage(object):
    """광역기의 연출 하나가 보는 무대 (battle_fx.Effect 의 stage 약속).

    광역기는 대상마다 연출을 **한꺼번에** 튼다 (지진이면 둘 다 흔들린다). 그래서 연출끼리 서로 밟지 않게:
      · 달려들기(lunge) · 숨는 기술(hiding)은 첫 대상의 연출(main)만 한다
      · 다른 연출은 자기 대상만 민다 (쓰는 쪽을 둘이 같이 밀면 두 배로 밀린다)
      · 그림 바탕(fx_raster)은 끈다 - 그림판은 연출마다 하나라 둘이 겹치면 서로 지운다. 도형으로 그린다.
    """

    fx_raster = False

    def __init__(self, arena, target, main):
        self.ar = arena
        self.target = target
        self.main = main
        self.cv = arena.cv
        self.root = arena.root
        self.hiding = arena.hiding if main else None

    def fx_clock(self):
        return self.ar.fx_clock()

    def lunge(self, who, done):
        if self.main:
            return self.ar.lunge(who, done)
        return self.ar.after(max(40, int(260 * self.ar.scale)), done)

    def fx_shift(self, key, dx, dy):
        if self.main or key == self.target:
            self.ar.fx_shift(key, dx, dy)

    def fx_box(self, key):
        return self.ar.fx_box(key)


class ArenaDouble(A.Arena):
    """랭크 더블 재생. Arena 와 겉 약속이 같다 - app.arena 에 걸고 start() / cleanup().

    Arena 와 달리 self.active · self.slot 의 열쇠가 편("me")이 아니라 **자리**("me0")다. 그래서 Arena 의
    fx_shift · fx_box · _pet_show (기술 연출 · 숨는 기술이 부른다)는 손대지 않고 그대로 자리로 돈다.
    """

    def __init__(self, app, view, on_done=None):
        A.Arena.__init__(self, app, fix_roster(view, self._sprite_check(app)), on_done)
        self.active = dict((k, None) for k in KEYS)       # 자리 -> 그 자리에 선 도트
        self.slot = dict((k, None) for k in KEYS)         # 자리 -> 명단 번호
        self.mon_at = dict((k, None) for k in KEYS)       # 자리 -> {name, level, hp, maxhp, status}
        self.hp_by_slot = {}                              # (편, 명단 번호) -> [hp, maxhp]
        self.plates_at = {}                               # 자리 -> Plate
        self.spots = {}
        self.fxs = []                                     # 지금 도는 기술 연출 (광역기면 여럿)
        self.fx_speed = 1.0
        self.scale = 1.0
        self.result_ev = None
        self._moving = {}                                 # id(도트) -> 걸음 표 (걷는 중)
        self._waiters = []                                # 다 설 때까지 기다리는 일
        self._walk_no = 0
        self._last_move = None                            # 방금 나온 기술 (효과가 없다 의 대상 찾기)
        # 편마다 두 사람인 판 (2.6.0). 옛 판(편마다 한 사람)은 None - 그때는 아래 둘도 안 쓴다
        self.trainers = trainers_of(self.view)
        self.owner_at = dict((k, None) for k in KEYS)     # 자리 -> 그 자리 포켓몬 주인 (그 편 안의 사람 번호)
        self.tr_seen = {}                                 # (편, 명단 번호) -> 주인 번호 (switch · recall 의 tr)

    @staticmethod
    def _sprite_check(app):
        """fix_roster 의 has_sprite - 바탕화면(Overlay)이 그 모습의 도트(걷는 것 · 배틀 것)를 가졌나."""
        ov = getattr(app, "overlay", None)
        if ov is None or not hasattr(ov, "paths"):
            return None

        def has(mon):
            try:
                from .overlay import walk_entry
                return bool(walk_entry(getattr(ov, "walks", {}) or {}, mon)[0] or ov.path_for(mon))
            except Exception:                               # noqa: BLE001
                return False
        return has

    # ---------------- 준비 ----------------
    def _setup(self):
        A.Arena._setup(self)
        if not self.closed and getattr(self, "ring", None):
            self.spots = duel_spots(self.ring)

    # ---------------- 편마다 두 사람 (2.6.0) ----------------
    def you(self):
        """내 편(me) 두 사람 중 보는 사람의 번호. view 의 trainers 가 you 를 단다 - 없으면 이름으로, 그것도 없으면 0."""
        rows = (self.trainers or {}).get("me") or []
        g = next((i for i, t in enumerate(rows) if t.get("you")), None)
        if g is None:
            mine = (self.view.get("me") or {}).get("name")
            g = next((i for i, t in enumerate(rows) if mine and t.get("name") == mine), 0)
        return g

    def owner_of(self, side, slot, tr=None):
        """그 편 명단 번호 slot 의 주인 (그 편 안의 사람 번호). 옛 판이거나 모르면 None.
        switch · recall 의 tr 이 먼저, 그다음 본 적 있는 tr, 그다음 명단의 slots."""
        rows = (self.trainers or {}).get(side) or []
        if not rows:
            return None
        if isinstance(tr, int) and not isinstance(tr, bool) and 0 <= tr < len(rows):
            return tr
        if (side, slot) in self.tr_seen:
            return self.tr_seen[(side, slot)]
        return next((g for g, t in enumerate(rows) if slot in (t.get("slots") or [])), None)

    def owner_color(self, side, g):
        if side == "me":
            return YOU_COLOR if g == self.you() else MATE_COLOR
        return FOE_COLORS[(g or 0) % len(FOE_COLORS)]

    def owner_name(self, side, g):
        """자리 이름표의 주인 글: 보는 사람은 '나', 아니면 그 사람 이름."""
        if side == "me" and g == self.you():
            return "나"
        rows = (self.trainers or {}).get(side) or []
        return ((rows[g] if g is not None and 0 <= g < len(rows) else {}).get("name")) or "?"

    def group_text(self, side, g):
        """무리 이름표의 글: 보는 사람은 '나', 아니면 '[길드] 이름 · 티어' (있는 것만)."""
        if side == "me" and g == self.you():
            return "나"
        rows = (self.trainers or {}).get(side) or []
        p = rows[g] if 0 <= g < len(rows) else {}
        text = p.get("name") or "?"
        if p.get("guild"):
            text = "[%s] %s" % (p["guild"], text)
        if p.get("tierKr"):
            text = "%s · %s" % (text, p["tierKr"])
        return text

    def owner_tag(self, key):
        """그 자리 이름표 맨 위의 (주인 글, 빛깔). 옛 판이거나 빈 자리 · 모르는 주인이면 None. (검사도 본다)"""
        g = self.owner_at.get(key)
        if not self.trainers or g is None or not self.mon_at.get(key):
            return None
        side = side_of(key)
        return self.owner_name(side, g), self.owner_color(side, g)

    def _group_pos(self, side, slot):
        """(사람 번호, 그 사람 몫 안의 차례, 몫) - multi_seat 에 넘길 것. 옛 판 · 그 편이 한 사람뿐이면 None."""
        rows = (self.trainers or {}).get(side) or []
        if len(rows) < 2 or not isinstance(slot, int):
            return None
        g = self.owner_of(side, slot)
        slots = list(rows[g].get("slots") or []) if g is not None and 0 <= g < len(rows) else []
        if g is None:
            g = 0 if slot < GROUP_N else 1          # 명단 slots 에 없는 번호 (어긋난 자료) - 앞 넷 · 뒤 넷으로 어림
        j = slots.index(slot) if slot in slots else slot % GROUP_N
        return min(1, g), j, len(slots)

    def _seat_of(self, side, i):
        """소집 자리 (물러난 포켓몬이 돌아가는 자리도). 두 사람 판은 주인의 무리 안 (multi_seat), 옛 판은 Arena 그대로."""
        pos = self._group_pos(side, i) if self.trainers else None
        if pos is None:
            # 가운데 네 자리와 겹치지 않게 (싱글은 두 자리 - arena_layout.push_for)
            return L.seat_point(self.ring, side, i, max(1, len(self.roster[side])), list(self.spots.values()) or None)
        return multi_seat(self.ring, side, *pos)

    def _entry_of(self, side, slot):
        """화면 밖 등장 지점 - 자기 소집 자리와 같은 높이에서 옆으로 (arena_layout.entry_point 와 같은 약속)."""
        _sx, sy = self._seat_of(side, slot)
        x1, _y1, x2, _y2 = self.ring["rect"]
        return ((x2 + 90.0) if side == "foe" else (x1 - 90.0)), sy

    def _slot_of_pet(self, pet):
        """내 쪽 도트의 명단 번호. 명단대로 새로 세운 도트는 붙인 번호(-2000-i), 바탕화면 도트는 목록 차례."""
        pid = getattr(pet, "id", None)
        if pet in self.made_mine and isinstance(pid, int) and pid <= -2000:
            return -2000 - pid
        return self.mine.index(pet) if pet in self.mine else 0

    @staticmethod
    def _arena_mon(pid, mon):
        """Overlay.make 에 넘길 도트 자료 (Arena._enter_foes · _my_side 와 같은 꼴)."""
        return {"id": pid, "num": mon.get("num"), "shiny": bool(mon.get("shiny")), "tint": mon.get("tint"),
                "info": {"name": mon.get("name"), "species": mon.get("species"), "level": mon.get("level"),
                         "types": []}}

    def _my_side(self, ov, roster):
        """Arena 그대로 세우고, 두 사람 판이면 새로 세운 도트를 자기 무리 높이의 화면 밖으로 옮겨 둔다."""
        A.Arena._my_side(self, ov, roster)
        if not self.trainers:
            return
        for p in self.made_mine:
            ex, ey = self._entry_of("me", self._slot_of_pet(p))
            p.x, p.y = L.feet_to_topleft(ex, ey, p.fw, p.fh)
            p.place()

    def _gather(self):
        """소집. 두 사람 판은 저마다 주인의 무리로 (위 = 0번 사람, 아래 = 1번 사람)."""
        if not self.trainers:
            return A.Arena._gather(self)
        for p in self.mine:
            sx, sy = self._seat_of("me", self._slot_of_pet(p))
            self._walk(p, sx, sy, A.GATHER_MS)
        self.after(A.GATHER_MS + 120, self._enter_foes)

    def _enter_foes(self):
        """입장 (Arena._enter_foes 와 같은 걸음 - 한 마리씩 만든다). 두 사람 판은 저마다 주인의 무리로."""
        if not self.trainers:
            return A.Arena._enter_foes(self)
        ov = self.app.overlay
        if self.closed or not ov:
            return
        team = self.roster["foe"]

        def one(i):
            if self.closed or i >= len(team):
                return self.after(A.ENTER_MS, self._greet)
            try:
                pet = ov.make(self._arena_mon(-1000 - i, team[i]), cls=A.ArenaPet)
            except Exception as e:                          # noqa: BLE001
                config.log("상대 도트 실패: %s / %s" % (e, traceback.format_exc()))
                pet = None
            if pet is not None:
                ov.extra.append(pet)
                self.foes.append(pet)
                ex, ey = self._entry_of("foe", i)
                pet.x, pet.y = L.feet_to_topleft(ex, ey, pet.fw, pet.fh)
                pet.place()
                if self.layer:
                    self.layer.raise_above()        # (새 창 위로 레이어를 - Arena._enter_foes 와 같은 까닭)
                sx, sy = self._seat_of("foe", i)
                self._walk(pet, sx, sy, A.ENTER_MS)
            self.after(A.ENTER_GAP, lambda: one(i + 1))
        one(0)

    def group_label_at(self, side, g):
        """무리 이름표의 발밑 (x, y, anchor) - 화면 좌표. 위 무리는 맨 위 도트의 머리 위, 아래 무리는 맨 아래 발밑.
        그 사람 포켓몬이 명단에 하나도 없으면 None. (검사도 본다)"""
        rows = (self.trainers or {}).get(side) or []
        n = len(self.roster.get(side) or [])
        slots = [s for s in ((rows[g] if 0 <= g < len(rows) else {}).get("slots") or []) if 0 <= s < n]
        if not slots:
            return None
        pts = [self._seat_of(side, s) for s in slots]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x = (min(xs) + max(xs)) / 2.0
        if g == 0:
            return x, min(ys) - self.ring["sprite"] - 6, "s"
        return x, max(ys) + 6, "n"

    def _name_plates(self):
        """누구와 싸우는지. 옛 판은 Arena 그대로 (상대 이름표 하나), 두 사람 판은 무리마다 그 사람 이름을 한 번씩 -
        보는 사람 자신은 '나'. 테두리는 그 사람 빛깔 (자리 이름표의 주인 글씨와 같은 빛깔), 글씨는 명패가 있으면 그 색."""
        if not self.trainers:
            return A.Arena._name_plates(self)
        for side in ("me", "foe"):
            for g, person in enumerate(((self.trainers or {}).get(side) or [])[:2]):
                at = self.group_label_at(side, g)
                if at is None:
                    continue
                edge = self.owner_color(side, g)
                mine = side == "me" and g == self.you()
                self._group_label(at[0], at[1], self.group_text(side, g),
                                  edge if mine else (person.get("frameColor") or edge), edge, at[2])

    def _group_label(self, sx, sy, text, color, edge, anchor):
        """무리 이름표 하나 (Arena._plate 와 같은 판 - 테두리만 사람 빛깔). 레이어 밖으로 나가면 안으로 민다."""
        cv = self.cv
        if cv is None:
            return
        x, y = self.to_local(sx, sy)
        t = cv.create_text(x, y, text=text, fill=color, anchor=anchor, justify="center",
                           font=(U.FAMILY, U.pt(9), "bold"))
        bx = cv.bbox(t)
        if not bx:
            self.plates.append(t)
            return
        pad = 6
        try:
            cw, ch = int(cv.cget("width")), int(cv.cget("height"))
            dx = max(pad + 2 - bx[0], min(0, cw - pad - 2 - bx[2]))
            dy = max(5 - bx[1], min(0, ch - 5 - bx[3]))
            if dx or dy:
                cv.move(t, dx, dy)
                bx = cv.bbox(t) or bx
        except Exception:                                   # noqa: BLE001
            pass
        r = cv.create_rectangle(bx[0] - pad, bx[1] - 3, bx[2] + pad, bx[3] + 3, fill="#11141c", outline=edge,
                                width=2)
        cv.tag_lower(r, t)
        self.plates.extend([r, t])

    def _pace(self):
        """Arena._pace 와 같은 틀 (판이 길면 줄인다). 다만 간격만이 아니라 **연출까지 어림해서** 줄인다.

        Arena 는 간격(EV_GAP)만 세고 연출은 뺀다. 더블은 기술이 많아서 그렇게 세면 11턴짜리가 75초가 걸렸다
        (기술 연출이 절반). 그래서 일마다 걸리는 시간을 어림해(EST_MS) 합이 TARGET_SECONDS 를 넘으면 그만큼
        간격 · 흔들림 · 걸음을 줄이고, 기술 연출은 같은 몫만큼 시계를 빨리 돌린다 (fx_speed = 1 / scale).
        편마다 두 사람인 판(열여섯 마리) · 시즌 8 의 여섯 대 여섯(열두 마리)은 목표가 TARGET_SECONDS_MULTI 다.
        """
        self.est_ms = est = self.estimate_ms()
        roster = getattr(self, "roster", None) or {}
        big = self.trainers or any(len(roster.get(side) or []) > BIG_SIDE for side in ("me", "foe"))
        want = (TARGET_SECONDS_MULTI if big else TARGET_SECONDS) * 1000.0
        self.scale = max(MIN_SCALE, min(1.0, want / est)) if est > want else 1.0
        self.gap = max(MIN_GAP, int(A.EV_GAP * self.scale))
        self.fx_speed = FX_SPEED or max(1.0, min(FX_SPEED_MAX, 1.0 / self.scale))
        if est * self.scale > want * QUICK_OVER:
            self._mark_quick()

    def estimate_ms(self):
        """일 재생이 (줄이기 전에) 걸릴 어림 (ms) - 잔말은 빼고 EST_MS 로 센다. (검사 · 판 길이 재기도 본다)"""
        return sum(float(EST_MS.get(e.get("t"), EST_FLOAT_MS)) for e in self.queue if not self._noise(e))

    def _mark_quick(self):
        """가장 줄여도 너무 긴 판 (40턴 넘게 몸통박치기만 하는 판 - 93초가 걸렸다): **흔한 기술은 연출 없이** 간다.

        쓰러뜨린 기술 · 급소 · 효과가 굉장한 기술 · Z기술 · 두 턴 기술은 그대로 연출하고, 나머지는 기술 이름 ·
        달려들기 · 맞은 쪽 흔들림만 (ev['_quick']). 무엇을 했는지 · 누가 맞았는지 · 체력은 그대로 보인다.
        """
        q = self.queue
        for i, e in enumerate(q):
            if e.get("t") != "move":
                continue
            hit = e.get("_hit") or {}
            if e.get("z") or e.get("charge") or hit.get("crit") or (hit.get("eff") or 0) > 1:
                continue
            ko = False
            for f in q[i + 1:]:
                if f.get("t") == "move":
                    break
                if f.get("t") == "faint":
                    ko = True
                    break
            if not ko:
                e["_quick"] = True

    @staticmethod
    def _noise(e):
        t = e.get("t")
        if t in NOISE:
            return True
        return t == "msg" and not e.get("at") and not (e.get("transform") or e.get("look"))

    def fx_clock(self):
        """기술 연출의 시계 (battle_fx.Effect 가 본다). 빨리 돌리면 연출이 그만큼 짧아진다."""
        return self._sclock() * self.fx_speed              # 빠르기(#1096)까지 - 바꿔도 이어 붙는다 (A.Arena._sclock)

    # ---------------- 도트 찾기 ----------------
    def _pet_for(self, side, slot):
        """명단 번호의 도트. 못 세운 선수면 None.

        Arena 는 목록의 순서로 찾는다(_pet_at) - 도트 하나를 못 만들면 뒤가 한 칸씩 밀린다. 여기서는 만들 때
        붙인 번호(id)로 찾는다: 상대 -1000-i, 명단대로 새로 세운 내 쪽 -2000-i (Arena._enter_foes · _my_side).
        """
        if slot is None:
            return None
        if side == "foe":
            return next((p for p in self.foes if getattr(p, "id", None) == -1000 - slot), None)
        if self.made_mine:
            return next((p for p in self.made_mine if getattr(p, "id", None) == -2000 - slot), None)
        return self.mine[slot] if 0 <= slot < len(self.mine) else None

    def _live(self, key):
        pet = self.active.get(key)
        return pet if pet is not None and not getattr(pet, "down", False) else None

    def _facing(self, key):
        """그 자리가 마주 보는 상대 자리 (살아 있는 것). 대각선 맞은편이 먼저 (me0 <-> foe0)."""
        other = "foe" if side_of(key) == "me" else "me"
        for k in (other + key[-1], other + ("1" if key[-1] == "0" else "0")):
            if self._live(k):
                return k
        return None

    def _key_by_name(self, name):
        for k in KEYS:
            if name and (self.mon_at.get(k) or {}).get("name") == name and self._live(k):
                return k
        return None

    # ---------------- 걷기 ----------------
    def _go(self, pet, sx, sy, ms, then=None):
        """발밑 (sx, sy) 로 걷는다 (Arena._walk 와 같은 걸음 - 걸은 거리로 발을 바꾼다).

        같은 도트에 새 걸음을 걸면 앞의 걸음은 그 자리에서 멈춘다 (사이드체인지가 걷는 중에 올 수 있다).
        걷는 동안은 _moving 에 들어 있고, 기술 · 맞음 같은 다음 일은 모두 설 때까지 기다린다 (_when_still) -
        걸어오는 중인 도트에 연출을 쏘면 빈 자리에서 터진다.
        """
        tx, ty = L.feet_to_topleft(sx, sy, pet.fw, pet.fh)
        x0, y0 = pet.x, pet.y
        steps = max(1, int(ms / 33 / self.speed))           # 빠르기 (A.Arena.speed, #1096)
        self._walk_no += 1
        tok = self._walk_no
        self._moving[id(pet)] = tok
        pet.state = "walk"

        def go(i):
            if self.closed or self._moving.get(id(pet)) != tok:
                return
            k = min(1.0, i / float(steps))
            try:
                nx = x0 + (tx - x0) * k
                ny = y0 + (ty - y0) * k
                pet.walked += abs(nx - pet.x) + abs(ny - pet.y)
                if i == 1 or (i % 4 == 0 and k < 1.0):
                    pet.turn_to(tx - pet.x, ty - pet.y)
                pet.x, pet.y = nx, ny
                pet.place()
                if k >= 1.0:
                    pet.state = "idle"
                    if then:
                        then()
            except Exception as e:                          # noqa: BLE001
                # 걸음이 터져도 기다리는 일은 풀어 준다 - 안 그러면 재생이 그 자리에서 멈춘다
                config.log("투기장(더블) 걸음 오류: %s" % e)
                k = 1.0
            if k >= 1.0:
                self._moving.pop(id(pet), None)
                return self._still()
            self.after(33, lambda: go(i + 1))
        go(1)

    def _still(self):
        if self._moving or self.closed:
            return
        waiters, self._waiters = self._waiters, []
        for fn in waiters:
            try:
                fn()
            except Exception as e:                          # noqa: BLE001
                config.log("투기장(더블) 재생 오류(기다리던 일): %s\n%s" % (e, traceback.format_exc()))

    def _when_still(self, fn):
        if self._moving:
            self._waiters.append(fn)
        else:
            fn()

    def _step_ms(self):
        return int(A.STEP_IN_MS * max(0.6, self.scale))

    def _to_spot(self, key, pet):
        sx, sy = self.spots.get(key) or L.duel_points(self.ring)[0 if side_of(key) == "me" else 1]
        face = self.ring["cx"] + (999 if side_of(key) == "me" else -999)
        self._front(key, pet)
        self._go(pet, sx, sy, self._step_ms(), lambda: pet.face_towards(face))

    def _to_seat(self, key, pet, slot):
        if slot is None:
            return
        mega_fx.untransform(getattr(self.app, "overlay", None), pet)    # 변신은 물러나면 풀린다
        sx, sy = self._seat_of(side_of(key), slot)
        self._go(pet, sx, sy, self._step_ms())

    # ---------------- 재생 ----------------
    def _play(self):
        if self.closed:
            return
        if not self.queue:
            return self._when_still(self._end)
        ev = self.queue.pop(0)
        if ev.get("t") in ("switch", "recall", "swap"):
            return self._run(ev)            # 걸음은 겹쳐도 된다 - 넷이 같이 걸어 나온다
        self._when_still(lambda: self._run(ev))

    def _end(self):
        """다 틀었다 - 결과로. 결과에서 무엇이 터져도 바탕화면은 돌려준다."""
        try:
            self._finish()
        except Exception as e:                              # noqa: BLE001
            config.log("투기장(더블) 결과 오류: %s\n%s" % (e, traceback.format_exc()))
            self.cleanup()

    def _run(self, ev):
        if self.closed:
            return
        state = {"done": False}

        def done(ms=None):
            if state["done"] or self.closed:
                return
            state["done"] = True
            self.after(self.gap if ms is None else max(0, int(ms)), self._play)
        try:
            self._render(ev, done)
        except Exception as e:                              # noqa: BLE001
            config.log("투기장(더블) 재생 오류(%s): %s\n%s" % (ev.get("t"), e, traceback.format_exc()))
            done()

    def _float_gap(self):
        return int(self.gap * 1.6)

    def _render(self, ev, done):
        t = ev.get("t")
        key = ev.get("at")
        pet = self._live(key) if key in KEYS else None
        self._apply_hp(ev)

        if self._noise(ev):
            if t == "over":
                self.hiding.forget_all()
            return done(0)
        if t == "match":
            self.result_ev = ev
            return done(0)
        if t == "switch":
            return self._on_switch(ev, done)
        if t == "recall":
            return self._on_recall(ev, done)
        if t == "swap":
            return self._on_swap(ev, done)
        if t == "faint":
            return self._on_faint(ev, done)
        if t == "move":
            self._last_move = ev
            return self._on_move(ev, done)
        if t == "hit":
            tgt = self._live(ev.get("to"))
            if tgt is None:
                return done(int(self.gap * 0.5))
            if ev.get("crit"):
                self.float_over(tgt, "급소!", "#ffd447")
            eff = ev.get("eff", 1)
            if eff and eff > 1:
                self.float_over(tgt, "효과가 굉장하다!", "#7bffa0")
            elif eff and eff < 1:
                self.float_over(tgt, "효과가 별로...", "#b0b0c0")
            nxt = self._peek()
            if nxt is not None and nxt.get("t") == "hit" and nxt.get("at") == ev.get("at") \
                    and nxt.get("to") != ev.get("to"):
                # 광역기의 다음 대상 - 연출이 한꺼번에 맞았으니 흔들림도 같이 (기다리지 않고 바로 다음 맞음으로)
                self._shake(tgt, lambda: None)
                return done(int(self.gap * 0.25))
            return self._shake(tgt, done)
        # 변신 (메타몽) · 배틀 중 폼 - Arena 와 같다 (물러나면 _to_seat 가 푼다)
        if t == "msg" and (ev.get("transform") or ev.get("look")) and pet:
            return mega_fx.transform(self, pet, ev.get("transform") or ev["look"], done,
                                     None if ev.get("transform") else ev.get("label"))
        if t == "mega" and pet:
            info = self.mon_at.get(key)
            if info is not None and ev.get("newName"):
                info["name"] = ev["newName"]
                self._plate_set(key)
            return mega_fx.battle(self, pet, ev.get("num"), done, ev.get("label"))
        if t == "illusion" and pet:         # 일루전이 풀렸다 (2.6.3) - 진짜 이름 · 모습으로
            info = self.mon_at.get(key)
            if info is not None and (ev.get("mon") or {}).get("name"):
                info["name"] = ev["mon"]["name"]
                self._plate_set(key)
            return mega_fx.undisguise(self, pet, done)
        if t == "tera" and pet:
            info = self.mon_at.get(key)
            if info is not None:
                info["tera"] = ev.get("type")
            self.float_over(pet, "테라스탈! %s" % (ev.get("typeKr") or ""), "#7fe3f2")
            return tera_fx.desk(self, pet, ev.get("type"), done)
        shown = self._float_for(ev, t, key, pet)
        if t == "immune":                   # 광역기마다 줄줄이 붙는다 (지진 -> 날아 있는 둘) - 짧게
            return done(int(self.gap * 0.8))
        return done(self._float_gap() if shown else int(self.gap * 0.5))

    def _peek(self):
        """다음에 그릴 일 (잔말은 건너뛰고 본다). 없으면 None."""
        return next((e for e in self.queue if not self._noise(e)), None)

    def _float_for(self, ev, t, key, pet):
        """머리 위 글씨만 띄우는 일들. 띄웠으면 True (Arena._render 의 같은 줄들과 같은 글 · 색)."""
        if t == "immune":
            # 엔진은 '쓴 쪽' 을 at 에 단다. 맞은 쪽은 글에 이름으로만 있다 ("○○ 에게는 효과가 ...")
            name = (ev.get("text") or "").split(" 에게는")[0].strip()
            k = self._key_by_name(name) or (self._last_move or {}).get("to")
            tgt = self._live(k) or pet
            if tgt:
                self.float_over(tgt, "효과가 없다...", "#9a9ab0")
            return bool(tgt)
        if not pet:
            return False
        info = self.mon_at.get(key)
        if t == "ailment":
            if info is not None:
                info["status"] = ev.get("status")
                self._plate_set(key)
            text = (ev.get("text") or "").split(" 은(는) ")[-1].replace(" 상태가 되었다!", "")
            self.float_over(pet, text or STATUS_KR.get(ev.get("status"), ""), "#ff9d55")
        elif t == "cure":
            if info is not None:
                info["status"] = None
                self._plate_set(key)
            self.float_over(pet, A._short(ev.get("text")), "#7bffa0")
        elif t in ("chip", "recoil"):
            self.float_over(pet, "-%d" % (ev.get("damage") or ev.get("amount") or 0), "#ff8a8a")
        elif t == "heal":
            self.float_over(pet, "+%d" % (ev.get("amount") or ev.get("_healed") or 0), "#7bffa0")
        elif t in ("status", "msg"):
            self.float_over(pet, A.SKIP_TEXT.get(ev.get("status")) or A._short(ev.get("text")), "#c9a0ff")
        elif t == "ability":
            self.float_over(pet, ev.get("abilityKr") or A._short(ev.get("text")), "#ffd66b")
        elif t == "stat":
            n = int(ev.get("change") or 0)
            # 올라감 주황 · 내려감 파랑 - 배틀 창 이름표 · 기술 연출 화살표와 같은 짝 (게시판 #1183, 예전에는 거꾸로였다)
            self.float_over(pet, "%s %+d" % (STAGE_KR.get(ev.get("stat"), ev.get("stat") or ""), n),
                            STG.color(n > 0, STG.DARK))
        elif t == "zpower":
            self.float_over(pet, "Z기술!", "#ffd23c")
        else:
            return False
        return True

    # ---------------- 체력 ----------------
    def _apply_hp(self, ev):
        if "hp" not in ev:
            return
        t = ev.get("t")
        key = ev.get("to") if t == "hit" else ev.get("at")
        if key not in KEYS or t == "switch":
            return
        info = self.mon_at.get(key)
        if t == "heal" and info is not None and not ev.get("amount"):
            ev["_healed"] = max(0, int(ev["hp"]) - int(info.get("hp") or 0))
        self._set_hp(key, ev["hp"], ev.get("maxhp"))

    def _set_hp(self, key, hp, maxhp=None):
        info = self.mon_at.get(key)
        if info is not None:
            info["hp"] = hp
            if maxhp:
                info["maxhp"] = maxhp
            maxhp = info.get("maxhp")
        slot = self.slot.get(key)
        if slot is not None:
            self.hp_by_slot[(side_of(key), slot)] = [hp, maxhp]
        self._plate_set(key)

    def plate_text(self, key):
        """그 자리 이름표의 (이름, 체력 글자, 체력 비율). 빈 자리면 None. (검사도 본다)"""
        info = self.mon_at.get(key)
        if not info:
            return None
        name = info.get("name") or "?"
        st = STATUS_KR.get(info.get("status"))
        if st:
            name = "%s  %s" % (name, st)
        hp, mx = max(0, int(info.get("hp") or 0)), int(info.get("maxhp") or 0) or 1
        ratio = hp / float(mx)
        # 내 쪽은 숫자, 상대는 몇 % (실시간 더블 창과 같다). 두 사람 판이면 **내 포켓몬만** 숫자 - 같은 편 짝의 것은
        # 상대처럼 % (서버도 짝의 포켓몬은 상대 것처럼 줄여서 준다 - double_battle.view_log 의 mine)
        own = side_of(key) == "me" and (not self.trainers or self.owner_at.get(key) in (None, self.you()))
        text = ("%d/%d" % (hp, mx)) if own else ("%d%%" % int(round(ratio * 100)))
        return name, text, ratio

    def _plate_set(self, key, snap=False):
        if not self.layer:
            return
        got = self.plate_text(key)
        plate = self.plates_at.get(key)
        if got is None:
            if plate is not None:
                plate.hide()
            return
        if plate is None:
            plate = self.plates_at[key] = Plate(self.layer, below=key not in BACK_ROW)
        plate.set(*got, owner=self.owner_tag(key))
        if snap:
            plate.snap()
        self._place_plate(key, plate)        # 다음 틱을 기다리지 않고 바로 (나오는 순간부터 이름표가 붙어 있다)

    def _place_plate(self, key, plate):
        pet = self._live(key)
        if pet is None or not self.mon_at.get(key):
            return plate.hide()
        plate.place(pet.x + pet.fw / 2.0, pet.y, pet.y + pet.fh)

    def _tick_bars(self):
        """이름표가 도트를 따라다니게 (Arena._tick_bars 와 같은 자리 - 33ms 마다, 창 순서는 안 건드린다)."""
        if self.closed or not self.layer:
            return
        self._bar_n = getattr(self, "_bar_n", 0) + 1
        if self._bar_n % 15 == 1:
            self.layer.keep_alive()
        for key, plate in list(self.plates_at.items()):
            plate.ease()
            self._place_plate(key, plate)
        self.bar_job = self.root.after(33, self._tick_bars)

    # ---------------- 교체 · 물러나기 · 자리 바꾸기 · 쓰러짐 ----------------
    def _on_switch(self, ev, done):
        key = ev.get("at")
        if key not in KEYS:
            return done(0)
        side = side_of(key)
        slot = ev.get("slot") if isinstance(ev.get("slot"), int) else None
        self._saw_owner(side, slot, ev)
        cur = self._live(key)
        new = self._pet_for(side, slot)
        if cur is not None and cur is not new and (self.mon_at.get(key) or {}).get("hp") == 0:
            # 'faint' 없이 쓰러진 채 서 있다 (Arena._fell_silently 와 같은 경우) - 쓰러뜨린 뒤 나온다
            self.mon_at[key] = None
            self._plate_set(key)
            return self._faint(cur, lambda: self._on_switch(ev, done))
        self.hiding.forget(key)
        if cur is not None and cur is not new:
            self._to_seat(key, cur, self.slot.get(key))
        roster = self.roster.get(side) or []
        base = roster[slot] if slot is not None and 0 <= slot < len(roster) else {}
        mon = ev.get("mon") or {}
        look = mon.get("disguise") if isinstance(mon.get("disguise"), dict) else None
        # 일루전으로 둔갑했으면 이름표도 그 이름 (2.6.3) - 글이 그 이름으로 오므로 _key_by_name 도 맞는다
        info = {"name": (look or {}).get("name") or mon.get("name") or ev.get("name") or base.get("name"),
                "level": mon.get("level") or base.get("level"),
                "hp": mon.get("hp", base.get("hp")), "maxhp": mon.get("maxhp") or base.get("maxhp"),
                "status": mon.get("status")}
        self.active[key], self.slot[key], self.mon_at[key] = new, slot, info
        # 두 사람 판: 이 자리는 이제 이 포켓몬 주인의 것 (이름표 맨 위 줄). 옛 판은 None 그대로
        self.owner_at[key] = self.owner_of(side, slot, ev.get("tr")) if slot is not None else None
        if slot is not None:
            self.hp_by_slot[(side, slot)] = [info["hp"], info["maxhp"]]
        self._plate_set(key, snap=True)
        if new is not None:
            new.down = False
            if look:
                mega_fx.disguise(self, new, look)      # 둔갑한 모습으로 걸어 나간다 (물러나면 _to_seat 가 푼다)
            self._to_spot(key, new)
        return done(int(STEP_GAP * self.scale))

    def _on_recall(self, ev, done):
        key = ev.get("at")
        if key not in KEYS:
            return done(0)
        pet = self._live(key)
        self._saw_owner(side_of(key), self.slot.get(key), ev)
        self.hiding.forget(key)
        if pet is not None:
            self._to_seat(key, pet, self.slot.get(key))
        self.active[key], self.slot[key], self.mon_at[key] = None, None, None
        self.owner_at[key] = None
        self._plate_set(key)
        return done(int(STEP_GAP * self.scale))

    def _saw_owner(self, side, slot, ev):
        """switch · recall 의 tr (두 사람 판의 주인 번호)을 기억한다 - 물러날 때 돌아갈 무리 (_seat_of)."""
        tr = ev.get("tr")
        if self.trainers and isinstance(slot, int) and isinstance(tr, int) and not isinstance(tr, bool) \
                and 0 <= tr < len(self.trainers.get(side) or []):
            self.tr_seen[(side, slot)] = tr

    def _on_swap(self, ev, done):
        """사이드체인지: 두 자리의 포켓몬이 맞바꿔 선다. 쓴 쪽은 이제 to 자리에 있다."""
        a, b = ev.get("at"), ev.get("to")
        if a not in KEYS or b not in KEYS or a == b or side_of(a) != side_of(b):
            return done(0)
        self.hiding.forget(a)
        self.hiding.forget(b)
        for d in (self.active, self.slot, self.mon_at, self.owner_at):      # (주인도 포켓몬을 따라간다)
            d[a], d[b] = d[b], d[a]
        for k in (a, b):
            self._plate_set(k, snap=True)
            pet = self._live(k)
            if pet is not None:
                self._to_spot(k, pet)
        user = self._live(b)
        if user is not None:
            self.float_over(user, "사이드체인지!", "#c9a0ff")
        return done(int(STEP_GAP * self.scale))

    def _on_faint(self, ev, done):
        key = ev.get("at")
        if key not in KEYS:
            return done(0)
        side, slot = side_of(key), self.slot.get(key)
        pet = self._live(key)
        self.hiding.forget(key)      # 숨은 채 쓰러졌으면 나타나서 쓰러진다
        self._set_hp(key, 0)
        if slot is not None:
            self.down[side].add(slot)

        def gone():
            self.active[key], self.slot[key], self.mon_at[key] = None, None, None
            self.owner_at[key] = None
            self._plate_set(key)
            done()
        if pet is None:
            return gone()
        self._faint(pet, gone)

    # ---------------- 기술 ----------------
    def _show_move(self, ev):
        """방금 쓴 기술 이름을 쓴 포켓몬 머리 위에 (Arena._show_move 와 같다 - 열쇠만 자리)."""
        text = A.move_text(ev)
        pet = self._live(ev.get("at"))
        if text and pet:
            self.float_over(pet, text, A.MOVE_COLOR)

    def _on_move(self, ev, done):
        at = ev.get("at")
        self._show_move(ev)
        src = self._live(at)
        if src is None or not self.layer:
            return done()
        want = ev.get("tos") or ([ev.get("to")] if ev.get("to") else [])
        targets = [k for k in want if k in KEYS and k != at and self._live(k)]
        if not targets:
            # 자기 · 아군에게 쓰는 기술, 대상이 사라진 기술 - 마주 선 상대 쪽으로 둔다 (연출이 쓴 쪽 둘레에 그린다)
            face = self._facing(at)
            targets = [face] if face else []
        if not targets:
            return done()
        if ev.get("_quick"):                # 아주 긴 판의 흔한 기술 - 이름 · 달려들기만 (맞은 쪽은 뒤의 '맞음' 이 흔든다)
            if (ev.get("cat") or "status") == "status" or side_of(targets[0]) == side_of(at):
                return done(self._float_gap())
            return self.lunge(at, lambda: done(int(self.gap * 0.5)))
        move = self.find_move(ev)
        spread = len(targets) > 1
        left = [len(targets)]
        mine = []
        state = {"over": False}

        def over(forced=False):
            if state["over"]:
                return
            state["over"] = True
            if forced:
                config.log("투기장(더블): 기술 연출이 끝나지 않아 끊었습니다 (%s)" % ev.get("move"))
                for fx in mine:
                    try:
                        fx.stop()
                    except Exception:                       # noqa: BLE001
                        pass
            self.fxs = [f for f in self.fxs if f not in mine and not f.dead]
            if self.fx in mine:
                self.fx = None
            self.after(int(140 * self.scale), done)

        def part():
            left[0] -= 1
            if left[0] <= 0:
                over()
        self.after(FX_SAFE_MS, lambda: over(True))
        from . import move_fx                   # (battle_fx 와 서로 부른다 - 쓸 때 불러온다)
        lag = 0
        fade = FX.pet_alpha(self.app)           # 기술 연출도 '포켓몬 투명도' 를 따른다 (게시판 #1083)
        for i, k in enumerate(targets):
            stage = FX.faded(_SpreadStage(self, k, i == 0) if spread else self, self.layer, fade)
            fev = ev if i == 0 else dict(ev, charge=None, z=None)    # 숨는 기술 · Z기술은 첫 대상의 연출만
            try:
                fx = FX.Effect(stage, move, self.center(src), self.center(self.active[k]), part,
                               who=at, ev=fev, keys=(at, k))
                if i == 0:
                    # 컷인(센 기술 · Z기술)은 첫 대상의 연출만 띄운다. 나머지는 띠가 걷힌 뒤에 같이 맞는다
                    lag = int(move_fx.CUTIN_MS / self.fx_speed) if move_fx.wants_cutin(fx) else 0
                else:
                    fx.zmove = False
                    fx.move = dict(fx.move, power=min(fx.move.get("power") or 0, move_fx.CUTIN_POWER - 1))
            except Exception as e:                          # noqa: BLE001
                config.log("투기장(더블) 연출 실패: %s" % e)
                part()
                continue
            mine.append(fx)
            self.fxs.append(fx)
            if i == 0:
                self.fx = fx
                fx.play()
            elif lag:
                self.after(lag, fx.play)
            else:
                fx.play()

    def lunge(self, who, done):
        """battle_fx 가 접촉기에서 부른다. who 는 자리 (Effect 에 who=자리 로 넘긴다)."""
        pet = self._live(who)
        if pet is None or getattr(pet, "_lunging", False):
            return self.after(max(40, int(220 * self.scale)), done)
        hx, hy = pet.x, pet.y
        dx = 26 if side_of(who) == "me" else -26
        n = 5
        step = max(12, int(22 * self.scale))
        pet._lunging = True

        def go(i):
            if self.closed:
                return
            if i > n * 2:
                pet.x, pet.y = hx, hy
                pet.place()
                pet._lunging = False
                return self.after(60, done)
            k = i if i <= n else n * 2 - i
            pet.x = hx + dx * k / float(n)
            pet.place()
            self.after(step, lambda: go(i + 1))
        go(1)

    # ---------------- 끝 ----------------
    def _finish(self):
        """결과 (Arena._finish 와 같은 알림 한 줄 + 머리 위 글씨). '더블배틀' 이라고 적고 레벨 상한도 적는다.
        두 사람 판은 같은 편 이름도 적고, 불려 간 사람(같은 편 · 상대로 뽑힌 사람)은 RP 가 그대로라고 적는다."""
        if self.closed:
            return
        self.hiding.forget_all()
        res = self.view.get("result")
        msg = {"win": "이겼습니다!", "lose": "졌습니다...",
               "draw": "비겼습니다."}.get(res, "대전이 끝났습니다.")
        try:
            self.app.notify(self.result_text())
        except Exception as e:                              # noqa: BLE001
            config.log("투기장(더블) 결과 알림 실패: %s" % e)
        mine = [k for k in ("me0", "me1") if self.trainers and self.owner_at.get(k) == self.you()]
        center = next((self._live(k) for k in mine + ["me0", "me1"] if self._live(k)), None) \
            or (self.mine[0] if self.mine else None)
        if center:
            self.float_over(center, msg, "#7bffa0" if res == "win" else "#ff8a8a")
        self.after(A.RESULT_MS, self._leave)

    def pulled_in(self):
        """보는 사람이 불려 간 사람인가 (두 사람 판에서 버튼을 안 누른 셋 · 시즌 8 의 상대 - RP 가 안 바뀐다).
        서버가 started 를 실으면 그것 (편마다 한 사람인 판도 - 시즌 8). 없으면 두 사람 판만 'RP 가 안 움직였고 연습판도
        아니다' 로 본다 (건 사람은 늘 움직인다). started 가 없는 옛 한 사람 판은 예전 글 그대로."""
        started = self.view.get("started")
        if started is not None:
            return not started
        if not self.trainers:
            return False
        return not self.view.get("rpDelta") and not self.view.get("practice")

    def result_text(self):
        """결과 알림 한 줄. (검사도 본다)

            옛 판      B 와(과)의 더블배틀 — 이겼습니다!  (RP +12 · Lv.50 상한)
            상대로 불려 간 판 (시즌 8 · started 거짓)  A 와(과)의 더블배틀 — 졌습니다...  (불려 간 판 · RP 변화 없음 · Lv.50 상한)
            두 사람 판  P 님과 한 편, B1 · B2 와(과)의 더블배틀 — 이겼습니다!  (불려 간 판 · RP 변화 없음 · Lv.50 상한)
        """
        v = self.view
        res = v.get("result")
        msg = {"win": "이겼습니다!", "lose": "졌습니다...",
               "draw": "비겼습니다."}.get(res, "대전이 끝났습니다.")
        foe = (v.get("foe") or {}).get("name")
        if self.trainers and not foe:
            foe = " · ".join(t.get("name") or "?" for t in self.trainers.get("foe") or [])
        foe = foe or "상대"
        bits = []
        if v.get("reward"):
            bits.append("%s원" % format(v["reward"], ","))
        if v.get("rpDelta"):
            bits.append("RP %+d" % v["rpDelta"])
        if v.get("practice"):
            bits.append("연습판 · 점수 변화 없음")
        elif self.pulled_in():
            bits.append(PULLED_TEXT)
        if v.get("levelCap"):
            bits.append("Lv.%d 상한" % v["levelCap"])
        head = "%s 와(과)의 더블배틀" % foe
        if self.trainers:
            rows = self.trainers.get("me") or []
            mate = (v.get("partner") or {}).get("name") or next(
                (t.get("name") for i, t in enumerate(rows) if i != self.you() and t.get("name")), None)
            if mate:
                head = "%s 님과 한 편, %s" % (mate, head)
        return "%s — %s%s" % (head, msg, ("  (" + " · ".join(bits) + ")") if bits else "")

    def cleanup(self):
        """원상 복귀 (Arena.cleanup). 몇 번을 불러도 안전하다. 그 앞에 더블만의 것을 거둔다."""
        if self.closed:
            return
        for fx in list(self.fxs):
            try:
                fx.stop()                       # 옮겨 둔 도트를 제자리로 (광역기의 나머지 연출까지)
            except Exception:                   # noqa: BLE001
                pass
        self.fxs = []
        self._waiters, self._moving = [], {}
        for p in list(self.mine):
            p._lunging = False                  # (달려들던 중에 끊겼으면 다음 판에서 못 달려든다)
        # 떠 있던 글씨의 예약을 거둔다 (FloatText 는 stop 으로 멈춘다 - 닫은 뒤에 도는 콜백이 안 남게)
        for t in list(self.texts):
            try:
                t.stop()
            except Exception:                   # noqa: BLE001
                pass
        for p in list(self.plates_at.values()):
            p.destroy()
        self.plates_at = {}
        A.Arena.cleanup(self)
