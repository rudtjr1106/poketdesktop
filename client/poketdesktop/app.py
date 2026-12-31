# -*- coding: utf-8 -*-
"""프로그램 본체 — 로그인, 도감, 오버레이, 트레이, 야생 조우를 이어 붙인다."""
import os
import random
import sys
import time
import tkinter as tk

from common import deco as DECO                # noqa: E402
from common import patchnotes                  # noqa: E402
from common import pokelogic as P              # noqa: E402
from common import tint as T                   # noqa: E402
from common.korean import natural, with_josa  # noqa: E402
from common.version import VERSION             # noqa: E402

from . import api as apimod                    # noqa: E402
from . import autostart                     # noqa: E402
from . import config, single, sprite_cache, ui_loading, updater, walk_cache  # noqa: E402
from . import watchdog                         # noqa: E402
from . import pet_size                         # noqa: E402
from . import skins                            # noqa: E402
from . import platform_os as PLAT              # noqa: E402
from . import ui_common as U                   # noqa: E402
from .overlay import Overlay, look_num         # noqa: E402
from .tray import Tray                         # noqa: E402
if sys.platform == "darwin" and PLAT.gui_ready():   # noqa: E402
    # 맥은 pystray 를 못 쓴다 (tray_mac 의 첫 주석을 보라).
    # pyobjc 가 없으면 여기서 ImportError 가 나서 앱이 아예 안 뜬다.
    # 그래서 먼저 물어보고, 없으면 main() 이 사람에게 말해 준다.
    from .tray_mac import Tray                 # noqa: E402,F811
from .desktop_battle import DesktopBattle       # noqa: E402
from . import ui_bag                          # noqa: E402
from .ui_bag import BagWindow                  # noqa: E402
from .ui_box import BoxWindow, confirm         # noqa: E402
from .ui_dex import DexWindow                  # noqa: E402
from .ui_friends import FriendsWindow          # noqa: E402
from .ui_settings import SettingsWindow        # noqa: E402
from .arena import Arena                       # noqa: E402
from .ui_shop import ShopWindow                # noqa: E402
from . import ui_hub                           # noqa: E402
from .ui_common import apply_theme, run_async  # noqa: E402
from .ui_login import LoginWindow, ask_password  # noqa: E402
from .ui_update import NewVersionAsk, UpdateWindow  # noqa: E402
from .wild_ui import WildController            # noqa: E402
from . import raid_fx                          # noqa: E402
from . import mega_fx                          # noqa: E402


# 켜 둔 동안 새 버전을 몇 시간마다 살펴볼지.
#
# 이 프로그램은 한 번 켜면 몇 주씩 그대로 돈다(부팅 때 저절로 켜지고,
# 트레이에만 있다). 켤 때 한 번만 보면 새 판이 나와도 컴퓨터를 다시 켤
# 때까지 모른다.
#
# 처음엔 6시간으로 뒀는데, 막상 판을 하나 올려 두고 기다려 보니 너무
# 늦게 알아챈다 - 컴퓨터를 오전에 켜 두고 낮에 판을 올리면 저녁까지도
# 모른다. 1시간으로 줄였다. 깃허브 API 는 로그인 없이 시간당 60번인데,
# 한 사람이 한 시간에 부르는 건 많아야 한두 번(켤 때 한 번 + 이 주기로
# 한 번)이라 훨씬 자주 봐도 넉넉하다.
UPDATE_EVERY_HOURS = 1

# 손으로 켰다면 사람이 화면을 보고 있다. 한 번만 더 해 보고 로그인 창을 준다.
MANUAL_LOGIN_TRIES = 1
# 부팅으로 켜졌으면 **포기하지 않는다.** 3·6·12·24·48초로 물러났다가
# 그 뒤로는 1분마다 조용히 다시 해 본다.
#
# 포기하고 로그인 창을 띄우면 최악이다. 컴퓨터를 켠 지 한참 지나 다른
# 일을 하고 있는데 창이 튀어나와 포커스를 뺏고, 그걸 닫으면 프로그램이
# 그냥 죽는다. 노트북은 뚜껑을 열고 몇 분 뒤에야 와이파이가 붙는 일이
# 흔하다. 그때까지 조용히 기다리는 편이 낫다.
RETRY_MAX_WAIT = 60


class _FakeEvent(object):
    """감시자가 받은 오른쪽 클릭을 tk 이벤트인 척 넘긴다."""

    __slots__ = ("x_root", "y_root", "num")

    def __init__(self, x, y):
        self.x_root, self.y_root, self.num = x, y, 2


HOT_MS = 70                   # 긴급 숨기기 단축키가 눌렸는지 묻는 간격


# 포켓몬과 집중하기: 집중하는 동안 대전을 걸거나 보지 않는다 (투기장이 바탕화면을 쥔다)
FOCUS_MATCH_MSG = "포켓몬과 집중하는 중에는 대전을 볼 수 없어요. 집중을 끝낸 뒤에 봐 주세요."
FOCUS_PVP_MSG = "포켓몬과 집중하는 중에는 대전을 걸 수 없어요. 집중을 끝낸 뒤에 해 주세요."


def live_team_line(match, league=False):
    """실시간 배틀 초대를 받았을 때 적는 '내 팀' 한 줄 (게시판 #1136 - 바탕화면 파티가 아니라 랭크 팀으로 싸운다는
    걸 몰라서 설정한 파티가 안 나온다고 신고했다). 서버가 myTeam 을 주면 그 이름, 옛 서버면 규칙을 적는다."""
    team = (match or {}).get("myTeam")
    if not team:
        return "" if league else "\n내 팀: 랭크 팀 (등록하지 않았으면 바탕화면 파티)"
    if team == "바탕화면 파티":
        return "\n내 팀: 바탕화면 파티 (랭크 탭에서 랭크 팀을 등록하면 그 팀으로 싸웁니다)"
    if team == "랭크 팀" and not league:
        return "\n내 팀: 랭크 팀 (랭크 탭의 '랭크 팀' 에서 바꿀 수 있습니다)"
    return "\n내 팀: %s" % team


def _focus_on(app):
    """집중 중인가. App 메서드를 빌려 쓰는 검사의 가짜 앱에는 focus 가 없을 수 있다."""
    f = getattr(app, "focus", None)
    return bool(f is not None and f.active())


# 포스크탑 올림픽: 바탕화면에서 경기를 중계하는 동안은 대전을 걸거나 보지 않는다 (경기장이 바탕화면을 쥔다)
OLY_MSG = "올림픽 경기를 중계하는 중이에요. 끝난 뒤에 해 주세요."


def _oly_on(app):
    o = getattr(app, "olympics", None)
    return bool(o is not None and o.busy())


# 공습 (2.3.0): 바탕화면에서 공습을 막는 동안도 대전을 걸거나 보지 않는다 (공습 장면이 바탕화면을 쥔다)
RAID_MSG = "공습을 막는 중이에요. 끝난 뒤에 해 주세요."


def _raid_on(app):
    r = getattr(app, "airraid", None)
    return bool(r is not None and r.busy())

class App(object):
    def __init__(self):
        self.settings = config.load_settings()
        self.api = None
        self.dex = None
        self.username = None
        self.balls = 0
        self.money = 0
        self.overlay = None
        self.tray = None
        self.wild = None
        self.fishing = None        # 낚시 (fishing.FishingController - 다음 시즌, 연못 · 찌 · 입질)
        self.garden = None         # 열매 텃밭 (garden.GardenController - 다음 시즌, 화단 · 심기 · 물 · 먹이)
        self.expedition = None     # 탐험 파견의 바탕화면 쪽 (돌아온 보따리, 1.10.4)
        self.visit = None          # 친구 집에 놀러 가기 · 친구 채팅 (1.11.0, visit.Visit)
        self.focus = None          # 포켓몬과 집중하기 (focus_timer.FocusController)
        self.olympics = None       # 포스크탑 올림픽 (olympics.OlympicsController - 평일 14:00 중계)
        self.olympics_window = None
        self.airraid = None        # 공습 (airraid.AirRaidController - 하루 한 번)
        self.arche = None          # 아르케의 여섯 봉인 (arche.ArcheController - 시즌 6 이벤트, 2.4.0)
        self.rift = None           # 시간의 균열 (ui_rift.RiftController - 시즌 8 이벤트, 12/16 ~ 12/30)
        self.cup = None            # 랜덤 배틀컵 (ui_cup.CupController - 시즌 9 이벤트)
        self.alarms = None         # 포켓몬 알림 타이머 (alarm.AlarmController)
        self._syncing = False
        self._bundle_ok = None     # 서버가 /api/sync(2.5.4) 를 아나 - None 모름 · True · False(옛 서버, 셋을 따로)
        self.hub = None            # 탭 창 하나
        self.box_window = None
        self.shop_window = None
        self.bag_window = None
        self.tm_window = None
        self._learn_queue = []       # 배울지 물어볼 포켓몬
        self._gift_queue = []        # 알릴 선물
        self._gift_showing = False
        self._learn_asking = False
        self.friends_win = None
        self.guild_window = None
        self.friendly = None          # 길드 친선전의 지금 모습과 오른쪽 아래의 창 (ui_spectate.Friendly)
        self.league = None            # 챔피언리그 - 독도의 알림 · 구경 · 창 (ui_champion.League)
        # 길드 채팅 표시 (1.10.1). 남이 쓴 가장 최근 줄의 번호 - 본 데(settings.guildChatSeen)
        # 보다 뒤면 길드 탭에 점을 찍는다. 길드 탭이 떠 있지 않은 동안에는 여기서 웹소켓을
        # 하나 붙여 바로 안다 (guild_sock). 못 붙으면 동기화(90초)에 실려 오는 번호로 안다.
        self.guild_id = None
        self.guild_chat = 0
        self.guild_sock = None
        self._guild_dot = None
        self.dex_window = None
        self.settings_win = None
        # 마지막으로 있었던 일. 트레이 메뉴에서 보여준다.
        self.last_message = ""
        # 받아 놓고 아직 안 받아준 친구 요청 수.
        # 트레이에 숫자로 남긴다 - 화면에 아무 자국이 없다.
        self.friend_unseen = 0
        # 오늘 랜덤 배틀을 몇 판 더 걸 수 있나 (1.13, 트레이의 '랜덤 배틀 (N판 남음)'). 모르면 None.
        self.fight_left = None
        # 그다음 판이 연습판(하루 20판 뒤, 점수 없음)인가. None = 옛 서버라 모름 (그때는 20판에서 정말 막힌다).
        self.fight_practice = None
        # 게시판 (1.8.0): 서버가 알려 준 가장 최근 공지 번호. 마지막으로 본
        # 번호(settings.noticeSeen)보다 크면 탭과 트레이에 표시한다.
        self.board_notice = 0
        self.board_window = None
        # 1.9.0: 가장 최근 패치노트 글 번호(settings.patchSeen 과 견준다)와
        # 안 본 게시판 알림(내 글의 댓글, 내 댓글의 답글). 알림은 친구 요청처럼
        # 운영체제 알림으로 한 번 알리고 트레이에 수로 남긴다.
        self.board_patch = 0
        self.board_unseen = 0
        self._board_seen = set()     # 이미 알린 알림 번호
        self._board_first = True
        self.mypage_window = None
        # 새 기술머신 (1.11.0): 받고 가방에서 아직 안 본 수 (서버가 /api/me 의 tmNew 로 준다).
        # 있으면 가방 탭과 [기술머신] 에 점을 찍는다. 끄는 것은 기술머신 줄을 눌러 볼 때다.
        self.tm_new = 0
        # 키스톤이 있나 (서버가 /api/me 에 실어 준다). 메가진화한 모습으로
        # 걸어다니게 할 수 있는지를 이걸로 본다 (1.8.0).
        self.keystone = False
        # 도감 업적 알림 (시즌 3)
        self._ach_queue = []
        self._ach_known = set()
        self._ach_showing = False
        # 메가진화 (시즌 3): 바탕화면의 빛나는 돌과 저절로 받은 스톤 알림
        from .bond_stone import BondStones
        self.bond_stones = BondStones(self)
        # 타입 스프레이 남은 시간 (2.1.3, 게시판 #445): 바탕화면 오른쪽 아래 띠. 서버가 준 남은 초로 띄우고 끝나면 치운다
        from .boost_badge import BoostBadge
        self.boost_badge = BoostBadge(self)
        self._bond_queue = []
        self._bond_known = set()
        self._bond_showing = False
        # 이미 알린 요청. 폴링마다 같은 것을 또 띄우지 않기 위해서다.
        self._friend_seen = set()
        self._friend_first = True
        # 켜 둔 동안의 새 버전 확인.
        self._update_job = None
        self._update_asking = False
        self._anim_job = False
        self.arena = None
        # 대전을 받아 와서 투기장에 펴는 중 (watch_match 의 뒤 작업 - 그동안 arena 는 아직 None).
        self._match_loading = False
        # 대전 재생이 끝나면 부를 것 (after_match, 1.12.1).
        self._after_match = []
        self.battle = None
        # 레이드 (1.5.0). 탭·배틀 창·바탕화면 기둥.
        self.raid_window = None
        self.raid_battle = None
        self.raid_pillar = None
        self.user_id = None
        # 마지막으로 알린 회차. 같은 회차를 두 번 알리지 않는다.
        self._raid_told = None
        # 실시간 배틀 (1.6.0). 창 하나와, 초대를 물어보는 예약.
        self.live_battle = None
        # 내가 걸어 두고 아직 답을 못 받은 초대. 친구 탭이 이걸 보고
        # "수락을 기다리는 중" 을 띄운다 - 알림 한 줄은 금방 사라져서
        # 신청이 갔는지 안 갔는지 알 수가 없었다.
        self.live_pending = None
        self._live_job = None
        self._live_asking = False
        self._live_told = None
        # 서버가 놀러 가기 소켓으로 밀어 주는 것 (hello 의 push, 2.5.0). 여기 든 것은 폴링하지 않는다.
        self._pushes = set()
        self._update_hint_job = None
        self._quitting = False
        self._relogin = False
        self._sync_job = None
        # 부팅 때 켜진 것인지 손으로 켠 것인지. 인터넷이 아직 안 붙었을
        # 때 얼마나 기다려 줄지가 달라진다 (_retry_login).
        self.autostarted = autostart.started_by_autostart()
        self._login_try = 0

        # tk.Tk() 보다 **먼저** 해야 하는 것이 있다 (맥의 창 복구 대화상자).
        PLAT.before_tk()
        # 화면 테마의 글꼴도 tk.Tk() 전에 등록해야 Tk 이 본다 (기본 테마는 아무것도 안 한다).
        skins.register_fonts()
        self.root = tk.Tk()
        self.root.withdraw()
        # Dock/작업표시줄에는 안 뜨고 트레이 아이콘만 남는다.
        # tk.Tk() **뒤에** 불러야 한다 (Tk 이 정책을 되돌려 놓는다).
        PLAT.hide_from_dock()
        PLAT.dpi_aware()
        # 켤 때의 tk scaling 을 붙잡는다 (윈도우만, 게시판 #707): 켜 둔 사이 화면 배율이 바뀌면 새 글꼴만 커져서
        # 바탕화면에 떠 있던 글꼴(FONT_S)과 크기가 섞였다. 글꼴을 만들기 전에 건다.
        PLAT.pin_tk_scaling(self.root)
        U.init_fonts(self.root)
        apply_theme(self.root)
        # 포커스 지키기 (2.1.3, 게시판 #444): 바탕화면의 도트 · 이름표 · 연출 창이 떠도 쓰던 창의 포커스를 안
        # 가져가게 (윈도우 · 맥 - 다른 데서는 아무것도 안 한다). 긴급 숨기기가 이 위에 문지기를 더 세운다.
        from . import focus_guard
        focus_guard.install()
        # 창 투명도 (게시판 #566): 테두리 있는 창이 뜰 때마다 설정의 '창 투명도' 를 입힌다.
        from . import win_alpha
        win_alpha.install(self.root, lambda: self.settings)
        # 창을 띄울 화면 (게시판 #1060, 듀얼 모니터): ui_common.work_rect 가 창을 놓을 때마다 묻는다.
        self.root._poket_win_work = self._win_work
        # 긴급 숨기기 (1.10.3): 떠 있는 것을 전부 치웠다 되돌린다. 단축키는 설정에서 고른
        # 사람에게만 등록한다 (기본은 꺼짐). 트레이 메뉴에는 늘 있다.
        from . import hotkey as HOTKEY
        from . import stealth as STEALTH
        self.stealth = STEALTH.Stealth(self)
        self.hotkey = HOTKEY.Hotkey()
        self._hot_job = None
        self.boss_key_error = ""      # 단축키를 등록하지 못한 까닭 (설정 창이 보여 준다)
        self.apply_boss_key()

    # ---------------------------------------------------------------- 긴급 숨기기
    def stealth_on(self):
        return bool(self.stealth is not None and self.stealth.on)

    def toggle_stealth(self):
        """화면의 포스크탑을 전부 숨긴다 / 되돌린다 (단축키·트레이 메뉴)."""
        on = self.stealth.toggle()
        self.refresh_tray()
        return on

    def wake(self):
        """숨겨 둔 것이 있으면 되돌린다. 트레이 메뉴에서 다른 것을 고르면 먼저 이걸 한다 -
        숨긴 채로 창을 열면 아무것도 안 보여 고장처럼 보인다."""
        if self.stealth_on():
            self.stealth.show()
            self.refresh_tray()

    def boss_key(self):
        from . import hotkey as HOTKEY
        return HOTKEY.clean(self.settings.get("bossKey"))

    def apply_boss_key(self, combo=None):
        """설정에 적힌 단축키를 등록한다 (combo 를 주면 그것으로 바꿔 적고). (됐나, 까닭)."""
        from . import hotkey as HOTKEY
        if combo is not None:
            self.settings["bossKey"] = HOTKEY.clean(combo)
            config.save_settings(self.settings)
        want = self.boss_key()
        ok, why = self.hotkey.start(want)
        self.boss_key_error = "" if ok else why
        if not ok:
            config.log("긴급 숨기기 단축키를 등록하지 못했습니다 (%s): %s" % (want, why))
        if self._hot_job is not None:
            try:
                self.root.after_cancel(self._hot_job)
            except Exception:                               # noqa: BLE001
                pass
            self._hot_job = None
        if ok and want:
            self._hot_job = self.root.after(HOT_MS, self._hot_tick)
        self.refresh_tray()
        return ok, why

    def _hot_tick(self):
        """단축키가 눌렸는지 가끔 묻는다. 눌린 것은 다른 스레드(윈도우)나 이벤트 처리 중(맥)에
        표시만 해 두므로, Tk 를 건드리는 일은 여기서 한다."""
        self._hot_job = None
        try:
            if self.hotkey.fired():
                self.toggle_stealth()
        except Exception:                                   # noqa: BLE001
            import traceback
            config.log("긴급 숨기기 실패\n" + traceback.format_exc())
        if self.hotkey.combo and not self._quitting:
            self._hot_job = self.root.after(HOT_MS, self._hot_tick)

    # ---------------------------------------------------------------- 시작
    def check_update(self):
        """새 버전이 있으면 받아서 갈아탄다.

        갈아탔으면 True 를 돌려준다. 부르는 쪽은 그때 바로 끝내야 한다 —
        새 exe 가 이미 떠 있는데 이쪽도 살아 있으면 두 개가 같이 돈다.

        exe 로 묶여 있을 때만 한다. 개발 중(파이썬)에는 건드리지 않는다.
        맥에서는 아예 안 한다 - 릴리스에 올라간 것이 윈도우 zip 뿐이라
        받아 봐야 못 쓴다 (updater.supported 를 보라).
        """
        if not updater.is_frozen() or not updater.supported():
            return False
        # **옛 폴더를 지우기 전에** 등록해 둔 경로부터 지금 파일로 맞춘다.
        #
        # 바로 아래 cleanup_old() 가 지난 버전 폴더를 지우는데, 갈아탄 직후
        # 첫 실행에서는 Run 키가 아직 그 폴더의 exe 를 가리키고 있다. 지운
        # 다음에 고치려다 그 사이에 프로세스가 죽으면(백신 격리, 강제 종료,
        # 노트북 덮개) Run 키는 없는 파일을 가리킨 채 남는다. 윈도우는 그때
        # 아무 소리 없이 넘어가므로 다음 부팅부터 아무것도 안 뜨고, 안 뜨니
        # 스스로 고칠 기회도 영영 없다.
        #
        # **이미 등록돼 있을 때만** 손댄다. 여기서 새로 등록하면 아직
        # 로그인도 안 한 사람이 부팅 목록에 들어간다.
        if autostart.registered() is not None:
            autostart.sync(self.settings.get("autostart"))
        # 지난 버전 폴더를 치운다. 새 버전으로 갈아탄 직후라면 여기서 지워진다.
        try:
            updater.cleanup_old()
        except Exception:                                   # noqa: BLE001
            pass
        try:
            info = updater.check()
        except Exception as e:                              # noqa: BLE001
            config.log("업데이트 확인 실패: %s" % e)
            return False
        if not info:
            return False
        config.log("새 버전 %s 발견" % info["version"])
        try:
            result, new_exe = UpdateWindow(self.root, info).show(
                quiet=self.autostarted)
        except Exception as e:                              # noqa: BLE001
            config.log("업데이트 창 오류: %s" % e)
            return False
        if result == "updated" and new_exe:
            try:
                # 부팅으로 켜진 것이었다면 새 프로세스도 그렇게 알아야
                # 한다. 안 넘기면 갓 갈아탄 판이 '손으로 켠 것' 이 되어
                # 인터넷이 늦게 붙을 때 로그인 창을 띄워 버린다.
                updater.relaunch(new_exe,
                                 [autostart.FLAG] if self.autostarted else [])
                return True
            except Exception as e:                          # noqa: BLE001
                config.log("새 버전 실행 실패: %s" % e)
        return False

    def boot(self):
        if self.check_update():
            return self.quit()
        if self.autostarted:
            self._early_tray()
        self._login_try = 0
        self._auto_login()

    def _early_tray(self):
        """로그인 전이라도 트레이 아이콘은 띄운다 (부팅으로 켜졌을 때).

        인터넷이 늦게 붙는 PC 에서는 여기서부터 몇 분 동안 화면에 아무것도
        없다 - 창도, 트레이 아이콘도. 사용자에게는 "자동 시작이 안 됐다" 와
        구분이 안 된다. 게다가 그때 바탕화면 아이콘을 다시 누르면 "이미
        실행 중입니다, 숨겨진 아이콘에서 몬스터볼을 찾으세요" 가 뜨는데,
        찾으라는 그 아이콘이 없다.
        """
        if self._quitting:
            return
        if self.tray is None:
            self.tray = Tray(self)
            self.tray.start()

    def _auto_login(self):
        if self._quitting:
            return
        session = config.load_session()
        token = session.get("token")
        if not token:
            return self.show_login()
        api = apimod.Api(self.settings["server"], token)

        def done(r, err):
            if err:
                if self._retry_login(err):
                    return
                config.log("자동 로그인 실패: %s" % err)
                return self.show_login()
            self.api = api
            self.username = r["user"]["username"]
            config.save_session({"token": r["token"], "username": self.username,
                                 "expiresAt": r.get("expiresAt")})
            config.log("자동 로그인 성공: %s" % self.username)
            self.after_login()
        run_async(self.root, lambda: api.auto_login(token), done)

    def _retry_login(self, err):
        """서버가 아예 답을 안 했으면 잠시 뒤 다시 해 본다.

        **부팅 직후에는 인터넷이 아직 안 붙어 있다.** 그때 곧바로 로그인
        창을 띄우면, 사용자는 컴퓨터를 켜자마자 영문 모를 창부터 보고
        손으로 다시 켜야 한다.

        서버가 **거절한 것**(토큰 만료 같은 것)은 다시 해도 결과가 같다.
        그건 status 가 붙어서 온다. 아예 못 닿은 것만 status 가 0 이다.

        **ApiError 가 아닌 것은 다시 하지 않는다.** status 가 없다고 0 으로
        치면(getattr 의 기본값) 엉뚱한 오류까지 "인터넷이 없구나" 로 읽혀서,
        고쳐지지도 않을 일로 1분 반을 기다리게 된다.
        """
        if not isinstance(err, apimod.ApiError) or err.status != 0:
            return False
        if not self.autostarted and self._login_try >= MANUAL_LOGIN_TRIES:
            return False
        self._login_try += 1
        wait = min(RETRY_MAX_WAIT, 3 * (2 ** (self._login_try - 1)))
        config.log("서버에 못 닿았습니다. %d초 뒤 다시 (%d번째%s)"
                   % (wait, self._login_try,
                      ", 부팅이라 계속" if self.autostarted else ""))
        self.root.after(wait * 1000, self._auto_login)
        return True

    def show_login(self):
        # Dock 에 없는 앱이라 그냥 띄우면 다른 프로그램 뒤에서 뜬다.
        # 그러면 비밀번호를 칠 수가 없다.
        PLAT.activate()
        res = LoginWindow(self.root, self.settings).show()
        if not res:
            return self.quit()
        self.api = res["api"]
        self.username = res["user"]["username"]
        self.balls = res.get("balls") or 0
        self.money = res.get("money") or 0
        self.after_login()

    def after_login(self):
        def done(r, err):
            if err:
                return self._fatal("도감을 불러오지 못했습니다.\n%s"
                                   % getattr(err, "message", err))
            data, how = r
            self.dex = P.Pokedex(data)
            pet_size.set_dex(self.dex)          # 바탕화면 포켓몬 크기가 도감의 키를 본다 (2.6.4, #1144)
            config.log("도감 %s (%d종)" % (how, len(self.dex.species)))
            self.start_ui()
        run_async(self.root, lambda: apimod.load_pokedex(self.api), done)

    def start_ui(self):
        if self.overlay is None:
            self.overlay = Overlay(self.root, self.settings,
                                   on_pet_menu=self.pet_menu,
                                   on_pet_open=self.pet_open)
            self.overlay.start()
        if self.tray is None:
            self.tray = Tray(self)
            self.tray.start()
        else:
            self.refresh_tray()     # 로그인 전 메뉴를 제대로 된 것으로 바꾼다
        if self.wild is None:
            self.wild = WildController(self)
        if getattr(self, "fishing", None) is None:
            # 낚시 (다음 시즌). 카드가 와야(/api/me · GET /api/fish) 연못이 뜬다 - 서버가 모르면 아무것도 안 한다
            from .fishing import FishingController
            self.fishing = FishingController(self)
        if getattr(self, "garden", None) is None:
            # 열매 텃밭 (다음 시즌). 연못 기본 자리 오른쪽에 화단 - 카드가 와야(/api/me · GET /api/garden) 뜬다
            from .garden import GardenController
            self.garden = GardenController(self)
        self.overlay.avoid = [self.fishing.rect, self.garden.rect]     # 알 · 풀숲이 연못과 화단을 피한다
        self.overlay.alpha_also = [self.fishing.alpha_win, self.garden.alpha_win]   # '포켓몬 투명도' 도 따른다 (#1168)
        if self.expedition is None:
            from . import expedition_ui
            self.expedition = expedition_ui.Desk(self)
        if self.settings.get("championAsk", True) is False:
            self.champion_ask_sync(False)   # 독도 도전 받기를 꺼 두었다 - 서버에도 (다른 PC · 서버를 새로 올렸어도)
        if self.focus is None:
            from .focus_timer import FocusController
            self.focus = FocusController(self)
        if getattr(self, "olympics", None) is None:
            from .olympics import OlympicsController
            self.olympics = OlympicsController(self)
        if getattr(self, "airraid", None) is None:
            from .airraid import AirRaidController
            self.airraid = AirRaidController(self)
        if getattr(self, "arche", None) is None:
            from .arche import ArcheController
            self.arche = ArcheController(self)
        if getattr(self, "rift", None) is None:
            from .ui_rift import RiftController
            self.rift = RiftController(self)
        if getattr(self, "cup", None) is None:
            from .ui_cup import CupController
            self.cup = CupController(self)
        if getattr(self, "alarms", None) is None:
            # 포켓몬 알림 타이머 (이 PC 에만). 켤 때 꺼져 있던 사이 지난 알림을 '놓친 알림' 으로 한 번
            from .alarm import AlarmController
            self.alarms = AlarmController(self)
            self.alarms.start()
        if self.visit is None:
            # 앱이 켜져 있는 동안 늘 붙어 있다 - 붙어 있는 것이 '지금 놀러 올 수 있다' 는 뜻이다 (1.11.0)
            from . import visit as visit_mod
            self.visit = visit_mod.Visit(self).start()
        self._watch_right_click()
        # 다시 로그인했으면 알림 기록을 비운다. 다른 계정의 요청을
        # "이미 알렸다" 고 여기면 새 계정의 첫 요청을 놓친다.
        self._friend_seen = set()
        self._friend_first = True
        self.friend_unseen = 0
        self.fight_left = None
        self.fight_practice = None
        self.sync()
        # 첫 동기화가 실패하거나(서버가 깨는 중이라 느릴 수 있다) 도트를
        # 아직 못 받았으면 바탕화면이 비어 보인다. 잠시 뒤 한 번 더 맞춘다.
        self.root.after(2500, self._first_sync_retry)
        self.root.after(7000, self._first_sync_retry)
        # **로그인에 성공한 뒤에** 부팅 등록을 맞춘다.
        #
        # 예전에는 boot() 에서 했는데, 그러면 받아서 열어만 보고 가입은
        # 안 한 사람까지 부팅 목록에 들어간다. 그 사람은 다음부터 컴퓨터를
        # 켤 때마다 쓰지도 않는 프로그램의 로그인 창을 닫아야 하고, 그걸
        # 멈추려면 오히려 가입부터 해야 하는 처지가 된다.
        #
        # 여기서 하면 등록해 둔 경로가 지금 파일과 맞는지도 같이 고쳐진다.
        # 버전이 오르면 파일 이름이 바뀌기 때문에 필요한 일이다.
        autostart.sync(self.settings.get("autostart"))
        self._tell_autostart_once()
        self.wild.start()
        self.resume_battle()
        self._schedule_sync()
        self._schedule_update_check()
        self.notify("%s 님, 포스크탑을 시작했습니다." % self.username)
        self._tell_patchnotes_once()

    def _first_sync_retry(self):
        """바탕화면이 아직 비어 있으면 다시 맞춘다.

        가입 직후에는 서버가 자다 깨는 중이라 첫 요청이 느리거나 실패할 수
        있다. 그러면 포켓몬이 안 뜬 채로 다음 주기(90초)까지 기다리게 된다.
        """
        if self._quitting or not self.api or not self.overlay:
            return
        if self.overlay.pets or self._syncing:
            return          # 이미 받아오는 중이면 그대로 둔다
        config.log("바탕화면이 비어 있어 다시 맞춥니다")
        self.sync()

    def _fatal(self, msg):
        try:
            import tkinter.messagebox as mb
            mb.showerror("포스크탑", msg)
        except Exception:
            pass
        self.quit()

    # ---------------------------------------------------------------- 알림
    def _watch_right_click(self):
        """맥 전용 - 오른쪽 클릭을 Cocoa 쪽에서 받아 알맞은 곳으로 보낸다.

        Tk 은 앱이 활성이 아닐 때 온 오른쪽 클릭을 위젯에 전달하지
        않는다. Dock 에 안 뜨는 앱이라 거의 늘 비활성이므로, 그대로 두면
        포켓몬을 한 번 왼쪽 클릭해 앱을 깨우기 전에는 우클릭이 안 먹는다
        (platform_mac.watch_right_click 을 보라).
        """
        if not PLAT.NEEDS_HIT_TRACKING:      # 맥에서만 할 일이 있다
            return
        PLAT.watch_right_click()

        def pump():
            try:
                for x, y, num in PLAT.take_right_clicks():
                    self._right_click_at(x, y, num)
                self._unstick()
            except Exception:                               # noqa: BLE001
                import traceback
                config.log("우클릭 처리 실패\n" + traceback.format_exc())
            self.root.after(60, pump)
        self.root.after(60, pump)

    def _unstick(self):
        """마우스를 뗐는데 눌린 채로 굳은 도트를 풀어 준다.

        Tk 은 앱이 비활성일 때 '뗐다'(ButtonRelease)를 못 받는 일이 있다.
        그러면 도트가 누른 그 자리에 영영 서 있게 된다. 눌린 단추가
        하나도 없다고 맥이 말하면 풀어 준다.
        """
        if PLAT.mouse_buttons_down():
            return
        for pet in self._pets():
            if getattr(pet, "state", None) == "held":
                try:
                    pet.on_release(None)
                except Exception:                           # noqa: BLE001
                    pass

    def _pets(self):
        """지금 화면에 있는 도트 전부. 야생이 먼저다 (위에 있다)."""
        out = []
        if self.wild is not None and self.wild.pet is not None:
            out.append(self.wild.pet)
        if self.overlay is not None:
            out.extend(self.overlay.pets.values())
            out.extend(self.overlay.extra)
        return out

    def _right_click_at(self, x, y, num):
        """그 자리에 있는 것에게 오른쪽 클릭을 넘긴다.

        창 번호로 먼저 찾고, 못 찾으면 좌표로 찾는다. 창 번호가 확실한데,
        도트를 갈아끼우는 동안(진화)에는 잠깐 어긋날 수 있다.
        """
        fz = getattr(self, "fishing", None)
        if fz is not None and getattr(fz, "moving", None) is not None:
            # 낚시터 옮기기 중 (덮개가 영역을 덮고 있다). 덮개는 '오른쪽 클릭: 그만두기' 라고 적어 두었다 -
            # 밑의 풀숲 · 도트 · 연못에 넘기면 엉뚱한 메뉴가 뜨고 덮개는 그대로 남는다
            return fz._end_move()
        gd = getattr(self, "garden", None)
        if gd is not None and getattr(gd, "moving", None) is not None:
            return gd._end_move()                   # 텃밭 옮기기 중 - 연못과 같은 까닭
        wild = self.wild
        # 숨은 포켓몬(숨바꼭질 - wild.grass 의 Hider)은 왼쪽 클릭으로만 찾는다. 테두리 상자로 맞추면 그 창 뒤에 가려진
        # 몸 자리(남의 창 위)에서 누른 오른쪽 클릭까지 찾기가 된다
        if wild is not None and wild.grass is not None and not getattr(wild.grass, "is_hider", False):
            if self._hit(wild.grass, x, y, num):
                return wild.on_grass_click()
        # 낚시터 (다음 시즌): 창 번호가 맞으면 먼저. 테두리 상자로만 맞으면 도트 다음 - 연못 창은 넓어서
        # 그 위를 지나는 도트를 가로채면 안 된다
        pond = getattr(fz, "pond", None) if fz is not None else None
        if (pond is not None and num is not None
                and getattr(getattr(pond, "view", None), "win_number", None) == num):
            return fz.on_menu(_FakeEvent(x, y))
        # 텃밭 화단 (다음 시즌): 연못과 같다 - 창 번호면 먼저, 테두리 상자로만 맞으면 도트 다음
        planter = getattr(gd, "planter", None) if gd is not None else None
        if (planter is not None and num is not None
                and getattr(getattr(planter, "view", None), "win_number", None) == num):
            return gd.on_menu(_FakeEvent(x, y))
        for pet in self._pets():
            if self._hit(pet, x, y, num):
                # **도트가 스스로 정하게 둔다.** 야생 포켓몬은 우클릭이
                # 볼 던지기라 WildPet 이 on_menu 를 따로 갖고 있다.
                return pet.on_menu(_FakeEvent(x, y))
        if pond is not None and self._hit(pond, x, y, num):
            return fz.on_menu(_FakeEvent(x, y))
        if planter is not None and self._hit(planter, x, y, num):
            return gd.on_menu(_FakeEvent(x, y))

    @staticmethod
    def _hit(obj, x, y, num):
        view = getattr(obj, "view", None)
        if view is not None and getattr(view, "win_number", None) == num:
            return True
        try:
            win = getattr(obj, "win", None)
            if win is not None and not win.winfo_viewable():
                return False          # 숨긴 도트 (친구 집에 놀러 가 있는 동안 잠시 빠진 내 포켓몬)
            return (obj.x <= x < obj.x + obj.fw
                    and obj.y <= y < obj.y + obj.fh)
        except Exception:                                   # noqa: BLE001
            return False

    def notify(self, message):
        """무슨 일이 있었는지 한 줄.

        **윈도우 알림은 띄우지 않는다.** 이건 켜 두고 잊어버리는
        프로그램이다. 포켓몬을 잡을 때마다, 레벨이 오를 때마다 화면
        구석에서 알림이 튀어나오면 하던 일을 방해한다. 게임 안에서
        일어나는 일은 바탕화면에서 눈으로 보이는 것으로 충분하다 -
        풀숲이 흔들리고, 도트가 싸우고, 진화 연출이 돈다.

        대신 기록에는 남긴다. 나중에 "왜 그랬지" 를 따져볼 수 있어야 한다.
        그리고 놓치면 안 되는 것(상대가 걸어온 대전 같은 것)은 트레이
        메뉴에 표시로 남는다.

        조사는 여기서 한 번에 자연스럽게 고친다.
        """
        message = natural(message)
        config.log(message)
        self.last_message = message

    def toast(self, title, message, kind="update"):
        """운영체제 알림 한 번. 띄웠으면 True.

        **아무 일에나 쓰면 안 된다.** notify() 의 주석에 적힌 대로, 게임
        안에서 일어나는 일은 알림으로 띄우지 않는다. 잡을 때마다 화면
        구석에서 튀어나오면 하던 일을 방해하고, 결국 프로그램을 끄게 된다.

        여기로 올 수 있는 것은 **화면에 아무 자국도 남지 않는 일**뿐이다.
        새 버전과 친구 요청 둘이고, 목록은 patchnotes.TOAST_KINDS 에 있다.
        엉뚱한 kind 로 부르면 조용히 안 띄운다 - 나중에 누가 잡았다는
        알림을 여기로 보내려 할 때 그 자리에서 막히도록 둔 문이다.

        사용자가 설정에서 껐으면 안 띄운다. 그래도 기록에는 남기고,
        놓치면 안 되는 것은 트레이 메뉴에 숫자로 남아 있다.
        """
        config.log("[알림:%s] %s / %s" % (kind, title, message))
        if kind not in patchnotes.TOAST_KINDS:
            return False
        if not self.settings.get("notifyImportant", True):
            return False
        if self.tray is None:
            return False
        try:
            return bool(self.tray.toast(title, message))
        except Exception:                                   # noqa: BLE001
            return False

    def refresh_tray(self):
        if self.tray:
            self.tray.refresh()

    # ---------------------------------------------------------------- 동기화
    def _schedule_sync(self):
        if self._quitting:
            return
        # 로그아웃하고 다시 로그인하면 start_ui 가 한 번 더 돌아서 예약이
        # 한 벌 더 생긴다. 그대로 두면 로그인을 반복할 때마다 90초마다
        # 나가는 요청이 한 벌씩 늘어난다. 앞의 예약을 지우고 새로 건다.
        if self._sync_job is not None:
            try:
                self.root.after_cancel(self._sync_job)
            except Exception:                               # noqa: BLE001
                pass
        self._sync_job = self.root.after(
            max(15, self.settings["syncSeconds"]) * 1000, self._tick)

    def _tick(self):
        self.sync()
        self._schedule_sync()

    def request_sync(self):
        self.root.after(250, self.sync)

    def _sync_fetch(self):
        """동기화에서 받는 것 (바탕화면 포켓몬, me 또는 None, 친구 또는 None, 묶음으로 받았나). 작업 스레드에서 부른다.

        2.5.4: 셋을 요청 하나(/api/sync)로 받는다 - 요청마다 세션 확인 · HTTPS · 압축이 붙어 서버 부담이었다. 옛 서버(404)면
        그 뒤로는 예전처럼 따로 (바탕화면 -> me, me 실패는 넘어간다). 묶음이 다른 이유로 실패하면 이번만 따로 부르고 다음
        동기화에 다시 묶음을 본다. 401(세션 끊김)은 그대로 올린다 - 동기화가 세션 끊김으로 처리한다. 친구는 묶음이 아니면
        None 으로 돌려주고 부르는 쪽이 따로 받는다 (예전과 같은 차례 - 도트를 받은 뒤).
        """
        fn = getattr(self.api, "sync_bundle", None)
        if fn is not None and self._bundle_ok is not False:
            bundle = None
            try:
                bundle = fn()
                self._bundle_ok = True
            except Exception as e:                          # noqa: BLE001
                if getattr(e, "status", 0) == 401:
                    raise
                if getattr(e, "status", 0) == 404:
                    self._bundle_ok = False
            if isinstance(bundle, dict) and isinstance(bundle.get("pokemon"), list):
                return bundle["pokemon"], bundle.get("me") or None, bundle.get("friends") or None, True
        mons = self.api.desktop()
        me = None
        try:
            me = self.api.me()
        except Exception:                                   # noqa: BLE001
            pass
        return mons, me, None, False

    def _note_tools(self, bag):
        """바탕화면 도구가 가방에 있나 - 설정 · 트레이의 '낚시터 · 텃밭 보이기' 줄이 본다 (config.pond_used, 게시판 #1392)."""
        for ctl, tool in (("fishing", "OLDROD"), ("garden", "SPRAYDUCK")):
            c = getattr(self, ctl, None)
            if c is not None:
                c.owned = bool((bag or {}).get(tool))

    def sync(self):
        """바탕화면에 있어야 할 목록을 서버에서 받아 화면을 맞춘다.

        도트 내려받기는 작업 스레드에서 미리 끝내둔다. tk 스레드에서 받으면
        받는 동안 포켓몬들이 얼어붙는다.
        """
        if not self.api:
            return
        self._syncing = True

        def work():
            mons, me, friends, bundled = self._sync_fetch()
            # 메가진화한 모습으로 걷게 해 둔 포켓몬은 그 폼의 도트를 받는다 (1.8.0).
            # 키스톤은 방금 받은 me 로 본다 - 켜자마자의 첫 동기화에서도 맞게.
            stone = self.keystone
            if me is not None:
                stone = bool(((me.get("bond") or {}).get("keystone") or {}).get("has"))
            want = [(m.get("num"), T.skin(m)) for m in mons]
            # 폼(1.13)으로 바뀐 포켓몬은 그 폼의 도트도 받는다 (못 받으면 원래 모습으로 걷는다)
            want += [(m["formNum"], T.skin(m)) for m in mons if m.get("formNum")]
            want += self.dress_megas(mons, stone)
            # 장식을 낀 포켓몬은 머리 자리가 있는 meta 가 필요하다 (꾸미기, 버전 2)
            walk_cache.want_points(n for m in mons if DECO.parts(m.get("deco"))[0]
                                   for n in (look_num(m), m.get("num")))
            paths = sprite_cache.ensure_many(self.api, want)
            # 걷는 도트도 같이 받아 둔다. 없는 종은 알아서 건너뛴다.
            walks = walk_cache.ensure_many(self.api, want)
            self.undress_missing(mons, paths, walks)
            self._prebuild_walks(mons, walks)
            if me and me.get("eggs"):
                # 알 그림도 여기서 받아 둔다 (tk 스레드에서 받으면 멈춘다)
                from . import eggs_ui
                eggs_ui.fetch_icons(self.api, me.get("eggs"))
            # 친구 요청은 바탕화면에 아무 자국도 남지 않는다. 여기에
            # 얹어서 같이 받아 온다 - 이걸 위해 폴링을 새로 두지 않는다.
            # 실패해도 동기화 전체를 망치지 않는다(알림은 있으면 좋은
            # 것이고, 없다고 포켓몬이 안 걸어다녀서는 안 된다).
            if not bundled:
                try:
                    friends = self.api.friends()
                except Exception:                           # noqa: BLE001
                    pass
            return mons, paths, me, walks, friends

        def done(r, err):
            self._syncing = False
            if err:
                config.log("동기화 실패: %s" % err)
                # 세션이 끊긴 거라면 조용히 실패만 하고 있으면 안 된다.
                # 포켓몬이 사라진 채로 계속 돌아가서 사용자는 이유를 모른다.
                if getattr(err, "status", 0) == 401:
                    self.on_session_lost()
                return
            mons, paths, me, walks, friends = r
            if me:
                if me.get("balls", self.balls) != self.balls:
                    self.bag_changed()      # 선물 · 다른 PC 에서 쓴 볼 - 열어 둔 가방도 맞춘다 (게시판 #711)
                self.balls = me.get("balls", self.balls)
                self.money = me.get("money", self.money)
                # 포켓몬과 집중하기: 진행 중인 집중을 이어 받는다 (다른 PC · 다시 켠 앱). 아래 알림보다 먼저
                if "focus" in me and self.focus is not None:
                    self.focus.note(me.get("focus"))
                # 포스크탑 올림픽: 2시 중계를 예약한다 (켰을 때 경기 중이면 남은 종목부터). 옛 서버는 칸이 없다
                if "olympics" in me and getattr(self, "olympics", None) is not None:
                    self.olympics.note(me.get("olympics"))
                # 공습 (2.3.0): 그날 시각을 예약한다. 옛 서버는 칸이 없다
                if me.get("airraid") and getattr(self, "airraid", None) is not None:
                    self.airraid.note(me.get("airraid"))
                # 아르케의 여섯 봉인 (2.4.0): 기간이면 일지 폴링을 켠다. 옛 서버는 칸이 없다
                if "arche" in me and getattr(self, "arche", None) is not None:
                    self.arche.note(me.get("arche"))
                # 시간의 균열 (시즌 8): 이벤트 창 안이면 카드 (탭 · 트레이 줄 · 집결 빛기둥 · 돌던 판 이어 열기), 밖이면 None.
                # 옛 서버는 칸이 없다
                if "rift" in me and getattr(self, "rift", None) is not None:
                    self.rift.note(me.get("rift"))
                # 랜덤 배틀컵 (시즌 9): 기간 안이면 카드 (탭 · 트레이 줄 · 찾은 상대), 밖이면 None. 옛 서버는 칸이 없다
                if "cup" in me and getattr(self, "cup", None) is not None:
                    self.cup.note(me.get("cup"))
                self._note_tools(me.get("bag"))
                # 낚시 (다음 시즌): 연못 · 입질 준비(ready) · 낚인 야생. 열리기 전엔 None, 옛 서버는 칸이 없다
                if "fish" in me and getattr(self, "fishing", None) is not None:
                    self.fishing.note(me.get("fish"))
                # 열매 텃밭 (다음 시즌): 화분 셋 · 다음 단계 시각 · 오늘 먹인 포켓몬. 열리기 전엔 None, 옛 서버는 칸이 없다
                if "garden" in me and getattr(self, "garden", None) is not None:
                    self.garden.note(me.get("garden"))
                quiet = self.focus_quiet()
                # 운영자가 보낸 선물. 서버가 /api/me 에서 이미 지급했고
                # 여기서는 알리기만 한다.
                self.announce_gifts(me.get("gifts") or [])
                # 도감 업적 (시즌 3). 선물처럼 연출이 끝난 뒤 한 창에 묶어 알린다.
                # 집중하는 동안은 미룬다 - 서버가 '안 본 것' 으로 남겨 둬서 끝난 뒤 다음 동기화에 온다
                if not quiet:
                    self.announce_achievements(
                        (me.get("achievements") or {}).get("unseen") or [])
                # 저절로 받은 메가스톤 (시즌 3). 업적과 같은 식으로 알린다.
                self.announce_bond((me.get("bond") or {}).get("got") or [])
                # 게시판의 새 공지 (1.8.0). 탭과 트레이 메뉴에 표시만 한다.
                # 1.9.0: 새 패치노트와 내 글·댓글에 달린 댓글도 같이 실려 온다.
                self.note_board(me.get("board"))
                self.keystone = bool(((me.get("bond") or {}).get("keystone") or {}).get("has"))
                self.user_id = (me.get("user") or {}).get("id", self.user_id)
                # 길드 채팅 (1.10.1): 안 읽은 줄이 있으면 길드 탭에 점
                self.note_guild(me.get("guild"))
                # 새 기술머신 (1.11.0): 안 본 것이 있으면 가방 탭에 점
                if "tmNew" in me:
                    self.note_tms(me.get("tmNew"))
                # 오늘 남은 랜덤 배틀 (1.13): 트레이 메뉴에 적는다. 옛 서버는 안 실어 준다 (그러면 숫자 없이).
                if "fight" in me:
                    self.fight_left = (me.get("fight") or {}).get("left")
                    self.fight_practice = (me.get("fight") or {}).get("practice")
                # 탐험 파견 (1.10.4): 돌아온 것이 있으면 바탕화면에 보따리를 놓는다
                if self.expedition is not None and "expedition" in me and not quiet:
                    self.expedition.note(me.get("expedition"))
                # 스프레이 · 버닝 부스터 남은 시간 (2.1.3 · 2.5.9 #1016): 오른쪽 아래 띠
                if "boosts" in me:
                    self.boost_badge.note(me.get("boosts"))
                # 레이드 안내(announce_raid)는 1.10.0 에서 끊었다 - 레이드 탭을 뺐으므로
                # 빛기둥·결과 알림이 없는 탭을 가리키면 안 된다 (ui_hub.TABS 를 보라).
                # 실시간 배틀. 걸려온 초대·싸우던 판·안 본 결과가 있으면
                # 한 번 더 물어본다 (여기 실린 것은 요약이라 판 자체는 없다).
                live = me.get("live")
                if live and (live.get("invited") or live.get("state") == "fighting"
                             or live.get("unseen")):
                    self.check_live()
            if self.overlay:
                added = self.overlay.sync(mons or [], paths or {}, walks or {})
                self._check_battle_mine()          # 싸우던 포켓몬이 파티에서 빠졌나 (게시판 #218)
                # 빛나는 돌 표식. 새로 올라온 도트에도 붙어야 하므로 sync 뒤에.
                if me is not None and "bond" in me:
                    self.bond_stones.sync(me.get("bond"))
                else:
                    self.bond_stones.apply()
                if me is not None and "eggs" in me:
                    self.overlay.sync_eggs(me.get("eggs") or [])
                    if not self.focus_quiet():          # 부화 연출은 집중이 끝난 뒤에
                        self.announce_hatch(me.get("eggs") or [])
                if self.focus is not None:
                    self.focus.on_pets_synced()        # 집중 포켓몬이 빠졌으면 끝낸다 · 새 도트는 숨긴다
                self._prefetch_anims(mons or [])
                self.prebuild_deco(list(self.overlay.pets.values()))    # 꾸미기를 바꿨으면 다른 동작을 미리
                # 배틀 중에 새 도트가 생기면(창에서 바탕화면에 올렸을 때)
                # '항상 위' 맨 위에 놓여 체력바 층을 가린다. 체력바 틱은 더
                # 이상 순서를 올리지 않으므로(메뉴 위로 올라오던 원인이라
                # 뺐다) 새 창이 생긴 여기서 한 번 올린다.
                layer = (getattr(self.battle, "layer", None)
                         if self.battle else None)
                if added and layer:
                    try:
                        layer.raise_above()
                    except Exception:                       # noqa: BLE001
                        pass
            self.announce_friends(friends)
            self.refresh_tray()
        run_async(self.root, work, done)

    def open_alarms(self, pet=None):
        """포켓몬 알림 타이머 창 (트레이 · 오른쪽 클릭)."""
        from . import alarm as alarm_mod
        return alarm_mod.open_alarms(self, pet)

    def open_focus(self, pet=None):
        """포켓몬과 집중하기 창 (트레이 · 오른쪽 클릭 · 집중 포켓몬 두 번 누르기)."""
        from . import ui_focus
        return ui_focus.open_focus(self, pet)

    def open_olympics(self, pet=None):
        """포스크탑 올림픽 창 (트레이 · 오른쪽 클릭)."""
        from . import ui_olympics
        return ui_olympics.open_olympics(self, pet)

    def open_arche(self, pet=None):
        """아르케의 발굴 일지 (트레이 · 오른쪽 클릭 · 허브 탭)."""
        a = getattr(self, "arche", None)
        return a.open_window() if a is not None else None

    def close_olympics(self):
        """로그아웃 · 세션 끊김: 올림픽 중계 · 예약 · 창을 치운다. 공습(2.3.0) 예약 · 장면도 같이."""
        o = getattr(self, "olympics", None)
        if o is not None:
            o.clear()
        r = getattr(self, "airraid", None)
        if r is not None:
            r.clear()
        a = getattr(self, "arche", None)          # 아르케 (2.4.0): 폴링 · 현상 · 일지 · 전설 창
        if a is not None:
            a.clear()
        rf = getattr(self, "rift", None)           # 시간의 균열 (시즌 8): 빛기둥 · 판 창 · 대기열 지키기
        if rf is not None:
            rf.clear()
        cp = getattr(self, "cup", None)            # 랜덤 배틀컵 (시즌 9): 상대 발견 카드 · 대기열 지키기
        if cp is not None:
            cp.clear()
        w = getattr(self, "olympics_window", None)
        if w is not None:
            try:
                w.close()
            except Exception:                               # noqa: BLE001
                pass
        self.olympics_window = None

    def close_focus(self):
        """로그아웃 · 회원탈퇴 · 세션 끊김: 집중 모드(시간표 · 1초 틱 · 맥박)와 집중 창 · 알림 창을 치운다.
        서버는 부르지 않는다 - 맥박이 끊기면 스스로 닫는다. 알림 목록은 이 PC 것이라 그대로 둔다."""
        if getattr(self, "focus", None) is not None:
            self.focus.clear()
        for name in ("focus_window", "alarm_window"):
            w = getattr(self, name, None)
            if w is not None:
                try:
                    w.close()
                except Exception:                           # noqa: BLE001
                    pass
            setattr(self, name, None)

    def focus_quiet(self):
        """포켓몬과 집중하는 중인가 - 그동안 업적 · 탐험 보따리 · 알 부화 알림을 미룬다 (화면이 조용해야 한다).
        포스크탑 올림픽 중계 중에도 같다 (업적 창이 경기 한가운데 뜨던 것 - 데모 11/06)."""
        f = getattr(self, "focus", None)
        return bool(f is not None and f.active()) or _oly_on(self) or _raid_on(self)

    def on_session_lost(self):
        """세션이 만료되거나 계정이 사라졌을 때 다시 로그인 받는다."""
        if self._quitting or self._relogin:
            return
        self._relogin = True
        config.log("세션이 끊겨서 다시 로그인을 요청합니다")
        self.notify("로그인이 만료되었습니다. 다시 로그인해 주세요.")
        config.clear_session()
        # 투기장을 먼저 접는다. overlay.clear() 만 하면 locked 가 남아서
        # 다시 로그인해도 바탕화면이 영영 빈 채로 있는다. 놀러 가기도 같다 (1.11.0).
        self._stop_visit()
        self.close_arena()
        self.close_focus()              # 서버는 맥박이 끊기면 스스로 닫는다 - 다시 로그인하면 동기화가 이어 받는다
        self.close_olympics()
        if self.wild:
            self.wild.stop()
        self._clear_fishing()
        self._clear_garden()
        if self.expedition:
            self.expedition.clear()
        if self.overlay:
            self.overlay.clear()
        self.close_windows()
        if self.battle:
            self.battle.close()
        self.api = None
        self.username = None
        self.balls = 0
        self.money = 0
        self.refresh_tray()
        try:
            self.show_login()
        finally:
            self._relogin = False

    # ---------------------------------------------------------------- 메뉴 동작
    def _tab(self, key):
        """창 하나를 띄우고 그 탭으로 간다.

        예전에는 메뉴마다 창을 따로 띄웠다. 가방을 보다가 상점에 가려면
        트레이로 돌아가야 했고 창이 여섯 개까지 겹쳤다.

        탭 내용은 예전 창 클래스를 그대로 쓴다 - 다른 코드가 아직
        self.box_window 같은 이름으로 찾으므로 여기서 채워 준다.
        """
        # 창을 열 때는 앞으로 나온다. Tk 의 자동 활성화를 막아 두었으므로
        # (platform_mac.keep_focus) 여기서 직접 불러야 한다.
        PLAT.activate()
        if not self.hub:
            self.hub = ui_hub.make(self)        # 화면 테마가 허브를 따로 그리면 그것으로
            self._paint_notice()
            self._guild_dot = None
            self._paint_guild()
            if self.expedition is not None:
                self.expedition._badge()       # 돌아온 보따리가 있으면 탐험 탭에 점
            self._paint_tms()                  # 안 본 기술머신이 있으면 가방 탭에 점
        self.hub.show(key)
        return self.hub.panes.get(key)

    def open_box(self):
        self.box_window = self._tab("box")

    def open_shop(self):
        self.shop_window = self._tab("shop")

    def open_bag(self):
        self.bag_window = self._tab("bag")

    def open_tms(self):
        # 기술머신은 가방 탭 안의 한 칸이다 (1.8.0, ui_bag_tabs)
        pane = self._tab("bag")
        self.bag_window = self.tm_window = pane
        if pane is not None:
            pane.show("tms")

    # 가방 속이 바뀌었을 때 (게시판 #711 사뚱). 가방 탭의 도구 칸은 처음 열 때 읽은 개수를 그대로 보여 줘서, 볼을 다
    # 던진 뒤에도 열어 둔 가방에는 볼이 남아 보였다. 볼을 던지거나 잡거나 사고팔거나 탐험 보상을 받으면 여기를 부른다.
    BAG_RELOAD_MS = 1500      # 보고 있을 때 바뀐 뒤 이만큼 기다렸다 다시 읽는다 (이어 던지기 - 바뀐 것을 모아 한 번에)
    BAG_RELOAD_GAP = 8.0      # 저절로 다시 읽기는 이보다 자주 안 한다 (초) - 읽기 한 번이 상점 · 포켓몬 목록 · 그림이라 무겁다

    def bag_changed(self):
        """가방 속이 바뀌었다. 열어 둔 도구 칸에 표시(stale)해 두면 다시 볼 때 가방 탭이 읽는다 (BagTabs.on_shown).
        지금 그 칸을 보고 있으면 잠깐 뒤 **한 번만** 다시 읽는다 - 예약이 걸려 있으면 더 걸지 않는다."""
        hub = self.hub
        tabs = hub.panes.get("bag") if hub else None
        pane = getattr(tabs, "bag", None) if tabs is not None else None
        if pane is None or not getattr(pane, "alive", False):
            return
        pane.stale = True
        if (hub.current != "bag" or getattr(tabs, "current", None) != "items"
                or getattr(pane, "_stale_job", None) is not None):
            return

        def go():
            pane._stale_job = None
            if not pane.alive or not pane.stale:
                return
            if getattr(pane, "_loading", False):
                # 읽는 중이다 (팔기 · 쓰기 뒤). 그것이 끝난 뒤에 다시 본다 - 읽기 시작한 뒤에 바뀐 것은 stale 로 남는다
                pane._stale_job = self.root.after(self.BAG_RELOAD_MS, go)
                return
            pane.reload(quiet=True)
        wait = (getattr(pane, "_loaded_at", 0.0) + self.BAG_RELOAD_GAP - time.time()) * 1000
        pane._stale_job = self.root.after(int(max(self.BAG_RELOAD_MS, wait)), go)

    def open_board(self, post=None, kind=None):
        """게시판을 연다. post 가 있으면 그 글로, kind 가 있으면 그 칸으로."""
        pane = self.board_window = self._tab("board")
        if pane is None:
            return
        try:
            if post:
                pane.open_post(int(post))
            elif kind:
                pane.show_kind(kind)
        except Exception as e:                              # noqa: BLE001
            config.log("게시판 열기 오류: %s" % e)

    def open_patchnotes(self):
        """패치노트를 본다. 게시판의 패치노트 칸이다 (1.9.0 - 예전의 '새로운 기능' 창)."""
        self.open_board(kind="patch")

    def open_mypage(self):
        self.mypage_window = self._tab("my")

    # ---------------- 게시판의 새 공지 ----------------
    @property
    def notice_unseen(self):
        try:
            return int(self.board_notice or 0) > int(self.settings.get("noticeSeen") or 0)
        except (TypeError, ValueError):
            return False

    def note_notice(self, latest):
        """서버가 알려 준 가장 최근 공지 번호 (sync 에 실려 온다)."""
        try:
            latest = int(latest or 0)
        except (TypeError, ValueError):
            return
        if latest != self.board_notice:
            self.board_notice = latest
            self._paint_notice()

    def mark_notice_seen(self, latest=None):
        """게시판을 열어 공지를 봤다. 표시를 끈다."""
        try:
            n = max(int(latest or 0), int(self.board_notice or 0))
        except (TypeError, ValueError):
            return
        self.board_notice = max(self.board_notice, n)
        if n > int(self.settings.get("noticeSeen") or 0):
            self.settings["noticeSeen"] = n
            config.save_settings(self.settings)
        self._paint_notice()

    def _paint_notice(self):
        if self.hub:
            self.hub.set_badge("board", self.notice_unseen or self.patch_unseen
                               or self.board_unseen > 0)
        self.refresh_tray()

    # ---------------- 새 기술머신 (1.11.0) ----------------
    # 잡다가·배틀에서·탐험에서 기술머신을 얻어도 알림 한 줄이 지나가면 끝이었다. 무엇을 얻었는지
    # 가방을 열어 358줄을 훑어야 알았다. 받은 것은 서버가 '안 봄' 으로 적어 두고(tm_owned.seen),
    # 여기서는 그 수로 가방 탭과 [기술머신] 에 점을 찍는다. 줄의 노란 점은 ui_tms 가 찍는다.
    def _tm_pane(self):
        """떠 있는 기술머신 칸 (가방 탭 안). 없으면 None."""
        bag = self.hub.panes.get("bag") if self.hub else None
        pane = getattr(bag, "tms", None) if bag is not None else None
        return pane if pane is not None and getattr(pane, "alive", False) else None

    def note_tms(self, n, reload=True):
        """안 본 기술머신 수. 늘었으면 떠 있는 기술머신 칸을 새로 읽는다 (새 줄이 '가진 것' 이 된다)."""
        try:
            n = max(0, int(n or 0))
        except (TypeError, ValueError):
            return
        grew = n > self.tm_new
        self.tm_new = n
        self._paint_tms()
        pane = self._tm_pane() if (grew and reload) else None
        if pane is not None:
            try:
                pane.reload()
            except Exception:                               # noqa: BLE001
                pass

    def got_tm(self, n=1):
        """방금 기술머신을 주웠다 (잡기·배틀·탐험 결과). 다음 동기화를 기다리지 않고 점을 켠다."""
        self.note_tms(self.tm_new + max(0, int(n or 0)))

    def _paint_tms(self):
        on = self.tm_new > 0
        if not self.hub:
            return
        try:
            self.hub.set_badge("bag", on)
        except Exception:                                   # noqa: BLE001
            pass
        bag = self.hub.panes.get("bag")
        if bag is not None and hasattr(bag, "badge_tms"):
            try:
                bag.badge_tms(on)
            except Exception:                               # noqa: BLE001
                pass

    # ---------------- 길드 채팅 표시 (1.10.1) ----------------
    # 1.10.0 에서는 길드 탭을 한 번 열어야 점이 찍혔다 (그 탭의 웹소켓이 듣는 것이라).
    # 프로그램을 켜고 다른 탭만 보던 사람은 채팅이 온 줄 몰랐다.
    def _guild_pane(self):
        """떠 있는 길드 탭. 없으면 None."""
        pane = self.hub.panes.get("guild") if self.hub else None
        return pane if pane is not None and getattr(pane, "alive", False) else None

    @property
    def guild_unseen(self):
        try:
            return int(self.guild_chat or 0) > int(self.settings.get("guildChatSeen") or 0)
        except (TypeError, ValueError):
            return False

    def note_guild(self, card):
        """동기화에 실려 온 길드 안내 ({"id", "chat"}). 길드가 없으면 None."""
        gid = (card or {}).get("id") if isinstance(card, dict) else None
        try:
            latest = int((card or {}).get("chat") or 0) if gid else 0
        except (TypeError, ValueError, AttributeError):
            latest = 0
        # 같은 길드면 웹소켓으로 먼저 안 번호가 더 클 수 있다 - 뒤로 물리지 않는다
        self.guild_chat = max(latest, self.guild_chat) if gid and gid == self.guild_id else latest
        self.guild_id = gid
        if gid:
            self._guild_first_sight(latest)
        self.guild_friendly(bool(gid))
        self._watch_guild(bool(gid))
        self._paint_guild()

    def _guild_first_sight(self, latest):
        """이 PC 가 이 계정·이 길드의 채팅을 처음 본다면, 지금까지의 줄은 본 것으로 친다 (1.10.2).

        '본 데' 는 PC 마다 적는다. 처음에는 0 이라, 1.10.1 로 올린 직후나 새 PC 에서는 이미
        읽은 옛 줄 때문에 점이 켜졌다 - 내 길드에는 새 말이 없는데 점이 떠서 다른 길드의 일로
        켜지는 것처럼 보였다. 계정이나 길드가 바뀌어도 새로 잡는다: 줄 번호는 길드를 가리지
        않고 이어지므로, 앞 길드에서 적어 둔 번호를 새 길드에 그대로 대면 안 된다.
        """
        if self.user_id is None:
            return                           # 아직 누구인지 모른다 - 엉뚱한 주인으로 적지 않는다
        who = "%s:%s" % (self.user_id, self.guild_id)
        had = self.settings.get("guildChatFor")
        if had == who:
            return
        try:
            seen = int(self.settings.get("guildChatSeen") or 0)
        except (TypeError, ValueError):
            seen = 0
        # 주인 표시 없이 번호만 있으면 1.10.1 에서 읽어 둔 것이다 - 그대로 쓴다
        if had or not seen:
            self.settings["guildChatSeen"] = int(latest or 0)
        self.settings["guildChatFor"] = who
        try:
            config.save_settings(self.settings)
        except Exception:                                   # noqa: BLE001
            pass

    def note_guild_chat(self, mid):
        """방금 온 채팅 줄의 번호 (웹소켓). 남이 쓴 줄만 넘긴다."""
        try:
            mid = int(mid or 0)
        except (TypeError, ValueError):
            return
        if mid > self.guild_chat:
            self.guild_chat = mid
        self._paint_guild()

    def mark_guild_chat_seen(self, latest=None):
        """채팅 칸에서 거기까지 읽었다."""
        try:
            n = int(latest or 0)
        except (TypeError, ValueError):
            return
        if n > int(self.settings.get("guildChatSeen") or 0):
            self.settings["guildChatSeen"] = n
            config.save_settings(self.settings)
        self._paint_guild()

    def _paint_guild(self):
        """길드 탭의 점: 안 읽은 채팅이 있고, 지금 길드 탭을 보고 있지 않을 때."""
        if not self.hub:
            return
        pane = self._guild_pane()
        looking = False
        if pane is not None:
            try:
                looking = bool(pane.pane_visible())
            except Exception:                               # noqa: BLE001
                looking = False
        on = bool(self.guild_unseen and not looking)
        if on == self._guild_dot:
            return
        self._guild_dot = on
        try:
            self.hub.set_badge("guild", on)
        except Exception:                                   # noqa: BLE001
            pass

    def guild_friendly(self, on=True):
        """길드 친선전을 들고 있는 것 (ui_spectate.Friendly). 길드에 들어 있는 동안만 있다."""
        if on and self.friendly is None:
            from . import ui_spectate
            self.friendly = ui_spectate.Friendly(self)
        elif not on and self.friendly is not None:
            self.friendly.close()
            self.friendly = None
        return self.friendly

    def _watch_guild(self, on):
        """길드 탭이 안 떠 있는 동안 채팅이 오는지 듣는다. 탭이 뜨면 그 탭의 웹소켓이 듣는다
        (한 PC 에서 연결을 둘씩 쓰지 않는다 - 서버는 한 사람에 셋까지만 받는다)."""
        if not on or self._guild_pane() is not None:
            return self._stop_guild_sock()
        if self.guild_sock is not None and getattr(self.guild_sock, "gave_up", None):
            self._stop_guild_sock()
        if self.guild_sock is None:
            try:
                from . import ui_guild
                self.guild_sock = ui_guild.make_socket(self, self._on_guild_ws)
            except Exception:                               # noqa: BLE001
                self.guild_sock = None

    def _stop_visit(self):
        """놀러 가기를 끝내고(손님이었으면 내 도트를 되살린다) 소켓을 뗀다. 몇 번 불러도 된다."""
        v, self.visit = self.visit, None
        if v is not None:
            try:
                v.stop()
            except Exception:                               # noqa: BLE001
                pass

    def _stop_guild_sock(self):
        sock, self.guild_sock = self.guild_sock, None
        if sock is not None:
            try:
                sock.stop()
            except Exception:                               # noqa: BLE001
                pass

    def _on_guild_ws(self, ev):
        t = (ev or {}).get("t")
        if self.friendly is not None and t in ("live", "friendly", "friendly_fight", "watchers"):
            self.friendly.on_event(ev)       # 길드 친선전 (ui_spectate)
            return
        if t == "chat":
            m = ev.get("m") or {}
            if not m.get("system") and m.get("userId") != self.user_id:
                self.note_guild_chat(m.get("id"))
        elif t == "left":
            self._stop_guild_sock()          # 길드에서 나왔다. 다음 동기화가 정리한다

    # ---------------- 새 패치노트 (1.9.0) ----------------
    @property
    def patch_unseen(self):
        try:
            return int(self.board_patch or 0) > int(self.settings.get("patchSeen") or 0)
        except (TypeError, ValueError):
            return False

    def mark_patch_seen(self, latest=None):
        """게시판의 패치노트 칸을 열어 봤다. 표시를 끈다."""
        try:
            n = max(int(latest or 0), int(self.board_patch or 0))
        except (TypeError, ValueError):
            return
        self.board_patch = max(self.board_patch, n)
        if n > int(self.settings.get("patchSeen") or 0):
            self.settings["patchSeen"] = n
            config.save_settings(self.settings)
        self._paint_notice()

    def note_board(self, card):
        """동기화에 실려 온 게시판 소식 - 새 공지·새 패치노트·내 알림."""
        card = card or {}
        self.note_notice(card.get("notice"))
        try:
            patch = int(card.get("patch") or 0)
        except (TypeError, ValueError):
            patch = 0
        changed = patch != self.board_patch
        self.board_patch = max(self.board_patch, patch)
        if "patchSeen" not in self.settings and patch:
            # 처음 깐 사람에게 옛 패치노트 마흔 개가 다 '새 글' 일 수는 없다.
            # 지금 것까지는 본 것으로 친다. 방금 갈아탄 사람은 이번 판의 글
            # 하나만 새 글이다 (_tell_patchnotes_once 가 표시해 둔다).
            fresh = bool(getattr(self, "_patch_fresh", False))
            self.settings["patchSeen"] = patch - 1 if fresh else patch
            config.save_settings(self.settings)
            changed = True
        self.announce_board(card.get("notify"))
        if changed:
            self._paint_notice()

    def set_board_unseen(self, n):
        """화면이 방금 서버에서 들은 안 본 알림 수 (마이페이지). 다음 동기화를
        기다리지 않고 탭의 점과 트레이의 수를 바로 맞춘다."""
        try:
            n = max(0, int(n or 0))
        except (TypeError, ValueError):
            return
        if n != self.board_unseen:
            self.board_unseen = n
            self._paint_notice()

    def announce_board(self, notify):
        """내 글에 댓글이, 내 댓글에 답글이 달렸다. 친구 요청과 같은 식으로 알린다.

        **켤 때 이미 쌓여 있던 것은 수만 한 번 알린다** (announce_friends 와 같은
        이유). 그 뒤에 새로 오는 것은 누가 무슨 글에 달았는지까지 알려 준다.
        글을 열어 보면 서버가 본 것으로 치므로 다음 동기화에 수가 줄어든다.
        """
        if not isinstance(notify, dict):
            return
        items = [x for x in (notify.get("items") or []) if x.get("id") is not None]
        try:
            count = int(notify.get("count") or 0)
        except (TypeError, ValueError):
            count = len(items)
        if count != self.board_unseen:
            self.board_unseen = count
            self._paint_notice()
        fresh = [x for x in items if x["id"] not in self._board_seen]
        self._board_seen.update(x["id"] for x in items)
        first, self._board_first = self._board_first, False
        if not fresh:
            return
        where = "게시판이나 마이페이지에서 볼 수 있습니다."
        if first and count > 1:
            self.toast("게시판에 새 댓글 %d개가 있습니다" % count, where, kind="board")
            return
        if len(fresh) == 1:
            x = fresh[0]
            what = "답글" if x.get("kind") == "reply" else "댓글"
            self.toast("%s 님이 %s을 남겼습니다" % (x.get("actor") or "?", what),
                       "%s — %s" % (x.get("title") or "", x.get("snippet") or ""),
                       kind="board")
        else:
            names = []
            for x in fresh:
                if x.get("actor") and x["actor"] not in names:
                    names.append(x["actor"])
            self.toast("게시판에 새 댓글 %d개가 달렸습니다" % len(fresh),
                       ", ".join(names[:4]), kind="board")
        self.notify("게시판에 새 댓글이 달렸습니다 - %d개" % len(fresh))

    # ---------------- 배우려고 기다리는 기술 ----------------
    # 레벨업으로 배울 기술이 생겼는데 자리가 네 개 다 찼을 때다. 서버는
    # 밀어내지 않고 적어만 두고(pokemon.pending), 여기서 물어본다.
    #
    # **배틀이 끝난 뒤에 띄운다.** 싸우는 도중에 창이 튀어나오면 연출이
    # 끊기고, 자동으로 도는 배틀이라 사용자가 화면을 안 보고 있을 수도 있다.
    def want_learn(self, mon_id, name=""):
        if not mon_id:
            return
        for i, (mid, _n) in enumerate(self._learn_queue):
            if mid == mon_id:
                return              # 이미 줄에 있다
        self._learn_queue.append((int(mon_id), name or "포켓몬"))
        self.root.after(900, self._ask_learn)

    def _ask_learn(self):
        if self._learn_asking or self._quitting or not self._learn_queue:
            return
        # 배틀이나 진화 연출 중이면 기다린다. 창이 겹치면 무엇을 고르는
        # 중인지 알 수 없다.
        if (self.battle or self.arena or getattr(self, "evolving", None)
                or getattr(self, "gym_battle", None)):
            return self.root.after(1500, self._ask_learn)
        self._learn_asking = True
        mon_id, name = self._learn_queue[0]

        def work():
            return self.api.pokemon()

        def done(r, err):
            if err or self._quitting:
                self._learn_asking = False
                self._learn_queue.pop(0) if self._learn_queue else None
                return
            mons = r if isinstance(r, list) else (r or {}).get("pokemon") or []
            mon = next((m for m in mons if m.get("id") == mon_id), None)
            pending = list((mon or {}).get("pending") or [])
            moves = list((mon or {}).get("moves") or [])
            if not mon or not pending:
                self._learn_asking = False
                if self._learn_queue:
                    self._learn_queue.pop(0)
                return self.root.after(200, self._ask_learn)
            nick = (mon.get("info") or {}).get("name") or name
            self._ask_one(mon_id, nick, pending, moves)

        run_async(self.root, work, done)

    def _ask_one(self, mon_id, name, pending, moves):
        """기다리는 것 하나를 물어본다. 여럿이면 하나씩 이어서."""
        from .ui_learn import ask_forget

        move = pending[0]
        PLAT.activate()
        try:
            pick = ask_forget(self.root, name, move, moves, self.dex)
        except Exception as e:                              # noqa: BLE001
            config.log("기술 배우기 창 오류: %s" % e)
            self._learn_asking = False
            if self._learn_queue:
                self._learn_queue.pop(0)
            return
        if pick is None:
            # 그냥 닫았다. 서버에 아무것도 안 보낸다 - 다음에 다시 묻는다.
            self._learn_asking = False
            if self._learn_queue:
                self._learn_queue.pop(0)
            return

        self._send_learn(mon_id, name, move, pick)

    def _send_learn(self, mon_id, name, move, pick):
        """고른 답을 서버에 보낸다. **끝날 때까지 기다림 창을 띄운다.**

        전에는 창을 닫자마자 뒤에서 보내고, 실패하면 로그에만 적었다. 인터넷이
        느리면 15초 만에 끊겨서, 사용자는 기술이 그냥 안 배워진 줄 알았다.
        이제 끝날 때까지 기다리고(api.LEARN_TIMEOUT), 실패하면 _learn_failed 가
        정말 안 배워졌는지 서버에 다시 확인한다.
        """
        wait = ui_loading.Popup(self.root, "기술을 배우는 중" if pick != "" else "정리하는 중",
                                slow=ui_loading.LEARN_SLOW)

        def work():
            return self.api.learn_pending(mon_id, move, pick,
                                          skip=(pick == ""))

        def done(r, err):
            wait.close()
            if err:
                config.log("기술 배우기 실패: %s" % err)
                return self._learn_failed(mon_id, name, move, pick, err)
            self._learn_asking = False
            if r.get("message"):
                self.notify(r["message"])
            self._learn_next(r.get("pending") or [])

        run_async(self.root, work, done)

    def _learn_next(self, rest):
        """한 마리를 끝냈다. 남은 게 있으면 이어서 묻고, 없으면 다음 포켓몬."""
        self._learn_asking = False
        if rest:
            # 한 번에 여러 개가 기다릴 수 있다. 이어서 묻는다.
            return self.root.after(400, self._ask_learn)
        if self._learn_queue:
            self._learn_queue.pop(0)
        self.sync()
        self.root.after(400, self._ask_learn)

    def _learn_failed(self, mon_id, name, move, pick, err):
        """응답을 못 받았다. **서버에서는 이미 배웠을 수도 있다** - 먼저 확인한다.

          · 기다리던 목록에서 빠졌으면 처리된 것이다. 결과를 알린다.
          · 아직 기다리는 중이면 다시 할지 묻는다. 안 하면 그대로 남겨 둔다
            (다음 배틀 뒤에, 또는 포켓몬 관리의 기술 떠올리기에서 무료로 배운다).
          · 확인도 안 되면(인터넷이 끊겼다) 그렇게 알리고 남겨 둔다.
        """
        wait = ui_loading.Popup(self.root, "결과를 확인하는 중", slow=ui_loading.LEARN_SLOW)
        kr = self.dex.move_name(move) if self.dex else move

        def done(r, e2):
            wait.close()
            mons = r if isinstance(r, list) else (r or {}).get("pokemon") or []
            mon = next((m for m in mons if m.get("id") == mon_id), None)
            if e2 or mon is None:
                self._learn_asking = False
                if self._learn_queue:
                    self._learn_queue.pop(0)
                return self.notify(natural(
                    "인터넷 연결이 불안정해 %s을(를) 배우지 못했습니다. 연결되면 포켓몬 관리의 "
                    "'기술 떠올리기' 에서 무료로 배울 수 있습니다." % kr))
            pending = list(mon.get("pending") or [])
            if move not in pending:
                done_text = ("%s은(는) %s을(를) 배웠다!" % (name, kr)) if move in (mon.get("moves") or []) \
                    else ("%s은(는) %s을(를) 배우지 않았다." % (name, kr))
                self.notify(natural(done_text))
                return self._learn_next(pending)
            PLAT.activate()
            again = confirm(self.root, "기술 배우기",
                            natural("인터넷 연결이 불안정해 %s을(를) 배우지 못했습니다. "
                                    "다시 시도할까요?" % kr),
                            danger=False, ok_text="다시 시도")
            if again:
                return self._send_learn(mon_id, name, move, pick)
            self._learn_asking = False
            if self._learn_queue:
                self._learn_queue.pop(0)
            self.notify(natural("%s은(는) 나중에 포켓몬 관리의 '기술 떠올리기' 에서 무료로 "
                                "배울 수 있습니다." % kr))

        run_async(self.root, lambda: self.api.pokemon(), done)

    def open_friends(self):
        self.friends_win = self._tab("friends")

    def open_guild(self):
        self.guild_window = self._tab("guild")

    def open_dex(self):
        self.dex_window = self._tab("dex")

    def open_settings(self):
        """설정은 마이페이지의 톱니바퀴 안에 있다 (1.9.0)."""
        pane = self.mypage_window = self._tab("my")
        if pane is not None:
            pane.show_settings()
            self.settings_win = pane.settings

    def open_gym(self):
        self.gym_window = self._tab("gym")

    def open_expedition(self):
        """탐험 탭 (1.10.4)."""
        self._tab("expedition")

    def open_raid(self):
        self.raid_window = self._tab("raid")

    # ---------------- 실시간 배틀 ----------------
    # 친구끼리 **둘 다 켜 있을 때만** 하는 1:1. 초대는 놀러 가기 소켓으로 바로 온다 (2.5.0,
    # on_live_push). 소켓이 끊겨 있으면 알아차리는 가장 늦은 때가 다음 동기화(90초)라, 초대는
    # 그보다 넉넉히 살아 있다(서버의 LIVE_INVITE_SEC). 소켓이 없으면 친구 탭이 자주 물어본다.
    def live_invite(self, uid, name="", on_err=None):
        """친구에게 실시간 배틀을 건다. on_err(까닭) - 막혔을 때 그 까닭을 띄울 곳 (친구 탭)."""
        if self.live_battle:
            return self.live_battle.focus()

        def done(r, err):
            if err:
                msg = getattr(err, "message", str(err))
                self.notify(msg)
                if on_err:
                    try:
                        on_err(msg)
                    except Exception:                       # noqa: BLE001
                        pass
                return None
            team = (r or {}).get("myTeam") if isinstance(r, dict) else None
            self.notify("%s 님에게 실시간 배틀을 신청했습니다. 수락하면 바로 시작합니다.%s"
                        % (name or "상대", " (내 %s 싸웁니다)" % with_josa(team, "으로") if team else ""))
            # 폴링을 기다리지 않고 그 자리에서 친구 탭에 표시한다.
            if isinstance(r, dict) and r.get("state") == "invited":
                self.live_pending = r
            self.live_watch(2000)
        run_async(self.root, lambda: self.api.live_invite(uid), done)

    def live_cancel(self, then=None):
        """걸어 둔 초대를 거둬들인다 (서버에서는 answer(ok=False) 가 취소다)."""
        m = self.live_pending
        if not m:
            return
        mid = m.get("id")

        def done(r, err):
            self.live_pending = None
            if err:
                self.notify(getattr(err, "message", str(err)))
            if callable(then):
                then()
        run_async(self.root, lambda: self.api.live_answer(mid, False), done)

    def live_watch(self, ms=3000):
        """잠깐 자주 물어본다 (초대를 걸어 뒀거나 친구 탭을 보고 있을 때)."""
        if self._live_job is not None:
            try:
                self.root.after_cancel(self._live_job)
            except Exception:                               # noqa: BLE001
                pass
        self._live_job = self.root.after(max(1000, ms), self.check_live)

    # 초대는 소켓으로 온다 (2.5.0). 예전에는 친구 탭을 열어 둔 사람마다 4초에 한 번씩 /api/live 를 물었고
    # (거의 언제나 '없음'), 그게 서버가 하는 일의 3분의 1이 넘었다. 이제 서버가 초대·수락·거절이 생길 때
    # 그 사람에게 {"t": "live"} 를 밀고, 앱은 그때만 묻는다. 소켓이 끊겨 있거나 옛 서버면 예전처럼 묻는다.
    def on_socket_open(self, ev):
        """놀러 가기 소켓이 붙었다 (다시 붙은 것도). 서버가 무엇을 밀어 주는지 적고, 끊겨 있던 사이에
        놓친 초대를 한 번 챙기고, 최신 앱 판을 본다."""
        self._pushes = set((ev or {}).get("push") or [])
        if "live" in self._pushes:
            self.check_live()
        if getattr(self, "cup", None) is not None:
            self.cup.on_socket_open()                # 끊겨 있던 사이 배틀컵 대기열에서 빠졌을 수 있다
        self.on_update_hint((ev or {}).get("latest"))

    def live_pushed(self):
        """실시간 배틀 초대가 소켓으로 오나 (붙어 있고, 서버가 밀어 준다고 했다). 아니면 물어봐야 한다."""
        if "live" not in self._pushes:
            return False
        sock = getattr(self.visit, "sock", None) if self.visit is not None else None
        return bool(sock is not None and getattr(sock, "connected", False))

    def on_live_push(self, ev=None):
        """서버가 '실시간 배틀이 바뀌었다' 고 알렸다 - 한 번 물어서 그대로 띄운다."""
        self.check_live()

    def check_live(self):
        """지금 내 실시간 배틀 상태를 한 번 물어본다."""
        self._live_job = None
        if not self.api or self._quitting:
            return

        def done(r, err):
            if err or not isinstance(r, dict):
                return
            m = r.get("match")
            self.announce_live(m, int(r.get("unseen") or 0))
            # 아직 답을 기다리는 초대가 있으면 계속 본다
            if m and m.get("state") == "invited":
                self.live_watch(3000)
        run_async(self.root, lambda: self.api.live(), done)

    def announce_live(self, match, unseen=0):
        """/api/live 나 /api/me 가 알려준 상태에 따라 화면을 띄운다."""
        self.live_pending = (match if match and match.get("state") == "invited"
                             and match.get("mine") else None)
        if not match:
            if unseen and not self.live_battle:
                self.notify("실시간 배틀 결과가 도착했습니다.")
            return
        state = match.get("state")
        if state == "fighting":
            return self.open_live_battle(match)
        if state == "invited" and not match.get("mine"):
            return self._ask_live(match)
        if state == "done" and match.get("outcome") and not self.live_battle:
            self.open_live_battle(match)

    def champion_ask_sync(self, on=None):
        """독도 도전 받기 설정을 서버에 알린다 (12/13). 옛 서버 · 인터넷 오류는 버린다 - 앱이 받은 도전은 _ask_live 가
        설정을 보고 묻지 않고 거절한다."""
        on = self.settings.get("championAsk", True) is not False if on is None else bool(on)
        run_async(self.root, lambda: self.api.champion_ask(on), lambda _r, _e: None)

    def _ask_live(self, match):
        """걸려온 초대를 물어본다. 한 번에 하나만."""
        if self._live_asking or self.live_battle:
            return
        mid = match.get("id")
        if mid is None or mid == self._live_told:
            return
        if match.get("kind") == "champion" and self.settings.get("championAsk", True) is False:
            # 독도 도전 받기를 껐다 (12/13 게시판) - 묻는 창 없이 거절한다 (서버가 막기 전에 걸린 것 · 옛 서버)
            self._live_told = mid
            run_async(self.root, lambda: self.api.live_answer(mid, False), lambda _r, _e: None)
            return
        self._live_asking = True
        self._live_told = mid
        try:
            from .ui_box import confirm
            PLAT.activate()
            league = match.get("kind") == "champion"
            double = match.get("fmt") == "double"          # 더블배틀 (11/25)
            what = ("독도에서 챔피언리그 더블배틀을" if double else "독도에서 챔피언리그 배틀을") if league \
                else "실시간 배틀을"
            ok = confirm(self.root, "챔피언리그 · 독도" if league else "실시간 배틀",
                         "%s 님이 %s 신청했습니다.\n"
                         "수락하면 바로 시작합니다. 양쪽 포켓몬은 모두 Lv.%d 로 "
                         "맞춰집니다.%s%s" % (match.get("foeName") or "친구", what, match.get("level") or 50,
                                            "\n더블배틀은 두 마리씩 내보냅니다 (팀의 앞 두 마리가 먼저)." if double else "",
                                            live_team_line(match, league)),
                         danger=False, ok_text="수락")
        except Exception:                                   # noqa: BLE001
            ok = False
        finally:
            self._live_asking = False

        def done(r, err):
            if err:
                msg = getattr(err, "message", str(err))
                self.notify(msg)
                if ok:
                    # 수락이 막혔다 (같은 도구 겹침 - 2.0.2). 까닭을 보여 주고 초대를 거절로 정리한다 - 안 그러면 건
                    # 사람의 '수락을 기다리는 중...' 이 만료될 때까지 남는다
                    try:
                        from .ui_box import confirm
                        confirm(self.root, "실시간 배틀", "수락할 수 없습니다.\n%s" % msg, danger=False, ok_text="확인")
                    except Exception:                       # noqa: BLE001
                        pass
                    run_async(self.root, lambda: self.api.live_answer(mid, False), lambda _r, _e: None)
                return None
            if ok and isinstance(r, dict) and r.get("state") == "fighting":
                self.open_live_battle(r)
        run_async(self.root, lambda: self.api.live_answer(mid, ok), done)

    # ---------------- 챔피언리그 - 독도 ----------------
    # 관장 256곳을 다 이긴 사람끼리의 실시간 배틀. 판은 위의 실시간 배틀 그대로이고, 상대를 찾는 일 ·
    # 알림 · 구경 · 창은 ui_champion.League 가 한다. 알림은 놀러 가기 소켓으로 온다 (visit.Visit.on_event).
    def league_ctl(self):
        if self.league is None:
            from .ui_champion import League
            self.league = League(self)
        return self.league

    def on_champion(self, ev):
        """놀러 가기 소켓으로 온 리그 알림 ({"t": "champion", "s": wait / ask / match})."""
        try:
            return self.league_ctl().on_event(ev)
        except Exception as e:                              # noqa: BLE001
            config.log("챔피언리그 알림 오류: %s" % e)

    def open_league(self, parent=None):
        """독도 창을 띄운다 (관장 지도의 독도를 누르면)."""
        return self.league_ctl().open_window(parent)

    def close_league(self):
        lg, self.league = self.league, None
        if lg is not None:
            try:
                lg.close()
            except Exception:                               # noqa: BLE001
                pass

    def open_live_battle(self, match):
        """실시간 배틀 창을 띄운다 (이미 떠 있으면 앞으로)."""
        if not match:
            return None
        if self.live_battle:
            self.live_battle.focus()
            return self.live_battle
        PLAT.activate()
        if match.get("fmt") == "double":
            # 더블배틀 (독도, 2026-11-25) - 편마다 두 마리. 창이 따로다 (자리 넷 · 대상 고르기)
            from .ui_live_double import DoubleBattleWindow
            self.live_battle = DoubleBattleWindow(self, match)
            return self.live_battle
        from .ui_live_battle import LiveBattleWindow
        self.live_battle = LiveBattleWindow(self, match)
        return self.live_battle

    def resume_live(self):
        """싸우던 판이 남아 있으면 창을 다시 띄운다."""
        if self.live_battle:
            return self.live_battle.focus()
        self.check_live()

    # ---------------- 레이드 ----------------
    def open_raid_battle(self, room):
        """판이 열렸다. 배틀 창을 띄운다 (이미 떠 있으면 앞으로)."""
        if not room or (room.get("state") or "") != "fighting":
            return None
        if self.raid_battle:
            self.raid_battle.focus()
            return self.raid_battle
        from .ui_raid_battle import RaidBattleWindow
        PLAT.activate()
        self.raid_battle = RaidBattleWindow(self, room)
        return self.raid_battle

    def resume_raid(self):
        """싸우던 판이 남아 있으면 창을 다시 띄운다 (트레이·기둥에서)."""
        if self.raid_battle:
            return self.raid_battle.focus()

        def done(r, err):
            if err or not r:
                return self.open_raid()
            if (r.get("state") or "") == "fighting":
                return self.open_raid_battle(r)
            self.open_raid()
        run_async(self.root, lambda: self.api.raid_room(), done)

    def announce_raid(self, card):
        """/api/me 가 실어 준 레이드 안내. 폴링을 새로 두지 않는다.

        · 회차가 가까우면 바탕화면에 빛기둥을 세운다 (raid_fx)
        · 싸우던 판이 있으면 배틀 창을 다시 띄운다
        · 끝났는데 아직 안 본 결과가 있으면 한 번 알린다
        """
        if not card:
            return self._drop_pillar()
        nxt = card.get("next") or {}
        left = int(nxt.get("leftSec") or 0)
        soon = bool(nxt) and (card.get("open") or 0 < left <= raid_fx.SHOW_BEFORE)
        key = nxt.get("session")
        # 한 번 눌러서 치운 회차는 다시 안 띄운다. 다음 회차가 되면 열쇠가
        # 달라지므로 저절로 풀린다.
        dismissed = key and key == (self.settings.get("raidPillarSeen") or "")
        if soon and not dismissed and not card.get("playedToday") \
                and not card.get("room"):
            first = self.raid_pillar is None
            self._raise_pillar(nxt)
            if first and key and key != self._raid_told:
                self._raid_told = key
                name = nxt.get("kr") if nxt.get("revealed") else "전설의 포켓몬"
                self.notify("%s 레이드가 곧 시작됩니다. 바탕화면의 빛기둥을 눌러 참가하세요."
                            % name)
        else:
            self._drop_pillar()
        if card.get("room") and not self.raid_battle:
            self.resume_raid()
        n = int(card.get("unseen") or 0)
        if n and not self.raid_battle:
            self.notify("레이드 결과가 도착했습니다. 레이드 탭에서 확인해 보세요.")

    def _raise_pillar(self, nxt):
        if not self.overlay:
            return
        if self.raid_pillar is None:
            try:
                self.raid_pillar = raid_fx.RaidPillar(self, nxt, self._pillar_clicked)
            except Exception:                               # noqa: BLE001
                import traceback
                config.log("레이드 기둥을 못 세웠습니다:\n%s" % traceback.format_exc())
                self.raid_pillar = None
            return
        self.raid_pillar.update(nxt)

    def _pillar_clicked(self):
        """빛기둥을 눌렀다. **치우고 그 회차에는 다시 안 띄운다.**

        누른 사람은 이미 레이드를 보러 가는 중이다. 거기서 안 하기로 했다면
        더더욱 바탕화면에 계속 떠 있을 이유가 없다.
        """
        key = (self.raid_pillar.card or {}).get("session") if self.raid_pillar else None
        if key:
            self.settings["raidPillarSeen"] = key
            config.save_settings(self.settings)
        self._drop_pillar()
        self.resume_raid()

    def _drop_pillar(self):
        if self.raid_pillar is not None:
            try:
                self.raid_pillar.destroy()
            except Exception:                               # noqa: BLE001
                pass
            self.raid_pillar = None

    # ---------------- 유저 배틀 ----------------
    # 대전은 비동기다. 상대가 켜져 있지 않아도 그 사람의 지금 파티를
    # 가져와 붙인다. 그래서 누르면 그 자리에서 끝나고, 상대는 다음에
    # 켤 때 결과를 받는다.
    def pvp_random(self, on_done=None, on_found=None):
        def found(r):
            # 서버는 붙이는 순간 한 판을 센다. 트레이의 남은 판 수를 다음 동기화까지 기다리지 않고 바로 줄인다.
            if self.fight_left:
                self.fight_left -= 1
                # 방금 20판째였다 - 새 서버면(practice 칸이 있었으면) 다음 판부터 연습판
                if self.fight_left == 0 and self.fight_practice is False:
                    self.fight_practice = True
            if on_found:
                on_found(r)
        self._pvp(lambda: self.api.pvp_random(), on_done, found)

    def pvp2_random(self, on_done=None, on_found=None):
        """2:2 랜덤 배틀 (시즌 7). 1:1 과 같은 길(_pvp)로 걸고 같은 재생(watch_match - 대전의 kind 로 2:2 투기장을
        고른다)으로 간다. 하루 판수는 1:1 과 따로 세므로 트레이의 남은 판(fight_left, 1:1 것)은 건드리지 않는다."""
        self._pvp(lambda: self.api.pvp2_random(), on_done, on_found)

    def pvp_challenge(self, uid, on_done=None):
        self._pvp(lambda: self.api.pvp_challenge(uid), on_done)

    def _pvp(self, fn, on_done=None, on_found=None):
        """대전을 건다. on_done(결과, 오류 문구) 는 **어떤 길로 끝나든 한 번** 부른다.

        대전·랭킹 창은 누르는 순간 '상대를 찾는 중...' 을 적는다. 끝났다는
        소식을 못 받으면 그 글이 영영 남는다 (1.4.0 까지 그랬다 - 창이 2.5초
        뒤에 목록만 다시 불러오고 글은 안 지웠다).

        판이 성사되면 on_done 은 **재생이 끝난 뒤에** 부른다 (1.12.1). 서버는 한 판을 다
        계산하고 점수까지 넣은 뒤에 답하므로, 받자마자 랭킹을 다시 읽으면 재생이 시작되기도
        전에 RP·승패가 바뀌어 보였다. 성사된 그때는 on_found(결과) 로 알린다.
        """
        def tell(r, why):
            if on_done:
                try:
                    on_done(r, why)
                except Exception:                           # noqa: BLE001
                    pass
        if _focus_on(self):
            return tell(None, FOCUS_PVP_MSG)             # 집중하는 동안은 대전을 걸지 않는다 (독립 검토 #4)
        if _oly_on(self):
            return tell(None, OLY_MSG)
        if _raid_on(self):
            return tell(None, RAID_MSG)
        if getattr(self, "_pvp_busy", False):
            return tell(None, "이미 상대를 찾는 중입니다.")
        if self.match_playing():
            return tell(None, "보고 있는 대전이 끝난 뒤에 해주세요.")
        if self.battle:
            self.notify("야생 배틀이 끝난 뒤에 해주세요.")
            return tell(None, "야생 배틀이 끝난 뒤에 해주세요.")
        if self.visit is not None and self.visit.guest:
            # 대전은 끝나자마자 바탕화면(투기장)에서 재생한다. 놀러 가 있으면 그 바탕화면이 친구 집이라
            # 재생을 못 하고, 예전에는 판만 치르고 결과 화면이 사라졌다 (watch_match).
            msg = "친구 집에 놀러 가 있는 동안에는 대전을 걸 수 없습니다. 돌아온 뒤에 해 주세요."
            self.notify(msg)
            return tell(None, msg)
        self._pvp_busy = True
        # 상대를 찾고 판을 다 계산해서 받기까지 몇 초 걸린다. 그동안
        # 화면에 아무 변화가 없으면 눌린 건지 아닌지를 알 수가 없다.
        wait = ui_loading.Popup(self.root, "상대를 찾는 중")

        def done(r, err):
            self._pvp_busy = False
            wait.close()
            if err:
                msg = getattr(err, "message", str(err))
                self.notify(msg)
                return tell(None, msg)
            if on_found:
                try:
                    on_found(r)
                except Exception:                           # noqa: BLE001
                    pass
            self.show_pvp_result(r)
            self.after_match(self._refresh_scores)  # 열어 둔 마이페이지도 다 본 뒤에 새 점수로 (1.13.4)
            self.after_match(lambda: tell(r, None))
        run_async(self.root, fn, done)

    # ---------------- 대전 재생이 끝난 뒤 (1.12.1) ----------------
    def match_playing(self):
        """대전을 재생하는 중인가 (투기장에 펴려고 받아 오는 중도 친다)."""
        return bool(self.arena) or self._match_loading

    def after_match(self, fn):
        """대전 재생이 끝난 뒤에 fn() 을 부른다. 재생 중이 아니면 바로 부른다.

        랭킹 창이 점수를 다시 읽는 것을 여기에 건다 - 서버에는 이미 들어가 있어서, 재생
        중에 읽으면 끝나기도 전에 결과가 보인다.
        """
        if not self.match_playing():
            return fn()
        if fn not in self._after_match:         # 같은 창이 여러 번 걸어도 끝나면 한 번만 (1.13.4)
            self._after_match.append(fn)

    def _refresh_scores(self):
        """대전 재생이 끝났다 - 점수를 보여 주는데 탭을 다시 열어도 새로 읽지 않는 마이페이지를 새로 읽는다 (1.13.4).

        랭크 창은 제 손으로 다시 읽는다 (_pvp 의 on_done).
        """
        pane = (self.hub.panes.get("my") if self.hub else None)
        if pane is None:
            return
        try:
            pane.refresh()
        except Exception as e:                              # noqa: BLE001
            config.log("대전 뒤 마이페이지 새로 읽기 실패: %s" % e)

    def scores_after_match(self, fn):
        """점수·전적이 담긴 것(마이페이지 · 프로필 · 친구 목록)을 읽기 전에 부른다 (1.13.4).

        대전을 재생하는 중이면 fn 을 끝난 뒤로 미루고 True 를 돌려준다 - 부른 쪽은 읽지 말고
        '대전이 끝나면 불러옵니다' 라고 적는다. 서버는 누르는 순간 점수까지 넣어서, 재생 중에 읽으면
        끝나기도 전에 결과가 보였다 (랭크 창은 1.12.1 부터 이렇게 했다).
        """
        if not self.match_playing():
            return False
        self.after_match(fn)
        return True

    def _match_over(self):
        """재생이 끝났다 (또는 못 펼쳤다). 미뤄 둔 것을 부른다."""
        self._match_loading = False
        if self.arena:
            return                  # 다른 판이 재생 중이다 - 그 판이 끝날 때 부른다
        fns, self._after_match = self._after_match, []
        for fn in fns:
            try:
                fn()
            except Exception as e:                          # noqa: BLE001
                config.log("대전 뒤에 할 일 실패: %s" % e)

    # ---------------- 진화 알림 ----------------
    def show_evolutions(self, infos, parent=None):
        """사냥이 아닌 길(가방의 이상한사탕·진화의 돌, 관장 배틀)로 진화했을 때.

        바탕화면에 있는 포켓몬은 그 자리에서 진화 연출을 한다(야생 배틀 뒤와
        같은 것). 박스에 있어서 연출할 도트가 없으면 전/후 도트를 보여 주는
        창을 띄운다. 1.4.0 까지 가방은 창만 띄워서 바탕화면에서는 아무 일도
        안 일어났다.
        """
        from .desktop_battle import play_evolutions
        infos = [i for i in (infos or []) if i]
        if not infos:
            return
        ov = self.overlay
        desk, box = [], []
        for i in infos:
            pet = ov.pets.get(i.get("pokemonId")) if ov is not None else None
            (desk if pet is not None and not ov.hidden else box).append(i)
        for i in box:
            try:
                from .ui_bag import announce_evolve
                announce_evolve(parent or self.root, self, i)
            except Exception as e:                          # noqa: BLE001
                config.log("진화 창을 못 띄웠습니다: %s" % e)
            if i.get("pendingIds"):
                self.want_learn(i.get("pokemonId"), i.get("toKr", ""))
        if desk:
            play_evolutions(self, desk)

    def watch_match(self, mid):
        """대전 한 판을 투기장에서 재생한다.

        로그는 이미 서버에 있어서 언제 재생하든 같은 판이 나온다.
        재생 중에 꺼도 승패와 보상은 이미 확정되어 있다.
        """
        if self.arena or not self.api:
            return
        if self.visit is not None and self.visit.guest:
            # 놀러 가 있는 동안 바탕화면은 친구 집이다 - 투기장이 그 위에 판을 펴면 섞인다
            return self.notify("친구 집에 놀러 가 있는 동안에는 대전을 볼 수 없습니다. 돌아온 뒤에 봐 주세요.")
        if _focus_on(self):
            # 집중 모드는 고른 포켓몬만 바탕화면에 둔다 - 투기장이 숨긴 도트를 선수로 쓰고 다 되살린다 (독립 검토 #4)
            return self.notify(FOCUS_MATCH_MSG)
        if _oly_on(self):
            return self.notify(OLY_MSG)
        if _raid_on(self):
            return self.notify(RAID_MSG)
        self._match_loading = True

        def work():
            view = self.api.pvp_match(mid)
            # 상대 팀 도트를 여기서 받아 둔다. overlay.walks 에는 내 팀
            # 것만 들어 있어서(sync 가 내 목록으로만 채운다), 이걸 안 하면
            # 상대만 걷지 않는 옛날 배틀 도트로 나온다. 2:2 랭크(2.6.0)는 명단이
            # 편마다 두 사람 몫(여덟)이라 같은 줄로 열여섯 마리를 다 받는다 (짝의 것도).
            nums = []
            for e in view.get("events") or []:
                if e.get("t") == "teams":
                    nums = [(x.get("num"), T.skin(x)) for x in
                            (e.get("me") or []) + (e.get("foe") or [])]
                    break
            paths = sprite_cache.ensure_many(
                self.api, [(n, s) for n, s in nums if n])
            walks = walk_cache.ensure_many(self.api, [(n, s) for n, s in nums if n])
            return view, paths, walks

        def done(r, err):
            self._match_loading = False
            if err or not r:
                self.notify(getattr(err, "message", "대전을 불러오지 못했습니다."))
                return self._match_over()
            if self.arena:
                return
            view, paths, walks = r
            if self.overlay:
                self.overlay.paths.update(paths or {})
                self.overlay.walks.update(walks or {})
            self.wild.stop()
            if view.get("kind") == "double":
                # 2:2 랭크 (시즌 7): 편마다 둘이 링에 서는 투기장 (2.6.0 부터 편마다 두 사람 - 사람마다 네 마리로 한 자리씩,
                # 시즌 8 은 다시 편마다 한 사람 - 여섯 마리).
                # 겉 약속(start · cleanup · on_done)은 Arena 와 같다
                from .arena_double import ArenaDouble
                self.arena = ArenaDouble(self, view, on_done=self.close_arena)
            else:
                self.arena = Arena(self, view, on_done=self.close_arena)
            self.arena.start()
            # 다 봤다고 표시. 재생을 끝까지 안 봐도 결과는 이미 정해져 있다.
            run_async(self.root, lambda: self.api.pvp_seen(mid),
                      lambda _r, _e: None)
        run_async(self.root, work, done)

    def close_arena(self):
        """투기장을 끝내고 바탕화면을 원래대로.

        **몇 번을 불러도 안전해야 한다.** 로그아웃·종료·세션만료·정상
        종료가 전부 여기로 온다. 하나라도 빠지면 바탕화면이 잠긴 채
        남고, 사용자는 재시작 말고는 푸는 방법이 없다.
        """
        ar, self.arena = self.arena, None
        if ar:
            try:
                ar.cleanup()
            except Exception:                               # noqa: BLE001
                pass
        if self.overlay:
            self.overlay.locked = False
        # 종료·로그아웃 중이면 되살리지 않는다. 그 길로도 여기를 지나는데,
        # 그때 폴링을 다시 켜면 죽은 세션으로 서버를 두드리게 된다.
        if self._quitting or self._relogin or not self.api:
            self._match_loading = False
            self._after_match = []          # 미뤄 둔 것도 버린다 (랭킹 다시 읽기 - 죽은 세션이다)
            return
        if self.wild:
            self.wild.start()
        self._match_over()                  # 재생이 끝났다 - 미뤄 둔 랭킹 다시 읽기 (1.12.1)
        self.sync()

    def show_pvp_result(self, r):
        """대전이 끝났다. 투기장에서 보여준다."""
        mid = (r or {}).get("matchId")
        if mid:
            return self.watch_match(mid)
        mine = (r or {}).get("a") or {}
        res = mine.get("result")
        head = {"win": "이겼습니다!", "lose": "졌습니다...",
                "draw": "비겼습니다."}.get(res, "대전이 끝났습니다.")
        bits = []
        if mine.get("reward"):
            bits.append("%s원" % format(mine["reward"], ","))
        if mine.get("rpDelta"):
            bits.append("RP %+d" % mine["rpDelta"])
        elif mine.get("delta") and "rp" not in mine:
            bits.append("%+d점" % mine["delta"])
        if mine.get("practice"):
            bits.append("연습판 · 점수 변화 없음")
        if mine.get("myLeft") is not None:
            bits.append("%d대 %d 남음"
                        % (mine.get("myLeft", 0), mine.get("foeLeft", 0)))
        self.notify(head + ("  (" + " · ".join(bits) + ")" if bits else ""))
        self.sync()

    def announce_hatch(self, eggs):
        """부화한 알을 하나씩 보여준다. 배틀·진화·선물 창이 끝난 뒤에.

        서버는 알릴 때까지(seen) 계속 실어 보낸다. 보여주는 중인 알은 다음
        동기화가 또 실어 와도 한 번만 띄운다.
        """
        showing = getattr(self, "_hatch_showing", None)
        if showing is None:
            showing = self._hatch_showing = set()
        for e in eggs or []:
            if not e.get("hatched") or e.get("id") in showing:
                continue
            showing.add(e.get("id"))
            self.root.after(300, lambda egg=e: self._show_hatch(egg))

    def _show_hatch(self, egg):
        if self._quitting or not self.api:
            return
        if (self.battle or self.arena or getattr(self, "evolving", None)
                or getattr(self, "_gift_showing", False)
                or getattr(self, "_hatching_now", False)):
            return self.root.after(1500, lambda: self._show_hatch(egg))
        from . import eggs_ui
        self._hatching_now = True
        eid = egg.get("id")

        def finished():
            self._hatching_now = False
            run_async(self.root, lambda: self.api.egg_seen(eid),
                      lambda _r, err: self._hatch_seen(eid, err))

        def reveal():
            if self.overlay:
                self.overlay.eggs_done.add(eid)
            pet = self.overlay.eggs.pop(eid, None) if self.overlay else None
            if pet is not None:
                try:
                    pet.destroy()
                except Exception:                          # noqa: BLE001
                    pass
            try:
                win = eggs_ui.announce_hatch(self.root, self, egg,
                                             on_close=finished)
                win.lift()
            except Exception as ex:                        # noqa: BLE001
                config.log("부화 창을 못 띄웠습니다: %s" % ex)
                finished()
            self.sync()

        pet = self.overlay.eggs.get(eid) if self.overlay else None
        if pet is not None and not self.overlay.hidden:
            pet.hatch(reveal)
        else:
            reveal()

    def _hatch_seen(self, eid, err):
        if err:
            # 못 알렸으면 다음 동기화 때 다시 보여준다
            getattr(self, "_hatch_showing", set()).discard(eid)

    def announce_gifts(self, gifts):
        """선물이 왔다고 알린다. 창은 배틀·진화가 끝난 뒤에 띄운다.

        **창이 떠 있는 동안 다음 sync 가 와도 두 번 안 뜬다.** 서버가
        이미 claimed 로 찍었으므로 그 다음 응답에는 안 실려 온다. 여기서는
        띄우는 중인지만 보면 된다 - 같은 선물을 두 창이 물고 있으면
        뒤엣것이 앞엣것을 덮는다.
        """
        if not gifts or self._gift_showing:
            return
        self._gift_queue.extend(gifts)
        self._show_gifts()

    def _show_gifts(self):
        if self._gift_showing or self._quitting or not self._gift_queue:
            return
        # 배틀이나 진화 연출 중이면 기다린다. 그 위에 겹치면 무엇이
        # 일어났는지 안 읽힌다.
        if self.battle or self.arena:
            return self.root.after(1500, self._show_gifts)
        got, self._gift_queue = list(self._gift_queue), []
        self._gift_showing = True
        try:
            PLAT.activate()
            ui_bag.announce_gifts(self.root, self, got)
        except Exception as e:                              # noqa: BLE001
            config.log("선물 알림 오류: %s" % e)
        finally:
            self._gift_showing = False
        # 창이 떠 있는 동안 새로 온 것이 있으면 이어서 보여준다.
        if self._gift_queue:
            self.root.after(400, self._show_gifts)

    def announce_achievements(self, items):
        """새로 달성한 업적을 알린다. **운영체제 알림은 쓰지 않는다** - 게임
        안의 일이라서다(toast 의 규칙). 선물처럼 배틀·진화가 끝난 뒤 작은
        창으로, 여럿이면 한 창에 묶는다.

        다 보여준 뒤에 seen 을 부른다. 그전까지는 다음 동기화에도 실려 오므로,
        같은 것을 두 번 띄우지 않게 이미 받은 열쇠를 기억한다.
        """
        fresh = [a for a in items if a.get("key") not in self._ach_known]
        if not fresh:
            return
        self._ach_known.update(a["key"] for a in fresh)
        self._ach_queue.extend(fresh)
        self._show_achievements()

    def _show_achievements(self):
        if self._ach_showing or self._quitting or not self._ach_queue:
            return
        if self.battle or self.arena or self._gift_showing:
            return self.root.after(1500, self._show_achievements)
        got, self._ach_queue = list(self._ach_queue), []
        self._ach_showing = True
        try:
            from . import ui_achievements
            PLAT.activate()
            ui_achievements.announce(self.root, self, got)
        except Exception as e:                              # noqa: BLE001
            config.log("업적 알림 오류: %s" % e)
        finally:
            self._ach_showing = False
        if self.api:
            run_async(self.root, lambda: self.api.achievements_seen(),
                      lambda _r, _e: None)
        if self._ach_queue:
            self.root.after(400, self._show_achievements)

    def announce_bond(self, items):
        """저절로 받은 메가스톤을 알린다 (bond_stone.announce_got). 업적과 같이
        배틀·진화·선물 창이 끝난 뒤에, 다 보여 준 다음 seen 을 부른다."""
        fresh = [g for g in items if g.get("pokemon") not in self._bond_known]
        if not fresh:
            return
        self._bond_known.update(g["pokemon"] for g in fresh)
        self._bond_queue.extend(fresh)
        self._show_bond()

    def _show_bond(self):
        if self._bond_showing or self._quitting or not self._bond_queue:
            return
        if self.battle or self.arena or self._gift_showing or self._ach_showing:
            return self.root.after(1500, self._show_bond)
        got, self._bond_queue = list(self._bond_queue), []
        self._bond_showing = True
        try:
            from . import bond_stone
            PLAT.activate()
            win = bond_stone.announce_got(self.root, got)
            if win is not None:
                win.grab_set()
                self.root.wait_window(win)
        except Exception as e:                              # noqa: BLE001
            config.log("메가스톤 알림 오류: %s" % e)
        finally:
            self._bond_showing = False
        if self.api:
            api = self.api
            ids = [g["pokemon"] for g in got]
            run_async(self.root, lambda: [api.bond_seen(i) for i in ids],
                      lambda _r, _e: None)
        if self._bond_queue:
            self.root.after(400, self._show_bond)

    def announce_friends(self, listing):
        """친구 요청이 새로 왔는지 본다. sync 응답에 실려 온다.

        **켤 때 이미 쌓여 있던 것은 개수만 한 번 알린다.** 한 사람씩
        알림을 띄우면 오래 안 켠 사람은 켜자마자 화면 구석이 알림으로
        덮인다. 그 뒤에 새로 오는 것은 누가 보냈는지까지 알려준다.
        """
        if not listing:
            return          # 못 받아왔다. 다음 폴링에 다시 본다.
        inc = [x for x in (listing.get("incoming") or [])
               if x.get("id") is not None]
        ids = set(x["id"] for x in inc)
        if len(inc) != self.friend_unseen:
            self.friend_unseen = len(inc)
            self.refresh_tray()
        fresh = ids - self._friend_seen
        self._friend_seen = ids
        first, self._friend_first = self._friend_first, False
        if not fresh:
            return
        where = "트레이 메뉴의 '친구 요청 보기' 에서 받을 수 있습니다."
        if first:
            self.toast("친구 요청 %d건이 와 있습니다" % len(inc), where,
                       kind="friend")
            config.log("친구 요청 %d건" % len(inc))
            return
        names = [x.get("name") or "?" for x in inc if x["id"] in fresh]
        if len(names) == 1:
            self.toast("%s 님이 친구 요청을 보냈습니다" % names[0], where,
                       kind="friend")
        else:
            self.toast("친구 요청 %d건이 새로 왔습니다" % len(names),
                       ", ".join(names[:4]), kind="friend")
        self.notify("친구 요청이 왔습니다 - " + ", ".join(names))

    def close_windows(self):
        """열려 있는 창을 전부 닫는다. 로그아웃·탈퇴·종료 때 부른다."""
        self.close_arena()
        gb = getattr(self, "gym_battle", None)
        if gb:
            try:
                gb.close()          # 판은 서버에 남는다. 다시 들어오면 이어서 한다
            except Exception:                               # noqa: BLE001
                pass
            self.gym_battle = None
        if self.hub:
            try:
                self.hub.close()
            except Exception:                               # noqa: BLE001
                pass
            self.hub = None
        lv = getattr(self, "live_battle", None)
        if lv:
            try:
                lv.close()          # 판은 서버에 남는다
            except Exception:                               # noqa: BLE001
                pass
            self.live_battle = None
        if self._live_job is not None:
            try:
                self.root.after_cancel(self._live_job)
            except Exception:                               # noqa: BLE001
                pass
            self._live_job = None
        rb = getattr(self, "raid_battle", None)
        if rb:
            try:
                rb.close()          # 판은 서버에 남는다. 다시 들어오면 이어서 한다
            except Exception:                               # noqa: BLE001
                pass
            self.raid_battle = None
        self._drop_pillar()
        rf = getattr(self, "rift", None)
        if rf is not None:
            rf.close_battle()       # 균열 판도 서버에 남는다 (게이지가 차면 서버가 대신 친다)
        for name in ("box_window", "shop_window", "bag_window",
                     "friends_win", "dex_window", "settings_win",
                     "raid_window", "board_window", "mypage_window",
                     "catch_pick_window"):
            w = getattr(self, name, None)
            if w:
                try:
                    w.close()
                except Exception:
                    pass
            setattr(self, name, None)

    def _check_battle_mine(self):
        """배틀 중에 파티를 바꿔 싸우던 포켓몬이 바탕화면에서 빠졌으면 그 판을 접는다 (게시판 #218).

        그 도트는 방금 sync 가 없앴다. 예전에는 다음 연출이 없어진 창을 건드리다 터져서야 '배틀을
        이어가지 못해 멈췄습니다' 로 접혔다. 바로 접고 까닭을 알린다 - 야생을 다시 누르면 서버가 옛 판을
        이어 주지 않고 지금 파티 맨 앞 포켓몬으로 새로 시작한다 (battle_routes.start).
        """
        b = self.battle
        if b is None or getattr(b, "closed", True) or getattr(b, "mine", None) is None or not self.overlay:
            return False
        mid = ((getattr(b, "b", None) or {}).get("me") or {}).get("id")
        if self.overlay.pets.get(mid) is b.mine:
            return False
        b.left_party()
        return True

    def open_battle(self, battle, intro=None, options=None):
        """바탕화면에서 배틀을 시작한다. 창은 안 뜬다.

        options 는 배틀 중에 던질 수 있는 볼 목록이다. 없으면 배틀 안에서
        볼을 못 고르고 마지막에 쓴 볼로만 던지게 된다.
        """
        if not battle or self.battle or self.arena:
            return
        self.battle = DesktopBattle(self, battle, intro, options)

    def resume_battle(self):
        """프로그램을 껐다 켰는데 배틀이 진행 중이었다면 이어서 연다."""
        if not self.api or self.battle:
            return

        def done(r, err):
            if err:
                return
            b = (r or {}).get("battle")
            if b and not b.get("over"):
                # 프로그램을 껐다 켠 사이에 남아 있던 배틀은 그냥 정리한다.
                # 야생 도트가 이미 사라졌을 수 있어서 이어붙이기 어렵다.
                run_async(self.root,
                          lambda: self.api.battle_run(b["id"]), lambda x, e: None)
        run_async(self.root, self.api.battle_current, done)

    def pet_open(self, pet):
        """도트를 두 번 누르면 관리 창에서 그 포켓몬을 보여준다.

        예전에는 BoxWindow.tree 를 찾았는데 그런 게 없다(목록을 직접
        그린다). 예외가 나서 선택이 안 옮겨졌고, tkinter 가 예외를
        삼켜서 '창은 뜨는데 엉뚱한 애가 골라져 있다' 로만 보였다.
        """
        f = getattr(self, "focus", None)
        if f is not None and f.active() and getattr(pet, "id", None) == f.pet_id:
            return self.open_focus(pet)          # 집중하는 포켓몬은 집중 창 (남은 시간 · 끝내기)
        self.open_box()
        w = self.box_window
        if not w:
            return
        # 목록을 아직 못 받았을 수 있다. 받은 뒤에 고른다.
        def pick():
            try:
                w.select(pet.id)
            except Exception:                               # noqa: BLE001
                pass
        pick()
        self.root.after(400, pick)

    def pet_menu(self, pet, event):
        # 투기장 중에는 우클릭 메뉴를 아예 안 연다. 트레이만 막으면
        # 이 경로가 열려 있어서, 싸우는 도중에 파티를 바꾸거나 풀숲을
        # 돋울 수 있다.
        if self.arena:
            return
        # 친구 집에 놀러 가기 (1.11.0): 남의 포켓몬은 그쪽 메뉴, 내 포켓몬에는 '말하기' 와 끝내기를 더한다.
        # 놀러 가 있는 포켓몬은 박스로 못 거둔다 (친구 화면에 서 있다).
        vis = self.visit if (self.visit is not None and self.visit.active) else None
        if vis is not None and (getattr(pet, "id", 0) or 0) < 0:
            return vis.open_menu(pet, event)
        visit_rows = vis.menu_rows(pet) if vis is not None else []
        recall = not (vis is not None and vis.guest and pet is vis.lead)
        info = pet.mon.get("info", {})
        title = "%s   Lv.%s" % (info.get("name", "?"), info.get("level", "?"))
        # 메가진화한 모습으로 걷기 (1.8.0). 될 수 있는 포켓몬에게만 줄이 생긴다.
        mega = self.mega_menu_row(pet)
        # 이로치는 색을 고를 수 있다 (1.8.0). 모든 사람의 화면에 그 색으로 나온다.
        tint = ({"text": "색 고르기...", "command": lambda: self.open_tint(pet)}
                if pet.mon.get("shiny") and (pet.id or 0) > 0 else None)
        # 꾸미기 (버전 2): 내 포켓몬에만 (놀러 온 친구 포켓몬 · 야생은 id 가 0 아래)
        deco = ({"text": "꾸미기...", "command": lambda: self.open_deco(pet)}
                if (pet.id or 0) > 0 else None)
        # 포켓몬과 집중하기: '같이 집중하기...' (집중 중이면 집중 포켓몬에 '집중 끝내기...')
        from . import ui_focus
        from . import alarm as alarm_mod
        focus = ui_focus.menu_row(self, pet)
        alarm_row = alarm_mod.menu_row(self, pet)          # 포켓몬 알림 타이머 '알림 맞추기...'
        from . import ui_olympics
        oly = ui_olympics.menu_row(self, pet)              # 포스크탑 올림픽 '올림픽에 출전...' (기간 밖이면 없다)
        from . import ui_arche
        arche_row = ui_arche.menu_row(self, pet)           # 아르케의 일지 (2.4.0, 기간 밖이면 없다)
        from . import ui_rift
        rift_row = ui_rift.menu_row(self, pet)             # 시간의 균열 (시즌 8, 기간 밖이면 없다)
        from . import ui_cup
        cup_row = ui_cup.menu_row(self, pet)               # 랜덤 배틀컵 (시즌 9, 기간 밖이면 없다)
        from . import garden as garden_mod
        feed = garden_mod.menu_row(self, pet)              # 열매 먹이기 (텃밭이 열렸을 때 · 내 포켓몬만, 하루 한 번)
        if not PLAT.NATIVE_MENU:
            # 맥. tk.Menu 는 NSMenu 라 여는 순간 앱이 죽는다.
            rows = [
                {"text": title, "enabled": False},
                None,
                {"text": "정보 보기", "command": lambda: self.pet_open(pet)},
            ] + visit_rows
            if recall:
                rows.append({"text": "박스로 거두기",
                             "command": lambda: self._recall(pet.id)})
            if mega:
                rows.append(mega)
            if tint:
                rows.append(tint)
            if deco:
                rows.append(deco)
            if feed:
                rows.append(feed)
            if focus:
                rows.append(focus)
            if alarm_row:
                rows.append(alarm_row)
            if oly:
                rows.append(oly)
            if arche_row:
                rows.append(arche_row)
            if rift_row:
                rows.append(rift_row)
            if cup_row:
                rows.append(cup_row)
            rows += [
                None,
                {"text": "포켓몬 관리...", "command": self.open_box},
                None,
                {"text": "종료", "command": self.quit},
            ]
            U.PopupMenu(self.root, rows, event.x_root, event.y_root,
                        width=230 if (mega or visit_rows) else 190)
            return
        m = tk.Menu(self.root, tearoff=0, bg=U.BG2, fg=U.FG,
                    activebackground=U.BG4, activeforeground=U.FG,
                    bd=0, font=U.FONT_S)
        m.add_command(label=title, state="disabled")
        m.add_separator()
        m.add_command(label="정보 보기", command=lambda: self.pet_open(pet))
        # 못 누르는 줄('여기에 두기 (들고 온 도구 없음)')은 command 가 없다. r["command"] 로 꺼내면
        # 그 줄에서 메뉴가 통째로 안 열려 윈도우에서는 '돌아오기' 가 안 보였다.
        for r in visit_rows:
            m.add_command(label=r["text"], command=r.get("command"),
                          state="normal" if r.get("enabled", True) else "disabled")
        if recall:
            m.add_command(label="박스로 거두기", command=lambda: self._recall(pet.id))
        if mega:
            m.add_command(label=mega["text"], command=mega.get("command"),
                          state="normal" if mega.get("enabled", True) else "disabled")
        if tint:
            m.add_command(label=tint["text"], command=tint["command"])
        if deco:
            m.add_command(label=deco["text"], command=deco["command"])
        if feed:
            # 오늘 먹였으면 죽은 줄 (command 가 없다 - r["command"] 로 꺼내면 메뉴가 통째로 안 열린다, 위 visit_rows 와 같다)
            m.add_command(label=feed["text"], command=feed.get("command"),
                          state="normal" if feed.get("enabled", True) else "disabled")
        if focus:
            m.add_command(label=focus["text"], command=focus["command"])
        if alarm_row:
            m.add_command(label=alarm_row["text"], command=alarm_row["command"])
        if oly:
            m.add_command(label=oly["text"], command=oly["command"])
        if arche_row:
            m.add_command(label=arche_row["text"], command=arche_row["command"])
        if rift_row:
            m.add_command(label=rift_row["text"], command=rift_row["command"])
        if cup_row:
            m.add_command(label=cup_row["text"], command=cup_row["command"])
        m.add_separator()
        m.add_command(label="포켓몬 관리...", command=self.open_box)
        m.add_separator()
        m.add_command(label="종료", command=self.quit)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def _recall(self, pid):
        run_async(self.root, lambda: self.api.set_desktop(pid, False),
                  lambda r, e: self.request_sync())

    def float_over_pet(self, pid, text, color="#7bffa0", ms=1100):
        """바탕화면의 그 포켓몬 머리 위에 글씨를 잠깐 띄운다 (배틀 밖에서).

        배틀 중에는 배틀이 가진 이펙트 층에 쓴다. 여기는 층이 없을 때 - 싸우지
        않고 잡아서 경험치를 받았을 때(1.8.1) - 잠깐 층을 열었다 닫는다.
        """
        ov = self.overlay
        pet = ov.pets.get(pid) if ov else None
        if pet is None or not text:
            return False
        return self.float_at(pet.x + pet.fw / 2.0, pet.y - 6, text, color, ms)

    def float_at(self, sx, sy, text, color="#7bffa0", ms=1100):
        """화면 좌표 (sx, sy) 에 글씨를 잠깐 띄운다 (배틀 밖에서). 층을 잠깐 열었다 닫는다.

        포켓몬이 없는 자리에도 쓴다 - 싸우지 않고 잡았을 때 볼이 떨어진 자리의 '잡았다!' (1.13.2).
        """
        ov = self.overlay
        if not ov or not text:
            return False
        from .fx_layer import FloatText, open_layer
        try:
            layer = open_layer(self.root, ov.area())
        except Exception:                                   # noqa: BLE001
            layer = None
        if not layer:
            return False
        try:
            FloatText(layer, sx, sy, text, color, ms=ms)
        except Exception:                                   # noqa: BLE001
            layer.destroy()
            return False

        def gone():
            try:
                layer.destroy()
            except Exception:                               # noqa: BLE001
                pass
        self.root.after(ms + 500, gone)
        return True

    def open_tint(self, pet):
        """이로치의 색 고르기 창. 고르면 바탕화면과 열려 있는 관리 창을 다시 맞춘다."""
        if self.arena or self.battle or not pet.mon.get("shiny"):
            return
        from .ui_tint import TintPicker

        def done(_mon):
            self.request_sync()
            box = getattr(self, "box_window", None)
            if box is not None:
                try:
                    box.reload()
                except Exception:                           # noqa: BLE001
                    pass
        TintPicker(self, pet.mon, on_done=done)

    def open_deco(self, pet):
        """꾸미기 창 (버전 2). 끼우거나 빼면 바탕화면을 다시 맞춘다 (장식은 도트에, 효과는 따로 창에)."""
        if self.arena or self.battle or (pet.id or 0) <= 0:
            return
        from .ui_deco import DecoWindow
        old = getattr(self, "deco_window", None)
        if old is not None and old.alive:
            old.close()

        self.deco_window = DecoWindow(self, pet.mon, on_done=lambda mon: self.deco_changed(pet.id, mon.get("deco")))

    def deco_changed(self, pid, deco):
        """꾸미기를 씌우거나 뺐다 (꾸미기 창 · 가방). 서버가 준 것으로 바탕화면 도트를 바로 갈아 입힌다 -
        동기화를 기다리면 몇 초 늦게 바뀐다. 다른 포켓몬에서 빠진 것은 동기화가 맞춘다."""
        p = self.overlay.pets.get(pid) if self.overlay else None
        if p is not None:
            p.mon["deco"] = dict(deco or {})
            self.overlay._match_look(p)
            self.prebuild_deco([p])
        self.request_sync()

    # ---------------- 메가진화한 모습으로 걷기 (1.8.0) ----------------
    # 겉모습뿐이다. 능력치도 배틀도 그대로고, 배틀 창에서는 여전히 메가진화
    # 단추를 눌러야 변한다. 그래서 서버에 두지 않고 이 PC 의 설정에 적는다
    # (settings.megaWalk = 포켓몬 id 목록).
    #
    # **배틀에서 메가진화할 수 있는 포켓몬만** 된다: 키스톤이 있고, 자기
    # 메가스톤을 지녔다(레쿠쟈는 화룡점정). 스톤을 떼면 다음 동기화에서
    # 원래 모습으로 돌아오고, 다시 지니면 다시 메가 폼이 된다 - 켜 둔 것은
    # 남아 있다.
    def mega_ids(self):
        out = []
        for i in self.settings.get("megaWalk") or []:
            try:
                out.append(int(i))
            except (TypeError, ValueError):
                pass
        return out

    def mega_form(self, mon, keystone=None):
        """이 포켓몬이 바탕화면에서 입을 수 있는 메가 폼 (도감 megas 의 한 줄). 없으면 None.

        메가 폼의 도트가 있어야 한다 - 걷는 도트(walk)가 없으면 배틀 도트(dot)로
        선다. 둘 다 없는 폼(26개)은 안 된다.
        """
        if not self.dex or not (self.keystone if keystone is None else keystone):
            return None
        try:
            form = self.dex.mega_for(mon)
        except Exception:                                   # noqa: BLE001
            return None
        if not form or not (form.get("walk") or form.get("dot")):
            return None
        return form

    def look_num(self, mon):
        """이 포켓몬이 **지금 바탕화면에서 입고 있는 모습**의 번호 (메가 모습으로 걷는 중이면 그 폼). 아니면 None.

        포켓몬 관리 창의 그림이 이것을 따른다 (1.10.6, 제보 #193: 바탕화면에서는 메가 모습인데 관리 창은
        원래 모습이었다). 바탕화면의 그 도트가 실제로 입고 있는 것을 먼저 보고(도트를 못 받아 원래 모습으로
        걷는 중이면 관리 창도 원래 모습이다), 도트가 아직 안 떴으면 켜 둔 설정과 지닌 스톤으로 셈한다.
        데리고 다니지 않는 포켓몬은 늘 원래 모습이다.
        """
        pid = (mon or {}).get("id")
        if not pid or not mon.get("onDesktop") or mon.get("isEgg"):
            return None
        pet = self.overlay.pets.get(pid) if self.overlay else None
        if pet is not None:
            n = getattr(pet, "look", None) or 0
            return n if n >= 10000 else None
        if pid in self.mega_ids():
            form = self.mega_form(mon)
            return form["num"] if form else None
        return None

    def _box_look(self, pid):
        """바탕화면의 모습이 바뀌었다: 포켓몬 관리 창이 그 포켓몬을 보고 있으면 그림을 다시 붙인다."""
        box = getattr(self, "box_window", None)
        if box is not None:
            try:
                box.refresh_look(pid)
            except Exception as e:                          # noqa: BLE001
                config.log("관리 창 그림 갱신 오류: %s" % e)

    def dress_megas(self, mons, keystone=None):
        """켜 둔 포켓몬에 lookNum(메가 폼의 번호)을 붙인다. 받아야 할 도트 목록을 준다."""
        ids = set(self.mega_ids())
        want = []
        for m in mons or []:
            m.pop("lookNum", None)
            if m.get("id") not in ids:
                continue
            form = self.mega_form(m, keystone)
            if form:
                m["lookNum"] = form["num"]
                want.append((form["num"], T.skin(m)))
        return want

    @staticmethod
    def undress_missing(mons, paths, walks):
        """메가 폼의 도트를 못 받았으면 원래 모습으로 둔다."""
        for m in mons or []:
            n = m.get("lookNum")
            if not n:
                continue
            sh = T.skin(m)
            walk = (walks or {}).get(walk_cache.key(n, sh)) or (walks or {}).get(n)
            if not ((paths or {}).get((n, sh)) or (paths or {}).get((n, False))
                    or (walk and walk[0] and walk[1])):
                m.pop("lookNum", None)

    def mega_menu_row(self, pet):
        """우클릭 메뉴에 넣을 줄. 메가진화와 상관없는 포켓몬이면 None."""
        mon = pet.mon or {}
        if not self.dex or getattr(pet, "id", 0) is None or (pet.id or 0) < 0:
            return None
        forms = [f for f in (self.dex.mega_of.get(mon.get("species")) or [])
                 if f.get("walk") or f.get("dot")]
        if not forms:
            return None
        if pet.id in self.mega_ids() and (pet.look or 0) >= 10000:
            return {"text": "원래 모습으로 걷기",
                    "command": lambda: self.toggle_mega_walk(pet)}
        if self.mega_form(mon):
            return {"text": "메가진화한 모습으로 걷기",
                    "command": lambda: self.toggle_mega_walk(pet)}
        # 될 수 있는 종인데 아직 못 한다 - 무엇이 모자란지 알려 준다.
        if not self.keystone:
            why = "키스톤 필요"
        elif mon.get("bonded") is False:
            why = "유대 미션을 마쳐야 함"          # 스톤은 지녔다 (서버가 스톤을 지닌 것에만 bonded 를 붙인다, 10/22)
        else:
            why = "메가스톤을 지녀야 함"
        return {"text": "메가 모습으로 걷기 (%s)" % why, "enabled": False}

    def toggle_mega_walk(self, pet):
        """그 도트를 메가진화한 모습으로 (또는 원래 모습으로) 바꾼다. 연출과 함께."""
        if self.arena or self.battle or getattr(pet, "evolving", False):
            return
        ids = self.mega_ids()
        if pet.id in ids and (pet.look or 0) >= 10000:
            ids = [i for i in ids if i != pet.id]
            self.settings["megaWalk"] = ids
            config.save_settings(self.settings)
            mega_fx.play(self, pet, pet.mon.get("num"), revert=True,
                         on_done=lambda: self._box_look(pet.id))
            return
        form = self.mega_form(pet.mon)
        if not form:
            return
        if pet.id not in ids:
            ids.append(pet.id)
        self.settings["megaWalk"] = ids
        config.save_settings(self.settings)
        num = form["num"]

        def done():
            if getattr(pet, "look", None) == num:
                self._prefetch_anims([pet.mon])
                self._box_look(pet.id)       # 관리 창의 그림도 메가 모습으로
                return
            # 도트를 못 받았다. 켜 둔 것을 무르고 알린다 (화면에 아무 자국이 없다).
            self.settings["megaWalk"] = [i for i in self.mega_ids() if i != pet.id]
            config.save_settings(self.settings)
            self.notify("메가진화한 모습의 도트를 받지 못했습니다.")
        mega_fx.play(self, pet, num, on_done=done)

    def recall_all(self):
        if not self.overlay:
            return
        ids = list(self.overlay.pets)

        def work():
            for pid in ids:
                try:
                    self.api.set_desktop(pid, False)
                except Exception:
                    pass
        run_async(self.root, work, lambda r, e: self.request_sync())

    def send_random(self):
        """박스에 있는 포켓몬 중에서 빈 자리만큼 무작위로 내보낸다."""
        def work():
            mons = self.api.pokemon()
            free = [m for m in mons if not m.get("onDesktop")]
            used = sum(1 for m in mons if m.get("onDesktop"))
            room = max(0, 6 - used)
            random.shuffle(free)
            picked = free[:room]
            for m in picked:
                try:
                    self.api.set_desktop(m["id"], True)
                except Exception:
                    break
            sprite_cache.ensure_many(
                self.api, [(m.get("num"), T.skin(m)) for m in picked])
        run_async(self.root, work, lambda r, e: self.request_sync())

    def set_size(self, px):
        self.settings["targetHeight"] = int(px)
        config.save_settings(self.settings)
        if self.overlay:
            self.overlay.refresh_visuals()
            self.bond_stones.apply()       # 도트를 새로 만들었다 - 표식도 다시
            if self.visit is not None:     # 친구 집에 놀러 가 있으면 그 화면도 다시 세운다 (남의 도트·잠금·보따리)
                self.visit.overlay_rebuilt()
        self.refresh_tray()

    def set_area(self, w, h):
        if w == 0:                       # 화면 전체
            self.settings["areaW"] = 100000
            self.settings["areaH"] = 100000
        else:
            self.settings["areaW"] = w
            self.settings["areaH"] = h
        # 미리 정해진 크기를 고르면 직접 그린 영역은 버린다 - 둘 다 켜져 있으면
        # 눌러도 아무 일이 없는 것처럼 보인다(그린 영역이 이기므로).
        self.settings["areaRect"] = None
        self._area_changed()

    def set_area_rect(self, rect):
        """직접 그린 영역을 쓴다. None 이면 다시 기본(오른쪽 아래)으로."""
        self.settings["areaRect"] = list(rect) if rect else None
        self._area_changed()

    def screen_choices(self):
        """모니터가 둘 이상일 때 고를 화면들 [(이름, 영역)]. 한 대면 빈 목록."""
        from .overlay import screen_choices
        try:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            return screen_choices(PLAT.screens(sw, sh), PLAT.screen_works(sw, sh))
        except Exception as e:                              # noqa: BLE001
            config.log("화면 목록을 못 읽었습니다: %s" % e)
            return []

    def win_screen_choices(self):
        """'창을 띄울 화면' 에서 고를 것 [(값, 이름)] (게시판 #1060). 모니터가 한 대면 빈 목록 - 설정 줄도 없다."""
        from . import win_screen
        try:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            return win_screen.choices(PLAT.screens(sw, sh), PLAT.screen_works(sw, sh))
        except Exception as e:                              # noqa: BLE001
            config.log("화면 목록을 못 읽었습니다: %s" % e)
            return []

    def win_screen_now(self):
        """설정 '창을 띄울 화면' 을 지금 고를 것 가운데 하나로 (설정 화면이 칠할 값)."""
        from . import win_screen
        try:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            return win_screen.current(self.settings.get("winScreen"), self.win_screen_choices(),
                                      PLAT.screens(sw, sh), PLAT.screen_works(sw, sh))
        except Exception:                                   # noqa: BLE001
            return win_screen.MAIN

    def set_win_screen(self, value):
        """'창을 띄울 화면' 을 바꾼다. 떠 있는 창은 그대로 두고, 다음에 여는 창부터 그 화면에 뜬다."""
        self.settings["winScreen"] = value or "main"
        config.save_settings(self.settings)

    def _win_work(self):
        """창을 띄울 작업 영역 (root._poket_win_work - ui_common.work_rect 가 부른다). 주 화면이면 None.

        창을 열 때마다 부른다 - 모니터를 빼거나 활동 영역을 옮긴 것을 그때그때 본다 (화면 목록을 읽는 값은 싸다)."""
        want = self.settings.get("winScreen")
        if not want or want == "main":
            return None
        from . import win_screen
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        area = None
        if self.overlay is not None:
            try:
                area = self.overlay.area()
            except Exception:                               # noqa: BLE001
                area = None
        return win_screen.pick(want, area, PLAT.screens(sw, sh), PLAT.screen_works(sw, sh))

    def set_area_screen(self, rect, name=""):
        """그 화면 전체를 활동 영역으로 (트레이·설정의 '왼쪽 화면 / 오른쪽 화면')."""
        self.set_area_rect(rect)
        self.notify("포켓몬이 돌아다닐 영역을 %s 전체로 정했습니다." % (name or "그 화면"))

    def pick_area(self):
        """화면에 끌어서 활동 영역을 그린다 (캡처처럼)."""
        from .ui_area import pick_area
        if getattr(self, "_picking_area", False):
            return
        self._picking_area = True
        try:
            rect = pick_area(self.root, self.settings.get("areaRect")
                             or (self.overlay.area() if self.overlay else None))
        finally:
            self._picking_area = False
        if rect:
            self.set_area_rect(rect)
            self.notify("포켓몬이 돌아다닐 영역을 %d x %d 로 정했습니다."
                        % (rect[2] - rect[0], rect[3] - rect[1]))
        return rect

    def _area_changed(self):
        """영역이 바뀌었다. 저장하고, 밖에 있던 포켓몬을 안으로 들인다."""
        config.save_settings(self.settings)
        if self.overlay:
            for p in list(self.overlay.pets.values()) + list(self.overlay.eggs.values()):
                p.clamp()
                p.place()
        # 레이드 기둥은 영역 윗변에서 내려온다 - 영역이 바뀌면 따라간다.
        if self.raid_pillar is not None:
            self.raid_pillar.reposition()
        if getattr(self, "rift", None) is not None:
            self.rift.reposition()             # 균열 집결 빛기둥도
        # 낚시터는 영역 안 비율로 기억한다 - 같은 쪽에 다시 놓는다
        if getattr(self, "fishing", None) is not None:
            self.fishing.reposition()
        # 텃밭 화단도 (옮겨 두지 않았으면 연못 기본 자리 오른쪽 · 좁으면 연못 위 줄)
        if getattr(self, "garden", None) is not None:
            self.garden.reposition()
        self.refresh_tray()

    def set_show_grass(self, on):
        """풀숲(야생 조우)을 켜거나 끈다.

        끄면 화면에서 사라지는 것으로 끝나지 않고 서버에 물어보는 것도
        멈춘다 (WildController.enabled). 이미 데려온 포켓몬은 그대로
        걸어다닌다 - 끈 사람이 없애려는 것은 야생이지 포켓몬이 아니다.
        """
        on = bool(on)
        if on == bool(self.settings.get("showGrass", True)):
            return on
        self.settings["showGrass"] = on
        config.save_settings(self.settings)
        if self.wild:
            self.wild.set_enabled(on)
        self.refresh_tray()
        self.notify("풀숲을 켰습니다." if on else
                    "풀숲을 껐습니다. 데려온 포켓몬은 그대로 걸어다닙니다.")
        return on

    def toggle_grass(self):
        """트레이 메뉴에서 부른다. 설정 창이 열려 있으면 표시도 맞춘다."""
        on = self.set_show_grass(not self.settings.get("showGrass", True))
        if self.settings_win:
            try:
                self.settings_win.show_grass()
            except Exception:                               # noqa: BLE001
                pass
        return on

    # ---------------------------------------------------------------- 숨바꼭질 (시즌 7)
    def set_hide_seek(self, on):
        """숨바꼭질을 켜거나 끈다 (설정 · 트레이). 끄면 떠 있는 숨은 포켓몬은 그 자리 풀숲으로 바뀌고, 다음 확인부터
        서버에 hide=1 을 안 보낸다 (숨은 포켓몬을 받지 않는다). 풀숲 보이기가 꺼져 있으면 값만 바꾼다."""
        on = bool(on)
        if on == config.hide_pref(self.settings) and self.settings.get("hideSeek") is not None:
            return on
        self.settings["hideSeek"] = on
        config.save_settings(self.settings)
        if getattr(self, "wild", None) is not None:
            self.wild.set_hide(config.hide_seek(self.settings))
        self.refresh_tray()
        self.notify("숨바꼭질을 켰습니다." if on else "숨바꼭질을 껐습니다. 야생은 풀숲으로만 나옵니다.")
        return on

    def toggle_hide_seek(self):
        """트레이 메뉴에서 부른다. 설정 창이 열려 있으면 표시도 맞춘다."""
        on = self.set_hide_seek(not config.hide_pref(self.settings))
        if getattr(self, "settings_win", None):
            try:
                self.settings_win.show_hide()
            except Exception:                               # noqa: BLE001
                pass
        return on

    # ---------------------------------------------------------------- 낚시 (다음 시즌)
    def set_show_pond(self, on):
        """낚시터(연못)를 꺼내거나 넣어 둔다 (가방의 낡은낚싯대 · 설정 · 트레이 · 연못 메뉴의 '낚시터 숨기기' - 설정 pondOut).

        끌 때 줄이 던져져 있으면 거둔다 (미끼는 돌아온다 - fishing.set_visible). 숨긴 줄은 아무도 입질을 못 열어
        서버가 그동안 풀숲을 미룬다. 입질 중이면 그대로 - 곧 놓침으로 끝난다."""
        on = bool(on)
        if on == config.show_pond(self.settings):
            return on
        self.settings["pondOut"] = on
        config.save_settings(self.settings)
        if getattr(self, "fishing", None) is not None:
            self.fishing.set_visible(on)
        self.refresh_tray()
        self.notify("낚시터를 꺼냈습니다." if on else
                    "낚시터를 넣어 두었습니다. 가방의 낡은낚싯대를 쓰거나 설정 · 트레이 메뉴의 '낚시터 보이기' 로 다시 "
                    "꺼낼 수 있습니다.")
        return on

    def toggle_pond(self):
        """트레이 메뉴에서 부른다. 설정 창이 열려 있으면 표시도 맞춘다."""
        on = self.set_show_pond(not config.show_pond(self.settings))
        if getattr(self, "settings_win", None):
            try:
                self.settings_win.show_pond()
            except Exception:                               # noqa: BLE001
                pass
        return on

    def on_rift_push(self, ev):
        """알림 소켓의 {"t": "rift", "kind": room|events|sync|over|queue} (visit.Visit.on_event 가 넘긴다)."""
        rf = getattr(self, "rift", None)
        if rf is not None:
            rf.on_push(ev)

    def open_rift(self):
        """시간의 균열 탭 (트레이 · 오른쪽 클릭). 이벤트가 꺼져 있으면 아무것도 안 한다."""
        from . import ui_rift
        return ui_rift.open_tab(self)

    def on_cup_push(self, ev):
        """알림 소켓의 {"t": "cup", "s": found|open|back|out|sync} (visit.Visit.on_event 가 넘긴다)."""
        if getattr(self, "cup", None) is not None:
            self.cup.on_push(ev)

    def open_cup(self):
        """랜덤 배틀컵 탭 (트레이 · 오른쪽 클릭). 이벤트가 꺼져 있으면 아무것도 안 한다."""
        from . import ui_cup
        return ui_cup.open_tab(self)

    def on_fish_push(self, ev):
        """알림 소켓의 {"t": "fish", "s": "ready"} (visit.Visit.on_event 가 넘긴다) - 입질 시각이 지났다."""
        fz = getattr(self, "fishing", None)
        if fz is not None:
            fz.on_push(ev)

    def _clear_fishing(self):
        """로그아웃 · 세션 끊김 · 종료: 연못 · 타이머를 치운다 (서버의 줄은 그대로 - 다시 로그인하면 카드로 이어 받는다)."""
        fz = getattr(self, "fishing", None)
        if fz is not None:
            try:
                fz.clear()
            except Exception:                               # noqa: BLE001
                pass

    # ---------------------------------------------------------------- 열매 텃밭 (다음 시즌)
    def set_show_garden(self, on):
        """텃밭(화단)을 꺼내거나 넣어 둔다 (가방의 고라파덕물뿌리개 · 설정 · 트레이 · 화단 메뉴의 '텃밭 숨기기' - 설정
        gardenOut). 넣어 둬도 화분은 서버에서 그대로 자란다."""
        on = bool(on)
        if on == config.show_garden(self.settings):
            return on
        self.settings["gardenOut"] = on
        config.save_settings(self.settings)
        if getattr(self, "garden", None) is not None:
            self.garden.set_visible(on)
        self.refresh_tray()
        self.notify("텃밭을 꺼냈습니다." if on else
                    "텃밭을 넣어 두었습니다. 화분은 그대로 자랍니다. 가방의 고라파덕물뿌리개를 쓰거나 설정 · 트레이 "
                    "메뉴의 '텃밭 보이기' 로 다시 꺼낼 수 있습니다.")
        return on

    def toggle_garden(self):
        """트레이 메뉴에서 부른다. 설정 창이 열려 있으면 표시도 맞춘다."""
        on = self.set_show_garden(not config.show_garden(self.settings))
        if getattr(self, "settings_win", None):
            try:
                self.settings_win.show_garden()
            except Exception:                               # noqa: BLE001
                pass
        return on

    def _clear_garden(self):
        """로그아웃 · 세션 끊김 · 종료: 화단 · 타이머를 치운다 (화분은 서버에서 그대로 자란다 - 다시 로그인하면 카드로)."""
        gd = getattr(self, "garden", None)
        if gd is not None:
            try:
                gd.clear()
            except Exception:                               # noqa: BLE001
                pass

    # ---------------------------------------------------------------- 패치노트
    def show_patchnotes(self, greet=False):
        """이번 판에 무엇이 들어왔는지 본다 - 게시판의 패치노트 칸이다 (1.9.0).

        예전에는 '새로운 기능' 창을 따로 띄웠다. 이제 새 버전이 나오면 서버가
        게시판에 글을 올리므로 거기서 본다 - 지난 판들도 다 남아 있고, 댓글도
        달 수 있다.
        """
        self.open_patchnotes()

    def _tell_patchnotes_once(self):
        """갈아탄 뒤 처음 켰을 때 한 번 알린다. **창은 띄우지 않는다** (1.9.0).

        예전에는 '새로운 기능' 창이 저절로 떴다. 이제는 운영체제 알림 한 번과
        게시판 탭의 표시로 알리고, 내용은 게시판의 패치노트 칸에서 본다.

        **처음 켠 사람에게는 알리지 않는다.** 아직 써보지도 않은 프로그램의
        변경 내역은 읽을 이유가 없다. 대신 지금 버전을 적어 둬서, 다음에
        갈아탄 뒤에는 보게 한다.

        버전을 적는 것은 알리든 말든 먼저 한다. 알림 쪽에서 무슨 일이
        나도 다음 실행마다 같은 안내가 또 뜨는 일은 없어야 한다.
        """
        last = self.settings.get("lastRunVersion") or ""
        if last == VERSION:
            return
        self.settings["lastRunVersion"] = VERSION
        config.save_settings(self.settings)
        if not last or not patchnotes.entry(VERSION):
            return
        # 이번 판의 패치노트 글은 아직 안 본 것이다 (note_board 가 본다)
        self._patch_fresh = True
        # 부팅으로 켜졌으면 한참 미룬다. 컴퓨터를 켜자마자 알림이 튀어나오면
        # 다른 알림들에 묻힌다.
        self.root.after(12000 if self.autostarted else 2200, self._toast_updated)

    def _toast_updated(self):
        self.toast("포스크탑 v%s 업데이트 완료" % VERSION,
                   "바뀐 것은 게시판의 '패치노트' 에서 볼 수 있습니다.", kind="update")

    # ------------------------------------------------ 켜 둔 동안의 새 버전
    def _schedule_update_check(self):
        """켜 둔 동안에도 새 버전을 살펴본다.

        예전에는 켤 때 한 번만 봤다(check_update). 이 프로그램은 한 번
        켜면 몇 주씩 그대로 도는 종류라, 그러면 새 판이 나와도 컴퓨터를
        다시 켤 때까지 모른다.
        """
        if self._quitting:
            return
        if not updater.is_frozen() or not updater.supported():
            return          # 개발 중(파이썬)에는 건드리지 않는다
        if self._update_job is not None:
            try:
                self.root.after_cancel(self._update_job)
            except Exception:                               # noqa: BLE001
                pass
        self._update_job = self.root.after(
            int(UPDATE_EVERY_HOURS * 3600 * 1000), self._update_tick)

    def _update_tick(self):
        self._look_for_update()
        self._schedule_update_check()

    # 새 판이 나오면 서버가 소켓으로 바로 알린다 (2.5.0, 서버의 release_watch). 한 시간마다 하는 확인은
    # 그대로 둔다 - 소켓이 끊겨 있거나 옛 서버일 때 받쳐 준다.
    UPDATE_HINT_SPREAD_MS = 20000

    def on_update_hint(self, ver):
        """서버가 알려 준 최신 판. 내 판보다 새것이면 늘 하던 확인(깃허브)을 바로 한다.

        서버의 말은 '확인해 보라' 는 신호일 뿐이다 - 받을 파일은 깃허브에서 직접 찾는다 (updater). 붙어 있는
        사람이 모두 같은 순간에 깃허브를 두드리지 않게 저마다 조금씩(최대 UPDATE_HINT_SPREAD_MS) 늦춘다.
        '나중에' 를 고른 판이면 다시 묻지 않는다 (_look_for_update 가 본다).
        """
        if not ver or self._quitting or self._update_hint_job is not None:
            return False
        if not updater.is_frozen() or not updater.supported():
            return False            # 개발 중(파이썬)에는 건드리지 않는다
        if not updater.newer(ver, VERSION):
            return False
        if ver == (self.settings.get("updateSkipped") or ""):
            return False

        def go():
            self._update_hint_job = None
            self._look_for_update()
        self._update_hint_job = self.root.after(random.randint(0, self.UPDATE_HINT_SPREAD_MS), go)
        return True

    def _look_for_update(self):
        """깃허브에 새 판이 있는지 물어본다. 있으면 물어보는 창까지.

        확인은 작업 스레드에서 한다. tk 스레드에서 하면 답이 올 때까지
        포켓몬이 얼어붙는다.
        """
        if self._quitting or self._update_asking:
            return
        self._update_asking = True

        def done(info, err):
            # **창을 다 닫은 뒤에 내린다.** 창이 떠 있는 동안에도 예약된
            # 확인은 계속 깨어나므로, 먼저 내리면 물어보는 창이 둘 뜬다.
            try:
                if err:
                    return config.log("업데이트 확인 실패: %s" % err)
                if not info or self._quitting:
                    return
                if info.get("version") == (self.settings.get("updateSkipped")
                                           or ""):
                    return      # 이 판은 나중에 하겠다고 했다
                self._offer_update(info)
            finally:
                self._update_asking = False
        run_async(self.root, updater.check, done)

    def _offer_update(self, info):
        """새 판을 찾았다. 알림을 띄우고 물어본다."""
        ver = info.get("version") or "?"
        config.log("새 버전 %s 발견 (켜 둔 동안)" % ver)
        self.toast("포스크탑 v%s 이(가) 나왔습니다" % ver,
                   "지금 받을지 묻는 창을 열었습니다. 나중에 받아도 됩니다.",
                   kind="update")
        try:
            want = NewVersionAsk(self.root, info).show()
        except Exception as e:                              # noqa: BLE001
            config.log("새 버전 안내 창 오류: %s" % e)
            return
        if want != "now":
            # 같은 판을 UPDATE_EVERY_HOURS 마다 다시 물어보면 그게 방해다.
            # 다음에 새로 켤 때 다시 묻는다.
            self.settings["updateSkipped"] = ver
            config.save_settings(self.settings)
            return self.notify("새 버전은 나중에 받습니다.")
        try:
            result, new_exe = UpdateWindow(self.root, info).show()
        except Exception as e:                              # noqa: BLE001
            config.log("업데이트 창 오류: %s" % e)
            return
        if result != "updated" or not new_exe:
            return
        try:
            updater.relaunch(new_exe,
                             [autostart.FLAG] if self.autostarted else [])
        except Exception as e:                              # noqa: BLE001
            return config.log("새 버전 실행 실패: %s" % e)
        self.quit()

    # 걷기 말고 다른 동작. 종마다 아홉 개라 켤 때 다 받으면 첫 화면이
    # 한참 늦어진다. 포켓몬이 이미 나와서 걸어다니는 동안 뒷줄에서
    # 하나씩 받아 채운다 - 다 받기 전에는 그냥 걷기만 한다.
    #
    # 순서가 중요하다. Idle 이 제일 자주 보이고(가만히 있을 때마다),
    # Faint 는 배틀에서 지는 순간에만 쓴다.
    # Attack/Charge/Shoot 은 뺐다 - 칸 크기가 크게 달라서 배틀 연출에서
    # 도트가 튀었다. 안 쓰는 것을 받아 둘 이유가 없다.
    ANIM_ORDER = walk_cache.ANIMS

    def _prefetch_anims(self, mons):
        if self._anim_job or not self.overlay:
            return
        nums = []
        for m in mons:
            # 메가 폼으로 걷는 포켓몬은 그 폼의 동작을 받는다 (look_num)
            n, sh = look_num(m), T.skin(m)
            # 걷는 도트가 없는 종은 다른 동작도 없다. 물어볼 것도 없다.
            if (n and (n, sh) not in nums
                    and (self.overlay.walks.get(walk_cache.key(n, sh))
                         or self.overlay.walks.get(n))):
                nums.append((n, sh))
        sheets = self.overlay.sheets
        want = [(n, sh, a) for n, sh in nums for a in self.ANIM_ORDER
                if walk_cache.sheet_key(n, a, sh) not in sheets
                or walk_cache.needs_points(n, a, sh, (sheets[walk_cache.sheet_key(n, a, sh)] or (None, None))[1])]
        if not want:
            return
        self._anim_job = True

        def work():
            got = {}
            for n, sh, a in want:
                if self._quitting:
                    break
                got[walk_cache.sheet_key(n, a, sh)] = walk_cache.ensure(
                    self.api, n, a, shiny=sh)
            return got

        def done(r, err):
            self._anim_job = False
            if err or not r or self._quitting or not self.overlay:
                return
            self.overlay.sheets.update(r)
            pets = list(self.overlay.pets.values())
            for p in pets:
                p.drop_guessed(self.overlay.sheets)        # 머리 자리를 이제 받은 동작은 제자리로 다시 얹는다
            self.prebuild_deco(pets)

        run_async(self.root, work, done)

    # ---------------- 꾸미기 (버전 2): 장식 얹기는 작업 스레드에서 미리 ----------------
    # 장식을 얹는 데 동작 하나에 0.05~0.1초 걸린다. 화면 스레드에서 처음 그 동작을 할 때 만들면 그동안 모든 포켓몬과
    # 배틀이 멈춘다. 같은 인자로 작업 스레드에서 먼저 불러 두면 sprites 캐시에서 바로 나온다.
    def _prebuild_walks(self, mons, walks):
        """(작업 스레드) 동기화 때 받은 걷기 시트로, 장식을 낀 포켓몬의 걷는 도트를 미리 만든다 (Overlay.anim_of 와 같은 인자)."""
        from . import overlay as O
        settings = self.overlay.settings if self.overlay else self.settings
        for m in mons:
            if not DECO.parts(m.get("deco"))[0]:
                continue
            sheet, meta = O.walk_entry(walks, m)
            if sheet and meta:
                try:
                    O.build_walk(settings, sheet, meta, m)
                except Exception:                           # noqa: BLE001
                    pass

    def prebuild_deco(self, pets):
        """장식을 낀 포켓몬의 다른 동작(서기 · 앉기 · 점프 ...)을 작업 스레드에서 미리 만든다 (Pet.anim_for 와 같은 인자)."""
        ov = self.overlay
        if ov is None:
            return
        jobs = []
        for p in pets:
            acc = getattr(p, "deco_acc", ())
            if not acc or not getattr(p, "walking_sprite", False):
                continue
            for a in walk_cache.ANIMS:
                if a in p.anims:
                    continue
                ent = ov.sheets.get(walk_cache.sheet_key(p.look, a, T.skin(p.mon)))
                if ent and ent[0] and ent[1]:
                    jobs.append((ent[0], ent[1], p.base_scale, a, acc))
        if not jobs:
            return
        th = ov.settings["targetHeight"]

        def work():
            from . import sprites
            for sheet, meta, scale, a, acc in jobs:
                if self._quitting:
                    break
                try:
                    sprites.load_walk(sheet, meta, th, scale=scale, name=a, deco=acc)
                except Exception:                           # noqa: BLE001
                    pass
        run_async(self.root, work, lambda _r, _e: None)

    def toggle_names(self):
        self.settings["showNames"] = not self.settings.get("showNames")
        config.save_settings(self.settings)
        if self.overlay:
            # 이름표 창만 붙이거나 뗀다. refresh_visuals() 로 도트를 다시
            # 만들면 배틀 중에 싸우던 도트까지 사라진다. 배틀 중이면 저장만
            # 되고, 배틀이 끝나 이름표를 풀 때 반영된다.
            self.overlay.apply_names()
        self.refresh_tray()

    def _tell_autostart_once(self):
        """부팅 등록을 했다는 것을 딱 한 번 알린다.

        기본으로 켜지는 기능이다. 쓰던 사람은 업데이트만 했는데 부팅
        목록에 이름이 생긴다. 나중에 작업 관리자에서 그걸 발견했을 때의
        반응은 "언제 이게 들어갔지" 이고, 거기서부터는 악성코드를 보는
        눈이 된다. 한 번은 말해야 한다.

        부팅으로 켜진 판에서는 띄우지 않는다 - 컴퓨터를 켜자마자 창이
        튀어나오면 그것대로 방해다. (부팅으로 켜졌다는 건 이미 등록돼
        있었다는 뜻이라, 첫 등록이 여기로 올 일은 원래 없다)
        """
        if self.settings.get("autostartTold") or self.autostarted:
            return
        if autostart.state()[0] != "on":
            return
        self.settings["autostartTold"] = True
        config.save_settings(self.settings)
        try:
            import tkinter.messagebox as mb
            mb.showinfo("포스크탑",
                        "이제 컴퓨터를 켜면 포스크탑도 같이 시작합니다."
                        + chr(10) + chr(10) +
                        "끄고 싶으면 트레이 아이콘을 우클릭해서" + chr(10) +
                        "'컴퓨터 켤 때 같이 시작' 의 체크를 풀면 됩니다.")
        except Exception:                                   # noqa: BLE001
            pass

    def set_autostart(self, want):
        """컴퓨터를 켤 때 같이 시작할지 정한다.

        **레지스트리가 진실이고 설정 파일은 그 사본이다.** 그래서 등록에
        실패하면 설정도 바꾸지 않는다 - 화면에는 "켜짐" 인데 실제로는
        안 켜지는 상태를 만들지 않으려는 것이다.

        돌려주는 한 줄은 사용자에게 그대로 보여줘도 되는 말이다.
        """
        want = bool(want)
        ok, msg = autostart.enable() if want else autostart.disable()
        if ok:
            self.settings["autostart"] = want
            config.save_settings(self.settings)
        self.notify(msg)
        self.refresh_tray()
        self._refresh_autostart_ui()
        return ok, msg

    def _refresh_autostart_ui(self):
        """열려 있는 설정 화면의 표시를 다시 맞춘다.

        트레이에서 껐는데 설정 탭은 켜진 채로 남아 있으면, 거기서 다시
        누를 때 tk 가 먼저 체크를 뒤집어 놓기 때문에 정반대로 동작한다.
        """
        pane = None
        if getattr(self, "hub", None):
            # 설정 화면은 마이페이지 탭 안에 있다 (톱니바퀴를 눌러야 생긴다)
            pane = getattr(self.hub.panes.get("my"), "settings", None)
        pane = pane or getattr(self, "settings_win", None)
        if pane is not None and hasattr(pane, "show_autostart"):
            try:
                pane.show_autostart()
            except Exception:                               # noqa: BLE001
                pass

    def toggle_autostart(self):
        ok, msg = self.set_autostart(not self.settings.get("autostart"))
        # 트레이에서 누른 것은 화면에 아무 자국도 안 남는다. 잘못되면
        # 체크만 안 켜지고 끝이라 왜 안 되는지 알 길이 없다.
        if not ok or "작업 관리자" in msg:
            try:
                import tkinter.messagebox as mb
                mb.showwarning("포스크탑", msg)
            except Exception:                               # noqa: BLE001
                pass

    # ---- 계정 ----
    def logout(self):
        if not confirm(self.root, "로그아웃",
                       "로그아웃하면 이 기기의 저장된 로그인이 지워집니다.\n계속할까요?", danger=False, ok_text="로그아웃"):
            return

        def work():
            try:
                self.api.logout()
            except Exception:
                pass
            config.clear_session()
        run_async(self.root, work, lambda r, e: self._restart_login())

    def _restart_login(self):
        self._stop_guild_sock()
        self.guild_friendly(False)
        self.close_league()
        self.guild_id, self.guild_chat, self._guild_dot = None, 0, None
        self.tm_new = 0                        # 다른 계정으로 들어오면 그 계정의 수를 다시 받는다
        self._stop_visit()                     # 놀러 가기를 끝내고 내 도트를 되살린 뒤에 지운다
        self.close_focus()                     # 집중 모드 · 시간표 · 집중 창 · 알림 창 (독립 검토 #3)
        self.close_olympics()
        self.close_arena()
        if self.wild:
            self.wild.stop()
        self._clear_fishing()
        self._clear_garden()
        if self.expedition:
            self.expedition.clear()
        if self.overlay:
            self.overlay.clear()
        self.close_windows()
        if self.battle:
            self.battle.close()
        self.api = None
        self.username = None
        self.balls = 0
        self.money = 0
        # 로그인을 지웠으면 부팅 등록도 뗀다. 안 그러면 컴퓨터를 켤 때마다
        # 로그인 창만 뜨고, 그걸 멈추려면 오히려 게임에 로그인부터 해야
        # 하는 처지가 된다. 다시 로그인하면 start_ui 에서 다시 붙는다.
        # (세션 만료는 다르다 - 계정은 살아 있으니 거기서는 떼지 않는다)
        autostart.disable()
        self.refresh_tray()
        # show_login() 이 로그인에 성공하면 그 안에서 after_login() 까지
        # 부른다. 여기서 한 번 더 부르면 폴링 예약과 컨트롤러가 두 벌씩
        # 생긴다. 지금은 각 컨트롤러에 'is None' 가드가 있어 증상이 안
        # 보이지만, 가드 없는 것을 하나라도 추가하는 순간 드러난다.
        self.show_login()

    def delete_account(self):
        if not confirm(self.root, "회원탈퇴",
                       "계정과 보유한 포켓몬이 전부 삭제됩니다.\n"
                       "되돌릴 수 없습니다. 정말 진행할까요?",
                       ok_text="회원탈퇴"):
            return
        pw = ask_password(self.root, "회원탈퇴",
                          "확인을 위해 비밀번호를 입력해 주세요.")
        if not pw:
            return

        def done(r, err):
            if err:
                return self.notify(getattr(err, "message", str(err)))
            config.clear_session()
            # 계정이 없어졌다. 이걸 안 떼면 다음 부팅부터 **없는 계정으로
            # 로그인하라는 창**이 뜨고, 그걸 멈출 방법이 프로그램 안에
            # 없다. 지우고 나가는 사람에게 남겨서는 안 되는 흔적이다.
            autostart.disable()
            self.notify(r.get("message", "탈퇴가 완료되었습니다."))
            self.root.after(1500, self.quit)
        run_async(self.root, lambda: self.api.delete_account(pw), done)

    # ---------------------------------------------------------------- 다시 켜기
    def restart(self):
        """이 프로그램을 끄고 다시 켠다 (화면 테마를 바꿨을 때).

        새로 켜지는 쪽은 RELAUNCH 표시를 달고 나가서, 이쪽이 다 꺼질 때까지 잠깐 기다린다
        (main - 한 번만 실행 잠금). 못 띄웠으면 끄지 않는다 - 꺼지기만 하고 안 켜지는 것이 제일 나쁘다.
        """
        try:
            cmd, cwd = _self_command([RELAUNCH])
            kw = {"cwd": cwd, "close_fds": True}
            if os.name == "nt":
                import subprocess
                kw["creationflags"] = (getattr(subprocess, "DETACHED_PROCESS", 0)
                                       | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
            else:
                import subprocess
                kw["start_new_session"] = True
                kw["stdout"] = kw["stderr"] = subprocess.DEVNULL
            subprocess.Popen(cmd, **kw)
        except Exception as e:                              # noqa: BLE001
            config.log("다시 켜기 실패: %s" % e)
            return False
        config.log("다시 켭니다: %s" % " ".join(cmd))
        self.quit(hard=True)
        return True

    # ---------------------------------------------------------------- 종료
    def quit(self, hard=False):
        """끈다. hard = 다시 켜는 중 (restart) - 정리할 것만 정리하고 Tk 를 부수지 않은 채 프로세스를 바로 끝낸다."""
        if self._quitting:
            return
        self._quitting = True
        try:
            self.hotkey.stop()                # 등록해 둔 단축키를 운영체제에 돌려준다
        except Exception:                                   # noqa: BLE001
            pass
        self._stop_guild_sock()
        self.guild_friendly(False)
        self.close_league()
        self._stop_visit()
        if self._update_job is not None:
            try:
                self.root.after_cancel(self._update_job)
            except Exception:                               # noqa: BLE001
                pass
            self._update_job = None
        self.close_windows()
        if self.wild:
            self.wild.stop()
        self._clear_fishing()
        self._clear_garden()
        if self.expedition:
            self.expedition.clear()
        if self.overlay:
            self.overlay.stop()
            self.overlay.clear()
        if self.battle:
            self.battle.close()
        if self.tray:
            self.tray.stop()
        if hard:
            # 화면 테마를 바꿔 다시 켤 때 (2026-10-26): 새 프로세스는 이미 떴다. 여기서 Tk 를 부수거나 파이썬이 마무리를
            # 하는 사이에 Tcl 메모리 오류('alloc: invalid block')로 죽은 적이 있어서 (맥이면 '예기치 않게 종료' 창),
            # 잠금만 풀고 바로 끝낸다. 남은 것은 운영체제가 치운다.
            single.release()
            os._exit(0)
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self):
        self.root.after(120, self.boot)
        # 멈추면 알아채고 강제 종료를 묻는다 (1.13.3) - 맥은 Dock 에 안 떠서 '강제 종료' 창에 안 나온다
        watchdog.start(self.root, self)
        self.root.mainloop()


# 스스로 다시 켤 때 다는 표시 (App.restart). 이게 있으면 앞의 것이 꺼질 때까지 기다린다.
RELAUNCH = "--relaunch"
RELAUNCH_WAIT = 20.0        # 초. 앞의 것이 정리하는 데 이보다 오래 걸린 적은 없다


def _self_command(extra):
    """이 프로그램을 다시 띄우는 명령과 그 자리. (명령, cwd)"""
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":
            app = updater.app_bundle()
            if app:
                # 번들 안의 실행 파일을 바로 부르면 Dock · 권한이 번들로 안 묶인다
                return ["/usr/bin/open", "-n", app, "--args"] + list(extra), os.path.dirname(app)
        exe = sys.executable
        return [exe] + list(extra), os.path.dirname(exe)
    script = os.path.abspath(sys.argv[0])
    if os.path.basename(script) == "__main__.py":
        return [sys.executable, "-m", "poketdesktop"] + list(extra), os.getcwd()
    return [sys.executable, script] + list(extra), os.path.dirname(script)


def main():
    config.log("=== 시작 ===")
    missing = PLAT.missing_requirement()
    if missing:
        # 여기서 조용히 죽으면 "눌렀는데 아무 일도 안 난다" 가 된다.
        # 무엇이 없는지, 무엇을 치면 되는지까지 말해 준다.
        config.log("필요한 것이 없습니다: %s" % missing)
        _tell_missing(missing)
        return
    # 두 개가 같이 돌면 포켓몬이 겹쳐 그려지고 서버도 두 번씩 두드린다.
    # 트레이 아이콘이 '숨겨진 아이콘' 안에 들어가 있어서, 이미 켜져
    # 있는 걸 못 보고 다시 누르기가 아주 쉽다.
    _lock, running = single.acquire(config.data_dir())
    if running and RELAUNCH in sys.argv:
        # 스스로 다시 켠 것이다 (화면 테마). 앞의 것이 아직 정리 중이다 - 꺼질 때까지 기다린다.
        import time
        until = time.time() + RELAUNCH_WAIT
        while running and time.time() < until:
            # 윈도우는 '이미 있다' 고 할 때도 그 뮤텍스의 손잡이를 준다. 쥔 채로 기다리면 앞의 것이
            # 꺼져도 뮤텍스가 안 사라져서 영영 '이미 있다' 가 된다 - 놓고 다시 묻는다.
            single.release()
            time.sleep(0.25)
            _lock, running = single.acquire(config.data_dir())
    if running:
        config.log("이미 실행 중이라 새로 켜지 않습니다")
        single.tell_user()
        return
    try:
        App().run()
    except Exception as e:                     # noqa: BLE001
        import traceback
        config.log("치명적 오류: %s\n%s"
                   % (e, traceback.format_exc()))
        raise
    finally:
        single.release()


def _tell_missing(msg):
    try:
        import tkinter as tk
        from tkinter import messagebox
        PLAT.before_tk()
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("포스크탑", msg)
        r.destroy()
    except Exception:                                       # noqa: BLE001
        print(msg)
