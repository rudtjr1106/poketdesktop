# -*- coding: utf-8 -*-
"""금·은 테마 - 가방 탭 (도구 · 기술머신 · 지닌 포켓몬). DP 가방 탭 그대로, 칸만 금·은 것으로."""
from ..dp import bag_tabs as DPBT
from .bag import BagWindow
from .bag_held import HeldWindow
from .tms import TmWindow


class BagTabs(DPBT.BagTabs):
    CLASSES = {"items": BagWindow, "tms": TmWindow, "holding": HeldWindow}
