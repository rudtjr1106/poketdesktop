# -*- coding: utf-8 -*-
"""2:2 랭크 — 더블배틀 랭크전 (시즌 7, 2026-11-30 사용자).

> 랭크는 1:1 / 2:2 랭크 별개의 랭크로 진행될거야 본가 룰대로 만들어줘 · 보상은 우선 적절하게 (없어도 됨)
> 4마리를 직접 선택할 수 있게 해 (파티는 4마리만 설정할 수 있게 팀을 따로 정하는 기능) · 재생은 투기장처럼

1:1 랭크(pvp.py)와 **같은 틀, 다른 장부**다.

  · 판      1:1 처럼 거는 순간 서버가 AI 끼리 한 판을 끝까지 계산한다. 판정은 독도 더블 엔진(common/double_battle)
            그대로, 고르기는 더블 AI (common/double_ai). 로그는 pvp_match (kind='double') 에 a 쪽 기준으로 남고,
            다시 보기(pvp.match_view)가 double_battle.view_log 로 보는 사람 시점으로 바꾼다. 재생은 투기장(arena_double).
  · 팀      꼭 4마리 (rank2_team, 앞 둘이 먼저 나간다). 정하지 않았으면 랭크 팀(없으면 바탕화면 파티)의 앞 4마리.
            규칙은 랭크 팀과 같다 (Lv.50 상한 · 전설 · 환상 한 마리 · 같은 종 한 마리 · 같은 도구 한 마리 - pvp.check_team).
  · 장부    rank2_stat - 숨은 점수 · RP · 판수 · 연승 · 하루 20판(넘으면 연습판) · 하루 첫 승이 1:1 과 따로다.
            RP 셈은 1:1 과 같은 식 (season.rp_change). 티어는 RP 로만 (챔피언 · 사천왕 자리는 아직 없다).
  · 상금    이긴 판 500원 (연습판 100원) - 1:1 과 **같은 하루 한도**를 쓴다 (rank_stat.earned). 시즌 끝 보상은 시즌 7 에는
            없다 (순위 · 티어만 남는다 - 사용자 '나중에 추가하면 되니까').
  · 여는 때 config.DOUBLE_RANK_FROM (7). 그 전에는 길이 404 를 준다.

전적(battle_record)은 kind='double' 로 남는다. 1:1 전적 · 순위에는 섞이지 않는다 (pvp.records 가 뺀다).
"""
import datetime
import random

from . import config, db, deps, items, pvp, season

KIND = "double"
TEAM_SIZE = 4
LABEL = "2:2 랭크 팀"
DAILY_BATTLES = pvp.DAILY_BATTLES
PLACEMENT = pvp.PLACEMENT
MAX_TURNS = 60              # 한 판 상한 - 넘기면 엔진이 남은 머릿수 · 체력으로 가른다
RP_BANDS = pvp.RP_BANDS
PICK_CLOSEST = pvp.PICK_CLOSEST
PAIR_COOLDOWN_MIN = pvp.PAIR_COOLDOWN_MIN
REPEAT_MIN = pvp.RANDOM_REPEAT_MIN


def is_open():
    """2:2 랭크가 열렸나 - 부를 때마다 시즌 번호와 견준다 (import 때 복사하지 않는다)."""
    return season.SEASON >= config.DOUBLE_RANK_FROM


def closed_text():
    return "2:2 랭크는 시즌 %d 부터 열립니다." % config.DOUBLE_RANK_FROM


def _iso(t=None):
    return pvp._iso(t)


# ---------------------------------------------------------------- 팀
def team_ids(uid):
    """정해 둔 2:2 팀의 포켓몬 id (자리 순, 내 것만). 없으면 빈 목록."""
    rows = db.q("SELECT t.pokemon_id FROM rank2_team t JOIN pokemon p"
                " ON p.id=t.pokemon_id AND p.user_id=t.user_id"
                " WHERE t.user_id=? ORDER BY t.pos", (uid,))
    return [r["pokemon_id"] for r in rows]


def team_source(uid):
    """고르는 창 · 싸우는 팀의 바탕. 정해 둔 팀, 없으면 랭크 팀(없으면 바탕화면 파티)의 **앞 4마리** (제한 뒤에서)."""
    ids = team_ids(uid)
    if ids:
        marks = ",".join("?" * len(ids))
        rows = dict((r["id"], r) for r in db.q(
            "SELECT * FROM pokemon WHERE user_id=? AND id IN (%s)" % marks, (uid,) + tuple(ids)))
        return [db.row_to_mon(rows[i]) for i in ids if i in rows]
    return pvp.restrict(pvp._ranked_source(uid))[0][:TEAM_SIZE]


def team(uid):
    """2:2 랭크에서 실제로 싸우는 팀 (레벨은 아직 안 자른 것). 탐험에 나가 있는 포켓몬은 빠진다 (검토 11/30 -
    탐험이 2:2 팀을 막기 전에 보낸 것 · 다른 길로 나간 것이 있어도 싸우지 않게)."""
    from . import expedition
    away = expedition.away_ids(uid)
    return [m for m in pvp.restrict(team_source(uid))[0] if m.get("id") not in away][:TEAM_SIZE]


def set_team(uid, ids):
    """2:2 팀을 정한다. **꼭 4마리** (빈 목록이면 등록을 풀고 랭크 팀의 앞 4마리로 싸운다)."""
    clean = pvp.check_team(uid, ids, LABEL)
    if clean and len(clean) != TEAM_SIZE:
        raise ValueError("%s은 %d마리로 정해야 합니다 (지금 %d마리)." % (LABEL, TEAM_SIZE, len(clean)))
    db.run("DELETE FROM rank2_team WHERE user_id=?", (uid,))
    for pos, pid in enumerate(clean):
        db.run("INSERT INTO rank2_team (user_id, pos, pokemon_id) VALUES (?,?,?)", (uid, pos, pid))
    return clean


def ready(mons):
    """나갈 수 있는 팀인가 - Lv.RANK_MIN_LEVEL 이상 4마리. (됐나, 그런 마릿수)."""
    n = sum(1 for m in mons or [] if int(m.get("level") or 1) >= season.RANK_MIN_LEVEL)
    return n >= TEAM_SIZE, n


def short(uid):
    """2:2 랭크를 걸 수 없는 팀이면 그 까닭 한 줄, 되면 None."""
    mons = team(uid)
    ok, n = ready(mons)
    if not ok:
        return ("2:2 랭크는 Lv.%d 이상 포켓몬 %d마리로 팀을 채워야 걸 수 있습니다 (지금 %d마리)."
                % (season.RANK_MIN_LEVEL, TEAM_SIZE, n))
    if pvp.held_rule_on() and pvp.same_held(mons):
        return pvp.held_why(mons, LABEL if team_ids(uid) else "랭크 팀")
    return None


# ---------------------------------------------------------------- 장부
def stat_row(uid):
    r = db.q1("SELECT * FROM rank2_stat WHERE user_id=?", (uid,))
    if r:
        return r
    db.run("INSERT INTO rank2_stat (user_id, updated_at) VALUES (?,?) ON CONFLICT(user_id) DO NOTHING",
           (uid, _iso()))
    return db.q1("SELECT * FROM rank2_stat WHERE user_id=?", (uid,))


def is_practice(uid):
    """지금 걸면 연습판인가 = 오늘(한국 날짜) 2:2 를 20판 다 걸었나. 읽기만 한다."""
    r = db.q1("SELECT fought, fought_day FROM rank2_stat WHERE user_id=?", (uid,))
    return bool(r) and r["fought_day"] == pvp._today() and (r["fought"] or 0) >= DAILY_BATTLES


def note_fight(uid):
    stat_row(uid)
    today = pvp._today()
    db.run("UPDATE rank2_stat SET fought = CASE WHEN fought_day=? THEN fought + 1 ELSE 1 END, fought_day=?"
           " WHERE user_id=?", (today, today, uid))


def cooldown_left(uid):
    """다시 걸 수 있을 때까지 남은 초 (1:1 과 같은 설정 · 2:2 판만 센다)."""
    wait = int(config.RANDOM_COOLDOWN_SEC)
    if wait <= 0:
        return 0
    r = db.q1("SELECT MAX(ended_at) last FROM battle_record WHERE user_id=? AND started=1 AND kind=?",
              (uid, KIND))
    last = r["last"] if r else None
    if not last:
        return 0
    try:
        t = datetime.datetime.fromisoformat(last)
    except ValueError:
        return 0
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return max(0, int(wait - (pvp._now() - t).total_seconds() + 0.999))


def fight_status(uid):
    row = stat_row(uid)
    used = row["fought"] if row["fought_day"] == pvp._today() else 0
    return {"foughtToday": used, "dailyBattles": DAILY_BATTLES, "left": max(0, DAILY_BATTLES - used),
            "practice": used >= DAILY_BATTLES, "practiceReward": pvp.PRACTICE_REWARD["win"],
            "randomCooldownSec": int(config.RANDOM_COOLDOWN_SEC), "randomCooldownLeft": cooldown_left(uid)}


def can_start(uid, practice_ok=False):
    """내 쪽 조건만 (상대를 고르기 전에)."""
    if not is_open():
        return closed_text()
    if not team(uid):
        return "데리고 다니는 포켓몬이 없습니다."
    why = short(uid)
    if why:
        return why
    if not practice_ok and is_practice(uid):
        return "오늘은 2:2 랭크를 %d판까지 걸 수 있습니다. 내일 다시 해주세요." % DAILY_BATTLES
    left = cooldown_left(uid)
    if left:
        return "2:2 랭크는 %d초 뒤에 다시 걸 수 있습니다." % left
    return None


# ---------------------------------------------------------------- 상대 고르기
def _all_teams():
    """사람마다 2:2 에서 싸울 팀의 (종, 레벨). 정해 둔 팀, 없으면 1:1 랭크 팀(제한 뒤)의 앞 4마리."""
    teams = dict((uid, mons[:TEAM_SIZE]) for uid, mons in pvp._all_teams().items())
    mine = {}
    for r in db.q("SELECT t.user_id, p.species, p.level FROM rank2_team t"
                  " JOIN pokemon p ON p.id=t.pokemon_id AND p.user_id=t.user_id ORDER BY t.user_id, t.pos"):
        mine.setdefault(r["user_id"], []).append({"species": r["species"], "level": r["level"]})
    for uid, mons in mine.items():
        teams[uid] = pvp.restrict(mons)[0][:TEAM_SIZE]
    return teams


def _met(uid, minutes, practice=True):
    """오늘(한국 날짜) 그 시간 안에 2:2 로 붙은 상대 -> 마지막 시각."""
    since = max(pvp._now() - datetime.timedelta(minutes=minutes), pvp._day_start())
    rows = db.q("SELECT foe_id, MAX(ended_at) last FROM battle_record WHERE user_id=? AND kind=?"
                " AND ended_at > ? AND foe_id IS NOT NULL" + ("" if practice else " AND practice=0") +
                " GROUP BY foe_id", (uid, KIND, _iso(since)))
    return dict((r["foe_id"], r["last"]) for r in rows)


def find_opponent(uid, rng=None):
    """2:2 상대 하나. 없으면 None. RP 가 가까운 띠부터, 띠 안에서는 오늘 안 만난 · 전력이 가까운 사람 몇 명 중 하나."""
    rng = rng or random
    teams = _all_teams()
    mons = teams.get(uid)
    if not mons or not ready(mons)[0]:
        return None
    skip = set(_met(uid, REPEAT_MIN, practice=False)) | set(_met(uid, PAIR_COOLDOWN_MIN)) | pvp._blocked_ids(uid)
    skip.add(uid)
    my_power = pvp.team_power(mons) or 1.0
    points, ratings = {}, {}
    for r in db.q("SELECT user_id, rp, rating FROM rank2_stat"):
        points[r["user_id"]] = r["rp"] or 0
        ratings[r["user_id"]] = r["rating"]
    my_rp, my_mmr = points.get(uid, 0), ratings.get(uid, pvp.BASE_RATING)
    pool = [(abs(pvp.team_power(t) / my_power - 1.0), other) for other, t in teams.items()
            if other not in skip and ready(t)[0]]
    if not pool:
        return None
    seen_today = set(_met(uid, 60 * 24, practice=False))
    for band in RP_BANDS:
        near = [(g, u) for g, u in pool if band is None or abs(points.get(u, 0) - my_rp) <= band]
        if not near:
            continue

        def cost(c):
            return abs(points.get(c[1], 0) - my_rp) + (pvp.MET_PENALTY if c[1] in seen_today else 0)

        best = min(cost(c) for c in near)
        close = sorted((c for c in near if cost(c) <= best + pvp.RP_TIE),
                       key=lambda c: c[0] + abs(ratings.get(c[1], pvp.BASE_RATING) - my_mmr) * pvp.MMR_WEIGHT)
        return rng.choice(close[:PICK_CLOSEST])[1]
    return None


# ---------------------------------------------------------------- 한 판
def run_match(a_uid, b_uid, seed=None, practice=None):
    """두 사람을 2:2 로 붙이고 결과를 남긴다. 부르는 순간 판이 끝난다 (pvp.run_match 와 같은 꼴을 돌려준다)."""
    if practice is None:
        practice = is_practice(a_uid)
    practice = bool(practice)
    dex = deps.dex()
    a_mons = pvp.strip_held(pvp.capped(team(a_uid)))[0]
    b_mons = pvp.strip_held(pvp.capped(team(b_uid)))[0]
    if len(a_mons) < 2 or len(b_mons) < 2:
        raise ValueError("양쪽 다 포켓몬이 두 마리 이상 있어야 합니다.")
    seed = random.randrange(1 << 30) if seed is None else int(seed)
    from . import gimmick, mega
    from common import double_ai as DA         # (판을 걸 때만 부른다 - 서버가 뜰 때 더블 AI 를 안 읽는다)
    a_name, b_name = pvp._name(a_uid), pvp._name(b_uid)
    out = DA.simulate(dex, a_mons, b_mons, seed=seed, names=(a_name, b_name),
                      keystone={"me": mega.has_keystone(a_uid), "foe": mega.has_keystone(b_uid)},
                      zring=gimmick.flags(a_uid, b_uid), tera_orb=gimmick.orbs(a_uid, b_uid),
                      max_turns=MAX_TURNS)
    res_a = {"me": "win", "foe": "lose", "draw": "draw"}[out["winner"]]
    res_b = {"win": "lose", "lose": "win", "draw": "draw"}[res_a]
    winner_id = a_uid if res_a == "win" else (b_uid if res_a == "lose" else None)
    row_a, row_b = stat_row(a_uid), stat_row(b_uid)
    money_a = pvp._rating_row(a_uid)
    pay_a, day, used_a = pvp._reward_for(a_uid, money_a, "random", res_a, practice)

    mid = db.run(
        "INSERT INTO pvp_match (kind, a_id, b_id, a_name, b_name, winner, turns, seed, engine, log,"
        " a_reward, b_reward, created_at, practice) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (KIND, a_uid, b_uid, a_name, b_name, winner_id, out["turns"], seed, pvp.VERSION,
         pvp.pack(out["events"]), pay_a, 0, _iso(), 1 if practice else 0)).lastrowid
    left = out.get("left") or {}
    ratio_a = pvp.power_ratio(a_mons, b_mons)
    fin_a = _settle(a_uid, row_a, b_uid, b_name, res_a, pay_a, day, used_a, out["turns"],
                    left.get("me", 0), left.get("foe", 0), a_mons[0]["species"], b_mons[0]["species"],
                    mid, row_b["rating"], True, ratio_a, practice)
    fin_b = _settle(b_uid, row_b, a_uid, a_name, res_b, 0, day, 0, out["turns"],
                    left.get("foe", 0), left.get("me", 0), b_mons[0]["species"], a_mons[0]["species"],
                    mid, row_a["rating"], False, 1.0 / ratio_a, practice)
    return {"matchId": mid, "winner": winner_id, "turns": out["turns"], "kind": KIND, "seed": seed,
            "practice": practice, "a": fin_a, "b": fin_b}


def _settle(uid, row, foe_id, foe_name, result, pay, day, used, turns, my_left, foe_left, lead, foe_lead,
            mid, foe_rating, started, power_ratio, practice):
    """한 사람 몫의 뒤처리 (pvp._settle 의 2:2 판). 걸려온 쪽은 전적에만 남고, 연습판은 상금만."""
    if started and pay > 0:
        items.money_add(uid, pay)
    if not started:
        pay = 0
    rating, delta = row["rating"], 0
    rp, rp_delta, notes = row["rp"] or 0, 0, []
    peak = row["peak_rp"] or 0
    today = pvp._today()
    first_win = False
    if started and not practice:
        exp = season.expected(row["rating"], foe_rating, power_ratio)
        delta = int(round(pvp.K * (pvp._score(result) - exp)))
        rating = max(0, row["rating"] + delta)
        first_win = result == "win" and row["win_day"] != today
        rp, rp_delta, notes = season.rp_change(result, row["rating"], foe_rating, row["streak"], first_win,
                                               rp, peak, power_ratio)
        peak = max(peak, rp)
    db.run("INSERT INTO battle_record (user_id, foe_id, foe_name, kind, result, rating, delta, reward, turns,"
           " my_left, foe_left, lead, foe_lead, match_id, started, ended_at, rp, rp_delta, practice)"
           " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
           (uid, foe_id, foe_name, KIND, result, rating, delta, pay, turns, my_left, foe_left, lead, foe_lead,
            mid, 1 if started else 0, _iso(), rp, rp_delta, 1 if practice else 0))
    if not started:
        return {"userId": uid, "result": result, "reward": 0, "rating": rating, "delta": 0, "rp": rp,
                "rpDelta": 0, "started": False, "practice": practice, "myLeft": my_left, "foeLeft": foe_left}
    # 상금은 1:1 과 같은 하루 한도 (rank_stat.earned)
    db.run("UPDATE rank_stat SET earned_day=?, earned=?, updated_at=? WHERE user_id=?",
           (day, used + pay, _iso(), uid))
    if not practice:
        from . import guild                 # 길드 일일 미션 '랜덤 배틀 하기' - 2:2 도 랜덤 배틀이다
        guild.note_safe(uid, "rank")
        won, lost, drew = (1 if result == "win" else 0), (1 if result == "lose" else 0), (1 if result == "draw" else 0)
        games = row["games"] + 1
        streak = (max(1, row["streak"] + 1) if won else min(-1, row["streak"] - 1) if lost else 0)
        db.run("UPDATE rank2_stat SET rating=?, games=?, wins=wins+?, losses=losses+?, draws=draws+?, streak=?,"
               " best=?, ranked=?, rp=?, peak_rp=?, win_day=?, updated_at=? WHERE user_id=?",
               (rating, games, won, lost, drew, streak, max(row["best"], rating), 1 if games >= PLACEMENT else 0,
                rp, peak, today if first_win else row["win_day"], _iso(), uid))
    out = {"userId": uid, "result": result, "reward": pay, "rating": rating, "delta": delta, "rp": rp,
           "rpDelta": rp_delta, "rpNotes": notes, "started": True, "practice": practice,
           "myLeft": my_left, "foeLeft": foe_left}
    out.update(season.tier_public(season.tier_of(rp)))
    return out


# ---------------------------------------------------------------- 조회
def summary(uid):
    """내 2:2 장부 (pvp.summary 와 같은 열쇠 - 화면이 같은 그리기를 쓴다). 친구 배틀 칸은 0."""
    r = stat_row(uid)
    rp = r["rp"] or 0
    nxt, need = season.next_tier(rp)
    mons = team(uid)
    out = {"rating": r["rating"], "games": r["games"], "wins": r["wins"], "losses": r["losses"],
           "draws": r["draws"], "friendWins": 0, "friendLosses": 0, "friendDraws": 0,
           "streak": r["streak"], "best": r["best"], "ranked": bool(r["ranked"]),
           "placementLeft": max(0, PLACEMENT - r["games"]),
           "earnedToday": _earned_today(uid), "dailyCap": pvp.DAILY_CAP, "season": season.SEASON,
           "winReward": pvp.REWARD["win"], "rp": rp, "peakRp": r["peak_rp"] or 0,
           "peakTier": season.tier_of(r["peak_rp"] or 0), "nextTier": nxt,
           "nextTierKr": season.TIER_KR.get(nxt) if nxt else None, "rpToNext": need,
           "floorRp": season.floor_rp(r["peak_rp"] or 0), "firstWinToday": r["win_day"] == pvp._today(),
           "teamRegistered": bool(team_ids(uid)), "teamSize": len(mons), "teamMax": TEAM_SIZE,
           "restrictedMax": pvp.RESTRICTED_MAX, "restrictedDropped": 0,
           "sameSpeciesMax": pvp.SAME_SPECIES_MAX, "sameDropped": 0, "levelCap": season.LEVEL_CAP,
           "rankReady": ready(mons)[0], "rankReadyCount": ready(mons)[1],
           "rankMin": {"count": TEAM_SIZE, "level": season.RANK_MIN_LEVEL}, "fmt": KIND}
    out.update(season.tier_public(season.tier_of(rp)))
    return out


def _earned_today(uid):
    """오늘 받은 상금 (1:1 과 같은 장부 - rank_stat.earned)."""
    r = db.q1("SELECT earned, earned_day FROM rank_stat WHERE user_id=?", (uid,))
    return (r["earned"] or 0) if r and r["earned_day"] == pvp._today() else 0


def ranking(limit=50, uid=None):
    """2:2 순위표 (pvp.ranking 과 같은 꼴). 배치(5판)를 마친 사람만, RP 순. 티어는 2:2 RP 로."""
    rows = db.q("SELECT r.user_id, r.rating, r.rp, r.games, r.wins, r.losses, r.draws, r.streak, u.username"
                " FROM rank2_stat r JOIN users u ON u.id=r.user_id WHERE r.ranked=1"
                " ORDER BY r.rp DESC, r.rating DESC, r.wins DESC LIMIT ?", (limit,))
    deco = season.deco_map([r["user_id"] for r in rows])
    from . import guild
    flags = guild.name_flags([r["user_id"] for r in rows])
    out = []
    for i, r in enumerate(rows, 1):
        d = deco.get(r["user_id"], {})
        t = season.tier_public(season.tier_of(r["rp"] or 0))
        out.append({"rank": i, "userId": r["user_id"], "name": r["username"], "flag": flags.get(r["user_id"]),
                    "rating": r["rating"], "rp": r["rp"] or 0, "tier": t.get("tier"), "tierKr": t.get("tierKr"),
                    "title": d.get("title"), "frame": d.get("frame"), "frameColor": d.get("frameColor"),
                    "games": r["games"], "wins": r["wins"], "losses": r["losses"], "draws": r["draws"],
                    "streak": r["streak"], "me": uid is not None and r["user_id"] == uid})
    return out
