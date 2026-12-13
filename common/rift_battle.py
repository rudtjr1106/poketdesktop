# -*- coding: utf-8 -*-
"""시간의 균열 — 실시간 게이지 레이드 (시즌 8 전설 이벤트) 엔진.

설계: design-notes/2026-12-13-rift-raid.md (저장소 밖). **패턴의 실제 내용(어느 전설이 언제 무엇을)은
저장소에 넣지 않는다** - 여기에는 패턴의 *종류*(도구)와 그 틀(스키마)만 있다. 실제 패턴은 운영
볼륨의 비공개 파일이 이 문서의 스키마대로 적는다. 검사 · 시뮬레이터는 지어낸 패턴만 쓴다.

## 어떻게 감싸나

raid_battle.RaidBattle 을 **고치지 않고 감싼다.** 사람마다 Battle(RaidDuel) 하나, 보스 Fighter 하나와
판(Field) 하나를 같이 쓰는 틀 그대로다 (데미지 · 특성 · 도구 · 상성은 본가 판정 그대로). 다른 것은
'누가 언제 움직이나' 뿐이다:

    레이드        모두 고른다 -> 우선도 · 스피드 순으로 한 라운드 -> 턴 끝
    균열          게이지가 찬 사람이 아무 때나 누른다. 보스는 제 게이지로, 패턴은 제 계기로.
                  턴 끝(화상 · 날씨 · 먹다남은음식 ...)은 8초마다 맥박으로.

한 행동은 raid 의 _player_turn / _boss_turn 처럼 bt._use 한 번이다. Battle 은 RiftDuel(RaidDuel 의 아들)로
바꿔 끼운다 - 패턴이 기술의 위력을 잠깐 바꿔 쓰는 것(move_over)과 급소 기운(crit_plus) 두 가지만 더한다.

### 시각

시각은 **판 시작(start 의 t)부터 지난 초(float)** 이고 부르는 쪽(서버의 10Hz 시계, 행동 요청)이 준다.
엔진은 시계를 읽지 않는다. advance(t) 는 t 까지 일어날 일을 **시각 순서대로** 처리한다 - 같은 시각이면
정해진 차례(아래)대로, 같은 차례면 자리 번호 순. advance 를 얼마나 자주 부르든 결과는 같다 (게이지를 일이
있을 때만 다시 잰다). 같은 시드 · 같은 입력(시각 포함)이면 같은 판이다.

    같은 시각의 차례: 교체로 나옴 > 방어 창 끝 > 얼음 녹음 > 효과 끝 > 패턴 계기 > 예고 끝 > 맥박 >
                      보스 행동 > 게이지 참(준비) > 자동 행동 > 판 시간 끝

t 가 지난번보다 작으면(시계와 요청이 엇갈림) 지난번 시각으로 본다.

### 게이지 (내 결정 · 설계 문서 '게이지')

    찬 시간(초) = clamp(4.5 x (100 / 스피드)^0.6, 2.2, 9.0)      스피드 = bt.speed() (랭크 · 마비 · 도구 · 특성 · 순풍)
    반전(room 패턴 또는 트릭룸) 중에는 (스피드 / 100)^0.6 - 느릴수록 빨리 찬다. 둘이 겹치면 서로 지운다 (본가처럼
    트릭룸을 한 번 더 쓰면 풀린다).

  - 차면 '준비'. 그 자리에서 기술 / 교체를 누르면 바로 쓰고 게이지는 0 부터. 10초 안에 안 누르면 자동(가장 센 기술).
  - 우선도 +1 이상 기술은 0.8 에서 쓸 수 있다 (SM.priority - 특성 보너스가 이미 들어 있다. 한 번만 더한다).
  - 교체도 행동 하나. 교체해 들어온 포켓몬은 0.5 에서. 유턴 · 볼트체인지처럼 기술이 바꾼 것은 0 에서
    (그 행동이 이미 공격이었다). 보스가 끌어낸 것(울부짖기)은 0.5.
  - 쓰러지면 2초 뒤 다음 포켓몬(0 에서). 셋 다 쓰러지면 구경.
  - 반동(파괴광선) · 날뛰기 · 두 턴 기술의 둘째 턴 · 참기는 게이지가 차는 순간 저절로 나간다.
  - 풀죽음은 맞은 쪽 게이지가 0.8 이상(곧 움직일 참)일 때만 붙는다 - 본가의 '나중에 움직이는 쪽만 풀죽는다'.
  - 방어 · 판별 · 버티기 · 와이드가드 ...: 쓴 뒤 3초, 또는 보스의 다음 행동 하나까지 (먼저 오는 것). 내가 다음
    행동을 하면 내 방어는 끝난다. 연달아 쓰면 본가처럼 실패하기 쉽다 (cond streak 그대로).
  - 기습 · 힘껏펀치는 '상대가 무엇을 할지 모른다' 로 본다 (bt.pending 을 비운다 - 실패시키지 않는다).
    애널라이즈 · 포커스렌즈 · 보복 · 아가미물기: 내 지난 행동 뒤에 보스가 움직였으면 '나중에 움직였다'.

### 보스

  - 게이지로 움직인다 (보스 스피드로 같은 식 x 기운 · 패턴 · 인원 배율 BOSS_PACE). 차면 평범한 기술 한 번
    (choose_for, 표적은 raid 의 _pick_target - 날따름 창이 열려 있으면 그 사람). 평범한 기술의 위력은
    x BOSS_POWER (레벨이 높은 전설의 평타가 한 방이 되지 않게 - 큰 한 방은 예고가 있는 패턴이 맡는다).
  - 체력 비율로 깎는 기술(죽기살기 · 분노의앞니 · 아픔나누기 ...)은 배율 전 한 마리 몫 체력을 기준으로 자른다.
  - 예고 · 기 모으기(channel) · 빈틈(gap) 동안 보스 게이지는 멈춘다.
  - 맥박(8초)마다 턴 끝 처리. 첫 사람 판이 보스 · 판을 맡는다 (raid 와 같다). 날씨 · 벽 · 순풍 · 방의 '턴' 은 맥박 수.
  - 체력 = 보스 개체 체력 x mult. mult 를 안 주면 HP_BASE_BY_STAR[★] (전설의 "hp" 가 있으면 그것) x 인원.
  - 판 시간은 TIME_BY_STAR[★] (전설의 "time" 이 있으면 그것). 넘기면 "timeout".
  - 보스 레벨은 부르는 쪽이 보스 개체(dict)에 맞춰 넣는다 - LEVEL_BY_STAR 를 쓰면 된다.

## 전설 자료 (비공개 파일의 한 전설) — 스키마

    {
      "num": 999, "name": "보기전설",          부르는 쪽이 쓴다 (엔진은 이름을 글에만 쓴다)
      "moves": ["FLAMETHROWER", ...],          (선택) 보스 기술표. 없으면 보스 개체의 기술 그대로
      "hp": 7.0 | [6, 6.5, 7, 7.5, 8],         (선택) 인원 한 명당 체력 배율 (★ 별 다섯 값 가능). 없으면 HP_BASE_BY_STAR
      "time": 240 | [..5],                     (선택) 판 시간(초). 없으면 TIME_BY_STAR
      "pace": 1.0 | [..5],                     (선택) 이 전설의 보스 게이지 배율 (BOSS_PACE 에 곱한다)
      "power": 0.4 | [..5],                    (선택) 보스 평범한 기술의 위력 배율. 없으면 BOSS_POWER
      "patterns": [ 패턴, ... ]
      (그 밖의 열쇠는 엔진이 안 본다 - 게시판 글 같은 것을 같이 두어도 된다)
    }

    패턴 = {
      "id":      "p1",                  전설 안에서 겹치지 않는 이름 (after 가 가리킨다)
      "kind":    "nuke",                아래 종류 중 하나
      "name":    "대분화!",              예고 띠에 뜨는 글
      "stars":   1,                     (선택, 기본 1) 이 ★ 부터 붙는다
      "trigger": {...},                 언제 (아래)
      "tele":    3,                     (선택, 기본 3) 예고 초. 0 이면 예고 없이 바로. 0~10
      "params":  {...}                  종류마다 (아래)
      ("note", "desc", "_..." 열쇠는 메모로 두어도 된다)
    }

**★ 별 값**: 숫자 자리에는 숫자 대신 **숫자 다섯 개 목록**(★1~★5)을 둘 수 있다 - 예: "power": [1.2, 1.3, 1.4, 1.6, 1.8].
params · trigger · tele · 기운 params 어디든 (dict 안쪽까지) 된다. 숫자가 아닌 목록(기술 · 타입 목록)은 그대로다.

### trigger (계기) — 아래 다섯 중 **정확히 하나** + 공통 선택 열쇠

    {"hp": 0.5}                    보스 체력이 50% 이하가 되면 (한 번)
    {"time": 60}                   판 60초가 되면 (한 번)
    {"every": 30, "from": 20}      20초, 50초, 80초 ... (from 이 없으면 every 부터). 이미 줄을 서 있거나 예고 중이면 그 번은 건너뛴다
    {"after": "p1", "on": "start"} 패턴 p1 이 효과를 낼 때마다. on:
                                     "start" (기본) 효과가 난 순간
                                     "end"   효과가 끝난 순간 (시간이 있는 종류: stance absorb room channel shield freeze gap wake.
                                             haste 는 끝이 없어 start 와 같다. 한 번에 끝나는 종류는 start 와 같은 순간)
                                     "cut"   사람들이 막아 냈을 때 (channel 끊음 · shield 깸 · rewind 실패)
                                     "held"  못 막았을 때 (channel 다 모음 · shield 버팀 · rewind 성공)
    {"form": "오리진폼"}            보스가 그 이름의 폼(form 패턴의 params.name)이 되면. "*" 는 아무 폼이나
    공통 선택: "delay": 초 (계기 뒤 기다렸다가), "max": 횟수 (기본: hp · time 1번, 나머지는 끝없이)

한 번에 예고는 **하나**다. 계기가 겹치면 줄을 서서 앞의 것이 끝나는 대로 이어진다. 빈틈(gap) 동안은 줄만 선다.

### 패턴 종류 (kind) · params · 보기 하나씩 — [] 는 기본값

    nuke     대기술. 예고 뒤 정해진 기술로 **모두**를 친다 (보스가 쓰는 것이라 특성 · 도구 · 상성 · 날씨 그대로)
             move (필수, 기술 열쇠) · power [1.0] 위력 배율 · weather {날씨: 배율} 그 날씨일 때 위력에 더 곱함 ·
             guard [true] 방어 · 판별로 막히나 (false 면 막는 기술이 안 통한다) · sure [true] 반드시 맞음
             {"id": "n1", "kind": "nuke", "name": "대분화!", "trigger": {"every": 40}, "tele": 4,
              "params": {"move": "ERUPTION", "power": 1.4, "weather": {"rain": 0.5}}}
    mark     표식. 한 사람을 찍고 예고 뒤 그 사람의 지금 포켓몬에게 큰 한 방. 다른 사람이 예고 중에
             날따름 · 분노가루 · 스포트라이트를 쓰면 표식이 그 사람에게 옮겨 간다 (redirect)
             move (필수) · power [1.0] · weather · guard [true] · sure [true] ·
             pick ["raid"] 누구를: raid(많이 때린 사람 쪽 · raid 와 같음) / random / top(가장 많이 때린) / low(체력 비율 가장 낮은) ·
             redirect [true] 옮겨 갈 수 있나
             {"id": "m1", "kind": "mark", "name": "조준!", "trigger": {"hp": 0.7}, "tele": 3,
              "params": {"move": "FLASHCANNON", "power": 2.0, "pick": "top"}}
    stance   반사 자세. secs 동안 그 분류(물리/특수)의 공격을 맞으면 보스는 안 다치고 때린 쪽이 그만큼 x ratio 를 받는다
             cat (필수) "physical" / "special" / "alt"(쓸 때마다 번갈아, first 부터) · first ["physical"] · secs [8] · ratio [1.0]
             {"id": "s1", "kind": "stance", "name": "거울 자세", "trigger": {"every": 30}, "tele": 2,
              "params": {"cat": "alt", "secs": 8}}
    absorb   흡수. secs 동안 그 타입 공격은 보스를 회복시킨다 (데미지 x ratio 만큼)
             type (필수, "WATER" 같은 타입 열쇠) · secs [8] · ratio [1.0]
             {"id": "a1", "kind": "absorb", "name": "물을 머금는다", "trigger": {"time": 30}, "tele": 2,
              "params": {"type": "WATER", "secs": 10}}
    weather  날씨 강제. 날씨를 pulses 맥박 동안 깐다 (사람의 날씨 기술 · 특성이 덮을 수 있다)
             weather (필수) sun / rain / sand / hail / snow · pulses [5]
             {"id": "w1", "kind": "weather", "name": "폭우", "trigger": {"time": 0}, "tele": 0,
              "params": {"weather": "rain", "pulses": 8}}
    room     반전. secs 동안 게이지가 느린 포켓몬일수록 빨리 찬다 (보스도)
             secs [10]
             {"id": "r1", "kind": "room", "name": "뒤틀린 시공", "trigger": {"after": "f1"}, "tele": 2,
              "params": {"secs": 15}}
    haste    가속. 보스 게이지 배율이 곧바로 step 오르고 every 초마다 step 씩 더 오른다 (max 까지, 판 끝까지)
             every [10] · step [0.1] · max [1.5]
             {"id": "h1", "kind": "haste", "name": "시간이 빨라진다", "stars": 3, "trigger": {"hp": 0.5}, "tele": 2,
              "params": {"every": 15, "step": 0.1, "max": 1.6}}
    shield   보호막 (raid 것). 막이 서고 secs 안에 못 깨면 모두가 최대 체력의 roar 만큼 맞는다 (막을 수 없다)
             secs [15] · size 최대 체력 대비 막 크기 (없으면 지금까지 깎은 속도 x secs x pace 로 재고 min~max 로 자른다) ·
             pace [0.85] · min [0.08] · max [0.45] · roar [0.45]
             {"id": "sh", "kind": "shield", "name": "보호막", "stars": 2, "trigger": {"hp": 0.5}, "tele": 2,
              "params": {"secs": 15}}
    channel  끊기. secs 동안 기를 모은다 (보스 게이지 멈춤). 그동안 **서로 다른 타입 need 가지** 공격을 맞히면 끊긴다.
             못 끊으면 fail 효과. fail = 아래 하나 또는 그 목록:
               {"kind": "nuke", "move": 열쇠, "power": 배율, "guard": true}   모두에게 한 방
               {"kind": "heal", "ratio": 0.2}                               보스가 최대 체력의 ratio 회복
               {"kind": "boost", "stats": {"atk": 1, "spa": 1}}             보스 능력 랭크
             secs [10] · need [3] · fail (필수)
             {"id": "c1", "kind": "channel", "name": "기를 모은다", "stars": 4, "trigger": {"every": 45}, "tele": 2,
              "params": {"secs": 10, "need": 3, "fail": {"kind": "heal", "ratio": 0.15}}}
    freeze   얼음 표식. 찍힌 사람(count 명)의 지금 포켓몬이 얼어 게이지가 멈춘다. **다른 사람이 불꽃 타입 기술을 쓰면**
             모두 녹는다 (그 기술은 보스도 그대로 친다). secs 뒤 저절로 녹는다. 쓰러지거나 나가도 풀린다
             count [1] · secs [12] · guard [false] 예고 끝에 방어 중이면 안 언다
             {"id": "fz", "kind": "freeze", "name": "얼음 표식", "trigger": {"every": 35, "from": 25}, "tele": 3,
              "params": {"count": 2, "secs": 12}}
    rewind   되감기. 효과가 날 때 체력이 above 보다 많으면 back 초 전의 체력으로 되돌린다 (그때가 더 많을 때만)
             above [0.3] · back [20]
             {"id": "rw", "kind": "rewind", "name": "시간 되감기", "trigger": {"time": 120}, "tele": 5,
              "params": {"above": 0.4, "back": 30}}
    wake     슬로스타트. secs 동안 보스 게이지 x slow, 그 뒤(또는 체력이 hp 이하가 되면 바로) 깨어나 x fast + stats 랭크
             secs [40] · slow [0.5] · fast [1.4] · stats [{"atk": 1, "spe": 1}] · hp (선택) 일찍 깨는 체력 비율
             {"id": "wk", "kind": "wake", "name": "잠든 거인", "trigger": {"time": 0}, "tele": 0,
              "params": {"secs": 45, "slow": 0.5, "fast": 1.4, "hp": 0.6}}
    gap      빈틈. secs 동안 보스가 못 움직이고(게이지 · 패턴 멈춤) 받는 데미지 x mult. 보통 after 로 대기술 뒤에 단다
             secs [4] · mult [1.5]
             {"id": "g1", "kind": "gap", "name": "빈틈!", "trigger": {"after": "n1"}, "tele": 0,
              "params": {"secs": 5, "mult": 1.5}}
    form     폼 체인지. 체력(최대 · 지금)은 그대로 두고 능력치 · 타입 · 기술표 · 특성을 바꾼다
             name (필수, 폼 이름 - form 계기가 본다) · species 도감 열쇠 (그 종/폼의 종족값 · 타입 · 특성 · 도트) ·
             base {"atk": 120, ...} 종족값 일부만 바꾸기 · types ["GHOST", "DRAGON"] · moves [...] 새 기술표 ·
             ability 특성 열쇠 · heal 최대 체력 대비 회복 · reset [false] 랭크를 0 으로
             {"id": "f1", "kind": "form", "name": "본모습", "trigger": {"hp": 0.5}, "tele": 3,
              "params": {"name": "본모습", "species": "GIRATINA_ORIGIN", "reset": true}}
    rage     분노 (raid 것). 보스 능력 랭크
             stats [{"atk": 2, "spa": 2}]
             {"id": "rg", "kind": "rage", "name": "분노", "trigger": {"hp": 0.25}, "tele": 0, "params": {}}

## 오늘의 기운 (mods) — [{"kind", "name", "params"}] · [] 는 기본값 · 숫자는 ★ 별 다섯 값 가능 · 종류마다 하나만

    weather         하루 종일 날씨. 사람의 날씨가 끝나면 다음 맥박에 돌아온다
                    weather (필수)              {"kind": "weather", "name": "모래의 날", "params": {"weather": "sand"}}
    heal_mult       회복량 x mult (기술 · 흡수 · 도구 · 특성 · 패턴 회복 모두). who: all / players / boss
                    mult [0.5] · who ["all"]    {"kind": "heal_mult", "name": "메마른 날", "params": {"mult": 0.5}}
    mark_extra      표식(mark)이 끝나면 n 번 더 (다른 사람에게, 같은 예고 길이)
                    n [1]                        {"kind": "mark_extra", "name": "겹표식", "params": {"n": 1}}
    boss_gauge      보스 게이지 x mult
                    mult [1.2]                   {"kind": "boss_gauge", "name": "성급한 날", "params": {"mult": 1.2}}
    no_priority     상대를 노리는 우선도 +1 이상 기술(전광석화 · 기습 · 신속 ...)을 못 쓴다. 방어 · 날따름처럼
                    자기에게 거는 것은 된다 (사이코필드의 결)   {"kind": "no_priority", "name": "느긋한 날", "params": {}}
    boss_no_status  보스가 상태이상(화상 · 마비 · 잠듦 · 독 · 얼음)에 안 걸린다 (보스 스스로 잠자기는 된다)
                                                 {"kind": "boss_no_status", "name": "굳센 날", "params": {}}
    crit_up         사람 쪽 공격의 급소 랭크 + stages
                    stages [1]                   {"kind": "crit_up", "name": "날카로운 날", "params": {"stages": 1}}
    type_bonus      사람 쪽이 보스에게 주는 데미지 x (1 + per x 참가자 모두의 레이드 팀에 있는 서로 다른 타입 수), max 까지
                    per [0.02] · max [1.3]       {"kind": "type_bonus", "name": "어울림의 날", "params": {"per": 0.02}}
    gauge_all       모두(사람 · 보스) 게이지 x mult
                    mult [1.15]                  {"kind": "gauge_all", "name": "바쁜 날", "params": {"mult": 1.15}}
    tele_short      예고 시간 - secs (0 이 아닌 예고는 0.5초 밑으로 안 내려간다)
                    secs [1]                     {"kind": "tele_short", "name": "급한 날", "params": {"secs": 1}}

validate_legend(legend, dex=None) / validate_mods(mods, dex=None) 가 틀린 곳을 글 목록으로 준다 (비었으면 맞음).
RiftBattle 은 틀린 자료를 받으면 ValueError 를 낸다 - 서버는 파일을 읽을 때 먼저 validate_* 로 보는 것이 좋다.

## 일 (event)

raid 의 일 그대로 (switch · move · hit · faint · shield ...) + 모든 일에 "at"(초), 자리에 딸린 일에는 "p".
새 일:
    tele {id, kind, name, secs, target, targets}   예고 (target = 표식 자리 하나 / 없으면 None. 옮겨 가면 같은 id 로
                                                   다시 오고 "redirect": true)
    teleEnd {id}          ready {p}          auto {p}          pulse
    stance {cat, secs}    (끝나면 cat None · secs 0)     absorb {type, typeKr, secs} (끝나면 type None · secs 0)
    room {secs} (끝 0)    haste {mult}       gap {secs, mult} (끝 secs 0)
    channel {need, got, secs}   channelCut    freeze {p}    thaw {p, by}    rewind {hp, maxhp}
    wake                  form {name, types, typeIds, num}  mods {mods}     out {p} (셋 다 쓰러짐)
    shieldUp {hp, maxhp, secs}   shieldHeld (못 깸 - 뒤에 roar · chip)    leave {p}    over {result}
    intro 에는 {boss, num, name, star}. channel 은 새 타입을 맞힐 때마다 다시 온다 (got 이 늘고 type · typeKr).
    흡수는 hit 에 "absorbed": true + heal {absorb: true}, 반사는 hit 에 "reflected": true + chip {reflect: true}.
패턴이 낸 보스의 기술 · 데미지 일에는 "pat": 패턴 id 가 붙는다.
"""
import math
import random

from . import abilities as A
from . import attackfx as AF
from . import battle as B
from . import field as FD
from . import held as H
from . import movecalc as MC
from . import pokelogic as P
from . import raid_battle as R
from . import statusmoves as SM

STARS = (1, 2, 3, 4, 5)
TEAM_MAX = 3
# ★ 마다: 보스 레벨 (부르는 쪽이 보스 개체에 넣는다) · 판 시간(초) · 인원 한 명당 체력 배율
LEVEL_BY_STAR = {1: 60, 2: 63, 3: 66, 4: 70, 5: 74}
TIME_BY_STAR = {1: 240, 2: 240, 3: 270, 4: 300, 5: 300}
# 아래 셋은 tools/sim_rift.py 의 보기 전설로 맞춘 값 (★1 dumb ~70% · ★3 smart ~55% · ★5 smart 4인 ~25%).
# 전설마다 다르면 비공개 파일의 "hp" · "pace" · "power" 로 바꾼다.
HP_BASE_BY_STAR = {1: 2.6, 2: 2.6, 3: 2.6, 4: 3.2, 5: 3.4}
# 보스 게이지 배율 (인원별). 보스는 한 번에 한 사람만 친다 - 인원이 늘면 한 사람이 맞는 횟수가 줄어서 그만큼
# 빨리 움직인다 (한 사람이 받는 압박이 인원과 상관없이 비슷하게). 4인이면 보스 스피드 식의 0.6 배.
BOSS_PACE = {1: 0.18, 2: 0.27, 3: 0.45, 4: 0.6}
# 보스의 평범한 기술 위력 배율. 레벨이 10~24 높은 전설이라 그대로면 거의 한 방이다 - 평타는 줄이고
# 큰 한 방은 패턴(예고)에 맡긴다. 위력이 정해진 기술만 (분화처럼 체력으로 바뀌는 것은 그대로).
BOSS_POWER = {1: 0.4, 2: 0.4, 3: 0.4, 4: 0.4, 5: 0.4}

FILL_BASE = 4.5             # 스피드 100 이면 4.5초
FILL_EXP = 0.6
FILL_MIN = 2.2
FILL_MAX = 9.0
READY_WAIT = 10.0           # 준비가 된 뒤 이만큼 안 누르면 자동
PRI_GATE = 0.8              # 우선도 +1 이상 기술은 여기서
SWITCH_IN = 0.5             # 교체해 들어온 포켓몬의 게이지
FAINT_DELAY = 2.0           # 쓰러지고 다음 포켓몬까지
GUARD_SECS = 3.0            # 방어 · 버티기 · 날따름의 창
PULSE = 8.0                 # 턴 끝 처리 간격
FLINCH_GATE = 0.8           # 풀죽음은 맞은 쪽 게이지가 이 위일 때만
DEFAULT_TELE = 3.0
MIN_TELE = 0.5              # 기운으로 줄여도 이 밑으로는 안 (0 은 0 그대로)
DAY_TURNS = 10 ** 6         # 기운의 날씨 (판 내내)
EPS = 1e-6

CENTER_MOVES = ("FOLLOWME", "RAGEPOWDER", "SPOTLIGHT")
# 체력 비율로 깎는 기술은 '배율을 걸기 전 한 마리 몫' 체력을 기준으로 자른다. 안 그러면 죽기살기 한 번에
# ★5 보스가 거의 쓰러지고 분노의앞니가 반을 깎는다 (일격기는 레벨이 높은 보스에게 원래 안 듣는다).
HP_MOVES = {"ENDEAVOR": 1.0, "SUPERFANG": 0.5, "NATURESMADNESS": 0.5, "RUINATION": 0.5,
            "GUARDIANOFALOLA": 0.75, "PAINSPLIT": 0.5}
# 균열 보스에게 통하지 않는 것 (12/13 끝까지 한 판에서 찾음 - 그대로 두면 팬텀 한 마리가 ★5 를 한 번에 닫는다):
# 길동무 · 원념은 사람 쪽에 걸리는 순간 풀고, 보스에게 붙은 멸망 카운트는 지운다.
NO_BOSS_CONDS = {"destinybond": "길동무", "grudge": "원념"}
GUARD_CONDS = ("protect", "endure", "magiccoat", "snatch")
TURN_CONDS = ("magiccoat", "snatch", "electrify", "rose", "fell", "roost")
WEATHERS = ("sun", "rain", "sand", "hail", "snow")
STAT_KEYS = ("atk", "def", "spa", "spd", "spe", "acc", "eva")
BASE_KEYS = ("hp", "atk", "def", "spa", "spd", "spe")

KINDS = ("nuke", "mark", "stance", "absorb", "weather", "room", "haste", "shield", "channel",
         "freeze", "rewind", "wake", "gap", "form", "rage")
MOD_KINDS = ("weather", "heal_mult", "mark_extra", "boss_gauge", "no_priority", "boss_no_status",
             "crit_up", "type_bonus", "gauge_all", "tele_short")
# 시간이 있는 종류 (끝이 따로 있다)
LASTING = ("stance", "absorb", "room", "channel", "shield", "freeze", "gap", "wake")
TRIGGERS = ("hp", "time", "every", "after", "form")
AFTER_ON = ("start", "end", "cut", "held")

# 종류마다 params 의 기본값 (필수인 것은 None)
DEFAULTS = {
    "nuke": {"move": None, "power": 1.0, "weather": {}, "guard": True, "sure": True},
    "mark": {"move": None, "power": 1.0, "weather": {}, "guard": True, "sure": True, "pick": "raid",
             "redirect": True},
    "stance": {"cat": None, "first": "physical", "secs": 8.0, "ratio": 1.0},
    "absorb": {"type": None, "secs": 8.0, "ratio": 1.0},
    "weather": {"weather": None, "pulses": 5},
    "room": {"secs": 10.0},
    "haste": {"every": 10.0, "step": 0.1, "max": 1.5},
    "shield": {"secs": 15.0, "size": None, "pace": 0.85, "min": 0.08, "max": 0.45, "roar": 0.45},
    "channel": {"secs": 10.0, "need": 3, "fail": None},
    "freeze": {"count": 1, "secs": 12.0, "guard": False},
    "rewind": {"above": 0.3, "back": 20.0},
    "wake": {"secs": 40.0, "slow": 0.5, "fast": 1.4, "stats": {"atk": 1, "spe": 1}, "hp": None},
    "gap": {"secs": 4.0, "mult": 1.5},
    "form": {"name": None, "species": None, "base": None, "types": None, "moves": None, "ability": None,
             "heal": 0.0, "reset": False},
    "rage": {"stats": {"atk": 2, "spa": 2}},
}
MOD_DEFAULTS = {
    "weather": {"weather": None},
    "heal_mult": {"mult": 0.5, "who": "all"},
    "mark_extra": {"n": 1},
    "boss_gauge": {"mult": 1.2},
    "no_priority": {},
    "boss_no_status": {},
    "crit_up": {"stages": 1},
    "type_bonus": {"per": 0.02, "max": 1.3},
    "gauge_all": {"mult": 1.15},
    "tele_short": {"secs": 1.0},
}
REQUIRED = {"nuke": ("move",), "mark": ("move",), "stance": ("cat",), "absorb": ("type",),
            "weather": ("weather",), "channel": ("fail",), "form": ("name",)}


def fill_secs(speed, inverted=False):
    """게이지가 0 에서 1 까지 차는 초."""
    s = max(1.0, float(speed))
    r = (s / 100.0) if inverted else (100.0 / s)
    return max(FILL_MIN, min(FILL_MAX, FILL_BASE * r ** FILL_EXP))


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _starred(v):
    return isinstance(v, (list, tuple)) and len(v) == 5 and all(_num(x) for x in v)


def by_star(v, star):
    """★ 별 값 풀기: 숫자 다섯 개 목록이면 그 ★ 의 것, dict 면 안쪽까지. 나머지는 그대로."""
    if _starred(v):
        return v[int(star) - 1]
    if isinstance(v, dict):
        return dict((k, by_star(x, star)) for k, x in v.items())
    if isinstance(v, list):
        return [by_star(x, star) for x in v]
    return v


def _norm(key):
    return "".join(c for c in str(key or "").upper() if c.isalnum()) or None


# ---------------------------------------------------------------- 게이지
class Gauge(object):
    """0 -> 1 로 차는 막대. t0 에 v 였고 초당 rate 씩 찬다 (1 에서 멈춘다)."""
    __slots__ = ("v", "t0", "rate")

    def __init__(self, v=0.0, t0=0.0, rate=0.0):
        self.v, self.t0, self.rate = float(v), float(t0), float(rate)

    def at(self, t):
        if self.rate <= 0:
            return min(1.0, self.v)
        return min(1.0, self.v + self.rate * max(0.0, t - self.t0))

    def anchor(self, t, rate):
        """지금 값으로 다시 묶고 속도를 바꾼다 (속도가 바뀌는 일이 있을 때마다)."""
        self.v = self.at(t)
        self.t0 = t
        self.rate = max(0.0, rate)

    def put(self, t, v):
        self.v, self.t0 = float(v), t

    def full_at(self):
        if self.v >= 1.0 - EPS:
            return self.t0
        if self.rate <= 0:
            return None
        return self.t0 + (1.0 - self.v) / self.rate


class Seat(object):
    """한 자리의 실시간 상태. 포켓몬은 raid_battle.Player 가 든다."""

    def __init__(self):
        self.g = Gauge()
        self.ready_at = None        # 준비가 된 시각 (자동까지 10초를 센다)
        self.wait_until = None      # 쓰러진 뒤 다음 포켓몬이 나오는 시각
        self.frozen_until = None    # 얼음 표식이 저절로 녹는 시각
        self.guard_until = None     # 방어 창이 닫히는 시각
        self.last_act = -1.0
        self.auto = 0
        self.out_said = False


class Pat(object):
    """★ 별 값을 푼 패턴 하나."""

    def __init__(self, d, star, short=0.0):
        self.id = str(d["id"])
        self.kind = d["kind"]
        self.name = d.get("name") or self.id
        self.stars = int(d.get("stars") or 1)
        self.trig = by_star(dict(d.get("trigger") or {}), star)
        tele = float(by_star(d.get("tele", DEFAULT_TELE), star))
        if tele > 0 and short:
            tele = max(MIN_TELE, tele - short)
        self.tele = tele
        p = dict(DEFAULTS[self.kind])
        p.update(by_star(dict(d.get("params") or {}), star))
        self.params = p
        trig = self.trig
        if trig.get("max") is not None:
            self.max = int(trig["max"])
        elif "hp" in trig or "time" in trig:
            self.max = 1
        else:
            self.max = None
        self.fired = 0
        self.pending = False        # 계기가 왔고 delay 를 기다리는 중
        self.flip = 0               # stance alt 의 차례


class RiftDuel(R.RaidDuel):
    """레이드의 한 사람 판 + 패턴이 잠깐 바꿔 쓰는 기술(move_over) · 급소 기운(crit_plus)."""

    move_over = None
    crit_plus = 0

    def move_of(self, key):
        o = self.move_over
        if o and key in o:
            return o[key]
        md = B.Battle.move_of(self, key)
        if self.crit_plus and md and MC.attacks(md):
            return dict(md, crit=(md.get("crit") or 0) + self.crit_plus)
        return md


class _Raid(R.RaidBattle):
    """판 묶음은 raid 그대로. Battle 만 RiftDuel 로 바꿔 끼운다 (속성을 더하지 않는 아들이라 클래스만 바꾼다)."""

    def _wire(self):
        R.RaidBattle._wire(self)
        for p in self.players:
            p.bt.__class__ = RiftDuel


class _Center(object):
    """statusmoves.h_singles_fail 이 넘기는 곳 (bt.double). 날따름 · 분노가루 · 스포트라이트만 받는다."""

    def __init__(self, rift, i):
        self.rift, self.i = rift, i

    def ally_move(self, k, who, user, ev):
        if who != "me" or k not in CENTER_MOVES:
            ev.append({"t": "msg", "who": who, "text": "하지만 실패했다!"})
            return True
        return self.rift._center(self.i, k, user, ev)


# ---------------------------------------------------------------- 판
class RiftBattle(object):

    def __init__(self, dex, players, boss, star, legend, mods, seed=None, mult=None):
        """players: [{"uid", "name", "team": [mon x1~3 (이미 Lv.50)], "keystone", "zring", "tera_orb"}]
        boss: 보스 개체 (레벨은 ★ 대로 이미 맞춤). legend: 비공개 파일의 그 전설. mods: 그날의 기운.
        mult: 체력 배율 (None 이면 ★ · 인원으로)."""
        if not players:
            raise ValueError("참가자가 없습니다.")
        star = int(star)
        if star not in STARS:
            raise ValueError("★ 는 1~5 입니다.")
        legend = legend or {}
        probs = validate_legend(legend, dex) + validate_mods(mods or [], dex)
        if probs:
            raise ValueError("균열 자료가 잘못되었습니다: " + " / ".join(probs[:6]))
        self.dex = dex
        self.star = star
        self.legend = legend
        self.rng = random.Random(seed) if seed is not None else random.Random()
        self.mods = [{"kind": m["kind"], "name": m.get("name") or m["kind"],
                      "params": self._mod_params(m)} for m in (mods or [])]
        self.mod = dict((m["kind"], m["params"]) for m in self.mods)
        boss = dict(boss)
        if legend.get("moves"):
            boss["moves"] = list(legend["moves"])
        n = len(players)
        if mult is None:
            base = by_star(legend["hp"], star) if legend.get("hp") is not None else HP_BASE_BY_STAR[star]
            mult = float(base) * n
        self.hp_mult = float(mult)
        tuples = []
        for k, p in enumerate(players):
            team = list(p.get("team") or [])[:TEAM_MAX]
            tuples.append((p.get("uid") if p.get("uid") is not None else k + 1, p.get("name"), team))
        self.rb = _Raid(dex, boss, tuples, hp_mult=self.hp_mult, max_rounds=10 ** 6,
                        double_from=99, rng=self.rng)
        self.boss = self.rb.boss
        self.field = self.rb.field
        self.players = self.rb.players
        for k, (p, src) in enumerate(zip(self.players, players)):
            p.keystone = bool(src.get("keystone"))
            p.zring["me"] = bool(src.get("zring"))
            p.tera_orb["me"] = bool(src.get("tera_orb"))
            p.bt.keystone["me"] = p.keystone
            p.bt.double = _Center(self, k)
        self.seats = [Seat() for _ in self.players]
        short = float(self.mod["tele_short"]["secs"]) if "tele_short" in self.mod else 0.0
        self.pats = [Pat(d, star, short) for d in (legend.get("patterns") or [])
                     if int(d.get("stars") or 1) <= star]
        self.pace = float(by_star(legend.get("pace", 1.0), star))
        self.power = float(by_star(legend["power"], star)) if legend.get("power") is not None \
            else BOSS_POWER[star]
        self.secs = float(by_star(legend["time"], star)) if legend.get("time") is not None \
            else float(TIME_BY_STAR[star])
        # 시각
        self.origin = 0.0
        self.t = 0.0
        self.started = False
        self.over = None
        self.bg = Gauge()           # 보스 게이지
        self.boss_last = -1.0
        self.boss_guard_until = None
        self.side_guard_until = None
        self.center = None          # {"p", "until"} 날따름 창
        self.next_pulse = None
        # 패턴
        self.queue = []             # [{"pat", "repeat", "exclude"}]
        self.sched = []             # [[시각, 차례, pat, 무엇]]
        self._seq = 0
        self.tele = None
        self.stance = None
        self.absorb = None
        self.room_until = None
        self.haste = None
        self.shield_fx = None
        self.channel = None
        self.gap = None
        self.wake = None
        self.form = None
        self.raged = False
        self.frozen_by = {}         # 자리 -> 얼린 패턴 id
        self.hp_log = []            # [(시각, 체력)] 되감기가 본다
        self.type_mult = 1.0
        self._room_id = None
        self._mons = None           # 일 하나 전의 자리별 포켓몬 (heal_mult)
        self._rested = False        # 보스가 스스로 잠잤다 (boss_no_status 가 둔다)

    # ---------------- 도우미 ----------------
    def _mod_params(self, m):
        p = dict(MOD_DEFAULTS.get(m["kind"]) or {})
        p.update(by_star(dict(m.get("params") or {}), self.star))
        return p

    def _rel(self, now):
        return now - self.origin

    def _active(self, i):
        """이 자리에 지금 서 있는 포켓몬이 있나 (나간 사람 · 구경 · 교체 기다림은 아님)."""
        p = self.players[i]
        return (not p.left and not p.wiped() and p.mon.alive()
                and self.seats[i].wait_until is None)

    def _inverted(self):
        return (self.room_until is not None) != bool(self.field.room("trickroom"))

    def _seat_rate(self, i):
        s = self.seats[i]
        if self.over or not self._active(i) or s.frozen_until is not None or s.ready_at is not None:
            return 0.0
        p = self.players[i]
        mult = float(self.mod["gauge_all"]["mult"]) if "gauge_all" in self.mod else 1.0
        return mult / fill_secs(p.bt.speed("me"), self._inverted())

    def boss_mult(self):
        """보스 게이지 배율 (기운 · 가속 · 슬로스타트 · 인원 · 전설)."""
        m = self.pace * BOSS_PACE.get(len(self.players), BOSS_PACE[4])
        if "boss_gauge" in self.mod:
            m *= float(self.mod["boss_gauge"]["mult"])
        if "gauge_all" in self.mod:
            m *= float(self.mod["gauge_all"]["mult"])
        if self.haste:
            m *= self.haste["mult"]
        if self.wake:
            m *= self.wake["fast"] if self.wake["awake"] else self.wake["slow"]
        return m

    def _boss_paused(self):
        return bool(self.over or not self.boss.alive() or self.tele or self.channel or self.gap)

    def _boss_rate(self):
        if self._boss_paused():
            return 0.0
        bt = self.players[0].bt
        return self.boss_mult() / fill_secs(bt.speed("foe"), self._inverted())

    def _rerate(self, now):
        for i, s in enumerate(self.seats):
            s.g.anchor(now, self._seat_rate(i))
        self.bg.anchor(now, self._boss_rate())

    def gauge(self, i, t=None):
        """자리 i 의 게이지 값 (보는 쪽 · 시뮬레이터)."""
        return self.seats[i].g.at(self.t if t is None else max(float(t), self.t))

    def priority(self, i, key):
        p = self.players[i]
        return SM.priority(p.bt, p.mon, p.bt.move_of(key))

    def gate(self, i, key):
        """이 기술을 쓸 수 있는 게이지 문턱."""
        return PRI_GATE if self.priority(i, key) >= 1 else 1.0

    def mod_block(self, i, key):
        """오늘의 기운 때문에 못 쓰는 기술이면 까닭. 아니면 None."""
        if "no_priority" not in self.mod or key == B.STRUGGLE:
            return None
        p = self.players[i]
        md = p.bt.move_of(key)
        if self.priority(i, key) >= 1 and A.aims_at_foe(md):
            return "오늘의 기운 때문에 상대를 노리는 우선도 기술은 쓸 수 없다!"
        return None

    def _guarded(self, i):
        return bool(self.players[i].mon.cond.get("protect"))

    def _tag(self, events, i, now):
        for e in events:
            if i is not None:
                e.setdefault("p", i)
            e.setdefault("at", round(now, 3))
        return events

    def _say(self, ev, now, text, **kw):
        e = {"t": "msg", "text": text, "at": round(now, 3)}
        e.update(kw)
        ev.append(e)

    def _weather(self):
        return self.players[0].bt.weather()

    # ---------------- 시작 ----------------
    def start(self, t=0.0):
        """첫 일 (등장 · 기운 · 자리 · 날씨 · 시작하자마자 오는 패턴)."""
        if self.started:
            return []
        t = float(t)
        self.started = True
        self.origin = self.t = t
        self._snap()
        ev = [{"t": "intro", "boss": self.boss.mon["species"], "name": self.boss.name,
               "num": (self.boss.species or {}).get("num"), "star": self.star,
               "text": "균열 너머에서 %s 이(가) 나타났다! (★%d)" % (self.boss.name, self.star)}]
        if self.mods:
            ev.append({"t": "mods", "mods": [{"kind": m["kind"], "name": m["name"]} for m in self.mods],
                       "text": "오늘의 기운: %s" % " · ".join(m["name"] for m in self.mods)})
        if "weather" in self.mod:
            w = self.mod["weather"]["weather"]
            self.field.weather, self.field.weather_turns = w, DAY_TURNS
            ev.append({"t": "weather", "weather": w, "text": FD.WEATHER_START.get(w, "날씨가 바뀌었다!")})
        for i, p in enumerate(self.players):
            ev.append(self.rb._out_event(i, "가랏! %s!" % p.mon.name))
        self.rb._entry_abilities(ev)
        if "type_bonus" in self.mod:
            tb = self.mod["type_bonus"]
            kinds = set()
            for p in self.players:
                for f in p.team:
                    kinds.update(f.orig_types())
            self.type_mult = min(float(tb["max"]), 1.0 + float(tb["per"]) * len(kinds))
        self.next_pulse = t + PULSE
        for pat in self.pats:
            tr = pat.trig
            if "time" in tr:
                self._plan(t + float(tr["time"]) + float(tr.get("delay") or 0), pat, "fire")
                pat.pending = True
            elif "every" in tr:
                first = tr.get("from")
                first = float(tr["every"]) if first is None else float(first)
                self._plan(t + first + float(tr.get("delay") or 0), pat, "every")
        self.hp_log.append((t, self.boss.hp))
        self._tag(ev, None, t)
        self._settle(t, ev)
        self._run(t, ev)
        return ev

    # ---------------- 시계 ----------------
    def advance(self, t):
        """t(판 시작부터 지난 초, 늘어나기만)까지 일어난 일을 시각 순서대로."""
        ev = []
        if not self.started:
            ev.extend(self.start(self.origin))
        self._run(float(t), ev)
        return ev

    def _run(self, limit, ev):
        n = 0
        while self.over is None:
            nxt = self._next(limit)
            if nxt is None:
                break
            when, _rank, _k, kind, arg = nxt
            n += 1
            if n > 20000:
                raise RuntimeError("균열 엔진이 같은 자리를 맴돈다 (%s @ %.3f)" % (kind, when))
            when = max(when, self.t)
            self._rerate(when)
            self.t = when
            self._snap()
            got = []
            self._handle(kind, arg, when, got)
            self._tag(got, None, when)
            self._settle(when, got)
            ev.extend(got)
        if limit > self.t:
            self.t = limit

    def _next(self, limit):
        cands = []

        def add(when, rank, k, kind, arg=None):
            if when is not None and when <= limit + EPS:
                cands.append((when, rank, k, kind, arg))

        for i, s in enumerate(self.seats):
            p = self.players[i]
            if p.left or p.wiped():
                continue
            if s.wait_until is not None:
                add(s.wait_until, 0, i, "enter", i)
                continue
            if s.guard_until is not None:
                add(s.guard_until, 1, i, "guard", i)
            if s.frozen_until is not None:
                add(s.frozen_until, 2, i, "thaw", i)
                continue
            if s.ready_at is None:
                if s.g.rate > 0 or s.g.v >= 1.0 - EPS:
                    add(s.g.full_at(), 8, i, "ready", i)
            else:
                add(s.ready_at + READY_WAIT, 9, i, "auto", i)
        if self.boss_guard_until is not None:
            add(self.boss_guard_until, 1, 90, "bguard")
        if self.side_guard_until is not None:
            add(self.side_guard_until, 1, 91, "sguard")
        if self.center is not None:
            add(self.center["until"], 1, 92, "center")
        fx = (("stance", self.stance and self.stance["until"]),
              ("absorb", self.absorb and self.absorb["until"]),
              ("room", self.room_until),
              ("gap", self.gap and self.gap["until"]),
              ("channel", self.channel and self.channel["until"]),
              ("shield", self.shield_fx and self.shield_fx["until"]),
              ("wake", self.wake and not self.wake["awake"] and self.wake["until"]),
              ("haste", self.haste and self.haste["mult"] < self.haste["max"] - EPS
               and self.haste["next"]))
        for k, (name, when) in enumerate(fx):
            if when:
                add(when, 3, k, "fx", name)
        for row in self.sched:
            add(row[0], 4, row[1], "trigger", row)
        if self.tele is not None:
            add(self.tele["until"], 5, 0, "tele")
        if self.next_pulse is not None:
            add(self.next_pulse, 6, 0, "pulse")
        if self.bg.rate > 0:
            add(self.bg.full_at(), 7, 0, "boss")
        add(self.origin + self.secs, 10, 0, "limit")
        if not cands:
            return None
        return min(cands, key=lambda c: (c[0], c[1], c[2]))

    def _handle(self, kind, arg, now, ev):
        if kind == "enter":
            self._enter(arg, now, ev)
        elif kind == "guard":
            self._drop_guard(arg)
        elif kind == "bguard":
            for c in GUARD_CONDS:
                self.boss.cond.pop(c, None)
            self.boss_guard_until = None
        elif kind == "sguard":
            self.field.clear_turn_guards()
            self.side_guard_until = None
        elif kind == "center":
            self.center = None
        elif kind == "thaw":
            self._thaw(arg, now, ev, None)
        elif kind == "fx":
            self._fx_end(arg, now, ev)
        elif kind == "trigger":
            self.sched.remove(arg)
            self._trigger(arg, now)
        elif kind == "tele":
            self._tele_end(now, ev)
        elif kind == "pulse":
            self.next_pulse = now + PULSE
            self._pulse(now, ev)
        elif kind == "boss":
            self._boss_act(now, ev)
        elif kind == "ready":
            self._ready(arg, now, ev)
        elif kind == "auto":
            self._auto(arg, now, ev)
        elif kind == "limit":
            self._finish("timeout", now, ev)

    # ---------------- 정리 (일 하나가 끝날 때마다) ----------------
    def _settle(self, now, ev):
        if self.over:
            return
        self._heal_cut(ev)
        self._no_status(ev)
        if not self.hp_log or self.hp_log[-1][1] != self.boss.hp:
            self.hp_log.append((now, self.boss.hp))
        if self.shield_fx is not None and self.rb.shield is None:
            pid = self.shield_fx["id"]
            self.shield_fx = None
            self._resolved(pid, "cut", now)
            self._resolved(pid, "end", now)
        if not self.boss.alive():
            if not any(e.get("t") == "faint" and e.get("who") == "foe" for e in ev):
                self.boss.ab["fainted"] = True
                ev.append({"t": "faint", "who": "foe", "at": round(now, 3),
                           "text": "%s 은(는) 쓰러졌다!" % self.boss.name})
            return self._finish("won", now, ev)
        for i, p in enumerate(self.players):
            s = self.seats[i]
            if p.left or s.wait_until is not None or p.mon.alive():
                continue
            if s.frozen_until is not None:
                self._thaw(i, now, ev, None)
            s.ready_at = None
            self._drop_guard(i)
            p.choice = None
            if p.wiped():
                if not s.out_said:
                    s.out_said = True
                    ev.append({"t": "out", "p": i, "at": round(now, 3),
                               "text": "%s 님의 포켓몬이 모두 쓰러졌다..." % p.name})
            else:
                s.wait_until = now + FAINT_DELAY
        if not any(p.counts() for p in self.players):
            return self._finish("lost", now, ev)
        self._hp_watch(now, ev)
        self._kick(now, ev)
        self._rerate(now)

    def _finish(self, result, now, ev):
        if self.over:
            return
        self.over = result
        self.tele = None
        self.queue = []
        text = {"won": "%s 을(를) 쓰러뜨렸다! 균열이 닫힌다..." % self.boss.name,
                "lost": "모두 쓰러졌다...",
                "timeout": "%s 은(는) 균열 너머로 사라져 버렸다..." % self.boss.name}[result]
        ev.append({"t": "over", "result": result, "text": text, "at": round(now, 3)})
        for s in self.seats:
            s.g.anchor(now, 0.0)
        self.bg.anchor(now, 0.0)

    # ---------------- 자리 ----------------
    def _enter(self, i, now, ev):
        p, s = self.players[i], self.seats[i]
        s.wait_until = None
        if p.left or p.wiped():
            return
        got = []
        self.rb._switch(i, p.alive_slots()[0], got)
        s.g.put(now, 0.0)
        s.ready_at = None
        ev.extend(self._tag(got, i, now))

    def _ready(self, i, now, ev):
        s, p = self.seats[i], self.players[i]
        s.g.put(now, 1.0)
        s.ready_at = now
        ev.append({"t": "ready", "p": i, "at": round(now, 3)})
        if s.frozen_until is not None:
            return
        mon = p.mon
        if SM.must_stay(mon) or mon.bide:
            # 반동 · 날뛰기 · 두 턴 기술의 둘째 턴 · 참기: 고를 것이 없다 - 바로 나간다
            key = SM.locked_move(mon, p.bt) or (mon.bide and "BIDE") or p.bt.usable(mon)[0]
            p.choice = ("move", key)
            self._do(i, now, ev)

    def _auto(self, i, now, ev):
        p, s = self.players[i], self.seats[i]
        key = self.auto_choice(i)
        try:
            self.rb.choose(i, "move", key)
        except ValueError:
            p.choice = ("move", key)
        s.auto += 1
        p.auto += 1
        ev.append({"t": "auto", "p": i, "at": round(now, 3),
                   "text": "%s 님 대신 %s 이(가) 알아서 움직였다!" % (p.name, p.mon.name)})
        self._do(i, now, ev)

    def auto_choice(self, i):
        """시간 안에 못 누른 사람 대신. 지금 가장 센 기술 (raid.auto_choice + 기운이 막는 기술은 뺀다)."""
        p = self.players[i]
        bt = p.bt
        pool = [k for k in bt.usable(p.mon) if not self.mod_block(i, k)] or bt.usable(p.mon)
        best, score = None, -1.0
        for key in pool:
            md = bt.move_of(key)
            if not MC.attacks(md):
                continue
            d = bt.estimate(p.mon, self.boss, key) * AF.ai_mult(bt, MC.key(md), md, p.mon, self.boss)
            if d > score:
                best, score = key, d
        return best or pool[0]

    def _drop_guard(self, i):
        f = self.players[i].mon
        for c in GUARD_CONDS:
            f.cond.pop(c, None)
        self.seats[i].guard_until = None

    def _end_guards(self):
        """보스가 한 번 움직였다 - 방어 · 버티기 · 와이드가드 · 날따름 창이 닫힌다."""
        for i in range(len(self.players)):
            self._drop_guard(i)
        for k in FD.TURN_ONLY:
            self.field.sides["me"].pop(k, None)
        self.side_guard_until = None
        self.center = None

    def _note_guard(self, now, i=None):
        """방금 행동이 방어 계열을 세웠으면 창을 연다."""
        if i is None:
            if any(self.boss.cond.get(c) for c in GUARD_CONDS):
                self.boss_guard_until = now + GUARD_SECS
            if any(self.field.sides["foe"].get(k) for k in FD.TURN_ONLY):
                self.side_guard_until = now + GUARD_SECS
            return
        if any(self.players[i].mon.cond.get(c) for c in GUARD_CONDS):
            self.seats[i].guard_until = now + GUARD_SECS
        if any(self.field.sides["me"].get(k) for k in FD.TURN_ONLY):
            self.side_guard_until = now + GUARD_SECS

    def _open_turn(self, bt, f, guards=True):
        """이 포켓몬의 '턴' 을 연다 (Battle.begin_turn 의 한 마리 몫 - 방어는 양쪽을 지우지 않는다)."""
        f.cond["outTurns"] = int(f.cond.get("outTurns") or 0) + 1
        for c in TURN_CONDS:
            f.cond.pop(c, None)
        if guards:
            for c in GUARD_CONDS:
                f.cond.pop(c, None)
        bt.z_want = {}
        bt.turn_open = True
        AF.sky_drop_tick(bt)
        bt.pending = {}             # 기습 · 힘껏펀치: 상대가 무엇을 할지 모른다 (실패시키지 않는다)
        bt.acted = set()
        bt._suppress_weather()

    # ---------------- 행동 ----------------
    def act(self, i, choice, t):
        """i 자리의 행동. choice = {"kind": "move", "move", "mega", "z", "tera"} | {"kind": "switch", "slot"}.
        준비가 안 됐거나 틀리면 ValueError."""
        ev = self.advance(t)
        now = self.t
        if self.over:
            raise ValueError("이미 끝난 판입니다.")
        i = int(i)
        if not 0 <= i < len(self.players):
            raise ValueError("그런 자리는 없습니다.")
        p, s = self.players[i], self.seats[i]
        if p.left:
            raise ValueError("판에서 나갔습니다.")
        if p.wiped():
            raise ValueError("포켓몬이 모두 쓰러졌습니다.")
        if not self._active(i):
            raise ValueError("다음 포켓몬이 나오는 중입니다.")
        if s.frozen_until is not None:
            raise ValueError("%s 은(는) 얼어붙어 움직일 수 없습니다." % p.mon.name)
        choice = choice or {}
        kind = choice.get("kind")
        if kind == "move":
            self.rb.choose(i, "move", choice.get("move"), mega=bool(choice.get("mega")),
                           z=bool(choice.get("z")), tera=bool(choice.get("tera")))
            key = p.choice[1]
            why = self.mod_block(i, key)
            gate = self.gate(i, key)
        elif kind == "switch":
            slot = choice.get("slot")
            if slot is None:
                raise ValueError("바꿀 포켓몬을 고르세요.")
            self.rb.choose(i, "switch", int(slot))
            why, gate = None, 1.0
        else:
            raise ValueError("무엇을 할지 알 수 없습니다.")
        if why or s.g.at(now) < gate - EPS:
            p.choice = None
            p.mega_req = p.tera_req = p.z_req = False
            raise ValueError(why or "아직 게이지가 차지 않았습니다.")
        self._rerate(now)
        self._snap()
        got = []
        self._do(i, now, got)
        self._tag(got, None, now)
        self._settle(now, got)
        self._run(now, got)             # 이 행동이 바로 부른 것 (예고 0 인 빈틈 · 녹음 ...)
        ev.extend(got)
        return ev

    def _do(self, i, now, ev):
        """적어 둔 행동(p.choice)을 지금 한다."""
        p, s = self.players[i], self.seats[i]
        kind, val = p.choice
        got = []
        old_slot = p.slot
        if kind == "switch":
            self._drop_guard(i)
            self.rb._switch(i, val, got)
            s.g.put(now, SWITCH_IN)
        else:
            self._move(i, val, now, got)
            # 유턴 · 볼트체인지로 바뀌었으면 새 포켓몬은 0 에서 (그 행동이 공격이었다)
            s.g.put(now, 0.0)
        if p.slot != old_slot and kind != "switch":
            self.seats[i].guard_until = None
        p.choice = None
        p.mega_req = p.tera_req = p.z_req = False
        s.ready_at = None
        s.last_act = now
        ev.extend(self._tag(got, i, now))

    def _move(self, i, key, now, got):
        p = self.players[i]
        bt, mon, boss = p.bt, p.mon, self.boss
        self._open_turn(bt, mon)
        mon.moved_second = self.boss_last > self.seats[i].last_act
        if p.mega_req:
            bt.mega_step({"me": True}, got)
        if p.tera_req:
            bt.tera_step({"me": True}, got)
        bt.z_request("me", key, p.z_req)
        if key != B.STRUGGLE and mon.pp.get(key, 0) <= 0:
            key = bt.usable(mon)[0]
        if mon.held:
            key = H.force_move(mon, key, got, "me", bt)
        before = boss.hp
        n0 = len(got)
        if "crit_up" in self.mod:
            bt.crit_plus = int(self.mod["crit_up"]["stages"])
        try:
            bt._use("me", mon, boss, key, got)
        finally:
            bt.crit_plus = 0
        self._no_cheese(mon, got)
        mon.flinched = False
        mon.hurt = None
        self.rb._tag(got, i)
        self._after_hit(i, mon, key, before, got, n0, now)
        self._note_guard(now, i)
        if boss.flinched and self.bg.at(now) < FLINCH_GATE:
            boss.flinched = False            # 보스가 곧 움직일 참이 아니었다 - 본가의 '먼저 움직인 쪽' 이 아니다

    def _used(self, got, n0, who="me"):
        """이번 행동에서 실제로 나간 기술의 일 (손가락흔들기 · 잠꼬대는 불려 나온 것)."""
        last = None
        for e in got[n0:]:
            if e.get("t") == "move" and e.get("who") == who:
                last = e
        return last

    def _type_cat(self, i, mon, mv, key):
        """나간 기술의 실제 타입 · 분류. 일의 moveType 은 도구 · 날씨까지 본 타입이고 특성(스킨 ...)은 뺀 것이라
        특성만 더 본다."""
        if mv is None:
            return None, None
        mt, cat = mv.get("moveType"), mv.get("cat")
        md = self.players[i].bt.move_of(mon.cond.get("lastMove") or key) or {}
        if mt and md and not md.get("_z"):
            mt = A.move_type(mon, dict(md, type=mt)) or mt
        return mt, cat

    def _after_hit(self, i, user, key, before, got, n0, now):
        """사람의 기술이 보스에게 한 일을 패턴 · 기운대로 고친다 (흡수 · 반사 · 빈틈 · 타입 보너스 · 막 · 끊기 · 녹이기)."""
        boss, rb, p = self.boss, self.rb, self.players[i]
        used = self._used(got, n0)
        self._hp_move_cap(used, before, got, n0)
        dealt = max(0, before - boss.hp)
        mt, cat = self._type_cat(i, user, used, key)
        credit = 0
        if dealt and mt and self.absorb and mt == self.absorb["type"]:
            heal = int(dealt * float(self.absorb["ratio"]))
            boss.hp = min(boss.maxhp, before + heal)
            rb._fix_boss_hp(got)
            for e in got[n0:]:
                if e.get("t") == "hit" and e.get("target") == "foe":
                    e["absorbed"] = True
            got.append({"t": "heal", "who": "foe", "p": i, "amount": boss.hp - before, "hp": boss.hp,
                        "maxhp": boss.maxhp, "absorb": True,
                        "text": "%s 은(는) %s 타입 공격을 흡수했다!" % (boss.name, self.dex.type_name(mt))})
        elif dealt and cat and self.stance and cat == self.stance["cat"]:
            boss.hp = before
            rb._fix_boss_hp(got)
            back = max(1, int(dealt * float(self.stance["ratio"])))
            for e in got[n0:]:
                if e.get("t") == "hit" and e.get("target") == "foe":
                    e["reflected"] = True
            if user.alive():
                d = min(user.hp, back)
                user.hp -= d
                got.append({"t": "chip", "who": "me", "p": i, "damage": d, "hp": user.hp,
                            "maxhp": user.maxhp, "reflect": True,
                            "text": "반사 자세! %s 은(는) 공격을 그대로 돌려받았다!" % user.name})
                if not user.alive() and not user.ab.get("fainted"):
                    user.ab["fainted"] = True
                    got.append({"t": "faint", "who": "me", "p": i,
                                "text": "%s 은(는) 쓰러졌다!" % user.name})
        else:
            mult = self.type_mult * (float(self.gap["mult"]) if self.gap else 1.0)
            if dealt and boss.alive() and abs(mult - 1.0) > EPS:
                extra = int(round(dealt * mult)) - dealt
                boss.hp = max(0, min(boss.maxhp, boss.hp - extra))
                hits = [e for e in got[n0:] if e.get("t") == "hit" and e.get("target") == "foe"]
                left = extra
                for k, e in enumerate(hits):        # 보여주는 데미지도 같은 배율 (합이 체력 변화와 맞게)
                    add = left if k == len(hits) - 1 else int(e.get("damage", 0) * (mult - 1.0))
                    e["damage"] = e.get("damage", 0) + add
                    left -= add
            credit = rb._guard(before, got, i)
            rb._fix_boss_hp(got)
            if dealt and mt and self.channel:
                self._channel_hit(mt, now, got)
        p.damage += credit
        if mt == "FIRE" and self.frozen_by:
            for k in sorted(self.frozen_by):
                if k != i:
                    self._thaw(k, now, got, i)

    def _hp_move_cap(self, used, before, got, n0):
        """HP_MOVES 가 깎은 것을 한 마리 몫 체력 기준으로 자른다."""
        if used is None:
            return
        frac = None
        for k, f in HP_MOVES.items():
            if used.get("move") == self.dex.move_name(k):
                frac = f
        boss = self.boss
        dealt = before - boss.hp
        if frac is None or dealt <= 0:
            return
        cap = max(1, int(boss.maxhp / max(1.0, self.hp_mult) * frac))
        if dealt <= cap:
            return
        boss.hp = before - cap
        hits = [e for e in got[n0:] if e.get("t") == "hit" and e.get("target") == "foe"]
        if hits:
            hits[-1]["damage"] = max(0, hits[-1].get("damage", 0) - (dealt - cap))

    def leave(self, i, t):
        """스스로 나간다. 남은 사람끼리 계속한다."""
        ev = self.advance(t)
        now = self.t
        i = int(i)
        p, s = self.players[i], self.seats[i]
        if p.left or self.over:
            return ev
        self._snap()
        got = []
        if s.frozen_until is not None:
            self._thaw(i, now, got, None)
        p.left = True
        p.choice = None
        s.ready_at = s.wait_until = None
        self._drop_guard(i)
        got.append({"t": "leave", "p": i, "who": "me", "text": "%s 님이 균열에서 물러났다." % p.name})
        self._tag(got, i, now)
        self._settle(now, got)
        self._run(now, got)
        ev.extend(got)
        return ev

    # ---------------- 날따름 ----------------
    def _center(self, i, k, user, ev):
        now = self.t
        boss = self.boss
        if k == "RAGEPOWDER" and ("GRASS" in boss.types() or A.has(boss, "OVERCOAT")
                                  or (boss.held and H.powder_safe(boss))):
            ev.append({"t": "msg", "who": "me", "text": "%s 에게는 분노가루가 통하지 않는다!" % boss.name})
            return True
        tl = self.tele
        if (tl is not None and tl["kind"] == "mark" and tl["target"] != i
                and tl["pat"].params.get("redirect", True)):
            tl["target"], tl["targets"] = i, [i]
            ev.append({"t": "msg", "who": "me",
                       "text": "%s 은(는) 주목의 대상이 되었다! 표식이 옮겨 왔다!" % user.name})
            ev.append({"t": "tele", "id": tl["id"], "kind": tl["kind"], "name": tl["name"],
                       "secs": round(max(0.0, tl["until"] - now), 3), "target": i, "targets": [i],
                       "redirect": True})
        else:
            ev.append({"t": "msg", "who": "me", "text": "%s 은(는) 주목의 대상이 되었다!" % user.name})
        self.center = {"p": i, "until": now + GUARD_SECS}
        return True

    # ---------------- 보스 ----------------
    def _boss_act(self, now, ev):
        self.bg.put(now, 0.0)
        boss = self.boss
        targets = [i for i in range(len(self.players)) if self._active(i)]
        if not targets or not boss.alive():
            return
        if self.center is not None and self.center["p"] in targets:
            i = self.center["p"]
        else:
            i = self.rb._pick_target(targets)
        p = self.players[i]
        bt = p.bt
        self._open_turn(bt, boss)
        self.boss_guard_until = None
        boss.moved_second = self.seats[i].last_act > self.boss_last
        key = bt.choose_for(boss, p.mon, "trainer")
        got = []
        if boss.held:
            key = H.force_move(boss, key, got, "foe", bt)
        md = bt.move_of(key)
        if md and md.get("power") and MC.attacks(md) and abs(self.power - 1.0) > EPS:
            bt.move_over = {key: dict(md, power=max(1, int(round(md["power"] * self.power))))}
        try:
            bt._use("foe", boss, p.mon, key, got)
        finally:
            bt.move_over = None
        self._no_cheese(None, got)
        boss.flinched = False
        boss.hurt = None
        if p.mon.flinched and self.seats[i].g.at(now) < FLINCH_GATE:
            p.mon.flinched = False
        self.boss_last = now
        self._end_guards()
        self._note_guard(now)
        ev.extend(self._tag(got, i, now))

    def _strike(self, now, seats, prm, pid, ev, label=None):
        """패턴의 한 방 (대기술 · 표식 · 끊기 실패). seats 의 지금 포켓몬을 차례로 친다."""
        boss = self.boss
        key = prm["move"]
        md = self.dex.move(key) or {}
        mult = float(prm.get("power", 1.0)) * float((prm.get("weather") or {}).get(self._weather(), 1.0))
        over = dict(md)
        if md.get("power"):
            over["power"] = max(1, int(round(md["power"] * mult)))
        if prm.get("sure", True):
            over["acc"] = 0
        guard = prm.get("guard", True)
        if not guard:
            over["flags"] = [f for f in (md.get("flags") or []) if f != "protect"]
        if label:
            ev.append({"t": "msg", "who": "foe", "text": label, "pat": pid, "at": round(now, 3)})
        for i in seats:
            if not self._active(i) or not boss.alive():
                continue
            p = self.players[i]
            got = []
            if guard and self._guarded(i):
                got.append({"t": "move", "who": "foe", "name": boss.name, "move": self.dex.move_name(key),
                            "moveType": md.get("type"), "cat": md.get("cat"),
                            "text": "%s 의 %s!" % (boss.name, self.dex.move_name(key))})
                got.append({"t": "msg", "who": "me",
                            "text": "%s 은(는) 공격으로부터 몸을 지켰다!" % p.mon.name})
            else:
                p.bt.move_over = {key: over}
                try:
                    p.bt._use("foe", boss, p.mon, key, got, called=True)
                finally:
                    p.bt.move_over = None
                self._no_cheese(None, got)
            for e in got:
                e.setdefault("pat", pid)
            ev.extend(self._tag(got, i, now))
        self.boss_last = now
        self._end_guards()

    def _roar(self, ratio, now, ev, pid):
        """막을 못 깼을 때의 한 방 (raid._roar 에 배율). 막을 수 없다."""
        ev.append({"t": "roar", "who": "foe", "pat": pid, "at": round(now, 3),
                   "text": "%s 이(가) 크게 포효했다!" % self.boss.name})
        for i, p in enumerate(self.players):
            if not self._active(i):
                continue
            f = p.mon
            if A.has(f, "MAGICGUARD"):
                continue
            d = max(1, int(f.maxhp * float(ratio)))
            f.hp = max(0, f.hp - d)
            ev.append({"t": "chip", "who": "me", "p": i, "damage": d, "hp": f.hp, "maxhp": f.maxhp,
                       "pat": pid, "at": round(now, 3), "text": "%s 은(는) 포효에 휩쓸렸다!" % f.name})
            if not f.alive():
                f.ab["fainted"] = True
                ev.append({"t": "faint", "who": "me", "p": i, "at": round(now, 3),
                           "text": "%s 은(는) 쓰러졌다!" % f.name})

    # ---------------- 맥박 (턴 끝) ----------------
    def _no_cheese(self, mon, got):
        """균열 보스에게 통하지 않는 것을 지운다 (NO_BOSS_CONDS · 보스의 멸망 카운트). mon 은 방금 움직인 사람 쪽."""
        boss = self.boss
        if boss.cond.pop("perish", None) is not None:
            got.append({"t": "msg", "who": "foe",
                        "text": "%s 에게는 멸망의 카운트가 새겨지지 않는다!" % boss.name})
        if mon is None:
            return
        for c, kr in sorted(NO_BOSS_CONDS.items()):
            if mon.cond.pop(c, None):
                got.append({"t": "msg", "who": "me", "text": "균열의 전설에게는 %s 이(가) 통하지 않는다!" % kr})

    def _residual_cap(self, before, eot):
        """턴 끝에 보스가 잃은 체력(독 · 맹독 · 화상 · 저주 · 씨뿌리기 · 날씨 · 소금절이 ...)을 '배율을 걸기 전 한
        마리 몫' 으로 줄인다 (HP_MOVES 와 같은 규칙). 엔진은 이것들을 최대 체력의 비율로 깎는데 보스의 최대
        체력은 배율로 불어 있어서, 그대로 두면 고스트 저주 하나가 8초마다 1/4 씩 - ★5 도 30초 남짓에 쓰러진다.
        씨뿌리기로 사람이 받은 회복도 같은 비율로 줄인다."""
        boss = self.boss
        loss = before - boss.hp
        if loss <= 0 or self.hp_mult <= 1.0 + EPS:
            return
        keep = max(1, int(round(loss / self.hp_mult)))
        if keep >= loss:
            return
        ratio = keep / float(loss)
        boss.hp = max(0, before - keep)
        if boss.alive():
            boss.ab.pop("fainted", None)
        left = keep
        chips = [e for e in eot if e.get("t") == "chip" and e.get("who") == "foe" and e.get("damage")]
        for k, e in enumerate(chips):
            d = left if k == len(chips) - 1 else min(left, max(1, int(round(e["damage"] * ratio))))
            e["damage"] = max(0, d)
            left -= e["damage"]
        for e in eot:
            if e.get("t") == "heal" and e.get("who") == "me" and e.get("p") is not None and "흡수" in (e.get("text") or ""):
                p = self.players[e["p"]] if 0 <= e["p"] < len(self.players) else None
                amt = int(e.get("amount") or 0)
                new = max(1, int(round(amt * ratio)))
                if p is not None and p.mon is not None and amt > new:
                    p.mon.hp = max(1, p.mon.hp - (amt - new))
                    e["amount"], e["hp"] = new, p.mon.hp
        self.rb._fix_boss_hp(eot)

    def _pulse(self, now, ev):
        ev.append({"t": "pulse", "at": round(now, 3)})
        self.field.clock = int(getattr(self.field, "clock", 0)) + 1
        boss_hp = self.boss.hp
        self.boss.cond.pop("perish", None)
        eot = []
        first = True
        for i, p in enumerate(self.players):
            if not p.counts():
                continue
            got = []
            p.bt._end_of_turn(got, sides=("me", "foe") if first else ("me",), field=first)
            eot.extend(self._tag(got, i, now))
            first = False
        if first:
            got = []
            self.players[0].bt._end_of_turn(got, sides=("foe",), field=True)
            eot.extend(self._tag(got, 0, now))
        self._residual_cap(boss_hp, eot)
        self.rb._guard(boss_hp, eot)
        ev.extend(eot)
        if "weather" in self.mod and not self.field.weather and not SM.strong_on(self.players[0].bt):
            w = self.mod["weather"]["weather"]
            self.field.weather, self.field.weather_turns = w, DAY_TURNS
            ev.append({"t": "weather", "weather": w, "at": round(now, 3),
                       "text": FD.WEATHER_START.get(w, "날씨가 바뀌었다!")})
            A.weather_changed(self.players[0].bt, ev)
        self.rb._sync_weather()

    # ---------------- 기운이 고치는 것 ----------------
    def _snap(self):
        """일 하나를 하기 전 자리마다 서 있던 포켓몬 (heal_mult 가 일을 그 포켓몬에 맞춘다)."""
        self._mons = [p.mon for p in self.players]

    def _fighter_of(self, e, cur):
        side = e.get("target") if e.get("t") == "hit" else e.get("who")
        if side == "foe":
            return self.boss
        if side == "me" and e.get("p") is not None and 0 <= e["p"] < len(cur):
            return cur[e["p"]]
        return None

    def _heal_cut(self, ev):
        """heal_mult: 이 묶음의 회복을 깎는다 (회복은 엔진 곳곳에서 나서 일을 보고 뒤에서 깎는다)."""
        hm = self.mod.get("heal_mult")
        if not hm:
            return
        mult, who = float(hm["mult"]), hm.get("who") or "all"
        debt = {}
        cur = list(self._mons or [p.mon for p in self.players])
        for e in ev:
            if e.get("t") == "switch" and e.get("who") == "me" and e.get("p") is not None \
                    and e.get("slot") is not None:
                cur[e["p"]] = self.players[e["p"]].team[e["slot"]]
            if e.get("_cut") or "hp" not in e:
                continue
            f = self._fighter_of(e, cur)
            if f is None:
                continue
            d = debt.get(id(f), (f, 0))[1]
            if d:
                e["hp"] = max(0, e["hp"] - d)
            if e.get("t") == "heal" and (who == "all" or (who == "boss") == (f is self.boss)):
                amt = int(e.get("amount") or 0)
                cut = amt - int(amt * mult)
                if cut > 0:
                    e["amount"] = amt - cut
                    e["hp"] = max(0, e["hp"] - cut)
                    d += cut
            e["_cut"] = True
            debt[id(f)] = (f, d)
        for f, d in debt.values():
            if d and f.alive():
                f.hp = max(1, f.hp - d)
        for e in ev:
            e.pop("_cut", None)

    def _no_status(self, ev):
        """boss_no_status: 보스에게 걸린 상태이상을 걷는다 (보스 스스로 잠자기는 둔다)."""
        b = self.boss
        if "boss_no_status" not in self.mod:
            return
        if not b.status:
            self._rested = False
            return
        rest = self.dex.move_name("REST")
        if any(e.get("t") == "move" and e.get("who") == "foe" and e.get("move") == rest for e in ev):
            self._rested = True
        if b.status == "sleep" and self._rested:
            return                           # 보스 스스로 잠자기
        for k, e in enumerate(ev):
            if e.get("t") == "ailment" and e.get("who") == "foe":
                ev[k] = dict((x, e[x]) for x in ("at", "p") if e.get(x) is not None)
                ev[k].update({"t": "msg", "who": "foe",
                              "text": "%s 은(는) 균열의 힘으로 상태이상을 떨쳐냈다!" % b.name})
        b.status = None
        b.sleep_turns = 0
        b.cond.pop("toxic", None)

    # ---------------- 패턴: 계기 ----------------
    def _plan(self, when, pat, what, extra=None):
        self._seq += 1
        self.sched.append([when, self._seq, pat, what, extra])

    def _trigger(self, row, now):
        _when, _seq, pat, what, extra = row
        pat.pending = False
        if what == "every" and (pat.max is None or pat.fired < pat.max):
            self._plan(row[0] + float(pat.trig["every"]), pat, "every")
        self._enqueue(pat, extra)

    def _enqueue(self, pat, extra=None, front=False, force=False):
        """줄에 세운다. force: 겹표식처럼 횟수 · 겹침을 안 보고 (세지도 않고) 세운다."""
        if not force:
            if pat.max is not None and pat.fired >= pat.max:
                return
            if any(q["pat"] is pat for q in self.queue):
                return                       # 이미 줄을 서 있다 - 이 번은 건너뛴다
            if self.tele is not None and self.tele["pat"] is pat:
                return
            pat.fired += 1
        item = {"pat": pat}
        item.update(extra or {})
        if front:
            self.queue.insert(0, item)
        else:
            self.queue.append(item)

    def _fire_later(self, pat, now):
        delay = float(pat.trig.get("delay") or 0)
        if delay > 0:
            pat.pending = True
            self._plan(now + delay, pat, "fire")
        else:
            self._enqueue(pat)

    def _resolved(self, pid, on, now):
        """패턴 pid 가 on(start · end · cut · held)에 닿았다 - after 계기들."""
        for pat in self.pats:
            tr = pat.trig
            if tr.get("after") == pid and (tr.get("on") or "start") == on:
                if pat.max is None or pat.fired < pat.max:
                    self._fire_later(pat, now)

    def _hp_watch(self, now, ev):
        frac = self.boss.hp / float(self.boss.maxhp or 1)
        for pat in self.pats:
            x = pat.trig.get("hp")
            if x is not None and not pat.pending and pat.fired == 0 and frac <= float(x) + EPS:
                self._fire_later(pat, now)
        w = self.wake
        if w and not w["awake"] and w.get("hp") is not None and frac <= float(w["hp"]) + EPS:
            self._wake_up(now, ev)

    def _kick(self, now, ev):
        """예고가 비었으면 줄의 다음 패턴을 띄운다."""
        guard = 0
        while self.tele is None and self.queue and not self.gap and not self.over and self.boss.alive():
            guard += 1
            if guard > 50:
                break
            item = self.queue.pop(0)
            self._tele_start(item, now, ev)

    def _targets(self, pat, item):
        """표식 · 얼음 표식이 찍을 자리."""
        alive = [i for i in range(len(self.players)) if self._active(i)]
        if pat.kind == "freeze":
            alive = [i for i in alive if self.seats[i].frozen_until is None]
            n = max(1, int(pat.params.get("count") or 1))
            if len(alive) <= n:
                return alive
            return sorted(self.rng.sample(alive, n))
        if not alive:
            return []
        ex = [i for i in alive if i not in (item.get("exclude") or ())]
        pool = ex or alive
        if self.center is not None and self.center["p"] in pool:
            return [self.center["p"]]
        pick = pat.params.get("pick") or "raid"
        if len(pool) == 1:
            return pool
        if pick == "random":
            return [self.rng.choice(pool)]
        if pick == "top":
            return [max(pool, key=lambda i: (self.players[i].damage, -i))]
        if pick == "low":
            return [min(pool, key=lambda i: (self.players[i].mon.hp / float(self.players[i].mon.maxhp), i))]
        return [self.rb._pick_target(pool)]

    def _tele_start(self, item, now, ev):
        pat = item["pat"]
        targets = []
        if pat.kind in ("mark", "freeze"):
            targets = self._targets(pat, item)
            if not targets:
                return                       # 찍을 사람이 없다 - 그냥 지나간다
        self.tele = {"id": pat.id, "kind": pat.kind, "name": pat.name, "pat": pat, "start": now,
                     "until": now + pat.tele, "secs": pat.tele,
                     "target": targets[0] if pat.kind == "mark" else None, "targets": targets,
                     "repeat": item.get("repeat")}
        if pat.kind == "mark" and item.get("repeat") is None and "mark_extra" in self.mod:
            self.tele["repeat"] = int(self.mod["mark_extra"]["n"])
        if pat.tele > 0:
            ev.append({"t": "tele", "id": pat.id, "kind": pat.kind, "name": pat.name,
                       "secs": round(pat.tele, 3), "target": self.tele["target"], "targets": list(targets),
                       "at": round(now, 3), "text": pat.name})

    def _tele_end(self, now, ev):
        tl = self.tele
        self.tele = None
        if tl["secs"] > 0:
            ev.append({"t": "teleEnd", "id": tl["id"], "at": round(now, 3)})
        self._effect(tl, now, ev)

    # ---------------- 패턴: 효과 ----------------
    def _effect(self, tl, now, ev):
        pat = tl["pat"]
        k, prm, pid = pat.kind, pat.params, pat.id
        at = round(now, 3)
        boss = self.boss
        bt0 = self.players[0].bt
        instant = True
        if k == "nuke":
            self._strike(now, range(len(self.players)), prm, pid, ev)
        elif k == "mark":
            i = tl["target"]
            if i is None or not self._active(i):
                self._say(ev, now, "표식이 허공으로 흩어졌다.", pat=pid)
            else:
                self._strike(now, [i], prm, pid, ev)
            rep = tl.get("repeat") or 0
            if rep > 0 and self.over is None:
                self._enqueue(pat, {"repeat": rep - 1, "exclude": [i] if i is not None else []},
                              front=True, force=True)
        elif k == "stance":
            cat = prm["cat"]
            if cat == "alt":
                order = ["physical", "special"]
                if prm.get("first") == "special":
                    order.reverse()
                cat = order[pat.flip % 2]
                pat.flip += 1
            secs = float(prm["secs"])
            self.stance = {"cat": cat, "until": now + secs, "ratio": float(prm["ratio"]), "id": pid}
            ev.append({"t": "stance", "cat": cat, "secs": secs, "at": at,
                       "text": "%s 은(는) %s 공격을 되돌리는 자세를 취했다!"
                               % (boss.name, "물리" if cat == "physical" else "특수")})
            instant = False
        elif k == "absorb":
            secs = float(prm["secs"])
            t = prm["type"]
            self.absorb = {"type": t, "until": now + secs, "ratio": float(prm["ratio"]), "id": pid}
            ev.append({"t": "absorb", "type": t, "typeKr": self.dex.type_name(t), "secs": secs, "at": at,
                       "text": "%s 은(는) %s 타입 공격을 빨아들인다!" % (boss.name, self.dex.type_name(t))})
            instant = False
        elif k == "weather":
            w = prm["weather"]
            if SM.strong_on(bt0):
                self._say(ev, now, "하지만 날씨는 바뀌지 않았다!", pat=pid)
            else:
                self.field.weather, self.field.weather_turns = w, int(prm["pulses"])
                ev.append({"t": "weather", "weather": w, "at": at, "pat": pid,
                           "text": FD.WEATHER_START.get(w, "날씨가 바뀌었다!")})
                A.weather_changed(bt0, ev)
                self.rb._sync_weather()
        elif k == "room":
            secs = float(prm["secs"])
            self.room_until = max(self.room_until or 0.0, now + secs)
            self._room_id = pid
            ev.append({"t": "room", "secs": secs, "at": at,
                       "text": "시공이 뒤틀렸다! 느린 포켓몬일수록 게이지가 빨리 찬다!"})
            instant = False
        elif k == "haste":
            h = self.haste or {"mult": 1.0}
            h.update({"step": float(prm["step"]), "max": float(prm["max"]), "every": float(prm["every"]),
                      "next": now + float(prm["every"])})
            h["mult"] = min(h["max"], h["mult"] + h["step"])
            self.haste = h
            ev.append({"t": "haste", "mult": round(h["mult"], 3), "at": at,
                       "text": "%s 의 움직임이 빨라졌다!" % boss.name})
        elif k == "shield":
            self._shield_up(prm, now, ev, pid)
            instant = False
        elif k == "channel":
            secs = float(prm["secs"])
            need = int(prm["need"])
            self.channel = {"need": need, "got": [], "until": now + secs, "fail": prm["fail"], "id": pid}
            ev.append({"t": "channel", "need": need, "got": 0, "secs": secs, "at": at,
                       "text": "%s 이(가) 기를 모으기 시작했다! 서로 다른 타입 %d가지로 끊어라!"
                               % (boss.name, need)})
            instant = False
        elif k == "freeze":
            secs = float(prm["secs"])
            for i in tl["targets"]:
                if not self._active(i) or self.seats[i].frozen_until is not None:
                    continue
                if prm.get("guard") and self._guarded(i):
                    self._say(ev, now, "%s 은(는) 얼음 표식을 막아 냈다!" % self.players[i].mon.name,
                              p=i, who="me", pat=pid)
                    continue
                self.seats[i].frozen_until = now + secs
                self.frozen_by[i] = pid
                ev.append({"t": "freeze", "p": i, "secs": secs, "at": at, "pat": pid,
                           "text": "%s 은(는) 얼어붙었다! 동료의 불꽃이 필요하다!" % self.players[i].mon.name})
            if self.frozen_by:
                instant = False
        elif k == "rewind":
            frac = boss.hp / float(boss.maxhp)
            past = self._hp_at(now - float(prm["back"]))
            if frac > float(prm["above"]) + EPS and past > boss.hp:
                boss.hp = past
                ev.append({"t": "rewind", "hp": boss.hp, "maxhp": boss.maxhp, "secs": float(prm["back"]),
                           "at": at, "text": "%s 이(가) 시간을 되감았다! 체력이 되돌아갔다!" % boss.name})
                self._resolved(pid, "held", now)
            else:
                self._say(ev, now, "%s 은(는) 시간을 되감지 못했다!" % boss.name, pat=pid)
                self._resolved(pid, "cut", now)
        elif k == "wake":
            self.wake = {"until": now + float(prm["secs"]), "slow": float(prm["slow"]),
                         "fast": float(prm["fast"]), "stats": prm.get("stats") or {}, "hp": prm.get("hp"),
                         "awake": False, "id": pid}
            self._say(ev, now, "%s 은(는) 아직 제 힘을 내지 못한다..." % boss.name, pat=pid)
            instant = False
        elif k == "gap":
            secs = float(prm["secs"])
            self.gap = {"until": now + secs, "mult": float(prm["mult"]), "id": pid}
            ev.append({"t": "gap", "secs": secs, "mult": float(prm["mult"]), "at": at,
                       "text": "%s 에게 빈틈이 생겼다!" % boss.name})
            instant = False
        elif k == "form":
            self._change_form(prm, now, ev, pid)
        elif k == "rage":
            got = []
            for st, n in sorted((prm.get("stats") or {}).items()):
                bt0._change_stat(boss, st, int(n), got, "foe")
            self.raged = True
            ev.append({"t": "rage", "who": "foe", "at": at, "pat": pid,
                       "text": "%s 이(가) 분노하기 시작했다!" % boss.name})
            ev.extend(self._tag(got, 0, now))
        self._resolved(pid, "start", now)
        if instant:
            self._resolved(pid, "end", now)

    def _fx_end(self, name, now, ev):
        at = round(now, 3)
        if name == "stance":
            pid = self.stance["id"]
            self.stance = None
            ev.append({"t": "stance", "cat": None, "secs": 0, "at": at, "text": "반사 자세가 풀렸다."})
            self._resolved(pid, "end", now)
        elif name == "absorb":
            pid = self.absorb["id"]
            self.absorb = None
            ev.append({"t": "absorb", "type": None, "typeKr": None, "secs": 0, "at": at,
                       "text": "흡수가 끝났다."})
            self._resolved(pid, "end", now)
        elif name == "room":
            self.room_until = None
            ev.append({"t": "room", "secs": 0, "at": at, "text": "뒤틀린 시공이 원래대로 돌아왔다!"})
            self._resolved(self._room_id, "end", now)
        elif name == "gap":
            pid = self.gap["id"]
            self.gap = None
            ev.append({"t": "gap", "secs": 0, "mult": 1.0, "at": at,
                       "text": "%s 이(가) 자세를 바로잡았다." % self.boss.name})
            self._resolved(pid, "end", now)
        elif name == "channel":
            ch = self.channel
            self.channel = None
            ev.append({"t": "msg", "who": "foe", "at": at,
                       "text": "%s 이(가) 기를 다 모았다!" % self.boss.name})
            fails = ch["fail"] if isinstance(ch["fail"], list) else [ch["fail"]]
            for f in fails:
                self._channel_fail(f, now, ev, ch["id"])
            self._resolved(ch["id"], "held", now)
            self._resolved(ch["id"], "end", now)
        elif name == "shield":
            fx = self.shield_fx
            self.shield_fx = None
            if self.rb.shield is not None:
                self.rb.shield = None
                ev.append({"t": "shieldHeld", "at": at,
                           "text": "보호막을 깨지 못했다! %s 이(가) 힘을 터뜨린다!" % self.boss.name})
                self._roar(fx["roar"], now, ev, fx["id"])
                self.boss_last = now
                self._end_guards()
                self._resolved(fx["id"], "held", now)
            self._resolved(fx["id"], "end", now)
        elif name == "wake":
            self._wake_up(now, ev)
        elif name == "haste":
            h = self.haste
            h["mult"] = min(h["max"], h["mult"] + h["step"])
            h["next"] = now + h["every"]
            ev.append({"t": "haste", "mult": round(h["mult"], 3), "at": at,
                       "text": "%s 의 움직임이 더 빨라졌다!" % self.boss.name})

    def _wake_up(self, now, ev):
        w = self.wake
        w["awake"] = True
        ev.append({"t": "wake", "at": round(now, 3), "text": "%s 이(가) 깨어났다! 본래의 힘을 되찾았다!"
                   % self.boss.name})
        got = []
        for st, n in sorted((w.get("stats") or {}).items()):
            self.players[0].bt._change_stat(self.boss, st, int(n), got, "foe")
        ev.extend(self._tag(got, 0, now))
        self._resolved(w["id"], "end", now)

    def _hp_at(self, when):
        hp = self.boss.maxhp
        for t, v in self.hp_log:
            if t <= when + EPS:
                hp = v
            else:
                break
        return hp

    def _shield_up(self, prm, now, ev, pid):
        b = self.boss
        if prm.get("size") is not None:
            size = int(b.maxhp * float(prm["size"]))
        else:
            done = max(1, b.maxhp - b.hp)
            per = done / max(1.0, self._rel(now))
            size = int(per * float(prm["secs"]) * float(prm["pace"]))
            size = max(int(b.maxhp * float(prm["min"])), min(int(b.maxhp * float(prm["max"])), size))
        size = max(1, size)
        secs = float(prm["secs"])
        self.rb.shield = {"hp": size, "max": size, "rounds": 0, "from": 0}
        self.shield_fx = {"until": now + secs, "roar": float(prm["roar"]), "id": pid}
        ev.append({"t": "shieldUp", "hp": size, "maxhp": size, "secs": secs, "at": round(now, 3), "pat": pid,
                   "text": "%s 이(가) 보호막을 펼쳤다! %d초 안에 깨야 한다!" % (b.name, int(round(secs)))})

    def _channel_hit(self, mt, now, ev):
        ch = self.channel
        if mt in ch["got"]:
            return
        ch["got"].append(mt)
        n = len(ch["got"])
        ev.append({"t": "channel", "need": ch["need"], "got": n, "secs": round(max(0.0, ch["until"] - now), 3),
                   "type": mt, "typeKr": self.dex.type_name(mt), "at": round(now, 3)})
        if n >= ch["need"]:
            self.channel = None
            ev.append({"t": "channelCut", "at": round(now, 3),
                       "text": "%s 의 기 모으기를 끊어 냈다!" % self.boss.name})
            self._resolved(ch["id"], "cut", now)
            self._resolved(ch["id"], "end", now)

    def _channel_fail(self, f, now, ev, pid):
        k = f.get("kind")
        b = self.boss
        if k == "nuke":
            prm = dict(DEFAULTS["nuke"])
            prm.update(dict((x, y) for x, y in f.items() if x != "kind"))
            self._strike(now, range(len(self.players)), prm, pid, ev)
        elif k == "heal":
            amt = min(b.maxhp - b.hp, int(b.maxhp * float(f.get("ratio", 0.2))))
            if amt > 0 and b.alive():
                b.hp += amt
                ev.append({"t": "heal", "who": "foe", "amount": amt, "hp": b.hp, "maxhp": b.maxhp,
                           "pat": pid, "at": round(now, 3), "text": "%s 은(는) 모은 기로 체력을 회복했다!" % b.name})
        elif k == "boost":
            got = []
            for st, n in sorted((f.get("stats") or {}).items()):
                self.players[0].bt._change_stat(b, st, int(n), got, "foe")
            ev.extend(self._tag(got, 0, now))

    def _thaw(self, i, now, ev, by):
        s = self.seats[i]
        if s.frozen_until is None:
            return
        s.frozen_until = None
        pid = self.frozen_by.pop(i, None)
        e = {"t": "thaw", "p": i, "by": by, "at": round(now, 3),
             "text": ("%s 의 불꽃이 %s 의 얼음을 녹였다!" % (self.players[by].mon.name, self.players[i].mon.name))
             if by is not None else ("%s 의 얼음이 녹았다!" % self.players[i].mon.name)}
        ev.append(e)
        if s.ready_at is not None:
            s.ready_at = now                 # 언 동안은 자동까지의 10초도 멈춰 있었다
        if not self.frozen_by and pid:
            self._resolved(pid, "end", now)

    def _change_form(self, prm, now, ev, pid):
        b = self.boss
        mon = b.mon
        old_ability = b.ability

        def restat(sp):
            base = P.calc_all_stats(sp, P.effective_ivs(mon), mon.get("evs", {}), mon.get("level", 1),
                                    mon.get("nature", "HARDY"))
            base["hp"] = b.base["hp"]
            return base
        if prm.get("species"):
            sp = self.dex.get(prm["species"])
            b.species = sp
            b.base = restat(sp)
            b.types_override = None
            b._forms, b._blade = {}, None
            if sp.get("abil") and not prm.get("ability"):
                b.ability = _norm(sp["abil"][0])
        if prm.get("base"):
            sp = dict(b.species or {})
            base = dict(sp.get("base") or {})
            base.update(prm["base"])
            sp["base"] = base
            b.base = restat(sp)
        if prm.get("types"):
            b.types_override = list(prm["types"])
        if prm.get("ability"):
            b.ability = _norm(prm["ability"])
        if prm.get("moves"):
            b.moves = list(prm["moves"])
            b.pp = dict((m, (self.dex.move(m) or {}).get("pp", 5)) for m in b.moves)
            b.locked = None
            for c in ("rage", "charge2", "roll", "encore", "disable"):
                b.cond.pop(c, None)
        if prm.get("reset"):
            b.stages = dict((k, 0) for k in B.STAGE_KEYS)
        self.form = prm["name"]
        ev.append({"t": "form", "name": prm["name"], "types": [self.dex.type_name(t) for t in b.types()],
                   "typeIds": b.types(), "num": (b.species or {}).get("num"), "at": round(now, 3), "pat": pid,
                   "text": "%s 의 모습이 바뀌었다! (%s)" % (b.name, prm["name"])})
        if prm.get("heal"):
            amt = min(b.maxhp - b.hp, int(b.maxhp * float(prm["heal"])))
            if amt > 0:
                b.hp += amt
                ev.append({"t": "heal", "who": "foe", "amount": amt, "hp": b.hp, "maxhp": b.maxhp,
                           "pat": pid, "at": round(now, 3), "text": "%s 의 체력이 회복되었다!" % b.name})
        if b.ability != old_ability and b.ability_on:
            got = []
            bt0 = self.players[0].bt
            A.on_switch_in(bt0, b, "foe", got)
            SM.on_enter_abilities(bt0, b, "foe", got)
            ev.extend(self._tag(got, 0, now))
            self.rb._sync_weather()
        for pat in self.pats:
            f = pat.trig.get("form")
            if f is not None and f in (prm["name"], "*") and (pat.max is None or pat.fired < pat.max):
                self._fire_later(pat, now)

    # ---------------- 보여주기 ----------------
    def view(self, i=None, t=0.0):
        """화면에 줄 판 상태. i 가 있으면 그 사람의 기술 · 파티 · 기믹까지."""
        t = max(float(t or 0.0), self.t)
        rb, boss = self.rb, self.boss
        b = rb.side(boss, False)
        b["shield"] = None
        if rb.shield and self.shield_fx:
            b["shield"] = {"hp": rb.shield["hp"], "maxhp": rb.shield["max"],
                           "left": round(max(0.0, self.shield_fx["until"] - t), 3)}
        b["gauge"] = {"v": round(self.bg.at(t), 4), "rate": round(self.bg.rate, 5)}
        b["stance"] = ({"cat": self.stance["cat"], "left": round(max(0.0, self.stance["until"] - t), 3)}
                       if self.stance else None)
        b["absorb"] = ({"type": self.absorb["type"], "typeKr": self.dex.type_name(self.absorb["type"]),
                        "left": round(max(0.0, self.absorb["until"] - t), 3)} if self.absorb else None)
        b["form"] = self.form
        b["raged"] = self.raged
        players = []
        for k, p in enumerate(self.players):
            s = self.seats[k]
            mine = k == i
            players.append({
                "p": k, "uid": p.uid, "name": p.name, "slot": p.slot,
                "mon": rb.side(p.mon, mine),
                "team": [rb.side(f, mine) for f in p.team],
                "gauge": {"v": round(s.g.at(t), 4), "rate": round(s.g.rate, 5)},
                "ready": s.ready_at is not None and s.frozen_until is None,
                "frozen": s.frozen_until is not None,
                "frozenLeft": round(max(0.0, s.frozen_until - t), 3) if s.frozen_until is not None else 0,
                "waiting": s.wait_until is not None,
                "out": p.wiped() or p.left, "left": p.left,
                "damage": p.damage, "alive": len(p.alive_slots()),
            })
        tl = self.tele
        eff = {
            "room": round(max(0.0, self.room_until - t), 3) if self.room_until is not None else 0,
            "trickroom": bool(self.field.room("trickroom")),
            "inverted": self._inverted(),
            "haste": round(self.haste["mult"], 3) if self.haste else 1.0,
            "bossMult": round(self.boss_mult(), 3),
            "weather": self.players[0].bt.weather(), "terrain": self.field.terrain,
            "channel": ({"need": self.channel["need"], "got": len(self.channel["got"]),
                         "types": list(self.channel["got"]),
                         "left": round(max(0.0, self.channel["until"] - t), 3)} if self.channel else None),
            "gap": ({"left": round(max(0.0, self.gap["until"] - t), 3), "mult": self.gap["mult"]}
                    if self.gap else None),
            "wake": ({"awake": self.wake["awake"],
                      "left": 0 if self.wake["awake"] else round(max(0.0, self.wake["until"] - t), 3)}
                     if self.wake else None),
            "center": self.center["p"] if self.center else None,
            "pulseIn": round(max(0.0, self.next_pulse - t), 3) if self.next_pulse is not None else None,
            "typeBonus": round(self.type_mult, 3),
        }
        out = {
            "t": round(self._rel(t), 3), "timeLeft": round(max(0.0, self.origin + self.secs - t), 3),
            "limit": self.secs, "star": self.star,
            "legend": {"num": self.legend.get("num"), "name": self.legend.get("name")},
            "boss": b, "players": players, "me": i,
            "tele": ({"id": tl["id"], "kind": tl["kind"], "name": tl["name"],
                      "left": round(max(0.0, tl["until"] - t), 3), "secs": tl["secs"],
                      "target": tl["target"], "targets": list(tl["targets"])} if tl and tl["secs"] > 0 else None),
            "mods": [{"kind": m["kind"], "name": m["name"], "params": m["params"]} for m in self.mods],
            "effects": eff, "over": self.over,
        }
        if i is not None:
            p, s = self.players[i], self.seats[i]
            active = self._active(i) and s.frozen_until is None and not self.over
            moves = rb.moves_of(i)
            for m in moves:
                m["pri"] = self.priority(i, m["key"])
                m["gate"] = self.gate(i, m["key"])
                m["blocked"] = m.get("blocked") or self.mod_block(i, m["key"])
            out["moves"] = moves
            out["switches"] = ([k for k in p.alive_slots() if k != p.slot]
                               if active and not SM.trapped(p.bt, p.mon) and not SM.must_stay(p.mon) else [])
            out["canAct"] = active
            out["canMega"] = bool(active and p.bt.can_mega("me"))
            out["megaUsed"] = "me" in p.mega_done
            out["gimmick"] = B.gimmick_view(p.bt, "me", active)
        return out

    def damage_by_player(self):
        """기여 (기록용). 자리 순서."""
        return [{"p": i, "uid": p.uid, "name": p.name, "damage": p.damage, "auto": self.seats[i].auto,
                 "left": p.left} for i, p in enumerate(self.players)]


# ---------------------------------------------------------------- 자료 검사
def _is_num(v, lo=None, hi=None, integer=False):
    vals = list(v) if _starred(v) else [v]
    for x in vals:
        if not _num(x):
            return False
        if integer and float(x) != int(x):
            return False
        if lo is not None and x < lo:
            return False
        if hi is not None and x > hi:
            return False
    return True


def _check_stats(v, where, probs, base=False):
    keys = BASE_KEYS if base else STAT_KEYS
    if not isinstance(v, dict):
        probs.append("%s: {능력: 값} 이어야 합니다" % where)
        return
    for k, x in v.items():
        if k not in keys:
            probs.append("%s: 모르는 능력 '%s' (%s)" % (where, k, " ".join(keys)))
        elif not _is_num(x, -6 if not base else 1, 6 if not base else 255, integer=True):
            probs.append("%s.%s: %s 정수여야 합니다" % (where, k, "1~255" if base else "-6~6"))


def _check_move(dex, key, where, probs):
    if not isinstance(key, str) or not key:
        probs.append("%s: 기술 열쇠(문자열)여야 합니다" % where)
    elif dex is not None and not dex.move(key):
        probs.append("%s: 도감에 없는 기술 '%s'" % (where, key))


def _check_type(dex, t, where, probs):
    if not isinstance(t, str) or not t:
        probs.append("%s: 타입 열쇠(문자열)여야 합니다" % where)
    elif dex is not None and t not in (getattr(dex, "types", None) or {}):
        probs.append("%s: 도감에 없는 타입 '%s'" % (where, t))


def _unknown(d, allowed, where, probs):
    for k in d:
        if k not in allowed and not str(k).startswith("_") and k not in ("note", "desc"):
            probs.append("%s: 모르는 열쇠 '%s'" % (where, k))


def _check_strike(prm, where, probs, dex):
    _check_move(dex, prm.get("move"), where + ".move", probs)
    if "power" in prm and not _is_num(prm["power"], 0.05, 10):
        probs.append("%s.power: 0.05~10 숫자여야 합니다" % where)
    w = prm.get("weather")
    if w is not None:
        if not isinstance(w, dict):
            probs.append("%s.weather: {날씨: 배율} 이어야 합니다" % where)
        else:
            for k, x in w.items():
                if k not in WEATHERS:
                    probs.append("%s.weather: 모르는 날씨 '%s'" % (where, k))
                elif not _is_num(x, 0, 10):
                    probs.append("%s.weather.%s: 0~10 숫자여야 합니다" % (where, k))
    for b in ("guard", "sure", "redirect"):
        if b in prm and not isinstance(prm[b], bool):
            probs.append("%s.%s: true / false 여야 합니다" % (where, b))


def _check_params(kind, prm, where, probs, dex):
    if not isinstance(prm, dict):
        probs.append("%s: params 는 {} 이어야 합니다" % where)
        return
    _unknown(prm, DEFAULTS[kind], where, probs)
    for k in REQUIRED.get(kind, ()):
        if prm.get(k) is None:
            probs.append("%s: '%s' 가 꼭 있어야 합니다" % (where, k))

    def num(key, lo=None, hi=None, integer=False):
        if key in prm and prm[key] is not None and not _is_num(prm[key], lo, hi, integer):
            probs.append("%s.%s: %s~%s %s여야 합니다" % (where, key, lo, hi, "정수" if integer else "숫자"))

    if kind in ("nuke", "mark"):
        _check_strike(prm, where, probs, dex)
        if kind == "mark" and prm.get("pick", "raid") not in ("raid", "random", "top", "low"):
            probs.append("%s.pick: raid / random / top / low 중 하나" % where)
    elif kind == "stance":
        if prm.get("cat") is not None and prm["cat"] not in ("physical", "special", "alt"):
            probs.append("%s.cat: physical / special / alt 중 하나" % where)
        if prm.get("first", "physical") not in ("physical", "special"):
            probs.append("%s.first: physical / special 중 하나" % where)
        num("secs", 0.5, 120)
        num("ratio", 0, 5)
    elif kind == "absorb":
        if prm.get("type") is not None:
            _check_type(dex, prm["type"], where + ".type", probs)
        num("secs", 0.5, 120)
        num("ratio", 0, 5)
    elif kind == "weather":
        if prm.get("weather") is not None and prm["weather"] not in WEATHERS:
            probs.append("%s.weather: %s 중 하나" % (where, " / ".join(WEATHERS)))
        num("pulses", 1, 100, True)
    elif kind == "room":
        num("secs", 0.5, 120)
    elif kind == "haste":
        num("every", 1, 300)
        num("step", 0.01, 2)
        num("max", 1, 5)
    elif kind == "shield":
        num("secs", 1, 120)
        num("size", 0.01, 1)
        num("pace", 0.05, 5)
        num("min", 0, 1)
        num("max", 0, 1)
        num("roar", 0, 1)
    elif kind == "channel":
        num("secs", 1, 120)
        num("need", 1, 18, True)
        fail = prm.get("fail")
        if fail is not None:
            rows = fail if isinstance(fail, list) else [fail]
            for n, f in enumerate(rows):
                w = "%s.fail[%d]" % (where, n) if isinstance(fail, list) else where + ".fail"
                if not isinstance(f, dict) or f.get("kind") not in ("nuke", "heal", "boost"):
                    probs.append("%s: {\"kind\": nuke / heal / boost, ...} 이어야 합니다" % w)
                    continue
                if f["kind"] == "nuke":
                    _unknown(f, ("kind",) + tuple(DEFAULTS["nuke"]), w, probs)
                    _check_strike(f, w, probs, dex)
                elif f["kind"] == "heal":
                    _unknown(f, ("kind", "ratio"), w, probs)
                    if not _is_num(f.get("ratio", 0.2), 0, 1):
                        probs.append("%s.ratio: 0~1 숫자여야 합니다" % w)
                else:
                    _unknown(f, ("kind", "stats"), w, probs)
                    _check_stats(f.get("stats"), w + ".stats", probs)
    elif kind == "freeze":
        num("count", 1, 4, True)
        num("secs", 0.5, 120)
        if "guard" in prm and not isinstance(prm["guard"], bool):
            probs.append("%s.guard: true / false 여야 합니다" % where)
    elif kind == "rewind":
        num("above", 0, 1)
        num("back", 1, 600)
    elif kind == "wake":
        num("secs", 0, 600)
        num("slow", 0.05, 5)
        num("fast", 0.05, 5)
        num("hp", 0, 1)
        if "stats" in prm:
            _check_stats(prm["stats"], where + ".stats", probs)
    elif kind == "gap":
        num("secs", 0.5, 60)
        num("mult", 0.1, 10)
    elif kind == "form":
        if prm.get("name") is not None and (not isinstance(prm["name"], str) or not prm["name"]):
            probs.append("%s.name: 글이어야 합니다" % where)
        if prm.get("species") is not None:
            if not isinstance(prm["species"], str):
                probs.append("%s.species: 도감 열쇠(문자열)여야 합니다" % where)
            elif dex is not None and not dex.get(prm["species"]):
                probs.append("%s.species: 도감에 없는 종 '%s'" % (where, prm["species"]))
        if prm.get("base") is not None:
            _check_stats(prm["base"], where + ".base", probs, base=True)
        if prm.get("types") is not None:
            if not isinstance(prm["types"], list) or not 1 <= len(prm["types"]) <= 2:
                probs.append("%s.types: 타입 1~2개 목록이어야 합니다" % where)
            else:
                for t in prm["types"]:
                    _check_type(dex, t, where + ".types", probs)
        if prm.get("moves") is not None:
            if not isinstance(prm["moves"], list) or not 1 <= len(prm["moves"]) <= 4:
                probs.append("%s.moves: 기술 1~4개 목록이어야 합니다" % where)
            else:
                for m in prm["moves"]:
                    _check_move(dex, m, where + ".moves", probs)
        if prm.get("ability") is not None and not isinstance(prm["ability"], str):
            probs.append("%s.ability: 특성 열쇠(문자열)여야 합니다" % where)
        num("heal", 0, 1)
        if "reset" in prm and not isinstance(prm["reset"], bool):
            probs.append("%s.reset: true / false 여야 합니다" % where)
        if not any(prm.get(k) for k in ("species", "base", "types", "moves", "ability")):
            probs.append("%s: species / base / types / moves / ability 중 하나는 바꿔야 합니다" % where)
    elif kind == "rage":
        if "stats" in prm:
            _check_stats(prm["stats"], where + ".stats", probs)


def _check_trigger(tr, where, probs, ids):
    if not isinstance(tr, dict):
        probs.append("%s: trigger 는 {} 이어야 합니다" % where)
        return
    main = [k for k in TRIGGERS if k in tr]
    if len(main) != 1:
        probs.append("%s: hp / time / every / after / form 중 정확히 하나가 있어야 합니다 (지금 %s)"
                     % (where, ", ".join(main) or "없음"))
    _unknown(tr, TRIGGERS + ("from", "on", "delay", "max"), where, probs)
    if "hp" in tr and not _is_num(tr["hp"], 0.001, 1):
        probs.append("%s.hp: 0~1 (체력 비율) 이어야 합니다" % where)
    if "time" in tr and not _is_num(tr["time"], 0, 3600):
        probs.append("%s.time: 0 이상 초여야 합니다" % where)
    if "every" in tr and not _is_num(tr["every"], 2, 3600):
        probs.append("%s.every: 2초 이상이어야 합니다" % where)
    if "from" in tr:
        if "every" not in tr:
            probs.append("%s.from: every 와 같이만 씁니다" % where)
        elif not _is_num(tr["from"], 0, 3600):
            probs.append("%s.from: 0 이상 초여야 합니다" % where)
    if "after" in tr:
        if tr["after"] not in ids:
            probs.append("%s.after: 없는 패턴 '%s'" % (where, tr["after"]))
    if "on" in tr:
        if "after" not in tr:
            probs.append("%s.on: after 와 같이만 씁니다" % where)
        elif tr["on"] not in AFTER_ON:
            probs.append("%s.on: start / end / cut / held 중 하나" % where)
    if "form" in tr and (not isinstance(tr["form"], str) or not tr["form"]):
        probs.append("%s.form: 폼 이름(또는 \"*\")이어야 합니다" % where)
    if "delay" in tr and not _is_num(tr["delay"], 0, 600):
        probs.append("%s.delay: 0 이상 초여야 합니다" % where)
    if "max" in tr and not _is_num(tr["max"], 1, 1000, True):
        probs.append("%s.max: 1 이상 정수여야 합니다" % where)


def validate_legend(legend, dex=None):
    """전설 자료(비공개 파일의 한 전설)에서 틀린 곳. 글 목록 - 비었으면 맞다."""
    probs = []
    if not isinstance(legend, dict):
        return ["전설 자료는 {} 이어야 합니다"]
    if legend.get("moves") is not None:
        mv = legend["moves"]
        if not isinstance(mv, list) or not 1 <= len(mv) <= 4:
            probs.append("moves: 기술 1~4개 목록이어야 합니다")
        else:
            for m in mv:
                _check_move(dex, m, "moves", probs)
    if legend.get("hp") is not None and not _is_num(legend["hp"], 0.1, 100):
        probs.append("hp: 0.1~100 숫자 (또는 ★ 별 다섯 값)여야 합니다")
    if legend.get("time") is not None and not _is_num(legend["time"], 30, 3600):
        probs.append("time: 30~3600 초여야 합니다")
    if legend.get("pace") is not None and not _is_num(legend["pace"], 0.1, 5):
        probs.append("pace: 0.1~5 숫자여야 합니다")
    if legend.get("power") is not None and not _is_num(legend["power"], 0.05, 5):
        probs.append("power: 0.05~5 숫자여야 합니다")
    pats = legend.get("patterns", [])
    if not isinstance(pats, list):
        return probs + ["patterns: 목록이어야 합니다"]
    ids = []
    for n, d in enumerate(pats):
        if isinstance(d, dict) and isinstance(d.get("id"), str):
            ids.append(d["id"])
    for n, d in enumerate(pats):
        where = "patterns[%d]" % n
        if not isinstance(d, dict):
            probs.append("%s: {} 이어야 합니다" % where)
            continue
        pid = d.get("id")
        if not isinstance(pid, str) or not pid:
            probs.append("%s.id: 글이어야 합니다" % where)
        else:
            where = "패턴 '%s'" % pid
            if ids.count(pid) > 1:
                probs.append("%s: id 가 겹칩니다" % where)
        _unknown(d, ("id", "kind", "name", "stars", "trigger", "tele", "params"), where, probs)
        kind = d.get("kind")
        if kind not in KINDS:
            probs.append("%s.kind: 모르는 종류 '%s' (%s)" % (where, kind, " ".join(KINDS)))
            continue
        if not isinstance(d.get("name"), str) or not d.get("name"):
            probs.append("%s.name: 예고 글이 있어야 합니다" % where)
        if "stars" in d and not _is_num(d["stars"], 1, 5, True):
            probs.append("%s.stars: 1~5 정수여야 합니다" % where)
        if "tele" in d and not _is_num(d["tele"], 0, 10):
            probs.append("%s.tele: 0~10 초여야 합니다" % where)
        _check_trigger(d.get("trigger"), where + ".trigger", probs, ids)
        _check_params(kind, d.get("params", {}), where + ".params", probs, dex)
    # after 고리: 기다림(delay) · 예고(tele)가 모두 0 이면 같은 순간에 끝없이 돈다
    edges = {}
    for d in pats:
        if isinstance(d, dict) and isinstance(d.get("trigger"), dict) and d["trigger"].get("after"):
            edges.setdefault(d["trigger"]["after"], []).append(d)
    for d in pats:
        if not isinstance(d, dict) or not isinstance(d.get("id"), str):
            continue
        seen, stack = set(), [(d["id"], 0.0)]
        while stack:
            cur, wait = stack.pop()
            for nx in edges.get(cur, []):
                tr = nx.get("trigger") or {}
                w = wait + (float(tr.get("delay") or 0) if _num(tr.get("delay")) else 0) \
                    + (float(nx.get("tele", DEFAULT_TELE)) if _num(nx.get("tele", DEFAULT_TELE)) else 1)
                if nx.get("id") == d["id"]:
                    if w <= 0 and tr.get("max") is None:
                        probs.append("패턴 '%s': after 고리가 기다림 없이 돈다 (delay · tele · max 중 하나를 주세요)"
                                     % d["id"])
                    continue
                if nx.get("id") not in seen:
                    seen.add(nx.get("id"))
                    stack.append((nx.get("id"), w))
    return probs


def validate_mods(mods, dex=None):
    """오늘의 기운 목록에서 틀린 곳. 글 목록 - 비었으면 맞다."""
    probs = []
    if not isinstance(mods, list):
        return ["기운은 목록이어야 합니다"]
    kinds = []
    for n, m in enumerate(mods):
        where = "기운[%d]" % n
        if not isinstance(m, dict):
            probs.append("%s: {} 이어야 합니다" % where)
            continue
        k = m.get("kind")
        if k not in MOD_KINDS:
            probs.append("%s.kind: 모르는 기운 '%s' (%s)" % (where, k, " ".join(MOD_KINDS)))
            continue
        where = "기운 '%s'" % k
        if k in kinds:
            probs.append("%s: 같은 기운이 두 번 있습니다" % where)
        kinds.append(k)
        _unknown(m, ("kind", "name", "params"), where, probs)
        if m.get("name") is not None and not isinstance(m["name"], str):
            probs.append("%s.name: 글이어야 합니다" % where)
        prm = m.get("params") or {}
        if not isinstance(prm, dict):
            probs.append("%s.params: {} 이어야 합니다" % where)
            continue
        _unknown(prm, MOD_DEFAULTS[k], where + ".params", probs)

        def num(key, lo, hi, integer=False):
            if key in prm and not _is_num(prm[key], lo, hi, integer):
                probs.append("%s.params.%s: %s~%s %s여야 합니다" % (where, key, lo, hi, "정수" if integer else "숫자"))
        if k == "weather":
            if prm.get("weather") not in WEATHERS:
                probs.append("%s.params.weather: %s 중 하나가 꼭 있어야 합니다" % (where, " / ".join(WEATHERS)))
        elif k == "heal_mult":
            num("mult", 0, 2)
            if prm.get("who", "all") not in ("all", "players", "boss"):
                probs.append("%s.params.who: all / players / boss 중 하나" % where)
        elif k == "mark_extra":
            num("n", 1, 5, True)
        elif k in ("boss_gauge", "gauge_all"):
            num("mult", 0.2, 5)
        elif k == "crit_up":
            num("stages", 1, 3, True)
        elif k == "type_bonus":
            num("per", 0, 0.5)
            num("max", 1, 3)
        elif k == "tele_short":
            num("secs", 0, 10)
    return probs
