# -*- coding: utf-8 -*-
"""가방의 [지닌 포켓몬] 칸 (게시판 #1147).

도구를 지닌 포켓몬만 한 줄씩 모아 보여 주고, 줄마다 [벗기기] 로 그 도구를 가방에 넣는다.

    [도트] 리자몽  Lv.50  따라다님     [그림] 먹다남은음식 · 3마리                [벗기기]

## 왜

지닌 도구는 포켓몬 관리 창에서 한 마리씩 열어 봐야 보였고, 벗기는 것도 거기서만 됐다. 도구가 어디 갔는지
찾거나 같은 도구를 여럿이 지닌 것을 벗기려면 상자를 다 훑어야 했다. 여기서는 지닌 것만, **도구 이름 → 포켓몬**
차례로 세운다 - 같은 도구끼리 붙고, 둘 이상이 지닌 도구는 이름 옆에 'N마리' 가 붙는다. 찾기 칸은 도구 이름 ·
포켓몬 이름(별명 · 종 이름)을 다 본다.

## 가볍게

상자 전체(GET /api/pokemon - 800마리면 1MB 넘게)가 아니라 지닌 것만, 줄에 쓸 것만 받는다 (GET /api/pokemon/held).
줄은 먼저 그리고 도트 · 도구 그림은 뒤따라 붙인다 (작업 스레드에서 다 만들어 두고 Tk 에서는 감싸기만 한다).
이 칸을 다시 볼 때마다 조용히 다시 받는다 (BagTabs.on_shown) - 도구 칸 · 관리 창에서 지니게 하거나 벗겼을 수 있다.

## 옛 서버

앱이 먼저 나가고 서버가 뒤따라 올라간다. 그사이 옛 서버는 이 길을 모른다 (405 · 404) - 칸에
'서버 업데이트 뒤에 볼 수 있습니다.' 를 적는다. 도구 칸 · 기술머신 칸은 그대로 쓸 수 있다.

## 벗긴 뒤

서버는 포켓몬 관리 창의 '벗기기' 와 같은 길이다 (DELETE /api/pokemon/{pid}/hold). 그 줄만 빼고 (다시 받지 않는다),
가방 도구 칸은 바뀌었다고 적어 둔다 (app.bag_changed - 도구 칸으로 돌아가면 새 개수로 읽는다). 열린 포켓몬 관리 창은
그 포켓몬만 다시 받고 (refresh_some - ui_box.do_unhold 와 같다), 바탕화면도 맞춘다 (request_sync - 폼이 바뀔 수 있다).
여러 줄을 이어 눌러도 된다 - 창을 덮지 않고 누른 줄의 단추만 '넣는 중' 으로 바꾼다.

화면 테마(skins/<열쇠>/bag_held.py)는 _build 와 칠하는 자리(_show · _paint_count · _repaint · say)만 갈아 끼운다 -
받기 · 거르기 · 줄 세우기 · 벗기기는 여기 것을 그대로 쓴다.
"""
import time
import tkinter as tk

from PIL import ImageTk

from common import tint as T
from common.korean import natural

from . import box_filter
from . import item_icons
from . import skins
from . import sprite_cache, sprites
from . import ui_common as U
from . import ui_loading
from .ui_bag import ROW_BG, SEP, bag_title

ROW_H = U.h(36)              # 한 줄 높이 (도트 · 단추가 든다)
THUMB = 22                   # 도트 높이 (가방 '누구에게' 줄과 같다)
THUMB_MAX = (30, 32)         # 도트가 넘지 않을 크기 (옆으로 긴 종은 높이를 덜 채운다)
ICON_SIZES = (20, 22, 32)    # 도구 그림 크기 (줄은 20 · 22, 테마의 설명 칸 그림은 32). 작업 스레드에서 풀어 둔다
OLD_SERVER = "서버 업데이트 뒤에 볼 수 있습니다."
EMPTY = "도구를 지닌 포켓몬이 없습니다."
EMPTY_HINT = "도구 칸의 지닌 도구를 포켓몬에게 지니게 하면 여기에 모인다."


def fetch_held(api):
    """지닌 포켓몬 목록. 가짜 서버(검사)가 held_pokemon 을 안 갖췄으면 길을 직접 부른다."""
    fn = getattr(api, "held_pokemon", None)
    if fn is not None:
        return fn()
    return (api._call("GET", "/api/pokemon/held") or {}).get("pokemon") or []


def old_server(err):
    """이 길을 모르는 옛 서버의 답인가 (405 - 같은 꼴의 DELETE /api/pokemon/{pid} 에 걸린다, 또는 404)."""
    return getattr(err, "status", 0) in (404, 405)


def item_name(m):
    return m.get("heldKr") or m.get("held") or ""


def sort_key(m):
    """도구 이름 → 포켓몬 이름 → 레벨 높은 것 → 먼저 잡은 것 (늘 같은 차례 - 다시 받아도 줄이 뒤바뀌지 않게)."""
    return (box_filter._norm(item_name(m)), box_filter._norm(m.get("name")), -int(m.get("level") or 0),
            int(m.get("id") or 0))


def matches(m, query):
    """찾는 말이 도구 이름(한글 · 열쇠) · 포켓몬 이름(별명) · 종 이름 가운데 하나에 들어 있나. 빈칸 · 대소문자는 안 본다."""
    q = box_filter._norm(query)
    if not q:
        return True
    return any(q in box_filter._norm(s) for s in (m.get("heldKr"), m.get("held"), m.get("name"),
                                                  m.get("speciesKr")) if s)


def sprite_key(m):
    """도트 열쇠 (그림 번호, skin) - 폼이면 폼 그림 (기라티나 오리진폼 등). 같은 종 · 같은 빛깔은 한 장을 같이 쓴다."""
    return (m.get("formNum") or m.get("num"), T.skin(m))


@skins.skinnable
class HeldWindow(object):

    def __init__(self, root, app, parent=None, switch=None):
        self.root = root
        self.app = app
        self.alive = True
        self._switch = switch    # 가방 탭 안의 [도구 | 기술머신 | 지닌 포켓몬] (ui_bag_tabs)

        self.mons = []           # 서버가 준 지닌 포켓몬 전부
        self.view = []           # 찾는 말로 거르고 줄 세운 것 - 목록에 보이는 것
        self.state = "loading"   # loading | list | empty | nomatch | old | error
        self.error = ""          # state 가 error 일 때의 까닭
        self.photos = {}         # {sprite_key: PhotoImage} - 한 번 만들면 계속 쓴다
        self.busy = set()        # 벗기는 중인 포켓몬 번호 (단추가 '넣는 중')
        self.dups = {}           # {도구 열쇠: 지닌 마릿수}
        self._wait = None        # 처음 여는 중 표시
        self._loading = False
        self._load_n = 0         # 몇 번째로 읽기 시작했나 - 앞서 시작한 것의 답이 늦게 오면 버린다
        self._loaded_at = 0.0

        self.win = U.panel(parent, root, "포스크탑 — 지닌 포켓몬", 1000, 664, 950, 600, self.close)
        self.win.configure(bg=U.BG, highlightthickness=2, highlightbackground=U.LINE2)
        if not U.is_embedded(self.win):
            U.install_wheel(self.win)
        # 찾는 말. 칸은 _build 가 (테마는 제 모양으로) 만들고, 말은 여기 하나다. trace 로 듣는다 - 한글 조합 중인 글자도.
        self.q = tk.StringVar(self.win)
        self.q.trace_add("write", lambda *_a: self._query_changed())

        self._build()
        self.reload()

    # ---------------- 그리기 (기본 테마) ----------------
    def _build(self):
        self._header()
        self._bottom()
        self._find_row()
        self.body = tk.Frame(self.win, bg=ROW_BG)
        self.body.pack(fill="both", expand=True)
        # 보이는 줄만 만든다 (U.VirtualList) - 상자가 커서 지닌 것이 수백이어도 위젯은 화면만큼이다
        self.vl = U.VirtualList(self.body, {"mon": (ROW_H + U.h(1), lambda p: HeldRow(p, self))}, bg=ROW_BG)
        self.note_box = tk.Frame(self.body, bg=ROW_BG)
        self.note_lbl = tk.Label(self.note_box, text="", bg=ROW_BG, fg=U.FG_DIM, font=U.FONT_S, justify="center")
        self.note_lbl.pack(pady=(40, 4))
        self.note_sub = tk.Label(self.note_box, text="", bg=ROW_BG, fg=U.FG_FAINT, font=U.FONT_XS, justify="center")
        self.note_sub.pack()
        self._list_on = None

    def _header(self):
        h = tk.Frame(self.win, bg=U.BG2, height=U.h(62))
        h.pack(fill="x")
        h.pack_propagate(False)
        bar = tk.Frame(h, bg=U.BG2)
        bar.pack(fill="both", expand=True, padx=16)
        if self._switch:
            # 도구 칸 · 기술머신 칸과 **같은 머리** - 고르는 단추가 오갈 때 같은 자리에 있다
            bag_title(bar, self._switch)
        else:
            tk.Label(bar, text="지닌 포켓몬", bg=U.BG2, fg=U.FG, font=U.FONT_T).pack(side="left", padx=(0, 12))
        self.count_lbl = tk.Label(bar, text="", bg=U.BG2, fg=U.FG_FAINT, font=U.FONT_S)
        self.count_lbl.pack(side="left")
        # pady 없이 (도구 칸 머리줄과 같다 - 윈도우에서 눌리지 않게)
        U.ghost_button(bar, "새로고침", self.reload, height=32).pack(side="right")
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x")

    def _find_row(self):
        row = tk.Frame(self.win, bg=U.BG)
        row.pack(fill="x", padx=16, pady=(10, 8))
        tk.Label(row, text="찾기", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS).pack(side="left")
        self.find = U.entry(row, self.q, width=22)
        self.find.pack(side="left", padx=(8, 0))
        tk.Label(row, text="도구 이름이나 포켓몬 이름", bg=U.BG, fg=U.FG_FAINT,
                 font=U.FONT_XS).pack(side="left", padx=(10, 0))
        self.found_lbl = tk.Label(row, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS)
        self.found_lbl.pack(side="right")
        tk.Frame(self.win, bg=U.LINE, height=U.h(1)).pack(fill="x")

    def _bottom(self):
        tk.Frame(self.win, bg=U.LINE2, height=U.h(2)).pack(fill="x", side="bottom")
        bar = tk.Frame(self.win, bg=U.INK, height=U.h(44))
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        self.status = U.status_line(bar, "", bg=U.INK)
        self.status.pack(side="left", fill="x", expand=True, padx=16)

    def say(self, text, color=U.GOOD):
        if not self.alive:
            return
        try:
            U.set_status(self.status, natural(text or ""), color)
        except tk.TclError:
            pass

    def _paint_count(self):
        self.count_lbl.configure(text=self.count_text())
        self.found_lbl.configure(text=self.found_text())

    def _show(self, keep=True):
        """목록 자리를 지금 상태로 - 줄이 있으면 목록, 없으면 그 자리에 안내 글."""
        on = self.state == "list"
        if on != self._list_on:
            self._list_on = on
            if on:
                self.note_box.pack_forget()
                self.vl.pack(fill="both", expand=True)
            else:
                self.vl.holder.pack_forget()
                self.note_box.pack(fill="both", expand=True)
        if on:
            self.vl.set([("mon", m) for m in self.view], keep=keep)
        else:
            main, sub = self.note()
            self.note_lbl.configure(text=main, fg=U.DANGER if self.state == "error" else U.FG_DIM)
            self.note_sub.configure(text=sub)

    def _repaint(self):
        """보이는 줄을 다시 칠한다 (단추 '넣는 중' · 도트가 붙었을 때)."""
        if self._list_on:
            self.vl.refresh()

    # ---------------- 테마가 같이 쓰는 글 ----------------
    def count_text(self):
        if self.state in ("old", "error", "loading") and not self.mons:
            return ""
        return "%d마리 · 도구 %d종" % (len(self.mons), len(self.dups))

    def found_text(self):
        """찾는 중이면 찾은 마릿수 (아니면 빈 글)."""
        if not box_filter._norm(self.q.get()) or not self.mons:
            return ""
        return "%d마리" % len(self.view)

    def note(self):
        """목록 대신 놓을 글 (큰 글, 작은 글). 줄이 있으면 쓰지 않는다."""
        if self.state == "old":
            return OLD_SERVER, "도구 칸 · 기술머신 칸은 그대로 쓸 수 있다."
        if self.state == "error":
            return "불러오지 못했습니다.", self.error
        if self.state == "empty":
            return EMPTY, EMPTY_HINT
        if self.state == "nomatch":
            return "'%s' 에 맞는 것이 없습니다." % self.q.get().strip(), "도구 이름이나 포켓몬 이름으로 찾는다."
        return "불러오는 중...", ""

    def dup_count(self, m):
        return self.dups.get(m.get("held"), 0)

    def photo(self, m):
        return self.photos.get(sprite_key(m))

    def sub_text(self, m):
        """이름 줄 옆 작은 글 - 데리고 다니는 것이면 '따라다님'."""
        return "따라다님" if m.get("onDesktop") else ""

    # ---------------- 받기 ----------------
    def reload(self, quiet=False):
        """서버에서 다시 받는다. quiet: 다시 볼 때 · 벗긴 뒤 맞추기 - 여는 중 표시 없이 보던 목록이 그 자리에서 바뀐다."""
        api = getattr(self.app, "api", None)
        if not api:
            return self.say("로그인이 필요합니다.", U.DANGER)
        if not quiet and self._wait is None and not self.mons:
            self._wait = ui_loading.Overlay(self.win, "지닌 포켓몬을 불러오는 중")
        self._loading = True
        self._load_n += 1
        n = self._load_n
        U.run_async(self.root, lambda: fetch_held(api), lambda r, err: self._loaded(r, err, n, quiet))

    def _loaded(self, r, err, n, quiet):
        if n != self._load_n:
            return                       # 그사이 또 읽기 시작했다 - 나중 것의 답이 그린다
        self._loading = False
        w, self._wait = self._wait, None
        if not self.alive:
            if w:
                w.close()
            return
        if err:
            if old_server(err):
                self.mons, self.state = [], "old"
                self._refilter()
            elif not (quiet and self.mons):
                # (조용히 다시 받다 실패하면 보던 목록을 그대로 둔다)
                self.mons, self.state, self.error = [], "error", getattr(err, "message", None) or str(err)
                self._refilter()
                self.say(self.error, U.DANGER)
        else:
            self.mons = [m for m in (r or []) if m.get("held")]
            self.state, self.error = "list", ""          # (앞서 옛 서버 · 오류였어도 - 이제 받았다)
            self._loaded_at = time.time()
            self._refilter(keep=quiet)
            self._thumbs()
        if w:
            # 첫 화면이 그려진 뒤에 걷는다 (기술머신 칸과 같다)
            try:
                self.root.after_idle(w.close)
            except tk.TclError:
                w.close()

    def _refilter(self, keep=True):
        """찾는 말로 거르고 줄 세워 view 를 새로 만들고 그린다."""
        self.dups = {}
        for m in self.mons:
            self.dups[m.get("held")] = self.dups.get(m.get("held"), 0) + 1
        q = self.q.get()
        self.view = sorted((m for m in self.mons if matches(m, q)), key=sort_key)
        if self.state not in ("old", "error") or self.mons:
            self.state = "list" if self.view else ("nomatch" if self.mons else "empty")
        self._paint_count()
        self._show(keep)

    def _query_changed(self):
        if self.alive and self.state not in ("old", "error", "loading"):
            self._refilter(keep=False)          # 찾는 말이 바뀌면 맨 위부터

    def _thumbs(self):
        """도트 · 도구 그림을 작업 스레드에서 다 만들어 두고, 다 되면 보이는 줄을 다시 칠한다."""
        want = []
        for m in self.mons:
            k = sprite_key(m)
            if k[0] and k not in self.photos and k not in [w[0] for w in want]:
                want.append((k, m.get("num")))
        icons = sorted(set(m["held"] for m in self.mons if m.get("held")))
        if not want and not icons:
            return
        api = self.app.api

        def work():
            out = {}
            for (num, skin), base in want:
                try:
                    # 폼 그림을 못 받으면 원래 모습으로 (가방 '누구에게' 줄과 같다)
                    path = sprite_cache.ensure(api, num, skin) or (base and base != num
                                                                   and sprite_cache.ensure(api, base, skin))
                    if not path:
                        continue
                    anim = sprites.load_animation(path, THUMB, 0.2, 3.0, max_frames=1, max_size=THUMB_MAX)
                    out[(num, skin)] = sprites.to_rgba(anim.frames[sprites.RIGHT][0], anim.key)
                except Exception:                           # noqa: BLE001
                    pass
            try:
                item_icons.prefetch(api, icons, sizes=ICON_SIZES)
            except Exception:                               # noqa: BLE001
                pass
            return out

        def done(imgs, err):
            if not self.alive or err:
                return
            for k, img in (imgs or {}).items():
                if k not in self.photos:
                    try:
                        self.photos[k] = ImageTk.PhotoImage(img)
                    except Exception:                       # noqa: BLE001
                        pass
            self._repaint()

        U.run_async(self.root, work, done)

    # ---------------- 벗기기 ----------------
    def unhold(self, pid):
        """그 포켓몬의 지닌 도구를 벗겨 가방에 넣는다 (포켓몬 관리 창의 '벗기기' 와 같은 길)."""
        m = next((x for x in self.mons if x.get("id") == pid), None)
        if m is None or pid in self.busy or not getattr(self.app, "api", None):
            return
        self.busy.add(pid)
        self._repaint()
        api = self.app.api
        name, item = m.get("name") or "포켓몬", item_name(m) or "도구"

        def done(r, err):
            self.busy.discard(pid)
            if not self.alive:
                return
            if err:
                self._repaint()
                self.say(getattr(err, "message", None) or str(err), U.DANGER)
                if getattr(err, "status", 0):
                    self.reload(quiet=True)          # 서버가 거절했다 (이미 벗겼다 · 놓아줬다) - 목록을 맞춘다
                return
            self.mons = [x for x in self.mons if x.get("id") != pid]
            self._refilter(keep=True)
            self.say((r or {}).get("message") or natural("%s의 %s을(를) 가방에 넣었다." % (name, item)), U.GOOD)
            self._after_unhold(pid)

        U.run_async(self.root, lambda: api.unhold(pid), done)

    def _after_unhold(self, pid):
        """벗긴 뒤 다른 곳을 맞춘다: 가방 도구 칸(다시 볼 때 읽는다) · 포켓몬 관리 창(그 포켓몬만) · 바탕화면."""
        app = self.app
        for fn in (getattr(app, "bag_changed", None),):
            if fn is not None:
                try:
                    fn()
                except Exception:                           # noqa: BLE001
                    pass
        box = getattr(app, "box_window", None)
        if box is not None:
            try:
                fn = getattr(box, "refresh_some", None)
                fn([pid]) if fn is not None else box.reload()
            except Exception:                               # noqa: BLE001
                pass
        sync = getattr(app, "request_sync", None)
        if sync is not None:
            try:
                sync()
            except Exception:                               # noqa: BLE001
                pass

    # ---------------- 닫기 ----------------
    def close(self):
        self.alive = False
        w, self._wait = self._wait, None
        if w:
            w.close()
        try:
            if not U.is_embedded(self.win):
                self.win.destroy()
        except Exception:                                   # noqa: BLE001
            pass


class HeldRow(object):
    """[지닌 포켓몬] 한 줄 - 도트 · 이름 · Lv · 따라다님 | 도구 그림 · 도구 이름 · 'N마리' | [벗기기]. 아래에 금 하나.

    **줄 하나가 여러 포켓몬을 돌아가며 보여 준다** (U.VirtualList). bind 가 그 포켓몬의 것과 칸(win)이 들고 있는 것 -
    도트(photos) · 벗기는 중(busy) · 같은 도구 마릿수(dups) - 을 다 다시 칠한다.
    """

    def __init__(self, parent, win):
        self.win = win
        self.mon = None
        self.f = tk.Frame(parent, bg=SEP)                    # 아래 한 줄이 금으로 남는다
        self.body = tk.Frame(self.f, bg=ROW_BG)
        self.body.place(x=0, y=0, relwidth=1.0, height=ROW_H)
        self.body.pack_propagate(False)
        # 도트 칸은 고정 크기 액자 - 그림이 오기 전과 후에 이름 자리가 안 흔들린다
        self.frame_art = tk.Frame(self.body, bg=ROW_BG, width=THUMB_MAX[0] + 2, height=ROW_H)
        self.frame_art.pack_propagate(False)
        self.frame_art.pack(side="left", padx=(10, 0))
        self.art = tk.Label(self.frame_art, bg=ROW_BG, bd=0)
        self.art.pack(expand=True)
        self.name = tk.Label(self.body, text="", bg=ROW_BG, fg=U.FG, font=U.FONT_S, anchor="w", width=13)
        self.name.pack(side="left", padx=(8, 0))
        self.lv = tk.Label(self.body, text="", bg=ROW_BG, fg=U.FG_DIM, font=U.FONT_XS, anchor="w", width=6)
        self.lv.pack(side="left")
        self.sub = tk.Label(self.body, text="", bg=ROW_BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w", width=9)
        self.sub.pack(side="left")
        # 오른쪽 끝: [벗기기]. 앞에 담아야 도구 이름이 길어도 단추가 안 밀린다
        self.btn = U.ghost_button(self.body, "벗기기", self._click, height=24)
        self.btn.pack(side="right", padx=(8, 12))
        self.icon = tk.Label(self.body, bg=ROW_BG, bd=0, width=24)
        self.icon.pack(side="left", padx=(14, 0))
        self.item = tk.Label(self.body, text="", bg=ROW_BG, fg=U.FG, font=U.FONT_S, anchor="w")
        self.item.pack(side="left", padx=(6, 0))
        self.dup = tk.Label(self.body, text="", bg=ROW_BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w")
        self.dup.pack(side="left", padx=(6, 0))
        self.cells = [self.frame_art, self.art, self.name, self.lv, self.sub, self.icon, self.item, self.dup]
        for w in [self.body] + self.cells:
            w.bind("<Enter>", self._in)
            w.bind("<Leave>", self._out)

    def bind(self, mon):
        self.mon = mon
        win = self.win
        name = mon.get("name") or mon.get("speciesKr") or "?"
        self.name.configure(text=("★ " + name) if mon.get("shiny") else name,
                            fg=U.SHINY if mon.get("shiny") else U.FG)
        self.lv.configure(text="Lv.%s" % mon.get("level", "?"))
        self.sub.configure(text=win.sub_text(mon))
        ph = win.photo(mon)
        self.art.configure(image=ph if ph is not None else "")
        self.art.image = ph
        icon = item_icons.photo(mon.get("held"), 20) if mon.get("held") else None
        self.icon.configure(image=icon if icon is not None else "")
        self.icon.image = icon
        self.item.configure(text=item_name(mon))
        n = win.dup_count(mon)
        self.dup.configure(text=("· %d마리" % n) if n > 1 else "")
        busy = mon.get("id") in win.busy
        self.btn.configure(text="넣는 중" if busy else "벗기기", state="disabled" if busy else "normal")
        self._paint(ROW_BG)

    def _click(self):
        if self.mon is not None:
            self.win.unhold(self.mon.get("id"))

    def _paint(self, bg):
        self.body.configure(bg=bg)
        self.btn.holder.configure(bg=bg)
        for w in self.cells:
            w.configure(bg=bg)

    def _in(self, _e):
        self._paint(U.BG2)

    def _out(self, _e):
        self._paint(ROW_BG)
