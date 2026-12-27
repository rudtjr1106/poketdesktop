# -*- coding: utf-8 -*-
"""설정 창.

트레이 메뉴로 바꿀 수 있는 건 크기·활동범위·이름표 셋뿐이었다. 나머지는
설정 파일을 손으로 열어야 했는데, exe 만 받아 쓰는 사람에게는 사실상
바꿀 수 없는 값이었다.

**바꿔서 바로 보이는 것만 둔다.** 내부 사정에 가까운 값(minScale 같은
것)은 여기 올리지 않는다 - 뭘 하는지 모르는 손잡이가 많으면 오히려
아무것도 못 만지게 된다.
"""
import tkinter as tk
from tkinter import ttk

from . import autostart
from . import chime
from . import config
from . import skins
from common.korean import natural

from . import ui_common as U

W, H = 460, 690


class Row(object):
    """미끄럼 손잡이 한 줄."""

    def __init__(self, parent, label, note, lo, hi, value, fmt, on_change,
                 step=1):
        self.fmt = fmt
        self.on_change = on_change
        box = tk.Frame(parent, bg=U.BG)
        box.pack(fill="x", pady=(12, 0))
        head = tk.Frame(box, bg=U.BG)
        head.pack(fill="x")
        tk.Label(head, text=label, bg=U.BG, fg=U.FG, font=U.FONT_B,
                 anchor="w").pack(side="left")
        self.val = tk.Label(head, text=fmt % value, bg=U.BG, fg=U.ACCENT,
                            font=U.FONT_S)
        self.val.pack(side="right")
        self.var = tk.DoubleVar(value=value)
        # **손잡이 색은 bg 다.** 그동안 bg 가 창 배경(U.BG)과 같아서
        # 손잡이가 어디 있는지 보이지 않았다. 홈(troughcolor)도
        # 어두운 색이라 둘이 구분되지 않았다. 손잡이를 금색으로 바꾼다 -
        # 이 앱에서 "지금 고른 것" 은 늘 금색이다(탭, 값, 내 순위).
        sc = tk.Scale(box, from_=lo, to=hi, resolution=step,
                      orient="horizontal", variable=self.var,
                      showvalue=False, bg=U.ACCENT, fg=U.FG,
                      troughcolor=U.INK, highlightthickness=0, bd=0,
                      activebackground=U.FG, sliderrelief="flat",
                      length=W - 60, command=self._moved)
        sc.pack(fill="x")
        tk.Label(box, text=note, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS,
                 anchor="w", justify="left", wraplength=W - 60).pack(fill="x")

    def _moved(self, _v):
        v = self.var.get()
        self.val.configure(text=self.fmt % v)
        self.on_change(v)


@skins.skinnable
class SettingsWindow(object):

    def __init__(self, app, parent=None, header=True):
        """header=False 면 '설정' 머리줄을 안 그린다 - 마이페이지 안에 들어갈 때는
        그쪽 머리줄이 이미 '설정' 이라고 적는다 (1.9.0)."""
        self.app = app
        self.root = app.root
        s = app.settings

        # parent 가 있으면 탭 안의 한 칸으로, 없으면 지금까지처럼 창으로.
        self.win = U.panel(parent, self.root, "포스크탑 — 설정",
                           W, H, None, None, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2,
                           highlightbackground=U.LINE2)
        if not U.is_embedded(self.win):
            # 탭으로 들어갈 때는 허브가 이미 걸어 두었다.
            U.install_wheel(self.win)
        self._build(s, header)

    # 화면 테마(skins/)는 _build 만 갈아 끼운다 - 값을 바꾸는 일(_set · _toggle · _set_catch …)은 이 창의 것을 쓴다.
    def _build(self, s, header):
        if header:
            head = tk.Frame(self.win, bg=U.BG2, height=U.h(56))
            head.pack(fill="x")
            head.pack_propagate(False)
            # 위아래 여백을 주지 않는다 - 머리줄(56)에서 여백 30 을 빼면 윈도우에서 글자(34)가
            # 눌린다. 그냥 두면 세로 가운데에 선다.
            tk.Label(head, text="설정", bg=U.BG2, fg=U.FG,
                     font=(U.FAMILY_BLACK, U.pt(15))).pack(side="left", padx=16)
            tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

        # **스크롤을 붙인다.** 이 창은 690px 를 바라는데 허브 탭
        # 안쪽은 640px 밖에 안 된다. 그냥 두면 아래가 잘려서 자동
        # 시작 스위치와 기본값 단추에 손이 닿지 않는다 - 설정 탭에서만
        # 못 만지는 항목이 생긴다.
        holder = tk.Frame(self.win, bg=U.BG)
        holder.pack(fill="both", expand=True)
        self.cv = tk.Canvas(holder, bg=U.BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical",
                           command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        p = tk.Frame(self.cv, bg=U.BG)
        self._pw = self.cv.create_window((0, 0), window=p, anchor="nw")
        p.bind("<Configure>", lambda _e: self._fit_scroll())
        self.cv.bind("<Configure>", lambda e: (
            self.cv.itemconfigure(self._pw, width=e.width),
            self._fit_scroll()))
        U.scrollable(self.cv, 60)
        p.configure(padx=20, pady=4)

        self._skin_box(p, s)
        self._text_box(p, s)
        Row(p, "포켓몬 크기", "도트를 이 높이에 맞춰 통일합니다.",
            24, 120, s["targetHeight"], "%.0f px",
            lambda v: self._set_size(int(v)), step=4)
        # 투명도는 '얼마나 비치는가' 로 보여 준다 (0% = 그대로). 설정에는 또렷한
        # 정도(petOpacity, 100 = 그대로)로 적는다 - 기본값이 0 이 아니라 100 이라
        # 값이 없던 옛 설정 파일에서도 그대로 보인다.
        Row(p, "포켓몬 투명도",
            "올릴수록 뒤가 비쳐 보입니다. 바탕화면을 걸어다니는 포켓몬과 "
            "거기서 싸우는 포켓몬, 그 배틀의 기술 연출, 낚시터와 텃밭에 적용됩니다 (체력바와 "
            "글씨는 또렷하게 둡니다). 99% 면 거의 보이지 않습니다.",
            0, 100 - config.PET_OPACITY_MIN,
            100 - int(round(config.pet_alpha(s) * 100)), "%.0f%%",
            lambda v: self._set_alpha(int(round(v))), step=1)
        # 창 투명도 (게시판 #566). 포켓몬 투명도와 같은 꼴(winOpacity, 100 = 그대로)이고 70% 까지.
        Row(p, "창 투명도",
            "올릴수록 포스크탑 창(관리 · 가방 · 게시판 · 설정 등) 뒤가 비쳐 보입니다. "
            "바탕화면 포켓몬은 '포켓몬 투명도' 로 따로 정합니다.",
            0, 100 - config.WIN_OPACITY_MIN,
            100 - int(round(config.win_alpha(s) * 100)), "%.0f%%",
            lambda v: self._set_win_alpha(int(round(v))), step=1)
        Row(p, "걷는 속도", "느리게 두면 더 느긋하게 돌아다닙니다.",
            0.3, 3.0, s["walkSpeed"], "x%.1f",
            lambda v: self._set("walkSpeed", round(v, 1)), step=0.1)
        Row(p, "부드러움", "높을수록 부드럽지만 그만큼 더 자주 그립니다.",
            10, 60, s["fps"], "%.0f fps",
            lambda v: self._set("fps", int(v)), step=5)
        Row(p, "서버와 맞추는 주기",
            "짧게 두면 다른 기기에서 바꾼 것이 빨리 반영됩니다. "
            "짧을수록 서버를 자주 두드립니다.",
            30, 300, s["syncSeconds"], "%.0f초",
            lambda v: self._set("syncSeconds", int(v)), step=10)

        self._checks(p, s)

        foot = tk.Frame(self.win, bg=U.BG)
        foot.pack(fill="x", side="bottom", padx=20, pady=16)
        # 닫기 단추는 두지 않는다. 탭 안에서는 닫을 것이 없고, 따로 뜬 창은
        # 제목 막대로 닫는다.
        U.ghost_button(foot, "기본값으로", self.reset, height=32).pack(
            side="left")
        self.status = U.status_line(self.win, "바꾸면 바로 적용됩니다.")
        self.status.pack(fill="x", side="bottom", padx=20)

    def _fit_scroll(self):
        """내용이 화면보다 짧으면 스크롤할 것이 없어야 한다."""
        try:
            self.cv.update_idletasks()
            h = self.cv.winfo_height()
            need = self.cv.bbox("all")
            if not need:
                return
            self.cv.configure(
                scrollregion=(0, 0, self.cv.winfo_width(),
                              max(h, need[3])))
        except Exception:                                   # noqa: BLE001
            pass

    # ---------------------------------------------------------------- 화면 테마
    def _skin_box(self, p, s):
        """화면 테마 (리소스팩, skins/). 고르면 저장하고, 지금 것과 다르면 '다시 켜서 적용' 을 띄운다.

        고를 것이 기본 하나뿐이면(다 그린 테마가 아직 없으면) 칸을 안 그린다.
        """
        self.skin_rows = {}
        items = skins.choices()
        if len(items) < 2:
            return
        box = tk.Frame(p, bg=U.BG)
        box.pack(fill="x", pady=(12, 0))
        tk.Label(box, text="화면 테마", bg=U.BG, fg=U.FG, font=U.FONT_B,
                 anchor="w").pack(fill="x")
        tk.Label(box, text="창과 배틀 화면을 그 세대 게임처럼 그립니다. 바꾸면 프로그램을 다시 켜서 적용합니다.",
                 bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w", justify="left",
                 wraplength=W - 60).pack(fill="x")
        grid = tk.Frame(box, bg=U.BG)
        grid.pack(fill="x", pady=(6, 0))
        self.skin_pick = s.get("skin") if skins.usable(s.get("skin")) else skins.DEFAULT
        for i, sk in enumerate(items):
            cell = tk.Frame(grid, bg=U.BG2, highlightthickness=2, highlightbackground=U.LINE,
                            cursor="hand2")
            cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0 if i % 2 == 0 else 4, 0), pady=(0, 4))
            name = tk.Label(cell, text=sk.name, bg=U.BG2, fg=U.FG, font=U.FONT_B, anchor="w",
                            cursor="hand2")
            name.pack(fill="x", padx=10, pady=(6, 0))
            era = tk.Label(cell, text=sk.era, bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS, anchor="w",
                           cursor="hand2")
            era.pack(fill="x", padx=10, pady=(0, 6))
            for w in (cell, name, era):
                w.bind("<Button-1>", lambda _e, k=sk.key: self._pick_skin(k))
            self.skin_rows[sk.key] = (cell, name, era)
        grid.columnconfigure(0, weight=1, uniform="skin")
        grid.columnconfigure(1, weight=1, uniform="skin")
        self.skin_apply = tk.Frame(box, bg=U.BG)
        self.skin_apply_note = tk.Label(self.skin_apply, text="", bg=U.BG, fg=U.ACCENT_TEXT,
                                        font=U.FONT_S, anchor="w")
        self.skin_apply_note.pack(side="left")
        U.PushButton(self.skin_apply, "다시 켜서 적용", self._restart_for_skin,
                     height=30, font=U.FONT_S).pack(side="right")
        self._paint_skin()

    def _pick_skin(self, key):
        if key == self.skin_pick:
            return
        self.skin_pick = key
        self._set("skin", key)
        self._paint_skin()

    def _paint_skin(self):
        for key, (cell, name, era) in self.skin_rows.items():
            on = key == self.skin_pick
            bg = U.ACCENT_SOFT if on else U.BG2
            cell.configure(bg=bg, highlightbackground=U.ACCENT if on else U.LINE)
            name.configure(bg=bg, fg=U.ACCENT if on else U.FG)
            era.configure(bg=bg)
        if self.skin_pick != skins.active():
            self.skin_apply_note.configure(
                text="'%s' 테마는 다시 켜면 적용됩니다." % skins.BY_KEY[self.skin_pick].name)
            self.skin_apply.pack(fill="x", pady=(4, 0))
        else:
            self.skin_apply.pack_forget()

    # ---------------------------------------------------------------- 글자 크기 (2.0)
    def _text_box(self, p, s):
        """글자 크기 - 보통 · 크게 · 아주 크게 (ui_common.TEXT_SIZES). 칸마다 그 크기로 견본을 적는다.

        화면 테마처럼 켤 때 한 번 정해지므로, 고르면 저장하고 지금 것과 다르면 '다시 켜서 적용' 을 띄운다.
        """
        self.text_pick = U.text_size_of(s)
        self.text_rows = {}
        box = tk.Frame(p, bg=U.BG)
        box.pack(fill="x", pady=(12, 0))
        tk.Label(box, text="글자 크기", bg=U.BG, fg=U.FG, font=U.FONT_B,
                 anchor="w").pack(fill="x")
        tk.Label(box, text="창과 메뉴의 글자를 키웁니다. 글자가 든 칸도 같이 커집니다. 바꾸면 프로그램을 다시 켜서 "
                           "적용합니다.", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w", justify="left",
                 wraplength=W - 60).pack(fill="x")
        grid = tk.Frame(box, bg=U.BG)
        grid.pack(fill="x", pady=(6, 0))
        for i, (name, _k) in enumerate(U.TEXT_SIZES):
            cell = tk.Frame(grid, bg=U.BG2, highlightthickness=2, highlightbackground=U.LINE, cursor="hand2")
            cell.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 4, 0))
            # 견본은 **그 크기 그대로** - 지금 크기에서 몇 배가 아니라, 다시 켜면 보일 본문 크기다
            sample = tk.Label(cell, text="가나다", bg=U.BG2, fg=U.FG, cursor="hand2",
                              font=(U.FAMILY, U.text_pt(i)))
            sample.pack(pady=(6, 0))
            lab = tk.Label(cell, text=name, bg=U.BG2, fg=U.FG_DIM, font=U.FONT_XS, cursor="hand2")
            lab.pack(pady=(0, 6))
            for w in (cell, sample, lab):
                w.bind("<Button-1>", lambda _e, n=i: self._pick_text(n))
            self.text_rows[i] = (cell, sample, lab)
            grid.columnconfigure(i, weight=1, uniform="text")
        self.text_apply = tk.Frame(box, bg=U.BG)
        tk.Label(self.text_apply, text="글자 크기는 다시 켜면 적용됩니다.", bg=U.BG, fg=U.ACCENT_TEXT,
                 font=U.FONT_S, anchor="w").pack(side="left")
        U.PushButton(self.text_apply, "다시 켜서 적용", self._restart_for_skin,
                     height=30, font=U.FONT_S).pack(side="right")
        self._paint_text()

    def _pick_text(self, level):
        if level == self.text_pick:
            return
        self.text_pick = level
        self._set("textSize", level)
        self._paint_text()

    def _paint_text(self):
        for i, (cell, sample, lab) in self.text_rows.items():
            on = i == self.text_pick
            bg = U.ACCENT_SOFT if on else U.BG2
            cell.configure(bg=bg, highlightbackground=U.ACCENT if on else U.LINE)
            sample.configure(bg=bg, fg=U.ACCENT if on else U.FG)
            lab.configure(bg=bg)
        if self.text_pick != U.TEXT_SIZE:
            self.text_apply.pack(fill="x", pady=(4, 0))
        else:
            self.text_apply.pack_forget()

    def _restart_for_skin(self):
        if not self.app.restart():
            self.status_say("다시 켜지 못했습니다. 프로그램을 직접 껐다 켜 주세요.")

    def status_say(self, text):
        try:
            U.set_status(self.status, text, U.DANGER)
        except Exception:                                   # noqa: BLE001
            pass

    def _checks(self, p, s):
        box = tk.Frame(p, bg=U.BG)
        box.pack(fill="x", pady=(16, 0))
        self.names = tk.BooleanVar(value=bool(s.get("showNames")))
        self.grass = tk.BooleanVar(value=bool(s.get("showGrass", True)))
        self.notif = tk.BooleanVar(value=bool(s.get("notifyImportant", True)))
        self.drag = tk.BooleanVar(value=bool(s.get("petDrag", False)))
        self.behind = tk.BooleanVar(value=bool(s.get("petBehind", False)))
        self.fr_note = tk.BooleanVar(value=bool(s.get("friendlyNotify", True)))
        self.fr_auto = tk.BooleanVar(value=bool(s.get("friendlyAuto", False)))
        self.cl_note = tk.BooleanVar(value=bool(s.get("championNotify", True)))
        self.cl_ask = tk.BooleanVar(value=s.get("championAsk", True) is not False)
        self.arche_title = tk.BooleanVar(value=bool(s.get("archeTitle", True)))
        self.events = tk.BooleanVar(value=bool(s.get("eventPopups", True)))
        # **알림은 셋만 띄운다** - 새 버전, 친구 요청, 게시판 댓글(1.9.0). 게임 안에서
        # 벌어지는 일(잡았다, 레벨이 올랐다)은 이걸 켜도 안 띄운다.
        # 바탕화면에서 눈으로 보이는 것으로 충분하고, 그런 것까지 화면
        # 구석에서 튀어나오면 하던 일을 방해한다 (app.toast 를 보라).
        #
        # 손잡이마다 하는 일이 다르다. 이름표는 이름표 창을 붙이거나 떼야
        # 하고, 풀숲은 야생 폴링을 켜고 끄고, 알림은 저장만 하면 된다.
        # 그래서 누를 때 무엇을 부를지도 같이 적는다.
        for var, label, key, note, how in self._with_sound(self._with_hide(self._with_garden(self._with_pond((
                (self.names, "이름표 보이기", "showNames",
                 "포켓몬 위에 이름과 레벨을 띄웁니다.", self._toggle),
                # 도트는 누를 때마다 설정을 본다 (overlay.Pet.can_drag). 그래서
                # 저장만 하면 지금 떠 있는 포켓몬에도 바로 통한다.
                (self.drag, "포켓몬 들어서 옮기기", "petDrag",
                 "켜면 포켓몬과 알을 마우스로 누른 채 끌어서 원하는 자리에 "
                 "내려놓을 수 있습니다. 돌아다닐 영역 안에서만 옮겨지고, 포켓몬은 "
                 "내려놓으면 잠깐 서 있다가 다시 걸어다닙니다. 야생 포켓몬과 배틀 "
                 "중인 포켓몬은 옮길 수 없습니다.", self._toggle_plain),
                # 다른 창 뒤로 (2.5.0, 게시판 #533) - 떠 있는 창에 바로 건다 (overlay.apply_behind)
                (self.behind, "포켓몬을 다른 창 뒤로", "petBehind",
                 "켜면 포켓몬 · 알 · 이름표가 다른 프로그램 창을 가리지 않고 그 뒤에서 돌아다닙니다. 바탕화면이 보이는 자리에서는 그대로 보입니다. 풀숲과 배틀 연출은 그대로 맨 위에 뜹니다.", self._toggle_behind),
                (self.grass, "풀숲 띄우기", "showGrass",
                 "끄면 야생이 돋지 않습니다. 데려온 포켓몬은 그대로"
                 " 걸어다닙니다.", self._toggle_grass),
                # 이벤트 화면 (2.5.7, 게시판 #839 · #843 · #846 - 업무 중에 이벤트 창 · 단서가 화면을 가린다)
                (self.events, "이벤트 화면 띄우기", "eventPopups",
                 "끄면 아르케 이벤트의 바탕화면 현상(안농 글자 · 별 · 유물 등)과 올림픽 중계 · 말풍선이 뜨지 않고, 아르케 일지도 "
                 "저절로 열리지 않습니다. 아르케 단서는 일지의 '내가 본 것' 에 그대로 적히고, 봉인이 풀리면 트레이 메뉴의 "
                 "'아르케의 일지' 에 표시됩니다. 놓친 올림픽 중계는 올림픽 창에서 다시 볼 수 있습니다.", self._toggle_events),
                (self.notif, "새 버전·친구 요청·게시판 댓글 알림", "notifyImportant",
                 "화면에 자국이 안 남는 이 셋만 알립니다. 게시판은 내 글에 댓글이,"
                 " 내 댓글에 답글이 달렸을 때입니다. 잡았다·레벨업 같은 것은"
                 " 띄우지 않습니다.", self._toggle_plain),
                # 길드 친선전 (1.10.3). 친선전 자체는 길드 채팅에서 한다 (/친선전) - 여기는
                # 채팅을 안 보고 있을 때 화면 구석에 알릴지만 정한다 (ui_spectate.Friendly).
                (self.fr_note, "길드 친선전 알림", "friendlyNotify",
                 "길드원이 친선전 상대를 구하거나 친선전이 열리면 화면 오른쪽 아래에 "
                 "잠깐 알립니다. 길드 채팅을 보고 있을 때는 띄우지 않습니다 "
                 "(채팅에 카드가 놓입니다).", self._toggle_plain),
                (self.fr_auto, "길드 친선전 바로 관전하기", "friendlyAuto",
                 "길드 친선전이 열리면 묻지 않고 바탕화면에서 바로 관전합니다.",
                 self._toggle_plain),
                # 챔피언리그 - 독도 (관장 256곳을 다 이긴 사람끼리). 리그 자체는 관장 지도의 독도에서 한다.
                (self.cl_note, "독도 챔피언리그 알림", "championNotify",
                 "관장을 전부 이긴 참가자가 독도에서 상대를 기다리면 화면 오른쪽 아래에 잠깐 알립니다 ([도전] 을 누르면 "
                 "바로 붙습니다). 독도 창을 보고 있거나 배틀 · 구경 중일 때는 띄우지 않습니다.", self._toggle_plain),
                # 독도 도전 받기 (12/13 게시판 - 업무 중에 도전 창이 계속 떴다)
                (self.cl_ask, "독도 도전 받기", "championAsk",
                 "끄면 다른 참가자가 독도에서 직접 도전해도 묻는 창이 뜨지 않고 저절로 거절합니다. 도전한 사람에게는 "
                 "'상대가 지금 독도 도전을 받지 않습니다' 라고 나옵니다. [상대 찾기] 로 기다리다 붙거나 내가 도전하는 것은 "
                 "그대로 됩니다.", self._toggle_champion_ask),
                # 아르케의 여섯 봉인 (2.4.0). 윈도우에서만 돈다 (맥은 일지에 적는다).
                (self.arche_title, "브라우저 단서 찾기 (아르케)", "archeTitle",
                 "아르케 이벤트 동안, 윈도우에서 맨 앞에 있는 창의 제목만 3초마다 확인해 이벤트 단서와 "
                 "맞는지 봅니다. 주소 · 방문 기록 · 페이지 내용은 읽지 않고, 제목은 저장하거나 보내지 "
                 "않습니다 (단서와 맞을 때만 그 말을 서버에 보냅니다).", self._toggle_plain)))))):
            sub = key == "hideSeek"           # 풀숲 띄우기의 하위 칸 - 들여 쓰고, 풀숲을 끄면 죽는다 (_paint_hide)
            c = tk.Checkbutton(
                box, text=label, variable=var, bg=U.BG, fg=U.FG,
                selectcolor=U.INK, activebackground=U.BG,
                activeforeground=U.FG, font=U.FONT_S, anchor="w",
                highlightthickness=0, bd=0,
                command=(lambda k=key, v=var, f=how: f(k, v)))
            c.pack(fill="x", padx=(22 if sub else 0, 0))
            lbl = tk.Label(box, text=note, bg=U.BG, fg=U.FG_FAINT,
                           font=U.FONT_XS, anchor="w", justify="left",
                           wraplength=W - 60)
            lbl.pack(fill="x", padx=(44 if sub else 22, 0), pady=(0, 6))
            if sub:
                self.hide_check = c
                self._paint_hide()
            # 긴 설명은 상수 폭으로는 스크롤바 옆에서 끝이 잘린다 (_catch_row)
            U.wrap_to_width(lbl)
        self._area_row(box, s)
        self._win_screen_row(box)
        self._catch_row(box, s)
        self._zoom_row(box, s)
        self._boss_row(box, s)
        self._autostart_row(box)

    def _area_row(self, box, s):
        """돌아다닐 영역. 화면에 직접 그린다 (트레이 메뉴에도 같은 것이 있다)."""
        tk.Label(box, text="돌아다닐 영역", bg=U.BG, fg=U.FG, font=U.FONT_S,
                 anchor="w").pack(fill="x", pady=(10, 2))
        self.area_note = tk.Label(box, text=self._area_text(s), bg=U.BG,
                                  fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                                  justify="left", wraplength=W - 60)
        self.area_note.pack(fill="x", padx=(0, 0), pady=(0, 6))
        row = tk.Frame(box, bg=U.BG)
        row.pack(fill="x", pady=(0, 6))
        U.ghost_button(row, "화면에 그리기", self._pick_area, height=30).pack(side="left")
        U.ghost_button(row, "기본 자리로", self._clear_area, height=30).pack(
            side="left", padx=(8, 0))
        # 모니터가 둘 이상이면 화면을 통째로 고르는 단추 (1.9.1). 한 대면 없다.
        get = getattr(self.app, "screen_choices", None)
        self.screen_btns = []
        choices = list(get()) if get else []
        if choices:
            row2 = tk.Frame(box, bg=U.BG)
            row2.pack(fill="x", pady=(0, 6))
            for i, (name, rect) in enumerate(choices):
                b = U.ghost_button(row2, "%s 전체" % name,
                                   (lambda r, n: lambda: self._pick_screen(r, n))(rect, name),
                                   height=30)
                b.pack(side="left", padx=(0 if i == 0 else 8, 0))
                self.screen_btns.append((name, rect, b))

    WIN_SCREEN_NOTE = ("포스크탑 창(관리 · 설정 · 관장 · 배틀 등)이 뜰 모니터입니다. '포켓몬이 돌아다니는 화면' 이면 "
                       "돌아다닐 영역을 다른 모니터로 옮길 때 창도 따라갑니다. 이미 떠 있는 창은 그대로 두고, 다음에 "
                       "여는 창부터 그 화면에 뜹니다.")

    def _win_screen_row(self, box):
        """창을 띄울 화면 (게시판 #1060, 듀얼 모니터). 모니터가 한 대면 안 그린다 (고를 것이 없다)."""
        get = getattr(self.app, "win_screen_choices", None)
        self.win_screen = None
        self.win_screen_options = list(get()) if get else []
        if not self.win_screen_options:
            return
        tk.Label(box, text="창을 띄울 화면", bg=U.BG, fg=U.FG, font=U.FONT_S,
                 anchor="w").pack(fill="x", pady=(4, 0))
        self.win_screen = tk.StringVar(value=self.app.win_screen_now())
        for value, label in self.win_screen_options:
            tk.Radiobutton(
                box, text=label, value=value, variable=self.win_screen,
                bg=U.BG, fg=U.FG, selectcolor=U.INK, activebackground=U.BG,
                activeforeground=U.FG, font=U.FONT_S, anchor="w",
                highlightthickness=0, bd=0,
                command=self._set_win_screen).pack(fill="x", padx=(22, 0))
        note = tk.Label(box, text=self.WIN_SCREEN_NOTE, bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                        justify="left", wraplength=W - 60)
        note.pack(fill="x", padx=(22, 0), pady=(0, 6))
        U.wrap_to_width(note)

    def _set_win_screen(self):
        value = self.win_screen.get()
        self.app.set_win_screen(value)
        name = dict(self.win_screen_options).get(value, "주 화면")
        U.set_status(self.status, "다음에 여는 창부터 %s에 뜹니다." % name, U.GOOD)

    def _area_text(self, s):
        rect = s.get("areaRect")
        if rect and len(rect) == 4:
            return ("직접 그린 영역 · %d x %d (왼쪽 위 %d, %d)"
                    % (abs(rect[2] - rect[0]), abs(rect[3] - rect[1]), rect[0], rect[1]))
        return ("화면 오른쪽 아래 %d x %d. '화면에 그리기' 로 원하는 자리를 끌어서 "
                "정할 수 있습니다." % (min(s["areaW"], 100000), min(s["areaH"], 100000)))

    def _pick_area(self):
        self.app.pick_area()
        self._paint_area()

    def _pick_screen(self, rect, name):
        self.app.set_area_screen(rect, name)
        self._paint_area()
        U.set_status(self.status, "영역을 %s 전체로 정했습니다." % name, U.GOOD)

    def _clear_area(self):
        self.app.set_area_rect(None)
        self._paint_area()
        U.set_status(self.status, "영역을 화면 오른쪽 아래로 되돌렸습니다.", U.GOOD)

    def _paint_area(self):
        try:
            self.area_note.configure(text=self._area_text(self.app.settings))
        except tk.TclError:
            pass

    CATCH_CHOICES = (("new", "아직 안 잡은 포켓몬만"),
                     ("always", "항상"),
                     ("off", "끄기 (늘 끝까지 싸운다)"),
                     ("pick", "안 잡은 포켓몬 + 고른 포켓몬"))

    def _catch_row(self, box, s):
        """야생 배틀의 잡기 모드 (desktop_battle 맨 위 설명)."""
        tk.Label(box, text="야생 배틀에서 잡기 좋게 싸우기", bg=U.BG, fg=U.FG,
                 font=U.FONT_S, anchor="w").pack(fill="x", pady=(4, 0))
        self.catch = tk.StringVar(value=config.catch_mode(s))
        for value, label in self.CATCH_CHOICES:
            tk.Radiobutton(
                box, text=label, value=value, variable=self.catch,
                bg=U.BG, fg=U.FG, selectcolor=U.INK, activebackground=U.BG,
                activeforeground=U.FG, font=U.FONT_S, anchor="w",
                highlightthickness=0, bd=0,
                command=self._set_catch).pack(fill="x", padx=(22, 0))
        # '안 잡은 포켓몬 + 고른 포켓몬' 의 고를 단추와 몇 종 골랐는지 (ui_catch_pick). 다른 것을 골라도 단추는 둔다 -
        # 미리 골라 두고 나중에 바꿀 수 있게.
        row = tk.Frame(box, bg=U.BG)
        row.pack(fill="x", padx=(44, 0), pady=(2, 2))
        U.ghost_button(row, "고르기…", self._open_catch_pick, height=28).pack(side="left")
        self.catch_pick_note = tk.Label(row, text=self._catch_pick_text(), bg=U.BG,
                                        fg=U.FG_DIM, font=U.FONT_XS, anchor="w")
        self.catch_pick_note.pack(side="left", padx=(10, 0))
        note = tk.Label(box, text="체력을 조금 남기고 멈춰서 볼을 던질 틈을 줍니다. "
                                  "10초 안에 안 던지거나 야생 포켓몬을 왼쪽 클릭하면 "
                                  "끝까지 싸웁니다. 색이 다른 포켓몬은 잡은 적이 있거나 "
                                  "고르지 않았어도 이렇게 합니다.",
                        bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                        justify="left", wraplength=W - 60)
        note.pack(fill="x", padx=(22, 0), pady=(0, 6))
        # 다른 설명보다 길어서 상수 폭(W-60)으로는 스크롤바 옆에서 끝이 잘렸다
        U.wrap_to_width(note)

    def _set_catch(self):
        self._set("catchMode", config.catch_mode({"catchMode": self.catch.get()}))
        self._repaint_pick_window()

    def _catch_pick_text(self):
        n = len(config.catch_pick(self.app.settings))
        return "고른 포켓몬 %d종" % n if n else "아직 고른 포켓몬이 없습니다"

    def _paint_catch_pick(self):
        try:
            self.catch_pick_note.configure(text=self._catch_pick_text())
        except (tk.TclError, AttributeError):
            pass

    def _repaint_pick_window(self):
        """열려 있는 고르는 창의 안내 글(지금 모드에 따라 다르다)과 고른 수를 다시 칠한다."""
        w = getattr(self.app, "catch_pick_window", None)
        if w is not None and w.alive():
            w.repaint()

    def _open_catch_pick(self):
        from . import ui_catch_pick              # 단추를 누를 때만 부른다
        ui_catch_pick.open_window(self.app)

    # ---------------- 긴급 숨기기 단축키 (1.10.3) ----------------
    def _zoom_row(self, box, s):
        """배틀 창(관장·레이드·실시간)의 크기. 창을 끌어서 바꾸고(battle_zoom), 여기서는 그것을 알려
        주고 기본 크기로 되돌린다 - 끌어서 바꿀 수 있다는 것을 모르면 없는 기능이다."""
        tk.Label(box, text="배틀 창 크기", bg=U.BG, fg=U.FG,
                 font=U.FONT_S, anchor="w").pack(fill="x", pady=(10, 2))
        note = tk.Label(box, text="관장·레이드·실시간 배틀 창은 다른 창처럼 가장자리를 끌어서 크기를 "
                                  "바꿀 수 있습니다. 창을 키우면 장면과 글자가 함께 커지고, 줄이면 "
                                  "작아집니다. 바꾼 크기는 기억해서 다음 배틀도 그 크기로 뜹니다.",
                        bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                        justify="left", wraplength=W - 60)
        note.pack(fill="x", pady=(0, 4))
        U.wrap_to_width(note)
        row = tk.Frame(box, bg=U.BG)
        row.pack(fill="x", pady=(0, 6))
        self.zoom_btn = U.ghost_button(row, "기본 크기로", self._reset_zoom, height=30)
        self.zoom_btn.pack(side="left")
        self.zoom_msg = tk.Label(row, text="", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS, anchor="w")
        self.zoom_msg.pack(side="left", padx=(10, 0))
        self._paint_zoom()

    def _paint_zoom(self):
        kept = bool(self.app.settings.get("battleSize"))
        try:
            self.zoom_btn.configure(state="normal" if kept else "disabled")
            self.zoom_msg.configure(text="" if kept else "지금 기본 크기입니다.")
        except tk.TclError:
            pass

    def _reset_zoom(self):
        from . import battle_zoom as ZOOM
        ZOOM.forget(self.app)
        self._paint_zoom()
        try:
            self.zoom_msg.configure(text="다음 배틀 창부터 기본 크기로 뜹니다.")
        except tk.TclError:
            pass

    def _boss_row(self, box, s):
        """다른 프로그램을 쓰는 중에도 먹는 단축키 하나 (hotkey.py). **기본은 '쓰지 않음'.**

        아무 조합이나 받지 않고 몇 가지 가운데 고르게 한다 - 등록한 조합은 다른 프로그램에
        가지 않아서, 흔히 쓰는 조합을 고르면 그 프로그램에서 그 키가 안 먹는다.
        """
        from . import hotkey as HOTKEY
        self.boss = None
        if not HOTKEY.supported():
            return
        tk.Label(box, text="긴급 숨기기 단축키", bg=U.BG, fg=U.FG,
                 font=U.FONT_S, anchor="w").pack(fill="x", pady=(4, 0))
        self.boss = tk.StringVar(value=HOTKEY.clean(s.get("bossKey")))
        self.boss_buttons = {}
        for value, label in HOTKEY.choices():
            rb = tk.Radiobutton(
                box, text=label, value=value, variable=self.boss,
                bg=U.BG, fg=U.FG, selectcolor=U.INK, activebackground=U.BG,
                activeforeground=U.FG, font=U.FONT_S, anchor="w",
                highlightthickness=0, bd=0, command=self._set_boss)
            rb.pack(fill="x", padx=(22, 0))
            self.boss_buttons[value] = rb
        note = tk.Label(box, text="누르면 바탕화면의 포켓몬과 포스크탑 창, 배틀 창이 한 번에 사라지고, "
                                  "다시 누르면 그대로 돌아옵니다. 다른 프로그램을 쓰는 중에도 먹습니다. "
                                  "숨긴 동안에도 게임은 그대로 진행됩니다. 단축키 없이도 트레이 메뉴의 "
                                  "'모두 숨기기' 로 같은 일을 할 수 있습니다.",
                        bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w",
                        justify="left", wraplength=W - 60)
        note.pack(fill="x", padx=(22, 0))
        U.wrap_to_width(note)
        # 등록하지 못했을 때의 까닭 (다른 프로그램이 이미 쓰는 조합 ...). 평소에는 비어 있다.
        self.boss_msg = tk.Label(box, text=getattr(self.app, "boss_key_error", "") or "", bg=U.BG,
                                 fg=U.DANGER, font=U.FONT_XS, anchor="w", justify="left",
                                 wraplength=W - 60)
        self.boss_msg.pack(fill="x", padx=(22, 0), pady=(0, 6))
        U.wrap_to_width(self.boss_msg)

    def _set_boss(self):
        """고른 조합을 등록한다. 못 하면 까닭을 적고 '쓰지 않음' 으로 되돌린다."""
        want = self.boss.get()
        ok, why = self.app.apply_boss_key(want)
        if not ok:
            # 안 되는 조합을 설정에 남겨 두면 켤 때마다 실패한다. 고르기 전(쓰지 않음)으로 돌린다.
            self.app.apply_boss_key("")
            self.boss.set("")
        try:
            self.boss_msg.configure(text="" if ok else natural(why))
        except tk.TclError:
            pass

    def show_boss(self):
        """지금 설정대로 표시를 맞춘다 ('기본값으로' 뒤에)."""
        if self.boss is not None:
            from . import hotkey as HOTKEY
            self.boss.set(HOTKEY.clean(self.app.settings.get("bossKey")))
            try:
                self.boss_msg.configure(text="")
            except tk.TclError:
                pass

    def show_grass(self):
        """지금 설정대로 표시를 맞춘다.

        트레이 메뉴에서 껐다 켰을 때 app 이 불러 준다. 이게 없으면 설정
        탭이 옛 표시를 들고 있다가, 거기서 누를 때 정반대로 동작한다
        (부팅 손잡이도 같은 이유로 show_autostart 를 둔다).
        """
        self.grass.set(bool(self.app.settings.get("showGrass", True)))
        self._paint_hide()

    # 숨바꼭질 (시즌 7) - '풀숲 띄우기' 의 하위 칸. 낚시터 · 텃밭 줄 다음에 들여 써서 (풀숲 바로 아래는 낚시터 자리다 -
    # 낚시 · 텃밭이 먼저 그 자리를 잡았다). 시즌 7 이 열렸을 때만 (WildController.hide_open).
    HIDE_LABEL = "숨바꼭질"
    HIDE_NOTE = ("가끔 풀숲 대신 야생 포켓몬이 창 뒤 · 작업표시줄 뒤 · 바탕화면 가장자리에 반쯤 숨어 있습니다. 찾아서 누르면 "
                 "숨겨진 특성이 잘 나오는 만남이 됩니다. 소리 · 알림은 없고, 일하는 창을 덮지 않습니다. 풀숲 띄우기를 끄면 "
                 "같이 꺼집니다.")

    def _with_hide(self, rows):
        """손잡이 목록에 '숨바꼭질' 을 끼운다 (열렸을 때만) - 텃밭 · 낚시터 · 풀숲 줄 다음. 화면 테마도 이것을 쓴다."""
        rows = list(rows)
        wild = getattr(self.app, "wild", None)
        if wild is None or not getattr(wild, "hide_open", lambda: False)():
            return rows
        self.hide = tk.BooleanVar(value=config.hide_pref(self.app.settings))
        at = max([i + 1 for i, r in enumerate(rows) if r[2] in ("showGrass", "showPond", "showGarden")]
                 or [len(rows)])
        rows.insert(at,(self.hide, self.HIDE_LABEL, "hideSeek", self.HIDE_NOTE, self._toggle_hide))
        return rows

    def hide_alive(self):
        """하위 칸을 누를 수 있나 - 풀숲 띄우기가 켜져 있을 때만."""
        return bool(self.app.settings.get("showGrass", True))

    def _paint_hide(self):
        c = getattr(self, "hide_check", None)
        if c is None:
            return
        try:
            c.configure(state="normal" if self.hide_alive() else "disabled")
        except tk.TclError:
            pass

    def show_hide(self):
        """트레이에서 숨바꼭질을 켜고 껐을 때 표시를 맞춘다 (show_grass 와 같은 까닭)."""
        v = getattr(self, "hide", None)
        if v is not None:
            v.set(config.hide_pref(self.app.settings))
        self._paint_hide()

    # 낚시 (시즌 7) - 서버가 낚시를 열었고 이 PC 에서 낡은낚싯대로 연못을 한 번이라도 꺼냈을 때만 '풀숲 띄우기' 바로
    # 아래에 (처음에는 가방의 도구로만 꺼낸다 - config.pond_used)
    POND_LABEL = "낚시터 보이기"
    POND_NOTE = ("가방의 낡은낚싯대로 꺼낸 작은 연못을 바탕화면에 둡니다. 눌러서 찌를 던져 두면 가끔 입질이 오고, 누른 채 "
                 "끌면 옮겨집니다. 끄면 연못을 넣어 두고, 던져 둔 줄은 거둡니다 (단 미끼는 돌려받습니다).")

    SOUND_LABEL = "알림 소리"
    SOUND_NOTE = ("켜면 풀숲이 돋거나, 낚시에 입질이 오거나, 시간의 균열 집결이 다가올 때 '띠링' 하고 한 번 울립니다. 소리 크기는 "
                  "컴퓨터의 소리 크기를 따릅니다. 긴급 숨기기 중에는 울리지 않습니다 (윈도우는 전체 화면 앱 · 발표 중에도).")

    def _with_sound(self, rows):
        """손잡이 목록에 '알림 소리' 를 끼운다 (2.7.6, 게시판 #1366 - 알림 줄 바로 위). 화면 테마도 이것을 쓴다."""
        rows = list(rows)
        self.sound = tk.BooleanVar(value=chime.on(self.app.settings))
        at = next((i for i, r in enumerate(rows) if r[2] == "notifyImportant"), len(rows))
        rows.insert(at, (self.sound, self.SOUND_LABEL, "alertSound", self.SOUND_NOTE, self._toggle_sound))
        return rows

    def _toggle_sound(self, key, var):
        """켜면 어떤 소리인지 바로 한 번 들려준다."""
        self._toggle_plain(key, var)
        if var.get():
            chime.play()

    def _with_pond(self, rows):
        """손잡이 목록에 '낚시터 보이기' 를 끼운다 (낚시가 열렸고 연못을 한 번 꺼낸 뒤에만). 화면 테마도 이것을 쓴다."""
        rows = list(rows)
        fz = getattr(self.app, "fishing", None)
        if fz is None or not getattr(fz, "open", False) or not config.pond_used(self.app.settings):
            return rows
        self.pond = tk.BooleanVar(value=config.show_pond(self.app.settings))
        at = next((i + 1 for i, r in enumerate(rows) if r[2] == "showGrass"), len(rows))
        rows.insert(at, (self.pond, self.POND_LABEL, "showPond", self.POND_NOTE, self._toggle_pond))
        return rows

    def show_pond(self):
        """트레이에서 낚시터를 켜고 껐을 때 표시를 맞춘다 (show_grass 와 같은 까닭)."""
        v = getattr(self, "pond", None)
        if v is not None:
            v.set(config.show_pond(self.app.settings))

    # 열매 텃밭 (시즌 7) - 서버가 텃밭을 열었고 이 PC 에서 물뿌리개로 화단을 한 번이라도 꺼냈을 때만 '낚시터 보이기'
    # 바로 아래에 (없으면 '풀숲 띄우기' 아래 - config.garden_used)
    GARDEN_LABEL = "텃밭 보이기"
    GARDEN_NOTE = ("가방의 고라파덕물뿌리개로 꺼낸 화단(화분 셋)을 바탕화면에 둡니다. 지닌 열매를 심으면 몇 시간에 걸쳐 "
                   "자라고, 단계마다 물을 주면 더 많이 거둡니다. 누른 채 끌면 옮겨집니다. 꺼도 화분은 그대로 자랍니다.")

    def _with_garden(self, rows):
        """손잡이 목록에 '텃밭 보이기' 를 끼운다 (텃밭이 열렸고 화단을 한 번 꺼낸 뒤에만). 화면 테마도 이것을 쓴다."""
        rows = list(rows)
        gd = getattr(self.app, "garden", None)
        if gd is None or not getattr(gd, "open", False) or not config.garden_used(self.app.settings):
            return rows
        self.garden = tk.BooleanVar(value=config.show_garden(self.app.settings))
        at = next((i + 1 for i, r in enumerate(rows) if r[2] == "showPond"),
                  next((i + 1 for i, r in enumerate(rows) if r[2] == "showGrass"), len(rows)))
        rows.insert(at, (self.garden, self.GARDEN_LABEL, "showGarden", self.GARDEN_NOTE, self._toggle_garden))
        return rows

    def show_garden(self):
        """트레이에서 텃밭을 켜고 껐을 때 표시를 맞춘다 (show_pond 와 같은 까닭)."""
        v = getattr(self, "garden", None)
        if v is not None:
            v.set(config.show_garden(self.app.settings))

    def _autostart_row(self, box):
        """컴퓨터 켤 때 같이 시작.

        다른 손잡이와 다르게 이건 **설정 파일 밖(레지스트리)** 을 건드린다.
        그래서 실패할 수도 있고, 우리가 켜 둔 것을 사용자가 작업 관리자에서
        꺼 버릴 수도 있다. 켜고 끄는 표시만 두면 "켰는데 왜 안 되지" 로
        끝나므로, **지금 진짜 어떤 상태인지**를 한 줄로 같이 보여준다.
        """
        st, msg = autostart.state()
        self.boot_var = tk.BooleanVar(value=st in ("on", "blocked"))
        tk.Checkbutton(
            box, text="컴퓨터 켤 때 같이 시작", variable=self.boot_var,
            bg=U.BG, fg=U.FG, selectcolor=U.INK, activebackground=U.BG,
            activeforeground=U.FG, font=U.FONT_S, anchor="w",
            highlightthickness=0, bd=0,
            state=("normal" if autostart.supported() else "disabled"),
            command=self._toggle_autostart).pack(fill="x")
        self.boot_note = tk.Label(box, text="", bg=U.BG, fg=U.FG_FAINT,
                                  font=U.FONT_XS, anchor="w", justify="left",
                                  wraplength=W - 60)
        self.boot_note.pack(fill="x", padx=(22, 0), pady=(0, 6))
        self._paint_autostart(st, msg)

    def show_autostart(self):
        """지금 상태를 다시 읽어 화면에 맞춘다.

        트레이에서 껐다 켰을 때 app 이 불러 준다. 이게 없으면 설정 탭이
        옛 표시를 그대로 들고 있다가, 거기서 누를 때 정반대로 동작한다.
        """
        st, msg = autostart.state()
        self.boot_var.set(st in ("on", "blocked"))
        self._paint_autostart(st, msg)

    def _paint_autostart(self, st, msg):
        # 막힌 것은 눈에 띄어야 한다. 나머지는 조용한 설명이면 된다.
        self.boot_note.configure(
            text=msg, fg=(U.DANGER if st == "blocked" else U.FG_FAINT))

    def _toggle_autostart(self):
        ok, msg = self.app.set_autostart(self.boot_var.get())
        # 실패했으면 표시를 되돌린다. 화면과 실제가 어긋나면 안 된다.
        self.show_autostart()
        U.set_status(self.status, msg.replace(chr(10), " "),
                     U.GOOD if ok else U.DANGER)

    # ---------------- 적용 ----------------
    def _save(self):
        config.save_settings(self.app.settings)

    def _set(self, key, value):
        self.app.settings[key] = value
        self._save()

    def _set_alpha(self, transparent):
        """투명도(0 = 그대로)를 받아 또렷한 정도로 적고, 떠 있는 도트에 바로 입힌다."""
        self.app.settings["petOpacity"] = max(config.PET_OPACITY_MIN, 100 - int(transparent))
        self._save()
        if self.app.overlay:
            self.app.overlay.apply_alpha()

    def _set_win_alpha(self, transparent):
        """창 투명도(0 = 그대로, 70 까지)를 받아 또렷한 정도로 적고, 떠 있는 창에 바로 입힌다."""
        from . import win_alpha
        self.app.settings["winOpacity"] = max(config.WIN_OPACITY_MIN, 100 - int(transparent))
        self._save()
        win_alpha.apply_all(self.app.root)

    def _set_size(self, px):
        # 크기는 도트를 다시 만들어야 해서 앱 쪽 경로를 그대로 쓴다.
        self.app.set_size(px)

    def _toggle(self, key, var):
        self.app.settings[key] = bool(var.get())
        self._save()
        if self.app.overlay:
            # 이름표 창만 붙이거나 뗀다 (app.toggle_names 와 같은 길).
            # 도트를 다시 만들면 배틀 중에 싸우던 도트까지 사라진다.
            self.app.overlay.apply_names()
        self.app.refresh_tray()

    def _toggle_plain(self, key, var):
        """설정 파일만 바꾸면 끝나는 것. 도트를 다시 만들지 않는다.

        refresh_visuals() 는 바탕화면의 도트를 전부 지우고 다시 만든다.
        알림 손잡이를 눌렀다고 포켓몬들이 한 번 깜빡일 이유가 없다.
        """
        self.app.settings[key] = bool(var.get())
        self._save()
        self.app.refresh_tray()

    def _toggle_champion_ask(self, key, var):
        """독도 도전 받기 (12/13). 설정 파일에 적고 서버에도 알린다 (서버가 건 사람에게 까닭을 돌려준다)."""
        self._toggle_plain(key, var)
        fn = getattr(self.app, "champion_ask_sync", None)
        if fn is not None:
            fn(bool(var.get()))

    def _toggle_events(self, key, var):
        """이벤트 화면 띄우기 (2.5.7). 끄면 지금 떠 있는 아르케 현상(별은 한 시간까지 떠 있다)도 치운다 - 단서는 일지에
        적고. 올림픽 중계 · 일지 저절로 열기는 다음 것부터 안 한다 (config.events_shown 을 그때그때 본다)."""
        self.app.settings[key] = bool(var.get())
        self._save()
        if not var.get():
            a = getattr(self.app, "arche", None)
            if a is not None and hasattr(a, "hide_shows"):
                a.hide_shows()
        self.app.refresh_tray()

    def _toggle_behind(self, key, var):
        """포켓몬을 다른 창 뒤로 (2.5.0). 저장하고 떠 있는 도트 · 이름표 · 알에 바로 건다 - 다시 만들지 않는다."""
        self.app.settings[key] = bool(var.get())
        self._save()
        ov = getattr(self.app, "overlay", None)
        if ov is not None and hasattr(ov, "apply_behind"):
            ov.apply_behind()
        self.app.refresh_tray()

    def _toggle_grass(self, _key, var):
        # 저장과 야생 폴링을 app 쪽에서 한 번에 한다. 여기서 설정만
        # 바꾸면 이미 돋아 있는 풀숲이 그대로 남고, 껐는데도 90초마다
        # 서버를 계속 두드린다.
        self.app.set_show_grass(var.get())
        self._paint_hide()                  # 하위 칸 '숨바꼭질' 은 풀숲을 따라 살고 죽는다

    def _toggle_hide(self, _key, var):
        # 저장하고 떠 있는 숨은 포켓몬을 맞춘다 (app.set_hide_seek - 트레이와 같은 길)
        self.app.set_hide_seek(var.get())

    def _toggle_pond(self, _key, var):
        # 저장하고 연못을 바로 세우거나 걷는다 (app.set_show_pond - 트레이 · 연못 메뉴와 같은 길)
        self.app.set_show_pond(var.get())

    def _toggle_garden(self, _key, var):
        # 저장하고 화단을 바로 세우거나 걷는다 (app.set_show_garden - 트레이 · 화단 메뉴와 같은 길)
        self.app.set_show_garden(var.get())

    def reset(self):
        # autostart 는 화면 취향이 아니라 **윈도우에 걸어 둔 등록**이다.
        # "기본값으로" 를 눌렀다고 부팅 목록에서 조용히 빠지면(혹은 조용히
        # 끼어들면) 어리둥절하다. 여기서는 건드리지 않는다.
        # lastRunVersion·updateSkipped 는 취향이 아니라 **기록**이다.
        # 지우면 "새로운 기능" 창이 다음 실행에 또 뜨고, 나중에 하겠다고
        # 한 판을 다시 물어본다.
        keep = {k: self.app.settings[k]
                for k in ("server", "lastBall", "autostart",
                          # 미끼 · 낚시 안내 · 텃밭 안내를 어디까지 했나도 기록이다 (lastBall 과 같다)
                          "lastBait", "pondHints", "gardenHints", "hideHints",
                          # 연못 · 화단을 가방의 도구로 꺼내 둔 것도 (취향이 아니라 바탕화면에 놓은 물건이다 - 지우면
                          # 꺼낸 연못이 사라지고 도구를 다시 써야 한다). 자리(pondPos · gardenPos)는 기본으로 돌아간다
                          "pondOut", "gardenOut",
                          "lastRunVersion", "updateSkipped",
                          # '고른 포켓몬만' 에서 고른 종은 하나씩 골라 모은 것이다 - 모드만 기본(new)으로 돌아가면
                          # 쓰이지 않는다. 지우면 다시 고르려고 1025종을 또 훑어야 한다.
                          "catchPick",
                          # 판매 제외 별표도 하나씩 골라 모은 것이다 (2.1.1)
                          "sellKeep",
                          # 어디까지 읽었는지도 기록이다 (지우면 '새 글' 표시가 다시 뜬다)
                          "noticeSeen", "patchSeen",
                          # 화면 테마는 다시 켜야 바뀐다 - 여기서 조용히 기본으로 돌리면 다음에
                          # 켤 때 영문도 모르게 테마가 바뀐다. 글자 크기도 같다.
                          "skin", "textSize")
                if k in self.app.settings}
        self.app.settings.clear()
        self.app.settings.update(dict(config.DEFAULTS))
        self.app.settings.update(keep)
        self._save()
        U.set_status(self.status, "기본값으로 되돌렸습니다. 창을 다시 열면"
                                  " 값이 보입니다.")
        self.app.set_size(self.app.settings["targetHeight"])
        if self.app.overlay:
            self.app.overlay.apply_alpha()      # 투명도도 그대로(100%)로
        from . import win_alpha
        # 창 투명도도 - 열려 있는 창이 비친 채로 남지 않게 (#566). 창을 못 훑으면 apply_all 이 그냥 넘어간다
        win_alpha.apply_all(getattr(self.app, "root", None))
        # 긴급 숨기기 단축키도 기본값(쓰지 않음)이 됐다 - 운영체제에 등록해 둔 것을 푼다
        fn = getattr(self.app, "apply_boss_key", None)
        if fn is not None:
            fn()
            self.show_boss()
        self._paint_area()          # 직접 그린 영역도 기본값으로 빠졌다
        if getattr(self, "win_screen", None) is not None:
            self.win_screen.set("main")     # 창을 띄울 화면도 주 화면으로 (#1060)
        # 풀숲은 **무조건 다시 맞춘다.** 위에서 설정 값이 이미 기본값으로
        # 바뀌어 있어서, set_show_grass 로 가면 "안 바뀌었다" 며 그냥
        # 돌아온다. 그러면 껐던 사람은 되돌렸는데도 풀숲이 안 돋는다.
        if self.app.wild:
            self.app.wild.set_enabled(self.app.settings.get("showGrass", True))
        fz = getattr(self.app, "fishing", None)
        if fz is not None:                      # 낚시터는 꺼내 둔 그대로(pondOut 은 남긴다) · 기본 자리로
            fz.set_visible(config.show_pond(self.app.settings))
            fz.reposition()
        gd = getattr(self.app, "garden", None)
        if gd is not None:                      # 텃밭도 꺼내 둔 그대로 · 기본 자리로
            gd.set_visible(config.show_garden(self.app.settings))
            gd.reposition()
        self.app.refresh_tray()
        self._paint_catch_pick()
        self._repaint_pick_window()

    # ---------------- 끝 ----------------
    def focus(self):
        if U.is_embedded(self.win):
            return          # 탭이면 허브가 앞으로 꺼내 준다
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
        except Exception:                                   # noqa: BLE001
            pass

    def close(self):
        try:
            self.win.destroy()
        except Exception:                                   # noqa: BLE001
            pass
        if getattr(self.app, "settings_win", None) is self:
            self.app.settings_win = None
