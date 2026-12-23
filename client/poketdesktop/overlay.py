# -*- coding: utf-8 -*-
"""바탕화면 위를 돌아다니는 포켓몬.

포켓몬 한 마리가 창(Toplevel) 하나다. 테두리 없는 항상 위 창에
투명색을 지정해서 도트만 남긴다.

그림은 정식 도트(움직이는 GIF)라서 제자리 애니메이션이 이미 들어 있다.
걸을 때는 진행 방향에 맞춰 좌우만 뒤집는다.

활동 범위는 작업표시줄을 뺀 작업 영역의 오른쪽 아래 구석으로 제한한다.
"""
import random
import time
import tkinter as tk

from common import deco as DECO
from common import tint as T

from . import config
from . import pet_size
from . import platform_os as PLAT
from . import sprites
from . import walk_cache
from .sprites import DOWN, LEFT, RIGHT, UP
from . import ui_common as U


def work_area(fallback_w, fallback_h):
    """작업표시줄(맥은 메뉴 막대와 독)을 뺀 화면 영역."""
    return PLAT.work_area(fallback_w, fallback_h)


# 이만큼 안 건드리면 쉰다.
#
# **틱이 아니라 시간으로 센다.** 틱으로 세면 settings["fps"] 를 낮춘
# 사람은 그만큼 늦게 자게 된다 - 같은 30분이어야 한다.
#
# 30분은 "자리를 떴다" 가 확실해지는 시간이다. 짧게 잡으면 잠깐 딴 창을
# 보다 돌아왔는데 쉬고 있어서, 걸어다니라고 켜 둔 프로그램이 대부분
# 멈춰 있게 된다.
SLEEP_AFTER_MS = 1800000

# 쉴 때 하는 것. 셋 중 하나를 골라 그 자세로 있는다.
#
# 32종을 세어 보니 Sleep 은 전 종에 있고 Sit/Laying 은 절반쯤(17/32)이다.
# 그래서 없는 것은 빼고 있는 것 중에서만 고른다 - 늘 자기만 하지 않게.
REST_POSES = ("Sit", "Laying", "Sleep")

# 들어서 옮기기 (1.9.1, 설정 petDrag). 누른 채 이만큼(px) 움직여야 '들었다' 로
# 친다 - 그냥 누르거나 두 번 누를 때 손이 조금 떨려도 끌려가지 않는다.
DRAG_START = 5

# 직접 그린 영역이 이보다 작으면 포켓몬이 들어갈 자리가 없다 (ui_area.MIN_* 와 짝).
MIN_AREA_W, MIN_AREA_H = 120, 100

# 직접 그린 영역을 다시 재는 주기(ms). 화면 구성이 바뀌면 이 안에 따라온다.
AREA_CACHE_MS = 2000


def drawn_area(rect, screen):
    """설정에 든 '직접 그린 영역' 을 쓸 수 있는 꼴로. 없거나 이상하면 None.

    모니터를 뺐다 꽂으면 그린 자리가 화면 밖일 수 있다. 화면 안으로 옮기고,
    그래도 너무 작으면 없는 것으로 친다 (설정 그대로 두고 기본 영역을 쓴다).
    """
    try:
        x1, y1, x2, y2 = (int(v) for v in rect)
    except (TypeError, ValueError):
        return None
    sx1, sy1, sx2, sy2 = screen
    x1, x2 = min(x1, x2), max(x1, x2)
    y1, y2 = min(y1, y2), max(y1, y2)
    x1, y1 = max(sx1, x1), max(sy1, y1)
    x2, y2 = min(sx2, x2), min(sy2, y2)
    if x2 - x1 < MIN_AREA_W or y2 - y1 < MIN_AREA_H:
        return None
    return x1, y1, x2, y2


def screen_choices(screens, works):
    """모니터가 둘 이상일 때 '어느 화면에 둘까' 로 고를 것들. [(이름, 그 화면의 영역)].

    영역은 작업표시줄·독을 뺀 자리다. 한 대뿐이면 고를 것이 없다 (빈 목록).
    둘이면 놓인 자리대로 '왼쪽 화면 / 오른쪽 화면' (위아래로 쌓았으면 '위 / 아래'),
    셋 이상이면 왼쪽부터 '화면 1, 2, 3'. (1.9.1 - 제보: 듀얼 모니터에서 왼쪽·오른쪽
    화면을 고를 수 있으면 좋겠다)
    """
    pairs = [(s, w) for s, w in zip(screens or [], works or [])
             if s and w and w[2] - w[0] >= MIN_AREA_W and w[3] - w[1] >= MIN_AREA_H]
    if len(pairs) < 2:
        return []
    pairs.sort(key=lambda p: (p[0][0], p[0][1]))
    if len(pairs) == 2:
        (a, _wa), (b, _wb) = pairs
        # 가로로 더 많이 떨어져 있으면 좌우, 아니면 위아래
        side = abs(b[0] - a[0]) >= abs(b[1] - a[1])
        if side:
            names = ["왼쪽 화면", "오른쪽 화면"]
        else:
            pairs.sort(key=lambda p: (p[0][1], p[0][0]))
            names = ["위 화면", "아래 화면"]
    else:
        names = ["화면 %d" % (i + 1) for i in range(len(pairs))]
    return [(n, tuple(int(v) for v in w)) for n, (_s, w) in zip(names, pairs)]


# '항상 위' 를 다시 거는 주기(ms).
#
# **한 번만 걸면 시간이 지나 가려진다.** 나중에 뜬 다른 '항상 위' 창이
# 우리 위에 얹히기 때문이다(윈도우는 늦게 활성화된 쪽이 위, 맥도 같은 층이면
# 나중 것이 위). 사용자 제보: "가끔 시간이 지나면 다른 창에 가려진다".
#
# 3초면 가려져도 곧 돌아오고, 창 몇 개를 다시 올리는 것뿐이라 거의 공짜다.
# 자리·크기·포커스는 건드리지 않는다 (platform_*.keep_on_top).
TOP_EVERY_MS = 3000

# 이름표와 도트 창 사이 간격(px). **0 이면 안 된다** - 반투명 창과
# 투명색 창이 맞닿으면 그 줄이 검게 합성된다 (Pet.measure_nameplate).
NAME_GAP = 2


MEGA_FROM = 10000        # 이 번호부터는 메가 폼의 도트다 (도감 megas)


def look_num(mon):
    """이 포켓몬을 **어떤 모습으로 그릴지**의 도감 번호.

    보통은 자기 번호다. 메가진화한 모습으로 걸어다니게 해 두었으면(1.8.0)
    app 이 lookNum 에 메가 폼의 번호를 넣어 준다. **num 은 건드리지 않는다** -
    투기장 명단 맞추기처럼 '무슨 종인가' 를 num 으로 보는 곳이 많다.
    폼(1.13: 스카이폼 쉐이미, 가면을 쓴 오거폰 …)은 서버가 formNum 에 그 폼의 번호를 실어 준다.
    """
    mon = mon or {}
    return mon.get("lookNum") or mon.get("formNum") or mon.get("num")


def walk_entry(walks, mon, num=None):
    """그 포켓몬(num 의 모습)의 걷기 시트 (시트경로, meta). 이로치는 이로치 시트부터, 없으면 보통 색."""
    num = num or look_num(mon)
    return walks.get(walk_cache.key(num, T.skin(mon))) or walks.get(num) or (None, None)


def build_walk(settings, sheet, meta, mon):
    """바탕화면의 걷는 도트. **작업 스레드에서 미리 불러 둘 수 있다** (장식 얹기는 0.05~0.1초 -
    app 이 동기화 때 같은 인자로 먼저 만들어 두면 Overlay.anim_of 는 sprites 캐시에서 바로 꺼낸다)."""
    # 크기는 도감의 키를 반영한다 - 몸 한 장의 높이 x 키 배율 (2.6.4, 게시판 #1144, pet_size)
    return pet_size.walk(settings, sheet, meta, mon, deco=DECO.parts(mon.get("deco"))[0])


class Pet(object):
    """포켓몬 한 마리."""

    def __init__(self, overlay, mon, anim):
        self.ov = overlay
        self.mon = mon
        self.id = mon.get("id")
        # 지금 입고 있는 도트의 번호. 다른 동작(Idle·Hop...)도 이 번호로 찾는다.
        self.look = look_num(mon)
        # 지금 입고 있는 색 (common/tint 의 skin). 이로치가 색을 바꾸면 sync 가
        # 이 값과 견주어 도트를 갈아 입힌다.
        self.skin = T.skin(mon)
        # 배틀 중에 잠깐 메가 폼이 된 동안에는 sync 가 모습을 되돌리지 않는다.
        self.look_hold = False
        # 빛나는 돌 표식 (bond_stone, 시즌 3). place() 가 옮기므로 먼저 둔다.
        self.stone_badge = None
        # 꾸미기 (버전 2). 장식은 도트에 얹혀 있고(anim_of - 다른 동작도 같은 것을 얹는다),
        # 효과는 따로 창 하나(deco_fx.Trail).
        self.deco_acc = tuple(getattr(anim, "deco", ()) or ())
        self.deco_fx = DECO.parts(mon.get("deco"))[1]
        self.trail = None
        self._first_anim = anim
        self.fw, self.fh = anim.w, anim.h
        key = anim.key                    # 투명색은 그림마다 다르다
        hexkey = "#%02x%02x%02x" % key

        # 걷는 도트면 방향이 4개, 배틀 도트면 좌우 2개다.
        self.walking_sprite = isinstance(anim, sprites.WalkAnimation)

        # **자리를 먼저 정한다.** 창을 만들면 그 순간 화면에 올라가는데
        # (맥은 '항상 위' 를 걸려고 update_idletasks 를 부른다), 자리를
        # 나중에 정하면 엉뚱한 곳에 한 번 떴다가 옮겨가는 것이 보인다.
        x1, y1, x2, y2 = overlay.area()
        m = overlay.settings["areaMargin"]
        self.x = random.randint(x1 + m, max(x1 + m, x2 - self.fw - m))
        self.y = random.randint(y1 + m, max(y1 + m, y2 - self.fh - m))

        self.win = tk.Toplevel(overlay.root)
        self.win.overrideredirect(True)
        self.win.geometry("+%d+%d" % (int(self.x), int(self.y)))
        # 창을 뚫는 방법은 OS 마다 다르다. 윈도우는 투명색을 지정하고,
        # 맥은 창 배경 자체를 투명하게 한다 - platform_os 가 고른다.
        bg = PLAT.transparent_window(self.win, hexkey)
        # 설정의 투명도 (1.9.0). 그대로(100%)면 손대지 않는다 - 예전과 똑같은 창이다.
        alpha = config.pet_alpha(getattr(overlay, "settings", None))
        if alpha < 1.0:
            try:
                self.win.attributes("-alpha", alpha)
            except Exception:                               # noqa: BLE001
                pass
        self.view = PLAT.SpriteView(self.win, bg, self.fw, self.fh)
        self.label = self.view.widget      # 마우스는 이 위젯이 받는다
        # 동작마다 그림을 미리 다 만들지 않는다. 피카츄의 Attack 은
        # 127x106 이 8방향 x 10프레임이라, 한 마리당 그것만 800장이다.
        # 여섯 마리를 띄우는 프로그램에서 그러면 메모리가 감당이 안 된다.
        # **쓰는 순간에 그 방향치만** 만들고 여기에 담아 둔다.
        self.anims = {"Walk": anim}          # 이름 -> WalkAnimation
        self.miss = set()                    # 이 종에 없다고 확인된 동작
        self.photo_cache = {}                # (이름, 방향) -> PhotoImage 목록
        self.anim_name = "Walk"
        self.base_scale = getattr(anim, "scale", None)
        self.ax = getattr(anim, "ax", self.fw / 2.0)
        self.ay = getattr(anim, "ay", self.fh / 2.0)
        self.reserve_box()
        self.once = None                     # 한 번만 돌리는 중인 동작
        self.once_then = None
        self.photos = self._photos(anim, key)
        # 항상 위 - 설정 petBehind 면 다른 창 뒤로 (2.5.0). 검사용 가짜 overlay 에는 없을 수 있다
        (getattr(overlay, "lift_pet", None) or PLAT.raise_above)(self.win)

        self.facing = random.choice(list(self.photos.keys()))
        self.frame = random.randrange(anim.count())
        self.elapsed = 0
        self.state = "idle"
        self.timer = random.randint(20, 80)
        self.vx = self.vy = 0.0
        self.walked = 0.0            # 걸은 거리. 걸음 위상을 여기에 묶는다
        self.battling = False        # 배틀 중에는 스스로 돌아다니지 않는다
        self.calm_ms = 0             # 안 건드린 시간(ms). 쌓이면 잠든다
        self.sleeping = False        # 자는 중. 자면 돌아다니지 않는다
        self.rest_pose = None        # 서 있을 때 취할 자세 (앉기/눕기)
        # 포켓몬과 집중하기: 집중하는 동안 움직임을 맡는 것 (focus_act.Activity). None 이면 스스로 돌아다닌다
        self.drive = None

        # 들어서 옮기는 중인가, 어디를 잡았나 (grab 을 보라)
        self.dragging = False
        self._grab = None

        self.label.bind("<Enter>", self.on_enter)
        self.label.bind("<Leave>", self.on_leave)
        # **끌어서 옮기기는 설정(petDrag)을 켠 사람만 된다 (1.9.1).**
        # 예전에는 늘 됐다가 뺐다 - 쓰다듬으려다 실수로 끌려가서 오히려
        # 불편했다. 그래도 원하는 자리에 두고 싶다는 사람이 있어서, 기본은
        # 꺼 두고 켠 사람만 쓰게 한다. 꺼져 있으면 예전처럼 누르고 떼는
        # 것뿐이다 (야생 포켓몬을 왼쪽 클릭해 배틀을 걸 때 이게 필요하다).
        self.label.bind("<Button-1>", self.on_press)
        self.label.bind("<B1-Motion>", self.on_motion)
        self.label.bind("<ButtonRelease-1>", self.on_release)
        PLAT.bind_right(self.label, self.on_menu)
        self.label.bind("<Double-Button-1>", self.on_double)

        self.name_win = None
        self.name_label = None
        self.tip_win = None
        self.tip_job = None
        # 설정만 보지 않고 Overlay 에 묻는다. 배틀 중에 새로 생긴 도트(sync
        # 로 올라온 것, 투기장 상대편)는 이름표 없이 태어나야 한다 - 풀릴 때
        # Overlay.release_names 가 만들어 준다.
        if overlay.names_visible():
            self.make_nameplate()

        self.redraw()
        self.place()
        self.set_trail(self.deco_fx)

    # ---------------- 이름표 ----------------
    def nameplate_text(self):
        info = self.mon.get("info", {})
        text = "%s Lv.%s" % (info.get("name", "?"), info.get("level", "?"))
        if self.mon.get("shiny"):
            text = "★ " + text
        return text

    def nameplate_color(self):
        return U.TIP_SHINY if self.mon.get("shiny") else U.TIP_FG

    def make_nameplate(self):
        w = tk.Toplevel(self.ov.root)
        w.overrideredirect(True)
        w.attributes("-alpha", 0.88)
        w.configure(bg=U.TIP_BG)
        self.name_label = tk.Label(w, text=self.nameplate_text(), bg=U.TIP_BG,
                                   fg=self.nameplate_color(), font=U.FONT_TIP)
        self.name_label.pack(padx=5, pady=1)
        # 맥에서는 창이 화면에 올라간 뒤에 걸어야 '항상 위' 가 먹는다.
        # 그냥 두면 이름표만 다른 창 뒤로 숨는다. 설정 petBehind 면 도트와 같이 뒤로 (2.5.0).
        (getattr(self.ov, "lift_pet", None) or PLAT.raise_above)(w)
        self.name_win = w
        self.measure_nameplate()
        self.place()

    def measure_nameplate(self):
        """이름표가 몇 픽셀인지 재 둔다. **겹치면 검게 보이기 때문이다.**

        예전에는 그냥 17픽셀 위에 뒀다. 그런데 이름표는 25픽셀쯤 되므로
        아래 8픽셀이 도트 창을 덮었다. 도트 창은 투명색으로 뚫은 창이고
        이름표는 반투명 창이라, 그 둘이 겹친 자리는 뚫린 것으로 합성되지
        않고 **검게** 나온다 - 도트 머리 위에 검은 띠가 깜빡였다.

        글꼴과 화면 배율에 따라 높이가 달라지므로 숫자를 박지 않고 잰다.
        야생 포켓몬 표식(wild_ui.place_badge)은 처음부터 이렇게 하고
        있었고, 그래서 거기서는 이 일이 안 났다.
        """
        h = w = 0
        try:
            self.name_win.update_idletasks()
            h = int(self.name_win.winfo_height())
            # 폭은 '바라는 폭' 으로 잰다 - 화면에 올라가기 전에도 글자 폭대로 나온다 (가운데 맞추기, place)
            w = int(self.name_win.winfo_reqwidth())
        except Exception:                                   # noqa: BLE001
            h = w = 0
        # 아직 화면에 안 올라갔으면 winfo_height 가 1 이다. 그때는 글꼴
        # 높이로 어림잡는다 - 다음 place() 에서 다시 잰다.
        self.name_h = h if h > 4 else 25
        self.name_w = w if w > 4 else 0

    def drop_nameplate(self):
        """이름표만 없앤다. 도트는 그대로 둔다 (이름표를 껐을 때)."""
        w, self.name_win, self.name_label = self.name_win, None, None
        if w:
            try:
                w.destroy()
            except Exception:                               # noqa: BLE001
                pass

    def set_mon(self, mon):
        """서버가 준 새 값으로 갈아 끼운다. **이름표도 같이 고친다.**

        레벨이 올라도 바탕화면 이름표의 숫자는 그대로였다. 이름표는 만들
        때 글자를 박아 넣고, sync 는 mon 만 바꿔 끼웠기 때문이다. 포켓몬
        관리 창은 열 때마다 새로 그려서 거기서만 올라 보였다. 별명을
        바꿨을 때도 같은 이유로 안 바뀌었다.
        """
        self.mon = mon
        self.refresh_nameplate()

    def refresh_nameplate(self):
        lbl = getattr(self, "name_label", None)
        if not self.name_win or lbl is None:
            return
        try:
            lbl.configure(text=self.nameplate_text(), fg=self.nameplate_color())
            # 글자가 바뀌면 높이도 바뀔 수 있다 (★ 가 붙거나 이름이 길어지거나).
            self.measure_nameplate()
            self.place()
        except Exception:                                   # noqa: BLE001
            pass

    # ---------------- 마우스를 올리면 이름 ----------------
    def tip_text(self):
        info = self.mon.get("info", {})
        name = info.get("name") or "?"
        species = info.get("species") or ""
        line = "%s   Lv.%s" % (name, info.get("level", "?"))
        if species and species != name:
            line += "   (%s)" % species
        types = " / ".join(info.get("types", []))
        if types:
            line += "\n" + types
        if self.mon.get("shiny"):
            line = "★ 색이 다른 개체\n" + line
        return line

    def on_enter(self, _e=None):
        self.cancel_tip()
        self.tip_job = self.ov.root.after(280, self.show_tip)

    def on_leave(self, _e=None):
        self.cancel_tip()
        self.hide_tip()

    def cancel_tip(self):
        if self.tip_job:
            try:
                self.ov.root.after_cancel(self.tip_job)
            except Exception:
                pass
            self.tip_job = None

    def show_tip(self):
        self.tip_job = None
        self.hide_tip()
        try:
            w = tk.Toplevel(self.ov.root)
            w.overrideredirect(True)
            w.configure(bg=U.TIP_BG)
            tk.Label(w, text=self.tip_text(), bg=U.TIP_BG,
                     fg=U.TIP_SHINY if self.mon.get("shiny") else U.TIP_FG,
                     font=U.FONT_TIP, justify="center",
                     padx=9, pady=4).pack()
            w.update_idletasks()
            x = int(self.x) + self.fw // 2 - w.winfo_width() // 2
            y = int(self.y) - w.winfo_height() - 5
            x1, y1, _x2, _y2 = self.ov.area()
            if y < y1:
                y = int(self.y) + self.fh + 5
            w.geometry("+%d+%d" % (x, y))
            PLAT.raise_above(w)
            self.tip_win = w
        except Exception:
            self.tip_win = None

    def hide_tip(self):
        if self.tip_win:
            try:
                self.tip_win.destroy()
            except Exception:
                pass
            self.tip_win = None

    # ---------------- 입력 ----------------
    def on_press(self, e):
        # 누르고 있는 동안만 잠깐 멈춘다. 끌기 전에는 위치를 건드리지 않는다.
        self.wake()
        self.state = "held"
        self.hide_tip()
        self.grab(e)

    def on_motion(self, e):
        self.drag_to(e.x_root, e.y_root)

    def on_release(self, e):
        dropped = self.end_drag()
        self.state = "idle"
        # 내려놓은 자리에서는 조금 더 서 있다가 걷는다 - 놓자마자 걸어가
        # 버리면 옮긴 보람이 없다.
        self.timer = (random.randint(70, 150) if dropped
                      else random.randint(20, 60))

    # ---------------- 들어서 옮기기 (1.9.1) ----------------
    def can_drag(self):
        """마우스로 들어서 옮길 수 있는가.

        설정(petDrag)을 켠 사람만, 그리고 스스로 돌아다니는 동안에만 된다.
        배틀·진화·메가진화 연출은 도트를 정해진 자리에 세워 두고 돌리므로
        (battling) 그 사이에 옮기면 연출이 허공에서 벌어진다.
        """
        return bool(self.ov.settings.get("petDrag")) and not self.battling

    def grab(self, e):
        """누른 자리를 적어 둔다. 끌기 시작하면 여기서부터 따라간다.

        **몸의 기준점에서 얼마나 떨어진 곳을 잡았는지**로 적는다. 창 왼쪽
        위로 적으면, 들고 있는 동안 동작이 바뀔 때(자다 깨면 Wake → Idle)
        칸 크기가 달라져서 도트가 손에서 미끄러진다 (play 를 보라).
        """
        self.dragging = False
        self._grab = None
        if e is None or not self.can_drag():
            return
        try:
            px, py = int(e.x_root), int(e.y_root)
        except (AttributeError, TypeError, ValueError):
            return
        self._grab = (px, py, px - (self.x + self.ax), py - (self.y + self.ay))

    def drag_to(self, px, py):
        """커서가 (px, py) 로 갔다. 들고 있으면 따라간다. 옮겼으면 True.

        활동 영역 밖으로는 못 나간다 - 밖에 내려놓아도 어차피 다음 걸음에
        영역 안으로 끌려 들어온다 (update). 가장자리에서 멈추는 쪽이 읽힌다.
        """
        g = self._grab
        if g is None or self.state != "held" or not self.can_drag():
            return False
        if not self.dragging:
            if abs(px - g[0]) < DRAG_START and abs(py - g[1]) < DRAG_START:
                return False
            self.dragging = True
            self.cancel_tip()
        self.x = px - g[2] - self.ax
        self.y = py - g[3] - self.ay
        self.clamp()
        self.place()
        return True

    def follow_pointer(self):
        """끄는 동안 커서를 직접 좇는다 (**맥에서만 하는 일이다**).

        맥의 Tk 은 앱이 활성이 아닐 때 '움직였다' 와 '뗐다' 를 빠뜨리는
        일이 있다 (app._unstick). 그래서 눌린 단추가 있다고 맥이 말하는
        동안에는 커서 자리를 물어서 따라간다. 윈도우는 단추 상태를 묻지
        않으므로(mouse_buttons_down 이 늘 0) 여기서 아무것도 안 하고,
        Tk 이 주는 <B1-Motion> 만 쓴다.
        """
        if getattr(self, "_grab", None) is None or self.state != "held":
            return
        if not PLAT.mouse_buttons_down():
            return
        try:
            px, py = self.ov.root.winfo_pointerxy()
        except Exception:                                   # noqa: BLE001
            return
        self.drag_to(px, py)

    def end_drag(self):
        """손을 뗐다. 들고 있었으면 True."""
        was = bool(getattr(self, "dragging", False))
        self.dragging = False
        self._grab = None
        return was

    def on_menu(self, e):
        self.wake()
        self.ov.on_pet_menu(self, e)

    def on_double(self, e):
        self.wake()
        self.ov.on_pet_open(self)

    # ---------------- 움직임 ----------------
    def clamp(self):
        x1, y1, x2, y2 = self.ov.area()
        m = self.ov.settings["areaMargin"]
        self.x = max(x1 + m, min(self.x, x2 - self.fw - m))
        self.y = max(y1 + m, min(self.y, y2 - self.fh - m))

    def place(self):
        self.win.geometry("+%d+%d" % (int(self.x), int(self.y)))
        if self.name_win:
            # **도트 창을 한 픽셀도 덮으면 안 된다** (measure_nameplate).
            if getattr(self, "name_h", 0) <= 4 or not getattr(self, "name_w", 0):
                self.measure_nameplate()
            # **몸 가운데에 맞춘다** (10/15 사용자 지적: 가운데가 안 맞았다). 예전에는 도트 창의 왼쪽
            # 끝에 붙여서, 창이 이름표보다 넓은 종(대부분)은 이름표가 왼쪽으로 쏠렸다. 가운데는 창의
            # 가운데가 아니라 몸의 기준점(ax)이다 - 동작마다 칸 크기가 달라도 몸은 그 자리에 있다.
            cx = self.x + getattr(self, "ax", self.fw / 2.0)
            self.name_win.geometry(
                "+%d+%d" % (int(round(cx - getattr(self, "name_w", 0) / 2.0)),
                            int(self.y) - self.name_h - NAME_GAP))
        if self.stone_badge is not None:
            self.stone_badge.place()
        if self.tip_win:
            self.hide_tip()

    # ---------------- 동작 갈아끼우기 ----------------
    def _photos(self, anim, key):
        """지금 보고 있는 방향치만 만든다. 나머지는 볼 때 만든다."""
        d = getattr(self, "facing", None)
        if d is None or d not in anim.frames:
            d = list(anim.frames.keys())[0]
        return {d: self.view.frames(anim.frames[d], key)}

    def frames_for(self, d):
        """이 동작 이 방향의 그림. 아직 안 만들었으면 지금 만든다."""
        got = self.photos.get(d)
        if got is not None:
            return got
        anim = self.anims.get(self.anim_name)
        if anim is None or d not in anim.frames:
            return None
        got = self.view.frames(anim.frames[d], anim.key)
        self.photos[d] = got
        return got

    def anim_for(self, name):
        """그 동작의 애니메이션. 아직 안 잘랐으면 지금 자른다. 없으면 None.

        **배율은 걷기에서 정한 것을 물려준다.** 동작마다 목표 높이에
        맞추면 공격할 때만 몸이 작아진다 - 칸 크기가 걷기 32x40,
        공격 80x80 처럼 크게 다르기 때문이다.
        """
        got = self.anims.get(name)
        if got is not None:
            return got
        if not self.walking_sprite:
            return None                   # 배틀 도트로 대신하는 종
        key = walk_cache.sheet_key(self.look, name, T.skin(self.mon))
        if key in self.miss:
            return None
        ent = self.ov.sheets.get(key)
        if ent is None:
            # **아직 안 받았을 뿐이다. 없다고 적어 두면 안 된다.**
            # 시트는 포켓몬이 나온 뒤에 뒷줄에서 받는다. 여기서 굳혀
            # 버리면 다 받고 나서도 영영 걷기만 한다 - 실제로 그랬다.
            return None
        sheet, meta = ent
        if not sheet or not meta:
            self.miss.add(key)            # 이 종에 이 동작이 없다
            return None
        try:
            anim = sprites.load_walk(sheet, meta,
                                     self.ov.settings["targetHeight"],
                                     scale=self.base_scale, name=name,
                                     deco=getattr(self, "deco_acc", ()))
        except Exception:                                  # noqa: BLE001
            self.miss.add(key)
            return None
        self.anims[name] = anim
        return anim

    def play(self, name, once=False, then=None):
        """동작을 바꾼다. 그 종에 없으면 아무 일도 안 하고 False.

        **기준점을 붙들고 바꾼다.** 동작마다 그림 크기가 달라서, 창
        왼쪽 위를 그대로 두면 몸이 순간이동한다. 칸 한가운데가 화면의
        같은 자리에 오도록 창을 옮긴다 (sprites.WalkAnimation 을 보라).
        """
        if name == self.anim_name and not once:
            return True
        anim = self.anim_for(name)
        if anim is None:
            return False
        cx = self.x + self.ax
        cy = self.y + self.ay
        self.anim_name = name
        self.photo_cache[name] = self.photo_cache.get(name) or {}
        self.photos = self.photo_cache[name]
        self.fw, self.fh = anim.w, anim.h
        self.ax, self.ay = anim.ax, anim.ay
        self.frame = 0
        self.elapsed = 0
        self.walked = 0.0
        self.once = name if once else None
        self.once_then = then if once else None
        self.x = cx - self.ax
        self.y = cy - self.ay
        try:
            self.view.resize(anim.w, anim.h)
        except Exception:                                  # noqa: BLE001
            pass
        self.redraw()
        self.place()
        return True

    def end_once(self):
        """한 번짜리 동작이 끝났다. 원래대로 돌아간다."""
        then, self.once, self.once_then = self.once_then, None, None
        self.play("Walk" if self.state == "walk" else self.rest_anim())
        if then:
            try:
                then()
            except Exception:                              # noqa: BLE001
                pass

    def rest_anim(self):
        """가만히 있을 때 무엇을 돌릴까.

        쉬는 중이면 그때 고른 자세(앉기/눕기/자기)를, 아니면 그냥 숨을
        쉰다. 걷다 잠깐 서는 것과 오래 쉬는 것은 다르다.
        """
        if self.sleeping and self.rest_pose:
            if self.anim_for(self.rest_pose) is not None:
                return self.rest_pose
        return "Idle" if self.anim_for("Idle") is not None else "Walk"

    def wake(self, show=True):
        """깨운다. **일어나서 다시 걷는다.** 안 쉬고 있었으면 시계만 되돌린다.

        show 가 참이면 깨는 모습을 한 번 보여준다. 배틀이 시작돼서 깨는
        경우처럼 바로 다음 연출이 있는 자리에서는 끄고 부른다 - 깨는
        동작이 그 연출을 밀어내면 무슨 일이 난 건지 안 읽힌다.

        깨는 모습(Wake)은 한 번짜리라, 끝나면 end_once() 가 state 를 보고
        걷기로 돌려놓는다. 그래서 여기서 state 를 먼저 walk 로 바꾼다.
        """
        self.calm_ms = 0
        if not self.sleeping:
            return
        self.sleeping = False
        self.rest_pose = None
        self.state = "walk"
        self.timer = random.randint(40, 160)
        self.pick_move()
        if show and self.play("Wake", once=True):
            return
        self.play("Walk")

    def row_for(self, facing):
        """이 방향 그림이 없으면 있는 것 중에서 고른다.

        배틀 도트로 대신하는 종(걷는 도트가 없는 57마리)은 좌우 두 벌뿐이라
        위/아래로 갈 때도 좌우 중 하나를 써야 한다.
        """
        got = self.frames_for(facing)
        if got:
            return got
        if facing == UP:
            return self.frames_for(LEFT) or self.frames_for(RIGHT)
        got = self.frames_for(RIGHT)
        if got:
            return got
        return list(self.photos.values())[0]

    @property
    def anim(self):
        """지금 돌고 있는 동작."""
        return self.anims.get(self.anim_name) or self._first_anim

    def reserve_box(self):
        """이 종이 쓸 수 있는 **가장 큰 칸**을 미리 잡아 둔다.

        투명색 창은 크기가 바뀌는 순간 통째로 검게 번쩍인다
        (platform_base.SpriteView.resize). 동작마다 칸이 다르므로
        (걷기 32x32, 아픔 48x56, 뛰기 32x80) 바꿀 때마다 그랬다.
        그래서 처음에 제일 큰 것으로 잡아 두고 다시는 안 바꾼다.

        칸의 진짜 크기는 시트의 **그려진 부분**을 재야 나오는데, 그러려면
        시트를 다 열어야 한다(sprites.load_walk). 여기서는 열지 않고
        meta 의 frameW/frameH 로 **위쪽 어림값**을 쓴다 - 그려진 부분은
        칸을 넘지 않으므로 늘 충분하고, 남는 자리는 투명색이라 안 보인다.
        """
        fn = getattr(self.view, "reserve", None)
        if fn is None:
            return
        # 맥판(platform_mac)의 reserve 는 일부러 아무것도 안 한다.
        # 거기서는 칸을 키우면 그만큼 마우스를 가로채기 때문이다.
        num = self.look
        shiny = T.skin(self.mon)
        scale = self.base_scale or 1.0
        bw, bh = self.fw, self.fh
        for name in ("Walk",) + tuple(walk_cache.ANIMS):
            ent = self.ov.sheets.get(walk_cache.sheet_key(num, name, shiny))
            if ent is None:
                # 아직 안 물어본 동작. 받아 둔 것이 있으면 meta 만 읽는다.
                ent = walk_cache.local(num, name, shiny)
                if shiny and not (ent and ent[0]):
                    ent = walk_cache.local(num, name)
            meta = ent[1] if ent else None
            if not meta or not meta.get("ok"):
                continue
            try:
                bw = max(bw, int(round(int(meta["frameW"]) * scale)))
                bh = max(bh, int(round(int(meta["frameH"]) * scale)))
            except (KeyError, TypeError, ValueError):
                continue
        fn(bw, bh)

    def redraw(self):
        row = self.row_for(self.facing)
        if not row:
            return
        self.view.show(row[self.frame % len(row)])

    def stride(self):
        """한 프레임 넘어가는 데 걸어야 하는 거리(px).

        키에 비례한다. 큰 포켓몬은 보폭도 크다.
        """
        return max(3.5, self.fh * 0.14)

    def advance(self, ms):
        """프레임을 넘긴다.

        걷는 도트는 **걸은 거리**에 맞춰 넘긴다. 시간으로 넘기면 느리게
        움직일 때도 발은 같은 속도로 굴러서 빙판 위를 걷는 것처럼 보인다.
        발이 땅을 짚는 속도와 실제로 나아가는 속도가 맞아야 걷는 것으로
        읽힌다.

        서 있을 때는 첫 프레임으로 돌아가 가만히 선다. 제자리에서 발만
        움직이면 오히려 어색하다.

        배틀 도트로 대신하는 종은 원래 제자리 애니메이션이라 시간으로 돌린다.
        """
        # 한 번짜리 동작(공격·맞음·기뻐하기)은 시간으로 돌리고, 끝나면
        # 원래대로 돌아간다.
        if self.once:
            self.elapsed += ms
            d = self.anim.durations[self.frame % len(self.anim.durations)]
            if self.elapsed >= d:
                self.elapsed = 0
                if self.frame + 1 >= self.anim.count():
                    return self.end_once()
                self.frame += 1
                self.redraw()
            return

        if self.walking_sprite and self.anim_name != "Walk":
            # 서 있을 때 돌리는 것(Idle/Sleep)은 제자리 애니메이션이라
            # 시간으로 돌린다. 걸은 거리로 넘기면 영영 안 움직인다.
            self.elapsed += ms
            d = self.anim.durations[self.frame % len(self.anim.durations)]
            if self.elapsed >= d:
                self.elapsed = 0
                self.frame = (self.frame + 1) % self.anim.count()
                self.redraw()
            return

        if self.walking_sprite:
            if self.state != "walk":
                if self.frame != 0:
                    self.frame = 0
                    self.walked = 0.0
                    self.redraw()
                return
            step = self.stride()
            if self.walked >= step:
                n = int(self.walked / step)
                self.walked -= n * step
                self.frame = (self.frame + n) % self.anim.count()
                self.redraw()
            return

        self.elapsed += ms
        d = self.anim.durations[self.frame % len(self.anim.durations)]
        if self.elapsed >= d:
            self.elapsed = 0
            self.frame = (self.frame + 1) % self.anim.count()
            self.redraw()

    def pick_move(self):
        """새 목적지 방향을 고른다. 대각선도 섞어서 자연스럽게."""
        import math
        ang = random.uniform(0, 2 * math.pi)
        self.vx = math.cos(ang)
        self.vy = math.sin(ang) * 0.65        # 세로로는 덜 움직이게
        want = (self.dir_for(self.vx, self.vy) if self.walking_sprite
                else (RIGHT if self.vx > 0 else LEFT))
        if want != self.facing:
            self.facing = want
            self.frame = 0
            self.elapsed = 0
        self.redraw()

    def dir_for(self, vx, vy):
        """방향을 고른다. 대각선 그림이 있으면 여덟 방향, 없으면 넷.

        SpriteCollab 시트에는 대각선이 진짜로 들어 있다(행 1/3/5/7).
        followers 로 메운 종은 4행뿐이라 대각선이 없다.
        """
        anim = self.anims.get("Walk") or self._first_anim
        eight = len(getattr(anim, "frames", {}) or {}) >= 8
        if eight and (getattr(anim, "name", "") or "") and self._has_diag():
            return sprites.dir_from(vx, vy)
        return sprites.dir_four(vx, vy)

    def _has_diag(self):
        """대각선 그림이 진짜 따로 있는가.

        4행짜리 출처는 load_walk 가 대각선을 좌우 행으로 때워 두므로
        방향 수만 봐서는 구분이 안 된다. 그림이 같은지 본다.
        """
        got = getattr(self, "_diag", None)
        if got is not None:
            return got
        anim = self.anims.get("Walk") or self._first_anim
        fr = getattr(anim, "frames", None) or {}
        try:
            got = (fr[sprites.DOWNRIGHT][0].tobytes()
                   != fr[sprites.RIGHT][0].tobytes())
        except Exception:                                  # noqa: BLE001
            got = False
        self._diag = got
        return got

    def face_towards(self, x):
        """저쪽을 바라보게 방향을 돌린다."""
        want = RIGHT if x > self.x else LEFT
        if want != self.facing:
            self.facing = want
            self.redraw()

    def turn_to(self, vx, vy):
        """움직이는 방향에 맞춰 몸을 돌린다."""
        want = (self.dir_for(vx, vy) if self.walking_sprite
                else (RIGHT if vx >= 0 else LEFT))
        if want != self.facing:
            self.facing = want
            self.frame = 0
            self.elapsed = 0
            self.redraw()

    def update(self, ms):
        drive = getattr(self, "drive", None)        # (Pet.update 를 빌려 쓰는 검사의 가짜 포켓몬에는 없다)
        if (drive is not None and self.state != "held" and not self.battling
                and not getattr(self, "evolving", False)):
            return drive.update(self, ms)            # 집중하는 중 (focus_act) - 들림 · 배틀 · 진화 연출 땐 아래로
        if self.state == "held":
            self.follow_pointer()    # 들고 있으면 커서를 따라간다 (맥)
        self.advance(ms)
        if self.once:
            return                   # 한 번짜리 동작 중에는 안 움직인다
        if self.state == "held" or self.battling:
            # 붙잡혀 있거나 배틀 중이면 자고 있을 때가 아니다. 깨는
            # 모습은 안 보여준다 - 곧 이어질 연출을 밀어낸다.
            self.wake(show=False)
            return

        # **안 건드린 시간을 잰다.** 걷고 있어도 쌓인다 - 이건 "이 사람이
        # 자리를 비웠나" 를 보는 것이지 "포켓몬이 서 있었나" 가 아니다.
        # 전에는 서 있은 틱을 셌는데, 서 있는 상태가 길어야 150틱이라
        # 900틱이 필요한 잠들기에 **영영 못 닿았다.** 111분을 돌려도
        # 최고 기록이 150틱이었다.
        self.calm_ms += ms
        if not self.sleeping and self.calm_ms > SLEEP_AFTER_MS:
            # 앉기·눕기·자기 중에서 **이 종에 있는 것만** 놓고 고른다.
            have = [n for n in REST_POSES if self.anim_for(n) is not None]
            if not have and self.anim_for("EventSleep") is not None:
                have = ["EventSleep"]
            if have:
                self.sleeping = True
                self.state = "idle"
                self.rest_pose = random.choice(have)

        if self.sleeping:
            # 쉬는 동안은 돌아다니지 않는다. 자면서 걸으면 자는 게 아니다.
            want = self.rest_anim()
            if want != self.anim_name:
                self.play(want)
            return

        s = self.ov.settings
        self.timer -= 1
        if self.timer <= 0:
            if self.state == "walk" and random.random() < 0.4:
                # 걷다 잠깐 서는 것. 이때는 숨만 쉰다 - 앉거나 눕는 것은
                # 오래 안 건드렸을 때만 한다.
                self.state = "idle"
                self.timer = random.randint(40, 150)
            else:
                self.state = "walk"
                self.pick_move()
                self.timer = random.randint(40, 160)
        if self.state != "walk":
            want = self.rest_anim()
            if want != self.anim_name:
                self.play(want)
            return
        if self.anim_name != "Walk":
            self.play("Walk")

        x1, y1, x2, y2 = self.ov.area()
        m = s["areaMargin"]
        speed = s["walkSpeed"]

        # **영역 밖에 나가 있으면 먼저 데려온다.**
        #
        # 활동 영역은 화면이 바뀌면 같이 바뀐다 - 노트북을 닫았다 열거나
        # 모니터를 뺐다 꽂으면 그렇다. 그때 도트가 새 영역 밖에 남는데,
        # 아래 튕기기만으로는 영영 못 돌아온다. vx 를 뒤집어도 여전히
        # 밖이라 다음 틱에 또 튕기고, 그게 끝없이 반복되면서 **제자리에서
        # 좌우로 고개만 흔든다.** 실제로 그랬다.
        if not (x1 + m <= self.x <= x2 - self.fw - m
                and y1 + m <= self.y <= y2 - self.fh - m):
            self.clamp()
            self.place()
            return

        nx = self.x + self.vx * speed
        ny = self.y + self.vy * speed
        bounced = False
        # **나가는 쪽으로 갈 때만** 튕긴다. 방향까지 보지 않으면, 가장자리에
        # 딱 붙었을 때 안으로 들어오려는 걸음까지 되돌려서 그 자리에 갇힌다.
        if ((nx < x1 + m and self.vx < 0)
                or (nx > x2 - self.fw - m and self.vx > 0)):
            self.vx = -self.vx
            bounced = True
        if ((ny < y1 + m and self.vy < 0)
                or (ny > y2 - self.fh - m and self.vy > 0)):
            self.vy = -self.vy
            bounced = True
        if bounced:
            self.turn_to(self.vx, self.vy)
            return
        moved = ((nx - self.x) ** 2 + (ny - self.y) ** 2) ** 0.5
        self.walked += moved
        self.x, self.y = nx, ny
        self.place()

    def drop_guessed(self, sheets):
        """머리 자리 없이(어림으로) 장식을 얹어 둔 다른 동작을, 자리가 생긴 시트를 받았으면 버린다 (다음에 다시 만든다).
        지금 하고 있는 동작은 그대로 둔다 - 다음에 바꿀 때 새로 만든다."""
        if not getattr(self, "deco_acc", ()):
            return
        for name, a in list(self.anims.items()):
            if name in ("Walk", self.anim_name) or getattr(a, "pts", True) or not getattr(a, "deco", ()):
                continue
            ent = sheets.get(walk_cache.sheet_key(self.look, name, T.skin(self.mon)))
            if ent and ent[1] and ent[1].get("pts"):
                self.anims.pop(name, None)
                self.photo_cache.pop(name, None)

    def set_trail(self, fx):
        """꾸미기 효과(발자국 · 별가루 ...)를 fx 로 맞춘다. 같으면 그대로, 없으면 창을 치운다."""
        fx = tuple(fx or ())
        self.deco_fx = fx
        t = self.trail
        if t is not None and t.keys == fx:
            return
        if t is not None:
            t.destroy()
            self.trail = None
        if not fx:
            return
        from . import deco_fx
        try:
            t = deco_fx.Trail(self, fx)
        except Exception as e:                              # noqa: BLE001
            config.log("꾸미기 효과를 못 띄웠습니다: %s" % e)
            return
        self.trail = t if t.ok else None

    def destroy(self):
        self.cancel_tip()
        if self.stone_badge is not None:
            self.stone_badge.destroy()
            self.stone_badge = None
        if self.trail is not None:
            self.trail.destroy()
            self.trail = None
        try:
            self.view.destroy()
        except Exception:                                   # noqa: BLE001
            pass
        for w in (self.tip_win, self.name_win, self.win):
            try:
                if w:
                    w.destroy()
            except Exception:
                pass


def top_order(ov, wins):
    """Overlay.keep_on_top 이 올릴 차례 (나중에 올린 것이 위). 만든 차례 그대로, 다만 둘은 ov 의 마지막 도트 · 이름표
    창 바로 뒤로 옮긴다:
      · 투기장에서 싸우는 선수 (창에 _poket_front - arena._front, 12/22 게시판 #1337). 상대 대기 포켓몬은 나중에 만든
        창이라 그냥 두면 늘 선봉을 덮는다
      · 그 위에 연출 레이어 (_poket_over - fx_layer, 게시판 #1002)
    도트가 없으면 맨 앞(= 맨 아래)."""
    layers = [w for w in wins if getattr(w, "_poket_over", False)]
    front = [w for w in wins if getattr(w, "_poket_front", False) and w not in layers]
    if not layers and not front:
        return list(wins)
    mine = set()
    for p in (list((getattr(ov, "pets", None) or {}).values()) + list(getattr(ov, "extra", None) or [])
              + list((getattr(ov, "eggs", None) or {}).values())):
        for w in (getattr(p, "win", None), getattr(p, "name_win", None)):
            if w is not None:
                mine.add(str(w))
    out, after = [], []
    last = max([i for i, w in enumerate(wins) if str(w) in mine] or [-1])
    for i, w in enumerate(wins):
        if w in layers or w in front:
            continue
        (out if i <= last else after).append(w)
    return out + front + layers + after


class Overlay(object):
    """화면에 나와 있는 포켓몬 전체를 관리한다."""

    def __init__(self, root, settings, on_pet_menu=None, on_pet_open=None):
        self.root = root
        self.settings = settings
        # 풀숲·몬스터볼처럼 직접 그리는 그림에만 쓰는 고정 투명색
        self.key = (255, 0, 255)
        self.pets = {}
        # 서버 목록에 없는, 화면에만 있는 도트들. 투기장에서 상대편 여섯
        # 마리를 여기 넣는다. sync() 는 여기를 건드리지 않으므로 서버가
        # 준 목록과 섞이지 않고, _tick 은 여기도 같이 움직여 준다.
        self.extra = []
        # 포켓몬 알 {알 id: EggPet} (eggs_ui). pets 와 따로 둔다 - 알은 서버의
        # 포켓몬 목록에 없어서 sync() 가 지운다. 걸어다니지도 싸우지도 않는다.
        self.eggs = {}
        # 포켓몬과 집중하기: 집중하는 동안 이 번호의 도트만 보인다 (set_only). None 이면 모두
        self.only = None
        # 알 · 풀숲이 피할 자리 - 부르면 (x1, y1, x2, y2) 나 None 을 주는 것 하나 또는 그 목록.
        # 낚시터(연못) · 텃밭(화단)이 건다 (app.start_ui). avoid_rects() 로 읽는다
        self.avoid = None
        # '포켓몬 투명도' 를 같이 따르는 바탕화면 창 - 부르면 창 하나나 None 을 주는 것들의 목록.
        # 낚시터(연못) · 텃밭(화단)이 건다 (app.start_ui, 게시판 #1168). apply_alpha 가 같이 칠한다
        self.alpha_also = []
        # 부화 연출을 이미 보여 준 알. 서버는 seen 을 받을 때까지 그 알을 계속
        # 실어 보내는데, 그때마다 알을 다시 세우면 태어난 뒤에도 알이 남는다.
        self.eggs_done = set()
        # 투기장이 화면을 쥐고 있는 동안 켠다. 켜져 있으면 sync() 가
        # 도트를 새로 배치하지 않는다 - 싸우는 중에 서버 목록이 와서
        # 자리를 흐트러뜨리면 안 된다.
        self.locked = False
        self.paths = {}
        self.walks = {}          # {번호: (시트경로, meta)} — 걷는 도트
        # 걷기 말고 다른 동작. {(번호, 이름): (시트경로, meta)}
        # 켤 때 다 받으면 첫 화면이 그만큼 늦어지므로, 포켓몬이 나온
        # 뒤에 뒷줄에서 하나씩 받아 채운다 (app._prefetch_anims).
        # (self.extra 는 야생 포켓몬 목록이라 이름을 겹치면 안 된다.)
        self.sheets = {}
        self._menu_cb = on_pet_menu
        self._open_cb = on_pet_open
        self._running = False
        self.hidden = False
        # 이름표를 잠깐 치워 달라고 한 곳이 몇 군데인가 (야생 배틀, 투기장).
        # **참/거짓이 아니라 숫자로 센다.** 하나로 두면 먼저 끝난 쪽이 아직
        # 싸우는 쪽의 이름표까지 도로 띄운다. 0 이 되어야 다시 띄운다.
        self._names_block = 0

    # ---------------- 영역 ----------------
    def area(self):
        s = self.settings
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        rect = self._drawn_area(s.get("areaRect"), sw, sh)
        if rect:
            return rect
        wl, wt, wr, wb = work_area(sw, sh)
        x2 = wr - s["areaMarginR"]
        y2 = wb - s["areaMarginB"]
        x1 = max(wl, x2 - s["areaW"])
        y1 = max(wt, y2 - s["areaH"])
        return x1, y1, x2, y2

    def _drawn_area(self, rect, sw, sh):
        """직접 그린 영역. **잠깐 기억해 둔다.**

        area() 는 걷는 동안 한 마리당 매 프레임 불린다(30fps x 여섯 마리).
        모니터 목록을 그때마다 물어보면(맥은 NSScreen 을 새로 훑는다) 그것만으로
        일이 된다. 화면 구성은 자주 안 바뀌므로 잠깐 기억해 뒀다 쓴다 - 모니터를
        빼도 %.0f초 안에 따라온다.
        """ % (AREA_CACHE_MS / 1000.0)
        if not rect:
            return None
        key = tuple(rect)
        now = time.time() * 1000.0
        got = getattr(self, "_area_memo", None)
        if got and got[0] == key and now - got[1] < AREA_CACHE_MS:
            return got[2]
        out = drawn_area(rect, PLAT.virtual_screen(sw, sh))
        self._area_memo = (key, now, out)
        return out

    # ---------------- 콜백 ----------------
    def on_pet_menu(self, pet, e):
        if self._menu_cb:
            self._menu_cb(pet, e)

    def on_pet_open(self, pet):
        if self._open_cb:
            self._open_cb(pet)

    # ---------------- 목록 맞추기 ----------------
    def sync(self, mons, paths, walks=None):
        """서버가 알려준 '바탕화면에 있어야 할 목록' 과 화면을 일치시킨다.

        paths 는 {(번호, 이로치): 파일경로} — 미리 받아둔 배틀 도트.
        walks 는 {번호: (시트경로, meta)} — 걷는 도트가 있는 종만.
        """
        self.paths.update(paths or {})
        if walks:
            self.walks.update(walks)
        if self.locked:
            # 투기장 중. 받아둔 도트 경로만 챙기고 배치는 건드리지 않는다.
            return []
        want = dict((m["id"], m) for m in mons)
        for pid in list(self.pets):
            if pid not in want:
                self.pets.pop(pid).destroy()
        added = []
        for pid, mon in want.items():
            if pid in self.pets:
                pet = self.pets[pid]
                pet.set_mon(mon)
                self._match_look(pet)
                continue
            pet = self.make(mon)
            if pet:
                self.pets[pid] = pet
                added.append(mon)
                if self.hidden or (self.only is not None and pid != self.only):
                    for w in (pet.win, pet.name_win):     # 집중 중이면 집중 포켓몬 말고는 숨은 채로 태어난다
                        try:
                            if w is not None:
                                w.withdraw()
                        except Exception:
                            pass
        return added

    def sync_eggs(self, eggs):
        """서버가 알려 준 알 목록과 바탕화면의 알을 맞춘다.

        부화 연출 중인 알은 건드리지 않는다 (목록에서 빠져도 연출이 끝날
        때까지는 둔다). 그림을 아직 못 받았으면 다음 동기화 때 세운다.
        """
        from . import eggs_ui
        # 박스에 넣어 둔 알은 바탕화면에 없다 (1.4.1). 부화한 알은 어디 있었든
        # 연출을 보여준다 - 태어난 포켓몬은 알이 있던 자리로 온다.
        want = dict((e["id"], e) for e in (eggs or []) if e.get("id") is not None
                    and (e.get("hatched") or e.get("onDesktop", True)))
        for eid in list(self.eggs):
            p = self.eggs[eid]
            if eid not in want and not getattr(p, "hatching", False):
                self.eggs.pop(eid).destroy()
        for eid, e in want.items():
            if eid in self.eggs:
                self.eggs[eid].set_egg(e)
                continue
            if eid in self.eggs_done:
                continue
            if e.get("hatched") and not e.get("pokemon"):
                continue
            anim = eggs_ui.egg_anim(self, e.get("kind"))
            if anim is None:
                continue
            try:
                pet = eggs_ui.EggPet(self, e, anim)
            except Exception as ex:                        # noqa: BLE001
                config.log("알을 못 세웠습니다: %s" % ex)
                continue
            self.dodge(pet)
            self.eggs[eid] = pet
            if self.hidden or self.only is not None:      # 집중하는 동안 알도 숨는다
                try:
                    pet.win.withdraw()
                except Exception:                          # noqa: BLE001
                    pass

    def avoid_rects(self):
        """피할 자리 목록 [(x1, y1, x2, y2), ...] - 지금 떠 있는 연못 · 화단. avoid 가 하나여도(옛 모양) 목록으로 준다."""
        av = getattr(self, "avoid", None)
        fns = av if isinstance(av, (list, tuple)) else ([av] if av is not None else [])
        out = []
        for fn in fns:
            try:
                r = fn() if callable(fn) else fn
            except Exception:                              # noqa: BLE001
                r = None
            if r:
                out.append(tuple(r))
        return out

    def dodge(self, p, tries=12):
        """알을 피할 자리(avoid - 연못 · 화단) 밖으로 옮긴다. 안 겹치면 그대로 둔다 (자리를 새로 고르지 않는다)."""
        rects = self.avoid_rects()
        if not rects:
            return

        def hit():
            return any(p.x < r[2] + 6 and r[0] - 6 < p.x + p.fw and p.y < r[3] + 6 and r[1] - 6 < p.y + p.fh
                       for r in rects)
        if not hit():
            return
        x1, y1, x2, y2 = self.area()
        m = self.settings["areaMargin"]
        for _ in range(tries):
            p.x = random.randint(x1 + m, max(x1 + m, x2 - p.fw - m))
            p.y = random.randint(y1 + m, max(y1 + m, y2 - p.fh - m))
            if not hit():
                break
        try:
            p.place()
        except Exception:                                   # noqa: BLE001
            pass

    def _match_look(self, pet):
        """메가 폼으로 걷기를 켜고 끈 것을 도트에 맞춘다 (1.8.0).

        **메가 폼이 얽힐 때만 손댄다.** 그냥 진화는 종전대로 진화 연출이 도트를
        갈아 끼운다 - 여기서 먼저 바꿔 버리면 연출이 '새 모습에서 새 모습으로'
        가 된다. 연출 중이거나 배틀에서 잠깐 변한 동안에도 건드리지 않는다.
        """
        if getattr(pet, "evolving", False) or getattr(pet, "look_hold", False):
            return
        # 꾸미기를 바꿨다 (버전 2). 장식은 도트에 얹혀 있어서 갈아 입히고, 효과는 창만 바꾼다.
        acc, fx = DECO.parts(pet.mon.get("deco"))
        if fx != getattr(pet, "deco_fx", ()):
            pet.set_trail(fx)
        # 걷는 도트에만 얹는다 (배틀 도트로 대신하는 종은 안 얹는다 - 견주면 매번 갈아 입힌다)
        if pet.walking_sprite and acc != getattr(pet, "deco_acc", ()):
            self.reskin(pet, pet.look)
            return
        # 머리 자리(pts)를 나중에 받았다 (walk_cache.needs_points) - 어림으로 얹은 장식을 제자리로
        if pet.walking_sprite and acc and not getattr(pet.anims.get("Walk") or pet._first_anim, "pts", True):
            _sheet, meta = walk_entry(self.walks, pet.mon, pet.look)
            if meta and meta.get("pts"):
                self.reskin(pet, pet.look)
                return
        # 이로치가 색을 바꿨다 (1.8.0) - 번호는 같고 색만 다르다.
        if T.skin(pet.mon) != getattr(pet, "skin", T.skin(pet.mon)):
            self.reskin(pet, pet.look)
            return
        want = look_num(pet.mon)
        if not want or want == pet.look:
            return
        if want < MEGA_FROM and (pet.look or 0) < MEGA_FROM:
            return
        self.reskin(pet)

    def reskin(self, pet, num=None, mon=None):
        """그 도트를 num 의 모습으로 갈아 입힌다 (연출 없이). 못 하면 False.

        num 을 안 주면 그 포켓몬이 지금 입어야 할 모습(look_num)으로 되돌린다.
        mon 을 주면 그 포켓몬의 색(이로치)으로 입힌다 - 일루전이 다른 포켓몬으로 둔갑할 때 (2.6.3, mega_fx.disguise).
        """
        num = num or look_num(pet.mon)
        anim = self.anim_of(mon or pet.mon, num)
        if anim is None:
            return False
        from . import evolve_fx
        try:
            evolve_fx.swap_sprite(pet, anim)
        except Exception as e:                             # noqa: BLE001
            config.log("도트를 갈아 입히지 못했습니다: %s" % e)
            return False
        pet.look = num
        pet.skin = T.skin(mon or pet.mon)
        # 새 모습의 다른 동작(Idle·Hop)이 더 큰 칸을 쓸 수 있다. 지금 한 번에
        # 잡아 둔다 - 윈도우에서는 칸이 커질 때마다 창이 검게 번쩍인다.
        try:
            pet.reserve_box()
        except Exception:                                  # noqa: BLE001
            pass
        return True

    def path_for(self, mon, num=None):
        num = num or look_num(mon)
        k = (num, T.skin(mon))
        return self.paths.get(k) or self.paths.get((num, False))

    def anim_of(self, mon, num=None):
        """그 포켓몬을 num(안 주면 look_num)의 모습으로 그릴 애니메이션. 없으면 None."""
        s = self.settings
        anim = None
        num = num or look_num(mon)

        # 걷는 도트가 있으면 그걸 먼저 쓴다. 4방향에 걷기 프레임이 있어서
        # 위로 가면 등이 보이고 걸을 때 발이 바뀐다.
        # 이로치는 이로치 시트부터. 아직 안 받았으면 보통 색으로라도 걷는다.
        sheet, meta = walk_entry(self.walks, mon, num)
        if sheet and meta:
            try:
                anim = build_walk(s, sheet, meta, mon)
            except Exception:                              # noqa: BLE001
                anim = None

        # 없는 종(1025 중 57마리)은 배틀 도트로 대신한다. 정면 고정이지만
        # 아무것도 안 뜨는 것보다는 낫다.
        if anim is None:
            path = self.path_for(mon, num)
            if not path:
                return None
            try:
                anim = pet_size.battle_walker(s, path, dict(mon or {}, lookNum=num))
            except Exception:                              # noqa: BLE001
                return None
        return anim

    def make(self, mon, cls=None):
        anim = self.anim_of(mon)
        if anim is None and (mon.get("lookNum") or mon.get("formNum")):
            # 메가 폼·폼의 도트를 못 구했다 - 원래 모습으로라도 세운다.
            # (다음 동기화가 lookNum·formNum 을 다시 실어 오면 그때 갈아 입힌다.)
            mon = dict(mon)
            mon.pop("lookNum", None)
            mon.pop("formNum", None)
            anim = self.anim_of(mon)
        if anim is None:
            return None
        return (cls or Pet)(self, mon, anim)

    # ---------------- 투명도 (1.9.0) ----------------
    def alpha(self):
        return config.pet_alpha(self.settings)

    def paint_alpha(self, win):
        try:
            win.attributes("-alpha", self.alpha())
        except Exception:                                   # noqa: BLE001
            pass

    def apply_alpha(self):
        """설정의 투명도를 지금 떠 있는 도트 전부에 입힌다.

        내 포켓몬, 싸우는 상대(야생·투기장), 알, 낚시터 · 텃밭(alpha_also)까지다. 이름표와 체력바,
        낚시터 · 텃밭의 말풍선은 글자를 읽어야 해서 그대로 둔다.
        """
        for p in list(self.pets.values()) + list(self.extra) + list(self.eggs.values()):
            self.paint_alpha(p.win)
            if getattr(p, "trail", None) is not None:
                p.trail.set_alpha(self.alpha())       # 클릭 통과를 다시 건다 (윈도우)
        for get in list(getattr(self, "alpha_also", None) or ()):     # __init__ 를 건너뛴 검사용 Overlay 에도
            try:
                w = get()
            except Exception:                               # noqa: BLE001
                w = None
            if w is not None:
                self.paint_alpha(w)

    def clear(self):
        """화면의 도트를 전부 없앤다.

        extra 도 같이 비운다. 로그아웃/세션만료 때 여기만 부르고 마는
        경로가 여럿이라, 투기장이 남긴 상대편 도트가 여기서 안 지워지면
        주인 없는 창이 바탕화면에 그대로 떠 있게 된다.
        """
        for p in self.pets.values():
            p.destroy()
        self.pets.clear()
        for p in self.extra:
            try:
                p.destroy()
            except Exception:                            # noqa: BLE001
                pass
        self.extra = []
        for p in list(self.eggs.values()):
            try:
                p.destroy()
            except Exception:                            # noqa: BLE001
                pass
        self.eggs = {}
        self.locked = False
        self.only = None                # 집중 모드의 '이것만' 도 같이 푼다 (로그아웃 - 독립 검토 #3)
        # 막아 둔 쪽(배틀)도 여기서 같이 끝난다. 로그아웃·종료는 clear()
        # 뒤에 배틀을 닫는데, 그때 푸는 것은 0 아래로 안 내려가서 괜찮다.
        self._names_block = 0

    def set_hidden(self, hidden):
        """배틀 중처럼 잠깐 치워야 할 때. 목록은 그대로 두고 창만 감춘다."""
        self.hidden = bool(hidden)
        for p in list(self.eggs.values()):
            try:
                p.hide_tip()
                if getattr(p, "hatching", False):
                    continue
                if not hidden and self.only is not None:
                    continue                # 집중 중에는 알이 숨은 채로
                p.win.withdraw() if hidden else PLAT.show_again(p.win)
            except Exception:                            # noqa: BLE001
                pass
        for p in list(self.pets.values()):
            if not hidden and self.only is not None and p.id != self.only:
                continue                    # 집중 중에는 집중 포켓몬만 되살린다
            for w in (p.win, p.name_win):
                if not w:
                    continue
                if w is p.name_win and not hidden:
                    continue            # 이름표는 아래 apply_names 가 맞춘다
                try:
                    w.withdraw() if hidden else PLAT.show_again(w)
                except Exception:
                    pass
            p.hide_tip()
            if hidden and getattr(p, "trail", None) is not None:
                p.trail.step(0)             # 숨김을 보고 바로 치운다
        self.place_badges()
        if not hidden:
            self.apply_names()

    def set_only(self, pid):
        """포켓몬과 집중하기: pid 의 도트만 남기고 나머지 도트 · 이름표 · 알을 감춘다. None 이면 되살린다.

        배틀처럼 바탕화면 전체를 감춰 둔 중(hidden)이면 값만 적는다 - set_hidden(False) 가 되살릴 때 이것을
        지킨다. 긴급 숨기기 중이면 PLAT.show_again 이 띄우지 않고 '되돌릴 것' 에만 적는다 (stealth).
        """
        self.only = pid
        if self.hidden:
            return
        for p in list(self.pets.values()):
            keep = pid is None or p.id == pid
            try:
                p.hide_tip()
                if keep:
                    PLAT.show_again(p.win)
                else:
                    p.win.withdraw()
                    if p.name_win is not None:
                        p.name_win.withdraw()
                    if getattr(p, "trail", None) is not None:
                        p.trail.step(0)
            except Exception:                               # noqa: BLE001
                pass
        for e in list(self.eggs.values()):
            if getattr(e, "hatching", False):
                continue
            try:
                e.hide_tip()
                e.win.withdraw() if pid is not None else PLAT.show_again(e.win)
            except Exception:                               # noqa: BLE001
                pass
        self.apply_names()

    # ---------------- 이름표 켜고 끄기 ----------------
    def names_visible(self):
        """지금 이름표를 화면에 띄워도 되는가.

        **이름표를 만들거나 다시 보이는 곳은 전부 이걸 묻는다.** 설정만
        보고 띄우면 배틀 중에 이름표가 튀어나온다. 체력바와 대미지 글자가
        정확히 이름표 줄(도트 머리 위)에 그려져서 글자끼리 포개진다 -
        전투에 들어가면 화면이 망가져 보이던 원인이다.
        """
        return (bool(self.settings.get("showNames"))
                and self._names_block <= 0 and not self.hidden)

    def block_names(self):
        """배틀이 시작됐다. 이름표를 전부 치운다 (없애지는 않는다).

        release_names() 와 짝이다. 막은 쪽이 끝날 때 반드시 한 번 푼다.
        """
        self._names_block += 1
        for p in list(self.pets.values()) + list(self.extra):
            try:
                p.hide_tip()
                if p.name_win:
                    p.name_win.withdraw()
            except Exception:                               # noqa: BLE001
                pass
        self.place_badges()                 # 빛나는 돌도 배틀 동안 숨는다

    def release_names(self):
        """배틀이 끝났다. 막은 곳이 더 없으면 이름표를 되살린다.

        **두 번 풀어도 0 아래로 안 내려간다.** 내려가면 다음 배틀이 막아도
        숫자가 0 을 못 넘어서 이름표가 그대로 남는다.
        """
        if self._names_block > 0:
            self._names_block -= 1
        if self._names_block <= 0:
            self.apply_names()

    def apply_names(self):
        """이름표 설정을 지금 화면에 맞춘다. **도트는 다시 만들지 않는다.**

        예전에는 refresh_visuals() 로 도트를 전부 지우고 다시 만들었다.
        배틀 중에 그러면 싸우고 있던 Pet 객체가 사라지고 locked 도 풀린다.
        여기서는 이름표 창만 만들거나 없앤다.

        배틀 중(막혀 있는 동안)이면 아무것도 안 한다. 설정은 이미 저장돼
        있으니 release_names() 가 풀면서 이리로 다시 온다.
        """
        if self._names_block > 0:
            return
        on = bool(self.settings.get("showNames"))
        for p in list(self.pets.values()) + list(self.extra):
            try:
                if not on:
                    p.drop_nameplate()
                elif not self.hidden:
                    self._show_name(p)
            except Exception:                               # noqa: BLE001
                pass
        self.place_badges()

    def place_badges(self):
        """빛나는 돌 표식을 지금 상태(숨김·배틀·이름표 유무)에 맞춘다.
        가만히 서 있는 도트는 place() 를 안 부르므로 여기서 한 번 옮긴다."""
        for p in list(self.pets.values()):
            b = getattr(p, "stone_badge", None)
            if b is not None:
                try:
                    b.place()
                except Exception:                           # noqa: BLE001
                    pass

    def _show_name(self, p):
        """이 도트의 이름표를 띄운다. 없으면(배틀 중에 태어났으면) 만든다.

        도트 창이 숨어 있으면 건드리지 않는다 - 허공에 이름표만 뜬다.
        진화 중인 도트도 건너뛴다. 연출이 끝날 때 evolve_fx 가 띄운다.
        **다시 보일 때는 PLAT.show_again 이다.** 맥에서 deiconify 만 부르면
        '항상 위' 와 클릭 통과가 풀린다.
        """
        if getattr(p, "evolving", False) or p.win.state() == "withdrawn":
            return
        if getattr(p, "drive", None) is not None:
            return          # 집중하는 중 - 이름표 자리에 시간표(focus_act.Tag)가 있다
        if p.name_win is None:
            p.make_nameplate()
            return
        if p.name_win.state() == "withdrawn":
            PLAT.show_again(p.name_win)
        p.place()

    def refresh_visuals(self):
        """설정(크기/이름표)이 바뀌면 전부 다시 만든다."""
        mons = [p.mon for p in self.pets.values()]
        # 배틀 중에 크기를 바꿨으면 이름표를 막아 둔 것은 그대로 둔다.
        # clear() 가 0 으로 되돌리면 다시 만든 도트에 이름표가 붙어 체력바와
        # 겹친다. 막은 쪽은 끝날 때 어차피 한 번 푼다.
        block = self._names_block
        eggs = [p.egg for p in self.eggs.values()]
        self.clear()
        self._names_block = block
        sprites.clear_cache()
        self.sync(mons, {})
        self.sync_eggs(eggs)

    # ---------------- 루프 ----------------
    def start(self):
        if self._running:
            return
        self._running = True
        self._tick()

    def stop(self):
        self._running = False

    # ---------------- 다른 창 뒤로 (2.5.0, 설정 petBehind, 게시판 #533) ----------------
    def behind(self):
        """걸어다니는 포켓몬 · 알 · 이름표를 다른 창 뒤로 둘까 (설정 petBehind, 기본은 끔 - 예전처럼 항상 위).

        켜면 다른 프로그램을 쓰는 동안 그 창을 가리지 않는다. 바탕화면이 보이는 자리에서는 그대로 보인다.
        풀숲 · 배틀 연출 · 설명 창은 그대로 항상 위다 (눌러서 쓰는 것들이다).
        """
        return bool((self.settings or {}).get("petBehind"))

    def lift_pet(self, w):
        """도트 · 이름표 창을 띄운 뒤. 보통은 항상 위, 설정이 켜져 있으면 지금 쓰는 창 뒤로.

        창에 표시(_poket_behind)를 달아 둔다 - 숨겼다 다시 보일 때(PLAT.show_again)와 3초마다 다시 올릴 때
        (keep_on_top) 그것을 보고 뒤로 둔다. 다시 보여 주는 자리가 스무 곳이 넘어서 하나씩 고치지 않는다.
        """
        if self.behind():
            w._poket_behind = True
            PLAT.send_back(w)
        else:
            w._poket_behind = False
            PLAT.raise_above(w)

    def pet_windows(self):
        """걸어다니는 것들의 창 (도트 · 이름표) - 포켓몬 · 화면에만 있는 것(야생 · 투기장) · 알."""
        for p in list(self.pets.values()) + list(self.extra) + list(self.eggs.values()):
            for w in (getattr(p, "win", None), getattr(p, "name_win", None)):
                if w is not None:
                    yield w

    def apply_behind(self):
        """설정을 바꿨다 - 지금 떠 있는 창에 바로 건다 (도트를 다시 만들지 않는다)."""
        for w in list(self.pet_windows()):
            try:
                if w.winfo_exists():
                    self.lift_pet(w)
            except Exception:                              # noqa: BLE001
                pass

    def keep_on_top(self):
        """'항상 위' 로 만들어 둔 창을 전부 다시 맨 위로.

        **어느 창인지 따로 적어 두지 않는다.** -topmost 가 걸린 창을 그대로
        찾는다 - 도트·이름표·설명·풀숲·배틀 연출이 전부 걸려 있고, 새로 생기는
        창도 여기에 저절로 들어온다. 창 몇 개뿐이라 3초에 한 번은 싸다.

        **올리는 차례가 곧 쌓이는 차례다** (나중에 올린 것이 위). 기본은 만든 차례인데, 연출 레이어
        (fx_layer - 체력바 · 기술 연출 · 떠오르는 글씨, 창에 _poket_over)는 **도트 창들 바로 위**로 옮겨 올린다.
        레이어보다 나중에 생긴 도트(투기장 상대 · 랭크 팀이라 새로 띄운 우리 편)가 3초마다 레이어 위로 올라와
        체력바와 '…의 약점보험이' 같은 글씨를 덮었다 (11/27 게시판 #1002 우가우가, 윈도우 - 맥은 레이어가 도트보다
        높은 층이라 안 드러났다). 메뉴 · 설명 창처럼 마지막 도트보다 나중에 뜬 것은 그대로 레이어 위다
        (1.0.20 - 볼 고르는 메뉴 위로 체력바가 올라오면 안 된다).
        """
        wins = []
        for w in self.root.winfo_children():
            if getattr(w, "_poket_hider", False):
                # 숨은 포켓몬 (숨바꼭질, hide.Hider) - '항상 위' 가 아니다. 윈도우 작업표시줄 뒤 자리는 작업표시줄 바로 뒤에
                # 넣어서 정말로 topmost 이지만 맨 위로 올리면 작업표시줄을 덮는다. 제 겹침 순서는 Hider 가 1초마다 다시 건다
                continue
            try:
                if not w.winfo_exists() or not w.winfo_ismapped():
                    continue
                if not int(w.attributes("-topmost")):
                    continue
            except Exception:                              # noqa: BLE001
                continue
            if getattr(w, "_poket_under", False):
                continue                # 꾸미기 효과 창 - 올리지 않고 아래에서 제 포켓몬 밑으로 넣는다
            if getattr(w, "_poket_behind", False):
                # 다른 창 뒤로 다니는 포켓몬 (설정 petBehind, 2.5.0). 진화 연출 같은 것이 항상 위를 다시 걸었다 -
                # 올리지 않고 도로 뒤로 보낸다
                PLAT.send_back(w)
                continue
            wins.append(w)
        for w in top_order(self, wins):
            PLAT.keep_on_top(w)
        for p in list(getattr(self, "pets", {}).values()) + list(getattr(self, "extra", [])):
            t = getattr(p, "trail", None)
            if t is not None:
                t.below_pet()

    def _tick(self):
        if not self._running:
            return
        ms = int(1000 / max(1, self.settings["fps"]))
        self._top_ms = getattr(self, "_top_ms", 0) + ms
        if self._top_ms >= TOP_EVERY_MS:
            self._top_ms = 0
            self.keep_on_top()
        cx = cy = None
        if PLAT.NEEDS_HIT_TRACKING:
            # 맥은 도트가 없는 자리도 창이 클릭을 먹는다. 커서가 어디
            # 있는지 봐서 빈 자리면 통과시켜 준다 (SpriteView.update_hit).
            try:
                cx, cy = self.root.winfo_pointerxy()
            except Exception:                               # noqa: BLE001
                cx = cy = None
        for p in list(self.pets.values()) + list(self.extra) + list(self.eggs.values()):
            try:
                p.update(ms)
                t = getattr(p, "trail", None)
                if t is not None:
                    t.step(ms)
                if cx is not None:
                    p.view.update_hit(cx - int(p.x), cy - int(p.y))
            except Exception as e:                       # noqa: BLE001
                # 예전에는 그냥 pass 였다. 그러면 매 틱마다 터져도 아무도
                # 모르고, 화면에서는 "포켓몬이 가만히 있다" 로만 보인다.
                # 한 마리당 한 번만 남긴다(초당 30번 로그를 쌓지 않게).
                if not getattr(p, "_logged_error", False):
                    p._logged_error = True
                    import traceback
                    config.log("포켓몬 %s 움직임 오류: %s\n%s"
                               % (p.id, e, traceback.format_exc()))
        self.root.after(ms, self._tick)
