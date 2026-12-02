# -*- coding: utf-8 -*-
"""게시판 검사 (1.8.0, 1.9.0 에서 좋아요·찾기·알림·패치노트).

    python server/test_board.py

  1. 공지는 운영자(닉네임 '나여조경석')만 쓴다. 남이 쓰면 403.
  2. 자유 글은 누구나. 제목·내용이 비었거나 길면 400.
  3. '전체' 목록은 최근 공지 셋을 맨 위에 붙이고 자유 글을 쪽으로 넘긴다.
  4. 댓글과 답글 한 단계. 답글에 단 답글은 같은 댓글 아래로.
  5. 글·댓글에 **누가 썼는지**(이름·운영자 표시·칭호)가 실린다.
  6. 지우기는 쓴 사람과 운영자. 답글이 달린 댓글은 자리를 남긴다.
  7. 도배: 글 30초·댓글 5초에 하나.
  8. /api/me 에 가장 최근 공지 번호.
  9. (2.1.0) 문의/건의는 운영진과 쓴 사람만 본다 - 목록 · 찾기 · 글 · 댓글 · 좋아요 · 그림. 종류는 꼭 고른다.
"""
import datetime
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="poket-board-")
os.environ["POKET_DB"] = os.path.join(TMP, "t.db")
os.environ.pop("POKET_TURSO_URL", None)
os.environ.pop("POKET_BOARD_ADMINS", None)
os.environ["POKET_POKEDEX"] = os.path.join(HERE, "data", "pokedex.json")
os.environ["POKET_ITEMS"] = os.path.join(HERE, "data", "items.json")
os.environ["POKET_BOARD_IMG_DIR"] = os.path.join(TMP, "img")      # 문의/건의 그림 보기 (서버의 /data 대신)

from fastapi import HTTPException                            # noqa: E402

from app import board, board_routes, config, db, season      # noqa: E402

OK = FAIL = 0
T0 = datetime.datetime(2026, 10, 2, 3, 0, 0, tzinfo=datetime.timezone.utc)


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("  OK   %s" % name)
    else:
        FAIL += 1
        print("  FAIL %s   %s" % (name, got))


def at(sec):
    return T0 + datetime.timedelta(seconds=sec)


def mkuser(name):
    cur = db.run("INSERT INTO users (username, pw_hash, pw_salt, pw_iter, balls, money,"
                 " created_at, last_login, last_ip) VALUES (?,?,?,1,10,0,'','','')",
                 (name, b"x", b"x"))
    return {"id": cur.lastrowid, "username": name}


def raises(exc, fn, *a, **kw):
    try:
        fn(*a, **kw)
    except exc as e:
        return str(e) or True
    except Exception as e:                                   # noqa: BLE001
        return False if not isinstance(e, exc) else True
    return False


def status(fn, *a, **kw):
    try:
        fn(*a, **kw)
        return 200
    except HTTPException as e:
        return e.status_code


def t_190(op, a, b):
    """1.9.0: 좋아요, 찾기, 알림, 패치노트."""
    c = mkuser("씨")
    base = 100000

    print("\n=== 좋아요 ===")
    p1 = board.create(a, "free", "좋아요 받을 글", "토게키스 불새 배웠다", now=at(base))
    p2 = board.create(b, "qna", "질문 있어요", "로토무 폼은 어떻게 바꾸나요?", now=at(base + 40))
    chk("누르면 켜진다", board.like(b, p1) is True)
    chk("다른 사람도 누른다", board.like(c, p1) is True)
    d = board.detail(b, p1, now=at(base + 50))
    chk("글에 수와 내가 눌렀는지가 실린다", d["likes"] == 2 and d["liked"] is True, (d["likes"], d["liked"]))
    chk("안 누른 사람에게는 꺼져 있다", board.detail(a, p1)["liked"] is False)
    row = [x for x in board.listing(a, "free", 1)["posts"] if x["id"] == p1][0]
    chk("목록에도 수가 실린다", row["likes"] == 2 and row["liked"] is False, row)
    chk("다시 누르면 취소된다", board.like(b, p1) is False and board.detail(b, p1)["likes"] == 1)
    chk("내 글에도 누를 수 있다", board.like(a, p1) is True and board.detail(a, p1)["likes"] == 2)
    chk("없는 글은 404", raises(LookupError, board.like, a, 999999))
    r = board_routes.like(p2, ctx={"user": a})
    chk("라우트는 글 전체를 돌려준다", r["id"] == p2 and r["likes"] == 1 and r["liked"] is True)

    print("\n=== 찾기 ===")
    lst = board.listing(a, "all", 1, q="토게키스")
    chk("내용으로 찾는다", [x["id"] for x in lst["posts"]] == [p1] and lst["q"] == "토게키스", lst["posts"])
    chk("찾을 때는 맨 위 공지를 안 붙인다", lst["pinned"] == [])
    chk("제목으로 찾는다", [x["id"] for x in board.listing(a, "all", 1, q="질문")["posts"]] == [p2])
    chk("쓴 사람으로 찾는다", p2 in [x["id"] for x in board.listing(a, "all", 1, q=b["username"])["posts"]])
    chk("칸 안에서만 찾는다", board.listing(a, "free", 1, q="질문")["posts"] == []
        and [x["id"] for x in board.listing(a, "qna", 1, q="질문")["posts"]] == [p2])
    n1 = board.create(op, "notice", "점검 안내", "토게키스 관련 수정", now=at(base + 80))
    chk("'전체' 에서 찾으면 공지도 나온다",
        set(x["id"] for x in board.listing(a, "all", 1, q="토게키스")["posts"]) == {p1, n1})
    chk("없는 말은 0개", board.listing(a, "all", 1, q="없는말없는말")["total"] == 0)
    board.create(c, "free", "100% 확률", "under_score 글", now=at(base + 120))
    chk("% 와 _ 는 글자 그대로 찾는다",
        board.listing(a, "all", 1, q="%")["total"] == 1 and board.listing(a, "all", 1, q="r_s")["total"] == 1
        and board.listing(a, "all", 1, q="rXs")["total"] == 0)
    chk("지운 글은 안 나온다", (board.remove(op, n1), board.listing(a, "all", 1, q="점검")["total"])[1] == 0)
    chk("빈 말이면 평소 목록", board.listing(a, "all", 1, q="   ")["q"] == "")
    chk("라우트가 q 를 받는다", board_routes.listing("all", 1, "질문", ctx={"user": a})["total"] == 1)

    print("\n=== 알림 ===")
    db.run("DELETE FROM board_notify")
    c1 = board.comment(b, p1, "댓글입니다", now=at(base + 200))
    card = board.me_card(a["id"])
    chk("내 글에 댓글이 달리면 알림이 온다",
        card["notify"]["count"] == 1 and card["notify"]["items"][0]["kind"] == "comment"
        and card["notify"]["items"][0]["actor"] == b["username"]
        and card["notify"]["items"][0]["postId"] == p1, card["notify"])
    chk("댓글 쓴 사람에게는 안 온다", board.me_card(b["id"])["notify"]["count"] == 0)
    board.comment(a, p1, "내가 내 글에", now=at(base + 210))
    chk("내가 내 글에 단 댓글은 알리지 않는다", board.me_card(a["id"])["notify"]["count"] == 1)
    r1 = board.comment(c, p1, "답글입니다", parent=c1, now=at(base + 220))
    nb = board.me_card(b["id"])["notify"]
    chk("내 댓글에 답글이 달리면 알림이 온다",
        nb["count"] == 1 and nb["items"][0]["kind"] == "reply" and nb["items"][0]["actor"] == c["username"], nb)
    chk("글쓴이에게도 댓글 알림이 온다", board.me_card(a["id"])["notify"]["count"] == 2)
    board.comment(b, p1, "답글의 답글", parent=r1, now=at(base + 230))
    nc = board.me_card(c["id"])["notify"]
    chk("답글에 단 답글은 그 답글을 쓴 사람에게 간다", nc["count"] == 1 and nc["items"][0]["kind"] == "reply", nc)
    board.comment(c, p1, "글쓴이 댓글에 답글", parent=db.q1(
        "SELECT id FROM board_comment WHERE body='내가 내 글에'")["id"], now=at(base + 240))
    na = board.me_card(a["id"])["notify"]
    chk("내 글의 내 댓글에 답글이 달리면 한 줄만 온다 (답글)",
        na["count"] == 4 and na["items"][0]["kind"] == "reply", na)
    chk("글 제목과 댓글 앞부분이 실린다",
        na["items"][0]["title"] == "좋아요 받을 글" and na["items"][0]["snippet"] == "글쓴이 댓글에 답글", na["items"][0])
    chk("목록 API", board.notifications(a["id"])["unseen"] == 4
        and len(board.notifications(a["id"])["items"]) == 4)
    board.detail(a, p1)
    chk("그 글을 열면 그 알림은 없어진다 (본 알림은 남기지 않는다)",
        board.me_card(a["id"])["notify"]["count"] == 0
        and board.notifications(a["id"])["items"] == []
        and db.q1("SELECT COUNT(*) c FROM board_notify WHERE user_id=?", (a["id"],))["c"] == 0)
    chk("남의 알림은 그대로다", board.me_card(b["id"])["notify"]["count"] == 1)
    board.notify_seen(b["id"])
    chk("다 본 것으로 할 수 있다 ('모두 읽음' = 다 지운다)", board.me_card(b["id"])["notify"]["count"] == 0
        and board.notifications(b["id"])["items"] == [])
    c9 = board.comment(b, p1, "지울 댓글", now=at(base + 300))
    chk("댓글 알림이 왔다", board.me_card(a["id"])["notify"]["count"] == 1)
    board.remove_comment(b, c9)
    chk("댓글을 지우면 알림도 사라진다", board.me_card(a["id"])["notify"]["count"] == 0)
    r = board_routes.notifications(ctx={"user": a})
    chk("알림 라우트", r["unseen"] == 0 and r["items"] == [])
    chk("알림 지우기 라우트", board_routes.notify_seen(ctx={"user": a})["unseen"] == 0)

    print("\n=== 내 활동 ===")
    m = board.mine(a["id"])
    chk("수: 내 글·댓글·받은 좋아요·알림", m["postCount"] >= 1 and m["commentCount"] >= 1
        and m["likes"] == 2 and m["notifyCount"] == 0 and m["unseen"] == 0, m)
    pg = board.mine_page(a["id"], "posts", 1, now=at(base + 400))
    chk("내 글 한 쪽", pg["what"] == "posts" and p1 in [x["id"] for x in pg["items"]]
        and pg["total"] == m["postCount"] and pg["size"] == board.MINE_PAGE, pg)
    row = [x for x in pg["items"] if x["id"] == p1][0]
    chk("  글마다 좋아요·댓글 수와 누르면 갈 글 번호", row["likes"] == 2 and row["comments"] >= 1
        and row["postId"] == p1, row)
    pg = board.mine_page(a["id"], "comments", 1, now=at(base + 400))
    chk("내 댓글 한 쪽 (어느 글에 달았는지와 함께)", pg["total"] == m["commentCount"]
        and pg["items"][0]["title"] == "좋아요 받을 글" and pg["items"][0]["postId"] == p1, pg["items"][:1])
    pg = board.mine_page(a["id"], "notify", 1, now=at(base + 400))
    chk("알림 한 쪽 - 본 알림은 없다", pg["total"] == 0 and pg["items"] == [] and pg["pages"] == 1, pg)
    chk("모르는 종류는 내 글로", board.mine_page(a["id"], "zzz", 1)["what"] == "posts")

    # 활동이 쌓여도 한 쪽은 다섯 개다 (마이페이지가 길어지지 않는다)
    d = mkuser("다작")
    made = [board.create(d, "free", "글 %02d" % i, "내용", now=at(base + 1000 + i * 40)) for i in range(12)]
    for i in range(7):
        board.comment(a, made[0], "남이 단 댓글 %d" % i, now=at(base + 2000 + i * 10))
    p1_ = board.mine_page(d["id"], "posts", 1)
    p3_ = board.mine_page(d["id"], "posts", 3)
    chk("한 쪽은 다섯 개, 12개면 세 쪽", len(p1_["items"]) == 5 and p1_["pages"] == 3 and p1_["total"] == 12
        and [x["title"] for x in p1_["items"]][:2] == ["글 11", "글 10"], p1_)
    chk("마지막 쪽에는 남은 것만", [x["title"] for x in p3_["items"]] == ["글 01", "글 00"], p3_["items"])
    chk("없는 쪽을 달라면 마지막 쪽", board.mine_page(d["id"], "posts", 99)["page"] == 3
        and board.mine_page(d["id"], "posts", 0)["page"] == 1)
    n1 = board.mine_page(d["id"], "notify", 1)
    n2 = board.mine_page(d["id"], "notify", 2)
    chk("알림도 쪽으로: 7개면 두 쪽, 최근 것부터", n1["pages"] == 2 and len(n1["items"]) == 5
        and len(n2["items"]) == 2 and n1["items"][0]["snippet"] == "남이 단 댓글 6"
        and n1["counts"]["unseen"] == 7, (n1["pages"], n1["items"][:1]))
    board.detail(d, made[0])
    n1 = board.mine_page(d["id"], "notify", 1)
    chk("그 글을 열면 알림 쪽에서도 사라진다", n1["total"] == 0 and n1["items"] == []
        and n1["counts"]["unseen"] == 0, n1)
    chk("라우트: /api/board/mine", board_routes.mine("COMMENTS", 1, ctx={"user": a})["what"] == "comments")

    print("\n=== 패치노트 ===")
    from common import patchnotes
    made = board.ensure_patch_posts(now=at(base + 500))
    chk("버전마다 글 하나", len(made) == len(patchnotes.NOTES) and made[0] == patchnotes.NOTES[-1]["version"]
        and made[-1] == patchnotes.NOTES[0]["version"], (len(made), made[:2], made[-2:]))
    chk("두 번 부르면 아무것도 안 올린다", board.ensure_patch_posts(now=at(base + 600)) == [])
    lst = board.listing(a, "patch", 1)
    top = lst["posts"][0]
    n_posts = sum(len(patchnotes.as_posts(n["version"])) for n in patchnotes.NOTES)
    newest = patchnotes.as_posts(patchnotes.NOTES[0]["version"])
    chk("패치노트 칸에 최신 버전이 맨 위 (나눠 올린 판은 (1) 이 위)", lst["total"] == n_posts
        and top["title"] == newest[0][1] and top["kindKr"] == "패치노트", (lst["total"], n_posts, top))
    if patchnotes.NOTES[0].get("split"):
        chk("  2.0.0 은 두 글: 'v2.0.0 업데이트 (1)' 다음 '(2)', 항목이 나뉘어 다 들어간다",
            [x["title"] for x in lst["posts"][:2]] == ["v2.0.0 업데이트 (1)", "v2.0.0 업데이트 (2)"]
            and sum(b.count("■ ") for _t, _ti, b in newest) == len(patchnotes.NOTES[0]["items"]),
            [x["title"] for x in lst["posts"][:3]])
    chk("운영자 이름으로 올라간다", top["author"] == op["username"] and top["authorAdmin"] is True)
    d = board.detail(a, top["id"])
    chk("내용은 요약과 항목들", d["body"] == newest[0][2] and "■ " in d["body"])
    ver0 = patchnotes.NOTES[0]["version"]
    if patchnotes.NOTES[0].get("extras"):
        # 같은 판 번호로 서버만 더 바꾼 것 (2.0.2 추가): 본 글 위에 따로 한 글, 날짜는 올린 때
        chk("  덧붙임 글 'v%s 업데이트 (추가)' 가 본 글 바로 위" % ver0,
            [x["title"] for x in lst["posts"][:2]] == ["v%s 업데이트 (추가)" % ver0, "v%s 업데이트" % ver0],
            [x["title"] for x in lst["posts"][:3]])
        chk("  덧붙임 글은 올린 때 날짜, 본 글은 판이 나온 때", top["createdAt"] != patchnotes.RELEASED.get(ver0)
            and lst["posts"][1]["createdAt"] == patchnotes.RELEASED.get(ver0),
            (top["createdAt"], lst["posts"][1]["createdAt"]))
        chk("  덧붙임 글에 그 항목이 다 들어간다",
            d["body"].count("■ ") == len(patchnotes.NOTES[0]["extras"][-1]["items"]), d["body"].count("■ "))
    # 바로 앞 판에 덧붙임 글('(추가)', 올린 때 날짜)이 있으면 그 아래 본 글을 본다 (2.0.3 위의 2.0.2)
    old = next(x for x in lst["posts"][len(newest):] if not x["title"].endswith(")"))
    ver = old["title"].split()[0].lstrip("v")
    chk("옛 버전은 나온 날짜로", old["createdAt"] == patchnotes.RELEASED[ver], (ver, old["createdAt"]))
    chk("'전체' 에는 안 흐른다", all(x["kind"] != "patch" for x in board.listing(a, "all", 1)["posts"]))
    chk("사람은 패치노트를 못 쓴다 (운영자도)", raises(PermissionError, board.create, op, "patch", "t", "b"))
    chk("고치거나 지울 수 없다", raises(PermissionError, board.edit, op, top["id"], "t", "b")
        and raises(PermissionError, board.remove, op, top["id"]) and d["canEdit"] is False
        and board.detail(op, top["id"])["canDelete"] is False)
    board.comment(b, top["id"], "잘 봤습니다", now=at(base + 700))
    board.like(b, top["id"])
    d = board.detail(a, top["id"])
    chk("댓글과 좋아요는 달 수 있다", d["comments"] == 1 and d["likes"] == 1)
    chk("패치노트의 댓글은 운영자에게 알리지 않는다", board.me_card(op["id"])["notify"]["count"] == 0)
    card = board.me_card(a["id"])
    chk("/api/me 에 최신 패치노트 번호", card["patch"] == top["id"] and card["notice"] > 0, card)
    chk("내 글 목록에 패치노트는 안 섞인다",
        all(x["kind"] != "patch" for x in board.mine_page(op["id"], "posts", 1)["items"])
        and board.mine(op["id"])["postCount"] == board.mine_page(op["id"], "posts", 1)["total"])
    chk("upto 로 끊어 올릴 수 있다 (새 판이 나오면 그 글만 생긴다)",
        (db.run("DELETE FROM board_post WHERE ref LIKE ?", ("patch:" + patchnotes.NOTES[0]["version"] + "%",)),
         board.ensure_patch_posts(now=at(base + 800)))[1] == [patchnotes.NOTES[0]["version"]])
    if patchnotes.NOTES[0].get("extras"):
        # 운영 서버: 본 글(patch:2.0.2)은 이미 있고 덧붙임 글만 새로 생긴다 - 본 글은 그대로
        main_ref = "patch:" + ver0
        before = db.q1("SELECT id FROM board_post WHERE ref=?", (main_ref,))["id"]
        db.run("DELETE FROM board_post WHERE ref LIKE ?", ("patch:" + ver0 + "+%",))
        made = board.ensure_patch_posts(now=at(base + 900))
        rows = db.q("SELECT ref, title FROM board_post WHERE ref LIKE ? ORDER BY id", ("patch:" + ver0 + "%",))
        chk("덧붙임 글만 지워졌으면 그것만 다시 올린다 (본 글은 그대로)",
            made == [ver0] and db.q1("SELECT id FROM board_post WHERE ref=?", (main_ref,))["id"] == before
            and [r["ref"] for r in rows] == [main_ref, main_ref + "+1"]
            and board.listing(a, "patch", 1)["posts"][0]["title"] == "v%s 업데이트 (추가)" % ver0,
            (made, [dict(r) for r in rows]))
        # 이미 올라간 덧붙임 글에 항목을 더했다 (11/01 '1줄 추가로') - 서버가 뜰 때 그 글을 고친다
        extra_ref = main_ref + "+1"
        row0 = db.q1("SELECT id, created_at, body FROM board_post WHERE ref=?", (extra_ref,))
        main0 = db.q1("SELECT body, updated_at FROM board_post WHERE ref=?", (main_ref,))
        short = row0["body"].rsplit("\n\n■ ", 1)[0]            # 마지막 항목이 없던 때의 글
        db.run("UPDATE board_post SET body=? WHERE ref=?", (short, extra_ref))
        made = board.ensure_patch_posts(now=at(base + 1000))
        row1 = db.q1("SELECT id, created_at, body, updated_at FROM board_post WHERE ref=?", (extra_ref,))
        chk("덧붙임 글에 항목을 더하면 올라간 글을 고친다 (번호 · 날짜 그대로, 새 글 없음)",
            made == [] and row1["id"] == row0["id"] and row1["created_at"] == row0["created_at"]
            and row1["body"] == row0["body"] and row1["updated_at"],
            (made, row1["id"], row0["id"], row1["body"][-60:]))
        chk("  본 글은 안 고친다", db.q1("SELECT body, updated_at FROM board_post WHERE ref=?", (main_ref,)) == main0)
        db.run("UPDATE board_post SET body='x', deleted=1 WHERE ref=?", (extra_ref,))
        board.ensure_patch_posts(now=at(base + 1100))
        chk("  지운 덧붙임 글은 그대로 둔다", db.q1("SELECT body FROM board_post WHERE ref=?", (extra_ref,))["body"] == "x")


def main():
    db.init()
    op = mkuser("나여조경석")
    a = mkuser("지우")
    b = mkuser("이슬")
    fake = mkuser("나여조경석2")

    print("=== 공지는 운영자만 ===")
    chk("운영자 판정", board.is_admin(op) and not board.is_admin(a) and not board.is_admin(fake))
    n1 = board.create(op, "notice", "시즌 3 안내", "메가진화가 열렸습니다.", now=at(0))
    chk("운영자는 공지를 쓴다", n1 > 0)
    chk("남이 공지를 쓰면 막는다", raises(PermissionError, board.create, a, "notice", "가짜 공지", "x"))
    chk("  비슷한 이름도 막는다", raises(PermissionError, board.create, fake, "notice", "가짜", "x"))
    chk("  HTTP 로는 403", status(board_routes.create, board_routes.PostIn(
        kind="notice", title="가짜", body="x"), ctx={"user": a}) == 403)

    print("\n=== 자유 글 ===")
    f1 = board.create(a, "free", "  첫   글  ", "안녕하세요\r\n\r\n\r\n\r\n\r\n반갑습니다  ", now=at(10))
    p = board.detail(a, f1, now=at(20))
    chk("제목은 한 줄로 다듬는다", p["title"] == "첫 글", repr(p["title"]))
    chk("빈 줄은 두 줄까지만", p["body"] == "안녕하세요\n\n\n반갑습니다", repr(p["body"]))
    chk("작성자가 실린다", p["author"] == "지우" and p["authorId"] == a["id"]
        and p["authorAdmin"] is False and p["mine"] is True, p)
    chk("몇 초 전인지는 서버가 센다", p["agoSec"] == 10, p["agoSec"])
    chk("빈 제목은 400", raises(ValueError, board.create, b, "free", "   ", "내용"))
    chk("빈 내용은 400", raises(ValueError, board.create, b, "free", "제목", " \n "))
    chk("긴 제목은 400", raises(ValueError, board.create, b, "free", "가" * 41, "내용"))
    chk("긴 내용은 400", raises(ValueError, board.create, b, "free", "제목", "가" * 2001))
    chk("모르는 종류는 400", raises(ValueError, board.create, b, "ad", "제목", "내용"))
    chk("없는 글은 404", status(board_routes.detail, 99999, ctx={"user": a}) == 404)

    print("\n=== 도배 ===")
    chk("30초 안에 또 쓰면 막는다", raises(PermissionError, board.create, a, "free", "둘째", "x", now=at(25)))
    f2 = board.create(a, "free", "둘째 글", "x", now=at(45))
    chk("30초 뒤에는 된다", f2 > f1)
    chk("운영자는 안 막는다", board.create(op, "notice", "공지 2", "x", now=at(1)) > 0)

    print("\n=== 목록 ===")
    for i in range(3, 6):
        board.create(op, "notice", "공지 %d" % i, "x", now=at(i))
    for i in range(20):
        board.create(b, "free", "이슬의 글 %02d" % i, "x", now=at(100 + i * 40))
    lst = board.listing(a, "all", 1, now=at(2000))
    chk("전체: 최근 공지 셋이 맨 위", [x["title"] for x in lst["pinned"]] == ["공지 5", "공지 4", "공지 3"],
        [x["title"] for x in lst["pinned"]])
    chk("  그 아래 자유 글 15개 (최신부터)", len(lst["posts"]) == 15
        and lst["posts"][0]["title"] == "이슬의 글 19" and all(x["kind"] == "free" for x in lst["posts"]),
        [x["title"] for x in lst["posts"]][:3])
    chk("  쪽 수", (lst["page"], lst["pages"], lst["total"]) == (1, 2, 22), (lst["page"], lst["pages"], lst["total"]))
    lst2 = board.listing(a, "all", 2, now=at(2000))
    chk("  둘째 쪽에 나머지 7개 + 공지는 그대로", len(lst2["posts"]) == 7 and len(lst2["pinned"]) == 3)
    chk("  쪽 번호가 넘치면 마지막 쪽", board.listing(a, "all", 99)["page"] == 2)

    print("\n=== Q&A (1.8.1) ===")
    n_all = board.listing(a, "all", 1, now=at(2000))["total"]
    n_free = board.listing(a, "free", 1, now=at(2000))["total"]
    # (이슬은 위에서 하루치 스무 개를 다 썼다 - 지우가 묻는다)
    q1 = board.create(a, "qna", "키스톤은 어디서 얻나요", "관장 8곳이라던데", now=at(2100))
    q = board.detail(b, q1, now=at(2101))
    chk("누구나 Q&A 를 쓴다", q["kind"] == "qna" and q["kindKr"] == "Q&A", (q["kind"], q["kindKr"]))
    lq = board.listing(a, "qna", 1, now=at(2200))
    chk("Q&A 목록에는 질문만", [x["id"] for x in lq["posts"]] == [q1] and lq["total"] == 1
        and lq["pinned"] == [], (lq["total"], [x["id"] for x in lq["posts"]]))
    chk("자유 목록에는 안 나온다", board.listing(a, "free", 1, now=at(2200))["total"] == n_free)
    la = board.listing(a, "all", 1, now=at(2200))
    chk("전체에는 자유 글과 함께 흐른다 (최신이 맨 위)", la["total"] == n_all + 1
        and la["posts"][0]["id"] == q1 and all(x["kind"] != "notice" for x in la["posts"]),
        (la["total"], n_all, la["posts"][0]["id"]))
    chk("  공지는 여전히 맨 위에 따로", len(la["pinned"]) == 3 and all(x["kind"] == "notice"
                                                         for x in la["pinned"]))
    c1 = board.comment(b, q1, "관장 8곳을 깨면 받아요", now=at(2300))
    chk("Q&A 에도 댓글·답글이 달린다", board.detail(a, q1, now=at(2301))["comments"] == 1 and c1)
    board.remove(a, q1)
    chk("지우면 목록에서 빠진다", board.listing(a, "qna", 1, now=at(2400))["total"] == 0
        and board.listing(a, "all", 1, now=at(2400))["total"] == n_all)

    print("\n=== 공략 (시즌 7, 게시판 #1053) ===")
    g1 = board.create(a, "guide", "처음 하는 분께", "풀숲 · 관장 순서로", now=at(2450))
    g = board.detail(b, g1, now=at(2451))
    chk("누구나 공략을 쓴다 · 꼬리표 '공략'", g["kind"] == "guide" and g["kindKr"] == "공략" and not g["private"],
        (g["kind"], g["kindKr"], g.get("private")))
    lg = board.listing(b, "guide", 1, now=at(2460))
    chk("공략 목록에는 공략만", [x["id"] for x in lg["posts"]] == [g1] and lg["total"] == 1, lg["total"])
    la = board.listing(b, "all", 1, now=at(2460))
    chk("전체에도 흐른다 (옛 앱은 공략 탭이 없어도 전체에서 본다)", la["posts"][0]["id"] == g1
        and la["total"] == n_all + 1, (la["total"], n_all))
    chk("자유 · Q&A 목록에는 안 나온다", board.listing(a, "free", 1, now=at(2460))["total"] == n_free
        and board.listing(a, "qna", 1, now=at(2460))["total"] == 0)
    board.remove(a, g1)
    try:
        board.create(b, "잡담", "x", "y", now=at(2500))
        chk("모르는 종류는 거절", False)
    except ValueError:
        chk("모르는 종류는 거절", True)
    ln = board.listing(a, "notice", 1)
    chk("공지만: 다섯 개, 붙박이는 없다", len(ln["posts"]) == 5 and ln["pinned"] == []
        and all(x["kind"] == "notice" for x in ln["posts"]))
    chk("공지 글쓴이에 운영자 표시", all(x["authorAdmin"] for x in ln["posts"]))
    chk("운영자만 공지를 쓸 수 있다고 알려 준다",
        board.listing(op)["canNotice"] is True and lst["canNotice"] is False)
    chk("글자 수 한도를 같이 준다 (버전 2: 이미지 장수 · 크기도)", lst["limits"] == {
        "title": 40, "body": 2000, "comment": 300, "search": 30, "images": 4, "imageBytes": 8 * 1024 * 1024},
        lst["limits"])

    print("\n=== 댓글과 답글 ===")
    c1 = board.comment(b, f1, "첫 댓글", now=at(3000))
    c2 = board.comment(a, f1, "답글입니다", parent=c1, now=at(3010))
    c3 = board.comment(op, f1, "답글의 답글", parent=c2, now=at(3020))
    c4 = board.comment(a, f1, "둘째 댓글", now=at(3030))
    p = board.detail(b, f1, now=at(3100))
    cl = p["commentList"]
    chk("댓글 둘, 첫 댓글에 답글 둘", [c["id"] for c in cl] == [c1, c4]
        and [r["id"] for r in cl[0]["replies"]] == [c2, c3], cl)
    chk("답글의 답글은 같은 댓글 아래로 (한 단계)", cl[0]["replies"][1]["body"] == "답글의 답글")
    chk("댓글마다 작성자", cl[0]["author"] == "이슬" and cl[0]["replies"][0]["author"] == "지우"
        and cl[0]["replies"][1]["authorAdmin"] is True, cl[0])
    chk("내 댓글에만 mine", cl[0]["mine"] is True and cl[1]["mine"] is False)
    chk("목록의 댓글 수", [x for x in board.listing(a, "free", 2)["posts"] if x["id"] == f1][0]["comments"] == 4)
    chk("5초 안에 또 달면 막는다", raises(PermissionError, board.comment, a, f1, "또", now=at(3032)))
    chk("빈 댓글은 400", raises(ValueError, board.comment, b, f1, "  "))
    chk("긴 댓글은 400", raises(ValueError, board.comment, b, f1, "가" * 301))
    chk("다른 글의 댓글에는 답글을 못 단다", raises(LookupError, board.comment, b, f2, "x", parent=c1, now=at(3200)))

    print("\n=== 칭호 ===")
    season.grant(a["id"], "title", "s2_super", 2)
    p = board.detail(b, f1, now=at(3300))
    chk("칭호를 단 사람은 칭호가 같이 실린다", p["authorTitle"] == "시즌 2 슈퍼볼", p["authorTitle"])

    print("\n=== 지우기 ===")
    chk("남의 댓글은 못 지운다", raises(PermissionError, board.remove_comment, a, c1))
    board.remove_comment(b, c1)
    cl = board.detail(a, f1, now=at(3400))["commentList"]
    chk("답글이 달린 댓글은 자리를 남긴다 (내용·이름은 가린다)",
        cl[0]["deleted"] and cl[0]["body"] == "" and cl[0]["author"] == "" and len(cl[0]["replies"]) == 2, cl[0])
    board.remove_comment(op, c4)
    cl = board.detail(a, f1, now=at(3400))["commentList"]
    chk("운영자는 남의 댓글을 지운다. 답글 없는 댓글은 사라진다", [c["id"] for c in cl] == [c1], [c["id"] for c in cl])
    chk("이미 지운 댓글은 404", raises(LookupError, board.remove_comment, op, c4))
    chk("남의 글은 못 지운다", raises(PermissionError, board.remove, b, f1))
    chk("남의 글은 못 고친다", raises(PermissionError, board.edit, b, f1, "x", "y"))
    board.edit(a, f1, "고친 제목", "고친 내용", now=at(3500))
    p = board.detail(a, f1)
    chk("내 글은 고친다 (고쳤다는 표시)", p["title"] == "고친 제목" and p["edited"] is True)
    board.remove(a, f2)
    chk("내 글은 지운다 - 목록에서 빠지고 404", status(board_routes.detail, f2, ctx={"user": a}) == 404
        and f2 not in [x["id"] for x in board.listing(a, "free", 1)["posts"]])
    board.remove(op, f1)
    chk("운영자는 남의 글을 지운다", raises(LookupError, board.detail, a, f1))
    chk("지운 글에는 댓글을 못 단다", raises(LookupError, board.comment, b, f1, "x", now=at(9000)))

    print("\n=== 새 공지 알림 ===")
    latest = max(r["id"] for r in db.q("SELECT id FROM board_post WHERE kind='notice' AND deleted=0"))
    chk("/api/me 용: 가장 최근 공지 번호", board.me_card()["notice"] == latest, board.me_card())

    print("\n=== 라우트 ===")
    r = board_routes.create(board_routes.PostIn(kind="FREE", title="라우트 글", body="내용"), ctx={"user": fake})
    chk("쓰면 그 글을 돌려준다 (종류는 대소문자 무관)", r["title"] == "라우트 글" and r["kind"] == "free")
    # 앞에서 댓글을 단 적이 없는 사람으로 (앞의 댓글들은 꾸민 시각이라 도배 판정에 걸린다)
    r = board_routes.comment(r["id"], board_routes.CommentIn(body="댓글"), ctx={"user": fake})
    chk("댓글을 달면 글 전체를 돌려준다", len(r["commentList"]) == 1 and r["comments"] == 1)
    chk("목록 라우트", board_routes.listing("all", 1, ctx={"user": a})["total"] >= 1)

    t_190(op, a, b)
    t_admins(op, a, fake)
    t_ask(op, a, b)
    t_save(op)

    print("\n%d개 통과, %d개 실패" % (OK, FAIL))
    return 1 if FAIL else 0


def t_admins(op, a, fake):
    """운영자를 여럿 둔다 (POKET_BOARD_ADMINS 에 닉네임을 쉼표로 적는다)."""
    import subprocess
    print("\n=== 운영자를 여럿 두기 ===")
    env = dict(os.environ, POKET_BOARD_ADMINS=" 나여조경석 , 지우 ,, ")
    out = subprocess.run([sys.executable, "-c", "from app import config; print('|'.join(config.BOARD_ADMINS))"],
                         cwd=HERE, env=env, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    chk("쉼표로 나눠 적는다 (빈칸·빈 칸은 버린다)", out == "나여조경석|지우", out)
    env.pop("POKET_BOARD_ADMINS")
    out = subprocess.run([sys.executable, "-c", "from app import config; print('|'.join(config.BOARD_ADMINS))"],
                         cwd=HERE, env=env, capture_output=True, text=True, encoding="utf-8").stdout.strip()
    chk("안 적으면 기본값 하나", out == "나여조경석", out)

    near = mkuser("한지우")
    real = config.BOARD_ADMINS
    config.BOARD_ADMINS = ("나여조경석", "지우")
    try:
        chk("목록에 든 닉네임은 운영자다 (이름이 정확히 같아야 한다 - '한지우' 는 아니다)",
            board.is_admin(op) and board.is_admin(a) and not board.is_admin(near) and not board.is_admin(fake))
        n = board.create(a, "notice", "둘째 운영자의 공지", "안녕하세요.")
        chk("둘째 운영자도 공지를 쓴다", n > 0 and raises(PermissionError, board.create, near, "notice", "가짜", "x"))
        p = board.detail(near, n)
        chk("  글 옆에 '운영자' 표시가 붙는다", p["authorAdmin"] is True and p["author"] == "지우", p.get("authorAdmin"))
        c1 = board.comment(near, n, "남의 댓글")
        board.remove_comment(a, c1)
        chk("  남의 댓글을 지울 수 있다", not [c for c in board.detail(a, n)["commentList"] if c["id"] == c1
                                           and not c.get("deleted")])
        for i in range(3):
            board.create(a, "free", "연달아 %d" % i, "x")
        chk("  운영자는 연달아 써도 막히지 않는다", True)
        from app import deps, mypage
        chk("  마이페이지에도 운영자 표시", mypage.build(a, deps.dex())["user"]["admin"] is True
            and mypage.build(near, deps.dex())["user"]["admin"] is False)
        chk("패치노트 글은 맨 앞 운영자의 이름으로 올라간다",
            set(r["author"] for r in db.q("SELECT author FROM board_post WHERE kind='patch'")) <= {"나여조경석"})
    finally:
        config.BOARD_ADMINS = real
    chk("목록에서 빼면 다시 보통 사람이다", not board.is_admin(a)
        and raises(PermissionError, board.create, a, "notice", "가짜 공지", "x"))


def t_save(op):
    """글 저장 (2026-12-02, 게시판 #1099): 남의 글도 저장해 두고 '저장' 칸에서 저장한 차례대로 본다."""
    print("\n=== 저장한 글 (#1099) ===")
    a, b = mkuser("저장하는토리"), mkuser("글쓰는도토리")
    day = 86400 * 9
    p1 = board.create(b, "guide", "공략 하나", "처음 하는 법", now=at(day))
    p2 = board.create(b, "free", "자유 둘", "아무 말", now=at(day + 40))
    p3 = board.create(b, "qna", "질문 셋", "물어봅니다", now=at(day + 80))
    mine_ask = board.create(a, "ask", "내 문의", "문의합니다", now=at(day + 120))
    their_ask = board.create(b, "ask", "남의 문의", "비밀", now=at(day + 160))

    def saved(user, q=None):
        return [x["id"] for x in board.listing(user, "saved", 1, now=at(day + 900), q=q)["posts"]]
    chk("처음에는 저장한 글이 없다", saved(a) == [] and board.listing(a, "saved", 1)["kind"] == "saved")
    chk("남의 글을 저장한다", board.save(a, p2, now=at(day + 200)) is True)
    board.save(a, p1, now=at(day + 300))
    board.save(a, p3, now=at(day + 250))
    chk("'저장' 칸: 저장한 차례대로 (나중에 저장한 것이 위)", saved(a) == [p1, p3, p2], saved(a))
    chk("  글 줄에 saved 가 실린다", all(x["saved"] for x in board.listing(a, "saved", 1)["posts"]))
    chk("  남의 저장은 섞이지 않는다", saved(b) == [] and not board.detail(b, p1)["saved"])
    chk("글을 열면 saved", board.detail(a, p1)["saved"] is True and board.detail(a, mine_ask)["saved"] is False)
    chk("목록의 다른 칸에도 saved 가 실린다", any(x["id"] == p1 and x["saved"]
                                             for x in board.listing(a, "guide", 1)["posts"]))
    chk("다시 누르면 푼다", board.save(a, p3) is False and saved(a) == [p1, p2], saved(a))
    chk("내 문의/건의도 저장된다", board.save(a, mine_ask, now=at(day + 400)) is True and saved(a)[0] == mine_ask)
    chk("남의 문의/건의는 저장할 수 없다 (없는 글처럼)", raises(LookupError, board.save, a, their_ask))
    chk("없는 글도 404", raises(LookupError, board.save, a, 999999))
    chk("찾기도 저장한 글 안에서", saved(a, "공략") == [p1], saved(a, "공략"))
    board.remove(b, p2)
    chk("지워진 글은 '저장' 칸에서 빠진다", p2 not in saved(a), saved(a))
    # 라우트: 누르면 글 하나를 돌려준다 (좋아요와 같은 꼴)
    r = board_routes.save(p3, {"user": a})
    chk("POST /api/board/{id}/save 는 글을 돌려준다 (saved=True)", r["id"] == p3 and r["saved"] is True, r.get("saved"))
    chk("  남의 문의/건의는 404", status(board_routes.save, their_ask, {"user": a}) == 404)
    old_max = board.SAVE_MAX
    board.SAVE_MAX = len(saved(a))                  # 지금 저장한 수 (지워진 글은 세지 않는다)
    try:
        p4 = board.create(b, "free", "넷째", "더", now=at(day + 500))
        chk("꽉 차면 더 저장하지 못한다 (400)", status(board_routes.save, p4, {"user": a}) == 400)
        chk("  꽉 차도 풀기는 된다", board.save(a, p1) is False)
        chk("  지워진 글의 저장은 세지 않는다 (볼 수 없어 풀 수도 없다)", board.save(a, p4) is True)
    finally:
        board.SAVE_MAX = old_max


def t_ask(op, a, b):
    """문의/건의 (2.1.0): 운영진은 다, 쓴 사람은 자기 것만. 남에게는 없는 글처럼."""
    print("\n=== 문의/건의 (운영진과 쓴 사람만) ===")
    a, b = mkuser("문의하는웅이"), mkuser("건의하는피카")   # 앞의 검사가 지금 시각으로 쓴 글이 있어 도배에 걸린다
    day = 86400 * 5
    ib = board.create(b, "ask", "도감 버그 문의", "파이리가 안 보여요 무지개", now=at(day))
    ia = board.create(a, "ask", "건의합니다", "무지개 배경 넣어 주세요", now=at(day + 40))
    fr = board.create(a, "free", "자유 무지개", "같은 말이 든 자유 글", now=at(day + 80))

    def ids(user, kind, q=None):
        return [x["id"] for x in board.listing(user, kind, 1, now=at(day + 100), q=q)["posts"]]
    chk("쓴 사람은 문의/건의 칸에서 자기 글만", ids(b, "ask") == [ib] and ids(a, "ask") == [ia],
        (ids(b, "ask"), ids(a, "ask")))
    chk("운영진은 다 본다", set(ids(op, "ask")) >= {ia, ib}, ids(op, "ask"))
    lst = board.listing(b, "ask", 1)
    chk("  쪽 수 · 전체 수도 내 것만 센다", lst["total"] == 1 and lst["pages"] == 1, lst["total"])
    chk("'전체' 에는 안 흐른다 (운영진에게도)", ia not in ids(op, "all") and ib not in ids(b, "all"))
    found = ids(b, "all", "무지개")
    chk("찾기: 남의 문의/건의는 안 걸린다 (내 것 · 자유 글은 걸린다)", ia not in found and {ib, fr} <= set(found),
        (found, ia, ib, fr))
    chk("  운영진의 찾기에는 다 걸린다", {ia, ib, fr} <= set(ids(op, "all", "무지개")))
    chk("  문의/건의 칸에서 찾아도 내 것만", ids(b, "ask", "무지개") == [ib])
    chk("남은 글을 못 연다 (없는 글처럼 404)", raises(LookupError, board.detail, a, ib)
        and status(board_routes.detail, ib, ctx={"user": a}) == 404)
    p = board.detail(b, ib)
    chk("쓴 사람은 연다 · 비공개 표시", p["id"] == ib and p["private"] is True and p["kindKr"] == "문의/건의", p)
    chk("운영진도 연다", board.detail(op, ib)["id"] == ib)
    chk("남은 댓글 · 좋아요를 못 단다", raises(LookupError, board.comment, a, ib, "엿보기", now=at(day + 200))
        and raises(LookupError, board.like, a, ib))
    chk("남이 고치기 · 지우기를 해 봐도 403 이 아니라 404 (있다는 것도 모르게)",
        raises(LookupError, board.edit, a, ib, "x", "y") and raises(LookupError, board.remove, a, ib)
        and status(board_routes.remove, ib, ctx={"user": a}) == 404)
    board.comment(op, ib, "확인했습니다. 다음 판에 고칠게요.", now=at(day + 210))
    chk("운영진 답글은 쓴 사람에게 알림", any(n["postId"] == ib for n in board.notifications(b["id"])["items"]),
        board.notifications(b["id"]))
    board.comment(b, ib, "감사합니다", now=at(day + 220))
    chk("쓴 사람은 댓글을 이어 단다", board.detail(b, ib)["comments"] == 2)
    chk("자유 글은 그대로 누구나", board.detail(b, fr)["private"] is False)
    cur = db.run("INSERT INTO board_image (user_id, post_id, pos, fmt, w, h, bytes, created_at)"
                 " VALUES (?,?,0,'png',4,4,10,'')", (b["id"], ib))
    iid = cur.lastrowid
    chk("붙은 그림도 남은 못 본다", raises(LookupError, board.image_file, a, iid) == "없는 이미지입니다.",
        raises(LookupError, board.image_file, a, iid))
    chk("  쓴 사람 · 운영진은 볼 수 있다 (여기선 파일이 없다는 데까지 간다)",
        raises(LookupError, board.image_file, b, iid) == "이미지 파일이 없습니다."
        and raises(LookupError, board.image_file, op, iid) == "이미지 파일이 없습니다.",
        (raises(LookupError, board.image_file, b, iid), raises(Exception, board.image_file, op, iid)))
    chk("내 활동 수에 내 문의/건의도 든다", board.mine(b["id"])["postCount"] >= 1
        and ib in [x["id"] for x in board.mine_page(b["id"], "posts", 1)["items"]])
    print("\n=== 종류는 꼭 고른다 ===")
    chk("종류 없이 쓰면 400 ('골라 주세요')", "골라" in str(raises(ValueError, board.create, b, "", "제목", "내용")))
    chk("  HTTP 로 종류를 안 보내도 400 (예전엔 자유)", status(board_routes.create, board_routes.PostIn(
        title="종류 없음", body="x"), ctx={"user": b}) == 400)
    chk("  모르는 종류도 400", raises(ValueError, board.create, b, "secret", "제목", "내용"))


if __name__ == "__main__":
    sys.exit(main())
