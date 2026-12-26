# -*- coding: utf-8 -*-
"""도구 — 목록, 드랍, 가방, 돈, 사용 효과.

가격과 이름은 items.json 이 들고 있고, 그건 PokeAPI CSV 에서 만든다
(tools/build_items.py). 여기서는 그걸 읽어 쓰기만 한다.

드랍은 **등급 안에서 균등 추첨** 이 아니라 도구마다 가중치를 준다.
진화의 돌만 41종이라, 등급 균등으로 뽑으면 특정 돌 하나가 병뚜껑보다
귀해지는 이상한 일이 생기기 때문이다.

돈과 가방을 깎는 쿼리는 전부 `AND ... >= ?` 를 붙인다. 그래야 두 요청이
동시에 들어와도 잔고가 음수로 내려가지 않는다.
"""
import io
import json
import os
import threading

from common import pokelogic as P

from . import config, db

_lock = threading.Lock()
_data = None

STATS = ("hp", "atk", "def", "spa", "spd", "spe")


# ---------------------------------------------------------------- 목록
def data():
    global _data
    if _data is None:
        with _lock:
            if _data is None:
                path = config.ITEMS_PATH
                if not os.path.exists(path):
                    raise RuntimeError("도구 목록이 없습니다: %s" % path)
                with io.open(path, encoding="utf-8") as f:
                    _data = json.load(f)
    return _data


def catalog():
    return data()["items"]


def get(item_id):
    return catalog().get((item_id or "").upper())


def name_of(item_id):
    it = get(item_id)
    return it["kr"] if it else item_id


def sell_price(item_id):
    it = get(item_id)
    return int(it.get("sell", 0)) if it else 0


def buy_price(item_id):
    it = get(item_id)
    if not it or it.get("buyable") is False:
        return 0
    return int(it.get("cost", 0))


def public_list():
    """상점/가방 화면에 뿌릴 목록."""
    out = []
    for it in catalog().values():
        out.append({
            "id": it["id"], "kr": it["kr"], "en": it["en"],
            "cat": it["cat"], "cost": it["cost"], "sell": it["sell"],
            "buyable": it.get("buyable", True) and it["cost"] > 0,
            "rarity": it.get("rarity"),
            # 운영자가 만든 도구(본가에 없음). 가방·박스는 이 목록에서 도구 정보를
            # 얻으니 서버에서 빼지 못한다 - 앱 상점이 이 표시로 거른다.
            "custom": bool(it.get("custom")),
            "effect": it["effect"],
            "evolves": it.get("evolves", []),
            # 볼은 종류마다 쓸모가 다른데 설명이 전부 같았다.
            # 조건을 아는 쪽(서버)이 말까지 만들어 보낸다.
            "note": ball_note(it["id"]),
            # 본가 설명 (지닌 도구는 effect 가 {"kind": "held"} 뿐이라 이게 전부다)
            "desc": it.get("desc", ""),
            # 지닐 수 있는가. 분류가 아니라 common/held.py 의 목록으로 본다 -
            # 금속코트처럼 돌이면서 지닐 수 있는 것이 있다.
            "holdable": is_holdable(it["id"]),
            # 지녔을 때 실제 배율 ("불꽃 타입 기술의 위력이 20% 올라간다 (1.2배)"). 설명과 같으면 안 싣는다 -
            # 9세대 도구 14종(클리어참 · 화덕의가면 …)은 설명을 이 덧말로 써 두어서 상점 · 가방에 같은 글이
            # 두 번 나왔다 (11/03 제보)
            "heldNote": _held_note_unless_desc(it["id"], it.get("desc", "")),
        })
        if (it.get("effect") or {}).get("kind") == "form":
            out[-1]["forms"] = form_targets(it)
        elif (it.get("effect") or {}).get("kind") == "arche":
            out[-1]["desc"] = _arche_desc(it["id"]) or out[-1]["desc"]
    out.sort(key=lambda x: (x["cat"], x["cost"], x["kr"]))
    return out


def _arche_desc(item_id):
    """아르케 열쇠 아이템 (2.4.0) 의 설명 - 설명이 곧 단서라 비공개 자료(arche.item_desc)에서 덮는다.
    items.json 에는 단서가 아닌 기본 설명만 있다. 없거나 터지면 None (기본 설명 그대로)."""
    try:
        from . import arche
        return arche.item_desc(item_id)
    except Exception as e:                                   # noqa: BLE001
        print("[items] 아르케 설명 실패 %s: %r" % (item_id, e))
        return None


def form_targets(it):
    """폼 도구가 바꾸는 모습들 (1.13). 가방이 대상 포켓몬을 밝히고, 고를 모습을 띄우는 데 쓴다.

    [{"of": 바뀌는 종, "ofKr", "form": 열쇠 또는 None(원래 모습), "formKr"}]
    """
    from . import deps
    d = deps.dex()
    out = []
    for key in (it.get("effect") or {}).get("forms") or []:
        f = d.get(key)                    # 폼도 도감에서 찾힌다 (by_internal)
        if not f:
            continue
        if not f.get("formOf"):
            # 다홍꿀: 원래 모습(이글이글스타일)으로 되돌린다
            out.append({"of": key, "ofKr": d.name(key), "form": None, "formKr": "원래 모습"})
            continue
        out.append({"of": f["formOf"], "ofKr": d.name(f["formOf"]), "form": f.get("form"),
                    "formKr": f.get("formKr") or f.get("form")})
    return out


def held_note(item_id):
    from common import held as H
    return H.effect_note(item_id)


def _held_note_unless_desc(item_id, desc):
    note = held_note(item_id)
    if note and _flat(note) in _flat(desc or ""):
        return None
    return note


def _flat(text):
    """같은 글인지 볼 때: 빈칸 · 끝 마침표를 뺀다."""
    return "".join((text or "").split()).rstrip(".")


def is_holdable(item_id):
    from common import held as H
    return H.normalize(item_id) is not None


# ---------------------------------------------------------------- 드랍
def drop_table(now=None):
    """지금 굴릴 드랍표 ([(도구 id, 가중치)], 합). 이벤트 날이면 그 도구의 가중치를 곱한다 (할로윈 사탕).

    items.json 의 표는 건드리지 않는다 - 탐험(expedition._pools)이 같은 표에서 지닌 도구를 고른다.
    """
    from . import halloween
    table = data()["dropTable"]
    more = halloween.drop_boost(now)
    if not more:
        return table, data()["dropTotal"]
    table = [(i, w * more.get(i, 1)) for i, w in table]
    return table, sum(w for _i, w in table)


def roll_drop(rng, shiny=False, now=None):
    """도구 하나를 뽑는다. 이로치면 여러 번 뽑아 가장 귀한 것을 준다."""
    table, total = drop_table(now)

    def once():
        x = rng.random() * total
        for item_id, w in table:
            x -= w
            if x <= 0:
                return item_id
        return table[-1][0]

    picks = [once()]
    if shiny:
        for _ in range(max(0, config.DROP_SHINY_BONUS - 1)):
            picks.append(once())
        cat = catalog()
        picks.sort(key=lambda i: cat[i].get("weight", 999))
    return picks[0]


def drop_public(item_id):
    it = get(item_id)
    return {"id": item_id, "kr": it["kr"] if it else item_id,
            "rarity": (it or {}).get("rarity"),
            "sell": (it or {}).get("sell", 0)}


# ---------------------------------------------------------------- 가방
# 몬스터볼만 예외다. 가방이 생기기 전부터 users.balls 로 따로 세고 있었고,
# 화면 여러 곳(트레이, 도트 우클릭, 관리 창)이 그 값을 본다. 두 군데에
# 나눠 두면 "상점에서 산 볼을 못 쓰는" 일이 생기므로, 몬스터볼은 가방에
# 넣지 않고 항상 users.balls 로 보낸다.
BALL_ITEM = "POKEBALL"


def bag_get(uid, balls=None):
    """가방 내용. 몬스터볼은 users.balls 에 따로 있어서 같이 얹는다.

    balls 를 넘겨주면 users 를 다시 읽지 않는다. 부르는 쪽이 이미 사용자
    행을 들고 있는 경우가 많은데, Turso 는 원격이라 그 한 번이 100ms 다.
    """
    out = dict((r["item"], r["count"])
               for r in db.q("SELECT item, count FROM bag WHERE user_id=? AND count>0",
                             (uid,)))
    if balls is None:
        r = db.q1("SELECT balls FROM users WHERE id=?", (uid,))
        balls = r["balls"] if r else 0
    if balls:
        out[BALL_ITEM] = balls
    return out


def bag_count(uid, item_id):
    if item_id == BALL_ITEM:
        r = db.q1("SELECT balls FROM users WHERE id=?", (uid,))
        return r["balls"] if r else 0
    r = db.q1("SELECT count FROM bag WHERE user_id=? AND item=?", (uid, item_id))
    return r["count"] if r else 0


def bag_add(uid, item_id, n=1):
    if n <= 0:
        return
    if item_id == BALL_ITEM:
        db.run("UPDATE users SET balls = balls + ? WHERE id=?", (n, uid))
        return
    db.run("INSERT INTO bag (user_id, item, count) VALUES (?,?,?)"
           " ON CONFLICT(user_id, item) DO UPDATE SET count = count + ?",
           (uid, item_id, n, n))


def bag_take(uid, item_id, n=1):
    """가진 만큼 있을 때만 뺀다. 뺐으면 True."""
    if item_id == BALL_ITEM:
        cur = db.run("UPDATE users SET balls = balls - ? WHERE id=? AND balls >= ?",
                     (n, uid, n))
        return cur.rowcount > 0
    cur = db.run("UPDATE bag SET count = count - ? WHERE user_id=? AND item=? AND count >= ?",
                 (n, uid, item_id, n))
    return cur.rowcount > 0


# ---------------------------------------------------------------- 돈
def money(uid):
    r = db.q1("SELECT money FROM users WHERE id=?", (uid,))
    return r["money"] if r else 0


def money_add(uid, n):
    if n:
        db.run("UPDATE users SET money = money + ? WHERE id=?", (n, uid))


def money_take(uid, n):
    if n <= 0:
        return True
    cur = db.run("UPDATE users SET money = money - ? WHERE id=? AND money >= ?",
                 (n, uid, n))
    return cur.rowcount > 0


# ---------------------------------------------------------------- 도감(잡아본 종)
# ---------------------------------------------------------------- 선물
def gift_claim(uid, now=None):
    """안 받은 선물을 **지급하면서** 목록을 돌려준다. 없으면 빈 목록.

    /api/me 가 부른다. 거기는 90초마다 오므로 **지급과 표시를 한 흐름에서**
    끝내야 한다 - 주고 나서 claimed_at 을 나중에 찍으면 그 사이에 다음
    요청이 와서 두 번 준다.

    운영자가 가방을 직접 늘리면 이 길을 안 타므로 알림이 안 뜬다.
    그건 평소 플레이로 늘어난 것과 구분할 방법이 없기 때문이다 -
    선물은 gift 표에 넣는 것이 유일한 길이다.
    """
    rows = db.q("SELECT * FROM gift WHERE user_id=? AND claimed_at IS NULL"
                " ORDER BY id", (uid,))
    if not rows:
        return []
    now = now or _now_iso()
    out = []
    for r in rows:
        kind = r["kind"]
        n = int(r["count"] or 0)
        # **먼저 claimed 로 찍고 그다음 지급한다.** 반대로 하면 중간에
        # 죽었을 때 두 번 주게 된다. 이 순서면 최악이 '못 받음' 인데,
        # 그건 운영자가 다시 넣어 주면 된다.
        cur = db.run("UPDATE gift SET claimed_at=? WHERE id=? AND"
                     " claimed_at IS NULL", (now, r["id"]))
        if getattr(cur, "rowcount", 1) == 0:
            continue          # 다른 요청이 먼저 가져갔다
        name = ""
        if kind == "item" and r["item_id"]:
            bag_add(uid, r["item_id"], n)
            it = get(r["item_id"])
            name = (it or {}).get("kr") or r["item_id"]
        elif kind == "money":
            money_add(uid, n)
            name = "돈"
        elif kind == "balls":
            db.run("UPDATE users SET balls=balls+? WHERE id=?", (n, uid))
            name = "몬스터볼"
        elif kind == "egg" and r["item_id"]:
            # 포켓몬 알. 개수만큼 알을 만든다 (보통 하나).
            from . import eggs
            if r["item_id"] not in eggs.KINDS:
                continue
            for _ in range(max(1, n)):
                eggs.give(uid, r["item_id"], now=now)
            name = eggs.KINDS[r["item_id"]][0]
        elif kind in ("title", "frame") and r["item_id"]:
            # 시즌 보상. 개수가 없는 물건이라 가방이 아니라 user_reward 로 간다.
            from . import season
            season.grant(uid, kind, r["item_id"], _season_of(r["item_id"]),
                         now=now)
            table = season.TITLES if kind == "title" else dict(
                (k, v[0]) for k, v in season.FRAMES.items())
            name = table.get(r["item_id"]) or r["item_id"]
        elif kind == "deco" and r["item_id"]:
            # 꾸미기 (버전 2) - 'bundle:rank1' 같은 묶음, 장식 하나, 참가 묶음 선택권(pick_join)
            from . import deco
            got = deco.grant(uid, r["item_id"], _season_of(r["item_id"]), now)
            if not got:
                continue
            name = " · ".join(got)
        else:
            continue          # 모르는 종류. 지급하지 않는다
        out.append({
            "kind": kind,
            "item": r["item_id"],
            "count": n,
            "name": name,
            "title": r["title"] or "선물이 도착했습니다",
            "message": r["message"] or "",
        })
    return out


def _season_of(rid):
    """'s1_champion' -> 1. 명패처럼 시즌이 안 붙은 것은 0."""
    head = (rid or "").split("_", 1)[0]
    if head[:1] == "s" and head[1:].isdigit():
        return int(head[1:])
    return 0


def _now_iso():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()


# ---------------------------------------------------------------- 바탕화면 도구 (시즌 7)
# 연못(낚시) · 화단(열매 텃밭)은 이 도구를 가방에서 써야 바탕화면에 나온다 (11/30 사용자 요청 - 시즌이 열리자마자 저절로
# 뜨면 이질감이 든다). 꺼내고 넣는 것은 앱이 한다 (이 PC 의 바탕화면 · 자리 - item_routes._use_place 는 시즌만 본다).
#
# 계정마다 **평생 한 번** 선물함(gift)으로 준다 - 낚시 · 텃밭 카드를 읽을 때(/api/me · GET /api/fish · /api/garden) 그
# 기능이 열려 있으면. 받았다는 표시는 user_reward 의 kind 'tool' 줄이다 (칭호 · 명패 목록은 kind 로 걸러서 이 줄을 안
# 본다 - season.owned · achievements). 그 줄을 먼저 넣고(ON CONFLICT DO NOTHING) 들어갔을 때만 선물을 넣는다: 두 요청이
# 겹쳐도 한 번, 나중에 도구가 없어져도(운영자가 지움 · 무슨 일이 있어도) 다시 주지 않는다. 선물을 못 넣었으면 표시를
# 지워 다음 카드 때 다시 본다 (아예 못 받으면 연못을 영영 못 꺼낸다).
DESK_TOOLS = (("OLDROD", "fishing"), ("SPRAYDUCK", "garden"))     # (도구, 그것을 여는 모듈)
TOOL_KIND = "tool"
TOOL_PLACE = {"OLDROD": "작은 연못", "SPRAYDUCK": "열매 화단"}     # 받침이 있다 - 아래 글이 '이' 를 붙인다
_tools_seen = set()            # (uid, 도구) - 줬다는 것을 이 프로세스가 확인했다. /api/me(90초)마다 DB 를 묻지 않게


def _tool_open(mod):
    if mod == "fishing":
        from . import fishing as m
    else:
        from . import garden as m
    return m.is_open()


def tool_gift_text(ids):
    """선물 알림의 (제목, 메시지) - 이번에 같이 넣는 도구들 (첫 선물의 글이 창에 뜬다 - ui_bag.gift_notes)."""
    ids = [i for i in ids if i in TOOL_PLACE]
    names = [name_of(i) for i in ids]
    if len(ids) >= 2:
        title = "낚시터 · 텃밭 도구가 왔습니다"
        body = "가방(기타)의 %s를 쓰면 바탕화면에 %s이, %s를 쓰면 %s이 나옵니다." % (
            names[0], TOOL_PLACE[ids[0]], names[1], TOOL_PLACE[ids[1]])
    else:
        title = "%s 도구가 왔습니다" % ("낚시터" if ids and ids[0] == "OLDROD" else "텃밭")
        body = "가방(기타)의 %s를 쓰면 바탕화면에 %s이 나옵니다." % (names[0], TOOL_PLACE[ids[0]]) if ids else ""
    return title, body + " 한 번 더 쓰면 넣어 두고, 끌어서 옮길 수 있습니다."


def give_desk_tools(uid, now=None):
    """열린 기능의 바탕화면 도구를 아직 안 줬으면 선물함에 넣는다 (계정마다 한 번). 새로 넣은 도구 id 목록.

    카드가 부른다 (fishing.card · garden.card) - /api/me 는 선물을 카드보다 먼저 받으므로(gift_claim) 다음 동기화에 뜬다."""
    want = [iid for iid, mod in DESK_TOOLS if (uid, iid) not in _tools_seen and get(iid) and _tool_open(mod)]
    if not want:
        return []
    now = now or _now_iso()
    new = []
    for iid in want:
        # 읽기를 먼저 - 이미 준 사람(거의 모두)에게는 쓰기 잠금을 잡지 않는다 (arche.give_gift 와 같다)
        if db.q1("SELECT 1 FROM user_reward WHERE user_id=? AND kind=? AND rid=?", (uid, TOOL_KIND, iid)) is None:
            cur = db.run("INSERT INTO user_reward (user_id, kind, rid, season, got_at) VALUES (?,?,?,0,?)"
                         " ON CONFLICT(user_id, kind, rid) DO NOTHING", (uid, TOOL_KIND, iid, now))
            if getattr(cur, "rowcount", 1) > 0:
                new.append(iid)
                continue
        elif bag_count(uid, iid) <= 0 and db.q1("SELECT 1 FROM gift WHERE user_id=? AND kind='item' AND item_id=?",
                                                (uid, iid)) is None:
            # '줬다' 표시만 있고 도구가 가방에도 선물함에도 없다 (표시를 쓴 뒤 선물을 넣다 끊긴 경우 - 검토 11/30). 이 도구는
            # 팔거나 쓸 수 없어 없어질 길이 없으니, 없으면 잃은 것이다 - 다시 넣는다. 안 넣으면 그 사람은 연못 · 화단을 못 꺼낸다.
            new.append(iid)
            continue
        _tools_seen.add((uid, iid))         # 이미 줬다 (다른 요청이 방금 줬어도)
    if not new:
        return []
    title, msg = tool_gift_text(new)
    given = []
    for k, iid in enumerate(new):
        try:
            # 표시(user_reward)를 쓰고 선물을 넣기까지 사이에 들어온 다른 요청은 '표시만 있고 도구가 없다' 를 보고
            # 잃은 줄 알고 또 넣었다 (운영에서 다섯 사람이 둘 · 셋씩, 12/26). 없을 때만 넣는 것을 한 문장으로 한다.
            cur = db.run("INSERT INTO gift (user_id, kind, item_id, count, title, message, created_at)"
                         " SELECT ?,?,?,?,?,?,? WHERE NOT EXISTS"
                         " (SELECT 1 FROM gift WHERE user_id=? AND kind='item' AND item_id=?)",
                         (uid, "item", iid, 1, title, msg, now, uid, iid))
        except Exception:
            for back in new[k:]:            # 이것과 아직 못 넣은 것의 표시를 지운다 (다음 카드에서 다시)
                db.run("DELETE FROM user_reward WHERE user_id=? AND kind=? AND rid=?", (uid, TOOL_KIND, back))
            raise
        _tools_seen.add((uid, iid))
        if getattr(cur, "rowcount", 1) > 0:
            given.append(iid)
    return given


def mark_seen(uid, species, caught, now):
    db.run("INSERT INTO seen (user_id, species, caught, first_at) VALUES (?,?,?,?)"
           " ON CONFLICT(user_id, species) DO UPDATE SET caught = MAX(caught, ?)",
           (uid, species, int(bool(caught)), now, int(bool(caught))))


def dexbook(uid, dex):
    """도감 현황. 번호 목록 두 개로만 준다.

    1025종의 이름과 타입을 여기서 또 내려보낼 이유가 없다 - 그건
    클라이언트가 이미 도감 파일로 들고 있다. 서버만 아는 것은
    '내가 무엇을 봤고 무엇을 잡았는가' 뿐이라 그것만 준다.
    번호 목록이면 1025종이 다 차도 응답이 10KB 를 안 넘는다.
    """
    seen, caught = [], []
    num_of = {}
    for sp in dex.raw["species"]:
        num_of[sp["internal"]] = sp["num"]
    for r in db.q("SELECT species, caught FROM seen WHERE user_id=?", (uid,)):
        n = num_of.get(r["species"])
        if not n:
            continue
        seen.append(n)
        if r["caught"]:
            caught.append(n)
    seen.sort()
    caught.sort()
    total = len(dex.raw["species"])
    # 세대별로도 세어 준다. '몇 세대를 얼마나 채웠나' 가 도감의 재미다.
    gens = {}
    cs = set(caught)
    for sp in dex.raw["species"]:
        g = str(sp.get("gen") or 0)
        row = gens.setdefault(g, {"total": 0, "caught": 0})
        row["total"] += 1
        if sp["num"] in cs:
            row["caught"] += 1
    return {"seen": seen, "caught": caught, "total": total, "gens": gens}


def has_caught(uid, species):
    r = db.q1("SELECT caught FROM seen WHERE user_id=? AND species=?", (uid, species))
    return bool(r and r["caught"])


# ---------------------------------------------------------------- 볼 보정
# 본가처럼 상황을 보고 배율이 달라지는 볼들.
def ball_bonus(item_id, dex, wild, mine=None, turn=0, uid=None, hour=None):
    """이 볼을 지금 던지면 배율이 얼마인지."""
    it = get(item_id)
    if not it or it["effect"].get("kind") != "ball":
        return 1.0
    eff = it["effect"]
    base = float(eff.get("mult", 1.0))
    cond = eff.get("cond")
    if not cond:
        return base

    sp = dex.get(wild["species"]) or {}
    lv = int(wild.get("level", 1))

    if cond == "event_target":
        # 이벤트 볼. **그 종에만 통한다.**
        #
        # 255 이상이면 P.catch_attempt 가 판정 없이 잡는다(마스터볼과 같은
        # 길). 이벤트 종은 포획률이 45 라 보통 볼로는 잘 안 잡히는데,
        # 이 볼은 하나뿐이라 실패하면 되돌릴 수가 없다.
        #
        # 다른 포켓몬에게는 1.0 - 몬스터볼과 다를 게 없다. 그래서 다른
        # 데서는 추천으로도 안 뜬다(best["mult"] > 1.0 조건).
        return 255.0 if wild.get("species") == config.EVENT_SPECIES else 1.0

    if cond == "water_or_bug":
        types = sp.get("types", [])
        return base if ("WATER" in types or "BUG" in types) else 1.0

    if cond == "low_level":
        # 본가 네스트볼: (41 - 상대레벨) / 10, 1 미만이면 1
        return max(1.0, min(base, (41.0 - lv) / 10.0))

    if cond == "many_turns":
        # 본가 타이머볼: 1 + 턴 * 0.3, 최대 4
        return max(1.0, min(base, 1.0 + turn * 0.3))

    if cond == "first_turn":
        return base if turn <= 0 else 1.0

    if cond == "night":
        h = hour if hour is not None else _server_hour()
        return base if (h >= 20 or h < 4) else 1.0

    if cond == "level_gap":
        # 본가 레벨볼
        my = int((mine or {}).get("level", 0))
        if my >= lv * 4:
            return 8.0
        if my >= lv * 2:
            return 4.0
        if my > lv:
            return 2.0
        return 1.0

    if cond == "moon_family":
        return base if _uses_stone(dex, wild["species"], "MOONSTONE") else 1.0

    if cond == "fast_species":
        return base if sp.get("base", {}).get("spe", 0) >= 100 else 1.0

    if cond == "heavy":
        # 본가 헤비볼은 포획률에 더한다. 여기서는 곱으로 근사한다.
        # **몸무게는 kg 칸이다.** "weight" 는 도감을 만들 때 야생 등장 가중치로
        # 덮여서(build_pokedex), 잠만보(460kg)도 무게 4.5kg 으로 읽혀 늘 -20 이었다.
        w = float(sp.get("kg") or 0)
        rate = max(1, sp.get("catch", 45))
        add = -20 if w < 100 else (0 if w < 200 else (20 if w < 300 else 30))
        return max(0.1, (rate + add) / float(rate))

    if cond == "same_species_other_gender":
        m = mine or {}
        if m.get("species") != wild.get("species"):
            return 1.0
        g1, g2 = m.get("gender", "N"), wild.get("gender", "N")
        return base if (g1 in "MF" and g2 in "MF" and g1 != g2) else 1.0

    if cond == "asleep":
        return base if (wild.get("status") == "SLP") else 1.0

    if cond == "already_caught":
        return base if (uid and has_caught(uid, wild["species"])) else 1.0

    return base


_BALL_IDS = None


def ball_ids():
    """볼 도구 id 를 값싼 것부터. 메뉴에서 자리가 안 흔들리게 고정한다."""
    global _BALL_IDS
    if _BALL_IDS is None:
        bs = [it for it in catalog().values()
              if it.get("effect", {}).get("kind") == "ball"]
        bs.sort(key=lambda x: (x.get("cost") or 99999, x["kr"]))
        _BALL_IDS = [b["id"] for b in bs]
    return _BALL_IDS


def _ball_counts(uid, balls):
    """가방에서 볼 개수만. 쿼리 한 번으로 끝낸다."""
    ids = set(ball_ids())
    out = {}
    for r in db.q("SELECT item, count FROM bag WHERE user_id=? AND count>0",
                  (uid,)):
        if r["item"] in ids:
            out[r["item"]] = r["count"]
    if balls:
        out[BALL_ITEM] = balls
    return out


# 볼마다 "언제 잘 통하는지" 한 줄. 가방·상점에서 그대로 보여준다.
# ball_why 는 **지금 눈앞의 야생**을 보고 말하는 것이라 가방에서는 쓸 수 없다
# (가방을 열 때는 상대가 없다). 여기는 조건 자체를 설명한다.
BALL_NOTE = {
    # 이벤트 볼. **종 이름을 쓰지 않는다** - 가방에서 미리 읽히면 만났을
    # 때의 놀라움이 없어진다. 대신 등에 꽃이 핀 모습으로 일러 준다.
    # 만나 본 사람은 알아보고, 아직 못 만난 사람은 무엇을 찾아야 하는지만
    # 안다.
    "event_target": "등에 꽃이 핀 포켓몬에게만 통한다. 그 포켓몬은 반드시 잡는다",
    "water_or_bug": "물·벌레 타입에게 잘 통한다",
    "low_level": "레벨이 낮은 상대에게 잘 통한다",
    "many_turns": "오래 끌수록 잘 통한다. 던진 횟수만큼 올라간다",
    "first_turn": "만나자마자 첫 번째로 던질 때 잘 통한다",
    "night": "밤에 잘 통한다",
    "level_gap": "내 선두가 상대보다 훨씬 높을 때 잘 통한다",
    "moon_family": "달의돌로 진화하는 종에게 잘 통한다",
    "fast_species": "발이 빠른 종에게 잘 통한다",
    "heavy": "무거운 종일수록 잘 통한다. 가벼우면 오히려 잘 안 잡힌다",
    "same_species_other_gender": "같은 종 다른 성별에게 잘 통한다",
    "asleep": "잠든 상대에게 잘 통한다",
    "already_caught": "이미 잡아본 종에게 잘 통한다",
}


def ball_note(item_id):
    """이 볼이 언제 좋은지 한 줄. 조건이 없으면 배율만 말한다."""
    it = get(item_id) or {}
    eff = it.get("effect") or {}
    if eff.get("kind") != "ball":
        return ""
    bits = []
    cond = eff.get("cond")
    mult = eff.get("mult", 1.0)
    if cond:
        why = BALL_NOTE.get(cond, "특정 상대에게 잘 통한다")
        # 헤비볼처럼 mult 를 안 쓰고 따로 계산하는 것이 있다(무게로 정한다).
        # 그런 것에 "최대 1배" 라고 적으면 거짓말이 된다.
        if mult > 1.0:
            why += " (최대 %g배)" % mult
        bits.append(why)
    elif mult >= 255:
        bits.append("반드시 잡는다")
    elif mult > 1.0:
        bits.append("어떤 상대에게든 %g배로 잘 잡힌다" % mult)
    else:
        bits.append("가장 기본이 되는 볼이다")
    note = eff.get("note")
    # 마스터볼은 배율로도 "반드시 잡는다", note 로도 같은 말이라 두 번 나왔다.
    if note and note not in bits:
        bits.append(note)
    return ". ".join(bits) + "."


def ball_why(item_id, dex, wild, mult, mine=None, turn=0, hour=None):
    """배율이 왜 그 값인지 한 마디.

    **판단한 쪽이 말까지 만든다.** 클라이언트가 조건을 다시 보면 화면에
    쓰인 값과 실제 판정이 어긋난다 - 실제로 어긋날 수밖에 없는 것들이
    있다. 물타입 판정은 내부 이름("WATER")을 보는데 클라이언트가 받는
    types 는 한국어("물")이고, 리피트볼은 도감 기록을, 레벨볼은 파티
    선두를 봐야 한다. 클라이언트에는 그 중 아무것도 없다.
    """
    it = get(item_id) or {}
    cond = it.get("effect", {}).get("cond")
    if not cond:
        return ""
    on = mult > 1.0
    sp = dex.get(wild["species"]) or {}
    lv = int(wild.get("level", 1))
    if cond == "event_target":
        if wild.get("species") == config.EVENT_SPECIES:
            return "이 포켓몬을 위해 만들어진 볼이다. 반드시 잡는다"
        return "이 볼이 통하는 상대가 아니다"

    if cond == "water_or_bug":
        return "물·벌레라서" if on else "물·벌레가 아니라"
    if cond == "low_level":
        return "Lv.%d 라서" % lv
    if cond == "many_turns":
        return "%d번째 던지기라" % (turn + 1)
    if cond == "first_turn":
        return "첫 던지기라" if on else "이미 던져 봐서"
    if cond == "night":
        return "밤이라서" if on else "지금은 밤이 아니라"
    if cond == "level_gap":
        return "내 쪽이 훨씬 높아서" if on else "레벨 차가 모자라서"
    if cond == "moon_family":
        return "달의돌로 진화하는 종이라" if on else "달의돌과 무관해서"
    if cond == "fast_species":
        return "발이 빠른 종이라" if on else "그리 빠르지 않아서"
    if cond == "heavy":
        return "무게 %.1fkg" % float(sp.get("kg") or 0)
    if cond == "same_species_other_gender":
        return "같은 종 다른 성별이라" if on else "같은 종 다른 성별이 아니라"
    if cond == "asleep":
        return "잠들어 있어서" if on else "잠들지 않아서"
    if cond == "already_caught":
        return "이미 잡아본 종이라" if on else "처음 보는 종이라"
    return ""


def ball_options(uid, dex, wild, balls, mine=None, turn=0, hour=None):
    """지금 이 상대에게 던질 볼 목록 - 개수·배율·이유까지.

    쿼리는 둘뿐이다. 가방 한 번, 리피트볼이 도감을 보는 한 번.
    나머지는 메모리에 있는 도감과 도구 자료로 끝난다.
    """
    counts = _ball_counts(uid, balls)
    out = []
    for iid in ball_ids():
        it = get(iid) or {}
        mult = ball_bonus(iid, dex, wild, mine=mine, turn=turn, uid=uid,
                          hour=hour)
        out.append({
            "id": iid, "kr": it.get("kr", iid),
            "count": int(counts.get(iid, 0)),
            "mult": round(float(mult), 2),
            "why": ball_why(iid, dex, wild, mult, mine, turn, hour),
            "cost": it.get("cost") or 0,
            "best": False,
        })
    # 추천 하나. 마스터볼은 뺀다 - 배율이 255라 언제나 1등이라 추천이
    # 의미가 없고, 실수로 한 번 쓰면 돌이킬 수 없다.
    # **배율이 아니라 id 로 거른다.**
    #
    # 원래는 `o["mult"] < 100` 이었다. 마스터볼을 추천에서 빼려는
    # 것이고(실수로 한 번 쓰면 돌이킬 수 없다), 그 조건이면 배율이
    # 255 인 것은 전부 빠진다. 이벤트 볼도 대상 종 앞에서는 255라
    # 같이 빠져서, 정작 필요한 순간에 다른 볼을 추천하게 된다.
    #
    # 그 이유는 이벤트 볼에는 안 맞는다 - 대상 종 말고는 쓸 데가
    # 없어서 잘못 쓸 대상 자체가 없다. 안 알려주는 것이 손해다.
    owned = [o for o in out if o["count"] > 0 and o["id"] != "MASTERBALL"]
    if owned:
        # 배율이 같으면 싼 것을 권한다. 귀한 볼은 아껴야 한다.
        best = max(owned, key=lambda o: (o["mult"], -o["cost"]))
        if best["mult"] > 1.0:
            best["best"] = True
    return out


def _server_hour():
    # 컨테이너는 UTC 다. 앱이 시각을 안 보냈을 때 한국 시각으로 본다 (evolution._hour 와 같다).
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).hour


def _uses_stone(dex, species, stone_id):
    sp = dex.get(species) or {}
    return any(b.get("item") == stone_id for b in sp.get("evo", []))


def ball_extra(item_id):
    """잡은 뒤에 걸리는 부가 효과. (완전회복은 이 게임에 의미 없음)"""
    it = get(item_id)
    note = (it or {}).get("effect", {}).get("note", "")
    ident = (it or {}).get("ident", "")
    if ident == "friend-ball":
        return {"happiness": 200}
    if ident == "luxury-ball":
        return {"happinessRate": 2}
    return {}


# ---------------------------------------------------------------- 사용
def clamp_evs(evs):
    """스탯당 252, 총합 510 을 넘지 않게 자른다."""
    out = {}
    for s in STATS:
        out[s] = max(0, min(config.EV_STAT_MAX, int(evs.get(s, 0))))
    over = sum(out.values()) - config.EV_TOTAL_MAX
    if over > 0:
        for s in STATS:
            take = min(out[s], over)
            out[s] -= take
            over -= take
            if over <= 0:
                break
    return out


def add_evs(evs, gain):
    """노력치를 더한다. 총합 상한에 걸리면 걸린 만큼만 들어간다."""
    cur = clamp_evs(evs)
    total = sum(cur.values())
    for s in STATS:
        g = int(gain.get(s, 0))
        if not g:
            continue
        room_stat = config.EV_STAT_MAX - cur[s]
        room_total = config.EV_TOTAL_MAX - total
        if g > 0:
            g = min(g, room_stat, room_total)
        else:
            g = max(g, -cur[s])
        cur[s] += g
        total += g
    return cur
