# -*- coding: utf-8 -*-
"""시간의 균열 (시즌 8 전설 이벤트) — 서버 쪽 본체. 길은 rift_routes.py, 판(게이지 · 패턴)은 common/rift_battle.py.

설계 design-notes/2026-12-13-rift-raid.md ('일정' · '판 규칙' · '보상' · '만드는 꼴' · '계약').

## 일정 (KST)

첫 균열은 config.RIFT_START 00:00 에 열리고 RIFT_EVERY 일마다 하나씩, RIFT_SLOTS(8) 칸이 열린다. 연 균열은 이벤트가
끝날 때(시작 + RIFT_DAYS)까지 열려 있다.

**어떤 전설이 나올지는 칸이 열리는 순간 정한다** (12/13 사용자 "전부 랜덤"). 비공개 자료의 후보(전설마다 패턴 갈래
하나 이상 - tools/rift_gen.py 가 랜덤으로 만들고 tools/rift_calibrate.py 가 체력을 맞춘 것) 중에서, 앞 칸에 나온
전설을 빼고 전설 하나 · 그 갈래 하나를 SystemRandom 으로 뽑아 rift_slot 에 적는다 (ensure_drawn). 그 전에는 화면에도
'???' 로만 나간다. config.RIFT_ORDER 를 주면 그 차례로 연다 (검사 · 로컬 시험). 집결 시각(RIFT_RALLY 시, RIFT_RALLY_MIN 분)에만 ★4 · ★5 가 열린다 (4명).
시즌 문: season.SEASON >= config.RIFT_FROM (부를 때마다 본다 - import 때 복사하지 않는다).

## 비공개 자료

**패턴의 실제 내용 · 날마다의 기운 · 관측소 글은 저장소에 없다.** 운영 볼륨의 config.RIFT_DIR/rift.json 에만 있다:

    {"salt": "16글자 이상", "npc": "게시판 계정 이름 (없으면 균열 관측소)",
     "legends": [{"num", "v"?, "name", "moves"?, "patterns": [...], "hp"?, "level"?,
                  "boardPost"?: {"subtitle", "body"} | {"title", "body"} | 글}, ...],   같은 num 의 갈래(v)가 여럿이어도 된다
     "mods": {"YYYY-MM-DD": [{"kind", "name", "params"}, ...]},
     "posts": [{"ref": "rift:...", "at": "KST 시각", "title", "body"}, ...]}

mtime · 크기가 바뀌면 다시 읽는다 (아르케 secrets 와 같다) - 이미 뽑힌 전설의 체력 · 패턴도 파일만 올려 고친다.
전설 항목은 엔진의 validate_legend 로, 기운은 validate_mods 로 본다. 깨진 전설은 버린다 - 그 균열만 '준비 중'.
파일이 없거나 소금이 짧거나 엔진을 못 불러오면 이벤트 전체가 '준비 중' 이다 (500 아님).

## 판은 메모리에

서버는 프로세스 하나라 판을 메모리에 들고 **시계 스레드 하나**가 10Hz 로 모든 방을 민다 (fishing._push_loop 선례).
방마다 잠금(room.lock)이 있고 기술 누르기(act)는 그 잠금 안에서 바로 적용한다. 화면으로는 /ws/visit 로 민다
({"t": "rift", "kind": ...}). 서버가 다시 뜨면 진행 중인 판은 사라진다 (결과 없음).

잠금 차례: room.lock -> _lock 은 되지만 **_lock 을 쥔 채 room.lock 을 잡지 않는다** (거꾸로 잡으면 서로 기다린다).

## 보상

깬 ★ 는 rift_clear. 그 전설을 아직 안 잡았으면 '이 ★ 로 잡기' (claim -> rift_catch 'right') 뒤 볼을 던진다 (throw).
개체는 사람 · 전설 · ★ 와 비밀 소금으로 정한다 - 다시 열어도 같은 개체 (레벨만 그때 내 최고 레벨). 전설 · ★ 마다
서버 첫 클리어 (rift_first, 먼저 넣은 판). ★5 첫 클리어 방에는 칭호, 모든 칸의 전설 ★5 를 다 깨면 칭호.
"""
import collections
import datetime
import hashlib
import io
import itertools
import json
import os
import random
import threading
import time

from fastapi import HTTPException

from common import pokelogic as P
from common import raid_battle as RB

from . import config, db, deps, season, visit

KST = datetime.timezone(datetime.timedelta(hours=9))
UTC = datetime.timezone.utc

STARS = (1, 2, 3, 4, 5)
HIGH_STAR = 4                  # 이 ★ 부터 집결 시각에만 · 4명이 다 차야
PERFECT = {1: 3, 2: 3, 3: 4, 4: 5, 5: 5}     # 잡는 전설의 개체값 31 개수
SALT_MIN = 16
POST_EVERY = 30                # 관측소 글을 이만큼(초)에 한 번만 본다 (프로세스 안)
NPC_NAME = "균열 관측소"
CODE_CHARS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"      # 불러 주는 코드라 0/O · 1/I/L 은 뺐다 (raid 와 같다)
CODE_LEN = 6
LOG_KEEP = 400                 # 방마다 들고 있는 일 묶음 수 (소켓이 없는 앱이 since 로 받아 간다)
HARD_CAP = 900.0               # 엔진이 안 끝내도 이만큼(초) 지나면 시간 초과로 접는다 (울타리)
CATCH_TURN = 1                 # 볼 배율의 '턴' (퀵볼은 첫 턴이 아니다, 타이머볼은 1턴)
MISS = ["앗! 포켓몬이 튀어나와버렸다!", "이런! 포켓몬이 볼에서 나와버렸다!",
        "아앗! 조금만 더 하면 잡을 수 있었는데!", "아깝다! 다 잡았다고 생각했는데!"]

HIDDEN = "???"                 # 아직 안 열린 칸의 이름
ORDINAL = ["첫", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열"]
COUNT_KR = {6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉", 10: "열"}
_RNG = random.SystemRandom()

# 칭호: 전설마다 'rift_<번호>' 는 후보를 읽을 때 붙인다 (_titles_sync - 어떤 전설이 나올지 모르니 후보 모두).
TITLES = {"rift_all": "시간을 되돌린 자"}
season.TITLES.update(TITLES)

# 검사가 가짜 엔진(모듈 꼴: RiftBattle · validate_legend · validate_mods)을 꽂는다. None 이면 common.rift_battle.
ENGINE = None


# ---------------------------------------------------------------- 시계
def _now(now=None):
    """지금 (UTC, 마이크로초까지 - 판의 초를 잰다)."""
    return now if now is not None else datetime.datetime.now(UTC)


def _iso(t):
    return t.astimezone(UTC).replace(microsecond=0).isoformat()


def _day(now):
    return now.astimezone(KST).date().isoformat()


def _parse_kst(s):
    """시간대가 없으면 KST 로 읽는다 (운영자가 손으로 적는 값)."""
    try:
        t = datetime.datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None
    return (t if t.tzinfo else t.replace(tzinfo=KST)).astimezone(UTC)


def season_open():
    """시즌 문. 시즌 번호를 그때그때 본다 (fishing.is_open 과 같다)."""
    return season.SEASON >= config.RIFT_FROM


def season_text():
    return "시간의 균열은 시즌 %d 부터 열립니다." % config.RIFT_FROM


def _start():
    try:
        y, m, d = (int(x) for x in str(config.RIFT_START).split("-")[:3])
        return datetime.datetime(y, m, d, tzinfo=KST).astimezone(UTC)
    except (TypeError, ValueError):
        print("[rift] POKET_RIFT_START 를 읽지 못해 2026-12-16 으로 봅니다: %r" % (config.RIFT_START,))
        return datetime.datetime(2026, 12, 16, tzinfo=KST).astimezone(UTC)


def event_window():
    s = _start()
    return s, s + datetime.timedelta(days=config.RIFT_DAYS)


def in_window(now):
    s, e = event_window()
    return s <= now < e


# ---------------------------------------------------------------- 균열 칸 (열릴 때 뽑는다)
def slot_count():
    return max(1, int(config.RIFT_SLOTS))


def slot_opens(i):
    """i 번째 칸(1 부터)이 열리는 때."""
    return _start() + datetime.timedelta(days=(int(i) - 1) * config.RIFT_EVERY)


def drawn():
    """{칸: (도감 번호, 갈래)} - 이미 뽑은 칸만."""
    return dict((int(r["slot"]), (int(r["num"]), str(r["v"] or ""))) for r in db.q("SELECT slot, num, v FROM rift_slot"))


def _forced():
    out = []
    for x in str(config.RIFT_ORDER or "").split(","):
        try:
            out.append(int(x))
        except ValueError:
            pass
    return out


_draw_lock = threading.Lock()


def ensure_drawn(now=None):
    """열릴 때가 된 칸 중 아직 안 뽑은 칸을 뽑는다 (앞 칸부터). 비공개 자료가 없으면 뽑지 않는다 - 그 칸은 '준비 중'
    이다가 자료가 오면 그때 뽑힌다. 뽑힌 전설은 바뀌지 않는다 (rift_slot)."""
    now = _now(now)
    if not season_open() or not ready():
        return
    s, e = event_window()
    if now < s:
        return
    cands = data()["legends"]
    if not cands:
        return
    with _draw_lock:
        have = drawn()
        for i in range(1, slot_count() + 1):
            if i in have:
                continue
            o = slot_opens(i)
            if o > now or o >= e:
                break
            used = set(n for n, _ in have.values())
            left = sorted(n for n in cands if n not in used)
            if not left:
                print("[rift] %d번째 칸에 뽑을 후보가 없습니다 (후보 %d)" % (i, len(cands)))
                break
            force = _forced()
            num = force[i - 1] if len(force) >= i and force[i - 1] in left else _RNG.choice(left)
            v = _RNG.choice(sorted(cands[num]))
            db.run("INSERT INTO rift_slot (slot, num, v, drawn_at) VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                   (i, num, v, _iso(now)))
            have = drawn()
            print("[rift] %d번째 균열이 열렸습니다 (후보 %d 중)" % (i, len(left)))


def slots(now=None):
    """칸마다 {slot, opens, num(안 열렸으면 None), v}. 열릴 때가 된 칸은 여기서 뽑힌다."""
    now = _now(now)
    ensure_drawn(now)
    have = drawn()
    out = []
    for i in range(1, slot_count() + 1):
        num, v = have.get(i, (None, None))
        o = slot_opens(i)
        if o > now:
            num, v = None, None
        out.append({"slot": i, "opens": o, "num": num, "v": v})
    return out


def opened_nums(now=None):
    return [x["num"] for x in slots(now) if x["num"] is not None]


def slot_of(num):
    for i, (n, _) in drawn().items():
        if n == int(num):
            return i
    return None


def opens_at(num):
    """그 전설이 열린 때 (뽑힌 칸의 열림). 아직 안 뽑혔으면 None."""
    i = slot_of(num)
    return slot_opens(i) if i is not None else None


def name_of(num):
    try:
        num = int(num)
    except (TypeError, ValueError):
        return None
    try:
        got = deps.dex().name(num)
        if got:
            return got
    except Exception:                                           # noqa: BLE001
        pass
    d = _cache.get("data")
    for leg in ((d or {}).get("legends", {}).get(num) or {}).values():
        if leg.get("name"):
            return leg["name"]
    return str(num)


def _titles_sync(nums):
    new = dict(("rift_%d" % n, "균열의 %s 정복자" % name_of(n)) for n in nums)
    TITLES.update(new)
    season.TITLES.update(new)


def _kst_text(t):
    k = t.astimezone(KST)
    return "%d월 %d일 %d시" % (k.month, k.day, k.hour)


def closed_text(now):
    s, e = event_window()
    if now < s:
        return "시간의 균열은 %s에 열립니다." % _kst_text(s)
    if now >= e:
        return "시간의 균열 이벤트는 끝났습니다."
    return None


def _rally_spans(now):
    """now 앞뒤의 집결 창들 [(시작, 끝)] (어제 · 오늘 · 내일)."""
    base = now.astimezone(KST).replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    for dd in (-1, 0, 1):
        day = base + datetime.timedelta(days=dd)
        for h in config.RIFT_RALLY:
            lo = (day + datetime.timedelta(hours=h)).astimezone(UTC)
            out.append((lo, lo + datetime.timedelta(minutes=config.RIFT_RALLY_MIN)))
    out.sort()
    return out


def rally_now(now):
    """지금 열린 집결 창 (시작, 끝) 또는 None. 이벤트 창 안에서만."""
    if not in_window(now):
        return None
    for lo, hi in _rally_spans(now):
        if lo <= now < hi:
            return lo, hi
    return None


def next_rally(now):
    """다음 집결 창의 시작 (지금 열려 있으면 그다음 것). 이벤트가 끝나면 None."""
    s, e = event_window()
    probe = max(now, s - datetime.timedelta(seconds=1))
    for _ in range(3):
        for lo, _hi in _rally_spans(probe):
            if lo > now and s <= lo < e:
                return lo
        probe += datetime.timedelta(days=2)
    return None


def rally_card(now):
    cur = rally_now(now)
    nxt = next_rally(now)
    return {"hours": list(config.RIFT_RALLY), "minutes": config.RIFT_RALLY_MIN, "open": cur is not None,
            "endsIn": int((cur[1] - now).total_seconds()) if cur else None,
            "next": _iso(nxt) if nxt else None, "nextIn": int((nxt - now).total_seconds()) if nxt else None}


# ---------------------------------------------------------------- 엔진
_engine_fail = [0.0]


def engine():
    """판 엔진 모듈 (RiftBattle · validate_legend · validate_mods). 못 불러오면 None - 이벤트는 '준비 중'.
    **늦게 불러온다** - 엔진 파일이 아직 없어도 서버는 뜬다."""
    if ENGINE is not None:
        return ENGINE
    if _engine_fail[0] and time.monotonic() - _engine_fail[0] < 60:
        return None
    try:
        from common import rift_battle
        return rift_battle
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 엔진(common/rift_battle)을 불러오지 못했습니다 - '준비 중': %r" % (e,))
        _engine_fail[0] = time.monotonic()
        return None


def _problems(fn, x):
    """검사 함수의 답을 문제 목록으로. 답의 꼴은 [] / None / True = 괜찮음, 목록 · 글 · False = 문제, 예외 = 문제."""
    if fn is None:
        return []
    try:
        got = fn(x)
    except Exception as e:                                      # noqa: BLE001
        return [str(e) or repr(e)]
    if got is None or got is True:
        return []
    if got is False:
        return ["올바르지 않습니다"]
    if isinstance(got, str):
        return [got] if got.strip() else []
    if isinstance(got, (list, tuple)):
        return [str(p) for p in got]
    return []


# ---------------------------------------------------------------- 비공개 자료
_cache = {"key": None, "data": None}
_cache_lock = threading.Lock()


def _path():
    return os.path.join(config.RIFT_DIR, "rift.json")


def _levels_ok(lv):
    if isinstance(lv, bool):
        return False
    if isinstance(lv, int):
        return 1 <= lv <= 100
    if isinstance(lv, list):
        return bool(lv) and all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= 100 for x in lv)
    if isinstance(lv, dict):
        return all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= 100 for x in lv.values())
    return False


def _clean(raw, E):
    """rift.json 을 앞으로 쓸 모양으로 거른다. 틀린 것은 버리고 로그에 적는다 (전설 하나가 깨지면 그 균열만 '준비 중')."""
    if not isinstance(raw, dict):
        print("[rift] rift.json 이 dict 가 아닙니다")
        return None
    out = {"salt": str(raw.get("salt") or ""), "npc": str(raw.get("npc") or "").strip() or NPC_NAME,
           "legends": {}, "mods": {}, "posts": []}
    legs = raw.get("legends")
    seq = list(legs.values()) if isinstance(legs, dict) else (legs if isinstance(legs, list) else [])
    if legs is not None and not isinstance(legs, (dict, list)):
        print("[rift] legends 가 목록이 아닙니다")
    for leg in seq:
        if not isinstance(leg, dict):
            print("[rift] 전설 항목이 dict 가 아니라 버립니다")
            continue
        try:
            num = int(leg.get("num"))
        except (TypeError, ValueError):
            print("[rift] 번호(num)가 없는 전설 항목을 버립니다")
            continue
        try:
            sp = deps.dex().get(num)
        except Exception:                                       # noqa: BLE001
            sp = None
        if not sp or not sp.get("legendary"):
            print("[rift] 도감의 전설이 아닌 %s 을(를) 버립니다" % num)
            continue
        probs = []
        if not isinstance(leg.get("patterns"), list):
            probs.append("patterns 가 목록이 아닙니다")
        if "moves" in leg and not (isinstance(leg["moves"], list) and all(isinstance(m, str) for m in leg["moves"])):
            probs.append("moves 는 기술 열쇠 목록이어야 합니다")
        if "level" in leg and not _levels_ok(leg["level"]):
            probs.append("level 은 1~100 (숫자 · ★ 차례 목록 · {★: 레벨})")
        bp = leg.get("boardPost")
        if bp is not None and not isinstance(bp, (dict, str)):
            probs.append("boardPost 는 {subtitle, body} · {title, body} 또는 글")
        if not probs:
            probs = _problems(getattr(E, "validate_legend", None), leg)
        if probs:
            print("[rift] 전설 %d 자료를 버립니다 (그 균열은 준비 중): %s" % (num, "; ".join(probs)))
            continue
        v = str(leg.get("v") or "")
        out["legends"].setdefault(num, {})[v] = dict(leg, num=num, v=v, name=str(leg.get("name") or sp.get("kr") or num))
    mods = raw.get("mods")
    if mods is not None and not isinstance(mods, dict):
        print("[rift] mods 가 {날짜: [...]} 꼴이 아닙니다")
        mods = {}
    for day, lst in (mods or {}).items():
        try:
            datetime.date.fromisoformat(str(day))
        except ValueError:
            print("[rift] 기운 날짜 %r 을(를) 읽지 못해 버립니다" % (day,))
            continue
        if not isinstance(lst, list):
            print("[rift] %s 기운이 목록이 아니라 버립니다" % day)
            continue
        good = [m for m in lst if isinstance(m, dict) and str(m.get("kind") or "")]
        check = getattr(E, "validate_mods", None)
        probs = _problems(check, good)
        if probs or len(good) != len(lst):
            keep = [m for m in good if not _problems(check, [m])]
            print("[rift] %s 기운에서 틀린 것을 버립니다 (%d -> %d): %s"
                  % (day, len(lst), len(keep), "; ".join(probs)))
            good = keep
        out["mods"][str(day)] = good
    posts = raw.get("posts")
    for p in (posts if isinstance(posts, list) else []):
        if isinstance(p, dict) and str(p.get("ref") or "").startswith("rift:") and str(p.get("body") or "").strip() \
                and _parse_kst(p.get("at")) is not None:
            out["posts"].append(p)
        else:
            print("[rift] 예약 글 하나를 버립니다 (ref 는 rift: 로 · at · body)")
    return out


def data():
    """rift.json (거른 dict) 또는 None. **mtime · 크기가 바뀌면 다시 읽는다** (엔진이 바뀌어도 - 검사가 꽂는다)."""
    path = _path()
    try:
        st = os.stat(path)
    except OSError:
        return None
    E = engine()
    key = (path, st.st_mtime_ns, st.st_size, id(E))
    fresh = False
    with _cache_lock:
        if _cache["key"] == key:
            return _cache["data"]
        fresh = True
        out = None
        try:
            with io.open(path, encoding="utf-8") as f:
                out = _clean(json.load(f), E)
        except Exception as e:                                  # noqa: BLE001
            print("[rift] rift.json 을 읽지 못했습니다: %r" % (e,))
        _cache["key"], _cache["data"] = key, out
    if fresh and out is not None:
        _titles_sync(list(out["legends"]))
        # 관측소 계정을 바로 만들어 둔다 (아르케 I5 와 같은 까닭 - 그 이름을 누가 먼저 가입해 쓰지 않게). 잠금 밖에서.
        try:
            npc_user()
        except Exception as e:                                  # noqa: BLE001
            print("[rift] 관측소 계정 만들기 실패: %r" % (e,))
    return out


def ready():
    d = data()
    if d is None or engine() is None:
        return False
    if len(d["salt"]) < SALT_MIN:
        print("[rift] 소금이 %d 글자보다 짧아 이벤트를 열지 않습니다" % SALT_MIN)
        return False
    return True


def legend_data(num):
    """뽑힌 전설의 비공개 자료 (그 칸에 뽑힌 갈래 - 파일에서 그 갈래가 사라졌으면 남은 갈래 중 첫째). 안 뽑혔거나
    준비가 안 됐으면 None."""
    if not ready():
        return None
    num = int(num)
    v = next((vv for n, vv in drawn().values() if n == num), None)
    if v is None:
        return None
    vs = data()["legends"].get(num) or {}
    return vs.get(v) or (vs[sorted(vs)[0]] if vs else None)


def mods_on(now):
    d = data() if ready() else None
    return list((d or {}).get("mods", {}).get(_day(now)) or [])


def public_mods(mods):
    """기운은 **이름만** 판 전에 보인다 (세기 params 는 안 보인다)."""
    return [{"kind": str(m.get("kind")), "name": str(m.get("name") or m.get("kind"))} for m in mods or []]


def _salt():
    return str((data() or {}).get("salt") or "")


# ---------------------------------------------------------------- 막기
def _err(code, text):
    return HTTPException(code, text)


def gate(now=None, catch=False):
    """판 · 잡기 앞의 문. 시즌 전 404, 날짜 창 밖 · 준비 중 409. catch 면 끝난 뒤 RIFT_CATCH_GRACE_DAYS 까지 받는다."""
    now = _now(now)
    if not season_open():
        raise _err(404, season_text())
    s, e = event_window()
    if catch:
        e = e + datetime.timedelta(days=config.RIFT_CATCH_GRACE_DAYS)
    if now < s:
        raise _err(409, closed_text(now))
    if now >= e:
        raise _err(409, "시간의 균열 이벤트는 끝났습니다.")
    if not ready():
        raise _err(409, "균열 관측소가 아직 준비 중입니다. 잠시 뒤에 다시 와 주세요.")
    return now


def _star_of(num, star):
    try:
        num, star = int(num), int(star)
    except (TypeError, ValueError):
        raise _err(400, "그런 균열은 없습니다.")
    if star not in STARS:
        raise _err(400, "★ 는 1~5 입니다.")
    return num, star


def can_enter(uid, num, star, now):
    """그 균열 · ★ 에 들어갈 수 있나 (대기열 · 코드 방 공통). 안 되면 HTTPException."""
    num, star = _star_of(num, star)
    if num not in opened_nums(now):
        raise _err(409, "아직 열리지 않은 균열입니다.")
    if legend_data(num) is None:
        raise _err(409, "이 균열은 아직 준비 중입니다.")
    if star > 1 and db.q1("SELECT 1 FROM rift_clear WHERE user_id=? AND legend=? AND star=?",
                          (uid, num, star - 1)) is None:
        raise _err(409, "★%d 는 이 균열의 ★%d 를 깬 뒤에 열립니다." % (star, star - 1))
    if not team_mons(uid)[0]:
        raise _err(409, "균열에 데려갈 포켓몬이 없습니다. 팀을 정해 주세요.")
    return num, star


# ---------------------------------------------------------------- 팀
def _clean_ids(raw):
    out = []
    for i in raw or []:
        try:
            i = int(i)
        except (TypeError, ValueError):
            raise ValueError("포켓몬 번호가 올바르지 않습니다.")
        if i not in out:
            out.append(i)
    return out


def check_team(uid, ids):
    """레이드 팀 규칙 (1~3마리 · 내 것 · 탐험 중 아님 · 전설 · 환상 한 마리 · 같은 종 한 마리 - 지금 레이드 규칙). 깨끗한 id
    목록, 아니면 ValueError. 같은 도구 규칙(랭크)은 안 건다."""
    from . import expedition, pvp
    clean = _clean_ids(ids)
    if len(clean) > config.RIFT_TEAM_MAX:
        raise ValueError("균열 팀은 최대 %d마리입니다." % config.RIFT_TEAM_MAX)
    if not clean:
        return clean
    marks = ",".join("?" * len(clean))
    rows = db.q("SELECT id, species FROM pokemon WHERE user_id=? AND id IN (%s)" % marks, (uid,) + tuple(clean))
    if len(rows) != len(clean):
        raise ValueError("내 포켓몬만 넣을 수 있습니다.")
    if expedition.away_ids(uid) & set(clean):
        raise ValueError("탐험에 나가 있는 포켓몬은 균열 팀에 넣을 수 없습니다.")
    names = pvp.restricted_species()
    if sum(1 for r in rows if r["species"] in names) > pvp.RESTRICTED_MAX:
        raise ValueError("전설·환상 포켓몬은 한 팀에 %d마리만 데려갈 수 있습니다." % pvp.RESTRICTED_MAX)
    if pvp.too_many_same([r["species"] for r in rows]):
        raise ValueError("같은 포켓몬은 한 팀에 %d마리만 데려갈 수 있습니다." % pvp.SAME_SPECIES_MAX)
    return clean


def set_team(uid, ids):
    """팀을 정한다. 빈 목록이면 정한 것을 풀고 바탕화면 파티 앞 3마리로 간다."""
    clean = check_team(uid, ids)
    if clean:
        db.run("INSERT INTO rift_team (user_id, ids) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET ids=excluded.ids",
               (uid, json.dumps(clean)))
    else:
        db.run("DELETE FROM rift_team WHERE user_id=?", (uid,))
    mons, picked = team_mons(uid)
    return {"team": [_card(m) for m in mons], "teamSet": picked}


def team_mons(uid):
    """판에 나가는 팀 (레벨 맞추기 전 원본, 자리 순) 과 정한 팀인지. 정한 팀이 있으면 그것 (놓아준 · 탐험 중인 포켓몬은
    빠진다 - 다 빠지면 기본으로), 없으면 바탕화면 파티 앞 3마리. 어느 쪽이든 전설 · 환상 한 마리 · 같은 종 한 마리."""
    from . import expedition, pvp
    away = expedition.away_ids(uid)
    mons = []
    r = db.q1("SELECT ids FROM rift_team WHERE user_id=?", (uid,))
    if r is not None:
        try:
            ids = [int(i) for i in json.loads(r["ids"] or "[]")]
        except (TypeError, ValueError):
            ids = []
        if ids:
            marks = ",".join("?" * len(ids))
            rows = dict((x["id"], x) for x in db.q("SELECT * FROM pokemon WHERE user_id=? AND id IN (%s)" % marks,
                                                    (uid,) + tuple(ids)))
            mons = [db.row_to_mon(rows[i]) for i in ids if i in rows and i not in away]
    picked = bool(mons)
    if not mons:
        mons = [db.row_to_mon(x) for x in db.q(
            "SELECT * FROM pokemon WHERE user_id=? AND on_desktop=1 ORDER BY slot, id", (uid,))]
        mons = [m for m in mons if m["id"] not in away]
    return pvp.split_restricted(mons)[0][:config.RIFT_TEAM_MAX], picked


def _card(m):
    d = deps.dex()
    sp = d.get(m.get("species")) or {}
    return {"id": m.get("id"), "species": m.get("species"), "num": sp.get("num"), "kr": sp.get("kr"),
            "nickname": m.get("nickname"), "level": m.get("level"), "shiny": bool(m.get("shiny")),
            "form": m.get("form"), "types": [d.type_name(t) for t in sp.get("types") or []]}


def _move_keys(mon):
    out = []
    for mv in mon.get("moves") or []:
        k = mv if isinstance(mv, str) else ((mv or {}).get("key") or (mv or {}).get("id"))
        if k:
            out.append(str(k))
    return out


def _record_team(mons):
    """기록에 남기는 팀. **지닌 도구는 넣지 않는다** (첫 클리어 기록 · 관측소 글이 남의 도구를 내보이지 않게)."""
    d = deps.dex()
    return [{"species": m.get("species"), "num": (d.get(m.get("species")) or {}).get("num"),
             "moves": _move_keys(m), "shiny": bool(m.get("shiny"))} for m in mons]


# ---------------------------------------------------------------- 보스 · 잡는 전설
def _seed(*parts):
    raw = ":".join(str(p) for p in parts).encode("utf-8")
    return int(hashlib.sha256(raw).hexdigest()[:16], 16)


def boss_level(num, star, leg=None):
    leg = leg if leg is not None else (legend_data(num) or {})
    lv = leg.get("level")
    try:
        if isinstance(lv, list) and len(lv) >= star:
            return int(lv[star - 1])
        if isinstance(lv, dict) and str(star) in lv:
            return int(lv[str(star)])
        if isinstance(lv, int) and not isinstance(lv, bool):
            return int(lv)
    except (TypeError, ValueError):
        pass
    levels = config.RIFT_BOSS_LEVELS or (60, 63, 66, 70, 74)
    return int(levels[min(star, len(levels)) - 1])


def boss_mon(num, star, leg=None):
    """보스 개체 (전설 · ★ 마다 하나). 개체값 31 · 노력치 RIFT_BOSS_EV · 노력 성격 · 도구 없음 (raid.boss_mon 과 같은 틀).
    기술은 비공개 자료의 moves (없으면 그 레벨 기본)."""
    leg = leg if leg is not None else (legend_data(num) or {})
    sp = deps.dex().get(int(num))
    if not sp:
        raise LookupError("보스를 찾을 수 없습니다.")
    rng = random.Random(_seed("poket-rift-boss", _salt(), num, star))
    mon = P.make_pokemon(sp, boss_level(num, star, leg), rng, shiny_rate=10 ** 9)
    mon["ivs"] = dict((s, P.IV_MAX) for s in P.STATS)
    mon["evs"] = dict((s, config.RIFT_BOSS_EV) for s in P.STATS)
    mon["nature"] = "HARDY"
    mon["happiness"] = 255
    mon["held"] = None
    if leg.get("moves"):
        mon["moves"] = list(leg["moves"])[:4]
    return mon


def shiny_rate(star):
    base = max(1, int(config.SHINY_RATE))
    if star >= 5:
        return 20
    if star == 4:
        return max(1, base // 4)
    if star == 3:
        return max(1, base // 2)
    return base


def top_level(uid):
    r = db.q1("SELECT MAX(level) lv FROM pokemon WHERE user_id=?", (uid,))
    return max(1, int((r["lv"] if r else 0) or 0))


def catch_mon(uid, num, star, level=None):
    """잡을 전설 한 마리. 개체값 31 이 PERFECT[★] 개 · 성격 · 특성 · 이로치는 사람 · 전설 · ★ · 소금으로 정한다 (다시 열어도
    같다). 레벨은 아르케처럼 내 포켓몬 전체에서 가장 높은 레벨 (바탕화면에 약한 포켓몬만 두는 길 막기). 도구 없음."""
    sp = deps.dex().get(int(num))
    if not sp:
        raise LookupError("전설을 찾을 수 없습니다.")
    rng = random.Random(_seed("poket-rift-mon", _salt(), int(uid), int(num), int(star)))
    perfect = set(rng.sample(list(P.STATS), PERFECT[int(star)]))
    ivs = dict((s, P.IV_MAX if s in perfect else rng.randint(0, P.IV_MAX)) for s in P.STATS)
    mon = P.make_pokemon(sp, level if level is not None else top_level(uid), rng,
                         shiny_rate=shiny_rate(int(star)), ivs=ivs)
    mon["held"] = None
    return mon


# ---------------------------------------------------------------- 방 (메모리)
class Room(object):
    def __init__(self, rid, legend, star, code, host, now):
        self.id, self.legend, self.star, self.code, self.host = rid, legend, star, code, host
        self.members = []              # [{"uid", "name"}] - 판이 열리면 자리 차례 (엔진의 i)
        self.state = "lobby"           # lobby -> starting -> fighting -> done
        self.lock = threading.RLock()
        self.battle = None
        self.started = None
        self.t = 0.0
        self.synced = 0.0
        self.seq = 0
        self.log = collections.deque(maxlen=LOG_KEEP)
        self.left = set()
        self.result = None
        self.secs = None
        self.note = None
        self.run_id = None
        self.outcome = {}
        self.teams = []
        self.mods = []
        self.touched = now
        self.ended = None

    def seat(self, uid):
        for i, m in enumerate(self.members):
            if m["uid"] == uid:
                return i
        return None

    def clock(self, now):
        """판 시작부터 지난 초 (늘어나기만 한다 - 벽시계가 뒤로 가도)."""
        if self.started is None:
            return self.t
        self.t = max(self.t, (now - self.started).total_seconds())
        return self.t

    def add_log(self, ev):
        self.seq += 1
        self.log.append((self.seq, list(ev)))
        return self.seq

    def since(self, n):
        out = []
        for s, ev in self.log:
            if s > n:
                out.extend(ev)
        return out


_lock = threading.RLock()
_rooms = {}                    # {방 번호: Room}
_codes = {}                    # {코드: 방 번호}
_queues = {}                   # {(전설, ★): {"list": [{uid, name, at}], "since": 2명이 된 때 | None}}
_where = {}                    # {사람: ("queue", (전설, ★)) | ("room", 방 번호)} - 한 사람은 한 곳만
_last = {}                     # {사람: 끝난 방 번호} - 결과를 볼 때까지 (RIFT_KEEP)
_seen = {}                     # {사람: 마지막 요청 시각} - 대기열 살아 있음
_ids = itertools.count(1)


def reset():
    """검사용: 메모리를 비운다."""
    with _lock:
        _rooms.clear()
        _codes.clear()
        _queues.clear()
        _where.clear()
        _last.clear()
        _seen.clear()
    with _cache_lock:
        _cache["key"] = _cache["data"] = None


def touch(uid, now=None):
    with _lock:
        _seen[uid] = _now(now)


def _push(uid, payload):
    try:
        visit.push(uid, payload)
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 밀기 실패 %s: %r" % (uid, e))


def _need(room):
    return config.RIFT_MAX_PLAYERS if room.star >= HIGH_STAR else config.RIFT_MIN_PLAYERS


def can_start(room, now):
    """코드 방을 지금 시작할 수 있나. (되나, 안 되면 까닭)"""
    if room.state != "lobby":
        return False, "이미 시작한 방입니다."
    n = len(room.members)
    if room.star >= HIGH_STAR:
        if rally_now(now) is None:
            return False, "★4 · ★5 는 집결 시각(%s시, %d분)에만 시작할 수 있습니다." % (
                " · ".join(str(h) for h in config.RIFT_RALLY), config.RIFT_RALLY_MIN)
        if n < config.RIFT_MAX_PLAYERS:
            return False, "★4 · ★5 는 %d명이 다 차야 시작할 수 있습니다. (지금 %d명)" % (config.RIFT_MAX_PLAYERS, n)
    elif n < config.RIFT_MIN_PLAYERS:
        return False, "%d명부터 시작할 수 있습니다. (지금 %d명)" % (config.RIFT_MIN_PLAYERS, n)
    return True, ""


def public(room, uid, now=None):
    """화면에 줄 방 (대기실 · 판 · 끝). 판이면 엔진 view(내 자리) 를 싣는다. **_lock 밖에서 부른다** (room.lock 을 잡는다)."""
    now = _now(now)
    with room.lock:
        i = room.seat(uid)
        out = {"id": room.id, "legend": room.legend, "name": name_of(room.legend), "star": room.star,
               "code": room.code, "host": room.host, "isHost": room.host == uid, "state": room.state,
               "result": room.result, "secs": room.secs, "note": room.note, "seq": room.seq,
               "members": [{"uid": m["uid"], "name": m["name"], "p": k, "left": m["uid"] in room.left}
                           for k, m in enumerate(room.members)],
               "count": len(room.members), "need": _need(room), "max": config.RIFT_MAX_PLAYERS, "me": i,
               "mods": public_mods(room.mods)}
        if room.state == "lobby":
            ok, why = can_start(room, now)
            out["canStart"] = bool(ok and room.host == uid)
            out["startNote"] = why
        if room.battle is not None:
            try:
                out["view"] = room.battle.view(i, room.t)
            except Exception as e:                              # noqa: BLE001
                print("[rift] view 실패 방 %s: %r" % (room.id, e))
                out["view"] = None
        if room.state == "done":
            out.update(room.outcome.get(uid) or {"clear": False, "first": False})
    return out


def _queue_view(key, now):
    """대기열 하나의 모습 (_lock 안에서)."""
    q = _queues.get(key)
    num, star = key
    n = len(q["list"]) if q else 0
    high = star >= HIGH_STAR
    left = None
    if q and q["since"] is not None and not high:
        left = round(max(0.0, config.RIFT_QUEUE_WAIT - (now - q["since"]).total_seconds()), 1)
    return {"legend": num, "name": name_of(num), "star": star, "count": n,
            "need": config.RIFT_MAX_PLAYERS if high else config.RIFT_MIN_PLAYERS,
            "max": config.RIFT_MAX_PLAYERS, "startsIn": left}


def _queue_pushes(key, now, note=None):
    """그 대기열의 모두에게 보낼 것 [(사람, 내용)] (_lock 안에서 만들고 밖에서 보낸다)."""
    q = _queues.get(key)
    if not q:
        return []
    view = _queue_view(key, now)
    out = []
    for e in q["list"]:
        p = {"t": "rift", "kind": "queue", "queue": view}
        if note:
            p["note"] = note
        out.append((e["uid"], p))
    return out


def _send(pushes):
    for uid, p in pushes:
        _push(uid, p)


def where(uid):
    with _lock:
        return _where.get(uid)


# ---------------------------------------------------------------- 대기열
def queue_join(uid, name, num, star, now=None):
    """(전설, ★) 대기열에 선다. 2명이면 60초 뒤, 4명이면 바로 열린다 (★4 · ★5 는 집결 창에서 4명일 때만)."""
    now = gate(now)
    num, star = can_enter(uid, num, star, now)
    if star >= HIGH_STAR and rally_now(now) is None:
        raise _err(409, "★4 · ★5 는 집결 시각(%s시, %d분)에만 열립니다." % (
            " · ".join(str(h) for h in config.RIFT_RALLY), config.RIFT_RALLY_MIN))
    key = (num, star)
    with _lock:
        _seen[uid] = now
        w = _where.get(uid)
        if w == ("queue", key):
            return {"queue": _queue_view(key, now)}
        if w is not None:
            raise _err(409, "이미 다른 대기열이나 방에 들어가 있습니다.")
        q = _queues.setdefault(key, {"list": [], "since": None})
        q["list"].append({"uid": uid, "name": name, "at": now})
        _where[uid] = ("queue", key)
        _last.pop(uid, None)
        if len(q["list"]) >= config.RIFT_MIN_PLAYERS and q["since"] is None:
            q["since"] = now
        pushes = _queue_pushes(key, now)
    _send(pushes)
    match(now)                                     # 4명이 됐으면 바로 (시계를 기다리지 않는다)
    with _lock:
        w = _where.get(uid)
        if w and w[0] == "room":
            room = _rooms.get(w[1])
        else:
            return {"queue": _queue_view(key, now) if w else None}
    return {"queue": None, "room": public(room, uid, now) if room else None}


def queue_leave(uid, now=None):
    now = _now(now)
    with _lock:
        w = _where.get(uid)
        if not w or w[0] != "queue":
            raise _err(404, "대기열에 서 있지 않습니다.")
        key = w[1]
        q = _queues.get(key)
        if q:
            q["list"] = [e for e in q["list"] if e["uid"] != uid]
            if len(q["list"]) < config.RIFT_MIN_PLAYERS:
                q["since"] = None
            if not q["list"]:
                _queues.pop(key, None)
        _where.pop(uid, None)
        pushes = _queue_pushes(key, now)
    _send(pushes)
    return {"ok": True}


def _alive(uid, e, now):
    """대기열 자리가 살아 있나 - 소켓이 붙어 있거나 요청이 최근에 왔다."""
    try:
        if visit.online(uid):
            return True
    except Exception:                                           # noqa: BLE001
        pass
    last = max(_seen.get(uid, e["at"]), e["at"])
    return (now - last).total_seconds() <= config.RIFT_QUEUE_STALE


def match(now=None):
    """대기열을 본다 (시계 · 줄서기가 부른다). 연 방들."""
    now = _now(now)
    starts, pushes = [], []
    rally = rally_now(now) is not None
    with _lock:
        for key in list(_queues):
            q = _queues[key]
            num, star = key
            high = star >= HIGH_STAR
            stale = [e for e in q["list"] if not _alive(e["uid"], e, now)]
            gone = []
            if high and not rally:
                gone = list(q["list"])
                note = "집결 시각이 끝나 대기열에서 나왔습니다."
            elif stale:
                gone = stale
                note = "한동안 소식이 없어 대기열에서 뺐습니다."
            for e in gone:
                q["list"].remove(e)
                if _where.get(e["uid"]) == ("queue", key):
                    _where.pop(e["uid"], None)
                pushes.append((e["uid"], {"t": "rift", "kind": "queue", "queue": None, "note": note}))
            lst = q["list"]
            if len(lst) < config.RIFT_MIN_PLAYERS:
                q["since"] = None
            elif q["since"] is None:
                q["since"] = now
            take = None
            if len(lst) >= config.RIFT_MAX_PLAYERS:
                take = lst[:config.RIFT_MAX_PLAYERS]
            elif not high and q["since"] is not None and \
                    (now - q["since"]).total_seconds() >= config.RIFT_QUEUE_WAIT:
                take = list(lst)
            if take:
                del lst[:len(take)]
                q["since"] = now if len(lst) >= config.RIFT_MIN_PLAYERS else None
                room = Room(next(_ids), num, star, None, take[0]["uid"], now)
                room.members = [{"uid": e["uid"], "name": e["name"]} for e in take]
                room.state = "starting"
                _rooms[room.id] = room
                for e in take:
                    _where[e["uid"]] = ("room", room.id)
                starts.append(room)
            if gone or take:
                pushes += _queue_pushes(key, now)
            if not lst:
                _queues.pop(key, None)
    _send(pushes)
    for room in starts:
        begin(room, now)
    return starts


# ---------------------------------------------------------------- 코드 방
def _new_code():
    rng = random.SystemRandom()
    for _ in range(40):
        c = "".join(rng.choice(CODE_CHARS) for _ in range(CODE_LEN))
        if c not in _codes:
            return c
    raise _err(409, "방을 만들지 못했습니다. 다시 시도해 주세요.")


def code_create(uid, name, num, star, now=None):
    """친구 · 길드끼리 할 방. 코드를 돌려준다 (★4 · ★5 도 만들 수는 있다 - 시작은 집결 창에서 4명)."""
    now = gate(now)
    num, star = can_enter(uid, num, star, now)
    with _lock:
        _seen[uid] = now
        if _where.get(uid) is not None:
            raise _err(409, "이미 다른 대기열이나 방에 들어가 있습니다.")
        room = Room(next(_ids), num, star, _new_code(), uid, now)
        room.members = [{"uid": uid, "name": name}]
        _rooms[room.id] = room
        _codes[room.code] = room.id
        _where[uid] = ("room", room.id)
        _last.pop(uid, None)
    return public(room, uid, now)


def code_join(uid, name, code, now=None):
    now = gate(now)
    code = str(code or "").strip().upper()
    with _lock:
        _seen[uid] = now
        room = _rooms.get(_codes.get(code))
    if room is None or room.state != "lobby":
        raise _err(404, "그 코드의 방이 없습니다.")
    can_enter(uid, room.legend, room.star, now)
    with _lock:
        w = _where.get(uid)
        if w == ("room", room.id):
            pass
        elif w is not None:
            raise _err(409, "이미 다른 대기열이나 방에 들어가 있습니다.")
        elif room.state != "lobby":
            raise _err(409, "이미 시작한 방입니다.")
        elif len(room.members) >= config.RIFT_MAX_PLAYERS:
            raise _err(409, "그 방은 이미 꽉 찼습니다.")
        else:
            room.members.append({"uid": uid, "name": name})
            _where[uid] = ("room", room.id)
            _last.pop(uid, None)
            room.touched = now
        others = [m["uid"] for m in room.members if m["uid"] != uid]
    for o in others:
        _push(o, {"t": "rift", "kind": "room", "room": public(room, o, now)})
    return public(room, uid, now)


def code_start(uid, now=None):
    """방장이 누른다 (2명부터, ★4 · ★5 는 집결 창에서 4명)."""
    now = gate(now)
    with _lock:
        _seen[uid] = now
        w = _where.get(uid)
        room = _rooms.get(w[1]) if w and w[0] == "room" else None
        if room is None or room.code is None or room.state not in ("lobby", "starting"):
            raise _err(404, "들어가 있는 코드 방이 없습니다.")
        if room.host != uid:
            raise _err(403, "방장만 시작할 수 있습니다.")
        ok, why = can_start(room, now)
        if not ok:
            raise _err(409, why)
        room.state = "starting"
        _codes.pop(room.code, None)
    begin(room, now)
    return public(room, uid, now)


def _lobby_leave(room, uid, now):
    """대기실에서 나간다 (_lock 안에서). 방장이 나가면 다음 사람이 방장, 아무도 없으면 방을 접는다. 남은 사람 목록."""
    room.members = [m for m in room.members if m["uid"] != uid]
    _where.pop(uid, None)
    room.touched = now
    if not room.members:
        _rooms.pop(room.id, None)
        if room.code:
            _codes.pop(room.code, None)
        return []
    if room.host == uid:
        room.host = room.members[0]["uid"]
    return [m["uid"] for m in room.members]


# ---------------------------------------------------------------- 판
def begin(room, now=None):
    """판을 연다 (state 는 이미 starting). 팀이 빈 사람은 빠진다 - 모자라면 접는다.
    **무엇이 터져도 방을 starting 에 남기지 않는다** (남으면 그 사람들이 대기열 · 방에 영영 못 들어간다)."""
    now = _now(now)
    try:
        return _begin(room, now)
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 판 열기 실패 방 %s: %r" % (room.id, e))
        if room.state == "fighting":
            return room
        return _cancel(room, now, "판을 열지 못했습니다. 다시 시도해 주세요.", [m["uid"] for m in room.members])


def _begin(room, now):
    from . import gimmick, mega
    players, dropped, teams = [], [], []
    for m in list(room.members):
        try:
            mons = team_mons(m["uid"])[0]
        except Exception as e:                                  # noqa: BLE001
            print("[rift] 팀 읽기 실패 %s: %r" % (m["uid"], e))
            mons = []
        if not mons:
            dropped.append(m)
            continue
        uid = m["uid"]
        players.append({"uid": uid, "name": m["name"],
                        "team": [RB.leveled(x, config.RIFT_TEAM_LEVEL) for x in mons],
                        "keystone": bool(mega.has_keystone(uid)), "zring": bool(gimmick.has_zring(uid)),
                        "tera_orb": bool(gimmick.has_orb(uid))})
        teams.append(_record_team(mons))
    if dropped:
        with _lock:
            for m in dropped:
                if _where.get(m["uid"]) == ("room", room.id):
                    _where.pop(m["uid"], None)
        for m in dropped:
            _push(m["uid"], {"t": "rift", "kind": "over", "room": room.id, "result": "cancelled",
                             "note": "균열에 데려갈 포켓몬이 없어 빠졌습니다."})
    need = _need(room)
    leg = legend_data(room.legend)
    E = engine()
    if len(players) < need:
        return _cancel(room, now, "사람이 모자라 판을 열지 못했습니다.", [p["uid"] for p in players])
    if leg is None or E is None:
        return _cancel(room, now, "이 균열은 아직 준비 중입니다.", [p["uid"] for p in players])
    try:
        mods = mods_on(now)
        boss = boss_mon(room.legend, room.star, leg)
        seed = random.SystemRandom().randrange(1 << 30)
        battle = E.RiftBattle(deps.dex(), players, boss, room.star, leg, mods, seed=seed, mult=None)
        ev = battle.start(0.0) or []
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 판을 열지 못했습니다 방 %s: %r" % (room.id, e))
        return _cancel(room, now, "판을 열지 못했습니다. 다시 시도해 주세요.", [p["uid"] for p in players])
    with room.lock:
        room.members = [{"uid": p["uid"], "name": p["name"]} for p in players]
        room.teams = teams
        room.mods = mods
        room.battle = battle
        room.started = now
        room.t = room.synced = 0.0
        room.state = "fighting"
        seq = room.add_log(ev)
    for p in players:
        out = public(room, p["uid"], now)
        _push(p["uid"], {"t": "rift", "kind": "room", "room": out})
        _push(p["uid"], {"t": "rift", "kind": "events", "room": room.id, "seq": seq, "events": ev})
    return room


def _cancel(room, now, why, uids):
    with room.lock:
        room.state = "done"
        room.result = "cancelled"
        room.note = why
        room.ended = now
    with _lock:
        for u in uids:
            if _where.get(u) == ("room", room.id):
                _where.pop(u, None)
        if room.code:
            _codes.pop(room.code, None)
        _rooms.pop(room.id, None)
    for u in uids:
        _push(u, {"t": "rift", "kind": "over", "room": room.id, "result": "cancelled", "note": why})
    return room


def _alive_members(room):
    return [m["uid"] for m in room.members if m["uid"] not in room.left]


def _push_events(room, seq, ev):
    if not ev:
        return
    for u in _alive_members(room):
        _push(u, {"t": "rift", "kind": "events", "room": room.id, "seq": seq, "events": ev})


def _advance(room, now):
    """한 방을 지금까지 민다 (시계 스레드). 일 · 끝 · 1초마다 sync 를 민다."""
    with room.lock:
        if room.state != "fighting":
            return
        t = room.clock(now)
        try:
            ev = room.battle.advance(t) or []
        except Exception as e:                                  # noqa: BLE001
            print("[rift] advance 실패 방 %s: %r" % (room.id, e))
            ev = []
        seq = room.add_log(ev) if ev else room.seq
        force = "timeout" if (t >= HARD_CAP and not room.battle.over) else None
        over = bool(room.battle.over) or bool(force)
        views = None
        if not over and t - room.synced >= config.RIFT_SYNC_SEC:
            room.synced = t
            views = []
            for u in _alive_members(room):
                try:
                    views.append((u, room.battle.view(room.seat(u), t)))
                except Exception as e:                          # noqa: BLE001
                    print("[rift] view 실패 방 %s: %r" % (room.id, e))
        if over:
            _finish(room, now, force)
    _push_events(room, seq, ev)
    if over:
        _push_over(room)
    elif views:
        for u, v in views:
            _push(u, {"t": "rift", "kind": "sync", "room": room.id, "seq": seq, "view": v})


def _finish(room, now, result=None):
    """판이 끝났다 (room.lock 안에서). 기록 · 깬 ★ · 첫 클리어 · 칭호 · 관측소 글. 한 방에 한 번."""
    if room.state != "fighting":
        return
    room.state = "done"
    b = room.battle
    room.result = result or b.over or "abandoned"
    room.secs = round(room.t, 1)
    room.ended = now
    try:
        dmg = list(b.damage_by_player() or [])
    except Exception:                                           # noqa: BLE001
        dmg = []
    members = []
    for k, m in enumerate(room.members):
        d = dmg[k] if k < len(dmg) else 0
        members.append({"uid": m["uid"], "name": m["name"], "p": k, "left": m["uid"] in room.left,
                        "damage": d if isinstance(d, (int, float)) else 0})
    outcome = dict((m["uid"], {"clear": False, "first": False}) for m in room.members)
    try:
        cur = db.run("INSERT INTO rift_run (legend, star, members, teams, result, secs, at) VALUES (?,?,?,?,?,?,?)",
                     (room.legend, room.star, json.dumps(members, ensure_ascii=False), json.dumps(room.teams),
                      room.result, room.secs, _iso(now)))
        room.run_id = cur.lastrowid
        if room.result == "won":
            winners = [m for m in members if not m["left"]]
            first = False
            if winners:
                cur = db.run("INSERT INTO rift_first (legend, star, run_id) VALUES (?,?,?)"
                             " ON CONFLICT(legend, star) DO NOTHING", (room.legend, room.star, room.run_id))
                first = bool(getattr(cur, "rowcount", 0))
            for m in winners:
                u = m["uid"]
                new = db.q1("SELECT 1 FROM rift_clear WHERE user_id=? AND legend=? AND star=?",
                            (u, room.legend, room.star)) is None
                db.run("INSERT INTO rift_clear (user_id, legend, star, best_secs, first_at) VALUES (?,?,?,?,?)"
                       " ON CONFLICT(user_id, legend, star) DO UPDATE SET best_secs=MIN(best_secs, excluded.best_secs)",
                       (u, room.legend, room.star, room.secs, _iso(now)))
                outcome[u] = {"clear": True, "first": first, "new": new}
                if room.star == 5:
                    if first:
                        _grant(u, "rift_%d" % room.legend, now)
                    if _all_clear(u):
                        _grant(u, "rift_all", now)
            if first and room.star >= config.RIFT_POST_FROM_STAR:
                _post_first(room, winners, now)
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 결과 적기 실패 방 %s: %r" % (room.id, e))
    room.outcome = outcome
    with _lock:
        for m in room.members:
            u = m["uid"]
            if _where.get(u) == ("room", room.id):
                _where.pop(u, None)
            if u not in room.left:
                _last[u] = room.id


def _all_clear(uid):
    """모든 칸이 뽑혔고 그 전설들의 ★5 를 다 깼나."""
    nums = [n for n, _ in drawn().values()]
    if len(nums) < slot_count():
        return False
    got = set(r["legend"] for r in db.q("SELECT legend FROM rift_clear WHERE user_id=? AND star=5", (uid,)))
    return all(n in got for n in nums)


def _claim_info(uid, room):
    out = dict(room.outcome.get(uid) or {"clear": False, "first": False})
    out["canClaim"] = False
    if out.get("clear"):
        r = db.q1("SELECT state FROM rift_catch WHERE user_id=? AND legend=?", (uid, room.legend))
        out["canClaim"] = r is None
    out["nextStar"] = room.star + 1 if out.get("clear") and room.star < 5 else None
    return out


def _push_over(room):
    for u in _alive_members(room):
        with room.lock:
            try:
                v = room.battle.view(room.seat(u), room.t)
            except Exception:                                   # noqa: BLE001
                v = None
        p = {"t": "rift", "kind": "over", "room": room.id, "result": room.result, "secs": room.secs,
             "seq": room.seq, "view": v}
        try:
            p.update(_claim_info(u, room))
        except Exception as e:                                  # noqa: BLE001
            print("[rift] 잡기 안내 실패 %s: %r" % (u, e))
        _push(u, p)


def _grant(uid, rid, now):
    try:
        season.grant(uid, "title", rid, 0, equip_if_empty=False, now=_iso(now))
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 칭호 실패 %s %s: %r" % (uid, rid, e))


def _fighting_room(uid):
    with _lock:
        w = _where.get(uid)
        return _rooms.get(w[1]) if w and w[0] == "room" else None


def act(uid, choice, now=None):
    """기술 · 교체 (그 방 잠금 안에서 바로). 준비가 아니거나 틀리면 409. {seq, events, view, over}."""
    now = _now(now)
    if not season_open():
        raise _err(404, season_text())
    room = _fighting_room(uid)
    if room is None or room.state not in ("fighting", "done"):
        raise _err(404, "진행 중인 균열 판이 없습니다.")
    err = None
    with room.lock:
        if room.state != "fighting":
            raise _err(409, "판이 이미 끝났습니다.")
        i = room.seat(uid)
        if i is None or uid in room.left:
            raise _err(404, "이 판의 참가자가 아닙니다.")
        t = room.clock(now)
        # 그 시각까지 먼저 민다 (엔진의 t 는 늘어나기만) - 그 사이에 판이 끝났으면 누른 것은 안 쓴다
        ev = list(room.battle.advance(t) or [])
        over = bool(room.battle.over)
        if over:
            err = "판이 이미 끝났습니다."
        else:
            try:
                ev += list(room.battle.act(i, choice, t) or [])
            except ValueError as e:
                err = str(e) or "지금은 그 행동을 할 수 없습니다."
            over = bool(room.battle.over)
        seq = room.add_log(ev) if ev else room.seq
        view = room.battle.view(i, t)
        if over:
            _finish(room, now)
    _push_events(room, seq, ev)
    if over:
        _push_over(room)
    if err:
        raise _err(409, err)
    return {"seq": seq, "events": ev, "view": view, "over": room.battle.over if room.battle else None}


def leave(uid, now=None):
    """대기열 · 대기실 · 판에서 나간다. 판이면 그 사람만 물러난다 (깬 ★ 는 안 받는다)."""
    now = _now(now)
    with _lock:
        w = _where.get(uid)
        _last.pop(uid, None)
    if not w:
        raise _err(404, "들어가 있는 균열 방이나 대기열이 없습니다.")
    if w[0] == "queue":
        queue_leave(uid, now)
        return {"ok": True, "left": "queue"}
    with _lock:
        room = _rooms.get(w[1])
        if room is None:
            _where.pop(uid, None)
            return {"ok": True, "left": "room"}
        if room.state == "lobby":
            rest = _lobby_leave(room, uid, now)
            stay = True
        elif room.state == "starting":
            raise _err(409, "판이 열리는 중입니다. 잠시 뒤 다시 눌러 주세요.")
        else:
            stay = False
    if stay:
        for o in rest:
            _push(o, {"t": "rift", "kind": "room", "room": public(room, o, now)})
        return {"ok": True, "left": "lobby"}
    over = False
    ev = []
    with room.lock:
        if room.state == "fighting":
            i = room.seat(uid)
            t = room.clock(now)
            try:
                ev = list(room.battle.advance(t) or []) + list(room.battle.leave(i, t) or [])
            except Exception as e:                              # noqa: BLE001
                print("[rift] leave 실패 방 %s: %r" % (room.id, e))
            room.left.add(uid)
            seq = room.add_log(ev) if ev else room.seq
            everyone_left = not _alive_members(room)
            over = bool(room.battle.over) or everyone_left
            if over:
                _finish(room, now, None if room.battle.over else "abandoned")
        else:
            seq = room.seq
    with _lock:
        if _where.get(uid) == ("room", room.id):
            _where.pop(uid, None)
    _push_events(room, seq, ev)
    if over:
        _push_over(room)
    return {"ok": True, "left": "battle"}


def room_state(uid, since=None, now=None):
    """GET /api/rift/room - 소켓이 없는 앱이 1초마다. 지금 방 (또는 결과를 볼 끝난 방) 과 대기열."""
    now = _now(now)
    with _lock:
        _seen[uid] = now
        w = _where.get(uid)
        rid = w[1] if w and w[0] == "room" else _last.get(uid)
        room = _rooms.get(rid) if rid else None
        q = _queue_view(w[1], now) if w and w[0] == "queue" else None
    if room is None and q is None:
        raise _err(404, "들어가 있는 균열 방이 없습니다.")
    out = {"room": public(room, uid, now) if room is not None else None, "queue": q}
    if room is not None:
        with room.lock:
            out["seq"] = room.seq
            if since is not None:
                out["events"] = room.since(int(since))
        if room.state == "done":
            try:
                out["room"].update(_claim_info(uid, room))
            except Exception as e:                              # noqa: BLE001
                print("[rift] 잡기 안내 실패 %s: %r" % (uid, e))
    return out


def seen_result(uid):
    """끝난 판의 결과를 봤다 - 더 내밀지 않는다."""
    with _lock:
        _last.pop(uid, None)


# ---------------------------------------------------------------- 시계
def tick(now=None):
    """시계 한 번 (10Hz): 대기열 · 모든 판 · 오래된 방 · 관측소 글. 민 판의 수."""
    now = _now(now)
    if not season_open():
        return 0
    with _lock:
        busy = bool(_queues or _rooms)
    if busy:
        match(now)
        with _lock:
            rooms = [r for r in _rooms.values() if r.state == "fighting"]
        for r in rooms:
            try:
                _advance(r, now)
            except Exception as e:                              # noqa: BLE001
                print("[rift] 방 %s 밀기 실패: %r" % (r.id, e))
        _expire(now)
    else:
        rooms = []
    ensure_posts(now)
    return len(rooms)


def _expire(now):
    pushes = []
    with _lock:
        for rid, room in list(_rooms.items()):
            if room.state == "done" and room.ended is not None and \
                    (now - room.ended).total_seconds() > config.RIFT_KEEP:
                _rooms.pop(rid, None)
                for u in [u for u, r in _last.items() if r == rid]:
                    _last.pop(u, None)
            elif room.state == "lobby" and (now - room.touched).total_seconds() > config.RIFT_LOBBY_TTL:
                _rooms.pop(rid, None)
                if room.code:
                    _codes.pop(room.code, None)
                for m in room.members:
                    if _where.get(m["uid"]) == ("room", rid):
                        _where.pop(m["uid"], None)
                    pushes.append((m["uid"], {"t": "rift", "kind": "over", "room": rid, "result": "cancelled",
                                              "note": "오래 시작하지 않아 방을 접었습니다."}))
    _send(pushes)


_clock = {"thread": None, "stop": threading.Event()}


def _clock_loop(stop):
    while not stop.wait(config.RIFT_TICK):
        try:
            tick()
        except Exception as e:                                  # noqa: BLE001
            print("[rift] 시계 실패: %r" % (e,))


def warm():
    """서버가 뜰 때: 뽑힌 전설 · 후보의 칭호 이름을 season.TITLES 에 올린다 (다시 뜬 직후에도 달린 칭호가
    'rift_486' 같은 열쇠로 보이지 않게)."""
    try:
        if season_open():
            data()
            _titles_sync([n for n, _ in drawn().values()])
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 칭호 이름 올리기 실패: %r" % (e,))


def start_clock():
    """서버가 뜰 때 한 번 (main._startup). 판을 미는 배경 스레드 (자기 DB 커넥션을 쓴다)."""
    warm()
    if _clock["thread"] is not None or not config.RIFT_CLOCK:
        return
    _clock["stop"] = threading.Event()
    t = threading.Thread(target=_clock_loop, args=(_clock["stop"],), name="rift-clock", daemon=True)
    _clock["thread"] = t
    t.start()


def stop_clock():
    _clock["stop"].set()
    _clock["thread"] = None


# ---------------------------------------------------------------- 잡기
def claim(uid, num, star, now=None):
    """깬 ★ 로 잡기 권리 (그 전설을 이미 잡았거나 권리가 있으면 409)."""
    now = gate(now, catch=True)
    num, star = _star_of(num, star)
    if db.q1("SELECT 1 FROM rift_clear WHERE user_id=? AND legend=? AND star=?", (uid, num, star)) is None:
        raise _err(409, "이 균열의 ★%d 를 아직 깨지 않았습니다." % star)
    have = db.q1("SELECT state, star FROM rift_catch WHERE user_id=? AND legend=?", (uid, num))
    if have is not None:
        if have["state"] == "caught":
            raise _err(409, "이미 잡은 전설입니다.")
        raise _err(409, "이미 ★%d 잡기 권리가 있습니다." % have["star"])
    cur = db.run("INSERT INTO rift_catch (user_id, legend, star, state, pokemon_id, at) VALUES (?,?,?,'right',NULL,?)"
                 " ON CONFLICT(user_id, legend) DO NOTHING", (uid, num, star, _iso(now)))
    if not getattr(cur, "rowcount", 1):
        raise _err(409, "이미 잡기 권리가 있습니다.")
    return {"ok": True, "catch": {"legend": num, "star": star, "state": "right"},
            "ballOptions": ball_options(uid, num, star)}


def _lead(uid):
    r = db.q1("SELECT * FROM pokemon WHERE user_id=? AND on_desktop=1 ORDER BY slot, id LIMIT 1", (uid,))
    return db.row_to_mon(r) if r else None


def ball_options(uid, num, star):
    """볼 목록 (야생 배틀 메뉴와 같은 꼴). 못 만들면 None (앱은 몬스터볼만)."""
    from . import items
    try:
        u = db.q1("SELECT balls FROM users WHERE id=?", (uid,))
        wild = dict(catch_mon(uid, num, star), status="")
        return items.ball_options(uid, deps.dex(), wild, int(u["balls"] if u else 0), mine=_lead(uid),
                                  turn=CATCH_TURN)
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 볼 목록 실패 %s: %r" % (uid, e))
        return None


def throw(uid, num, ball, now=None, hour=None):
    """잡기 권리가 있는 전설에게 볼을 던진다. {caught, shakes, ball, balls, message, mon?, where?, ballOptions?}.
    바닥 포획률 45 · 마스터볼은 늘 잡힘 · 도망 없음 (놓치면 다시 던진다)."""
    from . import achievements, auth, battle_routes, items
    now = gate(now, catch=True)
    try:
        num = int(num)
    except (TypeError, ValueError):
        raise _err(400, "그런 균열은 없습니다.")
    r = db.q1("SELECT * FROM rift_catch WHERE user_id=? AND legend=?", (uid, num))
    if r is None:
        raise _err(409, "이 전설의 잡기 권리가 없습니다. 판을 깬 뒤 '이 ★로 잡기' 를 골라 주세요.")
    if r["state"] == "caught":
        raise _err(409, "이미 잡은 전설입니다.")
    star = int(r["star"])
    mon = catch_mon(uid, num, star)
    wild = dict(mon, status="")
    u = db.q1("SELECT balls FROM users WHERE id=?", (uid,))
    ball_id, bonus, balls = battle_routes._take_ball(uid, int(u["balls"] if u else 0), ball, wild, _lead(uid),
                                                     CATCH_TURN, hour)
    sp = achievements.catch_species(deps.dex().get(mon["species"])) or {}
    sp = dict(sp, catch=max(45, int(sp.get("catch") or 0)))
    caught, shakes = P.catch_attempt(sp, mon, random.SystemRandom(), bonus, config.RIFT_CATCH_HP, 1.0)
    out = {"caught": bool(caught), "shakes": shakes, "ball": ball_id, "balls": balls, "legend": num, "star": star}
    if not caught:
        out["message"] = MISS[min(shakes, 3)]
        out["ballOptions"] = ball_options(uid, num, star)
        return out
    cur = db.run("UPDATE rift_catch SET state='caught', at=? WHERE user_id=? AND legend=? AND state='right'",
                 (_iso(now), uid, num))
    if getattr(cur, "rowcount", 1) == 0:
        raise _err(409, "이미 잡은 전설입니다.")
    happy = items.ball_extra(ball_id).get("happiness")
    if happy:
        mon["happiness"] = happy
    got, where_ = battle_routes.store_caught(uid, mon, ball_id)
    db.run("UPDATE rift_catch SET pokemon_id=? WHERE user_id=? AND legend=?", (got.get("id"), uid, num))
    items.mark_seen(uid, mon["species"], True, auth.now_iso())
    try:
        achievements.on_obtain(uid, mon, "catch", ball=ball_id)
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 업적 실패 %s: %r" % (uid, e))
    name = deps.dex().name(mon["species"])
    msg = "신난다! %s 을(를) 잡았다!" % name
    if where_ == "box":
        msg += " 자리가 없어서 PC 박스로 보냈다."
    out.update(mon=got, where=where_, message=msg)
    return out


# ---------------------------------------------------------------- 보여주기
def overview(uid, now=None):
    """GET /api/rift - 켜짐 · 균열 칸(안 열린 칸은 '???') · 오늘의 기운 · 집결 창 · 내 팀 · 내 대기/방 · 첫 클리어 표."""
    now = _now(now)
    touch(uid, now)
    s, e = event_window()
    on = s <= now < e
    ok = ready()
    out = {"on": on, "ready": ok, "now": _iso(now), "start": _iso(s), "end": _iso(e),
           "catchUntil": _iso(e + datetime.timedelta(days=config.RIFT_CATCH_GRACE_DAYS)),
           "message": closed_text(now) if not on else (None if ok else "균열 관측소가 아직 준비 중입니다."),
           "day": _day(now), "mods": public_mods(mods_on(now)) if (ok and on) else [],
           "rally": rally_card(now),
           "rules": {"min": config.RIFT_MIN_PLAYERS, "max": config.RIFT_MAX_PLAYERS, "wait": config.RIFT_QUEUE_WAIT,
                     "highStar": HIGH_STAR, "teamMax": config.RIFT_TEAM_MAX, "teamLevel": config.RIFT_TEAM_LEVEL,
                     "bossLevels": [boss_level(0, k, {}) for k in STARS], "perfect": PERFECT}}
    clears = {}
    for r in db.q("SELECT legend, star, best_secs FROM rift_clear WHERE user_id=?", (uid,)):
        clears[(r["legend"], r["star"])] = r["best_secs"]
    catches = dict((r["legend"], r) for r in db.q("SELECT * FROM rift_catch WHERE user_id=?", (uid,)))
    d = deps.dex()
    legs = []
    for sl in slots(now):
        num, o = sl["num"], sl["opens"]
        if num is None:
            legs.append({"slot": sl["slot"], "num": None, "name": HIDDEN, "kr": HIDDEN, "opensAt": _iso(o),
                         "opened": False, "open": False, "locked": True, "ready": False, "cleared": [], "best": {},
                         "next": None, "catch": None})
            continue
        opened = True
        cleared = sorted(k for (n, k) in clears if n == num)
        nxt = 1
        while (num, nxt) in clears and nxt < 5:
            nxt += 1
        c = catches.get(num)
        row = {"slot": sl["slot"], "num": num, "name": name_of(num), "kr": d.name(num), "opensAt": _iso(o),
               "opened": opened,
               "open": opened and on, "locked": not opened,
               "ready": bool(opened and ok and legend_data(num) is not None),
               "cleared": cleared, "best": dict((str(k), clears[(num, k)]) for k in cleared),
               "next": nxt if (num, 5) not in clears else None,
               "catch": ({"state": c["state"], "star": c["star"], "pokemonId": c["pokemon_id"]} if c else None)}
        if c is not None and c["state"] == "right":
            row["catch"]["ballOptions"] = ball_options(uid, num, int(c["star"]))
        legs.append(row)
    out["legends"] = legs
    mons, picked = team_mons(uid)
    out["team"] = [_card(m) for m in mons]
    out["teamSet"] = picked
    with _lock:
        w = _where.get(uid)
        q = _queue_view(w[1], now) if w and w[0] == "queue" else None
        room = _rooms.get(w[1]) if w and w[0] == "room" else None
    out["queue"] = q
    out["room"] = public(room, uid, now) if room is not None else None
    out["hall"] = hall()
    return out


def hall():
    """첫 클리어 기록 (전설 · ★ 마다 서버에서 처음 깬 방). 사람 · 포켓몬 · 기술 · 걸린 시간. **도구는 없다** (적지도 않는다)."""
    d = deps.dex()
    rows = db.q("SELECT f.legend, f.star, r.members, r.teams, r.secs, r.at FROM rift_first f"
                " JOIN rift_run r ON r.id=f.run_id")
    out = []
    for r in rows:
        try:
            members = json.loads(r["members"] or "[]")
            teams = json.loads(r["teams"] or "[]")
        except ValueError:
            continue
        ms = []
        for k, m in enumerate(members):
            if m.get("left"):
                continue
            team = teams[k] if k < len(teams) else []
            ms.append({"name": m.get("name"),
                       "team": [{"species": x.get("species"), "num": x.get("num"), "kr": d.name(x.get("species")),
                                 "shiny": bool(x.get("shiny")),
                                 "moves": [{"key": mv, "kr": d.move_name(mv)} for mv in x.get("moves") or []]}
                                for x in team]})
        out.append({"legend": r["legend"], "name": name_of(r["legend"]), "star": r["star"], "secs": r["secs"],
                    "at": r["at"], "members": ms})
    order = dict((n, i) for i, (n, _) in drawn().items())
    out.sort(key=lambda x: (order.get(x["legend"], 99), x["star"]))
    return out


def me_card(uid, now=None):
    """/api/me 에 싣는 짧은 것. 이벤트 창 밖 · 시즌 전이면 None (질의도 없다). 앱은 이걸로 집결 빛기둥 · 트레이 줄을 띄운다."""
    if not season_open():
        return None
    now = _now(now)
    s, e = event_window()
    if not (s <= now < e):
        # 끝난 뒤 하루(잡기 유예)는 **아직 안 쓴 잡기 권리가 있는 사람에게만** 카드를 준다 - 앱이 이것으로 이벤트 탭 ·
        # 트레이 줄을 띄우므로, 없으면 권리가 남았는데 볼을 던질 곳(탭)이 사라진다. 집결 · 대기 · 방은 없다.
        until = e + datetime.timedelta(days=config.RIFT_CATCH_GRACE_DAYS)
        if not (e <= now < until):
            return None
        r = db.q1("SELECT COUNT(*) c FROM rift_catch WHERE user_id=? AND state='right'", (uid,))
        left = (r["c"] if r else 0) or 0
        if not left:
            return None
        last = opened_nums(now)
        latest = last[-1] if last else None
        return {"on": True, "grace": True, "ready": ready(), "endsIn": int((until - now).total_seconds()),
                "latest": latest, "latestAt": _iso(opens_at(latest)) if latest else None, "rally": None,
                "room": None, "queue": False, "result": None, "rights": left}
    ensure_posts(now)
    opened = opened_nums(now)
    with _lock:
        w = _where.get(uid)
        last = _last.get(uid)
    r = db.q1("SELECT COUNT(*) c FROM rift_catch WHERE user_id=? AND state='right'", (uid,))
    latest = opened[-1] if opened else None
    return {"on": True, "ready": ready(), "endsIn": int((e - now).total_seconds()),
            "latest": latest, "latestAt": _iso(opens_at(latest)) if latest else None,
            "rally": rally_card(now), "room": w[1] if w and w[0] == "room" else None,
            "queue": bool(w and w[0] == "queue"), "result": last, "rights": (r["c"] if r else 0) or 0}


# ---------------------------------------------------------------- 칭호 목록
def title_rows(now=None):
    """도감 탭 '칭호' 목록 (id, 묶음, 조건, 지금 얻을 수 있나) - arche.title_rows 와 같은 꼴. 시즌 전에는 안 보인다."""
    if not season_open():
        return []
    is_open = _now(now) < event_window()[1]
    group = "시간의 균열" if is_open else "지난 이벤트 (다시 얻을 수 없음)"
    nums = [n for _, (n, _) in sorted(drawn().items())]
    _titles_sync(nums)
    rows = [("rift_%d" % n, group, "「%s」 균열 ★5 를 서버에서 가장 먼저 깬 방에 있기" % name_of(n), is_open)
            for n in nums]
    rows.append(("rift_all", group, "%s 균열의 ★5 를 모두 깨기" % COUNT_KR.get(slot_count(), str(slot_count())),
                 is_open))
    return rows


# ---------------------------------------------------------------- 관측소 (게시판)
_posts_at = [0.0]
_posts_lock = threading.Lock()


def npc_user(now=None):
    """관측소 계정 (없으면 만든다). **로그인할 수 없다** - 비밀번호 해시가 비어 있다 (arche.npc_user 와 같다).
    그 이름을 진짜 사람이 쓰고 있으면 None (남의 이름으로 글을 올리지 않는다)."""
    name = str((data() or {}).get("npc") or NPC_NAME).strip()
    r = db.q1("SELECT id, username, pw_hash FROM users WHERE username=?", (name,))
    if r is None:
        db.run("INSERT OR IGNORE INTO users (username, pw_hash, pw_salt, pw_iter, balls, money, created_at)"
               " VALUES (?,?,?,1,0,0,?)", (name, b"", b"", _iso(_now(now))))
        r = db.q1("SELECT id, username, pw_hash FROM users WHERE username=?", (name,))
    if r is None or len(r["pw_hash"] or b""):
        print("[rift] 관측소 이름 '%s' 을(를) 진짜 사람이 쓰고 있어 게시판 글을 올리지 않습니다 - 이름을 바꾸세요" % name)
        return None
    return r


def _post(ref, title, body, now):
    """관측소 이름으로 글 하나 (ref 가 이미 있으면 아무것도 안 한다 - 지운 글도 '있는 것'). 올렸으면 True."""
    if not str(body or "").strip():
        return False
    npc = npc_user(now)
    if npc is None:
        return False
    cur = db.run("INSERT INTO board_post (kind, user_id, author, title, body, created_at, ref)"
                 " SELECT 'free', ?, ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM board_post WHERE ref=?)",
                 (npc["id"], npc["username"], str(title)[:80], str(body), _iso(now), ref, ref))
    return bool(getattr(cur, "rowcount", 1))


def ensure_posts(now=None, force=False):
    """열린 칸의 관측 기록 (뽑힌 갈래의 boardPost, ref 'rift:slot:<칸>' - 제목은 '[관측 기록 n] n번째 균열 — 부제') 과
    예약 글 (posts). 프로세스 안에서 POST_EVERY 초에 한 번만 본다. 이벤트가 끝나고 하루까지."""
    if not season_open():
        return
    now = _now(now)
    if not force and time.monotonic() - _posts_at[0] < POST_EVERY:
        return
    if not _posts_lock.acquire(blocking=False):
        return
    try:
        _posts_at[0] = time.monotonic()
        if not ready():
            return
        d = data()
        s, e = event_window()
        if now < s or now >= e + datetime.timedelta(days=1):
            return
        n_slots = slot_count()
        for sl in (slots(now) if now < e else []):
            num, i = sl["num"], sl["slot"]
            if num is None:
                continue
            bp = (legend_data(num) or {}).get("boardPost")
            if not bp:
                continue
            nth = "마지막" if i == n_slots else ("%s 번째" % ORDINAL[i - 1] if i <= len(ORDINAL) else "%d번째" % i)
            head = "[관측 기록 %d] %s 균열" % (i, nth)
            if isinstance(bp, str):
                title, body = "%s — %s" % (head, name_of(num)), bp
            elif bp.get("title"):
                title, body = str(bp["title"]), str(bp.get("body") or "")
            else:
                title = "%s — %s" % (head, str(bp.get("subtitle") or name_of(num)))
                body = str(bp.get("body") or "")
            _post("rift:slot:%d" % i, title, body, now)
        for p in d.get("posts") or []:
            at = _parse_kst(p.get("at"))
            if at is None or now < at:
                continue
            _post(str(p["ref"]), str(p.get("title") or "균열 관측 기록"), str(p.get("body") or ""), now)
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 관측소 글 실패: %r" % (e,))
    finally:
        _posts_lock.release()


def _secs_text(secs):
    secs = float(secs or 0)
    m, s = int(secs // 60), secs - int(secs // 60) * 60
    return ("%d분 %.1f초" % (m, s)) if m else ("%.1f초" % s)


def _post_first(room, winners, now):
    """첫 클리어 알림 (ref 'rift:first:<번호>:<★>'). 사람 · 포켓몬 · 기술 · 걸린 시간 - **지닌 도구는 쓰지 않는다**."""
    try:
        d = deps.dex()
        name = name_of(room.legend)
        lines = ["%s ★%d 균열이 처음으로 닫혔다. 걸린 시간 %s." % (name, room.star, _secs_text(room.secs)), ""]
        for m in winners:
            team = room.teams[m["p"]] if m["p"] < len(room.teams) else []
            mons = ["%s (%s)" % (d.name(x.get("species")), ", ".join(d.move_name(mv) for mv in x.get("moves") or []))
                    for x in team]
            lines.append("· %s — %s" % (m["name"], " / ".join(mons)))
        _post("rift:first:%d:%d" % (room.legend, room.star), "「%s」 ★%d 첫 클리어" % (name, room.star),
              "\n".join(lines), now)
    except Exception as e:                                      # noqa: BLE001
        print("[rift] 첫 클리어 글 실패: %r" % (e,))
