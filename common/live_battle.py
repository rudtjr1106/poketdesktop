# -*- coding: utf-8 -*-
"""실시간 1:1 배틀 — **양쪽 다 사람이 고른다.**

지금까지 유저 배틀(party_battle)은 매칭 순간 서버가 판 전체를 돌려 로그로
남기고 양쪽은 그걸 재생만 했다. 사람이 개입할 자리가 없었다. 여기서는
**둘이 동시에 고르고, 둘 다 들어오면 그 턴이 진행된다.**

레이드(raid_battle)와 같은 틀이다 - 서버에 따로 도는 시계가 없으므로
'고른 것을 적어 두고, 다 모이면 그 자리에서 한 턴을 돈다'. 다른 점은
사람이 둘뿐이고 양쪽 다 사람이라는 것이다.

## 한 턴

    1. 둘 다 고른다 (기술 / 교체 / 기권). 제한 시간을 넘긴 쪽은 서버가
       대신 고른다 (auto_choice - 지금 가장 센 기술).
    2. 교체가 먼저(a -> b), 그다음 기술을 우선도·스피드 순으로.
    3. 턴 끝 (화상·날씨·먹다남은음식 ...)
    4. 쓰러졌거나 유턴으로 물러난 쪽은 **그 자리에서 다음을 고른다**
       (phase="switch"). 상대는 기다린다. 본가와 같다.

## 시점

엔진은 **늘 a 쪽 기준**으로 돈다 (bt.me = a, bt.foe = b). b 에게 줄 때는
party_battle.flip 으로 한 번 뒤집는다 - 이미 유저 배틀 재생에서 쓰고 있는
것이라 이벤트 종류가 늘어도 같이 따라온다.

## 저장

관장·레이드와 같다. 턴마다 DB 에 통째로 자고 다음 요청에서 깬다. 난수
상태까지 남기므로 같은 턴을 다시 보내 결과를 골라 먹을 수 없다.

## 챔피언로드

여기서 다루는 것은 '두 사람이 한 판을 실시간으로 둔다' 뿐이다. 누가
누구와 붙는지, 무엇을 걸고 붙는지는 서버(app/live.py)가 정한다. 나중에
챔피언로드가 같은 엔진 위에 다른 규칙을 얹을 수 있게 하려는 것이다.
"""
import random

from . import abilities as A
from . import battle as B
from . import field as FD
from . import held as H
from . import illusion as IL
from . import movecalc as MC
from . import pokelogic as P
from . import statusmoves as SM
from .party_battle import flip_log

TEAM_MAX = 6
STATS = ("hp", "atk", "def", "spa", "spd", "spe")
# 이 턴을 넘기면 남은 머릿수로 판정한다. 사람이 두는 판이라 관장(400)보다
# 짧게 둔다 - 서로 회복기만 쓰면 끝이 안 난다.
MAX_TURNS = 150

# 이 판에서 쓸 레벨. 양쪽 다 여기에 맞춘다 (높으면 내리고 낮으면 올린다).
LEVEL = 50

# 상대에게는 안 보이는 것 (view_mon 이 mine=True 일 때만 싣는 것). 일 목록의 '내보낸 포켓몬' 에서도 뺀다 (events_for)
PRIVATE_KEYS = ("ability", "abilityKr", "id", "held", "heldKr", "locked")


def public_mon(mon):
    """상대에게 보여 줄 포켓몬 (지닌 도구 · 특성 · 번호 · 구애 잠금을 뺀 것)."""
    return dict((k, v) for k, v in (mon or {}).items() if k not in PRIVATE_KEYS)


def leveled(mon, level=LEVEL):
    """레벨만 맞춘 사본. 개체값·노력치·성격·도구·기술은 그대로."""
    return P.at_level(mon, level)


class LiveDuel(B.Battle):
    """쓰러져도 판을 안 끝내는 Battle. 끝내는 건 LiveBattle 이 한다."""

    def _check_faint(self, ev):
        for who, f in (("foe", self.foe), ("me", self.me)):
            if not f.alive() and not f.ab.get("fainted"):
                f.ab["fainted"] = True
                self._note_fall(who)            # 다음 턴의 원수갚기가 본다
                prefix = self.foe_prefix if who == "foe" else ""
                ev.append({"t": "faint", "who": who,
                           "text": "%s%s 은(는) 쓰러졌다!" % (prefix, f.name)})


class Player(object):
    """판에 앉은 사람 하나."""

    def __init__(self, uid, name, team):
        self.uid = int(uid)
        self.name = name or "?"
        self.team = team
        self.slot = next((i for i, f in enumerate(team) if f.alive()), 0)
        # 파티 순서 (일루전이 맨 뒤의 포켓몬을 본다, 2.6.3) - 나와 있는 자리가 맨 앞, 바꿀 때마다 맞바꾼다 (common/illusion.py)
        self.order = IL.start_order(len(team), self.slot)
        self.choice = None              # 이번 턴에 할 것
        self.need_switch = False        # 다음 포켓몬을 골라야 한다
        self.pending_out = None         # 유턴·배턴터치로 물러나는 중
        self.forfeited = False
        self.auto = 0                   # 서버가 대신 고른 횟수
        self.idle = 0                   # 그 가운데 **잇달아** 넘긴 수 (고르면 0 - 랜덤 배틀컵의 기권패가 본다)
        self.seen = {self.slot}         # 한 번이라도 나온 자리 (랜덤 배틀컵은 안 나온 것을 상대에게 안 보여 준다)
        self.mega_req = False           # 이번 턴에 메가진화 (시즌 3)
        self.tera_req = False           # 이번 턴에 테라스탈 (2.5.0)
        self.z_req = False              # 이번 턴에 고른 기술을 Z기술로 (시즌 4)

    @property
    def mon(self):
        return self.team[self.slot]

    def alive_slots(self):
        return [i for i, f in enumerate(self.team) if f.alive()]

    def wiped(self):
        return not self.alive_slots()

    def playing(self):
        return not self.forfeited and not self.wiped()


class LiveBattle(object):

    def __init__(self, dex, a, b, rng=None, max_turns=MAX_TURNS):
        """a, b: (uid, 이름, [mon ...]). mon 은 이미 레벨을 맞춘 것."""
        self.dex = dex
        self.rng = rng or random.Random()
        self.max_turns = int(max_turns)
        self.a = Player(a[0], a[1], [self._fighter(m) for m in a[2][:TEAM_MAX]])
        self.b = Player(b[0], b[1], [self._fighter(m) for m in b[2][:TEAM_MAX]])
        if not self.a.team or not self.b.team:
            raise ValueError("양쪽 다 포켓몬이 있어야 합니다.")
        self.field = FD.Field()
        # 메가진화 (시즌 3). 키스톤은 서버가 채운다 (관장 8곳). 자리는 a=me, b=foe.
        self.keystone = {"me": False, "foe": False}
        self.mega_done = set()
        B.gimmick_init(self)             # Z링 (시즌 4) · 테라오브 (2.5.0). 서버가 채운다
        self._wire()
        self.turn = 0
        # **판이 실제로 움직인 횟수.** turn 과 다르다 - 교체(_do_switches)는
        # 턴을 안 올리므로, 화면이 turn 만 보면 상대가 다음 포켓몬을 내보낸
        # 것을 못 알아채고 제한 시간이 다 갈 때까지 옛 화면에 앉아 있게 된다.
        # rev(서버 칸)도 못 쓴다 - 고르기만 해도 오르기 때문이다.
        self.step = 0
        self.over = False
        self.result = None              # "a" / "b" / "draw"
        self.reason = None              # ko / forfeit / turns
        self.started = False
        self.mid = None                 # 턴 도중에 멈춘 자리 (유턴으로 물러나는 중 - _pause 를 보라)
        # 랜덤 배틀컵의 규칙 (시즌 9, 서버가 켠다). 친구 · 독도 판은 꺼진 채 전과 같다.
        self.timeout_max = 0            # 이만큼 잇달아 시간을 넘기면 기권패 (0 = 안 본다)
        self.mask = False               # 아직 안 나온 상대 포켓몬을 가린다

    # ---------------- 만들기 ----------------
    def _fighter(self, mon):
        f = B.Fighter(self.dex, mon)
        f.ability_on = True
        return f

    def _wire(self):
        self.bt = LiveDuel(self.dex, self.a.mon, self.b.mon, self.rng,
                           ai="trainer", field=self.field)
        self.bt.teams = {"me": self.a.team, "foe": self.b.team}
        self.bt.foe_prefix = "상대 "
        self.bt.max_turns = 10 ** 9      # 끝내는 건 여기서 한다
        self.bt.kind = "pvp"
        self.bt.switcher = self._move_switch
        self.bt.keystone = self.keystone
        self.bt.mega_done = self.mega_done
        B.gimmick_share(self, self.bt)

    def side(self, who):
        return self.a if who == "a" else self.b

    def other(self, who):
        return "b" if who == "a" else "a"

    @staticmethod
    def _seat(who):
        """엔진 안에서의 자리. a 가 me, b 가 foe 다."""
        return "me" if who == "a" else "foe"

    # ---------------- 시작 ----------------
    def start(self):
        if self.started:
            return []
        self.started = True
        ev = [{"t": "intro", "me": self.a.name, "foe": self.b.name,
               "text": "%s 님과의 승부가 시작됐다!" % self.b.name}]
        self._illusion("a")
        ev.append(self._out_event("a"))
        self._illusion("b")
        ev.append(self._out_event("b"))
        self._entry_abilities(ev, fresh=False)
        return ev

    def _illusion(self, who):
        """일루전: 나온다는 일보다 먼저 둔갑할 포켓몬을 고른다 (abilities.illusion_enter, 2.6.3)."""
        p = self.side(who)
        return A.illusion_enter(self.bt, p.mon, p.team, p.order, p.slot)

    def _out_event(self, who, text=None):
        p = self.side(who)
        seat = self._seat(who)
        return {"t": "switch", "who": seat, "slot": p.slot,
                "mon": self.view_mon(p.mon, True),
                "text": text or ("가랏! %s!" % p.mon.name if who == "a"
                                 else "상대는 %s 을(를) 내보냈다!" % p.mon.name)}

    def _entry_abilities(self, ev, only=None, fresh=True):
        """나온 순간의 특성 (위협·다운로드 ...). 빠른 쪽부터."""
        pair = [("me", self.a.mon), ("foe", self.b.mon)]
        if only:
            pair = [x for x in pair if x[0] in only]
        pair.sort(key=lambda x: -x[1].stat("spe"))
        for seat, f in pair:
            if not f.alive():
                continue
            team = self.a.team if seat == "me" else self.b.team
            f.ab["down"] = sum(1 for x in team if not x.alive())
            A.on_switch_in(self.bt, f, seat, ev)
            SM.on_enter_abilities(self.bt, f, seat, ev)
            if not fresh:
                f.ab["fresh"] = False

    # ---------------- 고르기 ----------------
    def phase(self):
        """지금 무엇을 고를 차례인가. choose(기술·교체) / switch(다음 포켓몬)."""
        if self.a.need_switch or self.b.need_switch:
            return "switch"
        return "choose"

    def can_act(self, who):
        p = self.side(who)
        if self.over or not p.playing():
            return False
        if self.phase() == "switch":
            return p.need_switch
        return True

    def valid_switches(self, who):
        p = self.side(who)
        return [i for i in p.alive_slots() if i != p.slot]

    def choose(self, who, kind, value=None, mega=False, z=False, tera=False):
        """이 사람이 이번에 할 것을 적어 둔다. 턴은 아직 안 돈다.

        mega: 이 턴에 메가진화 (기술을 고를 때만, 될 때만 받는다).
        z: 고른 기술을 Z기술로 (시즌 4, 같은 조건). tera: 테라스탈 (2.5.0, 같은 조건).
        """
        p = self.side(who)
        p.mega_req = bool(mega) and kind == "move" \
            and self.bt.can_mega(self._seat(who)) is not None
        p.tera_req = bool(tera) and kind == "move" \
            and self.bt.can_tera(self._seat(who)) is not None
        p.z_req = bool(z) and kind == "move" and value in self.bt.z_moves(self._seat(who))
        if self.over:
            raise ValueError("이미 끝난 승부입니다.")
        if kind == "forfeit":
            # **기권은 내 차례가 아니어도 된다.** 예전에는 아래의 '고를 차례' 판정을
            # 먼저 봐서, 상대가 다음 포켓몬을 고르는 동안에는 "지금은 고를 차례가
            # 아닙니다" 로 거절됐다. 판이 안 끝나니 창을 닫아도, 껐다 켜도 다시 떴다
            # (제보, 1.9.2). 아직 이 판에 남아 있는 사람이면 언제든 그만둘 수 있다.
            if not p.playing():
                raise ValueError("이미 끝난 승부입니다.")
            p.choice = ("forfeit", None)
            return p.choice
        if not self.can_act(who):
            raise ValueError("지금은 고를 차례가 아닙니다.")
        if self.phase() == "switch" and kind != "switch":
            raise ValueError("다음 포켓몬을 골라야 합니다.")
        if kind == "switch":
            slot = int(value)
            if slot not in self.valid_switches(who):
                raise ValueError("그 포켓몬으로는 바꿀 수 없습니다.")
            if self.phase() != "switch" and SM.trapped(self.bt, p.mon):
                raise ValueError("%s 은(는) 붙잡혀 있어서 교체할 수 없습니다." % p.mon.name)
            # 반동으로 쉬는 턴·날뛰는 중·모으는 중에는 자리를 못 뜬다 (본가는 고르는 화면이 안 뜬다)
            stay = SM.must_stay(p.mon) if self.phase() != "switch" else None
            if stay:
                raise ValueError(stay)
            p.choice = ("switch", slot)
        elif kind == "move":
            # 역린류·2턴 기술로 잠겨 있으면 그것으로 바꿔 받는다
            key = SM.locked_move(p.mon, self.bt) or value or ""
            if key != B.STRUGGLE:
                if key not in p.mon.pp:
                    raise ValueError("그 기술은 배우지 않았습니다.")
                if p.mon.pp.get(key, 0) <= 0:
                    raise ValueError("그 기술은 PP 가 없습니다.")
                why = SM.restricted(self.bt, p.mon, key)
                enc = p.mon.cond.get("encore")
                if why and not (enc and enc.get("move") == key):
                    raise ValueError(why)
            p.choice = ("move", key)
        else:
            raise ValueError("무엇을 할지 알 수 없습니다.")
        return p.choice

    def auto_choice(self, who):
        """시간 안에 못 고른 사람 대신. 교체 차례면 다음 포켓몬, 아니면 가장 센 기술."""
        p = self.side(who)
        if self.phase() == "switch":
            left = self.valid_switches(who) or p.alive_slots()
            return ("switch", left[0]) if left else ("move", B.STRUGGLE)
        foe = self.side(self.other(who)).mon
        best, score = None, -1.0
        for key in self.bt.usable(p.mon):
            md = self.bt.move_of(key)
            if not MC.attacks(md):
                continue
            d = self.bt.estimate(p.mon, foe, key)
            if d > score:
                best, score = key, d
        return ("move", best or self.bt.usable(p.mon)[0])

    def ready(self):
        """고를 사람이 모두 골랐는가.

        **기권은 상대를 안 기다린다.** 한쪽이 그만두겠다고 했는데 상대가
        고를 때까지 판이 멈춰 있으면, 그만둔 사람은 창을 닫고 가 버리고
        남은 사람은 제한 시간을 다 기다려야 한다.
        """
        for w in ("a", "b"):
            c = self.side(w).choice
            if c and c[0] == "forfeit":
                return True
        return all(self.side(w).choice is not None
                   for w in ("a", "b") if self.can_act(w))

    def waiting(self):
        return [w for w in ("a", "b") if self.can_act(w) and self.side(w).choice is None]

    # ---------------- 한 턴 ----------------
    def resolve(self):
        """한 턴(또는 교체 한 번)을 돈다. 일어난 일 목록 (a 쪽 기준)."""
        if self.over:
            return [{"t": "over", "result": self.result}]
        if not self.started:
            return self.start()
        self.step += 1
        for w in ("a", "b"):
            if self.can_act(w) and self.side(w).choice is None:
                self.side(w).choice = self.auto_choice(w)
                self.side(w).auto += 1
                self.side(w).idle += 1
            elif self.can_act(w):
                self.side(w).idle = 0
        # 기권은 어느 단계에서든 그 자리에서 끝난다.
        for w in ("a", "b"):
            c = self.side(w).choice
            if c and c[0] == "forfeit":
                ev = []
                self._give_up(w, ev)
                for x in ("a", "b"):
                    self.side(x).choice = None
                return ev
        gone = [w for w in ("a", "b") if self.timeout_max and self.side(w).idle >= self.timeout_max]
        if gone:
            return self._timed_out(gone)
        if self.phase() == "switch":
            return self._do_switches()
        return self._do_turn()

    def _do_switches(self):
        """쓰러졌거나 물러난 쪽이 다음 포켓몬을 낸다. 턴은 안 는다."""
        ev = []
        fresh = []
        for w in ("a", "b"):
            p = self.side(w)
            if not p.need_switch:
                continue
            kind, value = p.choice or self.auto_choice(w)
            p.choice = None
            if kind == "forfeit":
                self._give_up(w, ev)
                continue
            p.need_switch = False
            out, p.pending_out = p.pending_out, None
            carry = ({"mode": out["mode"], "state": out.get("state")}
                     if out and out["mode"] in ("pass", "shed") else None)
            self._switch(w, int(value), ev, carry=carry, trigger=False)
            fresh.append(self._seat(w))
        mid, self.mid = self.mid, None
        if self.over:
            return ev
        if fresh:
            self._entry_abilities(ev, only=fresh, fresh=False)
            self.bt._check_faint(ev)      # 압정에 쓰러질 수 있다
        if mid:
            # 유턴·볼트체인지로 **턴 도중에** 물러났다. 남은 차례(상대의 기술)와 턴 끝을 마저 돈다.
            self._wake(mid)
            if self._run(mid["order"], mid["moves"], mid["actors"], ev):
                return ev                 # 또 멈췄다 (상대도 유턴을 썼다)
            return self._end_turn(ev)
        if fresh:
            self._settle(ev)
        return ev

    def _do_turn(self):
        ev = []
        self.turn += 1
        self.bt.turn_no = self.turn
        self.bt.begin_turn()

        # 기권이 있으면 거기서 끝
        for w in ("a", "b"):
            if (self.side(w).choice or ("", None))[0] == "forfeit":
                self._give_up(w, ev)
        if self.over:
            return ev

        moves = {}
        for w in ("a", "b"):
            p = self.side(w)
            kind, value = p.choice or ("move", None)
            if kind == "switch":
                self._switch(w, int(value), ev)
            else:
                key = value
                if key != B.STRUGGLE and (key not in p.mon.pp
                                          or p.mon.pp.get(key, 0) <= 0):
                    key = self.bt.usable(p.mon)[0]
                if p.mon.held:
                    key = H.force_move(p.mon, key, ev, self._seat(w), self.bt)
                moves[self._seat(w)] = key

        # 메가진화 (시즌 3): 둘 다 고른 뒤, 순서를 정하기 전에. 빠른 쪽부터.
        self.bt.mega_step({"me": self.a.mega_req and "me" in moves,
                           "foe": self.b.mega_req and "foe" in moves}, ev)
        self.a.mega_req = self.b.mega_req = False
        # 테라스탈 (2.5.0) · Z기술 (시즌 4): 메가진화 다음에. 교체한 쪽은 못 한다.
        self.bt.tera_step({"me": self.a.tera_req and "me" in moves,
                           "foe": self.b.tera_req and "foe" in moves}, ev)
        self.bt.z_request("me", moves.get("me"), self.a.z_req)
        self.bt.z_request("foe", moves.get("foe"), self.b.z_req)
        self.a.tera_req = self.b.tera_req = self.a.z_req = self.b.z_req = False

        me, foe = self.a.mon, self.b.mon
        me.flinched = False
        foe.flinched = False
        mm, fm = moves.get("me"), moves.get("foe")
        # 이 턴에 누가 무엇을 하려는지 (교체한 쪽은 None) - 기습·질풍신뢰가 본다
        self.bt.pending = {"me": mm, "foe": fm}
        if mm and fm:
            order = self.bt._order(mm, fm, ev)
        elif mm:
            order = ["me"]
        elif fm:
            order = ["foe"]
        else:
            order = []
        me.moved_second = bool(order) and order[0] != "me"
        foe.moved_second = bool(order) and order[0] != "foe"

        # 이 턴에 움직일 자리. 턴 도중에 바뀐 포켓몬(끌려 나왔거나 물러난 뒤 나온)은 안 움직인다.
        actors = {"me": self.a.slot, "foe": self.b.slot}
        if self._run(order, moves, actors, ev):
            return ev                     # 교체할 포켓몬을 고르는 동안 턴이 멈췄다
        return self._end_turn(ev)

    def _run(self, order, moves, actors, ev):
        """남은 차례를 돈다. **사람이 고를 교체가 걸리면 거기서 멈춘다** (True).

        유턴·볼트체인지·퀵턴·배턴터치·막말내뱉기·순간이동은 쓰자마자 물러나는 기술이다 (1.10.4).
        예전에는 턴이 다 끝난 뒤에 물었다 - 그래서 물러나려던 포켓몬이 상대의 기술을 그대로 맞고,
        턴 끝의 독·날씨 피해까지 받고 나서야 바뀌었다. 원작에서는 나온 포켓몬이 대신 맞는다.
        """
        order = list(order)
        while order:
            seat = order.pop(0)
            p, q = (self.a, self.b) if seat == "me" else (self.b, self.a)
            if p.slot != actors[seat]:
                continue                  # 이번 턴에 끌려 나온 쪽은 안 움직인다
            user, target = p.mon, q.mon
            if not user.alive() or not target.alive():
                continue
            self.bt._use(seat, user, target, moves[seat], ev)
            if self._pause(order, moves, actors, ev):
                return True
        return False

    def _pause(self, order, moves, actors, ev):
        """물러나기로 한 쪽이 있으면 턴을 여기서 멈추고 누구를 낼지 묻는다. 멈췄으면 True.

        상대가 다 쓰러졌으면 안 멈춘다 - 판이 끝난다 (턴 끝 정리가 한다).
        """
        if self.over:
            return False
        out = []
        for w in ("a", "b"):
            p = self.side(w)
            if not p.pending_out:
                continue
            if not (p.mon.alive() and self.valid_switches(w)) or self.side(self.other(w)).wiped():
                p.pending_out = None
                continue
            out.append(w)
        if not out:
            return False
        for w in out:
            p = self.side(w)
            p.need_switch = True
            ev.append({"t": "choose", "who": self._seat(w),
                       "text": "%s 님이 교체할 포켓몬을 고르고 있다..." % p.name})
        for w in ("a", "b"):
            self.side(w).choice = None    # 이 턴의 기술은 mid 가 들고 있다. 이제 고를 것은 교체뿐이다
        # 저장했다 깨어나도 턴이 이어지게, 이 턴에만 있는 것들을 같이 적어 둔다.
        me, foe = self.a.mon, self.b.mon
        self.mid = {"order": list(order), "moves": dict(moves), "actors": dict(actors),
                    "pending": dict(self.bt.pending or {}), "acted": sorted(self.bt.acted or ()),
                    "flinched": {"me": bool(me.flinched), "foe": bool(foe.flinched)},
                    "second": {"me": bool(me.moved_second), "foe": bool(foe.moved_second)},
                    "hurt": {"me": me.hurt, "foe": foe.hurt},
                    # 아직 안 움직인 쪽이 이 턴에 Z기술로 쓰겠다고 한 기술 (시즌 4). 안 적어 두면
                    # 상대가 먼저 유턴으로 물러나는 사이에 요청이 사라져 보통 기술이 나간다.
                    "z": dict(self.bt.z_want or {})}
        return True

    def _wake(self, mid):
        """멈췄던 턴의 사정을 되살린다. 그사이 새로 나온 포켓몬은 이 턴에 아무것도 안 했다."""
        bt = self.bt
        bt.pending = dict(mid.get("pending") or {})
        bt.acted = set(mid.get("acted") or ())
        bt.z_want = dict(mid.get("z") or {})
        for seat, p in (("me", self.a), ("foe", self.b)):
            if p.slot != (mid.get("actors") or {}).get(seat):
                bt.pending[seat] = None   # 나온 포켓몬은 이 턴에 기술을 안 쓴다 (기습이 본다)
                bt.z_want.pop(seat, None)
                continue
            p.mon.flinched = bool((mid.get("flinched") or {}).get(seat))
            p.mon.moved_second = bool((mid.get("second") or {}).get(seat))
            p.mon.hurt = (mid.get("hurt") or {}).get(seat)

    def _end_turn(self, ev):
        """턴 끝: 독·날씨 같은 것, 쓰러진 쪽 정리, 턴 수 제한."""
        # 마지막끼리 쓰러뜨린 턴에도 턴 끝이 돈다 - 무승부가 날 수 있다. **시즌 중에 판정을 바꾸지 않는다**
        # (형평성, 2026-10-20 사용자 결정 - trainer_battle._end_turn 과 같다).
        if self.a.mon.alive() or self.b.mon.alive():
            self.bt._end_of_turn(ev)
        self.bt._check_faint(ev)
        self._settle(ev)
        for w in ("a", "b"):
            self.side(w).choice = None
        if not self.over and self.turn >= self.max_turns:
            self._by_headcount(ev)
        return ev

    # ---------------- 교체 ----------------
    def _switch(self, who, slot, ev, trigger=True, carry=None, dragged=False):
        p = self.side(who)
        seat = self._seat(who)
        old = p.mon
        if old.alive():
            A.on_switch_out(old)
            ev.append({"t": "recall", "who": seat,
                       "text": ("%s 은(는) 끌려 나갔다!" % old.name) if dragged
                       else ("%s, 돌아와!" % old.name if who == "a"
                             else "상대는 %s 을(를) 불러들였다!" % old.name)})
        SM.on_leave(self.bt, seat)
        old.stages = dict((k, 0) for k in B.STAGE_KEYS)
        old.flinched = False
        old.locked = None
        old.clear_volatile()
        old.types_override = None
        IL.swap(p.order, p.slot, slot)          # 파티 순서 (일루전)
        p.slot = slot
        p.seen.add(slot)
        if seat == "me":
            self.bt.me = p.mon
        else:
            self.bt.foe = p.mon
        if carry:
            SM.apply_pass(p.mon, carry.get("state"),
                          shed=carry.get("mode") == "shed")
        self._illusion(who)
        ev.append(self._out_event(who))
        self.bt.enter(seat, ev)
        if trigger and p.mon.alive():
            self._entry_abilities(ev, only=[seat], fresh=False)

    def _move_switch(self, seat, mode, ev, key, state=None):
        """기술이 부른 교체 (유턴·울부짖기 ...). 해냈으면 True."""
        who = "a" if seat == "me" else "b"
        p = self.side(who)
        others = self.valid_switches(who)
        if not others:
            return False
        if mode == "drag":
            self._switch(who, self.rng.choice(others), ev, dragged=True)
            return True
        # 누구를 낼지는 **사람이 고른다.** 그 기술이 끝나자마자 묻는다 (_pause) - 턴은 거기서
        # 멈췄다가, 고른 포켓몬이 나온 뒤에 이어진다.
        p.pending_out = {"mode": mode, "state": state, "key": key}
        ev.append({"t": "msg", "who": seat,
                   "text": "%s 은(는) 돌아갈 준비를 한다!" % p.mon.name})
        return True

    # ---------------- 정리 ----------------
    def _give_up(self, who, ev):
        p = self.side(who)
        if p.forfeited or self.over:
            return
        p.forfeited = True
        p.choice = None
        p.need_switch = False
        ev.append({"t": "msg", "who": self._seat(who),
                   "text": "%s 님이 승부를 포기했다..." % p.name})
        self._finish(self.other(who), "forfeit", ev)

    def _timed_out(self, gone):
        """잇달아 시간을 넘긴 사람은 기권패. 둘 다면 무승부 (랜덤 배틀컵 - 자리를 비운 사람을 상대가 몇 분씩 기다리지 않게)."""
        ev = []
        for w in gone:
            p = self.side(w)
            p.forfeited = True
            ev.append({"t": "msg", "who": self._seat(w),
                       "text": "%s 님이 %d번 잇달아 시간을 넘겨 기권했다..." % (p.name, p.idle)})
        for w in ("a", "b"):
            self.side(w).choice = None
        self._finish("draw" if len(gone) > 1 else self.other(gone[0]), "timeout", ev)
        return ev

    def _settle(self, ev):
        if self.over:
            return
        a_out, b_out = self.a.wiped(), self.b.wiped()
        if a_out and b_out:
            return self._finish("draw", "ko", ev)
        if a_out:
            return self._finish("b", "ko", ev)
        if b_out:
            return self._finish("a", "ko", ev)
        for w in ("a", "b"):
            p = self.side(w)
            if not p.mon.alive():
                p.need_switch = True
                p.pending_out = None
                p.choice = None
                ev.append({"t": "choose", "who": self._seat(w),
                           "text": "%s 님이 다음 포켓몬을 고르고 있다..." % p.name})
            elif p.pending_out and self.valid_switches(w):
                p.need_switch = True
                p.choice = None
                ev.append({"t": "choose", "who": self._seat(w),
                           "text": "%s 님이 교체할 포켓몬을 고르고 있다..." % p.name})
            else:
                p.pending_out = None

    def _by_headcount(self, ev):
        na = sum(1 for f in self.a.team if f.alive())
        nb = sum(1 for f in self.b.team if f.alive())
        if na == nb:
            ra = sum(f.hp / float(f.maxhp or 1) for f in self.a.team)
            rb = sum(f.hp / float(f.maxhp or 1) for f in self.b.team)
            na, nb = ra, rb
        self._finish("a" if na > nb else ("b" if na < nb else "draw"),
                     "turns", ev)

    def _finish(self, result, reason, ev):
        self.over = True
        self.result = result
        self.reason = reason
        self.a.need_switch = self.b.need_switch = False
        if result == "draw":
            text = "승부가 나지 않았다." if reason == "timeout" else "양쪽 모두 쓰러졌다..."
        else:
            text = "%s 님이 이겼다!" % self.side(result).name
        ev.append({"t": "over", "result": result, "reason": reason, "text": text})

    def outcome(self, who):
        """그 사람 기준의 승패. win / lose / draw."""
        if not self.over:
            return None
        if self.result == "draw":
            return "draw"
        return "win" if self.result == who else "lose"

    def left(self, who):
        return len(self.side(who).alive_slots())

    # ---------------- 보여주기 ----------------
    def view_mon(self, f, mine):
        sp = f.species or {}
        dex = self.dex
        out = {
            # 변신(메타몽)한 동안은 상대의 모습 번호 (statusmoves.h_transform 의 cond["look"])
            # 이름은 진짜 이름 (일루전으로 둔갑한 동안에도 - 겉모습은 아래 disguise, 2.6.3)
            "species": f.mon["species"], "num": f.cond.get("look") or sp.get("num"), "name": f.real_name,
            "level": f.level, "hp": f.hp, "maxhp": f.maxhp,
            "status": f.status, "statusKr": B.STATUS_KR.get(f.status),
            "gender": f.mon.get("gender"), "shiny": bool(f.mon.get("shiny")),
            # 이로치가 고른 색 (1.8.0, common/tint). 없으면 None.
            "tint": f.mon.get("tint") if f.mon.get("shiny") else None,
            "types": [dex.type_name(t) for t in f.types()], "typeIds": f.types(),
            "stages": dict((k, v) for k, v in f.stages.items() if v),
            "fainted": not f.alive(),
            "mega": bool(f.mega),
            "tera": f.tera, "teraKr": dex.type_name(f.tera) if f.tera else None,    # 2.5.0
            # 조이기류에 붙잡혀 있나 {move, moveKr, turns} (게시판 #664). 남은 턴은 내가 건 것만 - statusmoves.bound_view
            "bound": SM.bound_view(self.bt, f, mine),
        }
        disguise = f.cond.get("illusion") if f.alive() else None
        if disguise:
            # 일루전으로 둔갑한 겉모습 (2.6.3) - 새 앱은 이것을 그린다. 도구 · 특성은 없다
            out["disguise"] = dict(disguise)
        if mine or (f.ab.get("shown") and not disguise):
            out["ability"] = f.ability
            out["abilityKr"] = dex.ability_name(f.ability) if f.ability else None
        if mine:
            out["id"] = f.mon.get("id")
            out["held"] = f.held
            out["heldKr"] = H.name(f.held) if f.held else None
            out["locked"] = f.locked
        return out

    def moves_of(self, who):
        p = self.side(who)
        f, dex = p.mon, self.dex
        out = []
        for m in f.moves:
            md = dex.move(m) or {}
            t = B.shown_type(md, f)                # 가면·플레이트로 바뀐 타입 (게시판 #259)
            out.append({"key": m, "kr": dex.move_name(m), "type": t,
                        "typeKr": dex.type_name(t), "cat": md.get("cat"),
                        "power": md.get("power"), "acc": md.get("acc"),
                        "pp": f.pp.get(m, 0), "maxpp": md.get("pp", 0),
                        "desc": md.get("desc", ""),
                        "blocked": SM.restricted(self.bt, f, m)})
        if not any(x["pp"] > 0 for x in out):
            out.append({"key": B.STRUGGLE, "kr": B.STRUGGLE_MOVE["kr"], "type": "NORMAL",
                        "typeKr": "노말", "cat": "physical", "power": 50, "acc": 0,
                        "pp": 1, "maxpp": 1, "desc": "", "blocked": None})
        return out

    def no_switch(self, who):
        """지금 스스로 교체할 수 없는 까닭 (화면 문구). 바꿀 수 있거나 고를 차례가 아니면 None. (게시판 #664)

        choose 가 교체를 거절하는 갈래와 같다 - 다음 포켓몬을 고를 때(phase=switch)는 붙잡혀 있어도 고른다.
        """
        p = self.side(who)
        if self.over or self.phase() != "choose" or not p.playing():
            return None
        return SM.switch_block(self.bt, p.mon)

    def view(self, who):
        """그 사람 시점의 판 상태. me 가 늘 자기 쪽이다."""
        me, foe = self.side(who), self.side(self.other(who))
        no_switch = self.no_switch(who)
        return {
            "turn": self.turn, "step": self.step, "maxTurns": self.max_turns,
            "over": self.over, "result": self.outcome(who), "reason": self.reason,
            "phase": self.phase(), "canAct": self.can_act(who),
            "canMega": bool(self.can_act(who) and self.phase() == "choose"
                            and self.bt.can_mega(self._seat(who))),
            "megaUsed": self._seat(who) in self.mega_done,
            # 테라스탈 · Z기술 단추 (2.5.0 · 시즌 4)
            "gimmick": B.gimmick_view(self.bt, self._seat(who),
                                      bool(self.can_act(who) and self.phase() == "choose")),
            "weather": self.field.weather, "terrain": self.field.terrain,
            "me": {"name": me.name, "slot": me.slot,
                   "team": [self.view_mon(f, True) for f in me.team],
                   "moves": self.moves_of(who),
                   # 붙잡혀 있으면(noSwitch) 빈 목록 - 옛 앱도 이것만 보고 교체 단추를 잠근다 (게시판 #664)
                   "switches": [] if no_switch else self.valid_switches(who),
                   "trapped": me.mon.alive() and SM.trapped(self.bt, me.mon),
                   "noSwitch": no_switch,
                   "chosen": me.choice is not None,
                   "needSwitch": me.need_switch,
                   "left": len(me.alive_slots())},
            "foe": {"name": foe.name, "slot": foe.slot,
                    # 가리는 판(mask)이면 아직 안 나온 것은 볼 표시뿐이다 - 무엇을 뽑았는지가 곧 정보다
                    "team": [self.view_mon(f, False) if not self.mask or i in foe.seen
                             else {"hidden": True, "fainted": not f.alive()} for i, f in enumerate(foe.team)],
                    # 보이는 것만으로 (상대의 아름다운허물 · 특성끼리의 판정은 빼고)
                    "trapped": foe.mon.alive() and SM.trap_kind(self.bt, foe.mon, hidden=False) is not None,
                    "chosen": foe.choice is not None,
                    "needSwitch": foe.need_switch,
                    "left": len(foe.alive_slots())},
        }

    def events_for(self, who, events):
        """a 쪽 기준으로 만든 일을 그 사람 시점으로.

        **상대가 내보낸 포켓몬의 지닌 도구 · 특성 · 번호는 뺀다** (2026-11-25). switch 사건에 포켓몬이 통째로
        (view_mon(…, True)) 실려 있어서, 화면에는 안 그려도 응답을 들여다보면 상대의 도구가 보였다. 내 것은 그대로 온다.
        특성은 드러난 뒤에 ability · mega 사건과 판 상태(view)로 온다. 저장해 둔 원본은 안 고친다.
        """
        out = []
        for e in (list(events) if who == "a" else flip_log(events)):
            if isinstance(e, dict) and e.get("t") == "switch" and e.get("who") == "foe" and isinstance(e.get("mon"), dict):
                e = dict(e, mon=public_mon(e["mon"]))
            out.append(e)
        return out

    # ---------------- 저장 ----------------
    @staticmethod
    def _dump_fighter(f):
        return {"mon": f.mon, "hp": f.hp, "pp": f.pp, "status": f.status,
                "stages": f.stages, "sleep": f.sleep_turns, "held": f.held_state(),
                "abil": A.state(f), "vol": f.volatile()}

    def _load_fighter(self, d):
        f = B.Fighter(self.dex, d["mon"], d["hp"], d["pp"], d["status"])
        f.stages = d.get("stages") or f.stages
        f.sleep_turns = d.get("sleep", 0)
        f.load_held(d.get("held"))
        f.ability_on = True
        # 메가를 다시 입히는 일(load_volatile)이 먼저다. 메가진화는 특성·타입을 그 폼의
        # 것으로 되돌리므로, 뒤에 하면 그 뒤에 바뀐 것(변환자재의 타입, 미라)이 지워진다.
        f.load_volatile(d.get("vol"))
        A.load(f, d.get("abil"))
        return f

    def _dump_side(self, p):
        return {"uid": p.uid, "name": p.name, "slot": p.slot, "order": list(p.order),
                "team": [self._dump_fighter(f) for f in p.team],
                "choice": list(p.choice) if p.choice else None,
                "needSwitch": p.need_switch, "pendingOut": p.pending_out,
                "forfeited": p.forfeited, "auto": p.auto, "idle": p.idle, "seen": sorted(p.seen), "megaReq": p.mega_req,
                "teraReq": p.tera_req, "zReq": p.z_req}

    def _load_side(self, d):
        p = Player(d["uid"], d["name"], [self._load_fighter(x) for x in d["team"]])
        p.slot = int(d["slot"])
        p.order = IL.fix_order(d.get("order"), len(p.team), [p.slot])     # 옛 판에는 없다 (2.6.3)
        p.choice = tuple(d["choice"]) if d.get("choice") else None
        p.need_switch = bool(d.get("needSwitch"))
        p.pending_out = d.get("pendingOut")
        p.forfeited = bool(d.get("forfeited"))
        p.auto = int(d.get("auto") or 0)
        p.idle = int(d.get("idle") or 0)
        p.seen = set(d.get("seen") or []) | {p.slot}
        p.mega_req = bool(d.get("megaReq"))
        p.tera_req = bool(d.get("teraReq"))
        p.z_req = bool(d.get("zReq"))
        return p

    def dump(self):
        st = self.rng.getstate()
        return {"v": 1, "turn": self.turn, "step": self.step, "over": self.over,
                "result": self.result, "reason": self.reason,
                "started": self.started, "maxTurns": self.max_turns,
                "a": self._dump_side(self.a), "b": self._dump_side(self.b),
                "field": self.field.dump(),
                "keystone": dict(self.keystone), "megaDone": sorted(self.mega_done),
                "gimmick": B.gimmick_dump(self),
                "timeoutMax": self.timeout_max, "mask": self.mask,
                "mid": self.mid,
                "rng": [st[0], list(st[1]), st[2]]}

    @classmethod
    def load(cls, dex, d):
        self = cls.__new__(cls)
        self.dex = dex
        self.rng = random.Random()
        r = d["rng"]
        self.rng.setstate((r[0], tuple(r[1]), r[2]))
        self.max_turns = int(d.get("maxTurns") or MAX_TURNS)
        self.a = self._load_side(d["a"])
        self.b = self._load_side(d["b"])
        self.field = FD.Field.load(d.get("field"))
        self.keystone = dict(d.get("keystone") or {"me": False, "foe": False})
        self.mega_done = set(d.get("megaDone") or [])
        B.gimmick_load(self, d.get("gimmick"))
        self._wire()
        self.turn = int(d["turn"])
        # 옛 판(1.6.1 이전)에는 step 이 없다 - turn 으로 시작해 두면 적어도
        # 뒤로 가지는 않는다.
        self.step = int(d.get("step", d["turn"]) or 0)
        self.bt.turn_no = self.turn
        self.over = bool(d["over"])
        self.result = d.get("result")
        self.reason = d.get("reason")
        self.started = bool(d.get("started"))
        self.mid = d.get("mid")           # 턴 도중에 멈춘 자리 (유턴으로 물러나는 중)
        self.timeout_max = int(d.get("timeoutMax") or 0)
        self.mask = bool(d.get("mask"))
        return self
