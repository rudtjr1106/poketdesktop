# -*- coding: utf-8 -*-
"""배틀 엔진 — 1:1 야생 전투.

본가 시리즈(5세대 이후) 계산을 따른다.

    데미지 = ((2*레벨/5 + 2) * 위력 * 공격 / 방어 / 50 + 2) * 보정
    보정   = 자속(1.5) * 타입상성 * 급소(1.5) * 난수(0.85~1.00) * 화상(물리 0.5)

능력 랭크, 상태이상, 연속기, 흡수/반동, 풀죽음까지 다룬다.
판정은 전부 서버에서 돌리고 클라이언트는 결과만 그린다.

용어
    events   한 턴에 일어난 일을 순서대로 담은 목록. 클라이언트가 이걸로
             메시지를 띄우고 애니메이션을 재생한다.
"""
import math
import random

from . import abilities as A
from . import field as FD
from . import held as H
from . import movecalc as MC
from . import pokelogic as P
from . import statusmoves as SM
from . import attackfx as AF      # 기술에 붙은 고유 효과 (statusmoves 다음에 불러온다)
from . import tera as TR          # 테라스탈 (2.5.0)
from . import zmoves as ZM        # Z기술 (시즌 4)

# ---------------------------------------------------------------- 상수
STAGE_KEYS = ("atk", "def", "spa", "spd", "spe", "acc", "eva")
STAGE_MIN, STAGE_MAX = -6, 6

CRIT_CHANCE = 24            # 1/24 (7세대 이후)
# 급소 단계별 확률의 분모 (7세대 이후): 0단계 1/24, 1단계 1/8, 2단계 1/2, 3단계
# 이상 반드시. 예전에는 24 를 단계마다 반으로 나눠서(1/12, 1/6, 1/3) 얼음숨결·
# 트릭플라워 같은 '반드시 급소' 기술(도감 crit 6)도 세 번에 한 번만 급소였다.
CRIT_BY_STAGE = (CRIT_CHANCE, 8, 2, 1)
CRIT_MULT = 1.5
STAB = 1.5

STATUS_KR = {
    "burn": "화상", "paralysis": "마비", "poison": "독", "bad-poison": "맹독",
    "sleep": "잠듦", "freeze": "얼음", "confusion": "혼란",
}
STAT_KR = {"atk": "공격", "def": "방어", "spa": "특수공격", "spd": "특수방어",
           "spe": "스피드", "acc": "명중률", "eva": "회피율"}

# 우리가 실제로 처리하는 상태이상. 나머지는 무시한다(효과 없음).
HANDLED_STATUS = ("burn", "paralysis", "poison", "sleep", "freeze")
# 그 타입이면 안 걸리는 상태이상 (독은 강철도 - _ail_type_immune)
TYPE_STATUS_IMMUNE = {"burn": "FIRE", "poison": "POISON", "paralysis": "ELECTRIC", "freeze": "ICE"}
# 변화기인데 타입 상성을 보는 것 (본가) - 땅 타입에게 전기자석파는 효과가 없다 (2026-11-07 사용자 결정, 게시판 #480.
# 예전에는 마비가 걸렸다). 겨냥표적을 지니면 맞는다 (type_eff).
TYPE_CHECKED_STATUS = ("THUNDERWAVE",)

# 연속기 횟수 분포 (2~5회 기술의 본가 확률)
MULTI_HIT = [2, 2, 2, 3, 3, 3, 4, 5]
# MULTI_HIT 의 평균. 연속기의 기대 타수다.
HITS_AVG = sum(MULTI_HIT) / float(len(MULTI_HIT))


class _EstRng(object):
    """점수를 매길 때 damage() 에 넘기는 가짜 rng.

    지금까지는 기술마다 random.Random(0) 을 새로 만들어 넘겼다. 값은
    맞지만 객체를 만드는 값이 damage() 본체보다 비싸다. 상태를 갖지
    않는 것으로 바꾼다 - **진짜 Random 을 재사용하면 안 된다.** 상태가
    전진해서 부를 때마다 값이 달라지고, 그러면 점수가 흔들린다.

    Random(0).random() 이 0.8444218515250481 이고 uniform(a,b) 는
    a + (b-a)*random() 이라, 아래 식이 예전과 완전히 같은 값을 준다.
    """

    @staticmethod
    def uniform(a, b):
        return a + (b - a) * 0.8444218515250481


EST_RNG = _EstRng()


class _MaxRng(object):
    """난수 보정을 가장 크게(1.0) 주는 가짜 rng. '아무리 세게 들어가도' 를 셀 때."""

    @staticmethod
    def uniform(a, b):
        return b


MAX_RNG = _MaxRng()

# 잡기 모드: 상대 체력이 이만큼 이하가 되면 멈추고 볼을 던질 틈을 준다
SPARE_LOW = 0.25
# 안전한 기술이 이것보다 덜 깎으면 한참 걸리니 그냥 멈춘다 (최대 체력 대비)
SPARE_MIN_HIT = 0.04
# 체력이 이보다 많이 남았으면 '급소만 아니면 안 쓰러지는' 기술도 쓴다
SPARE_RISK_ABOVE = 0.4
# 잡기 모드에서 먼저 거는 상태이상. 포획률이 잠듦 2배, 마비 1.5배.
# 화상·독은 턴마다 체력을 깎아 쓰러뜨릴 수 있어서 안 건다.
SPARE_STATUS = ("sleep", "paralysis")
# 쓰면 스스로 최대 체력의 절반을 깎는 변화기 (잡기 모드가 상대의 남을 체력을 셀 때 본다)
SELF_HALF = ("BELLYDRUM", "FILLETAWAY")

# 잡기 모드에서 상대가 구멍파기 · 공중날기 ... 로 숨은 턴: 기술을 쓰지 않고 올라오기를 지켜본다 (spare_plan 이
# 고르고 take_turn 이 받는다, 게시판 #436 · #478). 진짜 기술이 아니라 PP · 기술 칸에는 없다.
WAIT = "_WAIT"

# AI 의 데미지 어림(Battle.estimate · TrainerBattle._est)도 불가사의부적을 본다 (2026-11-29, 게시판 #1031 로켓단간첩).
# 진짜 공격(_attack)은 효과가 굉장하지 않으면 막는데, 어림은 그것을 몰라서 체력 1 인 껍질몬에게는 막힐 기술도 다 'KO' 였다.
# 그래서 노말 테라피스 껍질몬이 악 · 불 · 바위 기술 앞에서 테라스탈을 안 했다 (_tera_worth 가 테라스탈 전후 받는 데미지를
# 같게 보았다 - 운영 117판에서 껍질몬이 쓰러진 72번 중 첫 턴 선봉에서 그대로 맞은 것이 많았다). AI 가 사람의 수를 어림할
# 때(_human_replies)도 막힐 기술을 위로 올려, 방탄 짜랑고우거처럼 받아 낼 자리를 '안전하지 않다' 고 뺐다.
# 끄면(False) 예전 그대로 (벤치마크용).
EST_WONDERGUARD = True

# 쓸 기술이 하나도 없을 때 쓰는 몸부림.
# 이게 없으면 양쪽 다 PP 가 떨어졌을 때 아무도 못 때려서 배틀이 안 끝난다.
STRUGGLE = "STRUGGLE"
STRUGGLE_MOVE = {
    "kr": "발버둥", "en": "Struggle", "type": "NORMAL", "cat": "physical",     # 공식 이름 (1.13.3 까지 '몸부림')
    "power": 50, "acc": 0, "pp": 1, "pri": 0,
    "drain": -25,          # 준 데미지의 1/4 을 자기도 받는다
    "hits": [1, 1], "stat": [], "ail": None,
}

# 아무도 못 때리는 상황이 오래 가지 않게 하는 안전장치.
# 레벨 2~12 배틀은 보통 5턴이면 끝난다.
MAX_TURNS = 80


def stage_mult(stage, kind="normal"):
    """능력 랭크를 배율로."""
    s = max(STAGE_MIN, min(STAGE_MAX, stage))
    if kind == "acc":                       # 명중률/회피율은 분모가 3
        return (3.0 + s) / 3.0 if s >= 0 else 3.0 / (3.0 - s)
    return (2.0 + s) / 2.0 if s >= 0 else 2.0 / (2.0 - s)


# 폼이 되면 이 판 안에서만 바뀌는 기술 (1.13). 검왕·방패왕은 아이언헤드가 전용 기술이 된다.
FORM_MOVES = {"ZACIAN_CROWNED": {"IRONHEAD": "BEHEMOTHBLADE"},
              "ZAMAZENTA_CROWNED": {"IRONHEAD": "BEHEMOTHBASH"}}


def wonder_guarded(user, target, eff, md):
    """AI 어림용: 이 공격이 불가사의부적에 막히나 - 진짜 공격(Battle._attack)과 같은 조건 (몸부림은 못 막는다).
    EST_WONDERGUARD 가 꺼져 있으면 늘 False (예전 어림)."""
    return bool(EST_WONDERGUARD and MC.key(md) != STRUGGLE and (user.ability_on or target.ability_on)
                and A.wonder_guard_blocks(user, target, eff, md))


class Fighter(object):
    """배틀에 나와 있는 포켓몬 한 마리."""

    def __init__(self, dex, mon, hp=None, pp=None, status=None):
        self.mon = mon
        self.species = dex.get(mon["species"])
        self.level = mon["level"]
        self.base = dex.stats_of(mon)
        # 관장 자료의 능력치 배율 (종족값이 낮은 포켓몬을 조금 올린 것). 야생·PvP 의
        # 포켓몬에는 이 값이 없어서 아무 일도 안 한다.
        boost = mon.get("statBoost")
        if boost:
            self.base = dict((k, int(round(v * float(boost)))) for k, v in self.base.items())
        self.maxhp = self.base["hp"]
        self.hp = self.maxhp if hp is None else max(0, min(self.maxhp, hp))
        self.stages = dict((k, 0) for k in STAGE_KEYS)
        self.status = status
        self.sleep_turns = 0
        self.moves = list(mon.get("moves") or [])
        self.alias = {}
        self.pp = dict(pp) if pp else {}
        for m in self.moves:
            md = dex.move(m)
            self.pp.setdefault(m, (md or {}).get("pp", 5))
        self.flinched = False
        self.name = (mon.get("nickname")
                     or (self.species["kr"] if self.species else mon["species"]))
        self._dex = dex
        # 지닌 도구 (common/held.py). 없으면 None 이고, 그러면 훅은 전부
        # 아무것도 안 한다 - 도구 없는 판의 로그는 예전과 한 글자도 안 다르다.
        self.held = H.normalize(mon.get("held"))
        self.used = False            # 한 번 쓰는 도구를 이 판에서 썼는가
        self.locked = None           # 구애 도구가 잠근 기술
        self.last_move = None
        self.metro = 0               # 메트로놈 연속 횟수
        self.armed = False           # 랑사·미클열매를 먹어 둔 상태
        self.moved_second = False    # 이 턴에 나중에 움직였나 (포커스렌즈)
        # 특성 (common/abilities.py). **ability_on 이 True 인 판에서만** 돈다.
        # 야생·PvP 는 끈다 - 켜면 예전 판의 결과가 달라진다.
        self.ability = "".join(c for c in str(mon.get("ability") or "").upper() if c.isalnum()) or None
        # 폼 (1.13, 도감 forms): 도구를 써서 바꾼 폼(쉐이미 스카이 …)·지니면 바뀌는 폼(백금옥의
        # 기라티나, 가면을 쓴 오거폰 …). 종족값은 dex.stats_of 가 이미 폼으로 셌다. 여기서는 타입·특성·
        # 도트 번호(species)를 그 폼으로 입힌다. 이름은 원래 종 그대로다 (본가와 같다).
        form = dex.form_for(mon) if hasattr(dex, "form_for") else None
        if form:
            self.species = form
            ab = dex.form_ability(mon, form)
            self.ability = "".join(c for c in str(ab or "").upper() if c.isalnum()) or self.ability
            for old, new in (FORM_MOVES.get(form["internal"]) or {}).items():
                # 검왕 자시안의 거수참, 방패왕 자마젠타의 거수탄 - 이 판 안에서만 (메가와 같다)
                if old in self.moves and dex.move(new):
                    self.moves[self.moves.index(old)] = new
                    self.pp.setdefault(new, self.pp.get(old, (dex.move(new) or {}).get("pp", 5)))
                    self.alias[old] = new
        self.ability_on = False
        self.ab = {}                 # 이 판에서 특성이 기억할 것 (타오르는불꽃, 탈 ...)
        self.types_override = None   # 변환자재가 바꾼 타입
        # 기술이 남기는 것 (volatile() 로 저장한다)
        self.seeded = False          # 씨뿌리기에 걸렸다. 물러나면 풀린다
        self.seed_by = None          # 레이드: 씨를 심은 사람 자리 (그 사람이 회복한다)
        self.bide = None             # 참기: {"left": 남은 턴, "sum": 모은 데미지}
        self.stockpile = 0           # 비축하기 횟수 (0~3)
        self.item_gone = False       # 내던지기·자연의은혜로 도구를 썼다 (이 판에서만)
        # 스케치로 **이 판에서만** 배운 기술 (실시간 · 유저 배틀 · 상대 포켓몬 - statusmoves.h_sketch). 포켓몬 자료(mon)는
        # 안 고치므로, 저장했다 되살릴 때 이것으로 다시 입힌다 (volatile). 물러나도 안 풀린다.
        self.sketch = None
        # 이 턴에 상대에게 맞은 데미지 (카운터·미러코트·메탈버스트, 눈사태·리벤지).
        # 턴이 시작할 때 비운다 - 저장하지 않는다.
        self.hurt = None
        # 변화기가 건 것 (혼란·도발·대타출동·방어 ...). 이름 -> 값. statusmoves.py 가 다룬다.
        # JSON 으로 그대로 저장되는 값만 넣는다.
        self.cond = {}
        # 이 포켓몬이 서 있는 판과 진영. Battle 이 붙여 준다 (날씨·원더룸·순풍을 볼 때).
        self.field = None
        self.side_name = None
        # 메가진화한 폼 열쇠 (시즌 3). **교체해도 안 풀린다** (본가와 같다) -
        # 그래서 물러날 때 지워지는 cond 가 아니라 따로 둔다.
        self.mega = None
        # 테라스탈한 타입 (2.5.0). 안 했으면 None. 메가처럼 **교체해도 안 풀린다** -
        # 쓰러지거나 판이 끝날 때까지 간다. 그동안 types() 는 이 타입 하나만 준다.
        self.tera = None
        # 메가진화하면서 바뀐 기술 {원래 열쇠: 바뀐 열쇠} (attackfx.MEGA_MOVES). 메가진화하는 그 턴에는
        # 고른 기술이 아직 원래 열쇠로 넘어오므로, 쓰는 순간에 이것을 보고 바꿔 쓴다 (Battle._use).
        # (폼의 기술 바꾸기가 먼저 쓰므로 __init__ 앞쪽에서 이미 만들었다.)
        # 킬가르도의 블레이드폼 능력치 (처음 쓸 때 센다). 지금 폼은 cond["blade"] -
        # 물러나면 cond 가 비워져 실드폼으로 돌아간다 (본가와 같다).
        self._blade = None
        # 다른 폼의 능력치 (어군·달마모드·마이티폼 ...). 지금 폼은 cond["form"] (abilities.FORMS).
        self._forms = {}
        # 맞은편에 서 있는 포켓몬. Battle 이 붙여 준다 (화학변화가스가 본다).
        self.rival = None

    # ---- 지닌 도구: 금제·매직룸이면 없는 것처럼 ----
    @property
    def held(self):
        h = self._held
        if h and (self.cond.get("embargo") or (self.field is not None and self.field.room("magicroom"))):
            return None
        # 서투름: 지니고 있어도 못 쓴다 (도구 자체는 그대로 있다)
        if h and self.ability_on and self.ability == "KLUTZ" \
                and not (self.cond or {}).get("gastro"):
            return None
        return h

    @held.setter
    def held(self, value):
        self._held = value

    # ---- 이름: 일루전으로 둔갑한 동안은 겉모습의 이름 (2.6.3) ----
    # 배틀 글('가랏! 팬텀!' · '팬텀의 섀도볼!')은 전부 f.name 을 쓴다 - 본가처럼 둔갑한 이름으로 나온다.
    # 판 상태의 이름 칸(화면이 포켓몬을 맞춰 보는 값)은 real_name 을 쓴다 (common/illusion.py).
    @property
    def name(self):
        ill = (self.__dict__.get("cond") or {}).get("illusion")
        if isinstance(ill, dict) and ill.get("name"):
            return ill["name"]
        return self.real_name

    @name.setter
    def name(self, value):
        self.real_name = value

    # ---- 상태 ----
    def alive(self):
        return self.hp > 0

    def volatile(self):
        """기술이 남긴 상태. 턴마다 잤다 깨는 배틀(야생·관장)이 같이 저장한다."""
        out = {}
        if self.cond:
            out["cond"] = dict(self.cond)
        if self._held != H.normalize(self.mon.get("held")):
            out["heldNow"] = self._held           # 트릭·바꿔치기로 바뀐 도구
        if self.seeded:
            out["seeded"] = True
        if self.seed_by is not None:
            out["seedBy"] = self.seed_by
        if self.bide:
            out["bide"] = dict(self.bide)
        if self.stockpile:
            out["stockpile"] = self.stockpile
        if self.item_gone:
            out["itemGone"] = True
        if self.sketch:
            out["sketch"] = self.sketch
        if self.mega:
            out["mega"] = self.mega
        if self.tera:
            out["tera"] = self.tera
        return out or None

    def load_volatile(self, d):
        d = d or {}
        self.seeded = bool(d.get("seeded"))
        self.seed_by = d.get("seedBy")
        self.bide = dict(d["bide"]) if d.get("bide") else None
        self.stockpile = int(d.get("stockpile") or 0)
        self.item_gone = bool(d.get("itemGone"))
        if self.item_gone:
            self.held = None                 # 이 판에서는 도구 효과도 없다 (DB 의 도구는 그대로)
        if "heldNow" in d:
            self.held = d["heldNow"]
        # 스케치로 이 판에서만 배운 기술을 다시 입힌다. 기술 목록은 mon 에서 새로 읽은 것이라 [스케치, …] 로 돌아와 있고,
        # __init__ 이 스케치의 PP 도 다시 채워 두었다 (2026-11-25 - 전에는 되살릴 때마다 배운 기술이 사라졌다).
        self.sketch = d.get("sketch")
        if self.sketch and "SKETCH" in self.moves and self.sketch not in self.moves:
            self.moves[self.moves.index("SKETCH")] = self.sketch
            self.pp.pop("SKETCH", None)
            self.pp.setdefault(self.sketch, (self._dex.move(self.sketch) or {}).get("pp", 5) or 5)
        if d.get("mega") and not self.mega:
            form = self._dex.get(d["mega"])
            if form:
                self.mega_evolve(form)       # 변신보다 먼저 - 변신은 그 위에 입힌다
        if TR.valid(d.get("tera")):
            self.tera = d["tera"]
        self.cond = dict(d.get("cond") or {})
        if self.mega:
            self._drop_form()                # 고치기 전에 저장된 판 (메가지가르데에 퍼펙트폼 자국이 남았다)
        SM.reapply(self)                     # 변신·파워트릭처럼 능력치를 바꿔 둔 것

    def clear_volatile(self):
        """물러날 때 풀리는 것. 던진 도구는 돌아오지 않는다."""
        SM.restore(self)                     # 변신·특성 바꾸기·타입 바꾸기를 되돌린다
        self.seeded = False
        self.bide = None
        self.stockpile = 0
        self.hurt = None
        self.cond = {}

    def dex_move_name(self, key):
        return self._dex.move_name(key)

    # ---- 메가진화 (시즌 3) ----
    def mega_target(self):
        """지금 지닌 것으로 될 수 있는 메가 폼 (도감 megas 의 한 줄). 없으면 None.

        메가스톤을 지녀야 한다. 레쿠쟈만 스톤 대신 화룡점정을 알면 된다.
        냐오닉스는 암수 메가가 달라서 성별로 고른다.
        """
        if self.mega or not self._dex:
            return None
        # **지가르데는 퍼펙트폼일 때만 메가진화한다** (11/09, 게시판 #497 하늬바람). 50%폼 그대로 지가르데나이트로
        # 바로 메가진화해 처음부터 메가지가르데로 싸웠다. 퍼펙트폼은 파워컨스트럭트가 체력 절반 이하에서 만든다
        # (abilities 'complete') - 오라브레이크 지가르데는 퍼펙트폼이 못 되니 메가진화도 못 한다.
        if self.mon.get("species") == "ZYGARDE" and not self.ab.get("complete"):
            return None
        forms = (getattr(self._dex, "mega_of", None) or {}).get(self.mon.get("species")) or []
        if not forms:
            return None
        held = self._held
        # Z크리스탈을 지닌 레쿠쟈는 화룡점정을 알아도 메가진화하지 못한다 (본가와 같다) -
        # 스톤 없이 되는 유일한 메가라, 안 막으면 한 마리가 메가진화와 Z기술을 다 쓴다.
        no_move = ZM.is_crystal(held)
        # 스톤 메가는 유대 미션을 마친 개체만 (10/22 사용자). 서버가 사람 포켓몬에 bonded 를 붙인다 -
        # 없으면(관장·AI 팀) 보지 않는다. 레쿠쟈는 미션이 없어서 화룡점정이면 된다.
        stone = held if self.mon.get("bonded") is not False else None
        cand = [m for m in forms
                if (m.get("megaMove") and m["megaMove"] in self.moves and not no_move)
                or (stone and m.get("megaStone") == stone)]
        if not cand:
            return None
        g = self.mon.get("gender")
        for m in cand:
            if m.get("megaGender") and m["megaGender"] == g:
                return m
        for m in cand:
            if not m.get("megaGender"):
                return m
        return cand[0]

    def mega_evolve(self, form):
        """이 폼으로 바꾼다. 종족값·타입·특성이 바뀌고 **체력은 그대로**다."""
        mon = dict(self.mon)
        mon["species"] = form["internal"]
        base = self._dex.stats_of(mon)
        boost = self.mon.get("statBoost")
        if boost:
            base = dict((k, int(round(v * float(boost)))) for k, v in base.items())
        base["hp"] = self.base.get("hp", base.get("hp"))
        self.base = base
        self.species = form
        if form.get("abil"):
            self.ability = "".join(c for c in str(form["abil"][0]).upper() if c.isalnum())
        self.types_override = None
        self.mega = form["internal"]
        self._drop_form()
        if not self.mon.get("nickname"):
            self.name = form["kr"]
        for old, new in (AF.MEGA_MOVES.get(form["internal"]) or {}).items():
            # 메가진화해 있는 동안 바뀌는 기술 (코어퍼니셔 -> 니힐레이저). **이 판 안에서만이다** -
            # moves 는 판이 시작할 때 베껴 둔 것이라 포켓몬이 아는 기술은 그대로다.
            if old not in self.moves or not self._dex.move(new):
                continue
            self.moves[self.moves.index(old)] = new
            self.alias[old] = new
            # PP 는 이어받는다. 원래 열쇠의 칸은 지우지 않는다 - 이 턴에 고른 기술이 아직 그 열쇠라서
            # '그 기술의 PP 가 남았나' 를 보는 자리들이 그것을 본다. (저장했다 다시 읽을 때는 바뀐 열쇠의
            # 칸이 이미 있으므로 덮어쓰지 않는다.)
            if new not in self.pp:
                self.pp[new] = self.pp.get(old, (self._dex.move(new) or {}).get("pp", 5))
            for k, v in list(self.cond.items()):             # 앙코르·사슬묶기처럼 그 기술을 가리키던 것
                if v == old:
                    self.cond[k] = new
                elif isinstance(v, dict) and v.get("move") == old:
                    self.cond[k] = dict(v, move=new)

    def _drop_form(self):
        """폼(퍼펙트폼 ...)에서 메가진화하면 그 폼은 끝난다 - 자국(cond form·look)을 지운다.

        남겨 두면 기술을 쓸 때마다 update_form 이 (메가라 바랄 폼이 없으니) '원래 모습으로 변했다' 며
        50%폼 도트로 되돌리고, 판 상태 번호(cond look)도 메가가 아닌 퍼펙트폼 도트를 보냈다
        (11/10 메가지가르데 제보 - 퍼펙트폼일 때만 메가진화하게 바꾼 26bdb5d 뒤로 생겼다).
        변신(cond look 만 있고 form 은 없다)은 건드리지 않는다.
        """
        if self.cond.pop("form", None):
            self.cond.pop("look", None)

    def form_spec(self):
        """지금 취한 폼의 자료 (abilities.FORMS 의 한 줄). 원래 모습이면 None."""
        form = self.cond.get("form")
        if not form or self.mega:
            return None
        return A.FORMS.get((self.mon.get("species"), form))

    def form_stats(self):
        """지금 폼의 능력치. 종족값만 바꿔 다시 센다 (개체값·노력치·성격은 그대로). 없으면 None."""
        spec = self.form_spec()
        if not spec or not spec.get("base"):
            return None
        form = self.cond.get("form")
        if form not in self._forms:
            sp = dict(self._dex.get(self.mon["species"]) or {})
            b = dict(sp.get("base") or {})
            b.update(spec["base"])
            sp["base"] = b
            out = P.calc_all_stats(sp, P.effective_ivs(self.mon), self.mon.get("evs", {}),
                                   self.mon.get("level", 1), self.mon.get("nature", "HARDY"))
            boost = self.mon.get("statBoost")
            if boost:
                out = dict((k, int(round(v * float(boost)))) for k, v in out.items())
            self._forms[form] = out
        return self._forms[form]

    # ---- 테라스탈 (2.5.0) ----
    def tera_type(self):
        """이 포켓몬의 테라 타입 (아직 안 했어도) = 지금 지닌 테라피스의 타입. 안 지녔으면 None - 테라스탈 못 한다.
        테라피스는 뺏기지 않지만(held.stuck), 판 안에서 도구를 써 버렸으면(item_gone) 못 한다 - Z크리스탈과 같다."""
        if self.item_gone:
            return None
        return TR.shard_type(self._held)

    def orig_types(self):
        """테라스탈하기 전의 타입 (자속을 셀 때 본다 - 원래 타입의 자속은 남는다)."""
        return self._types()

    def types(self):
        if self.tera:
            # 테라스탈: 타입이 그것 하나다. 변환자재·물붓기·핼러윈·날개쉬기는 이 위에 못 얹는다.
            return [self.tera]
        return self._types()

    def _types(self):
        spec = None if self.types_override else self.form_spec()
        if self.types_override:
            out = list(self.types_override)
        elif spec and spec.get("types"):
            out = list(spec["types"])       # 달마모드(불꽃/에스퍼), 캐스퐁의 날씨 모습
        else:
            out = list((self.species or {}).get("types") or [])
        if self.cond.get("roost") and "FLYING" in out:
            out = [t for t in out if t != "FLYING"] or ["NORMAL"]   # 날개쉬기: 그 턴에는 비행이 아니다
        extra = self.cond.get("extraType")               # 핼러윈·숲의저주
        if extra and extra not in out:
            out.append(extra)
        return out

    # ---- 킬가르도의 배틀스위치 (1.9.1) ----
    def stance_ok(self):
        """배틀스위치가 도는가: 킬가르도이고, 특성이 켜진 판이고, 그 특성이 살아 있다."""
        return bool(self.ability_on and (self.species or {}).get("internal") == "AEGISLASH"
                    and A.has(self, "STANCECHANGE"))

    def blade_base(self):
        """블레이드폼의 능력치.

        킬가르도는 폼이 둘이고 종족값의 공격↔방어, 특수공격↔특수방어가 뒤바뀐다
        (실드 50/140/50/140, 블레이드 140/50/140/50). 계산된 값을 맞바꾸면 틀린다 -
        개체값·노력치·성격은 자리를 안 바꾸므로, 종족값만 바꿔 다시 센다.
        """
        if self._blade is None:
            sp = dict(self._dex.get(self.mon["species"]) or {})
            b = dict(sp.get("base") or {})
            b["atk"], b["def"] = b.get("def"), b.get("atk")
            b["spa"], b["spd"] = b.get("spd"), b.get("spa")
            sp["base"] = b
            out = P.calc_all_stats(sp, P.effective_ivs(self.mon), self.mon.get("evs", {}),
                                   self.mon.get("level", 1), self.mon.get("nature", "HARDY"))
            boost = self.mon.get("statBoost")
            if boost:
                out = dict((k, int(round(v * float(boost)))) for k, v in out.items())
            self._blade = out
        return self._blade

    def stat(self, key, crit=False, stages=True):
        fld = self.field
        raw = key
        if fld is not None and fld.room("wonderroom") and key in ("def", "spd"):
            raw = "spd" if key == "def" else "def"      # 원더룸: 방어와 특수방어가 뒤바뀐다
        src = self.base
        if self.cond.get("blade") and raw != "hp" and self.stance_ok():
            src = self.blade_base()                     # 킬가르도: 블레이드폼
        elif self.cond.get("form") and raw != "hp":
            src = self.form_stats() or src              # 어군·달마모드·마이티폼 ...
        v = src.get(raw, 1)
        s = self.stages.get(key, 0) if stages else 0
        if crit and s < 0:                  # 급소는 상대의 방어 상승/내 공격 하락을 무시
            s = 0
        v = int(v * stage_mult(s))
        if key == "spe" and self.status == "paralysis":
            if not (self.ability_on and A.ignores_para_speed(self)):
                v = int(v * 0.5)
        if self.held:
            v = int(v * H.stat_mult(self, key))
        if self.ability_on:
            v = int(v * A.stat_mult(self, key))
        if fld is not None and fld.weather:
            w = SM.weather(self)
            if w == "sand" and key == "spd" and "ROCK" in self.types():
                v = int(v * 1.5)                 # 모래바람: 바위 타입 특수방어
            elif w == "snow" and key == "def" and "ICE" in self.types():
                v = int(v * 1.5)                 # 설경: 얼음 타입 방어
        return max(1, v)

    def held_state(self):
        return H.state(self)

    def load_held(self, d):
        H.load(self, d)

    def snapshot(self):
        return {"hp": self.hp, "maxhp": self.maxhp, "status": self.status,
                "pp": dict(self.pp), "stages": dict(self.stages),
                "held": self.held, "heldState": self.held_state()}


# ---------------------------------------------------------------- 계산
def effectiveness(dex, move_type, defender_types):
    t = dex.types.get(move_type) or {}
    eff = t.get("eff") or {}
    mult = 1.0
    for d in defender_types:
        mult *= eff.get(d, 1.0)
    return mult


def accuracy_check(dex, move, user, target, rng):
    acc = SM.accuracy(move, user, target)   # 날씨로 바뀌는 명중률 (번개·폭풍·눈보라)
    if acc <= 0:                            # 0 = 반드시 맞는 기술
        return True
    abil = user.ability_on or target.ability_on
    if abil and A.always_hit(user, target):
        return True
    if SM.sure_hit(user, target):           # 록온·마음의눈·텔레키네시스
        return True
    mk = MC.key(move)
    if AF.always_hits(mk, user, target):    # 대검돌격을 쓰고 난 상대
        return True
    eva = target.stages["eva"]
    if mk in AF.IGNORE_STAGES:
        eva = min(0, eva)                   # 성스러운칼·DD래리어트: 회피 상승을 무시한다
    if abil and A.ignore_evasion(user):
        eva = min(0, eva) if A.has(user, "KEENEYE", "MINDSEYE", "ILLUMINATE") else 0
    if target.cond.get("identified"):
        eva = min(0, eva)                   # 냄새구별: 회피율 상승을 무시한다
    rate = acc * stage_mult(user.stages["acc"], "acc") \
        / stage_mult(eva, "acc")
    if user.field is not None and user.field.room("gravity"):
        rate *= 5.0 / 3.0                   # 중력
    if user.held or target.held:
        rate *= H.acc_mult(user, target)
    if abil:
        rate *= A.acc_mult(user, target, move)
    return rng.uniform(0, 100) < rate


def typed(move, user, target):
    """이 기술이 **지금 실제로 나갈 타입**을 적은 기술. damage() 가 정하는 순서 그대로다.

    잠재파워·심판의뭉치(개체값·도구) → 웨더볼·대지의파동(날씨·필드) → 잠재댄스·오라휠(쓰는 쪽).
    변환자재가 이걸 본다 - 도감에 적힌 타입을 보면 비 오는 날 웨더볼(물)을 쓰고 노말이 된다.
    특성이 바꾸는 타입(스카이스킨 ...)은 A.move_type 이 이 위에 얹는다.
    """
    if not move:
        return move
    t = MC.move_type(move, user)
    m = move if t == move.get("type") else dict(move, type=t)
    m = SM.resolve(m, user, target)
    t2 = AF.move_type(m, user)
    return dict(m, type=t2) if t2 and t2 != m.get("type") else m


def shown_type(move, user):
    """기술 단추에 적을 타입 (1.13.1, 게시판 #259 '화덕의가면 오거폰의 덩굴방망이가 풀 타입으로 보인다').

    지금 실제로 나갈 타입이다 (typed - 가면·플레이트·메모리·카세트·날씨·필드 ...). 단추가 도감 타입을 그대로
    적어서, 데미지는 가면 타입으로 세면서 화면에는 풀로 보였다. 특성이 바꾸는 것(스카이스킨 ...)은 넣지 않는다.
    """
    if not move:
        return None
    try:
        return typed(move, user, None).get("type")
    except Exception:                                       # noqa: BLE001
        return move.get("type")


def damage(dex, move, user, target, rng, crit=None):
    """(데미지, 급소여부, 상성배율) 을 돌려준다. 아래 _damage 를 감싼 것이다.

    킬가르도(배틀스위치)는 **때리는 순간 블레이드폼**이다. 실제로 쓸 때는
    _stance 가 먼저 바꿔 놓지만, 기술을 고를 때(AI·잡기 모드)는 아직 실드폼이라
    그대로 세면 공격 종족값 50 으로 세어 때리는 기술을 얕본다. 그래서 세는
    동안만 블레이드폼으로 본다.
    """
    peek = (not user.cond.get("blade") and MC.attacks(move)
            and getattr(user, "stance_ok", None) is not None and user.stance_ok())
    if not peek:
        return _damage(dex, move, user, target, rng, crit)
    user.cond["blade"] = True
    try:
        return _damage(dex, move, user, target, rng, crit)
    finally:
        user.cond.pop("blade", None)


def _damage(dex, move, user, target, rng, crit=None):
    """(데미지, 급소여부, 상성배율) 을 돌려준다.

    위력이 원작 공식으로 정해지는 기술(안다리걸기·바둥바둥 ...)은 movecalc 가
    위력을 정하고, 고정 데미지 기술(나이트헤드·분노의앞니·일격기·카운터 ...)은
    타입 무효만 보고 그 값을 그대로 준다 - 급소·자속·상성 배율이 없다.
    """
    dex_power = (move or {}).get("power") or 0      # 도감 위력 (resolve 가 그 판의 위력으로 바꾸기 전 - 테라 60 보정이 본다)
    move = SM.resolve(MC.resolve(move, user, target), user, target)   # 날씨구슬·자연의힘 ...
    abil = user.ability_on or target.ability_on
    fixed = MC.fixed(move, user, target, rng)
    if fixed is not None:
        mtype = A.move_type(user, move) if abil else move.get("type")
        eff = type_eff(dex, move, mtype, user, target, abil)
        if eff == 0:
            return 0, False, 0.0
        if move.get("_z") and (getattr(user, "cond", None) or {}).get("pierce"):
            fixed = max(1, int(fixed) // 4)      # 알로라의수호자도 방어를 뚫을 때는 1/4 이다
        return max(0, int(fixed)), False, eff
    mk = MC.key(move)
    power = move.get("power") or 0
    if move.get("_power") is not None and mk not in MC.VARIABLE:
        power = int(move["_power"])         # 한 번 쓸 때 정해진 위력 (트리플악셀·변덕레이저)
    power = AF.power(mk, power, move, user, target)
    if power <= 0:
        return 0, False, 1.0
    phys = AF.physical(move, user, target)  # 포톤가이저·셸암즈는 쓸 때 정해진다
    if phys != (move.get("cat") == "physical"):
        move = dict(move, cat="physical" if phys else "special")   # 리플렉터·빛의장막이 이걸 본다
    t2 = AF.move_type(move, user)           # 잠재댄스·오라휠
    if t2 and t2 != move.get("type"):
        move = dict(move, type=t2)
    mtype = A.move_type(user, move) if abil else move.get("type")
    if crit is None:
        chance = CRIT_CHANCE
        # 급소율이 높은 기술 + 초점렌즈 같은 도구. 도구가 없으면 예전 식과
        # 같은 값이다.
        stages = (move.get("crit") or 0) + (H.crit_stages(user) if user.held else 0)
        if abil:
            stages += A.crit_bonus(user)
        if user.cond.get("focus"):
            stages += 2                         # 기충전
        if stages:
            chance = CRIT_BY_STAGE[min(3, max(0, stages))]
        # 반드시 급소(분모 1)여도 난수는 똑같이 한 번 뽑는다. 안 뽑으면 그 뒤의
        # 난수(데미지 폭·부가효과)가 전부 한 칸씩 밀려 같은 판이 다르게 흘러간다.
        crit = rng.randrange(chance) == 0
        if user.cond.get("laserfocus"):
            crit = True                         # 예민해지기
        if abil:
            if A.crit_forced(user, target):
                crit = True
            if A.crit_blocked(user, target):
                crit = False

    # 어느 능력치로 세는가. 바디프레스는 내 방어, 속임수는 상대의 공격으로 때리고,
    # 사이코쇼크는 특수기인데 상대의 방어로 받는다.
    atk_of, atk_key = user, ("atk" if phys else "spa")
    def_key = "def" if phys else "spd"
    if mk in AF.ATK_BY_DEF:
        atk_key = "def"
    elif mk in AF.ATK_BY_FOE:
        atk_of = target
    if mk in AF.HITS_DEF:
        def_key = "def"
    # **급소는 맞는 쪽의 방어 '상승' 을 무시한다.** stat(crit=True) 는 음수 랭크를 0 으로
    # 돌리는데, 그건 때리는 쪽(내 공격 하락을 무시)에만 맞는 규칙이다. 맞는 쪽에 그대로
    # 쓰면 방어가 '내려간' 것을 없던 일로 해서 급소가 오히려 덜 아팠다.
    def_stages = not (mk in AF.IGNORE_STAGES
                      or (crit and target.stages.get(def_key, 0) > 0))
    if abil:
        a = atk_of.stat(atk_key, crit, stages=not A.unaware_attack(user, target))
        d = target.stat(def_key, stages=def_stages and not A.unaware_defense(user))
        power = int(power * A.type_power_mult(user, move))
        ra, rd = A.ruin_mult(user, target, atk_key, def_key)       # 재앙 시리즈
        a, d = max(1, int(a * ra)), max(1, int(d * rd))
    else:
        a = atk_of.stat(atk_key, crit)
        d = target.stat(def_key, stages=def_stages)
    tera = getattr(user, "tera", None)
    if tera:
        # 테라 타입 기술은 위력 60 부터 (본가처럼 위력이 상대·체력에 따라 정해지는 0·150 짜리는 빼고)
        power = TR.floor_power(power, move, mtype, tera,
                               variable=mk in MC.VARIABLE and dex_power in (0, 150))
    base = math.floor(math.floor(math.floor(2 * user.level / 5 + 2) * power * a / d)
                      / 50) + 2

    mult = 1.0
    if tera:
        # 테라스탈: 테라 타입 1.5배(원래 타입과 같으면 2배), 원래 타입의 자속도 남는다
        mult *= TR.stab(user.orig_types(), tera, mtype, A.stab(user) if abil else STAB)
    elif abil:
        if mtype in user.types():
            mult *= A.stab(user)
    else:
        if user.types() and mtype in user.types():
            mult *= STAB
    eff = type_eff(dex, move, mtype, user, target, abil)
    mult *= eff
    mult *= SM.field_mult(move, mtype, user, target, crit)     # 날씨·필드·리플렉터·흙놀이
    if crit:
        mult *= CRIT_MULT
        if abil:
            mult *= A.crit_mult(user)
    mult *= rng.uniform(0.85, 1.0)
    if user.status == "burn" and phys and not (abil and A.ignores_burn(user)) \
            and MC.key(move) != "FACADE":          # 객기는 화상이어도 반감되지 않는다
        mult *= 0.5
    if user.held:
        mult *= H.damage_mult(user, move, eff)
    if abil:
        mult *= A.attack_mult(user, target, move, mtype, eff)
        mult *= A.defense_mult(user, target, move, mtype, eff)
        mult *= A.aura_mult(user, target, mtype)                 # 페어리오라·다크오라·오라브레이크
    mult *= AF.damage_mult(mk, move, mtype, user, target, eff)   # 엑셀브레이크·대검돌격의 빈틈·충전

    dmg = int(base * mult)
    if eff > 0:
        dmg = max(1, dmg)
    return dmg, crit, eff


def type_eff(dex, move, mtype, user, target, abil):
    """상성 배율. 배짱·냄새구별(고스트), 중력·뿌리박기(비행에게 땅), 전자부유(땅 무효), 타르샷."""
    ttypes = target.types()
    mk = MC.key(move)
    if "GHOST" in ttypes and mtype in ("NORMAL", "FIGHTING") and \
            ((abil and A.ghost_bypass(user, mtype)) or target.cond.get("identified")):
        ttypes = [t for t in ttypes if t != "GHOST"]
    if mtype == "GROUND":
        # 사우전드애로: 떠 있는 상대도 맞힌다 (비행에게는 보통 효과).
        if "FLYING" in ttypes and (SM.forced_grounded(target) or mk == "THOUSANDARROWS"):
            ttypes = [t for t in ttypes if t != "FLYING"]
        elif mk != "THOUSANDARROWS" and not SM.forced_grounded(target) \
                and (target.cond.get("magnetrise") or target.cond.get("telekinesis") or H.floating(target)):
            return 0.0                           # 전자부유·텔레키네시스·풍선(1.13)
    if mk in AF.HITS_FAIRY and mtype == "DRAGON" and "FAIRY" in ttypes:
        ttypes = [t for t in ttypes if t != "FAIRY"]     # 니힐레이저: 페어리에게도 맞는다 (나머지 타입만 본다)
    eff = effectiveness(dex, mtype, ttypes)
    if mk == "FLYINGPRESS":
        eff = AF.flying_press(dex, eff, ttypes)
    if abil and eff and "FLYING" in ttypes and A.delta_stream(user, target):
        fly = ((dex.types.get(mtype) or {}).get("eff") or {}).get("FLYING", 1.0)
        if fly > 1:
            eff /= fly                           # 델타스트림: 비행 타입의 약점이 사라진다
    if mtype == "FIRE" and target.cond.get("tarshot") and eff:
        eff *= 2.0
    if MC.key(move) == "FREEZEDRY" and "WATER" in ttypes:
        eff *= 4.0                               # 프리즈드라이: 물에게 굉장 (얼음->물 0.5 를 2 로)
    if eff == 0 and getattr(target, "held", None) and H.ring_target(target):
        # 겨냥표적 (1.13): 타입 때문에 안 맞던 기술이 맞는다 - 무효인 타입만 빼고 다시 센다
        row = (dex.types.get(mtype) or {}).get("eff") or {}
        eff = effectiveness(dex, mtype, [t for t in ttypes if row.get(t, 1.0) != 0])
    return eff


def exp_gain(dex, foe, winner_level, participants=1, shared=False):
    """본가 5세대 공식. shared 면 학습장치 몫(절반)."""
    sp = dex.get(foe.mon["species"])
    base = (sp or {}).get("baseExp", 60) or 60
    lf = foe.level
    n = max(1, participants)
    raw = (base * lf / 5.0) / n * \
        ((2.0 * lf + 10) / (lf + winner_level + 10)) ** 2.5 + 1
    if shared:
        raw *= 0.5
    return max(1, int(raw))


# ---------------------------------------------------------------- Z기술·테라스탈을 들고 있는 쪽
# 관장·실시간·레이드·파티전은 판을 여러 번 새로 만든다 (라운드마다, 저장했다 불러올 때마다).
# '한 판에 한 번' 이 지켜지려면 그 바깥의 객체가 들고 있다가 **같은 객체를** Battle 에 물려야 한다 -
# 메가진화의 keystone·mega_done 과 같은 틀이다. 네 군데가 같은 줄을 되풀이하지 않게 여기 모았다.
def gimmick_init(holder):
    """새 판. holder 는 TrainerBattle·LiveBattle·레이드의 한 사람 ... (속성 넷을 단다)"""
    holder.zring = {"me": False, "foe": False}
    holder.z_done = set()
    holder.tera_orb = {"me": False, "foe": False}     # 테라스탈 (2.5.0)
    holder.tera_done = set()


def gimmick_share(holder, bt):
    bt.zring, bt.z_done = holder.zring, holder.z_done
    bt.tera_orb, bt.tera_done = holder.tera_orb, holder.tera_done


def gimmick_dump(holder):
    return {"zring": dict(holder.zring), "zDone": sorted(holder.z_done),
            "teraOrb": dict(holder.tera_orb), "teraDone": sorted(holder.tera_done)}


def gimmick_load(holder, d):
    """저장한 것을 되살린다. 시즌 4 전에 저장한 판(칸이 없다)은 전부 꺼진 것으로 읽는다."""
    d = d or {}
    holder.zring = dict(d.get("zring") or {"me": False, "foe": False})
    holder.z_done = set(d.get("zDone") or [])
    # 2.5.0 전에 저장한 판은 테라스탈 칸이 없다 - 꺼진 것으로 읽는다 (그 판은 끝까지 테라스탈 없이)
    holder.tera_orb = dict(d.get("teraOrb") or {"me": False, "foe": False})
    holder.tera_done = set(d.get("teraDone") or [])


def gimmick_view(bt, who, active=True):
    """화면에 줄 것: 테라스탈·Z기술 단추를 띄울지와 무엇이 되는지.

    active 가 False 면 (판이 끝났다, 교체를 골라야 한다 ...) 지금은 못 누른다.
    """
    f = bt.fighter(who)
    tera = bt.can_tera(who) if active else None
    return {
        "canTera": tera,
        "teraKr": bt.dex.type_name(tera) if tera else None,
        "teraUsed": who in bt.tera_done,
        "teraOn": bool(f is not None and f.tera),
        "zMoves": bt.z_preview(who) if active else [],
        "zUsed": who in bt.z_done,
    }


# ---------------------------------------------------------------- 배틀
class Battle(object):
    """야생 1:1 전투 한 판."""
    # 더블배틀(double_battle.DoubleDuel)만 채운다: 광역기가 첫 대상을 끝낸 뒤 나머지 대상을 때리는 곳.
    # 1:1 에서는 None 이라 아무 일도 없다.
    spread = None

    def __init__(self, dex, mine, foe, rng=None, ai="wild", field=None):
        self.dex = dex
        self.rng = rng or random.Random()
        # 날씨·필드·진영 (common/field.py). 관장·유저 배틀은 판 내내 같은 것을 준다.
        self.field = field if field is not None else FD.Field()
        # 어떤 배틀인가: wild (야생 1:1) / gym (관장) / pvp (유저 배틀). 교체가 되는지가 다르다.
        self.kind = "wild"
        self.me = mine
        self.foe = foe
        self.turn_no = 0
        self.over = False
        self.result = None                  # won / lost / fled / caught
        # 야생 포켓몬은 본가에서도 기술을 거의 무작위로 쓴다.
        # 머리를 쓰는 쪽은 트레이너/체육관 관장이다.
        self.ai = ai
        # 이 둘은 야생 배틀 기준값이다. 파티전(PartyBattle)은 한 판이
        # 여러 라운드로 나뉘므로 상한을 라운드마다 다시 주고, 상대가
        # 야생이 아니므로 이름 앞에 '야생' 을 붙이지 않는다.
        # 저장해 두는 로그라 여기서 틀리면 나중에 다시 봐도 계속 틀린다.
        self.max_turns = MAX_TURNS
        self.foe_prefix = "야생 "
        # 메가진화 (시즌 3). 키스톤은 부르는 쪽이 채운다(트레이너가 가진 것).
        # auto_mega 는 AI 가 알아서 메가진화하는 쪽 (관장·랭크 상대).
        self.keystone = {"me": False, "foe": False}
        self.auto_mega = {"me": False, "foe": False}
        self.mega_done = set()
        # Z기술 (시즌 4) · 테라스탈 (2.5.0). 키스톤과 같은 틀이다: Z링 · 테라오브는 부르는 쪽이 채우고,
        # auto_* 는 AI 가 알아서 쓰는 쪽, *_done 은 이 판에서 이미 쓴 쪽 (한 판에 한 번씩).
        self.zring = {"me": False, "foe": False}
        self.auto_z = {"me": False, "foe": False}
        self.z_done = set()
        self.z_want = {}                    # 이 턴에 Z기술로 쓰겠다고 한 기술 {who: 기술 열쇠}
        self._zcur = None                   # 지금 나가고 있는 Z기술 (열쇠, 기술) - move_of 가 본다
        self.tera_orb = {"me": False, "foe": False}
        self.auto_tera = {"me": False, "foe": False}
        self.tera_done = set()
        # 이 턴에 누가 무엇을 하려 하고(pending) 누가 이미 움직였나(acted).
        # 기습·질풍신뢰·힘껏펀치·부리캐논이 본다. 턴을 돌리는 쪽이 채운다 -
        # 안 채운 판(레이드)에서는 '모른다' 로 치고 실패시키지 않는다.
        self.pending = {}
        self.acted = set()

    # ---------------- 서 있는 둘 ----------------
    @property
    def me(self):
        return self._me

    @me.setter
    def me(self, f):
        self._me = f
        self._attach(f, "me")

    @property
    def foe(self):
        return self._foe

    @foe.setter
    def foe(self, f):
        self._foe = f
        self._attach(f, "foe")

    def _attach(self, f, who):
        if f is not None:
            f.field = self.field
            f.side_name = who
        me, foe = getattr(self, "_me", None), getattr(self, "_foe", None)
        if me is not None and foe is not None:
            me.rival, foe.rival = foe, me       # 화학변화가스·오라가 맞은편을 본다
        self._suppress_weather()

    def _suppress_weather(self):
        """날씨부정·에어록이 서 있으면 날씨 효과가 없다."""
        fl = self.field
        on = [getattr(self, "_me", None), getattr(self, "_foe", None)]
        fl.suppressed = any(f is not None and f.alive() and A.has(f, "CLOUDNINE", "AIRLOCK") for f in on)

    def fighter(self, who):
        return self.me if who == "me" else self.foe

    def weather(self):
        strong = A.strong_weather(self.me) if self.me is not None else None
        if strong:
            return strong                     # 시작의바다·끝의대지 (원시회귀, 1.13)
        return None if getattr(self.field, "suppressed", False) else self.field.weather

    def grounded(self, f):
        return SM.grounded(f)

    def speed(self, who):
        """순서를 정할 때 쓰는 스피드. 순풍은 두 배."""
        f = self.fighter(who)
        v = f.stat("spe")
        if self.field.side(who).get("tailwind"):
            v *= 2
        return v

    # ---------------- 도구 ----------------
    def move_of(self, key):
        if key == STRUGGLE:
            return STRUGGLE_MOVE
        z = self._zcur
        if z is not None and key == z[0]:
            return z[1]                     # 지금 나가고 있는 Z기술 (위력을 채운 것)
        return self.dex.move(key) or {}

    def move_name(self, key):
        if key == STRUGGLE:
            return STRUGGLE_MOVE["kr"]
        if key == WAIT:
            return "지켜보기"
        return self.dex.move_name(key)

    def usable(self, f):
        """쓸 수 있는 기술. 하나도 없으면 몸부림.

        도발·사슬묶기·트집·앙코르·봉인·회복봉인·중력으로 못 쓰는 기술은 뺀다.
        """
        out = [m for m in f.moves if f.pp.get(m, 0) > 0 and not SM.restricted(self, f, m)]
        return out or [STRUGGLE]

    def choose_ai(self):
        """상대(야생)가 쓸 기술."""
        return self.choose_for(self.foe, self.me, self.ai)

    def choose_mine(self, ai="trainer"):
        """내 포켓몬이 알아서 고르는 기술.

        자동 전투에서 쓴다. 내 쪽은 머리를 쓰는 편이 보기 좋으니 기본이
        'trainer' 다. 야생은 무작위(wild)로 둔다.
        """
        return self.choose_for(self.me, self.foe, ai)

    # 숨은 상대를 AI 가 알아보나 (12/27 게시판 #1359). 끄면(False) 예전 그대로 - 벤치마크에서 견주려고 둔다.
    SEE_HIDDEN = True

    def whiffs(self, user, target, move):
        """상대가 숨어 있는데(공중 · 땅속 · 물속 · 그림자) 이번 턴에 **내가 먼저 움직여서** 이 기술이 안 닿나.

        고르는 쪽(AI)만 본다. 숨은 상대는 이번 턴에 묶인 기술을 쓰며 나온다 - 내가 나중이면 그때는 드러나 있어 맞는다.
        그걸 몰라서 고스트다이브로 사라진 상대에게 먼저 나가는 야습을 되풀이했다 (게시판 #1359). 순서는 _order 와 같은
        식이다 (도구의 확률은 빼고, 스피드가 같으면 맞는 것으로 친다). 지금 앞에 나와 있는 둘 사이에서만 센다 -
        벤치의 포켓몬은 다음 턴에나 때리므로 해당이 없다."""
        if not self.SEE_HIDDEN or not move or not SM.hidden_spot(target):
            return False
        who = "me" if user is self.me else "foe" if user is self.foe else None
        if who is None or target is not (self.foe if who == "me" else self.me):
            return False
        if not SM.hidden_from(target, MC.key(move)) or not (MC.attacks(move) or A.aims_at_foe(move)):
            return False
        if (user.ability_on or target.ability_on) and A.always_hit(user, target):
            return False
        lock = SM.locked_move(target, self)
        out = self.move_of(lock) if lock else None
        mine = SM.priority(self, user, move) + (A.priority_bonus(user, move) if user.ability_on else 0)
        his = (SM.priority(self, target, out) + (A.priority_bonus(target, out) if target.ability_on else 0)) if out else 0
        if mine != his:
            return mine > his
        a, b = self.speed(who), self.speed("foe" if who == "me" else "me")
        return a < b if self.field.room("trickroom") else a > b

    def choose_for(self, user, target, ai):
        """기술 선택.

        trainer 는 '제일 아픈 기술'을 고른다. 변화기는 효과가 남아 있을 때만,
        그것도 공격보다 낮은 점수로 친다. 안 그러면 이미 잠든 상대에게
        최면술을 계속 걸면서 배틀이 끝나지 않는다.
        """
        pool = self.usable(user)
        if not pool:
            return STRUGGLE
        if user.held:
            pool = H.lock_pool(user, pool)      # 구애 도구는 처음 쓴 기술만
            # 아직 안 묶였으면 변화기는 안 고른다 - 칼춤에 묶여 칼춤만 썼다 (게시판 #284)
            pool = H.choice_pool(user, pool, lambda k: MC.attacks(self.move_of(k)))

        if ai == "wild":
            # 위력이 있는 기술 쪽으로 살짝만 기울인 무작위
            weights = []
            for m in pool:
                md = self.move_of(m)
                if MC.attacks(md):
                    weights.append(2.0)
                elif self._status_score(md, 1, user, target) > 0:
                    weights.append(1.0)
                else:
                    weights.append(0.2)     # 효과 없는 변화기는 거의 안 쓴다
            total = sum(weights)
            pick = self.rng.uniform(0, total)
            acc = 0.0
            for m, w in zip(pool, weights):
                acc += w
                if pick <= acc:
                    return m
            return pool[-1]

        seen = [m for m in pool if not self.whiffs(user, target, self.move_of(m))]
        pool = seen or pool                 # 숨은 상대에게 안 닿을 기술은 다른 것이 있을 때 뺀다

        scored = []
        best_dmg = 0
        for m in pool:
            md = self.move_of(m)
            mk = MC.key(md)
            acc = (md.get("acc") or 100) / 100.0
            if mk in MC.OHKO:
                acc = MC.ohko_accuracy(md, user, target) / 100.0
            if user.ability_on and A.would_block(user, target, md):
                # 상대 특성에 빨려 들어가는 기술 (저수에 물 기술, 부유에 땅 기술)
                scored.append([m, 0.01, md])
                continue
            if MC.attacks(md):
                d, _c, _e = damage(self.dex, md, user, target,
                                   EST_RNG, crit=False)
                # 연속기는 한 번 때리는 게 아니다. 씨앗기관총(위력 25)이
                # 위력 25 짜리로 평가되어 늘 뒷전으로 밀렸다.
                hits = md.get("hits") or [1, 1]
                lo, hi = (hits + [1, 1])[:2]
                if mk == "BEATUP" or mk in MC.FIXED:
                    lo = hi = 1                 # 한 대 몫이 아니라 통째로 센다
                if hi > 1:
                    d *= HITS_AVG if (lo, hi) == (2, 5) else (lo + hi) / 2.0
                score = d * acc
                # 반동기(drain 이 음수)는 그만큼 내 체력을 깎는다.
                # 체력이 얼마 안 남았는데 이판사판으로 쓰면 자멸한다.
                back = md.get("drain") or 0
                if back < 0:
                    hurt = d * (abs(back) / 100.0)
                    if hurt >= user.hp:     # 이 기술로 내가 먼저 쓰러진다
                        score *= 0.25
                    else:
                        score -= hurt * 0.5
                # **끝낼 수 있는지는 배수를 곱하기 전 값으로 본다.**
                # best_dmg 에 3배가 섞이면 아래 변화기 기준선이 부풀어서
                # 변화기를 실제보다 덜 쓰게 된다.
                # 쓰면 실패하는 기술(잠 안 든 상대에게 꿈먹기), 쓰면 내가 쓰러지는 기술
                # (대폭발), 다음 턴을 쉬는 기술(파괴광선)은 그만큼 낮게 친다.
                score *= AF.ai_mult(self, mk, md, user, target)
                best_dmg = max(best_dmg, score)
                if d >= target.hp and mk not in MC.OHKO:   # 이걸로 끝낼 수 있으면 최우선 (일격기는 명중률이 곧 값이다)
                    score *= 3
            else:
                score = -1                  # 변화기는 아래에서 다시 매긴다
            scored.append([m, score, md])

        for row in scored:
            m, score, md = row
            if score >= 0:
                continue
            row[1] = self._status_score(md, best_dmg, user, target)

        pool2 = [(m, s) for m, s, _md in scored if s > 0]
        if not pool2:
            pool2 = [(m, max(0.1, s)) for m, s, _md in scored]
        if self.rng.random() < 0.15:        # 완벽하지 않게
            return self.rng.choice([m for m, _s in pool2])
        return max(pool2, key=lambda x: x[1])[0]

    def spare_plan(self, user, target):
        """잡기 모드. 상대를 쓰러뜨리지 않고 잡기 좋게 만든다.

        (쓸 기술, 멈출 이유) 를 돌려준다. 둘 중 하나만 채워진다 - 멈출 때인데 상대가 숨어 있으면
        그 턴은 지켜본다 (WAIT, _spare_pass - 그때는 이유를 지운다, 게시판 #436 · #478).

            1. 상대가 상태이상이 아니면 잠재우기·마비 기술부터
            2. 체력이 SPARE_LOW 이하면 멈춘다            -> "low"
            3. **급소에 최대 난수로 맞아도** 안 쓰러지는 기술 중 가장 많이
               깎는 것. 없으면, 체력이 40% 넘게 남았을 때만 급소가 아니면
               안 쓰러지는 기술. 그것도 없거나 너무 약하면 멈춘다 -> "nosafe"

        몸부림만 남았으면 멈춘다. 몸부림은 상대를 쓰러뜨릴 수 있다.
        choose_for 와 따로 둔다 - 야생 무작위·PvP·관장 AI 는 그대로다.
        """
        pool = self.usable(user)
        if user.held:
            pool = H.lock_pool(user, pool)
        if pool == [STRUGGLE]:
            return self._hold(user, target, "nosafe")
        if not target.status:
            types = target.types() if target.ability_on else ((target.species or {}).get("types") or [])
            for ail in SPARE_STATUS:
                cands = []
                for m in pool:
                    md = self.move_of(m)
                    if MC.attacks(md) or md.get("ail") != ail:
                        continue
                    if ail == "paralysis" and "ELECTRIC" in types:
                        continue
                    if AF.powder_immune(md, user, target) or self.status_type_blocked(md, user, target):
                        continue                # 풀에게 저리가루 · 수면가루, 땅에게 전기자석파는 안 통한다 (#480)
                    if target.ability_on and (A.would_block(user, target, md)
                                              or A.status_blocked(target, ail, user)):
                        continue
                    cands.append(((md.get("acc") or 100), m))
                if cands:
                    return max(cands)[1], None
        if target.hp <= target.maxhp * SPARE_LOW:
            return self._hold(user, target, "low")
        best_m = self._spare_hit(pool, user, target, crit=True)
        if best_m is None and target.hp > target.maxhp * SPARE_RISK_ABOVE:
            # 급소까지 막으면 절반쯤에서 멈춰 버린다 (400판 중 185판). 체력이 넉넉하면
            # **급소가 아니면 안 쓰러지는** 기술까지 쓴다. 급소는 1/24 이다.
            best_m = self._spare_hit(pool, user, target, crit=False)
        if best_m is None:
            return self._hold(user, target, "nosafe")
        return best_m, None

    def _hold(self, user, target, reason):
        """멈춘다 - 상대가 숨어 있어 그 턴을 지켜볼 수 있으면 (WAIT, None)."""
        return (WAIT, None) if self._spare_pass(user, target) else (None, reason)

    def _spare_pass(self, user, target):
        """멈출 때인데 상대가 숨어 있다 (구멍파기 · 공중날기 · 다이빙 · 섀도다이브). 숨은 동안은 야생 도트 창이
        숨어 있어 볼도(오른쪽 클릭) 바로 싸우기도(왼쪽 클릭) 못 누른다. 멈추면 10초 뒤 끝까지 싸우기로 넘어가
        올라온 상대를 쓰러뜨렸다 (게시판 #436, 땅속의 대왕끼리동).

        그래서 그 턴은 **기술을 쓰지 않고 지켜본다** (WAIT). 상대는 올라와서 때리고, 다음 턴(드러난 뒤)에 멈춘다.
        처음 고침(11/04)은 '숨은 상대에게 안 닿는 기술' 로 넘겼는데, 기술은 턴 처음에 고르므로 **상대가 더 빠르면
        먼저 올라온 상대를 그 기술이 맞혀** 쓰러뜨렸다 (게시판 #478, 갑주무사 대 한카리아스). 지켜보면 순서와 상관없고,
        지진만 가졌거나 노가드라 넘길 기술이 없어 숨은 채 멈추던 판도 없어진다. 지켜볼 수 있으면 True.
        """
        if not SM.hidden_spot(target):
            return False                        # 안 숨었다 - 도트가 보이니 멈추면 된다
        if SM.locked_move(user):
            return False                        # 역린 · 2턴 기술에 묶였다 - 엔진이 그 기술로 바꿔 쓰니 지켜볼 수 없다
        # 턴 끝에 깎일 몫(화상 · 독 · 씨뿌리기)과 상대가 올라오며 스스로 깎일 몫으로 쓰러지면 넘기지 않는다
        eot = target.maxhp // 8 if target.status in ("burn", "poison") else 0
        if target.seeded:
            eot += target.maxhp // 8
        return target.hp - self._self_loss(target, user) - eot > 0

    def _self_loss(self, f, other):
        """f 가 이번 턴에 **먼저 움직여 스스로 깎을 수 있는** 체력의 최댓값.

        잡기 모드가 '이 기술로는 안 쓰러진다' 를 셀 때 뺀다. 야생 비버통이 먼저
        이판사판태클을 쓰고 반동으로 깎인 뒤에, 안 쓰러진다고 본 기술을 맞아
        쓰러졌다. 반동기(준 데미지의 몇 %), 몸부림, 배북·살깎기·고스트의 저주를 센다.
        """
        worst = 0
        for m in self.usable(f):
            md = self.move_of(m)
            mk = MC.key(md)
            drain, heal = md.get("drain") or 0, md.get("heal") or 0
            loss = 0
            if mk in SELF_HALF or (mk == "CURSE" and "GHOST" in f.types()):
                loss = f.maxhp // 2
            elif mk in AF.SELF_HALF or mk in AF.CRASH:
                loss = (f.maxhp + 1) // 2            # 깜짝헤드·철제광선, 빗나간 무릎차기
            elif mk == "CLANGOROUSSOUL":
                loss = f.maxhp // 3
            elif MC.attacks(md) and heal < 0:
                loss = int(f.maxhp * -heal / 100.0) + 1                 # 몸부림
            elif MC.attacks(md) and drain < 0:
                if f.ability_on and A.no_recoil(f):
                    continue
                d, _c, _e = damage(self.dex, md, f, other, MAX_RNG, crit=True)
                hi = ((md.get("hits") or [1, 1]) + [1, 1])[1]
                loss = max(1, int(min(other.hp, d * max(1, hi)) * -drain / 100.0))
            worst = max(worst, loss)
        return worst

    def _spare_hit(self, pool, user, target, crit):
        """쓰러뜨리지 않는 공격 기술 중 가장 많이 깎는 것. 없거나 너무 약하면 None."""
        best, best_m = 0.0, None
        left = target.hp - self._self_loss(target, user)    # 상대가 먼저 반동을 받고 난 체력
        for m in pool:
            md = self.move_of(m)
            if not MC.attacks(md):
                continue
            mk = MC.key(md)
            if mk in MC.COUNTERS or mk in MC.PER_USE or mk in ("BIDE", "FINALGAMBIT"):
                # 고를 때는 얼마나 들어갈지 모른다 (맞은 만큼·무작위·파티 수). 잡을 때는 안 쓴다.
                continue
            if mk in AF.SELF_KO or mk in AF.DELAYED or not AF.ai_mult(self, mk, md, user, target):
                continue                        # 대폭발로 잡을 수는 없다. 지금 쓰면 실패하는 기술도 뺀다
            if user.ability_on and A.would_block(user, target, md):
                continue
            if not crit and md.get("crit"):
                continue                        # 급소율이 높은 기술은 급소를 무시할 수 없다
            worst, _c, _e = damage(self.dex, md, user, target, MAX_RNG, crit=crit)
            lo, hi = ((md.get("hits") or [1, 1]) + [1, 1])[:2]
            worst *= max(1, hi)
            if mk in AF.LEAVE_ONE:
                worst = min(worst, max(0, left - 1))    # 칼등치기는 반드시 1 을 남긴다
            # 화상·독·씨뿌리기가 걸려 있거나 걸 수 있으면 턴 끝에 깎이는 몫까지 친다
            if target.status in ("burn", "poison") or md.get("ail") in ("burn", "poison"):
                worst += target.maxhp // 8
            if target.seeded:
                worst += target.maxhp // 8
            if worst >= left:
                continue
            d, _c, _e = damage(self.dex, md, user, target, EST_RNG, crit=False)
            d *= (lo + hi) / 2.0 if hi > 1 else 1
            d *= (md.get("acc") or 100) / 100.0
            if d > best:
                best, best_m = d, m
        if best_m is None or best < target.maxhp * SPARE_MIN_HIT:
            return None
        return best_m

    def _status_score(self, md, best_dmg, user=None, target=None):
        """변화기가 지금 쓸 만한지. 효과가 이미 걸려 있으면 0."""
        user = user or self.foe
        target = target or self.me
        useful = False
        mk = MC.key(md)
        if target is not user and A.aims_at_foe(md) and (
                AF.powder_immune(md, user, target) or self.status_type_blocked(md, user, target)
                or (target.ability_on and A.would_block(user, target, md))):
            return 0.0                      # 기술째 안 통한다: 풀에게 가루 기술, 땅에게 전기자석파, 특성이 막는다 (#480)
        who = "me" if user is self.me else "foe"
        v = AF.status_value(self, mk, md, user, target, max(1.0, best_dmg))
        if v is None:
            v = SM.value(self, mk, md, user, target, who, max(1.0, best_dmg))
        if v is not None:
            return v * ((md.get("acc") or 100) / 100.0)
        if mk == "SWALLOW" and (not user.stockpile or user.hp >= user.maxhp):
            return 0.0                      # 비축한 게 없거나 체력이 가득하면 실패한다
        if mk == "STOCKPILE" and user.stockpile >= 3:
            return 0.0
        if md.get("ail") == "leech-seed":
            types = target.types() if target.ability_on else ((target.species or {}).get("types") or [])
            if target.seeded or "GRASS" in types:
                return 0.0
            useful = True
        ail = md.get("ail")
        if ail in HANDLED_STATUS:
            if target.status:               # 이미 상태이상이면 소용없다
                return 0.0
            # 타입 · 특성 · 필드로 안 걸리면 이 몫은 없다 - 다른 효과(거미줄의 스피드 떨어뜨리기 ...)만 센다 (#480)
            if not self.ail_blocked(target, ail, user):
                useful = True
        # **누구한테 걸리는지는 도감이 정한다.** 예전에는 "올려주는
        # 기술이면 자기 자신" 으로 짐작했는데, 그러면 재주넘기(SWAGGER)
        # 처럼 **상대의** 공격을 올려 주는 기술을 "내 공격이 오른다" 로
        # 잘못 세어 스스로 지는 수를 뒀다. 실행부(_use)는 이미 statSelf 를
        # 본다 - 점수부만 어긋나 있었다.
        self_target = bool(md.get("statSelf"))
        for stat, change in (md.get("stat") or []):
            who = user if self_target else target
            # 상대를 깎는 것도, 나를 올리는 것도 이득이다.
            # 나를 깎거나 상대를 올리는 것은 손해라 세지 않는다.
            good = (change > 0) if self_target else (change < 0)
            if not good:
                continue
            cur = who.stages.get(stat, 0)
            if (change > 0 and cur < STAGE_MAX) or (change < 0 and cur > STAGE_MIN):
                useful = True
        # 치유파동·플라워힐은 상대를 회복시킨다 - 쓰면 손해라 세지 않는다.
        if md.get("heal") and user.hp < user.maxhp and mk not in SM.HEALS_TARGET:
            useful = True
        if not useful:
            return 0.0
        # 때릴 수 있으면 때리는 쪽이 우선. 변화기는 그 절반 정도 값어치.
        score = max(1.0, best_dmg * 0.45) * ((md.get("acc") or 100) / 100.0)

        # **판이 얼마나 남았는지**를 본다. 변화기는 뒤가 길어야 값을 한다.
        # 예전에는 이걸 안 봐서, 상대 체력이 한 대 남았는데 랭크를 올리다가
        # 역전당하거나, 내가 죽기 직전에 최면술을 걸었다.
        if target.maxhp:
            left = target.hp / float(target.maxhp)
            # 상대가 얼마 안 남았으면 때려서 끝내는 게 낫다
            score *= 0.25 + 0.75 * min(1.0, left * 1.4)
        if user.maxhp:
            mine = user.hp / float(user.maxhp)
            # 내가 위태로우면 랭크를 올릴 때가 아니다. 회복기는 반대로 급하다.
            if not md.get("heal"):
                score *= 0.3 + 0.7 * min(1.0, mine * 1.6)
        return score

    # ---------------- 메가진화 (시즌 3) ----------------
    def can_mega(self, who):
        """이 쪽이 지금 메가진화할 수 있으면 그 폼. 아니면 None.

        키스톤이 있어야 하고, **한 판에 한 번**(한 쪽에서 한 마리만)이다.
        """
        if not self.keystone.get(who) or who in self.mega_done:
            return None
        f = self.me if who == "me" else self.foe
        if f is None or f.mega or not f.alive() or f.tera:
            return None                     # 테라스탈한 포켓몬은 메가진화하지 못한다 (2.5.0)
        return f.mega_target()

    def mega_step(self, want, ev):
        """턴이 시작할 때 메가진화한다. want = {"me": bool, "foe": bool}.

        **기술보다 먼저, 빠른 쪽부터** 바뀐다. 바뀐 뒤의 스피드로 이 턴의
        순서를 정한다(7세대부터의 규칙) - 부르는 쪽이 이것을 _order 앞에 둔다.
        새 특성(가뭄·위협 ...)은 나올 때처럼 바로 발동한다.
        """
        sides = [w for w in ("me", "foe")
                 if (want.get(w) or self.auto_mega.get(w)) and self.can_mega(w)]
        sides.sort(key=lambda w: -self.speed(w))
        for w in sides:
            f = self.me if w == "me" else self.foe
            form = self.can_mega(w)
            if not form:
                continue
            before = f.name
            old_ability = f.ability
            f.mega_evolve(form)
            self.mega_done.add(w)
            via = ("화룡점정" if form.get("megaMove")
                   else H.name(form.get("megaStone")) or "메가스톤")
            mega_ev = {"t": "mega", "who": w, "name": before, "to": form["kr"],
                       "newName": f.name,          # 별명이면 별명 그대로
                       "species": form["internal"], "num": form["num"],
                       "types": list(form.get("types") or []),
                       "text": "%s 의 %s 와(과) 키스톤이 반응했다! %s 은(는) %s (으)로 "
                               "메가진화했다!" % (before, via, before, form["kr"])}
            ev.append(mega_ev)
            if f.ability_on and f.ability:
                # **메가진화하면 특성도 메가 폼의 것으로 바뀐다.** 엔진은 바꾸고
                # 있었는데 아무 데도 알리지 않아서, 화면에는 옛 특성(가디안이
                # 트레이스로 베낀 것)이 그대로 남아 있었다 (제보). 메가 폼의
                # 특성은 하나로 정해져 있어 상대에게도 그대로 보인다.
                f.ab["shown"] = True
                mega_ev["ability"] = f.ability
                mega_ev["abilityKr"] = self.dex.ability_name(f.ability)
                if f.ability != old_ability:
                    ev.append({"t": "msg", "who": w,
                               "text": "%s 의 특성이 %s (으)로 바뀌었다!"
                                       % (f.name, mega_ev["abilityKr"])})
            if f.ability_on:
                A.on_switch_in(self, f, w, ev)           # 위협 ...
                SM.on_enter_abilities(self, f, w, ev)    # 가뭄·잔비 같은 날씨·필드
                # 메가는 새로 나온 것이 아니다 - 가속(메가블레이범)은 그 턴 끝에도 붙는다.
                f.ab.pop("fresh", None)

    # ---------------- 원시회귀 (1.13) ----------------
    def primal(self, f, who, ev):
        """주홍구슬을 지닌 그란돈·쪽빛구슬을 지닌 가이오가가 나오면 원시회귀한다 (나올 때마다, 판 동안).

        메가진화의 틀(mega_evolve)을 그대로 쓴다 - 종족값·타입·특성이 바뀌고 체력은 그대로다. 메가가 아니라
        한 판 한 번(mega_done)에 안 든다. 그 판에서 이미 바뀌었으면(f.mega) 다시 안 한다.
        """
        if f.mega or not f.alive() or not f._held:
            return
        for form in (getattr(self.dex, "forms_of", None) or {}).get(f.mon.get("species")) or []:
            if form.get("formKind") == "primal" and f._held in (form.get("items") or ()):
                before = f.name
                f.mega_evolve(form)
                ev.append({"t": "mega", "who": who, "name": before, "to": form.get("formKr") or form["kr"],
                           "newName": f.name, "species": form["internal"], "num": form["num"],
                           "types": list(form.get("types") or []), "label": "원시회귀!",
                           "ability": f.ability, "abilityKr": self.dex.ability_name(f.ability),
                           "text": "%s 의 원시회귀! 원래의 모습을 되찾았다!" % before})
                f.ab["shown"] = True
                return

    # ---------------- 테라스탈 (2.5.0) ----------------
    def can_tera(self, who):
        """이 쪽이 지금 테라스탈할 수 있으면 그 타입. 아니면 None.

        테라오브가 있어야 하고 **한 판에 한 번**이다. 메가진화한 포켓몬은 못 한다.
        **테라피스를 지닌 포켓몬만** 한다 (안 지녔으면 tera_type() 이 None, 2.5.1 - 11/16 사용자).
        """
        if not self.tera_orb.get(who) or who in self.tera_done:
            return None
        f = self.me if who == "me" else self.foe
        if f is None or f.mega or f.tera or not f.alive():
            return None
        return f.tera_type()

    def _tera_worth(self, who):
        """AI: 지금 테라스탈하는 것이 이득인가. 난수를 안 쓴다 (같은 판은 같은 답).

        테라스탈한 셈 치고 내가 줄 수 있는 것과 받을 것을 다시 세어 본다.
          · 내 가장 센 기술이 1.25배 넘게 세지고, 받는 것이 1.5배를 안 넘는다  -> 한다
          · 상대의 가장 센 기술이 내 체력 절반 넘게 깎는데 0.6배 아래로 준다   -> 한다
        """
        t = self.can_tera(who)
        f, o = (self.me, self.foe) if who == "me" else (self.foe, self.me)
        if not t or o is None or not o.alive():
            return False
        give0, take0 = self.best_damage(f, o), self.best_damage(o, f)
        f.tera = t
        try:
            give1, take1 = self.best_damage(f, o), self.best_damage(o, f)
        finally:
            f.tera = None
        if give1 >= give0 * 1.25 and give1 > 0 and take1 <= max(1.0, take0) * 1.5:
            return True
        return take0 >= f.hp * 0.5 and take1 <= take0 * 0.6 and give1 >= give0 * 0.9

    def tera_step(self, want, ev):
        """턴이 시작할 때 테라스탈한다. want = {"me": bool, "foe": bool}.

        메가진화처럼 **기술보다 먼저, 빠른 쪽부터**다. 부르는 쪽이 mega_step 다음에 둔다 -
        같은 턴에 둘 다 하려는 포켓몬은 메가진화가 먼저 되어 테라스탈은 안 된다.
        """
        sides = [w for w in ("me", "foe") if self.can_tera(w)
                 and (want.get(w) or (self.auto_tera.get(w) and self._tera_worth(w)))]
        sides.sort(key=lambda w: -self.speed(w))
        for w in sides:
            f = self.me if w == "me" else self.foe
            t = self.can_tera(w)
            if not t:
                continue
            f.tera = t
            self.tera_done.add(w)
            ev.append({"t": "tera", "who": w, "name": f.name, "type": t,
                       "typeKr": self.dex.type_name(t),
                       "text": "%s 은(는) %s 타입으로 테라스탈했다!" % (f.name, self.dex.type_name(t))})

    # ---------------- Z기술 (시즌 4) ----------------
    def z_moves(self, who):
        """이 쪽이 지금 Z기술로 쓸 수 있는 기술 열쇠들. 없으면 빈 목록.

        Z링이 있어야 하고 **한 판에 한 번**이다. 역린·2턴 기술·참기로 묶여 있는 동안은 못 쓴다.
        """
        if not self.zring.get(who) or who in self.z_done:
            return []
        f = self.me if who == "me" else self.foe
        if f is None or not f.alive() or f.item_gone or not ZM.is_crystal(f._held):
            return []
        if f.bide or f.cond.get("encore") or SM.locked_move(f):
            return []
        keys = [m for m in self.usable(f) if m != STRUGGLE]
        return ZM.options(self.dex, f.mon, f._held, keys)

    def z_preview(self, who):
        """Z기술로 쓸 수 있는 기술마다 무엇이 되는지 (화면의 단추가 쓴다)."""
        f = self.me if who == "me" else self.foe
        out = []
        for k in self.z_moves(who):
            md = self.dex.move(k) or {}
            zc = ZM.convert(self.dex, f.mon, f._held, k, md, phys=md.get("cat") == "physical")
            if not zc:
                continue
            if zc["status"]:
                note = "모든 능력치 +2" if zc.get("own") else ZM.effect_text(zc.get("effect"))
                out.append({"key": k, "name": zc["name"], "status": True, "effect": note})
            else:
                zm = zc["move"]
                out.append({"key": k, "name": zc["name"], "status": False, "type": zm.get("type"),
                            "typeKr": self.dex.type_name(zm.get("type")), "cat": zm.get("cat"),
                            "power": None if zm.get("_fixed") is not None else zm.get("power")})
        return out

    def z_request(self, who, key, want=True):
        """이 턴에 이 기술을 Z기술로 쓰겠다. 되는 것만 받는다. 받았으면 True."""
        self.z_want.pop(who, None)
        if want and key and key in self.z_moves(who):
            self.z_want[who] = key
            return True
        return False

    def _auto_z(self, who, key):
        """AI: 고른 기술이 Z로 쓸 수 있는 **공격기**이고 상대에게 통하면 그 턴에 쓴다."""
        if not self.auto_z.get(who) or who in self.z_want or not key or key == STRUGGLE:
            return
        md = self.move_of(key)
        if not MC.attacks(md) or key not in self.z_moves(who):
            return
        f, o = (self.me, self.foe) if who == "me" else (self.foe, self.me)
        if self.estimate(f, o, key) > 0:
            self.z_want[who] = key

    def _z_effect(self, user, who, zc, ev):
        """변화기의 Z효과. 원래 효과보다 먼저 나온다."""
        own = zc.get("own")
        tag = zc.get("effect")
        if own:                                  # 나인이볼부스트: 모든 능력치 +2
            for st, n in own.get("stat") or []:
                self._change_stat(user, st, n, ev, who)
            return
        for st, n in ZM.boosts(tag):
            self._change_stat(user, st, n, ev, who)
        if tag == "clearnegativeboost":
            low = [k for k in STAGE_KEYS if user.stages.get(k, 0) < 0]
            for k in low:
                user.stages[k] = 0
            if low:
                ev.append({"t": "msg", "who": who,
                           "text": "%s 의 내려간 능력치가 원래대로 돌아왔다!" % user.name})
        elif tag == "heal" or (tag == "curse" and "GHOST" in user.types()):
            if user.hp < user.maxhp and not user.cond.get("healblock"):
                amount = user.maxhp - user.hp
                user.hp = user.maxhp
                ev.append({"t": "heal", "who": who, "amount": amount, "hp": user.hp,
                           "maxhp": user.maxhp, "text": "%s 은(는) Z파워로 체력을 회복했다!" % user.name})
        elif tag == "curse":
            self._change_stat(user, "atk", 1, ev, who)
        elif tag == "crit2":
            user.cond["focus"] = True
            ev.append({"t": "msg", "who": who, "text": "%s 은(는) Z파워로 급소를 노리기 쉬워졌다!" % user.name})

    # ---------------- 한 턴 ----------------
    def take_turn(self, my_move, mega=False, z=False, tera=False):
        """내 기술을 정해서 한 턴을 진행한다. 일어난 일 목록을 돌려준다.

        tera: 이 턴에 테라스탈한다 (2.5.0 - 테라오브가 있고 될 때만, 메가진화 다음).
        """
        if self.over:
            return [{"t": "over", "result": self.result}]
        self.turn_no += 1
        ev = []
        self.begin_turn()
        # 메가진화가 먼저다 - 바뀐 타입·특성·스피드를 보고 AI 가 고르고 순서를 정한다.
        self.mega_step({"me": bool(mega)}, ev)
        self.tera_step({"me": bool(tera)}, ev)
        foe_move = self.choose_ai()

        watch = my_move == WAIT
        if watch:
            # 잡기 모드: 이 턴은 숨은 상대가 올라오기를 지켜본다 (spare_plan, 게시판 #478). 순서 · 잠금 셈은 쓸 수 있는
            # 첫 기술로 그대로 하고, _do_use 가 움직일 수 있는지 본 뒤에 그 기술을 쓰지 않는다 (PP 도 안 든다).
            self.me.cond["watch"] = True
            my_move = self.usable(self.me)[0]
        if my_move != STRUGGLE and (my_move not in self.me.pp
                                    or self.me.pp.get(my_move, 0) <= 0):
            my_move = self.usable(self.me)[0]
        if self.me.held:
            # 사람이 고른 기술도 구애 잠금을 받는다 (야생 배틀은 사람이 고른다).
            my_move = H.force_move(self.me, my_move, ev, "me", self)
        # Z기술 (시즌 4): 내가 눌렀거나, AI 가 고른 기술이 Z로 쓸 수 있는 공격기면 이 턴에 쓴다.
        self.z_request("me", my_move, z)
        self._auto_z("me", my_move)
        self._auto_z("foe", foe_move)

        order = self._order(my_move, foe_move, ev)
        self.me.flinched = False
        self.foe.flinched = False
        self.me.moved_second = order[0] != "me"
        self.foe.moved_second = order[0] != "foe"

        acting = {"me": self.me, "foe": self.foe}
        for who in order:
            if self.over:
                break
            user, target = (self.me, self.foe) if who == "me" else (self.foe, self.me)
            key = my_move if who == "me" else foe_move
            if user is not acting[who]:
                continue                 # 이번 턴에 끌려 나온 포켓몬은 움직이지 않는다
            if not user.alive() or not target.alive():
                continue
            self._use(who, user, target, key, ev)
        if watch:
            self.me.cond.pop("watch", None)   # 잠들었거나 풀죽어 _do_use 까지 못 갔어도 이 턴으로 끝

        if not self.over:
            self._end_of_turn(ev)
        if not self.over and self.turn_no >= self.max_turns:
            # 서로 결정타가 없어 끝나지 않는 상황. 야생이 흥미를 잃고 떠난다.
            self.over = True
            self.result = "fled"
            ev.append({"t": "flee", "who": "foe",
                       "text": "%s%s 은(는) 흥미를 잃고 떠나버렸다."
                               % (self.foe_prefix, self.foe.name)})
        return ev

    def _order(self, my_move, foe_move, ev=None):
        self.pending = {"me": my_move, "foe": foe_move}
        mp = SM.priority(self, self.me, self.move_of(my_move)) if my_move else 0
        fp = SM.priority(self, self.foe, self.move_of(foe_move)) if foe_move else 0
        if self.me.ability_on and my_move:
            mp += A.priority_bonus(self.me, self.move_of(my_move))
        if self.foe.ability_on and foe_move:
            fp += A.priority_bonus(self.foe, self.move_of(foe_move))
        if mp != fp:
            return ["me", "foe"] if mp > fp else ["foe", "me"]
        # 같은 우선도 안에서 도구가 순서를 당기거나 미룬다 (선제공격손톱,
        # 느림보꼬리, 애슈열매). 도구가 없으면 난수를 안 건드린다.
        # 시간벌기·균사의힘은 같은 우선도 안에서 반드시 나중이다.
        lm = A.order_last(self.me, self.move_of(my_move)) if my_move else False
        lf = A.order_last(self.foe, self.move_of(foe_move)) if foe_move else False
        if lm != lf:
            return ["foe", "me"] if lm else ["me", "foe"]
        if self.me.held or self.foe.held:
            ev = ev if ev is not None else []
            bm = H.order_bias(self, self.me, "me", ev)
            bf = H.order_bias(self, self.foe, "foe", ev)
            if bm != bf:
                return ["me", "foe"] if bm > bf else ["foe", "me"]
        ms, fs = self.speed("me"), self.speed("foe")
        if ms != fs:
            faster_me = ms > fs
            if self.field.room("trickroom"):
                faster_me = not faster_me        # 트릭룸: 느린 쪽이 먼저
            return ["me", "foe"] if faster_me else ["foe", "me"]
        return ["me", "foe"] if self.rng.random() < 0.5 else ["foe", "me"]

    # ---------------- 기술 사용 ----------------
    def team_of(self, who):
        """집단폭행이 세는 같은 편. 관장·유저 배틀은 teams 를 채워 준다."""
        teams = getattr(self, "teams", None) or {}
        return teams.get(who) or [self.me if who == "me" else self.foe]

    def _fail(self, who, ev, text="하지만 실패했다!"):
        ev.append({"t": "msg", "who": who, "text": text})

    # ---------------- 변화기가 끼어드는 곳 ----------------
    def _intercepted(self, k, key, move, who, user, target, tw, ev):
        """가로채기·방어·패스트가드·트릭가드·매직코트·사이코필드·대타출동에 막혔으면 True."""
        fl = SM.flags(move)
        opp = target
        # 가로채기: 상대가 먼저 가로채기를 썼으면 자기에게 거는 기술을 빼앗긴다
        if "snatch" in fl and opp.cond.get("snatch") and opp.alive():
            opp.cond.pop("snatch", None)
            ev.append({"t": "msg", "who": tw, "text": "%s 이(가) %s 의 기술을 가로챘다!" % (opp.name, user.name)})
            self._use(tw, opp, user, key, ev, called=True, bounced=True)
            return True
        if not A.aims_at_foe(move) or target is user:
            return False
        side = self.field.side(tw)
        pri = SM.priority(self, user, move)
        # 방어 계열 (페인트는 뚫는다)
        guard = target.cond.get("protect")
        if guard and "protect" in fl and k not in ("FEINT", "HYPERSPACEFURY", "HYPERSPACEHOLE"):
            if guard in ("KINGSSHIELD", "OBSTRUCT", "SILKTRAP") and not MC.attacks(move):
                pass                                      # 킹실드·블로킹·스레드트랩은 변화기를 못 막는다
            elif move.get("_z") and MC.attacks(move):
                # Z기술: 방어를 뚫는다. 대신 데미지가 1/4 이다 (attackfx.damage_mult 의 pierce).
                user.cond["pierce"] = True
                ev.append({"t": "msg", "who": tw,
                           "text": "%s 은(는) 공격을 완전히 막아내지 못했다!" % target.name})
            elif MC.attacks(move) and A.is_contact(move, user) \
                    and A.has(user, "UNSEENFIST", "PIERCINGDRILL"):
                # 보이지않는주먹: 닿는 기술은 방어를 뚫는다. 관통드릴은 뚫되 데미지가 1/4 이다.
                if A.has(user, "PIERCINGDRILL"):
                    user.cond["pierce"] = True
                A.pop(self, user, who, ev)
                ev.append({"t": "msg", "who": who, "text": "%s 은(는) 방어를 뚫고 공격했다!" % user.name})
            else:
                ev.append({"t": "msg", "who": tw, "text": "%s 은(는) 공격으로부터 몸을 지켰다!" % target.name})
                if H.contact_hurts(move, user) and user.alive():      # 방호패드면 니들가드도 안 아프다 (1.13)
                    if guard == "SPIKYSHIELD" and not A.has(user, "MAGICGUARD"):
                        SM._chip(user, who, user.maxhp / 8.0, ev, "%s 은(는) 니들가드에 찔렸다!" % user.name)
                    elif guard == "KINGSSHIELD":
                        self._change_stat(user, "atk", -1, ev, who, source=target)
                    elif guard == "OBSTRUCT":
                        self._change_stat(user, "def", -2, ev, who, source=target)
                    elif guard == "SILKTRAP":
                        self._change_stat(user, "spe", -1, ev, who, source=target)
                    elif guard == "BANEFULBUNKER":
                        self._apply_status(user, "poison", ev, source=target)
                    elif guard == "BURNINGBULWARK":
                        self._apply_status(user, "burn", ev, source=target)
                self._check_faint(ev)
                return True
        if k == "FEINT" and guard:
            target.cond.pop("protect", None)
            ev.append({"t": "msg", "who": tw, "text": "%s 의 방어가 풀렸다!" % target.name})
        if side.get("quickguard") and pri > 0 and "protect" in fl:
            ev.append({"t": "msg", "who": tw, "text": "패스트가드가 %s 을(를) 지켰다!" % target.name})
            return True
        # 와이드가드: 여럿을 한꺼번에 노리는 기술을 막는다 (지진·파도타기·스톤샤워 ...).
        # 6세대부터는 그런 변화기(울음소리·째려보기·다크홀)도 막는다 (1.10.4).
        # **한 마리만 노리는 기술은 안 막는다** - 원작이 그렇다.
        if side.get("wideguard") and move.get("target") in (9, 11):
            ev.append({"t": "msg", "who": tw, "text": "와이드가드가 %s 을(를) 지켰다!" % target.name})
            return True
        if side.get("craftyshield") and not MC.attacks(move):
            ev.append({"t": "msg", "who": tw, "text": "트릭가드가 %s 을(를) 지켰다!" % target.name})
            return True
        # 사이코필드: 땅에 붙은 상대에게 선공기가 안 통한다
        if pri > 0 and SM.terrain(target) == "psychic" and SM.grounded(target):
            ev.append({"t": "msg", "who": tw, "text": "%s 은(는) 사이코필드에 보호받고 있다!" % target.name})
            return True
        # 매직코트·매직미러: 되돌릴 수 있는 변화기를 튕긴다
        if "reflectable" in fl and (target.cond.get("magiccoat")
                                    or (A.has(target, "MAGICBOUNCE") and not A.breaks(user))):
            ev.append({"t": "msg", "who": tw, "text": "%s 은(는) %s 을(를) 튕겨 냈다!"
                       % (target.name, self.move_name(key))})
            self._use(tw, target, user, key, ev, called=True, bounced=True)
            return True
        # 대타출동: 변화기는 대타에게 막힌다 (소리·authentic 은 뚫는다)
        if not MC.attacks(move) and SM.sub_blocks(user, target, move):
            ev.append({"t": "msg", "who": who, "text": "하지만 실패했다!"})
            return True
        return False

    def estimate(self, attacker, defender, key):
        """급소·난수 없이, 명중률까지 곱한 기대 데미지 (AI 가 쓴다)."""
        md = self.move_of(key)
        if not MC.attacks(md) or (attacker.ability_on and A.would_block(attacker, defender, md)):
            return 0.0
        d, _c, e = damage(self.dex, md, attacker, defender, EST_RNG, crit=False)
        if wonder_guarded(attacker, defender, e, md):
            return 0.0
        lo, hi = ((md.get("hits") or [1, 1]) + [1, 1])[:2]
        if hi > 1 and MC.key(md) != "BEATUP" and MC.key(md) not in MC.FIXED:
            d *= HITS_AVG if (lo, hi) == (2, 5) else (lo + hi) / 2.0
        d *= AF.ai_mult(self, MC.key(md), md, attacker, defender)
        return d * ((md.get("acc") or 100) / 100.0)

    def best_damage(self, attacker, defender):
        if attacker is None or defender is None or not attacker.alive():
            return 0.0
        return max([self.estimate(attacker, defender, m) for m in self.usable(attacker)] or [0.0])

    def request_switch(self, who, mode, ev, key, state=None):
        """교체 기술. drag = 끌어낸다, out = 스스로 물러난다, pass = 배턴터치, shed = 꼬리자르기.

        관장·유저 배틀은 switcher 를 붙여 실제로 바꾼다. 야생은 파티가 없어서
        울부짖기·순간이동이 판을 끝낸다 (원작과 같다). 해냈으면 True.
        """
        hook = getattr(self, "switcher", None)
        if hook is not None:
            return hook(who, mode, ev, key, state)
        if mode in ("drag", "out"):
            f = self.fighter(who)
            self.over = True
            self.result = "fled"
            if mode == "drag":
                text = "%s%s 은(는) 날려가 버렸다!" % (self.foe_prefix if who == "foe" else "", f.name)
            elif who == "me":
                text = "%s 은(는) 순간이동으로 도망쳤다!" % f.name
            else:
                text = "%s%s 은(는) 순간이동으로 사라졌다!" % (self.foe_prefix, f.name)
            ev.append({"t": "flee", "who": who, "text": text})
            return True
        return False

    def enter(self, who, ev):
        """새로 나온 포켓몬: 압정·스텔스록·치유소원. (날씨를 부르는 특성은 등장 특성과 같이 돈다)"""
        SM.enter(self, who, ev)
        self._suppress_weather()

    def _stance(self, who, user, move, k, ev):
        """킬가르도의 배틀스위치: 때리는 기술을 쓰면 블레이드폼, 킹실드를 쓰면 실드폼.

        **기술이 나가기 전에** 바뀐다 - 그 기술의 데미지부터 블레이드폼의
        공격으로 센다. 못 움직인 턴(잠듦·풀죽음)에는 여기까지 오지 않는다.
        """
        blade = bool(user.cond.get("blade"))
        if MC.attacks(move) and not blade:
            user.cond["blade"] = True
            A.pop(self, user, who, ev)
            e = {"t": "msg", "who": who, "form": "blade", "text": "%s 은(는) 블레이드폼이 되었다!" % user.name}
            look = A.form_look(self, user, "blade")
            if look:
                e["look"], e["label"] = look, "블레이드폼!"     # 도트도 바뀐다 (1.13)
            ev.append(e)
        elif k == "KINGSSHIELD" and blade:
            user.cond.pop("blade", None)
            A.pop(self, user, who, ev)
            e = {"t": "msg", "who": who, "form": "shield", "text": "%s 은(는) 실드폼이 되었다!" % user.name}
            look = A.form_look(self, user, None)
            if look:
                e["look"], e["label"] = look, "실드폼!"
            ev.append(e)

    def _use(self, who, user, target, key, ev, called=False, instructed=False, bounced=False):
        """기술 하나를 쓴다 (_use_one). 하양허브는 그 기술이 다 끝난 뒤에 한꺼번에 (held.on_stat_drop, 11/17) -
        다른 기술이 부른 기술(손가락흔들기 ...)은 안쪽 묶음이라 바깥 기술이 끝날 때 한 번 본다."""
        self._herb_batch = getattr(self, "_herb_batch", 0) + 1
        try:
            return self._use_one(who, user, target, key, ev, called, instructed, bounced)
        finally:
            self._herb_batch -= 1
            if not self._herb_batch:
                # 판이 끝났어도(상대를 쓰러뜨려 라운드가 끝남) 본다 - 살아남은 쪽은 능력 변화를 안고 다음 라운드로 간다
                H.flush_herbs(self, ev)

    def _use_one(self, who, user, target, key, ev, called=False, instructed=False, bounced=False):
        """기술 하나를 쓴다. 실제 일은 _do_use 가 하고, 여기서는 **쓰고 난 뒤**를 본다.

        파괴광선의 반동 턴, 빗나간 무릎차기, 대폭발로 쓰러지는 것, 연속자르기의
        연속 횟수 ... 는 기술이 어떻게 끝났든(맞음·빗나감·막힘·실패) 챙겨야 한다.
        _do_use 는 중간에 돌아가는 자리가 많아서, 끝난 뒤에 이벤트를 보고 정한다
        (attackfx.after_use).
        """
        key = user.alias.get(key, key)            # 메가진화하며 바뀐 기술 (코어퍼니셔 -> 니힐레이저)
        top = not called and not bounced          # 진짜 한 수 (다른 기술이 부른 것이 아니다)
        n0 = len(ev)
        prev = user.cond.get("lastMove")
        if top:
            user.cond.pop("glaive", None)         # 대검돌격의 빈틈은 다음 자기 차례까지
            self._rage_ticked = None
        self._prev_move = prev
        try:
            out = self._do_use(who, user, target, key, ev, called, instructed, bounced)
        finally:
            user.cond.pop("breaker", None)        # 섀도레이·메테오드라이브·포톤가이저를 쓰는 동안만
            user.cond.pop("pierce", None)         # 관통드릴·Z기술로 방어를 뚫은 한 번만
        if top and self.spread is not None:
            self.spread(who, user, key, ev, n0)   # 더블: 광역기의 나머지 대상 (쓰고 난 뒤 처리는 다 때린 뒤 한 번)
        if top:
            self.acted.add(who)
            rg = user.cond.get("rage")
            if rg and self._rage_ticked is not user:
                # 날뛰는 중인데 이번 수가 맞히는 데까지 못 갔다 (무효 · 빗나감 · 막힘 · 마비 · 풀죽음 · 잠듦 ...). 예전에는
                # _rage_tick 이 맞힌 길에서만 돌아 날뛰기가 끝나지 않았다 - 페어리 앞에서 역린을 몇 턴이고 헛쳤다 (게시판
                # eunkerrrr). 본가(5세대~, Showdown lockedmove)대로: 그 자리에서 끝나고, 마지막 턴에 끊겼으면 지쳐서 혼란,
                # 중간 턴이거나 잠들었으면 혼란 없음. 소란피기는 끊겨도 정해진 턴 동안 이어진다 (끊긴 턴도 한 턴으로 센다).
                if rg.get("move") == "UPROAR":
                    rg["turns"] -= 1
                    if rg["turns"] <= 0:
                        user.cond.pop("rage", None)
                else:
                    user.cond.pop("rage", None)
                    if rg.get("turns", 0) <= 1 and user.status != "sleep":
                        self._rage_tire(who, user, ev)
            used = getattr(self, "_now_key", None) if n0 < len(ev) else None
            mk = MC.key(self.move_of(used)) if used and used != STRUGGLE else None
            if not any(e.get("t") == "move" and e.get("who") == who for e in ev[n0:]):
                AF.not_moved(user)            # 잠듦·마비·풀죽음 ...: 구르기·연속자르기가 끊긴다
            if mk and any(e.get("t") == "move" and e.get("who") == who for e in ev[n0:]):
                tw = "foe" if who == "me" else "me"
                new = ev[n0:]
                AF.after_use(self, mk, self.move_of(used), who, user, target, tw, new, ev, prev)
                self._check_faint(ev)
                if (user.ability_on or target.ability_on) and not self.over:
                    A.after_move(self, mk, used, self.move_of(used), who, user, target, tw, new, ev)
                    self._check_faint(ev)
            if (user.ability_on or target.ability_on) and not self.over:
                A.settle_status(self, ev)     # 특성이 바뀌어 걸릴 수 없게 된 상태이상은 낫는다
            if self._zcur is not None:
                # Z기술로 썼어도 **그 기술을 쓴 것**이다 (비장의무기가 센다). 쓰고 난 뒤의 처리는
                # Z기술의 열쇠로 돌았으니, 원래 기술은 여기서 따로 적는다.
                used_moves = list(user.cond.get("usedMoves") or [])
                if key not in used_moves:
                    user.cond["usedMoves"] = used_moves + [key]
            self._zcur = None                 # Z기술은 이 한 수로 끝난다
            if user.held and mk and not self.over \
                    and any(e.get("t") == "move" and e.get("who") == who for e in ev[n0:]):
                H.after_move(self, user, who, self.move_of(used), ev)     # 목스프레이 (1.13)
            if (self.me.held or self.foe.held) and not self.over:
                H.settle(self, ev)            # 멘탈허브·시몬열매·빨간실·탈출 도구 (1.13)
        return out

    def _do_use(self, who, user, target, key, ev, called=False, instructed=False, bounced=False):
        """기술 하나를 쓴다.

        called     다른 기술이 불렀다 (손가락흔들기·잠꼬대·따라하기 ...). 못 움직이는지·PP 를 안 본다.
        instructed 지휘로 한 번 더 쓴다 (PP 는 쓴다).
        bounced    매직코트로 튕겨 나왔다. 기술 이름을 다시 띄우지 않는다.
        """
        if key is None:
            key = STRUGGLE
        if user.bide and key != STRUGGLE and not called:
            key = "BIDE"                     # 참는 동안은 다른 기술을 못 쓴다
        enc = user.cond.get("encore")
        if enc and not called and key != STRUGGLE and user.pp.get(enc.get("move"), 0) > 0:
            key = enc["move"]                # 앙코르
        if not called and key != STRUGGLE:
            # 역린류·2턴 기술은 끝날 때까지 그 기술만 나간다 (PP 가 떨어지면 풀린다)
            locked = SM.locked_move(user, self)
            if locked:
                key = locked
        move = self.move_of(key)
        self._now_key = key              # 감싼 쪽(_use)이 '실제로 쓴 기술' 을 여기서 읽는다

        if not called and not instructed:
            if not self._can_move(who, user, ev, key):
                return
            if user.cond.pop("watch", None):
                # 잡기 모드의 지켜보기 (Battle.WAIT, 게시판 #478) - 잠듦 · 마비 · 혼란은 위에서 평소대로 봤다
                ev.append({"t": "msg", "who": who, "text": "%s 은(는) 상대가 나타나기를 기다리고 있다!" % user.name})
                return
            why = SM.restricted(self, user, key)
            if why:
                ev.append({"t": "msg", "who": who, "text": why})
                return

        # ---- Z기술 (시즌 4). **움직일 수 있을 때만 Z파워를 쓴다** - 잠들었거나 풀죽어서 못 움직인
        # 턴에는 한 판 한 번이 안 닳는다 (본가와 같다). 공격기는 여기서 통째로 다른 기술이 되고
        # (위력·필중·추가 효과 없음), 변화기는 Z효과가 먼저 나온 뒤 원래 기술이 그대로 나간다.
        shown = None                          # 화면에 띄울 기술 이름 (Z기술이면 그 이름)
        if not called and not bounced and not instructed and key != STRUGGLE \
                and self.z_want.get(who) == key:
            self.z_want.pop(who, None)
            zc = ZM.convert(self.dex, user.mon, user._held, key, move,
                            phys=AF.physical(move, user, target), target_hp=target.hp)
            if zc:
                self.z_done.add(who)
                shown = zc["name"]
                ev.append({"t": "zpower", "who": who, "name": user.name, "move": shown,
                           "base": self.move_name(key), "item": user._held,
                           "text": "%s 은(는) Z파워를 몸에 둘렀다! 전력을 다한 Z기술이 풀려난다!"
                                   % user.name})
                if zc["status"]:
                    self._z_effect(user, who, zc, ev)
                    if zc.get("own"):         # 전용 변화 Z기술(나인이볼부스트)은 그것으로 끝이다
                        user.pp[key] = max(0, user.pp.get(key, 0) - 1)
                        user.cond["lastMove"] = key
                        ev.append({"t": "move", "who": who, "name": user.name, "move": shown,
                                   "moveType": zc["own"].get("type"), "cat": "status",
                                   "text": "%s 의 %s!" % (user.name, shown)})
                        return
                else:
                    move = zc["move"]
                    self._zcur = (zc["key"], move)
                    self._now_key = zc["key"]     # 쓰고 난 뒤의 처리(반동 턴 ...)는 원래 기술 것이 아니다

        abil = user.ability_on or target.ability_on
        tw = "foe" if who == "me" else "me"
        k = MC.key(move) if key != STRUGGLE else STRUGGLE
        if k == "TERABLAST" and user.tera:
            # 테라버스트: 테라스탈했으면 **여기서부터** 테라 타입이다. 데미지를 셀 때만 바꾸면
            # 축전·저수·피뢰침이 노말로 보고 못 받고, 기술 연출의 타입도 틀린다.
            move = dict(move, type=user.tera)
        if k in AF.IGNORE_ABILITY:
            user.cond["breaker"] = True       # 이 기술은 상대의 특성을 무시한다 (_use 가 끝에 지운다)
        if not bounced and user.stance_ok():
            self._stance(who, user, move, k, ev)
        charging = k == "BIDE" and bool(user.bide)
        # 두 턴에 걸쳐 쓰는 기술의 둘째 턴. PP 는 첫 턴에 이미 들었다.
        second_turn = bool(not called and k in SM.CHARGE2
                           and (user.cond.get("charge2") or {}).get("move") == k)
        if not called:
            if k not in SM.STREAK_MOVES:
                user.cond.pop("streak", None)     # 방어는 연달아 쓸수록 실패하기 쉽다
            if k != "DESTINYBOND":
                user.cond.pop("destinybond", None)
                user.cond.pop("dbondUsed", None)
            if k != "GRUDGE":
                user.cond.pop("grudge", None)
        # 구르기·아이스볼로 묶여 이어 쓰는 동안은 PP 가 안 든다 (처음 쓸 때만 든다)
        rolling = bool(not called and (user.cond.get("roll") or {}).get("move") == k)
        if key != STRUGGLE and not charging and not second_turn and not rolling \
                and (not called or instructed):
            cost = A.pp_cost(user, target) if abil else 1
            user.pp[key] = max(0, user.pp.get(key, 0) - cost)
            if user.held:
                H.restore_pp(user, key, move.get("pp"), who, ev)   # 과사열매
        # 속이기·만나자마자: 나온 턴이 아니면 실패한다
        if not called and SM.first_turn_only(user, k):
            ev.append({"t": "move", "who": who, "name": user.name,
                       "move": shown or self.move_name(key), "moveType": shown_type(move, user),
                       "cat": move.get("cat"),
                       "text": "%s 의 %s!" % (user.name, shown or self.move_name(key))})
            return self._fail(who, ev)
        # 두 턴에 걸쳐 쓰는 기술의 **첫 턴**
        if not called and not bounced:
            if k == "SKYDROP" and AF.sky_drop_fails(self, key, move, who, user, target, ev):
                return None
            hold = self._charge_turn(who, user, key, k, move, ev)
            if hold:
                if k == "SKYDROP":
                    AF.sky_drop_up(self, target, tw, ev)     # 상대를 데리고 올라갔다
                return None
            if k == "SKYDROP":
                target.cond.pop("skydrop", None)             # 둘째 턴: 놓아준다
        if not charging and not bounced:
            mev = {"t": "move", "who": who, "name": user.name,
                   "move": shown or self.move_name(key), "moveType": shown_type(move, user),
                   "cat": move.get("cat"),
                   "text": "%s 의 %s!" % (user.name, shown or self.move_name(key))}
            if shown:
                mev["z"] = True               # 화면이 Z기술 연출을 붙인다
            if called and user.cond.get("invuln"):
                mev["stay"] = True            # 숨은 채로 따라 썼다 (춤추기 ...) - 화면이 다시 나오게 하지 않는다 (2.0)
            ev.append(mev)
        if key != STRUGGLE and not bounced:
            user.cond["lastMove"] = key
            self.last_before = self.field.last_move      # 흉내쟁이는 자기 직전의 기술을 본다
            self.field.last_move = key
        # 송전·플라스마피스트가 바꾼 타입은 **특성이 보기 전에** 정한다. 뒤에 두면 전기가 된
        # 기술을 축전·피뢰침이 못 받고, 변환자재가 바뀌기 전의 타입(노말)이 된다.
        if user.cond.get("electrify") and MC.attacks(move):
            move = dict(move, type="ELECTRIC")    # 송전
        elif self.field.sides["me"].get("ion") and MC.attacks(move) and move.get("type") == "NORMAL":
            move = dict(move, type="ELECTRIC")    # 플라스마피스트를 쓴 턴: 노말 기술이 전기가 된다
        if abil and key != STRUGGLE and not charging and not bounced:
            # 다른 기술을 부르는 기술(흉내쟁이·잠꼬대 ...)은 건너뛴다 - 불려 나온 기술이 여기를
            # 다시 지나갈 때 그 타입으로 바뀐다. 여기서 바꾸면 노말이 되고 한 번뿐인 기회가 끝난다.
            if k not in SM.CALLS_MOVE:
                A.before_move(self, user, who, typed(move, user, target), ev)
            if A.blocks(self, user, who, target, tw, move, key, ev):
                return

        # ---- 강한 비에는 불꽃, 강한 햇살에는 물 공격이 사라진다 (원시회귀, 1.13) ----
        if abil and MC.attacks(move) and key != STRUGGLE:
            strong = A.strong_weather(user)
            gone = {"rain": "FIRE", "sun": "WATER"}.get(strong)
            if gone and (A.move_type(user, move) or move.get("type")) == gone:
                ev.append({"t": "msg", "who": who, "text": "강한 비 때문에 불꽃 공격이 사라졌다!" if gone == "FIRE"
                           else "강한 햇살 때문에 물 공격이 증발했다!"})
                return
        # ---- 조건이 안 맞으면 실패한다 (꿈먹기·기습·힘껏펀치·비장의무기 ...) ----
        if not bounced and AF.cant_use(self, k, move, who, user, target, tw, ev,
                                       prev_move=getattr(self, "_prev_move", None)):
            return
        # ---- 미래예지·파멸의소원: 지금은 예약만 하고 두 턴 뒤에 떨어진다 (방어로 못 막는다) ----
        if not bounced and AF.delay(self, k, move, who, user, target, tw, ev):
            return

        # ---- 가로채기·방어·매직코트·사이코필드·대타출동 ----
        if not bounced and self._intercepted(k, key, move, who, user, target, tw, ev):
            return
        # ---- 가루·포자 기술은 풀 타입에게 안 통한다 (6세대부터. 방진 특성은 abilities 가 본다) ----
        # 매직미러로 튕겨 돌아온 것도 마찬가지라 bounced 를 안 가린다.
        if AF.powder_immune(move, user, target):
            ev.append({"t": "immune", "who": who,
                       "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
            return
        # ---- 상성을 보는 변화기: 땅 타입에게 전기자석파 (본가, 2026-11-07 게시판 #480) ----
        if not bounced and self.status_type_blocked(move, user, target):
            ev.append({"t": "immune", "who": who,
                       "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
            return

        # ---- 원작 공식 기술: 쓰기 전에 정해지거나 실패하는 것 ----
        move = self._before_special(k, move, who, user, target, tw, ev)
        if move is None:
            return
        if MC.attacks(move) and not SM.before_attack(self, k, move, who, user, target, tw, ev):
            return

        # **공중·땅속·물속·그림자에 숨은 상대에게는 정해진 기술만 닿는다.**
        # 1.6.0 에서 공중날기·구멍파기·다이빙을 두 턴으로 만들면서 판정
        # (statusmoves.hidden_from)까지 넣어 놓고 **여기에 연결하지 않아서**,
        # 숨어 있어도 아무 기술이나 다 맞았다 (사용자 제보).
        # 노가드는 뚫는다. 록온·마음의눈은 본가에서도 못 뚫는다.
        if (not bounced and SM.hidden_spot(target) and SM.hidden_from(target, k)
                and (MC.attacks(move) or A.aims_at_foe(move))
                and not (abil and A.always_hit(user, target))):
            ev.append({"t": "miss", "who": who,
                       "text": "하지만 %s 에게 닿지 않았다!" % target.name})
            return

        if k in MC.OHKO:
            if (abil and A.always_hit(user, target)) or user.cond.get("lockon"):
                hit = True
            else:
                hit = self.rng.uniform(0, 100) < MC.ohko_accuracy(move, user, target)
        elif bounced or not A.aims_at_foe(move) and not MC.attacks(move):
            hit = True
        else:
            hit = accuracy_check(self.dex, move, user, target, self.rng)
        if not hit:
            ev.append({"t": "miss", "who": who, "text": "하지만 빗나갔다!"})
            if user.held and k not in MC.OHKO:
                H.on_miss(self, user, who, ev)          # 허탕보험 (1.13)
            return
        if k not in ("LOCKON", "MINDREADER"):
            user.cond.pop("lockon", None)             # 록온은 다음 기술 한 번에 쓰인다

        # ---- 변화기 (attackfx 가 새로 만든 것, 그다음 statusmoves) ----
        if not MC.attacks(move) and k in AF.HANDLERS:
            AF.HANDLERS[k](self, move, who, user, target, tw, ev)
            self._check_faint(ev)
            return
        if not MC.attacks(move) and SM.run(self, k, move, who, user, target, tw, ev):
            self._check_faint(ev)
            return

        if k == "PRESENT" and self.rng.random() < 0.2:
            # 프레젠트는 20% 로 상대를 회복시킨다
            if target.hp >= target.maxhp:
                return self._fail(who, ev, "%s 은(는) 체력이 가득해서 받을 수 없다!" % target.name)
            amount = max(1, target.maxhp // 4)
            target.hp = min(target.maxhp, target.hp + amount)
            ev.append({"t": "heal", "who": tw, "amount": amount, "hp": target.hp,
                       "maxhp": target.maxhp, "text": "%s 의 체력이 회복되었다!" % target.name})
            return
        if k == "PRESENT":
            roll = self.rng.random()
            move = dict(move, _power=40 if roll < 0.5 else (80 if roll < 0.875 else 120))

        total = 0
        sub_hit = False
        landed = False      # 한 대라도 맞았나. 탈·아이스페이스가 대신 맞으면 total 은 0 이어도 맞은 것이다 (문의 #594)
        fixed_move = k in MC.FIXED or move.get("_fixed") is not None
        if MC.attacks(move) and type_eff(self.dex, move, A.move_type(user, move) if abil
                                         else move.get("type"), user, target, abil) != 0:
            # 맞는 것이 정해진 뒤에 판을 바꾸는 것 (섀도스틸이 랭크를 빼앗는다, 변덕레이저)
            move = AF.before_attack(self, k, move, who, user, target, tw, ev)
        if MC.attacks(move):
            lo, hi = (move.get("hits") or [1, 1])[:2]
            times = 1
            members = []
            parental = False
            if k == "BEATUP":
                members = [m for m in self.team_of(who) if m.alive() and not m.status] or [user]
                times = len(members)
            elif hi > 1:
                forced = A.hit_count(user, lo, hi) if abil else None
                if k == "WATERSHURIKEN" and user.ab.get("ash"):
                    forced = 3                                          # 지우개굴닌자 (1.13)
                if not forced and user.held:
                    forced = H.dice_hits(user, lo, hi, self.rng)       # 속임수주사위 (1.13)
                if forced:
                    times = forced
                else:
                    times = self.rng.choice(MULTI_HIT) if (lo, hi) == (2, 5) \
                        else self.rng.randint(lo, hi)
            elif abil and A.has(user, "PARENTALBOND") and key != STRUGGLE \
                    and not move.get("_z") and AF.parental_ok(k, move, fixed_move):   # Z기술은 한 번만 친다
                times, parental = 2, True     # 부자유친: 한 번 치는 기술을 두 번 (둘째는 1/4)
            eff = 1.0
            for i in range(times):
                if not target.alive():
                    break
                hit_move = dict(move, _power=MC.beat_up_power(members[i])) if members \
                    else AF.hit_power(k, move, i)             # 트리플킥·트리플악셀
                if parental and i == 1:
                    hit_move = dict(hit_move, _pb=True)
                if i == 0 and user.held in H.GEM:
                    hit_move = H.before_damage(self, user, who, typed(hit_move, user, target), ev)   # 주얼 (1.13)
                dmg, crit, eff = damage(self.dex, hit_move, user, target, self.rng)
                if fixed_move and eff != 0 and dmg <= 0:
                    return self._fail(who, ev)       # 카운터로 돌려줄 것이 없다 ...
                if key == STRUGGLE and eff == 0:      # 몸부림은 무효가 없다
                    eff = 1.0
                    dmg = max(1, dmg or 1)
                if eff == 0:
                    ev.append({"t": "immune", "who": who,
                               "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
                    return
                if abil and key != STRUGGLE and A.wonder_guard_blocks(user, target, eff, move):
                    A.pop(self, target, tw, ev)
                    ev.append({"t": "immune", "who": who,
                               "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
                    return
                if SM.sub_blocks(user, target, hit_move):
                    # 대타출동이 대신 맞는다. 맞는 쪽 특성·도구·부가효과는 없다.
                    total += SM.hit_sub(self, user, who, target, tw, dmg, ev)
                    sub_hit = landed = True
                    continue
                if target.held:
                    # 반감 열매, 기합의띠. 맞는 쪽 도구가 데미지를 고친다.
                    # 고정 데미지에는 상성이 없어서 반감 열매가 안 먹힌다.
                    dmg = H.on_incoming(self, target, "foe" if who == "me" else "me",
                                        move, 1.0 if fixed_move else eff, dmg, ev)
                if abil:
                    dmg = A.survive(self, user, who, target, tw, move, dmg, ev)
                if target.cond.get("endure") and dmg >= target.hp and target.hp > 0:
                    dmg = target.hp - 1
                    ev.append({"t": "msg", "who": tw, "text": "%s 은(는) 공격을 버텼다!" % target.name})
                dmg = AF.cap_damage(k, dmg, target)           # 칼등치기: 1 은 남긴다
                hp_before = target.hp
                target.hp = max(0, target.hp - dmg)
                # **실제로 깎은 만큼만 센다.** 계산으로 나온 dmg 를 그대로 더하면
                # 체력 9 남은 상대를 474 짜리로 잡았을 때 474 를 준 것으로 쳐서,
                # 원념의칼(흡수 50%)이 237 을 회복해 버린다. 흡수기·반동기·
                # 조개껍질방울이 전부 이 값을 쓴다. 대타(hit_sub)는 이미 깎인
                # 만큼만 돌려준다.
                total += hp_before - target.hp
                landed = True
                self._note_hurt(target, move, hp_before - target.hp, who)
                ev.append({"t": "hit", "who": who, "target": "foe" if who == "me" else "me",
                           "damage": dmg, "crit": crit, "eff": 1.0 if fixed_move else eff,
                           "hp": target.hp, "maxhp": target.maxhp})
                if crit:
                    ev.append({"t": "msg", "text": "급소에 맞았다!"})
                if abil:
                    A.after_hit(self, user, who, target, tw, move, dmg, eff, crit, hp_before, ev)
                if target.held:
                    H.on_each_hit(self, user, who, target, tw, move, hp_before - target.hp, ev)  # 울퉁불퉁멧·풍선
                AF.on_hit_taken(self, target, tw, hp_before - target.hp, ev)   # 분노의주먹·분노
                AF.beak_blast(self, who, user, target, tw, move, ev)
                if hp_before > 0 and not target.alive():
                    if target.cond.get("destinybond") and user.alive():
                        user.hp = 0
                        ev.append({"t": "msg", "who": who,
                                   "text": "%s 은(는) %s 의 길동무가 되었다!" % (user.name, target.name)})
                    if target.cond.get("grudge") and key != STRUGGLE and user.pp.get(key):
                        user.pp[key] = 0
                        ev.append({"t": "msg", "who": who,
                                   "text": "%s 의 %s 은(는) 원념으로 PP 가 0 이 되었다!"
                                           % (user.name, self.move_name(key))})
                if not user.alive():
                    break
            if times > 1:
                ev.append({"t": "msg", "text": "%d번 맞았다!" % min(times, i + 1)})
            if k in MC.OHKO and total and not target.alive():
                ev.append({"t": "msg", "text": "일격필살!"})
            elif fixed_move:
                pass                                 # 고정 데미지에는 상성 문구가 없다
            elif eff > 1:
                ev.append({"t": "msg", "text": "효과가 굉장했다!"})
            elif 0 < eff < 1:
                ev.append({"t": "msg", "text": "효과가 별로인 듯하다..."})
            self._after_special(k, move, who, user, target, tw, total, ev)
            SM.after_attack(self, k, move, who, user, target, tw, total, sub_hit, ev, landed=landed)
            AF.after_attack(self, k, move, who, user, target, tw, total, sub_hit, ev)
            if user.held or target.held:
                # 생명의구슬 반동, 조개껍질방울, 자보·애터·의문열매, 그리고
                # 체력이 줄어 발동하는 열매들.
                H.after_hit(self, user, who, target, tw, move, eff, total, ev)
                H.check_hp(self, target, tw, ev)
                H.check_hp(self, user, who, ev)
            if abil:
                A.use_after_electric(user, A.move_type(user, move))
                if total and not target.alive():
                    A.after_ko(self, user, who, ev)

        # 흡수 / 반동
        drain = move.get("drain") or 0
        if drain > 0 and user.cond.get("healblock"):
            drain = 0                                  # 회복봉인: 흡수기로도 회복하지 못한다
        if drain and total:
            amount = max(1, int(total * abs(drain) / 100.0))
            if drain > 0 and user.held:
                amount = max(1, int(amount * H.drain_mult(user)))    # 큰뿌리
            if drain > 0 and abil and A.has(target, "LIQUIDOOZE"):
                # 해감액: 빨아들인 쪽이 오히려 깎인다 (씨뿌리기와 같다)
                A.pop(self, target, tw, ev)
                user.hp = max(0, user.hp - amount)
                ev.append({"t": "chip", "who": who, "damage": amount, "hp": user.hp,
                           "maxhp": user.maxhp,
                           "text": "%s 은(는) 해감액을 흡수했다!" % user.name})
            elif drain > 0:
                user.hp = min(user.maxhp, user.hp + amount)
                ev.append({"t": "heal", "who": who, "amount": amount, "hp": user.hp,
                           "maxhp": user.maxhp,
                           "text": "%s 은(는) 체력을 흡수했다!" % target.name})
            elif not (abil and key != STRUGGLE and A.no_recoil(user)):
                user.hp = max(0, user.hp - amount)
                ev.append({"t": "recoil", "who": who, "amount": amount, "hp": user.hp,
                           "maxhp": user.maxhp,
                           "text": "%s 은(는) 반동을 받았다!" % user.name})

        # 회복기 (달빛·아침햇살·광합성은 날씨로 회복량이 바뀐다)
        heal = SM.heal_percent(k, move, user)
        if k == "SWALLOW":
            if not user.stockpile or user.hp >= user.maxhp:
                return self._fail(who, ev)
            heal = {1: 25, 2: 50, 3: 100}[min(3, user.stockpile)]
            self._spend_stockpile(user, who, ev)
        if k == "STOCKPILE":
            if user.stockpile >= 3:
                return self._fail(who, ev)
            user.stockpile += 1
            ev.append({"t": "msg", "who": who, "text": "%s 은(는) %d개 비축했다!" % (user.name, user.stockpile)})
        if heal > 0 and k in SM.HEALS_TARGET:
            # 치유파동·플라워힐: **상대**가 회복한다 (원작 그대로).
            if (not target.alive() or target.hp >= target.maxhp
                    or target.cond.get("healblock")):
                return self._fail(who, ev)
            amount = max(1, int(target.maxhp * heal / 100.0))
            target.hp = min(target.maxhp, target.hp + amount)
            ev.append({"t": "heal", "who": tw, "amount": amount, "hp": target.hp,
                       "maxhp": target.maxhp,
                       "text": "%s 은(는) 체력을 회복했다!" % target.name})
        elif heal > 0 and user.hp < user.maxhp:
            amount = max(1, int(user.maxhp * heal / 100.0))
            user.hp = min(user.maxhp, user.hp + amount)
            ev.append({"t": "heal", "who": who, "amount": amount, "hp": user.hp,
                       "maxhp": user.maxhp,
                       "text": "%s 은(는) 체력을 회복했다!" % user.name})

        # 부가 효과에 걸리는 특성 (하늘의은총·우격다짐·인분)
        sec_mult, sec_off, sec_shield = 1.0, False, False
        if abil:
            sec_mult = A.secondary_mult(user)
            sec_off, sec_shield = A.secondary_off(user, target)
            # 우격다짐은 부가효과가 있는 기술에만 붙는다 - 인파이트 · 용성군의 자기 하락은 기술 자체의 효과라
            # 그대로 남는다 (11/19 - 전에는 그것까지 지웠다)
            sec_off = sec_off and A.has_secondary(move)
        cloak = target is not user and bool(target.held) and H.cloaked(target)    # 은밀망토 (1.13)
        sec_shield = sec_shield or cloak

        # 능력 변화
        stats = move.get("stat") or []
        if stats:
            chance = move.get("statChance") or 0
            if chance and (sec_off or (sec_shield and not move.get("statSelf"))):
                chance = -1                         # 부가효과가 사라졌다
            if chance == 0 or (chance > 0 and self.rng.uniform(0, 100) < chance * sec_mult):
                # 누구에게 거는지는 도감을 만들 때 이미 판정해 두었다
                # (build_pokedex._stat_self). 여기서 짐작하면 안 된다 -
                # 예전에는 '올려주는 기술이면 자기 자신' 으로 짐작했는데,
                # 그러면 메탈클로처럼 때리면서 자기 공격이 오르는 기술이
                # 전부 상대를 강화해 버렸다.
                dst = user if move.get("statSelf") else target
                if dst is target and (sub_hit or (target is not user and target.cond.get("sub")
                                                   and MC.attacks(move))):
                    stats = []                         # 대타가 맞았다
                for stat, change in stats:
                    self._change_stat(dst, stat, SM.stat_boost(k, change, user), ev,
                                      "me" if dst is self.me else "foe", source=user)

        # 씨뿌리기
        if move.get("ail") == "leech-seed" and target.alive():
            self._seed(target, who, tw, ev)
        if not MC.attacks(move):
            SM.after_status(self, k, move, who, user, target, tw, ev)
            AF.after_status(self, k, move, who, user, target, tw, ev)

        # 상태이상
        ail = move.get("ail")
        if sub_hit or k in AF.IF_ROSE:
            ail = None                      # 질투의불꽃은 그 턴에 능력이 오른 상대만 데운다 (attackfx)
        if ail == "poison" and k in AF.BAD_POISON:
            ail = "bad-poison"              # 맹독: 턴마다 데미지가 커진다
        if ail and ail not in HANDLED_STATUS and ail not in ("leech-seed", "protect", "bad-poison") \
                and target.alive():
            chance = move.get("ailChance") or 0
            # 조이기류의 묶기(trap)는 부가효과가 아니라 주 효과다 (쇼다운 partiallytrapped). 인분 · 은밀망토 · 우격다짐이
            # 지우지 않는다 - 전에는 지워서 지속 데미지도 교체 봉인도 문구 없이 빠졌다 (게시판 #664).
            if chance and (sec_off or sec_shield) and ail != "trap":
                chance = -1
            if chance == 0 or (chance > 0 and self.rng.uniform(0, 100) < chance * sec_mult):
                SM.apply_ail(self, ail, move, user, target, who, tw, ev)
        if (ail in HANDLED_STATUS or ail == "bad-poison") and target.alive():
            chance = move.get("ailChance") or 0
            if chance and (sec_off or sec_shield):
                chance = -1
            if chance == 0 or (chance > 0 and self.rng.uniform(0, 100) < chance * sec_mult):
                # 누가 걸었는지 늘 넘긴다 - 신비의부적은 특성이 꺼진 판(야생·예전 PvP)에서도 막는다
                n0, had = len(ev), target.status
                self._apply_status(target, ail, ev, source=user, by_move=True)
                if (not MC.attacks(move) and not move.get("stat") and len(ev) == n0 and target.status == had):
                    # 상태이상만 거는 변화기가 아무 일도 못 했는데 조용히 끝나면 '무효인데 썼다' 로만 보인다 (게시판 #480).
                    # 특성이 막았으면 _apply_status 가 이미 말했다 (len(ev) 가 늘었다)
                    if not had and self._ail_type_immune(target, "poison" if ail == "bad-poison" else ail, user):
                        ev.append({"t": "immune", "who": who,
                                   "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
                    else:
                        self._fail(who, ev)         # 이미 상태이상 · 신비의부적 · 미스트필드 ...

        # 풀죽음
        fl = move.get("flinch") or 0
        if cloak or (abil and (sec_off or sec_shield or A.flinch_immune(user, target))):
            fl = 0
        elif abil:
            fl *= sec_mult
            if A.stench(user, move):
                fl = 10
        if fl and target.alive() and not sub_hit and self.rng.uniform(0, 100) < fl:
            target.flinched = True
        if user.held:
            # 왕의징표석 · 예리한이빨의 10% 풀죽음도 부가효과다 (쇼다운이 기술에 secondary 로 붙인다): 인분 · 은밀망토가
            # 막고, 정신력이면 안 풀죽고, 대타가 맞으면 안 붙는다. 하늘의은총이면 두 배. 악취의 10% 와는 하나만 굴린다
            # (11/19 - 전에는 은밀망토만 봤다)
            if not sec_shield and not sub_hit \
                    and not (abil and (A.flinch_immune(user, target) or A.stench(user, move))):
                H.flinch(self, user, target, move, sec_mult)
            H.note_move(user, key)                      # 구애 잠금·메트로놈
            if user is not self.fighter(who):
                user.locked = None                      # 유턴 · 볼트체인지로 이미 물러났다 - 물러나면 구애 잠금은 풀린다

        if not called:
            self._rage_tick(who, user, k, ev)
        self._check_faint(ev)

    def _charge_turn(self, who, user, key, k, move, ev):
        """두 턴에 걸쳐 쓰는 기술의 첫 턴. 이번 턴을 여기서 끝내면 True.

        솔라빔은 햇빛이면, 일렉트로빔은 비가 오면, 파워허브를 지녔으면 한 턴에 나간다
        (본가와 같다). 한 턴에 나가더라도 **첫 턴에 오르는 능력은 그대로 오른다**
        (일렉트로빔·메테오빔의 특수공격, 로켓박치기의 방어).
        """
        spec = SM.CHARGE2.get(k)
        if not spec:
            return False
        if user.cond.get("charge2", {}).get("move") == k:
            user.cond.pop("charge2", None)        # 두 번째 턴 - 그냥 나간다
            user.cond.pop("invuln", None)
            return False
        text, hide, stat = spec
        if k in ("SOLARBEAM", "SOLARBLADE") and SM.weather(user) == "sun":
            return False                           # 쾌청 (메가솔라는 혼자만 쾌청이다)
        if k == "ELECTROSHOT" and SM.weather(user) == "rain":
            # 비가 오면 모으자마자 쏜다. 파워허브보다 먼저 본다 - 허브는 아낀다.
            ev.append({"t": "msg", "who": who, "text": text % user.name})
            self._change_stat(user, stat, 1, ev, who, source=user)
            return False
        if user.held == "POWERHERB":
            user.held = None
            user.used = True
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) 파워허브로 힘을 모았다!" % user.name})
            if stat:
                self._change_stat(user, stat, 1, ev, who, source=user)
            return False
        user.cond["charge2"] = {"move": k}
        if hide:
            user.cond["invuln"] = hide
        # charge (2.0): 화면이 이 턴에는 공격 연출 대신 숨는(hide)·모으는('power') 연출을 튼다.
        # 숨은 포켓몬은 그 쪽이 다음 기술을 쓸 때 다시 나타난다. 프리폴은 상대도 데리고 간다(carry).
        mev = {"t": "move", "who": who, "name": user.name,
               "move": self.move_name(key), "moveType": shown_type(move, user),
               "cat": move.get("cat"), "charge": hide or "power",
               "text": "%s 의 %s!" % (user.name, self.move_name(key))}
        if k == "SKYDROP":
            mev["carry"] = True
        ev.append(mev)
        ev.append({"t": "msg", "who": who, "text": text % user.name})
        if stat:
            self._change_stat(user, stat, 1, ev, who, source=user)
        return True

    def _rage_tick(self, who, user, k, ev):
        """역린류: 2~3턴 이어지고 끝나면 혼란에 빠진다 (소란피기는 혼란 없음)."""
        self._rage_ticked = user
        if k not in SM.LOCK_MOVES:
            if user.cond.get("rage"):
                user.cond.pop("rage", None)       # 다른 기술을 썼으면 풀린다
            return
        rg = user.cond.get("rage")
        if rg is None:
            # 처음 썼다. 앞으로 한두 번 더 이어진다 (합쳐서 2~3턴).
            user.cond["rage"] = {"move": k, "turns": self.rng.randint(1, 2)}
            return
        rg["turns"] -= 1
        if rg["turns"] > 0:
            return
        user.cond.pop("rage", None)
        if k == "UPROAR":
            return
        self._rage_tire(who, user, ev)

    def _rage_tire(self, who, user, ev):
        """날뛰기가 끝나 지쳐서 혼란에 빠진다 (마이페이스 · 이미 혼란이면 그대로)."""
        if not user.alive():
            return
        if not user.cond.get("confused") and not A.has(user, "OWNTEMPO"):
            user.cond["confused"] = self.rng.randint(2, 5)
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) 지쳐서 혼란에 빠졌다!" % user.name})

    # ---------------- 원작 공식 기술 ----------------
    def _before_special(self, k, move, who, user, target, tw, ev):
        """맞히기 전에 정해지는 것. 실패하면 None, 아니면 (고친) 기술."""
        if k == "BIDE":
            if not user.bide:
                user.bide = {"left": 2, "sum": 0}
                ev.append({"t": "msg", "who": who, "text": "%s 은(는) 참기 시작했다!" % user.name})
                return None
            user.bide["left"] -= 1
            if user.bide["left"] > 0:
                ev.append({"t": "msg", "who": who, "text": "%s 은(는) 참고 있다!" % user.name})
                return None
            got, user.bide = user.bide["sum"], None
            ev.append({"t": "move", "who": who, "name": user.name, "move": self.move_name("BIDE"),
                       "moveType": move.get("type"), "cat": move.get("cat"),
                       "text": "%s 의 참기가 풀렸다!" % user.name})
            if not got:
                self._fail(who, ev)
                return None
            return dict(move, _fixed=got * 2, acc=0)
        if k in MC.OHKO:
            types = target.types() if target.ability_on else ((target.species or {}).get("types") or [])
            if target.level > user.level or (k == "SHEERCOLD" and "ICE" in types):
                ev.append({"t": "immune", "who": who,
                           "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
                return None
            if target.ability_on and A.has(target, "STURDY") and not A.breaks(user):
                A.pop(self, target, tw, ev)
                ev.append({"t": "immune", "who": who,
                           "text": "%s 은(는) 옹골참으로 버텼다!" % target.name})
                return None
        if k == "ENDEAVOR" and target.hp <= user.hp:
            self._fail(who, ev)
            return None
        if k == "SPITUP":
            if not user.stockpile:
                self._fail(who, ev)
                return None
            n = min(3, user.stockpile)
            self._spend_stockpile(user, who, ev)
            return dict(move, _power=100 * n)
        if k == "MAGNITUDE":
            roll = self.rng.uniform(0, 100)
            size, pw = next((m, p) for cut, m, p in MC.MAGNITUDES if roll < cut)
            ev.append({"t": "msg", "who": who, "text": "매그니튜드 %d!" % size})
            return dict(move, _power=pw)
        if k == "FLING":
            if not MC.item_on(user) or not MC.FLING_POWER.get(user.held):
                self._fail(who, ev)
                return None
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) %s 을(를) 내던졌다!" % (user.name, H.name(user.held))})
            return dict(move, _power=MC.FLING_POWER[user.held], _item=user.held)
        if k == "NATURALGIFT":
            gift = MC.NATURAL_GIFT.get(user.held) if MC.item_on(user) else None
            if not gift:
                self._fail(who, ev)
                return None
            return dict(move, _power=gift[1] + MC.NATURAL_GIFT_BONUS, type=gift[0], _item=user.held)
        return move

    def _after_special(self, k, move, who, user, target, tw, total, ev):
        """때리고 난 뒤 (도구가 없어진다, 스스로 쓰러진다, 잠·마비가 풀린다)."""
        if move.get("_item"):
            user.item_gone = True
            user.held = None                 # 던지거나 먹은 도구는 이 판에서 효과도 없다
            fx = MC.FLING_EFFECT.get(move["_item"]) if k == "FLING" else None
            if fx and target.alive() and total:
                if fx == "flinch":
                    target.flinched = True
                else:
                    self._apply_status(target, fx, ev, source=user if user.ability_on else None,
                                       by_move=True)
        if k == "FINALGAMBIT" and total:
            user.hp = 0
        if k == "WAKEUPSLAP" and target.status == "sleep" and total and target.alive():
            target.status, target.sleep_turns = None, 0
            ev.append({"t": "cure", "who": tw, "text": "%s 은(는) 잠에서 깼다!" % target.name})
        if k == "SMELLINGSALTS" and target.status == "paralysis" and total and target.alive():
            target.status = None
            ev.append({"t": "cure", "who": tw, "text": "%s 의 마비가 풀렸다!" % target.name})

    def _spend_stockpile(self, user, who, ev):
        """토해내기·꿀꺽 뒤에 비축으로 오른 방어·특수방어를 되돌린다."""
        n, user.stockpile = user.stockpile, 0
        for stat in ("def", "spd"):
            before = user.stages.get(stat, 0)
            user.stages[stat] = max(STAGE_MIN, before - n)
        ev.append({"t": "msg", "who": who, "text": "%s 의 비축이 사라졌다!" % user.name})

    def _note_hurt(self, target, move, dmg, who):
        """이 턴에 맞은 데미지를 적어 둔다 (카운터·미러코트·메탈버스트·참기·눈사태)."""
        if dmg <= 0:
            return
        h = target.hurt or {"physical": 0, "special": 0, "by": who}
        cat = move.get("cat") if move.get("cat") in ("physical", "special") else "physical"
        h[cat] = h.get(cat, 0) + dmg
        h["by"] = who
        target.hurt = h
        if target.bide:
            target.bide["sum"] = target.bide.get("sum", 0) + dmg

    def _seed(self, target, who, tw, ev):
        types = target.types() if target.ability_on else ((target.species or {}).get("types") or [])
        if "GRASS" in types:
            ev.append({"t": "immune", "who": who,
                       "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
        elif target.seeded:
            self._fail(who, ev)
        else:
            target.seeded = True
            # 레이드에서는 **누가 심었는지**를 같이 적는다. 보스는 모두가
            # 같이 쓰는 한 마리라, 안 적으면 턴 끝을 맡은 사람이 회복한다.
            target.seed_by = getattr(self, "raid_index", None)
            ev.append({"t": "msg", "who": tw, "text": "%s 에게 씨앗을 심었다!" % target.name})

    def begin_turn(self):
        """턴 시작. 지난 턴에 맞은 데미지는 이번 턴의 카운터에 안 쓴다.

        그 턴에만 가는 것(방어·버티기·매직코트·가로채기·송전·패스트가드)도 여기서 푼다.
        """
        for f in (self.me, self.foe):
            f.hurt = None
            # 나온 뒤 몇 턴째인가. 물러나면 cond 가 통째로 비므로(clear_volatile)
            # 새로 나온 포켓몬은 다시 1 부터 센다 - 속이기가 이걸 본다.
            f.cond["outTurns"] = int(f.cond.get("outTurns") or 0) + 1
            # rose / fell: 이 턴에 능력이 올랐나·내렸나 (질투의불꽃·매혹의보이스·분풀이)
            for c in ("protect", "endure", "magiccoat", "snatch", "electrify", "rose", "fell",
                      "roost"):
                f.cond.pop(c, None)
        self.field.clear_turn_guards()
        self.z_want = {}                   # Z기술은 턴마다 다시 고른다 (z_request 는 이 뒤에 부른다)
        self.field.clock = int(getattr(self.field, "clock", 0)) + 1    # 원수갚기가 '앞 턴' 을 센다
        self.turn_open = True              # 이번 턴을 열었다 (고르는 쪽이 본다 - SM.first_turn_spent)
        AF.sky_drop_tick(self)             # 프리폴: 붙잡은 쪽이 없어졌으면 풀려난다
        self.pending = {}
        self.acted = set()
        self._suppress_weather()

    def _can_move(self, who, user, ev, key=None):
        """상태이상 때문에 못 움직이는지. 잠꼬대·코골기는 잠든 채로 쓴다."""
        # 게으름: 한 턴 쓰면 다음 턴은 쉰다. 물러났다 나오면 다시 센다
        # (abilities.on_switch_in 이 loaf 를 지운다).
        if A.has(user, "TRUANT"):
            if user.ab.get("loaf"):
                user.ab["loaf"] = False
                A.pop(self, user, who, ev)
                ev.append({"t": "msg", "who": who,
                           "text": "%s 은(는) 게으름을 피우고 있다!" % user.name})
                return False
            user.ab["loaf"] = True
        if user.cond.pop("recharge", None):
            # 파괴광선·기가임팩트·하드플랜트 ... 를 쓴 다음 턴
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) 반동으로 움직일 수 없다!" % user.name})
            return False
        if user.cond.get("skydrop"):
            # 프리폴에 붙잡혀 하늘에 있다 (떨어뜨릴 때까지 아무것도 못 한다)
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) 하늘에 붙잡혀 움직일 수 없다!" % user.name})
            return False
        if user.flinched:
            # who 를 같이 실어야 화면이 **누구 머리 위에** 띄울지 안다.
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) 풀이 죽어 움직이지 못했다!" % user.name})
            if user.ability_on:
                A.on_flinch(self, user, who, ev)
            return False
        if user.status == "sleep":
            if user.sleep_turns > 0:
                user.sleep_turns -= A.sleep_ticks(user) if user.ability_on else 1
                if user.sleep_turns < 0:
                    user.sleep_turns = 0
                ev.append({"t": "status", "who": who, "status": "sleep",
                           "text": "%s 은(는) 쿨쿨 잠들어 있다." % user.name})
                if key in ("SLEEPTALK", "SNORE"):
                    return True
                return False
            user.status = None
            user.cond.pop("nightmare", None)
            ev.append({"t": "cure", "who": who, "text": "%s 은(는) 잠에서 깼다!" % user.name})
        if user.status == "freeze" and AF.thaws_user(self, user, key):
            # 화염바퀴·플레어드라이브·열탕 ...: 얼어 있어도 쓸 수 있고, 쓰면서 녹는다
            user.status = None
            ev.append({"t": "cure", "who": who, "text": "%s 의 얼음이 녹았다!" % user.name})
        if user.status == "freeze":
            if self.rng.random() < 0.2:
                user.status = None
                ev.append({"t": "cure", "who": who,
                           "text": "%s 의 얼음이 녹았다!" % user.name})
            else:
                ev.append({"t": "status", "who": who, "status": "freeze",
                           "text": "%s 은(는) 얼어붙어 움직이지 못한다!" % user.name})
                return False
        if user.cond.get("confused") and not SM.confusion_turn(self, user, who, ev):
            return False
        if user.status == "paralysis" and self.rng.random() < 0.25:
            ev.append({"t": "status", "who": who, "status": "paralysis",
                       "text": "%s 은(는) 몸이 저려서 움직일 수 없다!" % user.name})
            return False
        if user.cond.get("attract") and not SM.attract_turn(self, user, who, ev):
            return False
        return True

    def _change_stat(self, f, stat, change, ev, who, source=None):
        if stat not in f.stages:
            return
        if change < 0 and source is not None and source is not f \
                and self.field.side(who).get("mist") and not A.has(source, "INFILTRATOR"):
            ev.append({"t": "msg", "who": who, "text": "%s 은(는) 흰안개에 보호받고 있다!" % f.name})
            return
        if change < 0 and f.held and H.clear_amulet(f, source):
            ev.append({"t": "msg", "who": who, "text": "%s 은(는) 클리어참 덕분에 능력이 떨어지지 않았다!" % f.name})
            return                                   # 클리어참 (1.13)
        if f.ability_on:
            change, blocked = A.adjust_stat_change(self, f, stat, change, source, who, ev)
            if blocked or not change:
                return
        before = f.stages[stat]
        f.stages[stat] = max(STAGE_MIN, min(STAGE_MAX, before + change))
        if f.stages[stat] == before:
            ev.append({"t": "msg",
                       "text": "%s 의 %s 은(는) 더 이상 %s 않는다!"
                               % (f.name, STAT_KR.get(stat, stat),
                                  "오르지" if change > 0 else "내려가지")})
            return
        f.cond["rose" if f.stages[stat] > before else "fell"] = True
        if f.stages[stat] > before and (f.ability_on or getattr(f.rival, "ability_on", False)):
            A.after_boost(self, f, who, stat, f.stages[stat] - before, ev)     # 편승 (문구 다음에 온다)
        word = {2: "크게 올랐다", 1: "올랐다", -1: "떨어졌다", -2: "크게 떨어졌다"}
        text = word.get(change) or ("매우 크게 올랐다" if change > 2 else
                                    "매우 크게 떨어졌다" if change < -2 else "변했다")
        ev.append({"t": "stat", "who": who, "stat": stat, "change": change,
                   "text": "%s 의 %s 이(가) %s!"
                           % (f.name, STAT_KR.get(stat, stat), text)})
        if change < 0 and f.held:
            H.on_stat_drop(self, f, who, ev)            # 하양허브·탈출팩
        if change < 0 and f.ability_on:
            A.after_drop(self, f, who, source, ev)      # 오기·승기
        rose = f.stages[stat] - before
        if rose > 0 and getattr(f.rival, "held", None):
            H.on_foe_boost(self, f.rival, "foe" if who == "me" else "me", stat, rose, ev)   # 흉내허브 (1.13)

    def status_kr(self, ail):
        return STATUS_KR.get(ail, ail)

    def ail_blocked(self, f, ail, source=None):
        """이 상태이상이 지금 f 에게 **안 걸리는가** - _apply_status 가 막는 길 그대로, 메시지 · 부작용 없이.

        AI 가 변화기 값을 셀 때 쓴다 (_status_score, 게시판 #480 - 독 타입에게 맹독, 불꽃 타입에게 도깨비불을
        '쓸 만하다' 로 셌다). 막는 길을 바꾸면 둘 다 바꾼다 - test_trainer_battle 의 t_무효_변화기 가 엔진과 맞대어 본다.
        """
        if f.status:
            return True
        if ail == "bad-poison":
            ail = "poison"
        if self._ail_type_immune(f, ail, source):
            return True
        who = "me" if f is self.me else "foe"
        if source is not None and source is not f and SM.blocked_by_guard(self, f, who, source, [], quiet=True):
            return True
        if ail == "sleep" and SM.terrain(f) == "electric" and SM.grounded(f):
            return True
        if SM.terrain(f) == "misty" and SM.grounded(f):
            return True
        if f.ability_on and A.has(f, "LEAFGUARD") and SM.weather(f) == "sun":
            return True
        return bool(f.ability_on and A.status_blocked(f, ail, source))

    def _ail_type_immune(self, f, ail, source=None):
        """타입 때문에 안 걸리는가 (불꽃-화상 · 독/강철-독 · 전기-마비 · 얼음-얼음, 부식은 독 · 강철에게도 독을 건다)."""
        types = f.types() if f.ability_on else ((f.species or {}).get("types") or [])
        if ail == "poison" and source is not None and A.can_poison_types(source):
            return False
        return TYPE_STATUS_IMMUNE.get(ail) in types or (ail == "poison" and "STEEL" in types)

    def status_type_blocked(self, move, user, target):
        """상성을 보는 변화기(전기자석파)가 타입 때문에 안 통하는가 - _do_use 가 '효과가 없는 것 같다' 로 끝내고,
        AI(_status_score · spare_plan)는 쓸모없는 수로 본다."""
        if MC.key(move) not in TYPE_CHECKED_STATUS or target is user:
            return False
        abil = user.ability_on or target.ability_on
        mtype = A.move_type(user, move) if abil else move.get("type")
        return type_eff(self.dex, move, mtype, user, target, abil) == 0

    def _apply_status(self, f, ail, ev, source=None, by_move=False):
        """by_move: 기술이 건 상태이상인가 (독조종은 기술로 건 독에만 붙는다 -
        독압정·독사슬·독수 같은 것으로 건 독에는 혼란이 따라오지 않는다)."""
        if f.status:
            return
        # **맹독은 '독 + 턴마다 커지는 데미지' 다.** 상태는 독 그대로 두고(화면·열매·
        # 특성이 독으로 다룬다) cond 에 몇 턴째인지만 센다 (attackfx.toxic_damage).
        # 예전에는 'bad-poison' 을 그대로 적어서 아무 데미지도 안 들어갔다 (독사슬).
        bad = ail == "bad-poison"
        if bad:
            ail = "poison"
        # 타입에 따라 안 걸리는 상태이상. **막는 길을 바꾸면 ail_blocked 도 같이** (AI 가 그것으로 변화기 값을 센다)
        if self._ail_type_immune(f, ail, source):
            return
        who = "me" if f is self.me else "foe"
        if source is not None and source is not f and SM.blocked_by_guard(self, f, who, source, ev, quiet=True):
            return
        if ail == "sleep" and SM.terrain(f) == "electric" and SM.grounded(f):
            return
        if SM.terrain(f) == "misty" and SM.grounded(f):
            return
        if f.ability_on and A.has(f, "LEAFGUARD") and SM.weather(f) == "sun":
            return
        if f.ability_on and A.status_blocked(f, ail, source):
            A.pop(self, f, who, ev)
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) %s 상태가 되지 않는다!" % (f.name, STATUS_KR.get(ail, ail))})
            return
        f.status = ail
        f.cond.pop("toxic", None)
        if bad:
            f.cond["toxic"] = 1
        if ail == "sleep":
            f.sleep_turns = self.rng.randint(1, 3)
        ev.append({"t": "ailment", "status": ail, "who": who,
                   "text": "%s 은(는) %s 상태가 되었다!"
                           % (f.name, "맹독" if bad else STATUS_KR.get(ail, ail))})
        if by_move and ail in ("poison", "bad-poison") and source is not None and source is not f \
                and A.has(source, "POISONPUPPETEER") and not f.cond.get("confused"):
            A.pop(self, source, "foe" if who == "me" else "me", ev)     # 독조종
            SM.confuse(self, f, who, ev, source=source)
        if f.held:
            H.on_status(self, f, who, ev)               # 버치열매 같은 것
        if f.ability_on:
            A.on_status(self, f, who, ail, source, ev)  # 싱크로

    # ---------------- 턴 종료 ----------------
    def _end_of_turn(self, ev, sides=("me", "foe"), field=True):
        """턴 끝 처리.

        sides / field 는 **레이드(여럿이 보스 하나)** 때문에 열어 둔 문이다.
        거기서는 한 판에 사람이 여럿이라 이 함수를 사람 수만큼 부르는데,
        그대로 부르면 보스의 화상 데미지가 사람 수만큼 들어가고 리플렉터·
        날씨의 남은 턴도 그만큼 줄어든다. 첫 사람만 보스와 판(field)을 맡고
        나머지는 자기 쪽만 처리한다. 야생·관장·PvP 는 기본값 그대로다.

        하양허브는 턴 끝 처리가 다 끝난 뒤에 (문어굳히기가 방어 · 특수방어를 같이 떨어뜨린다 - held.on_stat_drop).
        """
        self._herb_batch = getattr(self, "_herb_batch", 0) + 1
        try:
            self._end_of_turn_steps(ev, sides, field)
        finally:
            self._herb_batch -= 1
            if not self._herb_batch:
                H.flush_herbs(self, ev)
        if (self.me.held or self.foe.held) and not self.over:
            H.settle(self, ev)                      # 멘탈허브·시몬열매·빨간실·탈출 도구 (1.13)

    def _end_of_turn_steps(self, ev, sides, field):
        """턴 끝 처리의 차례 (_end_of_turn 이 하양허브 묶음으로 감싸 부른다)."""
        self.turn_open = False             # 다음에 고르는 것은 다음 턴의 기술이다
        SM.end_turn_pre(self, ev, sides, field)
        if self.me.ability_on or self.foe.ability_on:
            A.settle_status(self, ev)         # 수포를 받았으면 화상은 데미지를 입기 전에 낫는다
        for who, f in (("me", self.me), ("foe", self.foe)):
            if who not in sides or not f.alive():
                continue
            how = A.status_chip(f, f.status) if f.ability_on else "normal"
            if f.status == "burn" and how != "none":
                d = max(1, f.maxhp // (32 if how == "less" else 16))
                f.hp = max(0, f.hp - d)
                ev.append({"t": "chip", "who": who, "damage": d, "hp": f.hp,
                           "maxhp": f.maxhp,
                           "text": "%s 은(는) 화상 때문에 데미지를 입었다!" % f.name})
            elif f.status == "poison" and how == "heal":
                if f.hp < f.maxhp:
                    A.pop(self, f, who, ev)
                    d = max(1, f.maxhp // 8)
                    f.hp = min(f.maxhp, f.hp + d)
                    ev.append({"t": "heal", "who": who, "amount": d, "hp": f.hp,
                               "maxhp": f.maxhp,
                               "text": "%s 은(는) 체력을 회복했다!" % f.name})
            elif f.status == "poison" and how != "none":
                d = AF.toxic_damage(f)          # 맹독이면 1/16, 2/16 ... 로 커진다
                bad = d is not None
                if d is None:
                    d = max(1, f.maxhp // 8)
                f.hp = max(0, f.hp - d)
                ev.append({"t": "chip", "who": who, "damage": d, "hp": f.hp,
                           "maxhp": f.maxhp,
                           "text": "%s 은(는) %s 때문에 데미지를 입었다!"
                                   % (f.name, "맹독" if bad else "독")})
            if f.seeded and f.alive() and not A.has(f, "MAGICGUARD"):
                self._drain_seed(f, who, ev)
            if f.held:
                H.end_of_turn(self, f, who, ev)     # 먹다남은음식, 맹독구슬 ...
            if f.ability_on:
                A.end_of_turn(self, f, who, ev)     # 가속, 탈피, 변덕쟁이 ...
            else:
                A.zygarde_complete(self, f, who, ev)   # 특성을 끈 배틀도 지가르데나이트면 퍼펙트폼 (Z-A, 11/09)
        AF.end_turn(self, ev, sides, field)         # 소금절이·시럽봄·미래예지
        SM.end_turn_post(self, ev, sides, field)
        self._check_faint(ev)

    def _drain_seed(self, f, who, ev):
        """씨뿌리기: 최대 체력의 1/8 을 빼앗아 맞은편에 준다.

        **레이드에서는 맞은편이 하나가 아니다.** 보스는 모두가 같이 쓰는
        한 마리이고, 턴 끝은 첫 번째 사람의 Battle 이 맡는다. 그래서 그냥
        self.me 에게 주면 누가 심었든 늘 첫 번째 사람이 회복했다. 심을 때
        적어 둔 seed_by 로 진짜 심은 사람을 찾아 준다.
        """
        other_who = "foe" if who == "me" else "me"
        other = self.foe if who == "me" else self.me
        tag = None
        raid = getattr(self, "raid", None)
        if raid is not None and f is raid.boss and f.seed_by is not None:
            p = raid.players[f.seed_by] if f.seed_by < len(raid.players) else None
            if p is not None and p.mon is not None and p.mon.alive():
                other, other_who, tag = p.mon, "me", f.seed_by
        if not other.alive():
            # 받을 포켓몬이 없으면(심은 쪽이 쓰러져 자리가 비었다) 빼앗지도 않는다 - 본가 · 쇼다운과 같다 (게시판 #657).
            # 전에는 체력만 빼앗고 줄 데가 없어 버렸다. 씨앗은 남는다 - 다음에 나온 포켓몬이 받는다.
            return
        d = min(f.hp, max(1, f.maxhp // 8))
        f.hp -= d
        ev.append({"t": "chip", "who": who, "damage": d, "hp": f.hp, "maxhp": f.maxhp,
                   "text": "씨뿌리기가 %s 의 체력을 빼앗는다!" % f.name})
        amount = max(1, int(d * H.drain_mult(other))) if other.held else d
        if A.has(f, "LIQUIDOOZE"):
            other.hp = max(0, other.hp - amount)
            out = {"t": "chip", "who": other_who, "damage": amount, "hp": other.hp,
                   "maxhp": other.maxhp, "text": "%s 은(는) 해감액을 흡수했다!" % other.name}
        elif other.hp < other.maxhp:
            other.hp = min(other.maxhp, other.hp + amount)
            out = {"t": "heal", "who": other_who, "amount": amount, "hp": other.hp,
                   "maxhp": other.maxhp, "text": "%s 은(는) 체력을 흡수했다!" % other.name}
        else:
            return
        if tag is not None:
            out["p"] = tag              # 화면이 심은 사람 칸을 움직이게 (_tag 는 setdefault)
        ev.append(out)

    def _check_faint(self, ev):
        """쓰러진 쪽을 알리고 판을 끝낸다. **몇 번 불러도 한 번만 알린다.**

        대폭발처럼 쓴 쪽도 쓰러지는 기술 때문에 기술 하나에 두 번 불린다.
        둘이 같이 쓰러지면 상대를 먼저 본다 (예전과 같다 - 상대가 쓰러졌으면 이긴 것).
        """
        for who, f in (("foe", self.foe), ("me", self.me)):
            if f.alive():
                continue
            if not f.ab.get("fainted"):
                f.ab["fainted"] = True
                self._note_fall(who)
                ev.append({"t": "faint", "who": who,
                           "text": "%s%s 은(는) 쓰러졌다!"
                                   % (self.foe_prefix if who == "foe" else "", f.name)})
            if not self.over:
                self.over = True
                self.result = "won" if who == "foe" else "lost"

    def _note_fall(self, who):
        """이 진영에서 누가 쓰러졌다 - 다음 턴의 원수갚기가 본다."""
        self.field.side(who)["fellAt"] = int(getattr(self.field, "clock", 0))

    # ---------------- 도주 ----------------
    def try_run(self, attempts=1):
        """본가 도주 공식. 스피드가 빠를수록 잘 도망간다."""
        if A.has(self.me, "RUNAWAY"):                  # 도주: 야생에게서는 반드시
            return True
        if self.me.held and H.flee_sure(self.me):      # 연막탄
            return True
        a, b = self.me.stat("spe"), self.foe.stat("spe")
        if a >= b:
            return True
        odds = (int(a * 128 / max(1, b)) + 30 * attempts) % 256
        return self.rng.randrange(256) < odds

    def state(self):
        return {
            "turn": self.turn_no,
            "over": self.over,
            "result": self.result,
            "me": self.me.snapshot(),
            "foe": self.foe.snapshot(),
        }
