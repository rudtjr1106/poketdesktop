# -*- coding: utf-8 -*-
"""랜덤 배틀컵 (시즌 9 이벤트) - 뽑은 여섯 마리로 다른 유저와 실시간으로 겨룬다. 길은 cup_routes.py.

    뽑기 (하루 한 번) -> 순서 정하기 -> 상대 찾기 -> 수락 -> 실시간 1:1 -> 승 · 패
    3패 · 10승 · 포기 · 이벤트 종료면 도전이 끝난다. 무승부 · 접힌 판은 세지 않는다.

뽑기와 세팅은 common/cup.py (순수 계산 - 기술 · 도구를 직접 고르는 규칙도 거기 있다), 판은 live.py 의 kind='cup' 이다 (메가 · Z · 테라 없음, 세 번 잇달아 시간을
넘기면 기권패, 안 나온 상대는 가린다).

## 승패는 끝난 판을 보고 센다

판이 열릴 때 cup_game 에 두 사람 몫을 적어 두고(result 는 비움), 끝난 live_match 를 보고 채운다 (settle). 판이 끝났다는
알림(live.listeners)은 빨리 세는 길일 뿐이다 - 알림은 오류를 삼키고, 아무도 안 돌아와 접힌 판은 알리지도 않는다.
그래서 상태를 묻거나 기다리기 시작할 때마다 안 채운 줄을 마저 센다. 승수는 늘 cup_game 을 세어 낸다.

## 보상

닿은 승수마다 줄 것을 cup_reward 에 하나씩 적고(사람 · 열쇠가 유일) given 을 0 -> 1 로 바꾼 쪽만 준다. 주다가 터지면
0 으로 되돌려 다음에 다시 준다. 그래서 같은 판을 두 번 세거나 두 요청이 겹쳐도 한 번만 나간다.

## 대기열

메모리에 있다 (서버 프로세스 하나 - 독도 · 시간의 균열과 같다). 서버가 다시 뜨면 비고, 도전과 승패는 그대로다.
기다리는 사람이 있을 때만 2초마다 짝을 짓는다 (pair). _lock 을 쥔 채 판을 열지 않는다 - 판이 열리면 live.listeners 가
_on_live 를 부르고, 거기서 다시 _lock 을 잡는다.
"""
import datetime
import json
import os
import random
import threading
import time

from common import cup as C
from common import held as H
from common import pokelogic as P

from . import config, db, deps, eggs, items, live, pvp, season, social, tms, visit

KST = datetime.timezone(datetime.timedelta(hours=9))
KIND = "cup"
SETS_PATH = os.path.join(os.path.dirname(config.POKEDEX_PATH), "cup_sets.json")

# (기다린 초, 그때부터 허용하는 승수 차이). None = 누구나
QUEUE_STEPS = ((0, 0), (20, 1), (60, 3), (120, None))
PAIR_EVERY = 2.0             # 짝을 짓는 간격 (초)
STALE_SEC = 45               # 소켓이 없는 앱이 이만큼 안 물으면 꺼진 것으로 본다
SOCK_GRACE = 10              # 소켓이 끊겨도 이만큼은 켜져 있는 것으로 본다 (앱이 다시 붙는 데 1초 넘게 걸린다)

# 승수 -> [(열쇠, 종류, 무엇, 몇, 이름)]. 열쇠에 {run} 이 있으면 도전마다, 없으면 이벤트 동안 한 번.
REWARDS = {
    3: [("3:{run}", "item", "RARECANDY", 1, "이상한사탕")],
    5: [("5:{run}", "item", "BOTTLECAP", 1, "은색병뚜껑")],
    7: [("7:egg", "egg", "mythical", 1, "환상의 포켓몬 알"),
        ("7:cap", "item", "GOLDBOTTLECAP", 1, "금색병뚜껑"),
        ("7:tm", "item", "RANKTICKETTM", 1, "랜덤 기술머신 뽑기권")],
    10: [("10:egg", "egg", "legendary", 1, "전설의 포켓몬 알"),
         ("10:title", "title", "cup9_clear", 1, "칭호 '%s 완주'" % C.NAME)],
}
CLAIM_KEY = "10:mon"         # 10승 - 뽑은 여섯 마리 중 한 마리 (claim 이 준다)
TITLES = {"cup9_clear": "%s 완주" % C.NAME}
season.TITLES.update(TITLES)

_lock = threading.RLock()
_wait = {}                   # {uid: {"since", "wins", "power"}}
_found = {}                  # {짝 번호: {"a", "b", "at", "ok": set, "keep": {uid: 대기 줄}}}
_in = {}                     # {uid: 짝 번호}
_seen = {}                   # {uid: 마지막으로 물어 온 때 (monotonic)}
_on = {}                     # {uid: 소켓이 붙어 있는 것을 마지막으로 본 때 (monotonic)}
_undo = set()                # 주지 못했는데 되돌리지도 못한 보상 줄 (_give)
_seq = [0]
_timer = [None]
_sets = {"at": None, "data": None}


def reset():
    """검사용: 메모리에 든 것을 비운다."""
    with _lock:
        for d in (_wait, _found, _in, _seen, _on):
            d.clear()


def _now(now=None):
    return now or datetime.datetime.now(datetime.timezone.utc)


def _iso(now=None):
    return _now(now).replace(microsecond=0).isoformat()


def _day(now=None):
    return _now(now).astimezone(KST).date().isoformat()


def _push(uid, payload):
    try:
        visit.push(uid, dict(payload, t="cup"))
    except Exception:                                       # noqa: BLE001
        pass                                 # 못 가도 앱이 다시 묻는다 (state)


def sets():
    """종마다의 세팅 (server/data/cup_sets.json). 파일이 바뀌면 다시 읽는다."""
    at = os.path.getmtime(SETS_PATH)
    if _sets["at"] != at:
        _sets["data"], _sets["at"] = C.load(SETS_PATH), at
    return _sets["data"]


# ---------------------------------------------------------------- 여는 때
def _time(text):
    """'2027-01-05' 나 '2027-01-05T18:00' (KST). 비었거나 못 읽으면 None."""
    try:
        t = datetime.datetime.fromisoformat(str(text).strip())
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=KST)


def window():
    """(여는 때, 닫는 때). 날짜를 안 정했으면 None."""
    s, e = _time(config.CUP_START), _time(config.CUP_END)
    return (s, e) if s and e and s < e else None


def is_open(now=None):
    w = window()
    return bool(w and season.SEASON >= config.CUP_FROM and w[0] <= _now(now) < w[1])


def _claim_until():
    w = window()
    return w[1] + datetime.timedelta(days=config.CUP_CLAIM_DAYS) if w else None


def _need_open(now=None):
    if not is_open(now):
        raise ValueError("지금은 %s 기간이 아닙니다." % C.NAME)


# ---------------------------------------------------------------- 도전
def active(uid):
    return db.q1("SELECT * FROM cup_run WHERE user_id=? AND state='active'", (uid,))


def _mons(run):
    """뽑은 여섯 마리 (공개하는 차례 - 종족값이 낮은 것부터)."""
    return json.loads(run["team"])


def _order(run):
    return json.loads(run["ord"])


def team(uid):
    """판에 나갈 팀 (정한 순서). 진행 중인 도전이 없으면 빈 목록."""
    run = active(uid)
    if not run:
        return []
    mons = _mons(run)
    return [mons[i] for i in _order(run)]


def _fighting(uid):
    """싸우고 있는 실시간 판 (컵이 아니어도). 걸려 있기만 한 초대는 아니다."""
    m = live.my_match(uid)
    return m if m is not None and m["state"] == "fighting" else None


def draw(uid, now=None, rng=None):
    """여섯 마리를 뽑는다 (하루 한 번). 결과는 여기서 정해진다 - 연출을 보다 꺼도 같은 것이 이어서 열린다."""
    settle(uid, now)
    _need_open(now)
    if active(uid):
        raise ValueError("아직 끝나지 않은 도전이 있습니다.")
    mons = C.draw(sets(), deps.dex(), rng or random.SystemRandom())
    cur = db.run("INSERT OR IGNORE INTO cup_run (user_id, day, state, wins, losses, team, ord, opened, started_at)"
                 " VALUES (?,?,'active',0,0,?,?,0,?)",
                 (uid, _day(now), json.dumps(mons), json.dumps(list(range(len(mons)))), _iso(now)))
    if getattr(cur, "rowcount", 1) == 0:
        raise ValueError("오늘은 이미 뽑았습니다. 내일 다시 뽑을 수 있습니다.")
    return active(uid)


def open_card(uid, n):
    """n 장까지 열어 봤다. 줄지 않는다."""
    db.run("UPDATE cup_run SET opened=MAX(opened, MIN(6, ?)) WHERE user_id=? AND state='active'", (int(n), uid))


def reorder(uid, order):
    run = active(uid)
    if not run:
        raise LookupError("진행 중인 도전이 없습니다.")
    order = [int(x) for x in order]
    if sorted(order) != list(range(len(_mons(run)))):
        raise ValueError("여섯 마리의 순서를 모두 정해 주세요.")
    if _fighting(uid):
        raise ValueError("배틀 중에는 순서를 바꿀 수 없습니다.")
    db.run("UPDATE cup_run SET ord=? WHERE id=?", (json.dumps(order), run["id"]))


# ---------------------------------------------------------------- 기술 · 도구 고르기
def _editable(uid, idx, now=None):
    """지금 고칠 수 있는 도전. 못 고치면 까닭."""
    settle(uid, now)
    run = active(uid)
    if not run:
        raise LookupError("진행 중인 도전이 없습니다.")
    if run["opened"] < C.TEAM:
        raise ValueError("뽑은 포켓몬을 모두 열어 주세요.")
    if not 0 <= int(idx) < C.TEAM:
        raise ValueError("여섯 마리 중에서 골라 주세요.")
    if _playing(run) or _fighting(uid):
        raise ValueError("배틀 중에는 기술과 도구를 바꿀 수 없습니다.")
    with _lock:
        if uid in _wait or uid in _in:
            raise ValueError("상대를 찾는 중에는 바꿀 수 없습니다. 먼저 [그만 찾기]를 눌러 주세요.")
    return run


def _moves_for(sp):
    every = tms.all_tms()
    return C.pool(deps.dex(), sp, [every[n]["move"] for n in tms.learnable(sp["num"]) if n in every])


def choices(uid, idx, now=None):
    """한 마리가 고를 수 있는 기술 · 도구와 추천 세팅. 도구의 by 는 지금 지닌 동료의 자리."""
    run = _editable(uid, idx, now)
    mons, idx = _mons(run), int(idx)
    mon, catalog = mons[idx], items.catalog()
    by = dict((m["held"], i) for i, m in enumerate(mons) if m.get("held") and i != idx)
    rec = sets()[mon["species"]]
    return {"idx": idx, "mon": card(mon), "moves": _moves_for(deps.dex().get(mon["species"])),
            "rec": dict((k, rec[k]) for k in ("moves", "items", "evs", "nature")),
            "items": [{"id": k, "kr": items.name_of(k), "note": H.effect_note(k), "group": H.group(k), "by": by.get(k)}
                      for k in C.items_for(catalog, mon["species"], mon["ability"])]}


def build(uid, idx, moves, held, now=None):
    """기술 넷과 도구를 정한다. 성격 · 노력치는 기술에 맞춰 바뀐다 (C.fit). 다음에 열리는 판부터 쓴다."""
    for _try in range(5):
        run = _editable(uid, idx, now)
        mons = _mons(run)
        mon = mons[int(idx)]
        sp = deps.dex().get(mon["species"])
        C.check_moves(deps.dex(), _moves_for(sp), moves)
        C.equip(mons, int(idx), held or None, sets())
        mon["moves"] = list(moves)
        mon["evs"], mon["nature"] = C.fit(deps.dex(), sp, sets()[mon["species"]], moves)
        # 읽은 뒤에 다른 요청이 고쳤으면 다시 - 두 창에서 같이 바꿔도 같은 도구가 둘이 되지 않는다
        cur = db.run("UPDATE cup_run SET team=? WHERE id=? AND team=? AND state='active'",
                     (json.dumps(mons), run["id"], run["team"]))
        if getattr(cur, "rowcount", 1) != 0:
            return
    raise ValueError("잠시 뒤에 다시 시도해 주세요.")


def _end(run, why, now=None):
    db.run("UPDATE cup_run SET state='done', why=?, ended_at=? WHERE id=? AND state='active'", (why, _iso(now), run["id"]))
    with _lock:
        _leave(run["user_id"])


def give_up(uid, now=None):
    settle(uid, now)
    run = active(uid)
    if not run:
        raise LookupError("진행 중인 도전이 없습니다.")
    if _playing(run) or _fighting(uid):
        raise ValueError("배틀 중에는 포기할 수 없습니다.")
    _end(run, "giveup", now)


# ---------------------------------------------------------------- 승패
def _note_game(row, now=None, waited=None):
    """열린 컵 판을 두 사람의 도전에 적는다 (이미 있으면 그대로). waited = {uid: 상대를 찾기까지 기다린 초}."""
    for me, foe in ((row["a_id"], row["b_id"]), (row["b_id"], row["a_id"])):
        run = active(me)
        if run:
            db.run("INSERT OR IGNORE INTO cup_game (run_id, user_id, foe_id, match_id, day, at, waited) VALUES (?,?,?,?,?,?,?)",
                   (run["id"], me, foe, row["id"], _day(now), _iso(now), (waited or {}).get(me)))


def _result(m, uid):
    if m["result"] not in ("a", "b"):
        return "draw" if m["result"] == "draw" else "void"      # void = 접힌 판
    return "win" if m["result"] == live.side_of(m, uid) else "lose"


def _playing(run):
    """아직 결과를 안 적은 판이 있나."""
    return db.q1("SELECT 1 x FROM cup_game WHERE run_id=? AND result IS NULL", (run["id"],)) is not None


def settle(uid, now=None):
    """끝난 판을 마저 세고, 끝난 도전을 닫고, 닿은 보상을 준다. 몇 번을 불러도 같다."""
    for g in db.q("SELECT id, run_id, match_id FROM cup_game WHERE user_id=? AND result IS NULL", (uid,)):
        m = live.get(g["match_id"])
        if m is None or m["state"] == "done":
            db.run("UPDATE cup_game SET result=? WHERE id=? AND result IS NULL",
                   (_result(m, uid) if m else "void", g["id"]))
    run = active(uid)
    if run:
        playing = _playing(run)              # 세기 **전에** 본다 - 그 뒤에 끝난 판은 다음 번에 센다
        n = db.q1("SELECT COALESCE(SUM(result='win'),0) w, COALESCE(SUM(result='lose'),0) l FROM cup_game WHERE run_id=?",
                  (run["id"],))
        w, l = int(n["w"]), int(n["l"])                     # noqa: E741
        if (w, l) != (run["wins"], run["losses"]):
            db.run("UPDATE cup_run SET wins=?, losses=? WHERE id=?", (w, l, run["id"]))
        _reward(uid, run["id"], w, now)
        if w >= C.WIN_MAX:
            _end(run, "clear", now)
        elif l >= C.LOSS_MAX:
            _end(run, "loss", now)
        elif not is_open(now) and not playing:
            _end(run, "over", now)                           # 이벤트가 끝났다 (돌던 판은 다 센 뒤)
    _give(uid, now)


# ---------------------------------------------------------------- 보상
def _reward(uid, run_id, wins, now=None):
    for need, rows in REWARDS.items():
        if wins >= need:
            for key, _kind, _what, _n, _kr in rows:
                db.run("INSERT OR IGNORE INTO cup_reward (user_id, key, run_id, given, at) VALUES (?,?,?,0,?)",
                       (uid, key.format(run=run_id), run_id, _iso(now)))


def _reward_of(key):
    head = key.split(":")[0]
    for k, kind, what, n, kr in REWARDS.get(int(head), ()):
        if k == key or k == head + ":{run}":
            return kind, what, n, kr
    return None


def _put_back():
    for rid in list(_undo):
        try:
            db.run("UPDATE cup_reward SET given=0 WHERE id=? AND given=2", (rid,))
        except Exception:                                   # noqa: BLE001
            return                           # DB 가 아직 잠겨 있다 - 다음에
        _undo.discard(rid)


def _give(uid, now=None):
    """적어 두고 아직 안 준 보상을 준다. **given 을 0 에서 2(주는 중)로 바꾼 쪽만** 주고, 주고 나면 1.
    주지 못하면 0 으로 되돌려 다음에 다시 준다. 2 로 남은 줄은 주다가 서버가 꺼진 것이다 (받았는지 보고 손으로)."""
    _put_back()
    for r in db.q("SELECT id, key FROM cup_reward WHERE user_id=? AND given=0", (uid,)):
        one = _reward_of(r["key"])
        if one is None:
            continue
        cur = db.run("UPDATE cup_reward SET given=2 WHERE id=? AND given=0", (r["id"],))
        if getattr(cur, "rowcount", 1) == 0:
            continue
        kind, what, n, _kr = one
        try:
            if kind == "item":
                items.bag_add(uid, what, n)
            elif kind == "egg":
                eggs.give(uid, what)
            else:
                season.grant(uid, "title", what, 0, equip_if_empty=False, now=_iso(now))
        except Exception as e:                              # noqa: BLE001
            print("[cup] 보상 실패 %s %s: %r" % (uid, r["key"], e))
            _undo.add(r["id"])
            _put_back()
            continue
        try:
            db.run("UPDATE cup_reward SET given=1 WHERE id=?", (r["id"],))
        except Exception as e:                              # noqa: BLE001
            print("[cup] 준 보상을 못 적었다 %s %s: %r" % (uid, r["key"], e))    # 2 로 남는다 - 두 번 주지는 않는다


def _claim_run(uid, now=None):
    """데려갈 한 마리를 아직 안 고른 완주 도전. 이벤트가 끝나고 CUP_CLAIM_DAYS 뒤에는 없다."""
    until = _claim_until()
    if until is None or _now(now) >= until:
        return None
    if db.q1("SELECT 1 x FROM cup_reward WHERE user_id=? AND key=?", (uid, CLAIM_KEY)):
        return None
    return db.q1("SELECT * FROM cup_run WHERE user_id=? AND why='clear' ORDER BY id LIMIT 1", (uid,))


def claim(uid, idx, now=None, rng=None):
    """완주한 도전의 여섯 마리 중 하나를 내 포켓몬으로. 새 포켓몬 번호."""
    run = _claim_run(uid, now)
    if not run:
        raise LookupError("데려갈 수 있는 포켓몬이 없습니다.")
    mons = _mons(run)
    if not 0 <= int(idx) < len(mons):
        raise ValueError("여섯 마리 중에서 골라 주세요.")
    src = mons[int(idx)]
    if src["species"] == config.EVENT_SPECIES:
        raise ValueError("이 포켓몬은 데려갈 수 없습니다. 다른 포켓몬을 골라 주세요.")
    held = db.q1("SELECT COUNT(*) c FROM pokemon WHERE user_id=? AND on_desktop=0", (uid,))["c"]
    if held >= config.BOX_COUNT * config.BOX_SIZE and deps.free_slot(uid) is None:
        raise ValueError("박스가 가득 찼습니다. 자리를 비운 뒤 다시 골라 주세요.")
    rng = rng or random.SystemRandom()
    mon = P.make_pokemon(deps.dex().get(src["species"]), C.LEVEL, rng, shiny_rate=config.SHINY_RATE)
    for s in rng.sample(list(P.STATS), eggs.PERFECT_IVS):
        mon["ivs"][s] = P.IV_MAX
    mon.update(nature=src["nature"], ability=src["ability"], moves=list(src["moves"]), held=None)
    mon["hiddenAbility"] = src["ability"] == (deps.dex().get(src["species"]) or {}).get("hidden")
    # 권리를 먼저 쓴 것으로 적는다 (두 번 눌러도 한 마리)
    cur = db.run("INSERT OR IGNORE INTO cup_reward (user_id, key, run_id, given, at) VALUES (?,?,?,1,?)",
                 (uid, CLAIM_KEY, run["id"], _iso(now)))
    if getattr(cur, "rowcount", 1) == 0:
        raise LookupError("이미 데려갔습니다.")
    try:
        pid = db.insert_mon(uid, mon, _iso(now))
    except Exception:
        db.run("DELETE FROM cup_reward WHERE user_id=? AND key=?", (uid, CLAIM_KEY))
        raise
    slot = deps.free_slot(uid)
    if slot is not None:
        db.run("UPDATE pokemon SET on_desktop=1, slot=? WHERE id=?", (slot, pid))
    else:
        deps.to_box(uid, pid)
    items.mark_seen(uid, src["species"], True, _iso(now))
    return pid


# ---------------------------------------------------------------- 대기열 (아래 _ 함수는 _lock 안에서 부른다)
def _limit(waited):
    out = 0
    for sec, gap in QUEUE_STEPS:
        if waited >= sec:
            out = gap
    return out


def _leave(uid):
    """대기열과 찾은 짝에서 뺀다. 짝이 있었으면 상대의 번호."""
    _wait.pop(uid, None)
    pid = _in.pop(uid, None)
    f = _found.pop(pid, None) if pid else None
    if not f:
        return None
    other = f["b"] if f["a"] == uid else f["a"]
    _in.pop(other, None)
    _wait[other] = f["keep"][other]          # 기다린 시간을 지닌 채 돌아간다
    return other


def _here(uid, t):
    """앱이 켜져 있나: 소켓이 붙어 있거나 방금까지 붙어 있었다. 소켓이 없는 앱은 물어 온 때로."""
    if visit.online(uid):
        _on[uid] = t
        return True
    return t - _on.get(uid, -1e9) <= SOCK_GRACE or t - _seen.get(uid, -1e9) <= STALE_SEC


def _expire(t):
    """수락 시간이 지난 짝을 접고, 오래 기다렸거나 앱을 끈 사람을 뺀다. 알릴 것 [(uid, s, 까닭)]."""
    tell = []
    for pid, f in list(_found.items()):
        if t - f["at"] < config.CUP_ANSWER_SEC:
            continue
        _found.pop(pid, None)
        for u in (f["a"], f["b"]):
            _in.pop(u, None)
            if u in f["ok"]:
                _wait[u] = f["keep"][u]
                tell.append((u, "back", None))
            else:
                tell.append((u, "out", "answer"))
    for u, w in list(_wait.items()):
        late = t - w["since"] >= config.CUP_WAIT_MAX
        if late or not _here(u, t):
            _wait.pop(u, None)
            tell.append((u, "out", "time" if late else "gone"))
    return tell


def _met(uids, now=None):
    """다시 만나면 안 되는 짝 (두 방향 다): 오늘 이미 만났거나, 둘 중 한쪽의 **지금 도전**에서 만났다.
    도전은 며칠에 걸쳐 이어지므로 하루 한 번만으로는 계정 둘이 날마다 한 판씩 져 주어 10승을 채울 수 있다."""
    if not uids:
        return set()
    marks, out = ",".join("?" * len(uids)), set()
    for r in db.q("SELECT g.user_id, g.foe_id FROM cup_game g JOIN cup_run r ON r.id=g.run_id"
                  " WHERE g.user_id IN (%s) AND (g.day=? OR r.state='active')" % marks, tuple(uids) + (_day(now),)):
        out.update(((r["user_id"], r["foe_id"]), (r["foe_id"], r["user_id"])))
    return out


def pair(t=None, now=None):
    """한 바퀴: 시간이 지난 것을 치우고 기다리는 사람을 짝짓는다. 새로 지은 짝 [(a, b)]."""
    t = time.monotonic() if t is None else t
    made = []
    with _lock:
        if not is_open(now):
            tell = [(u, "out", "over") for u in set(_wait) | set(_in)]
            for d in (_wait, _found, _in):
                d.clear()
        else:
            tell = _expire(t)
            line = sorted(_wait, key=lambda u: _wait[u]["since"])
            met, used = _met(line, now), set()
            for i, u in enumerate(line):                     # 오래 기다린 사람부터 - 짝의 조건은 그 사람의 기다린 시간으로
                if u in used:
                    continue
                me, gap = _wait[u], _limit(t - _wait[u]["since"])
                rows = []
                for v in line[i + 1:]:
                    if v in used or (u, v) in met:
                        continue
                    d = abs(_wait[v]["wins"] - me["wins"])
                    if gap is None or d <= gap:
                        rows.append((d, abs(_wait[v]["power"] - me["power"]), _wait[v]["since"], v))
                for _d, _p, _s, v in sorted(rows):
                    if social.blocked_between(u, v):
                        continue
                    _seq[0] += 1
                    pid = _seq[0]
                    _found[pid] = {"a": u, "b": v, "at": t, "ok": set(), "keep": {u: _wait.pop(u), v: _wait.pop(v)}}
                    _in[u] = _in[v] = pid
                    used.update((u, v))
                    made.append((u, v))
                    break
    for u, s, why in tell:
        _push(u, {"s": s, "why": why} if why else {"s": s})
    for u, v in made:
        for x in (u, v):
            _push(x, {"s": "found", "left": config.CUP_ANSWER_SEC})
    return made


def _tick():
    """기다리는 사람이 있는 동안 2초마다 (타이머)."""
    with _lock:
        _timer[0] = None
    try:
        pair()
    except Exception as e:                                  # noqa: BLE001
        print("[cup] 짝짓기 실패: %r" % (e,))
    with _lock:
        busy = bool(_wait or _found)
    if busy:
        _schedule()


def _schedule():
    """짝짓기 타이머를 건다. 이미 걸려 있으면 그대로 (검사는 이것을 바꿔 끼운다)."""
    with _lock:
        if _timer[0] is None:
            _timer[0] = threading.Timer(PAIR_EVERY, _tick)
            _timer[0].daemon = True
            _timer[0].start()


def seek(uid, on, now=None, t=None):
    """상대 찾기를 켠다 / 끈다."""
    t = time.monotonic() if t is None else t
    if not on:
        with _lock:
            other = _leave(uid)
        if other:
            _push(other, {"s": "back"})
        return
    settle(uid, now)
    _need_open(now)
    run = active(uid)
    if not run:
        raise ValueError("먼저 포켓몬을 뽑아 주세요.")
    if run["opened"] < 6:
        raise ValueError("뽑은 포켓몬을 모두 열어 주세요.")
    m = live.my_match(uid)
    if m is not None:                        # 걸려 있는 초대가 있어도 판을 못 연다 (live.open_direct)
        raise ValueError("이미 진행 중인 실시간 배틀이 있습니다." if m["state"] == "fighting"
                         else "실시간 배틀 초대가 걸려 있습니다. 먼저 답하거나 취소해 주세요.")
    power = pvp.team_power(_mons(run))
    with _lock:
        _seen[uid] = t
        if uid not in _wait and uid not in _in:
            _wait[uid] = {"since": t, "wins": run["wins"], "power": power}
    _schedule()


def answer(uid, ok, now=None, t=None):
    """찾은 상대를 받는다 / 안 받는다. 둘 다 받으면 판을 열고 그 행을 돌려준다."""
    t = time.monotonic() if t is None else t
    with _lock:
        f = _found.get(_in.get(uid))
        if not f or t - f["at"] >= config.CUP_ANSWER_SEC:
            raise LookupError("이미 지나간 상대입니다. 다시 찾아 주세요.")
        a, b = f["a"], f["b"]
        if ok:
            f["ok"].add(uid)
            if len(f["ok"]) < 2:
                return None
            _found.pop(_in.pop(a), None)
            _in.pop(b, None)
        else:
            other = _leave(uid)
    if not ok:
        _push(other, {"s": "back"})
        _schedule()
        return None
    try:
        row = live.open_direct(a, b, now, kind=KIND)
    except ValueError:
        for u in (a, b):                     # 사이에 한쪽에 다른 판 · 초대가 걸렸다 - 그쪽은 빠지고, 다른 쪽은 다시 기다린다
            free = live.my_match(u) is None
            if free:
                with _lock:
                    _wait[u] = f["keep"][u]
            _push(u, {"s": "back"} if free else {"s": "out", "why": "live"})
        _schedule()
        return None
    _note_game(row, now, dict((u, int(f["at"] - f["keep"][u]["since"])) for u in (a, b)))
    for u in (a, b):
        _push(u, {"s": "open", "id": row["id"]})
    return row


def _on_live(row):
    """실시간 판이 바뀌었다 (live.listeners). 다른 판이 열렸으면 대기열에서 빼고, 컵 판이 끝났으면 바로 센다."""
    if not row:
        return
    cup_match = live.kind_of(row) == KIND
    if row["state"] == "fighting" and not cup_match:
        for u in (row["a_id"], row["b_id"]):
            with _lock:
                had = u in _wait or u in _in
                other = _leave(u)
            if had:
                _push(u, {"s": "out", "why": "live"})
            if other:
                _push(other, {"s": "back"})
    elif row["state"] == "done" and cup_match:
        for u in (row["a_id"], row["b_id"]):
            settle(u)
            _push(u, {"s": "sync"})


def _decorate(row, out):
    """끝난 컵 판의 답에 그 판을 치른 도전의 기록을 싣는다 (결과 창의 '6승 1패 · 7승까지 1승')."""
    if live.kind_of(row) != KIND or row["state"] != "done":
        return
    uid = row["%s_id" % out["me"]]
    settle(uid)
    run = db.q1("SELECT r.* FROM cup_game g JOIN cup_run r ON r.id=g.run_id WHERE g.match_id=? AND g.user_id=?", (row["id"], uid))
    if run:
        out["cup"] = {"wins": run["wins"], "losses": run["losses"], "state": run["state"], "why": run["why"],
                      "next": next((n for n in sorted(REWARDS) if n > run["wins"]), None)}


if _on_live not in live.listeners:
    live.listeners.append(_on_live)
if _decorate not in live.decorators:
    live.decorators.append(_decorate)


# ---------------------------------------------------------------- 보여주기
def card(mon):
    """화면에 줄 뽑은 포켓몬 하나."""
    dex = deps.dex()
    sp = dex.get(mon["species"])
    return {"species": mon["species"], "num": sp["num"], "name": sp["kr"], "gen": sp.get("gen"), "grade": C.grade(sp),
            "typeIds": list(sp["types"]), "types": [dex.type_name(x) for x in sp["types"]],
            "nature": mon["nature"], "evs": dict(mon["evs"]), "ability": mon["ability"], "abilityKr": dex.ability_name(mon["ability"]),
            "held": mon.get("held"), "heldKr": items.name_of(mon["held"]) if mon.get("held") else None,
            "canClaim": mon["species"] != config.EVENT_SPECIES,
            "moves": [{"key": m, "kr": dex.move_name(m), "type": (dex.move(m) or {}).get("type"),
                       "power": (dex.move(m) or {}).get("power")} for m in mon["moves"]]}


def _queue_view(uid, t):
    with _lock:
        w, f = _wait.get(uid), _found.get(_in.get(uid))
        out = {"waiting": len(_wait) + len(_in), "seek": None, "found": None}
        if w:
            out["seek"] = {"waited": int(t - w["since"]), "max": config.CUP_WAIT_MAX}
        if f:
            other = f["b"] if f["a"] == uid else f["a"]
            left = config.CUP_ANSWER_SEC - (t - f["at"])
            if left > 0:                     # 상대가 누구인지는 싣지 않는다 - 이름 보고 골라 받지 못하게
                out["found"] = {"left": int(left + 0.999), "accepted": uid in f["ok"], "foeWins": f["keep"][other]["wins"]}
            elif uid in f["ok"]:             # 받은 사람은 다음 바퀴(_expire)에 대기열로 돌아간다 - 그 사이도 찾는 중이다
                out["seek"] = {"waited": int(t - f["keep"][uid]["since"]), "max": config.CUP_WAIT_MAX}
        return out


def rewards_view(uid, run_id=None):
    have = set(r["key"] for r in db.q("SELECT key FROM cup_reward WHERE user_id=?", (uid,)))
    out = []
    for need, rows in sorted(REWARDS.items()):
        keys = [k.format(run=run_id or 0) for k, _a, _b, _c, _d in rows]
        names = [kr for _k, _a, _b, _c, kr in rows]
        if need == C.WIN_MAX:
            names.insert(1, "뽑은 포켓몬 1마리")
        out.append({"wins": need, "names": names, "once": "{run}" not in rows[0][0], "got": all(k in have for k in keys)})
    return out


def state(uid, now=None, t=None):
    """탭이 그릴 것 전부. 물을 때마다 끝난 판을 마저 센다."""
    t = time.monotonic() if t is None else t
    settle(uid, now)
    with _lock:
        _seen[uid] = t
    on, w, run = is_open(now), window(), active(uid)
    last = run or db.q1("SELECT * FROM cup_run WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,))
    today = bool(db.q1("SELECT 1 x FROM cup_run WHERE user_id=? AND day=?", (uid, _day(now))))
    kst = _now(now).astimezone(KST)
    midnight = (kst + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    out = {"name": C.NAME, "open": on, "from": w[0].isoformat() if w else None, "until": w[1].isoformat() if w else None,
           "winMax": C.WIN_MAX, "lossMax": C.LOSS_MAX, "level": C.LEVEL,
           "canDraw": on and not run and not today, "fighting": _fighting(uid) is not None,
           "nextDrawIn": int((midnight - kst).total_seconds()) if today and not run else 0,
           "odds": dict((k, {"n": n, "rate": rate}) for k, (n, rate) in C.odds(sets(), deps.dex()).items()),
           "run": None, "claim": None, "rewards": rewards_view(uid, last["id"] if last else None)}
    if last:
        mons, n = _mons(last), last["opened"] if last["state"] == "active" else 6
        out["run"] = {"id": last["id"], "state": last["state"], "why": last["why"], "wins": last["wins"],
                      "losses": last["losses"], "opened": n, "order": _order(last), "size": len(mons),
                      "team": [card(m) for m in mons[:n]],     # 아직 안 연 것은 싣지 않는다
                      # 연출에 쓸 다음 카드 - 앱이 이것으로 한 장을 틀고 open 을 부른다
                      "next": card(mons[n]) if n < len(mons) else None}
    c = _claim_run(uid, now)
    if c:
        out["claim"] = {"team": [card(m) for m in _mons(c)], "until": _claim_until().isoformat()}
    out.update(_queue_view(uid, t))
    return out


def me_card(uid, now=None):
    """/api/me 에 싣는 짧은 것. 기간 밖이면 None (데려갈 포켓몬이 남은 사람은 유예 동안 있다)."""
    if not is_open(now):
        until = _claim_until()
        if until is None or not window()[1] <= _now(now) < until or not _claim_run(uid, now):
            return None
        return {"name": C.NAME, "open": False, "claim": True}
    run = active(uid)
    q = _queue_view(uid, time.monotonic())
    return {"name": C.NAME, "open": True, "until": window()[1].isoformat(), "active": bool(run),
            "wins": run["wins"] if run else 0, "losses": run["losses"] if run else 0,
            "seek": bool(q["seek"]), "found": q["found"], "claim": bool(_claim_run(uid, now))}


def title_rows(now=None):
    """도감 탭 '칭호' 목록 (id, 묶음, 조건, 지금 얻을 수 있나). 열리기 전에는 안 보인다."""
    w = window()
    if not w or season.SEASON < config.CUP_FROM or _now(now) < w[0]:
        return []
    on = is_open(now)
    return [("cup9_clear", C.NAME if on else "지난 이벤트 (다시 얻을 수 없음)", "%s에서 %d승으로 완주하기" % (C.NAME, C.WIN_MAX), on)]
