# -*- coding: utf-8 -*-
"""시즌 2 화면 — 랭킹·랭크 팀·칭호·대전 기록·이로치사탕·선물 창이 뜨는가.

    python client/smoke_season.py

**창을 실제로 만든다** (화면에는 안 띄운다). 서버 대신 가짜 API 가 시즌 2
응답을 준다. 보는 것:

  · 랭킹 탭이 티어·RP·보상표·명예의 전당을 그리고, 옛 서버 응답(rp 없음)
    에도 안 터진다
  · 랭크 팀 창에서 고르고 등록·등록 풀기를 하면 그 id 가 서버로 간다
  · 칭호·명패 창에서 고른 것이 서버로 간다
  · 대전 기록에 RP 변화가 뜬다
  · 가방이 이로치사탕을 이미 이로치인 포켓몬에게는 막는다
  · 선물 창이 칭호·명패 줄을 '칭호 · ...' 로 적는다
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("POKET_HOME",
                      os.path.join(tempfile.gettempdir(), "poket-smoke-season"))

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                                       # noqa: E402

from poketdesktop import platform_os as PLAT               # noqa: E402
from poketdesktop import ui_bag, ui_rank, ui_season  # noqa: E402
from poketdesktop import ui_common as U                    # noqa: E402
from test_learn_dialog import squeezed                     # noqa: E402

OK = FAIL = 0
ERRORS = []


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


def mon(pid, name, level, desk=False, shiny=False, slot=None):
    return {"id": pid, "level": level, "shiny": shiny, "onDesktop": desk,
            "slot": slot, "info": {"name": name, "species": name}}


RULES = {
    "season": 2, "startsAt": "2026-09-15", "endsAt": "2026-10-27", "levelCap": 50,
    "tiers": [{"tier": "monster", "tierKr": "몬스터볼", "rp": 0},
              {"tier": "super", "tierKr": "슈퍼볼", "rp": 300},
              {"tier": "hyper", "tierKr": "하이퍼볼", "rp": 700},
              {"tier": "master", "tierKr": "마스터볼", "rp": 1200},
              {"tier": "elite", "tierKr": "사천왕", "seats": 4},
              {"tier": "champion", "tierKr": "챔피언", "seats": 1}],
    "safeRp": 300,
    "rp": {"win": [10, 30], "lose": [5, 25], "firstWin": 10, "lossGuard": 3},
    "rewards": [{"tier": "champion", "tierKr": "챔피언", "title": "시즌 2 챔피언",
                 "frame": "금빛 명패", "frameColor": "#ffc043", "shiny": 1,
                 "egg": "전설의 포켓몬 알"},
                {"tier": "super", "tierKr": "슈퍼볼", "title": "시즌 2 슈퍼볼",
                 "frame": None, "frameColor": None, "shiny": 0, "egg": None}],
}


class FakeApi(object):
    def __init__(self):
        self.sent_team = []
        self.sent_equip = []
        self.old_server = False
        self.rank_min = None            # 시즌 4 서버: {"count", "level"} 와 내 팀이 조건을 채웠나
        self.rank_ready = (False, 2)
        self.same = False               # 10/22 서버: 종(species)·같은 종 상한을 실어 보낸다, 피카츄가 둘

    def pvp_ranking(self, limit=50):
        rows = [
            {"rank": 1, "name": "bro2000", "rp": 1500, "tier": "champion",
             "tierKr": "챔피언", "title": "시즌 1 챔피언", "frame": "gold",
             "frameColor": "#ffc043", "games": 40, "wins": 30, "losses": 10,
             "draws": 0, "streak": 3},
            {"rank": 2, "name": "나", "rp": 320, "tier": "super",
             "tierKr": "슈퍼볼", "games": 10, "wins": 6, "losses": 4,
             "draws": 0, "streak": -2, "me": True},
        ]
        me = {"rp": 320, "tier": "super", "tierKr": "슈퍼볼", "ranked": True,
              "games": 10, "wins": 6, "losses": 4, "nextTier": "hyper",
              "nextTierKr": "하이퍼볼", "rpToNext": 380, "floorRp": 300,
              "firstWinToday": False, "teamRegistered": True, "teamSize": 6,
              "title": "시즌 1 상위권", "frameColor": None,
              # 1.9.0: 오늘 랜덤 배틀을 몇 판 더 걸 수 있나
              "fight": {"foughtToday": 8, "dailyBattles": 20, "left": 12}}
        if self.old_server:
            for r in rows:
                for k in ("rp", "tier", "tierKr", "title", "frame", "frameColor"):
                    r.pop(k, None)
                r["rating"] = 1200
            return {"ranking": rows, "me": {"rating": 1200, "ranked": True},
                    "season": 1, "placement": 5}
        rules = RULES
        if self.rank_min:
            rules = dict(RULES, rankMin=self.rank_min)
            me["rankReady"], me["rankReadyCount"] = self.rank_ready
        if self.same:
            rules = dict(rules, sameSpeciesMax=1)
            me.update(sameSpeciesMax=1, sameDropped=1)
        return {"ranking": rows, "me": me, "season": 2, "placement": 5,
                "rules": rules,
                "hall": {"season": 1, "rows": [
                    {"rank": 1, "name": "bro2000", "rating": 1786, "wins": 90,
                     "losses": 12, "title": "시즌 1 챔피언"}]}}

    def pvp_team(self):
        out = {"registered": False, "ids": [1, 2], "levelCap": 50, "maxParty": 6,
               "restrictedMax": 1, "restrictedNums": [150, 151]}
        if self.rank_min:
            out["rankMin"] = self.rank_min
        if self.same:
            out["sameSpeciesMax"] = 1
            out["ids"] = [1, 2, 7]
        return out

    def pokemon(self):
        out = [mon(1, "피카츄", 80, desk=True, slot=0),
               mon(2, "이브이", 30, desk=True, slot=1),
               mon(3, "리자몽", 55), mon(4, "잉어킹", 5, shiny=True),
               mon(5, "뮤츠", 50), mon(6, "뮤", 40)]
        out[4]["num"], out[5]["num"] = 150, 151
        if self.same:
            out.append(mon(7, "피카츄", 60, desk=True, slot=2))
            for m, sp in zip(out, ("PIKACHU", "EEVEE", "CHARIZARD", "MAGIKARP", "MEWTWO", "MEW", "PIKACHU")):
                m["species"] = sp
        return out

    def pvp_set_team(self, ids):
        self.sent_team.append(list(ids))
        return {"registered": bool(ids), "ids": list(ids) or [1, 2]}

    def rewards(self):
        return {"titles": [{"id": "s1_top30", "name": "시즌 1 상위권", "season": 1}],
                "frames": [{"id": "bronze", "name": "동빛 명패", "color": "#d08a52"}],
                "equipped": {"title": "s1_top30", "frame": None}}

    def equip_reward(self, title=None, frame=None):
        self.sent_equip.append((title, frame))
        return {}

    def pvp_records(self, limit=30):
        return {"summary": {"games": 3, "wins": 2, "losses": 1, "draws": 0,
                            "rp": 40, "tier": "monster", "tierKr": "몬스터볼",
                            "ranked": False, "winReward": 500, "dailyCap": 6000},
                "records": [
                    {"id": 1, "foe": "상대", "foeId": 9, "kind": "random",
                     "result": "win", "started": True, "delta": 16, "rp": 40,
                     "rpDelta": 20, "reward": 500, "turns": 12, "myLeft": 2,
                     "foeLeft": 0, "matchId": 5, "at": "2026-09-15T01:00:00+00:00",
                     "canFight": False, "whyNot": "친구에게만", "canReplay": True,
                     "lead": "PIKACHU", "foeLead": "SQUIRTLE"},
                    {"id": 3, "foe": "공격자", "foeId": 7, "kind": "random",
                     "result": "win", "started": False, "delta": 0, "rp": 40,
                     "rpDelta": 0, "reward": 0, "turns": 7, "myLeft": 3,
                     "foeLeft": 0, "matchId": 6, "at": "2026-09-14T01:00:00+00:00",
                     "canFight": False, "whyNot": "", "canReplay": False},
                    {"id": 2, "foe": "옛상대", "foeId": 8, "kind": "random",
                     "result": "lose", "started": True, "delta": -14, "rp": 0,
                     "rpDelta": 0, "reward": 0, "turns": 9, "myLeft": 0,
                     "foeLeft": 1, "matchId": None, "at": "2026-09-01T01:00:00+00:00",
                     "canFight": False, "whyNot": ""}]}

    def pvp_pending(self):
        return {"matches": [], "fight": {"left": 17}}


class FakeApp(object):
    def __init__(self, root):
        self.root = root
        self.api = FakeApi()
        self.rank_window = None
        self.said = []

    def watch_match(self, mid):
        self.watched = getattr(self, "watched", []) + [mid]

    def pvp_random(self, on_done=None, on_found=None):
        self.random_calls = getattr(self, "random_calls", 0) + 1
        if on_done:
            on_done(None, "랜덤 배틀은 12초 뒤에 다시 걸 수 있습니다.")

    def notify(self, msg):
        self.said.append(msg)


def pump(root, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def walk_all(w):
    out = [w]
    for c in w.winfo_children():
        out.extend(walk_all(c))
    return out


def texts(w):
    out = []

    def walk(x):
        for c in x.winfo_children():
            try:
                if "text" in c.keys():
                    out.append(str(c.cget("text")))
            except tk.TclError:
                pass
            walk(c)
    walk(w)
    return "\n".join(out)


def main():
    PLAT.before_tk()
    root = tk.Tk()
    root.withdraw()
    root.report_callback_exception = lambda *a: ERRORS.append(a)
    U.init_fonts(root)
    U.apply_theme(root)
    app = FakeApp(root)

    print("랭킹 탭")
    rw = ui_rank.RankWindow(app)
    pump(root, lambda: not rw.busy and "명예의 전당" in texts(rw.win))
    t = texts(rw.win)
    chk("티어 칩이 뜬다", "★ 챔피언" in t and "슈퍼볼" in t, t[:200])
    chk("RP 가 뜬다", "1,500 RP" in t and "320 RP" in t)
    chk("다음 티어까지", "하이퍼볼까지 380 RP" in t)
    chk("칭호가 뜬다", "시즌 1 챔피언" in t)
    chk("보상표에 알과 이로치사탕", "전설의 포켓몬 알 · 칭호 '시즌 2 챔피언'" in t
        and "이로치사탕 1개" in t, t)
    chk("레벨 상한 규칙", "Lv.50 상한" in t)
    chk("시즌 끝나는 날", "10월 27일까지" in rw.sub.cget("text"), rw.sub.cget("text"))
    sub = rw.sub.cget("text")
    chk("머리줄: 전적 다음에 오늘 몇 판 가능한지 (1.9.0)",
        "10전 6승 4패  ·  오늘 12판 가능  ·  10월 27일까지" in sub, sub)
    chk("  다 썼으면 그렇게 적는다", ui_rank.today_text({"left": 0, "dailyBattles": 20})
        == "오늘은 다 했습니다 (20판)" and ui_rank.today_text({"left": 1, "dailyBattles": 20})
        == "오늘 1판 가능")
    rw.sub.update_idletasks()
    chk("  머리줄 글이 잘리지 않는다", rw.sub.winfo_width() >= rw.sub.winfo_reqwidth(),
        (rw.sub.winfo_width(), rw.sub.winfo_reqwidth()))
    chk("명예의 전당", "시즌 1 명예의 전당" in t)
    rw._random()
    pump(root, lambda: "초 뒤에" in rw.status._label.cget("text"))
    chk("랜덤 배틀이 막히면 '찾는 중' 대신 이유를 적는다",
        "초 뒤에" in rw.status._label.cget("text"), rw.status._label.cget("text"))
    rw._battle_done({"matchId": 1}, None)
    pump(root, lambda: False, 0.2)
    chk("끝나면 '찾는 중' 글을 걷는다", rw.status._label.cget("text") == "",
        rw.status._label.cget("text"))
    app.api.old_server = True
    rw.reload()
    pump(root, lambda: not rw.busy and "1200" in texts(rw.win))
    chk("옛 서버 응답(rp 없음)도 그린다", "1200" in texts(rw.win))
    app.api.old_server = False

    print("대전 기록 (1.12.1 - 칭호·명패가 있던 자리)")
    chk("머리줄에 '칭호·명패' 는 없고 '대전 기록' 이 있다", "칭호·명패" not in texts(rw.win)
        and rw.mode_btn.label.cget("text") == "대전 기록")
    app.dex = type("Dex", (), {"get": lambda _s, sp: {"PIKACHU": {"kr": "피카츄"},
                                                      "SQUIRTLE": {"kr": "꼬부기"}}.get(sp)})()
    rw._toggle_mode()
    pump(root, lambda: not rw.busy and "공격자" in texts(rw.win))
    t = texts(rw.win)
    chk("같은 칸이 대전 기록으로 바뀐다", rw.title.cget("text") == "대전 기록"
        and rw.mode_btn.label.cget("text") == "랭킹", rw.title.cget("text"))
    chk("  머리줄에 내 전적", "랜덤 배틀 3전 2승 1패" in rw.sub.cget("text"), rw.sub.cget("text"))
    chk("  세 판 다, 공격 둘 · 방어 하나", "상대" in t and "옛상대" in t and "공격자" in t
        and t.count("\n공격\n") == 2 and t.count("\n방어\n") == 1, t[-600:])
    chk("  걸려온 판은 점수에 안 들어간다고 적는다", "점수·승패에 안 들어감" in t)
    chk("  양쪽 선두", "피카츄 vs 꼬부기" in t, t)
    chk("  RP 와 상금", "RP +20" in t and "500원" in t)
    chk("  다시 보기는 로그가 남은 판만 (로그 없음·지워짐은 없다)", t.count("다시 보기") == 1, t.count("다시 보기"))
    rw._watch(5)
    chk("  다시 보기 = 그 판을 투기장에서", getattr(app, "watched", None) == [5], getattr(app, "watched", None))
    rw._pick_filter("defend")
    pump(root, lambda: False, 0.2)
    t = texts(rw.win)
    chk("공격받은 판만 거르기", "공격자" in t and "옛상대" not in t and rw.rec_seg.current == "defend", t[-300:])
    rw._pick_filter("attack")
    pump(root, lambda: False, 0.2)
    t = texts(rw.win)
    chk("공격한 판만 거르기", "옛상대" in t and "공격자" not in t, t[-300:])
    bad = squeezed(rw.win)
    chk("  눌린 위젯 없음", not bad, bad[:3])
    rw._toggle_mode()
    pump(root, lambda: not rw.busy and "명예의 전당" in texts(rw.win))
    chk("다시 누르면 랭킹으로", rw.title.cget("text").startswith("랭킹")
        and rw.mode_btn.label.cget("text") == "대전 기록", rw.title.cget("text"))
    rw.close()

    print("랭크 팀")
    tw = ui_season.TeamWindow(app)
    pump(root, lambda: len(tw.rows) == 6)
    chk("내 포켓몬이 다 뜬다", len(tw.rows) == 6, len(tw.rows))
    chk("전설·환상 표시", "전설·환상" in texts(tw.win))
    tw.toggle(5)
    tw.toggle(6)
    chk("전설·환상 두 마리째는 안 들어간다", 5 in tw.picked and 6 not in tw.picked,
        tw.picked)
    chk("왜 안 되는지 말한다", "1마리까지" in tw.status._label.cget("text"),
        tw.status._label.cget("text"))
    tw.toggle(5)
    chk("처음에는 지금 파티가 골라져 있다", tw.picked == [1, 2], tw.picked)
    chk("레벨 상한이 줄에 적힌다", "Lv.80 → Lv.50" in texts(tw.win))
    tw.toggle(3)
    tw.toggle(1)
    chk("누르면 넣고 빼기", tw.picked == [2, 3], tw.picked)
    for pid in (1, 4):
        tw.toggle(pid)
    tw.save()
    pump(root, lambda: app.api.sent_team)
    chk("등록하면 고른 순서 그대로 보낸다", app.api.sent_team[-1] == [2, 3, 1, 4],
        app.api.sent_team)
    pump(root, lambda: tw.registered)
    tw.unregister()
    pump(root, lambda: len(app.api.sent_team) == 2)
    chk("등록 풀기는 빈 목록", app.api.sent_team[-1] == [], app.api.sent_team)
    tw.fill_party()
    chk("바탕화면 파티로 채우기", tw.picked == [1, 2], tw.picked)

    print("랭크 팀 - 찾기 (1.10.0)")
    pump(root, lambda: False, 0.3)
    order = [1, 3, 5, 6, 2, 4]                        # 레벨 높은 순 (80·55·50·40·30·5)
    chk("처음에는 전부, 레벨 높은 순", tw.visible == order and "6마리" in tw.found.cget("text"),
        (tw.visible, tw.found.cget("text")))
    chk("찾기 칸이 있다", "포켓몬 찾기" in texts(tw.win))
    bad = squeezed(tw.win)
    chk("눌린 위젯 없음", not bad, bad[:3])
    tw.q.set("뮤")
    pump(root, lambda: False, 0.3)
    packed = [pid for _k, pid in tw.vl.entries]        # 목록에 담긴 줄 (보이는 줄만 위젯이 있다 - #1094)
    chk("이름 일부로 찾는다 (뮤츠·뮤)", tw.visible == [5, 6] and packed == [5, 6]
        and tw.found.cget("text") == "6마리 중 2마리", (tw.visible, packed, tw.found.cget("text")))
    chk("  고른 것은 안 보여도 그대로다", tw.picked == [1, 2] and "1. 피카츄" in texts(tw.slots),
        tw.picked)
    tw.toggle(5)
    chk("  찾은 줄을 눌러 팀에 넣는다", tw.picked == [1, 2, 5], tw.picked)
    tw.q.set("150")
    pump(root, lambda: False, 0.2)
    chk("도감 번호로도 찾는다", tw.visible == [5], tw.visible)
    tw.q.set("없는이름")
    pump(root, lambda: False, 0.2)
    chk("맞는 것이 없으면 그렇다고 알려 준다", tw.visible == [] and tw.nomatch.winfo_manager()
        and "없는이름" in tw.nomatch.cget("text") and tw.found.cget("text") == "6마리 중 0마리",
        tw.nomatch.cget("text"))
    tw.q.set("")
    pump(root, lambda: False, 0.3)
    packed = [pid for _k, pid in tw.vl.entries]        # 목록에 담긴 줄 (보이는 줄만 위젯이 있다 - #1094)
    chk("지우면 전부 다시, 순서 그대로", tw.visible == order and packed == order
        and not tw.nomatch.winfo_manager(), (tw.visible, packed))
    ys = [tw.vl.canvas.coords(w)[1] for _i, (_k, _row, w) in sorted(tw.vl.live.items())]
    chk("  여섯 줄이 다 지어져 있다", len(ys) == 6, len(ys))
    chk("  화면에서도 레벨 높은 순", ys == sorted(ys), ys)
    tw.close()

    print("랭크전 조건: Lv.50 이상 여섯 마리 (시즌 4)")
    app.api.rank_min = {"count": 6, "level": 50}
    rw = ui_rank.RankWindow(app)
    pump(root, lambda: not rw.busy and "명예의 전당" in texts(rw.win))
    t = texts(rw.win)
    chk("규칙 칸에 참가 조건", "랭크전 참가 조건: Lv.50 이상 포켓몬 6마리" in t, t[-400:])
    chk("못 채웠으면 내 카드에 빨갛게 (지금 몇 마리, 어디서 채우나)",
        "랭크전은 Lv.50 이상 6마리가 있어야 걸 수 있습니다 - 지금 2마리" in t and "'랭크 팀' 에서 채우세요" in t, t)
    warn = [w for w in walk_all(rw.win) if isinstance(w, tk.Label)
            and "있어야 걸 수 있습니다" in str(w.cget("text"))]
    chk("  경고 줄이 눌리지 않고 다 보인다", warn and warn[0].winfo_height() >= warn[0].winfo_reqheight(),
        warn and (warn[0].winfo_height(), warn[0].winfo_reqheight()))
    rw.close()
    app.api.rank_ready = (True, 6)
    rw = ui_rank.RankWindow(app)
    pump(root, lambda: not rw.busy and "명예의 전당" in texts(rw.win))
    chk("채웠으면 경고는 없다", "있어야 걸 수 있습니다" not in texts(rw.win))
    rw.close()
    chk("옛 서버(조건 정보 없음)면 경고를 안 띄운다", ui_rank.rank_short_text({}, {}) is None)
    tw = ui_season.TeamWindow(app)
    pump(root, lambda: len(tw.rows) == 6)
    chk("팀 창 설명에 조건", "Lv.50 이상 포켓몬 6마리로 채워야" in tw.note.cget("text"), tw.note.cget("text"))
    chk("  고른 팀이 몇 마리 채웠는지 (피카츄 80 · 이브이 30 -> 1마리)",
        "지금 1마리" in tw.status._label.cget("text"), tw.status._label.cget("text"))
    tw.toggle(3)
    tw.toggle(5)
    chk("  더 넣으면 다시 센다 (리자몽 55 · 뮤츠 50 -> 3마리)", "지금 3마리" in tw.status._label.cget("text"),
        tw.status._label.cget("text"))
    tw.picked = [1, 3, 5, 6]
    chk("  전설·환상은 한 마리만 센다 (서버처럼)", tw.rank_ready_count() == 3, tw.rank_ready_count())
    tw.close()
    gw = ui_season.TeamWindow(app, spec={"title": "길드전 방어팀", "note": "길드전 설명",
                                          "load": lambda: (app.api.pvp_team(), app.api.pokemon()),
                                          "save": lambda ids: {"registered": True, "ids": ids},
                                          "saved": "짰습니다"})
    pump(root, lambda: len(gw.rows) == 6)
    chk("길드전 팀 창에는 랭크전 조건을 안 붙인다", gw.rank_min is None
        and "랭크전은" not in gw.status._label.cget("text"), gw.status._label.cget("text"))
    gw.close()
    app.api.rank_min = None

    print("같은 종은 한 마리 (10/22: 타부자고 두 마리 같은 중복 파티는 안 된다)")
    app.api.same = True
    tw = ui_season.TeamWindow(app)
    pump(root, lambda: len(tw.rows) == 7)
    chk("등록해 둔 팀에 같은 종이 있으면 열 때 알린다", "같은 포켓몬" in tw.status._label.cget("text"),
        tw.status._label.cget("text"))
    tw.clear()
    tw.toggle(1)
    tw.toggle(7)
    chk("두 번째 피카츄는 안 들어간다", tw.picked == [1], tw.picked)
    chk("  왜 안 되는지 말한다", "같은 포켓몬은 1마리까지" in tw.status._label.cget("text"),
        tw.status._label.cget("text"))
    tw.fill_party()
    chk("바탕화면 파티로 채우기도 두 번째 피카츄는 건너뛴다", tw.picked == [1, 2], tw.picked)
    tw.close()
    app.api.rank_min = {"count": 6, "level": 50}
    tw = ui_season.TeamWindow(app)
    pump(root, lambda: len(tw.rows) == 7)
    tw.picked = [1, 7, 3, 5]
    chk("랭크전 조건도 같은 종은 한 마리만 센다 (서버처럼)", tw.rank_ready_count() == 3, tw.rank_ready_count())
    tw.close()
    app.api.rank_min = None
    rw = ui_rank.RankWindow(app)
    pump(root, lambda: not rw.busy and "명예의 전당" in texts(rw.win))
    t = texts(rw.win)
    chk("랭크 창: 내 카드에 같은 종이 빠진 수, 규칙 칸에 같은 종 제한",
        "같은 포켓몬은 1마리까지라 1마리는 빠지고 싸움" in t and "같은 포켓몬은 한 팀에 1마리까지" in t, t[-500:])
    rw.close()
    app.api.same = False
    tw = ui_season.TeamWindow(app)
    pump(root, lambda: len(tw.rows) == 6)
    tw.clear()
    tw.toggle(1)
    tw.toggle(2)
    chk("옛 서버(종 정보 없음)면 막지 않는다", tw.picked == [1, 2], tw.picked)
    tw.close()

    print("칭호·명패")
    ew = ui_season.RewardsWindow(app)
    pump(root, lambda: "시즌 1 상위권" in texts(ew.win))
    chk("가진 칭호가 뜬다", "시즌 1 상위권" in texts(ew.win))
    chk("달고 있는 칭호가 골라져 있다", ew.title_var.get() == "s1_top30")
    ew.frame_var.set("bronze")
    ew.title_var.set(ui_season.NONE)
    ew.save()
    pump(root, lambda: app.api.sent_equip)
    chk("고른 것을 보낸다 (칭호 떼기 + 명패)", app.api.sent_equip[-1] == ("", "bronze"),
        app.api.sent_equip)
    ew.close()

    print("칭호가 많을 때 (도감 업적 - 굴려서 본다)")
    many = [{"id": "ach_%d" % i, "name": "업적 칭호 %d" % i, "season": 0} for i in range(46)]
    real_rewards = app.api.rewards
    app.api.rewards = lambda: {"titles": many,
                               "frames": [{"id": "bronze", "name": "동빛 명패",
                                           "color": "#d08a52"}],
                               "equipped": {"title": "ach_40", "frame": None}}
    try:
        mw = ui_season.RewardsWindow(app)
        pump(root, lambda: mw.cv is not None and "업적 칭호 0" in texts(mw.win))
        for _ in range(8):
            root.update()
        mw.win.update_idletasks()
        btn = [w for w in mw.body.winfo_children()][0]          # 맨 먼저 담은 단추 줄
        by = btn.winfo_rooty() + btn.winfo_height()
        wy = mw.win.winfo_rooty() + mw.win.winfo_height()
        chk("'달기' 줄이 창 안에 다 보인다", btn.winfo_ismapped() and by <= wy
            and btn.winfo_height() >= btn.winfo_reqheight(),
            (by, wy, btn.winfo_height(), btn.winfo_reqheight()))
        first, last = mw.cv.yview()
        chk("목록은 창보다 길어서 굴린다", last - first < 0.999, (first, last))
        rb = mw._radios[("title", "ach_40")]
        top = mw.cv.winfo_rooty()
        ry = rb.winfo_rooty()
        chk("달고 있는 칭호(41번째)까지 굴려 둔다",
            top <= ry and ry + rb.winfo_height() <= top + mw.cv.winfo_height(),
            (top, ry, mw.cv.winfo_height()))
        mw.cv.yview_moveto(1.0)
        root.update()
        chk("끝까지 굴리면 명패 칸이 보인다", mw.cv.yview()[1] >= 0.999, mw.cv.yview())
        chk("눌린 위젯 없음", not squeezed(mw.win), squeezed(mw.win)[:3])
        mw.title_var.set("ach_3")
        mw.save()
        pump(root, lambda: app.api.sent_equip and app.api.sent_equip[-1][0] == "ach_3")
        chk("고른 칭호를 보낸다", app.api.sent_equip[-1][0] == "ach_3", app.api.sent_equip[-1])
        mw.close()
    finally:
        app.api.rewards = real_rewards

    print("진화 알림 (가방·관장)")
    from poketdesktop import app as APP, desktop_battle, ui_bag as UB

    class EvoApp(object):
        show_evolutions = APP.App.show_evolutions

        def __init__(self, root):
            self.root = root
            self.learn = []

            class Ov(object):
                hidden = False
                pets = {7: object()}
            self.overlay = Ov()

        def want_learn(self, pid, name):
            self.learn.append(pid)
    played, boxed = [], []
    orig_play, orig_box = desktop_battle.play_evolutions, UB.announce_evolve
    desktop_battle.play_evolutions = lambda a, infos: played.extend(infos)
    UB.announce_evolve = lambda parent, a, info: boxed.append(info)
    try:
        ea = EvoApp(root)
        ea.show_evolutions([{"pokemonId": 7, "fromKr": "파이리", "toKr": "리자드"},
                            {"pokemonId": 8, "fromKr": "꼬부기", "toKr": "어니부기",
                             "pendingIds": ["BITE"]}])
        chk("바탕화면에 있는 포켓몬은 진화 연출", [i["pokemonId"] for i in played] == [7], played)
        chk("박스에 있는 포켓몬은 진화 창", [i["pokemonId"] for i in boxed] == [8], boxed)
        chk("박스에 있어도 배울 기술은 묻는다", ea.learn == [8], ea.learn)
        played[:] = []
        boxed[:] = []
        ea.overlay.hidden = True
        ea.show_evolutions([{"pokemonId": 7, "fromKr": "파이리", "toKr": "리자드"}])
        chk("도트를 숨겨 둔 중이면 창으로", not played and len(boxed) == 1, (played, boxed))
    finally:
        desktop_battle.play_evolutions, UB.announce_evolve = orig_play, orig_box
    from poketdesktop import ui_gym_battle as GBW
    import inspect as _inspect
    chk("관장은 결과가 뜨는 순간 진화를 시작한다",
        "_after_flow" in _inspect.getsource(GBW.GymBattleWindow.show_result))

    print("가방 · 선물")
    candy = {"id": "SHINYCANDY", "kr": "이로치사탕", "cat": "misc",
             "effect": {"kind": "shiny"}, "desc": "먹이면 이로치가 된다."}
    st = ui_bag.BagWindow._target_state(None, candy, {"shiny": True, "info": {}})
    chk("이미 이로치면 막는다", st[1] and "이미" in st[2], st)
    st = ui_bag.BagWindow._target_state(None, candy, {"shiny": False, "info": {}})
    chk("아니면 쓸 수 있다", not st[1], st)
    chk("가방에서 쓸 수 있는 도구", "shiny" in ui_bag.USABLE)
    # 'Lv.5 → 6' 은 56 레벨로 읽혔다 (1.9.2). 양쪽에 다 Lv. 를 붙인다.
    rare = {"id": "RARECANDY", "kr": "이상한사탕", "cat": "misc",
            "effect": {"kind": "level", "amount": 1}}
    st = ui_bag.BagWindow._target_state(None, rare, {"level": 5, "info": {}})
    chk("이상한사탕 줄은 'Lv.5 → Lv.6'", st[2] == "Lv.5 → Lv.6" and not st[1], st)
    st = ui_bag.BagWindow._target_state(None, rare, {"level": 99, "info": {}})
    chk("  99 는 'Lv.99 → Lv.100'", st[2] == "Lv.99 → Lv.100", st)
    from poketdesktop import ui_shop
    chk("상점 탭도 '쓸 수 없는 물건' 이라고 안 적는다",
        "쓸 수 없" not in ui_shop.effect_text(candy)
        and "이로치" in ui_shop.effect_text(candy), ui_shop.effect_text(candy))
    # 도구 목록에 있는 모든 종류를 두 창이 다 아는가. 새 종류를 넣고 한쪽을
    # 빠뜨리면 여기서 걸린다 (이로치사탕이 그랬다).
    import json as _json
    cat = _json.load(open(os.path.join(os.path.dirname(HERE), "server", "data",
                                       "items.json"), encoding="utf-8"))["items"]
    kinds = sorted(set((it.get("effect") or {}).get("kind") for it in cat.values()))
    unknown = [k for k in kinds
               if ui_shop.effect_text({"effect": {"kind": k}}) == "아직 쓸 수 없는 물건"
               or ui_bag.item_desc({"effect": {"kind": k}}) == "아직 쓸 수 없는 도구다."]
    chk("도구 목록의 모든 종류를 상점·가방이 설명한다 (%s)" % ", ".join(kinds),
        not unknown, unknown)
    chk("설명에 되돌릴 수 없다", "되돌릴 수 없다" in ui_bag.item_desc(candy))
    chk("선물 줄: 칭호", ui_bag.gift_line({"kind": "title", "name": "시즌 1 사천왕",
                                          "count": 1}) == "칭호 · 시즌 1 사천왕")
    chk("선물 줄: 명패", ui_bag.gift_line({"kind": "frame", "name": "은빛 명패",
                                          "count": 1}) == "명패 · 은빛 명패")
    chk("선물 줄: 알", ui_bag.gift_line({"kind": "egg", "item": "mythical",
                                        "name": "환상의 포켓몬 알",
                                        "count": 1}) == "환상의 포켓몬 알")
    gifts = [{"kind": "egg", "item": "mythical", "name": "환상의 포켓몬 알",
              "count": 1, "title": "시즌 1 보상",
              "message": "시즌 1 을 3위로 마쳤습니다."},
             {"kind": "title", "name": "시즌 1 사천왕", "count": 1},
             {"kind": "frame", "name": "은빛 명패", "count": 1},
             {"kind": "item", "item": "SHINYCANDY", "name": "이로치사탕", "count": 2}]
    before = set(root.winfo_children())
    seen = {}

    def grab():
        # 선물 창은 닫을 때까지 기다린다(wait_window). 떠 있는 동안 읽고 닫는다.
        new = [w for w in root.winfo_children() if w not in before]
        if not new:
            return root.after(100, grab)
        seen["text"] = texts(new[0])
        for w in new:
            w.destroy()
    root.after(300, grab)
    ui_bag.announce_gifts(root, app, gifts)
    t = seen.get("text")
    chk("선물 창이 떴다", t is not None)
    if t:
        chk("칭호 줄과 사탕 줄", "칭호 · 시즌 1 사천왕" in t and "이로치사탕 ×2" in t, t)
        chk("칭호는 마이페이지에서 바꾼다고 알린다 (1.12.1)", "마이페이지" in t, t)
        chk("알 줄과 알 안내", "환상의 포켓몬 알" in t and "데리고 다니는 동안" in t, t)

    print("투기장 이름표")
    from poketdesktop import arena

    class FakeArena(object):
        ring = {"rect": (100, 100, 500, 300)}

        def __init__(self, view):
            self.view = view
            self.plates = []

        def _plate(self, sx, sy, text, color, anchor="center"):
            self.plates.append((text, color, anchor))

    fa = FakeArena({"levelCap": 50, "foe": {
        "name": "bro2000", "tierKr": "챔피언", "title": "시즌 1 챔피언",
        "frameColor": "#ffc043"}})
    arena.Arena._name_plates(fa)
    chk("상대 이름표: 첫 줄 닉네임·칭호, 둘째 줄 티어, 명패 색",
        fa.plates[0] == ("bro2000  ·  시즌 1 챔피언\n챔피언", "#ffc043", "se"),
        fa.plates)
    chk("'Lv.50 상한' 글은 링에 적지 않는다 (1.10.2 - 규칙은 그대로다)",
        len(fa.plates) == 1 and not any("상한" in p[0] for p in fa.plates), fa.plates)
    fa = FakeArena({"levelCap": 50, "foe": {
        "name": "bro2000", "tierKr": "챔피언", "title": "시즌 1 챔피언",
        "frameColor": "#ffc043", "guild": "나여"}})
    arena.Arena._name_plates(fa)
    chk("길드에 든 상대는 닉네임 앞에 [길드명] (1.10.2)",
        fa.plates[0] == ("[나여] bro2000  ·  시즌 1 챔피언\n챔피언", "#ffc043", "se"),
        fa.plates)
    fa = FakeArena({"levelCap": None, "foe": {"name": "친구"}})
    arena.Arena._name_plates(fa)
    chk("친구 배틀은 이름만 (티어가 없으면 한 줄)",
        fa.plates == [("친구", "#ffb0b0", "se")], fa.plates)

    chk("그리는 중에 난 오류가 없다", not ERRORS,
        [str(e[1]) for e in ERRORS][:3])
    root.destroy()
    print("\n  합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
