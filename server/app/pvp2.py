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
            없었고, 시즌 8 부터 맨 위 다섯 자리에 칭호만 준다 (season.S8_DOUBLE_REWARDS · migrations._double_close).
  · 여는 때 config.DOUBLE_RANK_FROM (7). 그 전에는 길이 404 를 준다.

전적(battle_record)은 kind='double' 로 남는다. 1:1 전적 · 순위에는 섞이지 않는다 (pvp.records 가 뺀다).

## 두 사람씩 (12/1 사용자 '실제 사람도 2:2 … 4마리씩 총 8마리가 한 팀에 있는거야')

  · 한 판   **네 사람** - 건 사람 + 짝 대 상대 둘. 사람마다 자기 2:2 팀(4마리)을 데려와 한 자리를 맡는다 (본가 멀티배틀 -
            교체 · 쓰러진 자리는 그 포켓몬 주인의 남은 포켓몬으로만, 한 사람이 다 쓰러지면 그 자리는 비고 짝이 혼자 싸운다.
            엔진 규칙은 common/double_battle 맨 위). AI 는 편마다 하나가 두 자리를 함께 고른다.
  · 고르기  find_group: RP 가 가까운 세 사람 (띠 · 오늘 안 만난 사람 먼저 - 예전 상대 고르기 그대로, 짝이었든 상대였든
            최근에 2:2 로 만난 사람은 뺀다), 그 셋 가운데 두 편의 RP 합이 가장 가깝게 짝을 정한다. 셋이 안 되면 409.
  · 점수    **건 사람만** 움직인다 (1:1 · 예전 2:2 의 '걸려온 쪽은 전적에만 남는다'). 기대치는 편의 평균 숨은 점수끼리.
            짝 · 상대 둘은 전적(started 0)에 남고 다시 볼 수 있다 - 점수 · 하루 판수 · 상금은 그대로.
  · 저장    pvp_match 의 a = 건 사람, a2 = 짝, b = 첫 상대, b2 = 둘째 상대. battle_record 의 foe_name 은 상대 둘을 이은 것
            ('B1 · B2'), partner_id · partner_name · foe2_id 가 나머지. 다시 보기는 match_view (넷 다, 짝의 도구는 안 보인다).

## 한 사람 대 한 사람 (시즌 8, 12/13 사용자 '2:2 배틀은 타인이 아닌 본인의 포켓몬으로 1:1로 싸우는거임 총 6마리')

config.DOUBLE_SOLO_FROM (8) 부터 (solo() - 부를 때마다 시즌 번호와 견준다). 시즌 7 의 네 사람 길은 그대로 남는다 - 시즌 7 판의
다시 보기 · 전적이 그대로 보이고, 시즌 번호를 되돌리면 그대로 돈다. design-notes/2026-12-13-rank-double-solo.md.

  · 한 판   **두 사람** - 나 대 상대 한 명. 편마다 자기 2:2 팀 6마리가 **다 싸운다** (본가 더블 - 앞 둘이 먼저, 독도 더블과
            같은 꼴 · DoubleBattle 의 한 사람 편). pvp_match 의 a2 · b2 는 비고, 다시 보기는 pvp.match_view 의 한 사람 길이다.
  · 팀      꼭 6마리 (team_size). 시즌 7 에 정한 4마리 팀은 못 쓴다 - 정하지 않은 것처럼 랭크 팀(없으면 바탕화면 파티)의 앞
            6마리로 싸우고, 팀 · 장부 응답의 staleTeam(옛 팀 마릿수)으로 앱이 '6마리로 다시 정해 주세요' 를 띄운다.
  · 고르기  find_opponent: 1:1 랭크와 같은 막 (RP 띠 · 오늘 만난 사람 감점 · 30분 · 3시간 같은 상대 막이 · 막은/막힌 사람 ·
            운영자 계정). 후보는 6마리 2:2 팀(Lv.50)을 갖춘 사람. 없으면 409 (solo_short_text).
  · 점수    1:1 처럼 건 사람만. 상대는 전적(started 0)에 남고 다시 볼 수 있다.
"""
import datetime
import itertools
import random

from . import config, db, deps, items, pvp, season

KIND = "double"
TEAM_SIZE = 4               # 시즌 7 (네 사람) - 사람마다 4마리
SOLO_SIZE = 6               # 시즌 8 부터 (두 사람, config.DOUBLE_SOLO_FROM) - 자기 포켓몬 6마리가 다 싸운다
LABEL = "2:2 랭크 팀"
DAILY_BATTLES = pvp.DAILY_BATTLES
PLACEMENT = pvp.PLACEMENT
MAX_TURNS = 60              # 한 판 상한 - 넘기면 엔진이 남은 머릿수 · 체력으로 가른다
RP_BANDS = pvp.RP_BANDS
PICK_CLOSEST = pvp.PICK_CLOSEST
PAIR_COOLDOWN_MIN = pvp.PAIR_COOLDOWN_MIN
REPEAT_MIN = pvp.RANDOM_REPEAT_MIN
PEOPLE = 4                  # 한 판에 모이는 사람 (편마다 둘)
SHORT_TEXT = ("2:2 랭크는 네 사람이 모여야 붙습니다. 지금은 함께 붙을 사람이 %d명이 안 됩니다 "
              "(방금 2:2 로 만난 사람은 잠시 빠집니다). 조금 뒤에 다시 해주세요." % (PEOPLE - 1))


def is_open():
    """2:2 랭크가 열렸나 - 부를 때마다 시즌 번호와 견준다 (import 때 복사하지 않는다)."""
    return season.SEASON >= config.DOUBLE_RANK_FROM


def closed_text():
    return "2:2 랭크는 시즌 %d 부터 열립니다." % config.DOUBLE_RANK_FROM


def solo():
    """한 사람 대 한 사람(시즌 8 ~)인가 - 부를 때마다 시즌 번호와 견준다 (import 때 복사하지 않는다 - 검사가 바꾼다)."""
    return season.SEASON >= config.DOUBLE_SOLO_FROM


def team_size():
    """2:2 팀 마릿수 - 시즌 7 은 4 (네 사람이 한 자리씩), 시즌 8 부터 6 (나 혼자 두 자리)."""
    return SOLO_SIZE if solo() else TEAM_SIZE


def lead_size():
    """먼저 나가는 마릿수 (앱의 팀 창이 '1·2번이 먼저' 를 적는다). 네 사람이면 사람마다 1번, 한 사람이면 앞 둘."""
    return 2 if solo() else 1


def solo_short_text():
    return ("지금 2:2 랭크에 붙을 상대가 없습니다 (Lv.%d 이상 %d마리 2:2 팀을 갖춘 사람 가운데, 방금 2:2 로 만난 사람은 "
            "잠시 빠집니다). 조금 뒤에 다시 해주세요." % (season.RANK_MIN_LEVEL, team_size()))


def _iso(t=None):
    return pvp._iso(t)


# ---------------------------------------------------------------- 팀
def _saved(uid):
    """rank2_team 에 남은 줄 [(pokemon_id, 아직 내 것인가)] - 자리 순."""
    rows = db.q("SELECT t.pokemon_id, p.id have FROM rank2_team t LEFT JOIN pokemon p"
                " ON p.id=t.pokemon_id AND p.user_id=t.user_id"
                " WHERE t.user_id=? ORDER BY t.pos", (uid,))
    return [(r["pokemon_id"], r["have"] is not None) for r in rows]


def _stale(n_saved):
    """정해 둔 팀이 지금 마릿수와 안 맞나 (시즌 7 의 4마리 팀을 시즌 8 에). 시즌 7 은 늘 거짓 - 예전 그대로."""
    return bool(n_saved) and solo() and n_saved != SOLO_SIZE


def stale_size(uid):
    """시즌 8 에 못 쓰는 옛 2:2 팀(시즌 7 의 4마리)이면 그 마릿수, 아니면 0 - 앱이 '6마리로 다시 정해 주세요' 를 띄운다."""
    n = len(_saved(uid))
    return n if _stale(n) else 0


def team_ids(uid):
    """정해 둔 2:2 팀의 포켓몬 id (자리 순, 내 것만). 없으면 빈 목록. 시즌 8 에 남은 시즌 7 의 4마리 팀은 없는 것으로 친다."""
    rows = _saved(uid)
    if _stale(len(rows)):
        return []
    return [pid for pid, have in rows if have]


def team_source(uid):
    """고르는 창 · 싸우는 팀의 바탕. 정해 둔 팀, 없으면 랭크 팀(없으면 바탕화면 파티)의 **앞 4마리** (시즌 8 은 6마리,
    제한 뒤에서)."""
    ids = team_ids(uid)
    if ids:
        marks = ",".join("?" * len(ids))
        rows = dict((r["id"], r) for r in db.q(
            "SELECT * FROM pokemon WHERE user_id=? AND id IN (%s)" % marks, (uid,) + tuple(ids)))
        return [db.row_to_mon(rows[i]) for i in ids if i in rows]
    return pvp.restrict(pvp._ranked_source(uid))[0][:team_size()]


def team(uid):
    """2:2 랭크에서 실제로 싸우는 팀 (레벨은 아직 안 자른 것). 탐험에 나가 있는 포켓몬은 빠진다 (검토 11/30 -
    탐험이 2:2 팀을 막기 전에 보낸 것 · 다른 길로 나간 것이 있어도 싸우지 않게)."""
    from . import expedition
    away = expedition.away_ids(uid)
    return [m for m in pvp.restrict(team_source(uid))[0] if m.get("id") not in away][:team_size()]


def set_team(uid, ids):
    """2:2 팀을 정한다. **꼭 4마리** (시즌 8 은 6마리 - 빈 목록이면 등록을 풀고 랭크 팀의 앞 마리들로 싸운다)."""
    size = team_size()
    clean = pvp.check_team(uid, ids, LABEL)
    if clean and len(clean) != size:
        raise ValueError("%s은 %d마리로 정해야 합니다 (지금 %d마리)." % (LABEL, size, len(clean)))
    db.run("DELETE FROM rank2_team WHERE user_id=?", (uid,))
    for pos, pid in enumerate(clean):
        db.run("INSERT INTO rank2_team (user_id, pos, pokemon_id) VALUES (?,?,?)", (uid, pos, pid))
    return clean


def ready(mons):
    """나갈 수 있는 팀인가 - Lv.RANK_MIN_LEVEL 이상 4마리 (시즌 8 은 6마리). (됐나, 그런 마릿수)."""
    n = sum(1 for m in mons or [] if int(m.get("level") or 1) >= season.RANK_MIN_LEVEL)
    return n >= team_size(), n


def short(uid):
    """2:2 랭크를 걸 수 없는 팀이면 그 까닭 한 줄, 되면 None."""
    mons = team(uid)
    ok, n = ready(mons)
    if not ok:
        return ("2:2 랭크는 Lv.%d 이상 포켓몬 %d마리로 팀을 채워야 걸 수 있습니다 (지금 %d마리)."
                % (season.RANK_MIN_LEVEL, team_size(), n))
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
    if uid in pvp.hidden_ids():
        return pvp.HIDDEN_TEXT          # 운영자는 랭크에 안 나온다 (12/01, pvp.hidden_ids)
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
    """사람마다 2:2 에서 싸울 팀의 (종, 레벨). 정해 둔 팀, 없으면 1:1 랭크 팀(제한 뒤)의 앞 4마리 (시즌 8 은 6마리 -
    시즌 7 에 정한 4마리 팀은 없는 것으로 친다, team_ids 와 같다)."""
    size = team_size()
    teams = dict((uid, mons[:size]) for uid, mons in pvp._all_teams().items())
    mine, saved = {}, {}
    for r in db.q("SELECT t.user_id, p.species, p.level FROM rank2_team t"
                  " LEFT JOIN pokemon p ON p.id=t.pokemon_id AND p.user_id=t.user_id ORDER BY t.user_id, t.pos"):
        saved[r["user_id"]] = saved.get(r["user_id"], 0) + 1
        if r["species"] is not None:
            mine.setdefault(r["user_id"], []).append({"species": r["species"], "level": r["level"]})
    for uid, mons in mine.items():
        if not _stale(saved[uid]):
            teams[uid] = pvp.restrict(mons)[0][:size]
    return teams


def _met(uid, minutes, practice=True):
    """오늘(한국 날짜) 그 시간 안에 2:2 로 만난 사람 -> 마지막 시각. **상대였든 짝이었든** 센다 (두 사람씩, 12/1)."""
    since = max(pvp._now() - datetime.timedelta(minutes=minutes), pvp._day_start())
    rows = db.q("SELECT foe_id, foe2_id, partner_id, ended_at FROM battle_record WHERE user_id=? AND kind=?"
                " AND ended_at > ?" + ("" if practice else " AND practice=0"), (uid, KIND, _iso(since)))
    out = {}
    for r in rows:
        for other in (r["foe_id"], r["foe2_id"], r["partner_id"]):
            if other is not None and (other not in out or r["ended_at"] > out[other]):
                out[other] = r["ended_at"]
    return out


def _block_pairs(ids):
    """후보끼리 막은 사이 (어느 쪽이 막았든) - {frozenset((x, y))}. 한 판에 같이 모으지 않는다."""
    ids = list(ids)
    if not ids:
        return set()
    marks = ",".join("?" * len(ids))
    rows = db.q("SELECT user_id, target_id FROM friend_block WHERE user_id IN (%s) AND target_id IN (%s)"
                % (marks, marks), tuple(ids) + tuple(ids))
    return set(frozenset((r["user_id"], r["target_id"])) for r in rows)


def _candidates(uid):
    """상대 · 짝 후보 (find_group · find_opponent 가 같이 쓴다). 나를 고를 수 없으면 None, 되면
    (pool [(전력 차이, user_id)], {user_id: RP}, teams, cost, near_key).

      · 후보  2:2 팀(Lv.50 4마리 · 시즌 8 은 6마리)을 갖춘 사람. 나 · 막은/막힌 사람 · 운영자 · 30분 안에 2:2 로 만난 사람 ·
              오늘 3시간 안에 점수판에서 만난 사람은 뺀다 (짝이었든 상대였든).
      · cost  RP 차이 (오늘 만난 사람은 + MET_PENALTY) - 띠 안에서 가까운 차례.
      · near_key  전력 차이 + 숨은 점수 차이 (pvp._pick_fresh 와 같은 무게) - RP 가 거의 같은 사람 사이의 차례.
    """
    hidden = pvp.hidden_ids()           # 운영자는 짝으로도 상대로도 안 뽑는다 (12/01)
    if uid in hidden:
        return None
    teams = _all_teams()
    mons = teams.get(uid)
    if not mons or not ready(mons)[0]:
        return None
    skip = (set(_met(uid, REPEAT_MIN, practice=False)) | set(_met(uid, PAIR_COOLDOWN_MIN))
            | pvp._blocked_ids(uid) | hidden)
    skip.add(uid)
    my_power = pvp.team_power(mons) or 1.0
    points, ratings = {}, {}
    for r in db.q("SELECT user_id, rp, rating FROM rank2_stat"):
        points[r["user_id"]] = r["rp"] or 0
        ratings[r["user_id"]] = r["rating"]
    my_rp, my_mmr = points.get(uid, 0), ratings.get(uid, pvp.BASE_RATING)
    pool = [(abs(pvp.team_power(t) / my_power - 1.0), other) for other, t in teams.items()
            if other not in skip and ready(t)[0]]
    seen_today = set(_met(uid, 60 * 24, practice=False))

    def cost(c):
        return abs(points.get(c[1], 0) - my_rp) + (pvp.MET_PENALTY if c[1] in seen_today else 0)

    def near_key(c):
        return c[0] + abs(ratings.get(c[1], pvp.BASE_RATING) - my_mmr) * pvp.MMR_WEIGHT

    return pool, points, teams, cost, near_key


def find_opponent(uid, rng=None):
    """시즌 8 (한 사람 대 한 사람) 의 상대 하나. 없으면 None (부르는 쪽이 solo_short_text 로 409).

    1:1 랭크 상대 고르기(pvp.find_opponent · _pick_fresh)와 같은 막이다 - 후보는 _candidates (6마리 2:2 팀 · 막은 사람 ·
    운영자 · 방금 만난 사람 빼고), RP 가 가까운 띠(±50 · 100 · 200 · 끝없이)부터, 띠 안에서는 RP 차이(오늘 만난 사람은
    +30)가 가장 가까운 사람 + 10 안인 사람들을 전력 · 숨은 점수가 가까운 차례로 세워 앞의 PICK_CLOSEST 명 가운데 하나 (rng).
    """
    rng = rng or random
    got = _candidates(uid)
    if got is None:
        return None
    pool, points, _teams, cost, near_key = got
    my_rp = points.get(uid, 0)
    for band in RP_BANDS:
        near = [c for c in pool if band is None or abs(points.get(c[1], 0) - my_rp) <= band]
        if not near:
            continue
        best = min(cost(c) for c in near)
        close = sorted((c for c in near if cost(c) <= best + pvp.RP_TIE), key=near_key)
        return rng.choice(close[:PICK_CLOSEST])[1]
    return None


def find_group(uid, rng=None):
    """2:2 한 판에 모일 나머지 세 사람 (짝, 상대, 상대). 셋이 안 되면 None (부르는 쪽이 SHORT_TEXT 로 409).

      · 후보  2:2 팀(Lv.50 4마리)을 갖춘 사람. 나 · 막은/막힌 사람 · 30분 안에 2:2 로 만난 사람 · 오늘 3시간 안에 점수판에서
              만난 사람은 **짝이었든 상대였든** 뺀다 (예전 1:1 꼴 상대 고르기의 막이 그대로).
      · 셋    RP 가 가까운 띠(±50 · 100 · 200 · 끝없이)부터 - 띠 안에 셋이 있어야 그 띠에서 고른다. 띠 안에서는 RP 차이(오늘
              만난 사람은 +30)가 셋째로 가까운 사람 + 10 안인 사람들을 전력 · 숨은 점수가 가까운 차례로 세워 앞의
              PICK_CLOSEST + 2 명 가운데 셋 (rng). 서로 막은 사이는 한 판에 안 모은다 (못 모으면 띠 안의 가까운 열둘에서).
      · 짝    셋 가운데 두 편의 RP 합이 가장 가까워지는 사람 (같으면 전력 합이 가까운 쪽, 그래도 같으면 rng).
    """
    rng = rng or random
    got = _candidates(uid)
    if got is None:
        return None
    pool, points, teams, cost, near_key = got
    my_rp = points.get(uid, 0)
    need = PEOPLE - 1
    if len(pool) < need:
        return None
    for band in RP_BANDS:
        near = [c for c in pool if band is None or abs(points.get(c[1], 0) - my_rp) <= band]
        if len(near) < need:
            continue
        near.sort(key=lambda c: (cost(c), near_key(c)))
        third = cost(near[need - 1])
        close = sorted((c for c in near if cost(c) <= third + pvp.RP_TIE), key=near_key)
        top = [u for _g, u in close[:PICK_CLOSEST + 2]]
        combos = list(itertools.combinations(top, need))
        rng.shuffle(combos)
        cost_of = dict((c[1], cost(c)) for c in near)
        spare = sorted(itertools.combinations([u for _g, u in near[:12]], need),
                       key=lambda x: sum(cost_of[u] for u in x))
        blocks = _block_pairs(set(top) | set(u for _g, u in near[:12]))
        for three in combos + spare:
            if not any(frozenset(pair) in blocks for pair in itertools.combinations(three, 2)):
                return _split(uid, list(three), points, teams, rng)
    return None


def _split(uid, three, points, teams, rng):
    """셋 가운데 짝을 정한다 - 두 편의 RP 합이 가장 가깝게 (같으면 전력 합이 가깝게, 그래도 같으면 rng). (짝, 상대, 상대)."""
    power = dict((u, pvp.team_power(teams.get(u) or [])) for u in [uid] + three)
    ways = []
    for p in three:
        foes = [u for u in three if u != p]
        gap = abs(points.get(uid, 0) + points.get(p, 0) - sum(points.get(u, 0) for u in foes))
        pgap = abs(power[uid] + power[p] - sum(power[u] for u in foes))
        ways.append(((gap, round(pgap, 6)), p, foes))
    low = min(w[0] for w in ways)
    _k, p, foes = rng.choice([w for w in ways if w[0] == low])
    return p, foes[0], foes[1]


# ---------------------------------------------------------------- 한 판
def run_match(a_uid, partner_uid, b_uid, b2_uid, seed=None, practice=None):
    """네 사람을 2:2 로 붙이고 결과를 남긴다 - a 와 짝이 한 편, b 와 b2 가 한 편. 부르는 순간 판이 끝난다
    (pvp.run_match 와 같은 꼴 + partner · b2). 점수 · 판수 · 상금은 **건 사람(a)만** 움직인다."""
    uids = (a_uid, partner_uid, b_uid, b2_uid)
    if len(set(uids)) != PEOPLE:
        raise ValueError("네 사람이 모두 달라야 합니다.")
    if practice is None:
        practice = is_practice(a_uid)
    practice = bool(practice)
    dex = deps.dex()
    mons = [pvp.strip_held(pvp.capped(team(u)))[0] for u in uids]
    if any(not m for m in mons):
        raise ValueError("네 사람 모두 포켓몬이 있어야 합니다.")
    seed = random.randrange(1 << 30) if seed is None else int(seed)
    from . import gimmick, mega
    from common import double_ai as DA         # (판을 걸 때만 부른다 - 서버가 뜰 때 더블 AI 를 안 읽는다)
    names = [pvp._name(u) for u in uids]

    def each(fn):                               # 사람마다 가졌나 - {"me": [건 사람, 짝], "foe": [상대, 상대]}
        got = [bool(fn(u)) for u in uids]
        return {"me": got[:2], "foe": got[2:]}
    out = DA.simulate(dex, [mons[0], mons[1]], [mons[2], mons[3]], seed=seed,
                      names=((names[0], names[1]), (names[2], names[3])),
                      keystone=each(mega.has_keystone), zring=each(gimmick.has_zring), tera_orb=each(gimmick.has_orb),
                      max_turns=MAX_TURNS)
    res_a = {"me": "win", "foe": "lose", "draw": "draw"}[out["winner"]]
    res_b = {"win": "lose", "lose": "win", "draw": "draw"}[res_a]
    winner_id = a_uid if res_a == "win" else (b_uid if res_a == "lose" else None)     # 이긴 편의 첫 사람
    rows = [stat_row(u) for u in uids]
    money_a = pvp._rating_row(a_uid)
    pay_a, day, used_a = pvp._reward_for(a_uid, money_a, "random", res_a, practice)
    foes_of_a, foes_of_b = "%s · %s" % (names[2], names[3]), "%s · %s" % (names[0], names[1])

    mid = db.run(
        "INSERT INTO pvp_match (kind, a_id, b_id, a_name, b_name, a2_id, a2_name, b2_id, b2_name, a2_seen, b2_seen,"
        " winner, turns, seed, engine, log, a_reward, b_reward, created_at, practice)"
        " VALUES (?,?,?,?,?,?,?,?,?,0,0,?,?,?,?,?,?,?,?,?)",
        (KIND, a_uid, b_uid, names[0], names[2], partner_uid, names[1], b2_uid, names[3], winner_id, out["turns"],
         seed, pvp.VERSION, pvp.pack(out["events"]), pay_a, 0, _iso(), 1 if practice else 0)).lastrowid
    left = out.get("left") or {}
    lm, lf = left.get("me", 0), left.get("foe", 0)
    ratio_a = pvp.power_ratio(mons[0] + mons[1], mons[2] + mons[3])
    # 기대치는 편의 평균 숨은 점수끼리 (건 사람 + 짝 대 상대 둘) - 점수가 움직이는 사람은 건 사람뿐이다
    avg_a = (rows[0]["rating"] + rows[1]["rating"]) / 2.0
    avg_b = (rows[2]["rating"] + rows[3]["rating"]) / 2.0
    lead = [m[0]["species"] for m in mons]
    t = out["turns"]
    fin_a = _settle(a_uid, rows[0], b_uid, foes_of_a, res_a, pay_a, day, used_a, t, lm, lf, lead[0], lead[2],
                    mid, avg_b, True, ratio_a, practice, my_rating=avg_a, partner=(partner_uid, names[1]),
                    foe2_id=b2_uid)
    fin_p = _settle(partner_uid, rows[1], b_uid, foes_of_a, res_a, 0, day, 0, t, lm, lf, lead[1], lead[2],
                    mid, avg_b, False, ratio_a, practice, partner=(a_uid, names[0]), foe2_id=b2_uid)
    fin_b = _settle(b_uid, rows[2], a_uid, foes_of_b, res_b, 0, day, 0, t, lf, lm, lead[2], lead[0],
                    mid, avg_a, False, 1.0 / ratio_a, practice, partner=(b2_uid, names[3]), foe2_id=partner_uid)
    fin_b2 = _settle(b2_uid, rows[3], a_uid, foes_of_b, res_b, 0, day, 0, t, lf, lm, lead[3], lead[0],
                     mid, avg_a, False, 1.0 / ratio_a, practice, partner=(b_uid, names[2]), foe2_id=partner_uid)
    for fin, name in zip((fin_a, fin_p, fin_b, fin_b2), names):
        fin["name"] = name
    return {"matchId": mid, "winner": winner_id, "turns": t, "kind": KIND, "seed": seed,
            "practice": practice, "a": fin_a, "b": fin_b, "partner": fin_p, "b2": fin_b2}


def run_solo(a_uid, b_uid, seed=None, practice=None):
    """시즌 8: 두 사람을 2:2 로 붙이고 결과를 남긴다 - 편마다 자기 2:2 팀 6마리 (앞 둘이 먼저). 부르는 순간 판이 끝난다
    (pvp.run_match 와 같은 꼴). 점수 · 판수 · 상금은 **건 사람(a)만**, 상대는 전적(started 0)에만 남는다.
    pvp_match 의 a2 · b2 는 비어 다시 보기는 pvp.match_view 의 한 사람 길이다."""
    if a_uid == b_uid:
        raise ValueError("두 사람이 달라야 합니다.")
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
    lm, lf = left.get("me", 0), left.get("foe", 0)
    ratio_a = pvp.power_ratio(a_mons, b_mons)
    t = out["turns"]
    fin_a = _settle(a_uid, row_a, b_uid, b_name, res_a, pay_a, day, used_a, t, lm, lf, a_mons[0]["species"],
                    b_mons[0]["species"], mid, row_b["rating"], True, ratio_a, practice)
    fin_b = _settle(b_uid, row_b, a_uid, a_name, res_b, 0, day, 0, t, lf, lm, b_mons[0]["species"],
                    a_mons[0]["species"], mid, row_a["rating"], False, 1.0 / ratio_a, practice)
    fin_a["name"], fin_b["name"] = a_name, b_name
    return {"matchId": mid, "winner": winner_id, "turns": t, "kind": KIND, "seed": seed,
            "practice": practice, "a": fin_a, "b": fin_b}


def _settle(uid, row, foe_id, foe_name, result, pay, day, used, turns, my_left, foe_left, lead, foe_lead,
            mid, foe_rating, started, power_ratio, practice, my_rating=None, partner=None, foe2_id=None):
    """한 사람 몫의 뒤처리 (pvp._settle 의 2:2 판). 걸려온 쪽 · 불려 온 짝은 전적에만 남고, 연습판은 상금만.
    my_rating · foe_rating 은 기대치에 넣는 숨은 점수 (두 사람씩이면 편의 평균). partner = (짝 id, 짝 이름)."""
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
        mine = row["rating"] if my_rating is None else my_rating
        exp = season.expected(mine, foe_rating, power_ratio)
        delta = int(round(pvp.K * (pvp._score(result) - exp)))
        rating = max(0, row["rating"] + delta)
        first_win = result == "win" and row["win_day"] != today
        rp, rp_delta, notes = season.rp_change(result, mine, foe_rating, row["streak"], first_win,
                                               rp, peak, power_ratio)
        peak = max(peak, rp)
    pid, pname = partner or (None, None)
    db.run("INSERT INTO battle_record (user_id, foe_id, foe_name, kind, result, rating, delta, reward, turns,"
           " my_left, foe_left, lead, foe_lead, match_id, started, ended_at, rp, rp_delta, practice,"
           " partner_id, partner_name, foe2_id)"
           " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
           (uid, foe_id, foe_name, KIND, result, rating, delta, pay, turns, my_left, foe_left, lead, foe_lead,
            mid, 1 if started else 0, _iso(), rp, rp_delta, 1 if practice else 0, pid, pname, foe2_id))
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
           "teamRegistered": bool(team_ids(uid)), "teamSize": len(mons), "teamMax": team_size(),
           "restrictedMax": pvp.RESTRICTED_MAX, "restrictedDropped": 0,
           "sameSpeciesMax": pvp.SAME_SPECIES_MAX, "sameDropped": 0, "levelCap": season.LEVEL_CAP,
           "rankReady": ready(mons)[0], "rankReadyCount": ready(mons)[1],
           "rankMin": {"count": team_size(), "level": season.RANK_MIN_LEVEL}, "fmt": KIND}
    out.update(shape(uid))
    out.update(season.tier_public(season.tier_of(rp)))
    return out


def shape(uid=None):
    """2:2 판의 꼴 - 앱이 글(랭크 창 · 팀 창)을 고른다. 시즌 7 서버(이 칸이 없다)는 네 사람 · 4마리로 본다.
    solo: 한 사람 대 한 사람 (시즌 8 ~) · lead: 먼저 나가는 마릿수 · staleTeam: 못 쓰는 옛 팀의 마릿수 (시즌 7 의 4마리 팀)."""
    out = {"solo": solo(), "lead": lead_size()}
    if uid is not None:
        n = stale_size(uid)
        if n:
            out["staleTeam"] = n
    return out


def _plate(pid):
    """다시 보기 이름표의 꾸미기 - 칭호 · 명패 · **2:2 티어** · 길드 (지금 값 - pvp.match_view 와 같은 열쇠).
    판에 불려 온 사람이 그사이 탈퇴했을 수 있어 장부 줄을 새로 만들지 않고 읽기만 한다."""
    d = dict(season.deco(pid) or {})
    r = db.q1("SELECT rp FROM rank2_stat WHERE user_id=?", (pid,))
    d.update(season.tier_public(season.tier_of((r["rp"] if r else 0) or 0)))
    out = dict((k, d[k]) for k in ("title", "frame", "frameColor", "tier", "tierKr") if d.get(k))
    try:
        from . import guild
        g = guild.name_for(pid)
        if g:
            out["guild"] = g
    except Exception:                                       # noqa: BLE001 - 길드 쪽 일로 다시 보기가 막히면 안 된다
        pass
    return out


def match_view(uid, m):
    """두 사람씩 붙은 2:2 판의 다시 보기 (pvp.match_view 가 넘긴다 - m 은 pvp_match 의 줄). **넷 다** 볼 수 있다.

    시점은 보는 사람의 편이고 (b 편이면 뒤집는다), 짝의 포켓몬도 상대 것처럼 도구 · 특성을 뺀다 (view_log 의 mine).
    trainers = {"me": [{name, slots, you(보는 사람만), 꾸미기 · 2:2 티어 · 길드}, 짝], "foe": [상대, 상대]} - 이름표에 쓴다.
    me = 보는 사람 이름, foe = 상대 둘을 이은 이름 (+ 첫 상대의 꾸미기 - 예전 꼴), partner = 짝 이름.
    점수 · 상금은 보는 사람 것 (불려 온 사람은 0)."""
    people = [(m["a_id"], m["a_name"], "a", 0), (m["a2_id"], m["a2_name"], "a", 1),
              (m["b_id"], m["b_name"], "b", 0), (m["b2_id"], m["b2_name"], "b", 1)]
    me = next((p for p in people if p[0] == uid), None)
    if me is None:
        return None
    from common import double_battle as DBL
    side, tr = me[2], me[3]
    raw = pvp.unpack(m["log"])
    head = raw[0] if raw and raw[0].get("t") == "teams" else {}
    trs = head.get("trainers") or {}

    def slots(s, t):
        rows = trs.get("me" if s == "a" else "foe") or []
        return list(((rows[t] if t < len(rows) else None) or {}).get("slots") or [])

    events = DBL.view_log(raw, side, mine=slots(side, tr))
    ids = [p[0] for p in people if p[2] == side]
    result = "draw" if m["winner"] is None else ("win" if m["winner"] in ids else "lose")

    def plate(p):
        e = {"name": p[1], "slots": slots(p[2], p[3])}
        if p[0] == uid:
            e["you"] = True
        e.update(_plate(p[0]))
        return e
    mine_side = [plate(p) for p in people if p[2] == side]
    foe_side = [plate(p) for p in people if p[2] != side]
    foe = {"name": " · ".join(p["name"] for p in foe_side)}
    foe.update(dict((k, v) for k, v in foe_side[0].items() if k not in ("name", "slots", "you")))
    partner = next(p for p in people if p[2] == side and p[0] != uid)
    rec = db.q1("SELECT rp_delta, rp, practice, started FROM battle_record WHERE match_id=? AND user_id=?",
                (m["id"], uid))
    return {
        "id": m["id"], "kind": m["kind"], "result": result, "turns": m["turns"], "events": events,
        "me": {"name": me[1]}, "foe": foe, "partner": {"name": partner[1]},
        "trainers": {"me": mine_side, "foe": foe_side},
        "reward": m["a_reward"] if uid == m["a_id"] else (m["b_reward"] if uid == m["b_id"] else 0),
        "levelCap": season.LEVEL_CAP,
        "rpDelta": rec["rp_delta"] if rec else 0,
        "rp": rec["rp"] if rec else None,
        "practice": bool(rec["practice"]) if rec else False,
        # 내가 걸었나 - 짝 · 상대 둘은 불려 간 판이라 거짓 (화면이 '불려 간 판 · RP 변화 없음' 을 적는다)
        "started": bool(rec["started"]) if rec else uid == m["a_id"],
    }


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
