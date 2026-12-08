# -*- coding: utf-8 -*-
"""에메랄드 테마 - 가방 탭 (도구 · 기술머신 · 지닌 포켓몬).

DP 가방 탭 그대로이고, 칸만 에메랄드 것(시안 A 의 가방 - bag.GBABag)으로 바꿔 끼운다.
"""
from ..dp import bag_tabs as DPBT
from .bag import BagWindow
from .bag_held import HeldWindow
from .tms import TmWindow


class BagTabs(DPBT.BagTabs):
    CLASSES = {"items": BagWindow, "tms": TmWindow, "holding": HeldWindow}
