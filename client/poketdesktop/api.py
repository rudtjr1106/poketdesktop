# -*- coding: utf-8 -*-
"""서버와 주고받는 부분. 실패하면 ApiError 로 통일해서 던진다."""
import json
import os
import re

import requests

from . import config

TIMEOUT = 15
# 무료 호스팅(Render 등)은 한동안 요청이 없으면 서버를 재운다.
# 다시 깨어나는 데 1분쯤 걸려서, 15초로는 로그인이 무조건 실패한다.
# 처음 붙는 요청만 넉넉히 기다린다.
WAKE_TIMEOUT = 90
# 기술을 배우는 요청(기술머신·기다리던 기술·떠올리기). 기본 15초로는 느린 인터넷에서
# 끊기는데, 그 사이 서버는 이미 배웠을 수 있다. 화면이 기다림 표시를 띄우고 기다린다.
LEARN_TIMEOUT = 60
# 레이드는 **여럿이 같은 방을 동시에 두드린다.** 라운드를 넘기는 요청은
# 남들 몫까지 계산하느라 조금 오래 걸릴 수 있고, 여기서 끊기면 그 라운드를
# 통째로 놓친다. 대신 폴링 간격보다는 짧아야 요청이 쌓이지 않는다.
RAID_TIMEOUT = 20
# 2:2 랭크가 닫혀 있을 때 (시즌 7 전 · 그 길을 모르는 옛 서버). 서버가 같은 말을 준다 - Api._pvp2
PVP2_CLOSED = "2:2 랭크는 시즌 7 부터 열립니다."
# ★ 즐겨찾기 (게시판 #1147)를 모르는 옛 서버 - 앱을 먼저 내고 서버를 나중에 올리는 사이 (Api.favorite)
FAV_OLD_SERVER = "★ 즐겨찾기는 서버 업데이트 뒤에 쓸 수 있습니다."
# 시간의 균열 (시즌 8)이 닫혀 있을 때 (시즌 8 전 · 그 길을 모르는 옛 서버) - Api._rift
RIFT_CLOSED = "시간의 균열은 시즌 8 부터 열립니다."
# 시간의 균열 판 창은 소켓이 없으면 1초마다 방을 묻는다. 답이 늦으면 끊고 다음 물음으로 넘어간다 (요청이 쌓이지 않게)
RIFT_TIMEOUT = 8


class ApiError(Exception):
    def __init__(self, message, status=0):
        Exception.__init__(self, message)
        self.message = message
        self.status = status


def _hour():
    """지금 몇 시인지. 낮/밤을 봐야 하는 것들(다크볼, 이브이 진화)에 쓴다."""
    import datetime
    return datetime.datetime.now().hour


def _tera(body, tera):
    """배틀 한 수의 요청에 테라스탈(2.5.0)을 얹는다. **켰을 때만 싣는다** - 안 켠 요청은 예전과 같다."""
    if tera:
        body["tera"] = True
    return body


class Api(object):
    def __init__(self, base, token=None):
        self.base = (base or "").rstrip("/")
        self.token = token
        self.session = requests.Session()

    # ---------------- 내부 ----------------
    def _call(self, method, path, body=None, auth=True, timeout=TIMEOUT):
        url = self.base + path
        headers = {"Accept": "application/json"}
        if auth and self.token:
            headers["Authorization"] = "Bearer " + self.token
        try:
            r = self.session.request(method, url, json=body, headers=headers,
                                     timeout=timeout)
        except requests.exceptions.ConnectionError:
            raise ApiError("서버에 연결할 수 없습니다.\n%s" % self.base)
        except requests.exceptions.Timeout:
            raise ApiError("서버 응답이 없습니다. 잠시 후 다시 시도해 주세요.")
        except requests.RequestException as e:
            raise ApiError("통신 오류: %s" % e)

        if r.status_code == 204 or not r.content:
            return {}
        try:
            data = r.json()
        except ValueError:
            raise ApiError("서버 응답을 이해할 수 없습니다. (%d)" % r.status_code)
        if r.status_code >= 400:
            raise ApiError(data.get("error") or "요청이 거부되었습니다. (%d)"
                           % r.status_code, r.status_code)
        return data

    # ---------------- 공개 ----------------
    def health(self, wake=False):
        """서버가 살아 있는지. wake=True 면 자고 있는 서버를 깨울 때까지 기다린다."""
        return self._call("GET", "/api/health", auth=False,
                          timeout=WAKE_TIMEOUT if wake else TIMEOUT)

    def wake(self, on_progress=None):
        """자고 있을지 모르는 서버를 깨운다.

        무료 호스팅은 15분쯤 놀면 서버를 재우고, 다시 깨는 데 1분쯤 걸린다.
        그동안 오는 요청은 그냥 실패하므로, 로그인 전에 한 번 두드려 둔다.
        """
        import time
        deadline = time.time() + WAKE_TIMEOUT
        last = None
        tries = 0
        while time.time() < deadline:
            tries += 1
            try:
                return self._call("GET", "/api/health", auth=False, timeout=20)
            except ApiError as e:
                last = e
                if on_progress:
                    on_progress(tries)
                time.sleep(2)
        raise last or ApiError("서버가 응답하지 않습니다.")

    def pokedex_meta(self):
        # 앱이 켜지고 가장 먼저 부르는 것 중 하나다. 서버가 자고 있으면
        # 여기서 깨어난다.
        return self._call("GET", "/api/pokedex/meta", auth=False,
                          timeout=WAKE_TIMEOUT)

    def pokedex(self):
        """1MB 가 넘어서 requests 가 알아서 gzip 을 풀어준다."""
        return self._call("GET", "/api/pokedex", auth=False, timeout=60)

    def check_name(self, name):
        """닉네임을 쓸 수 있는지 물어본다 (회원가입 화면에서 타이핑 중)."""
        import urllib.parse
        return self._call("GET", "/api/auth/check?name=" +
                          urllib.parse.quote(name), auth=False, timeout=8)

    def starters(self):
        return self._call("GET", "/api/starters", auth=False,
                          timeout=WAKE_TIMEOUT)

    def sprite(self, num, shiny=False, back=False):
        """정식 도트 원본 바이트. (내용, 확장자) 를 돌려준다. back 이면 뒷모습 (2.5.8) - 없으면 (None, None).

        **뒷모습은 서버가 X-Sprite-Back 을 붙였을 때만 받아들인다.** back 을 모르는 옛 서버는 그 말을 흘려듣고
        앞모습을 그대로 주는데, 그것을 뒷모습으로 보관하면 그 PC 에는 틀린 그림이 영영 남는다."""
        q = [k for k, on in (("shiny=true", shiny), ("back=true", back)) if on]
        url = "%s/api/sprite/%d%s" % (self.base, int(num), ("?" + "&".join(q)) if q else "")
        try:
            r = self.session.get(url, timeout=40)
        except requests.RequestException as e:
            raise ApiError("도트를 받지 못했습니다: %s" % e)
        if r.status_code != 200:
            return None, None
        if back and not r.headers.get("X-Sprite-Back"):
            return None, None
        ext = r.headers.get("X-Sprite-Ext")
        if not ext:
            ext = ".png" if "png" in (r.headers.get("Content-Type") or "") else ".gif"
        return r.content, ext

    # ---------------- 계정 ----------------
    def register(self, username, password, starter=""):
        d = self._call("POST", "/api/auth/register", auth=False,
                       timeout=WAKE_TIMEOUT, body={
            "username": username, "password": password,
            "device": config.device_id(), "starter": starter})
        self.token = d["token"]
        return d

    def login(self, username, password):
        d = self._call("POST", "/api/auth/login", auth=False,
                       timeout=WAKE_TIMEOUT, body={
            "username": username, "password": password,
            "device": config.device_id()})
        self.token = d["token"]
        return d

    def auto_login(self, token):
        d = self._call("POST", "/api/auth/auto", auth=False,
                       timeout=WAKE_TIMEOUT, body={
            "token": token, "device": config.device_id()})
        self.token = d["token"]
        return d

    def logout(self):
        try:
            return self._call("POST", "/api/auth/logout")
        finally:
            self.token = None

    def delete_account(self, password):
        d = self._call("DELETE", "/api/auth/account", body={"password": password})
        self.token = None
        return d

    def me(self):
        return self._call("GET", "/api/me")

    def sync_bundle(self):
        """동기화 한 번에 (2.5.4): {"pokemon": 바탕화면, "me": /api/me 또는 None, "friends": 친구 목록 또는 None}.
        옛 서버는 404 - 부르는 쪽(App.sync)이 셋을 따로 부르는 길로 돌아간다."""
        return self._call("GET", "/api/sync")

    def set_email(self, email):
        """마이페이지 이메일 (2.1.1). 빈 글자면 지운다."""
        return self._call("POST", "/api/mypage/email", body={"email": email})

    # ---------------- 포켓몬 ----------------
    def pokemon(self):
        return self._call("GET", "/api/pokemon")["pokemon"]

    def pokemon_and_eggs(self):
        """(포켓몬, 안 깬 알). 관리 창이 둘을 한 목록에 섞어 보여준다."""
        r = self._call("GET", "/api/pokemon")
        return r.get("pokemon") or [], r.get("eggs") or []

    def pokemon_boxes(self):
        """(포켓몬, 알, 박스 정보). 박스 정보는 옛 서버면 빈 dict 다."""
        r = self._call("GET", "/api/pokemon")
        return (r.get("pokemon") or [], r.get("eggs") or [],
                r.get("boxes") or {})

    def pokemon_pick(self, ids):
        """바뀐 것만 (2.5.0): 물은 번호들 + 지금 파티 전부 · 알 전부 · 박스 정보. 관리 창이 동작 하나 뒤에 쓴다."""
        return self._call("POST", "/api/pokemon/pick", body={"ids": [int(i) for i in ids if int(i) > 0]})

    def set_box(self, pid, no):
        """포켓몬을 다른 PC 박스로 옮긴다."""
        return self._call("POST", "/api/pokemon/%d/box" % int(pid),
                          {"box": int(no)})

    def move_boxes(self, ids, no):
        """박스의 포켓몬 여러 마리를 한 박스로 옮긴다 (1.10.6). 옮긴 수를 돌려준다.

        **옛 서버에는 이 길이 없다** (404·405). 그때는 한 마리씩 옮긴다 - 클라이언트가 먼저 나가고
        서버가 뒤따라 올라오는 사이에도 되게.
        """
        ids = [int(i) for i in ids]
        try:
            r = self._call("POST", "/api/pokemon/boxes/move", {"ids": ids, "box": int(no)})
            return int(r.get("moved", len(ids)))
        except ApiError as e:
            # (새 서버의 404 는 "그런 포켓몬이 없습니다" 다 - 그건 그대로 올린다)
            if e.status != 405 and not (e.status == 404 and "없습니다" not in (e.message or "")):
                raise
        for i in ids:
            self.set_box(i, no)
        return len(ids)

    def set_box_name(self, no, name):
        """박스 이름을 바꾼다. 빈 이름이면 기본 이름으로 돌아간다."""
        return self._call("POST", "/api/pokemon/boxes/name",
                          {"no": int(no), "name": name or ""})

    def desktop(self):
        return self._call("GET", "/api/pokemon/desktop")["pokemon"]

    def set_desktop(self, pid, on):
        # **음수 id 는 알이다.** 관리 창은 알을 -알id 로 들고 있다
        # (box_filter.egg_row). 순서 목록(set_order)도 같은 약속을 쓴다.
        if int(pid) < 0:
            return self._call("POST", "/api/eggs/%d/desktop" % -int(pid),
                              {"on": bool(on)})
        return self._call("POST", "/api/pokemon/%d/desktop" % pid, {"on": bool(on)})

    # ---------------- 파티 프리셋 (1.10.3) ----------------
    def party(self):
        """파티 프리셋 다섯 벌과 지금 쓰는 번호."""
        return self._call("GET", "/api/party")

    def party_use(self, no):
        """그 번호의 파티로 갈아탄다. 지금 파티는 지금 번호에 적혀 남는다."""
        return self._call("POST", "/api/party/%d/use" % int(no), {})

    def party_rename(self, no, name):
        return self._call("POST", "/api/party/%d/name" % int(no), {"name": name})

    # 탐험 파견 (1.10.4). 박스의 포켓몬을 몇 시간 보내 두면 도구를 가져온다.
    # ---- 포켓몬과 집중하기 (집중 타이머, server/app/focus.py) ----
    def focus_state(self):
        """진행 중인 집중 · 오늘 받은 노력치 · 규칙 숫자."""
        return self._call("GET", "/api/focus")

    def focus_start(self, pid, stat):
        return self._call("POST", "/api/focus/start", {"pokemon": int(pid), "stat": stat})

    def focus_beat(self):
        """맥박 (1분마다). 지난 세트를 인정받고, 끊겼으면 끝났다는 답이 온다."""
        return self._call("POST", "/api/focus/beat", {})

    def focus_stop(self):
        return self._call("POST", "/api/focus/stop", {})

    def focus_month(self, ym):
        return self._call("GET", "/api/focus/month?ym=%s" % ym)

    def focus_day(self, d):
        return self._call("GET", "/api/focus/day?d=%s" % d)

    # ---- 포스크탑 올림픽 (server/app/olympics.py, 규칙은 common/olympics.py) ----
    def olympics(self):
        """일정 · 응원 타입 · 지친 포켓몬 · 내 신청 · 내 기록 · (끝났으면) 메달."""
        return self._call("GET", "/api/olympics")

    def olympics_candidates(self, event):
        return self._call("GET", "/api/olympics/candidates?event=%s" % event)

    def olympics_enter(self, event, pid, tactic):
        return self._call("POST", "/api/olympics/enter", {"event": event, "pokemon": int(pid), "tactic": tactic})

    def olympics_cancel(self, event):
        return self._call("POST", "/api/olympics/cancel", {"event": event})

    def olympics_live(self):
        """그날 종목의 시각표와 첫 라운드 내 조 각본 (앱이 바탕화면에서 중계한다)."""
        return self._call("GET", "/api/olympics/live")

    def olympics_show(self, rnd):
        """그 라운드에 내가 볼 조 각본 {script} (내 조 · 아니면 결승, 없으면 None) - 그 라운드 중계 직전부터 준다."""
        return self._call("GET", "/api/olympics/show?round=%d" % int(rnd))

    def olympics_heat(self, event, rnd, heat):
        """다시 보기: 그 종목 · 라운드 · 조의 각본."""
        return self._call("GET", "/api/olympics/heat?event=%s&round=%d&heat=%d" % (event, int(rnd), int(heat)))

    def olympics_board(self, event):
        """라운드별 결과(공개된 것) · 최종 순위(그날 중계가 끝난 뒤)."""
        return self._call("GET", "/api/olympics/board?event=%s" % event)

    # ---- 공습 (2.3.0, server/app/airraid.py) ----
    def airraid_state(self):
        return self._call("GET", "/api/airraid")

    def airraid_start(self, hour=-1):
        """그날 공습을 시작한다 - 결과 · 보상은 서버가 정한다. {events, ids, result, reward, exp, already}."""
        return self._call("POST", "/api/airraid/start", {"hour": int(hour)})

    # ---- 아르케의 여섯 봉인 (2.4.0, server/app/arche.py) ----
    def arche_state(self):
        """장 · 일지 · 의식 · 전설 자리 · 지금 일어날 현상 (design-notes/2026-11-09-arche-plan.md 의 state)."""
        return self._call("GET", "/api/arche")

    def arche_key(self, chapter, text, via="type"):
        """떠오른 말 (via: type = 일지에 적음 / title = 브라우저 창 제목). {ok, key?, state}. 너무 많이 넣으면 429."""
        return self._call("POST", "/api/arche/key", {"chapter": int(chapter), "text": text, "via": via})

    def arche_check(self):
        """의식을 지금 다시 본다 (열쇠 아이템을 썼거나 집중 세트가 끝난 직후). state 를 돌려준다."""
        return self._call("POST", "/api/arche/check", {})

    def arche_battle(self, chapter, slot):
        """전설과의 판을 연다 (하던 판이면 이어서). 관장 판과 같은 꼴 + {place, legend}."""
        return self._call("POST", "/api/arche/battle", {"chapter": int(chapter), "slot": int(slot)})

    def arche_ball(self, bid, ball, hour=-1):
        """전설에게 볼을 던진다. {caught, shakes, message, events?, pokemon?, where?, battle}."""
        return self._call("POST", "/api/gym/battle/%d/act" % int(bid),
                          {"kind": "ball", "ball": ball or "POKEBALL", "hour": int(hour)})

    def expedition(self):
        """나가 있는 것들 (남은 초·돌아왔는지)과 칸 수."""
        return self._call("GET", "/api/expedition")

    def expedition_send(self, pid, place, hours):
        return self._call("POST", "/api/expedition/send",
                          {"pokemon": int(pid), "place": place, "hours": int(hours)})

    def expedition_claim(self, eid=None):
        """돌아온 보따리를 받는다. eid 가 없으면 돌아온 것 전부 (바탕화면의 보따리)."""
        if eid is None:
            return self._call("POST", "/api/expedition/claim", {})
        return self._call("POST", "/api/expedition/%d/claim" % int(eid), {})

    def expedition_recall(self, eid):
        """불러들인다. 빈손으로 돌아온다."""
        return self._call("POST", "/api/expedition/%d/recall" % int(eid), {})

    def expedition_grow(self, pid, add):
        """탐험 성장치를 찍는다 (1.10.5). add = {"speed": 1, "luck": 2, ...}"""
        return self._call("POST", "/api/expedition/grow",
                          {"pokemon": int(pid), "add": dict((k, int(v)) for k, v in add.items() if v)})

    def expedition_reset(self, pid):
        """찍은 성장치를 전부 되돌린다 (돈이 든다)."""
        return self._call("POST", "/api/expedition/reset", {"pokemon": int(pid)})

    # ---------------- 낚시 (시즌 7) ----------------
    # 모든 응답은 서버 시계로 센 남은 초만 싣는다. 입질 전에는 언제 입질이 오는지 알려 주지 않는다
    # (design-notes/2026-11-26-fishing.md). 낚시를 모르는 옛 서버는 404 를 준다.
    def fish(self):
        """낚시 카드 {open, state, ready, nibbleLeft, strikeLeft, bait, baitLeft, wild?, ballOptions?}."""
        return self._call("GET", "/api/fish")

    def fish_cast(self, bait=None):
        """찌를 던진다. bait 는 지닌 열매 id 또는 None. 카드를 준다."""
        return self._call("POST", "/api/fish/cast", {"bait": bait})

    def fish_bite(self):
        """앱이 지금 입질을 보여 줄 수 있다 - 입질을 연다. 카드를 준다 (아직이면 state 가 그대로)."""
        return self._call("POST", "/api/fish/bite", {})

    def fish_hook(self):
        """챔질. {result: early|spooked|hooked|missed, card, (hooked 면) perfect, wild, ballOptions, src}."""
        return self._call("POST", "/api/fish/hook", {"hour": _hour()})

    def fish_reel(self):
        """줄을 거둔다 (입질 전이면 미끼를 돌려받는다). 카드를 준다."""
        return self._call("POST", "/api/fish/reel", {})

    def fish_board(self, week="this"):
        """주간 대물 순위 {week, weekStart, endsIn, top, me, last, mine}. week = this | last."""
        return self._call("GET", "/api/fish/board?week=%s" % ("last" if week == "last" else "this"))

    # ---------------- 열매 텃밭 (시즌 7) ----------------
    # design-notes/2026-11-26-garden.md · -garden-plan.md. 단계 · 남은 초는 서버 시계로 센 값만 싣는다. 텃밭을 모르는 옛 서버는 404.
    def garden(self):
        """텃밭 카드 {open, pots[3], harvested, cap, nextIn, fedToday}."""
        return self._call("GET", "/api/garden")

    def garden_plant(self, slot, berry):
        """빈 화분(slot 0~2)에 지닌 열매 하나를 씨앗으로 심는다. 카드를 준다."""
        return self._call("POST", "/api/garden/plant", {"slot": int(slot), "berry": berry})

    def garden_water(self):
        """물이 필요한 화분 모두에 물을 준다 (그 순간의 단계). {watered, card}."""
        return self._call("POST", "/api/garden/water", {})

    def garden_harvest(self, replant=True):
        """익은 화분을 모두 거둔다 (하루 천장까지). replant 면 같은 열매로 다시 심는다. {got, replanted, capped, card}."""
        return self._call("POST", "/api/garden/harvest", {"replant": bool(replant)})

    def garden_pull(self, slot):
        """화분을 비운다 (새싹 단계면 씨앗을 돌려받는다). 카드를 준다."""
        return self._call("POST", "/api/garden/pull", {"slot": int(slot)})

    def visit_water(self):
        """놀러 간 쪽: 친구(주인)의 화분에 물을 준다 (받는 쪽 하루 한 번). {ok, bonus, garden}."""
        return self._call("POST", "/api/visit/water", {})

    def feed(self, pid, avoid=None):
        """바탕화면 포켓몬에게 열매를 먹인다 (하루 한 번). avoid = 지금 미끼(빼고 고른다).
        {berry, kr, gain, happiness, evolve}."""
        return self._call("POST", "/api/pokemon/%d/feed" % int(pid), {"avoid": avoid, "hour": _hour()})

    def set_order(self, ids):
        """데리고 다니는 순서. 화면에 보이는 차례대로 넘긴다 (음수는 알)."""
        return self._call("POST", "/api/pokemon/order",
                          {"ids": [int(i) for i in ids]})

    def set_nickname(self, pid, nickname):
        return self._call("PATCH", "/api/pokemon/%d" % pid, {"nickname": nickname})

    def set_tint(self, pid, tint):
        """이로치 포켓몬의 색을 고른다 (1.8.0). tint 는 common/tint 의 값, None 이면
        이로치 색 그대로. 모든 사람의 화면에 그 색으로 나온다."""
        return self._call("POST", "/api/pokemon/%d/tint" % pid, {"tint": tint})

    def release(self, pid):
        return self._call("DELETE", "/api/pokemon/%d" % pid)

    def favorite(self, pid, on):
        """★ 즐겨찾기를 붙이거나 뗀다 (게시판 #1147). {"ok", "favorite": 지금 값, "pokemon"}.
        ★ 가 붙은 포켓몬은 서버가 놓아주기를 막는다.

        **옛 서버에는 이 길이 없다** (앱을 먼저 내고 서버를 나중에 올린다 - 404·405). 그때는 FAV_OLD_SERVER 를
        말로 하는 ApiError 를 올린다. 새 서버의 404 는 "그런 포켓몬이 없습니다" 라 그건 그대로 올린다."""
        try:
            return self._call("POST", "/api/pokemon/%d/favorite" % int(pid), {"on": bool(on)})
        except ApiError as e:
            if e.status == 405 or (e.status == 404 and "없습니다" not in (e.message or "")):
                raise ApiError(FAV_OLD_SERVER, e.status)
            raise

    # 서버가 한 번에 받는 수 (ReleaseManyIn 의 max_length). 그 넘게 고르면 나눠 보낸다.
    RELEASE_CHUNK = 200

    def release_many(self, ids):
        """여러 마리를 한 번에 놓아준다. {"released": [{id, name}], "failed": [{id, name, reason}], ...}.

        서버는 한 마리씩 따로 판다 - 막힌 것만 failed 에 까닭과 함께 온다.
        서버는 한 번에 200마리까지라 **그 넘게는 200마리씩 나눠 보내고 결과를 하나로 합친다** (박스 화면의
        '이 화면 전부' 로 찾은 것을 다 고르면 넘을 수 있다).
        **옛 서버에는 이 길이 없다** (404·405). 그때는 한 마리씩 release 로 보내고 같은 모양으로 돌려준다
        (move_boxes 와 같다: 새 서버의 404 는 "그런 포켓몬이 없습니다" 라 그건 그대로 올린다).
        """
        ids = [int(i) for i in ids]
        step = self.RELEASE_CHUNK
        parts = []
        for k in range(0, max(len(ids), 1), step):
            chunk = ids[k:k + step]
            try:
                parts.append(self._call("POST", "/api/pokemon/release-many", {"ids": chunk}))
            except ApiError as e:
                if e.status != 405 and not (e.status == 404 and "없습니다" not in (e.message or "")):
                    raise
                # 옛 서버: 첫 덩어리에서 알게 된다. 남은 것 전부를 한 마리씩
                parts.append(self._release_one_by_one(ids[k:]))
                break
        if len(parts) == 1:
            return parts[0]
        done, failed, bag = [], [], []
        for r in parts:
            done += r.get("released") or []
            failed += r.get("failed") or []
            bag += r.get("heldToBag") or []
        # ★ 로 뺀 것 (게시판 #1147) - failed 에 같이 오지만 글에는 따로 적는다 (서버 main._release_msg 와 같게)
        fav = sum(1 for x in failed if x.get("favorite"))
        return {"ok": True, "released": done, "failed": failed, "heldToBag": bag, "skippedFavorite": fav,
                "message": self._release_msg(len(done), len(failed) - fav, len(bag), n_fav=fav)}

    @staticmethod
    def _release_msg(n_done, n_failed, n_bag, bag_note="", n_fav=0):
        """여러 마리 놓아주기 알림 글. 서버(main._release_msg)와 같은 말 - 나눠 보내거나 옛 서버여도 같게.
        n_fav = ★ 즐겨찾기라 뺀 수 (게시판 #1147). n_failed 에는 넣지 않는다 - 막힌 것이 아니라 일부러 뺀 것이다."""
        msg = "%d마리를 보내주었습니다." % n_done if n_done else "한 마리도 놓아주지 못했습니다."
        if bag_note:
            msg += " " + bag_note
        elif n_bag:
            msg += " 지니고 있던 도구 %d개는 가방에 넣었습니다." % n_bag
        if n_fav:
            msg += " ★ %d마리는 놓아주지 않았습니다." % n_fav
        if n_failed:
            # 다 막혔으면 '한 마리도 …' 뒤에 몇 마리가 막혔는지만 (못 보낸 수 = 고른 수)
            msg += (" %d마리는 못 보냈습니다." if (n_done or n_fav) else " (%d마리 모두 막혔습니다)") % n_failed
        return msg

    def _release_one_by_one(self, ids):
        """옛 서버용: 한 마리씩 release. 한 마리 길의 알림 글에서 '가방에 넣었습니다' 를 건져 도구 이야기도 살린다
        (옛 서버는 도구 이름을 따로 주지 않는다 - 글에서 이름을 뽑는다)."""
        done, failed, bag = [], [], []
        for i in ids:
            try:
                r = self.release(i) or {}
            except ApiError as e:
                if e.status in (0, 401):     # 연결이 끊기거나 로그인이 풀리면 더 보내 봐야 다 막힌다
                    raise
                failed.append({"id": i, "reason": e.message or "놓아주지 못했습니다."})
                continue
            done.append({"id": i})
            m = re.search(r"지니고 있던 (.+?)은\(는\) 가방에 넣었습니다", r.get("message") or "")
            if m:
                bag.append(m.group(1))
        note = ""
        if bag:
            note = "지니고 있던 %s은(는) 가방에 넣었습니다." % ", ".join(bag)
        return {"ok": True, "released": done, "failed": failed, "heldToBag": bag,
                "message": self._release_msg(len(done), len(failed), len(bag), note)}

    # 지닌 도구. 가방의 도구 하나를 이 포켓몬에게 들린다 / 벗겨 가방에 넣는다.
    def hold(self, pid, item):
        return self._call("POST", "/api/pokemon/%d/hold" % pid, {"item": item})

    def unhold(self, pid):
        return self._call("DELETE", "/api/pokemon/%d/hold" % pid)

    def held_pokemon(self):
        """도구를 지닌 포켓몬만 (게시판 #1147) - 가방의 [지닌 포켓몬] 칸. 줄에 쓸 것만 온다 (상자 전체보다 훨씬 가볍다).
        이 길을 모르는 옛 서버는 405 (또는 404) - 부르는 쪽(ui_bag_held)이 '서버 업데이트 뒤에' 를 적는다."""
        return self._call("GET", "/api/pokemon/held").get("pokemon") or []

    def set_evs(self, pid, evs, buy=False, dry=True, cost=None):
        """노력치 한 번에 맞추기 (2.1.3, 게시판 #450). evs = {능력: 맞출 값}. dry 면 계획만 (아무것도 안 바뀐다).
        buy = 모자란 도구를 상점 값에 사서 쓴다, cost = 물어보고 받은 값 (그사이 달라졌으면 서버가 안 쓴다)."""
        body = {"evs": dict((k, int(v)) for k, v in evs.items()), "buy": bool(buy), "dry": bool(dry)}
        if cost is not None:
            body["cost"] = int(cost)
        return self._call("POST", "/api/pokemon/%d/evs" % int(pid), body)

    def add_exp(self, pid, amount):
        return self._call("POST", "/api/pokemon/%d/exp" % pid, {"amount": int(amount)})

    # ---------------- 야생 조우 ----------------
    def wild(self, force=False, hide=False):
        # hide: 숨바꼭질(시즌 7) - 이 앱이 지금 숨은 포켓몬을 보여 줄 수 있다. 서버는 이것이 있을 때만 숨긴다
        # (옛 앱 · 끈 사람 · 집중/놀러 가기 중에는 안 보낸다). 모르는 서버는 이 값을 그냥 무시한다.
        q = [k for k, on in (("force=true", force), ("hide=1", hide)) if on]
        return self._call("GET", "/api/wild" + ("?" + "&".join(q) if q else ""))

    def wild_reveal(self, wid):
        return self._call("POST", "/api/wild/%d/reveal" % wid, {})

    def wild_catch(self, wid, ball="POKEBALL"):
        # 시각을 같이 보낸다. 다크볼처럼 밤인지 봐야 하는 볼이 있고,
        # 서버는 도커 안이라 UTC 라서 사용자의 밤을 알 수 없다.
        # exp: 잡았을 때의 경험치를 받겠다 (1.8.1). 서버는 이 값을 보낸 화면에게만
        # 준다 - 받으면 레벨업·진화가 따라오는데 옛 화면은 그것을 못 그린다.
        return self._call("POST", "/api/wild/%d/catch" % wid,
                          {"ball": ball, "hour": _hour(), "exp": True})

    def wild_flee(self, wid):
        return self._call("POST", "/api/wild/%d/flee" % wid, {})

    # ---------------- 배틀 ----------------
    def battle_start(self, wid):
        return self._call("POST", "/api/wild/%d/battle" % wid, {})

    def battle_current(self):
        return self._call("GET", "/api/battle")

    def battle_move(self, bid, move, catch="", finish=False):
        """catch: 잡기 모드 설정(new/always/off). finish: 멈췄다가 끝까지 싸우기로 했다."""
        return self._call("POST", "/api/battle/%d/move" % bid,
                          {"move": move, "hour": _hour(), "catch": catch or "",
                           "finish": bool(finish)})

    def battle_switch(self, bid, pid):
        return self._call("POST", "/api/battle/%d/switch" % bid, {"pokemon": pid})

    def battle_ball(self, bid, ball="POKEBALL"):
        return self._call("POST", "/api/battle/%d/ball" % bid,
                          {"ball": ball, "hour": _hour(), "exp": True})

    def battle_run(self, bid):
        return self._call("POST", "/api/battle/%d/run" % bid, {})

    def report_trouble(self, body):
        """앱이 배틀을 접은 까닭을 알린다 (1.13.3, trouble.py)."""
        return self._call("POST", "/api/client/trouble", body)

    def item_sprite(self, item_id):
        """도구 그림 원본 바이트. 없으면 None."""
        url = "%s/api/item-sprite/%s" % (self.base, item_id)
        try:
            r = self.session.get(url, timeout=20)
        except requests.RequestException:
            return None
        return r.content if r.status_code == 200 and r.content else None

    def anim_meta(self, num, name="Walk", shiny=False):
        """이 종에 이 동작이 있는지, 있으면 어떻게 잘라야 하는지."""
        return self._call("GET", "/api/anim/%d/%s.json%s"
                          % (int(num), name, "?shiny=true" if shiny else ""),
                          auth=False, timeout=30)

    def anim_sheet(self, num, name="Walk", shiny=False):
        """그 동작의 스프라이트시트 원본 바이트. 없으면 None."""
        url = "%s/api/anim/%d/%s.png%s" % (self.base, int(num), name,
                                           "?shiny=true" if shiny else "")
        try:
            r = self.session.get(url, timeout=40)
        except requests.RequestException:
            return None
        return r.content if r.status_code == 200 and r.content else None

    # 옛 이름. 부르는 곳이 아직 남아 있을 수 있어 남겨 둔다.
    def walk_meta(self, num):
        return self.anim_meta(num, "Walk")

    def walk_sheet(self, num):
        return self.anim_sheet(num, "Walk")

    # ---------------- 친구 ----------------
    # 전부 창을 열었을 때만 부른다. 폴링을 붙이지 않는다 - Turso 는
    # 왕복 하나가 곧 비용이라, 항상 도는 폴링은 하나로 몰기로 했다.
    def dexbook(self):
        """내 도감 현황. 창을 열 때만 부른다."""
        return self._call("GET", "/api/dexbook")

    def friends(self):
        return self._call("GET", "/api/friends")

    def friend_search(self, name):
        import urllib.parse
        return self._call("GET", "/api/friends/search?name="
                          + urllib.parse.quote(name or ""))

    def friend_request(self, username):
        return self._call("POST", "/api/friends/request",
                          {"username": username})

    def friend_accept(self, uid):
        return self._call("POST", "/api/friends/%d/accept" % uid, {})

    def friend_remove(self, uid):
        """거절 · 취소 · 삭제가 전부 이 하나다."""
        return self._call("DELETE", "/api/friends/%d" % uid)

    def friend_block(self, uid):
        return self._call("POST", "/api/friends/%d/block" % uid, {})

    def friend_unblock(self, uid):
        return self._call("DELETE", "/api/friends/%d/block" % uid)

    def profile(self, uid):
        return self._call("GET", "/api/users/%d/profile" % uid)

    # ---------------- 길드 (1.10.0) ----------------
    # 채팅(guild_chat)만 폴링이 붙는다 - 채팅 칸을 띄워 둔 동안 2초마다.
    # 나머지는 길드 탭을 열 때와 무언가를 한 뒤에만 부른다.
    def guild(self):
        return self._call("GET", "/api/guild")

    def guild_list(self, q="", page=1):
        import urllib.parse
        return self._call("GET", "/api/guild/list?q=%s&page=%d"
                          % (urllib.parse.quote(q or ""), int(page or 1)))

    def guild_create(self, name, intro="", mode="open"):
        return self._call("POST", "/api/guild", {"name": name, "intro": intro, "mode": mode})

    def guild_disband(self):
        return self._call("DELETE", "/api/guild")

    def guild_settings(self, intro=None, mode=None):
        body = {}
        if intro is not None:
            body["intro"] = intro
        if mode is not None:
            body["mode"] = mode
        return self._call("POST", "/api/guild/settings", body)

    def guild_rename(self, name):
        """길드 이름을 바꾼다 (마스터만, 돈이 든다 - 길드 화면의 renameCost)."""
        return self._call("POST", "/api/guild/name", {"name": name})

    def guild_notice(self, text):
        """길드 공지를 올린다 (마스터 · 부마스터). 빈 글이면 내린다."""
        return self._call("POST", "/api/guild/notice", {"text": text})

    def guild_profile(self, uid):
        """길드원 프로필: 마이페이지에 보이는 것 (같은 길드원만 볼 수 있다)."""
        return self._call("GET", "/api/guild/members/%d/profile" % uid)

    def guild_leave(self):
        return self._call("POST", "/api/guild/leave", {})

    def guild_join(self, gid, message=""):
        return self._call("POST", "/api/guild/%d/join" % gid, {"message": message})

    def guild_cancel(self, gid):
        return self._call("DELETE", "/api/guild/%d/join" % gid)

    def guild_accept(self, uid):
        return self._call("POST", "/api/guild/requests/%d/accept" % uid, {})

    def guild_reject(self, uid):
        return self._call("DELETE", "/api/guild/requests/%d" % uid)

    def guild_kick(self, uid):
        return self._call("POST", "/api/guild/members/%d/kick" % uid, {})

    def guild_role(self, uid, role):
        return self._call("POST", "/api/guild/members/%d/role" % uid, {"role": role})

    def guild_master(self, uid):
        return self._call("POST", "/api/guild/members/%d/master" % uid, {})

    def guild_chat(self, after=0, before=0):
        """채팅 줄. after = 그 번호 뒤의 새 줄, before = 그 번호 앞의 옛 줄 (거슬러 올라가기, 1.10.3)."""
        if before:
            return self._call("GET", "/api/guild/chat?before=%d" % int(before))
        return self._call("GET", "/api/guild/chat?after=%d" % int(after or 0))

    def guild_say(self, body):
        return self._call("POST", "/api/guild/chat", {"body": body})

    # 길드 친선전 (1.10.3): 길드원끼리의 실시간 배틀을 쉽게 열고 구경한다
    def guild_friendly(self):
        """상대를 구하는 길드원들과 진행 중인 판들."""
        return self._call("GET", "/api/guild/friendly")

    def guild_friendly_seek(self, on=True):
        return self._call("POST", "/api/guild/friendly/seek", {"on": bool(on)})

    def guild_friendly_watch(self, fid, on=True):
        """그 판을 구경한다 / 아직 본다 / 그만 본다 (싸우는 사람에게 '관전 N명' 이 간다). {id, n}"""
        return self._call("POST", "/api/guild/friendly/watch", {"id": str(fid), "on": bool(on)})

    def guild_friendly_accept(self, uid):
        """상대를 구하는 길드원의 것을 받는다 - 바로 시작한다."""
        return self._call("POST", "/api/guild/friendly/accept/%d" % int(uid), {})

    def guild_friendly_ask(self, uid):
        """접속 중인 길드원에게 직접 신청한다 (상대가 받아야 시작한다)."""
        return self._call("POST", "/api/guild/friendly/ask/%d" % int(uid), {})

    def guild_claim(self, tier):
        return self._call("POST", "/api/guild/mission/%d/claim" % int(tier), {})

    def guild_shop(self):
        return self._call("GET", "/api/guild/shop")

    def guild_buy(self, item, count=1):
        return self._call("POST", "/api/guild/shop/buy", {"item": item, "count": int(count)})

    def guild_flag(self, pixels):
        """길드 깃발을 그려 저장한다 (2.5.0, 시즌 6). pixels = common/flag.py 꼴의 576자 (다 '.' 이면 깃발을 내린다).
        답은 /api/guild 와 같은 꼴 (길드 정보)."""
        return self._call("POST", "/api/guild/flag", {"pixels": pixels})

    def guild_slot(self, count=1):
        """랜덤 캡슐 (2.1.0, 서버 이름은 slot). 결과는 서버가 정한다 - 화면(ui_gacha)은 그 등급의
        캡슐을 배출하고 열어 보일 뿐이다. count=10 이면 열 번 (2.1.1, 답에 results)."""
        return self._call("POST", "/api/guild/shop/slot", {"count": count} if count != 1 else {})

    def capsule_history(self):
        """내가 최근 뽑은 랜덤 캡슐 10번 (2.1.2 - 뽑기 기계 오른쪽 위). {"history": [...]}"""
        return self._call("GET", "/api/capsule/history")

    def shop_capsule(self, count=1):
        """상점의 랜덤 캡슐 - 돈으로 (2.1.2). count 는 1 또는 10. 답은 guild_slot 과 같은 꼴 + money · bag."""
        return self._call("POST", "/api/shop/capsule", {"count": count})

    # 도감 업적 (시즌 3)
    def achievements(self):
        return self._call("GET", "/api/achievements")

    def achievements_seen(self):
        return self._call("POST", "/api/achievements/seen", {})

    def titles(self):
        """칭호 전부와 얻는 조건·가졌는지 (1.8.1)."""
        return self._call("GET", "/api/titles")

    # ---------------- 유저 배틀 ----------------
    def pvp_records(self, limit=30):
        return self._call("GET", "/api/pvp/records?limit=%d" % limit)

    def pvp_ranking(self, limit=50):
        return self._call("GET", "/api/pvp/ranking?limit=%d" % limit)

    def pvp_clear_records(self):
        """전적을 통째로 지운다. 점수와 승패는 서버에 그대로 남는다."""
        return self._call("DELETE", "/api/pvp/records")

    def pvp_match(self, mid):
        return self._call("GET", "/api/pvp/match/%d" % mid)

    def pvp_seen(self, mid):
        return self._call("POST", "/api/pvp/match/%d/seen" % mid, {})

    def pvp_random(self):
        """아무나 골라 붙는다. 상대는 접속해 있지 않아도 된다.

        practice=1 = 이 앱은 연습판(하루 20판 뒤, 점수 없음)을 안다. 서버는 이 표시가 있을 때만 20판 뒤에도
        받는다 - 없는 옛 앱은 예전처럼 막힌다. 랭킹 단추·트레이 모두 여기 하나로 건다 (app.pvp_random)."""
        return self._call("POST", "/api/pvp/random", {"practice": 1})

    def pvp_challenge(self, uid):
        """친구를 지목해서 붙는다. 수락을 기다리지 않는다."""
        return self._call("POST", "/api/pvp/challenge/%d" % uid, {})

    # ---------------- 2:2 랭크 (시즌 7, design-notes/2026-11-30-rank-double.md) ----------------
    # 1:1 과 따로 세는 두 번째 랭크. 응답 꼴은 1:1 길(/api/pvp/...)과 같다 - 랭크 창이 같은 그리기로 그린다.
    # 다시 보기 · 봤다는 1:1 길 그대로 (pvp_match · pvp_seen, 대전의 kind 가 'double').
    # 시즌 7 전에는 서버가 404 "2:2 랭크는 시즌 7 부터 열립니다." 를 준다. 이 길을 모르는 옛 서버도 404 인데 본문에
    # error 가 없어 '요청이 거부되었습니다. (404)' 가 된다 - 그것도 같은 말로 바꿔 올린다 (화면은 404 하나만 본다).
    def _pvp2(self, method, path, body=None):
        try:
            return self._call(method, path, body)
        except ApiError as e:
            if e.status == 404 and (not e.message or e.message == "요청이 거부되었습니다. (404)"):
                raise ApiError(PVP2_CLOSED, 404)
            raise

    def pvp2_team(self):
        """2:2 팀 - /api/pvp/team 꼴 + size (시즌 7 서버 4 · 시즌 8 서버 6 - 앱은 이 값을 쓴다). 정하지 않았으면 서버가 랭크 팀
        앞 size 마리를 골라 둔 채로 준다. 시즌 8 서버는 solo · lead(먼저 나가는 마릿수 2) · staleTeam(못 쓰는 시즌 7 의
        네 마리 팀) 도 싣는다."""
        return self._pvp2("GET", "/api/pvp2/team")

    def pvp2_set_team(self, ids):
        """2:2 팀을 등록한다. 꼭 size 마리 (아니거나 규칙을 넘으면 서버가 400 과 까닭을 준다)."""
        return self._pvp2("PUT", "/api/pvp2/team", {"ids": [int(i) for i in ids]})

    def pvp2_random(self, practice=True):
        """2:2 랜덤 배틀 - 결과 꼴은 pvp_random 과 같다 (matchId · a/b · rp · rpDelta …).

        practice = 이 앱은 연습판(하루 판수를 다 쓴 뒤, 점수 없음)을 안다. 1:1 (pvp_random 의 practice=1)과 같은
        표시라 늘 싣는다 - 없으면 서버는 옛 앱으로 보고 판수를 다 쓴 뒤에 막는다."""
        return self._pvp2("POST", "/api/pvp2/random", {"practice": 1 if practice else 0})

    def pvp2_ranking(self, limit=50):
        return self._pvp2("GET", "/api/pvp2/ranking?limit=%d" % limit)

    def pvp2_records(self, limit=30):
        return self._pvp2("GET", "/api/pvp2/records?limit=%d" % limit)

    # 랭크 팀 (시즌 2). 등록하지 않았으면 바탕화면 파티로 싸운다.
    # ---------------- 길드전 (시즌 4) ----------------
    def guild_war(self):
        return self._call("GET", "/api/guild/war")

    def guild_war_apply(self, on=True):
        return self._call("POST" if on else "DELETE", "/api/guild/war/apply", {} if on else None)

    def guild_war_team(self, kind, ids):
        return self._call("POST", "/api/guild/war/team", {"kind": kind, "ids": [int(i) for i in ids]})

    def guild_war_map(self, have=None):
        """지도에 칠할 것 (칸마다 주인, 길드마다 색·칸 수). 원형 지도 그림(geo)은 have(가진 그림의 요약값)가
        다를 때만 실려 온다."""
        if have:
            import urllib.parse
            return self._call("GET", "/api/guild/war/map?have=%s" % urllib.parse.quote(str(have)))
        return self._call("GET", "/api/guild/war/map")

    def guild_war_tile(self, region):
        """칸 하나: 지키는 쪽과 방어팀 미리보기(남의 칸은 앞 몇 마리만), 우리 승수, 칠 수 있는지."""
        return self._call("GET", "/api/guild/war/tile/%s" % region)

    def guild_war_match(self):
        """1:1 맞대결 (시즌 6~): 우리 판의 별 · 상대 출전 명단(앞 3마리 · 받은 최고 별 · 칠 수 있는지) · 우리 명단.
        조커로 가려진 상대는 이름이 '???' 이고 userId 가 음수(명단 안의 자리 표시)다 - 그대로 열쇠로 쓴다."""
        return self._call("GET", "/api/guild/war/match")

    def guild_war_attack(self, region=None, target=None):
        """승부를 건다. 관장 배틀 판이 열린다 (gym_start 와 같은 꼴 - 관장 배틀 창이 그대로 한다).
        지도전은 칸(region), 1:1 맞대결은 상대 길드원(target = match 의 userId, 가려진 조커면 음수 그대로)."""
        body = {"target": int(target)} if target is not None else {"region": str(region)}
        return self._call("POST", "/api/guild/war/attack", body, timeout=RAID_TIMEOUT)

    def guild_war_roster(self, out):
        """길드장 (1:1 · 전략 기간 · 인원 상한에 걸린 판): 이번 판에 빠질 길드원. 길드전 모습(state)을 돌려준다."""
        return self._call("POST", "/api/guild/war/roster", {"out": [int(u) for u in out or ()]})

    def guild_war_attacks(self, plan):
        """길드장: 공격 횟수 나누기 {사람: 횟수}."""
        return self._call("POST", "/api/guild/war/attacks",
                          {"plan": dict((str(k), int(v)) for k, v in (plan or {}).items())})

    def guild_war_guard(self, region, uid):
        """길드장: 길드원을 우리 칸에 배치한다."""
        return self._call("POST", "/api/guild/war/guard", {"region": str(region), "userId": int(uid)})

    def guild_war_joker(self, region=None, on=True, user_id=None):
        """길드장: 길드원을 조커로 숨기거나 푼다.
        지도전(시즌 5~6)은 그 칸(region)을 지키는 사람 - 그 칸의 모습(tile)을 돌려준다.
        1:1 맞대결(시즌 6~)은 그 사람(user_id) - 길드전 모습(state)을 돌려준다."""
        if user_id is not None:
            return self._call("POST", "/api/guild/war/joker", {"userId": int(user_id), "on": bool(on)})
        return self._call("POST", "/api/guild/war/joker", {"region": str(region), "on": bool(on)})

    def guild_war_log(self):
        return self._call("GET", "/api/guild/war/log")["log"]

    def pvp_team(self):
        return self._call("GET", "/api/pvp/team")

    def pvp_set_team(self, ids):
        """빈 목록이면 등록을 푼다."""
        return self._call("PUT", "/api/pvp/team",
                          {"ids": [int(i) for i in ids]})

    def champion_team(self):
        """독도 팀 (2.5.8, 랭크 팀과 같은 꼴). 정하지 않았으면 랭크 팀(없으면 바탕화면 파티)이 온다."""
        return self._call("GET", "/api/champion/team")

    def champion_set_team(self, ids):
        """독도 팀을 등록한다. 빈 목록이면 등록을 풀고 랭크 팀으로 싸운다."""
        return self._call("PUT", "/api/champion/team", {"ids": [int(i) for i in ids]})

    # 포켓몬 알. 목록은 /api/me 에 실려 온다.
    def egg_seen(self, egg_id):
        """부화를 화면에 알렸다."""
        return self._call("POST", "/api/eggs/%d/seen" % int(egg_id), {})

    # 칭호 · 명패
    def rewards(self):
        return self._call("GET", "/api/rewards")

    def equip_reward(self, title=None, frame=None):
        """None 은 그대로, "" 은 뗀다."""
        body = {}
        if title is not None:
            body["title"] = title
        if frame is not None:
            body["frame"] = frame
        return self._call("POST", "/api/rewards/equip", body)

    # ---------------- 가방 · 상점 ----------------
    def bag(self):
        return self._call("GET", "/api/bag")

    def shop(self):
        return self._call("GET", "/api/shop")

    def buy(self, item, count=1):
        return self._call("POST", "/api/shop/buy", {"item": item, "count": count})

    def sell(self, item, count=1):
        return self._call("POST", "/api/shop/sell", {"item": item, "count": count})

    def sell_many(self, lines):
        """여러 도구를 한 번에. lines 는 [{"item": id, "count": n}].

        서버가 다 되거나 아무것도 안 되게 처리한다 (/api/shop/sell-many).
        """
        return self._call("POST", "/api/shop/sell-many", {"lines": list(lines)})

    # ---------------- 관장 도전 ----------------
    # 판정은 전부 서버가 한다. 여기서 보내는 것은 '무엇을 할지' 뿐이다.
    def gym(self):
        """256곳 요약과 내가 이긴 곳, 진행 중인 판."""
        return self._call("GET", "/api/gym")

    def gym_map(self):
        """시·도/시·군·구 경계. 700KB 라 부르는 쪽이 요약값으로 캐시한다."""
        return self._call("GET", "/api/gym/map", timeout=WAKE_TIMEOUT)

    def gym_trainer(self, region):
        return self._call("GET", "/api/gym/trainer/%s" % region)

    def gym_sprite(self, key):
        """트레이너 도트 원본 바이트. 없으면 None."""
        url = "%s/api/gym/sprite/%s" % (self.base, key)
        try:
            r = self.session.get(url, timeout=20)
        except requests.RequestException:
            return None
        return r.content if r.status_code == 200 and r.content else None

    def gym_start(self, region):
        return self._call("POST", "/api/gym/%s/start" % region)

    def gym_battle(self):
        return self._call("GET", "/api/gym/battle")

    # ---------------- 악당 출현 (시즌 4) ----------------
    # 판 자체는 관장 배틀이다 - 열기만 여기서 하고, 진행은 gym_act 로 한다.
    def boss(self):
        return self._call("GET", "/api/boss")

    def boss_start(self):
        return self._call("POST", "/api/boss/start", {})

    def gym_act(self, bid, kind, move="", slot=-1, mega=False, z=False, tera=False):
        # mega: 이 기술과 함께 메가진화 (시즌 3). 되는지는 서버가 다시 본다.
        # z: 이 기술을 Z기술로 (시즌 4). tera: 이 턴에 테라스탈 (2.5.0, 켰을 때만 싣는다). 같은 약속이다.
        return self._call("POST", "/api/gym/battle/%d/act" % int(bid),
                          _tera({"kind": kind, "move": move, "slot": int(slot), "hour": _hour(),
                                 "mega": bool(mega), "z": bool(z)}, tera))

    # ---------------- 레이드 ----------------
    # 판정은 전부 서버가 한다. 라운드를 넘기는 것도 서버다 - 여기서는
    # '무엇을 할지' 를 보내고, 창이 열려 있는 동안 방을 자주 물어본다.
    def raid(self):
        """일정 · 다음 회차 보스 · 내가 들어가 있는 방."""
        return self._call("GET", "/api/raid")

    def raid_room(self):
        """지금 방 상태. 레이드 창이 이걸로 폴링한다."""
        return self._call("GET", "/api/raid/room", timeout=RAID_TIMEOUT)

    def raid_join(self, code=""):
        return self._call("POST", "/api/raid/join", {"code": code or ""})

    def raid_create(self):
        """친구끼리 할 방을 만든다. 코드가 나온다."""
        return self._call("POST", "/api/raid/create", {})

    def raid_start(self):
        """방장이 정각을 안 기다리고 시작한다."""
        return self._call("POST", "/api/raid/start", {})

    def raid_act(self, kind, move="", slot=-1, mega=False, z=False, tera=False):
        return self._call("POST", "/api/raid/act",
                          _tera({"kind": kind, "move": move, "slot": int(slot), "mega": bool(mega),
                                 "z": bool(z)}, tera),
                          timeout=RAID_TIMEOUT)

    def raid_leave(self, lobby=False):
        """lobby: 대기실에서 누른 나가기 (그 사이에 판이 열렸으면 서버가 409 로 막는다)."""
        return self._call("POST", "/api/raid/leave", {"lobby": bool(lobby)})

    def raid_seen(self):
        return self._call("POST", "/api/raid/seen", {})

    def raid_history(self, limit=10):
        return self._call("GET", "/api/raid/history?limit=%d" % int(limit))

    def raid_past(self, limit=10):
        """지난 회차 — 내가 안 간 판도 본다."""
        return self._call("GET", "/api/raid/past?limit=%d" % int(limit))

    # ---------------- 시간의 균열 (시즌 8, 실시간 게이지 레이드) ----------------
    # 판정 · 게이지 · 보스의 박자는 전부 서버(server/app/rift.py)가 한다. 판이 도는 동안 서버가 놀러 가기 소켓으로
    # {"t": "rift", ...} 를 밀고, 소켓이 없으면 판 창이 rift_room 을 1초마다 묻는다 (ui_rift_battle).
    # 시즌 8 전 · 이 길을 모르는 옛 서버는 404 - 본문에 말이 없으면 RIFT_CLOSED 로 바꿔 올린다 (_pvp2 와 같다).
    def _rift(self, method, path, body=None, timeout=TIMEOUT):
        try:
            return self._call(method, path, body, timeout=timeout)
        except ApiError as e:
            if e.status == 404 and (not e.message or e.message == "요청이 거부되었습니다. (404)"):
                raise ApiError(RIFT_CLOSED, 404)
            raise

    # ---------------- 랜덤 배틀컵 (시즌 9) ----------------
    # 어느 것이든 답은 cup() 과 같은 꼴이다 (server/app/cup_routes.py)
    def cup(self):
        """탭이 그릴 것 전부: 도전 · 보상 · 확률 · 대기 · 찾은 상대."""
        return self._call("GET", "/api/cup")

    def cup_draw(self):
        return self._call("POST", "/api/cup/draw", {})

    def cup_open(self, n):
        """n 장까지 열어 봤다. 답의 run.next 가 다음에 열 카드다."""
        return self._call("POST", "/api/cup/open", {"n": int(n)})

    def cup_order(self, order):
        return self._call("POST", "/api/cup/order", {"order": [int(i) for i in order]})

    def cup_choices(self, idx):
        """뽑은 포켓몬 하나가 고를 수 있는 기술 · 도구와 추천 세팅 (이것만 꼴이 다르다)."""
        return self._call("GET", "/api/cup/choices?idx=%d" % int(idx))

    def cup_build(self, idx, moves, held):
        """기술 넷과 도구를 정한다. held 가 None 이면 빈손."""
        return self._call("POST", "/api/cup/build", {"idx": int(idx), "moves": list(moves), "held": held})

    def cup_seek(self, on):
        return self._call("POST", "/api/cup/seek", {"on": bool(on)})

    def cup_answer(self, ok):
        return self._call("POST", "/api/cup/answer", {"accept": bool(ok)})

    def cup_giveup(self):
        return self._call("POST", "/api/cup/giveup", {})

    def cup_claim(self, idx):
        """완주 보상으로 뽑은 여섯 마리 중 하나를 데려온다. 답에 mon 이 더 붙는다."""
        return self._call("POST", "/api/cup/claim", {"idx": int(idx)})

    def rift(self):
        """이벤트 탭 한 장: 켜짐 · 준비 · 전설 6 · 오늘의 기운 · 집결 창 · 내 팀 · 내 대기/방 · 첫 클리어 표."""
        return self._rift("GET", "/api/rift")

    def rift_set_team(self, ids):
        """레이드 팀 (1~3마리). 규칙을 넘으면 서버가 400 과 까닭을 준다."""
        return self._rift("PUT", "/api/rift/team", {"ids": [int(i) for i in ids]})

    def rift_queue(self, legend, star):
        """(전설, ★) 대기열에 선다."""
        return self._rift("POST", "/api/rift/queue", {"legend": legend, "star": int(star)})

    def rift_queue_leave(self):
        return self._rift("POST", "/api/rift/queue/leave", {})

    def rift_code(self, legend, star):
        """(전설, ★) 코드 방을 만든다. 코드가 나온다."""
        return self._rift("POST", "/api/rift/code", {"legend": legend, "star": int(star)})

    def rift_code_join(self, code):
        return self._rift("POST", "/api/rift/code/join", {"code": (code or "").strip().upper()})

    def rift_code_start(self):
        """방장이 코드 방을 시작한다."""
        return self._rift("POST", "/api/rift/code/start", {})

    def rift_room(self, since=None):
        """지금 방 {room, queue, seq, events?} - 소켓이 없을 때 판 창이 1초마다 묻는다 (짧게 끊는다, 쌓이지 않게).
        since 를 주면 그 묶음 번호 뒤의 일(events)도 싣는다. 방 · 대기열 · 못 본 결과가 없으면 404."""
        path = "/api/rift/room" + ("?since=%d" % int(since) if since is not None else "")
        return self._rift("GET", path, timeout=RIFT_TIMEOUT)

    def rift_act(self, kind, move="", slot=-1, mega=False, z=False, tera=False):
        """기술 / 교체. 준비가 안 됐으면 409."""
        return self._rift("POST", "/api/rift/act",
                          _tera({"kind": kind, "move": move, "slot": int(slot), "mega": bool(mega),
                                 "z": bool(z)}, tera),
                          timeout=RIFT_TIMEOUT)

    def rift_leave(self):
        """판 · 코드 방 대기실 · 대기열에서 나간다 {ok, left: queue|lobby|battle}."""
        return self._rift("POST", "/api/rift/leave", {})

    def rift_seen(self):
        """끝난 판의 결과를 봤다 (그 뒤로 /api/rift/room 이 그 판을 다시 내밀지 않는다)."""
        return self._rift("POST", "/api/rift/seen", {})

    def rift_claim(self, legend, star):
        """클리어한 ★ 로 잡기 권리. 그 전설을 이미 잡았거나 권리가 있으면 409."""
        return self._rift("POST", "/api/rift/claim", {"legend": legend, "star": int(star)})

    def rift_throw(self, legend, ball):
        """잡기 권리가 있는 전설에게 볼을 던진다 -> {caught, mon?, shakes}. 낮/밤을 보는 볼을 위해 시각도 싣는다."""
        return self._rift("POST", "/api/rift/throw", {"legend": legend, "ball": ball or "POKEBALL",
                                                       "hour": _hour()})

    def rift_hall(self):
        """첫 클리어 기록 (전설 · ★ 마다 서버 첫 클리어 방의 사람 · 포켓몬 · 기술 · 걸린 시간)."""
        return self._rift("GET", "/api/rift/hall")

    # ---------------- 실시간 배틀 ----------------
    # 친구끼리 둘 다 켜 있을 때만. 판정은 전부 서버가 하고, 여기서는
    # '무엇을 할지' 를 보내고 창이 열려 있는 동안 자주 물어본다.
    def live(self):
        """지금 내 판 (초대 · 진행 중 · 아직 안 본 결과).

        double=1: 이 앱은 더블배틀 판을 그릴 줄 안다 (2026-11-25). 안 붙이면 서버가 더블 판을 안 준다 (옛 앱 지키기) -
        옛 서버는 모르는 물음표 인자를 그냥 넘긴다.
        """
        return self._call("GET", "/api/live?double=1", timeout=RAID_TIMEOUT)

    def live_can(self, uid):
        """저 친구에게 지금 걸 수 있나. 단추를 흐리게 하는 데 쓴다."""
        return self._call("GET", "/api/live/can/%d" % int(uid))

    def live_invite(self, uid):
        return self._call("POST", "/api/live/invite/%d" % int(uid), {})

    def live_answer(self, mid, accept=True):
        return self._call("POST", "/api/live/%d/answer" % int(mid),
                          {"accept": bool(accept)})

    def live_act(self, kind, move="", slot=-1, mega=False, z=False, tera=False):
        return self._call("POST", "/api/live/act",
                          _tera({"kind": kind, "move": move, "slot": int(slot), "mega": bool(mega),
                                 "z": bool(z)}, tera),
                          timeout=RAID_TIMEOUT)

    def live_act2(self, picks, step=None):
        """더블배틀: 두 마리 몫을 한 번에 보낸다. picks = [{pos, kind: move|switch, move, target, slot, mega, z, tera}]
        step = 보고 고른 걸음 (그사이 턴이 넘어갔으면 서버가 안 받는다)."""
        body = {"kind": "picks", "picks": list(picks or [])}
        if step is not None:
            body["step"] = int(step)
        return self._call("POST", "/api/live/act", body, timeout=RAID_TIMEOUT)

    def live_seen(self):
        return self._call("POST", "/api/live/seen", {})

    # ---------------- 챔피언리그 - 독도 (관장 256곳을 다 이긴 사람끼리 실시간 배틀) ----------------
    def champion(self):
        """지금 모습: 자격 · 여는 때 · 내 전적 · 기다리는 사람 · 접속 중인 참가자 · 진행 중인 판 · 순위 · 최근 판.

        double=1 로 물어 더블배틀 칸("double": 대기 · 순위 · 전적 · 최근 판)도 받는다 (11/25). 옛 서버는 그 칸을 안 준다.
        """
        return self._call("GET", "/api/champion?double=1")

    def champion_seek(self, on=True, fmt="single"):
        """[상대 찾기] 켜기 / 끄기 (fmt = single / double). 짝이 나면 응답의 match 에 판이 실린다."""
        return self._call("POST", "/api/champion/seek", {"on": bool(on), "fmt": fmt, "double": True})

    def champion_challenge(self, uid, fmt="single"):
        """접속 중인 참가자에게 도전한다 (fmt = single / double). {match} - 그 형식을 기다리던 사람이면 바로 fighting."""
        q = "?fmt=double" if fmt == "double" else ""
        return self._call("POST", "/api/champion/challenge/%d%s" % (int(uid), q), {})

    def champion_ask(self, on):
        """직접 도전을 받을지 (설정 '독도 도전 받기', 12/13). 옛 서버는 모른다 (404) - 부르는 쪽이 오류를 버린다."""
        return self._call("PUT", "/api/champion/ask", {"on": bool(on)})

    def champion_fight(self, mid):
        """구경용 판 모습 (참가자만)."""
        return self._call("GET", "/api/champion/fight/%d" % int(mid))

    def champion_watch(self, mid, on=True):
        """그 판을 관전한다 / 아직 본다 / 그만 본다 (싸우는 사람에게 '관전 N명' 이 간다). {id, n}"""
        return self._call("POST", "/api/champion/watch", {"id": int(mid), "on": bool(on)})

    # ---------------- 게시판 (1.8.0) ----------------
    # 창을 열었을 때만 부른다. 새 공지가 있는지는 /api/me 에 실려 온다.
    def board(self, kind="all", page=1, q=""):
        """목록 한 쪽. q 가 있으면 찾기 (1.9.0 - 제목·내용·쓴 사람)."""
        path = "/api/board?kind=%s&page=%d" % (kind, int(page))
        if q:
            from urllib.parse import quote
            path += "&q=" + quote(q, safe="")
        return self._call("GET", path)

    def board_post(self, pid):
        """글 하나와 댓글."""
        return self._call("GET", "/api/board/%d" % int(pid))

    def board_write(self, kind, title, body, images=None):
        """images = 붙일 이미지 번호들 (버전 2 - board_image_upload 로 먼저 올린 것)."""
        d = {"kind": kind, "title": title, "body": body}
        if images is not None:
            d["images"] = [int(i) for i in images]
        return self._call("POST", "/api/board", d)

    def board_edit(self, pid, title, body, images=None):
        """images 를 주면 그 목록대로 바뀐다 (빠진 것은 서버가 지운다). None 이면 그림은 그대로."""
        d = {"title": title, "body": body}
        if images is not None:
            d["images"] = [int(i) for i in images]
        return self._call("PUT", "/api/board/%d" % int(pid), d)

    def board_image_upload(self, raw):
        """이미지 하나를 올린다 (버전 2). {id, w, h, fmt, frames} - 서버가 다시 저장해 위치 정보를 지운다."""
        import base64
        return self._call("POST", "/api/board/images",
                          {"data": base64.b64encode(raw).decode("ascii")}, timeout=90)

    def board_image(self, iid):
        """이미지 바이트 (버전 2). 번호마다 그림이 안 바뀌어서 이 PC 에 담아 두고 다시 묻지 않는다."""
        import hashlib
        import os
        import threading
        # 서버마다 따로 담는다 - 로그인 화면에서 서버 주소를 바꾸면 번호가 겹친다
        d = os.path.join(config.data_dir(), "board_img", hashlib.sha1(self.base.encode("utf-8")).hexdigest()[:10])
        path = os.path.join(d, "%d.img" % int(iid))
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            pass
        headers = {"Authorization": "Bearer " + self.token} if self.token else {}
        try:
            r = self.session.get("%s/api/board/images/%d" % (self.base, int(iid)), headers=headers, timeout=40)
        except requests.RequestException as e:
            raise ApiError("이미지를 받지 못했습니다: %s" % e)
        if r.status_code != 200 or not r.content:
            raise ApiError("이미지를 볼 수 없습니다. (%d)" % r.status_code, r.status_code)
        try:
            os.makedirs(d, exist_ok=True)
            part = "%s.%d.part" % (path, threading.get_ident())       # 같은 그림을 둘이 받아도 안 섞인다
            with open(part, "wb") as f:
                f.write(r.content)
            os.replace(part, path)
        except OSError:
            pass                    # 못 담아 두면 다음에 또 받으면 된다
        return r.content

    def board_delete(self, pid):
        return self._call("DELETE", "/api/board/%d" % int(pid))

    def board_comment(self, pid, body, parent=0):
        """댓글을 단다. parent 가 있으면 그 댓글에 다는 답글."""
        return self._call("POST", "/api/board/%d/comments" % int(pid),
                          {"body": body, "parent": int(parent or 0)})

    def board_comment_delete(self, cid):
        return self._call("DELETE", "/api/board/comments/%d" % int(cid))

    def board_like(self, pid):
        """좋아요를 누르거나 취소한다 (1.9.0). 글 전체를 돌려준다."""
        return self._call("POST", "/api/board/%d/like" % int(pid), {})

    def board_save(self, pid):
        """글을 저장하거나 저장을 푼다 (게시판 #1099). 글 전체를 돌려준다 (saved). 저장한 글은 board('saved')."""
        return self._call("POST", "/api/board/%d/save" % int(pid), {})

    def board_notify(self):
        """내 알림 목록 - 내 글의 댓글, 내 댓글의 답글 (1.9.0)."""
        return self._call("GET", "/api/board/notify")

    def board_notify_seen(self):
        return self._call("POST", "/api/board/notify/seen", {})

    def board_mine(self, what="posts", page=1):
        """내 활동 한 쪽 - notify / posts / comments (마이페이지가 탭·쪽을 넘길 때)."""
        return self._call("GET", "/api/board/mine?what=%s&page=%d" % (what, int(page)))

    # ---------------- 마이페이지 (1.9.0) ----------------
    def mypage(self):
        """내 정보와 기록을 한 번에 (칭호·관장·시즌·게시판 활동)."""
        return self._call("GET", "/api/mypage")

    # ---------------- 캐릭터 (1.10.3) ----------------
    def avatar(self):
        """내 캐릭터. 안 만들었으면 avatar 가 None."""
        return self._call("GET", "/api/avatar")

    def avatar_image(self, on):
        """넣어 둔 '직접 그린 도트' 를 쓸지 말지 (운영자가 넣어 준 사람만)."""
        return self._call("POST", "/api/avatar/image", {"on": bool(on)})

    def avatar_save(self, spec):
        """고른 것(머리·옷·색 ...)을 저장한다. 그림은 보내지 않는다 - 서버도 같은 코드로 그린다."""
        return self._call("PUT", "/api/avatar", {"spec": spec})

    # ---------------- 메가진화 (시즌 3) ----------------
    def bond(self, pid):
        """한 개체의 유대 미션 카드 (키스톤·스톤·미션 진행)."""
        return self._call("GET", "/api/bond/%d" % int(pid))

    def bond_start(self, pid):
        """빛나는 돌을 눌렀다 - 유대 미션을 연다."""
        return self._call("POST", "/api/bond/%d/start" % int(pid), {})

    def bond_seen(self, pid):
        """저절로 받은 메가스톤을 알렸다."""
        return self._call("POST", "/api/bond/%d/seen" % int(pid), {})

    def bond_claim(self, pid, stone):
        """미션을 다 채웠다 - 메가스톤을 받는다 (X/Y 는 여기서 고른다)."""
        return self._call("POST", "/api/bond/%d/claim" % int(pid), {"stone": stone})

    # ---------------- 꾸미기 (버전 2) ----------------
    def deco_state(self):
        """꾸미기 목록 · 가진 것 · 누가 무엇을 쓰고 있나 · 참가 묶음 선택권."""
        return self._call("GET", "/api/deco")

    def deco_equip(self, pid, deco, on=True):
        """그 포켓몬에 장식 · 효과를 끼우거나(on) 뺀다. 장식 하나는 한 마리만 - 다른 포켓몬이 쓰던 것은 빠진다."""
        return self._call("POST", "/api/deco/equip",
                          {"pokemonId": int(pid), "deco": str(deco), "on": bool(on)})

    def deco_pick_one(self, key):
        """꾸미기 선택권 한 장으로 꾸미기 하나 (2.5.0). 답은 deco_state 꼴 + got."""
        return self._call("POST", "/api/deco/pick", {"deco": str(key)})

    def deco_pick(self, bundle):
        """참가 묶음 선택권 한 장으로 묶음 하나를 고른다."""
        return self._call("POST", "/api/deco/pick", {"bundle": str(bundle)})

    # ---------------- 기술머신 ----------------
    # 사고팔 수 없고 쓴다고 없어지지도 않는다. 그래서 개수를 주고받는
    # 자리가 없다 - 가졌는지 아닌지만 있다.
    def tms(self):
        """가진 것과 못 가진 것 전부. 358개라 한 번에 받아도 된다."""
        return self._call("GET", "/api/tms")

    def tms_for(self, pokemon):
        """이 포켓몬에게 지금 쓸 수 있는 기술머신."""
        return self._call("GET", "/api/tms/%d" % int(pokemon))

    # ---------------- 친구 집에 놀러 가기 · 친구 채팅 (1.11.0) ----------------
    def visit_state(self):
        return self._call("GET", "/api/visit")

    def visit_start(self, friend, items=None, look=0):
        """items = [{"id", "count"}] - 들고 가는 것 (보여 주기만 한다). look = 보낸 포켓몬이 메가진화한 모습이면 그 번호."""
        return self._call("POST", "/api/visit/start",
                          {"friend": int(friend), "items": list(items or []), "look": int(look or 0)})

    def visit_drop(self, items):
        """놀러 간 쪽: 들고 온 것 중 items = [{"id", "count"}] 를 보따리로 싸서 친구 바탕화면에 둔다."""
        return self._call("POST", "/api/visit/drop", {"items": list(items or [])})

    def visit_claim(self, bundle):
        """집주인: 보따리를 받는다 (내 가방으로)."""
        return self._call("POST", "/api/visit/claim", {"bundle": int(bundle)})

    def visit_end(self):
        return self._call("POST", "/api/visit/end", {})

    def tms_seen(self, nos=None):
        """새 기술머신을 봤다 (1.11.0). nos 가 None 이면 전부. 남은 수를 돌려준다."""
        body = {"nos": [int(n) for n in nos]} if nos is not None else {}
        return self._call("POST", "/api/tms/seen", body=body)

    def tm_learners(self, no):
        """이 기술머신을 배울 수 있는 내 포켓몬. **한 번에 받는다** -
        마리마다 물어보면 예순 마리면 예순 번이 된다."""
        return self._call("GET", "/api/tms/%d/learners" % int(no))

    def tm_use(self, no, pokemon, forget=""):
        """가르친다. 기술이 네 개면 forget 없이 부르면 무엇을 잊을지 묻는
        답(needForget)이 온다."""
        return self._call("POST", "/api/tms/use",
                          body={"no": int(no), "pokemon": int(pokemon),
                                "forget": forget}, timeout=LEARN_TIMEOUT)

    def learn_pending(self, pokemon, move, forget="", skip=False):
        """레벨업으로 배우려던 기술을 배우거나 버린다."""
        return self._call("POST", "/api/pokemon/learn",
                          body={"pokemon": int(pokemon), "move": move,
                                "forget": forget, "skip": bool(skip)},
                          timeout=LEARN_TIMEOUT)

    # ---------------- 기술 떠올리기 ----------------
    def remember_list(self, pokemon):
        """떠올릴 수 있는 기술, 한 번 값, 가진 돈."""
        return self._call("GET", "/api/pokemon/%d/remember" % int(pokemon))

    def remember(self, pokemon, move, forget=""):
        """떠올린다. 기술이 네 개면 forget 없이 부르면 needForget 이 온다."""
        return self._call("POST", "/api/pokemon/remember",
                          body={"pokemon": int(pokemon), "move": move,
                                "forget": forget}, timeout=LEARN_TIMEOUT)

    def move_order(self, pokemon, moves):
        """기술 순서를 바꾼다 (게시판 #1132). moves 는 지금 아는 기술을 새 순서로."""
        return self._call("POST", "/api/pokemon/moves/order",
                          body={"pokemon": int(pokemon), "moves": list(moves)}, timeout=LEARN_TIMEOUT)

    def use_item(self, item, pokemon=0, stat="", hour=None, form="", tm_type="", name=""):
        """form = 폼 도구로 고른 모습 (1.13), tm_type = 타입 확정 기술머신 뽑기권 · 타입 스프레이로 고른 타입
        (1.13.1 · 2.1.1), name = 닉네임 변경권으로 바꿀 닉네임 (2.1.1). 옛 서버는 모르는 칸을 무시한다."""
        body = {"item": item, "pokemon": pokemon, "stat": stat,
                "hour": _hour() if hour is None else hour}
        if form:
            body["form"] = form
        if tm_type:
            body["type"] = tm_type
        if name:
            body["name"] = name
        return self._call("POST", "/api/bag/use", body)


# ---------------------------------------------------------------- 도감 캐시
def load_pokedex(api):
    """서버 도감을 받아 캐시한다. 이미 같은 버전이면 캐시를 쓴다."""
    cached = None
    if os.path.exists(config.POKEDEX_CACHE):
        try:
            with open(config.POKEDEX_CACHE, encoding="utf-8") as f:
                cached = json.load(f)
        except (OSError, ValueError):
            cached = None
    try:
        meta = api.pokedex_meta()
    except ApiError:
        if cached:
            return cached, "캐시"
        raise
    if cached and cached.get("_digest") == meta.get("digest"):
        return cached, "캐시"
    data = api.pokedex()
    data["_digest"] = meta.get("digest")
    tmp = config.POKEDEX_CACHE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, config.POKEDEX_CACHE)
    return data, "내려받음"
