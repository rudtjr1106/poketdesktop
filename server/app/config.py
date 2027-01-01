# -*- coding: utf-8 -*-
"""환경변수 설정. 전부 기본값이 있어서 그냥 띄워도 돌아간다."""
import os

try:
    from common.version import VERSION
except ImportError:
    VERSION = "0.0.0"


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _float(name, default):
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _bool(name, default):
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DB_PATH = os.environ.get("POKET_DB", "/data/poket.db")

# ---- Turso (libSQL) ----
# 이게 있으면 SQLite 파일 대신 Turso 를 쓴다.
# Render 처럼 재시작하면 디스크가 날아가는 곳에서는 파일 DB 를 쓸 수 없다.
#   POKET_TURSO_URL   libsql://이름-계정.turso.io
#   POKET_TURSO_TOKEN turso db tokens create 로 만든 토큰
TURSO_URL = os.environ.get("POKET_TURSO_URL", "")
TURSO_TOKEN = os.environ.get("POKET_TURSO_TOKEN", "")
# 붙박이 복제본을 둘 로컬 경로. 읽기가 로컬에서 끝나 훨씬 빠르다.
# 비우면 매번 Turso 로 왕복한다(느리지만 디스크가 필요 없다).
TURSO_REPLICA = os.environ.get("POKET_TURSO_REPLICA", "")
POKEDEX_PATH = os.environ.get("POKET_POKEDEX", os.path.join(ROOT, "data", "pokedex.json"))

# ---- 계정 ----
TOKEN_DAYS = _int("POKET_TOKEN_DAYS", 30)
# 자동 로그인 때 IP 까지 확인할지. 도커 뒤에서는 실제 IP 가 안 보여서 자동으로 건너뛴다.
REQUIRE_IP = _bool("POKET_REQUIRE_IP", True)
# 리버스 프록시 뒤에 있을 때만 켠다. 켜면 X-Forwarded-For 를 믿는다.
TRUST_PROXY = _bool("POKET_TRUST_PROXY", False)
# Cloudflare 가 바로 앞에 있을 때만 켠다 (cf-connecting-ip 를 믿는다, auth.client_ip). 지금 운영은 Caddy 뿐이라 끈다.
TRUST_CF = _bool("POKET_TRUST_CF", False)
PW_ITERATIONS = _int("POKET_PW_ITERATIONS", 200000)
# 계정은 최대한 간단하게 — 닉네임 + 숫자 4자리.
# 4자리는 만 가지뿐이라 대신 로그인 시도 제한을 세게 건다.
MIN_USERNAME = 2
MAX_USERNAME = 12
PIN_DIGITS = _int("POKET_PIN_DIGITS", 4)
MIN_PASSWORD = PIN_DIGITS

# ---- 게임 규칙 ----
# 데리고 다니는 포켓몬 수. 이 숫자가 곧 바탕화면에 나오는 수이기도 하다.
# 넘치면 PC 박스로 들어간다.
MAX_PARTY = _int("POKET_MAX_PARTY", 6)
# 랜덤 배틀을 한 판 걸고 다음 판을 걸기까지 (초). 1.4.1 부터 30초였다가 2.1.1 에 없앴다 (사용자 결정 11/04).
# 0 이면 쿨타임이 없다 (pvp.random_cooldown_left). 다시 켜려면 .env 에 POKET_RANDOM_COOLDOWN_SEC 를 넣는다.
# 하루 20판(점수판) · 같은 상대 30분(PAIR_COOLDOWN_MIN)은 그대로다.
RANDOM_COOLDOWN_SEC = _int("POKET_RANDOM_COOLDOWN_SEC", 0)
MAX_DESKTOP = MAX_PARTY

# PC 박스. 한 박스에 몇 마리, 박스는 몇 개까지.
# 30 x 32 = 960마리로 본가와 같게 잡았다가, 2.5.9 에 48개(1440마리)로 늘렸다 (11/27 게시판 #1015 댕댕킴 - 특성 ·
# 성격을 고르려면 많이 잡아야 하는데 캡슐 · 민트가 없다. 그때 900마리를 넘긴 사람이 둘). 박스 고르기 · 옮기기
# 메뉴는 그 앱부터 굴러간다 (ui_common.ScrollMenu) - 앱을 먼저 내고 서버를 올린다.
# 2.7.6 에 60개(1800마리)로 (12/29 게시판 #1426 오소잉 - 미진화 개체부터 모은다. 그때 1000마리를 넘긴 사람이 열둘,
# 가장 많은 사람이 1356마리).
BOX_SIZE = _int("POKET_BOX_SIZE", 30)
BOX_COUNT = _int("POKET_BOX_COUNT", 60)
# 보유 상한. 이만큼 가지면 풀숲이 돋지 않는다 (main.wild_state).
# **박스 용량과 같게 둔다.** 박스가 생기기 전의 300 이 남아 있어서, 300마리를 채운 사람은
# 박스가 스물두 개 비어 있는데도 풀숲이 돋지 않았다 (제보: 빡 규·WhiteSna, 2026-10-07).
MAX_BOX = _int("POKET_MAX_BOX", BOX_SIZE * BOX_COUNT)
# 야생 레벨은 파티 수준을 따라간다.
# 고정해두면 시작하자마자 도저히 못 이기는 상대를 만나 재미가 없다.
WILD_MIN_LEVEL = _int("POKET_WILD_MIN_LEVEL", 2)      # 절대 하한
WILD_MAX_LEVEL = _int("POKET_WILD_MAX_LEVEL", 100)     # 절대 상한
# 종족값 상한 = 이 값 + 선두 레벨 * 계수.
# 레벨 5 짜리 야생인데 종족값 600 이 나오면 스타팅이 손도 못 쓰고 진다.
WILD_BST_BASE = _int("POKET_WILD_BST_BASE", 330)
WILD_BST_PER_LEVEL = _int("POKET_WILD_BST_PER_LEVEL", 8)
SHINY_RATE = _int("POKET_SHINY_RATE", 4096)

# ---- 배틀 ----
BATTLE_TTL = _int("POKET_BATTLE_TTL", 900)        # 배틀이 방치되면 정리되는 시간(초)
EXP_SHARE = _bool("POKET_EXP_SHARE", True)        # 학습장치: 파티 전원이 경험치를 받는다
EXP_SHARE_RATE = _int("POKET_EXP_SHARE_RATE", 50)  # 참가 안 한 포켓몬이 받는 비율(%)
# 야생 포켓몬을 **잡았을 때** 받는 경험치 (쓰러뜨렸을 때의 몇 배, 1.8.1).
# 그동안 잡으면 경험치가 없어서, 키우려면 잡지 말고 쓰러뜨려야 했다.
CATCH_EXP_RATE = _float("POKET_CATCH_EXP_RATE", 0.5)

# ---- 야생 조우 ----
# 풀숲이 돋아나기까지 걸리는 시간 (초). 이 사이에서 무작위로 정해진다.
WILD_COOLDOWN_MIN = _int("POKET_WILD_COOLDOWN_MIN", 300)    # 5분
WILD_COOLDOWN_MAX = _int("POKET_WILD_COOLDOWN_MAX", 420)    # 7분
GRASS_TTL = _int("POKET_GRASS_TTL", 90)     # 풀숲이 저절로 사라지기까지 (초)
WILD_TTL = _int("POKET_WILD_TTL", 60)       # 야생 포켓몬이 도망가기까지 (초)
# 풀숲을 놓쳤을 때 다시 돋아나기까지 (조금 짧게)
MISS_COOLDOWN = _int("POKET_MISS_COOLDOWN", 150)

# 테스트용 뒷문 둘. **기본값은 꺼짐이다.**
# 예전에는 경험치 주입이 기본으로 열려 있어서, 배포 설정이 0 으로 덮어
# 주는 데만 의존하고 있었다. 그 설정을 빠뜨린 곳에 올리면 그대로 열린다.
# 이런 건 기본이 잠겨 있고 필요한 쪽에서 여는 게 맞다.
ALLOW_ADD_EXP = _bool("POKET_ALLOW_ADD_EXP", False)

# 오류 기록을 읽을 수 있는 열쇠. 비어 있으면 그 경로가 아예 없다.
# 개수는 /api/health 로 누구나 보지만, 역추적은 서버 안쪽 구조를 드러내므로
# 이 열쇠를 아는 사람만 본다.
ADMIN_KEY = os.environ.get("POKET_ADMIN_KEY", "")

# 게시판에 공지를 쓰고 남의 글을 지울 수 있는 닉네임들 (쉼표로 나눈다).
# 닉네임은 계정마다 하나뿐이라 이름으로 정해도 남이 차지할 수 없다.
# 운영 서버는 deploy/.env 의 POKET_BOARD_ADMINS 로 정한다 (docker-compose.prod.yml 이 넘겨 준다).
# **이름이 정확히 같아야 한다** ('지우' 를 넣어도 '한지우' 는 운영자가 아니다).
BOARD_ADMINS = tuple(x.strip() for x in
                     os.environ.get("POKET_BOARD_ADMINS", "나여조경석").split(",")
                     if x.strip())

# 랭크(1:1 · 2:2)에 안 나오는 닉네임들 (쉼표로 나눈다, pvp.hidden_ids). 상대 · 짝으로 안 뽑고 스스로 걸지도 못한다.
# 게시판 운영자 명단과 **따로다** (12/01 사용자 "나여조경석만") - 운영 서버의 명단에는 랭크를 하는 '지우' 도 있다.
# 운영 도구로 포켓몬을 넣은 계정을 여기에 둔다. 이름이 정확히 같아야 한다.
RANK_HIDDEN = tuple(x.strip() for x in
                    os.environ.get("POKET_RANK_HIDDEN", "나여조경석").split(",")
                    if x.strip())

# ---------------------------------------------------------------- 이벤트
# 50명 기념. 업데이트 뒤 **처음 돋는 풀숲**에 이 종이 숨어 있다.
#
# 기간이 없다. 앞으로 가입하는 사람도 첫 풀숲에서 만나므로, 성격이
# '기념' 이라기보다 **가입 선물**에 가깝다. 그렇게 하기로 정했다.
EVENT_SPECIES = os.environ.get("POKET_EVENT_SPECIES", "SHAYMIN")

# 레벨은 고정. roll_wild 를 안 거치므로 종족값 상한(330 + 레벨x8)에
# 걸리지 않는다 - 그냥 굴리면 파티 최저 레벨 34 이상인 사람만 만난다.
EVENT_LEVEL = _int("POKET_EVENT_LEVEL", 30)

# 이벤트 볼. **이걸 가진 사람에게만 이벤트 풀숲이 돋는다.**
#
# 운영자가 선물로 넣어 준 사람 = 이벤트 대상이다. 따로 명단을 두지
# 않는 이유가 그것이다 - 볼을 준 것 자체가 명단이라, 둘이 어긋날 수 없다.
EVENT_BALL = os.environ.get("POKET_EVENT_BALL", "FLOWERBALL")

# 그냥 놀다가 만날 확률. **이벤트 볼이 없는 모든 사람에게 해당한다** -
# 새로 가입한 사람도, 이미 잡은 사람도 이 확률로 만난다.
#
# 이 종은 이벤트가 끝나도 게임에 계속 남는다. 다만 아주 귀하다.
#
# 조우가 5~7분에 한 번(평균 6분)이라 하루 8시간 켜 두면 주 560회다.
# 0.2% 면 주 1.1회 - "일주일에 한 번" 쯤이다. 종일 켜 두는 사람은
# 주 서너 번이 된다.
EVENT_RESPAWN = _float("POKET_EVENT_RESPAWN", 0.002)

# 할로윈 (10/31 하루, app/halloween.py). 날짜는 **한국시간(KST)**, 둘 다 그날을 포함한다.
# 고스트 타입 종의 야생 가중치를 GHOST_MULT 배로 - 평소 출현의 5% 쯤이 고스트라 8배면 30% 쯤이 된다.
# 이상한사탕은 드랍표 가중치를 CANDY_MULT 배로 - 도구가 떨어질 때 0.2% 이던 것이 2% 쯤이 된다.
# 표(items.json)는 그대로 두고 굴릴 때만 곱한다 - 탐험이 같은 표를 읽는다.
HALLOWEEN_START = os.environ.get("POKET_HALLOWEEN_START", "2026-10-31")
HALLOWEEN_END = os.environ.get("POKET_HALLOWEEN_END", "2026-10-31")
HALLOWEEN_GHOST_MULT = _int("POKET_HALLOWEEN_GHOST_MULT", 8)
HALLOWEEN_CANDY_MULT = _int("POKET_HALLOWEEN_CANDY_MULT", 10)

# 조우 간격을 무시하고 풀숲을 바로 돋울지. 테스트에서만 쓴다.
# 이게 없으면 야생이 걸린 테스트를 돌릴 수가 없다(첫 조우까지 기다려야 한다).
# 운영에서 열리면 5~7분 간격이 아무 의미가 없어진다.
ALLOW_FORCE_WILD = _bool("POKET_ALLOW_FORCE_WILD", False)

# 서버가 뜬 뒤 빠진 도트를 뒤에서 미리 받아둘지.
# 처음 며칠은 이걸 켜두면 "그림이 안 뜨는" 일이 거의 없어진다.
WARM_SPRITES = _bool("POKET_WARM_SPRITES", True)

# ---- 관장 도전 ----
GYMS_PATH = os.environ.get("POKET_GYMS", os.path.join(ROOT, "data", "gyms.json"))
KOREA_MAP_PATH = os.environ.get("POKET_KOREA_MAP", os.path.join(ROOT, "data", "korea_map.json"))
# 악당 조직 표 (시즌 4, tools/build_villains.py). 간부의 팀은 gyms.json 의 것을 쓴다.
VILLAINS_PATH = os.environ.get("POKET_VILLAINS", os.path.join(ROOT, "data", "villains.json"))
# 낚시 (시즌 7, fishing.py) - fishing.is_open 이 부를 때마다 season.SEASON 과 견준다.
# 열리기 전에는 풀숲 표도 지금 그대로다 (fishing.grass_exclude). 시험 서버 · 로컬은 POKET_FISH_FROM=6 으로 미리 연다.
FISH_FROM = _int("POKET_FISH_FROM", 7)
# 낚시 시간 (초). 입질 시각은 서버만 안다 - 앱에는 '지금 입질' 만 간다 (짧게 나올 때까지 던졌다 거두기를 막는다).
FISH_BITE_MIN = _int("POKET_FISH_BITE_MIN", 180)            # 던지고 입질까지 3~8분
FISH_BITE_MAX = _int("POKET_FISH_BITE_MAX", 480)
FISH_BAIT_MIN = _int("POKET_FISH_BAIT_MIN", 90)             # 미끼를 달면 1.5~4분
FISH_BAIT_MAX = _int("POKET_FISH_BAIT_MAX", 240)
FISH_NIBBLE_MIN = _float("POKET_FISH_NIBBLE_MIN", 3.0)      # 콕콕 (이때 누르면 경고, 두 번이면 헛챔질)
FISH_NIBBLE_MAX = _float("POKET_FISH_NIBBLE_MAX", 5.0)
FISH_STRIKE = _float("POKET_FISH_STRIKE", 30.0)             # 쭉 (이 안에 누르면 챔질)
FISH_GRACE = _float("POKET_FISH_GRACE", 5.0)                # 쭉 뒤 서버 여유 (요청이 오는 사이) - 앱에는 빼고 보낸다
FISH_PERFECT = _float("POKET_FISH_PERFECT", 2.5)            # 쭉 하고 이 안이면 완벽한 챔질 (대물 확률 +4%)
FISH_HOLD = _int("POKET_FISH_HOLD", 150)                    # 입질이 이만큼 안으로 다가오면 풀숲을 미룬다
FISH_HOLD_LATE = _int("POKET_FISH_HOLD_LATE", 120)          # 입질 시각이 이만큼 지나도 아무도 안 열면 풀숲을 다시 돋운다
FISH_PUSH = _bool("POKET_FISH_PUSH", True)                  # 입질 준비 알림 스레드 (5초마다)
# 열매 텃밭 (시즌 7, garden.py) - 낚시와 같이 garden.is_open 이 부를 때마다 season.SEASON 과 견준다. 로컬은 POKET_GARDEN_FROM=6.
GARDEN_FROM = _int("POKET_GARDEN_FROM", 7)
GARDEN_SCALE = _float("POKET_GARDEN_SCALE", 1.0)            # 자라는 시간에 곱한다 (로컬 시험 0.01 = 4시간이 2.4분)
# 하루(KST)에 거두는 열매 천장. 씨앗을 빼면 하루 15~17개 = 팔면 약 8,000원 - 도구 탐험 '1만 원 안쪽' 선 아래 (설계 수치)
GARDEN_CAP = _int("POKET_GARDEN_CAP", 20)
FEED_GAIN = _int("POKET_FEED_GAIN", 10)                     # 열매 먹이기 친밀도 (하루 한 번 - 걷기 하루 8시간의 약 0.4배)
# 숨바꼭질 (시즌 7, main._make_grass) - 낚시와 같이 부를 때마다 season.SEASON 과 견준다 (main._hide_open). 열리기 전에는
# 앱이 hide=1 을 보내도 무시하고 풀숲은 바이트 단위로 지금과 같다. 로컬 시험은 POKET_HIDE_FROM=6 · POKET_HIDE_CHANCE=1.0.
HIDE_FROM = _int("POKET_HIDE_FROM", 7)
# 2:2 랭크 (시즌 7, pvp2.py) - 1:1 랭크와 따로 세는 더블 랭크. 부를 때마다 season.SEASON 과 견준다 (pvp2.is_open).
# 로컬 시험은 POKET_DOUBLE_RANK_FROM=6.
DOUBLE_RANK_FROM = _int("POKET_DOUBLE_RANK_FROM", 7)
# 2:2 랭크를 한 사람 대 한 사람(자기 포켓몬 6마리)으로 (시즌 8, pvp2.solo) - 그 전(시즌 7)은 네 사람 · 사람마다 4마리.
# 부를 때마다 season.SEASON 과 견준다. 로컬 시험은 POKET_DOUBLE_SOLO_FROM=7.
DOUBLE_SOLO_FROM = _int("POKET_DOUBLE_SOLO_FROM", 8)
# 풀숲 차례마다 숨길 확률. 부지런히 잡는 사람의 풀숲은 약 400초마다 = 8시간 72번 x 0.042 ≈ 3번
# (11/27 사용자: "하루 8시간에 3번 나오는 확률로"). 앱이 '지금 보여 줄 수 있다'(hide=1) 고 할 때만 굴린다.
HIDE_CHANCE = _float("POKET_HIDE_CHANCE", 0.042)
HIDE_TTL = _int("POKET_HIDE_TTL", 240)                      # 숨은 포켓몬이 못 찾고 사라지기까지 (초) - 풀숲 90초보다 길다
HIDE_MISS_NEXT = 10                                          # 못 찾고 만료되면 다음 풀숲까지 (초) - 오래 숨어 있던 시간을 메운다
# 공개 전 '도망'(놓아주기)이 진짜 만료로 치는 여유 (초). 이보다 이르게 놓아주면 짧은 간격(MISS_COOLDOWN · HIDE_MISS_NEXT)을
# 주지 않고 보통 간격 - 스크립트가 풀숲을 버려 가며 숨은 포켓몬만 골라 받지 못하게. 정직한 앱은 만료 + 1초 뒤에 부른다
# (wild_ui.on_expired) - 서버가 준 남은 초(expiresIn)를 정수로 끊어 보내는 1초 남짓을 넉넉히 덮는다.
MISS_SLACK = 5
# 게시판 이미지 (버전 2). DB 에 넣지 않고 파일로 둔다 - DB 가 커지면 백업이 무거워진다 (10/28 3GB 사고).
# 운영은 /data 볼륨(DB · 도트 캐시와 같은 곳)에 남는다.
BOARD_IMG_DIR = os.environ.get("POKET_BOARD_IMG_DIR", "/data/board_img")
# 아르케의 여섯 봉인 (2.4.0) 비공개 자료 - secrets.json · pages/ · img/. **저장소 밖, 운영 볼륨에만** 둔다 (수수께끼 · 정답).
# 없으면 이벤트는 '준비 중' 으로만 보이고 아무것도 깨지지 않는다 (arche.py). 시작 날은 POKET_ARCHE_START (common/arche.py).
ARCHE_DIR = os.environ.get("POKET_ARCHE_DIR", "/data/arche")
TRAINER_SPRITE_DIR = os.environ.get("POKET_TRAINER_SPRITES",
                                    os.path.join(ROOT, "data", "trainer_sprites"))
# 처음 이기면 레벨 x 50원 (Lv.20 1,000원 ~ Lv.100 5,000원). 원작 상금 느낌.
# 다시 이기면 레벨 x 5원을 **하루 한 번** 준다. 약한 곳을 돌며 돈을 찍어
# 내는 것을 막으면서도, 다시 붙을 이유는 남긴다.
GYM_PRIZE_PER_LEVEL = _int("POKET_GYM_PRIZE_PER_LEVEL", 50)
GYM_REPEAT_PER_LEVEL = _int("POKET_GYM_REPEAT_PER_LEVEL", 5)
# 손을 놓고 이만큼 지나면 판을 접는다(초). 앱을 끄고 사라져도 판이 영원히
# 남아 새 도전을 막지 않게.
GYM_BATTLE_TTL = _int("POKET_GYM_BATTLE_TTL", 3600)
# 끝난 배틀(관장 gym_battle · 야생 battle)을 며칠 남겨 둘지 (housekeep.py, 10/28).
# 관장 판 하나가 끝나도 상태 전체(~18KB)를 들고 있어서 하루 7천 판이면 130MB 씩 쌓였다.
# 제보가 오면 그 판을 들여다보므로 바로 지우지는 않는다.
BATTLE_KEEP_DAYS = _int("POKET_BATTLE_KEEP_DAYS", 3)
HOUSEKEEP = _bool("POKET_HOUSEKEEP", True)          # 한 시간마다 도는 정리 (테스트에서 끈다)
STATS_SAMPLE = _bool("POKET_STATS_SAMPLE", True)    # 1분마다 접속자 수를 세어 최대 동시 접속을 적는다 (stats.py, 테스트에서 끈다)
# 경험치 배율. 원작 트레이너전은 야생의 1.5배지만, 여기서는 여섯 마리를 연달아
# 잡는 판이라 레벨이 너무 빨리 올랐다. 1.5 -> 1.2 (1.3.0 배포 뒤) -> 1.0 (1.3.2 배포 뒤,
# 야생과 같다).
GYM_EXP_RATE = _float("POKET_GYM_EXP_RATE", 1.0)

# ---- 도구 / 돈 ----
ITEMS_PATH = os.environ.get("POKET_ITEMS", os.path.join(ROOT, "data", "items.json"))
MONEY_START = _int("POKET_MONEY_START", 3000)     # 처음 주는 돈
# 야생을 **잡으면** 도구가 하나 떨어진다.
# 잡을 때마다 무조건 주면 도구가 너무 쉽게 쌓인다. 재보니 조우가 시간당
# 열 번쯤이고 드랍 하나의 평균 판매가가 855원이라, 잡기만 해도 시간당
# 8,500원(몬스터볼 42개어치)이 들어왔다.
# 잡으면 포켓몬이라는 보상이 이미 있으므로, 이기는 쪽(0.45)보다 낮게 둔다.
DROP_ON_CATCH = _float("POKET_DROP_ON_CATCH", 0.30)
# 배틀에서 **쓰러뜨려도** 떨어진다. 볼이 떨어져 아무것도 못 하는 상황을
# 막으려고 둔다 — 볼이 0개여도 배틀로는 다시 일어설 수 있어야 한다.
DROP_ON_WIN = _float("POKET_DROP_ON_WIN", 0.45)
# 이로치는 기념이니 좋은 것을 준다 (가중치가 낮은 쪽에서 다시 뽑는다).
DROP_SHINY_BONUS = _int("POKET_DROP_SHINY_BONUS", 3)
SELL_RATE = _float("POKET_SELL_RATE", 0.5)
# 기술 떠올리기 한 번 값. 본가 9세대는 공짜지만 여기서는 돈을 쓸 곳으로 둔다.
# 이상한사탕(10,000원)의 절반. 레벨업 때 자리가 없어 못 배운 기술(pending)은
# 이미 받을 몫이라 안 받는다.
REMEMBER_COST = _int("POKET_REMEMBER_COST", 5000)

# ---- 노력치 / 개체값 ----
EV_STAT_MAX = _int("POKET_EV_STAT_MAX", 252)      # 6세대 이후 기준
EV_TOTAL_MAX = _int("POKET_EV_TOTAL_MAX", 510)
EV_SHARE = _bool("POKET_EV_SHARE", True)          # 학습장치가 노력치도 나눠줄지
# 하이퍼트레이닝(병뚜껑) 을 쓸 수 있는 최소 레벨.
# 본가 9세대가 50 이다. 100 은 이 게임 속도로는 도달이 어렵다.
HYPER_MIN_LEVEL = _int("POKET_HYPER_MIN_LEVEL", 50)

# ---- 진화 ----
EVOLVE_AUTO = _bool("POKET_EVOLVE_AUTO", True)    # 조건이 되면 바로 진화

# ---- 몬스터볼 ----
# 수급 방식은 나중에 정하기로 하고, 지금은 가입 시 이만큼 준다.
BALLS_START = _int("POKET_BALLS_START", 10)

# ---- 스타팅 포켓몬 (1~9세대 어태커 3마리씩) ----
STARTERS = [
    (1, "BULBASAUR", "CHARMANDER", "SQUIRTLE"),
    (2, "CHIKORITA", "CYNDAQUIL", "TOTODILE"),
    (3, "TREECKO", "TORCHIC", "MUDKIP"),
    (4, "TURTWIG", "CHIMCHAR", "PIPLUP"),
    (5, "SNIVY", "TEPIG", "OSHAWOTT"),
    (6, "CHESPIN", "FENNEKIN", "FROAKIE"),
    (7, "ROWLET", "LITTEN", "POPPLIO"),
    (8, "GROOKEY", "SCORBUNNY", "SOBBLE"),
    (9, "SPRIGATITO", "FUECOCO", "QUAXLY"),
]
STARTER_SET = set(x for row in STARTERS for x in row[1:])
STARTER_LEVEL = _int("POKET_STARTER_LEVEL", 5)


# ---------------------------------------------------------------- 레이드
# 전설·환상 레이드 (1.5.0). 정해진 시간에 3~6인이 모여 보스를 잡고,
# 성공하면 **그 보스의 알**을 받는다. 알 종류가 무작위인 시즌 보상과 달리
# 무엇이 나올지 알고 들어간다.
#
# 날짜·시각은 전부 **한국시간(KST)** 이다. 서버는 도커 안이라 UTC 로 돌고
# pvp 의 하루 계산도 UTC 지만, 이벤트는 사람이 모이는 시각이 전부라
# 여기서는 KST 로 잰다 (raid.kst_now).
RAID_START = os.environ.get("POKET_RAID_START", "2026-09-22")   # 이날부터 (포함)
RAID_END = os.environ.get("POKET_RAID_END", "2026-10-06")       # 이날까지 (포함)
# 하루에 여는 회차 (KST 시각). 운영 자료상 11시가 가장 붐비고, 21시는
# 저녁에 오는 사람을 위한 자리다.
RAID_HOURS = tuple(int(x) for x in
                   os.environ.get("POKET_RAID_HOURS", "11,21").split(",") if x.strip())
RAID_OPEN_SEC = _int("POKET_RAID_OPEN_SEC", 300)      # 정각 몇 초 전부터 모이나 (5분)
RAID_GRACE_SEC = _int("POKET_RAID_GRACE_SEC", 120)    # 정각에 모자라면 더 기다리는 시간 (2분)
RAID_REVEAL_SEC = _int("POKET_RAID_REVEAL_SEC", 3600)  # 보스를 미리 알리는 시간 (1시간 전)

RAID_MIN_PLAYERS = _int("POKET_RAID_MIN_PLAYERS", 3)
RAID_MAX_PLAYERS = _int("POKET_RAID_MAX_PLAYERS", 6)
RAID_MIN_PARTY = _int("POKET_RAID_MIN_PARTY", 2)      # 데리고 와야 하는 최소 마릿수

# 레벨은 **전원 같게 맞춘다** (raid_battle.leveled). 높은 쪽은 내리고 낮은
# 쪽은 올린다 - Lv.30 과 Lv.100 이 한 방에 서는 판이라, 안 맞추면 낮은 쪽이
# 한 대에 쓰러져 구경만 한다. 개체값·노력치·성격·도구·기술은 그대로라
# 잘 키운 사람이 여전히 세다.
RAID_TEAM_LEVEL = _int("POKET_RAID_TEAM_LEVEL", 50)
RAID_BOSS_LEVEL = _int("POKET_RAID_BOSS_LEVEL", 62)
# 보스 노력치 (능력마다). 참가자는 자기 노력치 510 을 다 들고 온다.
# **기준 두 개를 같이 맞춘다 - 잘 키운 파티(6V + 252 + 지닌 도구) 85%,
# 평균쯤 되는 팀 70%.** 유저가 '성능 좋은 애들을 너무 쉽게 깨면 안 된다' 고
# 정한 값이다.
#
# 예전 값(Lv.60 / 노력치 96 / 체력 2.0+1.6xN)은 잘 키운 파티가 94% 로 거의
# 안 졌다. 운영도 첫 나흘 8판 8승이었다. tools/sim_raid.py 인원당 300판:
#
#   보스        6V+생명의구슬 3/4/5/6인  평균    실제 운영 팀 3/4/5/6인  평균
#   Lv.60 ev96   88  92  96  99  94%          68  70  85  87  78%   <- 예전
#   Lv.62 ev192  87  80  86  93  86%          60  67  73  80  70%   <- 이것
#   Lv.60 ev252  84  80  86  93  86%          57  65  71  78  68%
#   Lv.63 ev192  82  78  87  91  84%          57  59  67  79  66%
#
# '실제 운영 팀' 은 레이드에 실제로 온 45명의 파티 그대로다 (개체값 평균
# 71%, 노력치 351/510, 도구 착용 75%). 이 사람들이 '평균쯤 되는 팀'이다.
#
# **재는 쪽이 중요하다.** sim_gym.trained_team 은 개체값을 안 굴려 평균 15 쯤
# 나온다 - 기준이 되는 6V 파티를 재려면 tools/sim_raid.py --perfect 를 쓴다.
RAID_BOSS_EV = _int("POKET_RAID_BOSS_EV", 192)
# 보스 체력 배율 = 기본 + 사람당. **기본을 0 으로 두고 사람 수에 비례시킨다.**
# 2.0+1.6xN 은 3인(6.8배)이 6인(11.6배)보다 1인당 체력을 많이 져서, 적은
# 인원만 라운드 초과로 지고 있었다. 0+2.0xN 은 1인당 똑같이 2.0 배다.
RAID_HP_BASE = _float("POKET_RAID_HP_BASE", 0.0)
RAID_HP_PER = _float("POKET_RAID_HP_PER", 2.0)
# 이 안에 못 잡으면 실패. **15 는 단단한 보스에게 너무 짧았다.**
# 2026-09-26 21시 디아루가(강철·드래곤, 격투·땅만 2배)에서 두 방이 모두
# 시간 초과로 졌다 - 5인 방은 보스 체력 2440 중 2172(89%)를 깎고 끝났다.
# 진 판을 보면 전멸이 아니라 거의 전부 라운드 소진이다(디아루가 5인 66%).
#
# tools/sim_raid.py · 실제 운영 팀 기준 5인 승률:
#
#   보스          15R    20R
#   디아루가        36%    59%
#   무한다이노       33%    63%
#   칠색조         45%    64%
#   테라파고스       75%    95%
#   비크티니       100%   100%   <- 쉬운 보스는 어차피 10라운드 안에 끝난다
#
# 단단한 보스만 올라가고 쉬운 보스는 그대로다. 한 라운드가 25초라
# 판이 최대 2분쯤 길어진다.
RAID_ROUNDS = _int("POKET_RAID_ROUNDS", 20)
RAID_DOUBLE_FROM = _int("POKET_RAID_DOUBLE_FROM", 4)  # 몇 명부터 보스가 두 번 움직이나
RAID_ROUND_SEC = _int("POKET_RAID_ROUND_SEC", 25)     # 한 라운드 고르는 시간
RAID_TTL = _int("POKET_RAID_TTL", 1800)               # 아무도 안 오면 판을 접는다
# 끝난 판의 결과를 '아직 안 봤다' 며 들고 있는 시간. 이보다 오래된 결과는 화면에
# 다시 내밀지 않는다 (지난 레이드 목록에서는 계속 볼 수 있다).
RAID_RESULT_KEEP = _int("POKET_RAID_RESULT_KEEP", 3600)

# 보상. 알은 **확률**이다 - 참가 횟수를 막지 않는 대신 이걸로 조절한다.
# 3개 상한을 두면 사흘이면 다 채운 사람이 안 와서 3인이 안 모인다.
RAID_EGG_CHANCE = _float("POKET_RAID_EGG_CHANCE", 0.7)
RAID_PRIZE = _int("POKET_RAID_PRIZE", 3000)           # 이기면 전원
RAID_FAIL_PRIZE = _int("POKET_RAID_FAIL_PRIZE", 500)  # 져도 준다
RAID_TOP_PRIZE = (3000, 2000, 1000)                   # 기여 1~3위 덤


# ---------------------------------------------------------------- 시간의 균열 (시즌 8)
# 실시간 게이지 레이드 (rift.py · 엔진 common/rift_battle.py, 설계 design-notes/2026-12-13-rift-raid.md).
# 시즌 문: season.SEASON >= RIFT_FROM 이고 날짜 창 안. 로컬 시험은 POKET_RIFT_FROM=7 · POKET_RIFT_START 를 오늘로.
RIFT_FROM = _int("POKET_RIFT_FROM", 8)
# 첫 균열이 열리는 날 (KST 00:00). 나머지 일정(열림 · 이벤트 끝)은 이 날에서 센다 - 이 값 하나로 통째로 민다.
RIFT_START = os.environ.get("POKET_RIFT_START", "2026-12-16")
RIFT_EVERY = _int("POKET_RIFT_EVERY", 2)                     # 균열이 이 날수마다 하나씩 열린다
RIFT_DAYS = _int("POKET_RIFT_DAYS", 15)                      # 이벤트 길이 (12/16 00:00 ~ 12/31 00:00)
# 균열 칸 수 (12/13 사용자: "2일에 1번 즉 7~8마리 ... 전설도 패턴도 랜덤"). 칸이 열리는 순간 서버가 후보 중 하나를 뽑는다.
RIFT_SLOTS = _int("POKET_RIFT_SLOTS", 8)
# 뽑기 대신 이 차례(도감 번호, 쉼표)로 연다 - 검사 · 로컬 시험용. 운영에서는 비워 둔다 (그래야 아무도 모른다).
RIFT_ORDER = os.environ.get("POKET_RIFT_ORDER", "")
# 집결 시각 (KST 시) · 길이 (분). ★4 · ★5 는 이 창에서만 열린다 (4명이 다 차야).
# 집결 시각 (시). 12/17 게시판 - 점심 12시가 가혹하다는 말에 11시 · 21시로 (사용자 12/17)
RIFT_RALLY = tuple(int(x) for x in os.environ.get("POKET_RIFT_RALLY", "11,21").split(",") if x.strip())
RIFT_RALLY_MIN = _int("POKET_RIFT_RALLY_MIN", 60)
# 비공개 자료 (rift.json - 소금 · 전설마다 패턴 · 날마다 기운 · 관측소 글). **저장소 밖, 운영 볼륨에만.**
# 없거나 깨졌으면 이벤트는 '준비 중' 으로만 보인다 (500 아님).
RIFT_DIR = os.environ.get("POKET_RIFT_DIR", "/data/rift")
RIFT_MIN_PLAYERS = _int("POKET_RIFT_MIN_PLAYERS", 2)
RIFT_MAX_PLAYERS = _int("POKET_RIFT_MAX_PLAYERS", 4)
RIFT_QUEUE_WAIT = _int("POKET_RIFT_QUEUE_WAIT", 60)          # 대기열에 2명이 모이면 이만큼(초) 더 기다렸다 연다
# 대기열에서 이만큼(초) 아무 소식이 없으면 (소켓도 안 붙어 있고 요청도 없으면) 뺀다 - 꺼진 앱이 판에 끌려 들어가지 않게
RIFT_QUEUE_STALE = _int("POKET_RIFT_QUEUE_STALE", 45)
RIFT_LOBBY_TTL = _int("POKET_RIFT_LOBBY_TTL", 1800)          # 코드 방 대기실을 아무도 안 건드리면 접는다 (초)
RIFT_KEEP = _int("POKET_RIFT_KEEP", 600)                     # 끝난 판을 결과 보기용으로 메모리에 들고 있는 시간 (초)
RIFT_TEAM_LEVEL = _int("POKET_RIFT_TEAM_LEVEL", 50)          # 팀은 전원 이 레벨로 맞춘다 (raid_battle.leveled)
RIFT_TEAM_MAX = 3
# 보스 레벨 ★1~★5 (비공개 자료의 전설 level 이 있으면 그것). 노력치는 지금 레이드의 보스와 같은 값.
RIFT_BOSS_LEVELS = tuple(int(x) for x in os.environ.get("POKET_RIFT_BOSS_LEVELS", "60,63,66,70,74").split(",")
                         if x.strip())
RIFT_BOSS_EV = _int("POKET_RIFT_BOSS_EV", 192)
# 잡기: 쓰러뜨린 뒤 던지는 볼이라 체력은 이 비율로 친다 (몬스터볼 약 24% · 하이퍼볼 약 41% - 바닥 포획률 45).
RIFT_CATCH_HP = _float("POKET_RIFT_CATCH_HP", 0.2)
RIFT_CATCH_GRACE_DAYS = _int("POKET_RIFT_CATCH_GRACE_DAYS", 1)   # 이벤트가 끝나도 이만큼 잡기 권리를 쓸 수 있다
RIFT_POST_FROM_STAR = _int("POKET_RIFT_POST_FROM_STAR", 1)      # 이 ★ 부터 첫 클리어를 게시판에 알린다
RIFT_CLOCK = _bool("POKET_RIFT_CLOCK", True)                    # 판을 미는 시계 스레드 (검사에서 끈다)
RIFT_TICK = _float("POKET_RIFT_TICK", 0.1)                      # 시계 간격 (초) - 10Hz
RIFT_SYNC_SEC = _float("POKET_RIFT_SYNC_SEC", 1.0)              # 이만큼마다 판 전체 모습(sync)을 민다


# ---------------------------------------------------------------- 길드 (1.10.0)
# 만드는 값. 가볍게 만들었다 버리지 않게 꽤 비싸게 둔다 (관장 Lv.50 을 스무 번 이긴 돈).
GUILD_CREATE_COST = _int("POKET_GUILD_CREATE_COST", 50000)
# 이름을 바꾸는 값 (12/29 게시판 #1413). 만드는 값과 같게 - 싸면 이름이 자주 바뀌어 다른 길드가 못 알아본다.
GUILD_RENAME_COST = _int("POKET_GUILD_RENAME_COST", 50000)
# 정원. 전체 인원이 200명 안팎이라 크게 잡으면 길드 두셋으로 끝난다.
GUILD_MAX_MEMBERS = _int("POKET_GUILD_MAX_MEMBERS", 15)
GUILD_MAX_SUBS = _int("POKET_GUILD_MAX_SUBS", 1)              # 부마스터 수
# 나온(또는 내보내진) 뒤 다른 길드에 들어가거나 새로 만들 수 있을 때까지.
GUILD_REJOIN_HOURS = _int("POKET_GUILD_REJOIN_HOURS", 24)
GUILD_MAX_REQUESTS = _int("POKET_GUILD_MAX_REQUESTS", 3)      # 동시에 넣어 둘 수 있는 가입 신청
GUILD_CHAT_LEN = _int("POKET_GUILD_CHAT_LEN", 200)            # 채팅 한 줄 글자 수
# 길드마다 남겨 두는 줄 수의 **안전 상한**. 채팅은 날짜로(일주일, guild.CHAT_DAYS) 지운다 -
# 이 값은 도배로 표가 끝없이 자라지 않게 하는 마지막 울타리다 (1.10.3 전에는 500 줄이 곧 보관 기준이었다).
GUILD_CHAT_KEEP = _int("POKET_GUILD_CHAT_KEEP", 20000)
GUILD_CHAT_PER_MIN = _int("POKET_GUILD_CHAT_PER_MIN", 20)     # 한 사람이 1분에 보낼 수 있는 줄 수
# 길드 코인 하나의 값(원). 코인 상점의 값은 '상점 값 / 이 값' 을 올림한 것이다.
GUILD_COIN_WON = _int("POKET_GUILD_COIN_WON", 250)


# ---------------------------------------------------------------- 실시간 배틀
# 친구끼리 **둘 다 접속한 채로** 두는 1:1. 지금까지의 유저 배틀은 매칭
# 순간 서버가 판 전체를 돌려 로그로 남기는 비동기였다(party_battle) -
# 그건 그대로 두고, 이쪽을 따로 둔다. 상대가 자고 있어도 붙을 수 있는
# 길은 남아 있어야 한다.
LIVE_LEVEL = _int("POKET_LIVE_LEVEL", 50)        # 양쪽 다 이 레벨로 맞춘다
LIVE_TURN_SEC = _int("POKET_LIVE_TURN_SEC", 30)  # 한 턴 고르는 시간
# 더블배틀(독도, 11/25)은 두 마리 몫을 고른다 - 본가 랭크와 같은 45초
LIVE_TURN_SEC_DOUBLE = _int("POKET_LIVE_TURN_SEC_DOUBLE", 45)
# 초대가 살아 있는 시간. **90초보다 넉넉해야 한다** - 상대가 초대를 알게
# 되는 가장 늦은 때가 다음 동기화(syncSeconds, 기본 90초)이기 때문이다.
# 놀러 가기 소켓에 붙어 있으면 그 자리에서 바로 뜬다 (live._poke, 2.5.0).
LIVE_INVITE_SEC = _int("POKET_LIVE_INVITE_SEC", 180)
LIVE_TTL = _int("POKET_LIVE_TTL", 900)           # 아무도 안 돌아오면 판을 접는다
LIVE_MAX_TURNS = _int("POKET_LIVE_MAX_TURNS", 150)

# 랜덤 배틀컵 (시즌 9 이벤트, cup.py) - 뽑은 6마리로 겨루는 실시간 1:1.
# 여는 문은 둘 다: season.SEASON >= CUP_FROM 이고 CUP_START ~ CUP_END 안 (KST, 부를 때마다 본다).
# 1/2(토) 0시부터 1/14(목) 밤 12시까지 (사용자 결정 1/1 - 1/5 에서 당겼다). END 는 닫히는 때라 1/15 0시다. 비우면 닫힌다.
CUP_FROM = _int("POKET_CUP_FROM", 9)
CUP_START = os.environ.get("POKET_CUP_START", "2027-01-02")
CUP_END = os.environ.get("POKET_CUP_END", "2027-01-15")
CUP_TIMEOUT_MAX = _int("POKET_CUP_TIMEOUT_MAX", 3)       # 이만큼 잇달아 시간을 넘기면 기권패
CUP_WAIT_MAX = _int("POKET_CUP_WAIT_MAX", 600)           # 대기열에 이만큼(초) 있으면 빠진다
CUP_ANSWER_SEC = _int("POKET_CUP_ANSWER_SEC", 20)        # 상대를 찾았을 때 수락하는 시간
CUP_CLAIM_DAYS = _int("POKET_CUP_CLAIM_DAYS", 1)         # 끝난 뒤에도 이만큼 10승 포켓몬을 데려갈 수 있다

# 새 앱 판이 나오면 붙어 있는 앱에 소켓으로 바로 알린다 (release_watch). 깃허브의 최신 릴리스를 이 초마다 본다
# (로그인 없이 시간당 60번이고 304 도 세므로 2분 - release_watch.MIN_SEC 밑으로는 안 내려간다).
# **운영 서버에서만 켠다** (deploy/docker-compose.prod.yml) - 검사 서버가 깃허브를 두드리지 않게.
RELEASE_WATCH = _bool("POKET_RELEASE_WATCH", False)
RELEASE_WATCH_SEC = _int("POKET_RELEASE_WATCH_SEC", 120)
RELEASE_REPO = os.environ.get("POKET_RELEASE_REPO", "rudtjr1106/poketdesktop")

# 챔피언리그 (독도, champion.py): 관장 256곳을 다 이긴 사람끼리 실시간 배틀. 이 시각부터 열린다 (한국 시각 ISO).
# 그 전에는 창에 '열리는 때' 만 보이고 기다리기 · 도전이 막힌다. 2.4.0 과 함께 바로 연다 (11/11 사용자 - 아르케는 2.5.0)
# - 옛 앱에는 독도가 없으니 서버를 먼저 올려도 아무도 못 들어온다. 날을 잡아 열려면 POKET_CHAMPION_START 를 준다.
CHAMPION_START = os.environ.get("POKET_CHAMPION_START", "2026-11-11T00:00:00+09:00")
CHAMPION_WAIT_SEC = _int("POKET_CHAMPION_WAIT_SEC", 600)   # [상대 찾기] 를 켜 두면 이만큼 기다린다
CHAMPION_NOTIFY_SEC = _int("POKET_CHAMPION_NOTIFY_SEC", 60)  # 이만큼 기다려도 상대가 없으면 다른 참가자에게 알린다
# 도전 도배 막기 (12/13 게시판 - 한 사람이 접속 중인 참가자 모두에게 37초마다 돌아가며 도전해 업무 중에 창이 계속 떴다)
CHAMPION_REASK_SEC = _int("POKET_CHAMPION_REASK_SEC", 600)       # 취소 · 무응답으로 끝난 상대에게 다시 도전하기까지
CHAMPION_DECLINED_SEC = _int("POKET_CHAMPION_DECLINED_SEC", 1800)  # 거절한 상대에게 다시 도전하기까지
CHAMPION_ASK_MAX = _int("POKET_CHAMPION_ASK_MAX", 5)              # 한 사람이 ASK_WINDOW 동안 걸 수 있는 도전 수
CHAMPION_ASK_WINDOW = _int("POKET_CHAMPION_ASK_WINDOW", 600)
# 매크로 막기 (12/13 - 위 계정은 밤새 36초마다 취소하고 같은 초에 다음 사람에게 걸었다). 받지 않은 도전을 24시간에
CHAMPION_ASK_DAY_MAX = _int("POKET_CHAMPION_ASK_DAY_MAX", 20)     # 모두 합쳐 이만큼
CHAMPION_PAIR_ASK_DAY_MAX = _int("POKET_CHAMPION_PAIR_ASK_DAY_MAX", 2)   # 같은 상대에게는 이만큼
