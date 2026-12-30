# -*- coding: utf-8 -*-
"""2:2 랭크 화면 (시즌 7) - 랭킹 창의 [1:1 | 2:2] · 2:2 순위표 · 2:2 대전 기록 · 2:2 랜덤 배틀 · 네 마리 팀 창. 진짜 Tk 로 본다.

    python client/test_rank_double_ui.py

서버 대신 진짜 Api 의 _call 만 바꿔 끼운 가짜(길마다 정한 답)를 쓴다 - pvp2 메서드 · 옛 서버 404 를 바꿔 올리는 것까지
실제 코드로 지난다. 랜덤 배틀은 앱의 진짜 pvp2_random · _pvp · show_pvp_result 를 빌려 쓴다 (watch_match 만 가짜).
보는 것:
  · Api: pvp2 길 · 본문, 404 (서버 글은 그대로 / 옛 서버의 본문 없는 404 는 '시즌 7 부터' 로)
  · [1:1 | 2:2] 를 누르면 2:2 순위표 · 기록이 pvp2 자료로 바뀌고, 단추 글이 '2:2 랜덤 배틀' · '2:2 팀 정하기'
  · 2:2 랜덤 배틀은 pvp2_random 을 한 번 부르고 그 판을 watch_match 로 (1:1 남은 판 수는 안 줄인다)
  · 네 마리 팀 창: 4 가 아니면 저장 안 함, 넷이면 pvp2_set_team 으로, 1번이 먼저 · 같은 편과 한 자리씩이라고 적는다
  · 편마다 두 사람 (2.6.0): 설명 글 (같은 편 한 명과 한 자리씩 · RP 는 버튼을 누른 사람만), 기록 줄의 '같은 편 P · 상대
    B1 · B2', 불려 간 판 (started=false) 의 표 · 거름 글 · 'RP 변화 없음' - 1:1 기록은 그대로
  · 404 (시즌 7 전 · 옛 서버): 2:2 탭이 꺼지고 옆에 까닭, 눌러도 안 넘어간다. 기억한 2:2 로 열어도 1:1 로 돌아온다
  · 1:1 은 2:2 를 다녀와도 처음과 똑같다 (글 · 단추 · 자료), 1:1 랭크 팀 창은 여섯 자리 그대로
  · 눌린 위젯 없음 (test_learn_dialog.squeezed)
  · 팀 창은 하나만 (게시판 #1094): 또 눌러도 그 창 · 1:1 ↔ 2:2 를 바꿔 열면 앞의 창은 닫힌다 · 불러오는 동안 팀 단추가 꺼진다 ·
    포켓몬 800마리여도 팀 창의 위젯은 화면에 걸친 줄만큼
  · 시즌 8 서버 (solo · teamSize 6 · lead 2): 한 사람 대 한 사람 글 (옆 글 · 규칙 · 내 카드 · 기록 설명 · 빈 글), 시즌 7 의 네 마리
    팀(staleTeam)이면 '6마리로 다시 정해 주세요', 팀 창은 여섯 자리 · 1·2번이 먼저 (서버 size · lead) · 여섯이어야 저장.
    solo 가 없는 서버(시즌 7)면 위의 네 사람 글 그대로
기본 화면을 본 뒤 같은 검사를 DP 테마로 한 번 더 돈다 (자식 프로세스 - 금·은 등 물려받는 테마는 DP 랭킹을 그대로 쓴다).
"""
import os
import subprocess
import sys
import tempfile
import threading
import time

os.environ["POKET_HOME"] = tempfile.mkdtemp(prefix="poket-test-rank2-")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                                        # noqa: E402

from poketdesktop import api as API                         # noqa: E402
from poketdesktop import app as APP                         # noqa: E402
from poketdesktop import platform_os as PLAT                # noqa: E402
from poketdesktop import skins, ui_rank, ui_season          # noqa: E402
from poketdesktop import tray as TRAY                       # noqa: E402
from poketdesktop import ui_common as U                     # noqa: E402
from test_learn_dialog import squeezed                      # noqa: E402

OK = FAIL = 0
ERRORS = []


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


TIERS = [{"tier": "monster", "tierKr": "몬스터볼", "rp": 0}, {"tier": "super", "tierKr": "슈퍼볼", "rp": 300},
         {"tier": "master", "tierKr": "마스터볼", "rp": 1200}]
RULES1 = {"season": 7, "endsAt": "2026-12-31", "levelCap": 50, "tiers": TIERS,
          "rp": {"streak": {"win": [20, 23], "lose": [15, 18]}},
          "rankMin": {"count": 6, "level": 50}, "restrictedMax": 1, "sameSpeciesMax": 1, "sameHeldMax": 1,
          "practice": {"after": 20, "win": 100},
          "rewards": [{"tier": "master", "tierKr": "마스터볼", "title": "시즌 7 마스터볼", "shiny": 1}]}
RULES2 = dict(RULES1, rankMin={"count": 4, "level": 50}, rewards=[])

ONE = {"ranking": [{"rank": 1, "name": "한판왕", "rp": 1400, "tier": "master", "tierKr": "마스터볼",
                    "games": 30, "wins": 25, "losses": 5, "streak": 4},
                   {"rank": 2, "name": "나", "me": True, "rp": 420, "tier": "super", "tierKr": "슈퍼볼",
                    "games": 12, "wins": 7, "losses": 5}],
       "me": {"rp": 420, "tier": "super", "tierKr": "슈퍼볼", "ranked": True, "games": 12, "wins": 7, "losses": 5,
              "teamRegistered": True, "teamSize": 6, "fight": {"left": 9, "dailyBattles": 20, "practice": False}},
       "season": 7, "placement": 5, "rules": RULES1, "hall": {}}
TWO = {"ranking": [{"rank": 1, "name": "둘둘왕", "rp": 600, "tier": "super", "tierKr": "슈퍼볼",
                    "games": 8, "wins": 8, "losses": 0, "streak": 8},
                   {"rank": 2, "name": "더블고수", "rp": 330, "tier": "super", "tierKr": "슈퍼볼",
                    "games": 6, "wins": 4, "losses": 2},
                   {"rank": 3, "name": "나", "me": True, "rp": 150, "tier": "monster", "tierKr": "몬스터볼",
                    "games": 5, "wins": 2, "losses": 3}],
       "me": {"rp": 150, "tier": "monster", "tierKr": "몬스터볼", "ranked": True, "games": 5, "wins": 2, "losses": 3,
              "teamRegistered": True, "teamSize": 4, "fight": {"left": 15, "dailyBattles": 20, "practice": False}},
       "season": 7, "placement": 5, "rules": RULES2, "hall": {}}
# 시즌 8 서버 (한 사람 대 한 사람 - 2:2 자료에 solo · teamSize 6 · lead 2, 시즌 7 의 네 마리 팀은 staleTeam)
RULES2_SOLO = dict(RULES1, season=8, rankMin={"count": 6, "level": 50}, rewards=[], teamSize=6, solo=True, lead=2)
TWO_SOLO = dict(TWO, season=8, rules=RULES2_SOLO,
                me=dict(TWO["me"], teamRegistered=False, teamSize=6, teamMax=6, staleTeam=4, solo=True, lead=2))
REC2_SOLO = {"summary": dict(TWO["me"], solo=True, teamMax=6),
             "records": [{"id": 21, "foe": "솔로상대", "partner": None, "kind": "double", "result": "win",
                          "started": True, "rpDelta": 18, "turns": 11, "myLeft": 3, "foeLeft": 0, "matchId": 90,
                          "canReplay": True, "at": "2026-12-15T02:00:00+00:00", "lead": "PIKACHU", "foeLead": "MEW"},
                         {"id": 22, "foe": "걸어온솔로", "partner": None, "kind": "double", "result": "lose",
                          "started": False, "turns": 8, "myLeft": 0, "foeLeft": 2, "matchId": 91,
                          "canReplay": True, "at": "2026-12-15T01:00:00+00:00"}]}
REC1 = {"summary": {"games": 12, "wins": 7, "losses": 5},
        "records": [{"id": 1, "foe": "한판상대", "kind": "random", "result": "win", "started": True, "rpDelta": 20,
                     "reward": 500, "turns": 10, "myLeft": 2, "foeLeft": 0, "matchId": 5, "canReplay": True,
                     "at": "2026-12-01T01:00:00+00:00", "lead": "PIKACHU", "foeLead": "SQUIRTLE"}]}
REC2 = {"summary": {"games": 5, "wins": 2, "losses": 3},
        "records": [{"id": 11, "foe": "더블상대", "kind": "double", "result": "win", "started": True, "rpDelta": 21,
                     "reward": 500, "turns": 9, "myLeft": 2, "foeLeft": 0, "matchId": 77, "canReplay": True,
                     "at": "2026-12-01T02:00:00+00:00", "lead": ["PIKACHU", "EEVEE"], "foeLead": ["SQUIRTLE", "MEW"]},
                    {"id": 12, "foe": "걸어온더블", "kind": "double", "result": "lose", "started": False,
                     "turns": 7, "myLeft": 0, "foeLeft": 1, "matchId": 78, "canReplay": False,
                     "at": "2026-12-01T01:30:00+00:00"},
                    # 편마다 두 사람 (2.6.0): partner 가 같은 편, foe 는 상대 둘. started=false = 불려 간 판
                    {"id": 13, "foe": "비일 · 비이", "partner": "같이할래", "kind": "double", "result": "win",
                     "started": True, "rpDelta": 19, "turns": 12, "myLeft": 3, "foeLeft": 0, "matchId": 79,
                     "canReplay": True, "at": "2026-12-01T03:00:00+00:00", "lead": ["PIKACHU", "EEVEE"],
                     "foeLead": ["SQUIRTLE", "MEW"]},
                    {"id": 14, "foe": "에이 · 피", "partner": "비이", "kind": "double", "result": "lose",
                     "started": False, "turns": 9, "myLeft": 0, "foeLeft": 2, "matchId": 80, "canReplay": True,
                     "at": "2026-12-01T03:30:00+00:00"}]}


def mon(pid, name, sp, level, num=None, slot=None):
    return {"id": pid, "level": level, "shiny": False, "onDesktop": slot is not None, "slot": slot,
            "species": sp, "num": num, "info": {"name": name, "species": name}}


MONS = [mon(1, "피카츄", "PIKACHU", 60, 25, 0), mon(2, "이브이", "EEVEE", 55, 133, 1),
        mon(3, "리자몽", "CHARIZARD", 52, 6, 2), mon(4, "잉어킹", "MAGIKARP", 50, 129),
        mon(5, "뮤", "MEW", 70, 151), mon(6, "꼬부기", "SQUIRTLE", 30, 7)]
TEAM_BASE = {"levelCap": 50, "maxParty": 6, "restrictedMax": 1, "restrictedNums": [151], "sameSpeciesMax": 1,
             "rankMin": {"count": 6, "level": 50}}


class FakeApi(API.Api):
    """진짜 Api - 서버로 가는 _call 만 길마다 정한 답으로 바꾼다 (pvp2 메서드 · 404 바꿔 올리기는 진짜 코드가 돈다)."""

    def __init__(self):
        API.Api.__init__(self, "http://127.0.0.1:1")
        self.state = "open"         # open | closed (시즌 7 전 - 서버 글) | old (그 길이 없는 옛 서버 - 본문 없는 404)
        self.solo = False           # 시즌 8 서버 (한 사람 대 한 사람 - solo_checks)
        self.calls = []
        self.sent2 = []
        self.team2 = dict(TEAM_BASE, registered=False, ids=[1, 2, 3], size=4)

    def pokemon(self):
        return [dict(m) for m in MONS]

    def _call(self, method, path, body=None, auth=True, timeout=None):
        self.calls.append((method, path, body))
        if path.startswith("/api/pvp2/"):
            if self.state == "closed":
                raise API.ApiError("2:2 랭크는 시즌 7 부터 열립니다.", 404)
            if self.state == "old":
                raise API.ApiError("요청이 거부되었습니다. (404)", 404)        # Api._call 이 본문 없는 404 를 이렇게 만든다
        route = path.split("?")[0]
        if route == "/api/pvp/ranking":
            return ONE
        if route == "/api/pvp/records":
            return REC1
        if route == "/api/pvp/team":
            return dict(TEAM_BASE, registered=True, ids=[1, 2, 3, 4, 5, 6])
        if route == "/api/pvp2/ranking":
            return TWO_SOLO if self.solo else TWO
        if route == "/api/pvp2/records":
            return REC2_SOLO if self.solo else REC2
        if route == "/api/pvp2/team" and method == "GET":
            return dict(self.team2)
        if route == "/api/pvp2/team" and method == "PUT":
            ids = list(body["ids"])
            self.sent2.append(ids)
            need = int(self.team2.get("size") or 4)
            if len(ids) != need:
                raise API.ApiError("2:2 팀은 꼭 %d마리여야 합니다." % need, 400)
            self.team2.update(registered=True, ids=ids)
            self.team2.pop("staleTeam", None)
            return dict(self.team2)
        if route == "/api/pvp2/random":
            return {"matchId": 77, "a": {"result": "win", "rpDelta": 21}}
        if route == "/api/pvp/random":
            return {"matchId": 5, "a": {"result": "win", "rpDelta": 20}}
        raise API.ApiError("모르는 길 %s" % path, 500)

    def n(self, route, method=None):
        return sum(1 for m, p, _b in self.calls if p.split("?")[0] == route and (method is None or m == method))


class Dex(object):
    KR = {"PIKACHU": "피카츄", "EEVEE": "이브이", "SQUIRTLE": "꼬부기", "MEW": "뮤"}

    def get(self, sp):
        return {"kr": self.KR[sp]} if sp in self.KR else None


class Host(object):
    """랭킹 창이 부르는 앱. 대전 걸기는 진짜 App 의 것을 빌려 쓴다 (watch_match 만 가짜 - 투기장은 다른 검사가 본다)."""
    pvp_random = APP.App.pvp_random
    pvp2_random = APP.App.pvp2_random
    _pvp = APP.App._pvp
    show_pvp_result = APP.App.show_pvp_result
    match_playing = APP.App.match_playing
    after_match = APP.App.after_match

    def __init__(self, root):
        self.root = root
        self.api = FakeApi()
        self.dex = Dex()
        self.rank_window = None
        self.team_window = None
        self.arena = None
        self._match_loading = False
        self._after_match = []
        self.battle = None
        self.visit = None
        self.fight_left = 9
        self.fight_practice = False
        self.watched = []
        self.notes = []

    def watch_match(self, mid):
        self.watched.append(mid)

    def notify(self, msg):
        self.notes.append(msg)

    def _refresh_scores(self):
        pass


def pump(root, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def settle(root, sec=0.2):
    pump(root, lambda: False, sec)


DP = None       # DP 테마인가 (main 에서 정한다)


def status(w):
    if hasattr(w, "status"):
        return w.status._label.cget("text")
    return (getattr(w, "_status_msg", None) or getattr(w, "msg", None) or ("",))[0]


def btn_text(b):
    return b.label.cget("text") if hasattr(b, "label") else b.text


def note_text(rw):
    """[1:1 | 2:2] 옆의 글 (기본 = 라벨, DP = 줄 캔버스에 그린 글)."""
    if hasattr(rw, "fmt_note"):
        return rw.fmt_note.cget("text")
    cv = rw.fcv
    return "\n".join(str(cv.itemcget(i, "text")) for i in cv.find_all()
                     if cv.type(i) == "text" and cv.itemcget(i, "text") not in ("1:1", "2:2"))


def drawn(rw):
    """지금 목록에 그린 것을 글 한 덩이로 (기본 = 라벨 글, DP = 줄 자료)."""
    if hasattr(rw, "_items"):
        return repr(rw._items)
    out = []

    def walk(x):
        for c in x.winfo_children():
            try:
                if "text" in c.keys():
                    out.append(str(c.cget("text")))
            except tk.TclError:
                pass
            walk(c)
    walk(rw.list)
    return "\n".join(out)


def title(rw):
    return rw._head[0] if hasattr(rw, "_head") else rw.title.cget("text")


def ready(rw):
    return not rw.busy and (bool(rw._items) if hasattr(rw, "_items") else bool(rw.list.winfo_children()))


def show(root, win, geo):
    top = win.winfo_toplevel()
    try:
        top.deiconify()
        top.geometry(geo)
    except tk.TclError:
        pass
    root.update()


def close(root, w):
    # 맥 Tk: 화면 밖에서 안 그려진 창을 바로 없애면 update() 가 돌아오지 않는다 - 화면 안에서 없앤다
    try:
        w.win.winfo_toplevel().geometry("+40+40")
        root.update()
    except tk.TclError:
        pass
    w.close()
    root.update()


def snapshot(rw):
    """1:1 화면 한 장: 제목 · 머리 글 · 단추 글 · 목록 · 그린 자료 (2:2 를 다녀와도 같아야 한다)."""
    return (title(rw), rw._rank_head(), btn_text(rw.random_btn), btn_text(rw.team_btn), btn_text(rw.mode_btn),
            drawn(rw), repr(rw._me_data()), repr(rw._rules_data()), [repr(rw._row_data(r)) for r in rw.rows])


# ================================================================ Api
def api_checks():
    print("-- Api: pvp2 길")
    cli = FakeApi()
    cli.pvp2_team()
    cli.pvp2_set_team(["1", 2, 3, 4])
    cli.pvp2_random()
    cli.pvp2_ranking(10)
    cli.pvp2_records(7)
    chk("길 · 본문이 서버 약속대로 (practice=1 은 1:1 처럼 '연습판을 안다')", cli.calls == [
        ("GET", "/api/pvp2/team", None), ("PUT", "/api/pvp2/team", {"ids": [1, 2, 3, 4]}),
        ("POST", "/api/pvp2/random", {"practice": 1}), ("GET", "/api/pvp2/ranking?limit=10", None),
        ("GET", "/api/pvp2/records?limit=7", None)], cli.calls)
    cli.pvp2_random(practice=False)
    chk("  practice=False 면 0", cli.calls[-1][2] == {"practice": 0}, cli.calls[-1])
    chk("  기본 limit 은 1:1 과 같다 (순위 50 · 기록 30)", (cli.pvp2_ranking() is TWO, cli.calls[-1][1]) ==
        (True, "/api/pvp2/ranking?limit=50") and (cli.pvp2_records(), cli.calls[-1][1])[1] == "/api/pvp2/records?limit=30")
    for state, want in (("closed", "2:2 랭크는 시즌 7 부터 열립니다."), ("old", API.PVP2_CLOSED)):
        cli.state = state
        try:
            cli.pvp2_ranking()
            got = None
        except API.ApiError as e:
            got = (e.status, e.message)
        chk("404 (%s) -> 404 '%s'" % (state, want), got == (404, want), got)
    cli.state = "open"
    real = cli._call
    cli._call = lambda *a, **k: (_ for _ in ()).throw(API.ApiError("지금 붙을 상대가 없습니다. 조금 뒤에 다시 해주세요.", 404))
    try:
        cli.pvp2_random()
        got = None
    except API.ApiError as e:
        got = e.message
    chk("  서버가 글을 준 404 (상대 없음)는 그대로 올린다", got == "지금 붙을 상대가 없습니다. 조금 뒤에 다시 해주세요.", got)
    cli._call = real


def app_checks(root):
    print("-- 앱: 2:2 랜덤 배틀 (진짜 App.pvp2_random · _pvp · show_pvp_result)")
    host = Host(root)
    got = []
    host.pvp2_random(on_done=lambda r, why: got.append((r, why)), on_found=lambda r: got.append(("found", r)))
    pump(root, lambda: len(got) >= 2)
    chk("pvp2_random 을 한 번 부른다", host.api.n("/api/pvp2/random", "POST") == 1 and host.api.n("/api/pvp/random") == 0,
        host.api.calls)
    chk("  그 판을 watch_match 로 (2:2 투기장은 watch_match 가 kind 로 고른다)", host.watched == [77], host.watched)
    chk("  on_found · on_done 이 한 번씩", [g[0] for g in got] == ["found", {"matchId": 77, "a": {"result": "win",
                                                                                               "rpDelta": 21}}], got)
    chk("  1:1 남은 판 수(트레이)는 그대로", host.fight_left == 9, host.fight_left)
    host.pvp_random()
    pump(root, lambda: host.watched == [77, 5])
    chk("1:1 랜덤 배틀은 예전 그대로 (pvp_random · 남은 판 하나 줄임)", host.api.n("/api/pvp/random", "POST") == 1
        and host.watched == [77, 5] and host.fight_left == 8, (host.watched, host.fight_left))
    host.api.state = "closed"
    got = []
    host.pvp2_random(on_done=lambda r, why: got.append(why))
    pump(root, lambda: got)
    chk("시즌 7 전: 알림과 on_done 에 그 까닭", got == [API.PVP2_CLOSED] and host.notes[-1] == API.PVP2_CLOSED,
        (got, host.notes))

    print("-- 트레이")
    from poketdesktop import config
    called = []

    class TrayApp(object):
        def __init__(self):
            self.api = object()
            self.settings = dict(config.DEFAULTS)
            self.fight_left, self.fight_practice = 3, False
            self.friend_unseen = self.balls = 0
            self.board_notice = self.board_patch = self.board_unseen = 0
            self.overlay = self.hub = None
            self.username = "나"

        def pvp_random(self):
            pass

        def pvp2_random(self):
            pass

    class Tray(TRAY.TrayBase):
        def call(self, fn, *a):
            called.append(fn)

    # 배틀 줄들은 '배틀' 묶음(하위 메뉴) 안에 있다 (2026-11-30 트레이 메뉴를 짧게)
    top = [it for it in Tray(TrayApp()).spec() if it is not TRAY.SEP]
    battle = [it for it in top if it.submenu is not None and TRAY.val(it.text) == "배틀"]
    items = [it for it in (battle[0].submenu if battle else []) if it is not TRAY.SEP]
    labels = [TRAY.val(it.text) for it in items]
    i = labels.index("랜덤 배틀  (3판 남음)") if "랜덤 배틀  (3판 남음)" in labels else -1
    chk("'2:2 랜덤 배틀' 줄이 1:1 랜덤 배틀 바로 밑에 (1:1 줄은 그대로 · 배틀 묶음 안)", i >= 0
        and labels[i + 1] == "2:2 랜덤 배틀", labels[:12])
    items[i + 1].action()
    items[i].action()
    chk("  누르면 app.pvp2_random, 1:1 줄은 app.pvp_random", [getattr(f, "__name__", "") for f in called]
        == ["pvp2_random", "pvp_random"], called)


# ================================================================ 랭킹 창
def rank_checks(root):
    print("-- 랭킹 창: 처음은 1:1 (예전 그대로)")
    host = Host(root)
    rw = ui_rank.RankWindow(host)
    show(root, rw.win, "%dx%d+60+40" % (U.h(ui_rank.W), U.h(ui_rank.H)))
    pump(root, lambda: ready(rw) and rw.open2)
    settle(root, 0.3)
    one = snapshot(rw)
    chk("1:1 이 먼저 (기억한 것이 없으면)", rw.fmt == "single" and title(rw) == "랭킹  ·  시즌 7", title(rw))
    chk("  단추는 예전 글 그대로", (btn_text(rw.random_btn), btn_text(rw.team_btn), btn_text(rw.mode_btn)) ==
        ("랜덤 배틀", "랭크 팀", "대전 기록"))
    chk("  1:1 순위표 (pvp_ranking)", "한판왕" in drawn(rw) and "둘둘왕" not in drawn(rw), drawn(rw)[:300])
    chk("  2:2 가 열렸는지 조용히 한 번 묻는다 (한 줄만)", host.api.n("/api/pvp2/ranking") == 1
        and ("GET", "/api/pvp2/ranking?limit=1", None) in host.api.calls and rw.open2 is True, host.api.calls)
    chk("  1:1 쪽은 옆 글이 없다 (예전 화면 그대로)", note_text(rw) == "", note_text(rw))
    if not DP:
        bad = squeezed(rw.win)
        chk("  눌린 위젯 없음 (1:1)", not bad, bad[:3])

    print("-- [2:2] 를 누른다")
    rw._pick_fmt("double")
    pump(root, lambda: ready(rw) and "둘둘왕" in drawn(rw))
    settle(root, 0.3)
    chk("2:2 순위표 (pvp2_ranking)", "둘둘왕" in drawn(rw) and "더블고수" in drawn(rw) and "한판왕" not in drawn(rw),
        drawn(rw)[:300])
    chk("  제목 · 머리 글은 2:2 것", title(rw) == "2:2 랭킹  ·  시즌 7" and "3위" in rw._rank_head()[1]
        and "5전 2승 3패" in rw._rank_head()[1] and "오늘 15판 가능" in rw._rank_head()[1], rw._rank_head())
    chk("  단추: '2:2 랜덤 배틀' · '2:2 팀 정하기'", (btn_text(rw.random_btn), btn_text(rw.team_btn)) ==
        ("2:2 랜덤 배틀", "2:2 팀 정하기"), (btn_text(rw.random_btn), btn_text(rw.team_btn)))
    chk("  옆 글: 같은 편 한 명과 한 자리씩 · RP 는 누른 사람만 · 따로 센다", note_text(rw) == ui_rank.DOUBLE_NOTE
        and "같은 편 한 명과" in ui_rank.DOUBLE_NOTE and "버튼을 누른 사람만" in ui_rank.DOUBLE_NOTE
        and "1:1 과 따로" in ui_rank.DOUBLE_NOTE, note_text(rw))
    rules = (rw._rules_data() or {}).get("text") or ""
    chk("  규칙 맨 위에 2:2 줄 (같은 편 한 명과 각자 네 마리로 한 자리씩), 레벨 줄은 '2:2 팀으로 싸움', 보상 없음 줄",
        rules.startswith("2:2 랭크: 같은 편 한 명과 함께, 각자 2:2 팀 네 마리로 한 자리씩")
        and "자기 팀에서만 다음 포켓몬" in rules
        and "2:2 랜덤 배틀은 Lv.50 상한 · 2:2 팀으로 싸움" in rules and "끝 보상이 없습니다" in rules
        and "Lv.50 이상 포켓몬 4마리" in rules, rules)
    chk("  점수 줄: RP 는 버튼을 누른 사람만 (1:1 의 '내가 건 랜덤 배틀만' 대신)",
        "RP 는 버튼을 누른 사람만 바뀝니다" in rules and "내가 건 랜덤 배틀만 점수에" not in rules, rules)
    me = rw._me_data() or {}
    chk("  내 카드: 2:2 팀 네 마리", "2:2 팀 4마리 (1번이 먼저 · 같은 편과 한 자리씩)" in me.get("lines", "")
        and "랭크 팀" not in me.get("lines", ""), me.get("lines"))
    chk("  앱이 기억한다 (창을 닫았다 열어도 2:2)", host.rank_fmt == "double")
    if not DP:
        bad = squeezed(rw.win)
        chk("  눌린 위젯 없음 (2:2 · 단추 글이 길어져도)", not bad, bad[:3])
        rw.sub.update_idletasks()
        chk("  머리줄 글이 잘리지 않는다", rw.sub.winfo_width() >= rw.sub.winfo_reqwidth(),
            (rw.sub.winfo_width(), rw.sub.winfo_reqwidth()))
    else:
        head_fits(root, rw)

    print("-- 2:2 대전 기록")
    rw._toggle_mode()
    pump(root, lambda: ready(rw) and rw.mode == "records" and "더블상대" in drawn(rw))
    settle(root, 0.3)
    chk("pvp2_records 로", host.api.n("/api/pvp2/records") == 1 and "더블상대" in drawn(rw)
        and "한판상대" not in drawn(rw), drawn(rw)[:300])
    chk("  제목 '2:2 대전 기록' · 머리에 2:2 전적", title(rw) == "2:2 대전 기록"
        and rw._records_head()[1].startswith("2:2 랜덤 배틀 5전 2승 3패"), rw._records_head())
    d = rw._record_data(rw.records[0])
    chk("  줄: 종류 '2:2 랜덤 배틀' · 선두 둘씩 · RP · 다시 보기", d["bits"].startswith("2:2 랜덤 배틀")
        and d["lead"] == "피카츄·이브이 vs 꼬부기·뮤" and "RP +21" in d["bits"] and d["watch"] == 77, d)
    d2 = rw._record_data(rw.records[2])
    chk("  두 사람 판 줄: '같은 편 P · 상대 B1 · B2' · 내가 건 판 · RP", d2["foe"] == "같은 편 같이할래 · 상대 비일 · 비이"
        and d2["chip"] == "내가 건 판" and "RP +19" in d2["bits"] and ui_rank.PULLED2 not in d2["bits"]
        and d2["lead"] == "피카츄·이브이 vs 꼬부기·뮤", d2)
    d3 = rw._record_data(rw.records[3])
    chk("  불려 간 판 (started=false): 표 '불려 감' · 'RP 변화 없음' · 다시 보기", d3["foe"] == "같은 편 비이 · 상대 에이 · 피"
        and d3["chip"] == "불려 감" and ui_rank.PULLED2 in d3["bits"] and "점수·승패" not in d3["bits"]
        and d3["watch"] == 80, d3)
    chk("  그린 목록에 같은 편 이름 · 기록 설명(내가 건 판 · 불려 간 판)", "같은 편 같이할래 · 상대 비일 · 비이" in drawn(rw)
        and ui_rank.REC_NOTE2 in drawn(rw), drawn(rw)[:400])
    chk("  거름 글: 전체 · 내가 건 판 · 불려 간 판 (열쇠는 1:1 과 같다)",
        rw._rec_filters() == ui_rank.REC_FILTERS2 and [k for k, _l in ui_rank.REC_FILTERS2] == [
            k for k, _l in ui_rank.REC_FILTERS] and (DP or "불려 간 판" in drawn(rw)), rw._rec_filters())
    rw._pick_filter("defend")
    settle(root, 0.1)
    chk("  '불려 간 판' 거름은 started=false 줄만", [r["id"] for r in rw._shown_records()] == [12, 14],
        [r["id"] for r in rw._shown_records()])
    rw._pick_filter("all")
    rw._pick_filter("attack")
    rw.records = []
    rw.draw()
    settle(root, 0.1)
    chk("  빈 기록 글도 2:2 것", ui_rank.REC_EMPTY2["attack"] in drawn(rw), drawn(rw)[-200:])
    rw._pick_filter("all")
    rw._watch(77)
    chk("  다시 보기 = watch_match (재생은 1:1 길 그대로)", host.watched[-1:] == [77], host.watched)
    if not DP:
        bad = squeezed(rw.win)
        chk("  눌린 위젯 없음 (2:2 기록)", not bad, bad[:3])
    rw._toggle_mode()
    pump(root, lambda: ready(rw) and rw.mode == "rank" and "둘둘왕" in drawn(rw))

    print("-- 2:2 랜덤 배틀 (창 -> 앱 -> 서버 -> 재생)")
    before = host.api.n("/api/pvp/random")
    host.watched = []
    rw._random()
    pump(root, lambda: host.watched)
    pump(root, lambda: not rw.busy)
    chk("pvp2_random 한 번 -> watch_match(그 판)", host.api.n("/api/pvp2/random", "POST") == 1
        and host.api.n("/api/pvp/random") == before and host.watched == [77], (host.api.calls[-4:], host.watched))
    chk("  1:1 남은 판(트레이)은 그대로", host.fight_left == 9, host.fight_left)

    print("-- 2:2 팀 정하기 (네 마리)")
    tw = rw._team()
    show(root, tw.win, "%dx%d+80+60" % (U.h(tw.SIZE[0]), U.h(tw.SIZE[1])))
    pump(root, lambda: tw.mons and tw._wait is None)
    settle(root, 0.3)
    team4_checks(root, host, tw)
    close(root, tw)

    print("-- [1:1] 로 돌아온다")
    rw._pick_fmt("single")
    pump(root, lambda: ready(rw) and "한판왕" in drawn(rw))
    settle(root, 0.3)
    chk("1:1 이 처음과 똑같다 (제목 · 머리 · 단추 · 목록 · 자료)", snapshot(rw) == one,
        [(a, b) for a, b in zip(snapshot(rw), one) if a != b][:2])
    chk("  옆 글 없음 · 앱도 1:1 을 기억", note_text(rw) == "" and host.rank_fmt == "single")
    d1 = rw._record_data(REC1["records"][0])
    chk("  1:1 기록 줄 · 설명 · 거름은 예전 그대로 (공격 · 방어, 같은 편 없음)",
        d1["foe"] == "한판상대" and d1["chip"] == "공격" and rw._rec_note() == rw.REC_NOTE
        and rw._rec_filters() == ui_rank.REC_FILTERS
        and rw._record_data(dict(REC1["records"][0], started=False))["chip"] == "방어"
        and "점수·승패에 안 들어감" in rw._record_data(dict(REC1["records"][0], started=False))["bits"], d1)
    probes = host.api.calls.count(("GET", "/api/pvp2/ranking?limit=1", None))
    chk("  열린 것을 봤으니 다시 묻지 않는다 (조용히 묻기는 처음 한 번뿐)", probes == 1, probes)
    rw._random()
    pump(root, lambda: host.watched == [77, 5])
    chk("  1:1 랜덤 배틀은 pvp_random (남은 판 하나 줄임)", host.watched == [77, 5] and host.fight_left == 8,
        (host.watched, host.fight_left))
    tw = rw._team()
    pump(root, lambda: tw.mons and tw._wait is None)
    settle(root, 0.2)
    chk("  1:1 랭크 팀 창은 여섯 자리 그대로 (pvp_team)", tw.max == 6 and not tw.spec
        and host.api.n("/api/pvp/team") == 1 and len(tw.slot_mons()) == 6, (tw.max, tw.spec))
    if not DP:
        cols = sorted(set(int(lb.grid_info()["column"]) for lb in tw._slot_labels))
        chk("  한 줄에 셋 (예전 그대로)", cols == [0, 1, 2], cols)
    close(root, tw)
    close(root, rw)

    print("-- 닫았다 다시 열면 기억한 쪽")
    host.rank_fmt = "double"
    rw = ui_rank.RankWindow(host)
    show(root, rw.win, "%dx%d+60+40" % (U.h(ui_rank.W), U.h(ui_rank.H)))
    pump(root, lambda: ready(rw) and "둘둘왕" in drawn(rw))
    chk("2:2 로 열린다", rw.fmt == "double" and title(rw) == "2:2 랭킹  ·  시즌 7"
        and btn_text(rw.random_btn) == "2:2 랜덤 배틀", (rw.fmt, title(rw)))
    host.api.team2.update(registered=False, ids=[3, 1, 2, 4, 5, 6])
    tw = rw._team()
    show(root, tw.win, "+80+60")
    pump(root, lambda: tw.mons and tw._wait is None)
    chk("  서버가 미리 고른 것이 넷보다 많으면 앞의 넷 (그 차례 그대로)", tw.picked == [3, 1, 2, 4], tw.picked)
    close(root, tw)
    close(root, rw)


def count_widgets(w):
    """w 아래 위젯 수 (손자까지). 윈도우는 위젯 하나하나가 진짜 창이다 (#1094)."""
    return sum(1 + count_widgets(c) for c in w.winfo_children())


def toplevels(root):
    return [c for c in root.winfo_children() if isinstance(c, tk.Toplevel)]


def guard_checks(root):
    """팀 창은 앱에 하나만 (게시판 #1094 - 랭크 팀 단추를 누르면 검은 창이 뜨고 PC 가 멎었다)."""
    print("-- 팀 창은 하나만 (#1094)")
    host = Host(root)
    rw = ui_rank.RankWindow(host)
    show(root, rw.win, "%dx%d+60+40" % (U.h(ui_rank.W), U.h(ui_rank.H)))
    pump(root, lambda: ready(rw) and rw.open2)
    settle(root, 0.2)
    base = len(toplevels(root))
    tw = rw._team()
    chk("'랭크 팀' 을 누르면 창이 뜨고, 불러오는 동안 팀 단추는 꺼진다", tw.alive() and host.team_window is tw
        and not rw.team_btn.enabled and len(toplevels(root)) == base + 1, (rw.team_btn.enabled, len(toplevels(root))))
    again = rw._team()
    chk("  불러오는 중에 또 눌러도 새 창이 없다 (그 창 그대로)", again is tw and len(toplevels(root)) == base + 1,
        len(toplevels(root)))
    pump(root, lambda: tw.ready and rw.team_btn.enabled)
    chk("  다 불러오면 팀 단추가 다시 켜진다", tw.ready and rw.team_btn.enabled)
    again = rw._team()
    chk("  다 불러온 뒤 또 눌러도 새 창 없이 그 창을 앞으로 (서버에도 한 번만 묻는다)", again is tw
        and len(toplevels(root)) == base + 1 and host.api.n("/api/pvp/team") == 1,
        (len(toplevels(root)), host.api.n("/api/pvp/team")))

    rw._pick_fmt("double")
    pump(root, lambda: ready(rw) and "둘둘왕" in drawn(rw))
    tw2 = rw._team()
    chk("2:2 로 바꿔 '2:2 팀 정하기' 를 누르면 1:1 창은 닫히고 2:2 창 하나만", not tw.alive() and tw2.alive()
        and tw2.spec.get("size") == 4 and host.team_window is tw2 and len(toplevels(root)) == base + 1,
        (tw.alive(), len(toplevels(root))))
    pump(root, lambda: tw2.ready and rw.team_btn.enabled)
    rw._pick_fmt("single")
    pump(root, lambda: ready(rw) and "한판왕" in drawn(rw))
    tw3 = rw._team()
    chk("  1:1 로 돌아와 누르면 2:2 창은 닫히고 1:1 창 하나만", not tw2.alive() and tw3.alive() and not tw3.spec
        and host.team_window is tw3 and len(toplevels(root)) == base + 1, (tw2.alive(), len(toplevels(root))))
    close(root, tw3)
    chk("  창을 닫으면 앱이 들고 있던 팀 창도 빈다", host.team_window is None and len(toplevels(root)) == base,
        (host.team_window, len(toplevels(root))))

    gate = threading.Event()                        # 서버 답을 붙잡아 둔다 - 불러오는 중에 닫는다

    def slow():
        gate.wait(5)
        return dict(TEAM_BASE, ids=[1]), [dict(m) for m in MONS]
    tw4 = ui_season.open_team(host, ("rank", "slow"), lambda: ui_season.TeamWindow(
        host, spec={"title": "느린 팀", "load": slow, "save": lambda ids: {}}), button=rw.team_btn)
    settle(root, 0.1)
    chk("  답을 기다리는 동안 팀 단추는 꺼져 있다", not tw4.ready and not rw.team_btn.enabled)
    close(root, tw4)
    pump(root, lambda: rw.team_btn.enabled, 1.0)
    chk("  불러오는 중에 닫아도 팀 단추는 다시 켜진다", rw.team_btn.enabled and host.team_window is None,
        (rw.team_btn.enabled, host.team_window))
    gate.set()
    settle(root, 0.3)
    chk("  닫힌 뒤에 온 답은 없는 창을 만지지 않는다 (화면 오류 없음)", not ERRORS, ERRORS[:1])
    close(root, rw)


def many_checks(root):
    """포켓몬 800마리 (#1094 의 사용자는 779마리). 팀 창은 보이는 줄만 짓는다 - 예전 기본 테마는 줄마다 위젯 7~10개."""
    print("-- 포켓몬 800마리: 팀 창은 보이는 줄만 짓는다 (#1094)")
    host = Host(root)
    many = [mon(1000 + i, "포켓몬%d" % i, "SP%d" % i, 30 + i % 70, 1 + i % 1000, i if i < 6 else None)
            for i in range(800)]
    host.api.pokemon = lambda: [dict(m) for m in many]
    rw = ui_rank.RankWindow(host)
    pump(root, lambda: ready(rw))
    tw = rw._team()
    show(root, tw.win, "%dx%d+80+60" % (U.h(tw.SIZE[0]), U.h(tw.SIZE[1])))
    pump(root, lambda: tw.ready and len(tw.rows) == 800)
    settle(root, 0.3)
    n = count_widgets(tw.win)
    print("     (위젯 %d개)" % n)
    chk("800마리여도 팀 창의 위젯은 화면만큼 (400개 아래)", 0 < n < 400, n)
    if not DP:
        chk("  지은 줄은 화면에 걸친 만큼 (40줄 아래)", 0 < tw.vl.made <= 40 and len(tw.vl.live) <= 40,
            (tw.vl.made, len(tw.vl.live)))
        tw.cv.yview_moveto(1.0)
        tw.vl.sync()
        settle(root, 0.1)
        chk("  끝까지 굴리면 마지막 포켓몬이 보이고, 줄은 새로 짓지 않고 돌려 쓴다", max(tw.vl.live) == 799
            and tw.vl.made <= 40 and count_widgets(tw.win) < 400, (max(tw.vl.live), tw.vl.made))
        tw.clear()
        tw.q.set("포켓몬799")
        settle(root, 0.1)
        rows = [row for _k, row, _w in tw.vl.live.values()]
        chk("  찾기: 한 줄만", tw.visible == [1799] and [r.pid for r in rows] == [1799], tw.visible)
        rows[0]._click(None)
        chk("  그 줄을 누르면 팀에 들어가고 줄에 차례 1", tw.picked == [1799] and rows[0].mark.cget("text") == "1",
            (tw.picked, rows[0].mark.cget("text")))
        tw.q.set("")
        settle(root, 0.1)
        chk("  찾기를 지우면 800줄 목록 그대로 · 고른 것도 그대로", len(tw.vl.entries) == 800 and tw.picked == [1799]
            and tw.vl.made <= 40, (len(tw.vl.entries), tw.picked, tw.vl.made))
    close(root, tw)
    close(root, rw)


def head_fits(root, rw):
    """DP: 머리 띠의 단추가 제목 · 아래 글과 겹치지 않고, [1:1 | 2:2] 줄의 글이 줄 안에 든다."""
    root.update()
    boxes = [b.box for b in (rw.random_btn, rw.team_btn, rw.mode_btn, rw.refresh_btn)]
    want = [b.want_width(U.h(24)) for b in (rw.random_btn, rw.team_btn)]
    chk("  DP 단추 넷이 왼쪽부터 겹치지 않게, 2:2 글 폭만큼", all(boxes) and boxes[0][0] > 0
        and all(boxes[i][2] <= boxes[i + 1][0] for i in range(3))
        and [boxes[0][2] - boxes[0][0], boxes[1][2] - boxes[1][0]] == want, (boxes, want))
    cv = rw.fcv
    h, w = int(cv.cget("height")), cv.winfo_width()
    out = [cv.bbox(i) for i in cv.find_all() if cv.type(i) == "text"]
    chk("  [1:1 | 2:2] 줄의 글이 줄 안에 (잘리지 않는다)", out and all(b[1] >= 0 and b[3] <= h and b[2] <= w for b in out),
        (h, w, out))


def team4_checks(root, host, tw):
    chk("네 자리 (서버 size)", tw.max == 4 and len(tw.slot_mons()) == 4 and tw.spec.get("size") == 4, tw.max)
    chk("  pvp2_team 으로 읽는다", host.api.n("/api/pvp2/team", "GET") == 1, host.api.calls[-3:])
    note = tw.note_text()
    chk("  설명: 같은 편 한 명과 한 자리씩 · 꼭 네 마리 · 1번이 먼저 · 2·3·4번은 뒤 · 1:1 과 같은 규칙",
        "같은 편 한 명과 한 자리씩" in note and "내 팀에서만 다음 포켓몬" in note and "불려 갈 때도" in note
        and "꼭 4마리" in note and "1번이 먼저 나가고" in note
        and "2·3·4번은 뒤에서" in note and "Lv.50 이상 포켓몬으로만" in note and "전설·환상 포켓몬은 1마리" in note
        and "같은 포켓몬은 1마리" in note and "같이 나가고" not in note, note)
    chk("  머리: 아직 안 정함 · 3 / 4마리", tw.state_parts() == ("아직 안 정함", "3 / 4마리"), tw.state_parts())
    if not DP:
        pos = [(int(lb.grid_info()["row"]), int(lb.grid_info()["column"])) for lb in tw._slot_labels]
        chk("  자리는 한 줄에 셋 (먼저 나가는 것은 1번 하나 - 1:1 팀 창과 같은 줄)", pos == [(0, 0), (0, 1), (0, 2), (1, 0)],
            pos)
    else:
        chk("  DP: 파티 판 넷", len(tw._pboxes) + len(tw._eboxes) == 4, (tw._pboxes, tw._eboxes))
    chk("  아래 줄: 네 마리를 채우라", "4마리를 꼭 채워야" in status(tw), status(tw))
    tw.save()
    settle(root, 0.2)
    chk("셋으로는 저장하지 않는다 (서버로 안 보낸다)", host.api.sent2 == [] and "지금 3마리" in status(tw), status(tw))
    tw.toggle(5)                                    # 뮤 (전설·환상 한 마리는 된다)
    tw.toggle(4)
    chk("다섯째는 안 들어간다", tw.picked == [1, 2, 3, 5] and "4마리까지" in status(tw), (tw.picked, status(tw)))
    chk("  넷이면 순서 안내 (1번이 먼저)", tw.team_hint()[0] == ui_season.MOVE_HINT, tw.team_hint())
    tw.move_slot(3, 1)
    chk("  2번 자리로 옮기면 '먼저 나갑니다' 는 없다 (뒤에서 기다린다)", tw.picked == [1, 5, 2, 3]
        and "먼저 나갑니다" not in status(tw), status(tw))
    tw.move_slot(1, 0)
    chk("  1번 자리로 옮기면 '먼저 나갑니다'", tw.picked == [5, 1, 2, 3] and "먼저 나갑니다" in status(tw), status(tw))
    tw.toggle(3)
    tw.toggle(6)                                    # 꼬부기 Lv.30
    chk("  조건 레벨 아래가 있으면 알린다", "Lv.50 아래" in tw.team_hint()[0] and "꼬부기(Lv.30)" in tw.team_hint()[0],
        tw.team_hint())
    tw.toggle(6)
    tw.toggle(3)
    if not DP:
        settle(root, 0.3)                           # 안내 글이 방금 바뀌었다 - 접힌 높이로 다시 놓인 뒤에 잰다
        bad = squeezed(tw.win)
        chk("  눌린 위젯 없음 (네 마리 창)", not bad, bad[:3])
        # 창이 낮으면 줄어드는 것은 목록이다 - 두 줄로 접힌 아래 안내 줄이 눌려 잘리면 안 된다 (윈도우 1024x768 에서 그랬다)
        geo = tw.win.winfo_geometry()
        tw.win.geometry("%dx%d" % (U.h(tw.SIZE[2]), U.h(tw.SIZE[3])))
        tw.say(" ".join([ui_season.MOVE_HINT] * 3))      # 맥은 글꼴이 작아 한 번으로는 안 접힌다
        settle(root, 0.3)
        bad = squeezed(tw.win)
        chk("  눌린 위젯 없음 (네 마리 창 · 가장 작은 크기)", not bad, bad[:3])
        tw.win.geometry(geo.split("+")[0])
        tw.say(*tw.team_hint())
        settle(root, 0.2)
    tw.save()
    pump(root, lambda: host.api.sent2 and tw.registered)
    chk("넷이면 pvp2_set_team 으로 고른 차례 그대로", host.api.sent2 == [[5, 1, 2, 3]] and tw.registered
        and "2:2 팀을 등록했습니다." in status(tw), (host.api.sent2, status(tw)))
    chk("  등록 풀기 단추는 없다 (2:2 는 늘 네 마리)", not tw._can_unreg())
    chk("  머리: 짜 둠 · 4 / 4마리", tw.state_parts() == ("짜 둠", "4 / 4마리"), tw.state_parts())


def solo_checks(root):
    """시즌 8 서버 (12/13): 2:2 자료에 solo 가 오면 한 사람 대 한 사람 글 · 여섯 마리 팀 창."""
    print("-- 시즌 8 서버: 한 사람 대 한 사람 (solo · 여섯 마리)")
    host = Host(root)
    host.api.solo = True
    host.api.team2 = dict(TEAM_BASE, registered=False, ids=[1, 2, 3, 4, 5, 6], size=6, maxParty=6, lead=2, solo=True,
                          staleTeam=4, rankMin={"count": 6, "level": 50})
    host.rank_fmt = "double"
    rw = ui_rank.RankWindow(host)
    show(root, rw.win, "%dx%d+60+40" % (U.h(ui_rank.W), U.h(ui_rank.H)))
    pump(root, lambda: ready(rw) and "둘둘왕" in drawn(rw))
    settle(root, 0.3)
    chk("옆 글: 상대 한 명과 각자 여섯 마리 (같은 편 글이 아니다)", note_text(rw) == ui_rank.DOUBLE_SOLO_NOTE
        and "같은 편" not in note_text(rw) and "여섯 마리" in note_text(rw), note_text(rw))
    chk("  앱이 기억한다 (다음에 2:2 로 열 때 네 사람 글이 안 비친다)", host.rank2_solo is True)
    rules = (rw._rules_data() or {}).get("text") or ""
    chk("  규칙: 상대 한 명과 2:2 팀 6마리 · 앞의 두 마리가 먼저 · 조건 6마리 · 상대로 불려 간 판은 점수 밖",
        rules.startswith("2:2 랭크: 상대 한 명과 각자 2:2 팀 6마리로 싸우는 더블배틀") and "앞의 두 마리가 먼저" in rules
        and "Lv.50 이상 포켓몬 6마리" in rules and "상대로 불려 간 판은 점수에 안 들어감" in rules
        and "같은 편" not in rules and "끝 보상이 없습니다" in rules, rules)
    # 12/27 서버부터 2:2 의 보상표(칭호 둘)가 따로 온다 (#1374)
    keep = rw.rules
    rw.rules = dict(keep, rewards=[{"tier": "champion", "tierKr": "챔피언", "title": "시즌 8 더블 챔피언"},
                                   {"tier": "elite", "tierKr": "사천왕", "title": "시즌 8 더블 사천왕"}])
    d = rw._rules_data()
    chk("  2:2 보상이 오면 칭호를 적고 '보상이 없습니다' 는 뺀다", "끝 보상이 없습니다" not in d["text"]
        and [x[2] for x in d["rewards"]] == ["칭호 '시즌 8 더블 챔피언'", "칭호 '시즌 8 더블 사천왕'"]
        and d["rewards_title"].startswith("2:2 시즌 보상"), d)
    rw.rules = keep
    me = rw._me_data() or {}
    chk("  내 카드: 시즌 7 팀은 못 씀 · 랭크 팀 앞 6마리로 싸움 · 빨간 줄 '6마리로 다시 정해 주세요'",
        "지난 시즌 2:2 팀(4마리)은 못 씀 · 지금은 랭크 팀 앞 6마리로 싸움" in me.get("lines", "")
        and "6마리로 다시 정해 주세요" in (me.get("short") or "") and "같은 편" not in me.get("lines", ""),
        (me.get("lines"), me.get("short")))
    chk("  그린 화면에 그 줄이 보인다", "6마리로 다시 정해 주세요" in drawn(rw), drawn(rw)[:400])
    rw.me = dict(rw.me, teamRegistered=True, staleTeam=None)
    chk("  다시 정한 뒤: '2:2 팀 6마리 (1·2번이 먼저)' · 빨간 줄 없음", "2:2 팀 6마리 (1·2번이 먼저)" in
        (rw._me_data() or {}).get("lines", "") and not (rw._me_data() or {}).get("short"), rw._me_data())
    rw.me = dict(rw.me, teamRegistered=False)
    chk("  정하지 않았으면 '랭크 팀 앞 6마리로 싸움'", "2:2 팀 없음 · 랭크 팀 앞 6마리로 싸움" in
        (rw._me_data() or {}).get("lines", ""), rw._me_data())
    rw._toggle_mode()
    pump(root, lambda: ready(rw) and rw.mode == "records" and "솔로상대" in drawn(rw))
    settle(root, 0.2)
    d = rw._record_data(rw.records[0])
    d2 = rw._record_data(rw.records[1])
    chk("기록: 상대 이름만 (같은 편 없음) · 불려 간 판은 'RP 변화 없음' · 설명은 한 사람 글",
        d["foe"] == "솔로상대" and d2["foe"] == "걸어온솔로" and ui_rank.PULLED2 in d2["bits"]
        and rw._rec_note() == ui_rank.REC_NOTE2_SOLO and ui_rank.REC_NOTE2_SOLO in drawn(rw)
        and "같은 편" not in rw._rec_note(), (d["foe"], d2["bits"], rw._rec_note()))
    rw._pick_filter("defend")
    rw.records = []
    rw.draw()
    settle(root, 0.1)
    chk("  빈 '불려 간 판' 글도 한 사람 글", rw._rec_empty() == ui_rank.REC_EMPTY2_SOLO["defend"]
        and (DP or ui_rank.REC_EMPTY2_SOLO["defend"] in drawn(rw))
        and "같은 편" not in ui_rank.REC_EMPTY2_SOLO["defend"], drawn(rw)[-200:])
    rw._pick_filter("all")
    rw._toggle_mode()
    pump(root, lambda: ready(rw) and rw.mode == "rank")

    print("-- 시즌 8 서버: 2:2 팀 창 (여섯 마리 · 1·2번이 먼저)")
    tw = rw._team()
    show(root, tw.win, "%dx%d+80+60" % (U.h(tw.SIZE[0]), U.h(tw.SIZE[1])))
    pump(root, lambda: tw.mons and tw._wait is None)
    settle(root, 0.3)
    chk("여섯 자리 · 먼저 나가는 것은 둘 (서버 size · lead)", tw.max == 6 and len(tw.slot_mons()) == 6 and tw.lead() == 2
        and tw.solo is True, (tw.max, tw.lead()))
    note = tw.note_text()
    chk("  설명: 상대 한 명과 · 꼭 6마리 · 1·2번이 먼저 · 3·4·5·6번은 뒤 (같은 편 글이 아니다)",
        "상대 한 명과" in note and "꼭 6마리" in note and "1·2번이 먼저 나가고" in note
        and "3·4·5·6번은 뒤에서" in note and "같은 편" not in note and "불려 갈 때도" in note, note)
    chk("  열면 '6마리로 다시 정해 주세요' (시즌 7 의 네 마리 팀은 못 쓴다)", "6마리로 다시 정해 주세요" in status(tw)
        and "4마리" in status(tw), status(tw))
    chk("  머리: 아직 안 정함 · 6 / 6마리 (서버가 랭크 팀 앞 여섯을 골라 둠)",
        tw.state_parts() == ("아직 안 정함", "6 / 6마리"), tw.state_parts())
    if not DP:
        pos = [(int(lb.grid_info()["row"]), int(lb.grid_info()["column"])) for lb in tw._slot_labels]
        chk("  자리는 한 줄에 둘 (첫 줄이 같이 나가는 둘)", pos == [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)], pos)
        bad = squeezed(tw.win)
        chk("  눌린 위젯 없음 (여섯 마리 창)", not bad, bad[:3])
    else:
        chk("  DP: 파티 판 여섯", len(tw._pboxes) + len(tw._eboxes) == 6, (tw._pboxes, tw._eboxes))
    tw.toggle(6)
    tw.save()
    settle(root, 0.2)
    chk("다섯으로는 저장하지 않는다", host.api.sent2 == [] and "6마리를 꼭 채워야" in status(tw), status(tw))
    tw.toggle(6)
    tw.move_slot(4, 1)
    chk("  2번 자리로 옮기면 '먼저 나갑니다' (둘이 먼저)", tw.picked == [1, 5, 2, 3, 4, 6] and "먼저 나갑니다" in status(tw)
        and tw.team_hint()[0] != ui_season.MOVE_HINT, (tw.picked, status(tw)))
    tw.save()
    pump(root, lambda: host.api.sent2 and tw.registered)
    chk("여섯이면 pvp2_set_team 으로 고른 차례 그대로", host.api.sent2 == [[1, 5, 2, 3, 4, 6]] and tw.registered
        and "2:2 팀을 등록했습니다." in status(tw), (host.api.sent2, status(tw)))
    close(root, tw)
    close(root, rw)


def closed_checks(root):
    for state in ("closed", "old"):
        print("-- 2:2 가 닫혀 있다 (%s)" % ("시즌 7 전" if state == "closed" else "그 길이 없는 옛 서버"))
        host = Host(root)
        host.api.state = state
        rw = ui_rank.RankWindow(host)
        show(root, rw.win, "%dx%d+60+40" % (U.h(ui_rank.W), U.h(ui_rank.H)))
        pump(root, lambda: ready(rw) and rw.closed2)
        settle(root, 0.3)
        chk("2:2 탭이 꺼지고 옆에 까닭 '%s'" % API.PVP2_CLOSED, rw.closed2 == API.PVP2_CLOSED
            and note_text(rw) == API.PVP2_CLOSED and rw.open2 is False, (rw.closed2, note_text(rw)))
        if not DP:
            chk("  2:2 칸은 흐린 글씨", str(rw.fmt_seg.cells["double"].cget("fg")) == U.FG_FAINT,
                rw.fmt_seg.cells["double"].cget("fg"))
            rw.fmt_seg._hover("double", True)
            chk("  올려도 밝아지지 않는다", str(rw.fmt_seg.cells["double"].cget("fg")) == U.FG_FAINT)
            bad = squeezed(rw.win)
            chk("  눌린 위젯 없음 (닫힌 글)", not bad, bad[:3])
        else:
            cv = rw.fcv
            dbl = [i for i in cv.find_withtag("fmttabdouble") if cv.type(i) == "text"]
            from poketdesktop.skins.dp import DIM
            chk("  DP: 2:2 탭 글씨가 흐리다", dbl and cv.itemcget(dbl[0], "fill") == DIM, dbl)
        n = host.api.n("/api/pvp2/ranking")
        if DP:
            box = dict(rw._fmt_boxes)["double"]
            rw._fmt_click(type("E", (), {"x": (box[0] + box[2]) // 2, "y": (box[1] + box[3]) // 2})())
        else:
            rw.fmt_seg._click("double")
        settle(root, 0.3)
        chk("  눌러도 안 넘어가고 아래 줄에 까닭", rw.fmt == "single" and status(rw) == API.PVP2_CLOSED
            and host.api.n("/api/pvp2/ranking") == n and title(rw) == "랭킹  ·  시즌 7", (rw.fmt, status(rw)))
        chk("  1:1 은 그대로 보인다", "한판왕" in drawn(rw) and btn_text(rw.random_btn) == "랜덤 배틀")
        if state == "closed":
            host.api.state = "open"
            rw.reload()
            pump(root, lambda: ready(rw) and rw.open2)
            chk("시즌 7 이 열린 뒤 새로고침하면 2:2 탭이 켜진다", rw.open2 is True and rw.closed2 is None
                and note_text(rw) == "", (rw.open2, note_text(rw)))
            host.api.state = "closed"
        close(root, rw)

    print("-- 기억해 둔 2:2 로 열었는데 닫혀 있다")
    host = Host(root)
    host.api.state = "closed"
    host.rank_fmt = "double"
    rw = ui_rank.RankWindow(host)
    show(root, rw.win, "%dx%d+60+40" % (U.h(ui_rank.W), U.h(ui_rank.H)))
    pump(root, lambda: ready(rw) and rw.fmt == "single" and "한판왕" in drawn(rw))
    settle(root, 0.2)
    chk("1:1 로 돌아오고 탭은 꺼진다 (다음에도 1:1 부터)", rw.fmt == "single" and rw.closed2 == API.PVP2_CLOSED
        and host.rank_fmt == "single" and title(rw) == "랭킹  ·  시즌 7"
        and btn_text(rw.random_btn) == "랜덤 배틀" and btn_text(rw.team_btn) == "랭크 팀", (rw.fmt, title(rw)))
    chk("  아래 줄에 까닭", status(rw) == API.PVP2_CLOSED, status(rw))
    close(root, rw)

    print("-- 2:2 팀 창이 닫힌 서버에서 열리면")
    host = Host(root)
    host.api.state = "closed"
    rw = ui_rank.RankWindow(host)
    pump(root, lambda: ready(rw))
    rw.fmt = "double"                               # (탭이 꺼지기 전에 눌렀다 치고)
    tw = rw._team()
    show(root, tw.win, "+80+60")
    pump(root, lambda: tw._wait is None)
    settle(root, 0.2)
    chk("팀 창은 까닭을 적는다 (터지지 않는다)", status(tw) == API.PVP2_CLOSED, status(tw))
    close(root, tw)
    rw.fmt = "single"
    close(root, rw)


def main():
    global DP
    DP = skins.active() != skins.DEFAULT
    print("=== 테마: %s ===" % skins.active())
    PLAT.before_tk()
    skins.register_fonts()
    root = tk.Tk()
    root.withdraw()
    root.report_callback_exception = lambda *a: ERRORS.append(a[1])
    U.init_fonts(root)
    U.apply_theme(root)
    if not DP:
        api_checks()
        app_checks(root)
    rank_checks(root)
    solo_checks(root)
    closed_checks(root)
    guard_checks(root)
    many_checks(root)
    chk("화면 콜백 오류 없음", not ERRORS, ERRORS[:3])
    root.destroy()
    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    bad = 1 if FAIL else 0
    if not os.environ.get("POKET_SKIN"):
        env = dict(os.environ, POKET_SKIN="dp")
        bad |= subprocess.call([sys.executable, os.path.abspath(__file__)], env=env)
    return bad


if __name__ == "__main__":
    sys.exit(main())
