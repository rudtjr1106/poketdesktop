# -*- coding: utf-8 -*-
"""poketdesktop 서버.

야생 포켓몬 생성과 포획 판정은 전부 서버가 한다. 클라이언트는 결과만 받는다.
나중에 붙일 배틀/체육관도 같은 원칙이라야 서로 속이지 못한다.

야생 조우는 백그라운드 작업 없이 '물어볼 때 계산하는' 방식이다.
GET /api/wild 이 불릴 때 시간이 됐으면 풀숲을 만들고, 지났으면 정리한다.
"""
import datetime
import gzip
import hmac
import json
import os
import random
import sys
import threading
import time

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(_HERE), os.path.dirname(os.path.dirname(_HERE))):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from typing import Optional                # noqa: E402

from common import hide as HIDE            # noqa: E402
from common import korean                  # noqa: E402
from common import pokelogic as P          # noqa: E402
from common import sprite_fix as SF        # noqa: E402
from common import tint as TINT            # noqa: E402
from . import (achievements, airraid, arche, arche_routes, auth, avatar, battle_routes, board, board_routes, boosts, champion, cup, cup_routes, mega, config, db, deco_routes, deps, eggs,  # noqa: E402
               expedition, fishing, fishing_routes, focus, garden, garden_routes, item_routes, olympics, walkpts,
               errors, friendly, halloween, housekeep, items, live, live_routes, migrations, mypage, party, pvp, pvp_routes, pvp2_routes,
               raid, raid_routes, rift, rift_routes, season,
               guild, guild_routes, guild_war_routes, guild_ws, internal_routes,
               boss_routes, gym_routes, social, social_routes, stats, tm_routes, tms, troubles, visit, walk)

app = FastAPI(title="poketdesktop", version=config.VERSION)
app.include_router(battle_routes.router)
app.include_router(item_routes.router)
app.include_router(pvp_routes.router)
app.include_router(pvp2_routes.router)       # 2:2 랭크 (시즌 7)
app.include_router(social_routes.router)
app.include_router(tm_routes.router)
app.include_router(gym_routes.router)
app.include_router(boss_routes.router)          # 악당 출현 (시즌 4)
app.include_router(fishing_routes.router)       # 낚시 (시즌 7 - 연못 · 입질 · 챔질, 주간 대물 순위)
app.include_router(garden_routes.router)        # 열매 텃밭 (시즌 7 - 화분 셋 · 물 · 거두기 · 열매 먹이기)
app.include_router(raid_routes.router)
app.include_router(live_routes.router)
app.include_router(board_routes.router)
app.include_router(deco_routes.router)            # 꾸미기 (버전 2)
app.include_router(mypage.router)
app.include_router(avatar.router)
app.include_router(party.router)
app.include_router(friendly.router)
app.include_router(guild_war_routes.router)     # 길드전 (시즌 4). /api/guild/{gid}/... 보다 먼저 건다
app.include_router(guild_routes.router)
app.include_router(guild_ws.router)
app.include_router(internal_routes.router)        # 관리자 통로 - 서버 안(127.0.0.1)에서만 (2.0.x)
app.include_router(visit.router)               # 친구 집에 놀러 가기 · 친구 채팅 (1.11.0)
app.include_router(expedition.router)
app.include_router(focus.router)                # 포켓몬과 집중하기 (집중 타이머)
app.include_router(olympics.router)             # 포스크탑 올림픽 (평일 14:00 다 같이 경기)
app.include_router(airraid.router)              # 공습 (2.3.0 - 하루 한 번 낙하산 무리와 각개전투)
app.include_router(champion.router)             # 챔피언리그 - 독도 (관장 256곳을 다 이긴 사람끼리 실시간 배틀)
app.include_router(arche_routes.router)         # 아르케의 여섯 봉인 (2.4.0 - 시즌 6 이벤트)
app.include_router(rift_routes.router)          # 시간의 균열 (시즌 8 - 실시간 게이지 레이드)
app.include_router(cup_routes.router)           # 랜덤 배틀컵 (시즌 9 - 뽑은 여섯 마리로 실시간 1:1)
app.include_router(troubles.router)             # 앱이 배틀을 접은 까닭 (1.13.3)
app.include_router(stats.router)                # 밖에 보여 주는 숫자 셋 - 가입자 · 접속 중 · 최대 동시 접속 (인증 없음)

RNG = deps.RNG

# 실패 기록은 DB 에 둔다 (db.py 의 login_fail).
# 메모리에 두면 서버가 재시작할 때마다 초기화되어 방어가 풀린다.
# 비밀번호가 숫자 4자리(만 가지)라 시도 제한이 사실상 유일한 방어선이다.
# 5분에 5번까지만 틀릴 수 있다 — 전부 훑으려면 몇 년이 걸린다.
FAIL_WINDOW = 300
FAIL_LIMIT = 5


def dex():
    return deps.dex()


@app.on_event("startup")
def _startup():
    if config.WARM_SPRITES:
        import threading
        threading.Thread(target=_warm_sprites, daemon=True).start()
    db.init()
    migrations.run()
    internal_routes.make_key()          # 관리자 통로의 열쇠 - 뜰 때마다 새로 (2.0.x)
    # 새 앱 판이 나오면 붙어 있는 앱에 소켓으로 바로 알린다 (release_watch) - 운영 서버에서만
    if config.RELEASE_WATCH:
        from . import release_watch
        release_watch.start()
    # 길드 미션 보상은 저절로 들어온다 (1.10.3). 이 판으로 바뀌기 전에 오늘 이미 넘어 있던
    # 단계를 한 번 챙긴다 - 그 뒤로는 미션을 끝낼 때마다 guild.note 가 준다. 몇 번을 불러도
    # 같은 보상은 한 번만 나간다.
    try:
        sent = guild.settle_all()
        if sent:
            print("[guild] 오늘의 미션 보상 %d건을 보냈습니다" % len(sent))
    except Exception as e:                                  # noqa: BLE001
        print("[guild] 미션 보상을 챙기지 못했습니다: %r" % (e,))
    # 게시판의 패치노트 글 (1.9.0). 새 판으로 처음 뜰 때 그 판의 글이 생긴다.
    try:
        made = board.ensure_patch_posts()
        if made:
            print("[board] 패치노트 글 %d개를 올렸습니다 (%s ~ %s)"
                  % (len(made), made[0], made[-1]))
    except Exception as e:                                  # noqa: BLE001
        print("[board] 패치노트 글을 올리지 못했습니다: %s" % e)
    auth.purge_expired()
    # 친구 집에 놀러 가기 (1.11.0) 는 메모리에만 있어서 다시 켜면 다 끝났다 - 안 받은 보따리를 돌려준다.
    try:
        n = visit.return_open()
        if n:
            print("[visit] 안 받은 보따리 %d개를 준 사람에게 돌려줬습니다" % n)
    except Exception as e:                                  # noqa: BLE001
        print("[visit] 보따리를 돌려주지 못했습니다: %r" % (e,))
    # 양쪽이 다 본 오래된 대전 로그를 치운다. 한 판에 수십 KB 라
    # 그냥 두면 Turso 용량을 제일 먼저 먹는다. 전적은 그대로 남는다.
    try:
        pvp.prune()
    except Exception as e:                                  # noqa: BLE001
        print("[pvp] 오래된 로그 정리 실패: %s" % e)
    errors.sweep()
    # 끝난 배틀은 한 시간마다 치운다 (10/28). 처음 한 번의 큰 정리는 위 migrations 의 0330 이 했다.
    housekeep.start()
    # 낚시 (시즌 7): 입질 시각이 지난 사람에게 '입질 준비' 를 소켓으로 한 번 (5초마다 본다, 열리기 전엔 묻지도 않는다)
    fishing.start_pusher()
    # 시간의 균열 (시즌 8): 판을 미는 10Hz 시계 (방이 없으면 대기열 · 판을 안 본다, 시즌 전에는 아무것도 안 한다)
    rift.start_clock()
    # 1분마다 접속자 수를 세어 최대 동시 접속을 적는다 (11/17). /api/stats 가 그 수를 읽는다.
    stats.start()
    d = dex()
    n = sum(1 for s in d.species if s.get("spawnable"))
    print("[poketdesktop] 도감 %d종 (야생 등장 %d종) 준비 완료" % (len(d.species), n))


@app.on_event("shutdown")
def _shutdown():
    rift.stop_clock()


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)


def iso(dt):
    return dt.isoformat()


def _fail_key(username, ip):
    """실패 횟수를 세는 열쇠.

    계정을 찾을 때는 strip() 을 하는데 여기서 안 하면, 아이디 뒤에
    공백만 붙여 보내도 매번 새 열쇠가 되어 시도 제한이 풀린다.
    비밀번호가 숫자 네 자리(만 가지)라 이 제한이 사실상 유일한
    방어선이므로 같은 방식으로 다듬어야 한다.
    """
    return "%s|%s" % ((username or "").strip().lower(), ip)


def _fail_check(username, ip):
    """최근 실패가 너무 많으면 막는다."""
    k = _fail_key(username, ip)
    cut = time.time() - FAIL_WINDOW
    db.run("DELETE FROM login_fail WHERE at < ?", (cut,))
    r = db.q1("SELECT COUNT(*) c FROM login_fail WHERE key=? AND at >= ?", (k, cut))
    if r and r["c"] >= FAIL_LIMIT:
        raise HTTPException(429, "로그인 시도가 너무 많습니다. 잠시 후 다시 시도해 주세요.")


def _fail_add(username, ip):
    db.run("INSERT INTO login_fail (key, at) VALUES (?,?)",
           (_fail_key(username, ip), time.time()))


def _fail_clear(username, ip):
    db.run("DELETE FROM login_fail WHERE key=?", (_fail_key(username, ip),))


# ---------------------------------------------------------------- 인증
current = deps.current


# ---------------------------------------------------------------- 스키마
class RegisterIn(BaseModel):
    username: str
    password: str
    device: str = ""
    starter: str = ""


class LoginIn(BaseModel):
    username: str
    password: str
    device: str = ""


class AutoIn(BaseModel):
    token: str
    device: str = ""


class DeleteIn(BaseModel):
    password: str


class NicknameIn(BaseModel):
    nickname: str = Field(default="", max_length=12)


class TintIn(BaseModel):
    # None 이면 이로치 색 그대로. 나머지는 common/tint.CHOICES 중 하나.
    tint: Optional[str] = Field(default=None, max_length=8)


class DesktopIn(BaseModel):
    on: bool


class FavoriteIn(BaseModel):
    on: bool


class BoxIn(BaseModel):
    box: int = Field(ge=0, lt=1000)


class BoxMoveIn(BaseModel):
    ids: list = Field(default_factory=list, max_length=200)
    box: int = Field(ge=0, lt=1000)


class BoxNameIn(BaseModel):
    no: int = Field(ge=0, lt=1000)
    name: str = Field(default="", max_length=20)


class OrderIn(BaseModel):
    # 데리고 다니는 마리 수만큼만 받는다. 그보다 길면 자리 수가 어긋난다.
    ids: list[int] = Field(default_factory=list, max_length=12)


class ExpIn(BaseModel):
    amount: int = Field(ge=0, le=1000000)


class CatchIn(BaseModel):
    ball: str = "POKEBALL"
    hour: int = -1        # 클라이언트의 시각. 다크볼이 밤인지 볼 때 쓴다.
    exp: bool = False     # 잡았을 때 경험치를 받겠다 (1.8.1, battle_routes.BallIn 을 보라)


# ---------------------------------------------------------------- 공개
@app.get("/api/health")
def health(request: Request):
    d = dex()
    return {
        "ok": True,
        "version": config.VERSION,
        "species": len(d.species),
        "spawnable": sum(1 for s in d.species if s.get("spawnable")),
        "requireIp": config.REQUIRE_IP,
        "ipVisible": auth.ip_is_real(request),
        "observedIp": auth.client_ip(request),
        "account": {"pinDigits": config.PIN_DIGITS,
                    "minName": config.MIN_USERNAME,
                    "maxName": config.MAX_USERNAME},
        # 최근 한 시간에 오류가 몇 번 났는지. 5분마다 도는 keepalive 가
        # 이걸 보고 많으면 워크플로를 실패시킨다 - 그러면 GitHub 이
        # 알아서 메일을 보낸다. 감시 장치를 새로 둘 필요가 없다.
        # 자세한 내용은 넣지 않는다. 여기는 인증 없이 누구나 본다.
        "errors": errors.summary(60),
    }


@app.get("/api/errors")
def error_log(key: str = "", limit: int = 30):
    """최근 오류를 역추적까지. **열쇠를 아는 사람만.**

    개수는 /api/health 로 누구나 본다. 하지만 역추적은 파일 경로와 코드
    구조를 그대로 드러내므로 아무나 보면 안 된다. 열쇠가 설정되어 있지
    않으면 이 경로는 아예 없는 것처럼 군다.

    비교는 hmac.compare_digest 로 한다. 글자 수가 다르면 바로 틀리는
    보통 비교는 걸린 시간으로 앞자리를 하나씩 맞춰 볼 수 있다.
    """
    if not config.ADMIN_KEY or not hmac.compare_digest(key, config.ADMIN_KEY):
        raise HTTPException(404, "Not Found")
    return {"errors": errors.recent(max(1, min(200, limit)))}


@app.get("/api/dexbook")
def dexbook(ctx=Depends(current)):
    """내 도감 현황. 창을 열 때만 부른다(폴링하지 않는다)."""
    return items.dexbook(ctx["user"]["id"], dex())


@app.get("/api/pokedex/meta")
def pokedex_meta():
    d = dex()
    return {"version": d.raw.get("version"), "digest": d.digest(),
            "counts": d.raw.get("counts"), "source": d.raw.get("source")}


@app.get("/api/pokedex")
def pokedex_full():
    with open(config.POKEDEX_PATH, "rb") as f:
        raw = f.read()
    return Response(gzip.compress(raw, 6), media_type="application/json",
                    headers={"Content-Encoding": "gzip",
                             "Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------- 정식 도트
SPRITE_BASE ="https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon"
SPRITE_SOURCES = [
    ("other/showdown/%s%d.gif", ".gif"),                       # 움직이는 도트
    ("versions/generation-viii/icons/%s%d.png", ".png"),       # 8세대 아이콘
    ("other/official-artwork/%s%d.png", ".png"),               # 공식 일러스트
]
SPRITE_DIR = os.environ.get("POKET_SPRITE_DIR", "/data/sprites")
CONTENT_TYPE = {".gif": "image/gif", ".png": "image/png"}


def _sprite_path(num, shiny, ext):
    # 도트를 바꾼 종은 이름에 판을 붙인다. 안 그러면 옛 그림을 계속 준다 (common/sprite_fix).
    r = SF.rev(num)
    return os.path.join(SPRITE_DIR, "%04d%s%s%s" % (num, "s" if shiny else "",
                                                   ("-" + r) if r else "", ext))


def _sprite_cached(num, shiny):
    for _pat, ext in SPRITE_SOURCES:
        p = _sprite_path(num, shiny, ext)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            return p, ext
    return None, None


def _keep_file(path, data):
    """받은 그림을 남긴다. 같은 그림을 두 요청이 한꺼번에 처음 받아도 임시 파일이 겹치지 않게 이름을 가른다."""
    tmp = "%s.%d.part" % (path, threading.get_ident())
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _sprite_fetch(num, shiny):
    """PokeAPI 에서 한 번만 받아 디스크에 남긴다."""
    import urllib.error
    import urllib.request
    os.makedirs(SPRITE_DIR, exist_ok=True)
    sub = "shiny/" if shiny else ""
    sources = [("%s/%s" % (SPRITE_BASE, pat % (sub, num)), ext) for pat, ext in SPRITE_SOURCES]
    if SF.source(num):                                   # 납작한 쇼다운 도트 대신
        sources.insert(0, ("%s/%s" % (SPRITE_BASE, SF.source(num) % (sub, num)), ".gif"))
    if num > 1025 and (dex().by_num.get(num) or {}).get("formOf"):
        # 폼 (1.13). 움직이는 도트가 없는 폼(오거폰의 가면 …)은 일러스트 대신 정지 도트(96px)로 선다.
        sources.insert(1, ("%s/%s%d.png" % (SPRITE_BASE, sub, num), ".png"))
    site_url, site_ext = SF.site(num, shiny)
    if site_url:
        # 레전드 Z-A 의 메가 폼 (1.9.1). PokeAPI 저장소에는 도트가 없어서 쇼다운
        # 사이트에서 직접 받는다. 못 받으면 아래 예전 차례(아이콘·일러스트)로 간다.
        sources.insert(0, (site_url, site_ext))
    for url, ext in sources:
        try:
            # 짧게 잡는다. 세 군데를 도는데 각각 25초면 최악에 75초가 되고,
            # 그 전에 클라이언트가 먼저 포기해서 그림이 안 뜬다.
            # 쇼다운 사이트는 파이썬 기본 이름표(User-Agent)를 막을 수 있어 이름을 댄다.
            # PokeAPI 쪽은 예전처럼 주소만 넘긴다.
            target = (urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 poketdesktop"})
                      if url.startswith(SF.SITE_BASE) else url)
            with urllib.request.urlopen(target, timeout=8) as r:
                data = r.read()
        except (urllib.error.URLError, OSError):
            continue
        if not data:
            continue
        p = _sprite_path(num, shiny, ext)
        _keep_file(p, data)
        return p, ext
    return None, None


# ---------------------------------------------------------------- 뒷모습 도트 (2.5.8, 게시판 #850)
# 관장 · 실시간 배틀에서 내 포켓몬은 뒷모습으로 선다. 앞모습과 같은 길(처음 요청될 때만 받아 /data/sprites 에 남긴다)
# 이되 이름에 b 가 붙는다. **대신할 그림은 없다** (아이콘 · 일러스트는 앞모습이다) - 없으면 404 고, 앱은 지금처럼
# 앞모습을 뒤집어 쓴다. 없는 것을 요청마다 다시 받으러 가지 않게 '없음' 표시(.none)를 남긴다.
BACK_SOURCES = [
    ("other/showdown/back/%s%d.gif", ".gif"),                 # 움직이는 뒷모습
    ("back/%s%d.png", ".png"),                                # 정지 뒷모습 (움직이는 것이 없는 폼)
]
BACK_NONE_DAYS = 7                                             # '없음' 표시를 믿는 날 수 - 지나면 다시 받아 본다


def _back_path(num, shiny, ext):
    r = SF.rev(num)
    return os.path.join(SPRITE_DIR, "%04d%sb%s%s" % (num, "s" if shiny else "", ("-" + r) if r else "", ext))


def _back_cached(num, shiny):
    for ext in (".gif", ".png"):
        p = _back_path(num, shiny, ext)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            return p, ext
    return None, None


def _back_urls(num, shiny):
    sub = "shiny/" if shiny else ""
    urls = [("%s/%s" % (SPRITE_BASE, pat % (sub, num)), ext) for pat, ext in BACK_SOURCES]
    if SF.source(num):                                   # 도트를 바꾼 종 (스토마) - 같은 판의 뒷모습
        urls.insert(0, ("%s/%s" % (SPRITE_BASE, SF.source(num).replace("%s%d", "back/%s%d") % (sub, num)), ".gif"))
    site_url, site_ext = SF.site(num, shiny)
    if site_url:                                         # 쇼다운에서 직접 받는 메가 폼: ani/ -> ani-back/
        base = site_url[len(SF.SITE_BASE) + 1:]
        folder, name = base.split("/", 1)
        folder = folder.replace("ani", "ani-back", 1)
        urls.insert(0, ("%s/%s/%s" % (SF.SITE_BASE, folder, name), site_ext))
    return urls


def _back_fetch(num, shiny):
    """뒷모습 도트를 한 번만 받아 디스크에 남긴다. 어디에도 없으면(404) '없음' 표시를 남긴다 - 끊겨서 못 받은 것은
    표시하지 않는다 (다음에 다시 받아 본다)."""
    import time
    import urllib.error
    import urllib.request
    os.makedirs(SPRITE_DIR, exist_ok=True)
    none = _back_path(num, shiny, ".none")
    try:
        if time.time() - os.path.getmtime(none) < BACK_NONE_DAYS * 86400:
            return None, None
    except OSError:
        pass
    gone = True
    for url, ext in _back_urls(num, shiny):
        try:
            target = (urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 poketdesktop"})
                      if url.startswith(SF.SITE_BASE) else url)
            with urllib.request.urlopen(target, timeout=8) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            if e.code != 404:
                gone = False
            continue
        except (urllib.error.URLError, OSError):
            gone = False
            continue
        if not data:
            continue
        p = _back_path(num, shiny, ext)
        _keep_file(p, data)
        return p, ext
    if gone:
        try:
            with open(none, "w"):
                pass
        except OSError:
            pass
    return None, None


def _sprite_back(num, shiny):
    """뒷모습 도트 응답. 없으면 404 (이로치 뒷모습이 없으면 보통 색 뒷모습 - 앞모습과 같은 규칙)."""
    p, ext = _back_cached(num, shiny)
    if not p:
        p, ext = _back_fetch(num, shiny)
    if not p and shiny:
        p, ext = _back_cached(num, False)
        if not p:
            p, ext = _back_fetch(num, False)
    if not p:
        raise HTTPException(404, "뒷모습 도트가 없습니다.")
    with open(p, "rb") as f:
        data = f.read()
    # X-Sprite-Back: 앱은 이 머리말이 있어야 뒷모습으로 받아들인다 - back 을 모르는 옛 서버는 앞모습을 그대로 준다
    return Response(data, media_type=CONTENT_TYPE.get(ext, "image/gif"),
                    headers={"Cache-Control": "public, max-age=604800", "X-Sprite-Ext": ext, "X-Sprite-Back": "1"})


def _warm_sprites():
    """빠진 도트를 뒤에서 천천히 받아 둔다.

    도트는 처음 필요할 때 받아오는데, 그 순간 깃허브가 느리면 화면에
    아무것도 안 뜬다. 그래서 서버가 뜨고 나면 조용히 미리 받아 둔다.
    한 번에 몰아 받으면 깃허브가 막으므로 사이를 띄운다.
    """
    import time
    time.sleep(20)                       # 서버가 자리를 잡은 뒤에
    done = 0
    for num in range(1, 1026):
        for shiny in (False, True):
            if _sprite_cached(num, shiny)[0]:
                continue
            try:
                if _sprite_fetch(num, shiny)[0]:
                    done += 1
            except Exception:
                pass
            time.sleep(0.35)             # 깃허브에 부담을 주지 않는다
    if done:
        print("[sprites] 미리 받아둔 도트 %d개" % done, flush=True)


@app.get("/api/sprite/{num}")
def sprite(num: int, shiny: bool = False, back: bool = False):
    """정식 도트를 내려준다. 처음 요청될 때만 받아오고 그 뒤로는 캐시. back 이면 뒷모습 (2.5.8, 없으면 404)."""
    # 1~1025 에 더해 메가 폼 번호(10033~)도 받는다 (시즌 3). 도감에 있는
    # 번호만 - 아무 번호나 받으면 남의 서버에 헛걸음을 시킨다.
    mega = dex().by_num.get(num) if num > 1025 else None
    if not (1 <= num <= 1025 or (mega and (mega.get("mega") or mega.get("formOf")))):   # 폼도 (1.13)
        raise HTTPException(404, "그런 도감 번호가 없습니다.")
    if back:
        return _sprite_back(num, shiny)
    p, ext = _sprite_cached(num, shiny)
    if not p:
        p, ext = _sprite_fetch(num, shiny)
    if not p and shiny:                       # 이로치가 없으면 일반으로 대체
        p, ext = _sprite_cached(num, False)
        if not p:
            p, ext = _sprite_fetch(num, False)
    if not p and mega:
        # 새 메가(Z-A)는 도트가 아직 없을 수 있다. 원래 종 도트로 대신한다 -
        # 모습은 안 바뀌어도 배틀은 이어져야 한다. 폼도 같다 (1.13).
        base = dex().get(mega.get("megaOf") or mega.get("formOf")) or {}
        if base.get("num"):
            return sprite(int(base["num"]), shiny)
    if not p:
        raise HTTPException(404, "도트를 찾지 못했습니다.")
    with open(p, "rb") as f:
        data = f.read()
    return Response(data, media_type=CONTENT_TYPE.get(ext, "image/gif"),
                    headers={"Cache-Control": "public, max-age=604800",
                             "X-Sprite-Ext": ext})


ITEM_SPRITE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "..", "data", "item_sprites")


@app.get("/api/item-sprite/{item_id}")
def item_sprite(item_id: str):
    """도구 그림. 저장소에 같이 들어 있어서 받아올 일이 없다.

    포켓몬 도트와 달리 개당 1~2KB 라서 전부 담아 뒀다. 그래서 처음
    열 때도 비어 보이지 않는다.
    """
    safe = "".join(c for c in (item_id or "").upper() if c.isalnum())
    if not safe:
        raise HTTPException(404, "그런 도구가 없습니다.")
    path = os.path.join(ITEM_SPRITE_DIR, safe + ".png")
    if not os.path.exists(path):
        raise HTTPException(404, "도구 그림이 없습니다.")
    with open(path, "rb") as f:
        data = f.read()
    return Response(data, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=2592000"})


# ---------------------------------------------------------------- 걷는 도트
# 배틀 도트(showdown)는 정면 고정이라 걷는 모습이 없다. 걸어다니게 하려면
# 8방향 × 걷기 프레임이 있는 '오버월드' 도트가 필요하다.
# PMDCollab/SpriteCollab 가 그걸 1025종 중 968종에 대해 갖고 있다.
#   sprite/0025/Walk-Anim.png   가로=프레임, 세로=8방향 스프라이트시트
#   sprite/0025/AnimData.xml    칸 크기와 프레임별 지속시간
# 라이선스는 CC BY-NC 4.0 (비상업 + 출처표기).
#
# **걷기 말고도 많다.** 같은 규격으로 Idle(가만히 숨쉬기), Sleep, Hurt,
# Attack, Charge, Shoot, Hop 이 들어 있어서, 도감 번호와 이름만 바꾸면
# 같은 방식으로 받아 쓸 수 있다. 종마다 있는 것이 다르므로(11~37개)
# 없으면 ok:false 를 남기고 부르는 쪽이 알아서 대신할 것을 고른다.
WALK_BASE = "https://raw.githubusercontent.com/PMDCollab/SpriteCollab/master/sprite"
# SpriteCollab 에 없는 종을 메우는 두 번째 출처. HGSS 풍 32x32 라 그림체가
# 다르지만, 걷지도 않는 정면 도트보다는 낫다. **여기에는 걷기밖에 없다.**
FOLLOW_BASE = ("https://raw.githubusercontent.com/baptiste-ro/"
               "pokemon-followers-sprites/main/followsprites")
# 세 번째 출처 (1.9.0). 위 둘에 없는 종(미라이돈·패러독스·재앙 등 40종)과
# 메가 폼 19개(메가보만다·메가메타그로스 …)의 걷는 도트가 여기 있다.
# GBA 풍 4방향, 방향마다 두 칸. 한 줄짜리 그림이라 받아서 우리 시트 꼴로
# 다시 짠다 (pngmini.overworld_sheet). **걷기밖에 없다.** 팬이 그린 도트다.
OW_BASE = ("https://raw.githubusercontent.com/rh-hideout/"
           "pokeemerald-expansion/master/graphics/pokemon")
# SpriteCollab 의 얼굴 그림 (1.10.1). 이로치 시트가 없는 종의 이로치 색을 여기서
# 뽑는다 (_shiny_recolor, recolor.py). 얼굴 그림은 이로치가 거의 다 있다.
PORTRAIT_BASE = "https://raw.githubusercontent.com/PMDCollab/SpriteCollab/master/portrait"
WALK_DIR = os.environ.get("POKET_WALK_DIR", os.path.join(SPRITE_DIR, "walk"))
# '이 종에는 걷는 도트가 없다' 는 표시의 세대. 출처가 늘면 올린다 - 예전에
# 없다고 적어 둔 종을 새 출처에서 한 번 더 찾아보게 된다 (_anim_meta).
# 3 (1.10.1): 이로치 시트를 얼굴 그림으로 만드는 길이 붙었다. 이로치의 '없음' 은
# 걷기가 아닌 동작도 다시 찾아본다 (레시라무는 앉기·눕기 등만 이로치가 없다).
MISS_GEN = 3

# 받아도 되는 애니메이션 이름. **이름이 URL 에서 오므로 반드시 막아야
# 한다** - 안 그러면 남의 저장소 아무 경로나 우리 서버로 받아오게 시킬 수
# 있다(../ 나 다른 파일). 여기 있는 것만 통과시킨다.
#
# 32종을 표본으로 세어 보니 전 종에 있는 것은 Walk/Idle/Sleep/Hurt/
# Attack/Charge/Swing/Hop/Rotate/Double 이고, EventSleep 은 절반쯤,
# Shoot 은 거의 다(31/32) 있었다. 우리가 쓰는 것만 적는다.
ANIM_NAMES = ("Walk", "Idle", "Sleep", "EventSleep", "Wake", "Sit", "Laying",
              "Hurt", "Faint", "Attack", "Charge", "Shoot", "Hop")

# 방향 -> 시트의 몇 번째 행인지. 출처마다 배치가 다르다.
#   SpriteCollab : 8행. 아래에서 시작해 오른쪽으로 돈다.
#   followers    : 4행 (0 아래, 1 왼쪽, 2 오른쪽, 3 위)
#
# 8행 배치는 피카츄 시트로 직접 확인했다. 행 2와 6, 1과 7, 3과 5 를
# 좌우로 뒤집어 비교하면 차이가 정확히 0 이고(대칭쌍), 0과 4는 서로
# 완전히 다르다(앞모습/뒷모습).
ROWMAP_PMD = {"down": 0, "downright": 1, "right": 2, "upright": 3,
              "up": 4, "upleft": 5, "left": 6, "downleft": 7}
ROWMAP_FOLLOW = {"down": 0, "left": 1, "right": 2, "up": 3}


def ow_folder(en):
    """영어 이름을 세 번째 출처의 폴더 이름으로. 'Iron Treads' -> 'iron_treads'."""
    import re
    s = (en or "").lower().replace("♀", "_f").replace("♂", "_m").replace("é", "e")
    s = re.sub(r"[.':]", "", s)
    return re.sub(r"[\s\-]+", "_", s).strip("_")


def _anim_paths(num, name, shiny=False):
    # 이로치는 옆 폴더(0025s)에 둔다. 같은 폴더에 섞으면 옛 캐시를 옮기는
    # _migrate_old_walk 가 헷갈린다.
    d = os.path.join(WALK_DIR, "%04d%s" % (num, "s" if shiny else ""))
    return (os.path.join(d, "%s.png" % name),
            os.path.join(d, "%s.json" % name))


# SpriteCollab 은 폼 0000 아래 0001 에 이로치 시트를 둔다 (sprite/0025/0000/0001/).
# 동작 이름·AnimData 규격은 보통 시트와 같다. 없는 종은 얼굴 그림의 이로치 색을
# 보통 시트에 입혀 만든다 (1.10.1). 그것도 안 되면 클라이언트가 보통 색으로 걷는다.
SHINY_SUBDIR = "0000/0001/"


def _png_size(data):
    """PNG 헤더에서 가로세로를 읽는다. (0, 0) 이면 PNG 가 아니다.

    서버에는 Pillow 가 없다. 시트가 몇 행인지 알려면 높이가 필요한데,
    그것 하나 때문에 의존성을 늘릴 이유가 없다. IHDR 은 항상 파일 맨
    앞 고정 위치에 있다.
    """
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return 0, 0
    import struct
    w, h = struct.unpack(">II", data[16:24])
    return int(w), int(h)


def _migrate_old_walk(num):
    """예전 이름(sheet.png/anim.json)을 Walk.png/Walk.json 으로 옮긴다.

    걷기만 받던 시절의 캐시다. 그냥 두면 968종을 다시 받게 된다.
    """
    d = os.path.join(WALK_DIR, "%04d" % num)
    old_png, old_meta = os.path.join(d, "sheet.png"), os.path.join(d, "anim.json")
    new_png, new_meta = _anim_paths(num, "Walk")
    if not os.path.exists(old_meta) or os.path.exists(new_meta):
        return
    try:
        with open(old_meta, encoding="utf-8") as f:
            meta = json.load(f)
        if meta.get("ok") and meta.get("src") == "pmd":
            # 옛 메타에는 4방향만 적혀 있다. 8방향으로 고쳐 준다.
            meta["rowmap"] = ROWMAP_PMD
            meta["rows"] = 8
        if os.path.exists(old_png):
            os.replace(old_png, new_png)
        with open(new_meta, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        os.remove(old_meta)
    except (OSError, ValueError):
        pass


def _pick_anim(root, name):
    """AnimData.xml 에서 이 이름의 칸 크기와 지속시간을 찾는다.

    돌려주는 값은 (프레임가로, 프레임세로, 지속시간목록, 받을PNG이름).
    못 찾으면 None.

    **CopyOf 를 따라가야 한다.** 예를 들어 파이리의 SpAttack 은
    `<CopyOf>Shoot</CopyOf>` 하나뿐이라 자기 PNG 도 칸 크기도 없다.
    그럴 때는 가리키는 쪽의 것을 쓴다. (한 번만 따라간다 - 사슬이
    돌면 무한히 돌 수 있고, 실제 자료에 그런 것도 없다.)
    """
    def find(nm):
        for a in root.iter("Anim"):
            if (a.findtext("Name") or "") == nm:
                return a
        return None

    a = find(name)
    if a is None:
        return None
    png_name = name
    copy = (a.findtext("CopyOf") or "").strip()
    if copy:
        b = find(copy)
        if b is None or (b.findtext("CopyOf") or "").strip():
            return None
        a, png_name = b, copy
    try:
        fw = int(a.findtext("FrameWidth"))
        fh = int(a.findtext("FrameHeight"))
        durs = [int(x.text) for x in a.find("Durations")]
    except (TypeError, ValueError):
        return None
    if fw <= 0 or fh <= 0 or not durs:
        return None
    return fw, fh, durs, png_name


def _anim_fetch(num, name, shiny=False):
    """스프라이트시트와 메타를 한 번만 받아 디스크에 남긴다.

    걷기가 없는 종(57마리)만 두 번째 출처로 넘어간다. 나머지 동작은
    거기에 아예 없으므로 없다고 적어 둔다.

    이로치는 두 번째 출처가 없다. 그리고 **404 일 때만** 없다고 적는다 -
    잠깐 끊긴 사이에 물어본 종이 영영 보통 색으로 걷게 되면 안 된다.
    """
    import urllib.error
    import urllib.request
    import xml.etree.ElementTree as ET

    png_path, meta_path = _anim_paths(num, name, shiny)
    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    mega = _mega_walk(num)
    if mega and mega.startswith(OW_MARK):
        # 세 번째 출처에만 있는 메가 폼 (1.9.0). 거기에는 걷기밖에 없다.
        if name != "Walk":
            return _mark_missing(meta_path)
        return _walk_fetch_ow(mega[len(OW_MARK):], png_path, meta_path, shiny)
    base = _pmd_base(num, shiny)

    def grab(fn):
        with urllib.request.urlopen(base + fn, timeout=12) as r:
            return r.read()

    try:
        root = ET.fromstring(grab("AnimData.xml").decode("utf-8"))
        got = _pick_anim(root, name)
        if got is None:
            raise ValueError("%s 없음" % name)
        fw, fh, durs, png_name = got
        png = grab("%s-Anim.png" % png_name)
        if not png:
            raise ValueError("빈 파일")
    except (urllib.error.URLError, OSError, ValueError, ET.ParseError, TypeError) as e:
        if shiny:
            if isinstance(e, urllib.error.HTTPError):
                if e.code != 404:
                    return None             # 저쪽이 잠깐 안 된다. 다음에 다시
            elif isinstance(e, OSError):
                return None                 # 끊김·시간초과. 없는 종인지 모른다
            src = (_anim_meta(num, "Walk") or {}).get("src") if name == "Walk" and not mega else None
            if src == "follow":
                # 보통 걷기도 두 번째 출처에서 온 종이면 이로치도 거기서. 보통은
                # SpriteCollab 인데 이로치만 followers 로 받으면 그림체가 바뀐다.
                return _walk_fetch_follow(num, png_path, meta_path, shiny=True)
            if src == "ow":
                return _walk_fetch_ow(_ow_path(num), png_path, meta_path, True)
            return _shiny_recolor(num, name, mega, png_path, meta_path)
        if mega:
            # 메가 폼은 두 번째 출처가 없다. **404 일 때만** 없다고 적는다.
            if isinstance(e, urllib.error.HTTPError) and e.code != 404:
                return None
            if isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError):
                return None
            return _mark_missing(meta_path)
        if name == "Walk":
            # 걷기가 없다. 두 번째 출처를 본다.
            return _walk_fetch_follow(num, png_path, meta_path)
        return _mark_missing(meta_path)

    sw, sh = _png_size(png)
    rows = max(1, sh // fh) if sh else 8
    frames = max(1, sw // fw) if sw else len(durs)
    # 지속시간이 프레임 수보다 많으면(자료가 어긋난 종이 있다) 잘라낸다.
    # 없는 칸을 가리키면 클라이언트가 시트 밖을 자르게 된다.
    durs = durs[:frames] or [8]

    tmp = png_path + ".part"
    with open(tmp, "wb") as f:
        f.write(png)
    os.replace(tmp, png_path)
    meta = {"ok": True, "frameW": fw, "frameH": fh,
            "durations": durs, "frames": len(durs), "rows": rows,
            "rowmap": ROWMAP_PMD, "src": "pmd", "anim": name}
    _put_points(meta, lambda: grab("%s-Offsets.png" % png_name))
    if shiny and meta.get("pts") == 0:
        _points_from_normal(num, name, meta)
    if shiny:
        # 클라이언트는 이 표시가 있어야 이로치 시트로 믿는다. 옛 서버는
        # ?shiny=1 을 모르고 보통 시트를 주는데, 그걸 이로치로 굳히면 안 된다.
        meta["shiny"] = True
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return meta


def _pmd_base(num, shiny=False):
    """SpriteCollab 에서 이 종(폼)의 폴더 주소. 세 번째 출처에만 있는 메가 폼이면 None."""
    mega = _mega_walk(num)
    if mega and mega.startswith(OW_MARK):
        return None
    if mega:
        # 메가 폼 (1.8.0). SpriteCollab 은 폼을 종 아래 폴더로 둔다
        # (sprite/0006/0001/ = 메가리자몽X). 이로치는 그 아래 0001.
        return "%s/%s/%s" % (WALK_BASE, mega, "0001/" if shiny else "")
    return "%s/%04d/%s" % (WALK_BASE, num, SHINY_SUBDIR if shiny else "")


def _put_points(meta, fetch):
    """위치 점(머리 · 몸 가운데)을 meta 에 싣는다 (꾸미기, walkpts.py). 받은 것을 meta 에 적고 True.

    pts 1 = 실었다, 0 = 이 동작에는 Offsets 그림이 없다(404 - 다시 안 묻는다). 끊겼거나 못 읽으면 아무것도 안
    적는다 - _anim_meta 가 다음에 다시 받는다 (_backfill_points).
    """
    import urllib.error
    try:
        meta.update(walkpts.points(fetch(), int(meta["frameW"]), int(meta["frameH"]),
                                   meta.get("rows"), meta.get("frames")))
        meta["pts"] = 1
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            meta["pts"] = 0
            return True
        return False
    except Exception:                                       # noqa: BLE001
        return False


def _points_from_normal(num, name, meta):
    """이로치 폴더에 Offsets 만 없을 때 - 받아 둔 보통 meta 의 점을 빌린다 (칸이 같을 때만, 새로 받지는 않는다)."""
    try:
        with open(_anim_paths(num, name)[1], encoding="utf-8") as f:
            normal = json.load(f)
    except (OSError, ValueError):
        return False
    if normal.get("pts") != 1 or any(normal.get(k) != meta.get(k) for k in ("frameW", "frameH")):
        return False
    meta.update(head=normal.get("head"), center=normal.get("center"), pts=1)
    return True


# 위치 점을 나중에 붙이려고 물어본 동작 -> 시각. 이만큼(초) 지나기 전에는 다시 안 묻는다 (저쪽이 안 될 때 요청마다
# GitHub 를 두드리지 않게). **묻기 전에 적는다** - 받는 동안 같은 동작을 찾는 요청이 겹쳐도 한 번만 간다.
_PTS_TRIED = {}
PTS_RETRY = 600
# 한꺼번에 GitHub 에 다녀오는 늦은 점 붙이기는 둘까지 - 옛 캐시가 많은 서버에서 요청 스레드가 다 묶이지 않게.
# 자리가 없으면 점 없이 바로 돌려준다 (앱은 그림 윗부분으로 어림한다, 다음 실행에 다시 묻는다).
_PTS_SEM = threading.BoundedSemaphore(2)


def _backfill_points(num, name, shiny, meta, meta_path):
    """위치 점이 생기기 전(버전 2 전)에 받아 둔 meta 에 점을 붙인다. 시트는 다시 안 받는다."""
    key = (num, name, bool(shiny))
    t = _PTS_TRIED.get(key)
    if t and time.time() - t < PTS_RETRY:
        return meta
    if not _PTS_SEM.acquire(blocking=False):
        return meta
    try:
        _PTS_TRIED[key] = time.time()
        return _backfill_now(num, name, shiny, meta, meta_path)
    finally:
        _PTS_SEM.release()


def _backfill_now(num, name, shiny, meta, meta_path):
    import urllib.request
    import xml.etree.ElementTree as ET
    if meta.get("recolor"):
        # 보통 시트에 색만 입힌 이로치 - 점은 보통 시트의 것과 같다
        normal = _anim_meta(num, name) or {}
        if "pts" not in normal:
            return meta
        meta = dict(meta, head=normal.get("head"), center=normal.get("center"), pts=normal["pts"])
    else:
        base = _pmd_base(num, shiny)
        if not base:
            return meta

        def grab(fn):
            with urllib.request.urlopen(base + fn, timeout=12) as r:
                return r.read()

        def offsets():
            got = _pick_anim(ET.fromstring(grab("AnimData.xml").decode("utf-8")), name)
            if got is None:
                raise ValueError("%s 없음" % name)
            return grab("%s-Offsets.png" % got[3])
        meta = dict(meta)
        if not _put_points(meta, offsets):
            return meta
        if shiny and meta.get("pts") == 0:
            _points_from_normal(num, name, meta)
    try:
        tmp = meta_path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        os.replace(tmp, meta_path)
    except OSError:
        pass
    return meta


def _mark_missing(meta_path):
    """이 종에 이 동작이 없다고 적어 둔다. 다음부터 안 물어본다.

    gen 은 '출처 몇 개를 다 뒤져 보고 적은 것인가' 다 (MISS_GEN).
    """
    try:
        os.makedirs(os.path.dirname(meta_path), exist_ok=True)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump({"ok": False, "gen": MISS_GEN}, f)
    except OSError:
        pass
    return None


def _shiny_recolor(num, name, mega, png_path, meta_path):
    """이로치 시트가 없으면 보통 시트에 얼굴 그림의 이로치 색을 입혀 만든다 (1.10.1).

    SpriteCollab 에는 보통 시트만 있고 이로치가 없는 종이 있다. 코라이돈·딱정곤·
    요씽리스 등 8종과 메가 4폼은 이로치 시트가 통째로 없고, 레시라무·루가루암 등
    28종은 이로치 쪽에 앉기·눕기 같은 동작만 빠져 있다. 그대로 두면 이로치사탕을
    먹여도 보통 색으로 걷거나, 걸을 때만 이로치고 앉으면 보통 색이 된다.

    같은 저장소의 얼굴 그림에는 이로치가 있어서, 보통 얼굴과 이로치 얼굴을 맞대
    색 표를 뽑고 그걸 보통 시트에 입힌다 (recolor.py). 첫째 출처의 시트만 한다 -
    다른 출처는 그림체가 달라서 얼굴 그림의 색과 맞지 않는다.

    다른 출처와 같은 약속: **404 일 때만** 없다고 적는다. 끊겼거나 저쪽이
    잠깐 안 되면 None - 다음에 다시 물어본다.
    """
    import urllib.error
    import urllib.request
    import zlib
    from . import recolor
    normal = _anim_meta(num, name)
    if normal is None:
        # 방금 '없다' 고 적었을 수도 있다 (_mark_missing 은 None 을 준다). 적힌 것을 본다.
        try:
            with open(_anim_paths(num, name)[1], encoding="utf-8") as f:
                normal = json.load(f)
        except (OSError, ValueError):
            return None                     # 보통 시트도 지금은 모른다. 다음에 다시
    if not normal.get("ok") or normal.get("src") != "pmd":
        return _mark_missing(meta_path)
    d = (mega + "/") if mega else "%04d/" % num
    shiny_d = d + ("0001/" if mega else SHINY_SUBDIR)

    def grab(path):
        with urllib.request.urlopen("%s/%sNormal.png" % (PORTRAIT_BASE, path), timeout=12) as r:
            return r.read()

    try:
        pairs = recolor.table(grab(d), grab(shiny_d))
        with open(_anim_paths(num, name)[0], "rb") as f:
            png = recolor.apply(f.read(), pairs)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return None
        return _mark_missing(meta_path)
    except (urllib.error.URLError, OSError):
        return None
    except (ValueError, IndexError, zlib.error):
        # 얼굴 두 장이 색만 바꾼 그림이 아니거나 우리가 못 읽는 꼴. 다시 받아도 같다.
        return _mark_missing(meta_path)

    tmp = png_path + ".part"
    with open(tmp, "wb") as f:
        f.write(png)
    os.replace(tmp, png_path)
    meta = dict(normal)
    meta["shiny"] = True
    meta["recolor"] = "portrait"            # 진짜 이로치 시트가 아니라 만든 것
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return meta


def _walk_fetch_follow(num, png_path, meta_path, shiny=False):
    """SpriteCollab 에 없는 종을 followers 저장소에서 찾는다.

    128x128 한 장에 32x32 칸이 가로 4프레임 x 세로 4행으로 들어 있다.
    모든 종이 같은 규격이라 메타를 받을 필요가 없다.
    **여기에는 걷기밖에 없다.** 이 종들은 다른 동작을 못 쓴다.
    """
    import urllib.error
    import urllib.request
    try:
        # -b-n 이 보통, -b-s 가 이로치다.
        url = "%s/%d-b-%s.png" % (FOLLOW_BASE, num, "s" if shiny else "n")
        with urllib.request.urlopen(url, timeout=12) as r:
            png = r.read()
        if not png or len(png) < 100:
            raise ValueError("빈 파일")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            # 저쪽이 잠깐 맛이 간 것이다. 표시를 남기면 안 된다 -
            # 한 번 실패한 종이 영영 안 걷게 된다.
            return None
        # 여기에도 없다. 세 번째 출처를 본다 (1.9.0). 이로치는 보통 걷기가
        # 이 출처에서 온 종만 여기로 오므로(_anim_fetch) 그대로 없다고 적는다.
        if shiny:
            return _mark_missing(meta_path)
        return _walk_fetch_ow(_ow_path(num), png_path, meta_path, False)
    except (urllib.error.URLError, OSError, ValueError):
        # network 오류·시간초과·깨진 파일. 없는 종인지 알 수 없으므로
        # 아무것도 남기지 않고 다음에 다시 물어본다.
        return None

    tmp = png_path + ".part"
    with open(tmp, "wb") as f:
        f.write(png)
    os.replace(tmp, png_path)
    meta = {"ok": True, "frameW": 32, "frameH": 32,
            "durations": [9, 9, 9, 9], "frames": 4, "rows": 4,   # 1/60초 틱
            "rowmap": ROWMAP_FOLLOW, "src": "follow", "anim": "Walk"}
    if shiny:
        meta["shiny"] = True
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return meta


# 메가 폼의 walk 칸에 이 머리말이 붙어 있으면 세 번째 출처의 경로다
# ("ow:salamence/mega"). SpriteCollab 경로("0006/0001")와 한 칸을 같이 쓴다 -
# 화면은 walk 가 비었는지만 보므로 옛 클라이언트도 그대로 걷게 된다.
OW_MARK = "ow:"
OW_TICKS = [12, 12]           # 두 칸을 번갈아. 1/60초 틱 (한 걸음 0.2초)


def _ow_path(num):
    """기본 종의 세 번째 출처 폴더 ('miraidon'). 도감의 영어 이름에서 만든다."""
    return ow_folder((dex().by_num.get(num) or {}).get("en"))


def _ow_fetch(url, timeout=12):
    import urllib.request
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def _walk_fetch_ow(path, png_path, meta_path, shiny=False):
    """세 번째 출처(pokeemerald-expansion)에서 걷는 도트를 받아 우리 시트로 바꾼다.

    path 는 그 저장소의 폴더다 ('miraidon', 'salamence/mega'). 한 줄 여섯 칸짜리
    팔레트 그림을 네 줄 x 두 칸 RGBA 로 다시 짠다 (pngmini). 이로치는 그림이
    따로 없고 팔레트 파일만 달라서, 팔레트를 받아 같은 그림에 입힌다.

    다른 출처와 같은 약속: **404 일 때만** 없다고 적는다. 끊겼거나 저쪽이
    잠깐 안 되면 None - 다음에 다시 물어본다.
    """
    import re
    import urllib.error
    import zlib
    from . import pngmini
    if not path or not re.match(r"^[a-z0-9_]+(/[a-z0-9_]+)?$", path):
        return _mark_missing(meta_path)          # 경로가 URL 에 들어간다
    try:
        raw = _ow_fetch("%s/%s/overworld.png" % (OW_BASE, path))
        pal = None
        if shiny:
            pal = pngmini.parse_pal(_ow_fetch(
                "%s/%s/overworld_shiny.pal" % (OW_BASE, path)).decode("utf-8", "replace"))
        png, cell = pngmini.overworld_sheet(raw, pal)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return None
        return _mark_missing(meta_path)
    except (urllib.error.URLError, OSError):
        return None
    except (ValueError, IndexError, zlib.error):
        # 받기는 했는데 우리가 아는 꼴이 아니다. 다시 받아도 같다.
        return _mark_missing(meta_path)

    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    tmp = png_path + ".part"
    with open(tmp, "wb") as f:
        f.write(png)
    os.replace(tmp, png_path)
    meta = {"ok": True, "frameW": cell, "frameH": cell,
            "durations": list(OW_TICKS), "frames": 2, "rows": 4,
            "rowmap": ROWMAP_FOLLOW, "src": "ow", "anim": "Walk"}
    if shiny:
        meta["shiny"] = True
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return meta


def _walk_only(num):
    """이 종의 걷기가 걷기밖에 없는 출처(follow·ow)에서 왔는가. 받아 둔 것만 본다."""
    _png, meta_path = _anim_paths(num, "Walk")
    try:
        with open(meta_path, encoding="utf-8") as f:
            return json.load(f).get("src") in ("follow", "ow")
    except (OSError, ValueError):
        return False


def _anim_meta(num, name, shiny=False):
    if name == "Walk" and not shiny:
        _migrate_old_walk(num)
    if name != "Walk" and _walk_only(num):
        # 걷기를 둘째·셋째 출처에서 받은 종이다. 그 출처에는 걷기밖에 없다.
        # SpriteCollab 에 Idle 만 덩그러니 있는 종이 있는데(무쇠바퀴·딩루),
        # 그걸 섞으면 서 있을 때만 그림체가 바뀐다. 없는 것으로 한다.
        return {"ok": False}
    _png, meta_path = _anim_paths(num, name, shiny)
    if os.path.exists(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            # **출처가 늘기 전에 '없다' 고 적어 둔 걷기는 한 번 더 찾아본다.**
            # 그대로 믿으면 새 출처에 있는 종이 영영 안 걷는다. 이로치는 다른
            # 동작도 (1.10.1 - 얼굴 그림으로 만드는 길은 모든 동작에 붙었다).
            if not ((name == "Walk" or shiny) and not meta.get("ok")
                    and int(meta.get("gen") or 1) < MISS_GEN):
                if meta.get("ok") and meta.get("src") == "pmd" and "pts" not in meta:
                    meta = _backfill_points(num, name, shiny, meta, meta_path)    # 꾸미기 (버전 2)
                return meta
        except (OSError, ValueError):
            pass
    return _anim_fetch(num, name, shiny)


def _mega_walk(num):
    """메가 폼 번호면 걷는 도트의 경로. 아니면 None.

    SpriteCollab 의 경로("0006/0001")이거나, 세 번째 출처의 경로에 머리말을
    붙인 것("ow:salamence/mega", 1.9.0)이다.

    경로는 도감 자료가 정한다 (tools/add_megas.py 의 walk). 번호가 URL 에서
    오므로, 도감에 적힌 폼만 통과시킨다.
    """
    if num <= 1025:
        return None
    m = dex().by_num.get(num) or {}
    return m.get("walk") if (m.get("mega") or m.get("formOf")) else None     # 폼도 (1.13)


def _check_anim(num, name):
    if not (1 <= num <= 1025 or _mega_walk(num)):
        raise HTTPException(404, "그런 도감 번호가 없습니다.")
    if name not in ANIM_NAMES:
        raise HTTPException(404, "그런 동작이 없습니다.")


def _meta_response(num, name, shiny=False):
    meta = _anim_meta(num, name, shiny)
    if meta is None:
        # 지금은 알 수 없다(저쪽이 잠깐 안 된다). 클라이언트가 '없는 종'
        # 으로 굳혀 버리지 않게 구분해서 알려준다.
        return {"ok": False, "retry": True}
    if not meta.get("ok"):
        return {"ok": False}
    return meta


def _sheet_response(num, name, shiny=False):
    png_path, _m = _anim_paths(num, name, shiny)
    if not os.path.exists(png_path):
        if not (_anim_meta(num, name, shiny) or {}).get("ok"):
            raise HTTPException(404, "그 동작의 도트가 없는 종입니다.")
    if not os.path.exists(png_path):
        raise HTTPException(404, "도트를 받지 못했습니다.")
    with open(png_path, "rb") as f:
        data = f.read()
    return Response(data, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=604800"})


@app.get("/api/anim/{num}/{name}.json")
def anim_meta(num: int, name: str, shiny: bool = False):
    """이 종에 이 동작이 있는지, 있으면 어떻게 잘라야 하는지.

    shiny=true 면 이로치 시트 (1.4.0). 없으면 ok:false - 클라이언트가 보통
    색 시트로 대신한다.
    """
    _check_anim(num, name)
    return _meta_response(num, name, shiny)


@app.get("/api/anim/{num}/{name}.png")
def anim_sheet(num: int, name: str, shiny: bool = False):
    """그 동작의 스프라이트시트."""
    _check_anim(num, name)
    return _sheet_response(num, name, shiny)


# 아래 둘은 1.0.15 까지의 클라이언트가 부른다. 걷기 전용이던 시절의
# 주소라, 새 주소로 넘겨만 준다. 옛 클라이언트가 다 사라지기 전에는
# 지우면 안 된다 - 지우면 그 사람들 포켓몬이 걷기를 멈춘다.
@app.get("/api/walk/{num}.json")
def walk_meta(num: int):
    _check_anim(num, "Walk")
    return _meta_response(num, "Walk")


@app.get("/api/walk/{num}.png")
def walk_sheet(num: int):
    _check_anim(num, "Walk")
    return _sheet_response(num, "Walk")


@app.get("/api/auth/check")
def check_name(name: str = ""):
    """닉네임을 쓸 수 있는지. 회원가입 화면이 타이핑 중에 물어본다."""
    clean, err = auth.check_username(name)
    if err:
        return {"available": False, "reason": err, "name": name}
    if auth.name_taken(clean):
        return {"available": False, "reason": "이미 쓰고 있는 닉네임입니다.",
                "name": clean}
    return {"available": True, "reason": "쓸 수 있는 닉네임입니다.", "name": clean}


@app.get("/api/starters")
def starters():
    """회원가입 화면에 뿌릴 1~9세대 어태커 목록."""
    d = dex()
    out = []
    for row in config.STARTERS:
        gen, keys = row[0], row[1:]
        mons = []
        for k in keys:
            s = d.get(k)
            if not s:
                continue
            mons.append({"internal": k, "kr": s["kr"], "num": s["num"],
                         "gen": s.get("gen"),
                         "types": [d.type_name(t) for t in s["types"]],
                         "typeIds": s["types"]})
        out.append({"gen": gen, "pokemon": mons})
    return {"generations": out, "level": config.STARTER_LEVEL}


@app.get("/api/whoami")
def whoami(request: Request):
    # 어느 헤더를 믿고 IP 를 골랐는지까지 보여준다.
    # 프록시가 여러 겹인 곳(Render 는 Cloudflare 뒤에 있다)에서 잘못된
    # 주소를 집으면 자동 로그인이 무작위로 풀리는데, 그때 원인을 바로
    # 알 수 있어야 한다.
    ip = auth.client_ip(request)
    return {"ip": ip,
            "raw": request.client.host if request.client else None,
            "forwarded": request.headers.get("x-forwarded-for"),
            "cfConnectingIp": request.headers.get("cf-connecting-ip"),
            "realIp": request.headers.get("x-real-ip"),
            "trustProxy": config.TRUST_PROXY,
            "ipUsable": auth.ip_is_real(request)}


# ---------------------------------------------------------------- 계정
def _give_starter(user_id, which):
    d = dex()
    pick = which if which in config.STARTER_SET else RNG.choice(
        sorted(config.STARTER_SET))
    sp = d.get(pick)
    if not sp:
        return None
    mon = P.make_pokemon(sp, config.STARTER_LEVEL, RNG, shiny_rate=config.SHINY_RATE)
    mid = db.insert_mon(user_id, mon, auth.now_iso())
    db.run("UPDATE pokemon SET on_desktop=1, slot=0 WHERE id=?", (mid,))
    items.mark_seen(user_id, pick, True, auth.now_iso())
    achievements.on_obtain(user_id, mon, "starter")
    return mid


@app.post("/api/auth/register")
def register(body: RegisterIn, request: Request):
    name, err = auth.check_username(body.username)
    if err:
        raise HTTPException(400, err)
    err = auth.check_password(body.password)
    if err:
        raise HTTPException(400, err)
    if db.q1("SELECT id FROM users WHERE username=?", (name,)):
        raise HTTPException(409, "이미 있는 아이디입니다.")

    h, salt, it = auth.hash_password(body.password)
    ip, ts = auth.client_ip(request), auth.now_iso()
    cur = db.run("INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls,"
                 " money, created_at, last_login, last_ip)"
                 " VALUES (?,?,?,?,?,?,?,?,?)",
                 (name, h, salt, it, config.BALLS_START, config.MONEY_START,
                  ts, ts, ip))
    uid = cur.lastrowid
    # 첫 풀숲은 조금 빨리 — 다만 정해진 간격보다 늦지는 않게.
    # min 이 없으면 간격을 짧게 잡아 둔 곳(테스트)에서도 첫 판만
    # 60~180초를 기다려야 한다.
    _schedule_next(uid, min(RNG.randint(60, 180), _cooldown(uid)))
    _give_starter(uid, body.starter)
    token, exp = auth.issue_token(uid, ip, body.device, auth.ip_is_real(request))
    user = db.q1("SELECT * FROM users WHERE id=?", (uid,))
    return {"token": token, "expiresAt": exp, "user": auth.user_public(user),
            "balls": config.BALLS_START,
            "message": "%s 님, 반갑습니다!" % name}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request):
    ip = auth.client_ip(request)
    _fail_check(body.username, ip)
    user = db.q1("SELECT * FROM users WHERE username=?", (body.username.strip(),))
    if not user or not auth.verify_password(body.password, user["pw_hash"],
                                            user["pw_salt"], user["pw_iter"]):
        _fail_add(body.username, ip)
        raise HTTPException(401, "아이디 또는 비밀번호가 맞지 않습니다.")
    _fail_clear(body.username, ip)
    db.run("UPDATE users SET last_login=?, last_ip=? WHERE id=?",
           (auth.now_iso(), ip, user["id"]))
    token, exp = auth.issue_token(user["id"], ip, body.device,
                                  auth.ip_is_real(request))
    return {"token": token, "expiresAt": exp, "user": auth.user_public(user)}


@app.post("/api/auth/auto")
def auto_login(body: AutoIn, request: Request):
    """저장된 토큰으로 자동 로그인. 기기가 같아야 하고, IP 를 알 수 있으면 IP 도 본다."""
    # 세션과 계정을 한 번에 읽는다 (왕복 2회 -> 1회).
    sess, user = auth.lookup_session_with_user(body.token)
    if not sess:
        raise HTTPException(401, "저장된 로그인이 만료되었습니다.")
    # 세션에 기기가 적혀 있으면 **반드시** 같아야 한다.
    # 예전에는 `and body.device` 가 붙어 있어서, 기기를 빈 값으로 보내면
    # 검사를 통째로 건너뛰었다. 토큰만 있으면 아무 데서나 들어올 수 있었다.
    if sess["device"] and sess["device"] != (body.device or ""):
        raise HTTPException(401, "다른 기기입니다. 비밀번호로 로그인해 주세요.")
    # IP 비교는 양쪽 다 진짜 IP 를 알 수 있을 때만 한다.
    # 도커 포트포워딩 뒤에서는 모두가 게이트웨이 IP 로 보여서 비교가 무의미하다.
    ip = auth.client_ip(request)
    now_real = auth.ip_is_real(request)
    if config.REQUIRE_IP and sess["ip_real"] and now_real and sess["ip"] != ip:
        raise HTTPException(
            401, "접속 위치(IP)가 바뀌었습니다. 비밀번호로 다시 로그인해 주세요.")
    auth.touch_session(body.token, ip)
    db.run("UPDATE users SET last_login=?, last_ip=? WHERE id=?",
           (auth.now_iso(), ip, user["id"]))
    return {"token": body.token, "expiresAt": sess["expires_at"],
            "user": auth.user_public(user),
            "ipChecked": bool(sess["ip_real"] and now_real)}


@app.post("/api/auth/logout")
def logout(ctx=Depends(current)):
    auth.revoke_token(ctx["token"])
    return {"ok": True}


@app.delete("/api/auth/account")
def delete_account(body: DeleteIn, ctx=Depends(current)):
    u = ctx["user"]
    if not auth.verify_password(body.password, u["pw_hash"], u["pw_salt"], u["pw_iter"]):
        raise HTTPException(401, "비밀번호가 맞지 않습니다.")
    n = db.q1("SELECT COUNT(*) c FROM pokemon WHERE user_id=?", (u["id"],))["c"]
    # 길드 마스터가 그냥 사라지면 마스터 없는 길드가 남는다. 자리를 넘기고 지운다.
    guild.on_user_deleted(u["id"])
    board.drop_user_images(u["id"])        # 게시판 이미지 파일 (줄은 users 와 묶여 있지 않다)
    db.run("DELETE FROM users WHERE id=?", (u["id"],))
    return {"ok": True, "deletedPokemon": n,
            "message": "계정과 포켓몬 %d마리를 삭제했습니다." % n}


@app.get("/api/me")
def me(ctx=Depends(current)):
    return deps.json_response(_me_data(ctx))   # 1분마다 온다 - JSON 을 바로 만든다 (11/23 부하 줄이기)


@app.get("/api/sync")
def sync_bundle(ctx=Depends(current)):
    """앱 동기화 한 번에 (2.5.4, 11/23 부하 줄이기): /api/me + 바탕화면 포켓몬 + 친구 목록.

    앱은 90초마다 이 셋을 따로 불렀다 - 요청마다 세션 확인 · HTTP 처리 · HTTPS · 압축이 붙어 전체 요청의 40% 였다.
    내용은 따로 부를 때와 같다. me 를 먼저 센다 (다 자란 알이 여기서 깨면 바탕화면 목록에 바로 든다). 옛 앱은 그대로
    셋을 부르고, 새 앱은 이 주소가 없는 옛 서버면(404) 셋으로 돌아간다. me · 친구가 터지면 그 칸만 null - 따로 부를 때
    me · 친구 실패를 동기화 실패로 치지 않던 것과 같다. 바탕화면 목록이 터지면 요청 전체가 실패한다 (그때도 같았다).
    """
    uid = ctx["user"]["id"]
    try:
        me_out = _me_data(ctx)
    except Exception as e:                                   # noqa: BLE001
        print("[sync] me 실패 %s: %r" % (uid, e))
        me_out = None
    rows = db.q("SELECT * FROM pokemon WHERE user_id=? AND on_desktop=1 ORDER BY on_desktop DESC, slot ASC, id ASC",
                (uid,))
    pokemon = [deps.decorate_row(r) for r in rows]
    try:
        friends = social.listing(uid)
    except Exception as e:                                   # noqa: BLE001
        print("[sync] 친구 실패 %s: %r" % (uid, e))
        friends = None
    return deps.json_response({"pokemon": pokemon, "me": me_out, "friends": friends})


def _me_data(ctx):
    """/api/me 의 내용 (dict). /api/me 와 /api/sync 가 같이 쓴다."""
    u = ctx["user"]
    uid = u["id"]
    # 아르케 예약 글 · 장 열림 글 (2.5.0 - 2.4.0 의 나그네 예약 글을 아르케 ensure_posts 하나로 합쳤다, f9dfd1d):
    # 게시판을 아무도 안 여는 동안에도 때가 되면 올라가게 (프로세스 안에서 POST_EVERY 초에 한 번만 본다)
    try:
        arche.ensure_posts()
    except Exception as e:                                   # noqa: BLE001
        print("[me] 아르케 예약 글 확인 실패: %r" % e)
    # 두 숫자를 한 번에 센다. Turso 는 원격이라 왕복 한 번이 100ms 다 -
    # 나눠 물어볼 이유가 없다.
    st = db.q1("SELECT * FROM wild_state WHERE user_id=?", (uid,))
    # 걸어다닌 만큼 친밀도를 올린다. 이 라우트가 이미 wild_state 를 읽고
    # 있어서 조회가 늘지 않고, 20분에 한 번만 쓰기 두 문장이 나간다.
    walked = walk.settle(uid, st)
    # 다 자란 알은 여기서 부화한다. 태어난 포켓몬이 아래 목록·자리 계산에
    # 들어가야 하므로 세기 전에 한다.
    hatched = eggs.hatch_ready(uid)
    c = db.q1("SELECT COUNT(*) c, SUM(on_desktop) d FROM pokemon"
              " WHERE user_id=?", (uid,))
    box = c["c"] or 0
    desk = c["d"] or 0

    # **선물을 먼저 지급하고 지갑을 읽는다.** 순서를 바꾸면 "5000원을
    # 받았습니다" 라고 알리면서 화면의 소지금은 받기 전 값이 된다 -
    # 다음 sync 까지 90초 동안 어긋나 있다.
    _arche_gift(uid)                    # 아르케 장 선물을 선물함에 넣는다 (2.4.0) - 바로 아래에서 같이 받는다
    try:
        # 시즌 7 바탕화면 도구 (낡은낚싯대 · 고라파덕물뿌리개): 한 번만 선물함에 - 여기서 넣어야 이 동기화에서 바로 받는다
        # (낚시 · 텃밭 카드를 읽을 때도 넣지만 그건 선물을 나눠 준 뒤라 다음 동기화까지 기다린다)
        items.give_desk_tools(uid)
    except Exception as e:                                  # noqa: BLE001
        print("[desk-tools] %s: %r" % (uid, e))
    gifts = items.gift_claim(uid)
    if gifts:
        fresh = db.q1("SELECT balls, money FROM users WHERE id=?", (uid,))
        if fresh:
            balls, money = fresh["balls"], fresh["money"]
        else:
            balls, money = u["balls"], u["money"]
    else:
        balls, money = u["balls"], u["money"]

    return {
        "user": auth.user_public(u),
        "walked": walked,
        "balls": balls,
        "money": money,
        # 사용자 행을 이미 들고 있으니 balls 를 넘겨 users 를 다시 안 읽는다.
        # 선물을 받았으면 위에서 다시 읽은 값이다.
        "bag": items.bag_get(uid, balls),
        "box": box, "onDesktop": desk,
        "limits": {"maxBox": config.MAX_BOX, "maxParty": config.MAX_PARTY,
                   "grassTtl": config.GRASS_TTL, "wildTtl": config.WILD_TTL},
        "stats": {"encounters": st["encounters"] if st else 0,
                  "caught": st["caught"] if st else 0,
                  "fled": st["fled"] if st else 0},
        # 아직 안 본 대전 수. 상대가 걸어와서 생긴 것도 여기 들어온다.
        # 이걸 위해 폴링을 새로 두지 않는다 - 어차피 90초마다 도는 sync 가
        # 이 라우트를 부르므로 여기에 얹는다. 쿼리 한 번 는다.
        "pvpUnseen": pvp.unseen_count(uid),
        # 오늘 랜덤 배틀을 몇 판 더 걸 수 있나 (1.13 - 트레이 메뉴의 '랜덤 배틀 (N판 남음)'). 같은 이유로 여기에 얹는다.
        "fight": pvp.fight_left(uid),
        # 운영자가 넣어 둔 선물. **위에서 이미 지급했다** - 받았다는 것을
        # 알리려면 지급과 알림이 한 흐름이어야 한다. 대전 수와 같은
        # 이유로 폴링을 새로 두지 않고 여기에 얹는다.
        "gifts": gifts,
        # 포켓몬 알. 바탕화면에 띄우고, hatched 인 것은 부화 연출을 한 뒤
        # /api/eggs/{id}/seen 을 부른다. 그전까지는 계속 실려 온다.
        "eggs": eggs.public(uid),
        "hatchedNow": hatched,
        # 레이드 안내 (1.5.0). 다음 회차·보스·안 본 결과. 대전 수·선물과
        # 같은 이유로 폴링을 새로 두지 않고 여기에 얹는다. 이벤트 기간이
        # 아니면 None 이고 질의도 안 나간다.
        "raid": raid.me_card(uid),
        # 실시간 배틀 안내 (초대가 와 있거나, 싸우던 판이 남아 있거나,
        # 결과를 아직 안 봤을 때). 상대가 기다리고 있으므로 이 동기화로라도
        # 알려야 한다.
        "live": live.me_card(uid),
        # 도감 업적 (시즌 3). 안 본 것만. 화면이 게임 안에서 알리고 seen 을 부른다
        # - 운영체제 알림은 쓰지 않는다(게임 안의 일이라서).
        "achievements": achievements.me_card(uid),
        # 메가진화 (시즌 3): 키스톤·빛나는 돌을 띄울 개체·받을 스톤
        "bond": mega.me_card(uid),
        # 게시판 (1.8.0): 가장 최근 공지의 번호. 화면이 '새 공지' 를 표시한다
        "board": board.me_card(uid),
        # 길드 (1.10.1): 남이 쓴 가장 최근 채팅 줄의 번호. 화면이 길드 탭에 점을 찍는다
        "guild": guild.me_card(uid),
        # 탐험 파견 (1.10.4): 나가 있는 수·돌아온 수·다음 것이 돌아오기까지 남은 초.
        # 돌아온 것이 있으면 화면이 바탕화면에 보따리를 놓는다.
        "expedition": expedition.me_card(uid),
        # 새 기술머신 (1.11.0): 받고 가방에서 아직 안 본 수. 화면이 가방 탭에 점을 찍는다
        "tmNew": tms.new_count(uid),
        # 풀숲 부스트 (2.1.1): 버닝 부스터 · 타입 스프레이 남은 초 (가방 설명은 /api/shop 에 실린 같은 값을 쓴다)
        "boosts": boosts.state(uid),
        # 포켓몬과 집중하기: 진행 중인 집중 (다른 PC · 다시 켠 앱이 이어 받는다). 쓰지 않는다 - 끊긴 것은 stale 로만
        "focus": focus.me_card(uid),
        # 포스크탑 올림픽: 다음 경기까지 남은 초 · 내 신청 수. 앱이 2시 중계를 예약한다. 기간 밖이면 None (질의 없음).
        # 2시가 지난 뒤 처음 오는 요청이 그날 경기를 치른다 (olympics.ensure_ran - 한 번만)
        "olympics": olympics.me_card(uid),
        # 공습 (2.3.0): 오늘 공습까지 남은 초 · 했나. 앱이 그 시각에 공습을 연다
        "airraid": _airraid_card(uid),
        # 아르케의 여섯 봉인 (2.4.0): 이벤트 일주일 전 ~ 끝난 하루 뒤에만. 앱이 이걸 보고 60초 폴링(/api/arche)을 켠다
        "arche": _arche_card(uid),
        # 시간의 균열 (시즌 8): 이벤트 창 안에서만 (밖이면 None). 앱이 집결 빛기둥 · 트레이 줄 · 끊긴 판 다시 잇기에 쓴다
        "rift": _rift_card(uid),
        # 랜덤 배틀컵 (시즌 9): 기간 안에서만 (밖이면 None). 앱이 이벤트 탭 · 트레이 줄 · 상대 발견 카드에 쓴다
        "cup": _cup_card(uid),
        # 낚시 (시즌 7): 연못 카드. 열리기 전이면 None (앱은 연못을 안 띄운다). 입질 시각은 안 싣고 ready 만 -
        # 알림을 못 받은 앱이 여기서 알고 입질을 연다. 재시작한 앱은 hooked 카드의 wild 로 낚인 야생을 되살린다.
        # 카드가 터지면 칸째 뺀다 (_fish_card)
        **_fish_card(uid, u),
        # 열매 텃밭 (시즌 7): 화분 셋 · 오늘 거둔 수 · 오늘 먹인 포켓몬 · 오늘 받은 친구 물. 열리기 전이면 None (앱은 화단을
        # 안 띄운다). 앱이 꺼져 있던 동안 자란 것도 이 카드 하나로 맞춘다 (단계는 서버 시계). 터지면 칸째 뺀다 (_garden_card)
        **_garden_card(uid),
        "session":{"ip": ctx["session"]["ip"], "expiresAt": ctx["session"]["expires_at"]},
    }


def _fish_card(uid, user_row):
    """/api/me 에 펼쳐 넣을 낚시 칸 - {"fish": 카드} (열리기 전이면 카드가 None), 카드가 터지면 {} (칸이 없다).

    여기서 터지면 모든 사람의 동기화가 멈추니 삼킨다 (공습 카드와 같다). 다만 None 으로 삼키면 안 된다 - 앱은 fish 칸이
    있을 때만 움직이고 None 을 '시즌이 닫힘' 으로 읽어 연못을 걷는다. 한 번 터진 것으로 입질 중인 연못이 걷히지 않게,
    칸을 빼서 '이번엔 모름' 으로 둔다 (앱은 칸이 없으면 연못을 건드리지 않는다 - app.py 의 '"fish" in me')."""
    try:
        return {"fish": fishing.card(uid, user_row)}
    except Exception as e:                                  # noqa: BLE001
        print("[fishing] 카드 실패 %s: %r" % (uid, e))
        return {}


def _garden_card(uid):
    """/api/me 에 펼쳐 넣을 텃밭 칸 - {"garden": 카드} (열리기 전이면 None), 터지면 {} (칸이 없다).

    낚시 칸과 같은 까닭: None 은 앱이 '시즌이 닫힘' 으로 읽어 화단을 걷는다 - 한 번 터진 것으로 걷히지 않게 '이번엔 모름'."""
    try:
        return {"garden": garden.card(uid)}
    except Exception as e:                                  # noqa: BLE001
        print("[garden] 카드 실패 %s: %r" % (uid, e))
        return {}


def _airraid_card(uid):
    """공습 카드. 여기서 터지면 모든 사람의 동기화가 멈춘다 - 실패하면 없는 것으로."""
    try:
        return airraid.me_card(uid)
    except Exception as e:                                  # noqa: BLE001
        print("[airraid] 카드 실패 %s: %r" % (uid, e))
        return None


def _arche_card(uid):
    """아르케 카드. 공습 카드와 같다 - 여기서 터지면 모든 사람의 동기화가 멈춘다, 실패하면 없는 것으로."""
    try:
        return arche.me_card(uid)
    except Exception as e:                                  # noqa: BLE001
        print("[arche] 카드 실패 %s: %r" % (uid, e))
        return None


def _rift_card(uid):
    """균열 카드. 공습 카드와 같다 - 여기서 터지면 모든 사람의 동기화가 멈춘다, 실패하면 없는 것으로."""
    try:
        return rift.me_card(uid)
    except Exception as e:                                  # noqa: BLE001
        print("[rift] 카드 실패 %s: %r" % (uid, e))
        return None


def _cup_card(uid):
    """배틀컵 카드. 여기서 터지면 모든 사람의 동기화가 멈춘다 - 실패하면 없는 것으로."""
    try:
        return cup.me_card(uid)
    except Exception as e:                                  # noqa: BLE001
        print("[cup] 카드 실패 %s: %r" % (uid, e))
        return None


def _arche_gift(uid):
    try:
        arche.give_gift(uid)
    except Exception as e:                                  # noqa: BLE001
        print("[arche] 장 선물 실패 %s: %r" % (uid, e))


class EggDesktopIn(BaseModel):
    on: bool = True


@app.post("/api/eggs/{egg_id}/desktop")
def egg_desktop(egg_id: int, body: EggDesktopIn, ctx=Depends(current)):
    """알을 데리고 다니거나 박스에 넣는다. 데리고 다니는 동안에만 자란다."""
    try:
        eggs.set_desktop(ctx["user"]["id"], egg_id, body.on)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"ok": True}


@app.post("/api/eggs/{egg_id}/seen")
def egg_seen(egg_id: int, ctx=Depends(current)):
    """부화를 화면에 알렸다. 이제 /api/me 에 안 싣는다."""
    if not eggs.mark_announced(ctx["user"]["id"], egg_id):
        raise HTTPException(404, "그런 알이 없습니다.")
    return {"ok": True}


# ---------------------------------------------------------------- 포켓몬
def _mons(user_id, only_desktop=False):
    sql = "SELECT * FROM pokemon WHERE user_id=?"
    if only_desktop:
        sql += " AND on_desktop=1"
    sql += " ORDER BY on_desktop DESC, slot ASC, id ASC"
    return [db.row_to_mon(r) for r in db.q(sql, (user_id,))]


_decorate = deps.decorate


def _box_names(uid):
    rows = db.q("SELECT no, name FROM box_name WHERE user_id=?", (uid,))
    return dict((str(r["no"]), r["name"]) for r in rows)


def _box_counts(uid):
    """박스마다 몇 마리 들었나. 데리고 다니는 애는 박스를 차지하지 않는다."""
    rows = db.q("SELECT box, COUNT(*) AS n FROM pokemon"
                " WHERE user_id=? AND on_desktop=0 GROUP BY box", (uid,))
    return dict((str(r["box"]), r["n"]) for r in rows)


def assign_boxes(uid):
    """박스를 처음 쓰는 사람의 포켓몬을 잡은 순서대로 30마리씩 나눠 담는다.

    옛 행은 전부 0번 박스라, 그대로 두면 한 박스에 수백 마리가 들어 있는
    꼴이 된다. **한 번만** 한다 - 0번이 넘치는 동안만 돈다.
    """
    size = config.BOX_SIZE
    # 이미 나눠 담았으면(0번 아닌 박스가 하나라도) 바로 끝 - 상자를 열 때마다 그 사람 포켓몬을 다 읽었다 (11/23 부하 줄이기)
    if db.q1("SELECT 1 FROM pokemon WHERE user_id=? AND on_desktop=0 AND box<>0 LIMIT 1", (uid,)) is not None:
        return False
    rows = db.q("SELECT id, box FROM pokemon WHERE user_id=? AND on_desktop=0"
                " ORDER BY id ASC", (uid,))
    if len(rows) <= size or any(r["box"] for r in rows):
        return False                      # 넘치지 않거나 이미 나눠 담았다
    for i, r in enumerate(rows):
        no = min(i // size, config.BOX_COUNT - 1)
        if no != r["box"]:
            db.run("UPDATE pokemon SET box=? WHERE id=?", (no, r["id"]))
    return True


def _dress(uid, raw):
    """상자 목록에 싣는 모습 - 도감 정보 · 유대 · 탐험 중 · 리본. 전체 목록과 고친 것만 받기(pick)가 같이 쓴다."""
    return _dress_finish(uid, [_decorate(m) for m in raw])


def _dress_rows(uid, rows):
    """_dress 와 같은데 DB 행에서 - 행이 그대로인 포켓몬은 지난번 decorate 를 쓴다 (deps.decorate_row, 11/23 부하 줄이기).
    기억해 둔 dict 는 여럿이 같이 쓰므로 겉만 복사해서 뒤처리(유대 · 탐험 중 · 리본)가 고친다."""
    return _dress_finish(uid, [dict(deps.decorate_row(r)) for r in rows])


def _dress_finish(uid, mons):
    # 유대 미션을 마쳤나 (10/22). 가방이 메가스톤을 지닐 수 있는 개체만 밝힌다 - 마치지 않으면 메가진화 못 한다.
    mega.mark_bonded(mons)
    # 탐험에 나가 있는 포켓몬 (1.10.4). 관리 창이 '탐험 중' 으로 적고, 꺼내기·놓아주기를 막는다.
    away = expedition.away_ids(uid)
    if away:
        for m in mons:
            if m["id"] in away:
                m["away"] = True
    # 리본 (포스크탑 올림픽에서 처음 생겼다). 관리 창 상세가 한 줄로 그린다. 없는 포켓몬은 칸이 없다.
    rib = olympics.ribbons_of(uid)
    if rib:
        for m in mons:
            if m["id"] in rib:
                m["ribbons"] = rib[m["id"]]
    return mons


def _box_info(uid):
    return {"size": config.BOX_SIZE, "count": config.BOX_COUNT,
            "names": _box_names(uid), "used": _box_counts(uid)}


def box_listing(uid):
    """상자 전체 (GET /api/pokemon 의 내용). 검사는 이걸 바로 부른다."""
    assign_boxes(uid)
    # 알은 따로 싣는다. 포켓몬 목록에 섞으면 옛 클라이언트가 알을 포켓몬으로
    # 그리려다 터진다. 새 관리 창이 둘을 합쳐 보여준다.
    rows = db.q("SELECT * FROM pokemon WHERE user_id=? ORDER BY on_desktop DESC, slot ASC, id ASC", (uid,))
    return {"pokemon": _dress_rows(uid, rows),
            "eggs": eggs.box_list(uid),
            "boxes": _box_info(uid)}


@app.get("/api/pokemon")
def list_pokemon(ctx=Depends(current)):
    # 상자 전체라 크다 (800마리면 1MB 넘게). FastAPI 의 jsonable_encoder 를 건너뛴다 (deps.json_response).
    return deps.json_response(box_listing(ctx["user"]["id"]))


# 고친 것만 받기에 한 번에 물을 수 있는 수. 여러 마리 옮기기 · 놓아주기(한 번에 200마리)보다 넉넉하게.
PICK_MAX = 1000


class PickIn(BaseModel):
    ids: list = Field(default_factory=list, max_length=PICK_MAX)


@app.post("/api/pokemon/pick")
def pick_pokemon(body: PickIn, ctx=Depends(current)):
    """상자 창이 동작 하나 뒤에 **바뀐 것만** 다시 받는다 (2.5.0).

    예전에는 옮기기 · 데리고 다니기 · 별명 하나에도 상자 전체(GET /api/pokemon - 800마리면 1MB 넘게)를 다시
    받았다. 11/14 새벽 14분 동안 상자 다시 받기 492번이 서버 시간 122초였다. 이제 창은 건드린 포켓몬의 번호만
    보내고 그것만 받아 그 줄만 고친다.

        보내는 것   {"ids": [포켓몬 번호...]}       건드린 것 + 창이 알던 파티 (알은 음수라 빼고 보낸다)
        받는 것     {"pokemon": [...], "eggs": [...], "boxes": {...}}

    pokemon 에는 물은 것 가운데 아직 내 것인 것 **+ 지금 데리고 다니는 것 전부**(많아야 여섯)가 실린다 - 하나를
    파티에 넣거나 빼면 다른 것의 자리 번호가 움직이고, 파티 바꾸기는 처음 보는 것을 올린다. 물었는데 없는 것은
    놓아졌거나 남의 것이다 (창이 지운다). 알은 몇 개 안 되므로 늘 전부, 박스 칸 수도 늘 새로 싣는다.
    모습은 전체 목록과 똑같다 (_dress).
    """
    uid = ctx["user"]["id"]
    try:
        ids = sorted(set(int(x) for x in body.ids if int(x) > 0))
    except (TypeError, ValueError):
        raise HTTPException(400, "포켓몬 번호를 알 수 없습니다.")
    rows = {}
    for r in db.q("SELECT * FROM pokemon WHERE user_id=? AND on_desktop=1", (uid,)):
        rows[r["id"]] = r
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for r in db.q("SELECT * FROM pokemon WHERE user_id=? AND id IN (%s)" % ",".join("?" * len(part)),
                      [uid] + part):
            rows[r["id"]] = r
    mons = [db.row_to_mon(r) for r in rows.values()]
    return deps.json_response({"pokemon": _dress(uid, mons),
                               "eggs": eggs.box_list(uid),
                               "boxes": _box_info(uid)})


class ClaimIn(BaseModel):
    stone: str = ""


@app.get("/api/bond/{pid}")
def bond_card(pid: int, ctx=Depends(current)):
    """한 개체의 유대 미션 (메가진화, 시즌 3)."""
    out = mega.card(ctx["user"]["id"], pid)
    if out is None:
        raise HTTPException(404, "그런 포켓몬이 없습니다.")
    out["keystone"] = mega.keystone_card(ctx["user"]["id"])
    return out


@app.post("/api/bond/{pid}/start")
def bond_start(pid: int, ctx=Depends(current)):
    """빛나는 돌을 눌렀다 - 유대 미션을 연다."""
    try:
        return mega.start(ctx["user"]["id"], pid)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/bond/{pid}/claim")
def bond_claim(pid: int, body: ClaimIn, ctx=Depends(current)):
    """미션을 다 채웠다 - 메가스톤을 받는다 (X/Y 는 여기서 고른다)."""
    try:
        return mega.claim(ctx["user"]["id"], pid, (body.stone or "").upper())
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/bond/{pid}/seen")
def bond_seen(pid: int, ctx=Depends(current)):
    """저절로 받은 메가스톤을 알렸다."""
    mega.mark_seen(ctx["user"]["id"], pid)
    return {"ok": True}


@app.get("/api/achievements")
def list_achievements(ctx=Depends(current)):
    """도감 업적 전부와 진행. 숨은 업적은 달성 전까지 가린다."""
    return achievements.public(ctx["user"]["id"])


@app.get("/api/titles")
def list_titles(ctx=Depends(current)):
    """칭호 전부와 얻는 조건 (도감 탭의 칭호 목록, 1.8.1)."""
    return achievements.titles(ctx["user"]["id"])


@app.post("/api/achievements/seen")
def seen_achievements(ctx=Depends(current)):
    """화면이 알렸다. 다음 /api/me 부터 안 싣는다."""
    achievements.mark_seen(ctx["user"]["id"])
    return {"ok": True}


@app.post("/api/pokemon/{pid}/box")
def set_box(pid: int, body: BoxIn, ctx=Depends(current)):
    """포켓몬을 다른 박스로 옮긴다. 데리고 다니던 애는 박스로 돌아온다."""
    uid = ctx["user"]["id"]
    _own(uid, pid)
    no = int(body.box)
    if no >= config.BOX_COUNT:
        raise HTTPException(400, "박스는 %d개까지입니다." % config.BOX_COUNT)
    n = db.q1("SELECT COUNT(*) AS n FROM pokemon"
              " WHERE user_id=? AND on_desktop=0 AND box=? AND id<>?",
              (uid, no, pid))
    if (n["n"] if n else 0) >= config.BOX_SIZE:
        raise HTTPException(409, "그 박스가 가득 찼습니다 (%d마리)." % config.BOX_SIZE)
    db.run("UPDATE pokemon SET box=?, on_desktop=0, slot=NULL WHERE id=?", (no, pid))
    return {"ok": True, "pokemon": _decorate(db.row_to_mon(_own(uid, pid)))}


@app.post("/api/pokemon/boxes/move")
def move_boxes(body: BoxMoveIn, ctx=Depends(current)):
    """박스의 포켓몬 여러 마리를 한 박스로 옮긴다 (1.10.6, 제보 #194).

    **다 옮기거나 하나도 안 옮긴다.** 자리가 모자라면 몇 칸이 모자란지 알려 주고 아무것도 안 건드린다 -
    반만 옮겨지면 어느 것이 갔는지 다시 찾아야 한다. 이미 그 박스에 있는 것은 자리를 새로 먹지 않는다.

    데리고 다니는 포켓몬은 받지 않는다 (한 마리씩 옮기는 길은 박스로 내려 준다 - set_box. 여기서
    여섯 마리를 한꺼번에 내리면 바탕화면이 통째로 빈다).
    """
    uid = ctx["user"]["id"]
    no = int(body.box)
    if no >= config.BOX_COUNT:
        raise HTTPException(400, "박스는 %d개까지입니다." % config.BOX_COUNT)
    ids = []
    for x in body.ids:
        try:
            x = int(x)
        except (TypeError, ValueError):
            raise HTTPException(400, "옮길 포켓몬을 알 수 없습니다.")
        if x > 0 and x not in ids:
            ids.append(x)
    if not ids:
        raise HTTPException(400, "옮길 포켓몬을 골라 주세요.")
    marks = ",".join("?" * len(ids))
    rows = db.q("SELECT id, on_desktop, box FROM pokemon WHERE user_id=? AND id IN (%s)" % marks,
                tuple([uid] + ids))
    if len(rows) != len(ids):
        raise HTTPException(404, "그런 포켓몬이 없습니다.")
    if any(r["on_desktop"] for r in rows):
        raise HTTPException(409, "데리고 다니는 포켓몬은 한꺼번에 옮길 수 없습니다. 먼저 박스에 넣어 주세요.")
    coming = [r["id"] for r in rows if int(r["box"] or 0) != no]
    used = db.q1("SELECT COUNT(*) AS n FROM pokemon WHERE user_id=? AND on_desktop=0 AND box=?", (uid, no))
    room = config.BOX_SIZE - (used["n"] if used else 0)
    if len(coming) > room:
        raise HTTPException(409, "그 박스에 자리가 모자랍니다 (남은 칸 %d, 옮길 포켓몬 %d마리)."
                            % (max(0, room), len(coming)))
    if coming:
        db.run("UPDATE pokemon SET box=? WHERE user_id=? AND on_desktop=0 AND id IN (%s)"
               % ",".join("?" * len(coming)), tuple([no, uid] + coming))
    return {"ok": True, "moved": len(coming), "box": no}


@app.post("/api/pokemon/boxes/name")
def set_box_name(body: BoxNameIn, ctx=Depends(current)):
    """박스 이름. 빈 이름을 보내면 기본 이름으로 돌아간다."""
    uid = ctx["user"]["id"]
    no = int(body.no)
    if no >= config.BOX_COUNT:
        raise HTTPException(400, "그런 박스가 없습니다.")
    name = (body.name or "").strip()
    if name:
        db.run("INSERT INTO box_name (user_id, no, name) VALUES (?,?,?)"
               " ON CONFLICT(user_id, no) DO UPDATE SET name=excluded.name",
               (uid, no, name))
    else:
        db.run("DELETE FROM box_name WHERE user_id=? AND no=?", (uid, no))
    return {"ok": True, "names": _box_names(uid)}


@app.get("/api/pokemon/desktop")
def list_desktop(ctx=Depends(current)):
    # 1분마다 온다 - 행이 그대로인 포켓몬은 지난번 decorate 를 쓰고(deps.decorate_row), JSON 도 바로 만든다 (11/23)
    rows = db.q("SELECT * FROM pokemon WHERE user_id=? AND on_desktop=1 ORDER BY on_desktop DESC, slot ASC, id ASC",
                (ctx["user"]["id"],))
    return deps.json_response({"pokemon": [deps.decorate_row(r) for r in rows]})


# 가방의 [지닌 포켓몬] 칸이 한 줄에 쓰는 것 (held_listing). 이름은 별명이 있으면 별명이다.
HELD_FIELDS = ("id", "species", "level", "num", "formNum", "shiny", "tint", "held", "heldKr", "onDesktop")


def held_listing(uid):
    """도구를 지닌 포켓몬만 (GET /api/pokemon/held 의 내용). 검사는 이걸 바로 부른다.

    상자 전체(GET /api/pokemon - 800마리면 1MB 넘게)를 받지 않고, 지닌 것만 줄 하나에 쓸 것만 싣는다 -
    번호 · 이름 · 종 이름 · 레벨 · 그림(도감 번호 · 폼 그림 번호 · 이로치 · 색조) · 지닌 도구와 그 이름 · 따라다님.
    모습은 상자 목록과 같은 decorate 에서 뽑는다 (행이 그대로면 지난번 것 - deps.decorate_row).
    줄 세우기는 앱이 한다 (도구 이름 → 포켓몬). 여기서는 상자 목록과 같은 차례로 준다."""
    rows = db.q("SELECT * FROM pokemon WHERE user_id=? AND held IS NOT NULL AND held<>''"
                " ORDER BY on_desktop DESC, slot ASC, id ASC", (uid,))
    out = []
    for r in rows:
        full = deps.decorate_row(r)
        m = dict((k, full[k]) for k in HELD_FIELDS if full.get(k) is not None)
        info = full.get("info") or {}
        m["name"] = info.get("name") or r["nickname"] or dex().name(r["species"])
        m["speciesKr"] = info.get("species") or dex().name(r["species"])
        out.append(m)
    return {"pokemon": out}


@app.get("/api/pokemon/held")
def list_held(ctx=Depends(current)):
    """도구를 지닌 포켓몬 (게시판 #1147) - 가방의 [지닌 포켓몬] 칸이 읽는다. 벗기기는 DELETE /api/pokemon/{pid}/hold.

    이 길을 모르는 옛 서버는 405 (같은 꼴의 DELETE /api/pokemon/{pid} 가 있다) - 앱은 그 칸에 '서버 업데이트 뒤에' 를 적는다."""
    return deps.json_response(held_listing(ctx["user"]["id"]))


def _own(uid, pid):
    r = db.q1("SELECT * FROM pokemon WHERE id=? AND user_id=?", (pid, uid))
    if not r:
        raise HTTPException(404, "그런 포켓몬이 없습니다.")
    return r


@app.post("/api/pokemon/{pid}/desktop")
def set_desktop(pid: int, body: DesktopIn, ctx=Depends(current)):
    uid = ctx["user"]["id"]
    _own(uid, pid)
    if body.on and expedition.is_away(uid, pid):
        raise HTTPException(409, "탐험에 나가 있는 포켓몬입니다. 돌아온 뒤에 데리고 다닐 수 있습니다.")
    if body.on:
        # 알도 한 자리를 차지한다 (deps.free_slot). 빈 자리가 없으면 None 이다 -
        # 예전의 next() 는 StopIteration 이 본문 없는 500 으로 나갔다.
        slot = deps.free_slot(uid, exclude=pid)
        if slot is None:
            raise HTTPException(409, "데리고 다닐 수 있는 건 알까지 합쳐 최대 %d마리입니다."
                                % config.MAX_PARTY)
        db.run("UPDATE pokemon SET on_desktop=1, slot=? WHERE id=?", (slot, pid))
    else:
        # 원래 있던 박스로 돌아가되, 그사이 거기가 찼으면 자리 있는 박스로 (1.9.1).
        row = _own(uid, pid)
        deps.to_box(uid, pid, prefer=(row["box"] if "box" in row.keys() else 0) or 0)
    return {"ok": True, "pokemon": _decorate(db.row_to_mon(_own(uid, pid)))}


@app.post("/api/pokemon/order")
def set_order(body: OrderIn, ctx=Depends(current)):
    """데리고 다니는 순서를 바꾼다.

    화면에서 끌어다 놓은 순서를 그대로 받는다. 자리(slot)는 0부터 다시
    매긴다 - 빈 번호를 남기면 나중에 한 마리를 넣고 뺄 때 순서가 튄다.

    보내온 목록에 없는 마리는 건드리지 않는다. 목록이 낡았을 수 있어서
    (다른 창에서 방금 바꿨다든지) 없는 것을 지우거나 내리면 안 된다.
    """
    uid = ctx["user"]["id"]
    ids = []
    for pid in body.ids:
        if pid in ids:
            continue                      # 같은 것이 두 번 오면 뒤엣것은 버린다
        ids.append(pid)
    if not ids:
        return {"ok": True, "moved": 0}
    if len(ids) > config.MAX_PARTY:
        raise HTTPException(400, "데리고 다닐 수 있는 건 최대 %d마리입니다."
                            % config.MAX_PARTY)

    # 내 것이고 지금 데리고 다니는 것만 자리를 준다. 남의 것을 섞어 보내도
    # 조용히 무시된다(조건이 WHERE 에 들어 있다).
    # **음수는 알이다** (1.4.1). 포켓몬 관리 창은 알을 -알id 로 목록에 섞어
    # 보낸다 - 같은 여섯 자리에서 순서를 맞바꾸기 때문이다.
    moved = 0
    for i, pid in enumerate(ids):
        if pid < 0:
            cur = db.run("UPDATE egg SET slot=? WHERE id=? AND user_id=?"
                         " AND on_desktop=1 AND hatched_at IS NULL", (i, -pid, uid))
        else:
            cur = db.run("UPDATE pokemon SET slot=? WHERE id=? AND user_id=?"
                         " AND on_desktop=1", (i, pid, uid))
        moved += cur.rowcount
    return {"ok": True, "moved": moved}


@app.post("/api/pokemon/{pid}/tint")
def set_tint(pid: int, body: TintIn, ctx=Depends(current)):
    """이로치 포켓몬의 색을 고른다 (1.8.0). 모든 사람의 화면에 그 색으로 나온다."""
    uid = ctx["user"]["id"]
    r = _own(uid, pid)
    if not r["shiny"]:
        raise HTTPException(409, "이로치 포켓몬만 색을 고를 수 있습니다.")
    t = (body.tint or "").strip() or None
    if not TINT.valid(t):
        raise HTTPException(400, "고를 수 없는 색입니다.")
    db.run("UPDATE pokemon SET tint=? WHERE id=?", (t, pid))
    return {"ok": True, "pokemon": _decorate(db.row_to_mon(_own(uid, pid)))}


@app.post("/api/pokemon/{pid}/favorite")
def set_favorite(pid: int, body: FavoriteIn, ctx=Depends(current)):
    """★ 즐겨찾기를 붙이거나 뗀다 (게시판 #1147 - 실수로 놓아주지 않게, ★ 붙은 것만 빨리 찾게).

    붙은 포켓몬은 놓아줄 수 없다 (한 마리 길은 409, 여러 마리 길은 빼고 놓아준다 - release · _release_one).
    내 포켓몬만 바꾼다 (남의 번호 · 없는 번호는 404). 돌려주는 것: {"ok", "favorite": 지금 값, "pokemon"}.
    """
    uid = ctx["user"]["id"]
    _own(uid, pid)
    db.run("UPDATE pokemon SET favorite=? WHERE id=? AND user_id=?", (1 if body.on else 0, pid, uid))
    mon = db.row_to_mon(_own(uid, pid))
    return {"ok": True, "favorite": bool(mon.get("favorite")), "pokemon": _decorate(mon)}


@app.patch("/api/pokemon/{pid}")
def set_nickname(pid: int, body: NicknameIn, ctx=Depends(current)):
    uid = ctx["user"]["id"]
    _own(uid, pid)
    nick = (body.nickname or "").strip() or None
    db.run("UPDATE pokemon SET nickname=? WHERE id=?", (nick, pid))
    achievements.safe_check(uid)     # 숨은 업적 '똑같은 이름'
    return {"ok": True, "pokemon": _decorate(db.row_to_mon(_own(uid, pid)))}


@app.delete("/api/pokemon/{pid}")
def release(pid: int, ctx=Depends(current)):
    uid = ctx["user"]["id"]
    r = _own(uid, pid)
    # ★ 즐겨찾기 (게시판 #1147) - 앱도 먼저 막지만 옛 앱(2.6.3)은 ★ 를 모른다. 이 말이 그대로 바닥에 뜬다
    if _favorite(r):
        raise HTTPException(409, _FAV_RELEASE)
    if expedition.is_away(uid, pid):
        raise HTTPException(409, _AWAY_RELEASE)
    # 여러 마리 길과 같은 제한 - 한쪽 길로만 배틀 중인 애를 놓을 수 있으면 막은 뜻이 없다
    # (배틀 줄이 주인 없는 포켓몬을 가리키게 된다).
    if _fighting(uid, pid):
        raise HTTPException(409, _BATTLE_RELEASE)
    gone = _release_row(uid, r)
    if gone is None:                         # 그사이 다른 요청(두 번 누르기 등)이 먼저 놓아줬다 - 또는 ★ 가 붙었다
        if _favorite(db.q1("SELECT * FROM pokemon WHERE id=? AND user_id=?", (pid, uid))):
            raise HTTPException(409, _FAV_RELEASE)
        raise HTTPException(404, "그런 포켓몬이 없습니다.")
    name, held = gone
    msg = "%s 을(를) 보내주었습니다." % name
    if held:
        msg += " 지니고 있던 %s은(는) 가방에 넣었습니다." % items.name_of(held)
    return {"ok": True, "message": msg}


_AWAY_RELEASE = "탐험에 나가 있는 포켓몬은 놓아줄 수 없습니다. 돌아온 뒤에 해 주세요."
_BATTLE_RELEASE = "배틀 중인 포켓몬은 놓아줄 수 없습니다. 배틀이 끝난 뒤에 해 주세요."
_FAV_RELEASE = "즐겨찾기(★)한 포켓몬은 놓아줄 수 없습니다. ★를 먼저 풀어 주세요."


def _favorite(r):
    """★ 즐겨찾기가 붙은 행인가 (게시판 #1147). 행이 없거나 칸이 없으면(옛 DB) False."""
    return bool(r is not None and "favorite" in r.keys() and r["favorite"])


def _release_row(uid, r):
    """포켓몬 한 줄을 놓아준다 (막을지는 부른 쪽이 먼저 본다). (이름, 지니던 도구) 를 돌려준다.
    그사이 이미 없어졌으면(같은 요청이 두 번 왔다) None.

    한 마리 놓아주기와 여러 마리 놓아주기가 같이 쓴다 - 한쪽에만 뒷정리가 늘면 다른 쪽으로 놓아준
    포켓몬의 도구·성장 기록이 남거나 사라진다.

    **지우기를 먼저 하고, 정말 지웠을 때만 도구를 돌려준다.** 예전 차례(도구 먼저 → 지우기)는 같은 놓아주기가
    겹쳐 오면 둘 다 SELECT 로 포켓몬을 보고 둘 다 가방에 도구를 넣었다 - 구애머리띠가 하나 더 생긴다.
    DELETE 의 rowcount 는 한 요청에만 1 이 나온다.

    **★ 즐겨찾기가 붙은 줄은 지우지 않는다** (게시판 #1147, favorite=0 을 DELETE 에 건다) - 부른 쪽이 본 뒤 그사이
    다른 창에서 ★ 를 붙였어도 놓아지지 않는다. 그때도 None 이다 (부른 쪽이 까닭을 다시 본다).
    """
    pid = int(r["id"])
    name = r["nickname"] or dex().name(r["species"])
    cur = db.run("DELETE FROM pokemon WHERE id=? AND user_id=? AND favorite=0", (pid, uid))
    if getattr(cur, "rowcount", 1) != 1:
        return None
    # 지닌 도구는 가방으로 돌려준다. 포켓몬과 같이 사라지면 4000원짜리
    # 구애머리띠가 놓아주기 한 번에 날아간다.
    held = r["held"] if "held" in r.keys() else None
    if held:
        items.bag_add(uid, held, 1)
    expedition.forget(uid, pid)              # 탐험 성장 기록 (1.10.5)
    return name, held


class ReleaseManyIn(BaseModel):
    ids: list = Field(default_factory=list, max_length=200)


@app.post("/api/pokemon/release-many")
def release_many(body: ReleaseManyIn, ctx=Depends(current)):
    """박스에서 고른 포켓몬 여러 마리를 한 번에 놓아준다.

    **한 마리씩 따로 판다** - 박스 옮기기(다 옮기거나 하나도 안 옮기기)와 다르다. 놓아주기는 자리를
    다투지 않으니 하나가 막혔다고 나머지까지 되돌릴 까닭이 없고, 못 놓은 것은 까닭과 함께 돌려준다:

      * 남의 것 · 없는 번호   - "그런 포켓몬이 없습니다." (한 마리 길의 404 와 같은 말)
      * 탐험에 나가 있다       - 한 마리 길과 같은 409 의 말
      * 지금 야생 배틀에 나가 있다 - 한 마리 길에는 없는 제한이다. 여러 마리는 박스 화면에서 한꺼번에
        고르는 것이라 배틀 중인 애가 모르고 섞이기 쉽다 (배틀 줄이 주인 없는 포켓몬을 가리키게 된다).
      * ★ 즐겨찾기가 붙어 있다 (게시판 #1147) - 빼고 놓아준다. failed 에 "favorite": True 로 싣고(옛 앱은 까닭만
        읽는다) 몇 마리인지 skippedFavorite 에 따로 센다. 알림 글은 "★ N마리는 놓아주지 않았습니다." 를 붙인다.
    """
    uid = ctx["user"]["id"]
    ids = []
    for x in body.ids:
        x = _release_id(x)
        if x is None:
            raise HTTPException(400, "놓아줄 포켓몬을 알 수 없습니다.")
        if x > 0 and x not in ids:
            ids.append(x)
    if not ids:
        raise HTTPException(400, "놓아줄 포켓몬을 골라 주세요.")
    done, failed, bag = [], [], []
    for pid in ids:
        # 한 마리가 터져도(DB 잠김 등) 나머지는 계속 본다 - 이미 놓아준 것을 '실패' 로 덮어 쓰지 않게.
        # 터진 것은 놓아줬는지 모르니 까닭을 '다시 해 주세요' 로 둔다 (다시 하면 없어졌으면 '없다' 가 온다).
        try:
            one = _release_one(uid, pid)
        except Exception as e:                              # noqa: BLE001
            sys.stderr.write("[여러 마리 놓아주기] %s 실패: %s: %s\n" % (pid, type(e).__name__, str(e)[:160]))
            one = ("failed", {"id": pid, "reason": "잠시 문제가 있어 놓아주지 못했습니다. 잠시 뒤 다시 해 주세요."})
        kind, row = one
        if kind == "failed":
            failed.append(row)
            continue
        done.append({"id": pid, "name": row["name"]})
        if row["held"]:
            bag.append(items.name_of(row["held"]))
    fav = sum(1 for x in failed if x.get("favorite"))
    return {"ok": True, "released": done, "failed": failed, "heldToBag": bag, "skippedFavorite": fav,
            "message": _release_msg(len(done), len(failed) - fav, len(bag), fav)}


def _release_msg(n_done, n_failed, n_bag, n_fav=0):
    """여러 마리 놓아주기 알림 글. 앱의 Api._release_msg 와 같은 말 (나눠 보내거나 옛 서버로 한 마리씩 보내도 글이 같게).
    n_failed 는 ★ 로 뺀 것(n_fav)을 뺀 수다 - ★ 는 막힌 것이 아니라 일부러 뺀 것이라 따로 적는다 (게시판 #1147)."""
    msg = "%d마리를 보내주었습니다." % n_done if n_done else "한 마리도 놓아주지 못했습니다."
    if n_bag:
        msg += " 지니고 있던 도구 %d개는 가방에 넣었습니다." % n_bag
    if n_fav:
        msg += " ★ %d마리는 놓아주지 않았습니다." % n_fav
    if n_failed:
        msg += (" %d마리는 못 보냈습니다." if (n_done or n_fav) else " (%d마리 모두 막혔습니다)") % n_failed
    return msg


def _release_id(x):
    """여러 마리 놓아주기의 번호 하나를 정수로. 못 믿을 것은 None (400 이 된다).

    int() 에 그냥 넣으면 True 가 1번, 3.7 이 3번 포켓몬이 된다 - 남의 실수로 엉뚱한 포켓몬이 놓아지지 않게
    bool 은 거절하고, 실수는 3.0 처럼 정수 값일 때만 받는다. 글자는 '12' 같은 숫자 글자만.
    """
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, float):
        return int(x) if x.is_integer() else None
    if isinstance(x, str) and x.strip().lstrip("-").isdigit():
        return int(x.strip())
    return None


def _release_one(uid, pid):
    """여러 마리 놓아주기의 한 마리. ("done", {name, held}) 또는 ("failed", {id, name?, reason})."""
    r = db.q1("SELECT * FROM pokemon WHERE id=? AND user_id=?", (pid, uid))
    if r is None:
        return "failed", {"id": pid, "reason": "그런 포켓몬이 없습니다."}
    if _favorite(r):                         # ★ 즐겨찾기 (게시판 #1147) - 빼고 놓아준다
        return _fav_kept(r)
    if expedition.is_away(uid, pid):
        why = _AWAY_RELEASE
    elif _fighting(uid, pid):
        why = _BATTLE_RELEASE
    else:
        gone = _release_row(uid, r)
        if gone is None:                     # 그사이 다른 요청이 먼저 놓아줬다 - 또는 ★ 가 붙었다
            now = db.q1("SELECT * FROM pokemon WHERE id=? AND user_id=?", (pid, uid))
            if _favorite(now):
                return _fav_kept(now)
            return "failed", {"id": pid, "reason": "그런 포켓몬이 없습니다."}
        return "done", {"name": gone[0], "held": gone[1]}
    return "failed", {"id": pid, "name": r["nickname"] or dex().name(r["species"]), "reason": why}


def _fav_kept(r):
    """★ 가 붙어 놓아주지 않은 한 마리 (여러 마리 놓아주기의 failed 한 줄). 옛 앱은 reason 만 읽는다."""
    return "failed", {"id": int(r["id"]), "name": r["nickname"] or dex().name(r["species"]),
                      "reason": _FAV_RELEASE, "favorite": True}


# ---------------------------------------------------------------- 지닌 도구
class HoldIn(BaseModel):
    item: str = ""


def _held_of(row):
    return (row["held"] if "held" in row.keys() else None) or None


def _fighting(uid, pid):
    return deps.in_battle(uid, pid)         # 끝난 채 남은 줄은 세지 않는다 (1.10.4)


@app.post("/api/pokemon/{pid}/hold")
def hold(pid: int, body: HoldIn, ctx=Depends(current)):
    """가방의 도구 하나를 이 포켓몬에게 지니게 한다.

    지닐 수 있는지는 분류(cat)가 아니라 common/held.py 의 목록으로 본다 -
    금속코트처럼 진화의 돌이면서 지닐 수도 있는 것이 있다. 이미 무언가를
    지니고 있었으면 그건 가방으로 돌아간다. 한 마리에 하나다.
    """
    from common import held as HELD
    from common import korean
    uid = ctx["user"]["id"]
    r = _own(uid, pid)
    item = HELD.normalize(body.item)
    if not item:
        raise HTTPException(400, "지닐 수 없는 도구입니다.")
    if _fighting(uid, pid):
        raise HTTPException(400, "배틀 중에는 도구를 바꿀 수 없습니다.")
    cur = _held_of(r)
    name = r["nickname"] or dex().name(r["species"])
    if cur == item:
        return {"ok": True, "pokemon": _decorate(db.row_to_mon(r)),
                "bag": items.bag_get(uid),
                "message": korean.natural("%s은(는) 이미 %s을(를) 지니고 있다."
                                          % (name, items.name_of(item)))}
    # 메가스톤은 그 스톤으로 메가진화하는 종만 지닌다. 다른 종에게는 쓸모가 없고, 가방 화면이 파티 맨 앞
    # 빈손 포켓몬을 먼저 골라 두어서 모르고 넘겼다가 '스톤이 사라졌다' 고 했다 (10/22 오이쉬에 · 치엔파오).
    if HELD.is_mega_stone(item) and item not in mega.stones_for(r["species"]):
        # 스톤 이름 뒤에 조사를 붙이지 않는다 - '리자몽나이트X' 는 X 를 받침으로 읽어 '으로' 가 붙는다
        owner = dex().name((items.get(item) or {}).get("megaFor") or "") or "다른 포켓몬"
        raise HTTPException(400, korean.natural("%s에게 맞지 않는 메가스톤입니다 (%s 전용)." % (name, owner)))
    # 그리고 유대 미션을 마친 개체만 (10/22 사용자: 유대가 없으면 메가진화하면 안 된다)
    if HELD.is_mega_stone(item) and not mega.is_bonded(pid):
        raise HTTPException(400, korean.natural("%s은(는) 아직 유대 미션을 마치지 않아 메가스톤을 지닐 수 없습니다. "
                                                "유대 미션을 마친 포켓몬에게 지니게 해 주세요." % name))
    # 가방에서 먼저 뺀다. 없으면 여기서 끝난다 - 아무것도 안 바뀐다.
    if not items.bag_take(uid, item, 1):
        raise HTTPException(400, "%s이(가) 가방에 없습니다." % items.name_of(item))
    if cur:
        items.bag_add(uid, cur, 1)
    db.run("UPDATE pokemon SET held=? WHERE id=?", (item, pid))
    msg = "%s에게 %s을(를) 지니게 했다." % (name, items.name_of(item))
    if cur:
        msg += " %s은(는) 가방에 넣었다." % items.name_of(cur)
    after = db.row_to_mon(_own(uid, pid))
    msg += _form_note(db.row_to_mon(r), after, name)
    return {"ok": True, "pokemon": _decorate(after),
            "bag": items.bag_get(uid), "message": korean.natural(msg)}


def _form_note(before, after, name):
    """지니거나 벗겨서 모습이 바뀌었으면 한 문장 (기라티나 오리진폼·가면을 쓴 오거폰 …, 1.13)."""
    d = dex()
    a, b = d.form_for(before), d.form_for(after)
    if (a or {}).get("internal") == (b or {}).get("internal"):
        return ""
    if b:
        return " %s은(는) %s(이)가 되었다!" % (name, b.get("formKr") or b["internal"])
    return " %s은(는) 원래 모습으로 돌아왔다!" % name


@app.delete("/api/pokemon/{pid}/hold")
def unhold(pid: int, ctx=Depends(current)):
    """지닌 도구를 벗겨 가방에 넣는다."""
    from common import korean
    uid = ctx["user"]["id"]
    r = _own(uid, pid)
    cur = _held_of(r)
    if not cur:
        raise HTTPException(400, "지니고 있는 도구가 없습니다.")
    if _fighting(uid, pid):
        raise HTTPException(400, "배틀 중에는 도구를 바꿀 수 없습니다.")
    # 가방에 먼저 넣고 그다음 비운다. 중간에 죽으면 도구가 둘이 되는데,
    # 그건 사용자에게 이득이라 괜찮다. 반대는 안 된다.
    items.bag_add(uid, cur, 1)
    db.run("UPDATE pokemon SET held=NULL WHERE id=?", (pid,))
    name = r["nickname"] or dex().name(r["species"])
    after = db.row_to_mon(_own(uid, pid))
    return {"ok": True, "pokemon": _decorate(after),
            "bag": items.bag_get(uid),
            "message": korean.natural("%s의 %s을(를) 가방에 넣었다."
                                      % (name, items.name_of(cur)) + _form_note(db.row_to_mon(r), after, name))}


@app.post("/api/pokemon/{pid}/exp")
def add_exp(pid: int, body: ExpIn, ctx=Depends(current)):
    """경험치 부여.

    **이 경로는 테스트용이다.** 인증만 통과하면 경험치를 마음대로 넣을 수
    있어서, 도구 드랍이나 돈처럼 보상이 걸린 것에는 절대 연결하지 않는다.
    실제 경험치는 배틀 결과에서만 붙는다.
    운영에서는 POKET_ALLOW_ADD_EXP=0 으로 막는다.
    """
    if not config.ALLOW_ADD_EXP:
        raise HTTPException(403, "경험치는 배틀로만 얻을 수 있습니다.")
    uid = ctx["user"]["id"]
    _own(uid, pid)
    got = deps.grant_exp(uid, pid, body.amount)
    if got is None:
        raise HTTPException(500, "도감에 없는 종입니다.")
    out = {"ok": True, "level": got["level"], "leveledUp": got["leveledUp"],
           "learned": got["learned"],
           # 자리가 없어 아직 못 배운 것. 클라이언트가 이걸 보고 물어본다.
           "pending": got.get("pending") or [],
           "pendingIds": got.get("pendingIds") or [],
           "pokemon": _decorate(db.row_to_mon(_own(uid, pid)))}
    if got.get("evolve"):
        out["evolve"] = got["evolve"]
    return out


# ---------------------------------------------------------------- 야생 조우
def _schedule_next(uid, seconds):
    at = iso(now() + datetime.timedelta(seconds=int(seconds)))
    db.run("INSERT INTO wild_state (user_id, next_at) VALUES (?,?)"
           " ON CONFLICT(user_id) DO UPDATE SET next_at=?", (uid, at, at))
    return at


def _bump(uid, field):
    db.run("INSERT INTO wild_state (user_id, %s) VALUES (?,1)"
           " ON CONFLICT(user_id) DO UPDATE SET %s=%s+1" % (field, field, field),
           (uid,))


def _cooldown(uid=None):
    """다음 풀숲까지 (초). 버닝 부스터가 켜져 있으면 2~3분 (2.1.1, boosts)."""
    return boosts.cooldown(uid, RNG)


def _peek(mon):
    """숨은 포켓몬의 도트 열쇠 {num, form}. num 은 그릴 그림 번호 - 폼이 있으면 그 폼의 번호(decorate 의 formNum 과 같다),
    form 은 폼 열쇠(formKey) 또는 None. 야생은 지닌 도구 · 바꾼 폼이 없어 거의 늘 도감 번호 · None 이다."""
    d = dex()
    sp = d.get(mon.get("species")) or {}
    form = d.form_for(mon) if sp else None
    return {"num": int((form or sp).get("num") or 0), "form": form.get("form") if form else None}


def _wild_public(row, reveal):
    """풀숲 상태에서는 어떤 포켓몬인지 알려주지 않는다."""
    mon = json.loads(row["data"])
    # 남은 초 (2.2.1, 게시판 #472 나리나리): 앱이 expiresAt 에서 **제 컴퓨터 시계**를 빼서 셌더니, PC 시계가 1분만
    # 빨라도(야생은 60초) 남은 시간이 0 아래가 되어 풀숲이 1초 만에 사라졌다. 서버 시계로 센 값을 같이 준다.
    exp = auth.parse_iso(row["expires_at"])
    left = (exp - datetime.datetime.now(datetime.timezone.utc)).total_seconds() if exp else None
    out = {"id": row["id"], "state": row["state"], "throws": row["throws"],
           "expiresAt": row["expires_at"], "createdAt": row["created_at"],
           "expiresIn": max(0, int(left)) if left is not None else None,
           # 어디서 왔나 (시즌 7): grass = 풀숲 / fish = 낚았다 / hide = 숨은 포켓몬 (숨바꼭질 - 풀숲 차례 대신, peek 를 같이).
           # 앱은 fish 를 풀숲 끄기와 상관없이 연못 옆에 둔다
           "src": deps.wild_src(row),
           # 이벤트 포켓몬이 숨어 있으면 풀숲에 꽃이 핀다.
           #
           # **종은 여전히 안 알려준다.** 참/거짓 하나뿐이라 "뭔가 특별한
           # 것이 있다" 까지만 전해지고, 무엇인지는 눌러 봐야 안다.
           "bloom": row["species"] == config.EVENT_SPECIES}
    if row["state"] == "grass" and out["src"] == "hide":
        # 숨은 포켓몬 (숨바꼭질 시즌 7): 앱이 창 뒤에 반쯤 보이게 그릴 도트만 미리 준다 - 그림 번호 · 폼뿐이다.
        # 특성 · 이로치 · 레벨 · 종 이름은 **찾은 뒤에** (reveal). 도트가 곧 종이지만 '진짜 종의 모습' 은 설계가 고른 것.
        out["peek"] = _peek(mon)
    if reveal:
        mon["id"] = row["id"]
        mon["wild"] = True
        species = mon.get("species")
        out["pokemon"] = _decorate(mon)
        # 도감에 잡은 적이 있는 종인가 (12/17 게시판 - 본가처럼 표식에 몬스터볼). 앱이 표식 · 풍선 도움말에 그린다.
        # 숨겨진 특성이면 잡은 종이어도 볼을 안 붙인다 (12/21 게시판 - 잡은 종은 바로 쓰러뜨리는데 숨특을 놓치지 않게)
        try:
            out["pokemon"]["dexCaught"] = bool(species and not mon.get("hiddenAbility")
                                               and items.has_caught(row["user_id"], species))
        except Exception:                                   # noqa: BLE001
            pass
    return out


def _sweep(uid):
    """만료된 풀숲/야생 개체를 정리한다."""
    t = iso(now())
    gone = db.q("SELECT * FROM wild WHERE user_id=? AND expires_at < ?", (uid, t))
    for r in gone:
        # 지우기 · 걸린 배틀 닫기 · 도망 +1 · 다음 풀숲 (풀숲인 채면 MISS_COOLDOWN 까지만 · 못 찾은 숨은 포켓몬이면
        # HIDE_MISS_NEXT, 낚은 것이면 안 건드림)
        deps.end_wild(uid, r, "wild_expired")
    return [r["id"] for r in gone]


def _active(uid):
    return db.q1("SELECT * FROM wild WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,))


def _wild_levels(uid):
    """야생 레벨은 **바탕화면에 나와 있는 것 중 가장 낮은 레벨과 같게** 맞춘다.

    가장 높은 쪽에 맞추면 새로 잡은 저레벨이 영영 못 따라온다. 가장 낮은
    쪽에 맞추면 제일 약한 애가 항상 제 몫의 상대를 만나고, 학습장치로
    나머지도 같이 오르므로 파티 전체가 뒤처지지 않고 굴러간다.

    바닥이 고정되는 건 아니다 — 그 저레벨이 경험치를 받아 올라가면
    최저 레벨도 같이 올라가고, 야생도 따라 올라간다.

    종족값 상한은 그 레벨 기준으로 잡는다. 레벨만 같고 종족값이 두 배인
    상대가 나오면 레벨을 맞춘 의미가 없어지기 때문이다.
    """
    r = db.q1("SELECT MIN(level) low FROM pokemon WHERE user_id=? AND on_desktop=1",
              (uid,))
    low = (r["low"] if r and r["low"] else config.WILD_MIN_LEVEL)
    lvl = max(config.WILD_MIN_LEVEL, min(config.WILD_MAX_LEVEL, low))
    cap = config.WILD_BST_BASE + lvl * config.WILD_BST_PER_LEVEL
    return lvl, lvl, cap


def _event_mon(uid):
    """이벤트 포켓몬을 낼 차례인가. 낼 것이면 그 개체를, 아니면 None.

    갈래는 둘이다.

      1. **이벤트 볼을 가진 사람** — 잡을 때까지 반드시 나온다. 운영자가
         볼을 선물한 사람이 이벤트 대상이다. 볼을 준 것 자체가 명단이라
         따로 명단을 둘 필요가 없다.
      2. **그 밖의 모두** — 아주 가끔 만난다(EVENT_RESPAWN). 새로 가입한
         사람도, 이미 잡은 사람도 여기에 해당한다. 이 종은 이벤트가
         끝나도 게임에 남되 아주 귀하다.

    1번을 볼로 거는 이유가 있다. 조건 없이 "안 잡았으면 반드시" 로 하면
    **새로 가입한 사람이 막힌다** - 첫 풀숲이 Lv30 짜리인데 Lv5 스타팅
    으로는 못 이기고, 잡을 때까지 다른 포켓몬이 아예 안 나온다. 게다가
    볼이 없으면 보통 볼로 12% 를 뚫어야 한다. 실제로 검사가 이걸 잡았다
    (야생 30 / 파티 [5]).

    **roll_wild 를 안 거친다.** 야생 종족값 상한은 330 + 레벨x8 이라
    600짜리가 나오려면 파티 최저 레벨이 34는 되어야 한다. 그냥 굴리면
    이벤트가 고레벨 유저만의 것이 된다.
    """
    key = config.EVENT_SPECIES
    sp = dex().get(key)
    if not sp:
        return None                      # 도감에 없는 종을 적어 뒀다

    def make():
        return P.make_pokemon(sp, config.EVENT_LEVEL, RNG,
                              shiny_rate=config.SHINY_RATE)

    # 이벤트 대상인가. 볼을 아직 갖고 있고 아직 못 잡았으면 반드시 낸다.
    # 풀숲은 90초 뒤에 사라지므로 한 번만 내면 자리를 비운 사이에 놓친
    # 사람이 영영 못 갖는다.
    if (items.bag_count(uid, config.EVENT_BALL) > 0
            and not items.has_caught(uid, key)):
        return make()

    if RNG.random() >= config.EVENT_RESPAWN:
        return None
    return make()


def _hide_open():
    """숨바꼭질이 열렸나. 시즌 번호를 그때그때 본다 (fishing.is_open 과 같다)."""
    return season.SEASON >= config.HIDE_FROM


def _may_hide(uid):
    """이번 풀숲 차례를 숨은 포켓몬으로 굴려 봐도 되나 (앱이 hide=1 을 보냈을 때만 묻는다). **난수를 쓰지 않는다** -
    안 되는 때의 풀숲이 지금과 바이트 단위로 같게.

      · 열리기 전 - 시즌 6 은 지금 그대로.
      · 타입 스프레이 · 버닝 부스터가 켜져 있다 - 돈 주고 산 효과(그 타입 · 짧은 간격)를 숨은 차례가 갉아먹지 않게.
      · 낚시 줄을 던져 두었다 (cast · bite) - 숨은 포켓몬이 4분 떠 있는 동안 입질이 막히지 않게.
    """
    if not _hide_open():
        return False
    b = boosts.state(uid)
    if b["lureLeft"] > 0 or b["burnLeft"] > 0:
        return False
    return not fishing.line_cast(uid)


def _make_grass(uid, hide=False):
    """풀숲을 만들면서 어떤 포켓몬이 숨어 있을지 미리 정해둔다.

    hide 는 앱이 '지금 숨은 포켓몬을 보여 줄 수 있다' 고 했나 (GET /api/wild?hide=1, 숨바꼭질 시즌 7). 그러면 이 차례를
    HIDE_CHANCE 로 숨은 포켓몬(src='hide')으로 바꾼다 - 따로 더 내지 않고 **풀숲 차례를 바꾼다** (조우 · 수입이 늘지 않게).
    이벤트 · 업적 종이 나올 차례는 늘 보통 풀숲이다 (꽃 핀 풀숲 · 해금 종을 숨겨서 놓치게 하지 않는다).
    """
    mon = _event_mon(uid)
    if mon is None:
        # 도감 업적으로 풀린 울트라비스트·패러독스 (시즌 3)
        mon = achievements.unlock_mon(uid, RNG)
    src, ttl = "grass", config.GRASS_TTL
    if mon is None:
        lo, hi, cap = _wild_levels(uid)
        # 타입 스프레이(2.1.1)가 켜져 있으면 둘에 하나는 그 타입 종에서만 뽑는다. 그 레벨에 그 타입 종이 없으면
        # (빈 표) 평소대로. 평소 표에는 이벤트(할로윈)가 얹힌다.
        # 낚시가 열린 뒤(시즌 7)에는 두 표 모두 낚시 위주 종을 뺀다 - 열리기 전에는 빈 것이라 지금 표 그대로.
        skip = fishing.grass_exclude()
        # 숨은 포켓몬: 절반은 숨는 종 표, 나머지는 평소 표 (할로윈 · 스프레이 없이), 숨겨진 특성 1/4, 이로치는 그대로.
        # 막힌 때(_may_hide)를 **먼저** 보고 굴린다 - hide 가 없거나 막혔으면 난수를 한 번도 더 안 쓴다.
        if hide and _may_hide(uid) and RNG.random() < config.HIDE_CHANCE:
            mon = dex().roll_hide(lo, hi, RNG, max_bst=cap, exclude=skip,
                                  hidden_rate=HIDE.HIDE_HIDDEN_RATE, shiny_rate=config.SHINY_RATE)
            if mon is not None:
                src, ttl = "hide", config.HIDE_TTL
        if mon is None:
            lure = boosts.roll_boost(uid, RNG)
            if lure:
                mon = dex().roll_wild(lo, hi, RNG, max_bst=cap, boost=lure, exclude=skip,
                                      shiny_rate=config.SHINY_RATE)
        if mon is None:
            mon = dex().roll_wild(lo, hi, RNG, max_bst=cap, boost=halloween.spawn_boost(), exclude=skip,
                                  shiny_rate=config.SHINY_RATE)
    if mon is None:
        raise HTTPException(500, "등장 가능한 포켓몬이 없습니다.")
    t = now()
    # 숨은 포켓몬도 state 는 'grass' - 공개 · 잡기 · 끝내기 길을 그대로 탄다. 다른 것은 src 와 만료(HIDE_TTL)뿐.
    cur = db.run(
        "INSERT INTO wild (user_id, state, species, data, created_at, expires_at, src)"
        " VALUES (?,?,?,?,?,?,?)",
        (uid, "grass", mon["species"], json.dumps(mon), iso(t),
         iso(t + datetime.timedelta(seconds=ttl)), src))
    _bump(uid, "encounters")
    # 다음 풀숲은 이것이 사라진 뒤 + 보통 간격 (숨은 것은 240초 떠 있으니 그만큼 뒤 - 놓치면 end_wild 가 10초 뒤로 당긴다)
    _schedule_next(uid, ttl + _cooldown(uid))
    return db.q1("SELECT * FROM wild WHERE id=?", (cur.lastrowid,))


@app.get("/api/wild")
def wild_state(ctx=Depends(current), force: bool = False, hide: bool = False):
    """지금 상태를 알려주고, 시간이 됐으면 풀숲을 돋운다.

    hide (?hide=1, 숨바꼭질 시즌 7): 앱이 지금 숨은 포켓몬을 보여 줄 수 있다 (설정을 켰고 · 놀러 가 있지 않고 · 집중 ·
    올림픽 · 공습 · 긴급 숨기기 · 전체 화면이 아니다). 이것이 있을 때만 풀숲 차례를 숨은 포켓몬으로 굴린다 - 옛 앱 ·
    끈 사람은 보내지 않으니 받지 않는다 (끄는 쪽이 이득이 되지 않게 '보여 줄 수 있을 때만').
    """
    uid = ctx["user"]["id"]
    expired = _sweep(uid)
    row = _active(uid)
    st = db.q1("SELECT * FROM wild_state WHERE user_id=?", (uid,))
    next_at = st["next_at"] if st else None

    full = False
    if row is None:
        # force 는 보통 '지금 돋우라' 가 아니라 '지금 다시 봐 달라' 다.
        # 예전에는 force 가 맨 앞에 아무 조건 없이 있어서 뒤를 안 봤고,
        # 그래서 트레이의 '풀숲 찾아보기' 를 누르는 만큼 야생이 나왔다.
        # 5~7분 간격이 아무 의미가 없었다.
        # 지금은 테스트에서 명시적으로 열었을 때만 통한다.
        due = ((force and config.ALLOW_FORCE_WILD)
               or (next_at and auth.parse_iso(next_at) <= now())
               or not next_at)
        if due:
            # 돋우기는 사람마다 잠금 안에서 (시즌 7 낚시): 입질 열기 · 챔질도 같은 잠금을 잡는다 - 풀숲과 낚인 포켓몬이
            # 한꺼번에 둘이 되지 않게. 잠금을 기다리는 사이 다른 요청(챔질 · 같이 온 동기화)이 야생을 넣었을 수 있어 다시 본다.
            with fishing.user_lock(uid):
                row = _active(uid)
                if row is None and fishing.holds_grass(uid):
                    # 입질이 다가왔거나 · 입질 중이거나 · 낚인 포켓몬이 있다. 풀숲은 조금 뒤로 미룬다
                    next_at = _schedule_next(uid, fishing.GRASS_RETRY)
                elif row is None:
                    n = db.q1("SELECT COUNT(*) c FROM pokemon WHERE user_id=?", (uid,))["c"]
                    if n < config.MAX_BOX:
                        row = _make_grass(uid, hide=hide)
                        st = db.q1("SELECT * FROM wild_state WHERE user_id=?", (uid,))
                        next_at = st["next_at"] if st else None
                    else:
                        # 자리가 없어서 안 돋는다. 예전에는 여기서 그냥 지나가고
                        # next_at 도 그대로 둬서, 사용자 눈에는 어느 날부터 풀숲이
                        # 영영 안 돋는 고장으로만 보였다. 이유를 알려주고 시각도
                        # 다시 잡는다(안 그러면 지난 시각에 멈춰 있는다).
                        full = True
                        next_at = _schedule_next(uid, _cooldown(uid))

    out = {"wild": _wild_public(row, row["state"] == "revealed") if row else None,
           "nextAt": next_at, "balls": ctx["user"]["balls"], "expired": expired,
           "boosts": boosts.state(uid)}                     # 버닝 · 타입 스프레이 남은 초 (2.1.1)
    if full:
        out["boxFull"] = {"max": config.MAX_BOX,
                          "message": "포켓몬이 %d마리로 가득 차서 풀숲이 돋지"
                                     " 않습니다. 관리 창에서 놓아주거나"
                                     " 정리해 주세요." % config.MAX_BOX}
    if next_at:
        out["nextInSeconds"] = max(
            0, int((auth.parse_iso(next_at) - now()).total_seconds()))
    return out


@app.post("/api/wild/{wid}/reveal")
def wild_reveal(wid: int, ctx=Depends(current)):
    """풀숲을 클릭했다. 숨어 있던 포켓몬이 모습을 드러낸다."""
    uid = ctx["user"]["id"]
    _sweep(uid)
    row = db.q1("SELECT * FROM wild WHERE id=? AND user_id=?", (wid, uid))
    if not row:
        raise HTTPException(404, "풀숲이 이미 사라졌습니다.")
    if row["state"] == "revealed":
        return {"wild": _wild_public(row, True),
                "ballOptions": _ball_options(uid, ctx["user"], row)}
    exp = iso(now() + datetime.timedelta(seconds=config.WILD_TTL))
    db.run("UPDATE wild SET state='revealed', expires_at=? WHERE id=?", (exp, wid))
    # 도감에 '봤다' 로 남긴다. 예전에는 이겼거나 잡았을 때만 남아서,
    # 눈앞에서 도망간 포켓몬은 만난 적이 없는 것이 됐다.
    try:
        items.mark_seen(uid, json.loads(row["data"])["species"], False,
                        auth.now_iso())
    except Exception:                                       # noqa: BLE001
        pass
    row = db.q1("SELECT * FROM wild WHERE id=?", (wid,))
    return {"wild": _wild_public(row, True),
            "ballOptions": _ball_options(uid, ctx["user"], row)}


def _ball_options(uid, user_row, row, body=None):
    """지금 이 야생에게 던질 볼 목록.

    응답에 얹어 보낸다. 우클릭할 때마다 서버를 왕복하면 야생은 60초짜리라
    그 시간을 깎아먹고, 서버가 자다 깨는 중이면 메뉴가 아예 안 뜬다.
    배율이 바뀌는 순간(공개·던진 뒤)의 응답에만 실으면 늘 최신이다.
    """
    try:
        mon = json.loads(row["data"])
    except Exception:                                       # noqa: BLE001
        return []
    lead = db.q1("SELECT * FROM pokemon WHERE user_id=? AND on_desktop=1"
                 " ORDER BY slot, id LIMIT 1", (uid,))
    hour = getattr(body, "hour", None) if body else None
    return items.ball_options(uid, dex(), mon, user_row["balls"],
                              mine=db.row_to_mon(lead) if lead else None,
                              turn=row["throws"] or 0, hour=hour)


def _take_ball(uid, balls, want, mon, row, body):
    """던질 볼을 하나 뺀다. (도구 id, 포획 배율, 남은 몬스터볼) 을 준다.

    몬스터볼은 예전부터 users.balls 로 따로 세고 있어서 그 방식을 유지한다.
    그 밖의 볼은 가방에서 뺀다. 그래야 옛 저장 데이터가 그대로 굴러간다.
    """
    want = (want or "POKEBALL").upper()
    it = items.get(want)
    if it is None or it.get("effect", {}).get("kind") != "ball":
        # 예전에는 조용히 몬스터볼로 바꿨다. 이제 메뉴에서 고르는 만큼
        # '고른 것과 다른 볼이 나갔다' 가 되므로 거절한다. 옛 클라이언트는
        # 늘 POKEBALL 을 보내므로 호환이 깨지지 않는다.
        raise HTTPException(400, "그런 볼이 없습니다.")

    if not items.bag_take(uid, want, 1):
        raise HTTPException(409, "%s 이(가) 없습니다." % it["kr"])
    if want == "POKEBALL":
        balls -= 1

    lead = db.q1("SELECT * FROM pokemon WHERE user_id=? AND on_desktop=1"
                 " ORDER BY slot, id LIMIT 1", (uid,))
    mine = db.row_to_mon(lead) if lead else None
    h = getattr(body, "hour", -1)
    hour = h if isinstance(h, int) and 0 <= h <= 23 else None
    bonus = items.ball_bonus(want, dex(), mon, mine=mine,
                             turn=row["throws"], uid=uid, hour=hour)
    return want, bonus, balls


def _drop(uid, mon, chance):
    """야생 하나를 처리했을 때 도구가 떨어지는지."""
    if chance <= 0 or RNG.random() > chance:
        return None
    item_id = items.roll_drop(RNG, bool(mon.get("shiny")))
    items.bag_add(uid, item_id, 1)
    return items.drop_public(item_id)


def _drop_tm(uid, mon, rng):
    """기술머신이 떨어지는지. **도구 드랍과 따로 굴린다.**

    같은 표에 섞으면 358개가 한꺼번에 들어가서 도구 드랍이 기술머신
    잔치가 된다. 여기서 안 나오면 평소처럼 도구만 나온다.

    이미 가진 것은 안 준다 - 팔 수도 없는 물건이라 중복은 아무 일도
    안 일어난 것과 같다.
    """
    sp = dex().get(mon.get("species"))
    num = (sp or {}).get("num")
    no = tms.roll_drop(rng, species_num=num,
                       shiny=bool(mon.get("shiny")), uid=uid)
    if no is None:
        return None
    if not tms.give(uid, no):
        return None
    return tms.public(no)


@app.post("/api/wild/{wid}/catch")
def wild_catch(wid: int, body: CatchIn, ctx=Depends(current)):
    """몬스터볼을 던진다. 판정은 본가 5세대 이후 공식 그대로."""
    uid = ctx["user"]["id"]
    _sweep(uid)
    row = db.q1("SELECT * FROM wild WHERE id=? AND user_id=?", (wid, uid))
    if not row:
        raise HTTPException(404, "야생 포켓몬이 이미 사라졌습니다.")
    if row["state"] != "revealed":
        raise HTTPException(409, "아직 모습을 드러내지 않았습니다.")

    mon = json.loads(row["data"])
    sp = dex().get(mon["species"])

    # 어떤 볼을 던질지. 기본 몬스터볼은 users.balls 에서, 그 밖의 볼은
    # 가방에서 뺀다. (몬스터볼은 예전부터 따로 세고 있어서 그대로 둔다)
    ball_id, bonus, balls = _take_ball(uid, ctx["user"]["balls"], body.ball,
                                       mon, row, body)
    db.run("UPDATE wild SET throws=throws+1 WHERE id=?", (wid,))

    caught, shakes = P.catch_attempt(achievements.catch_species(sp), mon, RNG, bonus)

    if not caught:
        left = db.q1("SELECT * FROM wild WHERE id=?", (wid,))
        user = db.q1("SELECT * FROM users WHERE id=?", (uid,))
        return {"caught": False, "shakes": shakes, "balls": balls,
                "ball": ball_id,
                "throws": left["throws"], "expiresAt": left["expires_at"],
                # 개수도 턴도 방금 바뀌었다. 갱신된 목록을 같이 준다.
                "ballOptions": _ball_options(uid, user, left, body),
                # 본가와 같은 순서: 적게 흔들릴수록 멀었다는 뜻
                "message": ["앗! 포켓몬이 튀어나와버렸다!",
                            "이런! 포켓몬이 볼에서 나와버렸다!",
                            "아앗! 조금만 더 하면 잡을 수 있었는데!",
                            "아깝다! 다 잡았다고 생각했는데!"][min(shakes, 3)]}

    extra = items.ball_extra(ball_id)
    if extra.get("happiness"):
        mon["happiness"] = extra["happiness"]
    # 럭셔리볼은 친밀도가 두 배로 오른다. 그동안 happinessRate 를
    # 돌려주기만 하고 읽는 쪽이 없어서 아무 일도 안 하고 있었다.
    if extra.get("happinessRate", 1) > 1:
        mon["luxury"] = True
    # 잡아도 경험치를 받는다 (쓰러뜨렸을 때의 절반, 1.8.1). 싸우지 않고 볼만 던진
    # 것이라 파티 맨 앞의 포켓몬이 받는다. 잡은 포켓몬을 넣기 **전에** 준다.
    exp = []
    if body.exp:
        hour = body.hour if 0 <= body.hour <= 23 else None
        exp = battle_routes.catch_exp(dex(), uid, mon, None, hour)
    got, where = battle_routes.store_caught(uid, mon, ball_id)
    # 이 야생에 배틀이 걸려 있었으면 같이 닫는다 (1.10.4). 안 닫으면 야생은 볼에 들어갔는데
    # 배틀 줄만 남아, 내 포켓몬이 계속 '배틀 중' 이라 도구를 못 쓴다 (게시판 #174). 잡기 +1 · 다음 풀숲도 거기서.
    deps.end_wild(uid, row, "field_catch")
    items.mark_seen(uid, mon["species"], True, auth.now_iso())
    achievements.on_obtain(uid, mon, "catch", ball=ball_id)
    mega.on_catch(uid)                                   # 유대 미션 ③ (시즌 3)
    # 낚은 포켓몬은 도구 · 기술머신을 떨구지 않는다 (시즌 7) - 조우가 늘어난 만큼 돈 · 도구 수입이 두 배가 되지 않게
    drop = tm_drop = None
    if deps.wild_src(row) != "fish":
        drop = _drop(uid, mon, config.DROP_ON_CATCH)
        tm_drop = _drop_tm(uid, mon, RNG)
    msg = "신난다! %s 을(를) 잡았다!" % dex().name(mon["species"])
    if where == "box":
        msg += " 자리가 없어서 PC 박스로 보냈다."
    if drop:
        msg += "  %s 을(를) 주웠다!" % drop["kr"]
    if tm_drop:
        msg += "  %s 을(를) 주웠다!" % tm_drop["label"]
    return {"caught": True, "shakes": 4, "balls": balls, "where": where,
            "ball": ball_id, "exp": exp,
            "pokemon": got, "drop": drop, "tmDrop": tm_drop,
            "money": items.money(uid),
            "bag": items.bag_get(uid), "message": korean.natural(msg)}


@app.post("/api/wild/{wid}/flee")
def wild_flee(wid: int, ctx=Depends(current)):
    """시간이 다 됐거나 그냥 보내줄 때."""
    uid = ctx["user"]["id"]
    row = db.q1("SELECT * FROM wild WHERE id=? AND user_id=?", (wid, uid))
    b = row and db.q1("SELECT id FROM battle WHERE user_id=? AND wild_id=? AND state='active'"
                      " ORDER BY id DESC LIMIT 1", (uid, wid))
    if b and battle_routes.driven_by_other(b["id"], battle_routes.who(ctx)):
        # **다른 로그인이 지금 몰고 있는 판의 야생은 놓아주지 않는다** (2.0.2 추가, 게시판 #401). 이 판을 모르는 다른 앱
        # (같은 계정으로 켜 둔 다른 PC)의 만료 타이머가 부른 것이다 (battle_routes.DRIVE_SEC 의 설명). 그 앱은 답을 받고
        # 야생을 다시 물으면(check) 배틀이 늘려 둔 시각을 받아 간다.
        troubles.record(uid, "server", "flee_kept", b["id"], "싸우는 중인 판이라 다른 앱의 놓아주기를 받지 않음")
        st = db.q1("SELECT * FROM wild_state WHERE user_id=?", (uid,))
        return {"ok": True, "kept": True, "nextAt": st["next_at"] if st else None}
    if row:
        # 걸린 배틀도 닫는다. 다음 풀숲은 드러낸 뒤면 보통 간격, 풀숲 · 숨은 것인 채면 **진짜 만료 때만** 짧게
        # (MISS_COOLDOWN · HIDE_MISS_NEXT - 이르게 놓아주면 보통 간격, deps.end_wild). 낚은 것이면 그대로
        deps.end_wild(uid, row, "wild_flee")
    st = db.q1("SELECT * FROM wild_state WHERE user_id=?", (uid,))
    return {"ok": True, "nextAt": st["next_at"] if st else None}


@app.exception_handler(Exception)
def any_error(request: Request, exc: Exception):
    """예상 못 한 오류.

    그냥 두면 본문 없는 500 이 나가서 사용자는 "가끔 오류가 뜬다" 로만
    겪고, 서버 로그에도 무슨 요청이었는지 안 남는다. 어디서 났는지
    남기고, 사람이 읽을 수 있는 말로 돌려준다.
    """
    import traceback
    # **잡힌 예외에서 바로 뽑는다.** format_exc() 는 except 블록 밖(여기)에서는 'NoneType: None' 만 돌려줘서,
    # 지금까지 남은 오류는 전부 내용 없이 종류만 있었다 (10/18 OperationalError 38건이 잠김인지 디스크인지 몰랐다).
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    print("[500] %s %s" % (request.method, request.url.path), flush=True)
    print(tb, flush=True)
    # 표에도 남긴다. 그래야 대시보드를 열지 않아도 알 수 있다.
    errors.record(request.method, request.url.path, exc, tb)
    return JSONResponse(
        {"error": "서버에서 문제가 생겼습니다. 잠시 후 다시 시도해 주세요."},
        status_code=500)


@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
