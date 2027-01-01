# -*- coding: utf-8 -*-
"""랜덤 배틀컵을 처음부터 끝까지 (시즌 9). 자기 서버를 따로 띄운다 (임시 DB · 빈 포트).

    python server/test_cup_ws.py

test_cup.py 는 함수를 바로 부르고, 여기서는 앱이 하는 대로 HTTP 와 소켓(/ws/visit)으로만 한다. DB 는 읽기만 한다
(승수를 미리 넣는 한 곳만 빼고).

무엇을 못 박나:
  1. 뽑기 -> 열기 -> 순서 -> 상대 찾기 -> 둘 다 수락 -> 판. 안 연 카드와 안 나온 상대는 응답 어디에도 없다.
  2. 상대를 찾으면 둘에게 found, 둘 다 받으면 open, 끝나면 sync 가 소켓으로 간다. 상관없는 사람에게는 안 간다.
  3. 이긴 쪽 1승 · 진 쪽 1패. 같은 두 사람은 그날 다시 안 만난다. 3승이면 이상한사탕이 한 번 들어온다.
  4. **판 도중에 서버를 껐다 켜도** 판이 그대로 이어지고, 끝나면 한 번만 센다. 기다리던 사람은 다시 찾으면 된다.
  5. 3패면 도전이 끝나고, 그날은 다시 못 뽑는다.
"""
import datetime
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="poket-cupws-")
DB = os.path.join(TMP, "t.db")
with socket.socket() as _s:
    _s.bind(("127.0.0.1", 0))
    PORT = _s.getsockname()[1]
sys.argv = [sys.argv[0], "http://127.0.0.1:%d" % PORT]
sys.path.insert(0, HERE)
import test_live_push as W                                          # noqa: E402  (call · register · ws · recv)

KST = datetime.timezone(datetime.timedelta(hours=9))
chk, call = W.chk, W.call


def boot():
    day = datetime.datetime.now(KST).date()
    env = dict(os.environ, POKET_DB=DB, POKET_POKEDEX=os.path.join(HERE, "data", "pokedex.json"),
               POKET_ITEMS=os.path.join(HERE, "data", "items.json"), POKET_REQUIRE_IP="0", POKET_TRUST_PROXY="0",
               POKET_SPRITE_DIR=os.path.join(TMP, "sprites"), POKET_WALK_DIR=os.path.join(TMP, "walk"),
               POKET_BOARD_IMG_DIR=os.path.join(TMP, "board"), POKET_ARCHE_DIR=os.path.join(TMP, "arche"),
               POKET_RIFT_DIR=os.path.join(TMP, "rift"), PYTHONUNBUFFERED="1",
               POKET_INTERNAL_KEY_FILE=os.path.join(TMP, "internal.key"),      # 안 가르면 먼저 떠 있는 검사 서버의 열쇠를 덮는다
               POKET_CUP_START=(day - datetime.timedelta(days=1)).isoformat(),
               POKET_CUP_END=(day + datetime.timedelta(days=3)).isoformat())
    env.pop("POKET_TURSO_URL", None)
    log = open(os.path.join(TMP, "server.log"), "ab")
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT),
                          "--log-level", "warning"], cwd=HERE, env=env, stdout=log, stderr=log)
    end = time.time() + 60
    while time.time() < end and p.poll() is None:
        try:
            if call("GET", "/api/health")[0] == 200:
                return p
        except OSError:
            time.sleep(0.2)
    p.kill()
    raise SystemExit("서버가 안 떴다\n" + open(os.path.join(TMP, "server.log"), encoding="utf-8").read()[-3000:])


def halt(p):
    p.terminate()
    try:
        p.wait(15)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


def rows(sql, *a):
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, a)]
    finally:
        c.close()


class P(object):
    """한 사람 (토큰 · 소켓)."""

    def __init__(self, name):
        self.name = name
        self.tok, self.id = W.register(name)
        self.sock = W.ws(self.tok)
        W.recv(self.sock, "hello")

    def go(self, what="", body=None):
        st, r = call("POST" if what else "GET", "/api/cup" + ("/" + what if what else ""), body if what else None, self.tok)
        return st, r

    def ready(self):
        self.go("draw", {})
        return self.go("open", {"n": 6})[1]

    def live(self):
        return call("GET", "/api/live?double=1", token=self.tok)[1].get("match")

    def act(self, **body):
        return call("POST", "/api/live/act", body, self.tok)

    def push(self, s, timeout=6.0):
        """s 가 이것인 배틀컵 알림이 올 때까지. 안 오면 None."""
        end = time.time() + timeout
        while time.time() < end:
            ev = W.recv(self.sock, "cup", end - time.time())
            if ev and ev.get("s") == s:
                return ev
        return None

    def again(self):
        """서버를 다시 켠 뒤 새로 붙는다."""
        try:
            self.sock.close()
        except Exception:                                   # noqa: BLE001
            pass
        self.sock = W.ws(self.tok)
        W.recv(self.sock, "hello")


def meet(a, b):
    """둘이 찾고, 둘 다 받아 판을 연다. a 의 판."""
    a.go("seek", {"on": True})
    b.go("seek", {"on": True})
    fa, fb = a.push("found"), b.push("found")
    if not (fa and fb):
        return None
    a.go("answer", {"accept": True})
    b.go("answer", {"accept": True})
    a.push("open")
    b.push("open")
    return a.live()


def main():
    tag = str(int(time.time() * 10))[-6:]
    p = boot()
    try:
        a, b, c, d, e = [P("컵%s%s" % (k, tag)) for k in "가나다라마"]

        print("=== 뽑기 ===")
        st, r = a.go()
        chk("이벤트가 열려 있고 뽑을 수 있다", st == 200 and r["open"] and r["canDraw"] and r["run"] is None, r)
        st, r = a.go("seek", {"on": True})
        chk("뽑기 전에는 상대를 못 찾는다 (409)", st == 409, (st, r))
        st, r = a.go("draw", {})
        run = r.get("run") or {}
        drawn = json.loads(rows("SELECT team FROM cup_run WHERE user_id=?", a.id)[0]["team"])
        hidden = [m["species"] for m in drawn[1:]]
        chk("뽑으면 첫 카드만 알려 준다", st == 200 and run.get("team") == [] and run["next"]["species"] == drawn[0]["species"], run)
        chk("  나머지 다섯은 응답 어디에도 없다", not [s for s in hidden if '"%s"' % s in json.dumps(r)], hidden)
        chk("오늘 또 뽑을 수는 없다 (409)", a.go("draw", {})[0] == 409)
        st, r = a.go("seek", {"on": True})
        chk("다 열기 전에는 상대를 못 찾는다 (409)", st == 409, (st, r))
        st, r = a.go("open", {"n": 6})
        chk("여섯 장을 다 열었다", [m["species"] for m in r["run"]["team"]] == [m["species"] for m in drawn] and r["run"]["next"] is None, r["run"])
        st, r = a.go("order", {"order": [5, 0, 1, 2, 3, 4]})
        chk("순서를 바꾼다", st == 200 and r["run"]["order"] == [5, 0, 1, 2, 3, 4], (st, r))
        st, r = call("GET", "/api/cup/choices?idx=5", token=a.tok)
        new = [m for m in r["moves"] if m not in r["rec"]["moves"]][:3] + r["rec"]["moves"][:1]
        chk("한 마리가 고를 수 있는 기술 · 도구가 온다", st == 200 and len(r["moves"]) > 20 and len(r["items"]) > 100, (st, str(r)[:200]))
        st, got = a.go("build", {"idx": 5, "moves": new, "held": None})
        chk("기술을 바꾸고 빈손으로", st == 200 and [m["key"] for m in got["run"]["team"][5]["moves"]] == new
            and got["run"]["team"][5]["held"] is None, (st, str(got)[:200]))
        chk("  안 되는 것은 까닭과 함께 409", a.go("build", {"idx": 5, "moves": new[:2], "held": None})[0] == 409
            and call("GET", "/api/cup/choices?idx=9", token=a.tok)[0] == 409)
        for u in (b, c, d, e):
            u.ready()

        print("\n=== 상대 찾기 -> 판 ===")
        st, r = a.go("seek", {"on": True})
        chk("찾는 중이다", st == 200 and r["seek"] and r["found"] is None, (st, r.get("seek")))
        b.go("seek", {"on": True})
        t0 = time.time()
        fa, fb = a.push("found"), b.push("found")
        chk("둘에게 found 가 간다 (%.1f초)" % (time.time() - t0), fa and fb and fa["left"] > 10, (fa, fb))
        st, r = a.go()
        chk("  상대가 누구인지는 안 알려 준다", r["found"] and b.name not in json.dumps(r, ensure_ascii=False), r.get("found"))
        a.go("answer", {"accept": True})
        chk("  한쪽만 받으면 아직 판이 없다", a.live() is None)
        st, r = b.go("answer", {"accept": True})
        oa, ob = a.push("open"), b.push("open")
        m = a.live()
        chk("둘 다 받으면 open 이 가고 판이 열린다", oa and ob and m and m["id"] == oa["id"] == ob["id"] and m["kind"] == "cup"
            and m["state"] == "fighting", (oa, ob, m and (m["id"], m["kind"], m["state"])))
        foe = [x["species"] for x in json.loads(rows("SELECT team FROM cup_run WHERE user_id=?", b.id)[0]["team"])][1:]
        mine = set(x["species"] for x in drawn)
        text = json.dumps(m)
        chk("  안 나온 상대는 응답 어디에도 없다", not [s for s in foe if s not in mine and '"%s"' % s in text],
            [s for s in foe if '"%s"' % s in text])
        chk("  먼저 나온 것은 내가 맨 앞에 둔 포켓몬이다", '"%s"' % drawn[5]["species"] in text)

        print("\n=== 승패 ===")
        b.act(kind="forfeit")
        chk("끝나면 둘에게 sync", a.push("sync") and b.push("sync"))
        ra, rb = a.go()[1], b.go()[1]
        chk("이긴 쪽 1승, 진 쪽 1패", (ra["run"]["wins"], ra["run"]["losses"], rb["run"]["wins"], rb["run"]["losses"]) == (1, 0, 0, 1),
            (ra["run"]["wins"], rb["run"]["losses"]))
        call("POST", "/api/live/seen", {}, a.tok)
        call("POST", "/api/live/seen", {}, b.tok)
        a.go("seek", {"on": True})
        b.go("seek", {"on": True})
        chk("같은 두 사람은 오늘 다시 안 만난다", a.push("found", 5.0) is None and b.push("found", 0.2) is None)
        b.go("seek", {"on": False})
        a.go("seek", {"on": False})
        chk("상관없는 사람에게는 아무것도 안 갔다", W.recv(e.sock, "cup", 0.3) is None)

        print("\n=== 판 도중에 서버를 껐다 켠다 ===")
        con = sqlite3.connect(DB, timeout=10)        # 승수 차로 오래 기다리지 않게: a 는 2승, c 도 2승에서 시작한다
        for u, foes in ((a, [-1]), (c, [-1, -2])):
            rid = con.execute("SELECT id FROM cup_run WHERE user_id=?", (u.id,)).fetchone()[0]
            for k in foes:
                con.execute("INSERT INTO cup_game (run_id, user_id, foe_id, match_id, day, result, at) VALUES (?,?,?,?,'2027-01-01','win','')",
                            (rid, u.id, k, k * 1000 - u.id))
        con.commit()
        con.close()
        chk("(준비) a 2승 · c 2승", (a.go()[1]["run"]["wins"], c.go()[1]["run"]["wins"]) == (2, 2))
        m = meet(a, c)
        chk("새 판이 열렸다", m and m["state"] == "fighting", m and m["state"])
        d.go("seek", {"on": True})                   # 기다리는 사람도 하나
        before = rows("SELECT id, state FROM live_match WHERE kind='cup' AND state='fighting'")
        halt(p)
        p = boot()
        for u in (a, b, c, d, e):
            u.again()
        now = a.live()
        chk("서버를 껐다 켜도 같은 판이 이어진다", now and now["id"] == m["id"] and now["state"] == "fighting", (before, now and now["state"]))
        mv = json.loads(rows("SELECT team FROM cup_run WHERE user_id=?", a.id)[0]["team"])[5]["moves"][0]
        st, r = a.act(kind="move", move=mv)
        chk("  이어서 기술을 고를 수 있다", st == 200, (st, r if st != 200 else ""))
        st, r = d.go()
        chk("  기다리던 사람은 대기에서 빠져 있고, 다시 찾을 수 있다", r["seek"] is None and d.go("seek", {"on": True})[1]["seek"], r.get("seek"))
        d.go("seek", {"on": False})
        c.act(kind="forfeit")
        a.push("sync")
        for _ in range(3):
            ra = a.go()[1]
        got = rows("SELECT COUNT(*) n FROM cup_game WHERE user_id=? AND result='win' AND match_id=?", a.id, m["id"])[0]["n"]
        chk("  끝난 판은 한 번만 센다 (3승)", ra["run"]["wins"] == 3 and got == 1, (ra["run"]["wins"], got))

        print("\n=== 보상 ===")
        bag = rows("SELECT * FROM cup_reward WHERE user_id=?", a.id)
        chk("3승 보상이 한 번 적히고 줬다", [(x["key"].split(":")[0], x["given"]) for x in bag] == [("3", 1)], bag)
        st, inv = call("GET", "/api/bag", token=a.tok)
        chk("이상한사탕이 가방에 있다", st == 200 and "RARECANDY" in json.dumps(inv), (st, str(inv)[:200]))
        chk("화면에도 받은 것으로 나온다", [x["got"] for x in ra["rewards"]] == [True, False, False, False], ra["rewards"])
        cc = c.go()[1]
        chk("진 쪽은 2승 1패로 이어진다", (cc["run"]["wins"], cc["run"]["losses"], cc["run"]["state"]) == (2, 1, "active"), cc["run"]["state"])

        print("\n=== 3패 ===")
        con = sqlite3.connect(DB, timeout=10)
        rid = con.execute("SELECT id FROM cup_run WHERE user_id=?", (b.id,)).fetchone()[0]
        con.execute("INSERT INTO cup_game (run_id, user_id, foe_id, match_id, day, result, at) VALUES (?,?,-9,?,'2027-01-01','lose','')",
                    (rid, b.id, -9000 - b.id))
        con.commit()
        con.close()
        m = meet(b, d)
        b.act(kind="forfeit")
        b.push("sync")
        rb = b.go()[1]
        chk("3패면 도전이 끝난다", m and (rb["run"]["state"], rb["run"]["why"], rb["run"]["losses"]) == ("done", "loss", 3), rb["run"]["state"])
        chk("  그날은 다시 못 뽑고, 자정까지 남은 시간이 나온다", rb["canDraw"] is False and 0 < rb["nextDrawIn"] <= 86400
            and b.go("draw", {})[0] == 409, rb["nextDrawIn"])
        chk("  상대도 못 찾는다 (409)", b.go("seek", {"on": True})[0] == 409)
        for u in (a, b, c, d, e):
            u.sock.close()
    finally:
        halt(p)
    log = open(os.path.join(TMP, "server.log"), encoding="utf-8").read()
    chk("서버 기록에 오류가 없다", "Traceback" not in log and "[cup]" not in log, log[-1500:])
    print("\n합계  OK %d   FAIL %d" % (W.OK, W.FAIL))
    return 1 if W.FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
