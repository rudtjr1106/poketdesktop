# -*- coding: utf-8 -*-
"""시간의 균열 (시즌 8) 서버 검사 - 일정 · 비공개 자료 · 팀 · 대기열 · 코드 방 · 시계 · 결과 · 잡기 · 칭호 · 관측소 글.

    python server/test_rift.py

서버를 띄우지 않고 app.rift 를 직접 부른다. **엔진(common/rift_battle)은 따로 만들고 있어서 계약 모양의 가짜 엔진을
꽂는다** (rift.ENGINE). 시계 스레드는 끄고 tick(now) 를 직접 부른다 (기다리지 않는다). 소켓 밀기는 visit.push 를
갈아 끼워 모은다. **비공개 자료는 지어낸 값으로 임시로 만든다** (진짜 패턴 · 글은 저장소에 없다).
"""
import datetime
import io
import json
import os
import random
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-rift-")
RIFT_DIR = os.path.join(TMP, "rift")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")
os.environ["POKET_RIFT_DIR"] = RIFT_DIR
os.environ["POKET_RIFT_START"] = "2026-12-16"      # 검사는 날짜를 박아 둔다
os.environ["POKET_RIFT_CLOCK"] = "0"               # 시계 스레드 없이 tick 을 직접
os.environ["POKET_RIFT_QUEUE_STALE"] = "100000"    # 대기열 '소식 없음' 은 따로 검사한다
# 칸마다 뽑는 전설을 이 차례로 (운영은 비워 두어 SystemRandom 으로 뽑는다 - t_draw 가 따로 본다)
os.environ["POKET_RIFT_ORDER"] = "486,150,382,487,646,483,144,145"

from fastapi import HTTPException                            # noqa: E402

from common import pokelogic as P                            # noqa: E402
from app import config, db, deps, items, rift, rift_routes, season, visit   # noqa: E402

OK = FAIL = 0
KST = rift.KST
PUSHED = []


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def refused(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except HTTPException as e:
        return e.status_code, str(e.detail)
    return None


def K(day, h=0, m=0, s=0.0):
    """2026-12-<day> h:m:s KST -> UTC datetime."""
    base = datetime.datetime(2026, 12, 1, tzinfo=KST) + datetime.timedelta(days=day - 1, hours=h, minutes=m,
                                                                            seconds=s)
    return base.astimezone(datetime.timezone.utc)


def later(t, s):
    return t + datetime.timedelta(seconds=s)


# ---------------------------------------------------------------- 가짜 엔진 (계약 모양)
MOD_KINDS = ("weather", "heal_mult", "mark_extra", "boss_gauge", "no_priority", "boss_no_status", "crit_up",
             "type_bonus", "gauge_all", "tele_short")


class FakeRift(object):
    DMG = 1000
    made = []

    def __init__(self, dex, players, boss, star, legend, mods, seed=None, mult=None):
        self.players, self.boss, self.star, self.legend, self.mods = players, boss, star, legend, mods
        self.seed, self.mult = seed, mult
        self.over = None
        self.t = 0.0
        self.hp = 100 * len(players)
        self.ready = [False] * len(players)
        self.next = [1.0] * len(players)
        self.left = set()
        self.acts = []
        self.dmg = [0] * len(players)
        FakeRift.made.append(self)

    def start(self, t=0.0):
        return [{"t": "intro", "at": t, "boss": self.boss["species"]}]

    def advance(self, t):
        assert t >= self.t, (t, self.t)
        self.t = t
        ev = []
        for i in range(len(self.players)):
            if i not in self.left and not self.ready[i] and t >= self.next[i]:
                self.ready[i] = True
                ev.append({"t": "ready", "p": i, "at": t})
        if self.over is None and t >= 240:
            self.over = "timeout"
            ev.append({"t": "over", "result": "timeout", "at": t})
        return ev

    def act(self, i, choice, t):
        if not self.ready[i]:
            raise ValueError("아직 게이지가 차지 않았습니다.")
        self.ready[i] = False
        self.next[i] = t + 1.0
        self.acts.append((i, choice, t))
        self.hp -= FakeRift.DMG
        self.dmg[i] += FakeRift.DMG
        ev = [{"t": "hit", "p": i, "at": t, "move": choice.get("move")}]
        if self.hp <= 0:
            self.over = "won"
            ev.append({"t": "over", "result": "won", "at": t})
        return ev

    def leave(self, i, t):
        self.left.add(i)
        return [{"t": "leave", "p": i, "at": t}]

    def view(self, i=None, t=0.0):
        return {"t": t, "boss": {"num": self.legend["num"], "hp": self.hp, "maxhp": 100 * len(self.players)},
                "players": [{"p": k, "name": p["name"], "ready": self.ready[k]} for k, p in enumerate(self.players)],
                "me": i, "moves": ["TACKLE"] if i is not None else None, "over": self.over}

    def damage_by_player(self):
        return list(self.dmg)


class FakeEngine(object):
    RiftBattle = FakeRift

    @staticmethod
    def validate_legend(leg):
        bad = [p for p in leg.get("patterns") or [] if not isinstance(p, dict) or "kind" not in p]
        return ["패턴에 kind 가 없습니다"] if bad else []

    @staticmethod
    def validate_mods(mods):
        return ["모르는 기운 %s" % m.get("kind") for m in mods if m.get("kind") not in MOD_KINDS]


rift.ENGINE = FakeEngine

SALT = "시험소금-균열-열여섯-글자보다-길게"


def legend(num, **kw):
    out = {"num": num, "name": "지어낸-%d" % num, "patterns": [{"id": "p1", "kind": "nuke", "stars": 1}]}
    out.update(kw)
    return out


def secret(**kw):
    out = {"salt": SALT,
           "legends": [legend(486, moves=["TACKLE", "STOMP"], boardPost={"title": "지어낸 관측 1", "body": "지어낸 글 1"}),
                       legend(150, boardPost={"title": "지어낸 관측 2", "body": "지어낸 글 2"}),
                       legend(382), legend(487), legend(646), legend(483), legend(144), legend(145)],
           "mods": {"2026-12-16": [{"kind": "crit_up", "name": "지어낸 기운", "params": {"x": 1}}]},
           "posts": [{"ref": "rift:note:1", "at": "2026-12-17T09:00", "title": "지어낸 예약", "body": "지어낸 예약 글"}]}
    out.update(kw)
    return out


_mt = [0]


def write(obj, raw=None):
    os.makedirs(RIFT_DIR, exist_ok=True)
    path = os.path.join(RIFT_DIR, "rift.json")
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(raw if raw is not None else json.dumps(obj, ensure_ascii=False))
    _mt[0] += 1
    t = time.time() + _mt[0]
    os.utime(path, (t, t))                         # mtime 을 매번 다르게 (빠르게 다시 써도 다시 읽게)


def remove_file():
    path = os.path.join(RIFT_DIR, "rift.json")
    if os.path.exists(path):
        os.remove(path)


# ---------------------------------------------------------------- 사람 · 포켓몬
_n = [0]


def mkuser(balls=10, mons=("GARCHOMP", "ALAKAZAM", "SNORLAX"), level=60):
    _n[0] += 1
    cur = db.run(
        "INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
        " created_at, last_login, last_ip) VALUES (?,?,?,1,?,0,'2026-10-01T00:00:00+00:00','','')",
        ("균열%d" % _n[0], b"x", b"x", balls))
    uid = cur.lastrowid
    for k, sp in enumerate(mons):
        mkmon(uid, sp, level, k)
    return uid


def mkmon(uid, species, level, slot, desk=True, held=None):
    m = P.make_pokemon(deps.dex().get(species), level, random.Random(slot * 7 + 1), force_shiny=False)
    if held:
        m["held"] = held
    pid = db.insert_mon(uid, m, "")
    if desk:
        db.run("UPDATE pokemon SET on_desktop=1, slot=? WHERE id=?", (slot, pid))
    else:
        db.run("UPDATE pokemon SET on_desktop=0, slot=NULL WHERE id=?", (pid,))
    return pid


def name(uid):
    return db.q1("SELECT username FROM users WHERE id=?", (uid,))["username"]


def ctx(uid):
    return {"user": dict(db.q1("SELECT * FROM users WHERE id=?", (uid,)))}


def give_clear(uid, num, upto):
    for s in range(1, upto + 1):
        db.run("INSERT INTO rift_clear (user_id, legend, star, best_secs, first_at) VALUES (?,?,?,99,'x')"
               " ON CONFLICT DO NOTHING", (uid, num, s))


def room_of(uid):
    w = rift.where(uid)
    return rift._rooms.get(w[1]) if w and w[0] == "room" else None


def fresh():
    """검사마다 빈 판에서 (메모리 · 균열 표 · 관측소 글 · 균열 칭호)."""
    rift.reset()
    del PUSHED[:]
    FakeRift.DMG = 1000
    for t in ("rift_team", "rift_clear", "rift_catch", "rift_run", "rift_first", "rift_slot"):
        db.run("DELETE FROM %s" % t)
    db.run("DELETE FROM board_post WHERE ref LIKE 'rift:%'")
    db.run("DELETE FROM user_reward WHERE rid LIKE 'rift_%'")


def play_room(uids, num, star, now, win=True):
    """코드 방으로 판 하나 (★ 앞 단계는 직접 넣는다). 이기면 첫 사람이 한 번 치고 끝난다. (방, 끝난 시각)."""
    for u in uids:
        give_clear(u, num, star - 1)
    out = rift.code_create(uids[0], name(uids[0]), num, star, now=now)
    for u in uids[1:]:
        rift.code_join(u, name(u), out["code"], now=now)
    rift.code_start(uids[0], now=now)
    room = room_of(uids[0])
    t1 = later(now, 1.5)
    rift.tick(t1)
    if win:
        rift.act(uids[0], {"kind": "move", "move": "TACKLE"}, now=later(now, 2))
    return room, later(now, 2)


# ---------------------------------------------------------------- 검사
def t_gate():
    print("[시즌 문 · 날짜 창]")
    fresh()
    season.SEASON = 7
    u = mkuser()
    got = refused(rift_routes.overview, ctx=ctx(u))
    chk("시즌 7 → 404 '시즌 8 부터'", got and got[0] == 404 and "시즌 8 부터" in got[1], got)
    chk("  시즌 전 me_card 는 None", rift.me_card(u, now=K(17, 10)) is None)
    chk("  시즌 전 칭호 목록에 안 보인다", rift.title_rows(K(17)) == [])
    chk("  시즌 전 tick 은 아무것도 안 한다", rift.tick(K(17, 10)) == 0)
    season.SEASON = 8
    ov = rift.overview(u, now=K(15, 23))
    chk("시작 전: on False · '12월 16일 0시에 열립니다'", not ov["on"] and "12월 16일 0시" in (ov["message"] or ""),
        ov["message"])
    got = refused(rift.queue_join, u, name(u), 486, 1, now=K(15, 23))
    chk("  시작 전 대기열 → 409", got and got[0] == 409 and "열립니다" in got[1], got)
    got = refused(rift.queue_join, u, name(u), 486, 1, now=K(31, 0))
    chk("끝난 뒤(12/31 00:00) 대기열 → 409 '끝났습니다'", got and got[0] == 409 and "끝났" in got[1], got)
    ov = rift.overview(u, now=K(31, 1))
    chk("  끝난 뒤 overview 는 200 · on False", not ov["on"] and "끝났" in ov["message"], ov["message"])
    chk("me_card: 창 안이면 카드", (rift.me_card(u, now=K(16, 10)) or {}).get("on") is True)
    chk("me_card: 창 밖이면 None (전 · 뒤)", rift.me_card(u, now=K(15, 23, 59)) is None
        and rift.me_card(u, now=K(31, 0)) is None)


def t_schedule():
    print("[일정 · 균열 열림]")
    fresh()
    s, e = rift.event_window()
    chk("이벤트 창 12/16 00:00 ~ 12/31 00:00 KST", s == K(16) and e == K(31), (s, e))
    u = mkuser()
    ov = rift.overview(u, now=K(17, 10))
    first, second = ov["legends"][0], ov["legends"][1]
    chk("12/17: 여덟 칸 · 첫 칸(레지기가스) 열림 · 둘째 칸은 '???' (번호 없음)",
        len(ov["legends"]) == 8 and first["open"] and first["ready"] and first["num"] == 486 and first["slot"] == 1
        and second["locked"] and not second["open"] and second["num"] is None and second["name"] == "???"
        and second["opensAt"] == rift._iso(K(18)), (first, second))
    chk("  아직 안 뽑은 칸은 DB 에도 없다 (열릴 때 뽑는다)", sorted(rift.drawn()) == [1], rift.drawn())
    rift.slots(K(30, 1))
    want = {486: K(16), 150: K(18), 382: K(20), 487: K(22), 646: K(24), 483: K(26), 144: K(28), 145: K(30)}
    chk("이틀마다 한 칸 · 여덟 칸 (12/16 ~ 12/30)", all(rift.opens_at(n) == t for n, t in want.items()),
        dict((n, rift.opens_at(n)) for n in want))
    chk("  뽑힌 칸도 열리기 전에는 '???'", rift.overview(u, now=K(17, 10))["legends"][1]["num"] is None)
    chk("  오늘의 기운: 이름만 (params 는 안 보인다)",
        rift.overview(u, now=K(16, 10))["mods"] == [{"kind": "crit_up", "name": "지어낸 기운"}]
        and ov["mods"] == [], ov["mods"])
    got = refused(rift.queue_join, u, name(u), 150, 1, now=K(17, 23, 59))
    chk("열리기 전 균열 → 409", got and got[0] == 409 and "아직 열리지" in got[1], got)
    out = rift.queue_join(u, name(u), 150, 1, now=K(18, 0, 0, 1))
    chk("12/18 00:00 지나면 들어간다", out.get("queue") and out["queue"]["count"] == 1, out)
    rift.queue_leave(u, now=K(18, 0, 1))
    old = config.RIFT_START
    config.RIFT_START = "2026-12-20"
    chk("POKET_RIFT_START 로 통째로 민다 (첫 균열 · 끝)",
        rift.opens_at(486) == K(20) and rift.event_window()[1] == K(35), rift.event_window())
    config.RIFT_START = old


def t_draw():
    print("[칸마다 뽑기 (랜덤 · 갈래)]")
    fresh()
    old = config.RIFT_ORDER
    config.RIFT_ORDER = ""
    legs = secret()["legends"] + [legend(486, v="b"), legend(243), legend(244)]
    nums = set(l["num"] for l in legs)
    write(secret(legends=legs))
    try:
        rift.slots(K(15, 23))
        chk("열리기 전에는 아무것도 안 뽑는다", rift.drawn() == {}, rift.drawn())
        rift.slots(K(16, 0, 0, 1))
        d1 = rift.drawn()
        chk("12/16 00:00 에 첫 칸만 뽑힌다 (후보 중 하나)", sorted(d1) == [1] and d1[1][0] in nums, d1)
        rift.slots(K(30, 1))
        d = rift.drawn()
        got = [d[i][0] for i in sorted(d)]
        chk("여덟 칸 · 서로 다른 전설 · 모두 후보", sorted(d) == list(range(1, 9)) and len(set(got)) == 8
            and set(got) <= nums and d[1] == d1[1], d)
        rift.slots(K(30, 2))
        chk("  한 번 뽑힌 칸은 그대로", rift.drawn() == d)
        firsts = set()
        for _ in range(60):
            db.run("DELETE FROM rift_slot")
            rift.slots(K(16, 1))
            firsts.add(rift.drawn()[1][0])
        chk("첫 칸은 정말 랜덤 (60번에 %d가지)" % len(firsts), len(firsts) >= 6, firsts)
        config.RIFT_ORDER = "486"
        vs = set()
        for _ in range(40):
            db.run("DELETE FROM rift_slot")
            rift.slots(K(16, 1))
            vs.add(rift.drawn()[1][1])
            chk_v = rift.legend_data(486)["v"] == rift.drawn()[1][1]
        chk("패턴 갈래도 뽑는다 (486 의 '' · 'b')", vs == {"", "b"} and chk_v, vs)
    finally:
        config.RIFT_ORDER = old
        db.run("DELETE FROM rift_slot")
        write(secret())


def t_rally():
    print("[집결 창]")
    chk("집결은 11시 · 21시 (12/17 게시판 - 12시에서 11시로)", config.RIFT_RALLY == (11, 21), config.RIFT_RALLY)
    chk("11:00 · 11:59:59 열림, 10:59:59 · 12:00 닫힘",
        rift.rally_now(K(16, 11)) and rift.rally_now(K(16, 11, 59, 59)) and not rift.rally_now(K(16, 10, 59, 59))
        and not rift.rally_now(K(16, 12)))
    chk("21:30 열림", rift.rally_now(K(17, 21, 30)) == (K(17, 21), K(17, 22)))
    chk("다음 집결: 10시 → 11시 · 11:30 → 21시 · 22시 → 다음 날 11시",
        rift.next_rally(K(16, 10)) == K(16, 11) and rift.next_rally(K(16, 11, 30)) == K(16, 21)
        and rift.next_rally(K(16, 22)) == K(17, 11))
    chk("이벤트 밖에는 집결 없음 (12/30 22시 다음 · 12/31)", rift.next_rally(K(30, 22)) is None
        and rift.rally_now(K(31, 11)) is None)
    chk("시작 전이면 첫 집결은 12/16 11시", rift.next_rally(K(15, 20)) == K(16, 11), rift.next_rally(K(15, 20)))
    c = rift.rally_card(K(16, 11, 10))
    chk("rally 카드 (open · endsIn · next)", c["open"] and c["endsIn"] == 50 * 60 and c["next"] == rift._iso(K(16, 21)), c)


def t_team():
    print("[팀]")
    fresh()
    u = mkuser(mons=("GARCHOMP", "MEWTWO", "LUGIA", "GARCHOMP", "ALAKAZAM", "SNORLAX"))
    mons, picked = rift.team_mons(u)
    chk("기본 = 바탕화면 파티 앞 3마리 (전설 하나 · 같은 종 하나)",
        [m["species"] for m in mons] == ["GARCHOMP", "MEWTWO", "ALAKAZAM"] and not picked,
        [m["species"] for m in mons])
    box = mkmon(u, "DRAGONITE", 70, 0, desk=False)
    ids = [r["id"] for r in db.q("SELECT id FROM pokemon WHERE user_id=? ORDER BY id", (u,))]
    v = mkuser()
    other = db.q1("SELECT id FROM pokemon WHERE user_id=?", (v,))["id"]
    for label, bad, word in (("4마리", ids[:4], "최대 3"), ("남의 포켓몬", [ids[0], other], "내 포켓몬"),
                             ("전설 둘", [ids[1], ids[2]], "전설"), ("같은 종", [ids[0], ids[3]], "같은 포켓몬")):
        try:
            rift.set_team(u, bad)
            got = None
        except ValueError as e:
            got = str(e)
        chk("  %s → 거절" % label, got and word in got, got)
    out = rift.set_team(u, [box, ids[1]])
    chk("상자의 포켓몬도 고른다 (자리 순)", out["teamSet"] and [c["species"] for c in out["team"]] == ["DRAGONITE", "MEWTWO"],
        out)
    team = rift.team_mons(u)[0]
    chk("  판에 나갈 때는 Lv.50 으로 (원본은 그대로)", team[0]["level"] == 70)
    db.run("DELETE FROM pokemon WHERE id IN (?,?)", (box, ids[1]))
    chk("고른 포켓몬이 다 없어지면 기본 팀으로", not rift.team_mons(u)[1] and len(rift.team_mons(u)[0]) == 3)
    rift.set_team(u, [ids[4]])
    out = rift.set_team(u, [])
    chk("빈 목록 = 정한 팀 풀기", not out["teamSet"] and db.q1("SELECT 1 FROM rift_team WHERE user_id=?", (u,)) is None)
    got = refused(rift_routes.put_team, rift_routes.TeamIn(ids=[1, 2, 3, 4]), ctx=ctx(u))
    chk("PUT /api/rift/team 틀리면 400", got and got[0] == 400, got)
    w = mkuser(mons=())
    got = refused(rift.queue_join, w, name(w), 486, 1, now=K(16, 10))
    chk("포켓몬이 없으면 대기열 409", got and got[0] == 409 and "포켓몬" in got[1], got)


def t_queue():
    print("[대기열: 2명 + 60초 · 4명 바로]")
    fresh()
    now = K(16, 10)
    a, b, c, d = mkuser(), mkuser(), mkuser(), mkuser()
    rift.queue_join(a, name(a), 486, 1, now=now)
    out = rift.queue_join(b, name(b), 486, 1, now=later(now, 5))
    chk("2명: 60초 카운트가 돈다", out["queue"]["count"] == 2 and out["queue"]["startsIn"] == 60.0, out)
    got = refused(rift.queue_join, a, name(a), 486, 2, now=later(now, 6))
    chk("한 사람은 한 곳만 (다른 대기열 409)", got and got[0] == 409, got)
    got = refused(rift.code_create, a, name(a), 486, 1, now=later(now, 6))
    chk("  대기열에 선 채 코드 방 409", got and got[0] == 409, got)
    rift.tick(later(now, 64))
    chk("59초 째에는 아직", rift.where(a) == ("queue", (486, 1)))
    rift.tick(later(now, 65))
    room = room_of(a)
    chk("60초가 지나면 있는 사람끼리 연다", room is not None and room.state == "fighting" and len(room.members) == 2
        and room_of(b) is room, room and room.state)
    chk("  엔진에 넘긴 것: 사람 · Lv.50 팀 · ★ · 그날 기운 · 보스 Lv.60",
        len(room.battle.players) == 2 and all(m["level"] == 50 for m in room.battle.players[0]["team"])
        and room.battle.star == 1 and room.battle.mods[0]["kind"] == "crit_up" and room.battle.boss["level"] == 60
        and room.battle.boss["moves"] == ["TACKLE", "STOMP"] and room.battle.boss["ivs"]["atk"] == 31
        and room.battle.boss["held"] is None, room.battle.boss.get("moves"))
    fresh()
    us = [mkuser() for _ in range(4)]
    for k, u in enumerate(us[:3]):
        rift.queue_join(u, name(u), 486, 1, now=later(now, k))
    out = rift.queue_join(us[3], name(us[3]), 486, 1, now=later(now, 3))
    room = room_of(us[0])
    chk("4명이 되면 바로 (시계를 기다리지 않는다)", room is not None and len(room.members) == 4
        and out.get("room") and out["room"]["state"] == "fighting", out.get("room"))
    fresh()
    x, y, z = mkuser(), mkuser(), mkuser()
    for k, u in enumerate((x, y, z)):
        rift.queue_join(u, name(u), 486, 1, now=later(now, k))
    rift.queue_leave(y, now=later(now, 10))
    rift.queue_leave(z, now=later(now, 11))
    q = rift.room_state(x, now=later(now, 12))["queue"]
    chk("나가서 1명이 되면 카운트가 멈춘다", q["count"] == 1 and q["startsIn"] is None, q)
    rift.tick(later(now, 200))
    chk("  혼자서는 안 열린다", rift.where(x) == ("queue", (486, 1)))
    old = config.RIFT_QUEUE_STALE
    config.RIFT_QUEUE_STALE = 30
    rift.tick(later(now, 300))
    config.RIFT_QUEUE_STALE = old
    chk("소식이 없는 자리는 뺀다 (꺼진 앱이 판에 끌려 들어가지 않게)", rift.where(x) is None
        and any(u == x and p.get("kind") == "queue" and p.get("queue") is None for u, p in PUSHED))


def t_high_star():
    print("[★4 · ★5: 집결 창 · 4명]")
    fresh()
    us = [mkuser() for _ in range(5)]
    for u in us:
        give_clear(u, 486, 3)
    got = refused(rift.queue_join, us[0], name(us[0]), 486, 4, now=K(16, 10))
    chk("집결 창 밖 ★4 대기열 → 409", got and got[0] == 409 and "집결" in got[1], got)
    now = K(16, 11, 5)
    for k, u in enumerate(us[:3]):
        rift.queue_join(u, name(u), 486, 4, now=later(now, k))
    q = rift.room_state(us[0], now=later(now, 3))["queue"]
    chk("  ★4 는 카운트 없이 4명을 기다린다", q["need"] == 4 and q["startsIn"] is None, q)
    rift.tick(later(now, 120))
    chk("  3명으로 2분이 지나도 안 열린다", room_of(us[0]) is None)
    rift.queue_join(us[3], name(us[3]), 486, 4, now=later(now, 121))
    room = room_of(us[0])
    chk("4명이 되면 연다 (★4 · Lv.70 보스)", room is not None and len(room.members) == 4 and room.battle.boss["level"] == 70,
        room and room.state)
    fresh()
    give_clear(us[4], 486, 3)
    late = K(16, 11, 50)
    rift.queue_join(us[4], name(us[4]), 486, 5 - 1, now=late)
    rift.tick(K(16, 12, 0, 1))
    chk("집결 창이 닫히면 ★4 · ★5 대기열에서 나온다", rift.where(us[4]) is None and any(
        u == us[4] and p.get("kind") == "queue" and "집결" in (p.get("note") or "") for u, p in PUSHED))


def t_code():
    print("[코드 방]")
    fresh()
    now = K(16, 10)
    h, a, b, c, d = (mkuser() for _ in range(5))
    out = rift.code_create(h, name(h), 486, 1, now=now)
    code = out["code"]
    chk("코드 6글자 (헷갈리는 글자 없음) · 방장", len(code) == 6 and all(ch in rift.CODE_CHARS for ch in code)
        and out["isHost"] and out["state"] == "lobby" and not out["canStart"], out)
    got = refused(rift.code_start, h, now=now)
    chk("  혼자서는 시작 409", got and got[0] == 409 and "2명" in got[1], got)
    chk("없는 코드 → 404", (refused(rift.code_join, a, name(a), "ZZZZZZ", now=now) or (0,))[0] == 404)
    got = rift.code_join(a, name(a), code.lower(), now=now)
    chk("코드는 작은 글자로 넣어도 된다", got["count"] == 2 and not got["isHost"], got)
    chk("  방장 화면에 '들어왔다' 가 밀린다", any(u == h and p.get("kind") == "room" and p["room"]["count"] == 2
                                         for u, p in PUSHED))
    got = refused(rift.code_start, a, now=now)
    chk("방장이 아니면 시작 403", got and got[0] == 403, got)
    rift.leave(h, now=later(now, 1))
    r = room_of(a)
    chk("방장이 대기실에서 나가면 다음 사람이 방장", r is not None and r.host == a and len(r.members) == 1, r and r.host)
    rift.code_join(b, name(b), code, now=later(now, 2))
    rift.code_join(c, name(c), code, now=later(now, 2))
    rift.code_join(h, name(h), code, now=later(now, 2))
    got = refused(rift.code_join, d, name(d), code, now=later(now, 3))
    chk("4명이면 꽉 참 409", got and got[0] == 409 and "꽉" in got[1], got)
    out = rift.code_start(a, now=later(now, 4))
    chk("방장이 시작 → 판", out["state"] == "fighting" and out.get("view") is not None and out["me"] == 0, out["state"])
    got = refused(rift.code_join, d, name(d), code, now=later(now, 5))
    chk("  시작한 방의 코드는 더 안 받는다 404", got and got[0] == 404, got)
    fresh()
    us = [mkuser() for _ in range(4)]
    for u in us:
        give_clear(u, 486, 4)
    out = rift.code_create(us[0], name(us[0]), 486, 5, now=K(16, 10))
    chk("★5 코드 방은 집결 창 밖에도 만들 수 있다", out["state"] == "lobby")
    for u in us[1:3]:
        rift.code_join(u, name(u), out["code"], now=K(16, 10))
    got = refused(rift.code_start, us[0], now=K(16, 10))
    chk("  집결 창 밖 시작 409", got and got[0] == 409 and "집결" in got[1], got)
    got = refused(rift.code_start, us[0], now=K(16, 11, 1))
    chk("  집결 창에서도 3명이면 409", got and got[0] == 409 and "4명" in got[1], got)
    rift.code_join(us[3], name(us[3]), out["code"], now=K(16, 11, 1))
    chk("  4명 · 집결 창 → 시작", rift.code_start(us[0], now=K(16, 11, 2))["state"] == "fighting")


def t_unlock():
    print("[★ 열기]")
    fresh()
    now = K(16, 10)
    a, b = mkuser(), mkuser()
    got = refused(rift.queue_join, a, name(a), 486, 2, now=now)
    chk("★1 을 안 깼으면 ★2 → 409", got and got[0] == 409 and "★1" in got[1], got)
    got = refused(rift.code_create, a, name(a), 486, 3, now=now)
    chk("  코드 방도 같다", got and got[0] == 409, got)
    room, end = play_room([a, b], 486, 1, now)
    chk("★1 을 이기면", room.result == "won", room.result)
    out = rift.queue_join(a, name(a), 486, 2, now=later(end, 1))
    chk("  ★2 가 열린다", out["queue"]["star"] == 2, out)
    rift.queue_leave(a, now=later(end, 2))
    got = refused(rift.queue_join, a, name(a), 150, 2, now=K(18, 10))
    chk("  다른 전설의 ★2 는 그대로 잠김", got and got[0] == 409, got)


def t_act():
    print("[행동 · 409 · 시계 밀기]")
    fresh()
    FakeRift.DMG = 10
    now = K(16, 10)
    a, b = mkuser(), mkuser()
    out = rift.code_create(a, name(a), 486, 1, now=now)
    rift.code_join(b, name(b), out["code"], now=now)
    del PUSHED[:]
    rift.code_start(a, now=now)
    room = room_of(a)
    kinds = [(u, p["kind"]) for u, p in PUSHED]
    chk("판이 열리면 모두에게 room + events(intro)", all((u, k) in kinds for u in (a, b) for k in ("room", "events")),
        kinds)
    got = refused(rift.act, a, {"kind": "move", "move": "TACKLE"}, now=later(now, 0.5))
    chk("게이지가 안 찼으면 409 (엔진 ValueError)", got and got[0] == 409 and "게이지" in got[1], got)
    del PUSHED[:]
    rift.tick(later(now, 0.5))
    chk("  0.5초: 일도 sync 도 없다", not PUSHED, PUSHED)
    rift.tick(later(now, 1.0))
    ev = [(u, p) for u, p in PUSHED if p["kind"] == "events"]
    sync = [(u, p) for u, p in PUSHED if p["kind"] == "sync"]
    chk("1초: ready 일을 모두에게", len(ev) == 2 and ev[0][1]["events"][0]["t"] == "ready", ev)
    chk("  1초마다 sync - 사람마다 자기 자리 view", len(sync) == 2 and set((u, p["view"]["me"]) for u, p in sync)
        == set([(a, 0), (b, 1)]), sync)
    del PUSHED[:]
    out = rift.act(b, {"kind": "move", "move": "TACKLE", "mega": False, "z": False, "tera": False},
                   now=later(now, 1.2))
    chk("준비되면 바로 적용 (엔진에 그대로 넘긴다)", room.battle.acts[-1][:2] == (1, {"kind": "move", "move": "TACKLE",
                                                                         "mega": False, "z": False, "tera": False})
        and out["view"]["boss"]["hp"] == 190 and out["events"][-1]["t"] == "hit", out)
    chk("  엔진 시각 = 판 시작부터 지난 초", abs(room.battle.acts[-1][2] - 1.2) < 1e-6, room.battle.acts[-1])
    chk("  친 일은 모두에게 밀린다 (seq 와 함께)", len([1 for _u, p in PUSHED if p["kind"] == "events"
                                                and p["seq"] == out["seq"]]) == 2, PUSHED)
    got = refused(rift.act, b, {"kind": "move", "move": "TACKLE"}, now=later(now, 1.3))
    chk("  다시 누르면 409 (게이지 0 부터)", got and got[0] == 409, got)
    st = rift.room_state(a, since=0, now=later(now, 1.4))
    chk("GET room: view + since 뒤의 일 (소켓이 없을 때)", st["room"]["state"] == "fighting"
        and [e["t"] for e in st["events"]][:1] == ["intro"] and st["seq"] == room.seq, st.get("events"))
    st2 = rift.room_state(a, since=st["seq"], now=later(now, 1.5))
    chk("  since=마지막 seq 면 새 일 없음", st2["events"] == [], st2["events"])
    c = mkuser()
    chk("판에 없는 사람 → 404", (refused(rift.act, c, {"kind": "move", "move": "X"}, now=later(now, 2)) or (0,))[0] == 404)
    got = refused(rift_routes.act, rift_routes.ActIn(kind="dance"), ctx=ctx(a))
    chk("모르는 행동 → 400", got and got[0] == 400, got)
    got = refused(rift.queue_join, a, name(a), 486, 1, now=later(now, 3))
    chk("판 중에는 대기열 409", got and got[0] == 409, got)
    # 나가기: 그 사람만 물러난다
    del PUSHED[:]
    rift.leave(b, now=later(now, 3))
    chk("판에서 나가면 그 사람만 (엔진 leave · 남은 사람에게 밀림)", 1 in room.battle.left and b in room.left
        and rift.where(b) is None and room.state == "fighting"
        and any(u == a and p["kind"] == "events" and p["events"][-1]["t"] == "leave" for u, p in PUSHED), PUSHED)
    rift.leave(a, now=later(now, 4))
    chk("  모두 나가면 판을 접는다 (abandoned, 깬 ★ 없음)", room.state == "done" and room.result == "abandoned"
        and db.q1("SELECT result FROM rift_run WHERE id=?", (room.run_id,))["result"] == "abandoned"
        and db.q1("SELECT 1 FROM rift_clear WHERE user_id=? AND legend=486", (a,)) is None, room.result)


def t_result():
    print("[결과 적기 · 시간 초과 · 나간 사람]")
    fresh()
    now = K(16, 15)
    a, b, c = mkuser(), mkuser(), mkuser()
    out = rift.code_create(a, name(a), 486, 1, now=now)
    for u in (b, c):
        rift.code_join(u, name(u), out["code"], now=now)
    rift.code_start(a, now=now)
    room = room_of(a)
    rift.tick(later(now, 1))
    rift.leave(c, now=later(now, 2))
    del PUSHED[:]
    rift.act(a, {"kind": "move", "move": "TACKLE"}, now=later(now, 12.34))
    run = db.q1("SELECT * FROM rift_run WHERE id=?", (room.run_id,))
    ms = json.loads(run["members"])
    chk("판 기록 (전설 · ★ · 사람 · 팀 · 결과 · 초)", run["legend"] == 486 and run["star"] == 1 and run["result"] == "won"
        and abs(run["secs"] - 12.3) < 1e-6 and [m["uid"] for m in ms] == [a, b, c] and ms[2]["left"]
        and ms[0]["damage"] == 1000, dict(run))
    clr = db.q("SELECT user_id, best_secs FROM rift_clear WHERE legend=486 AND star=1 ORDER BY user_id")
    chk("남아 있던 사람만 깬 ★ (나간 사람은 없다)", [r["user_id"] for r in clr] == [a, b], [dict(r) for r in clr])
    chk("서버 첫 클리어 = 이 판", db.q1("SELECT run_id FROM rift_first WHERE legend=486 AND star=1")["run_id"] == room.run_id)
    over = [(u, p) for u, p in PUSHED if p["kind"] == "over"]
    chk("over 를 남은 사람에게 (clear · first · canClaim · nextStar)", sorted(u for u, _p in over) == [a, b]
        and all(p["result"] == "won" and p["clear"] and p["first"] and p["canClaim"] and p["nextStar"] == 2
                for _u, p in over), over)
    st = rift.room_state(a, now=later(now, 30))
    chk("끝난 판도 결과를 볼 때까지 GET room 에", st["room"]["state"] == "done" and st["room"]["clear"]
        and st["room"]["canClaim"], st["room"])
    rift.seen_result(a)
    chk("  seen 뒤에는 404", (refused(rift.room_state, a, now=later(now, 31)) or (0,))[0] == 404)
    room2, _ = play_room([a, b], 486, 1, later(now, 100))
    chk("다시 깨면 가장 빠른 시간만 남는다", db.q1("SELECT best_secs FROM rift_clear WHERE user_id=? AND legend=486"
                                         " AND star=1", (a,))["best_secs"] == 2.0
        and db.q1("SELECT run_id FROM rift_first WHERE legend=486 AND star=1")["run_id"] == room.run_id)
    chk("  두 번째 판은 first 가 아니다", room2.outcome[a]["first"] is False and room2.outcome[a]["new"] is False,
        room2.outcome)
    fresh()
    x, y = mkuser(), mkuser()
    room, _ = play_room([x, y], 486, 1, later(now, 300), win=False)
    rift.tick(later(now, 300 + 241))
    chk("시간이 지나면 timeout - 기록은 남고 깬 ★ 는 없다", room.state == "done" and room.result == "timeout"
        and db.q1("SELECT result FROM rift_run WHERE id=?", (room.run_id,))["result"] == "timeout"
        and db.q1("SELECT 1 FROM rift_clear WHERE user_id=?", (x,)) is None, room.result)
    rift.tick(later(now, 300 + 241 + config.RIFT_KEEP + 5))
    chk("끝난 방은 RIFT_KEEP 뒤 메모리에서 빠진다", room.id not in rift._rooms)


def t_claim_throw():
    print("[잡기 권리 · 볼]")
    fresh()
    now = K(17, 10)
    a, b = mkuser(balls=0), mkuser()
    got = refused(rift.claim, a, 486, 1, now=now)
    chk("안 깬 ★ 로 잡기 → 409", got and got[0] == 409, got)
    got = refused(rift.throw, a, 486, "MASTERBALL", now=now)
    chk("권리 없이 던지기 → 409", got and got[0] == 409 and "권리" in got[1], got)
    give_clear(a, 486, 3)
    out = rift.claim(a, 486, 3, now=now)
    chk("깬 ★3 으로 잡기 권리", out["ok"] and db.q1("SELECT state, star FROM rift_catch WHERE user_id=? AND legend=486",
                                                (a,))["star"] == 3, out)
    got = refused(rift.claim, a, 486, 2, now=now)
    chk("  권리가 있으면 다른 ★ 도 409", got and got[0] == 409 and "권리" in got[1], got)
    got = refused(rift.throw, a, 486, "POKEBALL", now=now)
    chk("볼이 없으면 409", got and got[0] == 409, got)
    mkmon(a, "MAGIKARP", 88, 9, desk=False)
    items.bag_add(a, "ULTRABALL", 1)
    old = rift.P.catch_attempt
    rift.P.catch_attempt = lambda *a_, **k: (False, 2)
    try:
        miss = rift.throw(a, 486, "ULTRABALL", now=now)
    finally:
        rift.P.catch_attempt = old
    chk("놓치면 볼만 빠지고 권리는 그대로 (도망 없음)", not miss["caught"] and miss["shakes"] == 2
        and items.bag_count(a, "ULTRABALL") == 0 and miss.get("message")
        and db.q1("SELECT state FROM rift_catch WHERE user_id=? AND legend=486", (a,))["state"] == "right", miss)
    want = rift.catch_mon(a, 486, 3)
    items.bag_add(a, "MASTERBALL", 1)
    got = rift.throw(a, 486, "MASTERBALL", now=now)
    mon = got.get("mon") or {}
    chk("마스터볼은 늘 잡힌다", got["caught"] and got["shakes"] == 4 and items.bag_count(a, "MASTERBALL") == 0, got)
    chk("  잡은 개체 = 시드로 정한 그 개체 (레벨 = 내 최고 88)", mon.get("species") == want["species"] == "REGIGIGAS"
        and mon.get("ivs") == want["ivs"] and mon.get("nature") == want["nature"] and mon.get("level") == 88
        and not mon.get("held"), mon)
    row = db.q1("SELECT * FROM rift_catch WHERE user_id=? AND legend=486", (a,))
    chk("  rift_catch = caught · pokemon_id", row["state"] == "caught" and row["pokemon_id"] == mon.get("id"), dict(row))
    chk("  도감에 잡음으로", (db.q1("SELECT caught FROM seen WHERE user_id=? AND species='REGIGIGAS'", (a,))
                            or {"caught": 0})["caught"] == 1)
    got = refused(rift.throw, a, 486, "MASTERBALL", now=now)
    chk("이미 잡았으면 409", got and got[0] == 409 and "이미" in got[1], got)
    got = refused(rift.claim, a, 486, 3, now=now)
    chk("  잡은 전설은 다시 권리 409", got and got[0] == 409 and "이미 잡은" in got[1], got)
    give_clear(b, 486, 1)
    rift.claim(b, 486, 1, now=K(31, 12))
    chk("이벤트가 끝나도 하루는 권리를 쓴다", db.q1("SELECT 1 FROM rift_catch WHERE user_id=?", (b,)) is not None)
    got = refused(rift.throw, b, 486, "POKEBALL", now=K(32, 0, 0, 1))
    chk("  그 뒤에는 409", got and got[0] == 409 and "끝났" in got[1], got)
    # 개체 규칙
    same = rift.catch_mon(a, 486, 3, level=50) == rift.catch_mon(a, 486, 3, level=50)
    chk("다시 만들어도 같은 개체 (다시 굴릴 수 없다)", same)
    chk("  사람마다 다르다", rift.catch_mon(a, 486, 5, level=50)["ivs"] != rift.catch_mon(b, 486, 5, level=50)["ivs"]
        or rift.catch_mon(a, 486, 5, level=50)["nature"] != rift.catch_mon(b, 486, 5, level=50)["nature"])
    floors = True
    for star, need in rift.PERFECT.items():
        for u in range(1, 30):
            ivs = rift.catch_mon(u, 150, star, level=50)["ivs"]
            if sum(1 for v in ivs.values() if v == 31) < need:
                floors = False
    chk("개체값 31: ★1·2 셋 · ★3 넷 · ★4·5 다섯 (최소)", floors and rift.PERFECT == {1: 3, 2: 3, 3: 4, 4: 5, 5: 5})
    base = config.SHINY_RATE
    chk("이로치: ★1·2 기본 · ★3 ×2 · ★4 ×4 · ★5 1/20",
        [rift.shiny_rate(s) for s in (1, 2, 3, 4, 5)] == [base, base, base // 2, base // 4, 20])
    shiny = sum(1 for u in range(1, 401) if rift.catch_mon(u, 483, 5, level=50)["shiny"])
    chk("  ★5 는 실제로 1/20 쯤 (400명 중 %d)" % shiny, 5 <= shiny <= 40, shiny)
    old_salt = rift._salt()
    write(secret(salt="다른-소금-열여섯-글자보다-길게-다른"))
    chk("소금이 바뀌면 개체도 바뀐다 (공개 코드로 미리 셀 수 없다)",
        rift.catch_mon(a, 486, 3, level=50)["ivs"] != want["ivs"] or rift.catch_mon(a, 486, 3, level=50)["nature"]
        != want["nature"], old_salt)
    write(secret())


def t_titles():
    print("[★5 첫 클리어 칭호 · 모든 칸 ★5]")
    fresh()
    now = K(26, 11, 5)
    team = [mkuser() for _ in range(4)]
    rest = [mkuser() for _ in range(4)]
    room, _ = play_room(team, 483, 5, now)
    titles = dict((u, set(r["rid"] for r in db.q("SELECT rid FROM user_reward WHERE user_id=? AND kind='title'", (u,))))
                  for u in team + rest)
    chk("★5 서버 첫 클리어 방 모두에게 '균열의 디아루가 정복자'",
        all("rift_483" in titles[u] for u in team) and season.TITLES["rift_483"] == "균열의 디아루가 정복자", titles)
    chk("  칭호를 저절로 달지는 않는다", db.q1("SELECT title FROM users WHERE id=?", (team[0],))["title"] is None)
    room2, _ = play_room(rest, 483, 5, later(now, 60))
    chk("두 번째 ★5 방은 칭호가 없다", not any("rift_483" in set(r["rid"] for r in db.q(
        "SELECT rid FROM user_reward WHERE user_id=?", (u,))) for u in rest))
    four = [mkuser() for _ in range(4)]
    r4, _ = play_room(four, 487, 4, later(now, 120))
    chk("★4 첫 클리어는 칭호가 없다", r4.outcome[four[0]]["first"] and not db.q1(
        "SELECT 1 FROM user_reward WHERE rid LIKE 'rift_%' AND user_id=?", (four[0],)), r4.outcome)
    # 첫 클리어는 한 판만 - 두 방이 거의 같이 끝나도
    fresh()
    g1 = [mkuser() for _ in range(4)]
    g2 = [mkuser() for _ in range(4)]
    r1, _ = play_room(g1, 646, 5, now, win=False)
    r2, _ = play_room(g2, 646, 5, now, win=False)
    r1.battle.over = "won"
    r2.battle.over = "won"
    rift.tick(later(now, 3))
    firsts = db.q("SELECT run_id FROM rift_first WHERE legend=646 AND star=5")
    owners = [u for u in g1 + g2 if db.q1("SELECT 1 FROM user_reward WHERE user_id=? AND rid='rift_646'", (u,))]
    chk("같은 tick 에 두 방이 끝나도 첫 클리어 · 칭호는 한 방만", len(firsts) == 1 and (set(owners) == set(g1)
                                                                    or set(owners) == set(g2)), (firsts, owners))
    chk("  outcome 의 first 도 한 방만", r1.outcome[g1[0]]["first"] != r2.outcome[g2[0]]["first"])
    # 모든 칸 ★5 - 여덟 칸이 다 열려야 (12/30) 얻을 수 있다
    fresh()
    six = [mkuser() for _ in range(4)]
    early = [mkuser() for _ in range(4)]
    for u in six + early:
        for n in (486, 150, 382, 487, 646):
            give_clear(u, n, 5)
    play_room(early, 483, 5, later(now, 300))
    chk("열린 여섯 칸을 다 깨도 남은 칸이 열리기 전이면 아직", not any(db.q1(
        "SELECT 1 FROM user_reward WHERE user_id=? AND rid='rift_all'", (u,)) for u in early))
    late = K(30, 11, 5)
    for u in six:
        for n in (144, 145):
            give_clear(u, n, 5)
    chk("일곱 전설 ★5 로는 아직", db.q1("SELECT 1 FROM user_reward WHERE user_id=? AND rid='rift_all'", (six[0],)) is None)
    play_room(six, 483, 5, later(late, 400))
    chk("여덟 칸 전설 ★5 를 다 깨면 '시간을 되돌린 자'", all(db.q1(
        "SELECT 1 FROM user_reward WHERE user_id=? AND rid='rift_all'", (u,)) for u in six)
        and season.TITLES["rift_all"] == "시간을 되돌린 자")
    rows = rift.title_rows(late)
    chk("칭호 목록 9줄 (여덟 + 시간을 되돌린 자 '여덟 균열') · 이벤트 중 얻을 수 있음", len(rows) == 9
        and all(r[3] for r in rows) and rows[-1][0] == "rift_all" and "여덟 균열" in rows[-1][2], rows)
    chk("  끝나면 '지난 이벤트'", all(not r[3] and "지난" in r[1] for r in rift.title_rows(K(31, 1))))
    from app import achievements
    got = achievements.titles(six[0])
    mine = [t for t in got["titles"] if t["id"].startswith("rift_")]
    chk("  도감 칭호 탭에 오른다 (owned)", len(mine) == 9 and any(t["id"] == "rift_all" and t["owned"] for t in mine),
        mine)


def t_hall():
    print("[첫 클리어 기록 · 도구는 안 보인다]")
    fresh()
    now = K(16, 16)
    a, b = mkuser(), mkuser()
    db.run("UPDATE pokemon SET held='LEFTOVERS' WHERE user_id=?", (a,))
    room, _ = play_room([a, b], 486, 1, now)
    h = rift.hall()
    row = [x for x in h if x["legend"] == 486 and x["star"] == 1]
    blob = json.dumps(h, ensure_ascii=False)
    chk("기록: 사람 · 포켓몬 · 기술 · 초", row and [m["name"] for m in row[0]["members"]] == [name(a), name(b)]
        and row[0]["members"][0]["team"][0]["species"] == "GARCHOMP"
        and row[0]["members"][0]["team"][0]["moves"] and row[0]["members"][0]["team"][0]["moves"][0]["kr"]
        and row[0]["secs"] == 2.0, row)
    chk("  지닌 도구는 어디에도 없다 (기록 · 판 기록 · 게시판 글)", "held" not in blob and "LEFTOVERS" not in blob
        and "LEFTOVERS" not in db.q1("SELECT teams FROM rift_run WHERE id=?", (room.run_id,))["teams"]
        and "먹다남은음식" not in (db.q1("SELECT body FROM board_post WHERE ref='rift:first:486:1'") or {"body": ""})["body"],
        blob[:200])
    post = db.q1("SELECT * FROM board_post WHERE ref='rift:first:486:1'")
    chk("관측소 첫 클리어 글 (포켓몬 이름 · 기술)", post is not None and post["author"] == rift.NPC_NAME
        and deps.dex().name("GARCHOMP") in post["body"], post and post["body"])
    play_room([b, a], 486, 1, later(now, 100))
    chk("  첫 클리어 글은 한 번만", db.q1("SELECT COUNT(*) c FROM board_post WHERE ref LIKE 'rift:first:%'")["c"] == 1)
    out = rift_routes.hall(ctx=ctx(a))
    chk("GET /api/rift/hall", out["hall"] and out["hall"][0]["legend"] == 486)


def t_private():
    print("[비공개 자료: 없음 · 깨짐 · 다시 읽기]")
    fresh()
    u = mkuser()
    remove_file()
    chk("파일이 없으면 준비 중 (ready False)", not rift.ready())
    ov = rift.overview(u, now=K(16, 10))
    chk("  overview 는 200 · '준비 중'", not ov["ready"] and "준비 중" in ov["message"] and not ov["legends"][0]["ready"],
        ov["message"])
    got = refused(rift.queue_join, u, name(u), 486, 1, now=K(16, 10))
    chk("  대기열 409 '준비 중' (500 아님)", got and got[0] == 409 and "준비 중" in got[1], got)
    chk("  me_card 는 카드 (ready False)", rift.me_card(u, now=K(16, 10))["ready"] is False)
    write(secret())
    rift.slots(K(20, 10))                      # 486 · 150 · 382 가 먼저 뽑혀 있고, 그 뒤에 파일이 깨진다
    write(None, raw="{ 깨진 json")
    chk("깨진 JSON → 준비 중", not rift.ready())
    write(secret(salt="짧다"))
    chk("소금이 짧으면 준비 중", not rift.ready())
    write(secret(legends=[legend(486, patterns="틀림"), legend(150, patterns=[{"id": "x"}]), legend(382),
                          legend(999), "글자"],
                 mods={"2026-12-16": [{"kind": "crit_up", "name": "a"}, {"kind": "모르는것", "name": "b"}],
                       "아무날": [{"kind": "crit_up"}]}))
    chk("깨진 전설만 버린다 (엔진 validate_legend 도)", rift.ready() and rift.legend_data(486) is None
        and rift.legend_data(150) is None and rift.legend_data(382) is not None, sorted(rift.data()["legends"]))
    ov = rift.overview(u, now=K(20, 10))
    chk("  그 균열만 '준비 중'", [x["ready"] for x in ov["legends"][:3]] == [False, False, True],
        [x["ready"] for x in ov["legends"]])
    got = refused(rift.queue_join, u, name(u), 486, 1, now=K(20, 10))
    chk("  깨진 균열 대기열 409", got and got[0] == 409 and "준비 중" in got[1], got)
    chk("틀린 기운은 버린다 (validate_mods)", rift.mods_on(K(16, 10)) == [{"kind": "crit_up", "name": "a"}]
        and "아무날" not in rift.data()["mods"], rift.data()["mods"])
    write(secret())
    chk("파일을 고치면 다음 요청에 다시 읽는다 (mtime)", rift.legend_data(486) is not None)
    old = rift.ENGINE
    rift.ENGINE = None
    import builtins
    real = builtins.__import__

    def no_engine(nm, *a, **k):
        if nm == "common" and a and a[2] and "rift_battle" in a[2]:
            raise ImportError("엔진 없음 (검사)")
        return real(nm, *a, **k)
    builtins.__import__ = no_engine
    rift._engine_fail[0] = 0.0
    try:
        ok = rift.ready()
    finally:
        builtins.__import__ = real
        rift.ENGINE = old
        rift._engine_fail[0] = 0.0
    chk("엔진을 못 불러오면 준비 중 (서버는 뜬다)", ok is False)


def t_posts():
    print("[관측소 글]")
    fresh()
    db.run("DELETE FROM board_post WHERE ref LIKE 'rift:%'")
    rift.ensure_posts(K(16, 0, 0, 30), force=True)
    npc = db.q1("SELECT * FROM users WHERE username=?", (rift.NPC_NAME,))
    chk("관측소 계정 (로그인할 수 없다 - 비밀번호 해시가 빔)", npc is not None and len(npc["pw_hash"] or b"") == 0)
    refs = set(r["ref"] for r in db.q("SELECT ref FROM board_post WHERE ref LIKE 'rift:%'"))
    chk("칸이 열리면 뽑힌 전설의 글 (비공개 자료의 boardPost)", refs == set(["rift:slot:1"]), refs)
    rift.ensure_posts(K(16, 1), force=True)
    chk("  두 번 불러도 한 번", db.q1("SELECT COUNT(*) c FROM board_post WHERE ref='rift:slot:1'")["c"] == 1)
    rift.ensure_posts(K(17, 9, 0, 1), force=True)
    chk("예약 글은 때가 되면", db.q1("SELECT 1 FROM board_post WHERE ref='rift:note:1'") is not None)
    rift.ensure_posts(K(18, 0, 1), force=True)
    p = db.q1("SELECT * FROM board_post WHERE ref='rift:slot:2'")
    chk("12/18 둘째 칸 글 (title 이 있으면 그대로)", p is not None and p["title"] == "지어낸 관측 2"
        and p["author"] == rift.NPC_NAME)
    season.SEASON = 7
    db.run("DELETE FROM board_post WHERE ref='rift:slot:2'")
    rift.ensure_posts(K(18, 1), force=True)
    season.SEASON = 8
    chk("시즌 전에는 안 올린다", db.q1("SELECT 1 FROM board_post WHERE ref='rift:slot:2'") is None)
    # 부제(subtitle) 꼴 - 제목은 서버가 '[관측 기록 n] n번째 균열 — 부제' 로 (마지막 칸은 '마지막 균열')
    write(secret(legends=secret()["legends"][:2] + [legend(382, boardPost={"subtitle": "그치지 않는 비",
                                                                         "body": "지어낸 글 3"})]
                 + secret()["legends"][3:7] + [legend(145, boardPost={"subtitle": "번개", "body": "끝 글"})]))
    rift.ensure_posts(K(30, 0, 1), force=True)
    p3 = db.q1("SELECT title FROM board_post WHERE ref='rift:slot:3'")
    p8 = db.q1("SELECT title FROM board_post WHERE ref='rift:slot:8'")
    chk("  부제 꼴: '[관측 기록 3] 세 번째 균열 — 그치지 않는 비' · '[관측 기록 8] 마지막 균열 — 번개'",
        p3 and p3["title"] == "[관측 기록 3] 세 번째 균열 — 그치지 않는 비"
        and p8 and p8["title"] == "[관측 기록 8] 마지막 균열 — 번개", (p3 and p3["title"], p8 and p8["title"]))
    write(secret())
    rift._posts_at[0] = 0.0


def t_me_card():
    print("[me 카드]")
    fresh()
    u = mkuser()
    c = rift.me_card(u, now=K(18, 10, 55))
    chk("카드: 가장 최근 균열 · 집결 5분 전 · 방 없음", c["latest"] == 150 and c["rally"]["nextIn"] == 300
        and not c["rally"]["open"] and c["room"] is None and c["queue"] is False and c["rights"] == 0, c)
    rift.queue_join(u, name(u), 486, 1, now=K(18, 11))
    give_clear(u, 486, 1)
    rift.claim(u, 486, 1, now=K(18, 11))
    c = rift.me_card(u, now=K(18, 11, 1))
    chk("  대기열 · 집결 중 · 잡기 권리 수", c["queue"] and c["rally"]["open"] and c["rights"] == 1, c)
    # 끝난 뒤 하루(잡기 유예): 안 쓴 권리가 있는 사람만 카드 (탭 · 트레이 줄이 남아 볼을 던질 수 있게)
    rift.queue_leave(u, now=K(18, 11, 2))
    c = rift.me_card(u, now=K(31, 9))
    chk("  유예 날: 권리 있으면 카드 (grace · 집결 없음)", c and c.get("grace") and c["rights"] == 1
        and c["rally"] is None and c["room"] is None and not c["queue"], c)
    chk("  유예 날: 권리 없는 사람은 None", rift.me_card(mkuser(), now=K(31, 9)) is None)
    chk("  유예가 끝나면 None", rift.me_card(u, now=K(32, 0)) is None)


def t_routes():
    print("[길 (오늘 날짜로 연 이벤트)]")
    fresh()
    old = config.RIFT_START
    config.RIFT_START = datetime.datetime.now(KST).date().isoformat()
    try:
        a, b = mkuser(), mkuser()
        ov = rift_routes.overview(ctx=ctx(a))
        chk("GET /api/rift: on · 레지기가스 열림 · 팀 3", ov["on"] and ov["legends"][0]["open"] and len(ov["team"]) == 3
            and ov["room"] is None and ov["queue"] is None and "hall" in ov, (ov["on"], ov["message"]))
        out = rift_routes.code_create(rift_routes.PickIn(legend=486, star=1), ctx=ctx(a))
        rift_routes.code_join(rift_routes.CodeIn(code=out["code"]), ctx=ctx(b))
        st = rift_routes.code_start(ctx=ctx(a))
        chk("코드 방 만들기 · 들어가기 · 시작", st["state"] == "fighting", st["state"])
        got = refused(rift_routes.act, rift_routes.ActIn(kind="move", move="TACKLE"), ctx=ctx(a))
        chk("POST /api/rift/act 준비 전 409", got and got[0] == 409, got)
        r = rift_routes.room(since=0, ctx=ctx(b))
        chk("GET /api/rift/room", r["room"]["me"] == 1 and r["events"], r["room"]["me"])
        chk("POST /api/rift/leave", rift_routes.leave(ctx=ctx(b))["left"] == "battle")
        got = refused(rift_routes.claim, rift_routes.PickIn(legend=486, star=1), ctx=ctx(b))
        chk("POST /api/rift/claim 안 깼으면 409", got and got[0] == 409, got)
    finally:
        config.RIFT_START = old


def t_begin_fail():
    print("[판 열기가 터져도]")
    fresh()
    now = K(16, 10)
    a, b = mkuser(), mkuser()
    out = rift.code_create(a, name(a), 486, 1, now=now)
    rift.code_join(b, name(b), out["code"], now=now)
    old = FakeRift.__init__

    def boom(self, *a_, **k):
        raise RuntimeError("엔진이 터졌다 (검사)")
    FakeRift.__init__ = boom
    try:
        st = rift.code_start(a, now=now)
    finally:
        FakeRift.__init__ = old
    chk("엔진이 터지면 방을 접고 사람을 풀어 준다", st["state"] == "done" and st["result"] == "cancelled"
        and rift.where(a) is None and rift.where(b) is None
        and any(u == b and p["kind"] == "over" and p["result"] == "cancelled" for u, p in PUSHED), st["state"])
    chk("  바로 다시 대기열에 선다", rift.queue_join(a, name(a), 486, 1, now=later(now, 1))["queue"]["count"] == 1)


def t_clock_thread():
    print("[시계 스레드]")
    fresh()
    config.RIFT_CLOCK = True
    try:
        rift.start_clock()
        th = rift._clock["thread"]
        chk("start_clock: 이름 rift-clock · 배경 스레드", th is not None and th.is_alive() and th.daemon
            and th.name == "rift-clock")
        rift.start_clock()
        chk("  두 번 불러도 하나", rift._clock["thread"] is th)
        rift.stop_clock()
        th.join(2)
        chk("stop_clock: 멈춘다", not th.is_alive())
    finally:
        config.RIFT_CLOCK = False
        rift.stop_clock()


def main():
    db.init()
    season.SEASON = 8
    write(secret())
    visit.push = lambda uid, payload: PUSHED.append((uid, payload))
    t_gate()
    t_schedule()
    t_draw()
    t_rally()
    t_team()
    t_queue()
    t_high_star()
    t_code()
    t_unlock()
    t_act()
    t_result()
    t_claim_throw()
    t_titles()
    t_hall()
    t_private()
    write(secret())
    t_posts()
    t_me_card()
    t_routes()
    t_begin_fail()
    t_clock_thread()
    print("\n합계  OK %d   FAIL %d" % (OK, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
