# -*- coding: utf-8 -*-
"""클라이언트 설정과 저장 위치.

설정/세션/도감 캐시는 윈도우면 %APPDATA%\\poketdesktop,
맥이면 ~/Library/Application Support/poketdesktop 아래에 둔다.
프로그램 폴더에는 아무것도 쓰지 않아서 어디에 두고 실행해도 된다.
"""
import hashlib
import json
import os
import sys
import uuid

APP_NAME = "poketdesktop"


def data_dir():
    """설정과 도트를 두는 곳.

    POKET_HOME 으로 다른 데를 가리킬 수 있다. 만들고 있는 것을 실제
    계정과 섞지 않고 시험해 보려고 둔 문이다 - 그게 없으면 시험 한 번에
    쓰던 설정과 로그인이 덮여 버린다. 배포된 프로그램에서는 이 변수가
    없으므로 늘 원래 자리를 쓴다.
    """
    home = os.environ.get("POKET_HOME")
    if home:
        os.makedirs(home, exist_ok=True)
        return home
    from . import platform_os as PLAT
    d = PLAT.data_dir(APP_NAME)          # 맥은 ~/Library/Application Support
    if d:
        return d
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


SETTINGS_PATH = os.path.join(data_dir(), "settings.json")
SESSION_PATH = os.path.join(data_dir(), "session.json")
POKEDEX_CACHE = os.path.join(data_dir(), "pokedex.json")
LOG_PATH = os.path.join(data_dir(), "poketdesktop.log")

_HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT_DIR = os.path.dirname(_HERE)
REPO_DIR = os.path.dirname(CLIENT_DIR)

# 실제로 돌고 있는 서버. 사용자가 주소를 칠 일이 없도록 여기에 박아 둔다.
# 서버 주소는 박아 둔다. 사용자가 주소를 칠 일이 없어야 한다.
# POKET_SERVER 는 시험용 문이다(배포판에는 이 변수가 없다).
SERVER = os.environ.get("POKET_SERVER") or "https://posktop.duckdns.org"

# 예전에 기본값이었던 주소들. 저장된 설정이 이 중 하나면 새 주소로 옮긴다.
# 사용자가 일부러 고쳐 넣은 주소는 건드리지 않는다.
OLD_SERVERS = (
    "http://127.0.0.1:8787",
    "http://localhost:8787",
    "https://desktop-kb3pg3b.taile9bd90.ts.net:10000",
    # Render(싱가포르) + Turso(도쿄) 시절. 쿼리마다 바다를 두 번 건너서
    # 요청 하나가 400~1000ms 였다. 서울 한 대로 합치니 30ms 다.
    "https://poketdesktop.onrender.com",
)

DEFAULTS = {
    # 이벤트 화면 띄우기 (2.5.7, 게시판 #839 · #843 · #846 '업무 중에 이벤트 창 · 단서가 화면을 가린다'). 끄면 아르케 현상
    # (안농 글자 · 별 · 유물 · 물방울 · 모래바람 · 흔들림) · 아르케 일지가 저절로 열리는 것 · 올림픽 중계와 말풍선을 띄우지
    # 않는다. 아르케 단서는 일지의 '내가 본 것' 에 그대로 적는다 (events_shown).
    "eventPopups": True,
    "archeTitle": True,          # 아르케 (2.4.0): 이벤트 동안 윈도우 맨 앞 창 제목에서 단서 표식만 찾는다 (저장 · 전송 안 함)
    "server": SERVER,
    # --- 화면 ---
    "targetHeight": 48,      # 어떤 포켓몬이든 이 높이에 맞춰 크기를 통일한다
    "minScale": 0.25,
    "maxScale": 2.0,
    "fps": 30,
    "walkSpeed": 1.2,
    "animEvery": 8,
    "showNames": False,
    # 풀숲(야생 조우)을 띄울지. **기본으로 켠다** - 잡고 키우는 것이
    # 이 게임의 알맹이다. 다만 그냥 바탕화면에서 걸어다니는 것만 보고
    # 싶은 사람이 있다. 그 사람에게 야생은 하던 일을 끊는 방해다.
    # 끄면 풀숲이 돋지 않고 서버에 물어보지도 않는다.
    "showGrass": True,
    # 낚시터(연못, 시즌 7)를 바탕화면에 꺼내 두었나. None 이면 이 PC 에서 아직 한 번도 안 꺼냈다 - 가방의 낡은낚싯대를
    # 써야 나온다 (11/30 사용자 요청: 시즌이 열리자마자 저절로 뜨면 이질감). True 꺼냄 · False 넣어 둠 (도구를 다시 쓰거나
    # 연못 메뉴 '낚시터 숨기기' · 설정 · 트레이 '낚시터 보이기'). 예전 열쇠 showPond 는 보지 않는다 - 시험판에서 굳은
    # 값이 도구를 안 쓴 사람에게 연못을 띄우면 안 된다.
    "pondOut": None,
    # 옮겨 둔 연못 자리 [fx, fy] - 영역 안 비율 (영역이 바뀌어도 같은 쪽에). None 이면 탐험 보따리 오른쪽.
    "pondPos": None,
    # 처음 안내 말풍선을 어디까지 했나 (0 아직 · 1 '연못을 눌러…' · 2 '찌가 쏙 잠기면…')
    "pondHints": 0,
    # 열매 텃밭(화단, 시즌 7)을 바탕화면에 꺼내 두었나. None 이면 이 PC 에서 아직 안 꺼냈다 - 가방의 고라파덕물뿌리개를
    # 써야 나온다 (pondOut 과 같은 까닭). True 꺼냄 · False 넣어 둠. 예전 열쇠 showGarden 은 보지 않는다.
    "gardenOut": None,
    # 옮겨 둔 화단 자리 [fx, fy] - 영역 안 비율. None 이면 연못 기본 자리 오른쪽 (낚인 포켓몬 자리 다음).
    "gardenPos": None,
    # 처음 안내를 어디까지 했나 (0 아직 · 1 '화분을 눌러…' · 2 '단계마다 물을…' · 3 '다 익었어요!…')
    "gardenHints": 0,
    # 숨바꼭질(시즌 7, 2026-11-27) - 가끔 풀숲 대신 창 뒤 · 작업표시줄 뒤 · 바탕화면 가장자리에 숨은 포켓몬. None 이면
    # 아직 안 정했다 - 처음 켤 때 '풀숲 보이기 · 이벤트 화면' 이 둘 다 켜져 있으면 켬으로 굳힌다 (wild_ui._freeze_hide).
    # 풀숲을 끄면 같이 꺼진다 (hide_seek). 끈 사람은 서버에 hide=1 을 안 보내서 숨은 포켓몬을 받지 않는다.
    "hideSeek": None,
    # 처음 안내를 무엇까지 했나 - 칸(비트): 1 '어디선가 누가 훔쳐보고 있어…' · 2 처음 찾음 · 4 처음 놓침 (hide.HINT_BIT_*)
    "hideHints": 0,
    # 바탕화면 포켓몬이 얼마나 또렷한가 (1.9.0). 100 이면 그대로, 낮출수록
    # 뒤가 비친다. 걸어다니는 포켓몬·알·바탕화면에서 싸우는 상대에 다 적용된다.
    # 창이나 글을 가려서 불편하다는 사람이 있어서 뒀다.
    "petOpacity": 100,
    # 테두리가 있는 포스크탑 창(관리 · 가방 · 게시판 · 설정 ...)이 얼마나 또렷한가 (게시판 #566 - '회사에서 쓸 때').
    # 100 이면 그대로. 바탕화면 포켓몬은 petOpacity 로 따로 정한다. 창에 입히는 것은 win_alpha.py.
    "winOpacity": 100,
    # 바탕화면 포켓몬(과 알)을 마우스로 들어서 옮길지 (1.9.1). **기본은 끈다.**
    # 예전에는 늘 끌 수 있었는데, 쓰다듬으려다 실수로 끌려가서 뺐던 기능이다.
    # 원하는 자리에 두고 싶다는 사람만 설정에서 켠다.
    "petDrag": False,
    # 걸어다니는 포켓몬 · 알 · 이름표를 다른 창 뒤로 둘지 (2.5.0, 게시판 #533). **기본은 끈다** - 예전처럼 항상 위.
    # 켜면 다른 프로그램을 쓰는 동안 그 창을 가리지 않는다 (overlay.Overlay.behind).
    "petBehind": False,
    # 포켓몬 관리 창(기본 테마)의 칸 폭 {제목: 폭} · 상세 칸 폭 (2.5.0, 게시판 #543). 머리글 경계 · 목록과 상세 칸 사이를
    # 끌어서 바꾸면 여기에 남는다. 비어 있으면(0) 처음 폭 (ui_box.col_layout · detail_width).
    "boxCols": {},
    "boxDetailW": 0,
    # 박스 안 순서 (2.5.7, 게시판 #830): "" 잡은 순 · "num" 도감순 · "name" 이름순 · "level" 레벨순. 모든 박스에 같이 -
    # 어느 박스에 누가 있는지는 그대로고 보이는 차례만 바뀐다 (이 PC 에만). 머리글 정렬(전체 보기)과는 따로다.
    "boxOrder": "",
    # 관장 · 실시간 배틀에서 내 포켓몬을 뒷모습으로 세운다 (2.5.8, 게시판 #850). 배틀 중에 내 포켓몬을 누르면 바뀐다.
    "battleBack": True,
    # --- 활동 영역 ---
    # 직접 그린 영역 (x1, y1, x2, y2) 절대 좌표. None 이면 아래 areaW/areaH 로
    # 화면 오른쪽 아래에 잡는다. 화면에 끌어서 그린다 (ui_area).
    "areaRect": None,
    # --- 활동 영역 (화면 오른쪽 아래) ---
    "areaW": 520,
    "areaH": 360,
    "areaMarginR": 24,
    "areaMarginB": 24,
    "areaMargin": 4,
    # 창을 띄울 화면 (게시판 #1060, 듀얼 모니터 - win_screen.py): "main" 주 화면 · "pets" 포켓몬이 돌아다니는 화면 ·
    # "x1,y1,x2,y2" 고른 화면. 관리 · 설정 · 관장 · 배틀 창이 그 화면 가운데에 뜬다. 모니터가 한 대면 설정 줄이 없다.
    "winScreen": "main",
    # 대전 다시 보기 빠르기 (2026-12-02, 게시판 #1096 - 랭크전 스무 판을 다 보려니 시간이 오래 걸린다): 1 · 2 · 4 배.
    # 재생 위의 '대전 다시 보기 ×' 판에서 누를 때마다 바꾸고, 다음 판도 그 빠르기로 튼다 (arena_speed).
    "arenaSpeed": 1,
    # --- 동작 ---
    "syncSeconds": 90,       # 서버와 목록을 맞추는 주기(초)
    # 야생 배틀에서 잡기 좋게 싸울지 (desktop_battle 의 잡기 모드).
    #   new     아직 안 잡은 종과 색이 다른 포켓몬만 (기본)
    #   always  언제나
    #   off     늘 끝까지 싸운다 (예전과 같다)
    #   pick    고른 종(catchPick)과 색이 다른 포켓몬만
    # 체력을 조금 남기고 멈춰서 10초 동안 볼을 던질 틈을 준다. 자동으로
    # 싸우다 보면 오른쪽 클릭하기 전에 쓰러뜨려 버리던 것을 막는다.
    "catchMode": "new",
    # 'pick' 일 때 멈출 종 - 도감의 내부 이름(internal) 목록. 폼(로토무 히트 …)은 원래 종으로 맞춘다.
    # **이 목록을 제자리에서 고치지 말 것** - 기본값으로 돌릴 때 DEFAULTS 의 이 리스트를 그대로 같이 쓴다.
    # 늘 새 리스트로 갈아 끼운다 (ui_catch_pick).
    "catchPick": [],
    # 여러 개 팔기에서 '판매 제외' 별표를 단 도구 id 목록 (2.1.1, 게시판 #426). '전부 고르기' 에서 빠지고, 별을 풀기
    # 전에는 그 창에서 팔 수 없다. PC 마다 하나다 (도구 이름은 계정과 상관없다). 제자리에서 고치지 말 것 - 늘 새 리스트로.
    "sellKeep": [],
    # 야생에 볼을 던지면 잡힐 때까지 같은 볼로 이어 던진다 (2.1.1, 게시판 #425). 볼 메뉴 맨 위 줄로 켜고 끈다.
    # 배틀 밖 야생만 - 마스터볼 · 볼이 떨어짐 · 야생이 사라짐 · 배틀 시작 · 30번이면 멈춘다 (wild_ui).
    "autoThrow": False,
    # 한 번 이어 던지기에 던지는 최대 개수 (2.2.1, 게시판 #460) - 볼 메뉴의 '최대 N개까지' 줄로 5 · 10 · 20 · 30
    "autoThrowMax": 30,
    # 포켓몬 알림 타이머 (alarm.py): [{"id", "at": 초, "memo", "pet"}] - 이 PC 에만, 10개까지
    "alarms": [],
    # 마지막에 던진 볼. 두 번 누르면 이걸로 바로 던진다.
    # 게임 상태가 아니라 취향이라 서버에 두지 않는다.
    "lastBall": "POKEBALL",
    # 마지막에 단 미끼(지닌 열매 id). 던질 때 이걸 달고 던진다 - lastBall 과 같은 취향이라 서버에 두지 않는다.
    "lastBait": None,
    # 바탕화면 레이드 빛기둥을 이미 눌러 치운 회차 ("2026-09-22T11").
    # 한 번 누르면 그 회차에는 다시 안 띄운다 - 앱을 껐다 켜도 마찬가지라
    # 취향과 같은 자리에 적어 둔다.
    "raidPillarSeen": "",
    # 게시판에서 마지막으로 본 공지의 번호 (1.8.0). 이보다 새 공지가 있으면
    # 게시판 탭과 트레이 메뉴에 표시한다.
    "noticeSeen": 0,
    # 길드 채팅에서 마지막으로 본 줄의 번호 (1.10.1). 남이 쓴 줄이 이보다 뒤에 있으면
    # 길드 탭에 점을 찍는다.
    "guildChatSeen": 0,
    # 그 번호가 누구의 어느 길드 것인가 ("사람 번호:길드 번호", 1.10.2). 비어 있거나 다르면
    # 이 PC 가 그 채팅을 처음 보는 것이다 - 그때까지의 줄은 본 것으로 친다 (app._guild_first_sight).
    "guildChatFor": "",
    # 바탕화면을 메가진화한 모습으로 걸어다닐 포켓몬의 id 목록 (1.8.0).
    # 겉모습뿐이라(능력치는 그대로) 서버에 두지 않는다. 키스톤이 있고 그
    # 포켓몬이 자기 메가스톤을 지닌 동안만 통한다 - 스톤을 떼면 원래 모습이다.
    "megaWalk": [],
    # 긴급 숨기기 단축키 (1.10.3). 빈 값이면 쓰지 않는다 - **기본은 꺼짐**이다.
    # 고를 수 있는 조합은 hotkey.CHOICES. 모르는 값은 '쓰지 않음' 으로 읽는다.
    "bossKey": "",
    # 길드 친선전 (1.10.3): 길드원의 실시간 배틀이 열리거나 누가 상대를 구하면 오른쪽 아래에 알린다.
    # friendlyAuto 를 켜면 알림 없이 경기장이 바로 뜬다 (기본은 꺼짐 - 불쑥 뜨면 방해가 된다).
    "friendlyNotify": True,
    "friendlyAuto": False,
    # 챔피언리그 - 독도: 다른 참가자가 독도에서 상대를 기다리면 오른쪽 아래에 알린다 (ui_champion.League)
    "championNotify": True,
    # 독도 도전 받기 (12/13 게시판 - 업무 중에 거절해도 도전 창이 계속 떴다). 끄면 직접 도전이 와도 묻지 않고 거절하고,
    # 서버에도 알려 건 사람에게 '지금 도전을 받지 않습니다' 가 뜬다 (app.champion_ask_sync). 기다리는 사람과 붙는 것 ·
    # 내가 거는 것은 그대로다.
    "championAsk": True,
    # 배틀 창(관장·레이드·실시간)을 끌어서 바꿔 둔 크기 (1.10.3, battle_zoom). {종류: [폭, 높이]}.
    # 비어 있으면 기본 크기로 뜬다. 종류 = gym · live · raid.
    "battleSize": {},
    # 컴퓨터를 켤 때 같이 시작할지. **기본으로 켠다.**
    #
    # 바탕화면에서 포켓몬이 걸어다니는 게 전부인 프로그램이다. 켤 때마다
    # 손으로 켜야 하면 며칠 지나서 그냥 안 켜게 된다 - 그러면 이 게임은
    # 존재하지 않는 것과 같다.
    #
    # 대신 숨기지 않는다. 작업 관리자 > 시작 프로그램에 그대로 보이고,
    # 거기서 끄면 우리는 다시 켜지 않는다 (autostart.py 의 blocked()).
    # 설정 창과 트레이 메뉴에도 끄는 자리가 있다.
    "autostart": True,
    # 부팅 등록을 했다고 한 번 알렸는가. 기본으로 켜지는 기능이라
    # 최소한 한 번은 말해야 한다 (app._tell_autostart_once).
    "autostartTold": False,
    # --- 알림 ---
    # **게임 안에서 일어나는 일은 알림으로 띄우지 않는다.** 잡을 때마다,
    # 레벨이 오를 때마다 화면 구석에서 튀어나오면 하던 일을 방해한다.
    # 그건 바탕화면에서 눈으로 보이는 것으로 충분하다.
    #
    # 여기서 켜는 것은 **화면에 아무 자국도 남지 않는 둘**뿐이다:
    # 새 버전이 나왔을 때와 친구 요청이 왔을 때. 알려주지 않으면 알
    # 길이 없는 것들이라 기본으로 켠다 (patchnotes.TOAST_KINDS).
    "notifyImportant": True,
    # 알림 소리 (2.7.6, 게시판 #1366): 풀숲이 돋거나 입질이 오거나 균열 집결이 서면 '띠링' 한 번 (chime.py).
    # **기본은 끈다** - 회사에서 켜 두는 사람이 많다.
    "alertSound": False,
    # 마지막으로 켰을 때의 버전. 이것과 지금 버전이 다르면 "새로운 기능"
    # 창을 한 번 띄운다. 처음 켠 사람(빈 값)에게는 띄우지 않는다 -
    # 아직 쓰지도 않은 프로그램의 변경 내역은 읽을 이유가 없다.
    "lastRunVersion": "",
    # 이 버전은 나중에 하겠다고 한 것. 켜 둔 동안 같은 판을 몇 번씩
    # 다시 물어보지 않기 위해서다. 다음에 새로 켤 때는 다시 묻는다.
    "updateSkipped": "",
    # 화면 테마 (리소스팩, skins/). 켤 때 한 번 읽는다 - 바꾸면 다시 켜야 한다.
    "skin": "default",
    # 글자 크기 (2.0): 0 보통 · 1 크게 · 2 아주 크게 (ui_common.TEXT_SIZES). 이것도 켤 때 한 번 읽는다.
    "textSize": 0,
}


CATCH_MODES = ("new", "always", "off", "pick")


# 가장 흐린 값. 투명도 99% 까지 올릴 수 있다 (사용자 요청). 0 은 안 된다 -
# 완전히 안 보이면 창이 있는지조차 알 수 없고, 운영체제에 따라 클릭도 안 먹는다.
PET_OPACITY_MIN = 1


def show_pond(settings):
    """낚시터를 띄우나 - 가방의 낡은낚싯대로 꺼내 둔 동안만 (pondOut). 안 꺼냈으면(None) 띄우지 않는다."""
    return (settings or {}).get("pondOut") is True


def pond_used(settings, fz=None):
    """설정 · 트레이에 '낚시터 보이기' 를 둘 때인가 - 이 PC 에서 연못을 한 번이라도 꺼냈거나, 가방에 낡은낚싯대가 있다.

    예전에는 '이 PC 에서 꺼냈나' 만 봤다. 그래서 컴퓨터를 하나 더 쓰는 사람은 그 컴퓨터에서 켤 곳을 못 찾았다
    (12/28 게시판 #1392 - 윈도우에서 쓰던 낚시터가 맥북 설정에는 없다). fz 는 app.fishing (owned = 가방에 도구가 있나)."""
    return (settings or {}).get("pondOut") is not None or bool(getattr(fz, "owned", False))


def show_garden(settings):
    """텃밭(화단)을 띄우나 - 가방의 고라파덕물뿌리개로 꺼내 둔 동안만 (gardenOut)."""
    return (settings or {}).get("gardenOut") is True


def garden_used(settings, gd=None):
    """설정 · 트레이에 '텃밭 보이기' 를 둘 때인가 - 이 PC 에서 화단을 꺼냈거나, 가방에 고라파덕물뿌리개가 있다 (pond_used 와
    같은 까닭, #1392). gd 는 app.garden."""
    return (settings or {}).get("gardenOut") is not None or bool(getattr(gd, "owned", False))


def hide_pref(settings):
    """숨바꼭질을 고른 값 (풀숲과 상관없이). 아직 안 정했으면(None) 풀숲 보이기 · 이벤트 화면이 둘 다 켜져 있을 때 켬."""
    s = settings or {}
    v = s.get("hideSeek")
    if v is None:
        return bool(s.get("showGrass", True)) and bool(s.get("eventPopups", True))
    return bool(v)


def hide_seek(settings):
    """지금 숨바꼭질을 하나 - 고른 값이 켜짐이고 풀숲 보이기도 켜짐 (풀숲을 끄면 같이 꺼진다)."""
    s = settings or {}
    return bool(s.get("showGrass", True)) and hide_pref(s)


ARENA_SPEEDS = (1, 2, 4)      # 대전 다시 보기 빠르기 (#1096) - 누를 때마다 다음 것으로


def arena_speed(settings):
    """대전 다시 보기 빠르기 (1 · 2 · 4). 이상한 값은 1."""
    try:
        v = int((settings or {}).get("arenaSpeed", 1))
    except (TypeError, ValueError):
        return 1
    return v if v in ARENA_SPEEDS else 1


def pet_alpha(settings):
    """바탕화면 포켓몬 창의 알파 (0.01 ~ 1.0). 이상한 값이면 1.0."""
    try:
        v = float((settings or {}).get("petOpacity", 100))
    except (TypeError, ValueError):
        return 1.0
    return max(PET_OPACITY_MIN, min(100.0, v)) / 100.0


# 창 투명도는 70% 까지 (또렷함 30). 창은 글을 읽고 누르는 곳이라 포켓몬처럼 거의 안 보이게 하면 쓸 수가 없다.
WIN_OPACITY_MIN = 30


def win_alpha(settings):
    """테두리 있는 포스크탑 창의 알파 (0.3 ~ 1.0). 이상한 값이면 1.0."""
    try:
        v = float((settings or {}).get("winOpacity", 100))
    except (TypeError, ValueError):
        return 1.0
    return max(WIN_OPACITY_MIN, min(100.0, v)) / 100.0


def catch_mode(settings):
    """설정의 잡기 모드. 모르는 값이면 기본(new)."""
    v = (settings or {}).get("catchMode")
    return v if v in CATCH_MODES else DEFAULTS["catchMode"]


def catch_pick(settings):
    """'안 잡은 포켓몬 + 고른 포켓몬' 에서 고른 종 (내부 이름 집합). 리스트가 아니거나 글이 아닌 것은 버린다."""
    v = (settings or {}).get("catchPick")
    if not isinstance(v, (list, tuple)):
        return frozenset()
    return frozenset(x.strip().upper() for x in v if isinstance(x, str) and x.strip())


def sell_keep(settings):
    """'판매 제외' 별표를 단 도구 id 집합. 리스트가 아니거나 글이 아닌 것은 버린다."""
    v = (settings or {}).get("sellKeep")
    if not isinstance(v, (list, tuple)):
        return frozenset()
    return frozenset(x.strip().upper() for x in v if isinstance(x, str) and x.strip())


def base_species(species, dex=None):
    """폼·메가의 내부 이름을 원래 종으로 (ROTOM_HEAT -> ROTOM). 원래 종이면 그대로.

    도감(common.pokelogic.Pokedex)이 있으면 그 자료(formOf · megaOf)를 믿는다. 없으면(도감을 아직 못 받았다)
    밑줄 앞을 본다 - 도감 1025종의 내부 이름에는 밑줄이 없고, 폼·메가만 '종_폼' 꼴이다.
    """
    sp = (species or "").strip().upper()
    by = getattr(dex, "by_internal", None) or {}
    m = by.get(sp)
    if m:
        return (m.get("formOf") or m.get("megaOf") or sp).upper()
    return sp.split("_", 1)[0] if sp else ""


def catch_for(settings, foe, dex=None):
    """이 야생과 싸울 때 서버에 보낼 잡기 모드 (new/always/off).

    'pick' 은 **앱이 정해서 always / new 로 바꿔 보낸다** - 서버는 그 모드대로 멈출 뿐이라, 옛 서버도
    그대로 알아듣는다. 고른 종과 색이 다른 포켓몬은 always, 나머지는 new (서버가 아직 안 잡은 종이면 멈춘다 -
    2.1.0, 게시판 #407 '안 잡은 포켓몬 + 고른 포켓몬'. 그 전에는 off 였다).
    foe 는 배틀의 야생 쪽 (/api/battle 의 battle.foe: species · shiny). 종을 모르면 new 로 서버에 맡긴다.
    """
    mode = catch_mode(settings)
    if mode != "pick":
        return mode
    foe = foe or {}
    if foe.get("shiny"):
        return "always"
    sp = foe.get("species")
    if not isinstance(sp, str) or not sp.strip():
        return "new"
    picked = catch_pick(settings)
    if sp.strip().upper() in picked or base_species(sp, dex) in picked:
        return "always"
    return "new"


def events_shown(app):
    """이벤트 화면을 띄우나 (설정 eventPopups, 2.5.7). 끄면 아르케 현상 · 일지 저절로 열기 · 올림픽 중계 · 말풍선을 안 띄운다.
    공습은 매일 하는 것이라 여기에 들지 않는다 (보상이 그 장면을 열 때 정해진다)."""
    s = getattr(app, "settings", None) or {}
    return bool(s.get("eventPopups", True))


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            s.update(json.load(f))
    except (OSError, ValueError):
        pass
    # 예전 설정에 없던 키를 채워 넣는다
    for k, v in DEFAULTS.items():
        s.setdefault(k, v)
    # 서버를 옮겼으면 옛 기본값을 쓰던 사람도 같이 데려간다.
    # (직접 고쳐 넣은 주소는 그대로 둔다)
    if (s.get("server") or "").rstrip("/") in [x.rstrip("/") for x in OLD_SERVERS]:
        s["server"] = SERVER
    return s


def save_settings(s):
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS_PATH)


def load_session():
    try:
        with open(SESSION_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_session(d):
    tmp = SESSION_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SESSION_PATH)


def clear_session():
    try:
        os.remove(SESSION_PATH)
    except OSError:
        pass


def device_id():
    """이 PC 를 가리키는 고정 문자열.

    윈도우는 설치마다 고유한 MachineGuid, 맥은 메인보드의 IOPlatformUUID
    를 쓰고, 없으면 MAC 주소로 대체한다. 원본을 그대로 보내지 않고
    해시해서 보낸다.

    **여기서 나오는 값이 바뀌면 그 기기의 자동 로그인이 한 번 깨진다.**
    맥에서 uuid.getnode() 로 가면 안 되는 이유가 이것이다 - 요즘 맥은
    고정 MAC 이 없어서 그 값이 실행할 때마다 바뀔 수 있다.
    """
    from . import platform_os as PLAT
    raw = PLAT.machine_raw()
    if not raw:
        raw = "%012x" % uuid.getnode()
    # USERNAME 은 윈도우 변수다. 맥에서는 늘 비어 있어서, 그대로 두면
    # 한 맥의 두 계정이 같은 기기 ID 를 갖는다.
    #
    # **맥에서만** USER 를 덧댄다. 리눅스에도 덧대면 지금 쓰고 있는
    # 리눅스 사용자의 기기 ID 가 바뀌어서 한 번씩 로그아웃된다.
    who = os.environ.get("USERNAME") or ""
    if not who and sys.platform == "darwin":
        who = os.environ.get("USER") or ""
    raw += "|" + who
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def log(msg):
    try:
        import datetime
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n"
                    % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass
