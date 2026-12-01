# -*- coding: utf-8 -*-
"""바탕화면에서 그대로 벌어지는 배틀.

따로 창을 띄우지 않는다. 이미 돌아다니고 있던 내 포켓몬 한 마리가
야생 포켓몬 쪽으로 걸어가서, 둘이 알아서 싸운다.

플레이어가 하는 건 두 가지뿐이다.
    야생 포켓몬 왼쪽 클릭   배틀을 건다
    야생 포켓몬 오른쪽 클릭  몬스터볼을 던진다

## 잡기 모드 (설정 catchMode)

그냥 두면 자동 전투가 오른쪽 클릭하기 전에 쓰러뜨려 버린다. 그래서

    - 볼 메뉴가 열려 있는 동안은 다음 턴을 안 보낸다
    - 서버를 기다리거나 연출이 도는 중에 던지면 버리지 않고 이번 턴 뒤에 던진다
    - 잡기 모드면 서버가 체력을 남기고 싸우다가 멈추라고(hold) 한다.
      10초 동안 '지금 던지세요' 를 띄우고 기다린다. 왼쪽 클릭하거나 10초가
      지나면 그 판은 끝까지 싸운다(finish). 던졌다가 놓치면 다시 10초.
    - '안 잡은 포켓몬 + 고른 포켓몬'(pick) 은 서버가 모른다. 앱이 야생의 종을 보고 always / new 로 바꿔
      보낸다 (config.catch_for - 폼은 원래 종으로, 색이 다른 포켓몬은 늘 멈춘다).

기술 버튼은 없다. 무슨 기술을 쓸지는 서버가 알아서 고른다.
도트 위에 작은 체력바만 띄우고, 나머지는 도트의 움직임과 이펙트,
급소/효과 같은 짧은 글씨로 보여준다.
"""
import time
import traceback

from common.korean import natural

from . import ball_menu
from . import battle_fx as FX
from . import config
from . import evolve_fx
from . import mega_fx
from .fx_layer import FloatText, HpBar, open_layer
from . import platform_os as PLAT
from . import trouble
from .ui_common import run_async

APPROACH_GAP = 96          # 붙어 서는 간격 (가로)
WALK_MS = 22               # 다가가는 속도
TURN_GAP = 620             # 한 턴 끝나고 다음 턴까지
RESULT_MS = 1100
CAUGHT_MS = 1500           # 잡은 뒤 '○○을 잡았다!' · '+exp' 를 읽을 틈 (그 뒤 정리가 글씨를 치운다)
HOLD_MS = 10000            # 잡기 모드로 멈췄다가 다시 싸우기까지
HINT_MS = 2500             # 멈춘 동안 '지금 던지세요' 를 다시 띄우는 간격
AUTO_GAP_MS = 350          # 잡힐 때까지 계속 던지기 (2.1.3): 놓친 턴을 다 그린 뒤 다음 볼까지
NO_BALL_COLOR = "#ff8a8a"  # '볼이 없습니다' (게시판 #711)
NO_BALL_MS = 1400
NO_BALL_GAP = 1.0          # 광클해도 같은 글은 이 초 안에 한 번만 (글씨가 겹쳐 쌓이지 않게)
# 한 번 이어 던지는 최대 개수는 설정 autoThrowMax (볼 메뉴 '최대 N개까지', 2.2.1 게시판 #460) - ball_menu.auto_max


def on_screen(pet):
    """도트가 지금 화면에 떠 있는가.

    볼에 들어가거나(hide_wild_sprite) 쓰러지면(faint) **창만 숨고 Pet
    객체는 그대로 남는다.** 좌표도 멀쩡하게 남아 있어서, 이걸 안 보면
    체력바만 아무것도 없는 자리에 떠 있는다 - 볼을 던지는 1~2초 동안
    흔들리는 볼 위 허공에 남고, 쓰러진 자리에는 0 짜리 바가 남는다.

    창을 이미 없앴으면 TclError 가 난다. 그것도 "안 보인다" 다.
    """
    try:
        return bool(pet.win.winfo_viewable())
    except Exception:                                       # noqa: BLE001
        return False


def ball_gone(err):
    """서버가 '그 볼이 없다' 로 거절했나 (409 '○○ 이(가) 없습니다.' - battle_routes · main 의 _take_ball).

    같은 409 라도 '데리고 있는 포켓몬이 없습니다.' · '이미 끝난 배틀입니다.' 는 아니다.
    """
    msg = getattr(err, "message", None) or str(err or "")
    return getattr(err, "status", 0) == 409 and "이(가) 없습니다" in msg


def flee_news(events):
    """판이 '도망' 으로 끝난 까닭 한 줄. 끝낸 사건이 없으면 None (게시판 #266).

    야생이 배대뒤치기 · 날려버리기 · 울부짖기 · 드래곤테일로 내 포켓몬을 날려 보내거나 순간이동으로 사라지면
    판이 끝난다 (본가와 같다, battle.request_switch). 예전에는 그 사건의 글을 어디에도 안 띄우고 '야생 포켓몬이
    떠나버렸다.' 만 알려서, 내 포켓몬이 날려간 판도 배틀이 까닭 없이 증발한 것처럼 보였다.

    기술 때문이면 그 기술 글을 앞에 붙인다 - '트래피더의 배대뒤치기! 갸라도스는 날려가 버렸다!'
    """
    evs = list(events or [])
    for i in range(len(evs) - 1, -1, -1):
        e = evs[i]
        if e.get("t") != "flee" or not e.get("text"):
            continue
        text = e["text"]
        if "날려" in text or "순간이동" in text:
            mv = next((p for p in reversed(evs[:i]) if p.get("t") == "move" and p.get("text")), None)
            if mv:
                text = "%s %s" % (mv["text"], text)
        return natural(text.replace(" 의 ", "의 "))
    return None


class DesktopBattle(object):
    """배틀 한 판을 바탕화면 위에서 진행한다."""

    def __init__(self, app, battle, intro=None, options=None):
        self.app = app
        self.root = app.root
        self.b = battle
        # 배틀 중에 던질 수 있는 볼과 지금의 배율. 서버가 응답마다 새로
        # 준다(타이머볼처럼 던진 횟수를 보는 볼이 있다).
        self.ball_opts = options or []
        self.closed = False
        self.busy = False
        self.jobs = []
        self.fx = None
        self.texts = []
        self.layer = None
        self.hiding = FX.Hiding(self._pet_show)     # 공중날기·구멍파기 ... 로 숨은 쪽 (2.0)
        self.mine = None        # 내 도트 (Pet)
        self.foe = None         # 야생 도트 (WildPet)
        self.bars = None        # 체력바 (내 것, 상대 것)
        self.bar_job = None
        self.saved_home = None
        # 이름표를 막아 둔 Overlay. begin() 이 막고, finish_cleanup() 이
        # 같은 곳을 한 번만 푼다.
        self._names_ov = None
        # 잡기 모드와 볼 던지기 (맨 위 설명)
        self.menu_open = False     # 볼 메뉴가 떠 있다 -> 턴을 안 보낸다
        self.holding = False       # 서버가 멈추라고 했다 -> 던지기를 기다린다
        self.hold_job = None
        self.hint_job = None
        self.finish = False        # 멈췄다가 다시 싸우기로 했다 -> 이 판은 끝까지
        self.pending_ball = None   # 바쁠 때 던진 볼 ("" 은 마지막에 쓴 볼)
        self.playing = False       # 받은 이벤트를 그리는 중
        self.sent_catch = None     # 마지막 턴에 서버로 실제 보낸 잡기 모드 (pick 은 always/off 로 바뀌어 간다)
        self.stalled = False       # 멈춘 동안 다음 턴을 건너뛰었다

        self.setup(intro)

    # ---------------- 준비 ----------------
    def setup(self, intro):
        ov = self.app.overlay
        wild = self.app.wild
        if not ov or not wild or not wild.pet:
            return self.abort("야생 포켓몬이 사라졌습니다.")
        self.foe = wild.pet
        self.mine = ov.pets.get(self.b["me"]["id"])
        if self.mine is None:
            # 파티 선두가 아직 화면에 없으면 목록을 맞춘 뒤 다시 시도
            self.app.request_sync()
            return self.retry_setup(intro, 1)
        self.begin(intro)

    def retry_setup(self, intro, tries):
        if self.closed:
            return
        if tries > 6:
            return self.abort("싸울 포켓몬을 화면에서 찾지 못했습니다.")

        def again():
            pet = self.app.overlay.pets.get(self.b["me"]["id"])
            if pet is None:
                return self.retry_setup(intro, tries + 1)
            self.mine = pet
            self.begin(intro)
        self.after(500, again)

    def begin(self, intro):
        # 클릭 통과를 못 걸면 레이어 없이 싸운다 (이펙트와 체력바가 빠진다).
        # 통과하지 않는 투명 레이어로 화면을 덮는 것보다 낫다.
        self.layer = open_layer(self.root, self.app.overlay.area())
        self.mine.battling = True
        self.foe.battling = True
        self.saved_home = (self.mine.x, self.mine.y)
        # 야생 쪽은 'OO Lv.5' 표식이 도트 바로 위에 붙어 있어서
        # 체력바를 그 위로 올려야 겹치지 않는다.
        self.bars = ((HpBar(self.layer), HpBar(self.layer, lift=18))
                     if self.layer else None)
        self.sync_bars(snap=True)
        self.tick_bars()
        self.app.notify(intro or "배틀 시작!")
        self.approach()
        # **이름표를 치운다.** 체력바와 급소·대미지 글자가 딱 이름표 줄에
        # 그려져서 글자끼리 포개진다. 맨 끝에서 막는 것은 위에서 무엇이
        # 터져도 막기만 하고 못 푸는 일이 없게 하려는 것이다. 같은 틱
        # 안이라 화면에는 처음부터 치운 것으로 보인다.
        ov = self.app.overlay
        if ov is not None and self._names_ov is None:
            self._names_ov = ov
            ov.block_names()

    # ---------------- 체력바 ----------------
    def sync_bars(self, snap=False):
        """서버가 알려준 체력을 바에 반영한다."""
        if not self.bars:
            return
        for bar, side in zip(self.bars, ("me", "foe")):
            d = (self.b or {}).get(side) or {}
            bar.set(d.get("hp", 0), d.get("maxhp", 1))
            if snap:
                bar.shown = bar.ratio

    def tick_bars(self):
        """도트를 따라다니게 매 프레임 다시 그린다.

        포켓몬이 걸어다니고 기술을 쓰며 움직이므로, 바도 같이 움직여야
        누구 체력인지 헷갈리지 않는다.
        """
        if self.closed or not self.bars or not self.layer:
            return
        # 여기서 창 순서를 올리지 않는다. 예전에는 몇 프레임마다
        # raise_above 를 불렀는데, 오른쪽 클릭으로 볼 고르는 메뉴를 여는
        # 동안에도 레이어가 계속 맨 위로 올라와 메뉴 위에 체력바가
        # 찍혔다. 순서는 창이 다시 보이는 순간(switch_to)에만 맞추고,
        # 여기서는 맥에서 풀리는 클릭 통과만 다시 건다.
        self._bar_n = getattr(self, "_bar_n", 0) + 1
        if self._bar_n % 15 == 1:
            self.layer.keep_alive()
        for bar, pet in zip(self.bars, (self.mine, self.foe)):
            bar.ease()
            if pet is None or not on_screen(pet):
                bar.clear()
                continue
            try:
                bar.draw(int(pet.x) + pet.fw // 2, int(pet.y))
            except Exception:                              # noqa: BLE001
                pass
        self.bar_job = self.root.after(33, self.tick_bars)

    def apply_hp(self, ev):
        """이벤트에 담긴 체력을 그 자리에서 바에 반영한다.

        예전에는 한 턴이 통째로 끝난 뒤에야 서버가 준 최종 체력으로
        맞췄다. 그래서 내가 할퀴고 상대가 울음소리까지 쓴 다음에야 상대
        체력이 줄어드는 것처럼 보였다. 맞는 순간 줄어야 무엇 때문에
        줄었는지 알 수 있다.

        누구 체력인지는 이벤트마다 다르다.
          hit                맞은 쪽 = target
          chip/heal/recoil   그걸 겪는 쪽 = who
        """
        if not self.bars or "hp" not in ev:
            return
        side = ev.get("target") if ev.get("t") == "hit" else ev.get("who")
        if side == "me":
            bar = self.bars[0]
        elif side == "foe":
            bar = self.bars[1]
        else:
            return
        bar.set(ev["hp"], ev.get("maxhp") or 1)

    def clear_bars(self):
        if self.bar_job:
            try:
                self.root.after_cancel(self.bar_job)
            except Exception:                              # noqa: BLE001
                pass
            self.bar_job = None
        for bar in (self.bars or ()):
            bar.clear()
        self.bars = None

    def abort(self, msg, detail=""):
        # **왜 접었는지 기록에 남긴다** (1.13.1, 게시판 #266-1 '세 번째 포켓몬이 나온 뒤 배틀이 사라진다').
        # 예전에는 알림만 띄우고 사라져서, 제보가 와도 어느 길로 접혔는지 가릴 수 없었다.
        # **서버에도 알린다** (1.13.3) - 기록 파일은 사용자 PC 에만 있어서 매번 열어 달라고 해야 했다
        # (#266 레드 36세 · #280 니뉴). 그때의 상태와 오류 내용(detail)을 같이 보낸다.
        b = {}
        try:
            b = self.b or {}
            ov = getattr(self.app, "overlay", None)
            state = ("판 %s, 내 포켓몬 %s, 화면의 도트 %s, 내 도트 %s, 야생 도트 %s, 층 %s, "
                     "busy %s, playing %s, 메뉴 %s, 멈춤 %s, 던질 볼 %s"
                     % (b.get("id"), (b.get("me") or {}).get("id"),
                        sorted((getattr(ov, "pets", None) or {}).keys()),
                        self.mine is not None, self.foe is not None, self.layer is not None,
                        self.busy, getattr(self, "playing", None), getattr(self, "menu_open", None),
                        getattr(self, "holding", None), getattr(self, "pending_ball", None)))
            config.log("배틀을 접음: %s (%s)" % (msg, state))
            trouble.send(self.app, "battle_abort", b.get("id"), msg, state + ("\n" + detail if detail else ""))
        except Exception:                                   # noqa: BLE001
            pass
        self.app.notify(msg)
        self.finish_cleanup()

    def left_party(self):
        """싸우던 포켓몬이 파티에서 빠졌다 (배틀 중에 파티를 바꿨다). 이 판을 접는다 (게시판 #218)."""
        if self.closed:
            return
        self.abort("싸우던 포켓몬이 파티에서 빠져 배틀을 멈췄습니다. 야생을 다시 누르면 지금 파티의 "
                   "맨 앞 포켓몬이 싸웁니다.")

    # ---------------- 다가가기 ----------------
    def approach(self):
        """내 포켓몬이 야생 옆으로 걸어간다."""
        if self.closed or not self.mine or not self.foe:
            return
        fx, fy = self.foe.x, self.foe.y
        # 야생의 왼쪽에 설지 오른쪽에 설지, 가까운 쪽으로
        left = self.mine.x <= fx
        tx = fx - APPROACH_GAP if left else fx + self.foe.fw + APPROACH_GAP \
            - self.mine.fw
        ty = fy + (self.foe.fh - self.mine.fh)
        x1, y1, x2, y2 = self.app.overlay.area()
        m = self.app.overlay.settings["areaMargin"]
        tx = max(x1 + m, min(tx, x2 - self.mine.fw - m))
        ty = max(y1 + m, min(ty, y2 - self.mine.fh - m))

        sx, sy = self.mine.x, self.mine.y
        steps = max(8, int(max(abs(tx - sx), abs(ty - sy)) / 6))
        self.mine.face_towards(fx)
        self.foe.face_towards(tx)

        def go(i):
            if self.closed:
                return
            if i > steps:
                self.mine.x, self.mine.y = tx, ty
                self.mine.place()
                return self.after(320, self.next_turn)
            t = i / float(steps)
            self.mine.x = sx + (tx - sx) * t
            self.mine.y = sy + (ty - sy) * t
            self.mine.place()
            self.after(WALK_MS, lambda: go(i + 1))
        go(1)

    # ---------------- 턴 진행 ----------------
    def next_turn(self):
        if self.closed or self.busy or not self.b or self.b.get("over"):
            return
        if self.playing:
            # 연출이 도는 중이다 (볼이 흔들리는 중 포함). 끝나면 turn_done 이 다시 부른다.
            # 예전에는 볼을 던지기 전에 걸어 둔 턴이 흔들리는 볼 뒤에서 그대로 나갔다.
            return
        if self.pending_ball is not None:
            ball, self.pending_ball = self.pending_ball, None
            if self._do_throw(ball or None) is not False or self.closed or self.holding:
                return
            # 예약해 둔 볼이 그사이 떨어졌다 (광클 - 앞의 볼을 기다리는 동안 마지막 볼로 또 두 번 클릭). 싸우는 중이면
            # 이번 턴을 그대로 보낸다 (게시판 #711 검토). 예전에는 '볼이 없습니다' 만 띄우고 돌아가 다음 턴 · 10초 ·
            # stalled 가 다 없어 배틀이 굳었다. 멈춘 중이면 _do_throw 가 10초를 다시 걸었다
        if self.menu_open or self.holding:
            self.stalled = True             # 풀릴 때 다시 부른다
            return
        self.stalled = False
        self.busy = True
        catch = config.catch_for(self.app.settings, (self.b or {}).get("foe"),
                                 getattr(self.app, "dex", None))
        self.sent_catch = catch
        finish = self.finish

        def done(r, err):
            self.busy = False
            if self.closed:
                return
            if err:
                return self.abort(getattr(err, "message", str(err)))
            self.play(r.get("events") or [], r)
        run_async(self.root,
                  lambda: self.app.api.battle_move(self.b["id"], "", catch, finish),
                  lambda r, err: self._safe(done, r, err))

    def play(self, events, result):
        self.playing = True
        q = FX.annotate(list(events))  # 기술마다 다음 '맞음' 의 급소 · 효과를 달아 둔다 (연출이 세기를 정한다, 1.13.2)

        def nxt():
            if self.closed:
                return
            if not q:
                return self.turn_done(result)
            self.render(q.pop(0), nxt)
        nxt()

    def render(self, ev, done):
        t = ev.get("t")
        who = ev.get("who")
        self.apply_hp(ev)
        src = self.mine if who == "me" else self.foe
        dst = self.foe if who == "me" else self.mine

        if t == "move" and src and dst and self.layer:
            move = self.find_move(ev)
            # 기술 연출도 '포켓몬 투명도' 를 따른다 (게시판 #1083) - 체력바 · 글씨는 또렷하게
            stage = FX.faded(self, self.layer, FX.pet_alpha(self.app))
            self.fx = FX.Effect(stage, move, self.center(src), self.center(dst),
                                lambda: self.after(140, done), who=who, ev=ev)
            return self.fx.play()
        if t == "hit":
            side = self.mine if ev.get("target") == "me" else self.foe
            if side:
                if ev.get("crit"):
                    self.float_over(side, "급소!", "#ffd447")
                eff = ev.get("eff", 1)
                if eff and eff > 1:
                    self.float_over(side, "효과가 굉장하다!", "#7bffa0")
                elif eff and eff < 1:
                    self.float_over(side, "효과가 별로...", "#b0b0c0")
                return self.shake(side, done)
        if t in ("ailment", "status"):
            side = self.mine if who == "me" else self.foe
            if side and t == "ailment":
                self.float_over(side, ev.get("text", "").split(" 은(는) ")[-1]
                                .replace(" 상태가 되었다!", ""), "#ff9d55")
        if t == "faint":
            side = self.mine if who == "me" else self.foe
            if getattr(self, "hiding", None):
                self.hiding.forget(who)      # 숨은 채 쓰러졌으면 나타나서 쓰러진다
            if side:
                return self.faint(side, done)
        if t == "immune":
            side = self.mine if who == "me" else self.foe
            if side:
                self.float_over(side, "효과가 없다...", "#9a9ab0")
        if t == "flee":
            # 판을 끝낸 사건 (날려갔다 · 순간이동 · 흥미를 잃었다). 그 포켓몬 머리 위에 띄우고 읽을 틈을 준다 -
            # 예전에는 아무것도 안 띄워서 배틀이 증발한 것처럼 보였다 (게시판 #266). 알림은 show_result 가 한다.
            side = self.mine if who == "me" else self.foe
            if side and on_screen(side) and ev.get("text"):
                self.float_over(side, ev["text"].split(" 은(는) ")[-1], "#9ad0ff")
                return self.after(900, done)
        if t == "mega":
            # 무지갯빛이 모였다 터지고, 메가 폼의 도트가 있으면 이 판 동안
            # 그 모습으로 싸운다 (1.8.0). 끝나면 finish_cleanup 이 되돌린다.
            side = self.mine if who == "me" else self.foe
            if side:
                return mega_fx.battle(self, side, ev.get("num"), done, ev.get("label"))
        if t == "msg" and (ev.get("transform") or ev.get("look")) and src:
            # 변신 (1.12.1)·배틀 중 폼 (1.13, 달마모드·블레이드폼 …): 그 모습으로 갈아입는다.
            # 판이 끝나면 release 가 되돌린다
            return mega_fx.transform(self, src, ev.get("transform") or ev["look"], done,
                                     None if ev.get("transform") else ev.get("label"))
        self.after(220, done)

    def turn_done(self, result):
        self.playing = False
        if self.closed:
            return
        b = result.get("battle")
        if b:
            self.b = b
            self.sync_bars()
        if result.get("ballOptions") is not None:
            self.ball_opts = result["ballOptions"]
        if b and b.get("over"):
            return self.show_result(result)
        if (self.holding and not result.get("hold") and getattr(self, "hiding", None)
                and self.hiding.hidden("foe")):
            # 멈춘 채 던졌다가 놓쳤는데 그 사이 야생이 구멍파기 · 공중날기로 숨었다. 숨은 동안은 도트 창이
            # 숨어 있어 볼도 바로 싸우기도 못 누른다 (게시판 #436). 멈춘 것을 풀고(끝까지 싸우기가 아니다)
            # 다음 턴을 부르면, 서버가 숨은 상대에게 안 닿는 기술로 한 턴을 넘기고 올라온 뒤에 다시 멈추라고 한다
            self.holding = False
            self._cancel_hold_jobs()
            return self.after(TURN_GAP, self.next_turn)
        hidden = bool(getattr(self, "hiding", None) and self.hiding.hidden("foe"))
        armed = bool(getattr(self, "auto_ball", None)) and not hidden
        if result.get("hold") or self.holding or armed:
            # 서버가 멈추라고 했거나, 멈춘 채 던졌다가 놓쳤다. armed: 계속 던지기 중에 숨었던 상대가 올라왔다 -
            # 잡기 모드가 꺼져 있어 서버가 멈추라고 하지 않아도 이어 던진다 (2.2.1, 게시판 #466)
            if self._auto_again():
                return                          # 잡힐 때까지 계속 던지기 (2.1.3) - 같은 볼을 곧 다시 던진다
            return self.start_hold(result.get("hold"))
        if self.pending_ball is not None:
            return self.after(120, self.next_turn)
        return self.after(TURN_GAP, self.next_turn)

    # ---------------- 잡기 모드 ----------------
    def start_hold(self, reason=None):
        """싸움을 멈추고 볼을 던질 틈을 준다. 이미 멈춘 중이면 10초를 새로 센다."""
        if self.closed:
            return
        first = not self.holding
        self.holding = True
        self._cancel_hold_jobs()
        if self.pending_ball is not None:           # 멈추기 전에 던져 둔 볼
            return self.after(120, self.next_turn)
        if first:
            head = ("더 때리면 쓰러뜨릴 것 같다!" if reason == "nosafe"
                    else "잡기 좋은 때다!")
            self.app.notify(head + " 오른쪽 클릭으로 볼을 던지세요."
                            " (10초 뒤 다시 싸웁니다 · 왼쪽 클릭하면 바로 싸웁니다)")
        self._hint()
        if not self.menu_open:
            self.hold_job = self.after(HOLD_MS, self.fight_on)

    def _hint(self):
        self.hint_job = None
        if self.closed or not self.holding or self.menu_open or not self.foe:
            return
        if on_screen(self.foe):
            if self._any_ball():
                self.float_over(self.foe, "지금 던지세요!", "#ffd447")
            else:
                # 던질 볼이 하나도 없다 (게시판 #711 사뚱). 예전에는 그래도 '지금 던지세요!' 를 띄워서 두 번 클릭을
                # 거듭했는데 아무 일도 없다가 10초 뒤 끝까지 싸워 메타몽을 쓰러뜨렸다
                self._no_ball()
        self.hint_job = self.after(HINT_MS, self._hint)

    # ---------------- 볼이 없을 때 (게시판 #711) ----------------
    def _any_ball(self):
        """던질 볼이 하나라도 있나 (몬스터볼 · 메뉴의 다른 볼 · 마스터볼)."""
        if int(self.app.balls or 0) > 0:
            return True
        return any(int(o.get("count") or 0) > 0 for o in self.ball_opts or ())

    def _pick_ball(self):
        """볼을 안 고르고 던졌다 (두 번 클릭): 마지막에 쓴 볼. **그 볼이 떨어졌으면 몬스터볼** (wild_ui.last_ball 과
        같다). 예전에는 개수를 안 보고 마지막 볼을 보내서, 슈퍼볼을 다 쓴 뒤에는 서버가 409 로 거절할 뿐이었다."""
        want = self.app.settings.get("lastBall") or "POKEBALL"
        if want == "MASTERBALL":
            want = "POKEBALL"        # 마스터볼은 메뉴에서 골라 확인할 때만 나간다 (2.5.8, #909 - 두 개 이상 가졌을 때)
        for o in self.ball_opts or ():
            if o.get("id") == want and int(o.get("count") or 0) > 0:
                return want
        return "POKEBALL"

    def _no_ball(self, text=None):
        """볼이 없다고 야생 머리 위에 띄운다. notify 는 화면에 안 뜬다 (app.notify). 같은 글은 NO_BALL_GAP 안에 한 번만."""
        if text is None:
            other = any(int(o.get("count") or 0) > 0 and o.get("id") != "POKEBALL" for o in self.ball_opts or ())
            if other and int(self.app.balls or 0) <= 0:
                text = "몬스터볼이 없습니다 · 오른쪽 클릭으로 다른 볼"
            else:
                text = "볼이 없습니다" + (" · 왼쪽 클릭하면 싸웁니다" if self.holding else "")
        now = time.time()
        last = getattr(self, "_no_ball_said", None)
        if last and last[0] == text and now - last[1] < NO_BALL_GAP:
            return
        self._no_ball_said = (text, now)
        pet = self.foe if (self.foe and on_screen(self.foe)) else (self.mine or self.foe)
        if pet is not None:
            self.float_over(pet, text, NO_BALL_COLOR, ms=NO_BALL_MS)

    def _cancel_hold_jobs(self):
        for name in ("hold_job", "hint_job"):
            j = getattr(self, name)
            setattr(self, name, None)
            if j is not None:
                try:
                    self.root.after_cancel(j)
                except Exception:                           # noqa: BLE001
                    pass

    def fight_on(self):
        """멈춘 것을 풀고 이 판은 끝까지 싸운다. 10초가 지났거나 야생을 왼쪽 클릭했다."""
        if self.closed or not self.holding:
            return
        if self.busy or self.menu_open or self.playing or self.pending_ball is not None:
            # 볼이 날아가는 중이거나(흔들리는 연출 포함) 고르는 중이다. 결과를 보고 다시 센다
            # (놓치면 turn_done 이 10초를 새로 건다). 예전에는 흔들리는 동안의 왼쪽 클릭이 '끝까지
            # 싸우기' 로 먹어서, 놓친 다음 턴부터 멈추지 않고 쓰러뜨렸다 (게시판 #222).
            return
        self.holding = False
        self.finish = True
        self.stop_auto()
        self._cancel_hold_jobs()
        self.after(120, self.next_turn)

    def _menu_opened(self):
        self.menu_open = True
        self.stop_auto()                    # 계속 던지기 중에 메뉴를 다시 열었다 - 멈춘다 (배틀 밖과 같다)
        self._cancel_hold_jobs()            # 고르는 동안은 10초를 안 센다

    # ---------------- 잡힐 때까지 계속 던지기 (2.1.3, 게시판 #446 우가우가) ----------------
    # 배틀 밖 야생에만 있던 것을 배틀에도 둔다 (설정 autoThrow 하나 - 볼 메뉴 맨 위 줄로 켜고 끈다). '지금 던지세요!' 가
    # 뜨면 안 잡은 포켓몬인 줄 알고 그때 켜는데, 배틀이 시작된 뒤라 켤 수 없었다. 켜 두고 던지면 놓칠 때마다 10초를
    # 기다리지 않고 같은 볼을 다시 던진다 - 싸우는 중에 던졌으면 그때부터 싸움을 멈춘다 (2.2.1, #466). 놓치면 상대가 한 번
    # 움직이는 것은 손으로 던질 때와 같다. 멈추는 때: 잡힘 · 판 끝(내 포켓몬이 쓰러짐 포함) · 왼쪽 클릭이나 10초로 바로
    # 싸우기 · 메뉴를 다시 엶 · 설정을 끔 · 그 볼이 떨어짐 · 최대 개수(설정 autoThrowMax). 상대가 숨으면(구멍파기 …) 기다렸다가 올라와
    # 다시 멈출 때 이어 던진다 (멈춘 동안에만 던지므로).
    def _auto_setting(self):
        return bool((getattr(self.app, "settings", None) or {}).get("autoThrow"))

    def stop_auto(self):
        self.auto_ball = None
        job, self.auto_job = getattr(self, "auto_job", None), None
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception:                               # noqa: BLE001
                pass

    def _ball_left(self, ball):
        if ball == "POKEBALL":
            return int(self.app.balls or 0)
        for o in self.ball_opts or ():
            if o.get("id") == ball:
                return int(o.get("count") or 0)
        return 0

    def _auto_again(self):
        """멈출 때: 계속 던지기면 같은 볼을 곧 다시 던지고 True. 아니면 (멈출 까닭이 생겼으면 멈추고) False."""
        ball = getattr(self, "auto_ball", None)
        if not ball or self.closed:
            return False
        why = None
        if not self._auto_setting():
            why = ""
        elif self._ball_left(ball) <= 0:
            why = "볼이 떨어져 계속 던지기를 멈췄습니다."
        elif getattr(self, "auto_n", 0) + 1 >= ball_menu.auto_max(self.app.settings):
            why = "%d번 던져 계속 던지기를 멈췄습니다." % ball_menu.auto_max(self.app.settings)
        if why is not None:
            self.stop_auto()
            if why:
                self.app.notify(why)
            return False
        self.holding = True
        self._cancel_hold_jobs()
        self.pending_ball = None            # 바쁠 때 던져 둔 같은 볼 - 이어 던지기가 대신 던진다 (안 지우면 바로 싸우기가 막힌다)
        self.auto_job = self.after(AUTO_GAP_MS, self._auto_throw)
        self.app.notify("계속 던지는 중 (%d번째) · 멈추려면 오른쪽 클릭" % (self.auto_n + 2))
        return True

    def _auto_throw(self):
        self.auto_job = None
        ball = getattr(self, "auto_ball", None)
        if self.closed or not ball or not self.holding or self.menu_open:
            return
        if not self._auto_setting():
            self.stop_auto()
            return self.start_hold(None)
        self.auto_n += 1
        self._do_throw(ball, _auto=True)

    def _menu_closed(self):
        if self.closed or not self.menu_open:
            return
        self.menu_open = False
        if self.holding:
            self.start_hold(None)           # 안 골랐으면 10초를 새로 센다
        elif self.stalled and not self.busy and not self.playing:
            self.after(120, self.next_turn)

    # ---------------- 결과 ----------------
    def show_result(self, result):
        self.stop_auto()                    # 잡혔다 · 쓰러뜨렸다 · 내 포켓몬이 쓰러졌다 - 계속 던지기는 여기까지
        b = result.get("battle") or {}
        res = b.get("result")
        # 경험치를 받은 결과에서 알릴 말·배울 기술·진화를 한 번에 뽑는다.
        msgs, evolves, main = exp_news(self.app, result.get("exp"))
        if res == "won":
            if main and self.mine:
                self.float_over(self.mine, "+%d exp" % main["gained"], "#7bffa0")
            head = natural("%s 을(를) 쓰러뜨렸다!"
                           % b.get("foe", {}).get("name", "야생"))
            if msgs:
                head += "  " + " ".join(msgs)
            drop = result.get("drop")
            if drop:
                head += "  " + natural("%s 을(를) 주웠다!" % drop["kr"])
                if self.mine:
                    self.float_over(self.mine, drop["kr"], "#ffd447")
                changed = getattr(self.app, "bag_changed", None)
                if changed is not None:
                    changed()               # 열어 둔 가방에도 (게시판 #711)
            tm = result.get("tmDrop")
            if tm:
                head += "  " + natural("%s 을(를) 주웠다!" % tm["label"])
                if self.mine:
                    self.float_over(self.mine, "기술머신!", "#6fb3ff")
                got_tm = getattr(self.app, "got_tm", None)
                if got_tm:
                    got_tm()                 # 가방 탭에 새 기술머신 점 (1.11.0)
            self.app.notify(head)
        elif res == "lost":
            party = result.get("party") or []
            if result.get("canSwitch") and party:
                return self.switch_to(party[0])
            # **여섯을 다 쓰면 야생은 그냥 가 버린다.** 예전에는 이미
            # 쓰러진 애가 다시 나와서 1죽고 2죽고 1나오고 2나오고 끝없이
            # 돌았다 (서버 battle_routes 의 fainted 를 보라).
            msg = "%s 은(는) 쓰러졌다..." % self.b["me"]["name"]
            if result.get("allDown"):
                msg += "  데리고 다니는 포켓몬이 모두 쓰러져서 "                        "야생 포켓몬은 가 버렸다."
            self.app.notify(natural(msg))
        elif res == "fled":
            # 무엇이 판을 끝냈는지 알린다 (배대뒤치기로 날려갔다 …). 끝낸 사건이 없으면 예전 그대로.
            self.app.notify(flee_news(result.get("events")) or "야생 포켓몬이 떠나버렸다.")
        # 이번 턴 뒤에 던지려던 볼이 있는데 이 턴에 판이 끝났다 (1.13.2, 게시판 #280 니뉴). 볼은 서버에 안 갔으니
        # 줄지 않는다. 예전에는 말없이 버려서 '볼을 고르자 포켓몬이 증발했다' 로 보였다 - notify 는 화면에 안 뜨고,
        # 첫 턴을 기다리는 사이(메가진화 · 공격 연출까지 2~3초)에 고른 볼은 다 이렇게 됐다.
        if self.pending_ball is not None:
            self.pending_ball = None
            self._late_ball("볼을 던지기 전에 쓰러뜨렸다" if res == "won" else "볼을 던지기 전에 배틀이 끝났다",
                            RESULT_MS + 60)
        # 진화는 배틀 정리가 끝난 뒤에 한다. 배틀이 남아 있는 동안 종을
        # 바꾸면 서버가 들고 있는 배틀 스냅샷과 어긋난다.
        # 어느 포켓몬이 진화했는지 id 로 들고 간다. 같은 종이 파티에 둘 있으면
        # 종 이름으로는 누가 진화했는지 가릴 수 없다.
        # 배우려고 기다리는 기술도 같다 (exp_news 가 줄을 세워 두었다).
        self.pending_evolve = evolves
        self.after(RESULT_MS, self.finish_cleanup)

    def _late_ball(self, text, delay=0):
        """던지려던 볼이 판이 끝나서 안 나갔다. 내 포켓몬 머리 위에 띄운다 (배틀 층은 정리 때 닫히므로 정리 뒤에
        앱의 것으로). 기록에는 볼이 그대로라는 것과, 잡은 적 있는 포켓몬이면 왜 바로 쓰러뜨렸는지를 남긴다."""
        note = text + ". 볼은 그대로다."
        if config.catch_mode(self.app.settings) == "new":
            note += " 이미 잡은 포켓몬은 끝까지 싸운다 - 설정의 '야생 배틀에서 잡기 좋게 싸우기' 를 '항상' 으로 하면 멈춘다."
        elif config.catch_mode(self.app.settings) == "pick" and getattr(self, "sent_catch", None) == "new":
            # 이 판에 실제로 new 를 보냈을 때만 (고르지 않은 종이고 이로치도 아니다 - 그래도 쓰러졌으면 이미 잡은
            # 종이다). 고른 종이거나 이로치라 always 를 보냈는데도 쓰러졌다면 '고르지 않아서' 가 아니다.
            note += " 이미 잡았고 고르지 않은 포켓몬은 끝까지 싸운다 - 설정의 '야생 배틀에서 잡기 좋게 싸우기' 에서 고를 수 있다."
        self.app.notify(note)
        pid = ((self.b or {}).get("me") or {}).get("id")
        show = getattr(self.app, "float_over_pet", None)
        if pid is None or show is None:
            return
        if delay:
            self.root.after(delay, lambda: show(pid, text, "#ffd447", ms=2200))
        else:
            show(pid, text, "#ffd447", ms=2200)

    def switch_to(self, mon):
        """쓰러지면 다음 포켓몬이 자동으로 나온다."""
        self.busy = True
        # 멈춰 있던 것은 푼다. 새 포켓몬으로 다시 부르면 서버가 또 멈추라고 한다.
        self.holding = False
        self._cancel_hold_jobs()
        # **'끝까지 싸우기' 도 푼다** (게시판 #222). 앞 포켓몬 때 10초가 지났거나 왼쪽 클릭으로 싸우기로
        # 했어도, 새 포켓몬은 다시 잡기 모드로 싸운다 - 여섯이 다 쓰러질 때까지 던질 틈이 있어야 한다.
        self.finish = False

        def done(r, err):
            self.busy = False
            if self.closed:
                return
            if err:
                return self.abort(getattr(err, "message", str(err)))
            self.b = r["battle"]
            self.app.notify("가라, %s!" % self.b["me"]["name"])
            # 쓰러진 도트는 원래 자리로, 새 포켓몬이 앞으로 나선다
            if self.mine:
                # 메가진화·변신한 모습도 여기서 푼다 (1.12.1). 판이 끝날 때의 release 는
                # 그때 나와 있는 둘만 보므로, 쓰러져 들어간 도트는 그 모습 그대로 남았다.
                mega_fx.release(self.app.overlay, [self.mine])
                self.mine.battling = False
                PLAT.show_again(self.mine.win)
                if self.saved_home:
                    self.mine.x, self.mine.y = self.saved_home
                    self.mine.place()
            self.mine = self.app.overlay.pets.get(self.b["me"]["id"])
            if not self.mine:
                # 바탕화면에 아직 없다 (도트를 다시 만드는 중 ...). **배틀을 시작할 때처럼** 목록을 맞추고 몇 번 더
                # 찾는다 (1.13.1, 게시판 #266-1) - 예전에는 여기서 바로 접어서 배틀이 통째로 사라졌다.
                request = getattr(self.app, "request_sync", None)
                if request is not None:
                    request()
                return self._retry_next(1)
            self._enter_next()
        run_async(self.root,
                  lambda: self.app.api.battle_switch(self.b["id"], mon["id"]),
                  lambda r, err: self._safe(done, r, err))

    def _retry_next(self, tries):
        """교체한 포켓몬을 화면에서 다시 찾는다 (0.5초마다, 여섯 번까지)."""
        if self.closed:
            return
        if tries > 6:
            return self.abort("다음 포켓몬을 화면에서 찾지 못했습니다.")

        def again():
            pet = self.app.overlay.pets.get(self.b["me"]["id"])
            if pet is None:
                return self._retry_next(tries + 1)
            self.mine = pet
            self._enter_next()
        self.after(500, again)

    def _enter_next(self):
        """교체한 포켓몬이 배틀에 들어선다."""
        self.mine.battling = True
        self.saved_home = (self.mine.x, self.mine.y)
        # 방금 다시 보인 도트가 '항상 위' 맨 위에 놓였다. 레이어를
        # 그 위로 올려야 새 포켓몬의 체력바가 도트 뒤로 안 숨는다.
        if self.layer:
            self.layer.raise_above()
        # **체력바를 새 포켓몬 것으로 바꾼다.**
        #
        # 바는 쓰러진 포켓몬의 0 을 그대로 들고 있다. 여기서 안 맞춰
        # 주면 멀쩡한 포켓몬이 체력 0 인 채로 걸어 나오고, 다음 턴이
        # 끝나고 turn_done 의 sync_bars 가 돌 때까지 그대로다.
        #
        # snap 으로 곧바로 맞춘다. 스르륵 차오르게 두면 새로 나온
        # 포켓몬이 회복하는 것처럼 보인다.
        self.sync_bars(snap=True)
        self.after(300, self.approach)

    # ---------------- 몬스터볼 ----------------
    def throw_ball(self, e=None):
        """배틀 중에 오른쪽 클릭. 체력을 깎아뒀으면 훨씬 잘 잡힌다.

        어떤 볼을 던질지 고를 수 있다. 야생 화면에는 있던 것이 배틀에는
        없어서, 정작 제일 잘 잡히는 상황에서 마지막에 쓴 볼만 던져야 했다.
        """
        if self.closed:
            return
        opts = self.ball_opts
        if e is not None and opts:
            # **고르는 동안 싸움을 멈춘다.** 안 그러면 볼을 고르는 사이에 쓰러뜨린다.
            self._menu_opened()
            try:
                wild = getattr(self.app, "wild", None)
                toggle = getattr(wild, "toggle_auto", None)
                cycle = getattr(wild, "cycle_auto_max", None)       # '최대 N개까지' (2.2.1, 게시판 #460)
                return ball_menu.popup(self.root, e, opts, self._do_throw,
                                       on_close=lambda: self._safe(self._menu_closed),
                                       auto=self._auto_setting() if toggle else None, on_auto=toggle,
                                       limit=ball_menu.auto_max(self.app.settings) if (toggle and cycle) else None,
                                       on_limit=cycle)
            except Exception:
                self._menu_closed()
                raise
        self._do_throw(None)

    def _do_throw(self, ball=None, _auto=False):
        if self.closed:
            # 볼 메뉴가 열린 사이에 판이 끝났다 (맥은 메뉴가 열려 있어도 턴이 돈다). 말없이 버리지 않는다 (#280).
            return self._late_ball("배틀이 끝나서 볼을 던지지 않았다")
        ball = ball or self._pick_ball()
        if not _auto:
            # 사람이 던졌다 (메뉴 · 두 번 클릭): 하던 계속 던지기는 멈춘다
            self.stop_auto()
        if ball == "POKEBALL" and self.app.balls <= 0:
            # **볼을 먼저 본다** (게시판 #711). 예전에는 아래 계속 던지기가 멈춤(holding)을 켜고 10초 타이머를 지운
            # 뒤에 여기서 돌아가, 배틀이 안내도 타이머도 없이 멈춰 있었다. 볼이 없으면 멈춤 · 타이머를 건드리지
            # 않는다 - 싸우던 판은 그대로 싸우고, 멈춘 중이면 10초가 그대로 흐른다 (왼쪽 클릭하면 바로 싸운다)
            self.stop_auto()
            self.app.notify("몬스터볼이 없습니다.")
            self._no_ball()
            if self.holding and self.hold_job is None and not self.menu_open and not self.busy and not self.playing:
                self.start_hold(None)       # 계속 던지기가 지운 10초를 다시 건다 (그사이 볼이 떨어졌다)
            return False                    # 못 던졌다 - next_turn 이 예약해 둔 볼이었으면 그대로 턴을 보낸다
        if not _auto and self._auto_setting() and ball != ball_menu.MASTER:
            # 계속 던지기가 켜져 있으면 이 볼로 잡힐 때까지 (마스터볼은 한 번)
            self.auto_ball, self.auto_n = ball, 0
            if not self.holding:
                # **싸우는 중에 던져도** 그때부터 싸움을 멈추고 잡힐 때까지 던진다 (2.2.1, 게시판 #466 우가우가).
                # 예전에는 '지금 던지세요!' 로 멈춘 동안에만 이어 던져서, 싸우다 던지면 한 번 던지고 다시 싸웠다
                # (이미 잡은 종 · 잡기 모드를 끈 사람은 멈추는 때가 없다). 끝까지 싸우기도 푼다 - 잡을 생각이다
                self.holding = True
                self.finish = False
                self._cancel_hold_jobs()
        if self.busy or self.playing:
            # 서버를 기다리거나 이번 턴을 그리는 중이다. 버리지 않고 턴이 끝나면 던진다.
            self.pending_ball = ball
            return
        self.busy = True
        self.app.settings["lastBall"] = ball
        config.save_settings(self.app.settings)

        def done(r, err):
            self.busy = False
            if self.closed:
                return
            if err:
                self.app.notify(getattr(err, "message", str(err)))
                if ball_gone(err):
                    # 그 볼이 없다 (가진 줄 알았던 마지막 볼 · 다른 PC 에서 썼다). 화면에 띄우고, 다음 두 번 클릭이
                    # 같은 볼로 또 거절당하지 않게 그 볼을 0개로 적어 둔다 (게시판 #711)
                    self.ball_opts = [dict(o, count=0) if o.get("id") == ball else o for o in self.ball_opts or ()]
                    if ball == "POKEBALL":
                        self.app.balls = 0
                    self._no_ball(natural(getattr(err, "message", "") or "볼이 없습니다").rstrip(".")
                                  + (" · 왼쪽 클릭하면 싸웁니다" if self.holding else ""))
                # 못 던졌어도 판은 이어져야 한다 (멈춘 중이면 다시 기다린다)
                return self.turn_done({})
            self.playing = True             # 볼 연출이 끝나면 after_ball -> turn_done 이 푼다
            self.app.balls = r.get("balls", self.app.balls)
            if r.get("ballOptions") is not None:
                self.ball_opts = r["ballOptions"]
            self.app.refresh_tray()
            changed = getattr(self.app, "bag_changed", None)
            if changed is not None:
                changed()                   # 열어 둔 가방의 볼 개수도 (게시판 #711)
            self.app.wild.play_catch(
                r, on_done=lambda: self._safe(self.after_ball, r))
        run_async(self.root,
                  lambda: self.app.api.battle_ball(self.b["id"], ball),
                  lambda r, err: self._safe(done, r, err))

    def after_ball(self, r):
        if self.closed:
            return
        if r.get("caught"):
            self.stop_auto()                 # 잡혔다 - 계속 던지기는 여기까지 (2.1.3)
            # 잡아도 경험치를 받는다 (쓰러뜨렸을 때의 절반, 1.8.1). 레벨업·진화도
            # 쓰러뜨렸을 때와 똑같이 따라온다.
            msgs, evolves, main = exp_news(self.app, r.get("exp"))
            text = r.get("message") or "잡았다!"
            if msgs:
                text += "  " + " ".join(msgs)
            self.app.notify(text)
            self.pending_evolve = evolves
            self.foe = None
            # 잡은 쪽이 기뻐한다. 야생은 볼에 들어갔으니 내 포켓몬이 뛴다.
            if self.mine:
                try:
                    self.mine.play("Hop", once=True)
                except Exception:                           # noqa: BLE001
                    pass
                # **잡았다고 화면에 적는다** (1.13.2, 게시판 #266 레드 36세 · #280 니뉴). notify 는 화면에 안 뜨고 볼은
                # 0.4초 반짝이고 사라져서, 잡혔는지 몰라 '잡힌 것 같았는데 배틀이 증발했다' 로 보였다.
                name = ((self.b or {}).get("foe") or {}).get("name")
                self.float_over(self.mine, natural("%s을(를) 잡았다!" % name) if name else "잡았다!",
                                "#ffd447", ms=CAUGHT_MS)
                if main:
                    self.float_over(self.mine, "+%d exp" % main["gained"], "#7bffa0")
            # 잡았다는 글씨와 받은 경험치를 읽을 시간을 준다 (정리가 글씨까지 치운다)
            return self.after(CAUGHT_MS, self.finish_cleanup)
        b = r.get("battle")
        if b:
            self.b = b
        if getattr(self, "hiding", None) and self.hiding.hidden("foe"):
            self.hiding.apply("foe")         # 놓친 볼이 도로 띄웠다(show_wild_sprite) - 아직 하늘·땅속이다
        self.app.notify(r.get("message") or "놓쳤다!")
        self.play(r.get("events") or [], r or {})

    # ---------------- 연출 도구 ----------------
    def center(self, pet):
        """이펙트 레이어 기준 좌표. battle_fx 가 이 좌표로 그린다."""
        sx = pet.x + pet.fw / 2.0
        sy = pet.y + pet.fh / 2.0
        return self.layer.to_local(sx, sy) if self.layer else (sx, sy)

    @property
    def cv(self):
        return self.layer.cv if self.layer else None

    def to_local(self, x, y):
        return self.layer.to_local(x, y)

    def float_over(self, pet, text, color, ms=900):
        if not self.layer or not text:
            return
        t = FloatText(self.layer, pet.x + pet.fw / 2.0, pet.y - 6, text, color, ms=ms)
        self.texts.append(t)

    def find_move(self, ev):
        name = ev.get("move")
        dex = self.app.dex
        if dex and name:
            for m in (dex.moves or {}).values():
                if m.get("kr") == name:
                    return m
        return {"type": ev.get("moveType") or "NORMAL",
                "cat": ev.get("cat") or "physical", "flags": []}

    def lunge(self, who, done):
        """battle_fx 가 접촉기에서 부른다. 도트가 상대 쪽으로 달려든다.

        **공격 동작(Attack)은 여기서 안 돌린다.** 칸 크기가 크게 달라서
        (피카츄 걷기 32x40, 공격 80x80) 창이 커졌다 작아지는데, 이 연출은
        시작할 때 좌표를 잡아 두고 그 자리로 되돌린다. 둘이 겹치면서
        할퀴기 같은 기술을 쓸 때 도트가 튀었다. 몸만 움직인다.
        """
        pet = self.mine if who == "me" else self.foe
        other = self.foe if who == "me" else self.mine
        if not pet or not other:
            return done()
        pet.face_towards(other.x)
        cx, cy = pet.x + pet.ax, pet.y + pet.ay
        dx = 26 if other.x > pet.x else -26
        n = 5

        def go(i):
            if self.closed:
                return
            if i > n * 2:
                pet.x, pet.y = cx - pet.ax, cy - pet.ay
                pet.place()
                return self.after(80, done)
            k = i if i <= n else n * 2 - i
            pet.x = cx - pet.ax + dx * k / float(n)
            pet.place()
            self.after(22, lambda: go(i + 1))
        go(1)

    # 숨는 기술 (2.0, battle_fx.Hiding · vanish_fx). 도트가 저마다 창이라 창을 숨기고 옮긴다 -
    # 숨은 동안 맞아서 흔들려도(번개 · 지진) 창이 숨어 있으니 안 보인다.
    def _pet(self, who):
        return self.mine if who == "me" else self.foe if who == "foe" else None

    def _pet_show(self, who, on):
        pet = self._pet(who)
        if pet is None:
            return
        # 야생 표식(이름 Lv)도 같이 - 몸만 숨으면 표식이 빈 자리에 떠 있다 (쓰러질 때와 같다)
        wins = [pet.win] + [w for w in (getattr(pet, "badge_win", None),) if w]
        if on:
            for w in wins:
                PLAT.show_again(w)
            if self.layer:
                self.layer.raise_above()     # 다시 뜬 도트 창 위로 연출 · 체력바가 오게
        else:
            for w in wins:
                w.withdraw()

    def fx_shift(self, who, dx, dy):
        pet = self._pet(who)
        if pet is not None:
            pet.x += dx
            pet.y += dy
            pet.place()

    def fx_box(self, who):
        pet = self._pet(who)
        if pet is None or not self.layer:
            return None
        x0, y0 = self.layer.to_local(pet.x, pet.y)
        return (x0, y0, x0 + pet.fw, y0 + pet.fh)

    def shake(self, pet, done):
        """맞았다. 몸이 흔들리는 동안 맞는 동작을 돌린다.

        **왼쪽 위가 아니라 기준점을 잡아 둔다.** 맞는 동작은 칸이 커서
        (피카츄 걷기 32x40, 맞기 48x64) 창이 커졌다가, 끝나면 걷기로
        돌아가며 다시 작아진다. 창 왼쪽 위를 되돌리면 그 크기 차이만큼
        옆으로 밀려난다. 기준점(칸 한가운데)은 크기가 바뀌어도 같은 자리다.
        """
        pet.play("Hurt", once=True)
        cx = pet.x + pet.ax
        seq = [-7, 7, -5, 5, -3, 3, 0]

        def go(i):
            if self.closed:
                return
            if i >= len(seq):
                pet.x = cx - pet.ax
                pet.place()
                return done()
            pet.x = cx - pet.ax + seq[i]
            pet.place()
            self.after(30, lambda: go(i + 1))
        go(0)

    def faint(self, pet, done):
        """쓰러졌다. 아래로 가라앉는 동안 쓰러지는 동작을 돌린다.

        shake 와 같은 이유로 기준점을 잡아 둔다.
        """
        pet.play("Faint", once=True)
        cy = pet.y + pet.ay

        def go(i):
            if self.closed:
                return
            if i > 10:
                try:
                    pet.win.withdraw()
                    # 이름표·야생 표식도 같이 치운다. 안 치우면 쓰러진 자리
                    # 허공에 글자만 남는다. 내 포켓몬(Pet)에는 badge_win 이
                    # 없어서 예전에는 여기서 AttributeError 가 났는데, 아래
                    # except 가 삼켜서 아무도 몰랐다.
                    for w in (getattr(pet, "name_win", None),
                              getattr(pet, "badge_win", None)):
                        if w:
                            w.withdraw()
                except Exception:
                    pass
                pet.y = cy - pet.ay
                return self.after(240, done)
            pet.y = cy - pet.ay + i * 6
            pet.place()
            self.after(26, lambda: go(i + 1))
        go(1)

    def after(self, ms, fn):
        if self.closed:
            return
        j = self.root.after(ms, lambda: self._safe(fn))
        self.jobs.append(j)
        return j

    def _safe(self, fn, *args):
        """연출 한 조각을 돌린다. **터지면 로그를 남기고 배틀을 접는다.**

        after 와 응답으로 이어지는 사슬은 한 고리가 예외를 내면 거기서
        조용히 끊긴다. 그러면 finish_cleanup 에 영영 안 닿아서 app.battle
        이 남고(야생을 눌러도 반응이 없다), 배틀 동안 치워 둔 이름표도
        로그아웃할 때까지 안 돌아온다.
        """
        try:
            return fn(*args)
        except Exception as e:                              # noqa: BLE001
            tb = traceback.format_exc()
            config.log("배틀 연출 오류: %s\n%s" % (e, tb))
            if not self.closed:
                self.abort("배틀을 이어가지 못해 멈췄습니다.", tb)

    # ---------------- 정리 ----------------
    def finish_cleanup(self):
        if self.closed:
            return
        self.closed = True
        self.stop_auto()
        self.clear_bars()
        if self.fx:
            self.fx.stop()                   # 옮겨 둔 도트를 제자리로 (숨는 기술)
            self.fx = None
        if getattr(self, "hiding", None):
            self.hiding.forget_all()         # 숨은 채 끝났으면 도로 보이게
        evolves = getattr(self, "pending_evolve", None) or []
        if evolves:
            self.root.after(400, lambda: play_evolutions(self.app, evolves))
        if self.fx:
            self.fx.stop()
        for t in self.texts:
            t.stop()
        self.texts = []
        for j in self.jobs:
            try:
                self.root.after_cancel(j)
            except Exception:
                pass
        self.jobs = []
        if self.layer:
            self.layer.destroy()
            self.layer = None
        # 배틀 중에 메가진화했으면 원래 입던 모습으로 되돌린다
        mega_fx.release(self.app.overlay, [self.mine, self.foe])
        # 내 포켓몬은 원래 자리로 돌려보내고 다시 돌아다니게 한다
        if self.mine:
            self.mine.battling = False
            try:
                PLAT.show_again(self.mine.win)
            except Exception:                               # noqa: BLE001
                pass
            if self.saved_home:
                self.mine.x, self.mine.y = self.saved_home
                self.mine.clamp()
                # 배틀 중에 그 도트가 바탕화면에서 내려갔으면(sync 가 창을
                # 없앴으면) 여기서 터진다. 그러면 아래의 이름표 풀기와
                # app.battle 비우기에 못 닿는다.
                try:
                    self.mine.place()
                except Exception:                           # noqa: BLE001
                    pass
        # 치워 뒀던 이름표를 되살린다. **내 포켓몬 창을 다시 보인 뒤에**
        # 푼다 - Overlay 는 창이 숨은 도트에는 이름표를 안 띄우므로, 쓰러진
        # 채로 풀면 그 도트의 이름표만 안 돌아온다.
        self._release_names()
        self.app.battle = None
        self.app.request_sync()
        if self.app.wild:
            self.app.wild.check()
        config.log("배틀 종료")

    def _release_names(self):
        """begin() 에서 막은 이름표를 푼다. 몇 번을 불러도 한 번만 푼다."""
        ov, self._names_ov = self._names_ov, None
        if ov is None:
            return
        try:
            ov.release_names()
        except Exception as e:                              # noqa: BLE001
            config.log("이름표를 되살리지 못했습니다: %s" % e)

    def close(self):
        self.finish_cleanup()


def evolve_learned_text(info):
    """진화하면서 배운 기술을 한 줄로. 없으면 빈 글."""
    learned = info.get("learned") or []
    pending = info.get("pending") or []
    if not learned and not pending:
        return ""
    bits = []
    if learned:
        bits.append("  그리고 %s 을(를) 배웠다!" % ", ".join(learned))
    if pending:
        # 자리가 없어 아직 못 배운 것. 잠시 뒤에 창이 떠서 물어본다.
        bits.append("  %s 을(를) 배우려 한다." % ", ".join(pending))
    line = "".join(bits)
    return natural(line)


def exp_news(app, grants):
    """서버가 준 경험치 결과(exp 목록)에서 화면이 할 일을 뽑는다.

    돌려주는 것: (알릴 말들, 진화 목록, 싸운 포켓몬의 몫 또는 None)

    쓰러뜨렸을 때와 잡았을 때(1.8.1) 가 같이 쓴다. 자리가 없어 못 배운 기술은
    여기서 줄을 세워 둔다 (app.want_learn - 연출이 끝난 뒤에 물어본다).
    """
    msgs, evolves, main = [], [], None
    for e in grants or []:
        if e.get("leveledUp"):
            msgs.append("%s 레벨 %d!" % (e["name"], e["level"]))
        # 기술을 배운 건 반드시 알린다. 네 개가 차면 오래된 것이 밀려나는데,
        # 말없이 사라지면 아끼던 기술이 없어진 걸 한참 뒤에야 알게 된다.
        learned = e.get("learned") or []
        if learned:
            msgs.append(natural("%s 은(는) %s 을(를) 배웠다!"
                                % (e["name"], ", ".join(learned))))
        # 자리가 없어 아직 못 배운 것. **여기서 창을 띄우지 않는다** - 연출이
        # 도는 중이고, 자동으로 싸우는 중이라 화면을 안 보고 있을 수 있다.
        if e.get("pendingIds"):
            msgs.append(natural("%s 은(는) %s 을(를) 배우려 한다."
                                % (e["name"], ", ".join(e.get("pending") or []))))
            app.want_learn(e.get("id"), e["name"])
        if e.get("evolve"):
            evolves.append(dict(e["evolve"], pokemonId=e.get("id")))
        if main is None and not e.get("shared"):
            main = e
    return msgs, evolves, main


def play_evolutions(app, infos):
    """진화 연출을 차례로 재생한다.

    학습장치로 파티 전원이 경험치를 받으므로 한 판에 두 마리가 같이
    진화할 수 있다. 겹쳐서 틀면 뒤죽박죽이 되니 하나씩 이어서 튼다.
    """
    rest = list(infos)
    if not rest:
        app.request_sync()
        return
    info = rest.pop(0)
    ov = getattr(app, "overlay", None)
    pet = (getattr(ov, "pets", {}) or {}).get(info.get("pokemonId")) if ov else None
    text = natural("%s 은(는) %s 으로(로) 진화했다!"
                   % (info["fromKr"], info["toKr"]))
    # **진화하면서 배우는 기술이 있다.** 말없이 들어가면 언제 생긴
    # 건지 알 길이 없고, 넉 장이 차서 밀려난 것도 모르고 지나간다.
    text += evolve_learned_text(info)
    # 진화하면서 배울 기술이 자리에 안 들어가면 물어봐야 한다. 연출이
    # 다 끝난 뒤에 뜬다 - app 이 줄을 세워 하나씩 묻는다.
    if info.get("pendingIds"):
        app.want_learn(info.get("pokemonId"), info.get("toKr", ""))
    if pet is None:
        # 바탕화면에 없으면(박스에 있으면) 글로만 알린다
        app.notify("축하합니다! " + text)
        return play_evolutions(app, rest)
    evolve_fx.play(app, pet, info,
                   on_done=lambda: play_evolutions(app, rest))
