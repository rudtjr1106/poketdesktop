# -*- coding: utf-8 -*-
"""시간의 균열 (시즌 8) — 판 창. 실시간 게이지 레이드 (design-notes/2026-12-13-rift-raid.md).

## 보여 주기만 한다

데미지 · 게이지 · 보스의 박자 · 패턴은 전부 서버(엔진 common/rift_battle)가 정한다. 이 창은

  · 서버가 민 판 그림(view)을 그리고, **게이지는 받은 {v, rate} 로 사이를 그린다** (받은 때부터 흐른 초 x rate).
  · 서버가 민 일(events)을 **짧게** 재생한다. 실시간이라 쌓이면 안 된다 - 늦은 일(STALE_SEC)과 줄이 긴 때(MAX_QUEUE)는
    연출 없이 상태만 맞추고, 기다림은 레이드 창의 SPEED 배(STEP_CAP 상한), 기술 연출은 FX_CAP 에서 끊는다.
    예고 · 얼음 · 준비 같은 '지금' 의 일(STATE_EVENTS)은 줄을 서지 않고 받은 자리에서 바로 칠한다.
  · 게이지가 차면(우선도 +1 기술은 0.8 부터) 기술 칸이 밝아지고 눌린다. 누르면 POST /api/rift/act - 서버가 아니라고
    하면(409) 말만 띄운다. 교체도 행동 하나 (게이지가 다 차야).

레이드 창(ui_raid_battle.RaidBattleWindow)의 모양 · 도트 · 연출 · 기술 칸을 물려받는다. 바뀐 것:

  · 장면: 위에 보스 체력 · 보호막 · **보스 게이지** · 상태 줄(반사 자세 · 흡수 · 폼 · 반전 · 가속 · 날씨 · 빈틈), 그 아래
    **예고 띠** (패턴 이름 · 무엇을 하는지 · 남은 초 막대 · 표적). 아래 2~4 자리마다 도트 · 체력 · **게이지**(0.8 눈금) ·
    준비 빛 · 얼음 · 표적 테.
  · 라운드가 없다 - 오른쪽 위는 남은 시간, 아래 줄은 오늘의 기운.
  · 끝나면 결과 칸. 이겼으면 '이 ★로 잡기 / 더 높은 ★에서 잡기' → 잡기면 볼 던지기 (ball_menu.popup → /api/rift/throw).

화면 테마(skins/)는 이 창을 따로 그리지 않는다 - 어느 테마에서도 기본 모양으로 뜬다 (@skins.skinnable 이 찾을 파일이 없다).

## 받는 길

  밀기   놀러 가기 소켓의 {"t": "rift", "kind": "room"|"events"|"sync"|"over"|"queue", ...} → visit.on_event →
         app.on_rift_push → ui_rift.RiftController.on_push → 이 창의 on_push (take).
  묻기   소켓이 없거나(guild_ws.available() 아님 · 끊김) QUIET_SEC 동안 밀기가 없으면 GET /api/rift/room 을 1초마다 (_watch).
         방이 두 번 잇달아 없으면 '판이 끊겼습니다' (서버가 다시 켜지면 판은 사라진다).
"""
import math
import time
import tkinter as tk

from PIL import ImageTk

from common.korean import natural

from . import battle_keys as BK
from . import ball_menu
from . import battle_fx as FX
from . import battle_zoom as Z
from . import config, effects, guild_ws, skins, sprites
from . import ui_gimmick
from . import ui_raid_battle as RB
from .ui_common import run_async
from .ui_gym import shade
from .ui_gym_battle import CAT_COLOR, CAT_KR, FX_SCALE, _FxStage

U = Z.U
BOSS = RB.BOSS
STEP_MS = RB.STEP_MS

W = 960
SCENE_H = 400
MSG_H = 54
CMD_H = 226
MIN_SCENE_H = 350           # 가장 낮을 때는 예고 띠가 보스 머리에 조금 걸린다 (띠가 위에 그려진다)

TICK_MS = 100               # 게이지 · 예고 막대 · 남은 시간을 다시 칠하는 간격
WATCH_MS = 1000             # 소켓이 없을 때 방을 묻는 간격
QUIET_SEC = 2.5             # 소켓이 붙어 있어도 이만큼 밀기가 없으면 묻는다 (서버는 1초마다 sync 를 민다)
READY = 1.0
PRIORITY_READY = 0.8        # 우선도 +1 이상 기술의 문턱
STALE_SEC = 1.5             # 이보다 늦게 닿은 일은 연출 없이 상태만
MAX_QUEUE = 6               # 줄에 이보다 많이 남았으면 앞의 것은 연출 없이
SPEED = 0.45                # 레이드 창의 기다림에 곱한다
STEP_CAP = 320              # 한 일의 기다림 상한 (ms)
FX_CAP = 900                # 기술 연출 상한 (ms) - 넘기면 끊고 다음으로
FLASH_MS = 1100
TELE_GRACE = 3.0            # 예고가 끝날 때가 지나고도 끝 소식이 없으면 이만큼 뒤 스스로 걷는다
MISS_LIMIT = 2              # 방을 물었는데 이만큼 잇달아 없으면 '판이 끊겼습니다'
JOBS_KEEP = 400             # 예약 목록은 최근 것만 들고 있는다 (5분 판에 수만 개가 쌓이지 않게)

# 예고 · 상태처럼 '지금' 을 바꾸는 일 - 줄을 안 서고 받은 자리에서 바로 칠한다
STATE_EVENTS = ("tele", "teleEnd", "stance", "absorb", "room", "haste", "channel", "channelCut", "freeze", "thaw",
                "rewind", "wake", "gap", "form", "ready", "auto", "pulse", "mods")
TARGETED = ("mark", "freeze")
# 줄을 서서 재생하되 늦었을 때도 상태는 꼭 맞춰야 하는 균열의 일 (전멸 · 나감 · 보호막 · 끝)
SEAT_EVENTS = ("out", "leave", "shieldUp", "shieldHeld", "shield", "shieldBreak", "over")

TELE_KR = {"nuke": "대기술", "mark": "표식", "stance": "반사 자세", "absorb": "흡수", "weather": "날씨",
           "room": "반전", "haste": "가속", "shield": "보호막", "channel": "끊기", "freeze": "얼음 표식",
           "rewind": "되감기", "wake": "슬로스타트", "gap": "빈틈", "form": "폼 체인지", "rage": "분노"}
# 예고 띠 아랫줄 - 그 패턴 *종류*가 무엇을 하는지와 흔한 대응 (전설마다의 내용은 서버의 비공개 파일에만 있다)
TELE_TIP = {
    "nuke": "모두에게 큰 한 방 - 방어하거나 버티는 포켓몬으로 교체",
    "mark": "표적에게 큰 한 방 - 표적은 방어, 동료는 날 따르라 · 분노가루로 끌어오기",
    "stance": "그동안 같은 분류의 공격은 되돌아온다 - 다른 분류 · 상태기술로",
    "absorb": "그동안 그 타입 공격은 보스를 회복시킨다",
    "weather": "날씨가 바뀐다 - 날씨 기술 · 특성으로 덮을 수 있다",
    "room": "그동안 느린 포켓몬일수록 게이지가 빨리 찬다",
    "haste": "보스 게이지가 점점 빨라진다 - 빨리 잡거나 스피드를 내리기",
    "shield": "막을 못 깨면 모두에게 한 방 - 몰아치기",
    "channel": "기를 모은다 - 서로 다른 타입으로 맞혀야 끊긴다",
    "freeze": "표적이 얼어 게이지가 멈춘다 - 동료의 불꽃 기술로 녹인다",
    "rewind": "그때 체력이 남아 있으면 되돌아간다 - 그 전에 몰아치기",
    "wake": "깨어나면 빨라진다 - 초반에 몰아치기",
    "gap": "큰 기술 뒤 빈틈 - 그동안 받는 데미지 x1.5",
    "form": "능력 · 타입 · 기술이 바뀐다",
    "rage": "공격 · 특수공격이 오른다",
}
WEATHER_KR = {"sun": "쾌청", "harshsun": "아주 강한 햇살", "rain": "비", "heavyrain": "큰비", "sand": "모래바람",
              "hail": "싸라기눈", "snow": "눈", "wind": "난기류"}
CAT_WORD = {"physical": "물리", "special": "특수", "status": "변화"}
STAGE_KR = {"atk": "공", "def": "방", "spa": "특공", "spd": "특방", "spe": "스피드"}
IND_ORDER = ("channel", "stance", "absorb", "form", "gap", "wake", "room", "haste", "weather")
TYPE_KR = {"NORMAL": "노말", "FIRE": "불꽃", "WATER": "물", "ELECTRIC": "전기", "GRASS": "풀", "ICE": "얼음",
           "FIGHTING": "격투", "POISON": "독", "GROUND": "땅", "FLYING": "비행", "PSYCHIC": "에스퍼", "BUG": "벌레",
           "ROCK": "바위", "GHOST": "고스트", "DRAGON": "드래곤", "DARK": "악", "STEEL": "강철", "FAIRY": "페어리"}

HINT = "게이지가 차면 기술이 밝아집니다 (우선도 기술은 0.8 부터). 10초 안에 안 누르면 저절로 가장 센 기술을 씁니다."
SWITCH_HINT = "교체도 행동 하나입니다 (게이지가 다 차야). 들어온 포켓몬은 게이지 절반에서 시작합니다."
MISS_TEXT = "아깝다! 조금만 더 하면 잡을 수 있었는데!"
CAUGHT_TEXT = "신난다! %s 을(를) 잡았다!"
WHERE_TEXT = {"party": "데리고 다니는 포켓몬에 들어갔다.", "box": "박스로 보냈다."}


# ---------------------------------------------------------------- 자료 (검사도 쓴다)
def gauge_at(g, age):
    """서버가 준 게이지 {v, rate} 를 받고 age 초 뒤의 값 (0~1)."""
    if not isinstance(g, dict):
        return 0.0
    try:
        v = float(g.get("v") or 0.0)
        rate = float(g.get("rate") or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, v + rate * max(0.0, float(age))))


def move_need(m, dex=None):
    """그 기술을 누를 수 있는 게이지 문턱. 엔진이 기술 칸에 gate(문턱)를 실으면 그것, 아니면 우선도 +1 이상 0.8 ·
    그 밖 1.0. 우선도는 기술 칸의 pri(엔진이 특성까지 넣어 준다), 없으면 도감의 pri."""
    if not isinstance(m, dict):
        return READY
    for k in ("gate", "need"):
        if m.get(k) is not None:
            try:
                return float(m[k])
            except (TypeError, ValueError):
                pass
    pri = m.get("pri", m.get("priority"))
    if pri is None and dex is not None:
        md = (getattr(dex, "moves", None) or {}).get(m.get("key")) or {}
        pri = md.get("pri")
    try:
        return PRIORITY_READY if int(pri or 0) >= 1 else READY
    except (TypeError, ValueError):
        return READY


def view_of(data):
    """방 답 · 밀기에서 판 그림(view)을 꺼낸다. 없으면 None."""
    if not isinstance(data, dict):
        return None
    for k in ("view", "battle"):
        if isinstance(data.get(k), dict):
            return data[k]
    room = data.get("room")
    if isinstance(room, dict):
        v = view_of(room)
        if v is not None:
            return v
    if isinstance(data.get("boss"), dict) and isinstance(data.get("players"), list):
        return data
    return None


def room_of(data):
    """방 정보 (state · legend · star · code · members ...). 밀기는 room 칸에 싣거나 통째로 준다."""
    if not isinstance(data, dict):
        return {}
    if isinstance(data.get("room"), dict):
        return data["room"]
    return data


RESULTS = ("won", "lost", "timeout", "abandoned", "cancelled")


def result_of(view, data=None):
    """끝났으면 won / lost / timeout / abandoned(모두 나감) / cancelled(판이 안 열림), 아니면 None.
    over 가 참인데 결과 글이 없으면 보스 체력 · 남은 시간으로 가린다."""
    data = data or {}
    view = view or {}
    for v in (view.get("over"), view.get("result"), data.get("result"),
              room_of(data).get("result") if room_of(data) is not data else None):
        if v in RESULTS:
            return v
    if view.get("over") is True:
        boss = view.get("boss") or {}
        if boss and (boss.get("hp") or 0) <= 0:
            return "won"
        try:
            if float(view.get("timeLeft")) <= 0:
                return "timeout"
        except (TypeError, ValueError):
            pass
        return "lost"
    return None


def tele_targets(tele):
    """예고의 표적 자리 번호들. 엔진은 target(표식 하나 · 없으면 None) 과 targets(얼음 표식은 여럿) 를 준다."""
    if not tele:
        return []
    out = []
    for t in (tele.get("targets"), tele.get("target")):
        if isinstance(t, dict):
            t = t.get("p", t.get("seats"))
        if isinstance(t, bool) or t is None:
            continue
        for x in (t if isinstance(t, (list, tuple)) else [t]):
            if isinstance(x, int) and not isinstance(x, bool) and x not in out:
                out.append(x)
    return out


def _left_of(val):
    """{left|secs} 나 숫자에서 남은 초. 없으면 None."""
    if isinstance(val, dict):
        val = val.get("left", val.get("secs"))
    if isinstance(val, bool) or val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _type_kr(tid, dex=None):
    if not tid:
        return "?"
    try:
        if dex is not None and hasattr(dex, "type_name"):
            return dex.type_name(tid) or TYPE_KR.get(str(tid).upper(), str(tid))
    except Exception:                                       # noqa: BLE001
        pass
    return TYPE_KR.get(str(tid).upper(), str(tid))


def ind_label(kind, val, dex=None, now=None):
    """보스 상태 줄의 한 칸 (글, 끝나는 때 | None). 없으면(끝났으면) None. now 는 time.monotonic().
    엔진의 꼴: stance {cat, left} · absorb {type, typeKr, left} · form 이름 · room 남은 초 · haste 배율 ·
    weather 날씨 열쇠 · gap {left, mult} · wake {awake, left}. 일(event)은 left 대신 secs, 끝나면 cat/type None · secs 0."""
    if val is None or val is False or val == "" or val == 0:
        return None
    now = time.monotonic() if now is None else now
    left = _left_of(val) if kind not in ("haste", "form", "weather") else None
    if kind in ("room", "gap") and isinstance(val, bool):
        left = None
    elif left is not None and left <= 0 and kind in ("stance", "absorb", "room", "gap"):
        return None                                  # 끝났다 (secs 0)
    until = (now + left) if left is not None else None
    if kind == "stance":
        cat = val.get("cat") if isinstance(val, dict) else val
        if not cat:
            return None
        text = "반사 자세 · %s" % CAT_WORD.get(cat, cat if isinstance(cat, str) else "?")
    elif kind == "absorb":
        tid = val.get("type") if isinstance(val, dict) else val
        if not tid:
            return None
        kr = val.get("typeKr") if isinstance(val, dict) else None
        text = "흡수 · %s" % (kr or _type_kr(tid if isinstance(tid, str) else None, dex))
    elif kind == "form":
        name = (val.get("name") or val.get("kr")) if isinstance(val, dict) else val
        text = "폼 · %s" % (name if isinstance(name, str) else "?")
        until = None
    elif kind == "gap":
        text = "빈틈! 받는 데미지 x1.5"
    elif kind == "room":
        text = "반전 (느린 쪽이 빨리)"
    elif kind == "haste":
        mult = val.get("mult") if isinstance(val, dict) else val
        try:
            mult = float(mult)
        except (TypeError, ValueError):
            mult = None
        if mult is not None and mult <= 1.0:
            return None
        text = ("가속 x%.2g" % mult) if mult else "가속"
    elif kind == "weather":
        wid = (val.get("id") or val.get("kind") or val.get("weather")) if isinstance(val, dict) else val
        if not isinstance(wid, str):
            return None
        text = WEATHER_KR.get(wid, wid)
    elif kind == "wake":
        if not isinstance(val, dict) or val.get("awake"):
            return None
        text = "잠든 거인 (깨어나면 빨라진다)"
    else:
        return None
    return (text, until)


BLOCKED_TEXT = "오늘의 기운 때문에 상대를 노리는 우선도 기술은 못 쓴다 (방어 · 날따름처럼 자기에게 거는 것은 된다)."


def blocked_note(m):
    """그 기술이 막힌 까닭 (엔진은 true, 옛 꼴은 글) - 안 막혔으면 None."""
    b = m.get("blocked") if isinstance(m, dict) else None
    if not b:
        return None
    return b if isinstance(b, str) else BLOCKED_TEXT


def channel_label(ch, now=None):
    """기 모으기 {need, got(수 | 목록), left | until} -> ('기 모으기 2/4 타입', 끝나는 때 | None). 없으면 None."""
    if not isinstance(ch, dict) or not ch.get("need"):
        return None
    got = ch.get("got")
    got = len(got) if isinstance(got, (list, tuple)) else got
    try:
        text = "기 모으기 %d/%d 타입" % (int(got or 0), int(ch["need"]))
    except (TypeError, ValueError):
        return None
    until = ch.get("until")
    if until is None:
        left = _left_of(ch.get("left") if ch.get("left") is not None else ch.get("secs"))
        if left is not None:
            until = (time.monotonic() if now is None else now) + left
    return (text, until)


def socket_live(app):
    """놀러 가기 소켓이 붙어 있나 (붙어 있으면 서버가 판을 민다)."""
    if not guild_ws.available():
        return False
    v = getattr(app, "visit", None)
    sock = getattr(v, "sock", None) if v is not None else None
    return bool(sock is not None and getattr(sock, "connected", False))


class _At(object):
    """ball_menu.popup 이 바라는 사건 (x_root · y_root) - 단추 아래에 띄운다."""

    def __init__(self, x, y):
        self.x_root, self.y_root = int(x), int(y)


def at_below(btn):
    w = getattr(btn, "holder", btn)
    try:
        return _At(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height())
    except tk.TclError:
        return _At(0, 0)


def ball_options(opts, app):
    """볼 메뉴의 줄. 서버가 안 보냈으면 가진 몬스터볼만 (아르케와 같다)."""
    if opts:
        return opts
    return [{"id": "POKEBALL", "kr": "몬스터볼", "count": int(getattr(app, "balls", 0) or 0),
             "mult": 1.0, "why": "", "best": False}]


def took_ball(app, r, ball, opts):
    """던진 뒤 볼 개수를 맞춘다 (앱 · 메뉴 · 트레이 · 열어 둔 가방). 새 메뉴 줄을 돌려준다."""
    r = r or {}
    if r.get("balls") is not None:
        app.balls = r["balls"]
    if r.get("ballOptions") is not None:
        opts = r["ballOptions"]
    elif opts:
        opts = [dict(o, count=max(0, int(o.get("count") or 0) - 1)) if o.get("id") == ball else o for o in opts]
    for name in ("refresh_tray", "bag_changed"):
        fn = getattr(app, name, None)
        if callable(fn):
            try:
                fn()
            except Exception:                              # noqa: BLE001
                pass
    return opts


# ---------------------------------------------------------------- 판 창
@skins.skinnable
class RiftBattleWindow(RB.RaidBattleWindow):
    ZOOM_KIND = "rift"
    ZOOM_W, ZOOM_SCENE, ZOOM_MSG, ZOOM_CMD, ZOOM_MIN_SCENE = W, SCENE_H, MSG_H, CMD_H, MIN_SCENE_H

    def __init__(self, app, data, on_close=None):
        data = data if isinstance(data, dict) else {}
        self.app = app
        self.root = app.root
        self.on_close = on_close
        self.alive = True
        self.room = dict(room_of(data))
        for k in ("view", "battle", "events"):
            self.room.pop(k, None)
        self.extra = {}
        self.ball_opts = None
        self._take_extra(data)
        self.view = view_of(data) or {}
        me = self.view.get("me", data.get("me"))
        self.me = me if isinstance(me, int) and not isinstance(me, bool) else None
        # 레이드 창이 들고 다니는 것 (물려받은 그리기 · 연출이 쓴다)
        self.played = 0
        self.queue = []
        self.busy = False            # 레이드 창은 재생 중 명령을 숨겼다. 여기는 재생과 상관없이 늘 누른다 (_playing 을 쓴다)
        self.sent = False
        self.photos = {}
        self.anims = {}
        self.anim_jobs = {}
        self.jobs = []
        self.shown = {}
        self.effects = []
        self.fx = None
        self.hiding = FX.Hiding(self._sprite_show)
        self._fx_actor = None
        self._moves_by_name = None
        self._poll_job = None
        self._deadline = 0.0
        self._seen_sent = True
        self._result_shown = False
        self._switching = False
        self._shield_now = None
        # 균열
        self._snap = time.monotonic()        # 지금 그림(view)을 받은 때
        self._bt = None                      # (판 시각 t, 받은 때) - 일이 얼마나 늦게 닿았나를 잰다
        self._tele = None
        self._tele_total = {}
        self._ind = {}                       # 보스 상태 줄: 종류 -> (글, 끝나는 때)
        self._channel = None
        self._cfgs = {}
        self._cells = {}
        self._moves_sig = None
        self._sw_state = None
        self._playing = False
        self._pending_view = False
        self._hurry = False
        self._over_pending = None
        self._last_push = 0.0
        self._polling = False
        self._misses = 0
        # 일 묶음 번호(seq): 서버는 같은 묶음을 행동 답과 밀기로 두 번 줄 수 있다 - 한 번만 재생한다.
        # 방을 물을 때는 since=받은 가장 큰 번호 (처음에는 창을 연 방의 번호 - 지난 일을 통째로 받지 않게)
        self._applied = set()
        self._ev_hi = 0
        self._base_seq = self.room.get("seq") if isinstance(self.room.get("seq"), int) else 0
        self.polls = 0                       # 방을 물은 수 (검사가 본다)
        self._acting = False
        self._reset_at = None                # 내가 누른 때 - 서버 그림이 따라올 때까지 내 게이지를 0 부터 그린다
        self._result = None
        self.claim_state = None
        self._claim_info = {}
        self._menu = None
        self._caught = None
        self._throwing = False
        self._caught_ball = "POKEBALL"
        self._tick_job = None
        self._watch_job = None
        self.banner = []

        ww, wh, gx, gy = self.zoom_open()
        self.win = tk.Toplevel(self.root)
        boss = (self.view.get("boss") or {}).get("name") or "균열"
        U.style_window(self.win, "시간의 균열 — %s" % boss, ww, wh)
        self.win.geometry("%dx%d+%d+%d" % (ww, wh, gx, gy))
        U.apply_theme(self.win)
        self.win.configure(bg=U.BG, highlightthickness=2, highlightbackground="#5a3f8a")
        self.win.protocol("WM_DELETE_WINDOW", self.request_close)
        BK.install(self, self.win)          # 기술 1~4 키 (12/21 게시판)

        self._scene()
        self._message()
        self._commands()
        self.zoom_watch()

        self._clock_from(self.view)
        self._ind_from_view(self.view)
        if "tele" in self.view:
            self._take_tele(self.view.get("tele"))
        self._sync_bodies()
        self._paint_round()
        self.show_commands()
        events = [e for e in (data.get("events") or []) if isinstance(e, dict)]
        if events:
            self.take({"events": events})
        res = result_of(self.view, data)
        if res:
            self._over(res, data)
        self._live()
        self._watch()
        self.focus()

    # ---------------- 틀 ----------------
    def later(self, ms, fn):
        if not self.alive:
            return None
        j = self.root.after(max(1, int(ms)), lambda: self.alive and fn())
        self.jobs.append(j)
        if len(self.jobs) > JOBS_KEEP * 2:
            del self.jobs[:-JOBS_KEEP]
        return j

    def _cfg(self, item, **kw):
        """캔버스 도형을 바뀐 것만 칠한다 (1초에 열 번 칠하므로)."""
        changed = {}
        for k, v in kw.items():
            if self._cfgs.get((item, k)) != v:
                self._cfgs[(item, k)] = v
                changed[k] = v
        if changed:
            try:
                self.cv.itemconfigure(item, **changed)
            except tk.TclError:
                pass

    def _bar(self, item, geom, frac):
        x0, y0, w, h = geom
        try:
            self.cv.coords(item, x0, y0, x0 + max(0, int(w * max(0.0, min(1.0, frac)))), y0 + h)
        except tk.TclError:
            pass

    def _player(self, i):
        players = self.view.get("players") or []
        if isinstance(i, int) and 0 <= i < len(players) and isinstance(players[i], dict):
            return players[i]
        return {}

    def _mine(self):
        return self._player(self.me) if self.me is not None else {}

    def _team(self):
        return [m for m in (self._mine().get("team") or []) if isinstance(m, dict)]

    def _active_slot(self):
        mine = self._mine()
        if isinstance(mine.get("slot"), int):
            return mine["slot"]
        mon = mine.get("mon") or {}
        for i, m in enumerate(self._team()):
            if m.get("active"):
                return i
        for i, m in enumerate(self._team()):
            if mon.get("id") is not None and m.get("id") == mon.get("id"):
                return i
        for i, m in enumerate(self._team()):
            if m.get("num") == mon.get("num") and m.get("name") == mon.get("name"):
                return i
        return 0

    def _can_switch(self):
        if isinstance(self.view.get("switches"), list):
            return bool(self.view["switches"])      # 엔진이 준다 (갇힘 · 묶임까지 본 것)
        act = self._active_slot()
        return any(not m.get("fainted") for i, m in enumerate(self._team()) if i != act)

    def _can(self, name):
        mine = self._mine()
        return mine.get(name) if name in mine else self.view.get(name)

    def _gimmick(self):
        g = self._mine().get("gimmick")
        return g if g is not None else self.view.get("gimmick")

    def _legend(self):
        """전설 (도감 번호). 방 · 밀기는 숫자, 판 그림은 {num, name}."""
        for src in (self.extra, self.room, self.view):
            v = src.get("legend")
            if isinstance(v, dict):
                v = v.get("num")
            if v is not None:
                return v
        return None

    def _star(self):
        for src in (self.extra, self.room, self.view):
            if src.get("star"):
                try:
                    return int(src["star"])
                except (TypeError, ValueError):
                    pass
        return 0

    def _boss_kr(self):
        b = self.view.get("boss") or {}
        return b.get("name") or self.room.get("name") or "전설"

    EXTRA = ("legend", "star", "secs", "first", "clear", "new", "canClaim", "nextStar", "note", "ballOptions",
             "claim")

    def _take_extra(self, data):
        """끝 · 잡기에 쓸 것 (방 정보 · over 밀기의 clear · first · canClaim · nextStar · secs · note)."""
        room = room_of(data)
        for src in (room, data):
            for k in self.EXTRA:
                if k in src and src[k] is not None:
                    self.extra[k] = src[k]
        if self.extra.get("ballOptions") is not None:
            self.ball_opts = self.extra["ballOptions"]

    # ---------------- 시각 ----------------
    def _clock_from(self, view):
        try:
            if view and view.get("t") is not None:
                self._bt = (float(view["t"]), time.monotonic())
        except (TypeError, ValueError):
            pass

    def _battle_now(self):
        if not self._bt:
            return None
        t0, m0 = self._bt
        return t0 + (time.monotonic() - m0)

    def _lag(self, ev):
        """그 일이 얼마나 늦게 닿았나 (초, 0 이상). 모르면 0."""
        now = self._battle_now()
        try:
            at = float(ev.get("at"))
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, now - at) if now is not None else 0.0

    def _stale(self, ev):
        return ev.get("at") is not None and self._lag(ev) > STALE_SEC

    def _time_left(self):
        try:
            tl = float(self.view.get("timeLeft"))
        except (TypeError, ValueError):
            return None
        return max(0.0, tl - (time.monotonic() - self._snap))

    # ---------------- 장면 ----------------
    def _scene(self):
        s = U.h
        self.sw, self.sh = self.ww - 4, self.scene_h
        cv = getattr(self, "cv", None)
        if cv is None:
            cv = tk.Canvas(self.win, width=self.sw, height=self.sh, bg="#141022", highlightthickness=0)
            cv.pack(fill="x")
            self.cv = cv
        else:
            cv.delete("all")
            cv.configure(width=self.sw, height=self.sh)
        self._cfgs = {}
        sw, sh = self.sw, self.sh
        floor = int(sh * 0.64)
        cv.create_rectangle(0, floor, sw, sh, fill="#1b1730", outline="")
        cv.create_line(0, floor, sw, floor, fill="#2d2749")
        # 균열 - 보스 뒤로 갈라진 금 (뒤 그림)
        cx, cy = sw // 2, int(sh * 0.40)
        pts = [cx - s(8), cy - s(80), cx + s(16), cy - s(36), cx - s(6), cy - s(4), cx + s(20), cy + s(34),
               cx + s(2), cy + s(62)]
        cv.create_line(*pts, fill="#33244f", width=max(2, s(8)))
        cv.create_line(*pts, fill="#7d5fc4", width=max(1, s(2)))

        # 보스 체력 (맨 위, 창 너비만큼)
        bx0, by0 = s(18), s(22)
        bw, bh = sw - s(36), s(16)
        self.hp_geom = (bx0, by0, bw, bh)
        cv.create_rectangle(bx0, by0, bx0 + bw, by0 + bh, fill="#2a2147", outline="")
        self.hp_bar = cv.create_rectangle(bx0, by0, bx0 + bw, by0 + bh, fill="#5fd97a", outline="")
        self.hp_text = cv.create_text(sw // 2, by0 + bh // 2, fill="#0d1017", font=(U.FAMILY, U.pt(9), "bold"), text="")
        self.boss_name = cv.create_text(bx0, by0 - s(3), anchor="sw", fill="#f2f4fb",
                                        font=(U.FAMILY, U.pt(11), "bold"), text="")
        self.round_text = cv.create_text(bx0 + bw, by0 - s(3), anchor="se", fill="#c9cfdf",
                                         font=(U.FAMILY, U.pt(9)), text="")
        # 보호막 (있을 때만)
        sy = by0 + bh + s(3)
        self.shield_geom = (bx0, sy, bw, s(6))
        self.shield_bg = cv.create_rectangle(bx0, sy, bx0 + bw, sy + s(6), fill="#1d2740", outline="", state="hidden")
        self.shield_bar = cv.create_rectangle(bx0, sy, bx0 + bw, sy + s(6), fill="#6fb3ff", outline="", state="hidden")
        # 보스 게이지 (예고 중에는 멈춘다 - 흐리게)
        gy = sy + s(9)
        self.boss_gauge_geom = (bx0, gy, bw, s(5))
        cv.create_rectangle(bx0, gy, bx0 + bw, gy + s(5), fill="#2a2238", outline="")
        self.boss_gauge = cv.create_rectangle(bx0, gy, bx0, gy + s(5), fill="#ff9f43", outline="")
        # 상태 줄: 왼쪽 보스 상태 · 패턴 효과, 오른쪽 보호막 글
        ty = gy + s(15)
        self.status_text = cv.create_text(bx0, ty, anchor="w", fill="#ffc043", font=(U.FAMILY, U.pt(9), "bold"), text="")
        self.shield_text = cv.create_text(bx0 + bw, ty, anchor="e", fill="#6fb3ff", font=U.FONT_XS, text="")

        # 보스
        self.boss_pos = (sw // 2, int(sh * 0.60))
        bxp, byp = self.boss_pos
        cv.create_oval(bxp - s(140), byp - s(20), bxp + s(140), byp + s(20), fill="#2a2449", outline="#4a3a7a")
        self.sprite = {BOSS: cv.create_image(bxp, byp + s(6), anchor="s")}

        # 자리
        self.slots = {}
        self._seats()
        # 예고 띠는 맨 위에 (보스 머리 위로 그려진다)
        self._tele_band(ty + s(12))
        self.banner = []

    def _tele_band(self, y):
        s = U.h
        cv = self.cv
        w = min(self.sw - s(40), s(640))
        x0 = (self.sw - w) // 2
        h = s(46)
        self.tele_geom = (x0, y, w, h)
        kw = {"tags": ("tele",), "state": "hidden"}
        self.tele_box = cv.create_rectangle(x0, y, x0 + w, y + h, fill="#3a0f1c", outline="#ff5d6c", width=2, **kw)
        self.tele_name = cv.create_text(x0 + s(12), y + s(14), anchor="w", fill="#ffe1e4",
                                        font=(U.FAMILY, U.pt(12), "bold"), text="", **kw)
        self.tele_kind = cv.create_text(x0 + w - s(12), y + s(14), anchor="e", fill="#ffb3ba",
                                        font=U.FONT_XS, text="", **kw)
        self.tele_tip = cv.create_text(x0 + s(12), y + s(31), anchor="w", fill="#e9c9cd", font=U.FONT_XS,
                                       text="", **kw)
        self.tele_secs = cv.create_text(x0 + w - s(12), y + s(31), anchor="e", fill="#ffffff",
                                        font=(U.FAMILY, U.pt(10), "bold"), text="", **kw)
        self.tele_bar_geom = (x0 + s(3), y + h - s(5), w - s(6), s(3))
        self.tele_bar_bg = cv.create_rectangle(x0 + s(3), y + h - s(5), x0 + w - s(3), y + h - s(2),
                                               fill="#5a1d2a", outline="", **kw)
        self.tele_bar = cv.create_rectangle(x0 + s(3), y + h - s(5), x0 + w - s(3), y + h - s(2),
                                            fill="#ff5d6c", outline="", **kw)
        self.tele_items = (self.tele_box, self.tele_name, self.tele_kind, self.tele_tip, self.tele_secs,
                           self.tele_bar_bg, self.tele_bar)

    def _seats(self):
        """아래 2~4 자리. 인원수에 맞춰 나눈다."""
        s = U.h
        cv = self.cv
        n = max(1, self._n())
        cell = self.sw / float(n)
        for i in range(n):
            cx = int(cell * (i + 0.5))
            base = int(self.sh * 0.965)
            name_y = int(self.sh * 0.665)
            ring = cv.create_rectangle(int(cx - cell * 0.46), name_y - s(10), int(cx + cell * 0.46), base + s(12),
                                       outline="#ff5d6c", width=2, dash=(6, 3), state="hidden")
            glow = cv.create_oval(cx - s(52), base - s(14), cx + s(52), base + s(14), outline="#ffd23c",
                                  width=3, state="hidden")
            cv.create_oval(cx - s(42), base - s(9), cx + s(42), base + s(9), fill="#241f3d", outline="#332c55")
            self.sprite[i] = cv.create_image(cx, base + s(4), anchor="s")
            ice = cv.create_rectangle(cx - s(40), base - s(66), cx + s(40), base + s(2), fill="#9fd8ff",
                                      stipple="gray25", outline="#cfeeff", width=2, state="hidden")
            target = cv.create_text(cx, name_y - s(16), text="", fill="#ff5d6c", font=(U.FAMILY, U.pt(10), "bold"))
            name = cv.create_text(cx, name_y, fill="#f2f4fb", font=(U.FAMILY, U.pt(9), "bold"), text="")
            w = int(min(cell * 0.66, s(230)))
            hp_y = int(self.sh * 0.695)
            bg = cv.create_rectangle(cx - w // 2, hp_y, cx + w // 2, hp_y + s(7), fill="#2a3147", outline="")
            bar = cv.create_rectangle(cx - w // 2, hp_y, cx + w // 2, hp_y + s(7), fill="#5fd97a", outline="")
            g_y = hp_y + s(10)
            cv.create_rectangle(cx - w // 2, g_y, cx + w // 2, g_y + s(6), fill="#1c2236", outline="")
            gbar = cv.create_rectangle(cx - w // 2, g_y, cx - w // 2, g_y + s(6), fill="#58b6ff", outline="")
            tick = cx - w // 2 + int(w * PRIORITY_READY)          # 우선도 기술의 문턱
            cv.create_line(tick, g_y - s(1), tick, g_y + s(7), fill="#cfd6ea")
            mark = cv.create_text(cx, g_y + s(18), fill="#8e97b3", font=U.FONT_XS, text="")
            self.slots[i] = {"cx": cx, "name": name, "bar": bar, "bg": bg, "mark": mark,
                             "geom": (cx - w // 2, hp_y, w, s(7)), "ggeom": (cx - w // 2, g_y, w, s(6)),
                             "gbar": gbar, "glow": glow, "ice": ice, "target": target, "ring": ring}

    def _commands(self):
        self.cmd = tk.Frame(self.win, bg=U.BG)
        self.cmd.pack(fill="both", expand=True, padx=12, pady=(8, 10))
        right = tk.Frame(self.cmd, bg=U.BG, width=U.h(210))
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        self.left = tk.Frame(self.cmd, bg=U.BG)
        self.left.pack(side="left", fill="both", expand=True)
        self.timer = tk.Label(right, text="", bg=U.BG, fg=U.ACCENT, font=(U.FAMILY_BLACK, U.pt(16)), anchor="w")
        self.timer.pack(fill="x")
        self.turn_lbl = tk.Label(right, text="", bg=U.BG, fg=U.FG_FAINT, font=U.FONT_XS, anchor="w", justify="left")
        self.turn_lbl.pack(fill="x")
        U.wrap_to_width(self.turn_lbl)
        box, kw_a, kw_b, same = Z.button_box(self.zoom, right)
        self.switch_btn = U.ghost_button(box, "포켓몬 교체", self.open_switch, height=same or 38)
        self.switch_btn.pack(**(kw_a or {"fill": "x", "pady": (8, 0)}))
        self.leave_btn = U.PushButton(box, "나가기", self.leave, fill=U.DANGER_BG, fg=U.DANGER, shadow="#1a1013",
                                      hover="#3a2028", height=same or 34, border=U.DANGER_LINE, font=U.FONT_S)
        self.leave_btn.pack(**(kw_b or {"fill": "x", "pady": (8, 0)}))
        if same:
            Z.share_row(self.switch_btn, self.leave_btn)
        self.hint = tk.Label(right, text="", bg=U.BG, fg=U.FG_DIM, font=U.FONT_XS, anchor="nw", justify="left")
        self.hint.pack(fill="both", expand=True, pady=(Z.px(8) if same else 10, 0))
        U.wrap_to_width(self.hint)
        self._sw_state = None
        self._cells = {}
        self._moves_sig = None

    def _flash(self, text, color="#ffe6b8"):
        """가운데 띠 글 - 하나만 (새 것이 옛 것을 걷는다), 짧게."""
        if not text or not self.alive:
            return
        s = U.h
        cv = self.cv
        for it in self.banner:
            try:
                cv.delete(it)
            except tk.TclError:
                pass
        y = int(self.sh * 0.44)
        half = max(s(110), min(self.sw // 2 - s(20), s(8) * len(text) + s(30)))
        r = cv.create_rectangle(self.sw // 2 - half, y, self.sw // 2 + half, y + s(30), fill="#221532",
                                outline=color, width=2)
        t = cv.create_text(self.sw // 2, y + s(15), text=text, fill=color, font=(U.FAMILY, U.pt(11), "bold"))
        self.banner = [r, t]

        def gone():
            for it in (r, t):
                try:
                    cv.delete(it)
                except tk.TclError:
                    pass
        self.later(FLASH_MS, gone)

    # ---------------- 그림 ----------------
    def _paint(self, key, hp=None):
        if key == BOSS:
            return self._paint_boss(hp)
        it = self.slots.get(key)
        if not it:
            return
        p = self._player(key)
        who = p.get("name") or ""
        if key == self.me:
            who += " (나)"
        self._cfg(it["name"], text=who, fill="#ffd36b" if key == self.me else "#f2f4fb")
        m = self.shown.get(key) or p.get("mon") or {}
        self._mon_bar(key, (m.get("hp") or 0) if hp is None else hp, m.get("maxhp") or 1)
        mark, color = self._seat_mark(key, p, self._gauge(key) >= READY - 1e-6)
        self._cfg(it["mark"], text=mark, fill=color)

    def _paint_boss(self, hp=None):
        b = self.view.get("boss") or {}
        mon = self.shown.get(BOSS) or b
        lv = b.get("level") or mon.get("level") or 0
        self._cfg(self.boss_name, text=("%s  Lv.%d" % (b.get("name") or mon.get("name") or "", lv)) if lv
                  else (b.get("name") or mon.get("name") or ""))
        cur = mon.get("hp") if hp is None else hp
        self._boss_bar(cur or 0, mon.get("maxhp") or b.get("maxhp") or 1)
        self._cfg(self.status_text, text=self._boss_bits(time.monotonic()))

    def _seat_mark(self, i, p, ready):
        m = self.shown.get(i) or p.get("mon") or {}
        if p.get("left"):
            return "나감", U.FG_FAINT
        if p.get("out"):
            return "전멸", U.DANGER
        if p.get("frozen"):
            return "얼음! 불꽃 기술로 녹인다", "#9fd8ff"
        name = m.get("name") or ""
        tag = ui_gimmick.tera_tag(m)
        if tag:
            name += " · " + tag
        if m.get("statusKr"):
            name += " · " + m["statusKr"]
        if ready:
            return ("준비! " + name).strip(), "#ffd23c"
        return name, U.FG_DIM

    def _boss_bits(self, now):
        b = self.view.get("boss") or {}
        mon = self.shown.get(BOSS) or b
        bits = []
        if mon.get("statusKr"):
            bits.append(mon["statusKr"])
        for k, v in (mon.get("stages") or {}).items():
            try:
                bits.append("%s%+d" % (STAGE_KR.get(k, k), int(v)))
            except (TypeError, ValueError):
                pass
        if mon.get("raged") or b.get("raged"):
            bits.append("분노")
        for kind in IND_ORDER:
            got = self._ind.get(kind)
            if not got:
                continue
            text, until = got
            if until is not None:
                left = until - now
                if left <= 0:
                    continue
                text += " %d초" % int(math.ceil(left))
            bits.append(text)
        return "  ·  ".join(bits)

    def _shield(self, sh):
        """보호막 {hp, maxhp(레이드는 max), left(초)}. 없으면 걷는다."""
        sh = sh if isinstance(sh, dict) else None
        self._shield_now = dict(sh) if sh else None
        try:
            if not sh:
                self.cv.itemconfigure(self.shield_bg, state="hidden")
                self.cv.itemconfigure(self.shield_bar, state="hidden")
                self.cv.itemconfigure(self.shield_text, text="")
                return
            hp = max(0, int(sh.get("hp", 0) or 0))
            top = sh.get("maxhp") or sh.get("max") or 1
            self.cv.itemconfigure(self.shield_bg, state="normal")
            self.cv.itemconfigure(self.shield_bar, state="normal")
            self._bar(self.shield_bar, self.shield_geom, hp / float(top))
            note = "보호막 %s" % format(hp, ",")
            left = _left_of(sh.get("left"))
            if left:
                note += "  ·  %d초 안에 깨야 한다" % int(math.ceil(left))
            self.cv.itemconfigure(self.shield_text, text=note)
        except tk.TclError:
            pass

    def _gauge(self, i):
        """그 자리의 지금 게이지 (0~1) - 받은 {v, rate} 에 흐른 시간을 더한다."""
        p = self._player(i)
        if not p or p.get("out") or p.get("left"):
            return 0.0
        g = p.get("gauge") if isinstance(p.get("gauge"), dict) else {}
        if p.get("frozen"):
            return gauge_at(g, 0)
        now = time.monotonic()
        if i == self.me and self._reset_at is not None:
            return gauge_at({"v": 0.0, "rate": g.get("rate") or 0.0}, now - self._reset_at)
        if p.get("ready"):
            return 1.0
        return gauge_at(g, now - self._snap)

    def _paint_round(self):
        star = self._star()
        n = sum(1 for p in self.view.get("players") or [] if isinstance(p, dict) and not p.get("left"))
        try:
            self.cv.itemconfigure(self.round_text, text=("★%d  ·  %d명" % (star, n)) if star else "%d명" % n)
        except tk.TclError:
            pass
        mods = [m.get("name") or m.get("kind") for m in self.view.get("mods") or [] if isinstance(m, dict)]
        self._paint_count(("오늘의 기운: " + " · ".join(x for x in mods if x)) if mods else "")

    def _paint_timer(self):
        left = self._time_left()
        if left is None or self._result_shown:
            text, danger = "", False
        else:
            sec = int(math.ceil(left))
            text, danger = "남은 %d:%02d" % (sec // 60, sec % 60), sec <= 30
        if getattr(self, "_timer_last", None) != (text, danger):
            self._timer_last = (text, danger)
            self._paint_timer_text(text, danger)

    def _paint_tele(self, now):
        t = self._tele
        if t and now > t["until"] + TELE_GRACE:
            self._tele = t = None
        st = "normal" if t else "hidden"
        if self._cfgs.get((self.tele_box, "state")) != st and st == "normal":
            try:
                self.cv.tag_raise("tele")
            except tk.TclError:
                pass
        for item in self.tele_items:
            self._cfg(item, state=st)
        if not t:
            return
        left = max(0.0, t["until"] - now)
        self._bar(self.tele_bar, self.tele_bar_geom, left / t["total"] if t["total"] else 0.0)
        kind = t.get("kind")
        self._cfg(self.tele_name, text=t.get("name") or TELE_KR.get(kind) or "큰 기술")
        who = [self._player(p).get("name") or "%d번" % (p + 1) for p in tele_targets(t)]
        self._cfg(self.tele_kind, text=(TELE_KR.get(kind, "예고") + ((" → " + ", ".join(who)) if who else "")))
        tip = TELE_TIP.get(kind, "")
        if kind == "channel":
            ch = self._channel or t
            if ch.get("need"):
                tip = "서로 다른 타입 %d / %d - 파티 타입을 나눠 맞히면 끊긴다" % (int(ch.get("got") or 0), int(ch["need"]))
        self._cfg(self.tele_tip, text=tip)
        self._cfg(self.tele_secs, text="%.1f초" % left)

    def _paint_live(self):
        """게이지 · 예고 · 남은 시간 · 준비 빛 · 기술 칸 - TICK_MS 마다."""
        if not self.alive or getattr(self, "cv", None) is None:
            return
        now = time.monotonic()
        age = now - self._snap
        boss = self.view.get("boss") or {}
        tele = self._tele if (self._tele and now <= self._tele["until"] + TELE_GRACE) else None
        self._bar(self.boss_gauge, self.boss_gauge_geom, gauge_at(boss.get("gauge"), 0 if tele else age))
        self._cfg(self.boss_gauge, fill="#7d6a8f" if tele else "#ff9f43")
        targets = set(tele_targets(tele)) if tele and (tele.get("kind") in TARGETED or tele.get("target") is not None) \
            else set()
        pulse = int(now * 4) % 2
        for i, it in self.slots.items():
            p = self._player(i)
            g = self._gauge(i)
            frozen = bool(p.get("frozen")) and not p.get("out")
            ready = g >= READY - 1e-6 and not frozen and not p.get("out") and not p.get("left")
            self._bar(it["gbar"], it["ggeom"], g)
            self._cfg(it["gbar"], fill="#ffd23c" if ready else ("#9fd8ff" if frozen else "#58b6ff"))
            self._cfg(it["glow"], state="normal" if ready else "hidden", outline="#ffd23c" if pulse else "#ff9f1a")
            self._cfg(it["ice"], state="normal" if frozen else "hidden")
            hit = i in targets
            self._cfg(it["ring"], state="normal" if hit else "hidden")
            self._cfg(it["target"], text="▼ 표적" if hit else "")
            mark, color = self._seat_mark(i, p, ready)
            self._cfg(it["mark"], text=mark, fill=color)
        self._paint_tele(now)
        self._cfg(self.status_text, text=self._boss_bits(now))
        self._paint_timer()
        self._refresh_ready()

    def _live(self):
        self._tick_job = None
        if not self.alive:
            return
        try:
            self._paint_live()
        except tk.TclError:
            pass
        except Exception:                                   # noqa: BLE001
            import traceback
            config.log("균열 판 창 그리기 오류:\n%s" % traceback.format_exc())
        self._tick_job = self.root.after(TICK_MS, self._live)

    # ---------------- 받기 ----------------
    def on_push(self, ev):
        """소켓이 민 것 ({"t": "rift", "kind": ...}). 모르는 kind 는 그냥 둔다."""
        if not self.alive or not isinstance(ev, dict):
            return
        self._last_push = time.monotonic()
        kind = ev.get("kind")
        if kind not in ("room", "events", "sync", "over"):
            return
        rid = ev.get("room")
        rid = rid.get("id") if isinstance(rid, dict) else rid
        if rid is not None and self.room.get("id") is not None and rid != self.room.get("id"):
            return                                   # 다른 (앞의) 방의 것
        try:
            self.take(ev, over=(kind == "over"))
        except Exception:                                   # noqa: BLE001
            import traceback
            config.log("균열 밀기를 못 그렸습니다 (%s):\n%s" % (kind, traceback.format_exc()))

    def take(self, data, over=False, since=None):
        """방 답 · 밀기 · 행동 답을 받는다: 지금의 일은 바로, 나머지 일은 줄에, 그림은 맞추고, 끝났으면 결과."""
        if not self.alive or not isinstance(data, dict):
            return
        if self._result_shown:
            self._take_extra(data)           # 끝난 뒤의 밀기는 잡기 정보만 (잡는 장면을 판 그림이 덮지 않게)
            return
        room = room_of(data)
        if room is not data:
            self.room.update((k, v) for k, v in room.items() if k not in ("view", "battle", "events"))
        self._take_extra(data)
        self._misses = 0
        view = view_of(data)
        if view is not None:
            self._clock_from(view)
        events = self._fresh(data, [e for e in (data.get("events") or []) if isinstance(e, dict)], since)
        visual = []
        for ev in events:
            if ev.get("t") in STATE_EVENTS:
                self._state_event(ev)
            else:
                visual.append(ev)
        if visual and not self._result_shown:
            self._enqueue(visual)
        if view is not None:
            self.sync_view(view)
        res = result_of(view, data) if (view is not None or over) else None
        if over and not res:
            res = data.get("result") if data.get("result") in ("won", "lost", "timeout") else None
        if res:
            self._over(res, data)

    def _fresh(self, data, events, since=None):
        """앞서 받은 일 묶음(seq)은 뺀다 - 행동 답과 밀기, 밀기와 방 답이 같은 묶음을 실어 온다.
        since 로 물은 답은 (since, seq] 의 묶음을 다 담는다."""
        seq = data.get("seq")
        if not events or not isinstance(seq, int) or isinstance(seq, bool):
            return events
        if since is not None:
            got = range(int(since) + 1, seq + 1)
            if seq in self._applied:
                return []
        else:
            got = (seq,)
            if seq in self._applied:
                return []
        self._applied.update(got)
        self._ev_hi = max(self._ev_hi, seq)
        if len(self._applied) > 2000:
            keep = sorted(self._applied)[-1000:]
            self._applied = set(keep)
        return events

    def sync_view(self, view):
        """서버의 판 그림으로 맞춘다. 게이지 · 예고 · 남은 시간은 바로, 체력 · 도트는 재생이 끝나면."""
        old_n = self._n()
        self.view = view
        self._snap = time.monotonic()
        me = view.get("me")
        if isinstance(me, int) and not isinstance(me, bool):
            self.me = me
        if self._reset_at is not None:
            g = self._mine().get("gauge") or {}
            try:
                low = float(g.get("v") or 0.0) < 0.5
            except (TypeError, ValueError):
                low = True
            if (low and not self._mine().get("ready")) or time.monotonic() - self._reset_at > 3.0:
                self._reset_at = None
        if "tele" in view:
            self._take_tele(view.get("tele"))
        self._ind_from_view(view)
        if self._n() != old_n and self.slots:
            self._scene()                     # 자리 수가 바뀌었다 - 장면을 새로 짓는다
            self._restore()
            return
        if self._playing:
            self._pending_view = True
        else:
            self._sync_bodies()
        self._paint_round()
        if not self._result_shown and not self._switching and self._sig() != self._moves_sig:
            self.show_commands()
        self._paint_live()

    def sync(self, room):
        """(레이드 창의 이름) 방 답을 받는다."""
        self.take(room)

    def play(self, events, data=None):
        """(레이드 창의 이름) 일을 받는다."""
        self.take(dict(data or {}, events=events))

    def _poll(self):
        """레이드 창의 라운드 폴링은 쓰지 않는다 (_watch 가 한다)."""
        return None

    def _mark_seen(self):
        return None

    def _sync_bodies(self):
        boss = self.view.get("boss") or {}
        if boss:
            cur = self.shown.get(BOSS)
            if not cur or cur.get("num") != boss.get("num") or bool(cur.get("fainted")) != bool(boss.get("fainted")) \
                    or cur.get("tera") != boss.get("tera"):
                if not (self._throwing or self._ball_resting()):
                    self.set_mon(BOSS, boss, boss=True)
            else:
                self.shown[BOSS] = dict(boss)
                self._paint(BOSS)
            self._shield(boss.get("shield"))
        for i, p in enumerate(self.view.get("players") or []):
            if i not in self.sprite or not isinstance(p, dict):
                continue
            mon = p.get("mon") or {}
            cur = self.shown.get(i)
            if not cur or cur.get("num") != mon.get("num") or bool(cur.get("fainted")) != bool(mon.get("fainted")) \
                    or cur.get("tera") != mon.get("tera"):
                self.set_mon(i, mon)
            else:
                self.shown[i] = dict(mon)
                self._paint(i)

    def _ball_resting(self):
        try:
            return bool(self.cv.find_withtag("rift_ball"))
        except tk.TclError:
            return False

    def _take_tele(self, t, lag=0.0):
        """예고 {id, kind, name, left|secs, target} 를 띠에 건다 (None 이면 걷는다)."""
        if not isinstance(t, dict):
            self._tele = None
            return
        tid = t.get("id")
        left = _left_of(t.get("left") if t.get("left") is not None else t.get("secs"))
        left = max(0.0, (left or 0.0) - max(0.0, lag))
        secs = _left_of(t.get("secs")) or 0.0
        total = max(secs, self._tele_total.get(tid, 0.0), left, 0.1)
        self._tele_total[tid] = total
        self._tele = {"id": tid, "kind": t.get("kind"), "name": t.get("name"), "total": total,
                      "until": time.monotonic() + left, "target": t.get("target"),
                      "targets": list(t.get("targets") or []), "need": t.get("need"), "got": t.get("got")}

    def _ind_from_view(self, view):
        """판 그림이 실어 준 보스 상태 (자세 · 흡수 · 폼) · 판 효과 (반전 · 가속 · 날씨 · 빈틈). 칸이 있으면 그것이 맞다."""
        boss = view.get("boss") or {}
        eff = view.get("effects") or {}
        dex = getattr(self.app, "dex", None)
        now = time.monotonic()
        for kind, src in (("stance", boss), ("absorb", boss), ("form", boss), ("room", eff), ("haste", eff),
                          ("weather", eff), ("gap", eff), ("wake", eff)):
            if not isinstance(src, dict) or kind not in src:
                continue
            got = ind_label(kind, src.get(kind), dex, now)
            if got is None:
                self._ind.pop(kind, None)
            else:
                self._ind[kind] = got
        if isinstance(eff.get("channel"), dict):
            self._channel = dict(eff["channel"])
            got = channel_label(self._channel, now)
            if got is not None:
                self._ind["channel"] = got
        elif "channel" in eff:
            self._channel = None
            self._ind.pop("channel", None)
        if "inverted" in eff:
            # 게이지 반전은 균열의 반전(room) 과 사람의 트릭룸이 겹치면 풀린다 - 엔진의 inverted 가 맞다
            if eff.get("inverted"):
                room = _left_of(eff.get("room")) or 0.0
                text = "반전 (느린 쪽이 빨리)" if room > 0 else "트릭룸 (느린 쪽이 빨리)"
                self._ind["room"] = (text, (now + room) if room > 0 else None)
            elif eff.get("trickroom") and (_left_of(eff.get("room")) or 0) > 0:
                self._ind["room"] = ("반전 + 트릭룸 (그대로)", None)
            else:
                self._ind.pop("room", None)
        if isinstance(view.get("mods"), list):
            self.view["mods"] = view["mods"]

    def _set_player(self, p, **kw):
        players = self.view.get("players") or []
        for i in (p if isinstance(p, (list, tuple)) else [p]):
            if isinstance(i, int) and 0 <= i < len(players) and isinstance(players[i], dict):
                players[i].update(kw)

    def _state_event(self, ev, quiet=False):
        """예고 · 자세 · 얼음 · 준비 ... 를 받은 자리에서 칠한다 (줄을 서지 않는다)."""
        t = ev.get("t")
        p = ev.get("p")
        lag = self._lag(ev)
        dex = getattr(self.app, "dex", None)
        text = ev.get("text")
        flash = None
        if t == "tele":
            old = self._tele
            moved = bool(ev.get("redirect")) or bool(
                old and ev.get("id") is not None and old.get("id") == ev.get("id")
                and tele_targets(old) != tele_targets(ev))
            self._take_tele(dict(ev, left=ev.get("secs")), lag)
            if moved:
                who = [self._player(i).get("name") or "%d번" % (i + 1) for i in tele_targets(ev)
                       if isinstance(i, int)]
                flash = ("표식이 %s 에게 옮겨 갔다!" % ", ".join(who)) if who else "표식이 옮겨 갔다!"
            elif not quiet:
                self._shake(BOSS, 4)
        elif t == "teleEnd":
            if self._tele and (ev.get("id") is None or ev.get("id") == self._tele.get("id")):
                self._tele = None
        elif t in ("stance", "absorb", "room", "gap", "haste", "form"):
            val = dict((k, v) for k, v in ev.items() if k not in ("t", "at", "p", "text", "who", "pat"))
            if t in ("room", "gap") and "secs" not in val:
                val = True
            if t == "form":
                val = ev.get("name") or True
            got = ind_label(t, val, dex)
            if got is not None:
                text_i, until = got
                self._ind[t] = (text_i, (until - lag) if until is not None else None)
                flash = {"stance": "반사 자세!", "absorb": "흡수 자세!", "room": "시간이 뒤틀렸다!",
                         "gap": "빈틈! 받는 데미지 x1.5", "haste": "보스가 빨라졌다!",
                         "form": "폼 체인지!"}.get(t)
            else:
                self._ind.pop(t, None)                # 끝났다 (cat · type None, secs 0)
            if t == "form" and (ev.get("num") or ev.get("look")):
                mon = dict(self.shown.get(BOSS) or self.view.get("boss") or {})
                mon["num"] = ev.get("num") or ev.get("look")
                if ev.get("name"):
                    mon["formKr"] = ev["name"]
                self.set_mon(BOSS, mon, boss=True)
        elif t == "channel":
            left = _left_of(ev.get("secs"))
            self._channel = {"need": ev.get("need"), "got": ev.get("got"), "type": ev.get("typeKr"),
                             "until": (time.monotonic() + max(0.0, left - lag)) if left else None}
            got = channel_label(self._channel)
            if got is not None:
                self._ind["channel"] = got
            if ev.get("typeKr") and not quiet:
                flash = "%s 타입 적중! (%s)" % (ev["typeKr"], got[0] if got else "")
        elif t == "channelCut":
            self._channel = None
            self._ind.pop("channel", None)
            if self._tele and self._tele.get("kind") == "channel":
                self._tele = None
            flash = "기를 끊었다!"
        elif t == "freeze":
            self._set_player(p, frozen=True, ready=False)
            flash = "얼어붙었다!"
        elif t == "thaw":
            self._set_player(p, frozen=False)
            flash = "얼음이 녹았다!"
        elif t == "rewind":
            mon = self.shown.get(BOSS)
            if mon is not None and ev.get("hp") is not None:
                mon["hp"] = ev.get("hp")
                if ev.get("maxhp"):
                    mon["maxhp"] = ev["maxhp"]
                self._paint(BOSS)
            flash = "시간이 되감겼다!"
        elif t == "wake":
            self._ind.pop("wake", None)
            flash = "보스가 깨어났다!"
        elif t == "ready":
            pl = self._player(p) if isinstance(p, int) else {}
            g = dict(pl.get("gauge") or {})
            g["v"] = 1.0
            self._set_player(p, ready=True, gauge=g)
            if p == self.me:
                self._reset_at = None
                if not quiet and not self._result_shown:
                    self.say("준비! 기술을 고르세요.")
                text = None
        elif t == "mods":
            if isinstance(ev.get("mods"), list):
                self.view["mods"] = ev["mods"]
                self._paint_round()
        elif t == "auto":
            self._set_player(p, ready=False)
            if p == self.me:
                self._reset_at = time.monotonic()
                if not quiet:
                    self.say("10초 안에 고르지 않아 저절로 기술을 썼습니다.")
                text = None
        if flash and not quiet:
            self._flash(flash, "#c9a0ff" if t in ("room", "haste", "wake", "rewind", "form") else
                        ("#9fd8ff" if t in ("freeze", "thaw") else "#ffe6b8"))
        if text and not quiet and t not in ("pulse",):
            self.say(text)

    # ---------------- 재생 (짧게) ----------------
    def _enqueue(self, events):
        self.queue.extend(FX.annotate(list(events)))
        if not self._playing:
            self._playing = True
            self._next()

    def _next(self):
        if not self.alive:
            return
        self.zoom_use()
        if not self.queue:
            self._playing = False
            if self._pending_view:
                self._pending_view = False
                self._sync_bodies()
            if self._over_pending:
                res, data = self._over_pending
                self._over_pending = None
                self._finish_over(res, data)
            return
        ev = self.queue.pop(0)
        fast = self._hurry or len(self.queue) >= MAX_QUEUE or self._stale(ev)
        try:
            wait = self._apply_fast(ev) if fast else self._apply(ev)
        except Exception:                                   # noqa: BLE001
            import traceback
            config.log("균열 일을 못 그렸습니다 (%s):\n%s" % (ev.get("t"), traceback.format_exc()))
            wait = 0
        if wait is None:
            return                                  # 연출이 끝나면 스스로 _next 를 부른다
        self.later(max(1, int(wait)), self._next)

    def _seat_event(self, ev, quiet=False):
        """전멸(out) · 나감(leave) · 보호막(shieldUp · shield · shieldHeld · shieldBreak) · 끝(over). 기다릴 ms."""
        t = ev.get("t")
        p = ev.get("p")
        text = ev.get("text")
        if t in ("out", "leave"):
            if isinstance(p, int):
                if t == "out":
                    self._set_player(p, out=True, ready=False, frozen=False)
                else:
                    self._set_player(p, left=True, ready=False, frozen=False)
                    self.hiding.forget(p)
                if p == self.me and not self._result_shown:
                    self.show_commands()             # 내 자리는 구경으로
                self._paint_round()
            if not quiet and t == "out":
                self._flash("전멸!" if p != self.me else "모두 쓰러졌다... 구경으로", U.DANGER)
            wait = STEP_MS
        elif t == "shieldUp":
            left = _left_of(ev.get("secs"))
            if left is not None:
                left = max(0.0, left - self._lag(ev))
            self._shield({"hp": ev.get("hp", 0), "maxhp": ev.get("maxhp") or ev.get("hp") or 1, "left": left})
            if not quiet:
                self._flash(text or "보호막!", "#6fb3ff")
            wait = STEP_MS + 250
        elif t == "shield":
            sh = dict(self._shield_now or (self.view.get("boss") or {}).get("shield") or {})
            if ev.get("hp") is not None:
                sh["hp"] = ev["hp"]
            if ev.get("maxhp"):
                sh["maxhp"] = ev["maxhp"]
            self._shield(sh)
            if not quiet:
                self._shake(BOSS, 4)
            wait = 320
        elif t in ("shieldHeld", "shieldBreak"):
            self._shield(None)
            if not quiet:
                self._flash(text or ("보호막을 깼다!" if t == "shieldBreak" else "보호막을 못 깼다!"),
                            "#6fb3ff" if t == "shieldBreak" else U.DANGER)
            wait = STEP_MS + 250
        else:                                       # over - 결과 칸은 over 밀기 · 판 그림이 연다
            self.hiding.forget_all()
            wait = STEP_MS
        if text and not quiet:
            self.say(text)
        return wait

    def _apply(self, ev):
        t = ev.get("t")
        if t in STATE_EVENTS:
            self._state_event(ev)
            return 40
        if t in SEAT_EVENTS:
            return min(STEP_CAP, int(self._seat_event(ev) * SPEED) + 120)
        w = RB.RaidBattleWindow._apply(self, ev)
        if w is None:
            return None
        return min(STEP_CAP, int(w * SPEED))

    def _apply_fast(self, ev):
        """늦었다 - 연출 없이 상태만. 체력은 줄이 끝나면 판 그림으로 맞춘다."""
        t = ev.get("t")
        key = RB._key(ev)
        if t in STATE_EVENTS:
            self._state_event(ev, quiet=True)
        elif t in SEAT_EVENTS:
            self._seat_event(ev, quiet=True)
        elif t == "switch" and key is not None:
            self.hiding.forget(key)
            self.set_mon(key, ev.get("mon"), boss=(key == BOSS))
        elif t == "recall" and key is not None:
            self.hiding.forget(key)
            self._stop_anim(key)
            try:
                self.cv.itemconfigure(self.sprite[key], image="")
            except (KeyError, tk.TclError):
                pass
        elif t == "faint" and key is not None:
            self.hiding.forget(key)
            self._stop_anim(key)
            try:
                self.cv.itemconfigure(self.sprite[key], image="")
            except (KeyError, tk.TclError):
                pass
            mon = self.shown.get(key)
            if mon is not None:
                mon["hp"], mon["fainted"] = 0, True
                self._paint(key, 0)
        elif t in ("hit", "heal", "recoil", "chip") and key is not None and ev.get("hp") is not None:
            tkey = (BOSS if ev.get("target") == "foe" else ev.get("p")) if t == "hit" else key
            mon = self.shown.get(tkey)
            if mon is not None:
                mon["hp"] = ev["hp"]
                self._paint(tkey)
        elif t in ("mega",) or (t == "msg" and (ev.get("transform") or ev.get("look"))):
            mon = self.shown.get(key) if key is not None else None
            if mon is not None:
                mon = dict(mon)
                mon["num"] = ev.get("num") or ev.get("transform") or ev.get("look") or mon.get("num")
                self.set_mon(key, mon, boss=(key == BOSS))
        if ev.get("text") and t not in ("pulse",):
            self.say(ev["text"])
        return 0

    def _play_fx(self, ev, src, dst):
        """기술 연출 - FX_CAP 에서 끊고 다음으로 (실시간이라 기다리지 않는다)."""
        if self.fx is not None:
            try:
                self.fx.stop()
            except Exception:                               # noqa: BLE001
                pass
            self.fx = None
        state = {"done": False}
        holder = {}

        def done():
            if state["done"] or not self.alive:
                return
            state["done"] = True
            if self.fx is holder.get("fx"):
                self.fx = None
            self.later(30, self._next)

        def cap():
            if state["done"]:
                return
            fx = holder.get("fx")
            if fx is not None:
                try:
                    fx.stop()
                except Exception:                           # noqa: BLE001
                    pass
            done()

        self._fx_done = done
        try:
            k = FX_SCALE * Z.K
            self._fx_actor = src
            (sx, sy), (tx, ty) = self._center(src), self._center(dst)
            fx = FX.Effect(_FxStage(self, k), self._find_move(ev), (sx / k, sy / k), (tx / k, ty / k), done,
                           who="me" if src != BOSS else "foe", ev=ev, keys=(src, dst))
            holder["fx"] = fx
            self.fx = fx
            self.effects = [e for e in self.effects if not e.dead] + [fx]
            self.later(FX_CAP, cap)
            fx.play()
        except Exception:                                   # noqa: BLE001
            done()
        return None

    # ---------------- 명령 ----------------
    def _sig(self):
        mine = self._mine()
        mv = tuple((m.get("key"), m.get("pp"), bool(m.get("blocked")), m.get("kr"))
                   for m in (self.view.get("moves") or [])[:4] if isinstance(m, dict))
        g = self._gimmick() or {}
        return (self.me, bool(mine.get("out")), bool(mine.get("left")), mv, bool(self._can("canMega")),
                g.get("canTera"), tuple(z.get("key") for z in g.get("zMoves") or [] if isinstance(z, dict)),
                self._active_slot(), tuple(bool(x.get("fainted")) for x in self._team()))

    def show_commands(self):
        if not self.alive:
            return
        self.zoom_use()
        if self._result_shown:
            return self._paint_result()
        self._switching = False
        self._moves_sig = self._sig()
        mine = self._mine()
        BK.clear(self)
        if self.me is None or mine.get("out") or mine.get("left"):
            self.mega.show(False)
            self.gim.hide()
            self._cells = {}
            why = ("데리고 온 포켓몬이 모두 쓰러졌습니다." if mine.get("out")
                   else ("판에서 나왔습니다." if mine.get("left") else "구경하는 중입니다."))
            self._paint_wait(why, None, quiet=True)
            self.say(why + " 남은 사람들이 싸우고 있습니다.")
            return
        self.mega.show(bool(self._can("canMega")))
        self.gim.show(self._gimmick() or None)
        moves = [self.gim.decorate(m) for m in (self.view.get("moves") or [])[:4] if isinstance(m, dict)]
        self._paint_moves(moves, self._can_switch())
        BK.shown(self, moves)
        self._refresh_ready(force=True)

    def _paint_moves(self, moves, can_switch):
        for w in self.left.winfo_children():
            w.destroy()
        self._cells = {}
        grid = tk.Frame(self.left, bg=U.BG)
        grid.pack(fill="both", expand=True)
        for i, m in enumerate(moves):
            self._move_cell(grid, i, m)
        for c in (0, 1):
            grid.grid_columnconfigure(c, weight=1, uniform="mv")
        for r in (0, 1):
            grid.grid_rowconfigure(r, weight=1, uniform="mvr")
        self._sw_state = None
        self.leave_btn.configure(state="normal")
        self.hint.configure(text=HINT)

    def _move_cell(self, grid, i, m):
        col = U.TYPE_COLOR.get(m.get("type"), U.BG3)
        dead = (m.get("pp") or 0) <= 0 or bool(m.get("blocked"))
        need = move_need(m, getattr(self.app, "dex", None))
        bg = "#23283a"
        cell = tk.Frame(grid, bg=bg, highlightthickness=2, highlightbackground=U.LINE)
        cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
        body = tk.Frame(cell, bg=bg)
        body.pack(fill="x", expand=True)
        top = tk.Frame(body, bg=bg)
        top.pack(fill="x", padx=12, pady=(6, 0))
        name = tk.Label(top, text=m.get("kr") or m.get("key"), bg=bg, fg=U.FG_FAINT,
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
        if blocked_note(m):
            extra.append("오늘은 못 씀")
        elif need < READY:
            extra.append("빠름 %.1f" % need)
        if m.get("power"):
            extra.append("위력 %d" % m["power"])
        extra.append(("명중 %d" % m["acc"]) if m.get("acc") else "명중 —")
        el = tk.Label(bottom, text="  ·  ".join(extra), bg=bg, fg=U.FG_FAINT, font=U.FONT_XS)
        el.pack(side="left", padx=(8, 0))
        pp = tk.Label(bottom, text="PP %d/%d" % (m.get("pp") or 0, m.get("maxpp") or 0), bg=bg,
                      fg=U.DANGER if dead else U.FG_FAINT, font=(U.FAMILY, U.pt(9), "bold"))
        pp.pack(side="right")
        key = m.get("key")
        c = {"key": key, "col": col, "need": need, "dead": dead, "state": None, "cell": cell, "note": blocked_note(m),
             "bgs": (cell, body, top, name, bottom, cl, el, pp), "name": name, "el": el, "pp": pp}
        for w in (cell, body, top, name, tchip, bottom, cl, el, pp):
            w.bind("<Enter>", lambda _e, mm=m: self.hint.configure(text=blocked_note(mm) or mm.get("desc") or ""))
            w.bind("<Button-1>", lambda _e, k=key: self.use_move(k))
        self._cells[key] = c
        self._paint_cell(c, "dead" if dead else "charging")

    def _paint_cell(self, c, state):
        if c["state"] == state:
            return
        c["state"] = state
        col = c["col"]
        if state == "ready":
            bg, hl, fg, sub, cur = shade(col, 0.42), col, "#ffffff", "#d7dcea", "hand2"
        elif state == "charging":
            bg, hl, fg, sub, cur = "#1b2030", U.LINE, U.FG_DIM, U.FG_FAINT, ""
        else:
            bg, hl, fg, sub, cur = "#23283a", U.LINE, U.FG_FAINT, U.FG_FAINT, ""
        try:
            for w in c["bgs"]:
                w.configure(bg=bg)
            c["cell"].configure(highlightbackground=hl, cursor=cur)
            c["name"].configure(fg=fg)
            c["el"].configure(fg=sub)
            c["pp"].configure(fg="#ffffff" if state == "ready" else (U.DANGER if c["dead"] else U.FG_FAINT))
        except tk.TclError:
            pass

    def _locked(self):
        mine = self._mine()
        return bool(self._acting or self._result_shown or mine.get("frozen") or mine.get("out")
                    or mine.get("left") or mine.get("waiting") or self.me is None)

    def _refresh_ready(self, force=False):
        """게이지에 따라 기술 칸 · 교체 단추를 켜고 끈다 (바뀐 것만)."""
        g = self._gauge(self.me) if self.me is not None else 0.0
        locked = self._locked()
        for c in list(self._cells.values()):
            if c["dead"]:
                st = "dead"
            elif not locked and g >= c["need"] - 1e-6:
                st = "ready"
            else:
                st = "charging"
            if force:
                c["state"] = None
            self._paint_cell(c, st)
        sw = "normal" if (not locked and not self._switching and g >= READY - 1e-6 and self._can_switch()
                          and not self._result_shown) else "disabled"
        if force or sw != self._sw_state:
            self._sw_state = sw
            try:
                self.switch_btn.configure(state=sw)
            except tk.TclError:
                pass

    def move_ready(self, key):
        """그 기술을 지금 누를 수 있나 (검사도 본다)."""
        self._refresh_ready()
        c = self._cells.get(key)
        return bool(c is not None and c["state"] == "ready")

    def use_move(self, key):
        if self.move_ready(key):
            return self._send("move", move=key)
        c = self._cells.get(key)
        if c is not None and c.get("note") and not self._result_shown:
            self.say(c["note"])
            return None
        if c is None or c["dead"] or self._result_shown or self._acting:
            return None
        if self._mine().get("frozen"):
            self.say("얼어서 움직일 수 없다! 동료의 불꽃 기술로 녹일 수 있다.")
        else:
            self.say("아직 게이지가 차지 않았습니다." if c["need"] >= READY
                     else "우선도 기술은 게이지 %.1f 부터 쓸 수 있습니다." % c["need"])
        return None

    def open_switch(self):
        BK.clear(self)
        self.zoom_use()
        if self._result_shown:
            return
        self._switching = True
        self.mega.show(False)
        self.gim.hide()
        self._cells = {}
        self._paint_switch({"team": self._team(), "slot": self._active_slot()}, False, None)

    def _paint_switch(self, me, forced, ask):
        RB.RaidBattleWindow._paint_switch(self, me, forced, ask)
        self._sw_state = "disabled"
        self.hint.configure(text=SWITCH_HINT)

    def do_switch(self, slot):
        if self._locked() or self._gauge(self.me) < READY - 1e-6:
            return self.say("게이지가 다 차야 교체할 수 있습니다.")
        self._send("switch", slot=slot)

    def _send(self, kind, move="", slot=-1):
        if self._acting or self._result_shown or not self.alive:
            return None
        mega = self.mega.take() if kind == "move" else False
        z = self.gim.take(move) if kind == "move" else False
        tera = self.gim.take_tera() if kind == "move" else False
        self._acting = True
        self._reset_at = time.monotonic()          # 서버도 쓴 자리에서 게이지를 0 부터 - 두 번 누르지 않게
        if self._switching:
            self.show_commands()
        self._refresh_ready(force=True)

        def done(r, err):
            self._acting = False
            if not self.alive:
                return
            if err:
                self._reset_at = None
                self.say(getattr(err, "message", str(err)))
                self._refresh_ready(force=True)
                return
            if isinstance(r, dict):
                self.take(r)
            self._refresh_ready(force=True)
        run_async(self.root, lambda: self.app.api.rift_act(kind, move, slot,
                                                          **ui_gimmick.act_kwargs(mega, z, tera)), done)
        return True

    # ---------------- 묻기 (소켓이 없을 때) ----------------
    def _watch(self):
        self._watch_job = None
        if not self.alive:
            return
        self._watch_job = self.root.after(WATCH_MS, self._watch)
        if self._polling or self._result_shown:
            return
        if socket_live(self.app) and time.monotonic() - self._last_push < QUIET_SEC:
            return
        self._polling = True
        self.polls += 1
        since = self._ev_hi or self._base_seq or None

        def done(r, err):
            self._polling = False
            if not self.alive or self._result_shown:
                return
            if err:
                if getattr(err, "status", 0) == 404:
                    self._missing()
                return
            if not isinstance(r, dict) or (view_of(r) is None and not room_of(r).get("state")):
                return self._missing()
            if room_of(r).get("state") in ("none", "gone"):
                return self._missing()
            self.take(r, since=since if r.get("events") is not None else None)
        run_async(self.root, lambda: self.app.api.rift_room(since), done)

    def _missing(self):
        """방을 물었는데 없다. 잇달아 MISS_LIMIT 번이면 판이 끊긴 것이다 (서버가 다시 켜졌다)."""
        self._misses += 1
        if self._misses >= MISS_LIMIT and not self._result_shown:
            self._over("cut", {})

    # ---------------- 끝 ----------------
    def _over(self, res, data):
        if self._result_shown:
            return
        self._take_extra(data or {})
        if self._playing and self.queue:
            self._hurry = True                     # 남은 일은 연출 없이
            self._over_pending = (res, data)
            return
        self._finish_over(res, data)

    def _finish_over(self, res, data):
        if self._result_shown or not self.alive:
            return
        self._result = res
        self._tele = None
        self.queue = []
        self.hiding.forget_all()
        if res != "cut":
            self._sync_bodies()
        # 잡기: 서버의 over 밀기 · 끝난 방은 clear(이번에 깼나) · canClaim(그 전설을 아직 안 잡았고 권리도 없나) ·
        # nextStar 를 준다. canClaim 이 거짓이면 이미 권리가 있거나 잡은 것 - 이벤트 탭 자료로 어느 쪽인지 본다.
        self._claim_info = {}
        if res != "won":
            self.claim_state = None
        elif self.extra.get("clear") is False:
            self.claim_state = "cannot"
            self._claim_info = {"why": "판에서 나가 이번 클리어는 받지 못했다."}
        elif self.extra.get("canClaim") is False:
            self.claim_state = "checking"
            self._recheck_claim(self._legend(), "")
        else:
            self.claim_state = "ask"
        self.show_result()
        if res not in ("cut", "cancelled"):
            run_async(self.root, lambda: self.app.api.rift_seen(), lambda _r, _e: None)
        fn = getattr(getattr(self.app, "rift", None), "fight_over", None)
        if callable(fn):
            try:
                fn(res)
            except Exception:                              # noqa: BLE001
                pass

    def show_result(self):
        BK.clear(self)
        self.hiding.forget_all()
        if self._result_shown:
            return
        self._result_shown = True
        self._refresh_ready(force=True)
        self._paint_result()
        self._paint_live()

    def _paint_result(self):
        self.zoom_use()
        self.hide_commands()
        res = self._result or "lost"
        boss = self._boss_kr()
        star = self._star()
        lines = []
        buttons = []
        if res == "won":
            title = "균열을 닫았다!"
            lines.append("%s 을(를) 쓰러뜨렸다!%s" % (boss, (" (★%d)" % star) if star else ""))
            secs = self.extra.get("secs")
            if secs:
                lines.append("걸린 시간 %d분 %d초" % (int(secs) // 60, int(secs) % 60))
            if self.extra.get("first"):
                lines.append("이 ★ 의 서버 첫 클리어! 이벤트 탭의 첫 클리어 기록에 남는다.")
            if self.extra.get("new") and self.extra.get("nextStar"):
                lines.append("★%d 가 열렸다." % int(self.extra["nextStar"]))
            cs = self.claim_state
            if cs == "ask":
                if self.extra.get("nextStar"):
                    lines.append("전설은 한 번만 잡을 수 있다. 이 ★ 로 잡을까, 더 높은 ★ 에서 잡을까? (★ 가 높을수록 좋은 개체)")
                    later = ("더 높은 ★에서 잡기", self.claim_later, False, "later_btn")
                else:
                    lines.append("전설은 한 번만 잡을 수 있다. 지금 잡을까? (이벤트 탭에서 나중에 잡아도 된다)")
                    later = ("나중에", self.claim_later, False, "later_btn")
                buttons = [("이 ★로 잡기", self.claim, True, "claim_btn"), later]
            elif cs in ("asking", "checking"):
                lines.append("잡기 권리를 받는 중..." if cs == "asking" else "잡기 권리를 살펴보는 중...")
            elif cs in ("right", "has_right"):
                rs = self._claim_info.get("star") or star
                lines.append("★%d 잡기 권리가 있다! 볼을 던져 잡자 (도망치지 않는다). 나중에 이벤트 탭에서 던져도 된다." % rs
                             if rs else "잡기 권리가 있다! 볼을 던져 잡자 (도망치지 않는다).")
                buttons = [("볼 던지기", self.open_ball_menu, True, "throw_btn"),
                           ("나중에", self.close, False, "close_btn")]
            elif cs == "caught":
                got = self._caught or {}
                mon = got.get("mon") or {}
                lines.append(got.get("message") or (CAUGHT_TEXT % (mon.get("nickname") or mon.get("name") or boss)))
                where = WHERE_TEXT.get(got.get("where"))
                if where and not got.get("message"):
                    lines.append(where)
            elif cs == "later":
                lines.append("깬 ★ 는 남는다. 이벤트 탭의 전설 칸에서 언제든 그 ★ 로 잡기를 고를 수 있다.")
            elif cs == "done":
                lines.append("이 전설은 이미 잡았다.")
            elif cs == "cannot":
                lines.append(self._claim_info.get("why") or "이번에는 잡기 권리를 받을 수 없다.")
        elif res == "timeout":
            title = "시간 초과"
            lines.append("%s 은(는) 균열 너머로 사라졌다. 패턴을 살펴 다시 도전해 보자." % boss)
        elif res == "cut":
            title = "판이 끊겼습니다"
            lines.append("서버가 다시 켜지면서 진행 중이던 판이 사라졌습니다. 다시 모여 도전해 주세요.")
        elif res == "cancelled":
            title = "판이 열리지 않았습니다"
            lines.append(self.extra.get("note") or "판을 열지 못했습니다. 다시 모여 도전해 주세요.")
        elif res == "abandoned":
            title = "판이 끝났습니다"
            lines.append("모두 판에서 나갔다.")
        else:
            title = "전멸..."
            lines.append("모두 쓰러졌다. 오늘의 기운과 예고를 살펴 다시 도전해 보자.")
        if not buttons:
            buttons = [("닫기", self.close, True, "close_btn")]
        self._paint_result_panel(res, title, [natural(ln) for ln in lines], buttons)
        self.say(title)

    def _paint_result_panel(self, res, title, lines, buttons=None):
        color = U.ACCENT if res == "won" else U.DANGER
        for w in self.left.winfo_children():
            w.destroy()
        panel = tk.Frame(self.left, bg=U.BG2, highlightthickness=2, highlightbackground=color)
        panel.pack(fill="both", expand=True)
        inner = tk.Frame(panel, bg=U.BG2)
        inner.pack(fill="both", expand=True, padx=16, pady=10)
        side = tk.Frame(inner, bg=U.BG2)
        side.pack(side="right", fill="y", padx=(12, 0))
        for name in ("claim_btn", "later_btn", "throw_btn", "close_btn"):
            setattr(self, name, None)
        for text, cmd, primary, name in reversed(buttons or [("닫기", self.close, True, "close_btn")]):
            b = (U.PushButton(side, text, cmd, height=Z.base_h(38)) if primary
                 else U.ghost_button(side, text, cmd, height=Z.base_h(32)))
            b.pack(side="bottom", fill="x", pady=(0, 6))
            setattr(self, name, b)
        body = tk.Frame(inner, bg=U.BG2)
        body.pack(side="left", fill="both", expand=True)
        tk.Label(body, text=title, bg=U.BG2, fg=color, font=(U.FAMILY_BLACK, U.pt(20))).pack(anchor="w")
        for ln in lines:
            lab = tk.Label(body, text=ln, bg=U.BG2, fg=U.FG, font=U.FONT_S, anchor="w", justify="left")
            lab.pack(fill="x", pady=(2, 0))
            U.wrap_to_width(lab)
        try:
            self.leave_btn.configure(state="disabled")
            self.switch_btn.configure(state="disabled")
        except tk.TclError:
            pass

    # ---------------- 잡기 ----------------
    def claim(self):
        """'이 ★로 잡기' - 잡기 권리를 받는다. 받으면 볼 던지기."""
        if self.claim_state != "ask":
            return
        legend, star = self._legend(), self._star()
        self.claim_state = "asking"
        self._paint_result()

        def done(r, err):
            if not self.alive:
                return
            if err:
                self.say(getattr(err, "message", str(err)))
                if getattr(err, "status", 0) == 409:
                    return self._recheck_claim(legend, getattr(err, "message", ""))
                self.claim_state = "ask"
                return self._paint_result()
            r = r or {}
            if r.get("ballOptions") is not None:
                self.ball_opts = r["ballOptions"]
            got = (r.get("catch") or {}).get("star") or r.get("star") or star
            self._claim_info = dict(self._claim_info, state="right", star=got)
            self.claim_state = "right"
            self._paint_result()
            self.say("★%d 잡기 권리를 받았다! 볼을 던지자." % got)
        run_async(self.root, lambda: self.app.api.rift_claim(legend, star), done)

    def _recheck_claim(self, legend, why):
        """이미 잡았거나 권리가 있다 (409) - 이벤트 탭의 그 전설 상태를 다시 보고 맞는 단추를 낸다."""
        def done(r, err):
            if not self.alive:
                return
            from . import ui_rift
            card = ui_rift.find_legend(r if not err else None, legend) or {}
            c = ui_rift.catch_of(card)
            if c.get("state") == "right":
                self._claim_info = dict(c)
                if c.get("ballOptions") is not None:
                    self.ball_opts = c["ballOptions"]
                self.claim_state = "has_right"
            elif c.get("state") == "caught":
                self.claim_state = "done"
            else:
                self._claim_info = {"why": why}
                self.claim_state = "cannot"
            self._paint_result()
        run_async(self.root, lambda: self.app.api.rift(), done)

    def claim_later(self):
        if self.claim_state != "ask":
            return
        self.claim_state = "later"
        self._paint_result()

    def _ball_options(self):
        return ball_options(self.ball_opts, self.app)

    def open_ball_menu(self):
        if self.claim_state not in ("right", "has_right") or self._throwing or not self.alive:
            return None
        btn = getattr(self, "throw_btn", None)
        self._menu = ball_menu.popup(self.root, at_below(btn) if btn is not None else _At(0, 0),
                                     self._ball_options(), self.throw, on_close=self._menu_closed)
        return self._menu

    def _menu_closed(self):
        self._menu = None

    def throw(self, ball):
        if self.claim_state not in ("right", "has_right") or self._throwing or not self.alive:
            return
        ball = ball or "POKEBALL"
        kr = next((o.get("kr") for o in self._ball_options() if o.get("id") == ball), None) or "몬스터볼"
        legend = self._legend()
        self._throwing = True
        if self.throw_btn is not None:
            self.throw_btn.configure(state="disabled")
        self.say("%s 을(를) 던졌다!" % kr)

        def done(r, err):
            if not self.alive:
                return
            if err:
                self._throwing = False
                if self.throw_btn is not None:
                    self.throw_btn.configure(state="normal")
                return self.say(getattr(err, "message", str(err)))
            r = r or {}
            self.ball_opts = took_ball(self.app, r, ball, self.ball_opts)
            self._play_catch(r, ball, lambda: self._after_ball(r))
        run_async(self.root, lambda: self.app.api.rift_throw(legend, ball), done)

    def _after_ball(self, r):
        self._throwing = False
        if not self.alive:
            return
        if r.get("caught"):
            self._caught = r
            self.claim_state = "caught"
            self._paint_result()
            mon = r.get("mon") or {}
            self.say(r.get("message") or (CAUGHT_TEXT % (mon.get("nickname") or mon.get("name") or self._boss_kr())))
            sync = getattr(self.app, "request_sync", None)
            if callable(sync):
                try:
                    sync()
                except Exception:                          # noqa: BLE001
                    pass
            return
        self.say(r.get("message") or MISS_TEXT)
        if self.throw_btn is not None:
            self.throw_btn.configure(state="normal")

    def _ball_photo(self, ball, tilt):
        key = (255, 0, 255)
        k = "rift_ball/%s/%d/%d" % (ball, tilt, U.h(26))
        if k not in self.photos:
            self.photos[k] = ImageTk.PhotoImage(
                sprites.to_rgba(effects.ball_image(U.h(26), key, tilt=tilt, ball=ball), key))
        return self.photos[k]

    def _show_boss_for_catch(self):
        """쓰러진 보스를 볼 앞에 다시 세운다 (잡는 장면)."""
        boss = dict(self.view.get("boss") or self.shown.get(BOSS) or {})
        if not boss:
            return
        boss["fainted"] = False
        cur = self.shown.get(BOSS) or {}
        if cur.get("fainted") or not self.anims.get(BOSS):
            self.hiding.forget(BOSS)
            self.set_mon(BOSS, boss, boss=True)
        self._sprite_show(BOSS, True)

    def _play_catch(self, r, ball, done):
        """볼이 날아가 → 빨려 들어가 → 떨어져 → 흔들림 → 잡힘 / 열림 (아르케 전설 창과 같은 장면, 짧게)."""
        cv = self.cv
        self._caught_ball = ball
        self._show_boss_for_catch()
        cv.delete("rift_ball")
        sx, sy = U.h(36), self.sh - U.h(24)
        bx, by = self.boss_pos
        tx, ty = bx, by - U.h(60)
        rx, ry = bx, by - U.h(8)
        item = cv.create_image(sx, sy, image=self._ball_photo(ball, 0), tags=("rift_ball",))
        steps = []

        def fly(f):
            def go():
                cv.coords(item, sx + (tx - sx) * f, sy + (ty - sy) * f - U.h(90) * math.sin(math.pi * f))
                return 28
            return go
        steps += [fly(i / 12.0) for i in range(1, 13)]

        def absorb():
            self._sprite_show(BOSS, False)
            s = U.h(34)
            cv.create_oval(tx - s, ty - s, tx + s, ty + s, fill="#ffffff", outline="", tags=("rift_flash",))
            return 150

        def unflash():
            cv.delete("rift_flash")
            return 50

        def fall(f):
            def go():
                cv.coords(item, tx + (rx - tx) * f, ty + (ry - ty) * f)
                return 28
            return go

        def tilt(a, ms):
            def go():
                cv.itemconfigure(item, image=self._ball_photo(ball, a))
                return ms
            return go
        steps += [absorb, unflash] + [fall(i / 6.0) for i in range(1, 7)] + [lambda: 300]
        for _ in range(max(0, min(3, int(r.get("shakes") or 0)))):
            steps += [tilt(-24, 120), tilt(24, 120), tilt(0, 360)]

        def finish():
            if not self.alive:
                return
            if r.get("caught"):
                self._sprite_show(BOSS, False)
                for dx, dy in ((-1, -1), (0, -1.3), (1, -1)):
                    cv.create_text(rx + dx * U.h(22), ry + dy * U.h(20), text="★", fill="#ffe680",
                                   font=(U.FAMILY, U.pt(12), "bold"), tags=("rift_spark",))
                self.later(900, lambda: cv.delete("rift_spark"))
            else:
                cv.delete("rift_ball")
                self._sprite_show(BOSS, True)
            done()

        def go(i):
            if not self.alive:
                return
            if i >= len(steps):
                return finish()
            try:
                ms = steps[i]()
            except tk.TclError:
                return finish()
            self.later(ms, lambda: go(i + 1))
        go(0)

    # ---------------- 나가기 · 닫기 ----------------
    def leave(self):
        from .ui_box import confirm
        if self._result_shown:
            return self.close()
        if not confirm(self.win, "나가기", "판에서 나갈까요? 남은 사람끼리 계속 싸우고, 나가면 이번 판의 클리어는 "
                                          "받지 못합니다.", danger=True, ok_text="나가기"):
            return

        def done(_r, err):
            if not self.alive:
                return
            if err:
                return self.say(getattr(err, "message", str(err)))
            self.close()
        run_async(self.root, lambda: self.app.api.rift_leave(), done)

    def request_close(self):
        if self.alive and not self._result_shown:
            from .ui_box import confirm
            if not confirm(self.win, "창 닫기", "창을 닫아도 판은 이어집니다 (게이지가 차고 10초가 지나면 서버가 대신 "
                                              "기술을 씁니다). 이벤트 탭에서 다시 들어올 수 있어요.",
                           danger=False, ok_text="닫기"):
                return
        self.close()

    def _restore(self):
        """창 크기를 바꿔 다시 지은 화면을 들고 있던 것으로 되돌린다."""
        shield = self._shield_now
        for key, mon in list(self.shown.items()):
            if key in self.sprite:
                self.set_mon(key, mon, boss=(key == BOSS))
        for key in [BOSS] + list(range(self._n())):
            if key not in self.shown:
                self._paint(key)
        self._shield(shield)
        self._paint_round()
        self._timer_last = None
        if self._result_shown:
            self._paint_result()
        elif self._switching:
            self.open_switch()
        else:
            self.show_commands()
        self._paint_live()

    def close(self):
        if not self.alive:
            return
        for j in (self._tick_job, self._watch_job):
            if j is not None:
                try:
                    self.root.after_cancel(j)
                except Exception:                          # noqa: BLE001
                    pass
        self._tick_job = self._watch_job = None
        menu, self._menu = self._menu, None
        if menu is not None and hasattr(menu, "close"):
            try:
                menu.close()
            except Exception:                              # noqa: BLE001
                pass
        RB.RaidBattleWindow.close(self)
