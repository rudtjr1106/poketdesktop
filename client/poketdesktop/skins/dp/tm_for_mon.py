# -*- coding: utf-8 -*-
"""DP 테마의 포켓몬별 기술머신 창 (게시판 #1182) - 잊을 기술 단계의 판이 배우기 · 떠올리기 창과 같은 DP 기술 판
(skins/dp/learn.py 의 MoveRows). DP 를 이어 쓰는 테마(BW · 금은 · Pt · 에메랄드 · 소드실드)도 이것을 쓴다.

기술머신 줄 · 고르기 · 결정은 기본 창(ui_tm_for_mon.TmForMonAsk) 그대로다 - 줄 빛깔은 테마의 위젯 빛깔(widgets.py)이 옮긴다.
"""
from ... import ui_tm_for_mon as TFM
from .learn import MoveRows


class TmForMonAsk(MoveRows, TFM.TmForMonAsk):
    pass
