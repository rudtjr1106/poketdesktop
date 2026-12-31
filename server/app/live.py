# -*- coding: utf-8 -*-
"""실시간 1:1 배틀 — 초대·수락·진행·기록.

친구끼리 **둘 다 접속한 채로** 두는 판이다. 지금까지의 유저 배틀은 매칭
순간 서버가 판 전체를 돌려 로그로 남기는 비동기였고(pvp + party_battle),
그건 상대가 자고 있어도 붙을 수 있어야 해서 그대로 둔다.

## 흐름

    a 가 친구를 고른다      state=invited, 60초 안에 답이 없으면 만료
    b 가 수락한다           그 순간 양쪽 팀을 읽어 판을 연다 (state=fighting)
    번갈아가 아니라 동시    둘 다 고르면 그 턴이 진행된다 (live_battle)
    끝나면                  양쪽 전적에 한 줄씩. **상금도 점수도 없다.**

**팀은 수락하는 순간 읽는다.** 초대할 때 읽으면 그 사이에 팀을 바꿔
유리하게 만들 수 있다. 랭크 팀을 등록했으면 그 팀, 아니면 바탕화면
파티다(pvp.ranked_team - 전설 제한도 그대로 걸린다). 레벨은 양쪽 다
config.LIVE_LEVEL 로 맞춘다.

## 시계가 없다

서버에 따로 도는 시계가 없다. 제한 시간이 지났는지는 **요청이 올 때** 본다
(tick). 배틀 창이 열려 있는 동안 1~2초마다 물어보므로, 한쪽이 창을 닫고
사라져도 남은 쪽의 폴링이 턴을 넘긴다.

## 겹친 요청

둘이 같은 판을 동시에 두드린다. 상태를 바꾸는 곳은 rev 로 잠그고, 부딪히면
다시 읽어서 얹는다 (레이드의 choose 와 같은 까닭).
"""
import datetime
import json
import re
import random

from common import double_battle as DB2
from common import illusion as IL
from common import live_battle as LB

from . import config, db, deps, pvp, social

# 고른 것을 적다가 상대와 부딪혔을 때 다시 해보는 횟수.
ACT_TRIES = 5

# 판이 바뀔 때마다(열렸다 · 턴이 돌았다 · 끝났다) 불리는 함수들. 길드 친선전(friendly.py)이 여기에
# 걸어 두고 구경하는 사람들에게 밀어 준다. 받는 쪽에서 난 오류로 판이 깨지면 안 된다.
listeners = []
# 싸우는 사람에게 줄 판(public)에 덧붙이는 함수들 (row, out). 길드 친선전이 '관전 N명' 을 얹는다.
decorators = []


def _emit(mid):
    if not listeners:
        return
    row = get(mid)
    for fn in list(listeners):
        try:
            fn(row)
        except Exception:                                   # noqa: BLE001
            pass


def _poke(uid, s, mid):
    """그 사람 앱에 '실시간 배틀이 바뀌었다' 를 민다 (놀러 가기 소켓 - 앱이 켜져 있는 동안 늘 붙어 있다).

    판 자체는 싣지 않는다. 받은 앱은 GET /api/live 를 한 번 물어 그 답대로 띄운다 - 그래서 앱이 판을
    읽는 길은 하나뿐이다. 예전에는 친구 탭을 열어 둔 사람마다 4초에 한 번씩 물었다 (거의 언제나 '없음').

        ask       초대가 왔다 (받는 사람)
        open      받았다 - 판이 열렸다 (건 사람)
        declined  거절했다 (건 사람)
        gone      건 사람이 거둬들였다 (받는 사람)

    못 가도 판은 그대로다 - 소켓이 잠깐 끊겨 있었으면 앱이 다시 붙을 때 한 번 묻고, 그것도 놓치면
    90초 동기화(/api/me 의 live)가 받친다 (config.LIVE_INVITE_SEC 가 그보다 넉넉한 까닭).
    """
    try:
        from . import visit
        visit.push(uid, {"t": "live", "s": s, "id": mid})
    except Exception:                                       # noqa: BLE001
        pass                                 # 알림이 못 갔다고 판이 깨지면 안 된다


def _now(now=None):
    return now or datetime.datetime.now(datetime.timezone.utc)


def _iso(now=None):
    return _now(now).replace(microsecond=0).isoformat()


def _name(uid):
    r = db.q1("SELECT username FROM users WHERE id=?", (uid,))
    return r["username"] if r else "?"


# ---------------------------------------------------------------- 찾기
def get(mid):
    return db.q1("SELECT * FROM live_match WHERE id=?", (mid,))


def kind_of(row):
    """어떤 판인가: 'live'(친구 · 길드) / 'champion'(챔피언리그 - 독도). 칸이 없는 옛 DB 는 live."""
    try:
        return (row["kind"] if "kind" in row.keys() else None) or "live"
    except (KeyError, IndexError, TypeError):
        return "live"


def fmt_of(row):
    """판의 형식: 'single'(1:1) / 'double'(편마다 두 마리 - 독도, 11/25). 칸이 없는 옛 DB 는 single."""
    try:
        return (row["fmt"] if "fmt" in row.keys() else None) or "single"
    except (KeyError, IndexError, TypeError):
        return "single"


def turn_sec(fmt):
    return config.LIVE_TURN_SEC_DOUBLE if fmt == "double" else config.LIVE_TURN_SEC


def side_of(row, uid):
    """이 사람이 a 인가 b 인가. 참가자가 아니면 None."""
    if row["a_id"] == uid:
        return "a"
    if row["b_id"] == uid:
        return "b"
    return None


def my_match(uid):
    """지금 걸려 있거나 싸우고 있는 판."""
    return db.q1(
        "SELECT * FROM live_match WHERE (a_id=? OR b_id=?)"
        " AND state IN ('invited','fighting') ORDER BY id DESC LIMIT 1",
        (uid, uid))


def recent(uid):
    """끝났는데 아직 결과를 안 본 판. 마지막 일격을 넣지 않은 쪽도 봐야 한다."""
    return db.q1(
        "SELECT * FROM live_match WHERE state='done'"
        " AND ((a_id=? AND a_seen=0) OR (b_id=? AND b_seen=0))"
        " AND result IN ('a','b','draw') ORDER BY id DESC LIMIT 1", (uid, uid))


def current(uid):
    """화면에 보여 줄 판. 진행 중인 것, 없으면 아직 안 본 결과."""
    return my_match(uid) or recent(uid)


EXPIRE_EVERY = 5                 # 초 - 이만큼에 한 번만 접는다 (expire_old)
_expired = {"at": None}


def expire_old(now=None):
    """답 없는 초대와 아무도 안 돌아오는 판을 접는다.

    **EXPIRE_EVERY 초에 한 번만** (11/24 부하 줄이기): /api/live 요청마다(분당 140번 남짓) UPDATE 두 개를 돌렸다.
    초대는 LIVE_INVITE_SEC, 판은 LIVE_TTL 이 지나야 접히니 몇 초 늦어도 다르지 않다. 시각은 _now(now) 로 잰다 -
    검사가 now 를 앞으로 주면 그대로 접힌다 (뒤로 가도 접는다).
    """
    t = _now(now)
    last = _expired["at"]
    if last is not None and 0 <= (t - last).total_seconds() < EXPIRE_EVERY:
        return
    _expired["at"] = t
    cut = (_now(now) - datetime.timedelta(seconds=config.LIVE_INVITE_SEC)) \
        .replace(microsecond=0).isoformat()
    db.run("UPDATE live_match SET state='done', result='expired', updated_at=?"
           " WHERE state='invited' AND created_at < ?", (_iso(now), cut))
    cut = (_now(now) - datetime.timedelta(seconds=config.LIVE_TTL)) \
        .replace(microsecond=0).isoformat()
    db.run("UPDATE live_match SET state='done', result='expired', updated_at=?"
           " WHERE state='fighting' AND updated_at < ?", (_iso(now), cut))


# ---------------------------------------------------------------- 초대
def _same_guild(a, b):
    """둘이 같은 길드인가 (길드 친선전 - 친구가 아니어도 걸 수 있다)."""
    ra = db.q1("SELECT guild_id FROM guild_member WHERE user_id=?", (a,))
    rb = db.q1("SELECT guild_id FROM guild_member WHERE user_id=?", (b,))
    return bool(ra and rb and ra["guild_id"] == rb["guild_id"])


def can_invite(uid, other):
    """지금 저 친구에게 걸 수 있나. 안 되면 까닭."""
    if uid == other:
        return "자기 자신과는 싸울 수 없습니다."
    if not db.q1("SELECT 1 x FROM users WHERE id=?", (other,)):
        return "그런 트레이너가 없습니다."
    if not social.is_friend(uid, other) and not _same_guild(uid, other):
        return "친구나 같은 길드원끼리만 실시간 배틀을 할 수 있습니다."
    if social.blocked_between(uid, other):
        return "이 트레이너와는 싸울 수 없습니다."
    if not social.is_online(other):
        return "상대가 지금 접속해 있지 않습니다. 실시간 배틀은 둘 다 켜 있어야 합니다."
    if my_match(uid):
        return "이미 진행 중인 실시간 배틀이 있습니다."
    if my_match(other):
        return "상대가 다른 배틀을 하고 있습니다."
    if not pvp.ranked_team(uid):
        return "데리고 다니는 포켓몬이 없습니다."
    if not pvp.ranked_team(other):
        return "상대가 데리고 다니는 포켓몬이 없습니다."
    # 같은 도구는 한 팀에 한 마리 (2.0.2) - 초대하는 사람만 막는다. 상대의 겹침으로 막으면 상대 도구가 새고, 상대는
    # 그 사실을 모른다 - 받는 쪽은 판에서만 뺀다 (_team)
    why = pvp.held_why(pvp.ranked_team(uid), "랭크 팀" if pvp.team_ids(uid) else "바탕화면 파티")
    if why:
        return why
    return None


def invite(uid, other, now=None):
    """실시간 배틀을 건다. 상대가 수락하면 그때 판이 열린다."""
    expire_old(now)
    why = can_invite(uid, other)
    if why:
        raise ValueError(why)
    cur = db.run(
        "INSERT INTO live_match (a_id, b_id, a_name, b_name, state, rev,"
        " events, turn, created_at, updated_at)"
        " VALUES (?,?,?,?,'invited',0,'[]',0,?,?)",
        (uid, other, _name(uid), _name(other), _iso(now), _iso(now)))
    _poke(other, "ask", cur.lastrowid)
    return get(cur.lastrowid)


def team_of(uid, kind="live"):
    """이 판에서 쓰는 팀 (레벨을 맞추기 전). 챔피언리그(독도) 판은 독도 팀 (2.5.8, 게시판 #858 - 없으면 랭크 팀),
    그 밖(친구 · 길드 친선전)은 랭크 팀 (없으면 바탕화면 파티)."""
    if kind == "champion":
        from . import champion
        return champion.team(uid)
    if kind == "cup":                        # 랜덤 배틀컵 (시즌 9) - 뽑은 여섯 마리. DB 의 포켓몬이 아니라 id 가 없다
        from . import cup
        return cup.team(uid)
    return pvp.ranked_team(uid)


def team_label(uid, kind="live"):
    if kind == "champion":
        from . import champion
        return champion.team_label(uid)
    if kind == "cup":
        return "뽑은 파티"
    return "랭크 팀" if pvp.team_ids(uid) else "바탕화면 파티"


def _team(uid, kind="live"):
    """이 사람이 이 판에서 쓸 팀. 레벨은 맞춘다. 같은 도구는 앞의 한 마리만 지닌 셈으로 (2.0.2 - 받는 사람이나
    초대한 뒤에 도구를 바꾼 사람은 그 자리에서 막을 수 없어서 판에서만 뺀다, pvp.SAME_HELD_MAX)."""
    return [LB.leveled(m, config.LIVE_LEVEL) for m in pvp.strip_held(team_of(uid, kind))[0]]


def accept(uid, mid, now=None):
    """초대를 받는다. **여기서 양쪽 팀을 읽고 판을 연다.**"""
    row = get(mid)
    if not row or row["b_id"] != uid:
        raise LookupError("그런 초대가 없습니다.")
    if row["state"] != "invited":
        raise ValueError("이미 끝난 초대입니다.")
    a_team, b_team = _team(row["a_id"], kind_of(row)), _team(row["b_id"], kind_of(row))
    fmt = fmt_of(row)
    need = 2 if fmt == "double" else 1           # 더블은 두 마리가 나와야 한다
    if len(a_team) < need or len(b_team) < need:
        db.run("UPDATE live_match SET state='done', result='cancelled',"
               " updated_at=? WHERE id=? AND state='invited'", (_iso(now), mid))
        raise ValueError("양쪽 다 포켓몬이 두 마리 이상 있어야 합니다." if fmt == "double"
                         else "양쪽 다 데리고 다니는 포켓몬이 있어야 합니다.")
    engine = DB2.DoubleBattle if fmt == "double" else LB.LiveBattle
    lb = engine(deps.dex(),
                (row["a_id"], row["a_name"], a_team),
                (row["b_id"], row["b_name"], b_team),
                rng=random.Random(), max_turns=config.LIVE_MAX_TURNS)
    if kind_of(row) == "cup":
        # 랜덤 배틀컵: 전원 같은 조건이라 메가 · Z · 테라가 없다. 자리를 비우면 기권패, 안 나온 상대는 가린다
        lb.timeout_max = config.CUP_TIMEOUT_MAX
        lb.mask = True
    else:
        # 메가진화 (시즌 3): 두 사람 각자 관장 8곳이면 키스톤
        from . import mega
        lb.keystone["me"] = mega.has_keystone(row["a_id"])
        lb.keystone["foe"] = mega.has_keystone(row["b_id"])
        # Z기술 (시즌 4) · 테라스탈 (2.5.0): 조건은 키스톤과 같다
        from . import gimmick
        lb.zring = gimmick.flags(row["a_id"], row["b_id"])
        lb.bt.zring = lb.zring
        lb.tera_orb = gimmick.orbs(row["a_id"], row["b_id"])
        lb.bt.tera_orb = lb.tera_orb
    ev = lb.start()
    cur = db.run(
        "UPDATE live_match SET state='fighting', data=?, events=?, turn=0,"
        " rev=rev+1, deadline=?, updated_at=? WHERE id=? AND rev=? AND state='invited'",
        (json.dumps(lb.dump()), json.dumps(ev), _deadline(now, fmt), _iso(now),
         mid, row["rev"]))
    if getattr(cur, "rowcount", 1) == 0:
        return get(mid)                      # 사이에 만료됐다
    _emit(mid)
    return get(mid)


def invite_kind(uid, other, kind, now=None, fmt="single"):
    """친구 · 길드 조건 없이 초대 줄만 놓는다 (챔피언리그의 직접 도전 - 참가 자격은 champion.py 가 본다).

    수락 · 거절 · 진행은 보통 초대와 같다 (answer -> accept). 부르는 쪽이 둘 다 다른 판이 없는지 봤어야 한다.
    fmt = 'double' 이면 더블배틀로 열린다 (11/25).
    """
    expire_old(now)
    cur = db.run(
        "INSERT INTO live_match (a_id, b_id, a_name, b_name, state, rev,"
        " events, turn, created_at, updated_at, kind, fmt)"
        " VALUES (?,?,?,?,'invited',0,'[]',0,?,?,?,?)",
        (uid, other, _name(uid), _name(other), _iso(now), _iso(now), kind, fmt))
    return get(cur.lastrowid)


def open_direct(a, b, now=None, kind="live", fmt="single"):
    """초대·수락을 거치지 않고 둘 사이에 바로 판을 연다 (길드 친선전: '상대 구함' 을 누가 받았다 ·
    챔피언리그: 기다리던 두 사람이 만났다 - kind='champion').

    친구가 아니어도 된다 - 같은 길드에서 한쪽이 상대를 구했고 다른 쪽이 받았다. 나머지 조건은
    초대와 같다 (서로 막지 않았고, 둘 다 다른 판이 없고, 둘 다 팀이 있다). 안 되면 ValueError.
    """
    expire_old(now)
    if a == b:
        raise ValueError("자기 자신과는 싸울 수 없습니다.")
    if social.blocked_between(a, b):
        raise ValueError("이 트레이너와는 싸울 수 없습니다.")
    if my_match(a) or my_match(b):
        raise ValueError("이미 진행 중인 실시간 배틀이 있습니다.")
    if not team_of(a, kind) or not team_of(b, kind):
        raise ValueError("둘 다 데리고 다니는 포켓몬이 있어야 합니다.")
    cur = db.run(
        "INSERT INTO live_match (a_id, b_id, a_name, b_name, state, rev,"
        " events, turn, created_at, updated_at, kind, fmt)"
        " VALUES (?,?,?,?,'invited',0,'[]',0,?,?,?,?)",
        (a, b, _name(a), _name(b), _iso(now), _iso(now), kind, fmt))
    return accept(b, cur.lastrowid, now)


def answer(uid, mid, ok, now=None):
    """수락(ok=True) 또는 거절. 건 사람이 부르면 취소다."""
    row = get(mid)
    if not row or side_of(row, uid) is None:
        raise LookupError("그런 초대가 없습니다.")
    if row["state"] != "invited":
        raise ValueError("이미 끝난 초대입니다.")
    if ok:
        if row["b_id"] != uid:
            raise ValueError("받은 사람만 수락할 수 있습니다.")
        # 수락하는 사람도 그 자리에서 누른다 - 같은 도구가 겹치면 막고 알린다 (2.0.2, 친선전 받기와 같다). 초대는 그대로
        # 둔다 (앱이 까닭을 보여 준 뒤 거절로 정리한다). 초대한 뒤 도구를 바꾼 건 사람은 판에서만 뺀다 (_team)
        why = pvp.held_why(team_of(uid, kind_of(row)), team_label(uid, kind_of(row)))
        if why:
            raise ValueError(why)
        out = accept(uid, mid, now)
        # 건 사람에게 '판이 열렸다'. 챔피언리그 판은 champion.py 가 따로 알린다 (s=match).
        if out and out["state"] == "fighting" and kind_of(row) == "live":
            _poke(row["a_id"], "open", mid)
        return out
    what = "cancelled" if row["a_id"] == uid else "declined"
    cur = db.run("UPDATE live_match SET state='done', result=?, updated_at=?,"
                 " a_seen=1, b_seen=1 WHERE id=? AND state='invited'",
                 (what, _iso(now), mid))
    if getattr(cur, "rowcount", 1) and kind_of(row) == "live":
        if what == "cancelled":
            _poke(row["b_id"], "gone", mid)
        else:
            _poke(row["a_id"], "declined", mid)
    return get(mid)


def _deadline(now=None, fmt="single"):
    return (_now(now) + datetime.timedelta(seconds=turn_sec(fmt))) \
        .replace(microsecond=0).isoformat()


def old_app(row, uid, now=None):
    """더블을 모르는 앱(GET /api/live 에 double=1 이 없다)이 더블 판을 물었다 (11/25).

    걸려 온 초대면 **그 자리에서 거절로 접는다** - 옛 앱은 더블 판을 그릴 수 없고, 그냥 두면 건 사람이 초대가
    만료될 때까지 기다린다. 까닭(reason='old_app')을 적어 두면 champion 이 건 사람에게 알린다. 그 밖(진행 중 ·
    내가 건 초대)은 건드리지 않는다. 어느 쪽이든 옛 앱에는 판을 안 준다 (None).
    """
    if row["state"] == "invited" and row["b_id"] == uid:
        cur = db.run("UPDATE live_match SET state='done', result='declined', reason='old_app', updated_at=?,"
                     " a_seen=1, b_seen=1 WHERE id=? AND state='invited'", (_iso(now), row["id"]))
        if getattr(cur, "rowcount", 1):
            _emit(row["id"])
    return None


# ---------------------------------------------------------------- 진행
def _load(row):
    engine = DB2.DoubleBattle if fmt_of(row) == "double" else LB.LiveBattle
    return engine.load(deps.dex(), json.loads(row["data"]))


def _save(row, lb, ev, now=None):
    """판을 적는다. rev 가 어긋나면 아무것도 안 하고 False."""
    cur = db.run(
        "UPDATE live_match SET data=?, events=?, turn=?, state=?, result=?,"
        " reason=?, rev=rev+1, deadline=?, updated_at=? WHERE id=? AND rev=?",
        (json.dumps(lb.dump()), json.dumps(ev), lb.turn,
         "done" if lb.over else "fighting", lb.result, lb.reason,
         None if lb.over else _deadline(now, fmt_of(row)), _iso(now), row["id"], row["rev"]))
    ok = getattr(cur, "rowcount", 1) != 0
    if ok and lb.over:
        _record(row, lb, now)
    if ok:
        _emit(row["id"])
    return ok


def act(uid, kind, value, now=None, mega=False, z=False, tera=False, step=None):
    """이번 턴에 할 것을 적는다. 둘 다 모이면 그 자리에서 턴이 돈다.

    더블 판은 kind='picks', value=[두 마리 몫] 으로 한 번에 보낸다 (메가 · Z · 테라는 그 안에 적는다).
    step = 앱이 **보고 고른 걸음** (판의 step). 주면 지금 걸음과 같을 때만 받는다 - 제한 시간에 서버가 턴을 넘긴 뒤
    도착한 선택이 다음 턴의 것으로 들어가지 않게 (더블 창이 보낸다. 안 주면 예전처럼 그대로 받는다).

    **부딪히면 다시 해본다** - 둘이 같은 판을 동시에 두드리므로, rev 가
    어긋났다고 그대로 거절하면 상대가 먼저 눌렀다는 이유로 내 선택이 사라진다.
    """
    for _ in range(ACT_TRIES):
        row = my_match(uid)
        if not row or row["state"] != "fighting":
            raise LookupError("진행 중인 실시간 배틀이 없습니다.")
        lb = _load(row)
        who = side_of(row, uid)
        if step is not None and kind != "forfeit" and int(step) != int(lb.step):
            raise ValueError("그사이 턴이 넘어갔습니다. 다시 골라 주세요.")
        lb.choose(who, kind, value, mega=mega, z=z, tera=tera)
        ev = None
        if lb.ready():
            ev = lb.resolve()
        if _save(row, lb, ev if ev is not None else json.loads(row["events"]), now):
            return get(row["id"])
    raise RuntimeError("상대가 먼저 움직였습니다. 다시 불러오세요.")


def tick(row, now=None):
    """제한 시간이 지났으면 턴을 돌린다. 요청이 올 때마다 본다."""
    if not row:
        return row
    if row["state"] == "invited":
        born = row["created_at"]
        if born and _iso(now) > _add(born, config.LIVE_INVITE_SEC):
            db.run("UPDATE live_match SET state='done', result='expired',"
                   " updated_at=? WHERE id=? AND state='invited'", (_iso(now), row["id"]))
            return get(row["id"])
        return row
    if row["state"] != "fighting" or not row["deadline"]:
        return row
    if _now(now) < datetime.datetime.fromisoformat(row["deadline"]):
        return row
    lb = _load(row)
    if lb.over:
        return row
    ev = lb.resolve()
    _save(row, lb, ev, now)
    return get(row["id"])


def _add(iso, seconds):
    try:
        t = datetime.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso
    return (t + datetime.timedelta(seconds=seconds)).replace(microsecond=0).isoformat()


# ---------------------------------------------------------------- 기록
def _record(row, lb, now=None):
    """양쪽 전적에 한 줄씩. **상금도 점수도 없다** (사용자가 정했다).

    두 번 쓰지 않게 이미 있는지 보고 넣는다 - rev 로 막혀 있지만, 전적이
    두 줄이 되면 사용자가 바로 알아챈다.
    """
    # **먼저 찍고 그다음에 쓴다.** 두 요청이 겹쳐도 한 번만 들어간다.
    cur = db.run("UPDATE live_match SET recorded=1 WHERE id=? AND recorded=0",
                 (row["id"],))
    if getattr(cur, "rowcount", 1) == 0:
        return
    if kind_of(row) == "cup":
        # 컵의 승패는 cup_game 에만 남는다. 여기 적으면 랭크의 상대 고르기(pvp._last_met)가 최근 만난 사람으로 읽는다
        return
    for who in ("a", "b"):
        uid = row["%s_id" % who]
        foe = row["%s_id" % ("b" if who == "a" else "a")]
        foe_name = row["%s_name" % ("b" if who == "a" else "a")]
        me, other = lb.side(who), lb.side("b" if who == "a" else "a")
        db.run(
            "INSERT INTO battle_record (user_id, foe_id, foe_name, kind, result,"
            " rating, delta, reward, turns, my_left, foe_left, lead, foe_lead,"
            " match_id, started, ended_at, rp, rp_delta)"
            " VALUES (?,?,?,'live',?,0,0,0,?,?,?,?,?,NULL,?,?,0,0)",
            (uid, foe, foe_name, lb.outcome(who) or "draw", lb.turn,
             lb.left(who), lb.left("b" if who == "a" else "a"),
             me.team[0].name if me.team else "",
             other.team[0].name if other.team else "",
             1 if who == "a" else 0, _iso(now)))


def mark_seen(uid, now=None):
    """끝난 판의 결과를 화면에 알렸다."""
    db.run("UPDATE live_match SET a_seen=1 WHERE a_id=? AND state='done'", (uid,))
    db.run("UPDATE live_match SET b_seen=1 WHERE b_id=? AND state='done'", (uid,))


def unseen(uid):
    r = db.q1("SELECT COUNT(*) c FROM live_match WHERE state='done'"
              " AND result IN ('a','b','draw')"
              " AND ((a_id=? AND a_seen=0) OR (b_id=? AND b_seen=0))", (uid, uid))
    return (r["c"] if r else 0) or 0


# ---------------------------------------------------------------- 보여주기
def public(row, uid, now=None):
    """그 사람 시점의 판. 없으면 None."""
    if not row:
        return None
    who = side_of(row, uid)
    if who is None:
        return None
    foe = "b" if who == "a" else "a"
    out = {"id": row["id"], "state": row["state"], "rev": row["rev"],
           "turn": row["turn"], "me": who, "mine": row["a_id"] == uid,
           "foeId": row["%s_id" % foe], "foeName": row["%s_name" % foe],
           "level": config.LIVE_LEVEL, "turnSec": turn_sec(fmt_of(row)),
           "inviteSec": config.LIVE_INVITE_SEC,
           "kind": kind_of(row),                           # champion = 챔피언리그 (독도)
           "fmt": fmt_of(row)}                             # double = 더블배틀 (11/25)
    if row["state"] == "invited":
        out["inviteLeft"] = max(0, int((
            datetime.datetime.fromisoformat(_add(row["created_at"],
                                                 config.LIVE_INVITE_SEC))
            - _now(now)).total_seconds()))
        # 이 판에서 내가 쓰는 팀의 이름 (게시판 #1136 - 실시간 배틀이 바탕화면 파티가 아니라 랭크 팀으로 싸운다는 걸
        # 몰라서, 설정한 파티가 안 나온다고 신고했다. 친구 탭의 '배틀' 은 바탕화면 파티라 더 헷갈린다).
        # 초대 · 수락 창이 적는다. 초대 중일 때만 싣는다 - 싸우는 동안 묻는 길에는 쓸 데가 없다.
        try:
            out["myTeam"] = team_label(uid, kind_of(row))
        except Exception:                                   # noqa: BLE001
            pass
    if row["data"]:
        lb = _load(row)
        # **step 은 turn 과 다르다.** 교체는 턴을 안 올리므로, 화면이 turn 만
        # 보면 상대가 다음 포켓몬을 내보낸 것을 못 알아챈다.
        out["step"] = lb.step
        out["battle"] = lb.view(who)
        out["events"] = lb.events_for(who, json.loads(row["events"] or "[]"))
        if row["deadline"] and row["state"] == "fighting":
            out["deadlineIn"] = max(0, int((
                datetime.datetime.fromisoformat(row["deadline"])
                - _now(now)).total_seconds()))
    if row["state"] == "done":
        out["result"] = row["result"]
        out["reason"] = row["reason"]
        if row["result"] in ("a", "b", "draw"):
            out["outcome"] = ("draw" if row["result"] == "draw"
                              else ("win" if row["result"] == who else "lose"))
    for fn in list(decorators):
        try:
            fn(row, out)
        except Exception:                                   # noqa: BLE001
            pass
    return out


SPECTATE_MON = ("species", "num", "name", "level", "hp", "maxhp", "status", "shiny", "tint",
                "fainted", "mega", "tera", "teraKr")                       # 테라스탈한 타입 (2.5.0)
SPECTATE_EVENT = ("t", "who", "target", "text", "move", "moveType", "cat", "hp", "maxhp", "damage",
                  "crit", "eff", "slot", "status", "num", "newName", "to", "result",
                  "base", "z",                                # Z기술 (시즌 4)
                  "transform",                                # 변신한 모습 번호 (1.12.1)
                  "look", "label",                            # 배틀 중 폼의 도트 번호·이름, 원시회귀 (1.13)
                  "charge", "carry", "stay",                  # 두 턴 기술의 첫 턴 - 숨는·모으는 연출 (2.0)
                  "type", "typeKr")                           # 테라스탈한 타입 (2.5.0)
_RECALL = re.compile(r"^(?:상대는 )?(.+?)(?:, 돌아와!| 을\(를\) 불러들였다!)$")


def spectate_mon(m):
    """구경꾼에게 줄 포켓몬. 일루전으로 둔갑했으면 **그 겉모습을 이름 · 번호 칸에 그대로** 싣는다 (2.6.3) - 구경꾼도
    본가처럼 속고, 옛 앱(2.6.2)의 구경 화면도 둔갑한 모습을 그린다 (disguise 칸을 몰라도)."""
    m = IL.shown(m or {})
    return dict((k, m.get(k)) for k in SPECTATE_MON)


def spectate_event(e, one):
    """구경꾼에게 줄 일 하나의 마무리 (one = SPECTATE_EVENT 만 고른 것). 일루전이 풀린 일은 옛 앱도 아는 '모습이 바뀌는
    글'(look · label - 배틀 중 폼과 같은 길)로 바꿔 준다 - 구경 화면이 진짜 모습으로 갈아입는다 (2.6.3)."""
    if e.get("t") == "switch" and isinstance(e.get("mon"), dict):
        one["mon"] = spectate_mon(e["mon"])
    elif e.get("t") == "illusion":
        one["t"] = "msg"
        one["look"] = (e.get("mon") or {}).get("num")
        one["label"] = "일루전이 풀렸다!"
    return one


def _neutral(e, who, names):
    """배틀의 글은 a 쪽 시점이다 ('가랏!', '상대는 ...', '상대 피카츄 의 ...'). 구경꾼이 읽을 글로 바꾼다."""
    t, text = e.get("t"), e.get("text") or ""
    me = names.get(who) or "?"
    if t == "intro":
        return "%s 님과 %s 님의 승부!" % (names["a"], names["b"])
    if t == "switch" and isinstance(e.get("mon"), dict):
        return "%s: 가랏! %s!" % (me, IL.shown(e["mon"]).get("name") or "?")     # 일루전이면 둔갑한 이름 (2.6.3)
    if t == "recall":
        m = _RECALL.match(text)
        return "%s: %s, 돌아와!" % (me, m.group(1)) if m else text.replace("상대 ", "")
    if t == "over":
        return ""                        # 누가 이겼는지는 화면이 판의 결과를 보고 적는다
    return text.replace("상대 ", "")


def spectate(row):
    """구경하는 사람에게 줄 판의 겉모습 - **누구 편도 아니다** (a, b 그대로).

    지금 나와 있는 포켓몬과 체력, 남은 마릿수, 방금 일어난 일. 기술 목록·지닌 도구·벤치의
    포켓몬은 싣지 않는다 (참가자만 아는 것). 판이 아직 안 열렸으면 None.
    """
    if not row or not row["data"]:
        return None
    lb = _load(row)
    if fmt_of(row) == "double":
        # 더블 판은 아직 관전하지 않는다 (바탕화면 장면이 1:1 이다). 누가 붙었고 몇 마리 남았는지만.
        done = row["state"] == "done"
        return {"id": row["id"], "rev": row["rev"], "turn": lb.turn, "step": lb.step, "fmt": "double",
                "a": {"id": row["a_id"], "name": lb.side("a").name, "left": lb.left("a"), "size": len(lb.side("a").team)},
                "b": {"id": row["b_id"], "name": lb.side("b").name, "left": lb.left("b"), "size": len(lb.side("b").team)},
                "events": [], "over": bool(lb.over or done), "result": row["result"] if done else None}

    def side(who):
        p = lb.side(who)
        m = lb.view_mon(p.mon, False)
        return {"id": row["%s_id" % who], "name": p.name, "left": len(p.alive_slots()),
                "size": len(p.team), "mon": spectate_mon(m)}

    def seat(v):                         # 일은 a 쪽 기준(me/foe)으로 적혀 있다
        return {"me": "a", "foe": "b"}.get(v, v)
    events = []
    names = {"a": lb.side("a").name, "b": lb.side("b").name}
    for e in json.loads(row["events"] or "[]"):
        if not isinstance(e, dict):
            continue
        one = dict((k, e[k]) for k in SPECTATE_EVENT if k in e)
        for k in ("who", "target"):
            if k in one:
                one[k] = seat(one[k])
        if isinstance(one.get("text"), str):
            one["text"] = _neutral(e, one.get("who"), names)
        events.append(spectate_event(e, one))
    done = row["state"] == "done"
    return {"id": row["id"], "rev": row["rev"], "turn": lb.turn, "step": lb.step,
            "a": side("a"), "b": side("b"), "events": events, "over": bool(lb.over or done),
            "result": row["result"] if done else None}


def me_card(uid, now=None):
    """/api/me 에 얹는 짧은 안내. 폴링을 새로 두지 않으려고 여기 싣는다.

    **질의는 두 번이다** (진행 중인 판, 안 본 결과). 실시간 배틀은 상대가
    기다리고 있으므로 90초마다 오는 동기화로라도 알려야 한다.
    """
    row = my_match(uid)
    out = {"unseen": unseen(uid)}
    if not row:
        return out if out["unseen"] else None
    out["id"] = row["id"]
    out["state"] = row["state"]
    out["kind"] = kind_of(row)
    out["fmt"] = fmt_of(row)
    out["foeName"] = row["b_name"] if row["a_id"] == uid else row["a_name"]
    # 걸려온 초대인가 (내가 답해야 하는가)
    out["invited"] = row["state"] == "invited" and row["b_id"] == uid
    return out
