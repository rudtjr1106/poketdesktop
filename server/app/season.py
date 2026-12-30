# -*- coding: utf-8 -*-
"""랭크 시즌 — 티어, 랭크 포인트(RP), 칭호와 명패.

시즌 2 부터 숫자가 둘로 나뉜다.

  · **숨은 점수(MMR)** — rank_stat.rating. Elo 다. 화면에는 안 보이고, 한
    판에서 RP 가 얼마나 움직일지를 정하는 데 쓴다. 기대 승률에는 **두 팀의
    전력도 같이 넣는다** (expected, POWER_K). 그래서 숨은 점수에는 전력으로
    설명되지 않는 몫(기술·타입·지닌 도구로 짠 팀 실력)만 남는다.
  · **랭크 포인트(RP)** — rank_stat.rp. 보이는 숫자이고 티어를 정한다.
    이기면 크게 오르고 지면 조금 내려간다. 반반으로 싸우면 판마다 조금씩
    오르므로, 판을 한 만큼 올라간다.

시즌 1 은 한 숫자로 둘 다 하려고 했다. 그러면 '나와 비슷한 사람과 반반으로
싸우는 재미' 와 '한 만큼 올라가는 보람' 이 서로를 깎는다 - 공평하게 붙이면
점수가 안 오르고, 점수가 오르게 두면 약한 사람만 골라 때리게 된다.

위쪽의 자랑은 주로 **보이는 것**으로 준다(칭호·명패·이로치사탕). 배틀에서
유리해지는 것을 넓게 주면 격차가 굳어서 아래쪽이 떠난다. 예외는 맨 위 다섯
자리의 알(eggs.py)이다 - 전설·환상은 Lv.5 로 태어나서 키워야 쓸모가 있다.
"""
import datetime

from . import db

SEASON = 9
# 화면에 적는 날짜. 시즌은 운영자가 migrations 로 닫는다 - 이 날짜가 지났다고
# 저절로 닫히지 않는다. 시즌 2 는 9/15~10/1, 시즌 3 은 10/2~10/16, 시즌 4 는 10/17~10/31, 시즌 5 는 11/1~11/15,
# 시즌 6 은 11/16~11/30, 시즌 7 은 12/1~12/15, 시즌 8 은 12/16~12/31 (12/30 까지로 알렸다가 하루 늘었다),
# 시즌 9 는 2027-01-01~01-15 다. 모두 2주쯤이다 (티어 경계 150/350/600 이 2주에 맞춰져 있다).
#
# 시즌 4 에서 바뀐 것: Z기술 (common/zmoves), 점수가 가까운 사람부터 붙는
# 매칭 (pvp.RP_BANDS), 길드전 (guild_war - 시즌이 시작한 순간부터 센다), 악당 출현 (boss).
#
# 시즌 5 (버전 2, 2026-11-01): rules_v5 - 양쪽 길드전 AI · 같은 도구 한 마리 · 점수 폭. 길드전 조커 · 기여 코인 · 꾸미기 보상.
#
# 시즌 6 (2.5.0, 2026-11-16): 길드전 1:1 맞대결 · 보상은 길드 코인만 · 코인 상점 '길드 전용' (guild_war.MATCH_FROM ·
# guild.EXCLUSIVE_FROM) · 아르케의 여섯 봉인 이벤트 · 테라스탈 (common/tera, 관장 8곳 = 테라오브). 랭크 규칙은
# 시즌 5 그대로 (rules_v5) - 랭크 AI 가 테라스탈도 알아서 쓴다. 시즌 6 은 11/30 까지였다 (11/16 사용자 - 12/1 0시에 닫았다).
#
# 시즌 7 (2026-12-01): 2:2 랭크 (pvp2 - 1:1 과 따로 세는 장부 rank2_stat, config.DOUBLE_RANK_FROM) · 독도 더블배틀 ·
# 새 기술 연출 · 낚시 (fishing, config.FISH_FROM) · 열매 텃밭 (garden, config.GARDEN_FROM) · 숨바꼭질 (config.HIDE_FROM) ·
# 공략 게시판. 랭크 규칙은 시즌 6 그대로 (rules_v5). 보상표도 같은 틀 (S7_*). 2:2 랭크는 시즌 끝 보상이 없었다 -
# 시즌 7 의 2:2 순위는 season_result2 에 보관만 했다 (migrations._season8_open).
#
# 시즌 8 (2026-12-16): 2:2 랭크가 한 사람 대 한 사람으로 - 자기 포켓몬 6마리가 다 싸운다 (pvp2, config.DOUBLE_SOLO_FROM) ·
# 전설 레이드 이벤트 «시간의 균열». 랭크 규칙은 시즌 7 그대로 (rules_v5). 보상표도 같은 틀 (S8_*). 2:2 랭크도 끝날 때 맨 위
# 다섯 자리에 칭호를 줬다 (S8_DOUBLE_REWARDS).
#
# 시즌 9 (2027-01-01): 랭크 규칙은 시즌 8 그대로 (rules_v5 · 2:2 는 한 사람 대 한 사람). 보상표도 1:1 · 2:2 다 같은 틀
# (S9_* · S9_DOUBLE_REWARDS).
SEASON_STARTS = "2027-01-01"
SEASON_ENDS = "2027-01-15"   # 다른 시즌과 같은 2주


def rules_v5():
    """시즌 5 규칙이 켜졌나 (버전 2, 2026-10-29 사용자 결정): 랭크 배틀은 양쪽 다 길드전 AI 로 싸우고(15% 무작위
    없음, 교체함) · 랭크 팀 안에서 같은 도구는 한 마리만 · 점수 폭은 기본에서 ±5.

    **시즌 번호에 묶는다.** 시즌 중에는 판정 규칙을 바꾸지 않는다 - SEASON 을 5 로 올려 시즌 5 를 여는 순간 켜진다.
    시즌 번호를 import 때 복사해 두지 말고 이 함수를 그때그때 부른다 (검사가 SEASON 을 바꿔 본다).
    """
    return SEASON >= 5

# 랜덤(랭크) 배틀에서만 쓴다. 이보다 높은 포켓몬은 이 레벨로 싸운다.
# 모두를 50 으로 올리지는 않는다 - 아래쪽은 키운 만큼 강해지는 재미가 그대로
# 남고, 위쪽은 전부 50 에서 만나 팀 구성과 기술로 갈린다.
LEVEL_CAP = 50

# 랭크전(랜덤 배틀)에 나갈 수 있는 팀 (시즌 4 부터, 10/16 사용자 결정): 실제로 나가는 팀(전설·환상 제한
# 뒤)에 Lv.RANK_MIN_LEVEL 이상이 RANK_MIN_COUNT 마리. 못 채우면 걸 수도 없고 상대로 뽑히지도 않는다
# (pvp.rank_ready). 친구 배틀은 랭크전이 아니라 그대로다.
RANK_MIN_COUNT = 6
RANK_MIN_LEVEL = 50

# ---- 티어 ----
# (열쇠, 이름, 오르는 RP). 위의 두 칸(사천왕·챔피언)은 RP 가 아니라 자리다.
#
# 시즌 2 는 2주(9/15~10/1)라 6주 기준으로 잡았던 300/700/1200 을 절반으로
# 낮췄다. 그대로 두면 하루 20판을 60% 가까이 이기는 사람만 마스터볼에 닿아서
# 챔피언·사천왕 자리가 비고, 그 자리에 주는 알도 안 나간다.
TIERS = [
    ("monster", "몬스터볼", 0),
    ("super", "슈퍼볼", 150),
    ("hyper", "하이퍼볼", 350),
    ("master", "마스터볼", 600),
]
TIER_KR = dict((k, n) for k, n, _ in TIERS)
TIER_KR.update({"elite": "사천왕", "champion": "챔피언"})
# 슈퍼볼에 한 번 오르면 그 아래로는 안 내려간다. 아래 두 칸이 안 떨어져야
# 처음 하는 사람이 부담 없이 붙는다.
SAFE_RP = 150                # 슈퍼볼 경계와 같다
# 마스터볼 안에서 RP 1등이 챔피언, 2~5등이 사천왕. 자리 수가 정해져 있어서
# 오래 해도 모두가 앉을 수는 없다 - 여기가 우월감의 자리다.
ELITE_SEATS = 4

# ---- RP ----
# 이기면 10~30, 지면 5~25. 기대 승률(숨은 점수 + 두 팀 전력)에 따라 갈린다.
# 비슷한 상대면 +20 / -15 라 반반만 해도 판마다 2.5 씩 오른다.
WIN_BASE, WIN_SWING = 10, 20
LOSS_BASE, LOSS_SWING = 5, 20
# 하루 첫 승. 하루 한 판만 해도 의미가 있게.
FIRST_WIN_RP = 10


# 시즌 5 (11/01 사용자: "점수 배정 방식은 ±3 으로 줄이고 전력치가 아닌 연승 · 연패 기준으로 (소위 mmr)"):
# 이기면 +20, 연승이 이어지면 판마다 1 씩 더 (+23 까지) · 지면 -15, 연패가 이어지면 1 씩 더 (-18 까지).
# 기대 승률(숨은 점수 · 두 팀 전력)은 RP 에 안 쓴다 - 숨은 점수는 매칭에 쓰므로 예전처럼 움직인다 (pvp._settle).
# 3연패 보호(절반)는 없다 (같은 날 사용자가 고름). 처음 시즌 5 를 열 때는 기대 승률로 ±5 (15~25 / 10~20) 였다.
V5_WIN, V5_LOSE, V5_STREAK = 20, 15, 3


def rp_bounds():
    """(이긴 기본, 이긴 폭, 진 기본, 진 폭). 시즌 5 는 연승 · 연패로 폭을 채운다 (20~23 / 15~18 - V5_*),
    그 전은 기대 승률로 (10~30 / 5~25). 부를 때마다 규칙을 본다."""
    if rules_v5():
        return V5_WIN, V5_STREAK, V5_LOSE, V5_STREAK
    return WIN_BASE, WIN_SWING, LOSS_BASE, LOSS_SWING
# 이만큼 연달아 진 뒤에는 져도 절반만 깎는다.
LOSS_GUARD = 3

# 기대 승률에 넣는 전력의 무게. 기대 승률 = 1 / (1 + 10^((상대-나)/400) x (상대 전력/내 전력)^K)
#
# 전에는 숨은 점수만 봤다. 그러면 전력이 제일 센 팀은 더 센 상대가 없어서
# 매칭이 25% 띠까지 넓어지고, 약한 팀을 이기면서도 비슷한 상대를 이긴 만큼
# RP 를 받았다 (시즌 2 첫날 13승 4패, 상대 전력 중앙값 0.87배).
#
# 7 은 재어서 정했다. 전력비 0.8~1.25 인 판에서
#   · 실제 랜덤 배틀 1,043판 (9/2~9/16): 7.07
#   · 지금 랭크 팀 108개를 엔진으로 붙인 15,660판: 6.93
# 매칭은 '상대/나' 를 ±25% 로 보므로 거는 쪽 전력비는 0.8~1.33 까지 나온다.
# 0.7~1.43 으로 넓혀 맞춰도 6.9(실제) / 6.6(엔진)이라 7 에서 벗어나지 않는다.
# 전력비 1.10 이면 센 쪽이 66%, 1.25 면 83% 를 이긴다. 비슷한 상대(1.0)는
# 그대로 +20 / -15 다.
#
# **알아 둘 것.** RP 한 판 = (이기면 +10, 지면 -5) + 0.625 x 숨은 점수 변화
# (숨은 점수가 같은 기대치를 쓰므로 반올림 빼고 늘 같다). 그래서 기대치를 어떻게
# 잡든 시즌 전체 RP 는 '15 x 승 - 5 x 판 + 0.625 x 숨은 점수 이동' 이다. 전력비는
# 마지막 항만 바꾼다 - 센 팀이 약한 팀을 자주 만나 **많이 이기는 것** 자체는
# 매칭(pvp.POWER_BANDS)과 RP 식의 몫이다.
POWER_K = 7.0

# ---- 칭호 · 명패 ----
TITLES = {
    "s1_champion": "시즌 1 챔피언",
    "s1_elite": "시즌 1 사천왕",
    "s1_top10": "시즌 1 TOP 10",
    "s1_top30": "시즌 1 상위권",
    "s2_champion": "시즌 2 챔피언",
    "s2_elite": "시즌 2 사천왕",
    "s2_master": "시즌 2 마스터볼",
    "s2_hyper": "시즌 2 하이퍼볼",
    "s2_super": "시즌 2 슈퍼볼",
    "s3_champion": "시즌 3 챔피언",
    "s3_elite": "시즌 3 사천왕",
    "s3_master": "시즌 3 마스터볼",
    "s3_hyper": "시즌 3 하이퍼볼",
    "s3_super": "시즌 3 슈퍼볼",
    "s4_champion": "시즌 4 챔피언",
    "s4_elite": "시즌 4 사천왕",
    "s4_master": "시즌 4 마스터볼",
    "s4_hyper": "시즌 4 하이퍼볼",
    "s4_super": "시즌 4 슈퍼볼",
    # 길드전 (시즌 4). 1위 길드에서 한 번이라도 공격한 길드원이 받는다 (guild_war.settle).
    "s4_guildwar": "시즌 4 길드전 우승",
    "s5_champion": "시즌 5 챔피언",
    "s5_elite": "시즌 5 사천왕",
    "s5_master": "시즌 5 마스터볼",
    "s5_hyper": "시즌 5 하이퍼볼",
    "s5_super": "시즌 5 슈퍼볼",
    "s5_guildwar": "시즌 5 길드전 우승",
    # 시즌 6. 길드전은 1:1 맞대결이라 '전체 1등' 이 없어서 길드전 칭호가 없다 (guild_war_match - 보상은 길드 코인만).
    "s6_champion": "시즌 6 챔피언",
    "s6_elite": "시즌 6 사천왕",
    "s6_master": "시즌 6 마스터볼",
    "s6_hyper": "시즌 6 하이퍼볼",
    "s6_super": "시즌 6 슈퍼볼",
    # 시즌 7. 1:1 랭크 칭호만 - 2:2 랭크(pvp2)는 시즌 끝 보상이 아직 없다.
    "s7_champion": "시즌 7 챔피언",
    "s7_elite": "시즌 7 사천왕",
    "s7_master": "시즌 7 마스터볼",
    "s7_hyper": "시즌 7 하이퍼볼",
    "s7_super": "시즌 7 슈퍼볼",
    # 시즌 8. 1:1 랭크 칭호.
    "s8_champion": "시즌 8 챔피언",
    "s8_elite": "시즌 8 사천왕",
    "s8_master": "시즌 8 마스터볼",
    "s8_hyper": "시즌 8 하이퍼볼",
    "s8_super": "시즌 8 슈퍼볼",
    # 시즌 8 부터 2:2 랭크(pvp2)도 끝날 때 맨 위 다섯 자리에 칭호를 준다 (12/27 사용자, 게시판 #1374). 칭호만.
    "s8_dchampion": "시즌 8 더블 챔피언",
    "s8_delite": "시즌 8 더블 사천왕",
    # 시즌 9. 1:1 랭크 칭호 다섯과 2:2 랭크 칭호 둘 (시즌 8 과 같은 틀).
    "s9_champion": "시즌 9 챔피언",
    "s9_elite": "시즌 9 사천왕",
    "s9_master": "시즌 9 마스터볼",
    "s9_hyper": "시즌 9 하이퍼볼",
    "s9_super": "시즌 9 슈퍼볼",
    "s9_dchampion": "시즌 9 더블 챔피언",
    "s9_delite": "시즌 9 더블 사천왕",
}
# 이름 둘레의 색. 랭킹·친구·투기장에서 남에게 보인다.
FRAMES = {
    "gold": ("금빛 명패", "#ffc043"),
    "silver": ("은빛 명패", "#c9d1e6"),
    "bronze": ("동빛 명패", "#d08a52"),
    "master": ("마스터볼 명패", "#b57bff"),
}

SHINY_ITEM = "SHINYCANDY"
EGG_KR = {"legendary": "전설의 포켓몬 알", "mythical": "환상의 포켓몬 알"}

# 보상의 급을 가르는 것은 **알**이다. 1위는 전설, 2~5위는 환상. 이로치사탕은
# 한 사람에 하나까지만, 위쪽에만 준다 - 많이 뿌리면 이로치가 흔해진다.
#
# 시즌 1 은 티어가 없던 시즌이라 마지막 순위로 나눈다. 이미 끝난 시즌의 표라
# 실제로 나가는 숫자는 migrations 에 적혀 있다 (여기는 보여 주기용이다).
# (첫 등수, 끝 등수, 칭호, 명패, 이로치사탕, 알)
S1_REWARDS = [
    (1, 1, "s1_champion", "gold", 1, "legendary"),
    (2, 5, "s1_elite", "silver", 1, "mythical"),
    (6, 10, "s1_top10", "bronze", 1, None),
    (11, 30, "s1_top30", None, 0, None),
]

# 시즌 2 가 끝날 때 준 것. **도달한 최고 티어**로 준다 - 마지막 점수로 주면
# 막판에 안 하고 버티게 된다. 사천왕·챔피언은 자리라 끝날 때의 자리로 본다.
# 몬스터볼에 머문 사람은 보상이 없다. 실제로 나간 숫자는 migrations 에 있다
# (_season3_open, 여기는 보여 주기용이다).
# (티어, 칭호, 명패, 이로치사탕, 알)
S2_REWARDS = [
    ("champion", "s2_champion", "gold", 1, "legendary"),
    ("elite", "s2_elite", "silver", 1, "mythical"),
    ("master", "s2_master", "master", 1, None),
    ("hyper", "s2_hyper", None, 0, None),
    ("super", "s2_super", None, 0, None),
]
# 시즌 3 이 끝날 때 준 것. 시즌 2 와 같은 틀이다. 실제로 나간 숫자는 migrations 에 있다
# (_season4_open, 여기는 보여 주기용이다).
S3_REWARDS = [
    ("champion", "s3_champion", "gold", 1, "legendary"),
    ("elite", "s3_elite", "silver", 1, "mythical"),
    ("master", "s3_master", "master", 1, None),
    ("hyper", "s3_hyper", None, 0, None),
    ("super", "s3_super", None, 0, None),
]
# 시즌 4 가 끝날 때 준 것. 같은 틀이다. 실제로 나간 숫자는 migrations 에 있다 (_season5_open, 여기는 보여 주기용이다).
S4_REWARDS = [
    ("champion", "s4_champion", "gold", 1, "legendary"),
    ("elite", "s4_elite", "silver", 1, "mythical"),
    ("master", "s4_master", "master", 1, None),
    ("hyper", "s4_hyper", None, 0, None),
    ("super", "s4_super", None, 0, None),
]
# 시즌 4 부터 맨 위 다섯 자리에 더 준다 (2026-10-18 사용자 결정 - 사람이 늘고 파티가 세져서 보상을 올렸다).
# 1등(챔피언)은 타입 확정 기술머신 뽑기권 + 관장 등록, 2~5등(사천왕)은 랜덤 기술머신 뽑기권.
# 표가 위(S4_REWARDS)와 따로인 것은 그 다섯 칸짜리 줄을 여러 곳이 풀어 쓰기 때문이다 (achievements).
# **시즌 4 를 닫는 손질(migrations)이 S4_ITEMS 도 선물로 넣어야 한다** - ("item", 도구, 개수) 줄.
# {자리: ((도구, 개수), ...)}
S4_ITEMS = {
    "champion": (("RANKTICKETTMTYPE", 1),),
    "elite": (("RANKTICKETTM", 1),),
}
# 도구가 아닌 보상. 랭킹 화면의 보상 표에 글로만 적는다. **관장 등록은 운영자가 구글폼으로 따로
# 신청받아 손으로 들어준다** - 원하는 지역에 도트를 그려 1등 파티 그대로 관장으로 (tools/build_gyms.py,
# 나여조경석·지우 와 같은 길). 선물로 넣을 것이 없다.
S4_PERKS = {
    "champion": ("관장 등록",),
}
# 시즌 5 가 끝날 때 준 것. 시즌 4 와 같은 틀 · 같은 도구 · 같은 관장 등록이다. 실제로 나간 숫자는 migrations 에 있다
# (_season6_open, 여기는 보여 주기용이다).
S5_REWARDS = [
    ("champion", "s5_champion", "gold", 1, "legendary"),
    ("elite", "s5_elite", "silver", 1, "mythical"),
    ("master", "s5_master", "master", 1, None),
    ("hyper", "s5_hyper", None, 0, None),
    ("super", "s5_super", None, 0, None),
]
S5_ITEMS = dict(S4_ITEMS)
S5_PERKS = dict(S4_PERKS)
# 시즌 6 이 끝날 때 준 것. 같은 틀 · 같은 도구 · 같은 관장 등록이다. 실제로 나간 숫자는 migrations 에 있다
# (_season7_open, 여기는 보여 주기용이다).
S6_REWARDS = [
    ("champion", "s6_champion", "gold", 1, "legendary"),
    ("elite", "s6_elite", "silver", 1, "mythical"),
    ("master", "s6_master", "master", 1, None),
    ("hyper", "s6_hyper", None, 0, None),
    ("super", "s6_super", None, 0, None),
]
S6_ITEMS = dict(S5_ITEMS)
S6_PERKS = dict(S5_PERKS)
# 시즌 7 이 끝날 때 준 것. 같은 틀 · 같은 도구 · 같은 관장 등록이다 (1:1 랭크만 - 2:2 랭크는 보상 없음). 실제로 나간
# 숫자는 migrations 에 있다 (_season8_open, 여기는 보여 주기용이다).
S7_REWARDS = [
    ("champion", "s7_champion", "gold", 1, "legendary"),
    ("elite", "s7_elite", "silver", 1, "mythical"),
    ("master", "s7_master", "master", 1, None),
    ("hyper", "s7_hyper", None, 0, None),
    ("super", "s7_super", None, 0, None),
]
S7_ITEMS = dict(S6_ITEMS)
S7_PERKS = dict(S6_PERKS)
# 시즌 8 이 끝날 때 준 것. 같은 틀 · 같은 도구 · 같은 관장 등록이다 (1:1 랭크). 실제로 나간 숫자는 migrations 에 있다
# (_season9_open, 여기는 보여 주기용이다).
S8_REWARDS = [
    ("champion", "s8_champion", "gold", 1, "legendary"),
    ("elite", "s8_elite", "silver", 1, "mythical"),
    ("master", "s8_master", "master", 1, None),
    ("hyper", "s8_hyper", None, 0, None),
    ("super", "s8_super", None, 0, None),
]
S8_ITEMS = dict(S7_ITEMS)
S8_PERKS = dict(S7_PERKS)
# 2:2 랭크의 시즌 8 보상: 끝날 때 RP 1위 · 2~5위의 칭호뿐 (1:1 처럼 마스터볼 안에서). 알 · 명패 · 도구 · 관장 등록은 없다.
# 실제로 나간 것은 migrations.S8_DOUBLE_TITLES 다.
S8_DOUBLE_REWARDS = [
    ("champion", "s8_dchampion", None, 0, None),
    ("elite", "s8_delite", None, 0, None),
]
# 시즌 9 가 끝날 때 줄 것. 같은 틀 · 같은 도구 · 같은 관장 등록이다 (1:1 랭크).
S9_REWARDS = [
    ("champion", "s9_champion", "gold", 1, "legendary"),
    ("elite", "s9_elite", "silver", 1, "mythical"),
    ("master", "s9_master", "master", 1, None),
    ("hyper", "s9_hyper", None, 0, None),
    ("super", "s9_super", None, 0, None),
]
S9_ITEMS = dict(S8_ITEMS)
S9_PERKS = dict(S8_PERKS)
# 2:2 랭크의 시즌 9 보상: 시즌 8 처럼 맨 위 다섯 자리의 칭호뿐.
S9_DOUBLE_REWARDS = [
    ("champion", "s9_dchampion", None, 0, None),
    ("elite", "s9_delite", None, 0, None),
]


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()


# ---------------------------------------------------------------- 티어
def tier_of(rp):
    """RP 로만 정하는 볼 티어. 사천왕·챔피언은 seats() 가 따로 정한다."""
    key = TIERS[0][0]
    for k, _n, need in TIERS:
        if rp >= need:
            key = k
    return key


def next_tier(rp):
    """다음 티어와 남은 RP. 마스터볼이면 (None, 0)."""
    for k, n, need in TIERS:
        if rp < need:
            return k, need - rp
    return None, 0


def floor_rp(peak):
    """이 아래로는 안 내려간다."""
    return SAFE_RP if peak >= SAFE_RP else 0


def expected(mine, theirs, power_ratio=1.0):
    """내가 이길 기대치 (0~1).

    mine/theirs 는 숨은 점수, power_ratio 는 **내 전력 / 상대 전력** (pvp.team_power,
    Lv.50 상한으로 잰 것). 둘을 곱해서(로짓으로는 더해서) 본다. 전력을 모르면 1.
    """
    try:
        r = float(power_ratio)
    except (TypeError, ValueError):
        r = 1.0
    if not r > 0:
        r = 1.0
    # 지나치게 벌어진 전력비는 자른다 (매칭은 25% 안에서만 붙인다). 안 자르면
    # 친구 배틀처럼 전력이 몇 배 차이 나는 값이 들어와도 넘치지 않는다.
    r = max(1e-3, min(1e3, r))
    return 1.0 / (1.0 + 10 ** ((theirs - mine) / 400.0) * r ** -POWER_K)


def rp_change(result, my_mmr, foe_mmr, streak, first_win, rp, peak, power_ratio=1.0):
    """한 판으로 움직일 RP. (새 RP, 변화량, 붙은 말들) 을 돌려준다.

    streak 은 **이 판 전의** 연승(+)/연패(-) 다. power_ratio 는 내 전력 / 상대 전력.
    시즌 4 까지: 약한 팀을 이기면 덜 받고, 약한 팀에게 지면 더 잃는다. 시즌 5: 연승 · 연패만 본다 (V5_*).
    """
    notes = []
    wb, ws, lb, ls = rp_bounds()
    if rules_v5():
        # 시즌 5: 연승 · 연패만 본다 (V5_* 의 설명). streak 은 이 판 전의 연승(+) / 연패(-)
        if result == "win":
            more = min(ws, max(0, streak))
            d = wb + more
            if more:
                notes.append("%d연승 +%d" % (streak + 1, more))
            if first_win:
                d += FIRST_WIN_RP
                notes.append("오늘 첫 승 +%d" % FIRST_WIN_RP)
        elif result == "lose":
            more = min(ls, max(0, -streak))
            d = -(lb + more)
            if more:
                notes.append("%d연패 -%d" % (-streak + 1, more))
        else:
            d = 0
        new = max(floor_rp(peak), rp + d)
        return new, new - rp, notes
    exp = expected(my_mmr, foe_mmr, power_ratio)
    if result == "win":
        d = wb + int(round(ws * (1.0 - exp)))
        if first_win:
            d += FIRST_WIN_RP
            notes.append("오늘 첫 승 +%d" % FIRST_WIN_RP)
    elif result == "lose":
        d = -(lb + int(round(ls * exp)))
        if streak <= -LOSS_GUARD:
            d = -int(round(abs(d) / 2.0))
            notes.append("연패 보호")
    else:
        d = 0
    new = max(floor_rp(peak), rp + d)
    return new, new - rp, notes


def seats(limit=1 + ELITE_SEATS):
    """지금 챔피언·사천왕 자리에 앉은 사람. {user_id: "champion"/"elite"}.

    마스터볼 안에서 RP 순. 마스터볼이 한 명도 없으면 자리는 비어 있다.
    """
    need = TIERS[-1][2]
    rows = db.q("SELECT user_id FROM rank_stat WHERE ranked=1 AND rp >= ?"
                " ORDER BY rp DESC, rating DESC, wins DESC LIMIT ?",
                (need, limit))
    out = {}
    for i, r in enumerate(rows):
        out[r["user_id"]] = "champion" if i == 0 else "elite"
    return out


def tier_for(row, seat_map):
    """rank_stat 행 하나의 지금 티어 (자리까지 본다)."""
    if row is None:
        return TIERS[0][0]
    seat = seat_map.get(row["user_id"])
    return seat or tier_of(row["rp"] or 0)


def tier_public(key):
    return {"tier": key, "tierKr": TIER_KR.get(key, key)}


# ---------------------------------------------------------------- 칭호 · 명패
def owned(uid):
    """가진 칭호와 명패."""
    rows = db.q("SELECT kind, rid, season, got_at FROM user_reward"
                " WHERE user_id=? ORDER BY got_at, rid", (uid,))
    titles, frames = [], []
    for r in rows:
        if r["kind"] == "title" and r["rid"] in TITLES:
            titles.append({"id": r["rid"], "name": TITLES[r["rid"]],
                           "season": r["season"]})
        elif r["kind"] == "frame" and r["rid"] in FRAMES:
            name, color = FRAMES[r["rid"]]
            frames.append({"id": r["rid"], "name": name, "color": color,
                           "season": r["season"]})
    return titles, frames


def grant(uid, kind, rid, season, equip_if_empty=True, now=None):
    """칭호나 명패를 준다. 이미 있으면 아무 일도 없다. 새로 받았으면 True.

    달고 있는 것이 없으면 받은 것을 바로 단다. 칭호가 새로 생긴 기능이라
    처음부터 비어 있던 자리다 - 누가 고른 것을 덮어쓰는 일은 없다.
    """
    table = TITLES if kind == "title" else FRAMES if kind == "frame" else None
    if table is None or rid not in table:
        return False
    cur = db.run("INSERT INTO user_reward (user_id, kind, rid, season, got_at)"
                 " VALUES (?,?,?,?,?) ON CONFLICT(user_id, kind, rid) DO NOTHING",
                 (uid, kind, rid, season, now or _now_iso()))
    got = getattr(cur, "rowcount", 1) > 0
    if equip_if_empty:
        col = "title" if kind == "title" else "frame"
        db.run("UPDATE users SET %s=? WHERE id=? AND %s IS NULL" % (col, col),
               (rid, uid))
    return got


def equip(uid, title=None, frame=None):
    """단다. None 은 그대로, "" 은 뗀다. 가진 것만 달 수 있다."""
    titles, frames = owned(uid)
    if title is not None:
        if title and title not in set(t["id"] for t in titles):
            raise ValueError("가지고 있지 않은 칭호입니다.")
        db.run("UPDATE users SET title=? WHERE id=?", (title or None, uid))
    if frame is not None:
        if frame and frame not in set(f["id"] for f in frames):
            raise ValueError("가지고 있지 않은 명패입니다.")
        db.run("UPDATE users SET frame=? WHERE id=?", (frame or None, uid))


def deco_map(ids):
    """이름 옆에 붙일 것 — 칭호·명패·티어. {user_id: {...}}.

    목록 화면(랭킹·친구)이 사람마다 따로 묻지 않게 한 번에 만든다.
    """
    ids = [int(i) for i in set(ids) if i is not None]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    users = dict((r["id"], r) for r in db.q(
        "SELECT id, title, frame FROM users WHERE id IN (%s)" % marks,
        tuple(ids)))
    stats = dict((r["user_id"], r) for r in db.q(
        "SELECT user_id, rp, ranked, games FROM rank_stat WHERE user_id IN (%s)"
        % marks, tuple(ids)))
    seat_map = seats()
    out = {}
    for uid in ids:
        u = users.get(uid)
        st = stats.get(uid)
        title = u["title"] if u is not None and "title" in u.keys() else None
        frame = u["frame"] if u is not None and "frame" in u.keys() else None
        d = {"title": TITLES.get(title) if title else None,
             "frame": frame if frame in FRAMES else None,
             "frameColor": FRAMES[frame][1] if frame in FRAMES else None,
             "rp": (st["rp"] or 0) if st else 0,
             "ranked": bool(st["ranked"]) if st else False}
        d.update(tier_public(tier_for(st, seat_map) if st else TIERS[0][0]))
        out[uid] = d
    return out


def deco(uid):
    return deco_map([uid]).get(int(uid), {})


# ---------------------------------------------------------------- 보여 줄 표
def _rp_public(wb, ws, lb, ls):
    """규칙 카드의 RP 칸. 시즌 5 는 'win' · 'lose' · 'lossGuard' 를 안 싣는다 - 2.0.2 까지의 앱은 'win' 이 있으면
    '(상대가 셀수록 더 오르고 덜 깎입니다)' 를, 'lossGuard' 가 있으면 '3연패 뒤에는 절반' 을 붙여 틀린 말이 된다.
    새 앱은 'streak' 을 읽는다 (ui_rank)."""
    if rules_v5():
        return {"streak": {"win": [wb, wb + ws], "lose": [lb, lb + ls], "max": ws},
                "firstWin": FIRST_WIN_RP}
    return {"win": [wb, wb + ws], "lose": [lb, lb + ls],
            "firstWin": FIRST_WIN_RP, "lossGuard": LOSS_GUARD, "powerK": POWER_K}


def double_rewards_public():
    """2:2 랭킹 화면에 적을 시즌 보상 (rules_public 의 rewards 와 같은 꼴). 전에는 1:1 의 표가 그대로 나갔다."""
    return [{"tier": t, "tierKr": TIER_KR[t], "title": TITLES[title], "frame": None, "frameColor": None,
             "shiny": 0, "egg": None, "items": [], "perks": []}
            for t, title, _frame, _n, _egg in S9_DOUBLE_REWARDS]


def rules_public():
    """랭킹 화면에 적을 규칙과 보상. 숫자는 여기 한 곳에만 둔다."""
    wb, ws, lb, ls = rp_bounds()
    return {
        "season": SEASON, "startsAt": SEASON_STARTS, "endsAt": SEASON_ENDS,
        "levelCap": LEVEL_CAP,
        "rankMin": {"count": RANK_MIN_COUNT, "level": RANK_MIN_LEVEL},
        "tiers": [{"tier": k, "tierKr": n, "rp": need} for k, n, need in TIERS]
                 + [{"tier": "elite", "tierKr": TIER_KR["elite"],
                     "seats": ELITE_SEATS},
                    {"tier": "champion", "tierKr": TIER_KR["champion"],
                     "seats": 1}],
        "safeRp": SAFE_RP,
        "rp": _rp_public(wb, ws, lb, ls),
        "rewards": [{"tier": t, "tierKr": TIER_KR[t],
                     "title": TITLES[title],
                     "frame": FRAMES[frame][0] if frame else None,
                     "frameColor": FRAMES[frame][1] if frame else None,
                     "shiny": n, "egg": EGG_KR.get(egg),
                     # 도구와 도구가 아닌 보상 (시즌 4 부터). 옛 클라이언트는 모르는 칸이라 안 그린다.
                     "items": _reward_items(t), "perks": list(S9_PERKS.get(t, ()))}
                    for t, title, frame, n, egg in S9_REWARDS],
    }


def _reward_items(tier):
    """그 자리에 더 주는 도구 [{id, kr, count}] (지금 시즌의 표 - S9_ITEMS)."""
    from . import items                 # 늦게 부른다 - items 가 선물을 줄 때 season 을 부른다
    out = []
    for item_id, n in S9_ITEMS.get(tier, ()):
        it = items.get(item_id) or {}
        out.append({"id": item_id, "kr": it.get("kr") or item_id, "count": int(n)})
    return out


def hall(season, limit=10):
    """지난 시즌 순위표 (명예의 전당)."""
    rows = db.q("SELECT * FROM season_result WHERE season=?"
                " ORDER BY rank LIMIT ?", (season, limit))
    return _hall_rows(season, rows)


def hall2(season, limit=10):
    """지난 시즌 2:2 랭크 순위표 (season_result2 - 시즌 7 부터). 시즌 7 은 보상이 없어 칭호 칸이 비어 있다."""
    rows = db.q("SELECT * FROM season_result2 WHERE season=?"
                " ORDER BY rank LIMIT ?", (season, limit))
    return _hall_rows(season, rows)


def _hall_rows(season, rows):
    # 시즌 2 부터는 RP 와 티어가 있다 (시즌 1 은 숨은 점수뿐이던 시즌이다).
    return [{"rank": r["rank"], "userId": r["user_id"], "name": r["name"],
             "rating": r["rating"], "games": r["games"], "wins": r["wins"],
             "losses": r["losses"],
             "rp": r["rp"] if season >= 2 else None,
             "tierKr": TIER_KR.get(r["tier"]) if season >= 2 and r["tier"] else None,
             "title": TITLES.get(r["title"]) if r["title"] else None}
            for r in rows]


def s1_reward_for(rank):
    for lo, hi, title, frame, n, egg in S1_REWARDS:
        if lo <= rank <= hi:
            return title, frame, n, egg
    return None, None, 0, None
