# -*- coding: utf-8 -*-
"""2:2 랭크 길 (시즌 7, pvp2.py). **응답 꼴은 1:1 길과 같다** - 앱이 같은 그리기를 쓴다.

    GET  /api/pvp2/team            2:2 팀 (GET /api/pvp/team 꼴 + size 4 · 시즌 8 은 6, solo · lead · staleTeam - pvp2.shape)
    PUT  /api/pvp2/team {ids}      2:2 팀 정하기 (꼭 size 마리, 빈 목록이면 등록을 풀고 랭크 팀의 앞 마리들로)
    POST /api/pvp2/random          2:2 랜덤 배틀 (POST /api/pvp/random 꼴 + partner · b2) - 네 사람 (나 + 짝 대 상대 둘).
                                   함께 붙을 사람이 셋이 안 되면 409 (pvp2.SHORT_TEXT).
                                   시즌 8 (pvp2.solo) 부터는 두 사람 - 1:1 꼴 그대로 (partner · b2 없음), 상대가 없으면 409
    GET  /api/pvp2/ranking         2:2 순위표 (GET /api/pvp/ranking 꼴)
    GET  /api/pvp2/records         2:2 전적 (GET /api/pvp/records 꼴)

다시 보기 · 봤다는 1:1 과 같은 길이다 (GET /api/pvp/match/{id} - kind 가 'double').
시즌 7 전(config.DOUBLE_RANK_FROM)에는 전부 404 "2:2 랭크는 시즌 7 부터 열립니다." - 앱은 그 글로 2:2 칸을 잠근다.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import deps, pvp, pvp2, pvp_routes, season

router = APIRouter()


def _open():
    if not pvp2.is_open():
        raise HTTPException(404, pvp2.closed_text())


class TeamIn(BaseModel):
    ids: List[int] = []


def _team_view(uid):
    out = pvp_routes.team_view(uid, pvp2.team_source(uid), bool(pvp2.team_ids(uid)), pvp2.LABEL)
    mons = pvp2.team(uid)
    ok, n = pvp2.ready(mons)
    size = pvp2.team_size()
    out.update({"size": size, "maxParty": size,
                "rankMin": {"count": size, "level": season.RANK_MIN_LEVEL},
                "rankReady": ok, "rankReadyCount": n})
    out.update(pvp2.shape(uid))
    if "heldShort" in out:
        out["heldShort"] = pvp.held_why(mons, pvp2.LABEL) if pvp.same_held(mons) else None
    return out


@router.get("/api/pvp2/team")
def get_team(ctx=Depends(deps.current)):
    _open()
    return _team_view(ctx["user"]["id"])


@router.put("/api/pvp2/team")
def put_team(body: TeamIn, ctx=Depends(deps.current)):
    _open()
    uid = ctx["user"]["id"]
    try:
        pvp2.set_team(uid, body.ids or [])
    except ValueError as e:
        raise HTTPException(400, str(e) or "잘못된 팀입니다.")
    return _team_view(uid)


class RandomIn(BaseModel):
    practice: int = 0


@router.post("/api/pvp2/random")
def random_battle(body: Optional[RandomIn] = None, ctx=Depends(deps.current)):
    """2:2 랜덤 배틀. 1:1 과 같은 '계산 중' 막이를 같이 쓴다 (한 사람이 1:1 · 2:2 를 동시에 못 건다)."""
    _open()
    uid = ctx["user"]["id"]
    with pvp_routes._busy_lock:
        if uid in pvp_routes._busy:
            raise HTTPException(409, "앞서 건 랜덤 배틀을 아직 계산하고 있습니다. 끝나면 다시 해주세요.")
        pvp_routes._busy.add(uid)
    try:
        practice_ok = bool(body and body.practice)
        why = pvp2.can_start(uid, practice_ok)
        if why:
            raise HTTPException(409, why)
        if pvp2.solo():
            # 시즌 8: 한 사람 대 한 사람 - 1:1 랭크와 같은 막으로 상대 하나 (없으면 409)
            foe = pvp2.find_opponent(uid)
            if foe is None:
                raise HTTPException(409, pvp2.solo_short_text())
            out = pvp2.run_solo(uid, foe)
        else:
            # 두 사람씩 (시즌 7, 12/1): RP 가 가까운 세 사람을 모아 짝 하나 · 상대 둘로 나눈다 - 셋이 안 되면 409
            group = pvp2.find_group(uid)
            if group is None:
                raise HTTPException(409, pvp2.SHORT_TEXT)
            out = pvp2.run_match(uid, *group)
        pvp2.note_fight(uid)
        pvp.mark_seen(uid, out["matchId"])
        return out
    finally:
        with pvp_routes._busy_lock:
            pvp_routes._busy.discard(uid)


@router.get("/api/pvp2/ranking")
def ranking(limit: int = 50, ctx=Depends(deps.current)):
    _open()
    uid = ctx["user"]["id"]
    me = pvp2.summary(uid)
    d = season.deco(uid)
    me.update({"title": d.get("title"), "frame": d.get("frame"), "frameColor": d.get("frameColor"),
               "fight": pvp2.fight_status(uid)})
    from . import guild
    me["flag"] = guild.name_flag(uid)
    return {"ranking": pvp2.ranking(max(1, min(100, limit)), uid), "me": me, "season": season.SEASON,
            "placement": pvp2.PLACEMENT, "fmt": pvp2.KIND,
            "rules": dict(season.rules_public(), restrictedMax=pvp.RESTRICTED_MAX,
                          sameSpeciesMax=pvp.SAME_SPECIES_MAX, teamSize=pvp2.team_size(),
                          # 2:2 는 4마리 · 시즌 8 은 6마리 (rules_public 의 rankMin 은 1:1 의 것이다 - 화면이 그대로 적는다)
                          rankMin={"count": pvp2.team_size(), "level": season.RANK_MIN_LEVEL},
                          practice={"after": pvp2.DAILY_BATTLES, "win": pvp.PRACTICE_REWARD["win"],
                                    "cap": pvp.DAILY_CAP},
                          rewards=season.double_rewards_public(),
                          **dict(pvp2.shape(), **({"sameHeldMax": pvp.SAME_HELD_MAX} if pvp.held_rule_on() else {}))),
            # 지난 시즌 2:2 명예의 전당 (season_result2 - 시즌 7 이 처음이다. 그 전 시즌은 빈 줄)
            "hall": {"season": season.SEASON - 1, "rows": season.hall2(season.SEASON - 1)}}


@router.get("/api/pvp2/records")
def records(limit: int = 30, ctx=Depends(deps.current)):
    _open()
    uid = ctx["user"]["id"]
    return {"summary": pvp2.summary(uid), "records": pvp.records(uid, max(1, min(100, limit)), fmt="double")}
