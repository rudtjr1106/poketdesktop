# -*- coding: utf-8 -*-
"""도구 목록(items.json)을 만든다.

이름과 가격은 **PokeAPI 공식 CSV** 에서 그대로 가져온다. 손으로 옮겨
적으면 반드시 틀린다 — 실제로 사전 조사에서 달콤한사과/새콤한사과가
뒤바뀌고, 향기주머니와 휘핑팝의 진화 대상이 서로 틀렸다. 그래서 여기서는
'어떤 도구를 넣을지' 만 사람이 정하고, 이름·가격은 CSV 가 정하게 한다.

진화의 돌 목록도 손으로 적지 않는다. pokedex.json 의 진화 자료를 읽어서
**실제로 쓰이는 도구만** 넣는다. 그러면 상점에 팔지만 아무 데도 안 쓰이는
돌이 생기지 않는다.

    python tools/build_items.py --out server/data/items.json

**메가스톤(시즌 3)은 여기서 안 만든다.** tools/add_megas.py 가 items.json 에
따로 끼운다. 이걸 다시 돌렸으면 그것도 다시 돌려야 메가스톤이 안 사라진다.
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import urllib.request

CSV_BASE = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cache")
NEEDED = ["items.csv", "item_names.csv", "item_categories.csv",
          # 지닌 도구 고르기 + 설명 문구 (본가 도구 설명 그대로)
          "item_flags.csv", "item_flag_map.csv", "item_flavor_text.csv"]
KO = 3
EN = 9

# ---------------------------------------------------------------- 등급
# 드랍은 등급을 먼저 뽑고, 그 안에서 도구를 고른다.
# 흔한 것이 자주 나와야 "잡을 때마다 뭔가 나온다" 는 느낌이 끊기지 않고,
# 좋은 것이 드물어야 값어치가 생긴다.
RARITY = ["common", "uncommon", "rare", "epic", "legendary"]
RARITY_KR = {"common": "흔함", "uncommon": "보통", "rare": "희귀",
             "epic": "매우 희귀", "legendary": "전설"}

# 등급별로 균등하게 뽑으면 안 된다. 진화의 돌만 41종이라, 등급 안에서
# 균등 추첨하면 특정 돌 하나가 병뚜껑보다 귀해진다. 그래서 도구마다
# 가중치를 주고 전체에서 한 번에 뽑는다.
WEIGHT = {"common": 100, "uncommon": 45, "rare": 14,
          "epic": 5, "legendary": 1.2}

# 그래도 따로 맞춰야 하는 것들.
# 병뚜껑은 한 마리를 완성하려면 여러 개가 필요해서 조금 넉넉히 준다.
# 마스터볼은 한 개만 있어도 판이 바뀌므로 아주 인색하게 준다.
WEIGHT_OVERRIDE = {
    "bottle-cap": 34,        # 은색: 6개 모으면 6V
    "gold-bottle-cap": 9,    # 금색: 한 방에 6V
    "rare-candy": 20,
    "master-ball": 2,
    "sacred-ash": 4,
    "big-nugget": 8,
    "comet-shard": 6,
    # 족자 둘은 희귀(14)를 반씩 나눈다 - 물의 족자를 더해도(2.1.0) 치고마 진화 도구가 떨어지는 몫은 그대로다.
    "scroll-of-darkness": 7, "scroll-of-waters": 7,
}

# 파는 값은 사는 값의 절반. 본가 프렌들리샵과 같다.
SELL_RATE = 0.5

# 비매품(cost 0)이라 값을 우리가 정해야 하는 것들
PRICE_OVERRIDE = {
    # 프리미어볼은 본가에서 덤으로 주는 물건이라 정가가 20 원이다. 그런데
    # 성능이 몬스터볼과 **완전히 같아서**(mult 1.0), 그대로 두면 200 원짜리
    # 몬스터볼을 살 이유가 없어진다. 같은 성능이면 같은 값이어야 한다.
    "premier-ball": 200,
    "level-ball": 1000, "moon-ball": 1000, "fast-ball": 1000,
    "heavy-ball": 1000, "love-ball": 1000, "friend-ball": 1000,
    "dream-ball": 1500, "master-ball": 0,          # 마스터볼은 상점 판매 금지
    "black-augurite": 3000, "peat-block": 3000, "metal-alloy": 3000,
    "scroll-of-darkness": 5000, "scroll-of-waters": 5000,
    "linking-cord": 8000,
    # 노력치 깃털(+1). 본가 정가 300 원이면 노력치 1 에 300 원이라 영양제
    # (+10 에 10,000 원, 1 에 1,000 원)보다 세 배 싸서 영양제를 살 이유가
    # 없었다. 영양제와 같은 1 에 1,000 원으로 맞춘다 (시즌 3, 사용자 결정).
    "health-wing": 1000, "muscle-wing": 1000, "resist-wing": 1000,
    "genius-wing": 1000, "clever-wing": 1000, "swift-wing": 1000,
}

# 상점에서 팔지 않는 것 (드랍으로만 얻는다)
NO_BUY = {"master-ball", "gold-bottle-cap"}

# 본가에 없는, 우리가 만든 도구. PokeAPI 에서 안 오므로 여기 적는다.
#
# **rarity 를 주지 않는다.** 드랍표는 rarity 가 있는 것만 담으므로,
# 없으면 자연히 안 떨어진다. 운영자가 선물로만 주는 물건이다.
#
# cost 0 · buyable false 지만 그것만으로는 상점에서 안 숨겨진다 - 서버 목록
# (items.public_list)은 가방·박스도 쓰므로 거르지 않고 '안 판다' 줄로 그대로 나간다.
# 그래서 "custom": True 를 달아 보낸다. 앱 상점(ui_shop)이 이 표시로 목록에서
# 뺀다 (가방에는 그대로). 이벤트 전에 상점에서 들키면 재미가 없다.
EXTRA = [
    {
        "id": "FLOWERBALL", "ident": "flower-ball",
        "custom": True,
        "kr": "플라워볼", "en": "Flower Ball",
        "cat": "ball", "cost": 0, "sell": 0, "buyable": False,
        # **설명에 종 이름을 쓰지 않는다.** 가방에서 미리 읽힌다.
        "desc": "등에 꽃이 핀 포켓몬을 위해 만들어진 볼."
                " 그 포켓몬은 반드시 잡을 수 있다.",
        "effect": {"kind": "ball", "mult": 1.0, "cond": "event_target"},
    },
    # 랭크 시즌 보상 (1.4.0). 상점·드랍에 없다 - 순위로만 받는다.
    {
        "id": "SHINYCANDY", "ident": "shiny-candy",
        "custom": True,
        "kr": "이로치사탕", "en": "Shiny Candy",
        "cat": "misc", "cost": 0, "sell": 0, "buyable": False,
        "desc": "먹이면 몸 색이 바뀌어 이로치가 되는 신비한 사탕."
                " 겉모습만 바뀌고 능력은 그대로다.",
        "effect": {"kind": "shiny"},
    },
    # 레이드 보상 표 (1.6.6). 2026-09-26 디아루가 회차가 설계 문제로
    # 두 방 다 시간 초과로 졌다 - 보스를 1시간 전에만 알려 주는데
    # 기술머신은 드랍 전용이라 상성을 맞출 길이 없었다. 그날 싸운 사람에게
    # 준다. 상점·드랍에 없다.
    {
        "id": "RAIDTICKETDIALGA", "ident": "raid-ticket-dialga",
        "custom": True,
        "kr": "디아루가 알 뽑기권", "en": "Dialga Egg Ticket",
        "cat": "misc", "cost": 0, "sell": 0, "buyable": False,
        "desc": "레이드에서 아깝게 놓친 디아루가 알을 한 번 더 노려 보는 표."
                " 쓰면 70% 확률로 알을 받는다. 포켓몬을 고르지 않아도 된다.",
        "effect": {"kind": "ticket", "chance": 0.7,
                   "species": "DIALGA", "eggKind": "legendary"},
    },
    # 랭크 시즌 보상 (시즌 4 부터, 2026-10-18 사용자 결정 - season.S4_ITEMS). 상점·드랍에 없다.
    # 1등은 타입 확정 뽑기권, 2~5등(사천왕)은 랜덤 뽑기권. (1등의 관장 등록은 도구가 아니다 - 운영자가
    # 구글폼으로 따로 신청받는다, season.S4_PERKS)
    # **기술머신 뽑기권은 아직 없는 것에서만 뽑는다** (기술머신은 살 수도 팔 수도 없어서, 가진 것이
    # 나오면 표만 날아간 것과 같다). 다 모았으면 쓸 수 없고 표는 남는다.
    {
        "id": "RANKTICKETTM", "ident": "rank-ticket-tm",
        "custom": True,
        "kr": "랜덤 기술머신 뽑기권", "en": "TM Ticket",
        "cat": "misc", "cost": 0, "sell": 0, "buyable": False,
        "desc": "아직 없는 기술머신 가운데 하나가 무작위로 나오는 표."
                " 포켓몬을 고르지 않아도 된다.",
        "effect": {"kind": "tmticket"},
    },
    # 보상 (2026-10-29, 게시판 #370). 코스모움이 밤에도 솔가레오로만 진화하던 버그 - 밤에 진화시킨 사람에게
    # 선물함으로 준다. 상점·드랍에 없다. 쓰는 법은 진화의 돌과 같지만(앱이 대상을 밝게 칠한다) 도감의 진화표가
    # 아니라 effect 의 swap 으로 바꾼다 (item_routes._use_swap).
    {
        "id": "LUNALATICKET", "ident": "lunala-ticket",
        "custom": True,
        "kr": "루나아라 변경권", "en": "Lunala Ticket",
        "cat": "misc", "cost": 0, "sell": 0, "buyable": False,
        "desc": "솔가레오에게 쓰면 루나아라로 바뀌는 표. 레벨 · 개체값 · 성격 · 친밀도는 그대로이고,"
                " 메테오드라이브는 섀도레이로, 솔가레오Z는 루나아라Z로 바뀐다.",
        "evolves": ["솔가레오"],
        "effect": {"kind": "stone", "swap": "LUNALA", "from": ["SOLGALEO"],
                   "moves": {"SUNSTEELSTRIKE": "MOONGEISTBEAM"},
                   "held": {"SOLGANIUMZ": "LUNALIUMZ"}},
    },
    {
        "id": "RANKTICKETTMTYPE", "ident": "rank-ticket-tm-type",
        "custom": True,
        "kr": "타입 확정 기술머신 뽑기권", "en": "Typed TM Ticket",
        "cat": "misc", "cost": 0, "sell": 0, "buyable": False,
        "desc": "쓸 때 타입을 고르면, 그 타입 기술머신 가운데 아직 없는 것 하나가"
                " 무작위로 나오는 표. 포켓몬을 고르지 않아도 된다.",
        "effect": {"kind": "tmticket", "pickType": True},
    },
    # 타입 스프레이 (2.1.1)
    {"id": "TYPESPRAY", "ident": "type-spray", "kr": "타입 스프레이", "en": "Type Spray", "cat": "misc", "cost": 10000, "sell": 0, "desc": "쓸 때 타입을 고르면 1시간 동안 풀숲에서 그 타입의 포켓몬이 훨씬 자주 나타난다 (둘에 하나 넘게). 켜져 있을 때 또 쓰면 시간이 늘어난다 (3시간까지).", "effect": {"kind": "lure", "pickType": True, "minutes": 60}},
    # 버닝 부스터 (2.1.1 에 만들었다 뺐고 2.5.3 에 다시 - 2시간짜리, 상점 목록에도 안 보이고(custom) 선물로만. 11/23 서버 장애 보상)
    {"id": "BURNINGBOOST", "ident": "burning-boost", "custom": True, "kr": "버닝 부스터", "en": "Burning Boost", "cat": "misc", "cost": 0, "buyable": False, "sell": 0, "desc": "쓰면 2시간 동안 풀숲이 2~3분마다 돋는다 (보통은 5~7분). 켜져 있을 때 또 쓰면 시간이 늘어난다 (3시간까지). 선물로만 받는다.", "effect": {"kind": "burn", "minutes": 120}},
    # 닉네임 변경권 (2.1.1)
    {"id": "RENAMETICKET", "ident": "rename-ticket", "kr": "닉네임 변경권", "en": "Rename Ticket", "cat": "misc", "cost": 30000, "sell": 0, "desc": "닉네임을 한 번 바꾼다. 닉네임은 로그인 아이디이기도 해서, 바꾸면 다음 로그인부터 새 닉네임으로 들어온다 (비밀번호는 그대로).", "effect": {"kind": "rename"}},
    # 아르케의 여섯 봉인 (2.4.0) 열쇠 아이템. 장마다 선물로 받는다 (arche.give_gift). 상점 · 드랍 · 판매 없음.
    # **설명은 단서가 아니다** - 장이 열리면 서버가 비공개 자료의 설명으로 덮는다 (items.public_list -> arche.item_desc).
    # 가방에서 '쓰기' 를 누르면 꺼내 들기만 한다 (없어지지 않는다 - 의식 조건 itemUsed). 아이콘은 tools/build_arche_icons.py.
    {"id": "ARCHESTONE", "ident": "arche-stone", "custom": True, "kr": "아르케 돌판", "en": "Arche Tablet", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "고고학자가 보내온 깨진 돌판. 낯선 글자가 새겨져 있다.", "effect": {"kind": "arche"}},
    {"id": "ARCHESHELL", "ident": "arche-shell", "custom": True, "kr": "아르케 조개 비석", "en": "Arche Shell", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "조개껍데기 모양의 작은 비석. 바다 냄새가 난다.", "effect": {"kind": "arche"}},
    {"id": "ARCHESTAR", "ident": "arche-star", "custom": True, "kr": "아르케 별 조각", "en": "Arche Star", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "희미하게 빛나는 별 모양의 조각.", "effect": {"kind": "arche"}},
    {"id": "ARCHESAND", "ident": "arche-sand", "custom": True, "kr": "아르케 모래시계", "en": "Arche Hourglass", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "아주 오래된 모래시계. 안의 모래가 반짝인다.", "effect": {"kind": "arche"}},
    {"id": "ARCHECROWN", "ident": "arche-crown", "custom": True, "kr": "아르케 왕관 조각", "en": "Arche Crown", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "부서진 왕관의 한 조각.", "effect": {"kind": "arche"}},
    {"id": "ARCHELAMP", "ident": "arche-lamp", "custom": True, "kr": "아르케 등불", "en": "Arche Lamp", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "꺼지지 않는 작은 등불.", "effect": {"kind": "arche"}},
    # 바탕화면 도구 (시즌 7, 11/30 사용자 요청): 연못 · 화단은 이것을 가방에서 써야 바탕화면에 나온다 (다시 쓰면 넣어 둔다).
    # 계정마다 한 번 선물함으로 준다 (items.give_desk_tools). 상점 · 드랍 · 판매 없음, 써도 안 없어진다 (item_routes._use_place).
    # 본가 이름(낡은낚싯대 · 고라파덕물뿌리개)을 빌렸지만 하는 일은 우리 것이라 custom. 아이콘은 직접 그렸다 (item_sprites).
    {"id": "OLDROD", "ident": "old-rod", "custom": True, "kr": "낡은낚싯대", "en": "Old Rod", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "낡고 조잡한 낚싯대. 가방에서 쓰면 바탕화면에 작은 연못(낚시터)을 꺼내 놓고, 한 번 더 쓰면 넣어 둔다. 써도 없어지지 않는다.", "effect": {"kind": "place", "place": "pond"}},
    {"id": "SPRAYDUCK", "ident": "sprayduck", "custom": True, "kr": "고라파덕물뿌리개", "en": "Sprayduck", "cat": "misc", "cost": 0, "sell": 0, "buyable": False, "desc": "물을 주는 도구. 가방에서 쓰면 바탕화면에 열매 화단(텃밭)을 꺼내 놓고, 한 번 더 쓰면 넣어 둔다. 써도 없어지지 않는다.", "effect": {"kind": "place", "place": "garden"}},
]


def _ball(mult, cond=None, note=""):
    d = {"kind": "ball", "mult": mult}
    if cond:
        d["cond"] = cond
    if note:
        d["note"] = note
    return d


# ---------------------------------------------------------------- 카탈로그
# (identifier, 분류, 등급, 효과)
# 이름과 가격은 여기 적지 않는다. CSV 가 채운다.
CATALOG = [
    # ---- 몬스터볼 ----
    ("poke-ball", "ball", "common", _ball(1.0)),
    ("premier-ball", "ball", "common", _ball(1.0, note="몬스터볼과 성능이 같다")),
    ("great-ball", "ball", "uncommon", _ball(1.5)),
    ("heal-ball", "ball", "uncommon", _ball(1.0, note="잡으면 완전 회복")),
    ("net-ball", "ball", "uncommon", _ball(3.5, "water_or_bug")),
    ("nest-ball", "ball", "uncommon", _ball(4.0, "low_level")),
    ("timer-ball", "ball", "uncommon", _ball(4.0, "many_turns")),
    ("quick-ball", "ball", "uncommon", _ball(5.0, "first_turn")),
    ("dusk-ball", "ball", "uncommon", _ball(3.0, "night")),
    ("level-ball", "ball", "uncommon", _ball(8.0, "level_gap")),
    ("moon-ball", "ball", "uncommon", _ball(4.0, "moon_family")),
    ("fast-ball", "ball", "uncommon", _ball(4.0, "fast_species")),
    ("heavy-ball", "ball", "uncommon", _ball(1.0, "heavy")),
    ("love-ball", "ball", "uncommon", _ball(8.0, "same_species_other_gender")),
    ("friend-ball", "ball", "uncommon", _ball(1.0, note="잡으면 친밀도 200")),
    ("dream-ball", "ball", "uncommon", _ball(4.0, "asleep")),
    ("repeat-ball", "ball", "uncommon", _ball(3.5, "already_caught")),
    ("luxury-ball", "ball", "rare", _ball(1.0, note="잡은 뒤 친밀도가 두 배로 오른다")),
    ("ultra-ball", "ball", "rare", _ball(2.0)),
    ("master-ball", "ball", "legendary", _ball(255.0, note="반드시 잡는다")),

    # ---- 노력치: 깃털(+1) ----
    ("health-wing", "ev", "common", {"kind": "ev", "stat": "hp", "amount": 1}),
    ("muscle-wing", "ev", "common", {"kind": "ev", "stat": "atk", "amount": 1}),
    ("resist-wing", "ev", "common", {"kind": "ev", "stat": "def", "amount": 1}),
    ("genius-wing", "ev", "common", {"kind": "ev", "stat": "spa", "amount": 1}),
    ("clever-wing", "ev", "common", {"kind": "ev", "stat": "spd", "amount": 1}),
    ("swift-wing", "ev", "common", {"kind": "ev", "stat": "spe", "amount": 1}),

    # ---- 노력치: 열매(-10) ----
    ("pomeg-berry", "ev", "common", {"kind": "ev", "stat": "hp", "amount": -10}),
    ("kelpsy-berry", "ev", "common", {"kind": "ev", "stat": "atk", "amount": -10}),
    ("qualot-berry", "ev", "common", {"kind": "ev", "stat": "def", "amount": -10}),
    ("hondew-berry", "ev", "common", {"kind": "ev", "stat": "spa", "amount": -10}),
    ("grepa-berry", "ev", "common", {"kind": "ev", "stat": "spd", "amount": -10}),
    ("tamato-berry", "ev", "common", {"kind": "ev", "stat": "spe", "amount": -10}),

    # ---- 노력치: 영양제(+10) ----
    # 드랍에 넣지 않는다. 한 스탯 252 를 채우려면 26개가 필요해서, 드랍으로
    # 주면 몇십 일이 걸린다. 본가처럼 상점에서 사게 한다. 이게 "도구를 팔아
    # 번 돈" 의 쓰임새가 되어 경제가 돈다.
    ("hp-up", "ev", None, {"kind": "ev", "stat": "hp", "amount": 10}),
    ("protein", "ev", None, {"kind": "ev", "stat": "atk", "amount": 10}),
    ("iron", "ev", None, {"kind": "ev", "stat": "def", "amount": 10}),
    ("calcium", "ev", None, {"kind": "ev", "stat": "spa", "amount": 10}),
    ("zinc", "ev", None, {"kind": "ev", "stat": "spd", "amount": 10}),
    ("carbos", "ev", None, {"kind": "ev", "stat": "spe", "amount": 10}),

    # ---- 개체값 ----
    ("bottle-cap", "iv", "epic", {"kind": "iv", "count": 1}),
    ("gold-bottle-cap", "iv", "legendary", {"kind": "iv", "count": 6}),

    # ---- 그 밖에 쓰는 것 ----
    ("rare-candy", "misc", "epic", {"kind": "level", "amount": 1}),
    ("everstone", "misc", "uncommon", {"kind": "noevolve"}),

    # ---- 팔려고 있는 것 ----
    ("tiny-mushroom", "misc", "common", {"kind": "sell"}),
    ("pretty-wing", "misc", "common", {"kind": "sell"}),
    ("stardust", "misc", "common", {"kind": "sell"}),
    ("pearl", "misc", "common", {"kind": "sell"}),
    ("nugget", "misc", "uncommon", {"kind": "sell"}),
    ("big-pearl", "misc", "uncommon", {"kind": "sell"}),
    ("big-mushroom", "misc", "uncommon", {"kind": "sell"}),
    ("rare-bone", "misc", "uncommon", {"kind": "sell"}),
    ("star-piece", "misc", "rare", {"kind": "sell"}),
    ("big-nugget", "misc", "epic", {"kind": "sell"}),
    ("comet-shard", "misc", "epic", {"kind": "sell"}),
]

# 진화의 돌은 값이 비싼 것만 따로 등급을 올린다. 나머지는 rare.
STONE_EPIC_OVER = 6000

# ---------------------------------------------------------------- 지닌 도구
# **손으로 고르지 않는다.** PokeAPI 가 '지닐 수 있고 배틀에 관여한다'
# (item_flags: holdable-passive / holdable-active) 고 표시한 것을 전부
# 넣는다 - 141종. 거기서 이 엔진에 없는 개념에 걸린 것만 뺀다(아래).
# 무엇을 하는지는 common/held.py 에 있다. 거기 없는 도구가 카탈로그에
# 들어가면 '지녔는데 아무 일도 안 하는' 물건이 되므로 검사가 막는다
# (common/test_held.py).
HELD_FLAGS = ("holdable-passive", "holdable-active")
HELD_SKIP = {
    # 엔진에 없는 것: 날씨, 벽(리플렉터), 교체, 충전 기술, 구속 기술
    "icy-rock": "날씨 없음", "smooth-rock": "날씨 없음",
    "heat-rock": "날씨 없음", "damp-rock": "날씨 없음",
    "light-clay": "리플렉터·빛의장막 없음", "power-herb": "충전 기술 없음",
    "grip-claw": "구속 기술 없음", "shed-shell": "자유 교체 없음",
    "mental-herb": "헤롱헤롱·도발 없음", "persim-berry": "혼란 없음",
    "destiny-knot": "교배 없음",
    # 콘테스트
    "red-scarf": "콘테스트 없음", "blue-scarf": "콘테스트 없음",
    "pink-scarf": "콘테스트 없음", "green-scarf": "콘테스트 없음",
    "yellow-scarf": "콘테스트 없음",
    # 돈이 배틀에서 안 나온다 (상점 판매 · PvP 상금뿐)
    "amulet-coin": "배틀 상금 없음", "luck-incense": "배틀 상금 없음",
    # 이미 다른 얼굴로 있는 것
    "exp-share": "학습장치는 서버 설정(EXP_SHARE)이다",
    "everstone": "이미 '변함없는돌' 로 있다 (가방에서 켜고 끄는 표시)",
}
# 등급은 값으로 가른다. 열매는 흔하고, 구애·생명의구슬처럼 판을
# 바꾸는 것은 귀하다.
HELD_EPIC = {"choice-band", "choice-specs", "choice-scarf", "life-orb",
             "focus-sash", "leftovers", "expert-belt"}


def _held_rarity(ident, cost):
    if ident in HELD_EPIC:
        return "epic"
    if cost <= 100:
        return "common"          # 열매
    if cost <= 2000:
        return "uncommon"        # 타입 강화, 플레이트
    return "rare"


def _held_price(ident, cost):
    """지닌 도구의 상점가. **본가 정가보다 훨씬 비싸다.**

    본가 정가(열매 80원, 선제공격손톱 4000원)는 이 게임의 돈 크기에서
    너무 싸다. 여기서 돈은 PvP 한 판에 500원, 드랍을 팔아 몇백 원이다.
    정가대로 두면 첫날에 구애머리띠까지 다 산다. 배틀을 바꾸는 도구는
    배틀을 해서 모아야 한다 - 선제공격손톱 하나가 PvP 열여섯 판이다.

    띠로 나눈다. 열매(정가 80)는 1000, 타입 강화·플레이트·향로(1000~2000)는
    세 배, 나머지 배틀 도구(3000 이상)는 두 배, 판을 바꾸는 것은 15000.
    """
    if ident in HELD_EPIC:
        return 15000
    if cost <= 100:
        return 1000
    if cost <= 2000:
        return cost * 3
    return cost * 2


def norm(s):
    return re.sub(r"[^0-9A-Z]", "", (s or "").upper())


def fetch(name):
    if not os.path.isdir(CACHE):
        os.makedirs(CACHE)
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        sys.stderr.write("  받는 중 %s\n" % name)
        with urllib.request.urlopen(CSV_BASE + "/" + name, timeout=180) as r:
            io.open(path, "wb").write(r.read())
    return path


def rows(name):
    with io.open(fetch(name), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            yield r


def as_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def stones_from_pokedex(path):
    """도감의 진화 자료에서 '실제로 쓰이는 도구' 만 뽑는다."""
    if not os.path.exists(path):
        sys.stderr.write("  경고: %s 가 없어 진화의 돌을 넣지 못했습니다.\n" % path)
        return {}
    dex = json.load(io.open(path, encoding="utf-8"))
    used = {}
    for s in dex.get("species", []):
        for b in s.get("evo", []):
            it = b.get("item")
            if it:
                used.setdefault(it, []).append(s["kr"])
    return used


def build(pokedex_path):
    ident_of = {}
    cost_of = {}
    cat_of = {}
    for r in rows("items.csv"):
        i = as_int(r["id"])
        ident_of[r["identifier"]] = i
        cost_of[i] = as_int(r["cost"])
        cat_of[i] = as_int(r["category_id"])

    kr = {}
    en = {}
    for r in rows("item_names.csv"):
        i = as_int(r["item_id"])
        lang = as_int(r["local_language_id"])
        if lang == KO:
            kr[i] = r["name"]
        elif lang == EN:
            en[i] = r["name"]

    # 본가 도구 설명. 여러 버전에 실려 있으면 가장 최근 것을 쓴다
    # (version_group_id 가 클수록 최근). 한국어가 없으면 영어.
    desc = {}
    desc_ver = {}
    for r in rows("item_flavor_text.csv"):
        lang = as_int(r["language_id"])
        if lang not in (KO, EN):
            continue
        i = as_int(r["item_id"])
        ver = as_int(r["version_group_id"])
        # 한국어를 영어보다 앞세우고, 같은 언어면 최근 판을 앞세운다
        key = (1 if lang == KO else 0, ver)
        if key > desc_ver.get(i, (-1, -1)):
            desc_ver[i] = key
            desc[i] = " ".join(r["flavor_text"].split())

    # PokeAPI 가 '지닐 수 있는 배틀 도구' 로 표시한 것
    flag_name = dict((as_int(r["id"]), r["identifier"])
                     for r in rows("item_flags.csv"))
    held_ids = set()
    for r in rows("item_flag_map.csv"):
        if flag_name.get(as_int(r["item_flag_id"])) in HELD_FLAGS:
            held_ids.add(as_int(r["item_id"]))
    ident_by_id = dict((v, k) for k, v in ident_of.items())

    used_stones = stones_from_pokedex(pokedex_path)
    by_internal = dict((norm(k), k) for k in ident_of)

    entries = list(CATALOG)
    # 진화에 실제로 쓰이는 도구를 카탈로그에 더한다
    already = set(x[0] for x in entries)
    stone_ids = []
    for internal in sorted(used_stones):
        ident = by_internal.get(internal)
        if not ident:
            sys.stderr.write("  경고: 진화에 쓰이는데 items.csv 에 없음: %s\n" % internal)
            continue
        stone_ids.append(ident)
        if ident in already:
            continue
        iid = ident_of[ident]
        price = PRICE_OVERRIDE.get(ident, cost_of.get(iid, 0))
        rar = "epic" if price >= STONE_EPIC_OVER else "rare"
        entries.append((ident, "stone", rar, {"kind": "stone"}))

    # 지닌 도구. 손으로 고르지 않고 PokeAPI 표시를 따른다 (HELD_SKIP 만 뺀다).
    #
    # 금속코트·왕의징표석·예리한손톱·예리한이빨은 진화의 돌이면서 지닐 수도
    # 있다. 그런 것은 **돌로 남긴다** - 진화 경로가 그걸 보고, 지니는 쪽은
    # 분류가 아니라 common/held.py 의 목록으로 판단한다(서버 hold 라우트).
    # 위의 already 는 돌을 더하기 전에 만든 것이라 여기서 다시 만든다.
    already = set(x[0] for x in entries)
    held_count = 0
    held_price = {}
    for iid in sorted(held_ids):
        ident = ident_by_id.get(iid)
        if not ident or ident in HELD_SKIP or ident in already:
            continue
        cost = cost_of.get(iid, 0)
        entries.append((ident, "held", _held_rarity(ident, cost),
                        {"kind": "held"}))
        held_price[ident] = _held_price(ident, cost)
        held_count += 1
    sys.stderr.write("  지닌 도구 %d종 (뺀 것 %d종)\n"
                     % (held_count, len(HELD_SKIP)))

    out = {}
    missing = []
    for ident, cat, rar, eff in entries:
        iid = ident_of.get(ident)
        if iid is None:
            missing.append(ident)
            continue
        # 지닌 도구는 본가 정가가 아니라 _held_price 다 (돌로 남긴 넷은
        # 돌값 그대로). 손으로 적은 PRICE_OVERRIDE 가 그보다 앞선다.
        cost = PRICE_OVERRIDE.get(ident, held_price.get(ident, cost_of.get(iid, 0)))
        name = kr.get(iid) or en.get(iid) or ident
        d = {
            "id": norm(ident),
            "ident": ident,
            "kr": name,
            "en": en.get(iid, ident.title()),
            "cat": cat,
            "cost": cost,
            "sell": int(cost * SELL_RATE),
            "effect": eff,
        }
        # 본가 설명 그대로. 지닌 도구는 이게 없으면 뭘 하는지 알 길이 없다
        # (효과가 코드에 있고 effect 사전은 {"kind": "held"} 뿐이다).
        if desc.get(iid):
            d["desc"] = desc[iid]
        if rar:
            d["rarity"] = rar
        if ident in NO_BUY or cost <= 0:
            d["buyable"] = False
        if cat == "stone":
            d["evolves"] = sorted(used_stones.get(norm(ident), []))
        out[d["id"]] = d

    if missing:
        sys.stderr.write("  경고: items.csv 에 없는 항목 %s\n" % ", ".join(missing))

    # 본가에 없는, 우리가 만든 도구. **여기 안 적으면 다음 빌드 때
    # 사라진다** - 이 스크립트가 items.json 을 통째로 다시 만들기 때문에
    # 손으로 넣어 둔 것은 남지 않는다.
    for d in EXTRA:
        out[d["id"]] = dict(d)
    if EXTRA:
        sys.stderr.write("  직접 넣은 도구 %d종\n" % len(EXTRA))

    # 드랍표: (도구 id, 가중치). 서버는 가중치 합에서 한 번 뽑으면 된다.
    table = []
    for d in sorted(out.values(), key=lambda x: x["id"]):
        r = d.get("rarity")
        if not r:
            continue
        w = WEIGHT_OVERRIDE.get(d["ident"], WEIGHT[r])
        d["weight"] = w
        table.append([d["id"], w])
    total = sum(w for _i, w in table)
    for d in out.values():
        if "weight" in d:
            d["chance"] = round(d["weight"] / total, 6)

    return {
        "version": 1,
        "source": "PokeAPI (이름·가격은 공식 CSV 그대로)",
        "sellRate": SELL_RATE,
        "rarityKr": RARITY_KR,
        "dropTable": table,
        "dropTotal": total,
        "items": out,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="server/data/items.json")
    ap.add_argument("--pokedex", default="server/data/pokedex.json")
    a = ap.parse_args()

    data = build(a.pokedex)
    d = os.path.dirname(os.path.abspath(a.out))
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)

    items = data["items"]
    print("\n도구 %d종" % len(items))
    for r in RARITY:
        got = [x for x in items.values() if x.get("rarity") == r]
        if not got:
            continue
        tier = sum(x["chance"] for x in got)
        lo = min(x["chance"] for x in got)
        hi = max(x["chance"] for x in got)
        print("  %-10s %2d종  등급 합계 %5.2f%%   개당 %.3f~%.3f%%"
              % (RARITY_KR[r], len(got), tier * 100, lo * 100, hi * 100))

    print("\n  눈여겨볼 것 (하루 55드랍 기준)")
    for ident in ("poke-ball", "ultra-ball", "fire-stone", "bottle-cap",
                  "gold-bottle-cap", "rare-candy", "master-ball"):
        x = next((v for v in items.values() if v["ident"] == ident), None)
        if not x or not x.get("chance"):
            continue
        per_day = x["chance"] * 55
        pace = ("하루 %.1f개" % per_day) if per_day >= 1 \
            else ("%.1f일에 1개" % (1.0 / per_day))
        print("    %-12s %6.3f%%   %s" % (x["kr"], x["chance"] * 100, pace))

    shop = [d for d in data["items"].values() if d.get("buyable") is not False]
    print("  상점 판매 %d종 / 드랍 전용 %d종"
          % (len(shop), len(data["items"]) - len(shop)))


if __name__ == "__main__":
    main()
