# -*- coding: utf-8 -*-
"""관장 도전 — 배틀 창.

## 보여 주기만 한다

데미지·명중·AI·보상은 전부 서버가 정한다(server/app/gym_routes.py). 이 창은
서버가 보낸 이벤트를 **순서대로 재생**하고, 다 틀면 서버가 보낸 판 상태로
화면을 맞춘다. 재생 중에 계산한 체력은 연출용일 뿐이다 - 마지막에 서버
값으로 덮는다. 어긋날 틈을 안 만든다.

## 사람이 고르는 것

  · 기술 네 칸 (타입 색, 물리/특수/변화, 위력, PP)
  · 포켓몬 교체 (쓰러지면 교체만 고를 수 있다)
  · 기권

## 창을 닫으면

판은 서버에 남는다. 지도에서 그 지역을 다시 누르면 이어서 한다. 한 시간
손을 놓으면 서버가 접는다.
"""
import time
import tkinter as tk

from PIL import ImageTk

from common import illusion as IL
from common import tint as T
from common.korean import natural

from . import battle_keys as BK
from . import battle_fx as FX
from . import battle_trap as TR
from . import entry_scene as ES
from . import stage_text as STG
from . import effects, skins, sprite_cache, sprites
from . import sendout_fx as SO
from . import battle_zoom as Z
from . import platform_os as PLAT
from .ui_common import run_async
from .ui_gym import level_color, shade, trainer_art, trainer_frames, trainer_photo
from . import mon_size as MS
from . import ui_gimmick
from . import ui_spectate as SP
from . import ui_mega
from .ui_mega import MegaToggle

# **이 창은 가장자리를 끌어서 크기를 바꾼다** (battle_zoom.Resizable). 창 크기에서 배율이 나오고,
# U 는 ui_common 그대로인데 h · pt · FONT_* · 단추 높이가 그 배율을 탄다 - 그래서 아래 코드는
# 평소처럼 U.h(...) 로 적는다. 픽셀로 적어 둔 값(도트 높이처럼 글꼴 배율을 안 타는 것)에는 Z.px 를 건다.
U = Z.U

# 설계 크기. 글꼴이 커지는 맥에서는 U.h 로 창과 장면이 **같이** 커진다.
# 장면만 키우고 창을 그대로 두면 오른쪽 이름표가 창 밖으로 잘린다.
#
# 높이는 장면 + 말풍선 + 명령 칸이다. 예전 700(맥에서 840)은 맥북 화면에서
# 독에 가려 기술 칸 아랫줄이 잘렸다. 기술 칸의 여백을 줄여 전체를 줄였고,
# 그래도 독을 뺀 화면보다 크면 장면을 줄인다(글자 칸은 그대로).
#
# **가장 낮은 장면(MIN_SCENE_H)은 포켓몬이 이름표에 안 가려지는 높이다** (1.10.3). 창을 가장 작게
# 줄이면 장면이 이 비율이 된다. 220 이었을 때는 내 포켓몬의 머리가 상대 이름표 뒤로, 상대의 발이
# 내 이름표 뒤로 들어갔다: 상대의 발은 0.50 x 장면 + 8, 내 이름표의 꼭대기는 장면 - 116 →
# 장면이 248 은 돼야 한다 (내 도트와 상대 이름표는 239). 반올림에 한두 픽셀이 겹치지 않게 조금 더 둔다.
W = 860
SCENE_H = 296
MSG_H = 56
CMD_H = 212
MIN_SCENE_H = 256
STEP_MS = 650
# 포켓몬이 볼에서 나오고 들어가는 연출(sendout_fx, 1.10.4)을 기다려 주는 시간. 뒤의 것은 숨 고르기다.
SEND_MS = int(SO.SEND_S * 1000) + 240
RECALL_MS = int(SO.BACK_S * 1000) + 100
# 포켓몬 도트 높이(px). 글자가 아니므로 글꼴 배율을 타지 않는다.
MON_H = {"me": 132, "foe": 108}
# 도트 폭 상한 (받침 폭쯤, 장면 좌표라 U.h 를 탄다). 높이만 맞추면 옆으로 긴 도트가
# 받침 밖으로 넘친다 - 스토마(98x15)는 4배로 커져 392px, 갈모매(143x24)는 572px 였다.
MON_W = {"me": 360, "foe": 290}

CAT_KR = {"physical": "물리", "special": "특수", "status": "변화"}
CAT_COLOR = {"physical": "#ff8a5b", "special": "#6fa8ff", "status": "#b7bfd6"}


# 기술 연출 배율. battle_fx 는 바탕화면 포켓몬(키 48px)에 맞춘 크기로 그린다.
# 이 창의 도트는 키가 110~130px 라 그대로 두면 연출이 손톱만 했다.
FX_SCALE = 2.0


class _ScaledCanvas(object):
    """좌표·선 굵기·글자 크기를 FX_SCALE 배로 늘려 진짜 캔버스에 그린다.

    battle_fx 를 고치지 않고 크기만 바꾸려는 것이다 (야생 배틀·투기장이 같은
    코드를 쓴다). 연출에게는 좌표를 1/배율로 줄여 넘기고, 그리는 순간 다시
    곱한다 - 그래서 날아가는 길과 크기가 함께 커지고 자리는 제자리다.
    """

    def __init__(self, cv, k):
        self._cv = cv
        self.k = k

    def _pts(self, args):
        flat = []
        for a in args:
            if isinstance(a, (list, tuple)):
                for b in a:
                    flat.extend(b if isinstance(b, (list, tuple)) else [b])
            else:
                flat.append(a)
        return [v * self.k for v in flat]

    def _kw(self, kw):
        kw = dict(kw)
        if "width" in kw:
            kw["width"] = max(1, int(round(float(kw["width"]) * self.k)))
        f = kw.get("font")
        if isinstance(f, tuple) and len(f) >= 2 and isinstance(f[1], int):
            kw["font"] = (f[0], int(round(f[1] * self.k))) + tuple(f[2:])
        return kw

    def create_line(self, *a, **kw):
        return self._cv.create_line(*self._pts(a), **self._kw(kw))

    def create_oval(self, *a, **kw):
        return self._cv.create_oval(*self._pts(a), **self._kw(kw))

    def create_polygon(self, *a, **kw):
        return self._cv.create_polygon(*self._pts(a), **self._kw(kw))

    def create_arc(self, *a, **kw):
        return self._cv.create_arc(*self._pts(a), **self._kw(kw))

    def create_rectangle(self, *a, **kw):
        return self._cv.create_rectangle(*self._pts(a), **self._kw(kw))

    def create_text(self, *a, **kw):
        return self._cv.create_text(*self._pts(a), **self._kw(kw))

    def coords(self, item, *a):
        if not a:
            return [v / self.k for v in self._cv.coords(item)]
        return self._cv.coords(item, *self._pts(a))

    def move(self, item, dx, dy):
        return self._cv.move(item, dx * self.k, dy * self.k)

    def __getattr__(self, name):
        return getattr(self._cv, name)


class _FxStage(object):
    """battle_fx.Effect 가 바라는 무대: cv, root, lunge(who, done)."""

    def __init__(self, win, k):
        self.win = win
        self.k = k
        self.cv = _ScaledCanvas(win.cv, k)
        self.root = win.root
        self.hiding = getattr(win, "hiding", None)      # 숨는 기술 (battle_fx.Hiding, 2.0)
        # 연출을 도형 대신 그림 한 장으로 그린다 (빛 번짐 · 매끈한 가장자리). 느린 PC 에서는 스스로 도형으로 돌아간다
        from . import fx_raster
        self.fx_raster = fx_raster.wanted()

    def lunge(self, who, done):
        self.win.lunge(who, done)

    def fx_shift(self, key, dx, dy):
        self.win.fx_shift(key, dx * self.k, dy * self.k)

    def fx_box(self, key):
        bb = self.win.fx_box(key)
        return tuple(v / self.k for v in bb) if bb else None


def hp_color(frac):
    if frac > 0.5:
        return "#5fd97a"
    if frac > 0.2:
        return "#f4c542"
    return "#ff6b6b"


@skins.skinnable
class GymBattleWindow(Z.Resizable):
    ZOOM_KIND = "gym"
    ZOOM_W, ZOOM_SCENE, ZOOM_MSG, ZOOM_CMD, ZOOM_MIN_SCENE = W, SCENE_H, MSG_H, CMD_H, MIN_SCENE_H

    def __init__(self, app, data, on_close=None):
        self.app = app
        self.root = app.root
        self.on_close = on_close
        self.alive = True
        self.bid = data["id"]
        self.view = data["battle"]
        # 관전 N명 (길드전 공격 - 길드원이 구경한다). 관장·악당 판이면 None 이고 아무것도 안 적는다.
        self.watchers = data.get("watchers")
        self.queue = []
        self.busy = False
        self.exp = []
        self.reward = None
        self.photos = {}
        self.anims = {"me": None, "foe": None}
        self.anim_jobs = {"me": None, "foe": None}
        self.jobs = []
        self.shown = {"me": None, "foe": None}      # 지금 그려 둔 포켓몬 (연출용 상태)
        self.mode = "moves"
        self.after_flow_done = False

        self.fx = None
        self.effects = []            # 돌고 있는 연출 전부 (닫을 때 모두 멈춘다)
        self.hiding = FX.Hiding(self._sprite_show)     # 공중날기·구멍파기 ... 로 숨은 쪽 (2.0)
        self._moves_by_name = None
        self.sendout = SO.SendOut(self)   # 몬스터볼에서 나오고 들어가는 연출 (1.10.4 - 실시간 배틀과 같은 것)
        t = self.view["trainer"]
        # 처음 크기: 지난번에 끌어 놓은 크기(없으면 기본 크기). 배율도 여기서 잡힌다.
        # 독·작업표시줄을 뺀 자리 안에 놓는다 - 기본 크기가 안 들어가면 장면을 줄인다.
        ww, wh, gx, gy = self.zoom_open()
        self.win = tk.Toplevel(self.root)
        U.style_window(self.win, "관장 도전 — %s" % t.get("name", ""), ww, wh)
        self.win.geometry("%dx%d+%d+%d" % (ww, wh, gx, gy))
        U.apply_theme(self.win)
        self.win.configure(bg=U.BG, highlightthickness=2, highlightbackground=U.LINE2)
        self.win.protocol("WM_DELETE_WINDOW", self.request_close)
        BK.install(self, self.win)          # 기술 1~4 키 (12/21 게시판)
        app.gym_battle = self

        self._scene()
        self._message()
        self._commands()
        self._load_trainer()
        self.zoom_watch()                    # 이제부터 창을 끌어 크기를 바꾸면 따라간다

        events = data.get("events") or []
        self._entry = self._entry_scene = None
        if events:
            # 시작 연출: 아직 아무도 안 나와 있다. 등장 연출이 있는 관장(시즌 챔피언)은 그것부터 한 번 (2.0.3)
            self._entry_then(lambda: self.play(events, data))
        else:
            self.sync_view(self.view)
            # 쓰러진 채로 창을 닫았다가 다시 들어오면 교체부터 해야 한다. 기술 칸을
            # 보여 주면 누를 때마다 서버가 거절한다.
            if self.view.get("needSwitch"):
                self.open_switch(forced=True)
                self.say("승부를 이어서 합니다. 다음 포켓몬을 고르세요.")
            else:
                self.show_commands()
                self.say("승부를 이어서 합니다.")
        self.focus()

    # ---------------- 틀 ----------------
    def focus(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            PLAT.surface(self.win)
        except Exception:                                  # noqa: BLE001
            pass

    def _scene(self):
        s = U.h
        self.sw, self.sh = self.ww - 4, self.scene_h
        cv = getattr(self, "cv", None)
        if cv is None:
            cv = tk.Canvas(self.win, width=self.sw, height=self.sh, bg="#1b2334", highlightthickness=0)
            cv.pack(fill="x")
            self.cv = cv
        else:
            # 창 크기를 바꿨다 - **같은 캔버스를 비우고** 새 크기로 다시 그린다 (battle_zoom)
            cv.delete("all")
            cv.configure(width=self.sw, height=self.sh)
        sw, sh = self.sw, self.sh
        cv.create_rectangle(0, int(sh * 0.56), sw, sh, fill="#222b3f", outline="")
        cv.create_line(0, int(sh * 0.56), sw, int(sh * 0.56), fill="#2c3650")
        # 받침
        self.foe_pos = (int(sw * 0.70), int(sh * 0.50))
        self.me_pos = (int(sw * 0.28), int(sh * 0.93))
        fx, fy = self.foe_pos
        mx, my = self.me_pos
        cv.create_oval(fx - s(150), fy - s(24), fx + s(150), fy + s(24), fill="#2f3a55", outline="#39466a")
        cv.create_oval(mx - s(185), my - s(30), mx + s(185), my + s(30), fill="#2f3a55", outline="#39466a")
        self.trainer_item = cv.create_image(sw - s(70), fy + s(6), anchor="s")
        self.sprite = {"foe": cv.create_image(fx, fy + s(8), anchor="s"),
                       "me": cv.create_image(mx, my + s(10), anchor="s")}
        # 이름표 둘
        # 내 이름표는 바닥에 맞춘다 (장면이 줄어도 아래가 안 잘리게)
        self.box = {"foe": self._namebox(s(18), s(14), False),
                    "me": self._namebox(sw - s(338), sh - s(104) - s(12), True)}
        self.banner = []
        self._paint_watchers()
        self._ball_photos()

    def _namebox(self, x, y, mine):
        s = U.h
        cv = self.cv
        w, h = s(320), s(104 if mine else 86)
        items = {}
        items["bg"] = cv.create_rectangle(x, y, x + w, y + h, fill="#141a28", outline="#39415e", width=2)
        items["name"] = cv.create_text(x + s(14), y + s(18), anchor="w", fill="#f2f4fb",
                                       font=(U.FAMILY, U.pt(12), "bold"), text="")
        items["lv"] = cv.create_text(x + w - s(14), y + s(18), anchor="e", fill="#c9cfdf",
                                     font=(U.FAMILY, U.pt(10), "bold"), text="")
        items["status"] = cv.create_text(x + s(14), y + s(40), anchor="w", fill="#ffc043",
                                         font=(U.FAMILY, U.pt(8), "bold"), text="")
        items["ability"] = cv.create_text(x + w - s(14), y + s(40), anchor="e", fill="#8e97b3",
                                          font=(U.FAMILY, U.pt(8)), text="")
        bx0, by0 = x + s(14), y + s(52)
        bw = w - s(28)
        items["bar_bg"] = cv.create_rectangle(bx0, by0, bx0 + bw, by0 + s(10), fill="#2a3147", outline="")
        items["bar"] = cv.create_rectangle(bx0, by0, bx0 + bw, by0 + s(10), fill="#5fd97a", outline="")
        items["bar_geom"] = (bx0, by0, bw, s(10))
        # 체력 숫자. 상대 이름표는 낮아서 몬스터볼 줄 오른쪽 끝에 둔다.
        items["hp"] = cv.create_text(x + w - s(14), y + (s(76) if mine else h - s(14)), anchor="e",
                                     fill="#c9cfdf", font=(U.FAMILY, U.pt(9)), text="")
        items["balls"] = []
        for i in range(6):
            cx = x + s(22) + i * s(20)
            cy = y + h - s(14)
            items["balls"].append(cv.create_image(cx, cy, anchor="center"))
        return items

    def _ball_photos(self):
        """남은 포켓몬을 몬스터볼 그림으로. 쓰러진 것은 회색 볼."""
        from PIL import Image, ImageEnhance
        size = U.h(16)
        key = (255, 0, 255)
        ball = sprites.to_rgba(effects.ball_image(size, key), key)
        grey = ImageEnhance.Brightness(ball.convert("LA").convert("RGBA")).enhance(0.55)
        grey.putalpha(ball.split()[3])
        self.photos["ball"] = ImageTk.PhotoImage(ball)
        self.photos["ball_out"] = ImageTk.PhotoImage(grey)
        self.photos["ball_none"] = ImageTk.PhotoImage(Image.new("RGBA", (1, 1), (0, 0, 0, 0)))

    # ---- 관전 N명 (길드전 공격)
    def _paint_watchers(self):
        SP.draw_watchers(self.cv, self.sw, getattr(self, "watchers", None))

    def set_watchers(self, mid, n):
        """길드에 '관전 N명' 이 밀려왔다 - 이 판(w + 번호)의 것이면 고친다 (ui_spectate.Friendly.counted)."""
        if str(mid) != "w%d" % self.bid or getattr(self, "watchers", None) is None:
            return
        self.watchers = n
        self._paint_watchers()

    def _message(self):
        f = tk.Frame(self.win, bg="#0f141d", height=U.h(MSG_H), highlightthickness=0)
        f.pack(fill="x")
        f.pack_propagate(False)
        self.msg_frame = f
        tk.Frame(f, bg=U.ACCENT, width=4).pack(side="left", fill="y")
        self.msg = tk.Label(f, text="", bg="#0f141d", fg=U.FG, font=(U.FAMILY, U.pt(12)),
                            anchor="w", justify="left")
        self.msg.pack(side="left", fill="both", expand=True, padx=14)
        U.wrap_to_width(self.msg)
        self.mega = MegaToggle(f, before=self.msg, make=U.ghost_button)   # 시즌 3, 고를 때만 보인다
        # 테라스탈 (2.5.0) · Z기술 단추 (시즌 4). Z기술을 켜고 끄면 기술 칸을 다시 그린다 (이름·위력이 바뀐다)
        self.gim = ui_gimmick.GimmickBar(f, before=self.msg, make=U.ghost_button,
                                         on_change=self._gim_changed,
                                         prev=getattr(self, "gim", None))

    def _commands(self):
        self.cmd = tk.Frame(self.win, bg=U.BG)
        self.cmd.pack(fill="both", expand=True, padx=12, pady=(8, 10))
        # 오른쪽 칸을 **먼저** 담는다. pack 은 먼저 담은 것부터 자리를 주므로,
        # 왼쪽(교체 칸 셋)이 넓게 달라고 하면 오른쪽 칸이 95px 로 눌렸다.
        right = tk.Frame(self.cmd, bg=U.BG, width=U.h(200))
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        self.left = tk.Frame(self.cmd, bg=U.BG)
        self.left.pack(side="left", fill="both", expand=True)
        self.turn_lbl = tk.Label(right, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w")
        self.turn_lbl.pack(fill="x")
        # 창을 줄였으면 단추 둘을 옆으로 나란히 놓는다 - 아래의 기술 설명이 잘리지 않게 (Z.button_box)
        box, kw_a, kw_b, same = Z.button_box(self.zoom, right)
        self.switch_btn = U.ghost_button(box, "포켓몬 교체", self.open_switch, height=same or 40)
        self.switch_btn.pack(**(kw_a or {"fill": "x", "pady": (8, 0)}))
        self.forfeit_btn = U.PushButton(box, "기권", self.forfeit, fill=U.DANGER_BG, fg=U.DANGER,
                                        shadow="#1a1013", hover="#3a2028", height=same or 36,
                                        border=U.DANGER_LINE, font=U.FONT_S)
        self.forfeit_btn.pack(**(kw_b or {"fill": "x", "pady": (10, 0)}))
        if same:
            Z.share_row(self.switch_btn, self.forfeit_btn)
        self.hint = tk.Label(right, text="", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS,
                             anchor="nw", justify="left")
        self.hint.pack(fill="both", expand=True, pady=(Z.px(10) if same else 12, 0))
        U.wrap_to_width(self.hint)

    def say(self, text):
        self._said = text or ""              # (창 크기를 바꿔 다시 지을 때 되돌린다)
        try:
            self.msg.configure(text=natural(text or ""))
        except tk.TclError:
            pass

    def later(self, ms, fn):
        if not self.alive:
            return
        j = self.root.after(ms, lambda: self.alive and fn())
        self.jobs.append(j)
        if len(self.jobs) > 600:
            # 닫을 때 거두려고 적어 두는 목록이다. 연출이 16ms 마다 예약을 걸어서 긴 판에서는 수만 개가
            # 쌓였다. 오래된 것은 이미 불렸다 - 혹시 남은 것이 닫은 뒤에 불려도 alive 가 막는다.
            del self.jobs[:300]
        return j

    # ---------------- 그림 ----------------
    def _load_trainer(self):
        key = self.view["trainer"].get("battleSprite") or self.view["trainer"].get("sprite")

        k = Z.K

        def work():
            img = trainer_photo(self.app.api, key)
            if img is not None and k != 1.0:           # 도트라서 뭉개지 않고 늘린다
                from PIL import Image
                img = img.resize((max(1, int(round(img.width * k))), max(1, int(round(img.height * k)))),
                                 Image.NEAREST)
            return img

        def done(img, err):
            if not self.alive or err or img is None:
                return
            ph = ImageTk.PhotoImage(img)
            self.photos["trainer"] = ph
            self.cv.itemconfigure(self.trainer_item, image=ph)
        run_async(self.root, work, done)

    def set_mon(self, who, mon, entry=False):
        """그 쪽에 이 포켓몬을 세운다. 도트는 뒤에서 받아 온다.

        entry = 볼에서 나오는 중이다 (sendout.throw 를 먼저 불렀다) - 도트가 오면 볼에서 커져 나온 뒤에
        움직이기 시작한다. 아니면 도트가 오는 대로 바로 선다.
        """
        self.zoom_use()
        mon = IL.shown(mon)                             # 일루전으로 둔갑했으면 그 겉모습 (2.6.3)
        self.shown[who] = dict(mon) if mon else None
        self._paint_box(who)
        self._stop_anim(who)
        if not entry:
            self.sendout.cancel(who)
        self.cv.itemconfigure(self.sprite[who], image="")
        self.hiding.apply(who)                          # 숨어 있으면 다시 그려도 숨긴 채로 (2.0)
        if not mon or mon.get("fainted"):
            self.sendout.forget(who)
            return
        num, shiny = mon.get("num"), T.skin(mon)       # 이로치가 고른 색까지
        tera = mon.get("tera")                          # 테라스탈한 타입 (2.5.0) - 결정 모습으로 그린다
        # 이름표에 가려지지 않는 높이까지만 (글자 크기를 키워 장면이 낮아졌을 때 - Z.Resizable.dot_fit)
        size = self.dot_fit(who, Z.px(MON_H[who]), U.h(MON_W[who]))
        # 도감의 키에 맞춘다 (2.5.5, 게시판 #777) · 비행 · 부유는 바닥에서 띄운다 (2.5.8, #850)
        size, lift = MS.place(getattr(self.app, "dex", None), num, size)
        cap = MS.swing_cap(self, who, size, lift)

        # 내 포켓몬은 뒷모습으로 선다 (2.5.8, 게시판 #850) - 누르면 앞모습과 바뀐다 (MS.flip_me, 설정 battleBack)
        want_back = who == "me" and MS.back_view(self.app)
        MS.bind_flip(self)
        gens = self.__dict__.setdefault("_dot_gen", {})
        gen = gens[who] = gens.get(who, 0) + 1
        self.__dict__.setdefault("lifts", {})[who] = lift

        def work():
            # 뒷모습 도트가 없는 종(받지 못한 것 · 옛 서버)은 지금처럼 앞모습을 뒤집어 쓴다
            path = sprite_cache.ensure(self.app.api, num, shiny, True) if want_back else None
            back = bool(path)
            if not path:
                path = sprite_cache.ensure(self.app.api, num, shiny)
            if not path:
                return None
            # 몸 한 장의 높이를 키에 맞추고, 날갯짓으로 오르내리는 폭까지 합친 전체는 칸의 MS.SWING 배까지 (2.5.8, #850)
            anim = sprites.load_animation(path, size, 0.2, 4.0,
                                          max_size=(U.h(MON_W[who]), cap), body=MS.body_share(lift))
            # 쇼다운 앞모습 도트는 왼쪽을 본다 - 내 쪽은 뒤집어 상대를 보게 한다. 뒷모습 도트는 이미 오른쪽 위(상대)를
            # 보므로 그대로 쓴다. 투명색 풀기 · 테라스탈한 결정 모습(2.5.0) · 띄우기(2.5.8)는 여기(작업 스레드)에서 -
            # 화면 스레드에서 하면 연출 도중 잠깐 멈칫한다.
            frames = anim.frames[sprites.LEFT if (who == "me" and not back) else sprites.RIGHT]
            rgba = ui_gimmick.tera_look([sprites.to_rgba(f, anim.key) for f in frames], tera)
            return anim, MS.lifted(rgba, lift)

        def done(res, err):
            if not self.alive or err or res is None:
                return
            anim, rgba = res
            cur = self.shown.get(who) or {}
            if cur.get("num") != num or cur.get("tera") != tera or gens.get(who) != gen:
                return                                  # (그사이 다른 포켓몬 · 앞뒤를 바꿔 다시 불렀다)
            first = rgba[0]
            photos = [ImageTk.PhotoImage(im) for im in rgba]
            self.anims[who] = (photos, list(anim.durations) or [100])
            # 볼에서 나오는 중이면 다 커진 뒤에 움직이기 시작한다 (sendout 이 부른다)
            if not self.sendout.arrive(who, first, lambda: self._tick(who, 0)):
                self._tick(who, 0)

        run_async(self.root, work, done)

    def sendout_hand(self, who):
        """볼이 날아오는 곳 (sendout_fx). **상대의 볼은 관장의 손에서 나온다** - 관장이 장면 오른쪽에
        서 있다. 내 쪽은 정해 주지 않는다 (화면 왼쪽 아래 밖에서 날아온다)."""
        if who != "foe":
            return None
        s = U.h
        return (self.sw - s(92), self.foe_pos[1] - s(44))

    def _stop_anim(self, who):
        j = self.anim_jobs.get(who)
        if j:
            try:
                self.root.after_cancel(j)
            except Exception:                              # noqa: BLE001
                pass
        self.anim_jobs[who] = None
        self.anims[who] = None

    def _tick(self, who, i):
        a = self.anims.get(who)
        if not self.alive or not a:
            return
        photos, durs = a
        i %= len(photos)
        try:
            self.cv.itemconfigure(self.sprite[who], image=photos[i])
        except tk.TclError:
            return
        d = durs[i % len(durs)] if durs else 100
        self.anim_jobs[who] = self.root.after(max(40, int(d or 100)), lambda: self._tick(who, i + 1))

    def _paint_box(self, who, hp=None):
        items = self.box[who]
        mon = self.shown.get(who)
        cv = self.cv
        if not mon:
            STG.clear(cv, "stg_" + who)
            for k in ("name", "lv", "status", "ability"):
                cv.itemconfigure(items[k], text="")
            return
        gender = {"M": " ♂", "F": " ♀"}.get(mon.get("gender"), "")
        cv.itemconfigure(items["name"], text=(mon.get("name") or "") + gender)
        cv.itemconfigure(items["lv"], text="Lv.%d" % (mon.get("level") or 0))
        st = mon.get("statusKr") or ""
        stages = mon.get("stages") or {}
        bits = [st] if st else []
        if ui_gimmick.tera_tag(mon):
            bits.insert(0, ui_gimmick.tera_tag(mon))     # 테라스탈한 동안 (2.5.0)
        if TR.bound_tag(mon):
            bits.append(TR.bound_tag(mon))               # 조이기류에 붙잡혀 있다 (게시판 #664)
        # 능력 변화는 상태 글 뒤에 올라감 · 내려감 빛깔로 한 조각씩 (게시판 #1183)
        STG.after(cv, items["status"], "  ".join(bits), stages, STG.DARK, tag="stg_" + who)
        cv.itemconfigure(items["ability"], text=mon.get("abilityKr") or "")
        self._bar(who, mon.get("hp") if hp is None else hp, mon.get("maxhp") or 1)

    def _bar(self, who, hp, maxhp):
        items = self.box[who]
        x0, y0, bw, bh = items["bar_geom"]
        frac = max(0.0, min(1.0, float(hp) / float(maxhp or 1)))
        self.cv.coords(items["bar"], x0, y0, x0 + max(0, int(bw * frac)), y0 + bh)
        self.cv.itemconfigure(items["bar"], fill=hp_color(frac))
        if items.get("hp"):
            self.cv.itemconfigure(items["hp"], text="%d / %d" % (max(0, hp), maxhp))

    def _animate_bar(self, who, to_hp, done=None):
        mon = self.shown.get(who)
        if not mon:
            return done and done()
        start = mon.get("hp", 0)
        maxhp = mon.get("maxhp") or 1
        steps = 10

        def step(k):
            if not self.alive:
                return
            v = start + (to_hp - start) * k / float(steps)
            self._bar(who, int(round(v)), maxhp)
            if k < steps:
                self.later(28, lambda: step(k + 1))
            else:
                mon["hp"] = to_hp
                if done:
                    done()
        step(1)

    def _balls(self, view):
        for who in ("me", "foe"):
            team = view[who]["team"]
            for i, item in enumerate(self.box[who]["balls"]):
                if i >= len(team):
                    ph = self.photos["ball_none"]
                elif team[i].get("fainted"):
                    ph = self.photos["ball_out"]
                else:
                    ph = self.photos["ball"]      # 아직 안 나온 상대도 볼로 보인다 (본가와 같다)
                self.cv.itemconfigure(item, image=ph)

    # ---------------- 기술 연출 ----------------
    # 야생 배틀·투기장과 같은 battle_fx 를 쓴다. 기술의 타입과 갈래(접촉·광선·
    # 포물선·음파·가루·자기 강화 ...)로 캔버스에 그린다. 크기는 _FxStage 가 키운다.
    def _play_fx(self, ev, who, other):
        if self.fx is not None:
            self.fx.stop()
        state = {"done": False}

        def done():
            if state["done"] or not self.alive:
                return
            state["done"] = True
            self.fx = None
            self.later(90, self._next)

        self._fx_done = done                  # (창 크기를 바꾸면 이 연출을 끝내고 다음으로 넘긴다)
        try:
            k = FX_SCALE * Z.K
            (sx, sy), (tx, ty) = self._center(who), self._center(other)
            self.fx = FX.Effect(_FxStage(self, k), self._find_move(ev), (sx / k, sy / k), (tx / k, ty / k),
                                done, who=who, ev=ev)
            # 안전 타이머가 먼저 다음으로 넘기면 self.fx 는 비지만 연출은 아직 돈다.
            # 참조를 따로 들고 있어야 창을 닫을 때 멈출 수 있다 (안 멈추면 없어진
            # 캔버스를 지우려다 TclError 가 난다).
            self.effects = [e for e in self.effects if not e.dead] + [self.fx]
            # 연출이 어디서 멈춰도 판은 흘러가야 한다
            self.later(2600, done)
            self.fx.play()
        except Exception:                                  # noqa: BLE001
            done()
        return None

    def _find_move(self, ev):
        if self._moves_by_name is None:
            moves = getattr(getattr(self.app, "dex", None), "moves", None) or {}
            self._moves_by_name = {m.get("kr"): m for m in moves.values() if m.get("kr")}
        return self._moves_by_name.get(ev.get("move")) or {
            "type": ev.get("moveType") or "NORMAL", "cat": ev.get("cat") or "physical", "flags": []}

    def _center(self, who):
        bb = self.cv.bbox(self.sprite[who])
        if bb:
            # 띄운 포켓몬(2.5.8)은 그림 아래에 띄운 만큼의 빈 띠가 붙어 있다 - 가운데는 몸의 가운데로
            lift = (getattr(self, "lifts", None) or {}).get(who, 0)
            return ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3] - lift) / 2.0)
        x, y = self.foe_pos if who == "foe" else self.me_pos
        return (x, y - Z.px(MON_H[who]) / 2.0)

    def lunge(self, who, done):
        """battle_fx 가 접촉기에서 부른다."""
        self._lunge(who)
        self.later(190, done)

    # 숨는 기술 (2.0, battle_fx.Hiding · vanish_fx)
    def _sprite_show(self, who, on):
        self.cv.itemconfigure(self.sprite[who], state="normal" if on else "hidden")

    def fx_shift(self, who, dx, dy):
        self.cv.move(self.sprite[who], dx, dy)

    def fx_box(self, who):
        """도트의 테두리. 숨겨 둔 도트는 bbox 가 비므로 그림 크기로 잰다 (도트는 아래 가운데에 붙어 있다)."""
        a = self.anims.get(who)
        xy = self.cv.coords(self.sprite[who])
        if not a or len(xy) < 2:
            return None
        w, h = a[0][0].width(), a[0][0].height()
        return (xy[0] - w / 2.0, xy[1] - h, xy[0] + w / 2.0, xy[1])

    def _shake(self, who, n=6):
        item = self.sprite[who]
        offs = [6, -6, 5, -5, 3, -3, 0][:n] + [0]

        def step(i, prev=0):
            if not self.alive or i >= len(offs):
                return
            dx = offs[i] - prev
            self.cv.move(item, dx, 0)
            self.later(35, lambda: step(i + 1, offs[i]))
        step(0)

    def _lunge(self, who):
        item = self.sprite[who]
        d = U.h(18) if who == "me" else -U.h(18)
        seq = [d / 3.0] * 3 + [-d / 3.0] * 3

        def step(i):
            if not self.alive or i >= len(seq):
                return
            self.cv.move(item, seq[i], -seq[i] * 0.4 if who == "me" else seq[i] * 0.4)
            self.later(26, lambda: step(i + 1))
        step(0)

    def _faint(self, who):
        item = self.sprite[who]

        def step(i):
            if not self.alive:
                return
            if i >= 8:
                self._stop_anim(who)
                self.sendout.forget(who)             # 쓰러졌다 - 불러들일 그림도 없다
                self.cv.itemconfigure(item, image="")
                self.cv.move(item, 0, -U.h(4) * 8)
                return
            self.cv.move(item, 0, U.h(4))
            self.later(30, lambda: step(i + 1))
        step(0)

    def _show_banner(self, who, text):
        s = U.h
        cv = self.cv
        y = s(118) if who == "foe" else int(self.sh * 0.52)
        x = s(24) if who == "foe" else self.sw - s(360)
        r = cv.create_rectangle(x, y, x + s(330), y + s(30), fill="#2a1f08", outline="#ffc043", width=2)
        t = cv.create_text(x + s(14), y + s(15), anchor="w", text=text, fill="#ffe6b8",
                           font=(U.FAMILY, U.pt(10), "bold"))
        self.banner += [r, t]

        def gone():
            for it in (r, t):
                try:
                    cv.delete(it)
                except tk.TclError:
                    pass
        self.later(1400, gone)

    def _transform(self, ev):
        """변신 (1.12.1) - 도트가 상대의 모습(transform 번호)으로 바뀐다. 이름·체력은 그대로다.

        서버도 변신한 동안은 판 상태의 num 을 그 번호로 보낸다 - 턴이 끝나고 sync_view 가
        메타몽으로 되돌리지 않는다. 물러나면 다시 나올 때 원래 번호로 온다.
        """
        who = ev.get("who")
        mon = self.shown.get(who) if who in ("me", "foe") else None
        self.say(ev.get("text"))
        if mon is None:
            return STEP_MS
        mon = dict(mon)
        mon["num"] = ev.get("transform") or ev["look"]
        if "hp" in ev and ev.get("look"):
            mon["hp"], mon["maxhp"] = ev["hp"], ev.get("maxhp", mon.get("maxhp"))   # 퍼펙트폼은 체력이 는다
        self.set_mon(who, mon)
        self._show_banner(who, "변신!" if ev.get("transform") else (ev.get("label") or "폼체인지!"))
        return STEP_MS + 300

    def _unmask(self, ev):
        """일루전이 풀렸다 (2.6.3) - 둔갑한 모습에서 진짜 모습(ev 의 mon)으로. 체력 · 상태 · 랭크는 그대로다.

        2.6.2 까지의 앱은 이 일을 몰라서 글만 띄운다 (둔갑한 모습도 안 그렸으니 그것으로 맞다).
        """
        who = ev.get("who")
        mon = self.shown.get(who) if who in ("me", "foe") else None
        self.say(ev.get("text"))
        if mon is None or not isinstance(ev.get("mon"), dict):
            return STEP_MS
        mon = IL.unmask(mon, ev["mon"])
        if ev.get("abilityKr"):
            mon["abilityKr"] = ev["abilityKr"]     # 특성이 드러났다
        self.set_mon(who, mon)
        self._show_banner(who, "%s의 %s" % (mon.get("name") or "", ev.get("abilityKr") or "일루전"))
        return STEP_MS + 300

    def _mega(self, ev):
        """메가진화 - 빛에 싸였다가 도트와 이름이 메가 폼으로 바뀐다. 체력은 그대로다.

        연출이 끝나면 스스로 다음 사건으로 넘긴다 (_apply 는 None 을 돌려준다).
        """
        who = ev.get("who")
        mon = self.shown.get(who) if who in ("me", "foe") else None
        self.say(ev.get("text"))
        if mon is None:
            return self.later(STEP_MS, self._next)
        mon = dict(mon)
        mon["num"] = ev.get("num") or mon.get("num")
        mon["name"] = ev.get("newName") or ev.get("to") or mon.get("name")
        mon["mega"] = True
        # 특성도 메가 폼의 것으로 바뀐다 (1.9.0). 안 고치면 칸에 옛 특성이 남는다.
        if ev.get("abilityKr"):
            mon["abilityKr"] = ev["abilityKr"]
        ui_mega.warm(self, mon["num"], T.skin(mon))

        def swap():
            self.set_mon(who, mon)
            self._show_banner(who, ev.get("label") or "메가진화!")     # 원시회귀 (1.13)
        ui_mega.play_in(self, self._center(who), swap, size=Z.px(MON_H[who]) * 0.55)

    # ---------------- 재생 ----------------
    def play(self, events, data):
        self.busy = True
        self.hide_commands()
        self.queue = FX.annotate(list(events))  # 기술마다 다음 '맞음' 의 급소 · 효과를 달아 둔다 (연출이 세기를 정한다, 1.13.2)
        self._pending_data = data
        self._next()

    def _next(self):
        if not self.alive:
            return
        self.zoom_use()
        if not self.queue:
            return self._finish_play()
        ev = self.queue.pop(0)
        wait = self._apply(ev)
        if wait is not None:              # None 이면 연출이 끝날 때 스스로 다음으로 넘긴다
            self.later(wait, self._next)

    def _apply(self, ev):
        t = ev.get("t")
        who = ev.get("who")
        text = ev.get("text")
        if t == "intro":
            self.say(text)
            return STEP_MS + 250
        if t == "note":
            # 서버가 판 처음에 붙이는 안내 (전설·환상 한 마리 제한으로 쉬는 포켓몬).
            # 한 줄이 길어서 보통 사건보다 오래 둔다.
            self.say(text)
            return STEP_MS * 3 + 400
        if t == "switch":
            self.say(text)
            mon = ev.get("mon")
            if who in ("me", "foe"):
                self.hiding.forget(who)
            if who in ("me", "foe") and mon and not mon.get("fainted"):
                # **몬스터볼에서 나온다** (1.10.4): 볼이 날아와 열리고, 흰 빛이 커져 포켓몬이 된다
                self.sendout.throw(who)
                self.set_mon(who, mon, entry=True)
                return SEND_MS
            self.set_mon(who, mon)
            return STEP_MS
        if t == "recall":
            self.say(text)
            if who in ("me", "foe"):
                self.hiding.forget(who)
                self._stop_anim(who)
                self.sendout.recall(who)             # 흰 빛으로 줄어들어 붉은 줄기로 돌아간다
                return RECALL_MS
            return 420
        if t == "mega":
            self._mega(ev)
            return None
        if t == "msg" and (ev.get("transform") or ev.get("look")):
            return self._transform(ev)             # 변신·배틀 중 폼 (1.13)
        if t == "illusion":
            return self._unmask(ev)                # 일루전이 풀렸다 (2.6.3)
        if t == "tera":                      # 테라스탈 (2.5.0)
            ui_gimmick.tera_event(self, ev, size=Z.px(MON_H.get(who, 100)) * 0.55)
            return None
        if t == "zpower":                    # Z파워를 두른다 - 기술은 뒤따르는 move 가 그린다
            ui_gimmick.z_event(self, ev, size=Z.px(MON_H.get(who, 100)) * 0.55)
            return None
        if t == "move":
            self.say(text)
            other = "foe" if who == "me" else "me"
            if who in ("me", "foe") and self.shown.get(who) and self.shown.get(other):
                return self._play_fx(ev, who, other)
            return STEP_MS
        if t == "hit":
            target = ev.get("target")
            if target in ("me", "foe") and self.shown.get(target):
                self._shake(target)
                self._animate_bar(target, ev.get("hp", 0))
            return 520
        if t in ("heal", "recoil", "chip"):
            if who in ("me", "foe") and self.shown.get(who) and "hp" in ev:
                self._animate_bar(who, ev["hp"])
            self.say(text)
            return STEP_MS
        if t == "ability":
            if who in ("me", "foe"):
                mon = self.shown.get(who)
                if mon is not None and ev.get("abilityKr"):
                    mon["abilityKr"] = ev["abilityKr"]
                    self._paint_box(who)
                self._show_banner(who, text.strip("[]"))
            return 900
        if t == "ailment":
            mon = self.shown.get(who)
            if mon is not None:
                mon["status"] = ev.get("status")
                mon["statusKr"] = {"burn": "화상", "paralysis": "마비", "poison": "독",
                                   "sleep": "잠듦", "freeze": "얼음"}.get(ev.get("status"))
                self._paint_box(who)
            self.say(text)
            return STEP_MS
        if t == "cure":
            mon = self.shown.get(who)
            if mon is not None:
                mon["status"], mon["statusKr"] = None, None
                self._paint_box(who)
            self.say(text)
            return STEP_MS
        if t == "stat":
            mon = self.shown.get(who)
            if mon is not None:
                st = dict(mon.get("stages") or {})
                st[ev.get("stat")] = max(-6, min(6, st.get(ev.get("stat"), 0) + int(ev.get("change") or 0)))
                mon["stages"] = dict((k, v) for k, v in st.items() if v)
                self._paint_box(who)
            self.say(text)
            return STEP_MS
        if t == "faint":
            if who in ("me", "foe"):
                self.hiding.forget(who)          # 숨은 채 쓰러졌으면 나타나서 쓰러진다
                self._faint(who)
                mon = self.shown.get(who)
                if mon is not None:
                    mon["hp"] = 0
                    mon["fainted"] = True
                    self._bar(who, 0, mon.get("maxhp") or 1)
            self.say(text)
            return STEP_MS + 150
        if t == "over":
            self.hiding.forget_all()             # 숨은 채 끝났다 - 보이게 (2.0)
            self.say(text)
            return STEP_MS
        if text:
            self.say(text)
            return STEP_MS
        return 60

    def _finish_play(self):
        data = self._pending_data or {}
        self._pending_data = None
        self.view = data.get("battle") or self.view
        if "watchers" in data:
            self.watchers = data["watchers"]
            self._paint_watchers()
        self.exp.extend(data.get("exp") or [])
        if data.get("reward"):
            self.reward = data["reward"]
        self.busy = False
        self.sync_view(self.view)
        if self.view.get("over"):
            return self.show_result()
        if self.view.get("needSwitch"):
            return self.open_switch(forced=True)
        self.show_commands()

    def sync_view(self, view):
        """서버 값으로 화면을 맞춘다. 재생 중 연출로 바뀐 체력도 여기서 덮인다."""
        for who in ("me", "foe"):
            side = view[who]
            mon = IL.shown(side["team"][side["slot"]])       # 일루전으로 둔갑했으면 그 겉모습 (2.6.3)
            cur = self.shown.get(who)
            if not cur or cur.get("num") != mon.get("num") or cur.get("fainted") != mon.get("fainted"):
                self.set_mon(who, mon)
            else:
                self.shown[who] = dict(mon)
                self._paint_box(who)
        self._balls(view)
        self._paint_turn()

    def _paint_turn(self):
        view = self.view
        self.turn_lbl.configure(text="%d턴 · %s" % (view.get("turn", 0), view["trainer"].get("name", "")))

    # ---------------- 등장 연출 (2.0.3) ----------------
    def _entry_then(self, cont):
        """관장에게 등장 연출(entryScene · entrySprite)이 있으면 한 번 틀고 cont 를 부른다. 없거나 못 받으면 바로 cont.

        연출 그림은 틀이 배틀 그림보다 크다 (불꽃 · 볼이 사람 밖으로 나간다). 서버가 그 그림에서 발이 닿는
        자리(entryFoot)를 같이 준다 - 배틀 그림의 발 자리(trainer_item, 아래 가운데)에 그 점을 맞춘다.
        도는 동안 배틀 그림은 숨겨 둔다. 마지막 장이 배틀 그림과 같은 자세라 넘어갈 때 튀지 않는다.
        """
        t = self.view.get("trainer") or {}
        if ES.supported(t.get("entryScene")):
            # 장면 전체에 그리는 연출. 재료를 못 받으면 아래의 예전 연출로 (그것도 못 받으면 바로 cont)
            self.busy = True
            self.hide_commands()
            self.cv.itemconfigure(self.trainer_item, state="hidden")
            scene, api = t["entryScene"], self.app.api
            self._entry_scene = ES.Player(self, scene, lambda: trainer_art(api, scene["art"]),
                                          end=lambda: self._scene_end(cont), fail=lambda: self._entry_sprite(cont))
            return
        self._entry_sprite(cont)

    def _scene_end(self, cont):
        """장면 연출이 끝났다 (다 돌았거나 눌러서 건너뛰었다) - 관장을 세우고 판을 시작한다."""
        self.cv.itemconfigure(self.trainer_item, state="normal")
        cont()

    def _entry_sprite(self, cont):
        """관장이 서는 자리에만 도는 연출 (entrySprite, 움직이는 PNG)."""
        t = self.view.get("trainer") or {}
        key = t.get("entrySprite")
        if not key:
            self.cv.itemconfigure(self.trainer_item, state="normal")
            return cont()
        self.busy = True
        self.hide_commands()
        # src: 받은 장(1배), photos: 지금 배율로 키운 장 {장 번호: PhotoImage} (보일 때 한 장씩 만든다),
        # k: 그 배율, i: 지금 장
        self._entry = {"cont": cont, "item": None, "photos": {}, "src": None, "k": None, "i": 0,
                       "foot": t.get("entryFoot"), "done": False}
        # **서 있는 배틀 그림을 먼저 보이지 않는다** (11/19 지우). 연출 첫 장은 다른 자세(책상 앞)라, 연출 그림을
        # 받는 동안 배틀 그림이 보이면 '서 있다가 -> 연출 -> 다시 서 있기' 가 된다. 끝나거나 못 받으면
        # _entry_end 가 다시 보인다 (마지막 장이 배틀 그림과 같은 자세라 넘어갈 때 튀지 않는다).
        self.cv.itemconfigure(self.trainer_item, state="hidden")

        def done(frames, err):
            if not self.alive or self._entry is None or self._entry["done"]:
                return
            if err or not frames:
                return self._entry_end()
            e = self._entry
            e["src"] = frames
            if not e["foot"]:
                e["foot"] = [frames[0][0].width / 2.0, frames[0][0].height]
            # 장마다 끝나는 시각 (시작부터 초). 재생은 시계를 보고 장을 고른다 - after(ms) 를 이어 걸면
            # 윈도우 타이머가 15.6ms 단위로 올림해 장마다 늦어지고(66ms -> 78ms) 들쭉날쭉해진다.
            acc, e["ends"] = 0.0, []
            for _im, ms in frames:
                acc += ms / 1000.0
                e["ends"].append(acc)
            self._entry_place()
            e["t0"] = time.monotonic()
            self._entry_step(0)
        run_async(self.root, lambda: trainer_frames(self.app.api, key), done)

    def _entry_photo(self, i):
        """i 번째 장을 이 창의 배율로 키운 PhotoImage. 보일 때 한 장씩 만들고 들고 있는다.

        예전에는 시작할 때 89장을 tk 스레드에서 한꺼번에 만들어(0.1~0.4초) 그동안 연출이 늦게 떴다 (11/19 지우).
        배율은 전역 Z.K 가 아니라 **이 창의 배율(self.zoom)** 이다 - 다른 배틀 창이 zoom_use() 로 전역을
        바꿔도 재생 중인 장의 크기가 흔들리지 않는다. 창 크기를 바꿔 배율이 바뀌면 그때부터 새로 만든다.
        """
        e = self._entry
        k = self.zoom
        if e["k"] != k:
            e["photos"], e["k"] = {}, k
        ph = e["photos"].get(i)
        if ph is None:
            im = e["src"][i][0]
            if k != 1.0:
                from PIL import Image
                im = im.resize((max(1, int(round(im.width * k))), max(1, int(round(im.height * k)))),
                               Image.NEAREST)
            ph = e["photos"][i] = ImageTk.PhotoImage(im)
        return ph

    def _entry_place(self):
        """연출 그림을 지금 장면의 배틀 그림 자리 · 배율에 놓는다. 창 크기를 바꿔 장면을 새로 지으면 다시 부른다
        (창은 열리자마자 한 번 제 크기를 잡기도 한다 - 그때 연출이 끊기지 않고 새 자리에서 이어진다)."""
        e = self._entry
        k = self.zoom
        x, y = self.cv.coords(self.trainer_item)[:2]
        fx, fy = e["foot"]
        e["item"] = self.cv.create_image(int(round(x - fx * k)), int(round(y - fy * k)), anchor="nw",
                                         image=self._entry_photo(min(e["i"], len(e["src"]) - 1)))
        self.cv.tag_raise(e["item"], self.trainer_item)
        self.cv.itemconfigure(self.trainer_item, state="hidden")

    def _entry_step(self, _i=None):
        """지금 시각에 맞는 장을 보이고 다음 장의 시각에 다시 부른다 (늦었으면 장을 건너뛴다)."""
        e = self._entry
        if not self.alive or e is None or e["done"]:
            return
        el = time.monotonic() - e["t0"]
        ends = e["ends"]
        i = e["i"]
        while i < len(ends) and ends[i] <= el:
            i += 1
        if i >= len(ends):
            return self._entry_end()
        if i != e["i"] or _i == 0:
            e["i"] = i
            self.cv.itemconfigure(e["item"], image=self._entry_photo(i))
        self.later(max(1, int((ends[i] - el) * 1000)), self._entry_step)

    def _entry_end(self):
        """연출을 걷고 배틀 그림을 다시 보인 뒤 판을 시작한다 (한 번만)."""
        e = self._entry
        if e is None or e["done"]:
            return
        e["done"] = True
        try:
            if e["item"] is not None:
                self.cv.delete(e["item"])
            self.cv.itemconfigure(self.trainer_item, state="normal")
        except tk.TclError:
            pass
        e["photos"] = {}
        if self.alive:
            e["cont"]()

    def _restore(self):
        """창 크기를 바꿔 다시 지은 화면을, 들고 있던 것으로 되돌린다 (battle_zoom.Resizable)."""
        self._load_trainer()
        e = getattr(self, "_entry", None)
        if e and not e["done"]:
            if e["src"]:
                # 등장 연출 도중에 장면을 새로 지었다 (연출 그림도 지워졌다) - 새 자리 · 배율로 다시 놓고 이어 간다
                self._entry_place()
            else:
                # 연출 그림을 받는 중에 장면을 새로 지었다 - 새 배틀 그림도 연출이 시작될 때까지 숨겨 둔다
                self.cv.itemconfigure(self.trainer_item, state="hidden")
        for who in ("me", "foe"):
            self.set_mon(who, self.shown.get(who))
        sc = getattr(self, "_entry_scene", None)
        if sc is not None and not sc.done:       # 장면 연출 도중 - 새 크기로 다시 얹고 이어 간다
            self.cv.itemconfigure(self.trainer_item, state="hidden")
            sc.place()
        self._balls(self.view)
        self._paint_turn()
        if self.busy:
            self.hide_commands()             # 재생 중이거나 서버의 답을 기다린다 - 고를 것이 없다
        elif self.view.get("over"):
            self._paint_result()
        elif self.mode == "switch":
            self.open_switch()
        else:
            self.show_commands()

    # ---------------- 명령 ----------------
    def hide_commands(self):
        BK.clear(self)
        self._clear_commands()
        self.mega.show(False)
        self.gim.hide()

    def _clear_commands(self):
        """명령 칸을 비우고 교체 · 기권을 못 누르게 한다 (테마마다 그리는 곳)."""
        for w in self.left.winfo_children():
            w.destroy()
        for b in (self.switch_btn, self.forfeit_btn):
            b.configure(state="disabled")

    def _gim_changed(self):
        """Z기술 단추를 켜고 껐다 - 기술을 고르는 중이면 칸을 다시 그린다."""
        if self.alive and not self.busy and getattr(self, "mode", None) == "moves":
            self.show_commands()

    def show_commands(self):
        self.zoom_use()
        self.mode = "moves"
        side = self.view["me"]
        mon = side["team"][side["slot"]]
        moves = mon.get("moves") or []
        self.mega.show(self.view.get("canMega"))
        self.gim.show(self.view.get("gimmick"))
        shown = [self.gim.decorate(m) for m in (moves[:4] if len(moves) <= 4 else moves[-1:])]
        # 붙잡혀 있거나 반동으로 쉬는 턴이면(서버가 noSwitch 로 까닭을 싣는다) 교체를 잠그고 까닭을 띄운다 (게시판 #664 -
        # 단추가 켜져 있어서 회오리불꽃이 안 걸린 줄 알았다). 옛 서버는 그 칸이 없다 - 예전처럼 켠다.
        can_switch = any(not x.get("fainted") for i, x in enumerate(side["team"]) if i != side["slot"]) \
            and not TR.locked(side)
        self._paint_moves(shown, can_switch)
        BK.shown(self, shown)
        self.say(TR.prompt(mon.get("name", ""), side))

    def _paint_moves(self, moves, can_switch):
        """기술 칸 넷과 교체 · 기권 단추를 그린다 (테마마다 그리는 곳). moves 는 Z기술까지 입힌 것."""
        for w in self.left.winfo_children():
            w.destroy()
        grid = tk.Frame(self.left, bg=U.BG)
        grid.pack(fill="both", expand=True)
        for i, m in enumerate(moves):
            self._move_cell(grid, i, m)
        for c in (0, 1):
            grid.grid_columnconfigure(c, weight=1, uniform="mv")
        for r in (0, 1):
            grid.grid_rowconfigure(r, weight=1, uniform="mvr")
        self.switch_btn.configure(state="normal" if can_switch else "disabled")
        self.forfeit_btn.configure(state="normal")
        self.hint.configure(text="기술에 마우스를 올리면 설명이 나옵니다.")

    def _move_cell(self, grid, i, m):
        col = U.TYPE_COLOR.get(m.get("type"), U.BG3)
        usable = (m.get("pp") or 0) > 0
        bg = shade(col, 0.42) if usable else "#23283a"
        cell = tk.Frame(grid, bg=bg, highlightthickness=2, highlightbackground=col if usable else U.LINE,
                        cursor="hand2" if usable else "")
        cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
        # 칸이 창 높이만큼 늘어나므로 내용은 세로 가운데에 둔다 (위에 붙이면 아래가 텅 빈다)
        body = tk.Frame(cell, bg=bg)
        body.pack(fill="x", expand=True)
        top = tk.Frame(body, bg=bg)
        top.pack(fill="x", padx=12, pady=(6, 0))
        name = tk.Label(top, text=m.get("kr") or m.get("key"), bg=bg, fg="#ffffff" if usable else U.FG_FAINT,
                        font=(U.FAMILY, U.pt(13), "bold"), anchor="w")
        name.pack(side="left")
        tchip = tk.Label(top, text=m.get("typeKr") or "", bg=col, fg="#10131b", font=U.FONT_XS, padx=6)
        tchip.pack(side="right")
        bottom = tk.Frame(body, bg=bg)
        bottom.pack(fill="x", padx=12, pady=(2, 6))
        cat = m.get("cat") or "status"
        cl = tk.Label(bottom, text=CAT_KR.get(cat, cat), bg=bg, fg=CAT_COLOR.get(cat, U.FG_DIM),
                      font=(U.FAMILY, U.pt(9), "bold"))
        cl.pack(side="left")
        extra = []
        if m.get("power"):
            extra.append("위력 %d" % m["power"])
        extra.append(("명중 %d" % m["acc"]) if m.get("acc") else "명중 —")
        el = tk.Label(bottom, text="  ·  ".join(extra), bg=bg, fg="#d7dcea" if usable else U.FG_FAINT,
                      font=U.FONT_XS)
        el.pack(side="left", padx=(8, 0))
        pp = tk.Label(bottom, text="PP %d/%d" % (m.get("pp") or 0, m.get("maxpp") or 0), bg=bg,
                      fg="#ffffff" if usable else U.DANGER, font=(U.FAMILY, U.pt(9), "bold"))
        pp.pack(side="right")
        parts = (cell, body, top, name, tchip, bottom, cl, el, pp)
        for w in parts:
            w.bind("<Enter>", lambda _e, mm=m: self.hint.configure(text=mm.get("desc") or ""))
            if usable:
                w.bind("<Button-1>", lambda _e, k=m.get("key"): self.use_move(k))

    def open_switch(self, forced=False):
        BK.clear(self)
        # 쓰러져서 바꿔야 하는 순간에는 어디서 열어도 '돌아가기' 가 없어야 한다
        forced = forced or bool(self.view.get("needSwitch"))
        if not forced and TR.locked(self.view.get("me")):
            return self.show_commands()      # 붙잡혀 있다 - 교체 칸을 열지 않는다 (단추는 잠겨 있다)
        self.zoom_use()
        self.mode = "switch"
        side = self.view["me"]
        # 유턴·볼트체인지로 물러나는 중이면(나와 있는 포켓몬이 멀쩡하다) '교체할' 이라고 묻는다
        cur = (side.get("team") or [{}])[side.get("slot") or 0] if side.get("team") else {}
        ask = "교체할 포켓몬을 고르세요" if (cur.get("hp") or 0) > 0 else "다음 포켓몬을 고르세요"
        self.mega.show(False)
        self.gim.hide()
        self._paint_switch(side, forced, ask)
        if forced:
            self.say(ask + ".")

    def _paint_switch(self, side, forced, ask):
        """교체 칸을 그린다 (테마마다 그리는 곳). 쓰러졌으면(forced) 돌아가기가 없다."""
        for w in self.left.winfo_children():
            w.destroy()
        head = tk.Frame(self.left, bg=U.BG)
        head.pack(fill="x")
        tk.Label(head, text="누구로 바꿀까?" if not forced else ask,
                 bg=U.BG, fg=U.FG, font=U.FONT_B).pack(side="left")
        if not forced:
            U.ghost_button(head, "돌아가기", self.show_commands, height=28).pack(side="right")
        grid = tk.Frame(self.left, bg=U.BG)
        grid.pack(fill="both", expand=True, pady=(4, 0))
        for i, m in enumerate(side["team"]):
            self._party_cell(grid, i, m, i == side["slot"])
        for c in (0, 1, 2):
            grid.grid_columnconfigure(c, weight=1, uniform="pt")
        self.switch_btn.configure(state="disabled")
        self.forfeit_btn.configure(state="normal")
        self.hint.configure(text="쓰러진 포켓몬과 지금 나와 있는 포켓몬은 고를 수 없습니다.")

    def _party_cell(self, grid, i, m, active):
        ok = not m.get("fainted") and not active
        bg = U.BG2 if ok else "#171b27"
        cell = tk.Frame(grid, bg=bg, highlightthickness=2,
                        highlightbackground=U.ACCENT if active else U.LINE, cursor="hand2" if ok else "")
        cell.grid(row=i // 3, column=i % 3, sticky="nsew", padx=3, pady=3)
        row = tk.Frame(cell, bg=bg)
        row.pack(fill="x", padx=8, pady=(5, 1))
        # 빈 Label 의 width/height 는 글자 수라서 그림이 오기 전엔 칸이 거대해진다.
        # 크기를 픽셀로 고정한 틀 안에 둔다.
        slot = tk.Frame(row, bg=bg, width=Z.px(36), height=Z.px(36))
        slot.pack(side="left")
        slot.pack_propagate(False)
        thumb = tk.Label(slot, bg=bg, bd=0)
        thumb.pack(expand=True)
        txt = tk.Frame(row, bg=bg)
        txt.pack(side="left", fill="x", expand=True, padx=(6, 0))
        tk.Label(txt, text=m.get("name") or "", bg=bg, fg=U.FG if ok else U.FG_FAINT, font=U.FONT_B,
                 anchor="w").pack(anchor="w")
        sub = "Lv.%d" % (m.get("level") or 0)
        if m.get("fainted"):
            sub += "  · 쓰러짐"
        elif active:
            sub += "  · 싸우는 중"
        elif m.get("statusKr"):
            sub += "  · %s" % m["statusKr"]
        tk.Label(txt, text=sub, bg=bg, fg=U.FG_DIM, font=U.FONT_XS, anchor="w").pack(anchor="w")
        bar = tk.Canvas(cell, height=U.h(8), bg="#2a3147", highlightthickness=0)
        bar.pack(fill="x", padx=10, pady=(2, 6))
        frac = (m.get("hp") or 0) / float(m.get("maxhp") or 1)

        def draw(_e=None, c=bar, f=frac):
            c.delete("all")
            c.create_rectangle(0, 0, int(c.winfo_width() * f), c.winfo_height(), fill=hp_color(f), outline="")
        bar.bind("<Configure>", draw)
        self._party_thumb(thumb, m)
        if ok:
            for w in (cell, row, slot, thumb, txt) + tuple(txt.winfo_children()):
                w.bind("<Button-1>", lambda _e, s=i: self.do_switch(s))

    def _party_thumb(self, label, m):
        key = "p%s/%s/%d" % (m.get("num"), T.skin(m), Z.px(32))     # (크기가 바뀌면 다시 만든다)
        if key in self.photos:
            return label.configure(image=self.photos[key])

        size = Z.px(32)

        def work():
            path = sprite_cache.ensure(self.app.api, m.get("num"), T.skin(m))
            if not path:
                return None
            anim = sprites.load_animation(path, size, 0.2, 2.0, max_frames=1)
            return sprites.to_rgba(anim.frames[sprites.LEFT][0], anim.key)

        def done(img, err):
            if not self.alive or err or img is None:
                return
            ph = ImageTk.PhotoImage(img)
            self.photos[key] = ph
            try:
                label.configure(image=ph)
            except tk.TclError:
                pass
        run_async(self.root, work, done)

    # ---------------- 보내기 ----------------
    def _send(self, kind, move="", slot=-1):
        if self.busy:
            return
        mega = self.mega.take() if kind == "move" else False
        z = self.gim.take(move) if kind == "move" else False
        tera = self.gim.take_tera() if kind == "move" else False
        self.busy = True
        self.hide_commands()
        self.say("...")

        def done(r, err):
            if not self.alive:
                return
            if err:
                self.busy = False
                code = getattr(err, "status", None)
                if code == 410:
                    self.say(getattr(err, "message", str(err)))
                    return self.later(1500, self.close)
                self.say(getattr(err, "message", str(err)))
                return self._reload(note=getattr(err, "message", str(err)))
            self.play(r.get("events") or [], r)

        run_async(self.root, lambda: self.app.api.gym_act(self.bid, kind, move, slot,
                                                         **ui_gimmick.act_kwargs(mega, z, tera)),
                  done)

    def _reload(self, note=None):
        """서버의 판을 다시 받아 명령 칸을 그린다. note: 그린 뒤 글상자에 남길 말 (서버가 거절한 까닭 -
        예전에는 다시 그리며 '무엇을 할까?' 로 곧바로 덮여서 왜 안 됐는지 못 봤다)."""
        def done(r, err):
            if not self.alive:
                return
            if err:
                return self.later(1500, self.close)
            self.view = r["battle"]
            if "watchers" in r:
                self.watchers = r["watchers"]
                self._paint_watchers()
            self.sync_view(self.view)
            if self.view.get("needSwitch"):
                self.open_switch(forced=True)
            else:
                self.show_commands()
            if note:
                self.say(note)
        run_async(self.root, lambda: self.app.api.gym_battle(), done)

    def use_move(self, key):
        self._send("move", move=key)

    def do_switch(self, slot):
        self._send("switch", slot=slot)

    def forfeit(self):
        from .ui_box import confirm
        if confirm(self.win, "기권", "이 승부를 포기할까요? 상금은 없습니다.", danger=True, ok_text="기권"):
            self._send("forfeit")

    # ---------------- 끝 ----------------
    def show_result(self):
        BK.clear(self)
        self.hiding.forget_all()             # 숨은 채 끝났으면 결과 화면에서는 보이게 (2.0)
        # **결과가 뜨는 순간 진화 연출을 시작한다.** 전에는 창을 닫아야
        # 시작해서, 결과를 보는 동안에는 아무 일도 없어 진화 연출이 안 뜨는
        # 것처럼 보였다. 기술 배우기 창은 앱이 이 창이 닫힐 때까지 기다린다.
        self.root.after(600, self._after_flow)
        self._paint_result()

    def _paint_result(self):
        """결과 칸을 그린다 (창 크기를 바꿔 다시 지을 때도 부른다 - 한 번만 할 일은 show_result 에)."""
        self.zoom_use()
        self.hide_commands()
        res = self.view.get("result")
        title = {"won": "승리!", "lost": "패배...", "draw": "무승부", "forfeit": "기권"}.get(res, "끝")
        t = self.view["trainer"]
        lines = []
        if res == "won" and (self.reward or {}).get("lines") is not None:
            # 악당·전설 (시즌 4): 무엇을 받았는지는 서버가 줄로 적어 준다
            lines.append(("%s 을(를) 쓰러뜨렸다!" if t.get("wild") else "%s %s 을(를) 이겼다!")
                         % ((t.get("name", ""),) if t.get("wild") else (t.get("role", ""), t.get("name", ""))))
            lines.extend(self.reward["lines"])
        elif res == "won":
            lines.append("%s %s 을(를) 이겼다!" % (t.get("role", ""), t.get("name", "")))
            rw = self.reward or {}
            if rw.get("first"):
                lines.append("처음 이긴 곳이다! 상금 %s원" % format(rw.get("prize", 0), ","))
            elif rw.get("prize"):
                lines.append("상금 %s원 (다시 이긴 상금은 하루 한 번)" % format(rw.get("prize", 0), ","))
            else:
                lines.append("오늘은 이미 이 곳의 상금을 받았다.")
            if rw.get("cleared") is not None:
                lines.append("이긴 곳 %d / %d" % (rw["cleared"], rw.get("total", 256)))
        elif res == "lost":
            lines.append("데리고 다니는 포켓몬이 모두 쓰러졌다. 다시 도전해 보자.")
        rw = self.reward or {}
        if res != "won" and (rw.get("war") or {}).get("mode") == "match" and rw.get("lines"):
            # 길드전 1:1 (시즌 6~): 져도 별 · 길드 코인을 받을 수 있다 - 서버가 적어 준 줄을 그대로
            lines.extend(rw["lines"])
        got = {}
        for e in self.exp:
            # 이 판에서 얻은 경험치 (게시판 #515) - 쓰러뜨릴 때마다 오는 줄을 포켓몬마다 더한다 (학습장치 몫 포함)
            if e.get("gained"):
                k = e.get("id") or e.get("name")
                name, n = got.get(k, (e.get("name") or "?", 0))
                got[k] = (name, n + int(e["gained"]))
        if got:
            lines.append("얻은 경험치: " + " · ".join("%s +%s" % (nm, format(n, ",")) for nm, n in got.values()))
        ups = {}
        for e in self.exp:
            if e.get("leveledUp"):
                ups[e.get("name")] = e.get("level")
        if ups:
            lines.append("레벨 업: " + ", ".join("%s Lv.%d" % (k, v) for k, v in ups.items()))
        self._paint_result_panel(res, title, [natural(ln) for ln in lines])
        self.say(title)

    def _paint_result_panel(self, res, title, lines):
        """결과 칸 (테마마다 그리는 곳): 제목 · 줄 · '지도로 돌아가기'."""
        color = {"won": U.ACCENT, "lost": U.DANGER}.get(res, U.FG)
        panel = tk.Frame(self.left, bg=U.BG2, highlightthickness=2, highlightbackground=color)
        panel.pack(fill="both", expand=True)
        inner = tk.Frame(panel, bg=U.BG2)
        inner.pack(fill="both", expand=True, padx=16, pady=10)
        # 단추는 오른쪽 아래에 **먼저** 붙인다. 줄 아래에 두면 창 높이를 그만큼 더 먹는다.
        side = tk.Frame(inner, bg=U.BG2)
        side.pack(side="right", fill="y", padx=(12, 0))
        U.PushButton(side, "지도로 돌아가기", self.close, height=Z.base_h(38)).pack(side="bottom")
        body = tk.Frame(inner, bg=U.BG2)
        body.pack(side="left", fill="both", expand=True)
        tk.Label(body, text=title, bg=U.BG2, fg=color, font=(U.FAMILY_BLACK, U.pt(20))).pack(anchor="w")
        for ln in lines:
            lab = tk.Label(body, text=ln, bg=U.BG2, fg=U.FG, font=U.FONT_S, anchor="w", justify="left")
            lab.pack(fill="x", pady=(2, 0))
            U.wrap_to_width(lab)

    def request_close(self):
        if self.alive and not self.view.get("over"):
            from .ui_box import confirm
            if not confirm(self.win, "나가기", "승부는 그대로 남습니다. 지도에서 그 지역을 누르면 이어서 할 수 있어요.",
                           danger=False, ok_text="나가기"):
                return
        self.close()

    def _after_flow(self):
        """레벨업으로 생긴 '기술 배우기' 와 진화를 앱에 넘긴다 (한 번만)."""
        if self.after_flow_done:
            return
        self.after_flow_done = True
        for e in self.exp:
            if e.get("pendingIds"):
                try:
                    self.app.want_learn(e.get("id"), e.get("name"))
                except Exception:                          # noqa: BLE001
                    pass
        evolves = [dict(e["evolve"], pokemonId=e.get("id")) for e in self.exp if e.get("evolve")]
        if evolves:
            show = getattr(self.app, "show_evolutions", None)
            if show is not None:
                self.root.after(400, lambda: show(evolves))
            else:
                from .desktop_battle import play_evolutions
                self.root.after(400, lambda: play_evolutions(self.app, evolves))
        elif self.exp:
            try:
                self.app.request_sync()
            except Exception:                              # noqa: BLE001
                pass

    def close(self):
        if not self.alive:
            return
        self.alive = False
        self.zoom_close()
        for e in self.effects + ([self.fx] if self.fx is not None else []):
            try:
                e.stop()
            except Exception:                              # noqa: BLE001
                pass
        self.effects = []
        self.fx = None
        for who in ("me", "foe"):
            self._stop_anim(who)
        self.sendout.close()                 # 볼 연출이 쥔 그림을 여기서(Tk 스레드에서) 놓는다
        if getattr(self, "_entry", None):    # 등장 연출 도중에 닫았다 - 만들어 둔 장도 Tk 스레드에서 놓는다
            self._entry["photos"] = {}
        if getattr(self, "_entry_scene", None):
            self._entry_scene.stop()
        for j in self.jobs:
            try:
                self.root.after_cancel(j)
            except Exception:                              # noqa: BLE001
                pass
        self.jobs = []
        try:
            self.win.destroy()
        except Exception:                                  # noqa: BLE001
            pass
        # 그림을 지금(Tk 스레드에서) 놓는다. 닫힌 창은 순환 참조로 남았다가 GC 가 푸는데, GC 가 다음 창의 그림을 읽는
        # 작업 스레드에서 돌면 거기서 한 장씩 지우느라 막힌다 (ui_gacha._drop_images 와 같은 일)
        self.photos.clear()
        if getattr(self.app, "gym_battle", None) is self:
            self.app.gym_battle = None
        self._after_flow()
        if self.on_close:
            try:
                self.on_close()
            except Exception:                              # noqa: BLE001
                pass
