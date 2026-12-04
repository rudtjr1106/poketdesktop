# -*- coding: utf-8 -*-
"""특성 — 배틀 안에서 무엇을 하는지.

## 켜는 판과 안 켜는 판

**Fighter.ability_on 이 True 인 판에서만** 여기 있는 것이 돈다. 지금은 관장
도전(trainer_battle)만 켠다. 야생·PvP 는 끈 채로 둔다 - 끄면 이 파일은
아무것도 하지 않고 난수도 안 쓰므로, 예전 판의 로그가 한 글자도 안
달라진다(common/test_held.py 의 요약값이 그걸 지킨다).

## 무엇을 넣었나

처음에는 날씨와 필드를 엔진에서 뺐다. 변화기 144개를 넣으면서(common/statusmoves.py)
날씨·필드가 생겼으므로, 날씨를 부르거나 날씨에 기대는 특성(가뭄·잔비·모래날림·
눈퍼뜨리기·쓱쓱·엽록소·모래숨기·선파워·고대활성 ...)도 이제 동작한다.
더블배틀에만 뜻이 있는 것은 뺐다. IMPLEMENTED 에 들어 있는 것만 동작한다.

## 규칙

  · 각 훅은 먼저 특성이 켜져 있는지 보고, 아니면 바로 돌아간다.
  · 틀깨기(MOLDBREAKER 류)를 쓰는 쪽이 때릴 때는 **맞는 쪽의 방어 특성**을
    무시한다. 무시할 수 없는 것(스펙터가드·프리즘아머·메탈프로텍트)은 따로 둔다.
  · 특성이 발동하면 {"t": "ability"} 이벤트를 먼저 낸다. 화면이 "[갸라도스의
    위협]" 처럼 띄운다.
"""
from . import illusion as IL
from . import movecalc as MC

MOLD_BREAKERS = {"MOLDBREAKER", "TERAVOLT", "TURBOBLAZE"}

# 틀깨기로 무시되는 방어 특성
IGNORABLE = {
    "LEVITATE", "FLASHFIRE", "WATERABSORB", "VOLTABSORB", "LIGHTNINGROD", "STORMDRAIN",
    "MOTORDRIVE", "SAPSIPPER", "DRYSKIN", "EARTHEATER", "WELLBAKEDBODY", "WINDRIDER",
    "BULLETPROOF", "SOUNDPROOF", "OVERCOAT", "WONDERGUARD", "GOODASGOLD", "THICKFAT",
    "HEATPROOF", "WATERBUBBLE", "PURIFYINGSALT", "FILTER", "SOLIDROCK", "MULTISCALE",
    "FLUFFY", "ICESCALES", "PUNKROCK", "FURCOAT", "MARVELSCALE", "STURDY", "DISGUISE",
    "BATTLEARMOR", "SHELLARMOR", "CLEARBODY", "WHITESMOKE", "HYPERCUTTER", "BIGPECKS",
    "KEENEYE", "CONTRARY", "SIMPLE", "UNAWARE", "LIMBER", "INSOMNIA", "VITALSPIRIT",
    "IMMUNITY", "WATERVEIL", "MAGMAARMOR", "INNERFOCUS", "SHIELDDUST", "WONDERSKIN",
    "SWEETVEIL", "PASTELVEIL", "THERMALEXCHANGE", "MINDSEYE",
    "EELEVATE", "ICEFACE", "TERASHIFT", "FLOWERGIFT", "TABLETSOFRUIN", "VESSELOFRUIN",
    "AURAGUARD",
}

# 화학변화가스로도 안 꺼지는 것 (폼이 걸려 있는 특성)
UNSUPPRESSABLE = {"NEUTRALIZINGGAS", "MULTITYPE", "STANCECHANGE", "SCHOOLING", "COMATOSE",
                  "SHIELDSDOWN", "DISGUISE", "RKSSYSTEM", "BATTLEBOND", "POWERCONSTRUCT",
                  "ICEFACE", "GULPMISSILE", "ZEROTOHERO", "COMMANDER", "ZENMODE", "TERASHIFT"}

# 배틀 중에 모습이 바뀌는 종: (종, 폼) -> 달라지는 종족값·타입. 체력은 그대로다.
# 지금 폼은 Fighter.cond["form"] 에 적는다 (물러나면 풀리고, 나올 때 다시 정한다).
FORMS = {
    ("MINIOR", "core"): {"base": {"atk": 100, "def": 60, "spa": 100, "spd": 60, "spe": 120},
                         "kr": "코어폼"},
    ("WISHIWASHI", "school"): {"base": {"atk": 140, "def": 130, "spa": 140, "spd": 135, "spe": 30},
                               "kr": "군집의 모습"},
    ("DARMANITAN", "zen"): {"base": {"atk": 30, "def": 105, "spa": 140, "spd": 105, "spe": 55},
                            "types": ["FIRE", "PSYCHIC"], "kr": "달마모드"},
    ("PALAFIN", "hero"): {"base": {"atk": 160, "def": 97, "spa": 106, "spd": 87, "spe": 100},
                          "kr": "마이티폼"},
    # 1.13: 유대변화(쓰러뜨리면)·스웜체인지(체력 절반 이하, 체력도 늘어난다)
    ("GRENINJA", "ash"): {"base": {"atk": 145, "def": 67, "spa": 153, "spd": 71, "spe": 132},
                          "kr": "지우개굴닌자"},
    ("ZYGARDE", "complete"): {"base": {"atk": 100, "def": 121, "spa": 91, "spd": 95, "spe": 85},
                              "hp": 216, "kr": "퍼펙트폼"},
    ("EISCUE", "noice"): {"base": {"def": 70, "spd": 50, "spe": 130}, "kr": "나이스페이스"},
    ("TERAPAGOS", "terastal"): {"base": {"atk": 95, "def": 110, "spa": 105, "spd": 110, "spe": 85},
                                "kr": "테라스탈폼"},
    ("CASTFORM", "sunny"): {"types": ["FIRE"], "kr": "태양의 모습"},
    ("CASTFORM", "rainy"): {"types": ["WATER"], "kr": "빗방울의 모습"},
    ("CASTFORM", "snowy"): {"types": ["ICE"], "kr": "설운의 모습"},
    # 옛노래로 바뀐다 (특성이 아니라 기술이다 - attackfx.after_attack)
    ("MELOETTA", "pirouette"): {"base": {"atk": 128, "def": 90, "spa": 77, "spd": 77, "spe": 128},
                                "types": ["NORMAL", "FIGHTING"], "kr": "스텝폼"},
}
# 재앙 시리즈: (깎이는 능력치). 자신을 뺀 모두에게 통한다 - 1:1 이라 상대에게.
RUIN = {"SWORDOFRUIN": "def", "BEADSOFRUIN": "spd", "TABLETSOFRUIN": "atk", "VESSELOFRUIN": "spa"}
AURA = {"FAIRYAURA": "FAIRY", "DARKAURA": "DARK"}
# 등장했을 때 한마디만 하는 것 (효과는 다른 자리에서 늘 걸려 있다)
ENTRY_SAY = {
    "NEUTRALIZINGGAS": "주위에 화학변화가스가 가득 찼다!",
    "FAIRYAURA": "%s 은(는) 페어리오라를 발산하고 있다!",
    "DARKAURA": "%s 은(는) 다크오라를 발산하고 있다!",
    "AURABREAK": "%s 은(는) 모든 오라를 제압한다!",
    "SWORDOFRUIN": "%s 의 재앙의검으로 주위의 방어가 약해졌다!",
    "BEADSOFRUIN": "%s 의 재앙의구슬로 주위의 특수방어가 약해졌다!",
    "TABLETSOFRUIN": "%s 의 재앙의목간으로 주위의 공격이 약해졌다!",
    "VESSELOFRUIN": "%s 의 재앙의그릇으로 주위의 특수공격이 약해졌다!",
    "DELTASTREAM": "수수께끼의 난기류가 비행 포켓몬을 지킨다!",
    # 원시회귀 (1.13). 나와 있는 동안만 강한 비·강한 햇살 (strong_weather)
    "PRIMORDIALSEA": "강한 비가 내리기 시작했다!",
    "DESOLATELAND": "햇살이 아주 강해졌다!",
    "MEGASOL": "%s 의 머리 위에만 강한 햇살이 내리쬔다!",
}
# 메모리 (AR시스템). 지금 도구 목록에는 없지만 들어오면 그대로 통한다.
MEMORY_TYPE = {"FIREMEMORY": "FIRE", "WATERMEMORY": "WATER", "ELECTRICMEMORY": "ELECTRIC",
               "GRASSMEMORY": "GRASS", "ICEMEMORY": "ICE", "FIGHTINGMEMORY": "FIGHTING",
               "POISONMEMORY": "POISON", "GROUNDMEMORY": "GROUND", "FLYINGMEMORY": "FLYING",
               "PSYCHICMEMORY": "PSYCHIC", "BUGMEMORY": "BUG", "ROCKMEMORY": "ROCK",
               "GHOSTMEMORY": "GHOST", "DRAGONMEMORY": "DRAGON", "DARKMEMORY": "DARK",
               "STEELMEMORY": "STEEL", "FAIRYMEMORY": "FAIRY"}

# 트레이스로 못 베끼는 것
UNTRACEABLE = {"TRACE", "MULTITYPE", "STANCECHANGE", "SCHOOLING", "COMATOSE", "SHIELDSDOWN",
               "DISGUISE", "RKSSYSTEM", "BATTLEBOND", "POWERCONSTRUCT", "ICEFACE",
               "GULPMISSILE", "NEUTRALIZINGGAS", "HUNGERSWITCH", "ZEROTOHERO", "COMMANDER",
               "PROTOSYNTHESIS", "QUARKDRIVE", "WONDERGUARD", "IMPOSTER", "ILLUSION",
               "FLOWERGIFT", "FORECAST", "ZENMODE", "RECEIVER", "POWEROFALCHEMY"}

# 도감의 기술 flags 에 없는 구분 (9세대 기준)
SLICING = {"AERIALACE", "AIRCUTTER", "AIRSLASH", "AQUACUTTER", "BEHEMOTHBLADE", "BITTERBLADE",
           "CEASELESSEDGE", "CROSSPOISON", "CUT", "FURYCUTTER", "KOWTOWCLEAVE", "LEAFBLADE",
           "MIGHTYCLEAVE", "NIGHTSLASH", "POPULATIONBOMB", "PSYBLADE", "PSYCHOCUT", "RAZORLEAF",
           "RAZORSHELL", "SACREDSWORD", "SECRETSWORD", "SLASH", "SOLARBLADE", "STONEAXE",
           "TACHYONCUTTER", "XSCISSOR"}
WIND = {"AEROBLAST", "AIRCUTTER", "BLEAKWINDSTORM", "BLIZZARD", "FAIRYWIND", "GUST", "HEATWAVE", "HURRICANE",
        "ICYWIND", "PETALBLIZZARD", "SANDSEARSTORM", "SANDSTORM", "SPRINGTIDESTORM", "TAILWIND",
        "TWISTER", "WHIRLWIND", "WILDBOLTSTORM"}

ATE = {"PIXILATE": "FAIRY", "AERILATE": "FLYING", "REFRIGERATE": "ICE", "GALVANIZE": "ELECTRIC",
       "DRAGONIZE": "DRAGON"}
PINCH = {"BLAZE": "FIRE", "TORRENT": "WATER", "OVERGROW": "GRASS", "SWARM": "BUG"}
TYPE_BOOST = {"STEELWORKER": ("STEEL", 1.5), "STEELYSPIRIT": ("STEEL", 1.5),
              "TRANSISTOR": ("ELECTRIC", 1.3), "DRAGONSMAW": ("DRAGON", 1.5),
              "ROCKYPAYLOAD": ("ROCK", 1.5), "WATERBUBBLE": ("WATER", 2.0),
              "FIREMANE": ("FIRE", 1.5)}
FLAG_BOOST = {"IRONFIST": ("punch", 1.2), "STRONGJAW": ("bite", 1.5),
              "MEGALAUNCHER": ("pulse", 1.5), "TOUGHCLAWS": ("contact", 1.3),
              "PUNKROCK": ("sound", 1.3)}

# (특성, 흡수하는 타입, 하는 일)
ABSORB = {
    "WATERABSORB": ("WATER", "heal"), "DRYSKIN": ("WATER", "heal"),
    "VOLTABSORB": ("ELECTRIC", "heal"), "EARTHEATER": ("GROUND", "heal"),
    "LIGHTNINGROD": ("ELECTRIC", ("spa", 1)), "STORMDRAIN": ("WATER", ("spa", 1)),
    "MOTORDRIVE": ("ELECTRIC", ("spe", 1)), "SAPSIPPER": ("GRASS", ("atk", 1)),
    "WELLBAKEDBODY": ("FIRE", ("def", 2)), "FLASHFIRE": ("FIRE", "flash"),
    "LEVITATE": ("GROUND", "immune"), "EELEVATE": ("GROUND", "immune"),
}
# 떠 있다 (땅 기술·압정·끈적끈적네트를 안 받는다)
LEVITATORS = ("LEVITATE", "EELEVATE")
STATUS_IMMUNE = {
    "LIMBER": {"paralysis"}, "INSOMNIA": {"sleep"}, "VITALSPIRIT": {"sleep"},
    "SWEETVEIL": {"sleep"}, "IMMUNITY": {"poison"}, "PASTELVEIL": {"poison"},
    "WATERVEIL": {"burn"}, "WATERBUBBLE": {"burn"}, "THERMALEXCHANGE": {"burn"},
    "MAGMAARMOR": {"freeze"},
    "COMATOSE": {"burn", "paralysis", "poison", "sleep", "freeze"},
    "PURIFYINGSALT": {"burn", "paralysis", "poison", "sleep", "freeze"},
}
BLOCK_DROPS = {"CLEARBODY": None, "WHITESMOKE": None, "FULLMETALBODY": None,
               "HYPERCUTTER": "atk", "BIGPECKS": "def", "KEENEYE": "acc",
               "MINDSEYE": "acc", "ILLUMINATE": "acc"}
INTIMIDATE_IMMUNE = {"CLEARBODY", "WHITESMOKE", "FULLMETALBODY", "HYPERCUTTER",
                     "INNERFOCUS", "OBLIVIOUS", "OWNTEMPO", "SCRAPPY"}

# 이쪽을 향한 선제 기술(우선도 1 이상)을 막는다.
PRIORITY_GUARD = {"DAZZLING", "QUEENLYMAJESTY", "ARMORTAIL"}
# 도망·교체를 막는다. (특성, 걸리는 타입) - None 이면 타입을 안 가린다.
TRAP_ABILITY = {"SHADOWTAG": None, "ARENATRAP": "GROUNDED", "MAGNETPULL": "STEEL"}
# 자폭 계열. 습기가 있으면 아무도 못 쓴다.
BOOM_MOVES = {"SELFDESTRUCT", "EXPLOSION", "MINDBLOWN", "MISTYEXPLOSION"}

IMPLEMENTED = (
    set(MOLD_BREAKERS) | set(ATE) | set(PINCH) | set(TYPE_BOOST) | set(FLAG_BOOST)
    | set(ABSORB) | set(STATUS_IMMUNE) | set(BLOCK_DROPS)
    | {"INTIMIDATE", "DOWNLOAD", "TRACE", "INTREPIDSWORD", "DAUNTLESSSHIELD", "PRESSURE",
       "UNNERVE", "SLOWSTART", "SUPREMEOVERLORD", "REGENERATOR", "NATURALCURE",
       "HUGEPOWER", "PUREPOWER", "GUTS", "HUSTLE", "GORILLATACTICS", "MARVELSCALE",
       "FURCOAT", "QUICKFEET", "UNBURDEN", "PRANKSTER", "GALEWINGS", "TRIAGE",
       "COMPOUNDEYES", "VICTORYSTAR", "NOGUARD", "WONDERSKIN", "UNAWARE",
       "SUPERLUCK", "BATTLEARMOR", "SHELLARMOR", "MERCILESS", "SNIPER",
       "NORMALIZE", "LIQUIDVOICE", "ADAPTABILITY", "PROTEAN", "LIBERO",
       "TECHNICIAN", "SHARPNESS", "RECKLESS", "SHEERFORCE", "TINTEDLENS", "ANALYTIC",
       "TOXICBOOST", "FLAREBOOST", "NEUROFORCE", "ELECTROMORPHOSIS", "WINDPOWER",
       "THICKFAT", "HEATPROOF", "PURIFYINGSALT", "FILTER", "SOLIDROCK", "PRISMARMOR",
       "MULTISCALE", "SHADOWSHIELD", "FLUFFY", "ICESCALES", "SCRAPPY", "AURAGUARD",
       "BULLETPROOF", "SOUNDPROOF", "OVERCOAT", "WONDERGUARD", "GOODASGOLD", "WINDRIDER",
       "STATIC", "FLAMEBODY", "POISONPOINT", "EFFECTSPORE", "ROUGHSKIN", "IRONBARBS",
       "GOOEY", "TANGLINGHAIR", "MUMMY", "LINGERINGAROMA", "POISONTOUCH", "STAMINA",
       "WEAKARMOR", "JUSTIFIED", "RATTLED", "WATERCOMPACTION", "STEAMENGINE",
       "ANGERPOINT", "COTTONDOWN", "BERSERK", "ANGERSHELL", "STURDY", "DISGUISE",
       "MOXIE", "CHILLINGNEIGH", "GRIMNEIGH", "BEASTBOOST", "SYNCHRONIZE", "EARLYBIRD",
       "CORROSION", "CONTRARY", "SIMPLE", "MIRRORARMOR", "DEFIANT", "COMPETITIVE",
       "SERENEGRACE", "SHIELDDUST", "INNERFOCUS", "STEADFAST", "STENCH", "SKILLLINK",
       "ROCKHEAD", "MAGICGUARD", "SPEEDBOOST", "POISONHEAL", "SHEDSKIN", "MOODY",
       "GUARDDOG", "OWNTEMPO", "OBLIVIOUS",
       # 날씨·필드 (statusmoves 가 부르거나 본다)
       "DROUGHT", "DRIZZLE", "SANDSTREAM", "SNOWWARNING", "ORICHALCUMPULSE", "HADRONENGINE",
       "ELECTRICSURGE", "GRASSYSURGE", "MISTYSURGE", "PSYCHICSURGE", "CLOUDNINE", "AIRLOCK",
       "SWIFTSWIM", "CHLOROPHYLL", "SANDRUSH", "SLUSHRUSH", "SOLARPOWER", "SANDFORCE",
       "SANDVEIL", "SNOWCLOAK", "RAINDISH", "ICEBODY", "DRYSKIN", "HYDRATION", "LEAFGUARD",
       "PROTOSYNTHESIS", "QUARKDRIVE",
       # 변화기와 맞물리는 것
       "MAGICBOUNCE", "INFILTRATOR", "SUCTIONCUPS", "STICKYHOLD", "AROMAVEIL",
       # 1.6.0 에서 채운 것들
       "TRUANT", "TOXICDEBRIS", "DEFEATIST", "RIVALRY", "STAKEOUT", "CUTECHARM",
       "CURSEDBODY", "TOXICCHAIN", "AFTERMATH", "INNARDSOUT", "SOULHEART",
       "BADDREAMS", "SANDSPIT", "SEEDSOWER", "COLORCHANGE", "LONGREACH",
       "GRASSPELT", "TANGLEDFEET", "DAMP", "KLUTZ", "RUNAWAY", "PERISHBODY",
       "SUPERSWEETSYRUP", "SCREENCLEANER", "FRISK", "FOREWARN", "ANTICIPATION",
       "LIQUIDOOZE", "STALL", "MYCELIUMMIGHT", "HEAVYMETAL", "LIGHTMETAL",
       "GLUTTONY", "CHEEKPOUCH", "RIPEN",
       # 1.8.1 뒤에 채운 것
       "POISONPUPPETEER",
       # 1.9.1: 킬가르도의 폼 바꾸기 (battle.Fighter.stance_ok / Battle._stance)
       "STANCECHANGE",
       # 1.9.2: 남아 있던 것 중 1:1 에서 뜻이 있는 것 전부
       "NEUTRALIZINGGAS", "UNSEENFIST", "PIERCINGDRILL", "PARENTALBOND", "OPPORTUNIST",
       "WANDERINGSPIRIT", "PICKPOCKET", "MAGICIAN", "HARVEST", "CUDCHEW", "SPICYSPRAY",
       "MEGASOL", "DELTASTREAM", "PRIMORDIALSEA", "DESOLATELAND", "IMPOSTER", "DANCER", "GULPMISSILE", "EMERGENCYEXIT", "WIMPOUT",
       "MULTITYPE", "RKSSYSTEM", "FORECAST", "FLOWERGIFT", "HUNGERSWITCH", "SHIELDSDOWN",
       "SCHOOLING", "ZENMODE", "ZEROTOHERO", "ICEFACE", "TERASHIFT", "AURABREAK",
       # 2.6.3: 일루전 - 파티의 마지막 포켓몬으로 둔갑해 나온다 (illusion_* · common/illusion.py, 게시판 #1135)
       "ILLUSION"}
    | set(PRIORITY_GUARD) | set(TRAP_ABILITY) | set(RUIN) | set(AURA))

# 1:1 배틀에서는 원작도 아무 일이 없는 특성 (같은 편이 있어야 하거나 배틀 밖의 것).
# 화면이 '이 판에서는 효과가 없다' 고 적을 수 있게 따로 둔다.
SINGLES_NOTHING = {"TELEPATHY", "HEALER", "PLUS", "MINUS", "FRIENDGUARD", "FLOWERVEIL", "SYMBIOSIS",
                   "HOSPITALITY", "POWERSPOT", "BATTERY", "RECEIVER", "POWEROFALCHEMY", "COSTAR",
                   "STALWART", "PROPELLERTAIL", "COMMANDER", "PICKUP", "HONEYGATHER", "BALLFETCH"}
# 일루전은 여기 있다가 빠졌다 (2.6.3, 게시판 #1135) - '1:1 에서는 원작도 아무 일 없다' 가 틀렸다. 본가도 1:1 에서
# 파티의 마지막 포켓몬으로 둔갑해 나온다. 이제 IMPLEMENTED 에 있다.

STAGE_STATS = ("atk", "def", "spa", "spd", "spe")

# 상대를 겨누는 기술의 target 값 (PokeAPI move-target). 자기에게 거는
# 충전(전기) 같은 기술이 상대의 축전에 빨려 들어가면 안 된다.
OPP_TARGETS = {6, 8, 9, 10, 11, 14}


# ---------------------------------------------------------------- 도우미
def on(f):
    # 위액을 맞으면 특성이 없는 것과 같다
    if not (f is not None and getattr(f, "ability_on", False) and f.ability
            and not (getattr(f, "cond", None) or {}).get("gastro")):
        return False
    # 화학변화가스: 맞은편이 뿜고 있으면 내 특성이 꺼진다 (폼이 걸린 특성은 그대로)
    r = getattr(f, "rival", None)
    if r is not None and r is not f and r.ability == "NEUTRALIZINGGAS" \
            and getattr(r, "ability_on", False) and r.hp > 0 \
            and not (getattr(r, "cond", None) or {}).get("gastro") \
            and f.ability not in UNSUPPRESSABLE:
        return False
    return True


def _weather(f):
    strong = strong_weather(f)
    if strong:
        return strong       # 강한 비 · 강한 햇살이 서 있으면 그 날씨 (statusmoves.weather 와 같게 - 11/23 #769)
    fl = getattr(f, "field", None)
    return None if fl is None or fl.suppressed else fl.weather


def _terrain(f):
    fl = getattr(f, "field", None)
    return fl.terrain if fl is not None else None


def _forced_grounded(f):
    """중력·뿌리박기·떨어뜨리기·검은철구: 부유여도 땅 기술을 맞는다 (statusmoves.forced_grounded 와 같다)."""
    fl = getattr(f, "field", None)
    c = getattr(f, "cond", None) or {}
    return bool((fl is not None and fl.room("gravity")) or c.get("ingrain") or c.get("smackdown")
                or f.held == "IRONBALL")


def has(f, *keys):
    return on(f) and f.ability in keys


def breaks(user):
    if user is not None and (getattr(user, "cond", None) or {}).get("breaker"):
        return True                 # 섀도레이·메테오드라이브·포톤가이저를 쓰는 동안
    return has(user, *MOLD_BREAKERS)


def guard(user, target):
    """맞는 쪽 특성. 때리는 쪽이 틀깨기면 무시할 수 있는 것은 None."""
    if not on(target):
        return None
    if breaks(user) and target.ability in IGNORABLE:
        return None
    return target.ability


def pop(bt, f, who, ev):
    # 한 번 드러난 특성은 화면에 계속 보여 준다 (상대 특성은 그 전까지 모른다)
    f.ab["shown"] = True
    ev.append({"t": "ability", "who": who, "ability": f.ability,
               "abilityKr": bt.dex.ability_name(f.ability),
               "text": "[%s의 %s]" % (f.name, bt.dex.ability_name(f.ability))})


def other(bt, who):
    return (bt.foe, "foe") if who == "me" else (bt.me, "me")


def flags(move):
    return set(move.get("flags") or [])


def is_contact(move, user=None):
    """접촉하는 기술인가. **원격**은 무엇을 써도 안 닿는다. 펀치글러브(1.13)를 끼면 펀치 기술이 안 닿는다."""
    if user is not None and has(user, "LONGREACH"):
        return False
    if user is not None and getattr(user, "held", None) == "PUNCHINGGLOVE" and "punch" in flags(move):
        return False
    return _raw_contact(move)


def _raw_contact(move):
    return "contact" in flags(move)


def aims_at_foe(move):
    t = move.get("target")
    return t is None or t in OPP_TARGETS


def is_status(move):
    return (move.get("cat") == "status") or not MC.attacks(move)


def has_secondary(move):
    """우격다짐이 붙는 기술인가 - 부가효과(쇼다운 secondary)가 있다. 붙으면 위력 1.3배, 부가효과가 다 사라지고
    '맞힌 뒤' 효과(생명의구슬 반동 · 레드카드 · 발끈 ...)도 안 움직인다 (sheer_force).

    도감의 sec 를 그대로 따른다 (tools/build_pokedex - 쇼다운 자료). 인파이트 · 용성군 · 오버히트처럼 자기 능력을
    내리는 것, 쑥쑥봄버의 씨뿌리기, 조이기류의 묶기는 기술 자체의 효과라 sec 가 False 다 (11/19 - 전에는 인파이트도
    1.3배를 받고 자기 하락까지 지워졌다). attackfx 가 따로 거는 부가효과(트라이어택 · 소금절이 · 앵커샷의 묶기 ...)도
    sec 가 True 이고, 그쪽에서 secondary_blocked 를 본다.
    """
    if "sec" in move:
        return bool(move["sec"])
    # sec 가 안 적힌 기술(Z기술 · 손으로 넣은 기술)은 칸으로 짐작한다. 조이기류의 묶기(trap)는 주 효과다 (#664).
    return bool((move.get("ail") and move.get("ailChance") and move.get("ail") != "trap")
                or (move.get("stat") and move.get("statChance"))
                or move.get("flinch"))

def key_of(move):
    """기술 dict 에 이름 키가 없어서 영어 이름으로 되짚는다."""
    return "".join(c for c in (move.get("en") or "").upper() if c.isalnum())


# ---------------------------------------------------------------- 타입
def move_type(user, move):
    t = move.get("type")
    if not on(user) or move.get("_z"):
        return t                  # Z기술의 타입은 스킨·노말라이즈·촉촉보이스가 못 바꾼다 (본가와 같다)
    a = user.ability
    if a in ATE and t == "NORMAL":
        return ATE[a]
    if a == "NORMALIZE":
        return "NORMAL"
    if a == "LIQUIDVOICE" and "sound" in flags(move):
        return "WATER"
    return t


def type_power_mult(user, move):
    if move.get("_z"):
        return 1.0
    a = user.ability if on(user) else None
    if a in ATE and move.get("type") == "NORMAL":
        return 1.2
    if a == "NORMALIZE":
        return 1.2
    return 1.0


def stab(user):
    return 2.0 if has(user, "ADAPTABILITY") else 1.5


def ghost_bypass(user, mtype):
    """배짱·심안: 노말·격투 기술이 고스트에게 맞는다."""
    return has(user, "SCRAPPY", "MINDSEYE") and mtype in ("NORMAL", "FIGHTING")


# ---------------------------------------------------------------- 능력치
def stat_mult(f, key):
    if not on(f):
        return 1.0
    a = f.ability
    st = getattr(f, "ab", {})
    if key == "atk":
        if a in ("HUGEPOWER", "PUREPOWER"):
            return 2.0
        if a in ("HUSTLE", "GORILLATACTICS"):
            return 1.5
        if a == "GUTS" and f.status:
            return 1.5
        if a == "SLOWSTART" and st.get("slow", 0) > 0:
            return 0.5
    if key in ("atk", "spa") and a == "DEFEATIST" and f.hp * 2 <= f.maxhp:
        return 0.5                     # 무기력: 절반 아래면 공격이 반이 된다
    if key == "def":
        if a == "MARVELSCALE" and f.status:
            return 1.5
        if a == "FURCOAT":
            return 2.0
        if a == "GRASSPELT" and _terrain(f) == "grassy":
            return 1.5
    w = _weather(f)
    if key == "spe":
        if (a == "SWIFTSWIM" and w == "rain") or (a == "CHLOROPHYLL" and w == "sun") \
                or (a == "SANDRUSH" and w == "sand") or (a == "SLUSHRUSH" and w in ("hail", "snow")):
            return 2.0
    if key == "spa" and a == "SOLARPOWER" and w == "sun":
        return 1.5
    if key in ("atk", "spd") and a == "FLOWERGIFT" and w == "sun":
        return 1.5
    if key == "atk" and a == "ORICHALCUMPULSE" and w == "sun":
        return 5461 / 4096.0
    if key == "spa" and a == "HADRONENGINE" and _terrain(f) == "electric":
        return 5461 / 4096.0
    if (a == "PROTOSYNTHESIS" and (w == "sun" or f.cond.get("booster"))) \
            or (a == "QUARKDRIVE" and (_terrain(f) == "electric" or f.cond.get("booster"))):   # 부스트에너지 (1.13)
        top = max(("atk", "def", "spa", "spd", "spe"), key=lambda s: f.base.get(s, 0))
        if key == top:
            return 1.5 if key == "spe" else 1.3
    if key == "spe":
        if a == "QUICKFEET" and f.status:
            return 1.5
        if a == "UNBURDEN" and getattr(f, "used", False):
            return 2.0
        if a == "SLOWSTART" and st.get("slow", 0) > 0:
            return 0.5
    return 1.0


def ignores_para_speed(f):
    return has(f, "QUICKFEET")


def ignores_burn(f):
    return has(f, "GUTS")


# ---------------------------------------------------------------- 순서
def order_last(f, move):
    """시간벌기·균사의힘: 같은 우선도 안에서 **반드시 나중에** 움직인다."""
    if has(f, "STALL"):
        return True
    return bool(has(f, "MYCELIUMMIGHT") and is_status(move))


def ignores_guard(f, move):
    """균사의힘으로 쓴 변화기는 상대의 특성에 안 막힌다."""
    return bool(has(f, "MYCELIUMMIGHT") and is_status(move))


def priority_bonus(f, move):
    if not on(f):
        return 0
    a = f.ability
    if a == "PRANKSTER" and is_status(move):
        return 1
    if a == "GALEWINGS" and move.get("type") == "FLYING" and f.hp >= f.maxhp:
        return 1
    if a == "TRIAGE" and (move.get("heal") or (move.get("drain") or 0) > 0):
        return 3
    return 0


# ---------------------------------------------------------------- 명중
def always_hit(user, target):
    return has(user, "NOGUARD") or has(target, "NOGUARD")


def acc_mult(user, target, move):
    m = 1.0
    if has(user, "COMPOUNDEYES"):
        m *= 1.3
    if has(user, "VICTORYSTAR"):
        m *= 1.1
    if has(user, "HUSTLE") and move.get("cat") == "physical":
        m *= 0.8
    g = guard(user, target)
    if g == "WONDERSKIN" and is_status(move) and (move.get("acc") or 0) > 50:
        m *= 50.0 / move["acc"]
    w = _weather(target)
    if (g == "SANDVEIL" and w == "sand") or (g == "SNOWCLOAK" and w in ("hail", "snow")):
        m *= 0.8
    # 갈지자걸음: 혼란인 동안 잘 안 맞는다
    if g == "TANGLEDFEET" and (getattr(target, "cond", None) or {}).get("confused"):
        m *= 0.5
    return m


def ignore_evasion(user):
    return has(user, "KEENEYE", "MINDSEYE", "UNAWARE", "ILLUMINATE")


# ---------------------------------------------------------------- 급소
def crit_bonus(user):
    return 1 if has(user, "SUPERLUCK") else 0


def crit_blocked(user, target):
    return guard(user, target) in ("BATTLEARMOR", "SHELLARMOR")


def crit_forced(user, target):
    return has(user, "MERCILESS") and target.status in ("poison", "bad-poison")


def crit_mult(user):
    return 1.5 if has(user, "SNIPER") else 1.0


# ---------------------------------------------------------------- 데미지 보정
def attack_mult(user, target, move, mtype, eff):
    if not on(user):
        return 1.0
    a = user.ability
    m = 1.0
    power = move.get("power") or 0
    fl = flags(move)
    if a == "TECHNICIAN" and 0 < power <= 60:
        m *= 1.5
    if a in FLAG_BOOST and FLAG_BOOST[a][0] in fl:
        m *= FLAG_BOOST[a][1]
    if a == "SHARPNESS" and key_of(move) in SLICING:
        m *= 1.5
    if a == "RECKLESS" and (move.get("drain") or 0) < 0:
        m *= 1.2
    if a == "SHEERFORCE" and (has_secondary(move) or move.get("sfBoost")):
        m *= 1.3                    # sfBoost: 일렉트릭샷 · 지휘는 부가효과가 없는데 위력만 오른다 (쇼다운 hasSheerForceBoost)
    if a in PINCH and mtype == PINCH[a] and user.hp * 3 <= user.maxhp:
        m *= 1.5
    if a == "TINTEDLENS" and 0 < eff < 1:
        m *= 2.0
    if a == "ANALYTIC" and getattr(user, "moved_second", False):
        m *= 1.3
    if a in TYPE_BOOST and mtype == TYPE_BOOST[a][0]:
        m *= TYPE_BOOST[a][1]
    st = getattr(user, "ab", {})
    if a == "FLASHFIRE" and st.get("flash") and mtype == "FIRE":
        m *= 1.5
    if a == "TOXICBOOST" and move.get("cat") == "physical" and user.status in ("poison", "bad-poison"):
        m *= 1.5
    if a == "FLAREBOOST" and move.get("cat") == "special" and user.status == "burn":
        m *= 1.5
    if a == "NEUROFORCE" and eff > 1:
        m *= 1.25
    if a == "SUPREMEOVERLORD":
        m *= 1.0 + 0.1 * min(5, st.get("down", 0))
    if a in ("ELECTROMORPHOSIS", "WINDPOWER") and st.get("charged") and mtype == "ELECTRIC":
        m *= 2.0
    if a == "RIVALRY":
        # 투쟁심: 성별이 같으면 세고 다르면 약하다. 성별이 없으면 그대로.
        g1 = (user.mon or {}).get("gender")
        g2 = (target.mon or {}).get("gender") if target is not None else None
        if g1 in ("M", "F") and g2 in ("M", "F"):
            m *= 1.25 if g1 == g2 else 0.75
    if a == "STAKEOUT" and target is not None and (getattr(target, "ab", {}) or {}).get("fresh"):
        m *= 2.0                       # 잠복: 이번에 나온 상대에게 두 배
    return m


def aura_mult(user, target, mtype):
    """페어리오라·다크오라: **판에 있는 모두**의 그 타입 기술이 4/3 배. 오라브레이크가 있으면 3/4 배."""
    on_field = [f for f in (user, target) if on(f)]
    if not any(AURA.get(f.ability) == mtype for f in on_field):
        return 1.0
    if any(f.ability == "AURABREAK" for f in on_field):
        return 0.75
    return 4.0 / 3.0


def ruin_mult(user, target, atk_key, def_key):
    """재앙 시리즈: (공격 쪽에 곱할 값, 방어 쪽에 곱할 값). 같은 특성끼리는 안 통한다."""
    a = d = 1.0
    if on(target) and RUIN.get(target.ability) == atk_key and not has(user, target.ability) \
            and not (breaks(user) and target.ability in IGNORABLE):
        a = 0.75                       # 재앙의목간·재앙의그릇: 때리는 쪽의 공격·특수공격
    if on(user) and RUIN.get(user.ability) == def_key and not has(target, user.ability):
        d = 0.75                       # 재앙의검·재앙의구슬: 맞는 쪽의 방어·특수방어
    return a, d


_PRIMAL = ("PRIMORDIALSEA", "DESOLATELAND")


def standing(f):
    """판에 서 있는 포켓몬. 싱글은 f 와 맞은편(rival), 더블배틀은 넷 다 (Field.standing - double_battle._seat 가 채운다).

    엔진은 1:1 이라 더블에서는 행동마다 쓰는 쪽 · 맞는 쪽 둘만 앉힌다. 둘만 보면 원시가이오가의 **옆자리**를 노린
    불꽃 기술이 그대로 들어갔다 (12/01 게시판 #1088 - 2:2 랭크에서 짝의 원시가이오가가 서 있는데 자시안이 화염방사를
    맞았다). 강한 비 · 강한 햇살 · 델타스트림은 판 전체의 것이라 넷을 다 본다. 앉은 둘은 늘 그 넷 안에 있다.
    싱글은 standing 이 비어 예전 그대로다.
    """
    return getattr(getattr(f, "field", None), "standing", None) or (f, getattr(f, "rival", None))


def strong_weather(f):
    """시작의바다·끝의대지 (원시회귀, 1.13): 그 특성이 나와 있는 동안만 강한 비·강한 햇살.

    델타스트림처럼 날씨 칸에 적지 않고 **서 있는 포켓몬으로** 정한다 - 그 포켓몬이 물러나거나 쓰러지면
    저절로 끝나고, 다른 날씨로 덮이지도 않는다. 둘 다 서 있으면(드물다) 시작의바다가 먼저다.
    더블배틀은 앉은 둘이 아니라 판의 넷을 본다 (standing, #1088).
    """
    # standing(f) 를 풀어 쓴다 - 아래처럼 아주 자주 불린다
    pair = getattr(getattr(f, "field", None), "standing", None) or (f, getattr(f, "rival", None))
    # 아무도 그 특성이 아니면 바로 끝 (has 는 on(...) and ability in keys - 특성 이름이 다르면 늘 거짓). 배틀마다 데미지 셈에서
    # 수천 번 불려 랭크 · 관장 판 CPU 의 3% 남짓이었다 (11/23 부하 줄이기 - 결과는 같다). 더블은 넷을 보므로 all(생성기)
    # 대신 for-else 로 - 넷을 봐도 예전 둘보다 느리지 않다 (#1088)
    for x in pair:
        if getattr(x, "ability", None) in _PRIMAL:
            break
    else:
        return None
    for ab, w in (("PRIMORDIALSEA", "rain"), ("DESOLATELAND", "sun")):
        for x in pair:
            if x is not None and x.alive() and has(x, ab):
                return w
    return None


def delta_stream(user, target):
    """델타스트림: 비행 타입의 약점이 사라진다 (판에 있기만 하면 된다 - 더블배틀이면 넷 중 누구든, #1088)."""
    if has(user, "DELTASTREAM") or has(target, "DELTASTREAM"):
        return True
    return any(x is not None and x.alive() and has(x, "DELTASTREAM") for x in standing(user))


def defense_mult(user, target, move, mtype, eff):
    g = guard(user, target)
    if not g:
        return 1.0
    m = 1.0
    fl = flags(move)
    if g == "THICKFAT" and mtype in ("FIRE", "ICE"):
        m *= 0.5
    if g in ("HEATPROOF", "WATERBUBBLE") and mtype == "FIRE":
        m *= 0.5
    if g == "PURIFYINGSALT" and mtype == "GHOST":
        m *= 0.5
    if g in ("FILTER", "SOLIDROCK") and eff > 1:
        m *= 0.75
    if g == "MULTISCALE" and target.hp >= target.maxhp:
        m *= 0.5
    if g == "FLUFFY":
        if is_contact(move, user):                     # 원격 · 펀치글러브 펀치는 안 닿는다 (11/19)
            m *= 0.5
        if mtype == "FIRE":
            m *= 2.0
    if g == "ICESCALES" and move.get("cat") == "special":
        m *= 0.5
    if g == "AURAGUARD" and is_contact(move, user):
        # 파동의방호 (메가루카리오Z, 게시판 #673): 직접 닿는 기술의 데미지가 절반. 복슬복슬과 달리 불꽃 약점은 없다.
        m *= 0.5
    if g == "PUNKROCK" and "sound" in fl:
        m *= 0.5
    if g == "DRYSKIN" and mtype == "FIRE":
        m *= 1.25
    # 틀깨기로도 못 무시하는 것
    if on(target) and target.ability == "PRISMARMOR" and eff > 1:
        m *= 0.75
    if on(target) and target.ability == "SHADOWSHIELD" and target.hp >= target.maxhp:
        m *= 0.5
    # 테라셸(테라체인지한 테라파고스): 체력이 가득하면 무엇이든 '효과가 별로' 다
    if g == "TERASHIFT" and target.hp >= target.maxhp and eff >= 1 \
            and (getattr(target, "cond", None) or {}).get("form") == "terastal":
        m *= 0.5 / eff
    return m


def unaware_attack(user, target):
    """맞는 쪽이 천진이면 때리는 쪽의 공격 랭크를 안 본다."""
    return guard(user, target) == "UNAWARE"


def unaware_defense(user):
    """때리는 쪽이 천진이면 맞는 쪽의 방어 랭크를 안 본다."""
    return has(user, "UNAWARE")


# ---------------------------------------------------------------- 기술을 받기 전
def blocks(bt, user, uwho, target, twho, move, key, ev):
    """이 기술이 특성 때문에 막히거나 흡수되면 True. 메시지까지 낸다."""
    if not on(user) and not on(target):
        return False
    # 습기: 판에 하나라도 있으면 자폭 계열을 아무도 못 쓴다
    if key_of(move) in BOOM_MOVES:
        for f, w in ((user, uwho), (target, twho)):
            if has(f, "DAMP"):
                pop(bt, f, w, ev)
                ev.append({"t": "msg", "who": uwho,
                           "text": "%s 은(는) 기술을 쓸 수 없다!" % user.name})
                return True
    if not aims_at_foe(move):
        return False
    mtype = move_type(user, move)
    # 짓궂은마음 변화기는 악 타입에게 안 통한다
    if (has(user, "PRANKSTER") and is_status(move) and not move.get("statSelf")
            and "DARK" in target.types() and move.get("target") in (10, 11)):
        ev.append({"t": "immune", "who": uwho, "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
        return True
    # 비비드바디·여왕의위엄·테일아머: 이쪽을 향한 선제 기술을 막는다.
    # **틀깨기로도 안 뚫린다** (본가와 같다).
    if has(target, *PRIORITY_GUARD) and (move.get("pri") or 0) > 0:
        pop(bt, target, twho, ev)
        ev.append({"t": "msg", "who": uwho,
                   "text": "%s 은(는) 기술을 쓸 수 없다!" % user.name})
        return True
    if ignores_guard(user, move):
        return False
    g = guard(user, target)
    if not g:
        return False
    fl = flags(move)
    wk = key_of(move)
    if g in LEVITATORS and (_forced_grounded(target) or wk == "THOUSANDARROWS"):
        return False                           # 중력·뿌리박기로 땅에 붙었다 / 사우전드애로는 떠 있어도 맞힌다
    if g in ABSORB and mtype == ABSORB[g][0]:
        what = ABSORB[g][1]
        if what == "immune":
            if is_status(move):
                return False
            pop(bt, target, twho, ev)
            ev.append({"t": "immune", "who": uwho,
                       "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
            return True
        pop(bt, target, twho, ev)
        if what == "heal":
            if target.hp < target.maxhp:
                amount = max(1, target.maxhp // 4)
                target.hp = min(target.maxhp, target.hp + amount)
                ev.append({"t": "heal", "who": twho, "amount": amount, "hp": target.hp,
                           "maxhp": target.maxhp,
                           "text": "%s 은(는) 체력을 회복했다!" % target.name})
            else:
                ev.append({"t": "immune", "who": uwho,
                           "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
        elif what == "flash":
            target.ab["flash"] = True
            ev.append({"t": "msg", "who": twho,
                       "text": "%s 의 불꽃 위력이 올라갔다!" % target.name})
        else:
            bt._change_stat(target, what[0], what[1], ev, twho, source=target)
        return True
    if g == "WINDRIDER" and wk in WIND:
        pop(bt, target, twho, ev)
        bt._change_stat(target, "atk", 1, ev, twho, source=target)
        return True
    if ((g == "BULLETPROOF" and "ballistics" in fl) or (g == "SOUNDPROOF" and "sound" in fl)
            or (g == "OVERCOAT" and "powder" in fl)):
        pop(bt, target, twho, ev)
        ev.append({"t": "immune", "who": uwho, "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
        return True
    if g == "GOODASGOLD" and is_status(move) and not move.get("statSelf"):
        pop(bt, target, twho, ev)
        ev.append({"t": "immune", "who": uwho, "text": "%s 에게는 효과가 없는 것 같다..." % target.name})
        return True
    return False


def wonder_guard_blocks(user, target, eff, move):
    return guard(user, target) == "WONDERGUARD" and not is_status(move) and eff <= 1


def would_block(user, target, move):
    """AI 가 점수를 매길 때 쓴다. 메시지·부작용 없이 막히는지만."""
    g = guard(user, target)
    if not g or not aims_at_foe(move):
        return False
    mtype = move_type(user, move)
    fl = flags(move)
    if g in LEVITATORS and (_forced_grounded(target) or key_of(move) == "THOUSANDARROWS"):
        return False
    if g in ABSORB and mtype == ABSORB[g][0]:
        return not (ABSORB[g][1] == "immune" and is_status(move))
    if g == "WINDRIDER" and key_of(move) in WIND:
        return True
    if (g == "BULLETPROOF" and "ballistics" in fl) or (g == "SOUNDPROOF" and "sound" in fl):
        return True
    if g == "OVERCOAT" and "powder" in fl:
        return True
    if g == "GOODASGOLD" and is_status(move) and not move.get("statSelf"):
        return True
    return False


# ---------------------------------------------------------------- 등장 / 퇴장
def on_switch_in(bt, f, who, ev):
    if not on(f):
        return
    f.ab.pop("flash", None)
    f.ab.pop("charged", None)
    f.ab["protean"] = False
    f.ab.pop("loaf", None)      # 게으름: 물러났다 나오면 다시 센다
    f.ab["fresh"] = True        # 나온 턴에는 가속이 안 붙는다
    a = f.ability
    foe, fwho = other(bt, who)
    # ---- 1.9.2: 늘 걸려 있는 특성은 나올 때 한마디 한다 (화면에 아무 말이 없으면 없는 것과 같다)
    if a in ENTRY_SAY:
        pop(bt, f, who, ev)
        text = ENTRY_SAY[a]
        ev.append({"t": "msg", "who": who, "text": (text % f.name) if "%s" in text else text})
    if a == "NEUTRALIZINGGAS" and foe is not None:
        illusion_check(bt, foe, fwho, ev)      # 일루전도 꺼진다 - 둔갑이 풀린다 (2.6.3)
    if a in ("MULTITYPE", "RKSSYSTEM"):
        # 지닌 플레이트(메모리)의 타입이 된다. 물러나면 풀리고 나올 때 다시 정한다.
        t = (MC.PLATE_TYPE if a == "MULTITYPE" else MEMORY_TYPE).get(f._held)
        if t and f.types() != [t] and not getattr(f, "tera", None):   # 테라스탈한 동안에는 그 타입 그대로 (2.5.0)
            f.types_override = [t]
            pop(bt, f, who, ev)
            ev.append({"t": "msg", "who": who,
                       "text": "%s 은(는) %s 타입이 되었다!" % (f.name, bt.dex.type_name(t))})
    update_form(bt, f, who, ev)             # 어군·마이티폼·테라스탈폼·날씨에 따른 모습
    if a == "IMPOSTER" and foe is not None and foe.alive() and not foe.cond.get("sub") \
            and not foe.cond.get("transformed") and not f.cond.get("transformed"):
        from . import statusmoves as SM
        pop(bt, f, who, ev)
        SM.h_transform(bt, None, who, f, foe, fwho, ev)
        return
    if a == "INTIMIDATE" and foe is not None and foe.alive():
        pop(bt, f, who, ev)
        if has(foe, *INTIMIDATE_IMMUNE):
            pop(bt, foe, fwho, ev)
            ev.append({"t": "msg", "who": fwho, "text": "%s 의 공격은 떨어지지 않았다!" % foe.name})
        elif has(foe, "GUARDDOG"):
            pop(bt, foe, fwho, ev)
            bt._change_stat(foe, "atk", 1, ev, fwho, source=foe)
        else:
            bt._change_stat(foe, "atk", -1, ev, fwho, source=f)
            if has(foe, "RATTLED"):
                pop(bt, foe, fwho, ev)
                bt._change_stat(foe, "spe", 1, ev, fwho, source=foe)
        if getattr(foe, "held", None):
            from . import held as H
            H.on_intimidated(bt, foe, fwho, ev)    # 주눅구슬 (1.13)
    elif a == "DOWNLOAD" and foe is not None and foe.alive():
        pop(bt, f, who, ev)
        stat = "atk" if foe.stat("def") < foe.stat("spd") else "spa"
        bt._change_stat(f, stat, 1, ev, who, source=f)
    elif a == "TRACE" and foe is not None and on(foe) and foe.ability not in UNTRACEABLE:
        pop(bt, f, who, ev)
        f.ability = foe.ability
        ev.append({"t": "msg", "who": who,
                   "text": "%s 은(는) %s 의 %s 을(를) 트레이스했다!"
                           % (f.name, foe.name, bt.dex.ability_name(foe.ability))})
        if f.ability != "TRACE":
            on_switch_in(bt, f, who, ev)
    elif a in ("INTREPIDSWORD", "DAUNTLESSSHIELD"):
        # 불굴의검·불요의방패: **한 판에 한 번** (본가 9세대 규칙, 2026-10-17 사용자 결정). 전에는 8세대처럼
        # 나올 때마다 올랐다. f.ab 는 물러나도 남고 관장·실시간·레이드 판에서는 같이 저장된다.
        if not f.ab.get("swordShield"):
            f.ab["swordShield"] = True
            pop(bt, f, who, ev)
            bt._change_stat(f, "atk" if a == "INTREPIDSWORD" else "def", 1, ev, who, source=f)
    elif a in ("PRESSURE", "UNNERVE") or a in MOLD_BREAKERS:
        pop(bt, f, who, ev)
    elif a == "SLOWSTART":
        f.ab["slow"] = 5
        pop(bt, f, who, ev)
        ev.append({"t": "msg", "who": who, "text": "%s 은(는) 제대로 힘을 쓰지 못한다!" % f.name})
    elif a == "SUPERSWEETSYRUP" and foe is not None and foe.alive() \
            and not f.ab.get("syrup"):
        f.ab["syrup"] = True           # 한 판에 한 번만
        pop(bt, f, who, ev)
        bt._change_stat(foe, "eva", -1, ev, fwho, source=f)
    elif a == "SCREENCLEANER":
        gone = []
        for side in (bt.field.side("me"), bt.field.side("foe")):
            for name in ("reflect", "lightscreen", "auroraveil"):
                if side.pop(name, None):
                    gone.append(name)
        if gone:
            pop(bt, f, who, ev)
            ev.append({"t": "msg", "who": who,
                       "text": "%s 이(가) 양쪽의 장막을 걷어냈다!" % f.name})
    elif a == "FRISK" and foe is not None and foe.held:
        pop(bt, f, who, ev)
        ev.append({"t": "msg", "who": who,
                   "text": "%s 은(는) 상대의 %s 을(를) 알아챘다!"
                           % (f.name, _held_name(foe))})
    elif a in ("FOREWARN", "ANTICIPATION") and foe is not None:
        seen = _warn_move(bt, f, foe, a)
        if seen:
            pop(bt, f, who, ev)
            ev.append({"t": "msg", "who": who, "text": seen})
    elif a == "SUPREMEOVERLORD" and f.ab.get("down"):
        pop(bt, f, who, ev)
        ev.append({"t": "msg", "who": who,
                   "text": "%s 은(는) 쓰러진 동료의 몫까지 힘이 넘친다!" % f.name})


def _held_name(f):
    try:
        from . import held as H
        return H.name(f.held) or f.held
    except Exception:                                       # noqa: BLE001
        return f.held


def _warn_move(bt, f, foe, kind):
    """예지몽·위험예지: 상대의 기술을 하나 알려준다.

    보여 주기만 하는 특성이라 판을 바꾸지 않는다. 그래도 넣는 것은,
    화면에 아무 말이 없으면 특성이 없는 것과 구별이 안 되기 때문이다.
    """
    best, score = None, -1
    for k in foe.moves:
        md = bt.move_of(k) or {}
        if kind == "FOREWARN":
            v = md.get("power") or 0
        else:
            # 위험예지: 효과가 굉장한 기술이나 일격필살에 반응한다
            from . import battle as B
            t = md.get("type")
            v = 0
            if MC.attacks(md) and t:
                e = B.effectiveness(bt.dex, t, f.types())
                v = 2 if e > 1 else 0
        if v > score:
            best, score = k, v
    if best is None or score <= 0:
        return None
    if kind == "FOREWARN":
        return "%s 은(는) 상대의 %s 을(를) 꿰뚫어봤다!" % (f.name, bt.move_name(best))
    return "%s 은(는) 몸을 떨었다!" % f.name


def on_switch_out(f):
    if not on(f):
        return
    if f.ability == "REGENERATOR" and f.alive() and f.hp < f.maxhp:
        f.hp = min(f.maxhp, f.hp + f.maxhp // 3)
    if f.ability == "NATURALCURE" and f.status:
        f.status = None
        f.sleep_turns = 0
    if f.ability == "ZEROTOHERO" and f.alive():
        f.ab["hero"] = True         # 마이티체인지: 한 번 물러났다 나오면 마이티폼이다


# ---------------------------------------------------------------- 기술을 쓸 때
def before_move(bt, user, uwho, move, ev):
    """변환자재·리베로: 쓰는 기술의 타입으로 바뀐다(나올 때마다 한 번)."""
    if not has(user, "PROTEAN", "LIBERO") or user.ab.get("protean"):
        return
    if getattr(user, "tera", None):
        return                    # 테라스탈한 동안에는 타입이 안 바뀐다 - 한 번뿐인 기회도 안 쓴다 (2.5.0)
    t = move_type(user, move)
    if not t or user.types() == [t]:
        return
    user.types_override = [t]
    user.ab["protean"] = True
    pop(bt, user, uwho, ev)
    ev.append({"t": "msg", "who": uwho,
               "text": "%s 은(는) %s 타입이 되었다!" % (user.name, bt.dex.type_name(t))})


def pp_cost(user, target):
    return 2 if has(target, "PRESSURE") else 1


def hit_count(user, lo, hi):
    return hi if has(user, "SKILLLINK") else None


# ---------------------------------------------------------------- 일루전 (2.6.3, 게시판 #1135)
# 쇼다운 illusion 그대로:
#   onBeforeSwitchIn  나오기 직전(나온다는 글보다 먼저)에 파티의 마지막 포켓몬을 고른다      -> illusion_enter
#   onDamagingHit     공격 기술에 데미지를 입으면 풀린다 (대타출동이 맞으면 안 풀린다)        -> after_hit
#   onEnd             특성이 꺼지거나(위액 · 화학변화가스) 바뀌면(스킬스왑 · 미라 …) 풀린다 -> illusion_check
# 둔갑은 cond["illusion"] (겉모습 - common/illusion.look) 이라 물러나면 저절로 풀리고 (clear_volatile), 관장 · 실시간
# 판처럼 턴마다 저장하는 판에서도 같이 저장된다. 판정(데미지 · 상성 · AI)에는 아무것도 안 바꾼다 - 보이는 것만이다.
def illusion_enter(bt, f, team, order, slot):
    """f(팀의 slot 자리)가 나오기 직전. 둔갑하면 그 자리 번호, 아니면 None.

    order 는 파티 순서 (common/illusion.py - 이미 이번 교체로 맞바꾼 것). **나온다는 일보다 먼저** 불러야
    '가랏! 팬텀!' 이 되고 그 일의 포켓몬에 겉모습이 실린다.
    """
    if f is None:
        return None
    f.cond.pop("illusion", None)
    if not f.alive() or not has(f, "ILLUSION"):
        return None                        # 화학변화가스가 퍼져 있으면 둔갑하지 못한다
    s = IL.pick(team, order, slot)
    if s is None:
        return None                        # 혼자 남았다 (뒤에 살아 있는 동료가 없다)
    t = team[s]
    if getattr(f, "tera", None) and str((t.mon or {}).get("species") or "").startswith(("OGERPON", "TERAPAGOS")):
        return None                        # 테라스탈한 채로는 오거폰 · 테라파고스로 둔갑하지 않는다 (쇼다운)
    f.cond["illusion"] = IL.look(t, bt.dex)
    return s


def illusion_end(bt, f, who, ev):
    """둔갑이 풀린다 - 진짜 모습으로 돌아간다. 풀렸으면 True.

    {"t": "illusion"} 은 2.6.3 에 생긴 일이다. 옛 앱은 모르는 일의 글만 띄운다 (진짜 모습을 그리고 있었다).
    """
    ill = (f.cond or {}).pop("illusion", None) if f is not None else None
    if not ill:
        return False
    if f.ability == "ILLUSION":
        f.ab["shown"] = True               # 특성이 드러났다 (판 상태가 상대에게도 일루전을 보인다)
    real = IL.look(f, bt.dex)
    real["num"] = f.cond.get("look") or real["num"]
    real["typeIds"] = f.types()
    real["types"] = [bt.dex.type_name(t) for t in real["typeIds"]]
    ev.append({"t": "illusion", "who": who, "ability": "ILLUSION",
               "abilityKr": bt.dex.ability_name("ILLUSION"), "mon": real,
               "text": IL.END_TEXT % f.name})
    return True


def illusion_check(bt, f, who, ev):
    """특성이 꺼졌거나 바뀌었으면 둔갑이 풀린다 (쇼다운 onEnd). 기술 하나가 끝날 때 · 턴 끝 · 화학변화가스가 나올 때."""
    if f is not None and (f.cond or {}).get("illusion") and f.alive() and not has(f, "ILLUSION"):
        illusion_end(bt, f, who, ev)


def survive(bt, user, uwho, target, twho, move, dmg, ev):
    """옹골참·탈: 맞기 전에 데미지를 고친다."""
    g = guard(user, target)
    if not g:
        return dmg
    if g == "DISGUISE" and not target.ab.get("busted") and dmg > 0:
        target.ab["busted"] = True
        pop(bt, target, twho, ev)
        chip = max(1, target.maxhp // 8)
        e = {"t": "msg", "who": twho, "text": "탈이 대신 공격을 받았다!"}
        look = form_look(bt, target, "busted")
        if look:
            e["look"], e["label"] = look, "탈이 벗겨졌다!"
        ev.append(e)
        target.hp = max(1, target.hp - chip)
        return 0
    if g == "STURDY" and target.hp >= target.maxhp and dmg >= target.hp:
        pop(bt, target, twho, ev)
        ev.append({"t": "msg", "who": twho, "text": "%s 은(는) 공격을 버텼다!" % target.name})
        return target.hp - 1
    if g == "ICEFACE" and not target.ab.get("noice") and move.get("cat") == "physical" \
            and dmg > 0 and (target.mon or {}).get("species") == "EISCUE":
        # 아이스페이스: 물리 공격 한 번을 머리의 얼음이 대신 맞는다 (탈과 달리 체력은 안 준다)
        target.ab["noice"] = True
        pop(bt, target, twho, ev)
        ev.append({"t": "msg", "who": twho, "text": "머리의 얼음이 대신 공격을 받았다!"})
        update_form(bt, target, twho, ev, quiet=True)
        return 0
    return dmg


def after_hit(bt, user, uwho, target, twho, move, dmg, eff, crit, hp_before, ev):
    """한 대 맞은 뒤. 접촉 반응과 맞는 쪽의 능력 변화."""
    if dmg <= 0:
        return
    if (target.cond or {}).get("illusion"):
        # 일루전: 공격 기술의 데미지를 입으면 풀린다 (쇼다운 onDamagingHit - 쓰러지는 한 방이어도 먼저 풀린다).
        # 대타출동이 맞은 것 · 변화기 · 날씨 · 반동은 여기를 안 지난다.
        illusion_end(bt, target, twho, ev)
    mtype = move_type(user, move)
    # 방호패드 (1.13): 닿아도 다치지 않는다 (까칠한피부·정전기·미라 …)
    contact = is_contact(move, user) and getattr(user, "held", None) != "PROTECTIVEPADS"
    rng = bt.rng
    # 우격다짐이 붙은 기술이면 '맞힌 뒤' 특성(나쁜손버릇 · 변색 · 발끈 · 분노의껍질 · 위기회피 · 도망태세)이 안 움직인다
    # (쇼다운 suppressingSecondaries - AfterMoveSecondary · EmergencyExit). 접촉 반응(정전기 · 까칠한피부 ...)은 그대로다.
    sf = sheer_force(user, move)
    # ---- 맞는 쪽이 접촉에 반응
    if contact and on(target) and user.alive():
        t = target.ability
        if t in ("STATIC", "FLAMEBODY", "POISONPOINT", "EFFECTSPORE") and rng.random() < 0.3:
            ail = {"STATIC": "paralysis", "FLAMEBODY": "burn", "POISONPOINT": "poison"}.get(t)
            if t == "EFFECTSPORE":
                if "GRASS" in user.types() or has(user, "OVERCOAT"):
                    ail = None
                else:
                    ail = rng.choice(["poison", "paralysis", "sleep"])
            if ail and not user.status:
                pop(bt, target, twho, ev)
                bt._apply_status(user, ail, ev, source=target)
        elif t in ("ROUGHSKIN", "IRONBARBS") and not has(user, "MAGICGUARD"):
            pop(bt, target, twho, ev)
            d = max(1, user.maxhp // 8)
            user.hp = max(0, user.hp - d)
            ev.append({"t": "chip", "who": uwho, "damage": d, "hp": user.hp, "maxhp": user.maxhp,
                       "text": "%s 은(는) 상처를 입었다!" % user.name})
        elif t in ("GOOEY", "TANGLINGHAIR"):
            pop(bt, target, twho, ev)
            bt._change_stat(user, "spe", -1, ev, uwho, source=target)
        elif t in ("MUMMY", "LINGERINGAROMA") and on(user) and user.ability not in UNTRACEABLE \
                and user.ability != t:
            pop(bt, target, twho, ev)
            user.ability = t
            ev.append({"t": "msg", "who": uwho,
                       "text": "%s 의 특성이 %s 이(가) 되었다!" % (user.name, bt.dex.ability_name(t))})
        elif t == "CUTECHARM" and rng.random() < 0.3 and not user.cond.get("attract"):
            g1 = (target.mon or {}).get("gender")
            g2 = (user.mon or {}).get("gender")
            if g1 in ("M", "F") and g2 in ("M", "F") and g1 != g2:
                pop(bt, target, twho, ev)
                user.cond["attract"] = twho     # 건 쪽 - 그 포켓몬이 물러나면 풀린다 (SM.on_leave, 11/19 - 전에는 True 라 안 풀렸다)
                ev.append({"t": "msg", "who": uwho,
                           "text": "%s 은(는) 헤롱헤롱해졌다!" % user.name})
        elif t == "PERISHBODY" and not user.cond.get("perish") \
                and not target.cond.get("perish"):
            pop(bt, target, twho, ev)
            user.cond["perish"] = 3
            target.cond["perish"] = 3
            ev.append({"t": "msg", "who": twho,
                       "text": "양쪽 모두 3턴 뒤에 쓰러진다!"})
        elif t == "WANDERINGSPIRIT" and user.ability_on and user.ability \
                and user.ability not in UNTRACEABLE and user.ability != t:
            # 떠도는영혼: 닿은 상대와 특성을 맞바꾼다
            pop(bt, target, twho, ev)
            user.ability, target.ability = t, user.ability
            ev.append({"t": "msg", "who": uwho,
                       "text": "%s 와(과) %s 의 특성이 서로 바뀌었다!" % (user.name, target.name)})
        elif t == "PICKPOCKET" and not sf and target.alive() and not MC.item_on(target) and MC.item_on(user) \
                and not _is_mega_stone(user._held) and not has(user, "STICKYHOLD"):
            # 나쁜손버릇: 닿은 상대의 도구를 훔친다 (이 판에서만)
            pop(bt, target, twho, ev)
            got = user.held
            user.held, user.item_gone, user.used = None, True, True
            target.held, target.item_gone, target.used = got, False, False
            ev.append({"t": "msg", "who": twho,
                       "text": "%s 은(는) %s 의 %s 을(를) 훔쳤다!" % (target.name, user.name, _item_name(got))})
    # 하바네로분출: 닿지 않아도, 기술로 데미지를 받으면 상대가 데인다
    if on(target) and target.ability == "SPICYSPRAY" and user.alive() and not user.status:
        pop(bt, target, twho, ev)
        bt._apply_status(user, "burn", ev, source=target)
    # 그대로꿀꺽미사일: 물고 있던 먹이를 뱉어 되갚는다
    if on(target) and target.ability == "GULPMISSILE" and target.ab.get("prey") and user.alive():
        prey = target.ab.pop("prey")
        pop(bt, target, twho, ev)
        if not has(user, "MAGICGUARD"):
            d = max(1, user.maxhp // 4)
            user.hp = max(0, user.hp - d)
            ev.append({"t": "chip", "who": uwho, "damage": d, "hp": user.hp, "maxhp": user.maxhp,
                       "text": "%s 은(는) 먹이를 뱉어 %s 을(를) 맞혔다!" % (target.name, user.name)})
        if user.alive():
            if prey == "gorge":
                bt._apply_status(user, "paralysis", ev, source=target)
            else:
                bt._change_stat(user, "def", -1, ev, uwho, source=target)
    # 저주받은바디는 접촉이 아니어도 된다
    if on(target) and target.ability == "CURSEDBODY" and user.alive() \
            and not user.cond.get("disable") and key_of(move) != "STRUGGLE" \
            and rng.random() < 0.3:
        pop(bt, target, twho, ev)
        user.cond["disable"] = {"move": key_of(move), "turns": 4}
        ev.append({"t": "msg", "who": uwho,
                   "text": "%s 의 %s 은(는) 사슬묶기 상태가 되었다!"
                           % (user.name, bt.move_name(key_of(move)))})
    # ---- 때리는 쪽
    if contact and has(user, "POISONTOUCH") and target.alive() and not target.status \
            and rng.random() < 0.3:
        pop(bt, user, uwho, ev)
        bt._apply_status(target, "poison", ev, source=user)
    if has(user, "TOXICCHAIN") and target.alive() and not target.status \
            and rng.random() < 0.3:
        pop(bt, user, uwho, ev)
        bt._apply_status(target, "bad-poison", ev, source=user)
    if has(user, "MAGICIAN") and user.alive() and not MC.item_on(user) and MC.item_on(target) \
            and not _is_mega_stone(target._held) and not _is_mega_stone(user._held) \
            and not (has(target, "STICKYHOLD") and not breaks(user)):
        # 매지션: 기술을 맞은 상대의 도구를 빼앗는다 (이 판에서만)
        pop(bt, user, uwho, ev)
        got = target.held
        target.held, target.item_gone, target.used = None, True, True
        user.held, user.item_gone, user.used = got, False, False
        ev.append({"t": "msg", "who": uwho,
                   "text": "%s 은(는) %s 의 %s 을(를) 빼앗았다!" % (user.name, target.name, _item_name(got))})

    # ---- 맞는 쪽이 판을 바꾸는 것 (살아 있든 아니든)
    if on(target):
        t = target.ability
        if t == "TOXICDEBRIS" and move.get("cat") == "physical":
            side = bt.field.side(uwho)
            n = int(side.get("toxicspikes") or 0)
            if n < 2:
                side["toxicspikes"] = n + 1
                pop(bt, target, twho, ev)
                ev.append({"t": "msg", "who": uwho,
                           "text": "상대의 발밑에 독압정이 흩어졌다!"})
        elif t == "SANDSPIT" and bt.field.weather != "sand" and not strong_weather(target):   # (#769)
            pop(bt, target, twho, ev)
            bt.field.weather, bt.field.weather_turns = "sand", 5
            ev.append({"t": "weather", "weather": "sand",
                       "text": "모래바람이 불기 시작했다!"})
        elif t == "SEEDSOWER" and bt.field.terrain != "grassy":
            pop(bt, target, twho, ev)
            bt.field.terrain, bt.field.terrain_turns = "grassy", 5
            ev.append({"t": "msg", "who": twho, "text": "발밑에 풀이 무성해졌다!"})
        elif t == "COLORCHANGE" and not sf and target.alive() and mtype \
                and target.types() != [mtype] and not getattr(target, "tera", None):    # 테라스탈하면 안 바뀐다
            pop(bt, target, twho, ev)
            target.types_override = [mtype]
            ev.append({"t": "msg", "who": twho,
                       "text": "%s 은(는) %s 타입이 되었다!"
                               % (target.name, bt.dex.type_name(mtype))})

    # ---- 쓰러뜨렸을 때 되돌아오는 것
    if not target.alive():
        if has(target, "AFTERMATH") and contact and user.alive() \
                and not has(user, "MAGICGUARD"):
            pop(bt, target, twho, ev)
            d = max(1, user.maxhp // 4)
            user.hp = max(0, user.hp - d)
            ev.append({"t": "chip", "who": uwho, "damage": d, "hp": user.hp,
                       "maxhp": user.maxhp,
                       "text": "%s 은(는) 유폭에 휘말렸다!" % user.name})
        elif has(target, "INNARDSOUT") and user.alive() and not has(user, "MAGICGUARD"):
            pop(bt, target, twho, ev)
            d = max(1, hp_before)
            user.hp = max(0, user.hp - d)
            ev.append({"t": "chip", "who": uwho, "damage": d, "hp": user.hp,
                       "maxhp": user.maxhp,
                       "text": "%s 은(는) 내용물을 뒤집어썼다!" % user.name})
        if has(user, "SOULHEART") and user.alive():
            pop(bt, user, uwho, ev)
            bt._change_stat(user, "spa", 1, ev, uwho, source=user)
    # ---- 맞는 쪽의 능력 변화 (살아 있을 때만)
    if not target.alive() or not on(target):
        return
    t = target.ability
    half = target.maxhp / 2.0
    crossed = hp_before > half >= target.hp
    if t == "STAMINA":
        pop(bt, target, twho, ev)
        bt._change_stat(target, "def", 1, ev, twho, source=target)
    elif t == "WEAKARMOR" and move.get("cat") == "physical":
        pop(bt, target, twho, ev)
        bt._change_stat(target, "def", -1, ev, twho, source=target)
        bt._change_stat(target, "spe", 2, ev, twho, source=target)
    elif t == "JUSTIFIED" and mtype == "DARK":
        pop(bt, target, twho, ev)
        bt._change_stat(target, "atk", 1, ev, twho, source=target)
    elif t == "RATTLED" and mtype in ("BUG", "GHOST", "DARK"):
        pop(bt, target, twho, ev)
        bt._change_stat(target, "spe", 1, ev, twho, source=target)
    elif t == "WATERCOMPACTION" and mtype == "WATER":
        pop(bt, target, twho, ev)
        bt._change_stat(target, "def", 2, ev, twho, source=target)
    elif t == "STEAMENGINE" and mtype in ("FIRE", "WATER"):
        pop(bt, target, twho, ev)
        bt._change_stat(target, "spe", 6, ev, twho, source=target)
    elif t == "THERMALEXCHANGE" and mtype == "FIRE":
        pop(bt, target, twho, ev)
        bt._change_stat(target, "atk", 1, ev, twho, source=target)
    elif t == "ANGERPOINT" and crit:
        pop(bt, target, twho, ev)
        bt._change_stat(target, "atk", 12, ev, twho, source=target)
    elif t == "COTTONDOWN" and user.alive():
        pop(bt, target, twho, ev)
        bt._change_stat(user, "spe", -1, ev, uwho, source=target)
    elif t in ("ELECTROMORPHOSIS", "WINDPOWER") and (t == "ELECTROMORPHOSIS" or key_of(move) in WIND):
        pop(bt, target, twho, ev)
        target.ab["charged"] = True
        ev.append({"t": "msg", "who": twho, "text": "%s 은(는) 전기를 모았다!" % target.name})
    elif t == "BERSERK" and crossed and not sf:
        pop(bt, target, twho, ev)
        bt._change_stat(target, "spa", 1, ev, twho, source=target)
    elif t == "ANGERSHELL" and crossed and not sf:
        pop(bt, target, twho, ev)
        for s, c in (("def", -1), ("spd", -1), ("atk", 1), ("spa", 1), ("spe", 1)):
            bt._change_stat(target, s, c, ev, twho, source=target)
    elif t in ("EMERGENCYEXIT", "WIMPOUT") and crossed and not sf and bt.kind != "wild":
        # 위기회피·도망태세: 체력이 절반 아래로 내려가면 스스로 물러난다 (바꿀 동료가 있을 때)
        from . import statusmoves as SM
        if SM._team_others(bt, twho, target):
            pop(bt, target, twho, ev)
            bt.request_switch(twho, "out", ev, key_of(move))


def after_ko(bt, user, uwho, ev):
    """상대를 쓰러뜨렸을 때 (자기과신·비스트부스트)."""
    if not on(user) or not user.alive():
        return
    a = user.ability
    if a in ("MOXIE", "CHILLINGNEIGH"):
        pop(bt, user, uwho, ev)
        bt._change_stat(user, "atk", 1, ev, uwho, source=user)
    elif a == "GRIMNEIGH":
        pop(bt, user, uwho, ev)
        bt._change_stat(user, "spa", 1, ev, uwho, source=user)
    elif a == "BEASTBOOST":
        best = max(STAGE_STATS, key=lambda s: user.base.get(s, 0))
        pop(bt, user, uwho, ev)
        bt._change_stat(user, best, 1, ev, uwho, source=user)
    elif a == "BATTLEBOND" and (user.mon or {}).get("species") == "GRENINJA" and not user.ab.get("ash"):
        user.ab["ash"] = True                   # 유대변화 (1.13): 지우개굴닌자가 된다
        ev.append({"t": "msg", "who": uwho, "text": "%s 과(와) 트레이너의 유대가 깊어졌다!" % user.name})
        update_form(bt, user, uwho, ev)


def use_after_electric(user, mtype):
    """충전은 전기 기술을 한 번 쓰면 풀린다."""
    if on(user) and user.ab.get("charged") and mtype == "ELECTRIC":
        user.ab["charged"] = False


# ---------------------------------------------------------------- 부가 효과
def secondary_mult(user):
    return 2.0 if has(user, "SERENEGRACE") else 1.0


def secondary_off(user, target):
    """(내 부가효과가 사라지나, 상대에게 거는 해로운 부가효과가 막히나)

    우격다짐은 부가효과가 있는 기술(has_secondary)에만 붙는다 - 그 기술이면 부가효과가 다 사라지고, 아니면
    기술 자체의 효과(인파이트의 자기 하락 ...)를 그대로 둔다. 쓰는 쪽이 has_secondary 와 같이 본다.
    """
    return has(user, "SHEERFORCE"), guard(user, target) == "SHIELDDUST"


def sheer_force(user, move):
    """우격다짐이 이 기술에 붙었나 (위력 1.3배 · 부가효과와 생명의구슬 반동이 없다)."""
    return has(user, "SHEERFORCE") and has_secondary(move)


def secondary_blocked(user, target, move):
    """기술의 부가효과가 지워지나: 우격다짐 · 인분(틀깨기면 무시) · 은밀망토 (특성이 꺼진 판에서도).
    battle._use 의 sec_off · sec_shield 와 같은 판정이다. attackfx 가 따로 거는 부가효과(앵커샷의 묶기)가 쓴다."""
    if not has_secondary(move):
        return False
    from . import held as H
    if target is not user and bool(target.held) and H.cloaked(target):
        return True
    return has(user, "SHEERFORCE") or guard(user, target) == "SHIELDDUST"


def flinch_immune(user, target):
    return guard(user, target) == "INNERFOCUS"


def stench(user, move):
    return has(user, "STENCH") and MC.attacks(move) and not move.get("flinch")


def on_flinch(bt, f, who, ev):
    if has(f, "STEADFAST"):
        pop(bt, f, who, ev)
        bt._change_stat(f, "spe", 1, ev, who, source=f)


def no_recoil(user):
    return has(user, "ROCKHEAD", "MAGICGUARD")


# ---------------------------------------------------------------- 상태이상
def status_blocked(f, ail, source=None):
    if not on(f):
        return False
    if f.ability == "SHIELDSDOWN" and (f.mon or {}).get("species") == "MINIOR" \
            and (getattr(f, "cond", None) or {}).get("form") != "core":
        return True                 # 리밋실드: 껍질이 있는 동안은 상태이상에 안 걸린다
    if source is not None and breaks(source) and f.ability in IGNORABLE:
        return False
    return ail in STATUS_IMMUNE.get(f.ability, ())


_AIL_KR = {"burn": "화상", "paralysis": "마비", "poison": "독", "sleep": "잠듦", "freeze": "얼음"}


def settle_status(bt, ev):
    """특성 때문에 걸릴 수 없는 상태이상이 걸려 있으면 그 자리에서 낫는다 (1.9.2).

    걸리는 길은 status_blocked 가 막지만, **걸린 뒤에 특성이 바뀌는 길**이 있다:
    화상을 입은 채 동료만들기·스킬스왑·역할놀이로 수포를 받거나, 틀깨기에게 맞아 유연인데
    마비됐을 때. 본가는 이럴 때 바로 낫는다. 전에는 수포를 가지고도 화상 데미지를 계속 입었다
    (무작위 대전을 돌려 찾았다). 기술 하나가 끝날 때마다, 그리고 턴 끝에 본다.
    """
    for who in ("me", "foe"):
        f = bt.fighter(who)
        illusion_check(bt, f, who, ev)      # 위액 · 스킬스왑 · 미라 … 로 일루전이 꺼졌다 (2.6.3)
        if f is None or not f.alive() or not on(f):
            continue
        if f.status and f.status in STATUS_IMMUNE.get(f.ability, ()):
            was = f.status
            f.status = None
            f.sleep_turns = 0
            f.cond.pop("toxic", None)
            f.cond.pop("nightmare", None)
            pop(bt, f, who, ev)
            ev.append({"t": "cure", "who": who,
                       "text": "%s 의 %s 이(가) 나았다!" % (f.name, _AIL_KR.get(was, was))})
        if f.ability == "OWNTEMPO" and f.cond.get("confused"):
            f.cond.pop("confused", None)
            pop(bt, f, who, ev)
            ev.append({"t": "cure", "who": who, "text": "%s 의 혼란이 풀렸다!" % f.name})
        if f.ability == "OBLIVIOUS" and f.cond.get("attract"):
            f.cond.pop("attract", None)
            pop(bt, f, who, ev)
            ev.append({"t": "cure", "who": who, "text": "%s 은(는) 헤롱헤롱에서 벗어났다!" % f.name})


def can_poison_types(source):
    return has(source, "CORROSION")


def on_status(bt, f, who, ail, source, ev):
    """싱크로: 독·마비·화상을 건 상대에게 그대로 돌려준다."""
    if not has(f, "SYNCHRONIZE") or source is None or source is f or not source.alive():
        return
    if ail not in ("burn", "paralysis", "poison") or source.status:
        return
    pop(bt, f, who, ev)
    bt._apply_status(source, ail, ev, source=None)


def sleep_ticks(f):
    return 2 if has(f, "EARLYBIRD") else 1


# ---------------------------------------------------------------- 능력 변화
def adjust_stat_change(bt, f, stat, change, source, who, ev):
    """(바뀐 변화량, 막혔는가). 막혔으면 메시지까지 낸다."""
    if not on(f):
        return change, False
    a = f.ability
    if source is not None and source is not f and breaks(source) and a in IGNORABLE:
        return change, False
    if a == "CONTRARY":
        change = -change
    if a == "SIMPLE":
        change *= 2
    by_foe = source is not None and source is not f
    if by_foe and change < 0:
        if a in BLOCK_DROPS and (BLOCK_DROPS[a] is None or BLOCK_DROPS[a] == stat):
            pop(bt, f, who, ev)
            ev.append({"t": "msg", "who": who,
                       "text": "%s 의 능력은 떨어지지 않았다!" % f.name})
            return 0, True
        if a == "MIRRORARMOR" and source.alive() and not has(source, "MIRRORARMOR"):
            pop(bt, f, who, ev)
            swho = "foe" if who == "me" else "me"
            bt._change_stat(source, stat, change, ev, swho, source=f)
            return 0, True
    return change, False


def after_drop(bt, f, who, source, ev):
    """오기·승기: 상대 때문에 능력이 떨어지면 크게 오른다."""
    if source is None or source is f or not on(f):
        return
    if f.ability == "DEFIANT":
        pop(bt, f, who, ev)
        bt._change_stat(f, "atk", 2, ev, who, source=f)
    elif f.ability == "COMPETITIVE":
        pop(bt, f, who, ev)
        bt._change_stat(f, "spa", 2, ev, who, source=f)


# ---------------------------------------------------------------- 턴 끝
def status_chip(f, kind):
    """상태이상 데미지를 어떻게 받나: 'normal' / 'none' / 'heal' / 'less'"""
    if not on(f):
        return "normal"
    if f.ability == "MAGICGUARD":
        return "none"
    if kind == "poison" and f.ability == "POISONHEAL":
        return "heal"
    if kind == "burn" and f.ability == "HEATPROOF":
        return "less"
    return "normal"


def end_of_turn(bt, f, who, ev):
    """턴 끝. 나이트메어는 여기서 상대를 깎는다."""
    if has(f, "BADDREAMS"):
        foe, fwho = other(bt, who)
        if foe is not None and foe.alive() and foe.status == "sleep" \
                and not has(foe, "MAGICGUARD"):
            pop(bt, f, who, ev)
            d = max(1, foe.maxhp // 8)
            foe.hp = max(0, foe.hp - d)
            ev.append({"t": "chip", "who": fwho, "damage": d, "hp": foe.hp,
                       "maxhp": foe.maxhp,
                       "text": "%s 은(는) 악몽에 시달리고 있다!" % foe.name})
    if not on(f):
        zygarde_complete(bt, f, who, ev)    # 특성이 꺼져 있어도 지가르데나이트면 (아래 _end_of_turn 은 안 돈다)
    return _end_of_turn(bt, f, who, ev)


ZYGARDITE = "ZYGARDITE"


def zygarde_complete(bt, f, who, ev):
    """지가르데가 퍼펙트폼이 될 때면 바꾼다 - 50%폼이 체력 절반 이하로 턴을 마치면.

    스웜체인지 (1.13): 원래는 **파워컨스트럭트** 지가르데만 (썬문 규칙). 11/09 (게시판 #497): 메가지가르데는 퍼펙트폼
    에서만 메가진화하게 바꾸면서 **레전드 Z-A 처럼 지가르데나이트를 지닌 지가르데는 특성과 상관없이** 퍼펙트폼이 된다
    (Z-A 에는 특성이 없어 모든 50%폼이 체력 절반 이하에서 퍼펙트폼이 된다 - 사용자 결정 '지가르데나이트를 든 것만').
    오라브레이크 지가르데도 지가르데나이트만 들면 체력을 절반까지 버틴 뒤 메가진화할 수 있다."""
    if (f.mon or {}).get("species") != "ZYGARDE" or f.ab.get("complete") or not f.alive() \
            or getattr(f, "mega", None) or f.hp * 2 > f.maxhp:
        return
    stone = getattr(f, "_held", None) == ZYGARDITE
    if not stone and not (on(f) and f.ability == "POWERCONSTRUCT"):
        return
    f.ab["complete"] = True
    ev.append({"t": "msg", "who": who, "text": "%s 에게 셀이 모여든다!" % f.name})
    if not on(f):
        update_form(bt, f, who, ev)         # (특성이 켜져 있으면 _end_of_turn 이 곧 부른다)


def _end_of_turn(bt, f, who, ev):
    if not on(f) or not f.alive():
        return
    a = f.ability
    st = f.ab
    if a == "SPEEDBOOST" and not st.get("fresh"):
        pop(bt, f, who, ev)
        bt._change_stat(f, "spe", 1, ev, who, source=f)
    elif a == "SHEDSKIN" and f.status and bt.rng.random() < 0.3:
        pop(bt, f, who, ev)
        f.status = None
        f.sleep_turns = 0
        ev.append({"t": "cure", "who": who, "text": "%s 의 상태이상이 나았다!" % f.name})
    elif a == "MOODY":
        up = [s for s in STAGE_STATS if f.stages.get(s, 0) < 6]
        if up:
            pop(bt, f, who, ev)
            s1 = bt.rng.choice(up)
            bt._change_stat(f, s1, 2, ev, who, source=f)
            down = [s for s in STAGE_STATS if s != s1 and f.stages.get(s, 0) > -6]
            if down:
                bt._change_stat(f, bt.rng.choice(down), -1, ev, who, source=f)
    if a == "HARVEST" and f.used and not f.item_gone and str(f._held or "").endswith("BERRY") \
            and (_weather(f) == "sun" or bt.rng.random() < 0.5):
        # 수확: 먹은 나무열매가 다시 열린다 (쾌청이면 반드시)
        f.used = False
        pop(bt, f, who, ev)
        ev.append({"t": "msg", "who": who,
                   "text": "%s 은(는) %s 을(를) 다시 수확했다!" % (f.name, _item_name(f._held))})
    elif a == "CUDCHEW":
        _cud_chew(bt, f, who, ev)
    elif a == "HUNGERSWITCH" and (f.mon or {}).get("species") == "MORPEKO":
        hangry = not f.cond.get("hangry")
        if hangry:
            f.cond["hangry"] = True
        else:
            f.cond.pop("hangry", None)
        pop(bt, f, who, ev)
        e = {"t": "msg", "who": who, "form": "hangry" if hangry else "base",
             "text": "%s 은(는) %s 모양이 되었다!" % (f.name, "배고픈" if hangry else "배부른")}
        look = form_look(bt, f, "hangry" if hangry else None)
        if look:
            e["look"], e["label"] = look, ("배고픈 모양!" if hangry else "배부른 모양!")
        ev.append(e)
    zygarde_complete(bt, f, who, ev)
    update_form(bt, f, who, ev)             # 달마모드·리밋실드·어군은 턴 끝에 모습이 바뀐다
    if st.get("slow", 0) > 0:
        st["slow"] -= 1
        if st["slow"] == 0:
            ev.append({"t": "msg", "who": who, "text": "%s 은(는) 드디어 제 힘을 되찾았다!" % f.name})
    st["fresh"] = False


def _is_mega_stone(item):
    """뺏을 수 없는 도구인가 (메가스톤, 시즌 4 부터 Z크리스탈도)."""
    from . import held as H
    return H.stuck(item)


def _item_name(item):
    from . import held as H
    return H.name(item) or item


def _cud_chew(bt, f, who, ev):
    """되새김질: 나무열매를 먹으면 다음 턴 끝에 한 번 더 먹는다."""
    c = f.cond
    new = c.pop("cudNew", None)
    cud = c.get("cud")
    if cud:
        cud["turns"] = int(cud.get("turns") or 0) - 1
        if cud["turns"] <= 0:
            c.pop("cud", None)
            from . import statusmoves as SM
            mine, gone, used = f._held, f.item_gone, f.used
            f.held, f.item_gone, f.used = cud.get("berry"), False, False
            if f.held:
                pop(bt, f, who, ev)
                SM.eat_berry(bt, f, who, ev)
            f.held, f.item_gone, f.used = mine, gone, used
    elif new:
        c["cud"] = {"berry": new, "turns": 1}


# ---------------------------------------------------------------- 폼 (1.9.2)
def want_form(bt, f):
    """지금 이 포켓몬이 취해야 할 모습. 원래 모습이면 None."""
    sp = (f.mon or {}).get("species")
    if sp == "MELOETTA":
        # 옛노래로 오가는 모습은 특성과 상관없다 (특성을 끈 배틀에서도 바뀐다)
        return "pirouette" if (f.cond or {}).get("pirouette") and not getattr(f, "mega", None) else None
    if sp == "ZYGARDE" and (getattr(f, "ab", None) or {}).get("complete") and not getattr(f, "mega", None):
        return "complete"                   # 퍼펙트폼은 특성과 상관없이 (지가르데나이트로도 된다, 11/09 - zygarde_complete)
    if not getattr(f, "ability_on", False) or getattr(f, "mega", None):
        return None
    a = f.ability
    if a == "SHIELDSDOWN" and sp == "MINIOR":
        return "core" if f.hp * 2 <= f.maxhp else None
    if a == "SCHOOLING" and sp == "WISHIWASHI":
        return "school" if f.level >= 20 and f.hp * 4 > f.maxhp else None
    if a == "ZENMODE" and sp == "DARMANITAN":
        return "zen" if f.hp * 2 <= f.maxhp else None
    if a == "ZEROTOHERO" and sp == "PALAFIN":
        return "hero" if f.ab.get("hero") else None
    if a == "ICEFACE" and sp == "EISCUE":
        return "noice" if f.ab.get("noice") else None
    if a == "TERASHIFT" and sp == "TERAPAGOS":
        return "terastal"
    if a == "BATTLEBOND" and sp == "GRENINJA":
        return "ash" if f.ab.get("ash") else None
    if a == "POWERCONSTRUCT" and sp == "ZYGARDE":
        return "complete" if f.ab.get("complete") else None
    if a == "FORECAST" and sp == "CASTFORM":
        return {"sun": "sunny", "rain": "rainy", "hail": "snowy", "snow": "snowy"}.get(_weather(f))
    return None


def update_form(bt, f, who, ev, quiet=False):
    """모습이 바뀔 때가 됐으면 바꾼다 (능력치·타입은 battle.Fighter 가 cond["form"] 을 보고 센다)."""
    if f is None or not f.alive():
        return
    sp = (f.mon or {}).get("species")
    if not any(k[0] == sp for k in FORMS):
        return
    want = want_form(bt, f)
    cur = f.cond.get("form")
    if want == cur:
        return
    if want:
        f.cond["form"] = want
    else:
        f.cond.pop("form", None)
    if getattr(f, "types_override", None) and (sp, want or cur) in FORMS \
            and FORMS[(sp, want or cur)].get("types"):
        f.types_override = None             # 모습이 바뀌면 타입도 그 모습의 것이다
    if not quiet:
        pop(bt, f, who, ev)
    kr = FORMS[(sp, want)]["kr"] if want else "원래 모습"
    spec = FORMS.get((sp, want)) if want else None
    if spec and spec.get("hp") and not f.ab.get("hpUp"):
        # 퍼펙트폼: 최대 체력이 그 폼의 것으로 오르고, 오른 만큼 지금 체력도 오른다 (본가와 같다)
        sp_d = dict(getattr(f, "_dex", None).get(sp) or {}) if getattr(f, "_dex", None) else {}
        b = dict(sp_d.get("base") or {})
        b["hp"] = spec["hp"]
        sp_d["base"] = b
        from . import pokelogic as P
        new_max = P.calc_all_stats(sp_d, P.effective_ivs(f.mon), f.mon.get("evs", {}),
                                   f.mon.get("level", 1), f.mon.get("nature", "HARDY"))["hp"]
        if new_max > f.maxhp:
            f.hp += new_max - f.maxhp
            f.maxhp = new_max
            f.base = dict(f.base, hp=new_max)
        f.ab["hpUp"] = True
    e = {"t": "msg", "who": who, "form": want or "base",
         "text": "%s 은(는) %s(으)로 변했다!" % (f.name, kr)}
    look = form_look(bt, f, want)
    if look:
        e["look"], e["label"] = look, kr + "!"      # 화면이 도트를 갈아입는다 (1.13)
        e["hp"], e["maxhp"] = f.hp, f.maxhp
    ev.append(e)


def form_look(bt, f, form):
    """배틀 중 폼의 도트 번호 (1.13). 도감 forms 에 그 폼이 있으면 그 번호, 원래 모습으로 돌아오면 원래 번호.

    판 상태(num)도 이것을 따르게 cond["look"] 에 적는다 - 물러나면 같이 풀린다. 그 폼의 도트가 도감에
    없으면 None (문구만 나온다 - 그동안처럼).
    """
    dex = getattr(bt, "dex", None)
    sp = (f.mon or {}).get("species")
    if dex is None or not sp:
        return None
    if form:
        m = dex.get("%s_%s" % (sp, form.upper()))
        if not m:
            return None
        f.cond["look"] = m["num"]
        return m["num"]
    if f.cond.pop("look", None) is None:
        return None
    base = dex.get(sp)
    return base["num"] if base else None


def weather_changed(bt, ev):
    """날씨가 바뀌었다: 캐스퐁의 모습, 빙큐보의 얼음."""
    for who in ("me", "foe"):
        f = bt.fighter(who)
        if f is None or not f.alive() or not getattr(f, "ability_on", False):
            continue
        if f.ability == "ICEFACE" and f.ab.get("noice") and _weather(f) in ("hail", "snow"):
            f.ab.pop("noice", None)         # 눈이 내리면 머리의 얼음이 다시 언다
        update_form(bt, f, who, ev)


def after_boost(bt, f, who, stat, change, ev):
    """편승: 상대의 능력이 오르면 나도 그만큼 오른다."""
    if change <= 0 or getattr(bt, "_riding", False):
        return
    opp, ow = other(bt, who)
    if opp is None or not opp.alive() or not has(opp, "OPPORTUNIST"):
        return
    bt._riding = True                       # 편승끼리 주고받으며 끝없이 오르지 않게
    try:
        pop(bt, opp, ow, ev)
        bt._change_stat(opp, stat, change, ev, ow, source=opp)
    finally:
        bt._riding = False


def after_move(bt, k, raw_key, move, who, user, target, tw, new_ev, ev):
    """기술 하나가 끝난 뒤 (그대로꿀꺽미사일의 먹이, 무희)."""
    launched = any(e.get("t") == "move" and e.get("who") == who for e in new_ev)
    if not launched:
        return
    hit = any(e.get("t") == "hit" and e.get("who") == who for e in new_ev)
    if has(user, "GULPMISSILE") and k in ("SURF", "DIVE") and hit and user.alive() \
            and not user.ab.get("prey") and (user.mon or {}).get("species") == "CRAMORANT":
        user.ab["prey"] = "gulp" if user.hp * 2 > user.maxhp else "gorge"
        pop(bt, user, who, ev)
        ev.append({"t": "msg", "who": who, "text": "%s 은(는) 먹이를 물어 왔다!" % user.name})
    if "dance" in flags(move) and has(target, "DANCER") and target.alive() and user.alive() \
            and not getattr(bt, "_dancing", False):
        bt._dancing = True                  # 무희끼리 끝없이 따라 추지 않게
        try:
            pop(bt, target, tw, ev)
            bt._use(tw, target, user, raw_key, ev, called=True)
        finally:
            bt._dancing = False


def state(f):
    return {"ability": f.ability, "ab": dict(f.ab), "types": f.types_override}


def load(f, d):
    if not d:
        return
    f.ability = d.get("ability", f.ability)
    f.ab = dict(d.get("ab") or {})
    f.types_override = d.get("types")
