# -*- coding: utf-8 -*-
"""
포켓몬 규칙 엔진 — 서버와 클라이언트가 같은 파일을 쓴다.

능력치, 경험치 곡선, 성격, 성별, 이로치 판정은 전부 본가 시리즈(3세대 이후)
공식을 그대로 따른다. 여기서 계산이 갈리면 나중에 배틀에서 결과가 어긋나므로
반드시 이 모듈 하나만 쓴다.
"""
import hashlib
import json
import math
import os
import random

# ---------------------------------------------------------------- 상수
STATS = ("hp", "atk", "def", "spa", "spd", "spe")
STAT_KR = {"hp": "HP", "atk": "공격", "def": "방어",
           "spa": "특수공격", "spd": "특수방어", "spe": "스피드"}

IV_MAX = 31
EV_MAX = 252          # 6세대 이후 기준 (그 전에는 255)
EV_TOTAL_MAX = 510
LEVEL_MAX = 100

SHINY_RATE = 4096          # 1/4096 (6세대 이후 기본값)
HIDDEN_ABILITY_RATE = 128  # 야생에서 숨은 특성이 나올 확률 1/128

# 성격 25종. (오르는 능력, 내리는 능력, 한글 이름)
NATURES = [
    ("HARDY",   None,  None,  "노력"),
    ("LONELY",  "atk", "def", "외로움"),
    ("BRAVE",   "atk", "spe", "용감"),
    ("ADAMANT", "atk", "spa", "고집"),
    ("NAUGHTY", "atk", "spd", "개구쟁이"),
    ("BOLD",    "def", "atk", "대담"),
    ("DOCILE",  None,  None,  "온순"),
    ("RELAXED", "def", "spe", "무사태평"),
    ("IMPISH",  "def", "spa", "장난꾸러기"),
    ("LAX",     "def", "spd", "촐랑"),
    ("TIMID",   "spe", "atk", "겁쟁이"),
    ("HASTY",   "spe", "def", "성급"),
    ("SERIOUS", None,  None,  "성실"),
    ("JOLLY",   "spe", "spa", "명랑"),
    ("NAIVE",   "spe", "spd", "천진난만"),
    ("MODEST",  "spa", "atk", "조심"),
    ("MILD",    "spa", "def", "의젓"),
    ("QUIET",   "spa", "spe", "냉정"),
    ("BASHFUL", None,  None,  "수줍음"),
    ("RASH",    "spa", "spd", "덜렁"),
    ("CALM",    "spd", "atk", "차분"),
    ("GENTLE",  "spd", "def", "얌전"),
    ("SASSY",   "spd", "spe", "건방"),
    ("CAREFUL", "spd", "spa", "신중"),
    ("QUIRKY",  None,  None,  "변덕"),
]
NATURE_BY_NAME = dict((n[0], n) for n in NATURES)

# 능력 이름. 성격 설명에 쓴다 (배틀 로그의 STAT_KR 과 같은 말이라야 한다).
STAT_KR = {"hp": "HP", "atk": "공격", "def": "방어",
           "spa": "특수공격", "spd": "특수방어", "spe": "스피드"}


def nature_note(nature):
    """이 성격이 무엇을 올리고 내리는지 한 줄.

    성격은 이름만 봐서는 무슨 뜻인지 알 수가 없다 - '개구쟁이' 가
    무엇을 올리는지 아는 사람은 본가를 오래 한 사람뿐이다. 표는 이미
    NATURES 에 있으니 말로 풀어 주기만 하면 된다.
    """
    n = NATURE_BY_NAME.get(nature)
    if not n:
        return ""
    up, down = n[1], n[2]
    if not up or not down or up == down:
        return "능력에 영향을 주지 않습니다."
    # 조사는 korean.natural 이 앞 글자를 보고 맞춘다 ("공격이", "스피드가").
    from .korean import natural
    return natural("%s 이(가) 잘 오르고 %s 이(가) 잘 안 오릅니다."
                   % (STAT_KR.get(up, up), STAT_KR.get(down, down)))

# Essentials 의 GenderRate 문자열 -> 암컷이 나올 확률
GENDER_RATE = {
    "AlwaysMale": 0.0,
    "FemaleOneEighth": 0.125,
    "Female25Percent": 0.25,
    "Female50Percent": 0.5,
    "Female75Percent": 0.75,
    "FemaleSevenEighths": 0.875,
    "AlwaysFemale": 1.0,
    "Genderless": None,
}


# ---------------------------------------------------------------- 경험치 곡선
def exp_for_level(curve, n):
    """레벨 n 에 도달하는 데 필요한 누적 경험치. 본가 공식 그대로."""
    if n <= 1:
        return 0
    n = min(int(n), LEVEL_MAX)
    if curve == "fast":
        return (4 * n ** 3) // 5
    if curve == "medium":
        return n ** 3
    if curve == "slow":
        return (5 * n ** 3) // 4
    if curve == "medium_slow":
        return max(0, (6 * n ** 3) // 5 - 15 * n ** 2 + 100 * n - 140)
    if curve == "erratic":
        if n < 50:
            return (n ** 3 * (100 - n)) // 50
        if n < 68:
            return (n ** 3 * (150 - n)) // 100
        if n < 98:
            return (n ** 3 * ((1911 - 10 * n) // 3)) // 500
        return (n ** 3 * (160 - n)) // 100
    if curve == "fluctuating":
        if n < 15:
            return (n ** 3 * (((n + 1) // 3) + 24)) // 50
        if n < 36:
            return (n ** 3 * (n + 14)) // 50
        return (n ** 3 * ((n // 2) + 32)) // 50
    return n ** 3


def level_from_exp(curve, exp):
    lv = 1
    while lv < LEVEL_MAX and exp >= exp_for_level(curve, lv + 1):
        lv += 1
    return lv


def exp_progress(curve, exp):
    """(현재 레벨, 이번 레벨에서 번 경험치, 다음 레벨까지 필요한 총량)"""
    lv = level_from_exp(curve, exp)
    if lv >= LEVEL_MAX:
        return lv, 0, 0
    cur = exp_for_level(curve, lv)
    nxt = exp_for_level(curve, lv + 1)
    return lv, exp - cur, nxt - cur


# ---------------------------------------------------------------- 능력치
def nature_mult(nature, stat):
    n = NATURE_BY_NAME.get(nature)
    if not n or n[1] == n[2]:
        return 1.0
    if n[1] == stat:
        return 1.1
    if n[2] == stat:
        return 0.9
    return 1.0


def calc_stat(stat, base, iv, ev, level, nature):
    """3세대 이후 능력치 공식."""
    if stat == "hp":
        if base == 1:                      # 껍질몬은 HP 가 항상 1
            return 1
        return (2 * base + iv + ev // 4) * level // 100 + level + 10
    raw = (2 * base + iv + ev // 4) * level // 100 + 5
    return int(math.floor(raw * nature_mult(nature, stat)))


def effective_ivs(mon):
    """능력치를 셀 때 쓰는 개체값.

    하이퍼트레이닝(병뚜껑)은 본가에서도 **실제 개체값을 바꾸지 않는다.**
    "이 능력은 31로 쳐준다" 는 표시만 남는다. 그래서 화면에 보여줄 때는
    원래 값을, 계산할 때는 이 값을 쓴다.
    """
    ivs = dict(mon.get("ivs") or {})
    hyper = mon.get("hyper") or {}
    for s in STATS:
        if hyper.get(s):
            ivs[s] = IV_MAX
    return ivs


def at_level(mon, level):
    """레벨만 맞춘 사본. **개체값·노력치·성격·도구·기술은 그대로다.**

    레벨을 맞춰 붙이는 판(레이드·실시간 배틀)에서 쓴다. 랭크 배틀의
    상한(pvp.capped)과 달리 **낮은 쪽은 올린다** - 안 그러면 Lv.30 이
    Lv.100 과 한 방에 섰을 때 한 대에 쓰러져 구경만 한다.

    원본을 고치지 않는다. 경험치는 그대로라 판이 끝나도 레벨은 안 바뀐다.
    """
    m = dict(mon)
    m["level"] = max(1, min(LEVEL_MAX, int(level)))
    return m


def calc_all_stats(species, ivs, evs, level, nature):
    base = species["base"]
    return dict((s, calc_stat(s, base[s], ivs.get(s, 0), evs.get(s, 0), level, nature))
                for s in STATS)


# ---------------------------------------------------------------- 생성
def roll_gender(species, rng):
    """암컷 비율(femaleRatio)이 있으면 그걸 쓰고, 없으면 옛 문자열 방식을 쓴다."""
    if "femaleRatio" in species:
        p = species["femaleRatio"]
    else:
        p = GENDER_RATE.get(species.get("gender"), 0.5)
    if p is None:
        return "N"
    return "F" if rng.random() < p else "M"


# ---------------------------------------------------------------- 포획
BALL_BONUS = {
    "POKEBALL": 1.0, "GREATBALL": 1.5, "ULTRABALL": 2.0, "MASTERBALL": 255.0,
}


def ball_bonus(ball):
    """볼 보정을 숫자로. 이름을 줘도 되고 숫자를 그대로 줘도 된다.

    특수한 볼(네스트볼·타이머볼처럼 상황을 봐야 하는 것)은 서버가 상황을
    계산해서 숫자로 넘긴다. 그래서 숫자를 그대로 받는 길을 열어 둔다.
    """
    if isinstance(ball, (int, float)):
        return float(ball)
    return BALL_BONUS.get(ball, 1.0)


def catch_attempt(species, mon, rng, ball="POKEBALL",
                  hp_ratio=1.0, status_bonus=1.0):
    """5세대 이후 포획 판정. (잡혔는지, 흔들린 횟수) 를 돌려준다.

        a = (3*최대HP - 2*현재HP) * 포획률 * 볼보정 / (3*최대HP) * 상태보정
        a >= 255 이면 그냥 잡힘
        b = 65536 / (255/a)^(3/16) 로 네 번 판정

    아직 배틀이 없어서 체력은 항상 가득 찬 상태(1/3 보정)로 들어간다.
    """
    bonus = ball_bonus(ball)
    rate = max(1, species.get("catch", 45))
    if bonus >= 255:
        return True, 4
    hp_ratio = max(0.0, min(1.0, hp_ratio))
    a = (3.0 - 2.0 * hp_ratio) / 3.0 * rate * bonus * status_bonus
    if a >= 255:
        return True, 4
    a = max(1.0, a)
    b = 65536.0 / ((255.0 / a) ** 0.1875)
    shakes = 0
    for _ in range(4):
        if rng.randrange(65536) < b:
            shakes += 1
        else:
            return False, shakes
    return True, 4


def catch_chance(species, ball="POKEBALL", hp_ratio=1.0, status_bonus=1.0):
    """설명용 확률(0~1). 실제 판정은 catch_attempt 가 한다."""
    bonus = ball_bonus(ball)
    rate = max(1, species.get("catch", 45))
    if bonus >= 255:
        return 1.0
    a = (3.0 - 2.0 * max(0.0, min(1.0, hp_ratio))) / 3.0 * rate * bonus * status_bonus
    if a >= 255:
        return 1.0
    a = max(1.0, a)
    b = 65536.0 / ((255.0 / a) ** 0.1875)
    return min(1.0, (b / 65536.0) ** 4)


def roll_ability(species, rng, hidden_rate=HIDDEN_ABILITY_RATE):
    hidden = species.get("hidden")
    if hidden and hidden_rate and rng.randrange(hidden_rate) == 0:
        return hidden, True
    pool = species.get("abil") or []
    if not pool:
        return (hidden or None), bool(hidden)
    return rng.choice(pool), False


def learnable_moves(species, level):
    """해당 레벨까지 배우는 기술을 순서대로."""
    out = []
    for lv, mv in species.get("moves", []):
        if lv <= level and mv not in out:
            out.append(mv)
    return out


MAX_MOVES = 4


def evolution_moves(species):
    """진화하면서 배우는 기술.

    도감에 **레벨 0** 으로 적혀 있는 것들이다 (tools/build_pokedex.py).
    레벨업으로는 영영 안 걸린다 - 레벨이 0 보다 커지는 순간은 없으니까.
    진화할 때 따로 넣어 줘야 한다.
    """
    return [mv for lv, mv in (species.get("moves") or []) if lv <= 0]


def is_attack(dex, key):
    """때리는 기술인가. 위력이 0 이어도(지구던지기) 분류로 가른다."""
    return (dex.move(key) or {}).get("cat") in ("physical", "special")


def trim_moves(dex, moves):
    """네 개가 넘으면 오래된 것부터 밀어낸다. (남길 것, 잊은 것).

    본가는 '어떤 기술을 잊을까요?' 를 물어본다. 바탕화면에서 자동으로
    싸우는 중이라 창을 못 띄우므로 오래된 것부터 민다.

    **다만 하나 남은 공격기는 안 민다.** 버터플이 그랬다 - 독가루,
    저리가루, 수면가루, 초음파를 연달아 배우면서 몸통박치기가 밀려나,
    Lv21~31 동안 때릴 방법이 몸부림밖에 없었다. 상태이상 기술만 넉 장
    들고 있는 포켓몬은 만들지 않는다.
    """
    keep, forgot = list(moves), []
    while len(keep) > MAX_MOVES:
        i = 0
        atk = [j for j, m in enumerate(keep) if is_attack(dex, m)]
        if len(atk) == 1 and atk[0] == 0:
            i = 1                    # 제일 오래된 것이 하나뿐인 공격기다
        forgot.append(keep.pop(i))
    return keep, forgot


def default_moveset(species, level):
    """야생 개체가 들고 나오는 기술 4개 (가장 최근에 배운 것들)."""
    known = learnable_moves(species, level)
    return known[-4:] if known else []


def make_pokemon(species, level, rng=None, shiny_rate=SHINY_RATE,
                 force_shiny=None, ivs=None, hidden_rate=HIDDEN_ABILITY_RATE):
    """야생 개체 하나를 규칙대로 굴려 만든다.

    hidden_rate 는 숨겨진 특성 1/N (숨바꼭질 시즌 7 - 숨은 포켓몬만 1/4, common/hide.py). 안 주면 지금처럼 1/128 이고
    난수를 쓰는 순서 · 횟수도 같다 - 다른 모든 길(풀숲 · 낚시 · 공습 · 알 …)은 바이트 단위로 그대로.
    """
    rng = rng or random.Random()
    level = max(1, min(LEVEL_MAX, int(level)))
    if ivs is None:
        ivs = dict((s, rng.randint(0, IV_MAX)) for s in STATS)
    evs = dict((s, 0) for s in STATS)
    nature = rng.choice(NATURES)[0]
    ability, is_hidden = roll_ability(species, rng, hidden_rate)
    shiny = force_shiny if force_shiny is not None else (rng.randrange(shiny_rate) == 0)
    return {
        "species": species["internal"],
        "level": level,
        "exp": exp_for_level(species.get("growth", "medium"), level),
        "ivs": ivs,
        "evs": evs,
        "nature": nature,
        "ability": ability,
        "hiddenAbility": is_hidden,
        "gender": roll_gender(species, rng),
        "shiny": bool(shiny),
        "moves": default_moveset(species, level),
        "nickname": None,
        "happiness": species.get("happiness", 70),
    }


# ---------------------------------------------------------------- 도감
class Pokedex(object):
    """pokedex.json 을 감싸고, 야생 등장 추첨까지 담당한다."""

    def __init__(self, data):
        self.raw = data
        self.species = data["species"]
        self.by_internal = dict((s["internal"], s) for s in self.species)
        self.by_num = dict((s["num"], s) for s in self.species)
        # 메가진화 폼 (시즌 3). **species 에는 넣지 않는다** - 도감 1025종을
        # 세고 도는 모든 곳(도감 표시·업적·야생 추첨·알·관장 명단)이 흔들린다.
        # 이름·번호로 찾을 때만 보인다 (배틀에서 모습을 바꿀 때, 도트).
        self.megas = data.get("megas") or []
        self.mega_of = {}               # 원래 종 -> [메가 폼]
        for m in self.megas:
            self.by_internal[m["internal"]] = m
            self.by_num[m["num"]] = m
            self.mega_of.setdefault(m["megaOf"], []).append(m)
        if self.megas:
            from . import held          # 늦게 부른다 - held 가 pokelogic 을 안 부르므로 안전
            held.register_megas(self)
        # 폼체인지 (forms, tools/add_forms.py). 메가처럼 species 에는 넣지 않는다. 배우는 기술은
        # 자료에 안 적고 원래 종의 것을 같이 쓴다. **포켓몬은 종을 그대로 두고** 폼은 따로 적는다
        # (mon["form"]) - 지니면 바뀌는 폼은 지닌 도구로 정한다 (form_for).
        self.forms = []
        self.forms_of = {}              # 원래 종 -> [폼]
        for raw in data.get("forms") or []:
            m = dict(raw)               # 원본(raw)은 그대로 둔다 - digest 가 그것을 잰다
            # 폼 자료에 없는 것(분류·전설 여부·세대·알 그룹 …)은 원래 종의 것을 그대로 쓴다.
            # 그래서 폼 종류는 kind(분류 "씨앗포켓몬")와 겹치지 않게 formKind 에 둔다.
            for k, v in (self.by_internal.get(m["formOf"]) or {}).items():
                m.setdefault(k, v)
            self.forms.append(m)
            self.by_internal[m["internal"]] = m
            self.by_num[m["num"]] = m
            self.forms_of.setdefault(m["formOf"], []).append(m)
        self.moves = data.get("moves", {})
        self.abilities = data.get("abilities", {})
        self.types = data.get("types", {})
        self._pool_cache = {}

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def mega_for(self, mon):
        """이 포켓몬이 **지금 지닌 것으로** 될 수 있는 메가 폼. 없으면 None.

        battle.Fighter.mega_target 과 같은 규칙이다 (배틀 밖에서 물어볼 때 쓴다 -
        바탕화면을 메가 폼으로 걸어다니게 할 때). 메가스톤을 지녀야 하고,
        레쿠쟈만 스톤 대신 화룡점정을 알면 된다. 냐오닉스는 성별로 고른다.
        """
        forms = self.mega_of.get((mon or {}).get("species")) or []
        if not forms:
            return None
        # 스톤 메가는 유대 미션을 마친 개체만 (Fighter.mega_target 과 같다 - bonded 가 없으면 보지 않는다)
        held = mon.get("held") if mon.get("bonded") is not False else None
        moves = mon.get("moves") or []
        cand = [m for m in forms
                if (m.get("megaMove") and m["megaMove"] in moves)
                or (held and m.get("megaStone") == held)]
        if not cand:
            return None
        g = mon.get("gender")
        for m in cand:
            if m.get("megaGender") and m["megaGender"] == g:
                return m
        for m in cand:
            if not m.get("megaGender"):
                return m
        return cand[0]

    def form_for(self, mon):
        """이 포켓몬이 **배틀 밖에서** 서 있는 폼 (도감 forms 의 것). 원래 모습이면 None.

          1) 적어 둔 폼 (mon["form"]) - 도구를 써서 바꾼 것 (formKind use), 진화할 때 정해진 것 (formKind evo -
             물의 족자로 진화한 연격의 태세 우라오스, 2.1.0)
          2) 지닌 도구로 바뀌는 폼 (kind held) - 백금옥을 지닌 기라티나, 가면을 쓴 오거폰
          3) 그 기술을 알면 그 모습 (kind move) - 신비의칼을 아는 케르디오
          0) 그 성별이면 늘 그 모습 (kind gender) - 암컷 냐오닉스 · 에써르 · 대쓰여너 · 퍼퓨돈 (게시판 #1137).
             성별은 바뀌지 않으니 다른 무엇보다 먼저 본다.

        원시회귀·배틀 중 폼(kind primal·battle)은 배틀 중에만 된다 - battle.Fighter 가 본다.
        """
        forms = self.forms_of.get((mon or {}).get("species"))
        if not forms:
            return None
        g = mon.get("gender")
        if g:
            for m in forms:
                if m["formKind"] == "gender" and m.get("gender") == g:
                    return m
        want = mon.get("form")
        if want:
            for m in forms:
                if m["form"] == want and m["formKind"] in ("use", "evo"):
                    return m
        held = mon.get("held")
        if held:
            for m in forms:
                if m["formKind"] == "held" and held in (m.get("items") or ()):
                    return m
        moves = mon.get("moves") or ()
        for m in forms:
            if m["formKind"] == "move" and m.get("move") in moves:
                return m
        return None

    def form_ability(self, mon, form=None):
        """그 폼에서 쓰는 특성. 원래 종의 몇 번째 특성(숨은 특성인지)을 폼에서도 그대로 따른다."""
        ab = (mon or {}).get("ability")
        form = form or self.form_for(mon)
        if not form:
            return ab
        base = self.get(mon.get("species")) or {}
        fa = form.get("abil") or []
        if mon.get("hiddenAbility") or (ab and ab == base.get("hidden")):
            return form.get("hidden") or (fa[0] if fa else ab)
        normal = base.get("abil") or []
        i = normal.index(ab) if ab in normal else 0
        return fa[min(i, len(fa) - 1)] if fa else ab

    def look(self, mon):
        """화면에 그릴 도감 항목 - 폼이면 그 폼, 아니면 원래 종."""
        return self.form_for(mon) or self.get((mon or {}).get("species"))

    def digest(self):
        """도감 내용의 짧은 해시 (/api/pokedex/meta - 앱이 켜질 때마다 묻는다). **한 번만 셈한다** (11/24 부하 줄이기):
        도감 전체를 JSON 으로 풀어 해시하느라, 2.5.7 업데이트로 다들 앱을 다시 켠 1분에 서버 CPU 의 11% 를 썼다.
        도감(raw)은 만든 뒤 바뀌지 않는다."""
        d = getattr(self, "_digest", None)
        if d is None:
            blob = json.dumps(self.raw, ensure_ascii=False,
                              sort_keys=True, separators=(",", ":")).encode("utf-8")
            d = self._digest = hashlib.sha256(blob).hexdigest()[:16]
        return d

    def get(self, key):
        if isinstance(key, int):
            return self.by_num.get(key)
        return self.by_internal.get(key)

    def name(self, key):
        s = self.get(key)
        return s["kr"] if s else str(key)

    def move(self, key):
        return self.moves.get(key)

    def move_name(self, key):
        m = self.moves.get(key)
        return m["kr"] if m else str(key)

    def ability_name(self, key):
        a = self.abilities.get(key)
        return a["kr"] if a else str(key)

    def ability_desc(self, key):
        """특성 설명 (본가 문구). 없는 특성도 있어서 빈 글자를 줄 수 있다."""
        a = self.abilities.get(key) or {}
        return a.get("desc", "")

    def type_name(self, key):
        t = self.types.get(key)
        return t["kr"] if t else str(key)

    def effectiveness(self, atk_type, def_types):
        """공격 타입이 방어 타입들에게 주는 배율."""
        t = self.types.get(atk_type)
        if not t:
            return 1.0
        eff = t.get("eff") or {}
        mult = 1.0
        for d in def_types:
            mult *= eff.get(d, 1.0)
        return mult

    # ---- 야생 추첨 ----
    @staticmethod
    def bst(species):
        return sum((species.get("base") or {}).values())

    def spawn_pool(self, max_level, max_bst=None, boost=None, exclude=frozenset()):
        """해당 레벨까지 나올 수 있는 종과 누적 가중치.

        max_bst 는 '종족값 합' 상한이다. 이게 없으면 레벨 5 짜리 야생인데
        종족값 600 짜리가 나와서 스타팅 포켓몬이 손도 못 쓰고 진다.
        본가가 초반 루트에 약한 포켓몬만 배치하는 것과 같은 이유다.

        boost 는 (타입들, 배수) - 그 타입이 하나라도 있는 종의 가중치를 배수만큼 곱한다
        (할로윈 고스트, 서버 halloween.py). 나오는 종은 그대로고 비율만 바뀐다.
        **배수가 0 이면 그 타입 종만** 남긴다 (타입 스프레이, 서버 boosts.py). 그때는 종족값 상한을 풀지 않는다 -
        비면 빈 표를 돌려주고, 부르는 쪽이 평소 표로 다시 뽑는다.

        exclude 는 표에서 뺄 종 (낚시 위주 종 - 시즌 7, 서버 fishing.grass_exclude). spawnable 을 끄지 않고 여기서
        빼는 까닭: spawnable 이 꺼진 종은 업적의 '잠긴 종' 으로 세어져 풀숲에 거꾸로 나온다. 캐시 열쇠에 넣는다.
        """
        exclude = frozenset(exclude or ())
        key = (int(max_level), int(max_bst) if max_bst else 0, boost, exclude)
        if key in self._pool_cache:
            return self._pool_cache[key]
        only = bool(boost) and not boost[1]
        pool, cum, total = [], [], 0
        for s in self.species:
            if not s.get("spawnable") or s.get("minLevel", 1) > max_level:
                continue
            if max_bst and self.bst(s) > max_bst:
                continue
            if s["internal"] in exclude:
                continue
            w = s.get("weight", 0)
            hit = bool(boost) and bool(set(boost[0]) & set(s.get("types") or ()))
            if only and not hit:
                continue
            if hit and not only:
                w *= boost[1]
            total += w
            pool.append(s)
            cum.append(total)
        if not pool and max_bst and not only:   # 너무 좁으면 상한을 풀어준다
            return self.spawn_pool(max_level, None, boost, exclude)
        self._pool_cache[key] = (pool, cum, total)
        return pool, cum, total

    def roll_species(self, max_level, rng=None, max_bst=None, boost=None, exclude=frozenset()):
        rng = rng or random.Random()
        pool, cum, total = self.spawn_pool(max_level, max_bst, boost, exclude)
        if not pool or total <= 0:
            return None
        import bisect
        return pool[bisect.bisect_right(cum, rng.randrange(total))]

    def roll_wild(self, min_level=2, max_level=12, rng=None, max_bst=None, boost=None, exclude=frozenset(), **kw):
        """야생 개체 하나. 종을 먼저 뽑고, 그 종이 나올 수 있는 레벨대로 맞춘다."""
        rng = rng or random.Random()
        max_level = max(1, min(LEVEL_MAX, int(max_level)))
        min_level = max(1, min(max_level, int(min_level)))
        s = self.roll_species(max_level, rng, max_bst, boost, exclude)
        if s is None:
            return None
        lo = max(min_level, s.get("minLevel", 1))
        lo = min(lo, max_level)
        level = rng.randint(lo, max_level)
        return make_pokemon(self.grown_form(s, level, rng), level, rng, **kw)

    def fish_pool(self, max_level, max_bst=None):
        """낚시 표 (시즌 7): 물 타입 · spawnable 인 종, 낚시 위주 종(fishing.FISH_ONLY)은 가중치 x3.

        레벨 · 종족값 상한은 풀숲 표(spawn_pool)와 같게 본다. 이벤트 · 해금 종 · 타입 스프레이 · 할로윈은 안 얹는다.
        캐시는 풀숲과 같은 곳에 두되 열쇠 맨 앞이 "fish" 라 섞이지 않는다.
        """
        from . import fishing            # 늦게 부른다 - 낚시 표를 쓸 때만 필요하다 (위의 held 와 같은 꼴)
        key = ("fish", int(max_level), int(max_bst) if max_bst else 0)
        if key in self._pool_cache:
            return self._pool_cache[key]
        pool, cum, total = [], [], 0
        for s in self.species:
            if not s.get("spawnable") or s.get("minLevel", 1) > max_level:
                continue
            if "WATER" not in (s.get("types") or ()):
                continue
            if max_bst and self.bst(s) > max_bst:
                continue
            w = s.get("weight", 0)
            if s["internal"] in fishing.FISH_ONLY:
                w *= fishing.FISH_ONLY_MULT
            total += w
            pool.append(s)
            cum.append(total)
        if not pool and max_bst:            # 너무 좁으면 상한을 풀어준다 (풀숲과 같다)
            return self.fish_pool(max_level, None)
        self._pool_cache[key] = (pool, cum, total)
        return pool, cum, total

    def roll_fish(self, min_level, max_level, rng, max_bst=None, shiny_rate=None):
        """낚인 포켓몬 하나 (roll_wild 의 낚시판). 물 타입만 나온다 - 없으면 None.

        레벨에 맞게 진화한 모습으로 낸다(grown_form) - 다만 진화해서 물 타입이 아니게 되면(비구술 -> 비나방,
        수레기 -> 드래캄) 진화 전 그대로 둔다. 낚싯줄 끝에 물에 안 사는 포켓몬이 달려 나오면 이상하다.
        """
        rng = rng or random.Random()
        max_level = max(1, min(LEVEL_MAX, int(max_level)))
        min_level = max(1, min(max_level, int(min_level)))
        pool, cum, total = self.fish_pool(max_level, max_bst)
        if not pool or total <= 0:
            return None
        import bisect
        s = pool[bisect.bisect_right(cum, rng.randrange(total))]
        lo = min(max(min_level, s.get("minLevel", 1)), max_level)
        level = rng.randint(lo, max_level)
        g = self.grown_form(s, level, rng)
        if "WATER" not in (g.get("types") or ()):
            g = s
        kw = {} if shiny_rate is None else {"shiny_rate": shiny_rate}
        return make_pokemon(g, level, rng, **kw)

    def hide_pool(self, max_level, max_bst=None, exclude=frozenset()):
        """숨는 종 표 (숨바꼭질 시즌 7): common/hide.HIDERS 가운데 spawnable 인 종, 가중치는 도감 그대로.

        레벨 · 종족값 상한 · 뺄 종(낚시 위주 종)은 풀숲 표(spawn_pool)와 같게 본다. 할로윈 · 타입 스프레이는 안 얹는다.
        캐시는 풀숲과 같은 곳에 두되 열쇠 맨 앞이 "hide" 이고 **숨는 종 목록 자체도 열쇠에 넣는다** - 목록이 바뀌면
        (검사 · 다음 시즌) 옛 표가 남아 섞이지 않게. frozenset 은 해시를 한 번만 재므로 열쇠가 무겁지 않다.
        """
        from . import hide               # 늦게 부른다 - 숨는 표를 쓸 때만 필요하다 (fish_pool 과 같은 꼴)
        exclude = frozenset(exclude or ())
        key = ("hide", int(max_level), int(max_bst) if max_bst else 0, exclude, hide.HIDERS)
        if key in self._pool_cache:
            return self._pool_cache[key]
        pool, cum, total = [], [], 0
        for s in self.species:
            if s["internal"] not in hide.HIDERS or s["internal"] in exclude:
                continue
            if not s.get("spawnable") or s.get("minLevel", 1) > max_level:
                continue
            if max_bst and self.bst(s) > max_bst:
                continue
            total += s.get("weight", 0)
            pool.append(s)
            cum.append(total)
        if not pool and max_bst:            # 너무 좁으면 상한을 풀어준다 (풀숲과 같다)
            return self.hide_pool(max_level, None, exclude)
        self._pool_cache[key] = (pool, cum, total)
        return pool, cum, total

    def roll_hide(self, min_level, max_level, rng=None, max_bst=None, exclude=frozenset(),
                  hidden_rate=None, shiny_rate=SHINY_RATE):
        """숨은 포켓몬 하나 (roll_wild 의 숨바꼭질판). 없으면 None (평소 표도 빈 때뿐).

        HIDE_SHARE 몫은 숨는 종 표(hide_pool)에서, 나머지는 평소 풀숲 표(할로윈 · 스프레이 없이)에서 뽑는다. 숨는 표가
        비면(그 레벨에 숨는 종이 없다) 평소 표로. 레벨 · 진화한 모습(grown_form)은 풀숲과 같은 규칙.
        숨겨진 특성은 hidden_rate (기본 hide.HIDE_HIDDEN_RATE = 1/4), 이로치는 부르는 쪽이 준 shiny_rate 그대로.
        """
        from . import hide
        import bisect
        if hidden_rate is None:
            hidden_rate = hide.HIDE_HIDDEN_RATE
        rng = rng or random.Random()
        max_level = max(1, min(LEVEL_MAX, int(max_level)))
        min_level = max(1, min(max_level, int(min_level)))
        s = None
        if rng.random() < hide.HIDE_SHARE:
            pool, cum, total = self.hide_pool(max_level, max_bst, exclude)
            if pool and total > 0:
                s = pool[bisect.bisect_right(cum, rng.randrange(total))]
        if s is None:
            s = self.roll_species(max_level, rng, max_bst, None, exclude)
        if s is None:
            return None
        lo = min(max(min_level, s.get("minLevel", 1)), max_level)
        level = rng.randint(lo, max_level)
        return make_pokemon(self.grown_form(s, level, rng), level, rng, shiny_rate=shiny_rate,
                            hidden_rate=hidden_rate)

    def grown_form(self, s, level, rng=None):
        """이 레벨이면 이미 진화했을 모습.

        야생은 종의 최소 레벨만 보고 뽑아서, Lv.36 에 진화하는 파쪼옥이
        Lv.100 으로 나왔다. 진화 판정은 레벨이 오를 때 하므로 그런 개체는
        영영 진화하지 못한다. 레벨로 진화하는 갈래의 레벨을 이미 넘었으면
        진화한 종으로 바꾼다 (두 번 진화하는 종은 두 번). 친밀도·돌로
        진화하는 종은 그대로 둔다 - 레벨과 상관없이 나중에 진화할 수 있다.
        """
        rng = rng or random.Random()
        for _ in range(3):
            opts = [b for b in (s.get("evo") or [])
                    if b.get("mode") == "level" and b.get("level")
                    and int(b["level"]) <= int(level) and self.get(b.get("to"))]
            if not opts:
                break
            s = self.get(rng.choice(opts)["to"])
        return s

    # ---- 개체 요약 ----
    def stats_of(self, mon):
        # 폼이면 그 폼의 종족값 (기라티나 오리진·쉐이미 스카이 ...). 메가는 부르는 쪽이 species 를 메가
        # 폼으로 바꿔 넘기므로 form_for 가 None 이다 (메가에는 폼이 없다).
        s = self.form_for(mon) or self.get(mon["species"])
        if not s:
            return dict((k, 0) for k in STATS)
        return calc_all_stats(s, effective_ivs(mon), mon.get("evs", {}),
                              mon.get("level", 1), mon.get("nature", "HARDY"))

    def describe(self, mon):
        s = self.get(mon["species"])
        if not s:
            return {}
        curve = s.get("growth", "medium")
        lv, got, need = exp_progress(curve, mon.get("exp", 0))
        ivs = mon.get("ivs", {})
        evs = mon.get("evs", {})
        hyper = mon.get("hyper") or {}
        # **화면에는 '쳐주는 값' 을 보낸다.** 능력치는 이미 이 값으로
        # 계산되는데(effective_ivs) 목록·상세에 원래 개체값만 보이면,
        # 병뚜껑을 써서 능력치가 올라가 놓고도 "개체 7" 이 그대로라
        # 아무 일도 안 일어난 것처럼 보인다. 원래 값도 같이 보낸다.
        eff = effective_ivs(mon)
        form = self.form_for(mon)
        look = form or s
        ability = self.form_ability(mon, form) if form else mon.get("ability")
        return {
            "num": look["num"],
            "name": mon.get("nickname") or s["kr"],
            "species": s["kr"],
            "form": form.get("formKr") if form else None,
            "types": [self.type_name(t) for t in look["types"]],
            "level": mon.get("level", lv),
            "stats": self.stats_of(mon),
            "ivs": dict((k, int(eff.get(k, 0))) for k in STATS),
            "ivsRaw": dict((k, int(ivs.get(k, 0))) for k in STATS),
            "hyper": dict((k, bool(hyper.get(k))) for k in STATS),
            "evs": dict((k, int(evs.get(k, 0))) for k in STATS),
            "evTotal": sum(int(evs.get(k, 0)) for k in STATS),
            "ivTotal": sum(eff.get(k, 0) for k in STATS),
            "ivPercent": round(100.0 * sum(eff.get(k, 0) for k in STATS) / (IV_MAX * 6), 1),
            "nature": NATURE_BY_NAME.get(mon.get("nature", "HARDY"), ("", None, None, "?"))[3],
            # 성격이 무엇을 올리고 내리는지, 특성이 무슨 일을 하는지.
            # 이름만으로는 알 수가 없어서 같이 보낸다 (포켓몬 관리 창).
            "natureNote": nature_note(mon.get("nature", "HARDY")),
            "ability": self.ability_name(ability),
            "abilityNote": self.ability_desc(ability),
            "hiddenAbility": mon.get("hiddenAbility", False),
            "gender": mon.get("gender", "N"),
            "shiny": mon.get("shiny", False),
            "moves": [self.move_name(m) for m in mon.get("moves", [])],
            "expInLevel": got,
            "expToNext": need,
        }


def default_pokedex_path():
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, "..", "server", "data", "pokedex.json"),
              os.path.join(here, "data", "pokedex.json"),
              os.path.join(here, "pokedex.json")):
        p = os.path.abspath(p)
        if os.path.exists(p):
            return p
    return None
