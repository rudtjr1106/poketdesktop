# -*- coding: utf-8 -*-
"""랭킹 — 랭크 포인트(RP) 순으로 줄 세운 판.

시즌 2 부터 보이는 점수는 RP 다. 이기면 크게 오르고 지면 조금 내려가서
판을 한 만큼 올라간다. 티어는 볼 이름(몬스터볼 -> 마스터볼)이고, 마스터볼
안에서 RP 1등이 챔피언, 2~5등이 사천왕이다. 숨은 점수(MMR)는 화면에 안
나온다 - RP 가 한 판에 얼마나 움직일지를 정하는 데만 쓴다.

점수는 **내가 건 랜덤 배틀**만 움직인다. 상대는 접속해 있지 않아도 붙는
구조라(자는 사람의 팀을 가져와 돌린다), 걸려온 판까지 넣으면 자는 동안
남이 몇 번 걸었느냐로 내 등수가 정해진다.

배치(5판)를 마쳐야 표에 오른다.

**대전 기록** (1.12.1): 머리줄의 '대전 기록' 을 누르면 같은 칸이 내 전적으로 바뀐다 -
내가 건 판(공격)과 걸려온 판(방어)을 [전체 | 공격한 판 | 공격받은 판] 으로 걸러 보고,
로그가 남아 있는 판은 다시 본다. 그 자리에 있던 '칭호·명패' 는 마이페이지로 옮겼다.

**1:1 · 2:2** (시즌 7, design-notes/2026-11-30-rank-double.md): 머리줄 밑의 [1:1 | 2:2] 로 두 랭크를 오간다.
2:2 는 RP · 티어 · 하루 판수 · 순위표 · 전적을 1:1 과 따로 세는 두 번째 랭크다 - 네 마리 팀(1번이 먼저)을 따로
정하고, 서버가 1:1 처럼 한 판을 계산해 투기장에서 재생한다. 2.6.0 부터 **편마다 두 사람**이다: 같은 편 한 명과 각자
자기 네 마리로 한 자리씩 맡는다 (쓰러지면 자기 팀에서만 다음이 나온다). RP 는 버튼을 누른 사람만 바뀌고, 같은 편 ·
상대로 불려 간 셋은 그대로다 - 기록에는 '불려 간 판' 으로 남는다. 서버 길의 응답 꼴이 1:1 과 같아서 같은 그리기를 쓰고,
글(제목 · 단추 · 빈 칸 · 규칙 몇 줄)만 고른 쪽에 맞춘다. 고른 쪽은 앱이 켜져 있는 동안 기억한다 (app.rank_fmt).
시즌 7 전(서버 404)이나 그 길을 모르는 옛 서버면 2:2 탭을 끄고 옆에 까닭을 적는다 - 1:1 은 그대로다.

**시즌 8 부터 한 사람 대 한 사람** (12/13, design-notes/2026-12-13-rank-double-solo.md): 상대 한 명과 각자 자기 2:2 팀
여섯 마리로 (앞의 둘이 먼저). 앱이 먼저 나가고 서버가 뒤에 가므로 어느 꼴인지는 서버가 정한다 - 2:2 자료(순위표 규칙 ·
전적 장부 · 팀)의 solo 가 참이면 한 사람 글, 없으면(시즌 7 서버) 네 사람 글 그대로 (_solo). 마릿수도 서버 것(teamSize ·
size)이다. 시즌 7 에 정한 네 마리 팀은 못 쓴다 - 서버가 staleTeam 을 실으면 '6마리로 다시 정해 주세요' 를 띄운다.
"""
import datetime
import tkinter as tk

from . import flag_art, skins
from . import ui_common as U
from . import ui_loading
from . import ui_season as S
from .api import PVP2_CLOSED
from .ui_common import run_async

W, H = 900, 660

# 1·2·3 등만 색으로 구분한다. 그 아래까지 물들이면 표가 시끄러워진다.
MEDAL = {1: "#ffc043", 2: "#c9d1e6", 3: "#d08a52"}

# 목록을 나눠 만드는 크기(U.Chunked). 쉰 줄을 한 번에 만들면 그동안 창이
# 멈춘다. 카드에 단추가 없어 가벼우니 친구·대전보다 크게 끊는다. 첫 묶음은
# 첫 화면(카드 여덟 장 남짓)이면 된다.
FIRST_ROWS = 10
CHUNK_ROWS = 6

CARD_BG = "#161b28"

# 대전 기록 (1.12.1)
RECORD_LIMIT = 50
RESULT = {"win": ("승", U.GOOD), "lose": ("패", U.RED), "draw": ("무", U.FG_DIM)}
KIND = {"random": "랜덤 배틀", "friend": "친구 배틀", "live": "실시간 배틀",
        "double": "2:2 랜덤 배틀"}                         # 2:2 랭크 (시즌 7) - /api/pvp2/records 의 줄
REC_FILTERS = (("all", "전체"), ("attack", "공격한 판"), ("defend", "공격받은 판"))
REC_EMPTY = {"all": "아직 대전 기록이 없습니다.\n랜덤 배틀로 한 판 붙어 보세요.",
             "attack": "내가 건 대전이 아직 없습니다.",
             "defend": "아직 나에게 걸려온 대전이 없습니다.\n"
                       "랜덤 배틀 상대로 뽑히거나 친구가 걸면 여기에 남습니다."}

# 1:1 · 2:2 (시즌 7). 열쇠는 독도(ui_champion)의 싱글 · 더블과 같은 말을 쓴다
FMTS = (("single", "1:1"), ("double", "2:2"))
DOUBLE_TEAM = 4                 # 2:2 팀 마릿수 (서버가 팀에 size 를 실으면 팀 창은 그것을 쓴다)
DOUBLE_LEAD = 1                 # 그중 먼저 나가는 마리 - 편마다 두 사람이라 사람마다 자기 1번이 자기 자리로 (2.6.0)
DOUBLE_FIELD = 2                # 한 편이 링에 세우는 마리 (기록의 선두 '피카츄·이브이' - 나와 같은 편의 1번)
# [1:1 | 2:2] 옆에 적는 말 (2:2 를 고른 동안). 닫혀 있을 때는 서버가 준 까닭(PVP2_CLOSED)을 적는다
DOUBLE_NOTE = ("같은 편 한 명과 각자 네 마리로 한 자리씩 맡는 더블배틀 · RP 는 버튼을 누른 사람만 바뀌고 "
               "전적과 함께 1:1 과 따로 셉니다")
REC_EMPTY2 = {"all": "아직 2:2 대전 기록이 없습니다.\n2:2 랜덤 배틀로 한 판 붙어 보세요.",
              "attack": "내가 건 2:2 대전이 아직 없습니다.",
              "defend": "아직 불려 간 2:2 대전이 없습니다.\n"
                        "다른 사람의 2:2 랜덤 배틀에 같은 편이나 상대로 뽑히면 여기에 남습니다."}
# 2:2 기록의 거름 · 줄 표시 (2.6.0): 버튼을 누른 판과 같은 편 · 상대로 불려 간 판 (1:1 의 공격 · 방어 자리)
REC_FILTERS2 = (("all", "전체"), ("attack", "내가 건 판"), ("defend", "불려 간 판"))
REC_CHIP2 = ("내가 건 판", "불려 감")
REC_NOTE2 = ("내가 건 판은 내가 버튼을 누른 2:2, 불려 간 판은 다른 사람이 건 2:2 에 같은 편이나 상대로 뽑힌 판입니다. "
             "RP 와 상금은 버튼을 누른 사람에게만 붙습니다.")
PULLED2 = "불려 간 판 · RP 변화 없음"
# 시즌 8 (한 사람 대 한 사람 - 서버가 solo 를 실을 때). 위의 넷은 시즌 7 서버(네 사람) 글로 그대로 둔다
DOUBLE_SOLO_NOTE = ("상대 한 명과 각자 자기 포켓몬 여섯 마리로 싸우는 더블배틀 · RP 는 버튼을 누른 사람만 바뀌고 "
                    "전적과 함께 1:1 과 따로 셉니다")
REC_EMPTY2_SOLO = dict(REC_EMPTY2, defend="아직 불려 간 2:2 대전이 없습니다.\n"
                                          "다른 사람의 2:2 랜덤 배틀에 상대로 뽑히면 여기에 남습니다.")
REC_NOTE2_SOLO = ("내가 건 판은 내가 버튼을 누른 2:2, 불려 간 판은 다른 사람이 건 2:2 에 뽑혀 싸운 판입니다. "
                  "RP 와 상금은 버튼을 누른 사람에게만 붙습니다.")
# 시즌 7 에 정한 네 마리 2:2 팀은 시즌 8 에 못 쓴다 (서버 staleTeam) - 랭크 창 · 팀 창이 다시 정하라고 띄운다
STALE2 = "2:2 팀을 %d마리로 다시 정해 주세요 - 지난 시즌에 정한 %d마리 팀은 이번 시즌에 못 씁니다 ('2:2 팀 정하기')."
STALE2_TEAM = ("지난 시즌에 정한 2:2 팀(%d마리)은 이번 시즌에 못 씁니다 - %d마리로 다시 정해 주세요. "
               "랭크 팀의 앞 %d마리를 골라 두었습니다.")


def team2_note(tw):
    """2:2 팀 창(ui_season.TeamWindow, spec note)의 설명. 서버가 팀과 같이 보낸 규칙 값을 그 자리에서 적는다.
    시즌 8 서버(팀의 solo)면 한 사람 대 한 사람 글 - 마릿수 · 먼저 나가는 마릿수도 서버 것 (size · lead)."""
    lead = tw.lead()
    front = "·".join(str(i + 1) for i in range(lead))
    back = "·".join(str(i + 1) for i in range(lead, tw.max))
    if getattr(tw, "solo", False):
        note = ("2:2 랜덤 배틀에서 내가 걸 때도, 상대로 불려 갈 때도 이 팀으로 싸웁니다. "
                "상대 한 명과 각자 자기 팀으로 두 자리씩 맡아 싸우고, 쓰러지면 뒤에서 기다리던 포켓몬이 나옵니다. "
                "꼭 %d마리를 골라야 하고, %s번이 먼저 나가고 %s번은 뒤에서 기다립니다.\n"
                "규칙은 1:1 랭크 팀과 같습니다." % (tw.max, front, back or "나머지"))
    else:
        note = ("2:2 랜덤 배틀에서 내가 걸 때도, 같은 편이나 상대로 불려 갈 때도 이 팀으로 싸웁니다. "
                "같은 편 한 명과 한 자리씩 맡아 각자 자기 팀으로 싸우고, 쓰러지면 내 팀에서만 다음 포켓몬이 나옵니다. "
                "꼭 %d마리를 골라야 하고, %s번이 먼저 나가고 %s번은 뒤에서 기다립니다.\n"
                "규칙은 1:1 랭크 팀과 같습니다." % (tw.max, front, back or "나머지"))
    if getattr(tw, "min_level", 0):
        note += " Lv.%d 이상 포켓몬으로만 걸 수 있고," % tw.min_level
    note += (" Lv.%d 넘는 포켓몬은 Lv.%d(으)로 싸웁니다. 전설·환상 포켓몬은 %d마리까지 넣을 수 있습니다."
             % (tw.cap, tw.cap, tw.restricted_max))
    if tw.same_max:
        note += " 같은 포켓몬은 %d마리까지 넣을 수 있습니다." % tw.same_max
    return note


def team2_stale(tw):
    """2:2 팀 창이 열 때 띄울 말 - 서버가 staleTeam (못 쓰는 시즌 7 의 네 마리 팀) 을 실었을 때 (spec stale)."""
    return STALE2_TEAM % (tw.stale, tw.max, len(tw.picked))


def _date_kr(s):
    """2026-10-27 -> 10월 27일."""
    try:
        _y, m, d = (int(x) for x in (s or "").split("-"))
        return "%d월 %d일" % (m, d)
    except ValueError:
        return s or ""


def when_text(s):
    """2026-09-02T03:22:07+00:00 -> 09-02 12:22 (이 PC 의 시간대로). 서버는 UTC 로 보낸다."""
    if not s:
        return ""
    try:
        return datetime.datetime.fromisoformat(s).astimezone().strftime("%m-%d %H:%M")
    except ValueError:
        return s.replace("T", " ")[:16]


def rank_short_text(me, rules, what="랭크전", where="랭크 팀"):
    """랭크전 조건(시즌 4)을 못 채웠으면 알릴 한 줄, 채웠거나 옛 서버면 None. 2:2 는 what · where 만 바꾼다."""
    if me.get("rankReady") is not False:
        return None
    rm = (rules or {}).get("rankMin") or {}
    need, lv = int(rm.get("count") or 6), int(rm.get("level") or 50)
    return ("%s은 Lv.%d 이상 %d마리가 있어야 걸 수 있습니다 - 지금 %d마리. '%s' 에서 채우세요."
            % (what, lv, need, int(me.get("rankReadyCount") or 0), where))


def held_short_text(me, where="랭크 팀"):
    """같은 지닌 도구(시즌 5)가 겹쳐 랜덤 배틀을 못 걸면 알릴 한 줄. 아니거나 시즌 4·옛 서버(heldDupes 없음)면 None."""
    n = int(me.get("heldDupes") or 0)
    if not n:
        return None
    return ("같은 지닌 도구를 지닌 포켓몬이 %d마리 더 있어 랜덤 배틀을 걸 수 없습니다. "
            "도구를 하나만 남기고 바꾸거나 빼 주세요 ('%s' 에서 겹친 포켓몬이 보입니다)." % (n, where))


def today_text(fight):
    """머리줄에 적을 '오늘 몇 판 가능'. 하루 상한(랜덤 배틀 20판) 기준이다.

    20판을 다 쓰면 새 서버는 막지 않고 연습판(점수 없음)으로 받는다 - fight.practice 가 그것이다.
    옛 서버에는 그 칸이 없고 정말로 막히므로 예전 글 그대로 둔다."""
    left = max(0, int(fight.get("left") or 0))
    cap = int(fight.get("dailyBattles") or 0)
    if fight.get("practice"):
        return ("오늘 %d판 끝 · 이제 연습판 (점수 없음)" % cap) if cap else "이제 연습판 (점수 없음)"
    if not left:
        return "오늘은 다 했습니다 (%d판)" % cap if cap else "오늘은 다 했습니다"
    return "오늘 %d판 가능" % left


@skins.skinnable
class RankWindow(object):

    def __init__(self, app, parent=None):
        self.app = app
        self.root = app.root
        self.busy = False
        self._job = None          # 목록을 나눠 만드는 일 (U.Chunked)
        self.rows = []
        self.me = {}
        self.rules = {}
        self.hall = {}
        self.season = 1
        self.placement = 5
        self._reload_later = False   # 대전 재생이 끝나면 다시 읽기로 걸어 두었다 (reload)
        # 지금 보는 것: "rank"(순위표) 또는 "records"(대전 기록, 1.12.1)
        self.mode = "rank"
        self.records = []
        self.rec_summary = {}
        self.rec_filter = "all"
        # 1:1 / 2:2 (시즌 7). 고른 쪽은 앱이 켜져 있는 동안 기억한다 - 창(탭)을 닫았다 열어도 그대로 (app.rank_fmt)
        self.fmt = "double" if getattr(app, "rank_fmt", None) == "double" else "single"
        self.open2 = None           # 2:2 길이 열린 것을 봤다 (True) · 닫혔다 (False) · 아직 모른다 (None)
        self.closed2 = None         # 닫혔으면 그 까닭 (서버의 404 글 - 시즌 7 전 · 옛 서버)
        self._probing = False       # 2:2 가 열렸는지 조용히 묻는 중 (_probe2)
        # 2:2 가 한 사람 대 한 사람(시즌 8)인가 - 서버가 2:2 자료에 solo 를 실어 준다 (_take_shape). 앱이 켜져 있는 동안
        # 기억한다 (app.rank2_solo) - 2:2 로 열 때 네 사람 글이 잠깐 비치지 않게. 모르면 None (= 네 사람 글)
        self.solo2 = getattr(app, "rank2_solo", None)

        self.win = U.panel(parent, self.root, "포스크탑 — 랭킹",
                           W, H, 700, 520, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)
        if not U.is_embedded(self.win):
            U.install_wheel(self.win)

        self._header()
        self._fmt_bar()
        self._body()
        self._status()
        self.reload()

    # ---------------- 머리 ----------------
    def _header(self):
        # **위아래 여백을 박지 않는다** (2.2.1). 예전에는 62px 머리줄에 제목 pady=17 · 단추 pady=15 를 줘서, 윈도우
        # 굵은 글꼴의 제목(34px)과 단추(36px)가 6 · 4px 눌려 잘렸다 (smoke_season '눌린 위젯' - 여러 줄 단계라 CI 에서
        # 가려져 있었다). 여백 없이 담으면 pack 이 높이 가운데에 놓는다 - 맞을 때는 예전과 같은 자리다. 그래도 모자라면
        # 머리줄을 내용만큼 키운다 (글자 '아주 크게').
        h = tk.Frame(self.win, bg=U.BG2, height=U.h(62))
        h.pack(fill="x")
        h.pack_propagate(False)
        inner = tk.Frame(h, bg=U.BG2)
        inner.pack(fill="both", expand=True, padx=16)
        # **단추를 먼저 싼다** (2.7.1). pack 은 먼저 싼 것부터 자리를 주므로, 예전처럼 제목 · 옆 글을 먼저 싸면 폭이 모자랄 때
        # 맨 나중의 '2:2 랜덤 배틀' 단추가 눌려 잘렸다 (윈도우 맑은 고딕에서 30px - 2:2 머리 글이 길다). 이제 단추 · 제목이
        # 먼저 자리를 받고, 옆 글(sub)은 남은 폭에서 줄을 접는다 (DP 테마의 머리줄과 같은 방식).
        U.ghost_button(inner, "새로고침", self.reload,
                       height=32).pack(side="right")
        # 칭호·명패가 있던 자리 (1.12.1 - 칭호·명패는 마이페이지로). 누르면 랭킹 <-> 대전 기록.
        self.mode_btn = U.ghost_button(inner, "대전 기록", self._toggle_mode, height=32)
        self.mode_btn.pack(side="right", padx=(0, 8))
        self.team_btn = U.ghost_button(inner, self._team_text(), self._team, height=32)
        self.team_btn.pack(side="right", padx=(0, 8))
        self.random_btn = U.ghost_button(inner, self._random_text(), self._random, height=32)
        self.random_btn.pack(side="right", padx=(0, 8))
        self.title = tk.Label(inner, text="랭킹", bg=U.BG2, fg=U.FG,
                              font=(U.FAMILY_BLACK, U.pt(15)))
        self.title.pack(side="left")
        self.sub = tk.Label(inner, text="", bg=U.BG2, fg=U.FG_DIM,
                            font=U.FONT_XS, anchor="w", justify="left")
        self.sub.pack(side="left", fill="x", expand=True, padx=(12, 8))
        U.wrap_to_width(self.sub)
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

        def fit_height(_e=None):
            # 옆 글이 여러 줄로 접히면 머리줄을 내용만큼 키운다 (줄지는 않는다 - 창을 넓혀도 62 아래로는 안 간다)
            try:
                need = max(U.h(62), inner.winfo_reqheight() + U.h(12))
                if int(h.cget("height")) != need:
                    h.configure(height=need)
            except tk.TclError:
                pass
        self.sub.bind("<Configure>", fit_height, add="+")
        inner.update_idletasks()
        fit_height()

    def _fmt_bar(self):
        """[1:1 | 2:2] (시즌 7) - 머리줄 바로 밑. 고른 쪽의 순위표 · 대전 기록 · 랜덤 배틀 · 팀이 나온다.
        옆의 작은 글은 2:2 를 고른 동안의 설명, 2:2 가 닫혀 있으면 그 까닭 (_fmt_note). 테마는 이것과 _paint_fmt 를 바꾼다."""
        bar = tk.Frame(self.win, bg=U.BG)
        bar.pack(fill="x", padx=16, pady=(8, 0))
        self.fmt_seg = U.Segmented(bar, FMTS, self.fmt, self._pick_fmt)
        self.fmt_seg.pack(side="left")
        hover = self.fmt_seg._hover

        def no_hover_closed(key, inside):
            if key == "double" and self.closed2:
                return                              # 닫힌 2:2 칸은 올려도 밝아지지 않는다 (흐린 채로)
            hover(key, inside)
        self.fmt_seg._hover = no_hover_closed
        self.fmt_note = tk.Label(bar, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS,
                                 anchor="w", justify="left")
        self.fmt_note.pack(side="left", fill="x", expand=True, padx=(10, 0))
        U.wrap_to_width(self.fmt_note)
        self._paint_fmt()

    def _fmt_note(self):
        """[1:1 | 2:2] 옆의 글과 빛깔. 2:2 가 닫혀 있으면 그 까닭, 2:2 를 보는 동안은 설명, 1:1 은 빈 글 (예전 그대로)."""
        if self.closed2:
            return self.closed2, U.FG_FAINT
        if self.fmt == "double":
            return (DOUBLE_SOLO_NOTE if self._solo() else DOUBLE_NOTE), U.FG_DIM
        return "", U.FG_FAINT

    def _solo(self):
        """2:2 가 한 사람 대 한 사람(시즌 8 서버)인가. 모르거나 시즌 7 서버면 거짓 (네 사람 글)."""
        return bool(getattr(self, "solo2", None))

    def _take_shape(self, d):
        """2:2 자료(순위표 rules · 전적 summary)의 solo 를 받아 둔다. 바뀌면 [1:1 | 2:2] 옆 글을 다시 칠한다."""
        solo = bool((d or {}).get("solo"))
        if solo == self.solo2:
            return
        self.solo2 = solo
        try:
            self.app.rank2_solo = solo
        except Exception:                                   # noqa: BLE001
            pass
        self._paint_fmt()

    def _paint_fmt(self):
        """[1:1 | 2:2] 를 지금 고른 쪽 · 2:2 가 닫혔는지에 맞춰 칠한다. 닫힌 2:2 칸은 흐리게 (눌러도 안 넘어간다)."""
        seg = getattr(self, "fmt_seg", None)
        if seg is None:
            return
        try:
            seg.set(self.fmt)
            if self.closed2 and self.fmt != "double":
                seg._look("double", U.INK, U.FG_FAINT, cursor="")
            text, color = self._fmt_note()
            self.fmt_note.configure(text=text, fg=color)
        except tk.TclError:
            pass

    def _pick_fmt(self, fmt):
        """[1:1 | 2:2] 를 눌렀다. 2:2 가 닫혀 있으면 넘어가지 않고 까닭만 아래 줄에 적는다."""
        fmt = "double" if fmt == "double" else "single"
        if fmt == self.fmt:
            return
        if fmt == "double" and self.closed2:
            self._paint_fmt()                       # (Segmented 가 올림 빛깔을 칠해 두었으면 걷는다)
            return self.say(self.closed2, U.FG_FAINT)
        self.fmt = fmt
        self._remember_fmt()
        self.say("")
        self._paint_fmt()
        self._sync_random_btn()
        self.reload()

    def _remember_fmt(self):
        try:
            self.app.rank_fmt = self.fmt
        except Exception:                                   # noqa: BLE001
            pass

    def _body(self):
        wrap = tk.Frame(self.win, bg=U.BG)
        wrap.pack(fill="both", expand=True, padx=16, pady=(8, 0))
        cv = tk.Canvas(wrap, bg=U.BG, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(wrap, orient="vertical", command=cv.yview)
        self.list = tk.Frame(cv, bg=U.BG)
        self._win_id = cv.create_window((0, 0), window=self.list, anchor="nw")
        # 스크롤 영역은 U.scroll_fitter 가 **몰아서 한 번** 맞춘다. 예전에는
        # <Configure> 마다 update_idletasks 로 밀린 배치를 억지로 끝내고
        # 쟀는데, 그게 또 <Configure> 를 불러 제 발로 되돌아왔다 - 카드를
        # 담을 때마다 앱 전체를 다시 배치했다. 내용이 짧으면 스크롤할 게
        # 없게 하는 규칙은 그대로다.
        self.fit = U.scroll_fitter(cv, self.list, self._win_id)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        U.scrollable(cv, 120)
        self.cv = cv

    def _status(self):
        self.status = U.status_line(self.win, "")
        self.status.pack(fill="x", padx=16, pady=(6, 12))

    def say(self, text, color=U.GOOD):
        U.set_status(self.status, text, color)

    # ---------------- 자료 ----------------
    def reload(self):
        if self.busy:
            return
        # **대전을 재생하는 동안에는 읽지 않는다** (1.12.1). 서버에는 점수가 이미 들어가
        # 있어서, 지금 읽으면 재생이 끝나기도 전에 RP·승패가 바뀌어 보인다. 끝나면 읽는다.
        playing = getattr(self.app, "match_playing", None)
        if playing is not None and playing():
            if not self._reload_later:
                self._reload_later = True
                self.app.after_match(self._reload_after)
            return self.say("대전이 끝나면 새로 불러옵니다", U.FG_FAINT)
        self.busy = True
        mode, fmt = self.mode, self.fmt
        wait = ui_loading.Overlay(self.win, "랭킹을 불러오는 중" if mode == "rank"
                                  else "대전 기록을 불러오는 중")

        def done(r, err):
            self.busy = False
            if (mode, fmt) != (self.mode, self.fmt):
                wait.close()            # 받는 사이에 보는 것(랭킹 · 기록, 1:1 · 2:2)을 바꿨다 - 그쪽을 읽는다
                return self.reload()
            if err:
                wait.close()
                if fmt == "double" and getattr(err, "status", 0) == 404:
                    return self._close2(getattr(err, "message", "") or PVP2_CLOSED)
                return self.say(getattr(err, "message", str(err)), U.DANGER)
            try:
                if fmt == "double":
                    self._take_shape(r.get("summary") if mode == "records" else r.get("rules"))
                if mode == "records":
                    self.records = r.get("records") or []
                    self.rec_summary = r.get("summary") or {}
                else:
                    self.rows = r.get("ranking") or []
                    self.me = r.get("me") or {}
                    self.rules = r.get("rules") or {}
                    self.hall = r.get("hall") or {}
                    self.season = r.get("season", 1)
                    self.placement = r.get("placement", 5)
                self.draw()
            finally:
                # **첫 화면을 그린 뒤에 걷는다.** 맨 앞에서 걷으면 카드를
                # 만드는 동안 아무 표시 없이 창이 멈춘 것처럼 보였다. 첫
                # 묶음은 이미 만들었으니 그것이 그려진 뒤(idle)에 걷는다.
                # 그리다 터져도 걷는다 - 덮개가 새로고침 단추까지 가린다.
                try:
                    self.root.after_idle(wait.close)
                except tk.TclError:
                    wait.close()
        if fmt == "double":
            # 2:2 (시즌 7) - 응답 꼴은 1:1 과 같다. 404 면 닫힌 것 (_close2)
            api = self.app.api
            if mode == "records":
                return run_async(self.root, lambda: api.pvp2_records(RECORD_LIMIT), done)
            return run_async(self.root, lambda: api.pvp2_ranking(), done)
        if mode == "records":
            run_async(self.root, lambda: self.app.api.pvp_records(RECORD_LIMIT), done)
        else:
            run_async(self.root, self.app.api.pvp_ranking, done)
        if self.open2 is not True:
            self._probe2()

    # ---------------- 2:2 가 열렸나 (시즌 7) ----------------
    def _probe2(self):
        """1:1 을 읽을 때 2:2 가 열렸는지도 조용히 본다 (순위 한 줄만 묻는다). 닫혀 있으면 탭을 미리 꺼 두고 까닭을
        적는다 - 누르고 나서야 알면 헛걸음이다. 열린 것을 한 번 봤으면 다시 묻지 않는다. 닫혀 있는 동안은 새로고침마다
        다시 묻는다 (켜 둔 채로 시즌 7 이 열리면 새로고침으로 풀린다). 끊김 같은 다른 오류는 모르는 채로 둔다."""
        fn = getattr(self.app.api, "pvp2_ranking", None)
        if fn is None or self._probing:
            return
        self._probing = True

        def done(_r, err):
            self._probing = False
            if not self._alive():
                return
            if err is None:
                self.open2, self.closed2 = True, None
                self.solo2 = bool(((_r or {}).get("rules") or {}).get("solo"))     # (_paint_fmt 는 아래에서)
                try:
                    self.app.rank2_solo = self.solo2
                except Exception:                           # noqa: BLE001
                    pass
            elif getattr(err, "status", 0) == 404:
                self.open2, self.closed2 = False, getattr(err, "message", "") or PVP2_CLOSED
            else:
                return
            self._paint_fmt()
        run_async(self.root, lambda: fn(1), done)

    def _close2(self, why):
        """2:2 를 읽다가 404 - 시즌 7 전이거나 그 길을 모르는 옛 서버다. 탭을 끄고 까닭을 적고 1:1 로 돌아간다."""
        self.open2, self.closed2 = False, why or PVP2_CLOSED
        self.fmt = "single"
        self._remember_fmt()            # 다음에 열 때도 1:1 부터 (2:2 를 먼저 물었다가 돌아오는 헛걸음이 없게)
        self._paint_fmt()
        self._sync_random_btn()
        self.say(self.closed2, U.FG_FAINT)
        self.reload()

    def _alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def _reload_after(self):
        self._reload_later = False
        try:
            if not self.win.winfo_exists():
                return                          # 그사이 창을 닫았다
        except tk.TclError:
            return
        self.reload()

    # ---------------- 그리기 ----------------
    def draw(self):
        keep = self._scroll_top()
        if self._job is not None:
            self._job.cancel()      # 옛 목록의 남은 카드가 새 목록 뒤에 붙지 않게
            self._job = None
        self._sync_random_btn()
        if self.mode == "records":
            return self._paint_records(self._records_head(), self._shown_records(), keep)
        self._paint_rank(self._rank_head(), keep)

    def _random_text(self):
        """랜덤 배틀 단추의 글. 오늘 20판을 다 썼으면 연습판이라고 (새 서버만 fight.practice 를 싣는다).
        2:2 를 보는 동안은 '2:2 랜덤 배틀' (하루 판수도 2:2 것 - 서버가 따로 센다)."""
        fight = (getattr(self, "me", None) or {}).get("fight") or {}
        if getattr(self, "fmt", "single") == "double":
            return "2:2 연습판 (점수 없음)" if fight.get("practice") else "2:2 랜덤 배틀"
        return "연습판 (점수 없음)" if fight.get("practice") else "랜덤 배틀"

    def _team_text(self):
        """팀 단추의 글: 1:1 은 '랭크 팀' (예전 그대로), 2:2 는 네 마리 팀을 따로 정한다."""
        return "2:2 팀 정하기" if getattr(self, "fmt", "single") == "double" else "랭크 팀"

    def _team_name(self):
        """규칙 · 내 카드 글에 적는 팀 이름."""
        return "2:2 팀" if self.fmt == "double" else "랭크 팀"

    def _sync_random_btn(self):
        """단추 글을 지금 자료(1:1 · 2:2, 연습판)에 맞춘다. 테마 단추(DP 의 CButton)도 같은 configure 를 받는다 -
        폭은 그리면서 다시 잰다."""
        for name, text in (("random_btn", self._random_text()), ("team_btn", self._team_text())):
            btn = getattr(self, name, None)
            if btn is not None:
                try:
                    btn.configure(text=text)
                except tk.TclError:
                    pass

    # ---- 무엇을 보일지 (글은 다 여기서 정한다 - 테마는 그리기만 한다)
    def _rank_head(self):
        """(제목, 머리줄의 작은 글)."""
        me = self.me
        bits = []
        if me.get("ranked"):
            mine = next((x for x in self.rows if x.get("me")), None)
            bits.append("%d위" % mine["rank"] if mine else "순위 밖")
        else:
            left = me.get("placementLeft", self.placement)
            bits.append("배치까지 %d판" % left if left else "곧 오릅니다")
        bits.append("%d전 %d승 %d패" % (me.get("games", 0), me.get("wins", 0),
                                      me.get("losses", 0)))
        # 오늘 랜덤 배틀을 몇 판 더 걸 수 있나 (1.9.0). 옛 서버는 안 실어 준다.
        fight = me.get("fight") or {}
        if fight.get("left") is not None:
            bits.append(today_text(fight))
        if self.rules.get("endsAt"):
            bits.append("%s까지" % _date_kr(self.rules["endsAt"]))
        return ("2:2 랭킹" if self.fmt == "double" else "랭킹") + "  ·  시즌 %d" % self.season, "  ·  ".join(bits)

    def _empty_text(self):
        if self.fmt == "double":
            return "아직 2:2 순위표가 비어 있습니다.\n2:2 랜덤 배틀 %d판을 치르면 이름이 올라갑니다." % self.placement
        return "아직 순위표가 비어 있습니다.\n랜덤 배틀 %d판을 치르면 이름이 올라갑니다." % self.placement

    def _me_data(self):
        """내 티어와 다음 티어까지. 옛 서버(RP 없음)면 None."""
        me = self.me
        if "rp" not in me:
            return None
        lines = []
        if me.get("nextTierKr"):
            lines.append("%s까지 %d RP" % (me["nextTierKr"], me.get("rpToNext", 0)))
        elif me.get("tier") == "master":
            lines.append("마스터볼 RP 5위 안에 들면 사천왕, 1위면 챔피언")
        if me.get("floorRp"):
            lines.append("%d RP 아래로는 안 떨어짐" % me["floorRp"])
        if me.get("firstWinToday") is False:
            fw = (self.rules.get("rp") or {}).get("firstWin")
            if fw:
                lines.append("오늘 첫 승 +%d RP 남음" % fw)
        if self.fmt != "double":
            team = ("랭크 팀 %d마리" % me.get("teamSize", 0) if me.get("teamRegistered")
                    else "랭크 팀 없음 · 바탕화면 파티 %d마리로 싸움" % me.get("teamSize", 0))
            lines.append(team)
        elif "teamRegistered" in me and self._solo():
            # 시즌 8 (한 사람 대 한 사람): 내 여섯 마리 · 앞의 둘이 먼저. 시즌 7 에 정한 네 마리 팀은 못 쓴다 (staleTeam)
            size = int(me.get("teamMax") or self.rules.get("teamSize") or 6)
            lead = int(me.get("lead") or self.rules.get("lead") or 2)
            if me.get("teamRegistered"):
                lines.append("2:2 팀 %d마리 (%s번이 먼저)" % (me.get("teamSize", 0),
                                                         "·".join(str(i + 1) for i in range(lead))))
            elif me.get("staleTeam"):
                lines.append("지난 시즌 2:2 팀(%d마리)은 못 씀 · 지금은 랭크 팀 앞 %d마리로 싸움" % (me["staleTeam"], size))
            else:
                lines.append("2:2 팀 없음 · 랭크 팀 앞 %d마리로 싸움 · '2:2 팀 정하기' 에서 고르세요" % size)
        elif "teamRegistered" in me:
            # 2:2: 서버가 팀 칸을 실었을 때만 (안 실으면 모르는 것을 '없음' 으로 적지 않는다)
            lines.append("2:2 팀 %d마리 (1번이 먼저 · 같은 편과 한 자리씩)" % me.get("teamSize", 0) if me.get("teamRegistered")
                         else "2:2 팀 없음 · '2:2 팀 정하기' 에서 네 마리를 고르세요")
        if me.get("restrictedDropped"):
            lines.append("전설·환상은 %d마리까지라 %d마리는 빠지고 싸움"
                         % (me.get("restrictedMax") or 1, me["restrictedDropped"]))
        if me.get("sameDropped"):
            lines.append("같은 포켓몬은 %d마리까지라 %d마리는 빠지고 싸움"
                         % (me.get("sameSpeciesMax") or 1, me["sameDropped"]))
        return {"tier": me.get("tier"), "tierKr": me.get("tierKr"),
                "rp": "%s RP" % format(int(me.get("rp") or 0), ","),
                "title": me.get("title"), "color": me.get("frameColor"),
                "lines": "  ·  ".join(lines),
                # 랭크전 조건 (시즌 4): 못 채우면 랜덤 배틀을 못 건다 - 누르기 전에 보이게
                "short": self._short_text(me)}

    def _short_text(self, me):
        """랜덤 배틀을 못 거는 까닭 한 줄 (조건 · 도구 겹침). 2:2 는 고칠 곳이 '2:2 팀 정하기' 다."""
        if self.fmt == "double":
            return (rank_short_text(me, self.rules, "2:2 랭크전", "2:2 팀 정하기")
                    or held_short_text(me, "2:2 팀 정하기")
                    # 시즌 8: 시즌 7 에 정한 네 마리 팀은 못 쓴다 - 걸 수는 있지만(랭크 팀 앞 여섯) 다시 정하라고
                    or (STALE2 % (int(me.get("teamMax") or 6), int(me["staleTeam"])) if me.get("staleTeam") else None))
        return rank_short_text(me, self.rules) or held_short_text(me)

    RULES_NOTE = ("점수는 내가 건 랜덤 배틀만 오르내립니다. "
                  "걸려온 판과 친구 배틀은 점수에 들어가지 않습니다.")

    def _rules_data(self):
        """규칙과 이번 시즌 보상. 서버가 보낸 숫자 그대로 적는다. 규칙이 없으면(옛 서버) None."""
        r = self.rules
        if not r:
            return None
        tiers = []
        for t in r.get("tiers") or []:
            need = ("%d" % t["rp"]) if "rp" in t else ("%d명" % t.get("seats", 0))
            tiers.append((t.get("tier"), t.get("tierKr"), need))
        rp = r.get("rp") or {}
        text = []
        double = self.fmt == "double"
        solo = double and self._solo()
        if solo:
            # 2:2 (시즌 8 서버): 한 사람 대 한 사람 - 마릿수는 서버 것
            n = int(r.get("teamSize") or (r.get("rankMin") or {}).get("count") or 6)
            text.append("2:2 랭크: 상대 한 명과 각자 2:2 팀 %d마리로 싸우는 더블배틀 "
                        "(본가 더블 규칙 · 앞의 두 마리가 먼저 나가고, 쓰러지면 뒤에서 기다리던 포켓몬이 나옴) · "
                        "RP · 티어 · 하루 판수 · 순위표 · 전적은 1:1 과 따로 셉니다" % n)
        elif double:
            # 2:2 (시즌 7): 무엇이 다른지를 맨 위에. 아래 줄들은 서버가 보낸 2:2 규칙 값 그대로다
            text.append("2:2 랭크: 같은 편 한 명과 함께, 각자 2:2 팀 네 마리로 한 자리씩 맡아 싸우는 더블배틀 "
                        "(본가 더블 규칙 · 쓰러지면 자기 팀에서만 다음 포켓몬이 나오고, 한 사람이 다 쓰러지면 같은 편 혼자 싸움) · "
                        "RP · 티어 · 하루 판수 · 순위표 · 전적은 1:1 과 따로 셉니다")
        st = rp.get("streak") or {}
        if st.get("win") and st.get("lose"):
            # 시즌 5 (2.0.2 추가 서버, 11/01): 연승 · 연패로 ±3. 서버는 이때 'win' · 'lose' 를 안 싣는다 (season._rp_public)
            text.append("이기면 +%d RP, 연승마다 1씩 더 (+%d 까지) · 지면 -%d RP, 연패마다 1씩 더 (-%d 까지)"
                        % (st["win"][0], st["win"][1], st["lose"][0], st["lose"][1]))
        elif rp.get("win") and rp.get("lose"):
            text.append("이기면 +%d~%d RP, 지면 -%d~%d RP (상대가 셀수록 더 오르고 덜 깎입니다)"
                        % (rp["win"][0], rp["win"][1], rp["lose"][0], rp["lose"][1]))
        if rp.get("firstWin"):
            text.append("하루 첫 승 +%d RP" % rp["firstWin"])
        if rp.get("lossGuard"):
            text.append("%d연패 뒤에는 절반만 깎임" % rp["lossGuard"])
        if r.get("safeRp"):
            text.append("슈퍼볼(%d RP)에 한 번 오르면 그 아래로 안 떨어짐" % r["safeRp"])
        if r.get("levelCap"):
            text.append("%s은 Lv.%d 상한 · %s으로 싸움 · 점수가 비슷한 상대와 붙음"
                        % ("2:2 랜덤 배틀" if double else "랜덤 배틀", r["levelCap"], self._team_name()))
        rm = r.get("rankMin") or {}
        if rm.get("count"):
            text.append("랭크전 참가 조건: Lv.%d 이상 포켓몬 %d마리 (못 채우면 걸 수도, 상대로 뽑히지도 않음)"
                        % (rm.get("level", 50), rm["count"]))
        if r.get("restrictedMax"):
            # 시즌 3 부터 랭크만이 아니라 모든 팀 배틀이다 (server/app/pvp.RESTRICTED_MAX)
            text.append("전설·환상 포켓몬은 한 팀에 %d마리까지 (랭크·친구·관장·레이드)"
                        % r["restrictedMax"])
        if r.get("sameSpeciesMax"):
            # 10/22: 같은 종도 한 마리 (server/app/pvp.SAME_SPECIES_MAX) - 전설 제한과 같은 곳에 건다
            text.append("같은 포켓몬은 한 팀에 %d마리까지 (랭크·친구·관장·레이드·길드전)" % r["sameSpeciesMax"])
        if r.get("sameHeldMax"):
            # 시즌 5: 같은 지닌 도구는 한 팀에 한 마리 (server/app/pvp.SAME_HELD_MAX) - 2.0.2 추가(서버만, 11/01)부터 랭크 팀으로 싸우는
            # 배틀만 (바탕화면 파티로 싸우는 친구 배틀 · 관장 · 악당 · 레이드는 겹쳐도 된다). 시즌 4·옛 서버는 칸이 없다
            text.append("같은 지닌 도구는 한 팀에 %d마리까지 (메가스톤·Z크리스탈 포함, 랭크·실시간·길드 친선전·길드전)"
                        % r["sameHeldMax"])
        pr = r.get("practice") or {}
        if pr.get("after"):
            # 하루 20판 뒤의 랜덤 배틀 (새 서버만 싣는다)
            text.append("하루 %d판 뒤의 랜덤 배틀은 연습판 - 점수 변화 없음, 이기면 %s원"
                        % (pr["after"], format(int(pr.get("win") or 0), ",")))
            if pr.get("cap"):
                # 2.7.6 (게시판 #1380 '연습판에서 이겨도 100원이 안 들어온다'): 하루 상금 한도를 이미 채운 것이었다
                text.append("배틀 상금은 랜덤 배틀(1:1 · 2:2) · 친구 배틀 · 연습판을 합쳐 하루 %s원까지"
                            % format(int(pr["cap"]), ","))
        text.append("RP 는 버튼을 누른 사람만 바뀝니다 (상대로 불려 간 판은 점수에 안 들어감)" if solo
                    else "RP 는 버튼을 누른 사람만 바뀝니다 (같은 편이나 상대로 불려 간 판은 점수에 안 들어감)" if double
                    else "내가 건 랜덤 배틀만 점수에 들어갑니다")
        if double and not r.get("rewards"):
            text.append("2:2 랭크는 이번 시즌 끝 보상이 없습니다 - 순위와 티어가 남습니다")
        rewards = []
        for rw in r.get("rewards") or []:
            bits = [rw["egg"]] if rw.get("egg") else []
            if rw.get("title"):
                bits.append("칭호 '%s'" % rw["title"])
            if rw.get("frame"):
                bits.append(rw["frame"])
            if rw.get("shiny"):
                bits.append("이로치사탕 %d개" % rw["shiny"])
            # 도구와 도구가 아닌 보상 (시즌 4 부터: 기술머신 뽑기권 · 관장 등록)
            for it in rw.get("items") or []:
                n = int(it.get("count") or 1)
                bits.append(it.get("kr", "?") if n == 1 else "%s %d개" % (it.get("kr", "?"), n))
            bits.extend(rw.get("perks") or [])
            rewards.append((rw.get("tier"), rw.get("tierKr"), " · ".join(bits), rw.get("frameColor")))
        return {"tiers": tiers, "text": "\n".join(text), "rewards": rewards,
                "rewards_title": ("2:2 시즌 보상 (시즌이 끝날 때의 자리)" if double else
                                  "시즌 보상 (도달한 최고 티어 · 사천왕과 챔피언은 끝날 때 자리)")}

    def _hall_data(self):
        """지난 시즌 명예의 전당: (제목, [(등수, 이름, 칭호, 점수 글)]). 없으면 None."""
        rows = (self.hall or {}).get("rows") or []
        if not rows:
            return None
        out = []
        for r in rows:
            if r.get("tierKr"):
                # 시즌 2 부터: 끝날 때의 티어(챔피언·사천왕은 자리)와 RP
                score = "%s · %d RP · %d승 %d패" % (
                    r["tierKr"], r.get("rp") or 0, r.get("wins", 0), r.get("losses", 0))
            else:
                score = "%d점 · %d승 %d패" % (
                    r.get("rating", 0), r.get("wins", 0), r.get("losses", 0))
            out.append((r.get("rank", 0), r.get("name", "?"), r.get("title"), score))
        return "시즌 %d 명예의 전당" % self.hall.get("season", 0), out

    def _row_data(self, r):
        """순위표의 한 줄."""
        streak = r.get("streak", 0)
        bits = ["%d전 %d승 %d패" % (r.get("games", 0), r.get("wins", 0),
                                  r.get("losses", 0))]
        if r.get("draws"):
            bits.append("%d무" % r["draws"])
        if streak >= 2:
            bits.append("%d연승" % streak)
        elif streak <= -2:
            bits.append("%d연패" % abs(streak))
        # 옛 서버는 rp 가 없다. 그때는 점수를 그대로.
        score = "%s RP" % format(int(r.get("rp") or 0), ",") if "rp" in r else "%d" % r.get("rating", 0)
        # flag: 길드 깃발 (2.5.0) - 그 사람이 '길드 깃발' 을 가졌고 지금 든 길드에 깃발이 있을 때만 서버가 싣는다
        return {"mine": bool(r.get("me")), "rank": r.get("rank", 0), "tier": r.get("tier"),
                "tierKr": r.get("tierKr"), "name": r.get("name", "?"), "color": r.get("frameColor"),
                "title": r.get("title"), "bits": "  ·  ".join(bits), "score": score, "flag": r.get("flag")}

    def _records_head(self):
        s = self.rec_summary
        double = self.fmt == "double"
        bits = ["%s %d전 %d승 %d패" % ("2:2 랜덤 배틀" if double else "랜덤 배틀",
                                     s.get("games", 0), s.get("wins", 0), s.get("losses", 0))]
        if s.get("draws"):
            bits[0] += " %d무" % s["draws"]
        fw, fl = s.get("friendWins", 0), s.get("friendLosses", 0)
        if fw or fl:
            bits.append("친구 배틀 %d승 %d패" % (fw, fl))
        bits.append("최근 %d판" % RECORD_LIMIT)
        return "2:2 대전 기록" if double else "대전 기록", "  ·  ".join(bits)

    def _rec_empty(self):
        """대전 기록이 비었을 때의 글 (지금 거름에 맞춰)."""
        table = (REC_EMPTY2_SOLO if self._solo() else REC_EMPTY2) if self.fmt == "double" else REC_EMPTY
        return table.get(self.rec_filter, table["all"])

    REC_NOTE = ("공격한 판은 내가 건 대전, 공격받은 판은 나를 상대로 걸려온 대전입니다. "
                "점수와 상금은 내가 건 랜덤 배틀에만 붙습니다.")

    def _rec_note(self):
        """대전 기록 위의 설명 (2:2 는 내가 건 판 · 불려 간 판). 테마도 이것을 그린다."""
        if self.fmt == "double":
            return REC_NOTE2_SOLO if self._solo() else REC_NOTE2
        return self.REC_NOTE

    def _rec_filters(self):
        """대전 기록의 거름 [(열쇠, 글)] - 열쇠는 1:1 · 2:2 가 같다 (started 로 거른다), 글만 2:2 것."""
        return REC_FILTERS2 if self.fmt == "double" else REC_FILTERS

    def _record_data(self, r):
        """대전 기록의 한 줄. watch = 다시 볼 수 있으면 대전 번호.

        2:2 (2.6.0): foe 는 상대 둘 'B1 · B2', partner 는 같은 편 - '같은 편 P · 상대 B1 · B2' 로 적는다. started 가
        거짓인 줄은 같은 편이나 상대로 불려 간 판이다 (RP 는 버튼을 누른 사람만 바뀐다). chip = 줄 앞의 작은 표 글."""
        attack = r.get("started", True)
        double = r.get("kind") == "double"
        bits = [KIND.get(r.get("kind"), r.get("kind") or ""), when_text(r.get("at")),
                "%d턴" % (r.get("turns") or 0),
                "남은 %d : %d" % (r.get("myLeft") or 0, r.get("foeLeft") or 0)]
        if r.get("rpDelta"):
            bits.append("RP %+d" % r["rpDelta"])
        if r.get("reward"):
            bits.append("%s원" % format(r["reward"], ","))
        if r.get("practice"):
            bits.append("연습판 · 점수 변화 없음")      # 하루 20판 뒤의 랜덤 배틀 (걸려온 쪽에도 같이 적힌다)
        elif not attack:
            bits.append(PULLED2 if double else "점수·승패에 안 들어감")
        # 다시 보기: 로그가 남아 있는 판만 (옛 서버는 canReplay 가 없다 - 그때는 띄운다)
        watch = r.get("matchId") if (r.get("matchId") and r.get("canReplay", True)) else None
        foe = r.get("foe") or "?"
        if r.get("partner"):
            foe = "같은 편 %s · 상대 %s" % (r["partner"], foe)
        chip = (REC_CHIP2 if double else ("공격", "방어"))[0 if attack else 1]
        return {"attack": attack, "result": r.get("result"), "foe": foe, "chip": chip,
                "lead": self._lead_text(r), "bits": "  ·  ".join(b for b in bits if b), "watch": watch}

    # ---- 그리기 (테마마다 그리는 곳)
    def _paint_rank(self, head, keep):
        for w in self.list.winfo_children():
            w.destroy()
        # 카드는 위에서부터 나눠 만든다. 맨 위로 올려 둬야 먼저 만든 묶음이
        # 곧 보이는 화면이다 - 아래를 보던 채로 두면 아직 안 만든 자리가
        # 빈 채로 먼저 보인다. 다 만들면 보던 자리로 돌려놓는다 (_back_to).
        self.cv.yview_moveto(0)
        self.title.configure(text=head[0])
        self.sub.configure(text=head[1])

        self._me_card()
        self._rules_card()

        if not self.rows:
            tk.Label(self.list, text=self._empty_text(),
                     bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S,
                     justify="center").pack(pady=36)
            self._hall()
            return self.fit.schedule()

        def finished():
            self._hall()
            self.fit.schedule()
            self._back_to(keep)

        self._job = U.Chunked(self.win, self.rows, self._card,
                              first=FIRST_ROWS, size=CHUNK_ROWS,
                              on_done=finished)
        self.fit.schedule()

    def _me_card(self):
        """내 티어와 다음 티어까지. 표 맨 위에 둔다 - 제일 먼저 궁금한 것이다."""
        d = self._me_data()
        if d is None:
            return          # 옛 서버. RP 가 없으면 그리지 않는다
        box = tk.Frame(self.list, bg=U.BG2, highlightthickness=2,
                       highlightbackground=d["color"] or U.LINE2)
        box.pack(fill="x", pady=(0, 8))
        inner = tk.Frame(box, bg=U.BG2)
        inner.pack(fill="x", padx=14, pady=10)
        top = tk.Frame(inner, bg=U.BG2)
        top.pack(fill="x")
        chip = S.tier_chip(top, d["tier"], d["tierKr"], big=True)
        if chip:
            chip.pack(side="left")
        tk.Label(top, text=d["rp"],
                 bg=U.BG2, fg=U.FG, font=(U.FAMILY_BLACK, U.pt(14))).pack(
            side="left", padx=(10, 0))
        if d["title"]:
            tk.Label(top, text=d["title"], bg=U.BG2,
                     fg=d["color"] or U.ACCENT_TEXT,
                     font=U.FONT_S).pack(side="right")
        tk.Label(inner, text=d["lines"], bg=U.BG2, fg=U.FG_DIM,
                 font=U.FONT_XS, anchor="w", justify="left",
                 wraplength=W - 90).pack(fill="x", pady=(6, 0))
        if d["short"]:
            tk.Label(inner, text=d["short"], bg=U.BG2, fg=U.DANGER, font=U.FONT_XS, anchor="w",
                     justify="left", wraplength=W - 90).pack(fill="x", pady=(4, 0))

    def _rules_card(self):
        """규칙과 이번 시즌 보상."""
        d = self._rules_data()
        if d is None:
            note = tk.Label(
                self.list,
                text=self.RULES_NOTE,
                bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                justify="left", wraplength=W - 80)
            note.pack(fill="x", pady=(0, 8))
            return
        box = tk.Frame(self.list, bg=CARD_BG, highlightthickness=1,
                       highlightbackground=U.LINE)
        box.pack(fill="x", pady=(0, 10))
        inner = tk.Frame(box, bg=CARD_BG)
        inner.pack(fill="x", padx=14, pady=10)

        row = tk.Frame(inner, bg=CARD_BG)
        row.pack(fill="x")
        for tier, tier_kr, need in d["tiers"]:
            chip = S.tier_chip(row, tier, tier_kr)
            if not chip:
                continue
            chip.pack(side="left", padx=(0, 4))
            tk.Label(row, text=need, bg=CARD_BG, fg=U.FG_FAINT,
                     font=U.FONT_XS).pack(side="left", padx=(0, 10))

        tk.Label(inner, text=d["text"], bg=CARD_BG, fg=U.FG_DIM,
                 font=U.FONT_XS, anchor="w", justify="left",
                 wraplength=W - 90).pack(fill="x", pady=(8, 0))

        if d["rewards"]:
            tk.Label(inner, text=d["rewards_title"],
                     bg=CARD_BG, fg=U.FG, font=U.FONT_B, anchor="w").pack(
                fill="x", pady=(10, 2))
            grid = tk.Frame(inner, bg=CARD_BG)
            grid.pack(fill="x")
            for i, (tier, tier_kr, text, color) in enumerate(d["rewards"]):
                chip = S.tier_chip(grid, tier, tier_kr)
                if chip:
                    chip.grid(row=i, column=0, sticky="w", pady=1)
                # 챔피언 줄은 길어서 한 줄에 다 안 들어간다 - 글씨를 줄이지 않고 줄을 바꾼다.
                # 폭은 카드 안쪽에서 티어 칸(가장 긴 '마스터볼')만큼 뺀 것.
                tk.Label(grid, text=text, bg=CARD_BG,
                         fg=color or U.FG_DIM,
                         font=U.FONT_XS, anchor="w", justify="left",
                         wraplength=W - 90 - U.h(110)).grid(
                    row=i, column=1, sticky="w", padx=(8, 0))

    def _hall(self):
        """지난 시즌 명예의 전당."""
        d = self._hall_data()
        if d is None:
            return
        title, rows = d
        tk.Label(self.list, text=title,
                 bg=U.BG, fg=U.FG, font=U.FONT_H, anchor="w").pack(
            fill="x", pady=(14, 4))
        box = tk.Frame(self.list, bg=CARD_BG, highlightthickness=1,
                       highlightbackground=U.LINE)
        box.pack(fill="x", pady=(0, 10))
        for rank, name, title_, score in rows:
            line = tk.Frame(box, bg=CARD_BG)
            line.pack(fill="x", padx=12, pady=3)
            tk.Label(line, text="%d" % rank, bg=CARD_BG,
                     fg=MEDAL.get(rank, U.FG_DIM), width=3, anchor="e",
                     font=U.FONT_B).pack(side="left")
            tk.Label(line, text=name, bg=CARD_BG, fg=U.FG,
                     font=U.FONT_B).pack(side="left", padx=(10, 0))
            if title_:
                tk.Label(line, text=title_, bg=CARD_BG, fg=U.ACCENT_TEXT,
                         font=U.FONT_XS).pack(side="left", padx=(8, 0))
            tk.Label(line, text=score, bg=CARD_BG, fg=U.FG_FAINT,
                     font=U.FONT_XS).pack(side="right")

    def _scroll_top(self):
        try:
            return self.cv.yview()[0]
        except tk.TclError:
            return 0.0

    def _back_to(self, top):
        """다 그린 뒤 보던 자리로 돌아간다.

        새로고침을 눌러도 1.2.2 까지는 보던 순위에 그대로 있었다. 나눠
        그리려고 맨 위로 올린 채로 두면 누를 때마다 맨 위로 튄다. 처음 열
        때는 top 이 0 이라 아무것도 안 한다.
        """
        if top <= 0:
            return
        try:
            self.fit.fit_now()
            self.cv.yview_moveto(top)
        except tk.TclError:
            pass

    def _card(self, r):
        d = self._row_data(r)
        mine = d["mine"]
        rank = d["rank"]
        # 내 줄은 금색 테두리로 찾기 쉽게. 목록이 길어지면 자기 줄을
        # 눈으로 뒤지게 된다. 명패를 단 사람은 그 색 테두리.
        edge = U.ACCENT if mine else (d["color"] or U.LINE)
        box = tk.Frame(self.list, bg=U.BG2 if mine else CARD_BG,
                       highlightthickness=2, highlightbackground=edge)
        box.pack(fill="x", pady=(0, 7))
        inner = tk.Frame(box, bg=box["bg"])
        inner.pack(fill="x", padx=13, pady=10)

        tk.Label(inner, text="%d" % rank, bg=box["bg"],
                 fg=MEDAL.get(rank, U.FG_DIM),
                 font=(U.FAMILY_BLACK, U.pt(13)), width=3,
                 anchor="e").pack(side="left")

        left = tk.Frame(inner, bg=box["bg"])
        left.pack(side="left", fill="x", expand=True, padx=(12, 0))
        top = tk.Frame(left, bg=box["bg"])
        top.pack(fill="x")
        chip = S.tier_chip(top, d["tier"], d["tierKr"])
        if chip:
            chip.pack(side="left", padx=(0, 8))
        # 길드 깃발 (2.5.0): 이름 바로 앞에 1배(24px). 없으면 자리를 비우지 않고 이름만 - 줄은 깃발만큼 높아질 수 있다
        flag = flag_art.label(top, d.get("flag"), bg=box["bg"])
        if flag is not None:
            flag.pack(side="left", padx=(0, 6))
        tk.Label(top, text=d["name"], bg=box["bg"],
                 fg=d["color"] or (U.ACCENT if mine else U.FG),
                 font=U.FONT_B).pack(side="left")
        if mine:
            tk.Label(top, text="나", bg=U.ACCENT, fg="#14141a",
                     font=U.FONT_XS, padx=5).pack(side="left", padx=(8, 0))
        if d["title"]:
            tk.Label(top, text=d["title"], bg=box["bg"],
                     fg=d["color"] or U.ACCENT_TEXT,
                     font=U.FONT_XS).pack(side="left", padx=(8, 0))

        tk.Label(left, text=d["bits"], bg=box["bg"], fg=U.FG_FAINT,
                 font=U.FONT_XS).pack(anchor="w", pady=(4, 0))

        tk.Label(inner, text=d["score"], bg=box["bg"], fg=U.FG,
                 font=U.FONT_NUM).pack(side="right")

    # ---------------- 대전 기록 (1.12.1) ----------------
    def _toggle_mode(self):
        self.mode = "records" if self.mode == "rank" else "rank"
        self.mode_btn.configure(text="랭킹" if self.mode == "records" else "대전 기록")
        self.reload()

    def _pick_filter(self, key):
        self.rec_filter = key
        self.draw()

    def _shown_records(self):
        if self.rec_filter == "attack":
            return [r for r in self.records if r.get("started", True)]
        if self.rec_filter == "defend":
            return [r for r in self.records if not r.get("started", True)]
        return list(self.records)

    def _paint_records(self, head, rows, keep):
        for w in self.list.winfo_children():
            w.destroy()
        self.cv.yview_moveto(0)
        self.title.configure(text=head[0])
        self.sub.configure(text=head[1])

        bar = tk.Frame(self.list, bg=U.BG)
        bar.pack(fill="x", pady=(0, 8))
        self.rec_seg = U.Segmented(bar, self._rec_filters(), self.rec_filter, self._pick_filter)
        self.rec_seg.pack(side="left")
        tk.Label(self.list, text=self._rec_note(),
                 bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w", justify="left",
                 wraplength=W - 80).pack(fill="x", pady=(0, 8))

        if not rows:
            tk.Label(self.list, text=self._rec_empty(),
                     bg=U.BG, fg=U.FG_FAINT, font=U.FONT_S, justify="center").pack(pady=36)
            return self.fit.schedule()

        def finished():
            self.fit.schedule()
            self._back_to(keep)
        self._job = U.Chunked(self.win, rows, self._record_card,
                              first=FIRST_ROWS, size=CHUNK_ROWS, on_done=finished)
        self.fit.schedule()

    def _lead_text(self, r):
        """'피카츄 vs 꼬부기' - 양쪽 선두. 도감이 없거나 모르는 종이면 빈 글."""
        dex = getattr(self.app, "dex", None)

        def kr(sp):
            if isinstance(sp, (list, tuple)):
                # 2:2 는 선두가 둘일 수 있다 - '피카츄·이브이' (모르는 종은 빼고)
                return "·".join(x for x in (kr(s) for s in sp[:DOUBLE_FIELD]) if x)
            got = dex.get(sp) if (dex and sp) else None
            return (got or {}).get("kr") or ""
        a, b = kr(r.get("lead")), kr(r.get("foeLead"))
        return "%s vs %s" % (a, b) if a and b else ""

    def _record_card(self, r):
        d = self._record_data(r)
        attack = d["attack"]
        box = tk.Frame(self.list, bg=CARD_BG, highlightthickness=2,
                       highlightbackground=U.LINE)
        box.pack(fill="x", pady=(0, 7))
        inner = tk.Frame(box, bg=CARD_BG)
        inner.pack(fill="x", padx=13, pady=10)

        left = tk.Frame(inner, bg=CARD_BG)
        left.pack(side="left", fill="x", expand=True)
        top = tk.Frame(left, bg=CARD_BG)
        top.pack(fill="x")
        mark, color = RESULT.get(d["result"], ("?", U.FG_DIM))
        tk.Label(top, text=mark, bg=color, fg="#14141a",
                 font=(U.FAMILY_BLACK, U.pt(11)), width=3).pack(side="left")
        U.chip(top, d.get("chip") or ("공격" if attack else "방어"), U.ACCENT if attack else U.INFO,
               font=U.FONT_XS, padx=6).pack(side="left", padx=(8, 0))
        tk.Label(top, text=d["foe"], bg=CARD_BG, fg=U.FG,
                 font=U.FONT_B).pack(side="left", padx=(9, 0))
        if d["lead"]:
            tk.Label(top, text=d["lead"], bg=CARD_BG, fg=U.FG_DIM,
                     font=U.FONT_XS).pack(side="left", padx=(10, 0))

        tk.Label(left, text=d["bits"], bg=CARD_BG,
                 fg=U.FG_FAINT, font=U.FONT_XS, anchor="w", justify="left",
                 wraplength=W - 260).pack(anchor="w", fill="x", pady=(4, 0))

        if d["watch"]:
            U.ghost_button(inner, "다시 보기", lambda m=d["watch"]: self._watch(m),
                           height=30).pack(side="right")

    def _watch(self, mid):
        playing = getattr(self.app, "match_playing", None)
        if playing is not None and playing():
            return self.say("보고 있는 대전이 끝난 뒤에 봐 주세요.", U.DANGER)
        self.app.watch_match(mid)

    # ---------------- 동작 ----------------
    def _random(self):
        self.say("상대를 찾는 중...", U.FG_FAINT)
        if self.fmt == "double":
            # 2:2 (시즌 7): 같은 길로 걸고 같은 재생으로 간다 (app.pvp2_random -> watch_match 가 kind 로 2:2 투기장)
            return self.app.pvp2_random(on_done=self._battle_done, on_found=self._found)
        self.app.pvp_random(on_done=self._battle_done, on_found=self._found)

    def _found(self, r):
        """상대를 찾았다 - 이제 바탕화면에서 재생한다. 점수는 재생이 끝나야 바뀐다 (1.12.1)."""
        try:
            self.say("연습판 대전 중... 점수는 그대로입니다" if (r or {}).get("practice")
                     else "대전 중... 끝나면 점수가 반영됩니다", U.FG_FAINT)
        except Exception:                                   # noqa: BLE001
            pass                                            # 그사이 창을 닫았다

    def _battle_done(self, r, why):
        """대전이 끝났다 (막혔거나, 성사돼서 재생까지 끝났다). '찾는 중' 글을 걷는다."""
        try:
            if why:
                self.say(why, U.DANGER)
            else:
                self.say("")
                self.reload()
        except Exception:                                   # noqa: BLE001
            pass                                            # 그사이 창을 닫았다

    def _team(self):
        """랭크 팀 (1:1) · 2:2 팀 창을 연다. 팀 창은 앱에 하나만 (게시판 #1094, S.open_team): 같은 팀 창이 떠 있으면 그것을
        앞으로, 다른 쪽(1:1 ↔ 2:2) 창이 떠 있으면 닫고 연다. 불러오는 동안 팀 단추를 꺼 둔다 (연달아 눌러도 안 쌓이게)."""
        if self.fmt == "double":
            return S.open_team(self.app, ("rank", "double"), self._team2, button=getattr(self, "team_btn", None))
        return S.open_team(self.app, ("rank", "single"), lambda: S.TeamWindow(self.app, on_saved=self.reload),
                           button=getattr(self, "team_btn", None))

    def _team2(self):
        """2:2 팀 (네 마리, 1번이 먼저 - 같은 편 한 명과 한 자리씩) - 랭크 팀 창을 그대로 쓴다 (독도 팀 · 길드전 팀과 같은 길, TeamWindow spec).
        고르기 규칙(같은 종 · 같은 도구 · 전설 한 마리 · 레벨 상한)은 서버가 팀과 같이 보낸 값 그대로다.
        시즌 8 서버는 여섯 마리 · 1·2번이 먼저 (팀의 size · lead) - 아래 DOUBLE_TEAM · DOUBLE_LEAD 는 그 칸이 없을 때만."""
        api = self.app.api
        return S.TeamWindow(self.app, on_saved=self.reload, spec={
            "title": "2:2 랭크 팀", "size": DOUBLE_TEAM, "lead": DOUBLE_LEAD, "unset": "아직 안 정함",
            "load": lambda: (api.pvp2_team(), api.pokemon()), "save": api.pvp2_set_team,
            "saved": "2:2 팀을 등록했습니다.", "note": team2_note, "stale": team2_stale})

    # ---------------- 끝 ----------------
    def focus(self):
        if U.is_embedded(self.win):
            return
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
        except Exception:                                   # noqa: BLE001
            pass

    def close(self):
        if self._job is not None:
            self._job.cancel()          # 남은 카드를 닫힌 창에 만들지 않게
            self._job = None
        try:
            self.win.destroy()
        except Exception:                                   # noqa: BLE001
            pass
        if getattr(self.app, "rank_window", None) is self:
            self.app.rank_window = None
