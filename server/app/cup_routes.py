# -*- coding: utf-8 -*-
"""랜덤 배틀컵 API (시즌 9). 본체는 cup.py.

    GET  /api/cup            탭이 그릴 것 전부 (도전 · 보상 · 확률 · 대기 · 찾은 상대)
    POST /api/cup/draw       여섯 마리를 뽑는다 (하루 한 번)
    POST /api/cup/open       {n} 장까지 열어 봤다
    POST /api/cup/order      {order: [0~5 여섯 개]} 나가는 순서
    POST /api/cup/seek       {on} 상대 찾기를 켠다 / 끈다
    POST /api/cup/answer     {accept} 찾은 상대를 받는다 / 안 받는다
    POST /api/cup/giveup     도전을 포기한다
    POST /api/cup/claim      {idx} 10승 - 뽑은 여섯 마리 중 하나를 데려간다

어느 것이든 답은 GET 과 같은 꼴이다 (claim 은 mon 이 더 붙는다). 못 하면 409(까닭), 없는 것이면 404.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import cup, db, deps

router = APIRouter()


class OpenIn(BaseModel):
    n: int = 0


class OrderIn(BaseModel):
    order: List[int] = []


class SeekIn(BaseModel):
    on: bool = True


class AnswerIn(BaseModel):
    accept: bool = True


class ClaimIn(BaseModel):
    idx: int = -1


def _do(ctx, fn, *args):
    uid = ctx["user"]["id"]
    try:
        fn(uid, *args)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(409, str(e))
    return cup.state(uid)


@router.get("/api/cup")
def get_state(ctx=Depends(deps.current)):
    return cup.state(ctx["user"]["id"])


@router.post("/api/cup/draw")
def draw(ctx=Depends(deps.current)):
    return _do(ctx, cup.draw)


@router.post("/api/cup/open")
def open_card(body: OpenIn, ctx=Depends(deps.current)):
    return _do(ctx, cup.open_card, body.n)


@router.post("/api/cup/order")
def order(body: OrderIn, ctx=Depends(deps.current)):
    return _do(ctx, cup.reorder, body.order)


@router.post("/api/cup/seek")
def seek(body: SeekIn, ctx=Depends(deps.current)):
    return _do(ctx, cup.seek, bool(body.on))


@router.post("/api/cup/answer")
def answer(body: AnswerIn, ctx=Depends(deps.current)):
    return _do(ctx, cup.answer, bool(body.accept))


@router.post("/api/cup/giveup")
def giveup(ctx=Depends(deps.current)):
    return _do(ctx, cup.give_up)


@router.post("/api/cup/claim")
def claim(body: ClaimIn, ctx=Depends(deps.current)):
    uid, got = ctx["user"]["id"], []
    out = _do(ctx, lambda u: got.append(cup.claim(u, body.idx)))
    row = db.q1("SELECT * FROM pokemon WHERE id=? AND user_id=?", (got[0], uid))
    out["mon"] = deps.decorate(db.row_to_mon(row))
    return out
