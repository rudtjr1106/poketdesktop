# -*- coding: utf-8 -*-
"""시간의 균열 API (시즌 8). 본체는 rift.py.

    GET  /api/rift                 켜짐 · 전설 6 · 오늘의 기운 · 집결 창 · 내 팀 · 내 대기/방 · 첫 클리어 표
    PUT  /api/rift/team            레이드 팀 {ids: [1~3]} (빈 목록이면 바탕화면 파티 앞 3마리로)
    POST /api/rift/queue           대기열 {legend, star}
    POST /api/rift/queue/leave     대기열에서 나온다
    POST /api/rift/code            코드 방 만들기 {legend, star}
    POST /api/rift/code/join       코드 방 들어가기 {code}
    POST /api/rift/code/start      방장이 시작
    GET  /api/rift/room            지금 방 (view + 방 정보) - 소켓이 없을 때. ?since=seq 면 그 뒤의 일도
    POST /api/rift/act             행동 {kind, move, slot, mega, z, tera} (준비가 아니면 409)
    POST /api/rift/leave           판 · 대기실 · 대기열에서 나간다
    POST /api/rift/seen            끝난 판의 결과를 봤다
    POST /api/rift/claim           깬 ★ 로 잡기 권리 {legend, star}
    POST /api/rift/throw           볼 던지기 {legend, ball} -> {caught, mon?, shakes, ...}
    GET  /api/rift/hall            첫 클리어 기록

시즌 8 전에는 모두 404 ('시간의 균열은 시즌 8 부터 열립니다.'). GET /api/rift 는 날짜 창 밖이어도 200 (on: false, message).
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import deps, rift

router = APIRouter()


class TeamIn(BaseModel):
    ids: List[int] = []


class PickIn(BaseModel):
    legend: int
    star: int = 1


class CodeIn(BaseModel):
    code: str = ""


class ActIn(BaseModel):
    kind: str = "move"           # move / switch
    move: str = ""
    slot: int = -1
    mega: bool = False
    z: bool = False
    tera: bool = False


class ThrowIn(BaseModel):
    legend: int
    ball: str = "POKEBALL"
    hour: Optional[int] = None   # 앱의 시각 (문스톤 · 다크볼처럼 시각을 보는 볼)


def _uid(ctx):
    return ctx["user"]["id"]


def _name(ctx):
    return ctx["user"].get("username") or "?"


def _season():
    if not rift.season_open():
        raise HTTPException(404, rift.season_text())


@router.get("/api/rift")
def overview(ctx=Depends(deps.current)):
    _season()
    return rift.overview(_uid(ctx))


@router.put("/api/rift/team")
def put_team(body: TeamIn, ctx=Depends(deps.current)):
    _season()
    try:
        return rift.set_team(_uid(ctx), body.ids)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/api/rift/queue")
def queue(body: PickIn, ctx=Depends(deps.current)):
    _season()
    return rift.queue_join(_uid(ctx), _name(ctx), body.legend, body.star)


@router.post("/api/rift/queue/leave")
def queue_leave(ctx=Depends(deps.current)):
    _season()
    return rift.queue_leave(_uid(ctx))


@router.post("/api/rift/code")
def code_create(body: PickIn, ctx=Depends(deps.current)):
    _season()
    return rift.code_create(_uid(ctx), _name(ctx), body.legend, body.star)


@router.post("/api/rift/code/join")
def code_join(body: CodeIn, ctx=Depends(deps.current)):
    _season()
    return rift.code_join(_uid(ctx), _name(ctx), body.code)


@router.post("/api/rift/code/start")
def code_start(ctx=Depends(deps.current)):
    _season()
    return rift.code_start(_uid(ctx))


@router.get("/api/rift/room")
def room(since: Optional[int] = None, ctx=Depends(deps.current)):
    _season()
    return rift.room_state(_uid(ctx), since)


@router.post("/api/rift/act")
def act(body: ActIn, ctx=Depends(deps.current)):
    _season()
    kind = (body.kind or "").lower()
    if kind == "move":
        if not body.move:
            raise HTTPException(400, "기술을 골라 주세요.")
        choice = {"kind": "move", "move": body.move, "mega": bool(body.mega), "z": bool(body.z),
                  "tera": bool(body.tera)}
    elif kind == "switch":
        choice = {"kind": "switch", "slot": int(body.slot)}
    else:
        raise HTTPException(400, "무엇을 할지 알 수 없습니다.")
    return rift.act(_uid(ctx), choice)


@router.post("/api/rift/leave")
def leave(ctx=Depends(deps.current)):
    _season()
    return rift.leave(_uid(ctx))


@router.post("/api/rift/seen")
def seen(ctx=Depends(deps.current)):
    _season()
    rift.seen_result(_uid(ctx))
    return {"ok": True}


@router.post("/api/rift/claim")
def claim(body: PickIn, ctx=Depends(deps.current)):
    _season()
    return rift.claim(_uid(ctx), body.legend, body.star)


@router.post("/api/rift/throw")
def throw(body: ThrowIn, ctx=Depends(deps.current)):
    _season()
    return rift.throw(_uid(ctx), body.legend, body.ball, hour=body.hour)


@router.get("/api/rift/hall")
def hall(ctx=Depends(deps.current)):
    _season()
    return {"hall": rift.hall()}
