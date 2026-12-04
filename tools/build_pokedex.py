# -*- coding: utf-8 -*-
"""정석 도감(pokedex.json)을 만든다.

타입/종족값/특성/기술/성장곡선/포획률은 **PokeAPI 공식 데이터**를 쓴다.
포켓몬 Z 같은 팬게임은 자체적으로 값을 손봐놓기 때문에 그대로 쓰면 안 된다.
한국어 이름도 PokeAPI 의 공식 한글 명칭을 쓴다.

도트도 정식 이미지를 쓴다(서버가 PokeAPI 스프라이트를 받아 캐시한다).
팬게임 도트는 타입이 바뀐 종을 색까지 고쳐놔서 쓰지 않는다.

    python tools/build_pokedex.py --out server/data/pokedex.json
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import urllib.request

# 9세대 특성 설명은 PokeAPI 에 한국어가 없어서 직접 적어 뒀다.
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
from common.ability_kr import DESC as ABILITY_KR  # noqa: E402
from common.ability_kr import OVERRIDE as ABILITY_OVERRIDE  # noqa: E402
from common.ability_kr import NAME as ABILITY_NAME  # noqa: E402
from common.move_kr import DESC as MOVE_KR  # noqa: E402
from common.move_kr import OVERRIDE as MOVE_OVERRIDE  # noqa: E402

CSV_BASE = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cache")

NEEDED = [
    "pokemon_species.csv", "pokemon_species_names.csv", "pokemon.csv",
    "pokemon_types.csv", "types.csv", "type_names.csv", "type_efficacy.csv",
    "pokemon_stats.csv", "stats.csv", "pokemon_abilities.csv", "abilities.csv",
    "ability_names.csv", "ability_flavor_text.csv",
    "moves.csv", "move_names.csv", "move_damage_classes.csv",
    "growth_rates.csv", "egg_groups.csv", "pokemon_egg_groups.csv",
    "pokemon_moves.csv", "pokemon_evolution.csv", "evolution_triggers.csv",
    "move_meta.csv", "move_meta_stat_changes.csv", "move_meta_ailments.csv",
    "move_flags.csv", "move_flag_map.csv", "move_flavor_text.csv",
    "items.csv", "item_names.csv", "item_categories.csv",
    "version_groups.csv",
]

KO = 3          # PokeAPI 언어 id: 한국어
EN = 9          # 영어
LEVEL_UP = 1    # pokemon_move_methods: 레벨업으로 배움
# 기술 수가 적은 외전. 이 표가 가장 최근인 종은 본편 표와 합친다 (레벨업 기술 쪽 설명).
SIDE_GAMES = ("legends-arceus",)

# 우리 게임에서만 자력으로 배우게 한 기술. 본가(PokeAPI) 표에는 없다.
# 종 번호 -> [(레벨, 기술 내부이름)]. 여기 적어 두면 도감을 다시 만들어도
# 살아남는다 - pokedex.json 만 손으로 고치면 다음 빌드에 날아간다.
EXTRA_LEVEL_MOVES = {
    260: [(52, "EARTHQUAKE")],   # 대짱이: 본가는 기술머신 전용이라 자력이 없다
}
MAX_DEX = 1025  # 9세대까지

# PokeAPI 가 종(species) 의 성비를 틀리게 적은 것. 퍼퓨돈은 수컷 · 암컷 모습이 둘 다 있는데(oinkologne-female)
# 종의 gender_rate 가 0 (수컷만) 이라, 암컷 맛보돈이 진화하면 성별과 모습이 어긋났다 (게시판 #1137, 성별 폼).
GENDER_RATE_FIX = {"oinkologne": 4}

GROWTH = {
    "slow": "slow", "medium": "medium", "fast": "fast",
    "medium-slow": "medium_slow",
    "slow-then-very-fast": "erratic",
    "fast-then-very-slow": "fluctuating",
}
STAT_ID = {1: "hp", 2: "atk", 3: "def", 4: "spa", 5: "spd", 6: "spe"}
# 기술의 능력 변화는 명중률/회피율까지 다룬다
MOVE_STAT_ID = dict(STAT_ID)
MOVE_STAT_ID.update({7: "acc", 8: "eva"})

# 울트라비스트와 패러독스는 PokeAPI 가 전설로 표시하지 않는 경우가 있다.
# 야생에 흔히 나오면 곤란하므로 전설과 같이 취급한다.
EXTRA_RESTRICTED = """
nihilego buzzwole pheromosa xurkitree celesteela kartana guzzlord
poipole naganadel stakataka blacephalon
great-tusk scream-tail brute-bonnet flutter-mane slither-wing sandy-shocks
roaring-moon walking-wake gouging-fire raging-bolt
iron-treads iron-bundle iron-hands iron-jugulis iron-moth iron-thorns
iron-valiant iron-leaves iron-boulder iron-crown
"""


def _move_desc(ident, got):
    """기술 설명. 한국어가 없으면 손으로 적어 둔 것을 쓴다.

    **9세대 기술에는 PokeAPI 에 한국어 줄이 없다.** 88개가 영어로,
    5개는 아예 빈 채로 나왔다. 저쪽에 한국어가 들어오면 위에서 이미
    한국어를 골랐으므로 자동으로 그쪽이 이긴다.

    **이 게임에서 효과가 다른 기술**(common/move_kr.OVERRIDE - 고양이돈받기 · 골드러시는 돈을 안 준다)은 한국어가
    있어도 그것을 쓴다.
    """
    if ident in MOVE_OVERRIDE:
        return MOVE_OVERRIDE[ident]
    if got and _has_hangul(got):
        return got
    return MOVE_KR.get(ident) or got or ""


def _removed_text(s):
    """9세대에서 빠진 기술에 붙은 '쓸 수 없다' 문장, 또는 자리만 채운 'Dummy Data' 인가."""
    t = " ".join((s or "").split())
    return (t.startswith("사용할 수 없는 기술") or "can’t be used" in t or "can't be used" in t
            or t == "Dummy Data")


def _has_hangul(s):
    return bool(re.search(r"[가-힣]", s or ""))


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def fetch(name):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if not os.path.exists(p) or os.path.getsize(p) == 0:
        sys.stderr.write("  받는 중: %s\n" % name)
        with urllib.request.urlopen(CSV_BASE + "/" + name, timeout=180) as r:
            data = r.read()
        with open(p, "wb") as f:
            f.write(data)
    return p


def rows(name):
    with io.open(fetch(name), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            yield r


# ---------------------------------------------------------------- 8·9세대 기술 효과
# **PokeAPI 의 move_meta.csv 에는 8·9세대 기술 대부분이 없다.** 줄이 없으면
# 흡수·반동·상태이상·능력 변화·급소·연속타가 통째로 빠져서, 원념의칼이 HP 를
# 안 빨고 웨이브태클이 반동이 없고 아머캐논이 방어가 안 떨어졌다(배울 수 있는
# 기술만 63개). 플래그(move_flag_map)도 같이 비어서 접촉·펀치도 몰랐다.
#
# 그 기술들만 Pokémon Showdown 의 기술 자료로 채운다. PokeAPI 에 줄이 있는
# 기술은 건드리지 않는다. Showdown 자료는 함수(onHit 같은 것)를 빼고 내려오므로
# 아래 칸으로 옮길 수 있는 효과만 들어온다 - 소금절이의 턴마다 데미지 같은
# 전용 동작은 엔진이 따로 해야 한다.
SHOWDOWN_MOVES = "https://play.pokemonshowdown.com/data/moves.json"
SD_STATUS = {"brn": "burn", "par": "paralysis", "psn": "poison", "tox": "poison",
             "slp": "sleep", "frz": "freeze"}
SD_STAT = {"atk": "atk", "def": "def", "spa": "spa", "spd": "spd", "spe": "spe",
           "accuracy": "acc", "evasion": "eva"}
# Showdown 플래그 이름 -> PokeAPI move_flags 이름. 나머지는 이름이 같다.
SD_FLAG = {"bypasssub": "authentic", "bullet": "ballistics", "nonsky": "non-sky-battle"}


# 손으로 고치는 기술 자료. PokeAPI 에 효과 표는 있는데 플래그가 통째로 빈 기술, 본가와 숫자가
# 다른 기술이다. Showdown 과 기계로 대조해서 찾았다 (1.9.2). **여기 안 적으면 도감을 다시
# 만들 때 되돌아간다** (server/data/pokedex.json 에도 같은 값을 넣어 두었다).
MOVE_FIXES = {
    # 시럽봄: 플래그가 비어 있어 방어를 뚫었고(protect) 방탄(ballistics)도 안 통했다. 스피드는
    # 맞는 순간이 아니라 턴 끝마다 3턴 동안 떨어진다 (common/attackfx 가 한다).
    "SYRUPBOMB": {"flags": ["ballistics", "mirror", "protect"], "stat": [], "statChance": 0},
    "TAKEHEART": {"pp": 15},
}


def showdown_moves():
    p = os.path.join(CACHE, "showdown_moves.json")
    if not os.path.exists(p) or os.path.getsize(p) == 0:
        os.makedirs(CACHE, exist_ok=True)
        sys.stderr.write("  받는 중: showdown moves.json\n")
        with urllib.request.urlopen(SHOWDOWN_MOVES, timeout=180) as r:
            data = r.read()
        with open(p, "wb") as f:
            f.write(data)
    with io.open(p, encoding="utf-8") as f:
        return json.load(f)


def _pct(frac):
    n, d = frac
    return int(round(100.0 * n / d)) if d else 0


def _boosts(b):
    return [[SD_STAT[k], int(v)] for k, v in sorted(b.items()) if k in SD_STAT and v]


def meta_from_showdown(v):
    """Showdown 기술 하나 -> move_meta 와 같은 꼴 (PokeAPI 규칙 그대로).

    확률 칸은 0 이 '늘', 양수가 '그 확률' 이다(battle.py). 공격하면서 자기
    능력이 늘 바뀌는 것(아머캐논)은 인파이트처럼 statSelf=True, statChance=100.
    """
    out = {"ail": None, "ailChance": 0, "stat": [], "statSelf": False,
           "statChance": 0, "drain": 0, "heal": 0, "crit": 0, "flinch": 0,
           "hits": [1, 1]}
    if v.get("drain"):
        out["drain"] = _pct(v["drain"])
    elif v.get("recoil"):
        out["drain"] = -_pct(v["recoil"])
    if v.get("heal"):
        out["heal"] = _pct(v["heal"])
    if v.get("willCrit"):
        out["crit"] = 6                        # PokeAPI 가 '반드시 급소' 에 쓰는 값
    elif v.get("critRatio"):
        out["crit"] = max(0, int(v["critRatio"]) - 1)
    mh = v.get("multihit")
    if isinstance(mh, int):
        out["hits"] = [mh, mh]
    elif isinstance(mh, list) and len(mh) == 2:
        out["hits"] = [int(mh[0]), int(mh[1])]
    secs = list(v.get("secondaries") or ([v["secondary"]] if v.get("secondary") else []))
    for sec in secs:
        ch = int(sec.get("chance") or 100)
        if sec.get("status") in SD_STATUS:
            out["ail"], out["ailChance"] = SD_STATUS[sec["status"]], ch
        vol = sec.get("volatileStatus")
        if vol == "flinch":
            out["flinch"] = ch
        elif vol == "confusion":
            out["ail"], out["ailChance"] = "confusion", ch
        if _boosts(sec.get("boosts") or {}):
            out["stat"], out["statSelf"], out["statChance"] = _boosts(sec["boosts"]), False, ch
        own = _boosts((sec.get("self") or {}).get("boosts") or {})
        if own:
            out["stat"], out["statSelf"], out["statChance"] = own, True, ch
    own = _boosts((v.get("self") or {}).get("boosts") or {})
    if own:
        out["stat"], out["statSelf"], out["statChance"] = own, True, 100
    return out


def secondary_from_showdown(v):
    """Showdown 기술 하나에 부가효과(secondary)가 있나 -> 도감의 sec.

    우격다짐이 위력을 1.3배로 올리고 지우는 것, 인분 · 은밀망토가 막는 것이 이것이다 (abilities.has_secondary).
    기술 자체의 효과(self)는 아니다 - 인파이트 · 용성군의 자기 능력 하락, 쑥쑥봄버의 씨뿌리기, 조이기류의 묶기.
    PokeAPI 자료로는 둘을 못 가른다: 인파이트도 파워업펀치도 '자기 능력 변화 100%' 로만 적혀 있다.
    빈 secondary({}, 암석액스 · 비검천중파)도 있는 것이다 - 쇼다운이 우격다짐을 받게 하려고 둔 것이다.
    """
    return v.get("secondary") is not None or bool(v.get("secondaries"))


def flags_from_showdown(v, known):
    out = set()
    for k in (v.get("flags") or {}):
        name = SD_FLAG.get(k, k)
        if name in known:
            out.add(name)
    return sorted(out)


def as_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- 본작업
# 능력 변화를 누구에게 거는가. 이걸 틀리면 자기를 강화하는 기술이
# 상대를 강화한다.
#
# 위력이 있는 기술은 PokeAPI 의 분류가 대상을 그대로 알려준다.
#   damage-raise  자기 자신에게 건다. 이름과 달리 '올린다' 는 뜻이 아니라
#                 '자기에게 건다' 는 뜻이다 - 인파이트(방어/특방 하락)와
#                 리프스톰(특공 하락)도 여기 들어간다.
#   damage-lower  상대에게 건다. 깨물어부수기, 막말내뱉기 같은 것들.
#
# 위력이 없는 변화기는 분류가 net-good-stats 하나로 뭉뚱그려져 있어서
# 울음소리(상대)와 칼춤(자기)이 구분되지 않는다. 대신 target 이 정확하다.
# 저주처럼 올리기와 내리기가 섞인 기술도 target 으로만 제대로 갈린다.
SELF_TARGETS = (5, 7, 13)          # 자신 / 자신이나 아군 / 자신과 아군


def _stat_self(move_row, m, meta_cat):
    cat = meta_cat.get(as_int(m.get("meta_category_id")), "")
    if as_int(move_row["power"]):
        return cat == "damage-raise"
    return as_int(move_row["target_id"]) in SELF_TARGETS


def build():
    restricted = set(norm(x) for x in EXTRA_RESTRICTED.split() if x.strip())

    # ---- 이름 ----
    kr_name, kr_genus, en_name = {}, {}, {}
    for r in rows("pokemon_species_names.csv"):
        sid, lang = as_int(r["pokemon_species_id"]), as_int(r["local_language_id"])
        if lang == KO:
            kr_name[sid] = r["name"]
            kr_genus[sid] = r.get("genus") or ""
        elif lang == EN:
            en_name[sid] = r["name"]

    # ---- 성장곡선 / 알그룹 / 타입 / 능력치 이름 ----
    growth = dict((as_int(r["id"]), GROWTH.get(r["identifier"], "medium"))
                  for r in rows("growth_rates.csv"))
    egg_ident = dict((as_int(r["id"]), r["identifier"]) for r in rows("egg_groups.csv"))
    egg_of = {}
    for r in rows("pokemon_egg_groups.csv"):
        egg_of.setdefault(as_int(r["species_id"]), []).append(
            egg_ident.get(as_int(r["egg_group_id"]), "?"))

    type_ident = dict((as_int(r["id"]), r["identifier"].upper())
                      for r in rows("types.csv") if as_int(r["id"]) < 10000)
    type_kr = {}
    for r in rows("type_names.csv"):
        if as_int(r["local_language_id"]) == KO:
            type_kr[as_int(r["type_id"])] = r["name"]

    # 타입 상성표: 공격타입 -> {방어타입: 배율}
    chart = {}
    for r in rows("type_efficacy.csv"):
        a, d = as_int(r["damage_type_id"]), as_int(r["target_type_id"])
        if a in type_ident and d in type_ident:
            chart.setdefault(type_ident[a], {})[type_ident[d]] = \
                as_int(r["damage_factor"]) / 100.0

    types_out = {}
    for tid, ident in type_ident.items():
        types_out[ident] = {"id": tid, "en": ident.title(),
                            "kr": type_kr.get(tid, ident.title()),
                            "eff": chart.get(ident, {})}

    # ---- 특성 ----
    abil_ident = dict((as_int(r["id"]), r["identifier"].upper().replace("-", ""))
                      for r in rows("abilities.csv"))
    abil_kr = {}
    for r in rows("ability_names.csv"):
        if as_int(r["local_language_id"]) == KO:
            abil_kr[as_int(r["ability_id"])] = r["name"]
    # 특성 설명. 본가에 실린 문구 그대로다. 여러 판에 실려 있으면 가장
    # 최근 것(version_group_id 가 큰 것)을 쓰고, 한국어가 없으면 영어.
    # 포켓몬 관리 창이 이걸 보여준다 - 이름만 있으면 무슨 특성인지 알 길이
    # 없다.
    abil_desc = {}
    abil_ver = {}
    for r in rows("ability_flavor_text.csv"):
        lang = as_int(r["language_id"])
        if lang not in (KO, EN):
            continue
        aid = as_int(r["ability_id"])
        key = (1 if lang == KO else 0, as_int(r["version_group_id"]))
        if key > abil_ver.get(aid, (-1, -1)):
            abil_ver[aid] = key
            abil_desc[aid] = " ".join(r["flavor_text"].split())

    abil_out = {}
    for aid, ident in abil_ident.items():
        key = norm(ident)
        d = {"id": aid, "en": ident.title(),
             "kr": abil_kr.get(aid) or ABILITY_NAME.get(key) or ident.title()}   # 한국어 이름이 없으면 손으로 적은 것
        # **9세대 특성 47개에는 PokeAPI 에 한국어 줄이 아예 없다.**
        # 그대로 두면 영어가 화면에 나온다(찌리비의 풍력발전이 그랬다).
        # 손으로 적어 둔 것이 있으면 그걸 쓴다. 저쪽에 한국어가 들어오면
        # 위에서 이미 한국어를 골랐으므로 자동으로 그쪽이 이긴다.
        got = abil_desc.get(aid)
        if got and not _has_hangul(got):
            got = ABILITY_KR.get(key) or got
        elif not got:
            got = ABILITY_KR.get(key)
        # 이 게임에서 효과가 본가 설명과 다른 특성 (발광 - common/ability_kr.OVERRIDE)
        got = ABILITY_OVERRIDE.get(key) or got
        if got:
            d["desc"] = got
        abil_out[ident] = d

    # ---- 기술 ----
    dmg_class = dict((as_int(r["id"]), r["identifier"])
                     for r in rows("move_damage_classes.csv"))
    move_kr = {}
    for r in rows("move_names.csv"):
        if as_int(r["local_language_id"]) == KO:
            move_kr[as_int(r["move_id"])] = r["name"]

    # 기술 설명. **본가에 실제로 나오는 문장**을 그대로 쓴다
    # (move_flavor_text.csv 는 각 판에 실린 설명문이다).
    #
    # 같은 기술이라도 판마다 문장이 조금씩 달라서 **가장 최근 판**을 고른다.
    # 한국어는 6세대(X·Y)부터 있고, 소드·실드까지 826개가 있다. 그 뒤에
    # 나온 기술(레전드 아르세우스·9세대)은 한국어가 아직 없어서 영어로
    # 대신한다 - 빈칸으로 두는 것보다는 낫다.
    #
    # **스칼렛·바이올렛에서 빠진 기술은 그 판의 문장이 "사용할 수 없는 기술입니다" 다.**
    # 이 게임에서는 쓸 수 있는 기술이라 그 문장을 고르면 안 된다 - 146개가 그렇게
    # 나와서 멀쩡한 태권당수·거품까지 못 쓰는 기술로 보였다. 그 문장은 맨 뒤로 민다.
    move_desc = {}
    for r in rows("move_flavor_text.csv"):
        # 이 표만 칸 이름이 language_id 다 (다른 표는 local_language_id).
        lang = as_int(r["language_id"])
        if lang not in (KO, EN):
            continue
        mid, vg = as_int(r["move_id"]), as_int(r["version_group_id"])
        removed = _removed_text(r["flavor_text"])
        # (한국어인가, 빠진 기술 문장이 아닌가, 판 번호) 로 견준다. 한국어면 무조건
        # 영어를 이긴다. 한국어가 그 문장뿐인 것(Z기술의 특수 쪽)은 그대로 둔다 -
        # 이 게임에서도 실제로 못 쓰는 기술이다.
        rank = (1 if lang == KO else 0, 0 if removed else 1, vg)
        if mid not in move_desc or rank > move_desc[mid][0]:
            # 게임 글상자에 맞춘 줄바꿈이라 화면에서는 방해만 된다.
            move_desc[mid] = (rank, " ".join(r["flavor_text"].split()))
    # 기술 효과 (상태이상, 능력변화, 흡수, 풀죽음, 연속타)
    ailment = dict((as_int(r["id"]), r["identifier"])
                   for r in rows("move_meta_ailments.csv"))
    meta = dict((as_int(r["move_id"]), r) for r in rows("move_meta.csv"))
    meta_cat = dict((as_int(r["id"]), r["identifier"])
                    for r in rows("move_meta_categories.csv"))
    stat_change = {}
    for r in rows("move_meta_stat_changes.csv"):
        st = MOVE_STAT_ID.get(as_int(r["stat_id"]))
        if st:
            stat_change.setdefault(as_int(r["move_id"]), []).append(
                [st, as_int(r["change"])])

    # 기술 플래그. 연출을 고르는 데 쓴다.
    #   contact 접촉 -> 달려들어 때린다 / ballistics 탄환 -> 둥근 것이 날아간다
    #   sound 소리 -> 음파가 퍼진다 / powder 가루 -> 흩날린다 / pulse 파동 -> 고리가 퍼진다
    flag_name = dict((as_int(r["id"]), r["identifier"])
                     for r in rows("move_flags.csv"))
    move_flags = {}
    for r in rows("move_flag_map.csv"):
        f = flag_name.get(as_int(r["move_flag_id"]))
        if f:
            move_flags.setdefault(as_int(r["move_id"]), []).append(f)

    known_flags = set(flag_name.values())
    sd_moves = showdown_moves()
    filled = []

    move_ident, move_out = {}, {}
    for r in rows("moves.csv"):
        mid = as_int(r["id"])
        if mid >= 10000:
            continue
        ident = r["identifier"].upper().replace("-", "")
        move_ident[mid] = ident
        move_out[ident] = {
            "id": mid, "en": r["identifier"].replace("-", " ").title(),
            "kr": move_kr.get(mid, ident.title()),
            "type": type_ident.get(as_int(r["type_id"]), "NORMAL"),
            "cat": dmg_class.get(as_int(r["damage_class_id"]), "status"),
            "power": as_int(r["power"]), "acc": as_int(r["accuracy"]),
            "pp": as_int(r["pp"]), "pri": as_int(r["priority"]),
            "eff": as_int(r["effect_chance"]),
            "target": as_int(r["target_id"]),
            "flags": sorted(move_flags.get(mid, [])),
            "desc": _move_desc(ident, (move_desc.get(mid) or (None, ""))[1]),
        }
        m = meta.get(mid)
        if m:
            ail = ailment.get(as_int(m.get("meta_ailment_id")), "none")
            move_out[ident].update({
                "ail": None if ail in ("none", "unknown") else ail,
                "ailChance": as_int(m.get("ailment_chance")),
                "stat": stat_change.get(mid, []),
                "statSelf": _stat_self(r, m, meta_cat),
                "statChance": as_int(m.get("stat_chance")),
                "drain": as_int(m.get("drain")),       # 양수=흡수, 음수=반동
                "heal": as_int(m.get("healing")),
                "crit": as_int(m.get("crit_rate")),
                "flinch": as_int(m.get("flinch_chance")),
                "hits": [as_int(m.get("min_hits"), 1) or 1,
                         as_int(m.get("max_hits"), 1) or 1],
            })
        else:
            sd = sd_moves.get(ident.lower())
            # 공격기만 채운다. 변화기(꼬리자르기·설경 ...)는 statusmoves 가
            # 기술마다 따로 처리해서, 여기서 능력 변화를 또 넣으면 두 번 걸린다.
            if sd and move_out[ident]["cat"] != "status":
                move_out[ident].update(meta_from_showdown(sd))
                filled.append(ident)
            # 플래그도 효과 표가 없는 기술만. 원래 플래그가 없는 옛 기술
            # (튀어오르기 같은 것)까지 바꾸면 안 된다.
            if sd and not move_out[ident]["flags"]:
                move_out[ident]["flags"] = flags_from_showdown(sd, known_flags)
        # 부가효과가 있나 (우격다짐 · 인분 · 은밀망토). 공격기에만 적는다 - 효과 표가 있든 없든 쇼다운에서 본다.
        sd = sd_moves.get(ident.lower())
        if sd and move_out[ident]["cat"] != "status":
            move_out[ident]["sec"] = secondary_from_showdown(sd)
            if sd.get("hasSheerForceBoost"):
                # 부가효과가 없는데 우격다짐이 위력만 올린다 (일렉트릭샷 · 지휘). 지울 것이 없고 생명의구슬 반동도 든다.
                move_out[ident]["sfBoost"] = True

    for ident, fix in MOVE_FIXES.items():
        if ident in move_out:
            move_out[ident].update(fix)

    sys.stderr.write("  PokeAPI 에 효과가 없어 Showdown 으로 채운 공격기: %d개\n" % len(filled))

    # ---- 종 기본 ----
    species_row = {}
    for r in rows("pokemon_species.csv"):
        sid = as_int(r["id"])
        if 1 <= sid <= MAX_DEX:
            species_row[sid] = r

    # 기본 폼만 (메가/리전폼 제외)
    poke_of_species, poke_row = {}, {}
    for r in rows("pokemon.csv"):
        sid = as_int(r["species_id"])
        if sid in species_row and r.get("is_default") == "1":
            pid = as_int(r["id"])
            poke_of_species[sid] = pid
            poke_row[pid] = r
    pid_to_sid = dict((v, k) for k, v in poke_of_species.items())

    # ---- 타입/능력치/특성 ----
    ptypes, pstats, pevs, pabil = {}, {}, {}, {}
    for r in rows("pokemon_types.csv"):
        pid = as_int(r["pokemon_id"])
        if pid in pid_to_sid:
            ptypes.setdefault(pid, []).append(
                (as_int(r["slot"]), type_ident.get(as_int(r["type_id"]), "NORMAL")))
    for r in rows("pokemon_stats.csv"):
        pid, st = as_int(r["pokemon_id"]), as_int(r["stat_id"])
        if pid in pid_to_sid and st in STAT_ID:
            pstats.setdefault(pid, {})[STAT_ID[st]] = as_int(r["base_stat"])
            pevs.setdefault(pid, {})[STAT_ID[st]] = as_int(r["effort"])
    for r in rows("pokemon_abilities.csv"):
        pid = as_int(r["pokemon_id"])
        if pid in pid_to_sid:
            pabil.setdefault(pid, []).append(
                (as_int(r["slot"]), abil_ident.get(as_int(r["ability_id"]), ""),
                 r["is_hidden"] == "1"))

    # ---- 레벨업 기술 (가장 최신 버전그룹 기준) ----
    sys.stderr.write("  레벨업 기술 집계 중 (파일이 큽니다)...\n")
    # **레벨 0 은 '진화하면서 배우는 기술' 이다.** 그동안 lv <= 0 으로
    # 통째로 버렸는데, 그래서 버터플이 바람일으키기를, 독침붕이
    # 더블니들을 영영 못 배웠다 (344종, 기술 491개).
    #
    # 최신 버전그룹에는 레벨 0 이 아예 없다. 요즘 판은 그걸 레벨 1 에
    # 합쳐 적기 때문이다. 그런데 레벨 1 을 다 주면 안 된다 - 갸라도스의
    # 레벨 1 에는 하이드로펌프가 있어서, 잉어킹이 진화하자마자 그걸
    # 들고 나온다. 그래서 **레벨 0 이 남아 있는 가장 최근 버전그룹**
    # (17~25, 5~7세대)에서 따로 모은다.
    #
    # **'가장 최근' 은 번호가 아니라 세대로 견준다.** PokeAPI 는 일본판 재발매
    # (red-green-japan 28, blue-japan 29)를 나중에 등록해서 번호가 세대 순이
    # 아니다. 번호만 보면 blue-japan(29)이 scarlet-violet(25)을 이겨서, 1세대
    # 151종만 1996년 적·녹·청 학습표를 썼다 (자속기가 40% 비어 있었다 -
    # 나시 0개, 갸라도스 1개). 세대를 먼저 보고, 같은 세대 안에서만 번호로 견준다.
    #
    # **legends-arceus 는 외전이라 표가 빈약하다** (기술 수가 적은 게임이다).
    # SV 에 없는 55종(토게키스·주뱃·알통몬·롱스톤 계열 등)은 이 표가 '가장
    # 최근' 이어서, 토게키스가 불새·파동탄·신속·원시의힘을 못 배웠다 (제보).
    # 그렇다고 본편 표로 갈아 끼우면 지금 배우던 기술(토게피의 문포스·
    # 드레인키스 같은 자속기)이 사라진다. 그래서 **그 종들만 가장 최근 본편
    # 표와 합친다** - 두 표에 다 있는 기술은 더 낮은 레벨을 쓴다. 어느
    # 레벨에서도 전보다 배울 수 있는 기술이 줄지 않는다.
    vg_gen = dict((as_int(r["id"]), as_int(r["generation_id"]))
                  for r in rows("version_groups.csv"))
    side_vg = set(as_int(r["id"]) for r in rows("version_groups.csv")
                  if r["identifier"] in SIDE_GAMES)

    def vg_rank(vg):
        return (vg_gen.get(vg, 0), vg)

    best_vg, tmp = {}, {}
    evo_vg, evo_tmp = {}, {}
    main_vg, main_tmp = {}, {}       # 외전을 뺀 것 중 가장 최근 (합칠 때 쓴다)
    for r in rows("pokemon_moves.csv"):
        if as_int(r["pokemon_move_method_id"]) != LEVEL_UP:
            continue
        pid = as_int(r["pokemon_id"])
        if pid not in pid_to_sid:
            continue
        vg, lv, mid = as_int(r["version_group_id"]), as_int(r["level"]), as_int(r["move_id"])
        if mid not in move_ident:
            continue
        if lv == 0:
            if vg_rank(vg) > evo_vg.get(pid, (-1, -1)):
                evo_vg[pid] = vg_rank(vg)
                evo_tmp[pid] = []
            if vg_rank(vg) == evo_vg[pid]:
                evo_tmp[pid].append(move_ident[mid])
            continue
        if lv < 0:
            continue
        if vg_rank(vg) > best_vg.get(pid, (-1, -1)):
            best_vg[pid] = vg_rank(vg)
            tmp[pid] = []
        if vg_rank(vg) == best_vg[pid]:
            tmp[pid].append((lv, move_ident[mid]))
        if vg not in side_vg:
            if vg_rank(vg) > main_vg.get(pid, (-1, -1)):
                main_vg[pid] = vg_rank(vg)
                main_tmp[pid] = []
            if vg_rank(vg) == main_vg[pid]:
                main_tmp[pid].append((lv, move_ident[mid]))
    for pid in tmp:
        if best_vg[pid][1] in side_vg and main_tmp.get(pid):
            low = {}
            for lv, mv in tmp[pid] + main_tmp[pid]:
                low[mv] = min(lv, low.get(mv, lv))
            tmp[pid] = [(lv, mv) for mv, lv in low.items()]
    lvmoves = {}
    for pid in set(tmp) | set(evo_tmp):
        seen, out = set(), []
        # 진화하며 배우는 것을 앞에 둔다. 레벨 0 이라 정렬해도 맨 앞이다.
        for mv in evo_tmp.get(pid, []):
            if mv not in seen:
                seen.add(mv)
                out.append([0, mv])
        for lv, mv in sorted(tmp.get(pid, [])):
            if mv not in seen:
                seen.add(mv)
                out.append([lv, mv])
        lvmoves[pid] = out

    # 위의 EXTRA_LEVEL_MOVES 를 얹는다. 이미 배우는 기술이면 건드리지 않는다.
    for sid, extra in EXTRA_LEVEL_MOVES.items():
        pid = poke_of_species.get(sid)
        if pid is None:
            continue
        out = lvmoves.setdefault(pid, [])
        have = set(mv for _lv, mv in out)
        for lv, mv in extra:
            if mv not in have:
                out.append([lv, mv])
        out.sort(key=lambda x: x[0])     # 진화기(레벨 0)는 그대로 맨 앞

    # ---- 진화 ----
    # CSV 에는 '어떤 종으로 진화하는가' 만 있고 '무엇에서' 는 없다.
    # 출발종은 pokemon_species.csv 의 evolves_from_species_id 로 이어 붙인다.
    item_ident = dict((as_int(r["id"]), norm(r["identifier"]))
                      for r in rows("items.csv"))
    move_ident = dict((as_int(r["id"]), norm(r["identifier"]))
                      for r in rows("moves.csv"))
    type_ident = dict((as_int(r["id"]), norm(r["identifier"]))
                      for r in rows("types.csv"))
    evo_from, evo_of = load_evolutions(species_row, item_ident, move_ident,
                                       type_ident)

    # ---- 조립 ----
    species = []
    for sid in sorted(species_row):
        r = species_row[sid]
        pid = poke_of_species.get(sid)
        if not pid:
            continue
        ident = r["identifier"]
        internal = norm(ident)
        gender_rate = as_int(r["gender_rate"], -1)
        legendary = (r["is_legendary"] == "1" or r["is_mythical"] == "1"
                     or internal in restricted)

        abils = sorted(pabil.get(pid, []))
        species.append({
            "num": sid,
            "internal": internal,
            "en": en_name.get(sid, ident.title()),
            "kr": kr_name.get(sid) or en_name.get(sid, ident.title()),
            "kind": kr_genus.get(sid, ""),
            "gen": as_int(r["generation_id"]),
            "types": [t for _s, t in sorted(ptypes.get(pid, []))] or ["NORMAL"],
            "base": pstats.get(pid, {}),
            "ev": pevs.get(pid, {}),
            "femaleRatio": (None if gender_rate < 0 else GENDER_RATE_FIX.get(ident, gender_rate) / 8.0),
            "growth": growth.get(as_int(r["growth_rate_id"]), "medium"),
            "baseExp": as_int(poke_row[pid].get("base_experience"), 0),
            "catch": as_int(r["capture_rate"], 45),
            "happiness": as_int(r["base_happiness"], 70),
            "abil": [a for _s, a, h in abils if not h and a],
            "hidden": next((a for _s, a, h in abils if h and a), None),
            "moves": lvmoves.get(pid, []),
            "egg": egg_of.get(sid, []),
            "isBaby": r["is_baby"] == "1",
            "prevo": as_int(r["evolves_from_species_id"], 0) or None,
            "evo": evo_from.get(sid, []),
            "height": as_int(poke_row[pid].get("height")) / 10.0,
            # 몸무게(kg). 안다리걸기·풀묶기·헤비봄버·히트스탬프가 쓴다.
            # "weight" 는 아래 annotate 가 **야생 등장 가중치**로 덮어쓴다 (이름이 겹친다).
            "kg": as_int(poke_row[pid].get("weight")) / 10.0,
            "legendary": legendary,
        })

    annotate(species, evo_of)
    return {
        "version": 2,
        "source": "PokeAPI (정석 데이터)",
        "counts": {"species": len(species), "moves": len(move_out),
                   "abilities": len(abil_out), "types": len(types_out)},
        "types": types_out, "abilities": abil_out, "moves": move_out,
        "species": species,
    }


# ---------------------------------------------------------------- 진화
# 폼 번호. pokemon.csv 에서 10000 이상은 리전폼/메가/거다이맥스다.
FORM_BASE = 10000

# 교환 진화는 이 게임에 교환이 없으니 도구 사용으로 바꾼다.
# 지닌 물건이 있는 교환진화는 그 물건을 그대로 쓰고,
# 조건 없는 순수 교환은 '연결의끈' 으로 통일한다. (본가 9세대와 같은 방식)
TRADE_ITEM = "LINKINGCORD"

# 이 게임이 실제로 처리할 수 있는 방식
MODE_LEVEL = "level"     # 레벨업
MODE_STONE = "stone"     # 도구 사용
MODE_FRIEND = "friend"   # 친밀도
MODE_SPECIAL = "special"  # 아직 못 하는 것 (자료는 남겨둔다)


def _canonical(r):
    """지금 세대에서 유효한 진화 규칙 행인지.

    is_default 가 0 인 행은 폐지된 옛 세대 규칙이다. 이걸 안 거르면
    리피아가 '이끼바위 옆에서 레벨업'(4~7세대) 으로 남아서, 리프의돌로
    진화하는 지금 규칙을 못 쓴다.

    base_form/evolved_form 이 10000 이상이면 리전폼이다. 이 게임은
    기본 폼만 다루므로 건너뛴다.
    """
    if r["is_default"] != "1":
        return False
    if as_int(r["base_form_id"]) >= FORM_BASE:
        return False
    if as_int(r["evolved_form_id"]) >= FORM_BASE:
        return False
    return True


def _branch(r, trigger, item_ident, move_ident, type_ident):
    """진화 규칙 한 줄 -> 게임이 읽을 수 있는 dict."""
    trig = trigger.get(as_int(r["evolution_trigger_id"]), "?")
    lvl = as_int(r["minimum_level"], 0)
    happy = as_int(r["minimum_happiness"], 0)
    titem = as_int(r["trigger_item_id"], 0)
    hitem = as_int(r["held_item_id"], 0)
    km = as_int(r["known_move_id"], 0)
    kt = as_int(r["known_move_type_id"], 0)

    d = {"trigger": trig}
    if trig == "use-item" and titem:
        d["mode"] = MODE_STONE
        d["item"] = item_ident.get(titem, "")
    elif trig == "trade":
        # 교환 -> 도구 사용으로 대체
        d["mode"] = MODE_STONE
        d["item"] = item_ident.get(hitem, TRADE_ITEM) if hitem else TRADE_ITEM
        d["wasTrade"] = True
    elif trig in ("level-up", "other") and happy:
        d["mode"] = MODE_FRIEND
        d["happiness"] = happy
    elif trig in ("level-up", "other") and lvl:
        d["mode"] = MODE_LEVEL
        d["level"] = lvl
    elif trig in ("level-up", "other") and (km or kt):
        # '특정 기술을 알고 레벨업'. 레벨 조건이 따로 없어서 예전에는
        # special 로 떨어졌고, 그러면 아무도 판정하지 않아 영영 진화하지
        # 못했다. 기술은 우리가 확인할 수 있으므로 레벨업 진화로 다룬다.
        d["mode"] = MODE_LEVEL
        d["level"] = 1
    elif trig in ("level-up", "other") and hitem:
        # '무엇을 들고 레벨업'. 이 게임에는 지닌 물건이 없다. 교환진화를
        # 도구 사용으로 대체한 것과 같은 방식으로, 그 물건을 쓰면 되게 한다.
        d["mode"] = MODE_STONE
        d["item"] = item_ident.get(hitem, TRADE_ITEM)
        d["wasHeld"] = True
    else:
        # 여기 남는 것들은 이 게임에 없는 장치가 필요하다 - 기술을 몇 번
        # 썼는지, 특정 종을 몇 마리 쓰러뜨렸는지, 기기를 돌렸는지 같은 것들.
        # 그대로 두면 그 종은 영영 진화하지 못하므로, 재현할 수 없는 조건은
        # 교환과 마찬가지로 '연결의끈' 으로 대신한다.
        d["mode"] = MODE_STONE
        d["item"] = TRADE_ITEM
        d["wasSpecial"] = trig

    # 부가 조건. 게임이 확인할 수 있는 것만 옮긴다.
    if lvl and d["mode"] != MODE_LEVEL:
        d["level"] = lvl
    if r["time_of_day"]:
        d["time"] = r["time_of_day"]          # day | night | dusk
    g = as_int(r["gender_id"], 0)
    if g:
        d["gender"] = "F" if g == 1 else "M"  # 1 암컷 / 2 수컷
    rel = (r["relative_physical_stats"] or "").strip()
    if rel != "":
        d["stats"] = as_int(rel)              # 1 공>방 / -1 공<방 / 0 같음
    if hitem and trig != "trade":
        d["held"] = item_ident.get(hitem, "")
    if km:
        d["move"] = move_ident.get(km, "")
    if kt:
        d["moveType"] = type_ident.get(kt, "")   # 번호 말고 이름으로 남긴다
    return d


# 본가에서 **버전이나 개체로** 갈리는 진화. PokeAPI 에는 두 갈래의 조건이 똑같이 적혀 있어서
# (레벨만 같다) 먼저 보는 쪽만 늘 됐다 - 코스모움은 늘 솔가레오, 개무소는 늘 실쿤 (게시판 #370).
# 이 게임에는 버전이 없으니 썬/문은 낮/밤으로, 성격값(개체)은 개체 번호로 가른다 (evolution._cond_ok).
SPLIT_EVO = {
    "SOLGALEO": {"time": "day"},
    "LUNALA": {"time": "night"},
    "SILCOON": {"split": 0},
    "CASCOON": {"split": 1},
}


def load_evolutions(species_row, item_ident, move_ident, type_ident):
    """진화표를 두 방향으로 만든다.

        evo_from : {출발종 num: [분기, ...]}   -> species["evo"]
        evo_of   : {도착종 num: 분기}          -> annotate() 의 minLevel 계산용

    출발종은 evolves_from_species_id 로만 알 수 있다. 진화표 자체에는
    '누가' 진화하는지가 안 적혀 있고 '누구로' 만 적혀 있기 때문이다.
    """
    trigger = dict((as_int(r["id"]), r["identifier"])
                   for r in rows("evolution_triggers.csv"))
    evo_from = {}
    evo_of = {}
    for r in rows("pokemon_evolution.csv"):
        if not _canonical(r):
            continue
        sid = as_int(r["evolved_species_id"])
        srow = species_row.get(sid)
        if srow is None:
            continue
        src = as_int(srow["evolves_from_species_id"], 0)
        if not src or src not in species_row:
            continue
        d = _branch(r, trigger, item_ident, move_ident, type_ident)
        d["to"] = norm(srow["identifier"])
        d["toNum"] = sid
        d.update(SPLIT_EVO.get(d["to"], {}))
        evo_from.setdefault(src, []).append(d)
        if sid not in evo_of:
            evo_of[sid] = d
    for lst in evo_from.values():
        lst.sort(key=lambda x: (x.get("level", 99), x["toNum"]))
    return evo_from, evo_of


NONLEVEL_GAP = 16
MAX_MIN_LEVEL = 55


def annotate(species, evo_of):
    """진화 단계, 최소 등장 레벨, 야생 등장 가중치."""
    by = dict((s["num"], s) for s in species)

    def resolve(num, seen=None):
        s = by.get(num)
        if s is None:
            return 0, 1
        if "stage" in s:
            return s["stage"], s["minLevel"]
        seen = seen or set()
        if num in seen:
            s["stage"], s["minLevel"] = 0, 1
            return 0, 1
        seen.add(num)
        p = s.get("prevo")
        if not p or p not in by:
            s["stage"], s["minLevel"] = 0, 1
            return 0, 1
        pstage, plevel = resolve(p, seen)
        # 레벨이 적힌 진화면 그 레벨, 아니면(돌·친밀도·교환) 부모보다
        # 한참 뒤에 나오도록 벌려 둔다. 야생 등장 하한을 정하는 용도다.
        br = evo_of.get(num) or {}
        minlv = br.get("level", 0)
        lv = minlv if minlv else plevel + NONLEVEL_GAP
        lv = max(2, min(MAX_MIN_LEVEL, max(lv, plevel + 1)))
        s["stage"], s["minLevel"] = pstage + 1, lv
        return s["stage"], s["minLevel"]

    for s in species:
        resolve(s["num"])
    for s in species:
        s["spawnable"] = not s["legendary"]
        s["weight"] = max(3, s["catch"]) if s["spawnable"] else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--refresh", action="store_true", help="받아둔 CSV 를 다시 받는다")
    a = ap.parse_args()

    if a.refresh:
        for n in NEEDED:
            p = os.path.join(CACHE, n)
            if os.path.exists(p):
                os.remove(p)

    data = build()
    outdir = os.path.dirname(os.path.abspath(a.out))
    if outdir:
        os.makedirs(outdir, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))

    sp = data["species"]
    print("")
    print("포켓몬 %d  기술 %d  특성 %d  타입 %d"
          % (len(sp), len(data["moves"]), len(data["abilities"]), len(data["types"])))
    print("전설/환상/UB/패러독스: %d마리 (야생 제외)"
          % sum(1 for s in sp if s["legendary"]))
    print("야생 등장 가능: %d마리" % sum(1 for s in sp if s["spawnable"]))
    print("세대별: " + "  ".join(
        "%d세대 %d" % (g, sum(1 for s in sp if s["gen"] == g)) for g in range(1, 10)))


if __name__ == "__main__":
    main()
