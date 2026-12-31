# -*- coding: utf-8 -*-
"""트레이 아이콘 — 화면 오른쪽 아래 '숨겨진 아이콘 표시' 안에 뜬다.

pystray 는 자기 스레드에서 도는데 tkinter 는 다른 스레드에서 만지면 안 된다.
그래서 메뉴를 누르면 무조건 root.after 로 tk 스레드에 넘겨서 실행한다.

## 맥은 pystray 를 못 쓴다

pystray 의 맥 백엔드는 `NSApplication.run()` 을 부른다. 그걸 별도
스레드에서 부르면 파이썬 예외도 못 남기고 프로세스가 그 자리에서 죽는다
(SIGTRAP). tkinter 도 메인 스레드를 쓰므로 자리를 비켜 줄 수도 없다.
그래서 맥은 `tray_mac.py` 가 NSStatusItem 을 직접 만든다.

**메뉴에 무엇이 들어가는지는 여기 한 곳에만 적는다** (`TrayBase.spec`).
양쪽에 따로 적어 두면 한쪽만 고치는 날이 반드시 온다. 백엔드는 그
목록을 자기 방식으로 그리기만 한다.
"""
import sys
import threading

from . import autostart, config
from common.version import VERSION

# ---------------------------------------------------------------- 메뉴 서술
SEP = object()          # 구분선


class Item(object):
    """메뉴 한 줄. 어느 트레이 라이브러리에도 안 매인 형태로 적는다.

    text/checked/enabled 는 값이어도 되고 인자 없는 함수여도 된다.
    함수로 주면 메뉴를 열 때마다 다시 물어본다 (친구 요청 개수처럼
    수시로 바뀌는 것).
    """

    __slots__ = ("text", "action", "submenu", "checked", "enabled",
                 "default", "radio")

    def __init__(self, text, action=None, submenu=None, checked=None,
                 enabled=True, default=False, radio=False):
        self.text = text
        self.action = action
        self.submenu = submenu
        self.checked = checked
        self.enabled = enabled
        self.default = default
        self.radio = radio


def val(v):
    return v() if callable(v) else v

# 84px 짜리 "아주 크게" 는 뺐다. 바탕화면을 너무 가린다.
# 그래도 크게 하고 싶으면 설정 창의 슬라이더로 120 까지 올릴 수 있다.
SIZE_PRESETS = [("작게", 36), ("보통", 48), ("크게", 64)]


def board_label(app):
    """트레이의 게시판 줄. 화면에 자국이 안 남는 것을 괄호에 적는다.

    내 글·댓글에 달린 새 댓글이 가장 먼저다 (사람이 나에게 한 말이다).
    """
    n = int(getattr(app, "board_unseen", 0) or 0)
    if n:
        return "게시판  (새 댓글 %d)" % n
    if getattr(app, "notice_unseen", False):
        return "게시판  (새 공지)"
    if getattr(app, "patch_unseen", False):
        return "게시판  (새 패치노트)"
    return "게시판"
AREA_PRESETS = [("좁게", 360, 240), ("보통", 520, 360),
                ("넓게", 760, 520), ("화면 전체", 0, 0)]


def focus_label(app):
    """포켓몬과 집중하기 줄. 남은 시간은 적지 않는다 - 메뉴 글은 동기화 때만 바뀌어서 금방 틀린다."""
    f = getattr(app, "focus", None)
    if f is not None and f.active():
        return "집중 중 · %s" % ((f.view or {}).get("act") or "?")
    return "포켓몬과 집중하기..."


def olympics_items(tray, app):
    """포스크탑 올림픽 줄 (신청 받는 중 · 경기 중 · 끝난 뒤 기록실에만). 글은 메뉴를 열 때마다 다시 묻는다."""
    o = getattr(app, "olympics", None)
    if o is None or not o.on():
        return []
    from . import ui_olympics
    if not ui_olympics.tab_open():
        return []                    # 12/1 허브에서 올림픽 탭을 뺐다 - 눌러도 열 탭이 없다
    return [Item(lambda: o.label(), lambda: tray.call(app.open_olympics))]


def arche_items(tray, app):
    """아르케의 여섯 봉인 (2.4.0): 이벤트 기간에만 '아르케의 일지'. 글은 메뉴를 열 때마다 다시 묻는다."""
    a = getattr(app, "arche", None)
    if a is None or not a.on():
        return []
    return [Item(lambda: a.label(), lambda: tray.call(app.open_arche))]


def rift_items(tray, app):
    """시간의 균열 (시즌 8): 이벤트 창 안(/api/me 의 rift 카드가 있을 때)에만. 글은 메뉴를 열 때마다 다시 묻는다
    (집결 중 · 잡기 권리 · 대기 중)."""
    from . import ui_rift
    r = getattr(app, "rift", None)
    if not ui_rift.tab_on(app):
        return []
    return [Item(lambda: r.label(), lambda: tray.call(app.open_rift))]


def cup_items(tray, app):
    """랜덤 배틀컵 (시즌 9): 이벤트 기간에만 (/api/me 의 cup 카드). 글은 메뉴를 열 때마다 다시 묻는다."""
    from . import ui_cup
    if not ui_cup.tab_on(app):
        return []
    return [Item(lambda: app.cup.label(), lambda: tray.call(app.open_cup))]


def pond_items(tray, app):
    """낚시 (시즌 7): 서버가 낚시를 열었고 연못을 꺼내 봤거나 가방에 낡은낚싯대가 있을 때만 '낚시터 보이기'
    (config.pond_used)."""
    fz = getattr(app, "fishing", None)
    if fz is None or not getattr(fz, "open", False) or not config.pond_used(app.settings, fz):
        return []
    return [Item("낚시터 보이기", lambda: tray.call(app.toggle_pond),
                 checked=lambda: config.show_pond(app.settings))]


def garden_items(tray, app):
    """열매 텃밭 (시즌 7): 서버가 텃밭을 열었고 화단을 꺼내 봤거나 가방에 물뿌리개가 있을 때만 '텃밭 보이기'
    (config.garden_used)."""
    gd = getattr(app, "garden", None)
    if gd is None or not getattr(gd, "open", False) or not config.garden_used(app.settings, gd):
        return []
    return [Item("텃밭 보이기", lambda: tray.call(app.toggle_garden),
                 checked=lambda: config.show_garden(app.settings))]


def hide_items(tray, app):
    """숨바꼭질 (시즌 7): 열렸을 때만 '숨바꼭질' (WildController.hide_open). 풀숲 띄우기를 끄면 죽는다 (설정 창의 하위 칸)."""
    w = getattr(app, "wild", None)
    if w is None or not getattr(w, "hide_open", lambda: False)():
        return []
    return [Item("숨바꼭질", lambda: tray.call(app.toggle_hide_seek),
                 checked=lambda: config.hide_pref(app.settings),
                 enabled=lambda: bool(app.settings.get("showGrass", True)))]


def with_garden(tray, app, rows):
    """'바탕화면' 하위 메뉴의 보이기 줄들 끝에 '텃밭 보이기' · '숨바꼭질' 을 붙인다 (낚시터 보이기 다음 - 설정 창과
    같은 차례. 그 아래에 크기 · 활동 범위 칸이 온다)."""
    return list(rows) + garden_items(tray, app) + hide_items(tray, app)


def make_icon_image(size=64):
    """트레이 아이콘 — 컴퓨터 화면 안의 몬스터볼.

    작업표시줄·exe 와 같은 그림을 쓴다 (appicon 에서 한 번만 그린다).
    """
    from . import appicon
    return appicon.make(size)


def random_label(app):
    """트레이의 랜덤 배틀 줄. 오늘 몇 판 더 걸 수 있는지 괄호에 적는다 (1.13, 하루 상한은 서버가 정한다).

    남은 수는 동기화(/api/me 의 fight)에 실려 온다. 아직 모르면(켜자마자·옛 서버) 숫자 없이 둔다.
    """
    left = getattr(app, "fight_left", None)
    if left is None:
        return "랜덤 배틀"
    if left <= 0 and getattr(app, "fight_practice", None):
        # 새 서버는 20판 뒤에도 받는다 - 점수 없는 연습판으로 (옛 서버는 practice 칸이 없어 아래 글 그대로)
        return "랜덤 배틀  (연습판 · 점수 없음)"
    if left <= 0:
        return "랜덤 배틀  (오늘은 다 함)"
    return "랜덤 배틀  (%d판 남음)" % left


def stealth_label(app):
    """긴급 숨기기 줄의 글자. 숨겨 둔 동안에는 '다시 보이기', 단축키를 골랐으면 옆에 적는다."""
    try:
        if app.stealth_on():
            return "다시 보이기"
        from . import hotkey
        key = app.boss_key()
        return "모두 숨기기  (%s)" % hotkey.label(key) if key else "모두 숨기기"
    except Exception:                                       # noqa: BLE001
        return "모두 숨기기"


class TrayBase(object):
    """양쪽 트레이가 같이 쓰는 것 — 제목과 메뉴 내용."""

    def __init__(self, app):
        self.app = app

    # ---- tk 스레드로 넘기기 ----
    def call(self, fn, *a):
        app = self.app

        def run():
            # 숨겨 둔 채로(긴급 숨기기) 메뉴에서 무엇을 고르면 창이 안 보여 고장처럼 보인다.
            # 숨기기를 푸는 줄이 아니면 먼저 되돌린다.
            wake = getattr(app, "wake", None)
            if wake is not None and getattr(fn, "__name__", "") != "toggle_stealth":
                wake()
            fn(*a)
        app.root.after(0, run)

    # ---- 알림 ----
    def toast(self, title, message):
        """운영체제 알림을 한 번 띄운다. 띄웠으면 True.

        **여기로 오는 것은 화면에 아무 자국도 남지 않는 일뿐이다** -
        새 버전과 친구 요청. 게임 안에서 벌어지는 일(잡았다, 레벨이
        올랐다)은 절대 여기로 보내지 않는다. 켜 두고 잊어버리는
        프로그램이라, 그런 것까지 구석에서 튀어나오면 하던 일을
        방해하고 결국 프로그램을 끄게 된다.

        띄울 수 없는 환경이면 조용히 False. 알림은 있으면 좋은 것이고,
        없다고 해서 하던 일이 멈춰서는 안 된다.
        """
        return False

    def _title(self):
        u = self.app.username or "로그인 안 됨"
        n = len(self.app.overlay.pets) if self.app.overlay else 0
        return "포스크탑 — %s   바탕화면 %d마리   몬스터볼 %d개" % (
            u, n, self.app.balls)

    # ---- 메뉴 ----
    def spec(self):
        a = self.app
        s = a.settings

        if a.api is None:
            # 아직 로그인 전이다(대개 부팅 직후 인터넷을 기다리는 중).
            # 아래 항목들은 전부 서버가 있어야 하는 일이라 눌러도 실패한다.
            # 그래도 아이콘은 떠 있어야 한다 - 아무것도 없으면 사용자는
            # "자동 시작이 안 됐다" 고 여기고 바탕화면 아이콘을 다시 누른다.
            return [
                Item("서버에 연결하는 중입니다...", enabled=False),
                Item("버전 %s" % VERSION, enabled=False),
                SEP,
                Item("종료", lambda: self.call(a.quit)),
            ]

        size_items = [
            Item(label, (lambda v: lambda: self.call(a.set_size, v))(v),
                 checked=(lambda v: lambda: s["targetHeight"] == v)(v),
                 radio=True)
            for label, v in SIZE_PRESETS]

        area_items = [
            Item(label,
                 (lambda w, h: lambda: self.call(a.set_area, w, h))(w, h),
                 checked=(lambda w, h: lambda: not s.get("areaRect") and (
                     (s["areaW"], s["areaH"]) == (w, h) if w else s["areaW"] > 1200
                 ))(w, h),
                 radio=True)
            for label, w, h in AREA_PRESETS]
        # 직접 그리기. 미리 정한 네 가지로는 '작업표시줄 위 띠' 나 '둘째 모니터'
        # 같은 자리를 만들 수가 없다.
        # 모니터가 둘 이상이면 화면을 통째로 고를 수 있다 (1.9.1 - 왼쪽 화면 / 오른쪽 화면).
        # 한 대면 이 줄들은 없다.
        try:
            choices = list(a.screen_choices())
        except Exception:                                   # noqa: BLE001
            choices = []
        screen_rects = [list(r) for _n, r in choices]
        if choices:
            area_items = area_items + [SEP] + [
                Item("%s 전체" % name,
                     (lambda r, n: lambda: self.call(a.set_area_screen, r, n))(rect, name),
                     checked=(lambda r: lambda: list(s.get("areaRect") or []) == list(r))(rect),
                     radio=True)
                for name, rect in choices]
        area_items = area_items + [
            SEP,
            Item("화면에 직접 그리기...", lambda: self.call(a.pick_area),
                 # 화면을 통째로 고른 것도 areaRect 에 든다 - 그건 위 줄에 표시된다
                 checked=lambda: bool(s.get("areaRect"))
                 and list(s.get("areaRect")) not in screen_rects, radio=True),
        ]

        # ---- 하위 메뉴들 ----
        # 맨 위 칸은 짧게 둔다 (2026-11-30, 맥 · 윈도우 모두 '트레이 메뉴가 너무 길다'). 위에 남기는 것은
        # 자주 누르는 것 · 이벤트 기간에만 뜨는 줄 · 화면에 자국이 없어 숫자가 유일한 단서인 줄(친구 요청 ·
        # 게시판)뿐이고, 나머지는 배틀 / 바탕화면 / 설정 으로 묶는다. 맥은 묶음을 그 자리에서 접고 편다 (tray_mac).
        battle_items = [
            Item(lambda: random_label(a), lambda: self.call(a.pvp_random)),
            # 2:2 랭크 (시즌 7). 하루 판수는 1:1 과 따로 세는데 동기화에 실려 오지 않아 숫자 없이 둔다.
            # 시즌 7 전 · 옛 서버면 누를 때 그 까닭(404 글)이 알림으로 뜬다 (app._pvp).
            Item("2:2 랜덤 배틀", lambda: self.call(a.pvp2_random)),
            # 관장 도전은 지도에서 고르는 것이라 탭으로 바로 연다.
            Item("관장 도전", lambda: self.call(a.open_gym)),
        ]

        desk = with_garden(self, a, [
            Item("모두 거두기", lambda: self.call(a.recall_all)),
            Item("무작위로 내보내기", lambda: self.call(a.send_random)),
            SEP,
            Item("이름표 보이기", lambda: self.call(a.toggle_names),
                 checked=lambda: bool(s.get("showNames"))),
            # 걸어다니는 것만 보고 싶은 사람이 있다. 야생을 끄는
            # 자리가 메뉴에도 있어야 한다 - 설정 창까지 들어가야
            # 하면 있는 줄도 모른다.
            Item("풀숲 띄우기", lambda: self.call(a.toggle_grass),
                 checked=lambda: bool(s.get("showGrass", True))),
        ] + pond_items(self, a)) + [
            SEP,
            Item("포켓몬 크기", submenu=size_items),
            Item("활동 범위", submenu=area_items),
            # 포켓몬 알림 타이머 (이 PC 에만)
            Item("알림 맞추기...", lambda: self.call(a.open_alarms)),
        ]

        settings_items = [
            Item("설정 열기...", lambda: self.call(a.open_settings)),
            # 켜 두고 잊어버리는 프로그램이라, 켤 때마다 손으로 켜야
            # 하면 그냥 안 켜게 된다. 설정 창까지 안 들어가도 손이 닿게
            # 메뉴(설정 묶음)에 둔다.
            # 켜져 있다고 표시되는데 실제로는 안 켜지는 상황(작업
            # 관리자에서 껐을 때)은 이름에 그대로 적는다.
            # 표시는 **레지스트리**를 보고 정한다. 설정 파일을 보면,
            # 등록이 실패했을 때 여기는 켜짐인데 설정 창은 꺼짐인
            # 정반대 화면이 나온다. 진실은 한 곳이어야 한다.
            Item(lambda: ("컴퓨터 켤 때 같이 시작  (%s)" % autostart.blocked_where()
                          if autostart.state()[0] == "blocked"
                          else "컴퓨터 켤 때 같이 시작"),
                 lambda: self.call(a.toggle_autostart),
                 checked=lambda: autostart.state()[0] in ("on", "blocked"),
                 enabled=autostart.supported()),
            # 예전의 '새로운 기능' 창은 게시판의 패치노트 칸으로 갔다 (1.9.0)
            Item("패치노트 보기", lambda: self.call(a.open_patchnotes)),
            SEP,
            # 볼과 소지금은 가방·상점 창에 이미 크게 떠 있다. 메뉴에
            # 또 두면 길기만 하다. 여기는 버전 하나로 줄인다.
            Item("버전 %s" % VERSION, enabled=False),
        ]

        return [
            # 이제 창이 하나다. 메뉴는 어느 탭으로 열지만 고른다.
            Item("열기...", lambda: self.call(a.open_box), default=True),
            # 긴급 숨기기 (1.10.3). 단축키를 안 쓰는 사람도 여기서 한 번에 치울 수 있다.
            Item(lambda: stealth_label(a), lambda: self.call(a.toggle_stealth)),
            # 포켓몬과 집중하기: 시작 창 / 집중 중이면 집중 창 (남은 시간 · 끝내기)
            Item(lambda: focus_label(a), lambda: self.call(a.open_focus)),
        ] + olympics_items(self, a) + arche_items(self, a) + rift_items(self, a) + cup_items(self, a) + [
            # '바로 가기' 하위 메뉴는 뺐다. 창이 하나로 합쳐진 뒤로는
            # '열기...' 로 들어가서 탭을 고르면 되는데, 메뉴에 같은 것이
            # 일곱 줄 더 있으면 길기만 하다.
            Item("배틀", submenu=battle_items),
            # '레이드' 는 1.10.0 에서 탭과 같이 뺐다 (ui_hub.TABS 를 보라).
            # '받은 대전 보기' 는 1.10.0 에서 뺐다 (app.watch_pending 도 같이).
            # 알림을 안 띄우기로 했으니, 놓치면 안 되는 것은 메뉴 맨 위 칸에 남는다
            # (하위 메뉴 안에 넣으면 펼쳐 보기 전엔 숫자가 안 보인다).
            # 친구 요청은 화면에 자국이 없다. 알림을 껐거나 놓쳤을 때
            # 여기 숫자가 유일한 단서다.
            Item(lambda: ("친구 요청 보기  (%d)" % a.friend_unseen
                          if getattr(a, "friend_unseen", 0)
                          else "친구 요청 보기"),
                 lambda: self.call(a.open_friends)),
            # 게시판 (1.8.0). 새 공지도 화면에 자국이 없어서 여기에 표시한다.
            # 1.9.0: 내 글·댓글에 달린 새 댓글 수와 새 패치노트도 여기에 남는다.
            Item(lambda: board_label(a), lambda: self.call(a.open_board)),
            SEP,
            Item("바탕화면", submenu=desk),
            Item("설정", submenu=settings_items),
            # 로그아웃·회원탈퇴는 여기 없다 (1.9.2). '종료' 바로 위에 있어서
            # 끄려다 잘못 누를까 겁난다는 말이 있었다. 마이페이지 맨 아래
            # '계정' 칸으로 갔다 (ui_mypage._account).
            SEP,
            Item("종료", lambda: self.call(a.quit)),
        ]


# ---------------------------------------------------------------- pystray 판
# 윈도우: 트레이 우클릭 메뉴를 쓴 뒤 바탕화면 클릭이 안 먹는다는 신고 (게시판 #1130, 윈도우 11).
# pystray(0.19.5) 의 윈도우 판은 우클릭 메뉴를 띄우려고 **안 보이는 0x0 창을 맨 앞(SetForegroundWindow)** 으로
# 올리는데, 그 창의 창 프로시저가 자기가 모르는 메시지에 전부 0 을 돌려준다(DefWindowProc 에 안 넘긴다). 그런데
# WM_NCACTIVATE(wParam=FALSE) 에 0 을 돌려주면 '비활성화를 거절한다' 는 뜻이다 - 다른 창을 눌러도 그 안 보이는 창이
# 앞자리를 안 내준다. 또 MS 문서는 TrackPopupMenu 뒤에 그 창으로 WM_NULL 을 보내라고 하는데 pystray 는 안 보낸다.
# 그래서 (1) 활성화 메시지는 DefWindowProc 에 넘기고 (2) 우클릭 메뉴가 끝나면 WM_NULL 을 보낸다.
# 확인은 윈도우 실기에서만 된다 - 여기서는 고친 꼴을 가짜 모듈로 검사한다 (client/test_tray_win.py).
WM_NULL = 0x0000
WM_ACTIVATE = 0x0006
WM_ACTIVATEAPP = 0x001C
WM_NCACTIVATE = 0x0086
PASS_TO_DEFAULT = (WM_NCACTIVATE, WM_ACTIVATE, WM_ACTIVATEAPP)


def fix_icon_class(base, w32):
    """pystray 윈도우 판 Icon(base) 을 위 두 가지로 고친 하위 클래스. w32 는 pystray._util.win32
    (DefWindowProc · PostMessage · WM_RBUTTONUP). 모양이 다르면(다른 판 · 다른 버전) base 그대로."""
    if not hasattr(base, "_on_notify") or not hasattr(w32, "DefWindowProc") or not hasattr(w32, "PostMessage"):
        return base

    class FixedIcon(base):
        def __init__(self, *a, **k):
            base.__init__(self, *a, **k)
            handlers = getattr(self, "_message_handlers", None)
            if isinstance(handlers, dict):
                for msg in PASS_TO_DEFAULT:
                    handlers.setdefault(msg, (lambda m: lambda w, l: self._default_proc(m, w, l))(msg))

        def _default_proc(self, msg, wparam, lparam):
            hwnd = getattr(self, "_hwnd", None)
            if not hwnd:
                return 0
            return w32.DefWindowProc(hwnd, msg, wparam, lparam)

        def _on_notify(self, wparam, lparam):
            try:
                return base._on_notify(self, wparam, lparam)
            finally:
                if lparam == getattr(w32, "WM_RBUTTONUP", 0x0205):
                    for hwnd in (getattr(self, "_hwnd", None), getattr(self, "_menu_hwnd", None)):
                        if hwnd:
                            try:
                                w32.PostMessage(hwnd, WM_NULL, 0, 0)
                            except Exception:                   # noqa: BLE001
                                pass

    FixedIcon.__name__ = "FixedIcon"
    return FixedIcon


def _icon_class():
    import pystray
    if sys.platform != "win32":
        return pystray.Icon
    try:
        from pystray._util import win32 as w32
        return fix_icon_class(pystray.Icon, w32)
    except Exception:                                       # noqa: BLE001
        return pystray.Icon


class Tray(TrayBase):
    """윈도우(와 리눅스) 트레이. pystray 를 자기 스레드에서 돌린다."""

    def __init__(self, app):
        TrayBase.__init__(self, app)
        self.icon = None
        self._thread = None

    def _menu(self):
        import pystray
        from pystray import Menu, MenuItem

        def one(it):
            if it is SEP:
                return Menu.SEPARATOR
            text = it.text
            if callable(text):
                text = (lambda f: lambda _it: f())(text)
            checked = it.checked
            if checked is not None:
                checked = (lambda f: lambda _it: bool(val(f)))(checked)
            if it.submenu is not None:
                return MenuItem(text, Menu(*[one(x) for x in it.submenu]))
            action = None
            if it.action is not None:
                action = (lambda f: lambda _i, _it: f())(it.action)
            return MenuItem(text, action, checked=checked, radio=it.radio,
                            default=it.default, enabled=bool(val(it.enabled)))

        return Menu(*[one(x) for x in self.spec()])

    # ---- 수명 ----
    def start(self):
        self.icon = _icon_class()("poketdesktop", make_icon_image(),
                                  self._title(), self._menu())
        self._thread = threading.Thread(target=self.icon.run, daemon=True)
        self._thread.start()

    def refresh(self):
        if not self.icon:
            return
        try:
            self.icon.title = self._title()
            # 메뉴도 다시 만든다. 로그인 전에 띄운 줄인 메뉴가 그대로 남아
            # 있으면 로그인한 뒤에도 "연결하는 중" 만 보인다.
            self.icon.menu = self._menu()
            self.icon.update_menu()
        except Exception:                                   # noqa: BLE001
            pass

    def toast(self, title, message):
        """윈도우 알림. pystray 가 트레이 아이콘으로 띄워 준다.

        아이콘이 아직 안 떴거나(로그인 전) 이 백엔드가 알림을 못 하면
        (리눅스 일부) 조용히 넘어간다. HAS_NOTIFICATION 을 먼저 보는
        이유가 그것이다 - 없는데 부르면 NotImplementedError 가 난다.
        """
        icon = self.icon
        if icon is None or not getattr(icon, "HAS_NOTIFICATION", False):
            return False
        try:
            icon.notify(message, title)
            return True
        except Exception:                                   # noqa: BLE001
            return False

    def stop(self):
        if self.icon:
            try:
                self.icon.stop()
            except Exception:                               # noqa: BLE001
                pass
            self.icon = None
