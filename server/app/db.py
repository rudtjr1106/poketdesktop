# -*- coding: utf-8 -*-
"""저장소. 스키마 생성과 조회/갱신 헬퍼.

두 가지를 쓸 수 있다.

    SQLite 파일   그냥 로컬 파일. 개발할 때와 도커로 직접 띄울 때.
    Turso(libSQL) POKET_TURSO_URL 이 있으면 그쪽으로 붙는다.

Render 같은 곳은 재시작하면 디스크가 날아가서 SQLite 파일을 못 쓴다.
그래서 Turso 를 쓸 수 있게 해뒀다.

libSQL 은 SQLite 와 SQL 은 같지만 **행을 튜플로 돌려준다.** 우리 코드는
r["species"] 처럼 컬럼 이름으로 꺼내는 곳이 백 군데가 넘어서, 여기서
dict 로 감싸 준다. 그래야 나머지 코드를 한 줄도 안 고쳐도 된다.
(rowcount 는 libSQL 에서도 제대로 나온다 — 돈·가방을 깎을 때 이걸로
성공 여부를 판단하므로 미리 확인해 뒀다.)
"""
import json
import os
import sqlite3
import sys
import threading
import time

from common import tint as TINT

from . import config

_local = threading.local()


class Row(dict):
    """sqlite3.Row 처럼 쓸 수 있는 dict.

    r["col"] 과 "col" in r.keys() 둘 다 되어야 한다.
    (row_to_mon 이 옛 DB 행에 새 컬럼이 있는지 keys() 로 확인한다)
    """

    __slots__ = ()


def _wrap_one(cur, row):
    if row is None or cur.description is None:
        return row
    return Row(zip([d[0] for d in cur.description], row))


def _wrap_all(cur, rows):
    if not rows or cur.description is None:
        return rows or []
    cols = [d[0] for d in cur.description]
    return [Row(zip(cols, r)) for r in rows]

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    username    TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pw_hash     BLOB NOT NULL,
    pw_salt     BLOB NOT NULL,
    pw_iter     INTEGER NOT NULL,
    balls       INTEGER NOT NULL DEFAULT 10,
    money       INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    last_login  TEXT,
    last_ip     TEXT,
    -- 달고 있는 칭호와 명패 (season.TITLES / FRAMES 의 열쇠). 없으면 NULL.
    title       TEXT,
    frame       TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash  TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ip          TEXT NOT NULL,
    ip_real     INTEGER NOT NULL DEFAULT 0,
    device      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS pokemon (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    species        TEXT NOT NULL,
    nickname       TEXT,
    level          INTEGER NOT NULL,
    exp            INTEGER NOT NULL,
    nature         TEXT NOT NULL,
    ability        TEXT,
    hidden_ability INTEGER NOT NULL DEFAULT 0,
    gender         TEXT NOT NULL DEFAULT 'N',
    shiny          INTEGER NOT NULL DEFAULT 0,
    happiness      INTEGER NOT NULL DEFAULT 70,
    ivs            TEXT NOT NULL,
    evs            TEXT NOT NULL,
    moves          TEXT NOT NULL,
    on_desktop     INTEGER NOT NULL DEFAULT 0,
    slot           INTEGER,
    met_level      INTEGER NOT NULL,
    caught_at      TEXT NOT NULL,
    -- 하이퍼트레이닝. 개체값 자체는 그대로 두고 "이 능력은 31로 쳐준다" 는
    -- 표시만 남긴다. 본가도 실제 개체값은 안 바꾼다.
    hyper          TEXT NOT NULL DEFAULT '{}',
    -- 변함없는돌을 쥐여준 것과 같은 상태. 레벨업 진화를 멈춘다.
    no_evolve      INTEGER NOT NULL DEFAULT 0,
    -- 럭셔리볼로 잡았나. 친밀도가 두 배로 오른다(본가와 같다).
    -- 럭셔리볼은 그동안 happinessRate 를 돌려주기만 하고 읽는 쪽이
    -- 없어서 아무 일도 안 하고 있었다.
    luxury         INTEGER NOT NULL DEFAULT 0,
    -- 이로치 포켓몬이 고른 색 (1.8.0, common/tint). NULL 이면 이로치 색 그대로.
    tint           TEXT
);
CREATE INDEX IF NOT EXISTS idx_pokemon_user ON pokemon(user_id);
-- 바탕화면 포켓몬 · 마릿수 세기 (/api/pokemon/desktop · /api/me 가 1분마다). 예전에는 그 사람의 포켓몬 줄을 모두 읽고
-- 거르느라 많이 가진 사람은 한 번에 15ms 였다 (11/23 부하 줄이기 - 0.07ms · 마릿수는 색인만 읽는다)
CREATE INDEX IF NOT EXISTS idx_pokemon_desk ON pokemon(user_id, on_desktop, slot);
-- 랭크 상대 고르기의 '바탕화면 포켓몬 전부' (pvp._all_teams). 예전엔 포켓몬 10만 줄을 다 읽었다 - 152ms -> 50ms (11/23)
CREATE INDEX IF NOT EXISTS idx_pokemon_desk_all ON pokemon(on_desktop, user_id, slot, id, species, level);

-- 도감 업적 (시즌 3). 받은 것만 적는다. seen 은 화면이 알렸는가.
CREATE TABLE IF NOT EXISTS achievement (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key      TEXT NOT NULL,
    got_at   TEXT NOT NULL,
    seen     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, key)
);

-- 사람마다 세는 값 (이로치 수, 숨은 업적 표시 같은 것). seen 에 없는 것.
CREATE TABLE IF NOT EXISTS user_stat (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key      TEXT NOT NULL,
    n        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, key)
);

-- 메가진화 유대 미션 (시즌 3). 개체 하나에 하나. 다 채우면 done_at,
-- 스톤을 받으면 stone. 포켓몬을 놓아주면 같이 지워진다.
CREATE TABLE IF NOT EXISTS bond (
    pokemon_id  INTEGER PRIMARY KEY REFERENCES pokemon(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    species     TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    gym         INTEGER NOT NULL DEFAULT 0,
    kos         INTEGER NOT NULL DEFAULT 0,
    wild        INTEGER NOT NULL DEFAULT 0,
    done_at     TEXT,
    stone       TEXT,
    -- 받은 스톤을 알렸나. 스톤이 하나뿐인 종은 미션을 채우는 순간 서버가
    -- 저절로 주므로(배틀·잡기 도중) 다음 동기화 때 창으로 알린다.
    seen        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_bond_user ON bond(user_id);

-- 게시판 (1.8.0). 공지(notice)는 운영자만, 자유(free)는 누구나.
-- 지우면 줄을 없애지 않고 deleted 로 표시만 한다 (board.py).
CREATE TABLE IF NOT EXISTS board_post (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    author      TEXT NOT NULL,          -- 쓸 때의 닉네임
    title       TEXT NOT NULL,
    body        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT,
    deleted     INTEGER NOT NULL DEFAULT 0,
    -- 서버가 스스로 올린 글의 열쇠 (1.9.0). 패치노트는 'patch:1.9.0' -
    -- 같은 버전을 두 번 올리지 않으려고 본다. 사람이 쓴 글은 NULL.
    ref         TEXT
);
CREATE INDEX IF NOT EXISTS idx_board_post_kind ON board_post(kind, deleted, id);
CREATE INDEX IF NOT EXISTS idx_board_post_user ON board_post(user_id, created_at);

-- 댓글. parent_id 가 있으면 그 댓글에 단 답글이다 (한 단계까지).
CREATE TABLE IF NOT EXISTS board_comment (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id     INTEGER NOT NULL REFERENCES board_post(id) ON DELETE CASCADE,
    parent_id   INTEGER REFERENCES board_comment(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    author      TEXT NOT NULL,
    body        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    deleted     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_board_comment_post ON board_comment(post_id, id);
CREATE INDEX IF NOT EXISTS idx_board_comment_user ON board_comment(user_id, created_at);

-- 좋아요 (1.9.0). 글 하나에 한 사람이 한 번. 다시 누르면 줄을 지운다.
-- 게시판 이미지 (버전 2). 그림은 파일(config.BOARD_IMG_DIR/<id>.<fmt>)이고 여기는 그 목록이다.
-- 먼저 올리고(post_id NULL) 글을 쓸 때 붙인다. 하루 넘게 안 붙은 것은 치운다 (board._sweep_images).
CREATE TABLE IF NOT EXISTS board_image (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    post_id     INTEGER,                    -- 붙은 글 (아직 안 붙었으면 NULL)
    pos         INTEGER NOT NULL DEFAULT 0, -- 글 안의 차례
    fmt         TEXT NOT NULL,              -- png / jpg / gif
    w           INTEGER NOT NULL,
    h           INTEGER NOT NULL,
    bytes       INTEGER NOT NULL,
    frames      INTEGER NOT NULL DEFAULT 1, -- 움직이는 GIF 면 프레임 수
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_board_image_post ON board_image(post_id, pos);
CREATE INDEX IF NOT EXISTS idx_board_image_user ON board_image(user_id, created_at);
-- 이미지 올리기 시도 (하루 한도를 센다). 그림을 풀기 **전에** 적는다 - 실패한 것 · 나중에 지운 것도 센다.
CREATE TABLE IF NOT EXISTS board_upload (
    user_id     INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_board_upload_user ON board_upload(user_id, created_at);
CREATE TABLE IF NOT EXISTS board_like (
    post_id     INTEGER NOT NULL REFERENCES board_post(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (post_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_board_like_user ON board_like(user_id);
-- 저장한 글 (2026-12-02, 게시판 #1099). 남의 글도 나중에 다시 보려고 표시해 둔다 - 좋아요와 같은 꼴이지만 남에게
-- 세어 보이지 않는다 (내 '저장' 칸에만 모인다). 다시 누르면 지운다.
CREATE TABLE IF NOT EXISTS board_save (
    post_id     INTEGER NOT NULL REFERENCES board_post(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (post_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_board_save_user ON board_save(user_id, created_at);

-- 게시판 알림 (1.9.0). 내 글에 댓글이 달렸거나(comment) 내 댓글에 답글이
-- 달렸을 때(reply) 받는 사람 앞으로 한 줄. **그 글을 열어 보면 줄을 지운다** -
-- 본 알림은 쌓아 두지 않는다 (seen 칸은 늘 0 이다. 처음 만들 때의 흔적).
CREATE TABLE IF NOT EXISTS board_notify (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    post_id     INTEGER NOT NULL REFERENCES board_post(id) ON DELETE CASCADE,
    comment_id  INTEGER NOT NULL REFERENCES board_comment(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,          -- comment / reply
    actor       TEXT NOT NULL,          -- 쓴 사람의 그때 닉네임
    created_at  TEXT NOT NULL,
    seen        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_board_notify_user ON board_notify(user_id, seen, id);

-- PC 박스 이름. 안 바꾼 박스는 여기 줄이 없다 (기본 이름은 클라가 짓는다).
CREATE TABLE IF NOT EXISTS box_name (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    no       INTEGER NOT NULL,
    name     TEXT NOT NULL,
    PRIMARY KEY (user_id, no)
);

-- 아직 내 것이 아닌, 바탕화면에 나타난 야생 개체
CREATE TABLE IF NOT EXISTS wild (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    state       TEXT NOT NULL,          -- grass(풀숲) / revealed(모습을 드러냄)
    species     TEXT NOT NULL,
    data        TEXT NOT NULL,
    throws      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wild_user ON wild(user_id);

-- 진행 중인 야생 배틀. 판정은 전부 서버가 한다.
CREATE TABLE IF NOT EXISTS battle (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    wild_id     INTEGER NOT NULL,
    mine_id     INTEGER NOT NULL,
    state       TEXT NOT NULL,          -- active / done
    result      TEXT,                   -- won / lost / fled / caught
    turn        INTEGER NOT NULL DEFAULT 0,
    me          TEXT NOT NULL,          -- json (hp, pp, status, stages)
    foe         TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_battle_user ON battle(user_id);

CREATE TABLE IF NOT EXISTS wild_state (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    next_at     TEXT,
    encounters  INTEGER NOT NULL DEFAULT 0,
    caught      INTEGER NOT NULL DEFAULT 0,
    fled        INTEGER NOT NULL DEFAULT 0,
    battles     INTEGER NOT NULL DEFAULT 0,
    wins        INTEGER NOT NULL DEFAULT 0,
    -- 친밀도를 어디까지 쳐줬는지. 이 시각부터 지금까지 흐른 만큼만 준다.
    -- **앞으로만 간다.** 그래서 폴링을 아무리 자주 해도 벽시계보다 빨리
    -- 오를 수 없다 - 걸은 시간을 클라이언트가 말하게 두면 얼마든지
    -- 부풀릴 수 있는데, 서버가 아는 시각으로만 계산하면 그 여지가 없다.
    walk_at     TEXT
);

-- 로그인 실패 기록.
-- 예전에는 프로세스 메모리에 뒀는데, 무료 호스팅은 하루에도 몇 번씩
-- 재시작해서 그때마다 카운터가 지워졌다. 비밀번호가 숫자 4자리(만 가지)라
-- 시도 제한이 사실상 유일한 방어선인데 그게 계속 풀리면 안 된다.
CREATE TABLE IF NOT EXISTS login_fail (
    key    TEXT NOT NULL,
    at     REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_login_fail ON login_fail(key, at);

CREATE TABLE IF NOT EXISTS bag (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item     TEXT NOT NULL,
    count    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, item)
);

-- 운영자가 주는 선물. **가방을 직접 고치지 않고 여기 한 줄을 넣는다.**
--
-- 가방을 직접 늘리면 유저는 그게 늘어난 줄을 모른다. 드랍·판매·배틀
-- 보상으로도 가방은 늘어나므로, 서버가 "이건 선물이다" 를 구분할 방법이
-- 없기 때문이다. 여기 넣으면 서버가 지급하면서 알려 줄 수 있다.
--
-- claimed_at 이 NULL 이면 아직 안 받은 것이다. /api/me 가 지급하면서
-- 그 자리에서 시각을 찍는다 - 90초마다 오는 요청이라 두 번 주면 안 된다.
CREATE TABLE IF NOT EXISTS gift (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL,          -- item / money / balls
    item_id    TEXT,                   -- kind=item 일 때만
    count      INTEGER NOT NULL DEFAULT 1,
    title      TEXT,
    message    TEXT,
    created_at TEXT NOT NULL,
    claimed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_gift_user ON gift(user_id, claimed_at);

-- 꾸미기 (버전 2, deco.py · common/deco.py). 가진 장식 · 효과. deco 는 common.deco.DECOS 의 열쇠이거나
-- 'pick_join'(참가 묶음 선택권 - 이것만 count 가 쌓인다). 포켓몬이 쓰고 있는 것은 pokemon.deco (JSON {칸: 열쇠}).
CREATE TABLE IF NOT EXISTS deco_owned (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    deco       TEXT NOT NULL,
    count      INTEGER NOT NULL DEFAULT 1,
    season     INTEGER NOT NULL DEFAULT 0,      -- 받은 시즌 (길드전 보상)
    got_at     TEXT NOT NULL,
    PRIMARY KEY (user_id, deco)
);

-- 기술머신은 개수가 없다. 한 번 얻으면 계속 쓰고, 팔지도 사지도 못한다.
-- 그래서 가방(bag)에 안 넣는다 - 거기는 개수를 세는 곳이다.
-- seen (1.11.0): 가방에서 확인했는지. 0 이면 '새 기술머신' 이라 노란 점이 찍힌다.
CREATE TABLE IF NOT EXISTS tm_owned (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    no       INTEGER NOT NULL,
    got_at   TEXT NOT NULL,
    seen     INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (user_id, no)
);

-- 친구 집에 놀러 가서 둔 보따리 (1.11.0, visit.py). 손님이 '여기에 두기' 를 하면 open 으로 생기고 손님
-- 가방에서 빠진다. 주인이 누르면 taken (주인 가방으로), 안 받은 채 끝나거나 서버를 다시 켜면 returned
-- (손님에게 돌려준다). 받는 사람은 하루(KST)에 RECEIVE_PER_DAY 번까지 - open·taken 으로 센다
-- (부계정으로 돈·도구를 몰아주는 길이 되지 않게).
CREATE TABLE IF NOT EXISTS visit_bundle (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    giver_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    items       TEXT NOT NULL,          -- JSON [{id, kr, count}]
    count       INTEGER NOT NULL,       -- 모두 몇 개
    day         TEXT NOT NULL,          -- KST 날짜
    state       TEXT NOT NULL,          -- open / taken / returned
    at          TEXT NOT NULL,
    done_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_visit_bundle_g ON visit_bundle(giver_id, day);
CREATE INDEX IF NOT EXISTS idx_visit_bundle_r ON visit_bundle(receiver_id, day);
CREATE INDEX IF NOT EXISTS idx_visit_bundle_s ON visit_bundle(state);

-- 관장 도전 한 판. 턴마다 TrainerBattle.dump() 를 data 에 통째로 쓴다.
-- rev 는 같은 턴이 두 번 들어오는 것(창을 두 개 띄웠거나 요청이 겹친 것)을
-- 막는다 - UPDATE ... WHERE rev=? 가 0줄이면 누가 먼저 썼다는 뜻이다.
CREATE TABLE IF NOT EXISTS gym_battle (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    region      TEXT NOT NULL,          -- 시군구 코드
    trainer     TEXT NOT NULL,          -- gyms.json 의 트레이너 id
    state       TEXT NOT NULL,          -- active / done
    result      TEXT,                   -- won / lost / draw / forfeit / expired
    turn        INTEGER NOT NULL DEFAULT 0,
    rev         INTEGER NOT NULL DEFAULT 0,
    data        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gym_battle_user ON gym_battle(user_id, state);
-- 길드전 판 만료 (guild_war.expire 의 UPDATE ... WHERE state='active' AND region LIKE ...). 예전엔 표 전체 55ms -> 0.05ms (11/23)
CREATE INDEX IF NOT EXISTS idx_gym_battle_active ON gym_battle(region) WHERE state='active';

-- 악당 출현 (시즌 4, boss.py). 그날 그 사람이 어디까지 했나. 언제·어디에·누가 나오는지는
-- 날짜로 정해져서 따로 적지 않는다.
CREATE TABLE IF NOT EXISTS boss_run (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,              -- 한국 날짜
    stage       INTEGER NOT NULL DEFAULT 0, -- 이긴 간부 수 (0~3)
    legend      INTEGER NOT NULL DEFAULT 0, -- 전설을 쓰러뜨렸나
    egg         INTEGER,                    -- 알이 나왔나 (전설을 쓰러뜨리기 전에는 NULL)
    paid        INTEGER NOT NULL DEFAULT 0, -- 받은 상금 합계
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, day)
);

-- 이긴 곳. 256곳 중 몇 곳을 이겼는지가 곧 진행도다.
CREATE TABLE IF NOT EXISTS gym_clear (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    region      TEXT NOT NULL,
    trainer     TEXT NOT NULL,
    wins        INTEGER NOT NULL DEFAULT 1,
    best_turns  INTEGER,
    first_at    TEXT NOT NULL,
    last_at     TEXT NOT NULL,
    paid_on     TEXT,                   -- 다시 이긴 상금을 마지막으로 받은 날 (KST 날짜)
    PRIMARY KEY (user_id, region)
);

-- 낚시 (시즌 7, fishing.py): 사람마다 줄 하나 - 던졌나 · 입질 중인가. 낚인 포켓몬은 여기가 아니라 wild 표(src='fish')에 든다.
-- 시각 칸은 fishing.iso (밀리초까지, 늘 같은 길이 - 글자로 견줘도 순서가 맞다). bite_at 은 앱에 절대 안 준다.
-- state 가 hooked 인데 wild_id 의 야생이 없으면 idle 로 읽는다 (잡기 · 놓치기가 이 줄을 몰라도 된다).
CREATE TABLE IF NOT EXISTS fish_state (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    state       TEXT NOT NULL DEFAULT 'idle',   -- idle / cast / bite / hooked
    cast_at     TEXT,
    bite_at     TEXT,                   -- 입질 시각 (cast)
    nibble_end  TEXT,                   -- 콕콕이 끝나는 시각 = 쭉이 시작 (bite)
    strike_end  TEXT,                   -- 쭉이 끝나는 시각 (bite, 서버 여유는 안 더한 값)
    bait        TEXT,                   -- 단 미끼 (던질 때 가방에서 뺐다 - 입질 전에 거두면 돌려준다)
    pushed      INTEGER NOT NULL DEFAULT 0,   -- 입질 준비 알림을 보냈다 (한 번만)
    warned      INTEGER NOT NULL DEFAULT 0,   -- 콕콕 중에 한 번 눌렀다 (두 번째면 헛챔질)
    wild_id     INTEGER                 -- hooked: 낚인 야생
);
CREATE INDEX IF NOT EXISTS idx_fish_state_wait ON fish_state(bite_at) WHERE state='cast' AND pushed=0;

-- 낚시 기록 (주간 대물 순위). 잡았을 때(battle_routes.store_caught) 한 줄. 놓아주거나 팔아도 남는다.
-- week = **낚은 순간**의 주 (KST 월요일 "YYYY-MM-DD") - 일 23:59 에 낚아 월요일에 잡아도 지난주. ratio 는 원래 값 그대로.
CREATE TABLE IF NOT EXISTS fish_catch (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    week        TEXT NOT NULL,
    species     TEXT NOT NULL,          -- 잰 때의 종
    g           INTEGER NOT NULL,       -- 잰 무게 (그램)
    ratio       REAL NOT NULL,          -- 표준 무게의 몇 배 (순위가 이것으로 줄을 선다)
    shiny       INTEGER NOT NULL DEFAULT 0,
    pokemon_id  INTEGER,
    at          TEXT NOT NULL           -- 잡은 시각 (배율 · 그램이 같으면 먼저 잡은 사람)
);
CREATE INDEX IF NOT EXISTS idx_fish_catch_week ON fish_catch(week, ratio DESC, g DESC);
CREATE INDEX IF NOT EXISTS idx_fish_catch_user ON fish_catch(user_id, species);

-- 열매 텃밭 (시즌 7, garden.py): 사람마다 화분 셋 (slot 0~2). 빈 화분은 줄이 없다. 단계 · 남은 초는 읽을 때 시계로 센다
-- (planted_at + grow_sec - 스레드 없음). planted_at 은 그 작물의 열쇠이기도 하다 - 거두기 · 물 · 뽑기가 이 값을 조건에 걸어
-- 한 작물에 두 번 거두지 않는다. grow_sec 은 심을 때 정한다 (풀 타입 빠르기). wet_mask = 물 준 단계 비트, friend_bonus 0|1.
CREATE TABLE IF NOT EXISTS garden_pot (
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    slot         INTEGER NOT NULL,
    berry        TEXT NOT NULL,
    planted_at   TEXT NOT NULL,
    grow_sec     INTEGER NOT NULL,
    wet_mask     INTEGER NOT NULL DEFAULT 0,
    friend_bonus INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, slot)
);
-- 하루(KST "YYYY-MM-DD")에 거둔 열매 수 (천장 GARDEN_CAP). 지난 날 줄은 집안일이 치운다.
CREATE TABLE IF NOT EXISTS garden_day (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    harvested   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, day)
);
-- 친구 물 - **받는 쪽(주인) 하루 한 번** (부계정으로 몰아받기 막기, 보따리와 같은 까닭). 열쇠가 주인 · 날이라 두 번째는 못 들어간다.
CREATE TABLE IF NOT EXISTS garden_water (
    host_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    giver_id    INTEGER NOT NULL,
    at          TEXT NOT NULL,
    PRIMARY KEY (host_id, day)
);
-- 열매 먹이기 - 포켓몬마다 하루 한 번. 카드의 fedToday 가 user_id · day 로 읽는다.
CREATE TABLE IF NOT EXISTS feed_day (
    pokemon_id  INTEGER NOT NULL,
    day         TEXT NOT NULL,
    user_id     INTEGER NOT NULL,
    PRIMARY KEY (pokemon_id, day)
);
CREATE INDEX IF NOT EXISTS idx_feed_day_user ON feed_day(user_id, day);

-- 리피트볼이 "이미 잡아본 종" 을 봐야 해서 남긴다. 도감 역할도 겸한다.
CREATE TABLE IF NOT EXISTS seen (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    species  TEXT NOT NULL,
    caught   INTEGER NOT NULL DEFAULT 0,
    first_at TEXT NOT NULL,
    PRIMARY KEY (user_id, species)
);

-- 친구. 관계는 **대칭**이라 행을 하나만 두고 항상 작은 id 를 a_id 에 넣는다.
-- 양쪽에 한 행씩 두면 수락/삭제 때 두 문장을 맞춰 써야 하는데, db.run 은
-- 한 문장씩 커밋이라 중간에 끊기면 한쪽만 남는다. Turso 는 가끔 끊기는 게
-- 전제인 환경이라(3회 재시도가 그래서 있다) 그 반쪽 상태를 풀 방법이 없다.
--   asked_by  누가 신청했나. pending 의 방향이 이걸로 정해진다.
--   rejected  거절도 남긴다. 바로 다시 신청하는 걸 막아야 해서다.
CREATE TABLE IF NOT EXISTS friend (
    a_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    b_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    state       TEXT NOT NULL,
    asked_by    INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    decided_at  TEXT,
    PRIMARY KEY (a_id, b_id)
);
-- a_id 는 기본키가 곧 인덱스다. b_id 로 들어오는 쪽은 따로 걸어 줘야
-- '나에게 온 신청' 을 찾을 때 표를 통째로 훑지 않는다.
CREATE INDEX IF NOT EXISTS idx_friend_b ON friend(b_id);

-- 차단은 **비대칭**이다(내가 저 사람을 차단). friend.state 에 섞으면
-- 서로 차단한 경우를 표현할 수 없고, 풀었을 때 원래 친구였는지도 잃는다.
CREATE TABLE IF NOT EXISTS friend_block (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, target_id)
);
-- '나를 차단한 사람' 도 봐야 한다. 신청과 도전을 막을 때 양쪽을 다 본다.
CREATE INDEX IF NOT EXISTS idx_block_target ON friend_block(target_id);

-- 유저끼리 붙은 한 판. **여기 들어오는 순간 승패가 이미 끝나 있다.**
-- 진행이 AI 자동이라 팀과 시드만 있으면 결과가 정해지므로, 서버가 매칭
-- 순간 끝까지 계산해서 로그를 넣어 둔다. 양쪽 클라이언트는 그 같은
-- 로그를 재생하기만 한다.
--   log   gzip + base64 한 이벤트 목록. 서버는 풀지 않고 그대로 흘린다.
--   seed  같은 판을 나중에 다시 돌려볼 수 있게 남긴다.
-- 보고 나면 값이 없어지는 자료라 오래된 것은 치운다. 영구 기록은
-- battle_record 쪽이다.
CREATE TABLE IF NOT EXISTS pvp_match (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,
    a_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    b_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    a_name      TEXT NOT NULL,
    b_name      TEXT NOT NULL,
    winner      INTEGER,
    turns       INTEGER NOT NULL DEFAULT 0,
    seed        INTEGER NOT NULL,
    engine      TEXT NOT NULL DEFAULT '',
    log         TEXT NOT NULL,
    a_reward    INTEGER NOT NULL DEFAULT 0,
    b_reward    INTEGER NOT NULL DEFAULT 0,
    a_seen      INTEGER NOT NULL DEFAULT 0,
    b_seen      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    -- 연습판 (하루 20판 뒤의 랜덤 배틀). 이 로그는 봤든 안 봤든 이틀이면 치운다 (pvp.prune)
    practice    INTEGER NOT NULL DEFAULT 0,
    -- 2:2 랭크 (시즌 7, 12/1): 두 사람씩 붙은 판의 둘째 사람들 (a2 = 건 사람의 짝, b2 = 둘째 상대). 한 사람씩 붙은 판은
    -- NULL 이고 *_seen 은 1 (본 것으로 친다 - 치우기 · 안 본 수가 그대로). 색인은 MIGRATION_INDEXES (옛 DB 에 칸이 생긴 뒤)
    a2_id       INTEGER,
    a2_name     TEXT,
    b2_id       INTEGER,
    b2_name     TEXT,
    a2_seen     INTEGER NOT NULL DEFAULT 1,
    b2_seen     INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_pvp_match_a ON pvp_match(a_id, id);
CREATE INDEX IF NOT EXISTS idx_pvp_match_b ON pvp_match(b_id, id);
-- 안 본 대전 수 (/api/me 가 1분마다 pvp.unseen_count). a_seen · b_seen 이 큰 log 칸 뒤에 있어서, 위 색인으로 찾으면
-- 판마다 log 의 넘침 페이지까지 읽었다 - 대전이 많은 사람은 한 번에 31ms (11/23 부하 줄이기 - 색인만 읽어 0.1ms)
CREATE INDEX IF NOT EXISTS idx_pvp_match_a_seen ON pvp_match(a_id, a_seen);
CREATE INDEX IF NOT EXISTS idx_pvp_match_b_seen ON pvp_match(b_id, b_seen);

-- 전적. 한 경기에 **사람마다 한 행**을 남긴다. 한 행만 두고
-- (a=? OR b=?) 로 찾으면 목록을 뽑을 때마다 승패를 뒤집어 계산해야 하고
-- 인덱스도 두 개가 필요하다.
--
-- 상대에는 외래키를 걸지 않는다. 걸면 상대가 탈퇴할 때 **내 전적까지**
-- 함께 지워진다. 그래서 그때의 닉네임을 베껴 둔다.
CREATE TABLE IF NOT EXISTS battle_record (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    foe_id      INTEGER,
    foe_name    TEXT NOT NULL,
    kind        TEXT NOT NULL,
    result      TEXT NOT NULL,
    rating      INTEGER NOT NULL DEFAULT 0,
    delta       INTEGER NOT NULL DEFAULT 0,
    reward      INTEGER NOT NULL DEFAULT 0,
    turns       INTEGER NOT NULL DEFAULT 0,
    my_left     INTEGER NOT NULL DEFAULT 0,
    foe_left    INTEGER NOT NULL DEFAULT 0,
    lead        TEXT NOT NULL DEFAULT '',
    foe_lead    TEXT NOT NULL DEFAULT '',
    match_id    INTEGER,
    -- 내가 건 판인가. 걸려온 판은 전적에 남기기만 하고 점수·승패·돈을
    -- 세지 않는다(pvp._settle). 남이 자는 나에게 몇 번 걸었느냐로 내
    -- 등수가 정해지면 안 된다.
    started     INTEGER NOT NULL DEFAULT 1,
    ended_at    TEXT NOT NULL,
    -- 시즌 2 부터 보이는 점수는 RP 다. rating/delta 는 숨은 점수(MMR).
    rp          INTEGER NOT NULL DEFAULT 0,
    rp_delta    INTEGER NOT NULL DEFAULT 0,
    -- 연습판 (하루 20판 뒤의 랜덤 배틀). 점수·승패에 안 들어가고 상금만 조금 붙은 판 (pvp._settle)
    practice    INTEGER NOT NULL DEFAULT 0,
    -- 2:2 랭크 (시즌 7, 12/1): 두 사람씩 붙은 판의 내 짝 · 둘째 상대 (foe_name 은 상대 둘을 'B1 · B2' 로 이은 것).
    -- 같은 사람 막이(pvp2._met)가 짝이었던 사람도 센다. 다른 판은 NULL
    partner_id   INTEGER,
    partner_name TEXT,
    foe2_id      INTEGER
);
CREATE INDEX IF NOT EXISTS idx_record_user ON battle_record(user_id, id DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_record_once ON battle_record(match_id, user_id);
-- 최근 만난 상대 (pvp._last_met). 예전엔 그 사람 전적을 다 읽고 묶었다 - 8.4ms -> 0.08ms (11/23)
CREATE INDEX IF NOT EXISTS idx_record_user_ended ON battle_record(user_id, ended_at, foe_id);

-- 랭킹판. 경기가 끝날 때 갱신해 두고 랭킹 조회는 이 표만 읽는다.
-- battle_record 를 GROUP BY 로 집계하면 경기가 쌓일수록 느려진다.
CREATE TABLE IF NOT EXISTS rank_stat (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    rating      INTEGER NOT NULL DEFAULT 1000,
    games       INTEGER NOT NULL DEFAULT 0,
    wins        INTEGER NOT NULL DEFAULT 0,
    losses      INTEGER NOT NULL DEFAULT 0,
    draws       INTEGER NOT NULL DEFAULT 0,
    fr_wins     INTEGER NOT NULL DEFAULT 0,
    fr_losses   INTEGER NOT NULL DEFAULT 0,
    fr_draws    INTEGER NOT NULL DEFAULT 0,
    streak      INTEGER NOT NULL DEFAULT 0,
    best        INTEGER NOT NULL DEFAULT 1000,
    ranked      INTEGER NOT NULL DEFAULT 0,
    earned_day  TEXT NOT NULL DEFAULT '',
    earned      INTEGER NOT NULL DEFAULT 0,
    -- 하루에 건 도전 횟수. 상대는 자고 있을 수도 있어서, 몇 번이고 걸 수
    -- 있으면 아침에 점수가 바닥나 있게 된다.
    fought_day  TEXT NOT NULL DEFAULT '',
    fought      INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL,
    -- 시즌 2: 보이는 랭크 포인트와 이번 시즌 가장 높았던 값(보상과
    -- '안 떨어지는 칸' 을 정한다), 오늘 첫 승을 받은 날.
    rp          INTEGER NOT NULL DEFAULT 0,
    peak_rp     INTEGER NOT NULL DEFAULT 0,
    win_day     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_rank_board ON rank_stat(ranked, rating DESC);

-- 랭크 팀. 랜덤(랭크) 배틀에서 걸 때도 걸려올 때도 이 팀으로 싸운다.
-- 등록하지 않았으면 바탕화면에 데리고 다니는 파티로 싸운다.
--
-- 따로 두는 이유: 받는 쪽은 자고 있는 사람이라 **산책시키던 파티 그대로**
-- 붙었다. 판을 거는 사람은 싸울 준비를 마친 팀으로 거는데, 받는 쪽은
-- 한두 마리만 데리고 다니다 걸리는 일이 잦았다(시즌 1 에서 16%).
--
-- 포켓몬을 놓아주면 그 줄은 같이 지워진다(ON DELETE CASCADE).
CREATE TABLE IF NOT EXISTS rank_team (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pos         INTEGER NOT NULL,
    pokemon_id  INTEGER NOT NULL REFERENCES pokemon(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, pos)
);

-- 2:2 랭크 (시즌 7, 2026-11-30 사용자 '1:1 / 2:2 랭크 별개 · 4마리를 직접'). 팀은 꼭 4마리 (앞 둘이 먼저 나간다).
-- 정하지 않았으면 랭크 팀(없으면 바탕화면 파티)의 앞 4마리로 싸운다 (pvp2.team).
CREATE TABLE IF NOT EXISTS rank2_team (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pos         INTEGER NOT NULL,
    pokemon_id  INTEGER NOT NULL REFERENCES pokemon(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, pos)
);

-- 2:2 랭크 점수 - 1:1 의 rank_stat 과 **따로** 센다 (숨은 점수 · RP · 판수 · 연승 · 하루 판수 · 하루 첫 승).
-- 상금의 하루 한도는 1:1 과 같이 쓴다 (rank_stat.earned). 친구 배틀 칸은 없다.
CREATE TABLE IF NOT EXISTS rank2_stat (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    rating      INTEGER NOT NULL DEFAULT 1000,
    games       INTEGER NOT NULL DEFAULT 0,
    wins        INTEGER NOT NULL DEFAULT 0,
    losses      INTEGER NOT NULL DEFAULT 0,
    draws       INTEGER NOT NULL DEFAULT 0,
    streak      INTEGER NOT NULL DEFAULT 0,
    best        INTEGER NOT NULL DEFAULT 1000,
    ranked      INTEGER NOT NULL DEFAULT 0,
    fought_day  TEXT NOT NULL DEFAULT '',
    fought      INTEGER NOT NULL DEFAULT 0,
    rp          INTEGER NOT NULL DEFAULT 0,
    peak_rp     INTEGER NOT NULL DEFAULT 0,
    win_day     TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rank2_board ON rank2_stat(ranked, rp DESC);

-- 독도 팀 (2.5.8, 게시판 #858 '랭크 팀과 독도 팀을 따로'). 랭크 팀과 같은 꼴 · 같은 규칙 (pvp.check_team).
-- 없으면 독도에서도 랭크 팀(없으면 바탕화면 파티)으로 싸운다 (champion.team).
CREATE TABLE IF NOT EXISTS champion_team (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pos         INTEGER NOT NULL,
    pokemon_id  INTEGER NOT NULL REFERENCES pokemon(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, pos)
);

-- 가진 칭호와 명패. 한 번 받으면 시즌이 바뀌어도 남는다.
CREATE TABLE IF NOT EXISTS user_reward (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind     TEXT NOT NULL,          -- title / frame
    rid      TEXT NOT NULL,
    season   INTEGER NOT NULL DEFAULT 0,
    got_at   TEXT NOT NULL,
    PRIMARY KEY (user_id, kind, rid)
);

-- 포켓몬 알 (eggs.py). 바탕화면에 켜 둔 시간(got_sec)이 need_sec 에 닿으면
-- 부화한다. species 는 받는 순간 정해 두고 화면에는 안 보낸다.
-- announced: 부화했다고 화면에 알렸나. 알리기 전에는 /api/me 에 계속 실린다.
CREATE TABLE IF NOT EXISTS egg (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,          -- legendary / mythical
    species     TEXT NOT NULL,
    need_sec    INTEGER NOT NULL,
    got_sec     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    hatched_at  TEXT,
    pokemon_id  INTEGER,
    announced   INTEGER NOT NULL DEFAULT 0,
    -- 파티에 올려 뒀나 (1.4.1). 알도 파티 한 자리를 차지하고, 올려 둔
    -- 동안에만 자란다. slot 은 포켓몬과 같은 0~5 자리 번호다.
    on_desktop  INTEGER NOT NULL DEFAULT 1,
    slot        INTEGER
);
CREATE INDEX IF NOT EXISTS idx_egg_user ON egg(user_id, hatched_at);

-- 끝난 시즌의 순위표. rank_stat 은 시즌이 바뀌면 비우므로 여기 옮겨 둔다.
-- 이름은 그때의 닉네임을 베낀다(전적과 같은 이유).
CREATE TABLE IF NOT EXISTS season_result (
    season   INTEGER NOT NULL,
    user_id  INTEGER NOT NULL,
    rank     INTEGER NOT NULL,
    name     TEXT NOT NULL,
    rating   INTEGER NOT NULL DEFAULT 0,
    rp       INTEGER NOT NULL DEFAULT 0,
    tier     TEXT,
    games    INTEGER NOT NULL DEFAULT 0,
    wins     INTEGER NOT NULL DEFAULT 0,
    losses   INTEGER NOT NULL DEFAULT 0,
    draws    INTEGER NOT NULL DEFAULT 0,
    title    TEXT,
    at       TEXT NOT NULL,
    PRIMARY KEY (season, user_id)
);

-- 끝난 시즌의 2:2 랭크 순위표 (시즌 7 부터). season_result 와 같은 칸 - rank2_stat 도 시즌이 바뀌면 비운다.
-- 시즌 7 은 2:2 보상이 없어서 title 이 비어 있고, 시즌 8 부터 맨 위 다섯 자리에 칭호가 적힌다 (migrations._double_close).
CREATE TABLE IF NOT EXISTS season_result2 (
    season   INTEGER NOT NULL,
    user_id  INTEGER NOT NULL,
    rank     INTEGER NOT NULL,
    name     TEXT NOT NULL,
    rating   INTEGER NOT NULL DEFAULT 0,
    rp       INTEGER NOT NULL DEFAULT 0,
    tier     TEXT,
    games    INTEGER NOT NULL DEFAULT 0,
    wins     INTEGER NOT NULL DEFAULT 0,
    losses   INTEGER NOT NULL DEFAULT 0,
    draws    INTEGER NOT NULL DEFAULT 0,
    title    TEXT,
    at       TEXT NOT NULL,
    PRIMARY KEY (season, user_id)
);

-- 서버에서 난 예상 못 한 오류.
--
-- 예전에는 print 로만 남겨서 Render 대시보드를 직접 열어 봐야 알 수 있었다.
-- 사용자는 "가끔 오류가 뜬다" 고만 말할 수 있고, 그 사이 무슨 일이 있었는지
-- 아무도 모른다. 여기 남겨 두면 5분마다 도는 keepalive 가 대신 봐 준다.
--
-- 오래된 것은 지운다. 이건 진단용이지 보관용이 아니다.
-- 레이드 한 판 (1.5.0). 여럿이 보스 하나를 상대한다.
-- data 에 raid_battle.RaidBattle.dump() 를 통째로 쓴다. rev 는 관장과 같은
-- 이유로 둔다 - 여기서는 사람이 여럿이라 겹칠 일이 훨씬 잦다.
-- session 은 회차 열쇠 ("2026-09-22T11", 한국시간).
CREATE TABLE IF NOT EXISTS raid_room (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session     TEXT NOT NULL,
    code        TEXT,                   -- 친구끼리 하는 방의 코드. 자동 매칭은 NULL
    host        INTEGER,                -- 방을 만든 사람
    boss        TEXT NOT NULL,
    state       TEXT NOT NULL,          -- lobby / fighting / done
    result      TEXT,                   -- won / lost / timeout / cancelled / expired
    round       INTEGER NOT NULL DEFAULT 0,
    rev         INTEGER NOT NULL DEFAULT 0,
    data        TEXT,
    events      TEXT NOT NULL DEFAULT '[]',   -- 마지막 라운드에 일어난 일
    deadline    TEXT,                   -- 이번 라운드를 고를 수 있는 마지막 시각 (UTC)
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_raid_room_session ON raid_room(session, state);

CREATE TABLE IF NOT EXISTS raid_member (
    room_id   INTEGER NOT NULL REFERENCES raid_room(id) ON DELETE CASCADE,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pos       INTEGER NOT NULL,
    name      TEXT NOT NULL,
    damage    INTEGER NOT NULL DEFAULT 0,
    prize     INTEGER NOT NULL DEFAULT 0,
    got_egg   INTEGER NOT NULL DEFAULT 0,
    seen      INTEGER NOT NULL DEFAULT 0,   -- 결과를 화면에 알렸나
    left_at   TEXT,
    PRIMARY KEY (room_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_raid_member_user ON raid_member(user_id);

-- 하루 한 번. **판이 실제로 열릴 때** 적는다 (raid.begin) - 사람이 안 모여
-- 취소된 것으로는 안 깎인다. 실패는 깎인다.
CREATE TABLE IF NOT EXISTS raid_entry (
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day       TEXT NOT NULL,            -- 한국시간 날짜
    room_id   INTEGER NOT NULL,
    at        TEXT NOT NULL,
    PRIMARY KEY (user_id, day)
);

-- 실시간 1:1 배틀 한 판 (친구끼리). 턴마다 live_battle.LiveBattle.dump() 를
-- data 에 통째로 쓴다. **양쪽이 같은 방을 동시에 두드린다** - 상태를 바꾸는
-- 곳은 rev 로 잠근다(관장·레이드와 같다).
--
-- a 가 건 쪽, b 가 받은 쪽이다. 엔진도 늘 a 기준으로 돌고, b 에게 줄 때만
-- 한 번 뒤집는다 (live_battle 의 설명).
CREATE TABLE IF NOT EXISTS live_match (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    a_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    b_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    a_name      TEXT NOT NULL,
    b_name      TEXT NOT NULL,
    state       TEXT NOT NULL,      -- invited / fighting / done
    result      TEXT,               -- a / b / draw / declined / cancelled / expired
    reason      TEXT,               -- ko / forfeit / turns
    turn        INTEGER NOT NULL DEFAULT 0,
    rev         INTEGER NOT NULL DEFAULT 0,
    data        TEXT,
    events      TEXT NOT NULL DEFAULT '[]',   -- 마지막 턴에 일어난 일 (a 기준)
    deadline    TEXT,               -- 이번 턴을 고를 수 있는 마지막 시각 (UTC)
    a_seen      INTEGER NOT NULL DEFAULT 0,   -- 결과를 화면에 알렸나
    b_seen      INTEGER NOT NULL DEFAULT 0,
    -- 전적을 이미 썼나. 알 지급과 같은 까닭으로 **먼저 찍고 그다음에
    -- 쓴다** - 두 줄이 되면 사용자가 바로 알아챈다.
    recorded    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_a ON live_match(a_id, state);
CREATE INDEX IF NOT EXISTS idx_live_b ON live_match(b_id, state);
-- 실시간 배틀 만료 (live.expire_old - /api/live 마다 UPDATE 둘). 'invited' · 'fighting' 줄만 담는 부분 색인 (11/23).
-- **(state, ...) 통째 색인은 두지 말 것** - 11/23 16:02 에 live_match(state, created_at) 를 두었더니 '안 본 결과'
-- 질의(live.unseen · recent: state='done' AND ((a_id=? AND a_seen=0) OR (b_id=? ...)))가 (a_id, state) 색인 대신
-- state='done' 줄 전부를 훑었다. 재시작으로 소켓이 끊긴 앱들이 /api/live 를 몰아 묻자 서버가 무너졌다 (16:27~16:39).
-- 부분 색인은 'done' 질의가 쓸 수 없어 그 계획을 안 바꾼다.
DROP INDEX IF EXISTS idx_live_match_state;
CREATE INDEX IF NOT EXISTS idx_live_invited ON live_match(created_at) WHERE state='invited';
CREATE INDEX IF NOT EXISTS idx_live_fighting ON live_match(updated_at) WHERE state='fighting';

-- 랜덤 배틀컵 (시즌 9 이벤트, cup.py). 도전 한 번 = 한 줄. 하루(KST) 한 번이고, 진행 중인 도전은 사람마다 하나다.
CREATE TABLE IF NOT EXISTS cup_run (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,                  -- 뽑은 날 (KST)
    state       TEXT NOT NULL DEFAULT 'active', -- active / done
    why         TEXT,                           -- clear(10승) / loss(3패) / giveup / over(이벤트 끝)
    wins        INTEGER NOT NULL DEFAULT 0,     -- cup_game 을 센 것 (cup.settle)
    losses      INTEGER NOT NULL DEFAULT 0,
    team        TEXT NOT NULL,                  -- 뽑은 여섯 마리 (JSON, 공개하는 차례)
    ord         TEXT NOT NULL,                  -- 나가는 순서 (team 의 자리 번호 여섯)
    opened      INTEGER NOT NULL DEFAULT 0,     -- 열어 본 장 수
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    UNIQUE (user_id, day)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cup_active ON cup_run(user_id) WHERE state='active';
-- 컵 판 하나에 두 줄 (사람마다). 열릴 때 적고, 끝난 live_match 를 보고 result 를 채운다.
CREATE TABLE IF NOT EXISTS cup_game (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      INTEGER NOT NULL,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    foe_id      INTEGER NOT NULL,
    match_id    INTEGER NOT NULL,
    day         TEXT NOT NULL,                  -- 만난 날 (KST) - 같은 두 사람은 하루 한 번
    result      TEXT,                           -- win / lose / draw / void(접힌 판) / 아직이면 NULL
    at          TEXT NOT NULL,
    waited      INTEGER,                        -- 상대를 찾기까지 기다린 초 (알림을 더 만들지 정할 때 본다)
    UNIQUE (match_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_cup_game_run ON cup_game(run_id);
CREATE INDEX IF NOT EXISTS idx_cup_game_day ON cup_game(user_id, day);
CREATE INDEX IF NOT EXISTS idx_cup_game_open ON cup_game(user_id) WHERE result IS NULL;
-- 받은 보상. (사람, 열쇠)가 유일하고, given 을 0 에서 2(주는 중)로 바꾼 쪽만 주고, 주고 나면 1.
CREATE TABLE IF NOT EXISTS cup_reward (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key         TEXT NOT NULL,
    run_id      INTEGER NOT NULL,
    given       INTEGER NOT NULL DEFAULT 0,
    at          TEXT NOT NULL,
    UNIQUE (user_id, key)
);

-- 챔피언리그 (독도, champion.py) 참가 자격. 관장 256곳을 처음 다 이긴 순간 한 줄 - 그 뒤로는 관장이 바뀌어
-- 이긴 곳이 255곳이 되어도 빠지지 않는다 (관장을 바꾸면 migrations 가 그 지역 기록을 지운다).
CREATE TABLE IF NOT EXISTS champion_member (
    user_id      INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    qualified_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS server_error (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    at      TEXT NOT NULL,
    path    TEXT NOT NULL,
    method  TEXT NOT NULL,
    kind    TEXT NOT NULL,
    detail  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_error_at ON server_error(at);

-- 야생 배틀이 앱에서 끊긴 기록 (1.13.3, app/troubles.py). 서버가 알아챈 것(server)과 앱이 알린 것(client).
-- server_error 와 따로 둔다 - 거기 적으면 /api/health 의 오류 수가 튀어서 keepalive 가 실패한다. 2주 지나면 지운다.
CREATE TABLE IF NOT EXISTS trouble (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    at       TEXT NOT NULL,
    user_id  INTEGER,
    source   TEXT NOT NULL,
    kind     TEXT NOT NULL,
    ref      INTEGER,
    version  TEXT NOT NULL DEFAULT '',
    os       TEXT NOT NULL DEFAULT '',
    message  TEXT NOT NULL DEFAULT '',
    detail   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_trouble_at ON trouble(at);
CREATE INDEX IF NOT EXISTS idx_trouble_user ON trouble(user_id, at);

-- **진단용. 원인을 잡으면 지운다.** 랜덤 배틀 상대를 고를 때 어느 단계에서
-- 골랐는지 남긴다 - 배치고사를 마친 사람끼리 붙이는 1차에서 골랐는지(same),
-- 거기 아무도 없어 전체로 넓혔는지(all). server_error 에 적으면 /api/health
-- 의 오류 수가 튀어서 keepalive 워크플로가 실패하므로 따로 둔다.
CREATE TABLE IF NOT EXISTS match_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,
    user_id     INTEGER NOT NULL,
    stage       TEXT NOT NULL,          -- same / all / none
    band        REAL,
    pool        INTEGER NOT NULL,       -- 붙을 수 있는 사람 수
    same_n      INTEGER NOT NULL,       -- 그중 나와 같은 배치 상태
    near        INTEGER NOT NULL,       -- 띠 안 후보
    near_placed INTEGER NOT NULL,       -- 그중 배치고사를 마친 사람
    my_placed   INTEGER NOT NULL,
    foe_id      INTEGER,
    foe_games   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_match_log_at ON match_log(at);

-- ---------------------------------------------------------------------------
-- 길드 (1.10.0). 한 사람은 한 길드에만 든다 - guild_member 의 기본키가 user_id 다.
CREATE TABLE IF NOT EXISTS guild (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    intro       TEXT NOT NULL DEFAULT '',
    join_mode   TEXT NOT NULL DEFAULT 'open',      -- open(자유 가입) / approve(승인 필요)
    master_id   INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    points      INTEGER NOT NULL DEFAULT 0          -- 지금까지 쌓은 미션 점수
);
-- 파티 프리셋 (1.10.3). 데리고 다니는 파티를 몇 벌 두고 번호로 갈아탄다 (party.py).
-- **지금 쓰는 번호(active)의 내용은 여기 적힌 것이 아니라 지금 데리고 다니는 포켓몬이다** -
-- ids 는 다른 번호로 갈아탈 때 적어 둔다. saved=0 은 이름만 붙였고 아직 안 쓴 번호.
CREATE TABLE IF NOT EXISTS party_preset (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    no          INTEGER NOT NULL,
    name        TEXT,
    ids         TEXT NOT NULL DEFAULT '[]',
    active      INTEGER NOT NULL DEFAULT 0,
    saved       INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT,
    PRIMARY KEY (user_id, no)
);
-- 탐험 파견 (1.10.4). 박스의 포켓몬을 몇 시간 보내 두면 도구를 가져온다 (server/app/expedition.py).
-- state: out = 나가 있다 (**돌아왔어도 보따리를 받기 전까지는 out 이다** - 그동안 그 포켓몬은 못 꺼낸다)
--        done = 보따리를 받았다 · recalled = 불러들였다 (빈손).
-- grade·score 는 보낼 때 정해진 성공도. loot 는 받을 때 굴려서 적는다 (기록용).
CREATE TABLE IF NOT EXISTS expedition (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pokemon_id  INTEGER NOT NULL,
    place       TEXT NOT NULL,
    hours       INTEGER NOT NULL,
    grade       TEXT NOT NULL,
    score       INTEGER NOT NULL DEFAULT 0,
    started_at  TEXT NOT NULL,
    ends_at     TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'out',
    loot        TEXT,
    claimed_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_expedition_user ON expedition(user_id, state);
-- 탐험 성장과 쉬기 (1.10.5). 포켓몬마다 한 줄 - 탐험을 한 번이라도 다녀온 포켓몬만 있다.
-- xp = 탐험 경험치 (레벨은 여기서 셈한다 - common/expedition.level_of).
-- speed·luck·haul·lore·charm = 찍은 성장치. rest_until = 이때까지 쉰다 (돌아온 때 + 24시간).
CREATE TABLE IF NOT EXISTS expedition_mon (
    pokemon_id  INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    xp          INTEGER NOT NULL DEFAULT 0,
    speed       INTEGER NOT NULL DEFAULT 0,
    luck        INTEGER NOT NULL DEFAULT 0,
    haul        INTEGER NOT NULL DEFAULT 0,
    lore        INTEGER NOT NULL DEFAULT 0,
    charm       INTEGER NOT NULL DEFAULT 0,
    rest_until  TEXT,
    runs        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_expedition_mon_user ON expedition_mon(user_id);
-- 포켓몬과 집중하기 (server/app/focus.py, 규칙은 common/focus.py). 집중 한 번이 한 줄.
-- state: on = 집중 중 · done = 끝내기를 눌렀다 · lost = 맥박이 끊겨 서버가 끝냈다 (게임 꺼짐 · 컴퓨터 잠듦).
-- set_at = 지금 세트가 시작된 때 (세트가 인정될 때마다 25분씩 민다) · beat_at = 마지막 맥박.
CREATE TABLE IF NOT EXISTS focus_run (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pokemon_id  INTEGER NOT NULL,
    stat        TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    set_at      TEXT NOT NULL,
    beat_at     TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'on',
    ended_at    TEXT
);
-- 진행 중인 집중은 한 사람에 하나 (두 PC 에서 동시에 시작해도 하나만 들어간다)
CREATE UNIQUE INDEX IF NOT EXISTS idx_focus_run_on ON focus_run(user_id) WHERE state='on';
CREATE INDEX IF NOT EXISTS idx_focus_run_user ON focus_run(user_id, id);
-- 인정된 세트(full=1, minutes=25)와 끝내기 전 자투리(full=0). 달력 · 하루 상한 · 업적이 여기서 센다.
-- day = 인정된 때의 한국 날짜. ev = 실제로 들어간 노력치.
CREATE TABLE IF NOT EXISTS focus_set (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    run_id      INTEGER NOT NULL,
    pokemon_id  INTEGER NOT NULL,
    stat        TEXT NOT NULL,
    at          TEXT NOT NULL,
    day         TEXT NOT NULL,
    minutes     INTEGER NOT NULL,
    full        INTEGER NOT NULL,
    ev          INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_focus_set_user_day ON focus_set(user_id, day);
-- 포스크탑 올림픽 (server/app/olympics.py, 규칙은 common/olympics.py · common/olympics_rounds.py). 신청 한 번이 한 줄.
-- 하루 한 종목 (11/08): day = 그 종목의 경기 날(KST). 한 사람은 종목마다 한 마리 (같은 포켓몬을 여러 종목에 내도 된다).
-- 신청 때 포켓몬 모습(species · num · look · shiny · tint · name · ability)을 적어 둔다 - 그 뒤에 진화하거나 놓아줘도
-- 경기 · 기록은 신청한 모습 그대로다. seed 부터는 그날 14:00 경기에서 채운다 (seed = 그날 대회 씨앗, rank = 최종 순위,
-- record = 최종 순위의 기록, reached = 마지막으로 뛴 라운드 번호, detail = 기록에 더한 몫 JSON).
CREATE TABLE IF NOT EXISTS olympic_entry (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day         TEXT NOT NULL,
    event       TEXT NOT NULL,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pokemon_id  INTEGER NOT NULL,
    species     TEXT NOT NULL,
    num         INTEGER NOT NULL DEFAULT 0,
    look        INTEGER,
    shiny       INTEGER NOT NULL DEFAULT 0,
    tint        TEXT,
    name        TEXT NOT NULL,
    ability     TEXT,
    tactic      TEXT NOT NULL,
    entered_at  TEXT NOT NULL,
    seed        INTEGER,
    record      REAL,
    detail      TEXT,
    rank        INTEGER,
    reached     INTEGER,
    UNIQUE (day, event, user_id)
);
CREATE INDEX IF NOT EXISTS idx_olympic_entry_user ON olympic_entry(user_id, day);
CREATE INDEX IF NOT EXISTS idx_olympic_entry_ev ON olympic_entry(event, day, rank);
-- 경기를 치른 날. 이 줄이 생기는 것과 그날 결과(olympic_heat · olympic_slot · olympic_entry)를 적는 것이 한 트랜잭션이다
-- (두 번 돌지 않는다). data = {program: [{round, at, len}], end, rounds: [{no, key, kr, format, note, heats}]}.
CREATE TABLE IF NOT EXISTS olympic_day (
    day     TEXT PRIMARY KEY,
    ran_at  TEXT NOT NULL,
    n       INTEGER NOT NULL DEFAULT 0,
    event   TEXT NOT NULL DEFAULT '',
    data    TEXT
);
-- 라운드의 조 하나 (100m 예선 3조 · 양궁 8강 2경기 · 봅슬레이 2차 주행 ...). data = 조 JSON (ids · lanes · res · q ...).
CREATE TABLE IF NOT EXISTS olympic_heat (
    event   TEXT NOT NULL,
    round   INTEGER NOT NULL,
    heat    INTEGER NOT NULL,
    data    TEXT NOT NULL,
    PRIMARY KEY (event, round, heat)
);
-- 신청이 어느 라운드 · 조에서 뛰었나 ('내 조' 를 싸게 찾는다).
-- 공습 (2.3.0, airraid.py). 하루 한 번 - 줄을 먼저 넣은 쪽만 볼 · 돈을 준다. data = 각본 (zlib + base64), 7일 뒤 지운다.
CREATE TABLE IF NOT EXISTS airraid (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    seed        INTEGER NOT NULL,
    result      TEXT NOT NULL,
    data        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    UNIQUE (user_id, day)
);
-- 아르케의 여섯 봉인 (2.4.0, arche.py · 규칙은 common/arche.py). 수수께끼 내용 · 정답은 DB 에도 없다 (비공개 secrets.json).
-- 의식을 마친 장 (한 사람 · 한 장에 한 줄). first = 그 장에서 가장 먼저 마친 사람 (한 장에 한 줄만 1).
CREATE TABLE IF NOT EXISTS arche_progress (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chapter     INTEGER NOT NULL,
    ritual_at   TEXT NOT NULL,
    first       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, chapter)
);
CREATE INDEX IF NOT EXISTS idx_arche_progress_ch ON arche_progress(chapter, ritual_at);
-- 장마다 처음 푼 사람 (아르케 state 마다). 한 장에 한 줄뿐 (11/23)
CREATE INDEX IF NOT EXISTS idx_arche_progress_first ON arche_progress(chapter) WHERE first=1;
-- 증명한 열쇠 (말). via = type (일지에 적음) / title (브라우저 창 제목).
CREATE TABLE IF NOT EXISTS arche_key (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chapter     INTEGER NOT NULL,
    key         TEXT NOT NULL,
    via         TEXT NOT NULL,
    at          TEXT NOT NULL,
    PRIMARY KEY (user_id, chapter, key)
);
-- 열쇠를 적어 본 시도 (시간당 한도를 센다). 한 시간 지난 것은 그 사람이 다음에 적을 때 지운다.
CREATE TABLE IF NOT EXISTS arche_try (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_arche_try_user ON arche_try(user_id, at);
-- 같은 IP 의 여러 계정이 합쳐서 넣은 열쇠 (부계정으로 마구 넣기 막기 - 플레이테스트 11/09)
CREATE TABLE IF NOT EXISTS arche_try_ip (
    ip          TEXT NOT NULL,
    at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_arche_try_ip ON arche_try_ip(ip, at);
-- 장의 전설 자리. state: met = 판을 연 적이 있다 · caught = 잡았다 (그 자리는 끝). 한 자리를 두 번 못 잡는다.
CREATE TABLE IF NOT EXISTS arche_mon (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chapter     INTEGER NOT NULL,
    slot        INTEGER NOT NULL,
    species     TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'met',
    pokemon_id  INTEGER,
    shiny       INTEGER NOT NULL DEFAULT 0,
    caught_at   TEXT,
    PRIMARY KEY (user_id, chapter, slot)
);
-- 가방에서 열쇠 아이템을 쓴 때 (의식 조건 itemUsed). 이틀 지난 것은 쓸 때 지운다.
CREATE TABLE IF NOT EXISTS arche_use (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item        TEXT NOT NULL,
    at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_arche_use_user ON arche_use(user_id, item, at);
-- 장 선물 (열쇠 아이템)을 준 기록 - 한 사람 · 한 장에 한 번.
CREATE TABLE IF NOT EXISTS arche_gift (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chapter     INTEGER NOT NULL,
    at          TEXT NOT NULL,
    PRIMARY KEY (user_id, chapter)
);
-- 시간의 균열 (시즌 8, rift.py). 판은 메모리에만 있다 (서버가 다시 뜨면 진행 중인 판은 사라진다) - 여기는 팀 · 결과 · 보상.
-- 레이드 팀: 포켓몬 id 1~3 (JSON, 자리 순). 줄이 없으면 바탕화면 파티 앞 3마리.
CREATE TABLE IF NOT EXISTS rift_team (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    ids         TEXT NOT NULL DEFAULT '[]'
);
-- 깬 ★ (사람 · 전설 · ★ 마다 한 줄). ★n+1 은 내 ★n 이 있어야 열린다. best_secs = 가장 빨리 깬 시간.
CREATE TABLE IF NOT EXISTS rift_clear (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    legend      INTEGER NOT NULL,
    star        INTEGER NOT NULL,
    best_secs   REAL NOT NULL,
    first_at    TEXT NOT NULL,
    PRIMARY KEY (user_id, legend, star)
);
-- 잡기 (전설마다 한 번). state: right = 그 ★ 로 잡기 권리 · caught = 잡았다 (pokemon_id).
CREATE TABLE IF NOT EXISTS rift_catch (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    legend      INTEGER NOT NULL,
    star        INTEGER NOT NULL,
    state       TEXT NOT NULL DEFAULT 'right',
    pokemon_id  INTEGER,
    at          TEXT NOT NULL,
    PRIMARY KEY (user_id, legend)
);
-- 끝난 판 (이김 · 짐 · 시간 초과). members = [{uid, name, p, left, damage}], teams = 자리마다 [{species, num, moves, shiny}]
-- - **지닌 도구는 적지 않는다** (첫 클리어 기록이 남의 도구를 내보이지 않게).
CREATE TABLE IF NOT EXISTS rift_run (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    legend      INTEGER NOT NULL,
    star        INTEGER NOT NULL,
    members     TEXT NOT NULL,
    teams       TEXT NOT NULL,
    result      TEXT NOT NULL,
    secs        REAL NOT NULL,
    at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rift_run_ls ON rift_run(legend, star);
-- 서버 첫 클리어 (전설 · ★ 마다 한 줄 - 먼저 넣은 판이 첫 클리어다).
CREATE TABLE IF NOT EXISTS rift_first (
    legend      INTEGER NOT NULL,
    star        INTEGER NOT NULL,
    run_id      INTEGER NOT NULL,
    PRIMARY KEY (legend, star)
);
-- 균열 칸 (1~RIFT_SLOTS). 칸이 열리는 순간 후보 전설 하나와 그 패턴 갈래(v)를 뽑아 적는다 - 그 전에는 아무도 모른다.
CREATE TABLE IF NOT EXISTS rift_slot (
    slot        INTEGER PRIMARY KEY,
    num         INTEGER NOT NULL UNIQUE,
    v           TEXT NOT NULL DEFAULT '',
    drawn_at    TEXT NOT NULL
);
-- 놀러 가기 기록 (visit.start, 2.4.0 - 의식 조건 visitMutual '서로 놀러 가기'). 하루 지난 것은 넣을 때 지운다.
CREATE TABLE IF NOT EXISTS visit_log (
    guest       INTEGER NOT NULL,
    host        INTEGER NOT NULL,
    at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_visit_log_guest ON visit_log(guest, at);
CREATE INDEX IF NOT EXISTS idx_visit_log_at ON visit_log(at);
CREATE TABLE IF NOT EXISTS olympic_slot (
    event       TEXT NOT NULL,
    entry_id    INTEGER NOT NULL,
    round       INTEGER NOT NULL,
    heat        INTEGER NOT NULL,
    PRIMARY KEY (event, entry_id, round)
);
-- 최종 순위 (그 종목 정산 - 그날 중계가 끝난 뒤). 이 줄을 먼저 넣은 쪽만 볼을 준다 - 정산을 두 번 돌려도 한 번.
CREATE TABLE IF NOT EXISTS olympic_final (
    event       TEXT NOT NULL,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rank        INTEGER NOT NULL,
    entry_id    INTEGER NOT NULL,
    pokemon_id  INTEGER NOT NULL,
    record      REAL,
    at          TEXT NOT NULL,
    PRIMARY KEY (event, user_id)
);
-- 포켓몬 리본 (올림픽에서 처음 생긴 기능). kind: oly_gold · oly_silver · oly_bronze · oly_final · oly_species ·
-- oly_join. event 는 종목 열쇠 (참가 리본은 ''). 포켓몬을 놓아주면 같이 지워진다.
CREATE TABLE IF NOT EXISTS pokemon_ribbon (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pokemon_id  INTEGER NOT NULL REFERENCES pokemon(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    event       TEXT NOT NULL DEFAULT '',
    at          TEXT NOT NULL,
    UNIQUE (pokemon_id, kind, event)
);
CREATE INDEX IF NOT EXISTS idx_pokemon_ribbon_user ON pokemon_ribbon(user_id);
-- 캐릭터 (1.10.3). 마이페이지에서 만든다. **그림이 아니라 고른 것(spec)을 적는다** -
-- 그림은 common/avatar_art 가 그때그때 그린다 (서버도 화면도 같은 코드).
-- image 는 **직접 그린 도트** (걷기 시트 PNG 의 base64, common/avatar_sheet). 화면이 올리는 길은
-- 없고 운영자가 넣어 준다 (avatar_tool.py). image_on 이 1 이면 꾸민 캐릭터 대신 이것이 보인다.
CREATE TABLE IF NOT EXISTS avatar (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    spec        TEXT NOT NULL DEFAULT '{}',
    updated_at  TEXT NOT NULL,
    image       TEXT,
    image_on    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS guild_member (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    guild_id    INTEGER NOT NULL REFERENCES guild(id) ON DELETE CASCADE,
    role        TEXT NOT NULL DEFAULT 'member',     -- master / sub / member
    joined_at   TEXT NOT NULL,
    points      INTEGER NOT NULL DEFAULT 0          -- 이 길드에서 쌓은 미션 점수
);
CREATE INDEX IF NOT EXISTS idx_guild_member_g ON guild_member(guild_id);
-- 길드전 (시즌 4, guild_war.py). 시즌마다 한 번이다.
-- 참가를 신청한 길드. 길드가 나중에 없어져도 순위표에 남게 이름을 베껴 둔다 (외래키도 안 건다).
CREATE TABLE IF NOT EXISTS guild_war_entry (
    season      INTEGER NOT NULL,
    guild_id    INTEGER NOT NULL,
    name        TEXT NOT NULL,
    applied_by  INTEGER NOT NULL,
    applied_at  TEXT NOT NULL,
    locked      INTEGER NOT NULL DEFAULT 0,     -- 0 신청만 / 1 전쟁에 나갔다 / -1 인원이 모자라 못 나갔다
    rank        INTEGER,                        -- 끝난 뒤의 순위
    score       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (season, guild_id)
);
-- 사람마다의 팀. 신청 기간에는 포켓몬 번호(def_ids·atk_ids)만 들고 있다가, 전쟁이 시작되는
-- 순간 그때의 모습을 통째로 베껴 둔다 (def_team·atk_team, locked=1) - 그 뒤로는 그것으로 싸운다.
CREATE TABLE IF NOT EXISTS guild_war_team (
    season      INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    guild_id    INTEGER NOT NULL,
    name        TEXT NOT NULL,                  -- 그때의 닉네임
    def_ids     TEXT NOT NULL DEFAULT '[]',
    atk_ids     TEXT NOT NULL DEFAULT '[]',
    def_team    TEXT NOT NULL DEFAULT '[]',
    atk_team    TEXT NOT NULL DEFAULT '[]',
    attacks     INTEGER NOT NULL DEFAULT 0,     -- 이 사람이 칠 수 있는 횟수
    used        INTEGER NOT NULL DEFAULT 0,
    locked      INTEGER NOT NULL DEFAULT 0,
    joker       INTEGER NOT NULL DEFAULT 0,     -- 시즌 5: 길드장이 숨긴 사람 (남의 길드에는 이름·방어팀이 '???')
    earned      INTEGER NOT NULL DEFAULT 0,     -- 시즌 5: 이번 시즌에 받은 기여 보상 (길드 코인, CONTRIB_MAX 까지)
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (season, user_id)
);
CREATE INDEX IF NOT EXISTS idx_gw_team_guild ON guild_war_team(season, guild_id);
-- 땅 한 칸 = 맞닿은 시·군·구 몇 곳을 묶은 것 (관장 지도와 같은 코드, codes). 전쟁이 시작될 때 참가
-- 길드 수 x 15칸으로 묶어 길드마다 15칸씩 나눠 준다 (guild_war._deal). 같은 사람을 3번 이기면 넘어가고
-- (taken_at), 한 번 넘어간 칸은 다시 못 뺏는다. guard_user 가 0 이면 AI 수비대(ai_team)가 지킨다.
CREATE TABLE IF NOT EXISTS guild_war_tile (
    season      INTEGER NOT NULL,
    region      TEXT NOT NULL,                  -- 칸 번호 ('c07')
    name        TEXT NOT NULL DEFAULT '',       -- '서울 종로구 외 3곳'
    codes       TEXT NOT NULL DEFAULT '[]',     -- 묶인 시·군·구 코드들
    guild_id    INTEGER NOT NULL,               -- 지금 주인
    guard_user  INTEGER NOT NULL,               -- 지금 지키는 사람 (0 = AI 수비대)
    home_guild  INTEGER NOT NULL,               -- 처음 주인
    ai_team     TEXT,                           -- AI 수비대의 팀 (사람이 지키면 NULL)
    ai_name     TEXT,
    ai_sprite   TEXT,
    taken_at    TEXT,                           -- 넘어간 때 (안 넘어갔으면 NULL). 넘어간 칸은 확정이다
    PRIMARY KEY (season, region)
);
CREATE INDEX IF NOT EXISTS idx_gw_tile_guild ON guild_war_tile(season, guild_id);
-- 공격 한 번 = 칸 하나에 건 관장식 승부 한 판 (battle_id = gym_battle). 판을 시작할 때 pending 으로 넣고
-- 끝나면 win / lose / draw 로 고친다 (공격한 쪽에서 본 것, 기권·시간 초과는 lose).
-- def_user·def_guild 는 **그때** 그 칸을 지키던 사람(0 = AI)과 주인이다. took = 이 판으로 칸이 넘어왔다.
CREATE TABLE IF NOT EXISTS guild_war_attack (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    season      INTEGER NOT NULL,
    region      TEXT NOT NULL,
    atk_user    INTEGER NOT NULL,
    atk_guild   INTEGER NOT NULL,
    atk_name    TEXT NOT NULL,
    def_user    INTEGER NOT NULL,
    def_guild   INTEGER NOT NULL,
    def_name    TEXT NOT NULL,
    result      TEXT NOT NULL,
    took        INTEGER NOT NULL DEFAULT 0,
    battle_id   INTEGER,
    turns       INTEGER NOT NULL DEFAULT 0,
    coins       INTEGER NOT NULL DEFAULT 0,     -- 시즌 5: 이 판으로 공격한 사람이 받은 기여 보상
    def_coins   INTEGER NOT NULL DEFAULT 0,     -- 시즌 5: 이 판을 막아 낸 사람이 받은 기여 보상
    created_at  TEXT NOT NULL,
    ended_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_gw_attack_def ON guild_war_attack(season, def_guild);
CREATE INDEX IF NOT EXISTS idx_gw_attack_atk ON guild_war_attack(season, atk_guild);
CREATE INDEX IF NOT EXISTS idx_gw_attack_region ON guild_war_attack(season, region);
CREATE INDEX IF NOT EXISTS idx_gw_attack_battle ON guild_war_attack(battle_id);
-- 시즌 6 부터 1:1 맞대결 (guild_war_match.py): 길드마다 칠 길드 · 나를 칠 길드. 1:1 이면 둘이 같고(kind 'pair'),
-- 홀수라 세 길드를 묶었으면 A->B->C->A 로 다르다(kind 'tri'). cap = 그 판의 출전 상한 (없으면 NULL).
CREATE TABLE IF NOT EXISTS guild_war_pair (
    season       INTEGER NOT NULL,
    guild_id     INTEGER NOT NULL,
    target_guild INTEGER NOT NULL,
    from_guild   INTEGER NOT NULL,
    kind         TEXT NOT NULL DEFAULT 'pair',
    cap          INTEGER,
    PRIMARY KEY (season, guild_id)
);

-- 승인이 필요한 길드에 넣어 둔 가입 신청
CREATE TABLE IF NOT EXISTS guild_request (
    guild_id    INTEGER NOT NULL REFERENCES guild(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    message     TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    PRIMARY KEY (guild_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_guild_request_u ON guild_request(user_id);
-- 채팅. user_id 가 NULL 이면 알림 줄이다 (가입·탈퇴·미션 달성).
-- **쓴 사람이 탈퇴해도 줄은 남는다** - 이름을 같이 적어 두는 까닭이다.
CREATE TABLE IF NOT EXISTS guild_chat (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id    INTEGER NOT NULL REFERENCES guild(id) ON DELETE CASCADE,
    user_id     INTEGER,
    name        TEXT NOT NULL DEFAULT '',
    body        TEXT NOT NULL,
    at          TEXT NOT NULL,
    card        TEXT NOT NULL DEFAULT ''   -- 줄이 카드면 그 모습(JSON). 친선전: 상대 구함 -> 진행 중 -> 끝
);
CREATE INDEX IF NOT EXISTS idx_guild_chat_g ON guild_chat(guild_id, id);
-- 일일 미션: 그날(KST) 그 사람이 그 미션을 얼마나 했나. done 이 되는 순간 점수가 길드에 쌓인다.
-- 길드를 나가도 그날 쌓은 점수는 그 길드에 남는다 (guild_id 로 센다).
CREATE TABLE IF NOT EXISTS guild_mission (
    guild_id    INTEGER NOT NULL REFERENCES guild(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key         TEXT NOT NULL,
    n           INTEGER NOT NULL DEFAULT 0,
    done        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, day, user_id, key)
);
-- 사람마다 따로 갖는 것: 길드 코인(길드를 옮겨도 남는다)과 마지막으로 나온 때.
CREATE TABLE IF NOT EXISTS guild_user (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    coin        INTEGER NOT NULL DEFAULT 0,
    left_at     TEXT
);
-- 길드 전용 상품을 시즌마다 몇 개 샀나 (시즌 6 부터, guild.SHOP_EXCLUSIVE - 시즌마다 한 사람이 살 수 있는 수가 있다)
CREATE TABLE IF NOT EXISTS guild_buy (
    season      INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    item_id     TEXT NOT NULL,
    n           INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (season, user_id, item_id)
);
-- 그날 받은 단계 보상. **길드가 아니라 사람에게 건다** - 길드를 옮겨 다니며
-- 같은 날 같은 단계를 두 번 받을 수 없다.
CREATE TABLE IF NOT EXISTS guild_claim (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    tier        INTEGER NOT NULL,
    at          TEXT NOT NULL,
    PRIMARY KEY (user_id, day, tier)
);
-- 코인 상점 슬롯머신 (2.1.0) 한 판씩. 운영에서 결과 비율이 확률표대로인지 보려고 남긴다.
-- prize = guild.SLOT_TABLE 의 열쇠. 꾸미기를 다 가져 대신 받은 것은 prize 'deco' 에 item 이 찍힌다.
CREATE TABLE IF NOT EXISTS guild_slot_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    at          TEXT NOT NULL,
    cost        INTEGER NOT NULL DEFAULT 0,
    prize       TEXT NOT NULL,
    item        TEXT,
    count       INTEGER NOT NULL DEFAULT 0,
    deco        TEXT,
    egg_id      INTEGER,
    egg_kind    TEXT
);
CREATE INDEX IF NOT EXISTS idx_guild_slot_log_u ON guild_slot_log(user_id, id);
CREATE INDEX IF NOT EXISTS idx_guild_slot_log_at ON guild_slot_log(at);

-- 서버가 스스로 기억해야 하는 잡다한 것. 지금은 '어떤 자료 손질까지
-- 끝냈는가' 를 적는 데 쓴다.
CREATE TABLE IF NOT EXISTS meta (
    k  TEXT PRIMARY KEY,
    v  TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- 보기 편한 판 (v_*) — 전부 UTC 로 저장된 시각을 한국시간(KST, UTC+9)으로
-- 보여준다. DB 를 브라우저(deploy/dbview.sh)로 열어 보면 created_at 같은
-- 칸이 "2026-09-03T12:06:26+00:00" 으로 나와서 지금이 몇 시인지 머릿속으로
-- 9시간을 더해야 했다.
--
-- **저장은 그대로 UTC 다.** 세션 만료·야생 쿨다운·랭킹 하루 제한 같은
-- 계산이 전부 UTC 비교에 기대고 있어서, 저장 형식을 바꾸면 옛날 행과
-- 새 행이 섞여 문자열 비교가 어긋난다. 그래서 원본 테이블은 손대지 않고,
-- **보기용 사본**만 따로 둔다. 여기서 고치고 저기서 읽는 식이 아니라
-- 순수하게 SELECT 만 하는 창이라 데이터가 상할 일이 없다.
--
-- 정의를 IF NOT EXISTS 로 두면 나중에 칸을 하나 추가해도 이미 있는
-- DB 에서는 옛 정의가 그대로 남는다. 그래서 매번 지우고 다시 만든다 -
-- view 는 저장된 자료가 없는 '질의문' 이라 지웠다 다시 만들어도 비용이
-- 없다. CREATE TABLE 을 IF NOT EXISTS 로 두는 것과는 다른 이유다.
DROP VIEW IF EXISTS v_users;
CREATE VIEW v_users AS
SELECT
    u.id, u.username, u.money, u.balls,
    (SELECT COUNT(*) FROM pokemon p WHERE p.user_id = u.id) AS pokemon_count,
    datetime(u.created_at, '+9 hours') AS created_at_kst,
    datetime(u.last_login, '+9 hours') AS last_login_kst,
    -- '마지막 접속'. last_login 은 로그인한 순간이라 그 뒤로 몇 시간을
    -- 켜 뒀는지는 안 담는다. 클라이언트는 접속해 있는 동안 90초마다
    -- 서버를 두드리므로(app.py 의 syncSeconds), 세션의 최근 last_seen 이
    -- '언제까지 게임이 떠 있었는가' 에 가장 가깝다 - 앱을 끄는 순간
    -- 서버에 알리는 절차가 따로 없어서(폴링 구조라 그런 신호 자체가
    -- 없다), 마지막으로 말을 걸어온 시각이 최선의 근사치다.
    (SELECT datetime(MAX(s.last_seen), '+9 hours')
       FROM sessions s WHERE s.user_id = u.id) AS last_seen_kst,
    u.last_ip
FROM users u;

DROP VIEW IF EXISTS v_sessions;
CREATE VIEW v_sessions AS
SELECT
    s.token_hash, s.user_id, u.username, s.device, s.ip, s.ip_real,
    datetime(s.created_at, '+9 hours') AS created_at_kst,
    datetime(s.last_seen, '+9 hours') AS last_seen_kst,
    datetime(s.expires_at, '+9 hours') AS expires_at_kst
FROM sessions s JOIN users u ON u.id = s.user_id;

DROP VIEW IF EXISTS v_pokemon;
CREATE VIEW v_pokemon AS
SELECT
    p.*, u.username,
    datetime(p.caught_at, '+9 hours') AS caught_at_kst
FROM pokemon p JOIN users u ON u.id = p.user_id;

DROP VIEW IF EXISTS v_friend;
CREATE VIEW v_friend AS
SELECT
    f.a_id, ua.username AS a_username,
    f.b_id, ub.username AS b_username,
    f.state, f.asked_by,
    datetime(f.created_at, '+9 hours') AS created_at_kst,
    datetime(f.decided_at, '+9 hours') AS decided_at_kst
FROM friend f
JOIN users ua ON ua.id = f.a_id
JOIN users ub ON ub.id = f.b_id;

DROP VIEW IF EXISTS v_friend_block;
CREATE VIEW v_friend_block AS
SELECT
    b.user_id, uu.username,
    b.target_id, ut.username AS target_username,
    datetime(b.created_at, '+9 hours') AS created_at_kst
FROM friend_block b
JOIN users uu ON uu.id = b.user_id
JOIN users ut ON ut.id = b.target_id;

-- log 는 gzip+base64 로 묶은 이벤트 목록이라 표로 보면 그냥 긴 글자
-- 뭉치다. seed/engine 도 재생용이라 여기서는 뺀다.
DROP VIEW IF EXISTS v_pvp_match;
CREATE VIEW v_pvp_match AS
SELECT
    m.id, m.kind, m.a_id, m.a_name, m.b_id, m.b_name,
    m.winner, m.turns, m.a_reward, m.b_reward, m.a_seen, m.b_seen,
    datetime(m.created_at, '+9 hours') AS created_at_kst
FROM pvp_match m;

DROP VIEW IF EXISTS v_battle_record;
CREATE VIEW v_battle_record AS
SELECT
    r.*, u.username,
    datetime(r.ended_at, '+9 hours') AS ended_at_kst
FROM battle_record r JOIN users u ON u.id = r.user_id;

DROP VIEW IF EXISTS v_rank_stat;
CREATE VIEW v_rank_stat AS
SELECT
    s.*, u.username,
    datetime(s.updated_at, '+9 hours') AS updated_at_kst
FROM rank_stat s JOIN users u ON u.id = s.user_id;

DROP VIEW IF EXISTS v_gym_clear;
CREATE VIEW v_gym_clear AS
SELECT
    c.*, u.username,
    datetime(c.first_at, '+9 hours') AS first_at_kst,
    datetime(c.last_at, '+9 hours') AS last_at_kst
FROM gym_clear c JOIN users u ON u.id = c.user_id;

DROP VIEW IF EXISTS v_server_error;
CREATE VIEW v_server_error AS
SELECT
    id, path, method, kind, detail,
    datetime(at, '+9 hours') AS at_kst
FROM server_error;

DROP VIEW IF EXISTS v_trouble;
CREATE VIEW v_trouble AS
SELECT
    t.*, u.username,
    datetime(t.at, '+9 hours') AS at_kst
FROM trouble t LEFT JOIN users u ON u.id = t.user_id;

-- login_fail.at 은 REAL(유닉스 초) 이다. 다른 표들과 저장 형식부터
-- 다르니 'unixepoch' 를 먼저 거쳐야 한다.
DROP VIEW IF EXISTS v_login_fail;
CREATE VIEW v_login_fail AS
SELECT
    key, at,
    datetime(at, 'unixepoch', '+9 hours') AS at_kst
FROM login_fail;
"""

MIGRATIONS = [
    # 어느 PC 박스에 들어 있나 (0 부터). 옛 행은 0 번 박스에 있는 셈이고,
    # 서버가 처음 볼 때 잡은 순서대로 30마리씩 나눠 담는다 (main.assign_boxes).
    ("pokemon", "box",
     "ALTER TABLE pokemon ADD COLUMN box INTEGER NOT NULL DEFAULT 0"),
    # 이 야생 한 판에서 쓰러진 내 포켓몬 id 들 (json 배열).
    # 없으면 쓰러진 애가 다시 나온다 (battle_routes 의 lost 처리를 보라).
    ("battle", "fainted",
     "ALTER TABLE battle ADD COLUMN fainted TEXT NOT NULL DEFAULT '[]'"),
    ("wild_state", "battles",
     "ALTER TABLE wild_state ADD COLUMN battles INTEGER NOT NULL DEFAULT 0"),
    ("wild_state", "wins",
     "ALTER TABLE wild_state ADD COLUMN wins INTEGER NOT NULL DEFAULT 0"),
    ("sessions", "ip_real",
     "ALTER TABLE sessions ADD COLUMN ip_real INTEGER NOT NULL DEFAULT 0"),
    ("users", "balls",
     "ALTER TABLE users ADD COLUMN balls INTEGER NOT NULL DEFAULT 10"),
    ("users", "money",
     "ALTER TABLE users ADD COLUMN money INTEGER NOT NULL DEFAULT 0"),
    ("pokemon", "hyper",
     "ALTER TABLE pokemon ADD COLUMN hyper TEXT NOT NULL DEFAULT '{}'"),
    ("pokemon", "no_evolve",
     "ALTER TABLE pokemon ADD COLUMN no_evolve INTEGER NOT NULL DEFAULT 0"),
    ("rank_stat", "fought_day",
     "ALTER TABLE rank_stat ADD COLUMN fought_day TEXT NOT NULL DEFAULT ''"),
    ("rank_stat", "fought",
     "ALTER TABLE rank_stat ADD COLUMN fought INTEGER NOT NULL DEFAULT 0"),
    ("wild_state", "walk_at",
     "ALTER TABLE wild_state ADD COLUMN walk_at TEXT"),
    # 배우려고 기다리는 기술. 네 개가 차 있으면 무엇을 잊을지 사용자가
    # 골라야 하는데, 배틀은 바탕화면에서 저 혼자 도는 중이라 그 자리에서
    # 물어볼 수가 없다. 여기 적어 두고 다음에 창을 띄운다.
    ("pokemon", "pending",
     "ALTER TABLE pokemon ADD COLUMN pending TEXT NOT NULL DEFAULT '[]'"),
    ("pokemon", "luxury",
     "ALTER TABLE pokemon ADD COLUMN luxury INTEGER NOT NULL DEFAULT 0"),
    ("pokemon", "held",
     "ALTER TABLE pokemon ADD COLUMN held TEXT"),
    # 이로치 포켓몬이 고른 색 (1.8.0). 옛 행은 NULL = 이로치 색 그대로.
    ("pokemon", "tint",
     "ALTER TABLE pokemon ADD COLUMN tint TEXT"),
    # 폼체인지 (1.13). form = 도구를 써서 바꾼 폼의 열쇠 (SKY, THERIAN, HEAT …). NULL 이면 원래 모습
    # (지니면 바뀌는 폼은 적지 않는다 - 지닌 도구로 정한다).
    ("pokemon", "form",
     "ALTER TABLE pokemon ADD COLUMN form TEXT"),
    # 테라 타입 (2.5.0 처음 판 - 가방에서 테라피스를 써서 정하던 칸). 2.5.1 부터 테라피스는 지니는 도구라 안 본다.
    ("pokemon", "tera",
     "ALTER TABLE pokemon ADD COLUMN tera TEXT"),
    # 옛 행은 전부 1 로 둔다. 그때는 걸려온 판도 점수에 들어갔으니
    # '내가 건 것' 과 구분이 없었다. 어차피 시즌 1 로 점수를 초기화한다.
    ("battle_record", "started",
     "ALTER TABLE battle_record ADD COLUMN started INTEGER NOT NULL DEFAULT 1"),
    # 시즌 2 (1.4.0)
    ("users", "title", "ALTER TABLE users ADD COLUMN title TEXT"),
    ("users", "frame", "ALTER TABLE users ADD COLUMN frame TEXT"),
    ("rank_stat", "rp",
     "ALTER TABLE rank_stat ADD COLUMN rp INTEGER NOT NULL DEFAULT 0"),
    ("rank_stat", "peak_rp",
     "ALTER TABLE rank_stat ADD COLUMN peak_rp INTEGER NOT NULL DEFAULT 0"),
    ("rank_stat", "win_day",
     "ALTER TABLE rank_stat ADD COLUMN win_day TEXT NOT NULL DEFAULT ''"),
    ("battle_record", "rp",
     "ALTER TABLE battle_record ADD COLUMN rp INTEGER NOT NULL DEFAULT 0"),
    ("battle_record", "rp_delta",
     "ALTER TABLE battle_record ADD COLUMN rp_delta INTEGER NOT NULL DEFAULT 0"),
    # 알도 파티 자리를 차지한다 (1.4.1)
    ("egg", "on_desktop",
     "ALTER TABLE egg ADD COLUMN on_desktop INTEGER NOT NULL DEFAULT 1"),
    ("egg", "slot", "ALTER TABLE egg ADD COLUMN slot INTEGER"),
    # 무엇이 들어 있는지 아는 알 (1.5.0 레이드 보상). 보통 알은 부화할
    # 때까지 종을 안 알려주지만, 레이드 알은 방금 잡은 그 포켓몬이다.
    ("egg", "known",
     "ALTER TABLE egg ADD COLUMN known INTEGER NOT NULL DEFAULT 0"),
    ("live_match", "recorded",
     "ALTER TABLE live_match ADD COLUMN recorded INTEGER NOT NULL DEFAULT 0"),
    # 시즌 3 개발 중에 만든 DB 에는 이 칸이 없다
    ("bond", "seen", "ALTER TABLE bond ADD COLUMN seen INTEGER NOT NULL DEFAULT 0"),
    # 1.9.0: 서버가 올린 글의 열쇠 (패치노트)
    ("board_post", "ref", "ALTER TABLE board_post ADD COLUMN ref TEXT"),
    # 탐험 성장치 '친화력' (1.10.5 를 내기 전에 넣었다 - 시험하던 DB 에만 이 칸이 없다)
    ("expedition_mon", "charm",
     "ALTER TABLE expedition_mon ADD COLUMN charm INTEGER NOT NULL DEFAULT 0"),
    # 1.10.3: 채팅에 놓이는 카드 (길드 친선전). 빈 글이면 보통 줄이다
    ("guild_chat", "card", "ALTER TABLE guild_chat ADD COLUMN card TEXT NOT NULL DEFAULT ''"),
    # 1.11.0: 새 기술머신 표시. 옛 행은 1 = 이미 본 것 - 올리자마자 가진 것 전부에 점이 뜨면 안 된다
    ("tm_owned", "seen", "ALTER TABLE tm_owned ADD COLUMN seen INTEGER NOT NULL DEFAULT 1"),
    # 연습판 (하루 20판 뒤의 랜덤 배틀). 옛 행은 0 = 점수판 - 그때는 20판에서 막혔다
    ("battle_record", "practice",
     "ALTER TABLE battle_record ADD COLUMN practice INTEGER NOT NULL DEFAULT 0"),
    # 연습판 대전 로그 표시 - 점수판 로그(14일)보다 빨리(2일) 치우려고. 옛 행은 0 = 점수판
    ("pvp_match", "practice",
     "ALTER TABLE pvp_match ADD COLUMN practice INTEGER NOT NULL DEFAULT 0"),
    # 꾸미기 (버전 2): 포켓몬이 쓰고 있는 장식 · 효과 {칸: 열쇠}. 옛 행은 NULL = 아무것도 안 씀
    ("pokemon", "deco", "ALTER TABLE pokemon ADD COLUMN deco TEXT"),
    # 잡은 볼 (2.5.8, 게시판 #909 '마스터볼이 사라졌다' - 어디에 썼는지 남은 것이 없었다). 잡은 길 셋(야생 볼 · 바탕화면
    # 배틀 · 아르케 전설)이 적는다. 옛 행 · 볼로 잡지 않은 것(알 · 탐험 · 선물 · 스타팅)은 NULL
    ("pokemon", "ball", "ALTER TABLE pokemon ADD COLUMN ball TEXT"),
    # 시즌 5 길드전 (게시판 #373 의견): 조커 · 개인 기여 보상. 옛 행은 0 = 조커 아님 · 받은 것 없음
    ("guild_war_team", "joker", "ALTER TABLE guild_war_team ADD COLUMN joker INTEGER NOT NULL DEFAULT 0"),
    ("guild_war_team", "earned", "ALTER TABLE guild_war_team ADD COLUMN earned INTEGER NOT NULL DEFAULT 0"),
    ("guild_war_attack", "coins", "ALTER TABLE guild_war_attack ADD COLUMN coins INTEGER NOT NULL DEFAULT 0"),
    ("guild_war_attack", "def_coins",
     "ALTER TABLE guild_war_attack ADD COLUMN def_coins INTEGER NOT NULL DEFAULT 0"),
    # 시즌 6 길드전 1:1 맞대결 (guild_war_match.py): 출전 상한에 걸려 쉬는 사람 · 판마다 별 · 쓰러뜨린 수 · 방어팀 마릿수.
    # 옛 행은 0 / NULL = 지도전 판
    ("guild_war_team", "bench", "ALTER TABLE guild_war_team ADD COLUMN bench INTEGER NOT NULL DEFAULT 0"),
    ("guild_war_attack", "stars", "ALTER TABLE guild_war_attack ADD COLUMN stars INTEGER"),
    ("guild_war_attack", "kos", "ALTER TABLE guild_war_attack ADD COLUMN kos INTEGER"),
    ("guild_war_attack", "def_size", "ALTER TABLE guild_war_attack ADD COLUMN def_size INTEGER"),
    # 풀숲 부스트 (2.1.1, boosts.py): 버닝 부스터(2.5.3 에 다시 - 선물로만) · 타입 스프레이가 언제까지 켜져 있나
    ("wild_state", "burn_until", "ALTER TABLE wild_state ADD COLUMN burn_until TEXT"),
    ("wild_state", "lure_type", "ALTER TABLE wild_state ADD COLUMN lure_type TEXT"),
    ("wild_state", "lure_until", "ALTER TABLE wild_state ADD COLUMN lure_until TEXT"),
    # 마이페이지에 적는 이메일 (2.1.1, mypage.set_email) - 비밀번호를 잊었을 때 운영자가 보는 연락처. 확인 메일은 없다
    ("users", "email", "ALTER TABLE users ADD COLUMN email TEXT"),
    # 챔피언리그 (독도, champion.py): 이 실시간 배틀이 어떤 판인가 - 'live'(친구 · 길드) / 'champion'(독도)
    ("live_match", "kind", "ALTER TABLE live_match ADD COLUMN kind TEXT NOT NULL DEFAULT 'live'"),
    # 판의 형식 (11/25 더블배틀): single = 1:1 · double = 편마다 두 마리 (common/double_battle). 독도만 더블을 연다.
    ("live_match", "fmt", "ALTER TABLE live_match ADD COLUMN fmt TEXT NOT NULL DEFAULT 'single'"),
    # 길드 깃발 (2.5.0, 시즌 6 - guild.set_flag): 24 x 24 도트 문자열(common/flag.py) · 누가 · 언제 그렸나(운영진이 내렸나).
    # 옛 행은 NULL = 깃발 없음
    ("guild", "flag", "ALTER TABLE guild ADD COLUMN flag TEXT"),
    ("guild", "flag_by", "ALTER TABLE guild ADD COLUMN flag_by INTEGER"),
    ("guild", "flag_at", "ALTER TABLE guild ADD COLUMN flag_at TEXT"),
    # 길드 공지 (12/22 게시판 #1336 - guild.set_notice): 길드원에게만 보이는 한 줄 · 누가 · 언제. 옛 행은 NULL = 공지 없음
    ("guild", "notice", "ALTER TABLE guild ADD COLUMN notice TEXT"),
    ("guild", "notice_by", "ALTER TABLE guild ADD COLUMN notice_by INTEGER"),
    ("guild", "notice_at", "ALTER TABLE guild ADD COLUMN notice_at TEXT"),
    # 이 야생이 어디서 왔나 (시즌 7 낚시): grass = 풀숲 / fish = 낚시로 낚았다. 옛 행은 'grass'.
    # 야생이 끝날 때(deps.end_wild) fish 면 풀숲 다음 시각을 건드리지 않는다
    ("wild", "src", "ALTER TABLE wild ADD COLUMN src TEXT NOT NULL DEFAULT 'grass'"),
    # 낚아서 잡은 포켓몬의 잰 무게 (시즌 7 낚시): 그램 · 표준의 몇 배 · 잰 때의 종 (진화해도 그때 종으로 적는다).
    # 낚시가 아닌 포켓몬 · 옛 행은 NULL. **배틀 · 헤비볼 · 무게 기술에는 안 쓴다** - 관리 창 한 줄과 기록뿐
    ("pokemon", "fish_g", "ALTER TABLE pokemon ADD COLUMN fish_g INTEGER"),
    ("pokemon", "fish_ratio", "ALTER TABLE pokemon ADD COLUMN fish_ratio REAL"),
    ("pokemon", "fish_species", "ALTER TABLE pokemon ADD COLUMN fish_species TEXT"),
    # 2:2 랭크 (시즌 7, 12/1 사용자 '실제 사람도 2:2'): 두 사람씩 붙는 판의 둘째 사람들 (pvp2.run_match). 옛 판은 NULL,
    # *_seen 은 1 = 본 것으로 친다 (치우기 · 안 본 대전 수가 예전 그대로)
    ("pvp_match", "a2_id", "ALTER TABLE pvp_match ADD COLUMN a2_id INTEGER"),
    ("pvp_match", "a2_name", "ALTER TABLE pvp_match ADD COLUMN a2_name TEXT"),
    ("pvp_match", "b2_id", "ALTER TABLE pvp_match ADD COLUMN b2_id INTEGER"),
    ("pvp_match", "b2_name", "ALTER TABLE pvp_match ADD COLUMN b2_name TEXT"),
    ("pvp_match", "a2_seen", "ALTER TABLE pvp_match ADD COLUMN a2_seen INTEGER NOT NULL DEFAULT 1"),
    ("pvp_match", "b2_seen", "ALTER TABLE pvp_match ADD COLUMN b2_seen INTEGER NOT NULL DEFAULT 1"),
    ("battle_record", "partner_id", "ALTER TABLE battle_record ADD COLUMN partner_id INTEGER"),
    ("battle_record", "partner_name", "ALTER TABLE battle_record ADD COLUMN partner_name TEXT"),
    ("battle_record", "foe2_id", "ALTER TABLE battle_record ADD COLUMN foe2_id INTEGER"),
    # ★ 즐겨찾기 (게시판 #1147): 1 이면 놓아주기를 막는다 (한 마리 · 여러 마리 모두 - main.release · _release_one).
    # 관리 창이 ★ 를 그리고 '★만' 으로 찾는다. 옛 행은 0 (안 붙은 것)
    ("pokemon", "favorite", "ALTER TABLE pokemon ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0"),
    # 독도 도전 받기 (12/13) - 1 이면 직접 도전(초대)을 받지 않는다. 기다리는 사람과 붙는 것은 그대로
    ("champion_member", "no_ask", "ALTER TABLE champion_member ADD COLUMN no_ask INTEGER NOT NULL DEFAULT 0"),
]

# MIGRATIONS 로 단 칸에 거는 색인. SCHEMA 는 MIGRATIONS 보다 먼저 돌아서, 거기 두면 옛 DB 에서는 칸이 아직 없어 깨진다.
#   안 본 대전 수 (pvp.unseen_count, /api/me 가 1분마다): 2:2 의 짝 · 둘째 상대도 a_seen · b_seen 처럼 색인만 읽는다
#   (칸이 큰 log 칸 뒤에 있어서 색인 없이 찾으면 판마다 log 의 넘침 페이지까지 읽는다 - 11/23 부하 줄이기 참고)
MIGRATION_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_pvp_match_a2_seen ON pvp_match(a2_id, a2_seen)",
    "CREATE INDEX IF NOT EXISTS idx_pvp_match_b2_seen ON pvp_match(b2_id, b2_seen)",
]


def using_turso():
    return bool(config.TURSO_URL)


def _open():
    """새 커넥션 하나. 스레드마다 따로 만든다."""
    if using_turso():
        import libsql
        if config.TURSO_REPLICA:
            # 붙박이 복제본: 읽기는 로컬 파일에서 하고 쓰기만 Turso 로 간다.
            # 배틀은 한 턴에도 여러 번 읽으므로 이쪽이 훨씬 빠르다.
            d = os.path.dirname(os.path.abspath(config.TURSO_REPLICA))
            if d:
                os.makedirs(d, exist_ok=True)
            return libsql.connect(config.TURSO_REPLICA,
                                  sync_url=config.TURSO_URL,
                                  auth_token=config.TURSO_TOKEN)
        # libsql:// 주소가 아니라 로컬 파일 경로를 준 경우(시험용)에는
        # 폴더가 없으면 열리지 않으므로 먼저 만들어 준다.
        if "://" not in config.TURSO_URL:
            d = os.path.dirname(os.path.abspath(config.TURSO_URL))
            if d:
                os.makedirs(d, exist_ok=True)
        return libsql.connect(config.TURSO_URL, auth_token=config.TURSO_TOKEN)

    d = os.path.dirname(os.path.abspath(config.DB_PATH))
    if d:
        os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    _tune(conn)
    return conn


# 커넥션마다 거는 설정 (11/23 부하 줄이기 - CPU 크레딧이 바닥나 30% 로 묶인 서버에서 같은 일을 덜 들여 하려고).
#   synchronous=NORMAL  WAL 에서는 커밋마다 fsync 하지 않고 체크포인트 때만 한다. 앱이 죽어도 깨지지 않고, 전원이
#                       나가면 마지막 몇 커밋만 잃을 수 있다 (SQLite 문서가 WAL 에 권하는 값). 커밋 11ms -> 1ms 아래
#   cache_size          커넥션마다 페이지 캐시 32MB (기본 2MB). 스레드마다 커넥션이라 40개면 최대 1.3GB - 8GB 기계
#   mmap_size           DB 파일을 메모리 지도로 읽는다 (읽기 복사 · 시스템 호출이 준다, 운영체제 캐시를 커넥션끼리 같이 쓴다)
#   temp_store          정렬용 임시 B-트리를 메모리에
TUNE = ("PRAGMA synchronous=NORMAL", "PRAGMA cache_size=-32768", "PRAGMA mmap_size=2147483648",
        "PRAGMA temp_store=MEMORY")


def _tune(conn):
    for sql in TUNE:
        try:
            conn.execute(sql)
        except Exception as e:                               # noqa: BLE001 - 설정이 안 먹어도 커넥션은 쓴다
            print("[db] %s 실패: %r" % (sql, e))


def connect():
    """스레드마다 커넥션 하나."""
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = _open()
        try:
            conn.execute("PRAGMA foreign_keys=ON")
        except Exception:            # noqa: BLE001 — Turso 는 이미 켜져 있다
            pass
        _local.conn = conn
    return conn


def _schema_for(conn):
    """이 백엔드에 맞는 스키마 문장들.

    원격 Turso 는 스크립트 안에 PRAGMA 가 하나라도 있으면 **스크립트 전체를
    조용히 건너뛴다.** 오류도 안 난다. 그래서 테이블이 하나도 안 생긴 채로
    서버가 뜨고, 첫 요청에서 "no such table" 로 죽는다.
    Turso 는 어차피 WAL 과 외래키를 알아서 하므로 PRAGMA 를 빼고 보낸다.
    """
    if not using_turso():
        return SCHEMA
    keep = []
    for stmt in SCHEMA.split(";"):
        t = stmt.strip()
        if t and not t.upper().startswith("PRAGMA"):
            keep.append(t)
    return ";\n".join(keep) + ";"


def init():
    conn = connect()
    conn.executescript(_schema_for(conn))
    for table, col, sql in MIGRATIONS:
        cur = conn.execute("PRAGMA table_info(%s)" % table)
        rows = cur.fetchall()
        # PRAGMA 결과도 백엔드에 따라 모양이 다르다. 이름은 두 번째 칸이다.
        have = set(r["name"] if isinstance(r, (dict, sqlite3.Row)) else r[1]
                   for r in rows)
        if have and col not in have:
            conn.execute(sql)
    for sql in MIGRATION_INDEXES:
        conn.execute(sql)
    conn.commit()


# 네트워크 너머의 DB(Turso)는 가끔 그냥 끊긴다. 그때마다 500 이 나가면
# 사용자는 "가끔 오류가 뜬다" 로만 겪는다. 몇 번 다시 해보고, 그래도 안 되면
# 그때 올린다. 재시도해도 되는 건 '읽기' 와 '한 문장짜리 쓰기' 뿐이라
# 여기서만 한다.
RETRY = 3
RETRY_WAIT = 0.25


def _transient(e):
    """다시 해보면 될 만한 오류인가."""
    t = "%s %s" % (type(e).__name__, e)
    t = t.lower()
    for word in ("hrana", "stream", "connection", "timeout", "timed out",
                 "temporarily", "reset", "broken pipe", "eof", "network",
                 "unavailable", "502", "503", "504"):
        if word in t:
            return True
    return False


def _retry(fn):
    """일시적인 실패면 잠깐 쉬었다 다시."""
    import time
    last = None
    for i in range(RETRY):
        try:
            return fn()
        except Exception as e:                              # noqa: BLE001
            if not using_turso() or not _transient(e):
                raise
            last = e
            # 끊긴 커넥션을 붙들고 있어봐야 소용없다. 버리고 새로 연다.
            try:
                conn = getattr(_local, "conn", None)
                if conn is not None:
                    conn.close()
            except Exception:                               # noqa: BLE001
                pass
            _local.conn = None
            if i < RETRY - 1:
                time.sleep(RETRY_WAIT * (i + 1))
    raise last


def q(sql, args=()):
    def go():
        cur = connect().execute(sql, args)
        rows = cur.fetchall()
        return _wrap_all(cur, rows) if using_turso() else rows
    return _retry(go)


def q1(sql, args=()):
    def go():
        cur = connect().execute(sql, args)
        row = cur.fetchone()
        return _wrap_one(cur, row) if using_turso() else row
    return _retry(go)


def run(sql, args=()):
    """한 문장 실행 + 커밋.

    한 문장짜리라 다시 해도 안전하다(모두 조건이 붙은 UPDATE 이거나
    INSERT ... ON CONFLICT 다). 그래서 일시적 실패면 다시 해본다.

    **실패하면 그 자리에서 되돌린다** (2026-10-21 22:35 운영 장애). 파이썬 sqlite3 는 쓰기 문장 앞에 트랜잭션을
    저절로 연다. 문장이 실패하면(유일 조건 위반을 부르는 쪽이 잡아서 넘기는 곳이 있다 - guild._dup …) 그 트랜잭션이
    커밋도 롤백도 안 된 채 스레드의 커넥션에 남아 **쓰기 잠금을 계속 쥔다** - 그 스레드가 다음에 쓰기를 커밋할 때까지
    다른 모든 쓰기가 15초 기다리다 'database is locked' 로 떨어졌다 (78초 동안 572건). 어떤 실패든 열린
    트랜잭션을 남기지 않도록 전부 되돌린다 (잠금 대기로 실패한 쪽은 잠금이 풀리면 다시 쓸 수 있음을 재현에서 봤다 -
    되돌려도 잃는 것이 없다).
    """
    t0 = time.time()

    def go():
        conn = connect()
        try:
            cur = conn.execute(sql, args)
            conn.commit()
        except Exception as e:
            try:
                conn.rollback()
            except Exception:                               # noqa: BLE001
                pass
            _note_failure(sql, e)
            raise
        return cur
    out = _retry(go)
    took = time.time() - t0
    if took >= SLOW_SEC:
        _log("[db 느림] %.1f초 %s" % (took, _short(sql)))
    return out


# 잠금 장애 때 어떤 문장이 먼저 실패했는지, 어떤 문장이 잠금을 오래 쥐었는지 알 수 있게 서버 로그(docker logs)에
# 남긴다 (2026-10-21). 잡아서 넘긴 실패는 server_error 에도 안 남아서 그날은 어느 문장이었는지 끝내 몰랐다.
# 잠금 대기 실패('database is locked')는 장애 때 수백 건씩 나오므로 남기지 않는다 - 그 원인이 되는 쪽만 본다.
SLOW_SEC = 2.0


def _short(sql):
    return " ".join(str(sql).split())[:120]


def _log(line):
    try:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
    except Exception:                                       # noqa: BLE001
        pass


def _note_failure(sql, e):
    if "locked" in str(e).lower():
        return
    _log("[db.run 실패] %s: %s | %s" % (type(e).__name__, str(e)[:160], _short(sql)))


# ---------------------------------------------------------------- 변환
def row_to_mon(r):
    """DB 행 -> pokelogic 이 쓰는 dict.

    메가스톤을 지녔으면 유대 미션을 마쳤는지(bonded)도 붙인다 - 마치지 않은 개체는 메가진화하지 못한다
    (10/22 사용자, battle.Fighter.mega_target). 배틀은 모두 여기를 거쳐 사람 포켓몬을 읽는다.
    """
    mon = _row_to_mon(r)
    if mon["held"] and _mega_stone(mon["held"]):
        mon["bonded"] = bool(q1("SELECT 1 FROM bond WHERE pokemon_id=? AND done_at IS NOT NULL", (mon["id"],)))
    return mon


def _mega_stone(item):
    from common import held as H
    if not H.MEGA:
        from . import deps
        deps.dex()                  # 도감을 읽어야 메가스톤 목록이 찬다 (held.register_megas)
    return H.is_mega_stone(item)


def _row_to_mon(r):
    mon = {
        "id": r["id"],
        "species": r["species"],
        "nickname": r["nickname"],
        "level": r["level"],
        "exp": r["exp"],
        "nature": r["nature"],
        "ability": r["ability"],
        "hiddenAbility": bool(r["hidden_ability"]),
        "gender": r["gender"],
        "shiny": bool(r["shiny"]),
        "happiness": r["happiness"],
        "ivs": json.loads(r["ivs"]),
        "evs": json.loads(r["evs"]),
        "moves": json.loads(r["moves"]),
        "onDesktop": bool(r["on_desktop"]),
        "slot": r["slot"],
        "metLevel": r["met_level"],
        "caughtAt": r["caught_at"],
        # 옛 DB 행에는 없을 수 있어 keys() 로 확인하고 꺼낸다
        # 지닌 도구 (1.1.0). 옛 행에는 칸이 없다.
        "held": (r["held"] if "held" in r.keys() else None) or None,
        "hyper": json.loads(r["hyper"]) if "hyper" in r.keys() and r["hyper"] else {},
        "noEvolve": bool(r["no_evolve"]) if "no_evolve" in r.keys() else False,
        "box": (r["box"] if "box" in r.keys() else 0) or 0,
        "luxury": bool(r["luxury"]) if "luxury" in r.keys() else False,
        # 배우려고 기다리는 기술 (1.1.6). 네 개가 차 있어서 무엇을 잊을지
        # 아직 못 고른 것들이다. 클라이언트가 이걸 보고 창을 띄운다.
        "pending": (json.loads(r["pending"])
                    if "pending" in r.keys() and r["pending"] else []),
        # 이로치가 고른 색 (1.8.0). **이로치일 때만** 뜻이 있다.
        "tint": (TINT.clean(r["tint"])
                 if "tint" in r.keys() and r["shiny"] else None),
        # 폼 (1.13). 도구를 써서 바꾼 모습의 열쇠
        "form": (r["form"] if "form" in r.keys() else None) or None,
        # 테라 타입 (2.5.0 처음 판 칸, 2.5.1 부터 안 본다 - 테라 타입은 지닌 테라피스, common.tera.type_of).
        "tera": (r["tera"] if "tera" in r.keys() else None) or None,
        # 꾸미기 (버전 2) {칸: 열쇠}. 앱이 걷는 도트에 얹고 효과를 그린다. 아무것도 안 쓰면 빈 dict
        "deco": _deco_of(r),
        # 깃발 들기 (2.5.0) - 그 포켓몬이 깃발 칸을 쓰면 주인이 지금 든 길드의 깃발 그림 (없으면 None)
        "decoFlag": _deco_flag(r),
        # ★ 즐겨찾기 (게시판 #1147). 붙은 포켓몬은 놓아줄 수 없다. 옛 행 · 칸이 없는 DB 는 False
        "favorite": bool(r["favorite"]) if "favorite" in r.keys() else False,
    }
    # 낚아서 잡았으면 잰 무게 (시즌 7). 낚시가 아니면 칸 자체가 없다 - 앱은 있을 때만 관리 창에 한 줄을 그린다
    fish = _fish_of(r)
    if fish:
        mon["fish"] = fish
    return mon


def _fish_of(r):
    """{g, ratio, species, kr} - 잰 때의 종 이름으로 (진화해도 '잉어킹일 때 84.2kg'). 옛 행 · 낚시가 아니면 None."""
    if "fish_g" not in r.keys() or r["fish_g"] is None:
        return None
    from . import deps
    sp = r["fish_species"] if "fish_species" in r.keys() else None
    return {"g": int(r["fish_g"]),
            "ratio": float(r["fish_ratio"]) if "fish_ratio" in r.keys() and r["fish_ratio"] is not None else None,
            "species": sp, "kr": deps.dex().name(sp) if sp else None}


def _deco_of(r):
    if "deco" not in r.keys() or not r["deco"]:
        return {}
    from . import deco
    return deco.worn(r["deco"])


def _deco_flag(r):
    """깃발 칸(flag)을 쓰는 포켓몬이면 주인 길드의 깃발 (common/flag.py 꼴). 아니면 None.
    한 사람에 한 마리만 깃발 칸을 쓸 수 있어서(장식 하나는 한 마리) 묻는 것은 사람마다 많아야 한 번이다."""
    if "flag" not in _deco_of(r) or "user_id" not in r.keys():
        return None
    from . import guild
    return guild.name_flag(r["user_id"])


def insert_mon(user_id, mon, now):
    cur = run(
        "INSERT INTO pokemon (user_id, species, nickname, level, exp, nature, ability,"
        " hidden_ability, gender, shiny, happiness, ivs, evs, moves, on_desktop, slot,"
        " met_level, caught_at, hyper, no_evolve, luxury, held, ball, fish_g, fish_ratio, fish_species)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (user_id, mon["species"], mon.get("nickname"), mon["level"], mon["exp"],
         mon["nature"], mon.get("ability"), int(bool(mon.get("hiddenAbility"))),
         mon.get("gender", "N"), int(bool(mon.get("shiny"))), mon.get("happiness", 70),
         json.dumps(mon["ivs"]), json.dumps(mon["evs"]), json.dumps(mon["moves"]),
         0, None, mon["level"], now,
         json.dumps(mon.get("hyper") or {}), int(bool(mon.get("noEvolve"))),
         int(bool(mon.get("luxury"))), mon.get("held") or None, _ball_of(mon)) + _fish_cols(mon))
    return cur.lastrowid


def _fish_cols(mon):
    """낚은 야생의 잰 무게 (fishing.hook 이 mon 에 실어 둔 fishG · fishRatio · fishSpecies). 낚시가 아니면 NULL 셋."""
    g = mon.get("fishG")
    if g is None:
        return (None, None, None)
    return (int(g), float(mon.get("fishRatio") or 0), mon.get("fishSpecies") or mon["species"])


def _ball_of(mon):
    """잡은 볼 열쇠 (store_caught 가 '_ball' 로 실어 준다). 열쇠 꼴(영문 · 숫자 · _, 24자까지)이 아니면 적지 않는다."""
    b = str(mon.get("_ball") or "").strip().upper()
    return b if b and len(b) <= 24 and b.replace("_", "").isalnum() else None
