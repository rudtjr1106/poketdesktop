# -*- coding: utf-8 -*-
"""한 번만 도는 자료 손질.

db.MIGRATIONS 는 '칸 추가' 만 한다. 없는 칸을 더하는 일이라 몇 번을 돌려도
결과가 같다. 여기 있는 것들은 다르다 — **값을 건드린다.** 두 번 돌면
돈을 두 번 주거나 없는 것을 또 지운다. 그래서 어디까지 끝냈는지 meta 에
적어 두고, 적혀 있으면 건너뛴다.

규칙 셋:
  1) 사용자에게 손해를 끼치지 않는다. 없앨 물건이 있으면 **먼저 값을
     치르고** 그다음에 지운다. 중간에 서버가 죽으면 돈은 줬는데 물건이
     남은 상태가 되는데, 그건 사용자에게 이득이라 괜찮다. 반대로는 안 된다.
  2) 자기 완결적이어야 한다. 지금 카탈로그를 쳐다보면 안 된다 — 물건을
     카탈로그에서 지우는 게 이 손질의 목적이라, 값을 카탈로그에서 찾으면
     이미 없다. 필요한 숫자는 여기 적어 둔다.
  3) 실패해도 서버는 떠야 한다. 손질 하나가 터졌다고 게임 전체가 안 되면
     더 나쁘다. 기록만 남기고 넘어간다.
"""
import datetime
import os

from . import config, db

# 없앤 회복약과 그때의 매입가. 가방에 남아 있으면 이 값으로 사 준다.
#
# 이 게임에는 배틀 밖으로 체력이 이어지지 않아서 회복약을 쓸 데가 없었다.
# 팔아서 돈으로 바꾸는 물건일 뿐이었고, 상점 '회복' 탭만 차지하고 있었다.
# 그래서 통째로 없애되, 갖고 있던 사람은 팔았을 때와 같은 돈을 받는다.
HEAL_REFUND = {
    "POTION": 100, "SUPERPOTION": 350, "HYPERPOTION": 750,
    "MAXPOTION": 1250, "FULLRESTORE": 1500,
    "ANTIDOTE": 100, "BURNHEAL": 100, "ICEHEAL": 100,
    "AWAKENING": 100, "PARALYZEHEAL": 100, "FULLHEAL": 200,
    "REVIVE": 1000, "MAXREVIVE": 2000, "SACREDASH": 25000,
    "ETHER": 600,
}


def _refund_heals(conn):
    """가방에 남은 회복약을 사 주고 지운다.

    돈을 먼저 주고 물건을 나중에 지운다. 순서가 뒤집히면 중간에 죽었을 때
    사용자가 물건도 돈도 없이 끝난다.
    """
    keys = list(HEAL_REFUND)
    marks = ",".join("?" * len(keys))
    rows = conn.execute(
        "SELECT user_id, item, count FROM bag WHERE item IN (%s) AND count > 0"
        % marks, keys).fetchall()

    owed = {}
    for r in rows:
        uid = r["user_id"] if isinstance(r, dict) else r[0]
        item = r["item"] if isinstance(r, dict) else r[1]
        cnt = r["count"] if isinstance(r, dict) else r[2]
        owed[uid] = owed.get(uid, 0) + HEAL_REFUND.get(item, 0) * cnt

    for uid, money in sorted(owed.items()):
        if money > 0:
            conn.execute("UPDATE users SET money = money + ? WHERE id=?",
                         (money, uid))
    conn.execute("DELETE FROM bag WHERE item IN (%s)" % marks, keys)
    return "%d명에게 %d원" % (len(owed), sum(owed.values()))


# 순서대로 돈다. 이름은 한 번 정하면 바꾸지 않는다 — 이름이 곧 '이미
# 돌았다' 는 표시라서, 바꾸면 다시 돈다.
def _season1_reset(conn):
    """시즌 1 을 연다. 점수와 랜덤 배틀 승패를 처음으로 되돌린다.

    이 판에서 규칙이 바뀌었다 - 이제 **내가 건 판만** 점수와 승패에
    들어간다(pvp._settle). 그전 점수는 걸려온 판까지 섞여 있어서 새 규칙과
    같은 자로 잰 값이 아니다. 그대로 두면 자는 동안 많이 걸린 사람이
    불리한 채로 시즌 1 을 시작한다.

    **건드리지 않는 것 셋.**
      · 친구 배틀 전적(fr_*) - 애초에 점수에 안 들어가는 값이다
      · earned/earned_day - 하루 상금 상한이다. 여기서 지우면 오늘 이미
        받은 사람이 상한을 한 번 더 받는다
      · battle_record - 지난 판 목록은 기록이라 남긴다. 지우고 싶은
        사람은 대전 탭에서 직접 지울 수 있다
    """
    n = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    conn.execute(
        "UPDATE rank_stat SET rating=1000, best=1000, games=0, wins=0,"
        " losses=0, draws=0, streak=0, ranked=0, updated_at=?",
        (datetime.datetime.now(datetime.timezone.utc).isoformat(),))
    return "%d명 점수 초기화" % n


def _dex_evolved(conn):
    """진화로 얻은 종을 도감에 채운다.

    1.2.3 전에는 진화해도 도감(seen)에 안 올라갔다 (evolution.apply). 잡을
    때만 올리고 있어서, 파이리를 키워 리자드가 돼도 리자드 칸이 비어 있었다.
    지금 가진 포켓몬의 종은 모두 '잡음' 이어야 한다 - 없는 줄은 그 종을
    처음 가진 시각으로 만들고, '봄' 으로만 있던 줄은 '잡음' 으로 올린다.

    잡음을 봄으로 내리는 일은 없어서 사용자에게 손해가 없다. 놓아준
    포켓몬은 행이 지워져서 되살릴 수 없다 - 가진 것만 채운다.
    """
    before = conn.execute(
        "SELECT COUNT(*) FROM seen WHERE caught=1").fetchone()[0]
    # WHERE true 는 지우면 안 된다. INSERT ... SELECT 뒤의 ON CONFLICT 를
    # SQLite 가 조인 조건으로 잘못 읽는다 (공식 문서의 UPSERT 주의 사항).
    conn.execute(
        "INSERT INTO seen (user_id, species, caught, first_at)"
        " SELECT user_id, species, 1, MIN(caught_at) FROM pokemon"
        " WHERE true GROUP BY user_id, species"
        " ON CONFLICT(user_id, species) DO UPDATE SET caught = 1")
    after = conn.execute(
        "SELECT COUNT(*) FROM seen WHERE caught=1").fetchone()[0]
    return "도감 잡음 %d -> %d" % (before, after)


# 시즌 1 보상표. **여기 숫자를 적는다** (규칙 2) - season.py 의 표가 나중에
# 바뀌어도 이미 끝난 시즌 1 의 보상은 그때 정한 그대로여야 한다.
#
# 급은 알로 가른다 (1위 전설, 2~5위 환상). 이로치사탕은 1~10위에 하나씩만 -
# 많이 뿌리면 이로치가 흔해진다. 31위부터는 보상이 없다.
# (첫 등수, 끝 등수, 칭호, 명패, 이로치사탕, 알)
S1_REWARDS = [
    (1, 1, "s1_champion", "gold", 1, "legendary"),
    (2, 5, "s1_elite", "silver", 1, "mythical"),
    (6, 10, "s1_top10", "bronze", 1, None),
    (11, 30, "s1_top30", None, 0, None),
]
S1_TITLE_KR = {
    "s1_champion": "시즌 1 챔피언", "s1_elite": "시즌 1 사천왕",
    "s1_top10": "시즌 1 TOP 10", "s1_top30": "시즌 1 상위권",
}
S1_EGG_KR = {"legendary": "전설의 포켓몬 알", "mythical": "환상의 포켓몬 알"}
S1_FRAME_KR = {"gold": "금빛 명패", "silver": "은빛 명패", "bronze": "동빛 명패"}
S1_GIFT_TITLE = "시즌 1 보상"


def _v(row, key, i):
    return row[key] if not isinstance(row, (tuple, list)) else row[i]


def _season2_open(conn):
    """시즌 1 을 닫고 시즌 2 를 연다.

    순서가 곧 안전장치다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 시즌 1 순위표를 season_result 에 옮긴다
      2) 순위대로 보상을 선물(gift)로 넣는다. 칭호·명패·이로치사탕은 사용자가
         다음에 켤 때 /api/me 가 지급하면서 '선물이 도착했습니다' 로 알린다
      3) 그다음에 점수를 비운다

    **숨은 점수(MMR)는 절반만 남긴다.** 1000 + (옛 점수 - 1000) x 0.5.
    전부 1000 으로 돌리면 시즌 초에 RP 가 실력과 상관없이 튄다. 그대로 두면
    시즌 1 의 인플레(판을 많이 건 사람이 높았다)가 그대로 넘어온다.
    RP 는 0 부터. 친구 전적·하루 상금 상한·전적 목록은 건드리지 않는다
    (시즌 1 초기화와 같은 이유).

    한 번에 커밋한다 - 중간에 터지면 run() 이 되돌리고 다음에 다시 한다.
    선물을 넣기 전에 같은 제목의 선물이 있는지 보므로 두 번 돌아도 두 번
    안 준다.
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.games, r.wins, r.losses,"
        " r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rating DESC, r.wins DESC").fetchall()

    gifts = candies = n_eggs = 0
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        title = frame = egg = None
        n = 0
        for lo, hi, t, f, c, e in S1_REWARDS:
            if lo <= i <= hi:
                title, frame, n, egg = t, f, c, e
                break
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (1,?,?,?,?,0,NULL,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2),
             _v(r, "games", 3), _v(r, "wins", 4), _v(r, "losses", 5),
             _v(r, "draws", 6), title, now))
        if title is None:
            continue            # 31위부터는 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S1_GIFT_TITLE)).fetchone():
            continue
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S1_TITLE_KR[title])
        if frame:
            bits.append(S1_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        msg = "시즌 1 을 %d위로 마쳤습니다. %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            i, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        # 한 창에 모여 뜬다. 창의 제목·말은 첫 줄 것을 쓰므로 모든 줄에 같은
        # 말을 적어 둔다. 알이 제일 큰 보상이라 맨 위에 둔다.
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S1_GIFT_TITLE, msg, now))
            gifts += 1

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    conn.execute(
        "UPDATE rank_stat SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
        " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
        " rp=0, peak_rp=0, win_day='', updated_at=?", (now,))
    conn.execute("UPDATE rank_stat SET best = rating")
    return ("시즌 1 순위 %d명 보관, 선물 %d줄 (알 %d개, 이로치사탕 %d개), %d명 점수 전환"
            % (len(rows), gifts, n_eggs, candies, n_all))


# 시즌 2 보상표. **여기 숫자를 적는다** (규칙 2) - season.py 의 표(S2_REWARDS,
# 티어 경계)가 시즌 3 에서 바뀌어도 이미 끝난 시즌 2 는 그때 정한 그대로다.
#
# **도달한 최고 티어**(peak_rp)로 준다 - 마지막 점수로 주면 막판에 안 하고
# 버티게 된다. 챔피언·사천왕은 자리라 **끝날 때의 자리**로 본다: 마스터볼
# (600 RP 이상) 안에서 RP 순 1등이 챔피언, 2~5등이 사천왕 (season.seats 와
# 같은 순서 - RP, 숨은 점수, 승수). 몬스터볼에 머문 사람은 보상이 없다.
S2_TIER_RP = [("monster", 0), ("super", 150), ("hyper", 350), ("master", 600)]
S2_SEATS = 5
# 티어 -> (칭호, 명패, 이로치사탕, 알)
S2_REWARDS = {
    "champion": ("s2_champion", "gold", 1, "legendary"),
    "elite": ("s2_elite", "silver", 1, "mythical"),
    "master": ("s2_master", "master", 1, None),
    "hyper": ("s2_hyper", None, 0, None),
    "super": ("s2_super", None, 0, None),
}
S2_TIER_KR = {"champion": "챔피언", "elite": "사천왕", "master": "마스터볼",
              "hyper": "하이퍼볼", "super": "슈퍼볼", "monster": "몬스터볼"}
S2_TITLE_KR = {"s2_champion": "시즌 2 챔피언", "s2_elite": "시즌 2 사천왕",
               "s2_master": "시즌 2 마스터볼", "s2_hyper": "시즌 2 하이퍼볼",
               "s2_super": "시즌 2 슈퍼볼"}
S2_FRAME_KR = {"gold": "금빛 명패", "silver": "은빛 명패", "master": "마스터볼 명패"}
S2_GIFT_TITLE = "시즌 2 보상"


def _s2_tier(peak):
    key = S2_TIER_RP[0][0]
    for k, need in S2_TIER_RP:
        if peak >= need:
            key = k
    return key


def _season3_open(conn):
    """시즌 2 를 닫고 시즌 3 을 연다 (2026-10-02, 메가진화·도감 업적과 함께).

    시즌 2 열기(_season2_open)와 같은 순서다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 시즌 2 순위표(RP 순)를 season_result 에 옮긴다 - 명예의 전당
      2) 최고 티어·자리대로 보상을 선물(gift)로 넣는다
      3) 그다음에 점수를 비운다

    숨은 점수(MMR)는 시즌 2 때처럼 1000 쪽으로 절반만 남긴다. RP·최고 RP 는 0,
    배치도 다시 한다. 친구 전적·하루 상금·전적 목록은 건드리지 않는다.
    같은 제목의 선물이 있으면 넣지 않으므로 두 번 돌아도 두 번 안 준다.
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.peak_rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    master_rp = S2_TIER_RP[-1][1]
    seated = gifts = candies = n_eggs = 0
    tiers = {}
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        peak = max(rp, int(_v(r, "peak_rp", 4) or 0))
        seat = None
        if rp >= master_rp and seated < S2_SEATS:
            seat = "champion" if seated == 0 else "elite"
            seated += 1
        tier = seat or _s2_tier(peak)
        tiers[tier] = tiers.get(tier, 0) + 1
        reward = S2_REWARDS.get(tier)
        title = reward[0] if reward else None
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (2,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 5), _v(r, "wins", 6), _v(r, "losses", 7),
             _v(r, "draws", 8), title, now))
        if reward is None:
            continue            # 몬스터볼은 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S2_GIFT_TITLE)).fetchone():
            continue
        title, frame, n, egg = reward
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S2_TITLE_KR[title])
        if frame:
            bits.append(S2_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        if seat:
            head = "시즌 2 를 %s 자리로 마쳤습니다 (최종 %d위)." % (S2_TIER_KR[seat], i)
        else:
            head = "시즌 2 에서 %s 티어까지 올랐습니다 (최종 %d위)." % (S2_TIER_KR[tier], i)
        msg = "%s %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            head, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S2_GIFT_TITLE, msg, now))
            gifts += 1

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    conn.execute(
        "UPDATE rank_stat SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
        " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
        " rp=0, peak_rp=0, win_day='', updated_at=?", (now,))
    conn.execute("UPDATE rank_stat SET best = rating")
    return ("시즌 2 순위 %d명 보관 (%s), 선물 %d줄 (알 %d개, 이로치사탕 %d개), %d명 점수 전환"
            % (len(rows), ", ".join("%s %d" % (S2_TIER_KR[k], v) for k, v in
                                    sorted(tiers.items())),
               gifts, n_eggs, candies, n_all))


# 시즌 3 보상표. 시즌 2 와 같은 틀이고, **여기 숫자를 적는다** (규칙 2) - season.py 의 표가
# 나중에 바뀌어도 이미 끝난 시즌 3 은 그때 정한 그대로다.
S3_TIER_RP = [("monster", 0), ("super", 150), ("hyper", 350), ("master", 600)]
S3_SEATS = 5
S3_REWARDS = {
    "champion": ("s3_champion", "gold", 1, "legendary"),
    "elite": ("s3_elite", "silver", 1, "mythical"),
    "master": ("s3_master", "master", 1, None),
    "hyper": ("s3_hyper", None, 0, None),
    "super": ("s3_super", None, 0, None),
}
S3_TIER_KR = S2_TIER_KR
S3_TITLE_KR = {"s3_champion": "시즌 3 챔피언", "s3_elite": "시즌 3 사천왕",
               "s3_master": "시즌 3 마스터볼", "s3_hyper": "시즌 3 하이퍼볼",
               "s3_super": "시즌 3 슈퍼볼"}
S3_FRAME_KR = S2_FRAME_KR
S3_GIFT_TITLE = "시즌 3 보상"


def _s3_tier(peak):
    key = S3_TIER_RP[0][0]
    for k, need in S3_TIER_RP:
        if peak >= need:
            key = k
    return key


def _season4_open(conn):
    """시즌 3 을 닫고 시즌 4 를 연다 (2026-10-17, Z기술·길드전·악당 출현과 함께).

    시즌 3 열기(_season3_open)와 같은 순서다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 시즌 3 순위표(RP 순)를 season_result 에 옮긴다 - 명예의 전당
      2) 최고 티어·자리대로 보상을 선물(gift)로 넣는다
      3) 그다음에 점수를 비운다

    숨은 점수(MMR)는 1000 쪽으로 절반만 남긴다. RP·최고 RP 는 0, 배치도 다시 한다.
    친구 전적·하루 상금·전적 목록은 건드리지 않는다. 같은 제목의 선물이 있으면 넣지
    않으므로 두 번 돌아도 두 번 안 준다.

    **이 손질은 서버가 새 판으로 뜨는 순간에 돈다.** 시즌 3 이 끝나는 때(10/17 00:00)에
    맞춰 배포해야 한다 - 먼저 올리면 그때 시즌 3 이 닫힌다.
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.peak_rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    master_rp = S3_TIER_RP[-1][1]
    seated = gifts = candies = n_eggs = 0
    tiers = {}
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        peak = max(rp, int(_v(r, "peak_rp", 4) or 0))
        seat = None
        if rp >= master_rp and seated < S3_SEATS:
            seat = "champion" if seated == 0 else "elite"
            seated += 1
        tier = seat or _s3_tier(peak)
        tiers[tier] = tiers.get(tier, 0) + 1
        reward = S3_REWARDS.get(tier)
        title = reward[0] if reward else None
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (3,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 5), _v(r, "wins", 6), _v(r, "losses", 7),
             _v(r, "draws", 8), title, now))
        if reward is None:
            continue            # 몬스터볼은 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S3_GIFT_TITLE)).fetchone():
            continue
        title, frame, n, egg = reward
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S3_TITLE_KR[title])
        if frame:
            bits.append(S3_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        if seat:
            head = "시즌 3 을 %s 자리로 마쳤습니다 (최종 %d위)." % (S3_TIER_KR[seat], i)
        else:
            head = "시즌 3 에서 %s 티어까지 올랐습니다 (최종 %d위)." % (S3_TIER_KR[tier], i)
        msg = "%s %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            head, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S3_GIFT_TITLE, msg, now))
            gifts += 1

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    conn.execute(
        "UPDATE rank_stat SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
        " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
        " rp=0, peak_rp=0, win_day='', updated_at=?", (now,))
    conn.execute("UPDATE rank_stat SET best = rating")
    return ("시즌 3 순위 %d명 보관 (%s), 선물 %d줄 (알 %d개, 이로치사탕 %d개), %d명 점수 전환"
            % (len(rows), ", ".join("%s %d" % (S3_TIER_KR[k], v) for k, v in
                                    sorted(tiers.items())),
               gifts, n_eggs, candies, n_all))


# ---- 시즌 3 첫날 0~9시(한국 시각)의 랜덤 배틀을 없던 일로 한다 ----
# 시즌 3 은 10/2 00:00 에 열렸다. 그날 패치한다는 것을 미리 알리지 않아서
# 연 직후에는 몇 사람만 있었고, 하루 20판이 UTC 날짜로 세어지던 때라 그
# 사람들은 0~9시에 스무 판, 9시에 풀린 뒤 스무 판을 또 칠 수 있었다
# (열 명이 마흔여섯 판, 한 명은 하루에 마흔 판). 운영자 결정으로 그 판들을
# 지우고, 하루도 한국 시각 자정에 바뀌게 고쳤다 (pvp._today).
#
# 시각은 UTC 로 적혀 있다 (battle_record.ended_at).
S3_VOID_FROM = "2026-10-01T15:00:00"      # 10/2 00:00 KST
S3_VOID_TO = "2026-10-02T00:00:00"        # 10/2 09:00 KST
S3_VOID_PLACEMENT = 5                     # pvp.PLACEMENT (규칙 2 - 여기 적어 둔다)
S3_VOID_SAFE_RP = 150                     # season.SAFE_RP


def _kst_day(iso):
    t = datetime.datetime.fromisoformat(iso)
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return (t.astimezone(datetime.timezone(datetime.timedelta(hours=9)))
            .strftime("%Y-%m-%d"))


def _s3_void_early(conn):
    """그 시간대에 **건** 랜덤 배틀을 지우고, 건 사람의 시즌 3 점수를 다시 쌓는다.

    1) 그 판의 전적을 지운다 - 건 쪽과 걸린 쪽 둘 다, 그리고 대전 로그.
       걸린 쪽은 원래 점수가 안 움직였으므로 전적 줄만 사라진다.
    2) 건 사람마다, **남은 판(9시 이후)을 처음부터 다시 쌓는다.** 판마다 그때
       받은 점수 변화(delta · rp_delta)는 그대로 쓰고, 시작점만 시즌을 연 직후로
       되돌린다. 상대의 그때 점수와 전력비를 남겨 두지 않아서 판마다 변화량을
       새로 셈할 수는 없다 - 그리고 그 판에서 실제로 받은 것을 바꾸는 것보다
       그대로 두는 편이 당사자에게 설명이 된다.
       바닥(0, 슈퍼볼에 닿았으면 150)은 새로 쌓는 길에서 다시 적용한다.
    3) 상금은 돌려받지 않는다 (규칙 1). 이미 썼을 수 있다.

    하루 도전 수(fought)는 건드릴 것이 없다. 그 칸은 UTC 날짜로 세고 있어서
    9시 이후에 친 판만 '10/2' 로 적혀 있고, 그 값이 곧 한국 날짜 10/2 의
    남은 판수다. 0~9시에만 친 사람은 '10/1' 로 적혀 있어서 저절로 0 이 된다.
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT id, user_id, match_id, rating, delta FROM battle_record"
        " WHERE kind='random' AND started=1 AND ended_at>=? AND ended_at<?"
        " ORDER BY id", (S3_VOID_FROM, S3_VOID_TO)).fetchall()
    if not rows:
        return "지울 판이 없다"
    start = {}                      # 사람 -> 시즌을 연 직후의 숨은 점수
    mids, ids = set(), []
    for r in rows:
        uid = _v(r, "user_id", 1)
        if uid not in start:
            start[uid] = int(_v(r, "rating", 3)) - int(_v(r, "delta", 4))
        mid = _v(r, "match_id", 2)
        if mid is not None:
            mids.add(mid)
        ids.append(_v(r, "id", 0))

    # 1) 전적과 로그
    before = conn.execute("SELECT COUNT(*) FROM battle_record").fetchone()[0]
    for rid in ids:
        conn.execute("DELETE FROM battle_record WHERE id=?", (rid,))
    for mid in sorted(mids):
        conn.execute("DELETE FROM battle_record WHERE match_id=?", (mid,))
        conn.execute("DELETE FROM pvp_match WHERE id=?", (mid,))
    gone = before - conn.execute("SELECT COUNT(*) FROM battle_record").fetchone()[0]

    # 2) 남은 판으로 다시 쌓는다
    for uid in sorted(start):
        rating = max(0, start[uid])
        best = rating
        rp = peak = games = wins = losses = draws = streak = 0
        win_day = ""
        left = conn.execute(
            "SELECT id, result, delta, rp_delta, ended_at FROM battle_record"
            " WHERE user_id=? AND kind='random' AND started=1 AND ended_at>=?"
            " ORDER BY id", (uid, S3_VOID_TO)).fetchall()
        for g in left:
            result = _v(g, "result", 1)
            new_rating = max(0, rating + int(_v(g, "delta", 2) or 0))
            floor = S3_VOID_SAFE_RP if peak >= S3_VOID_SAFE_RP else 0
            new_rp = max(floor, rp + int(_v(g, "rp_delta", 3) or 0))
            conn.execute(
                "UPDATE battle_record SET rating=?, delta=?, rp=?, rp_delta=? WHERE id=?",
                (new_rating, new_rating - rating, new_rp, new_rp - rp, _v(g, "id", 0)))
            rating, rp = new_rating, new_rp
            best, peak = max(best, rating), max(peak, rp)
            games += 1
            if result == "win":
                wins += 1
                streak = max(1, streak + 1)
                win_day = _kst_day(_v(g, "ended_at", 4))
            elif result == "lose":
                losses += 1
                streak = min(-1, streak - 1)
            else:
                draws += 1
                streak = 0
        conn.execute(
            "UPDATE rank_stat SET rating=?, games=?, wins=?, losses=?, draws=?,"
            " streak=?, best=?, ranked=?, rp=?, peak_rp=?, win_day=?, updated_at=?"
            " WHERE user_id=?",
            (rating, games, wins, losses, draws, streak, best,
             1 if games >= S3_VOID_PLACEMENT else 0, rp, peak, win_day, now, uid))
    return "%d명이 건 %d판을 지움 (전적 %d줄, 로그 %d개), 점수를 다시 쌓음" % (
        len(start), len(ids), gone, len(mids))


def _egg_slots(conn):
    """1.4.0 에 받은 알에 파티 자리를 준다.

    1.4.0 의 알은 파티 자리와 상관없이 늘 바탕화면에 있었다. 1.4.1 부터 알이
    한 자리를 차지하므로, 자리가 남는 사람은 빈 자리를 주고, 이미 여섯 마리를
    데리고 다니는 사람의 알은 박스로 옮긴다 (누구를 억지로 내리지 않는다).
    """
    rows = conn.execute("SELECT id, user_id FROM egg WHERE hatched_at IS NULL"
                        " ORDER BY id").fetchall()
    party = box = 0
    for r in rows:
        eid, uid = r[0], r[1]
        used = set(x[0] for x in conn.execute(
            "SELECT slot FROM pokemon WHERE user_id=? AND on_desktop=1", (uid,)))
        used |= set(x[0] for x in conn.execute(
            "SELECT slot FROM egg WHERE user_id=? AND on_desktop=1 AND hatched_at IS NULL"
            " AND slot IS NOT NULL AND id<>?", (uid, eid)))
        n = conn.execute("SELECT COUNT(*) FROM pokemon WHERE user_id=? AND on_desktop=1",
                         (uid,)).fetchone()[0]
        n += conn.execute("SELECT COUNT(*) FROM egg WHERE user_id=? AND on_desktop=1"
                          " AND hatched_at IS NULL AND slot IS NOT NULL AND id<>?",
                          (uid, eid)).fetchone()[0]
        free = next((i for i in range(6) if i not in used), None)
        if n < 6 and free is not None:
            conn.execute("UPDATE egg SET on_desktop=1, slot=? WHERE id=?", (free, eid))
            party += 1
        else:
            conn.execute("UPDATE egg SET on_desktop=0, slot=NULL WHERE id=?", (eid,))
            box += 1
    return "알 %d개 파티, %d개 박스" % (party, box)


def _mmr_recenter(conn):
    """숨은 점수를 1000 으로 맞춘다 (기대 승률에 전력을 넣으면서).

    지금까지의 숨은 점수는 전력을 모르는 Elo 라 **전력 우위가 이미 쌓여 있다**
    (운영 76명: 숨은 점수와 팀 전력의 상관 0.59). 이제 기대 승률이 숨은 점수에
    전력비를 따로 곱하므로(season.expected), 그대로 두면 센 팀은 전력을 두 번
    세어 이겨도 거의 못 받고 지면 크게 잃는다. 1000 에서 다시 쌓으면 숨은
    점수에는 전력으로 설명 안 되는 팀 실력만 남는다 (K=32 라 며칠이면 자리 잡는다).

    **건드리지 않는 것.** RP·최고 RP·티어·승패·연승 - 보이는 것은 그대로다.
    best 는 시즌 1 까지 쓰던 칸이라 같이 맞춘다.
    """
    n = conn.execute("SELECT COUNT(*) FROM rank_stat WHERE rating<>1000").fetchone()[0]
    conn.execute("UPDATE rank_stat SET rating=1000, best=1000")
    return "%d명 숨은 점수 1000" % n


def _box_overflow(conn):
    """1.9.1: 30마리를 넘겨 담긴 박스를 푼다.

    새로 얻은 포켓몬이 늘 0번 박스로 가서(자리 있는 박스를 찾지 않았다) 한
    박스에 수십~수백 마리가 들어 있었다. **박스마다 먼저 들어온 30마리는 그대로
    두고**, 넘친 것(나중에 얻은 것)을 번호가 낮은 자리 있는 박스로 옮긴다.
    데리고 다니는 포켓몬은 박스를 차지하지 않으므로 건드리지 않는다.
    """
    size, count = int(config.BOX_SIZE), int(config.BOX_COUNT)
    users = [r[0] for r in conn.execute(
        "SELECT DISTINCT user_id FROM pokemon WHERE on_desktop=0"
        " GROUP BY user_id, box HAVING COUNT(*) > ?", (size,)).fetchall()]
    moved = 0
    for uid in users:
        rows = conn.execute("SELECT id, box FROM pokemon WHERE user_id=? AND on_desktop=0"
                            " ORDER BY id", (uid,)).fetchall()
        used, extra = {}, []
        for pid, box in rows:
            box = int(box or 0)
            if used.get(box, 0) < size:
                used[box] = used.get(box, 0) + 1
            else:
                extra.append(pid)
        for pid in extra:
            no = next((n for n in range(count) if used.get(n, 0) < size), None)
            if no is None:
                break                          # 박스가 전부 찼다 (보유 상한상 없을 일)
            conn.execute("UPDATE pokemon SET box=? WHERE id=?", (no, pid))
            used[no] = used.get(no, 0) + 1
            moved += 1
    return "유저 %d명, 포켓몬 %d마리를 자리 있는 박스로" % (len(users), moved)


# 2.0.3: 안산시 상록구(41271)의 관장이 타로(lacey) -> WhiteSna(시즌 챔피언 관장, PR #11). 클리어 기록은 지역으로
# 남아서 타로를 이긴 사람에게 새 관장도 깬 것으로 보였고 첫 승리 상금도 없었다 (사용자 11/02 '미클리어로').
GYM_SWAPS = [("41271", "lacey")]          # (지역, 그 자리의 옛 관장)


def _gym_swap_reset(conn):
    """관장이 바뀐 자리의 옛 관장 클리어 기록을 지운다 - 그 사람들에게 그 지역은 다시 미클리어 (첫 승리 상금도 다시).

    관장 몇 곳 이겼나(키스톤 8곳 · 관장 탭 · 마이페이지)에서도 하나 빠진다. 운영 11/02: 33명, 모두 208곳 넘게
    이겨서 키스톤은 그대로다. 옛 관장과 하던 판은 접는다 - 이기면 이제 없는 트레이너를 찾다가 오류가 난다.
    """
    cleared = fights = 0
    for region, old in GYM_SWAPS:
        cleared += conn.execute("DELETE FROM gym_clear WHERE region=? AND trainer=?", (region, old)).rowcount
        fights += conn.execute("UPDATE gym_battle SET state='done', result='expired'"
                               " WHERE region=? AND trainer=? AND state='active'", (region, old)).rowcount
    return "클리어 %d줄 지움 · 하던 판 %d개 접음" % (cleared, fights)


# 시즌 5 챔피언 지우(본인 캐릭터)가 청주시 상당구(43111) -> 동대문구(11230)로 이사하고, 동대문구의 동백(melli)이
# 청주시 상당구로 갔다 (tools/build_gyms.py FIXED movedFrom). 클리어 기록은 관장을 따라간다 (사용자 11/18):
#   - 동대문구에서 동백을 이긴 기록 -> 청주시 상당구 동백을 이긴 것으로 옮긴다 (같은 사람을 이겼다)
#   - 새 동대문구 지우는 모두가 다시 깬다 - 청주시 상당구에서 옛 지우를 이긴 기록도 지운다 (첫 승리 상금도 다시)
GYM_MOVES = [("11230", "43111", "melli")]  # (떠나는 자리, 가는 자리, 옮겨 가는 관장)


def _gym_move_jiwoo(conn):
    """관장이 자리를 옮긴 만큼 클리어 기록을 옮기고, 새 관장 자리는 모두 미클리어로.

    가는 자리(43111)의 옛 기록(옛 지우)은 먼저 지우고, 떠나는 자리(11230)에서 옮겨 가는 관장(동백)을 이긴 기록만
    가는 자리로 옮긴다. 떠나는 자리에 남은 기록(그 전 배치의 다른 관장)도 지운다 - 거기는 이제 새 지우다.
    두 자리에서 하던 판은 접는다 (상대가 바뀌었다). 관장 몇 곳 이겼나는 동백을 이긴 사람은 그대로(옮겨 갔다),
    옛 지우를 이긴 사람은 하나 빠진다. 챔피언리그 참가 자격은 한 번 얻으면 그대로다 (champion.qualify).
    """
    moved = dropped = fights = 0
    for src, dst, who in GYM_MOVES:
        fights += conn.execute("UPDATE gym_battle SET state='done', result='expired'"
                               " WHERE state='active' AND region IN (?, ?)", (src, dst)).rowcount
        dropped += conn.execute("DELETE FROM gym_clear WHERE region=?", (dst,)).rowcount
        moved += conn.execute("UPDATE gym_clear SET region=? WHERE region=? AND trainer=?", (dst, src, who)).rowcount
        dropped += conn.execute("DELETE FROM gym_clear WHERE region=?", (src,)).rowcount
    return "클리어 %d줄 옮김 · %d줄 지움 · 하던 판 %d개 접음" % (moved, dropped, fights)


# 시즌 7 챔피언 WhiteSna: 이미 관장(안산시 상록구)이라 자리를 더 만들지 않고 그 관장을 시즌 7 우승 파티로 바꿨다
# (사용자 12/30). 상대가 달라졌으니 지우 때처럼 모두 다시 깬다 - 첫 승리 상금도 다시.
GYM_REMATCH = ("41271",)


def _gym_rematch_whitesna(conn):
    """파티가 통째로 바뀐 관장 자리를 모두 미클리어로 되돌리고, 그 자리에서 하던 판을 접는다.

    하던 판에는 옛 파티가 통째로 저장돼 있어서 접지 않으면 옛 파티를 이기고 새 관장을 깬 것이 된다.
    챔피언리그 참가 자격은 한 번 얻으면 그대로다 (champion.qualify).
    """
    cleared = fights = 0
    for region in GYM_REMATCH:
        cleared += conn.execute("DELETE FROM gym_clear WHERE region=?", (region,)).rowcount
        fights += conn.execute("UPDATE gym_battle SET state='done', result='expired'"
                               " WHERE region=? AND state='active'", (region,)).rowcount
    return "클리어 %d줄 지움 · 하던 판 %d개 접음" % (cleared, fights)


# 버전 2 감사의 선물 (게시판 공지 10/30 '업데이트와 동시에 모든 분께 기본 이펙트(발자국)를 하나씩').
PAW_GIFT = "fx_paw"
PAW_GIFT_TITLE = "감사의 선물"
PAW_GIFT_MSG = ("늘 포스크탑을 즐겨 주셔서 고맙습니다. 꾸미기 효과 '발자국' 을 드립니다. "
                "가방의 '꾸미기' 주머니에 들어갑니다 - 거기서나 바탕화면 포켓몬 우클릭 '꾸미기...' 에서 "
                "씌우면 걸어간 자리에 발자국이 찍힙니다.")


def _v2_paw_gift(conn):
    """버전 2 가 뜨는 순간 있는 계정 모두에게 꾸미기 효과 '발자국' 을 선물함으로 넣는다.

    선물함(kind 'deco')으로 넣는다 - 받을 때 deco.grant 가 가방의 꾸미기 주머니에 넣는다 (길드전 꾸미기 보상과 같은 길).
    그 뒤에 만든 계정은 받지 않는다. 같은 선물이 이미 있는 계정은 건너뛰므로 두 번 돌아도 두 번 안 준다.
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    cur = conn.execute(
        "INSERT INTO gift (user_id, kind, item_id, count, title, message, created_at)"
        " SELECT u.id, 'deco', ?, 1, ?, ?, ? FROM users u"
        " WHERE NOT EXISTS (SELECT 1 FROM gift g WHERE g.user_id=u.id AND g.kind='deco'"
        " AND g.item_id=? AND g.title=?)",
        (PAW_GIFT, PAW_GIFT_TITLE, PAW_GIFT_MSG, now, PAW_GIFT, PAW_GIFT_TITLE))
    return "%d명에게 발자국" % cur.rowcount


# 시즌 4 보상표. 시즌 3 과 같은 틀이고, **여기 숫자를 적는다** (규칙 2). 시즌 4 부터 맨 위 다섯 자리에
# 도구를 더 준다 (season.S4_ITEMS, 2026-10-18 사용자 결정) - 1등 타입 확정 기술머신 뽑기권, 2~5등 랜덤 기술머신 뽑기권.
# 1등의 관장 등록(season.S4_PERKS)은 운영자가 따로 들어준다 - 선물로 넣을 것이 없다.
S4_TIER_RP = S3_TIER_RP
S4_SEATS = S3_SEATS
S4_MIG_REWARDS = {
    "champion": ("s4_champion", "gold", 1, "legendary"),
    "elite": ("s4_elite", "silver", 1, "mythical"),
    "master": ("s4_master", "master", 1, None),
    "hyper": ("s4_hyper", None, 0, None),
    "super": ("s4_super", None, 0, None),
}
S4_MIG_ITEMS = {
    "champion": (("RANKTICKETTMTYPE", 1, "타입 확정 기술머신 뽑기권"),),
    "elite": (("RANKTICKETTM", 1, "랜덤 기술머신 뽑기권"),),
}
S4_TITLE_KR = {"s4_champion": "시즌 4 챔피언", "s4_elite": "시즌 4 사천왕",
               "s4_master": "시즌 4 마스터볼", "s4_hyper": "시즌 4 하이퍼볼",
               "s4_super": "시즌 4 슈퍼볼"}
S4_GIFT_TITLE = "시즌 4 보상"


def _season5_open(conn):
    """시즌 4 를 닫고 시즌 5 를 연다 (2026-11-01, 버전 2 와 함께 - 랭크 AI · 같은 도구 한 마리 · 점수 폭 · 조커).

    시즌 4 열기(_season4_open)와 같은 순서다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 시즌 4 순위표(RP 순)를 season_result 에 옮긴다 - 명예의 전당
      2) 최고 티어·자리대로 보상을 선물(gift)로 넣는다 - 맨 위 다섯 자리에는 기술머신 뽑기권도 (S4_MIG_ITEMS)
      3) 그다음에 점수를 비운다

    **이 손질은 서버가 새 판으로 뜨는 순간에 돈다** - 그때 시즌 4 가 닫힌다.
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.peak_rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    master_rp = S4_TIER_RP[-1][1]
    seated = gifts = candies = n_eggs = tickets = 0
    tiers = {}
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        peak = max(rp, int(_v(r, "peak_rp", 4) or 0))
        seat = None
        if rp >= master_rp and seated < S4_SEATS:
            seat = "champion" if seated == 0 else "elite"
            seated += 1
        tier = seat or _s3_tier(peak)
        tiers[tier] = tiers.get(tier, 0) + 1
        reward = S4_MIG_REWARDS.get(tier)
        title = reward[0] if reward else None
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (4,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 5), _v(r, "wins", 6), _v(r, "losses", 7),
             _v(r, "draws", 8), title, now))
        if reward is None:
            continue            # 몬스터볼은 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S4_GIFT_TITLE)).fetchone():
            continue
        title, frame, n, egg = reward
        extra = S4_MIG_ITEMS.get(tier, ())
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S4_TITLE_KR[title])
        if frame:
            bits.append(S2_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        for _item, cnt, kr in extra:
            bits.append("%s %d장" % (kr, cnt))
        if seat:
            head = "시즌 4 를 %s 자리로 마쳤습니다 (최종 %d위)." % (S2_TIER_KR[seat], i)
        else:
            head = "시즌 4 에서 %s 티어까지 올랐습니다 (최종 %d위)." % (S2_TIER_KR[tier], i)
        msg = "%s %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            head, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        if seat == "champion":
            msg += " 관장 등록은 따로 안내해 드립니다."
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for item, cnt, _kr in extra:
            lines.append(("item", item, cnt))
            tickets += cnt
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S4_GIFT_TITLE, msg, now))
            gifts += 1

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    conn.execute(
        "UPDATE rank_stat SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
        " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
        " rp=0, peak_rp=0, win_day='', updated_at=?", (now,))
    conn.execute("UPDATE rank_stat SET best = rating")
    return ("시즌 4 순위 %d명 보관 (%s), 선물 %d줄 (알 %d개, 이로치사탕 %d개, 뽑기권 %d장), %d명 점수 전환"
            % (len(rows), ", ".join("%s %d" % (S2_TIER_KR[k], v) for k, v in
                                    sorted(tiers.items())),
               gifts, n_eggs, candies, tickets, n_all))


# 시즌 5 보상표. 시즌 4 와 같은 틀 · 같은 도구 (season.S5_REWARDS · S5_ITEMS - **여기 숫자를 적는다**, 규칙 2).
# 1등의 관장 등록(season.S5_PERKS)은 운영자가 따로 들어준다 - 선물로 넣을 것이 없다.
S5_TIER_RP = S4_TIER_RP
S5_SEATS = S4_SEATS
S5_MIG_REWARDS = {
    "champion": ("s5_champion", "gold", 1, "legendary"),
    "elite": ("s5_elite", "silver", 1, "mythical"),
    "master": ("s5_master", "master", 1, None),
    "hyper": ("s5_hyper", None, 0, None),
    "super": ("s5_super", None, 0, None),
}
S5_MIG_ITEMS = {
    "champion": (("RANKTICKETTMTYPE", 1, "타입 확정 기술머신 뽑기권"),),
    "elite": (("RANKTICKETTM", 1, "랜덤 기술머신 뽑기권"),),
}
S5_TITLE_KR = {"s5_champion": "시즌 5 챔피언", "s5_elite": "시즌 5 사천왕",
               "s5_master": "시즌 5 마스터볼", "s5_hyper": "시즌 5 하이퍼볼",
               "s5_super": "시즌 5 슈퍼볼"}
S5_GIFT_TITLE = "시즌 5 보상"


def _season6_open(conn):
    """시즌 5 를 닫고 시즌 6 을 연다 (2026-11-16, 2.5.0 과 함께 - 길드전 1:1 · 아르케).

    시즌 5 열기(_season5_open)와 같은 순서 · 같은 틀이다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 시즌 5 순위표(RP 순)를 season_result 에 옮긴다 - 명예의 전당
      2) 최고 티어·자리대로 보상을 선물(gift)로 넣는다 - 맨 위 다섯 자리에는 기술머신 뽑기권도 (S5_MIG_ITEMS)
      3) 그다음에 점수를 비운다

    **이 손질은 서버가 새 판으로 뜨는 순간에 돈다** - 그때 시즌 5 가 닫힌다 (자정에 맞춰 배포).
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.peak_rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    master_rp = S5_TIER_RP[-1][1]
    seated = gifts = candies = n_eggs = tickets = 0
    tiers = {}
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        peak = max(rp, int(_v(r, "peak_rp", 4) or 0))
        seat = None
        if rp >= master_rp and seated < S5_SEATS:
            seat = "champion" if seated == 0 else "elite"
            seated += 1
        tier = seat or _s3_tier(peak)
        tiers[tier] = tiers.get(tier, 0) + 1
        reward = S5_MIG_REWARDS.get(tier)
        title = reward[0] if reward else None
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (5,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 5), _v(r, "wins", 6), _v(r, "losses", 7),
             _v(r, "draws", 8), title, now))
        if reward is None:
            continue            # 몬스터볼은 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S5_GIFT_TITLE)).fetchone():
            continue
        title, frame, n, egg = reward
        extra = S5_MIG_ITEMS.get(tier, ())
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S5_TITLE_KR[title])
        if frame:
            bits.append(S2_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        for _item, cnt, kr in extra:
            bits.append("%s %d장" % (kr, cnt))
        if seat:
            head = "시즌 5 를 %s 자리로 마쳤습니다 (최종 %d위)." % (S2_TIER_KR[seat], i)
        else:
            head = "시즌 5 에서 %s 티어까지 올랐습니다 (최종 %d위)." % (S2_TIER_KR[tier], i)
        msg = "%s %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            head, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        if seat == "champion":
            msg += " 관장 등록은 따로 안내해 드립니다."
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for item, cnt, _kr in extra:
            lines.append(("item", item, cnt))
            tickets += cnt
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S5_GIFT_TITLE, msg, now))
            gifts += 1

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    conn.execute(
        "UPDATE rank_stat SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
        " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
        " rp=0, peak_rp=0, win_day='', updated_at=?", (now,))
    conn.execute("UPDATE rank_stat SET best = rating")
    return ("시즌 5 순위 %d명 보관 (%s), 선물 %d줄 (알 %d개, 이로치사탕 %d개, 뽑기권 %d장), %d명 점수 전환"
            % (len(rows), ", ".join("%s %d" % (S2_TIER_KR[k], v) for k, v in
                                    sorted(tiers.items())),
               gifts, n_eggs, candies, tickets, n_all))


# 시즌 6 보상표. 시즌 5 와 같은 틀 · 같은 도구 (season.S6_REWARDS · S6_ITEMS - **여기 숫자를 적는다**, 규칙 2).
# 1등의 관장 등록(season.S6_PERKS)은 운영자가 따로 들어준다 - 선물로 넣을 것이 없다.
S6_TIER_RP = S5_TIER_RP
S6_SEATS = S5_SEATS
S6_MIG_REWARDS = {
    "champion": ("s6_champion", "gold", 1, "legendary"),
    "elite": ("s6_elite", "silver", 1, "mythical"),
    "master": ("s6_master", "master", 1, None),
    "hyper": ("s6_hyper", None, 0, None),
    "super": ("s6_super", None, 0, None),
}
S6_MIG_ITEMS = {
    "champion": (("RANKTICKETTMTYPE", 1, "타입 확정 기술머신 뽑기권"),),
    "elite": (("RANKTICKETTM", 1, "랜덤 기술머신 뽑기권"),),
}
S6_TITLE_KR = {"s6_champion": "시즌 6 챔피언", "s6_elite": "시즌 6 사천왕",
               "s6_master": "시즌 6 마스터볼", "s6_hyper": "시즌 6 하이퍼볼",
               "s6_super": "시즌 6 슈퍼볼"}
S6_GIFT_TITLE = "시즌 6 보상"


def _season7_open(conn):
    """시즌 6 을 닫고 시즌 7 을 연다 (2026-12-01 - 2:2 랭크 · 낚시 · 열매 텃밭 · 숨바꼭질).

    시즌 6 열기(_season6_open)와 같은 순서 · 같은 틀이다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 시즌 6 순위표(RP 순)를 season_result 에 옮긴다 - 명예의 전당
      2) 최고 티어·자리대로 보상을 선물(gift)로 넣는다 - 맨 위 다섯 자리에는 기술머신 뽑기권도 (S6_MIG_ITEMS)
      3) 그다음에 점수를 비운다

    **1:1 랭크(rank_stat)만 닫는다.** 2:2 랭크(rank2_stat, pvp2)는 시즌 7 에 처음 열려 시즌 6 기록이 없다 -
    여기서 건드리지 않는다. 시즌 7 을 닫는 손질(시즌 8 열기)은 rank2_stat 도 보관 · 초기화해야 한다.

    **이 손질은 서버가 새 판으로 뜨는 순간에 돈다** - 그때 시즌 6 이 닫힌다 (자정에 맞춰 배포).
    """
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.peak_rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    master_rp = S6_TIER_RP[-1][1]
    seated = gifts = candies = n_eggs = tickets = 0
    tiers = {}
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        peak = max(rp, int(_v(r, "peak_rp", 4) or 0))
        seat = None
        if rp >= master_rp and seated < S6_SEATS:
            seat = "champion" if seated == 0 else "elite"
            seated += 1
        tier = seat or _s3_tier(peak)
        tiers[tier] = tiers.get(tier, 0) + 1
        reward = S6_MIG_REWARDS.get(tier)
        title = reward[0] if reward else None
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (6,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 5), _v(r, "wins", 6), _v(r, "losses", 7),
             _v(r, "draws", 8), title, now))
        if reward is None:
            continue            # 몬스터볼은 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S6_GIFT_TITLE)).fetchone():
            continue
        title, frame, n, egg = reward
        extra = S6_MIG_ITEMS.get(tier, ())
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S6_TITLE_KR[title])
        if frame:
            bits.append(S2_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        for _item, cnt, kr in extra:
            bits.append("%s %d장" % (kr, cnt))
        if seat:
            head = "시즌 6 을 %s 자리로 마쳤습니다 (최종 %d위)." % (S2_TIER_KR[seat], i)
        else:
            head = "시즌 6 에서 %s 티어까지 올랐습니다 (최종 %d위)." % (S2_TIER_KR[tier], i)
        msg = "%s %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            head, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        if seat == "champion":
            msg += " 관장 등록은 따로 안내해 드립니다."
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for item, cnt, _kr in extra:
            lines.append(("item", item, cnt))
            tickets += cnt
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S6_GIFT_TITLE, msg, now))
            gifts += 1

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    conn.execute(
        "UPDATE rank_stat SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
        " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
        " rp=0, peak_rp=0, win_day='', updated_at=?", (now,))
    conn.execute("UPDATE rank_stat SET best = rating")
    return ("시즌 6 순위 %d명 보관 (%s), 선물 %d줄 (알 %d개, 이로치사탕 %d개, 뽑기권 %d장), %d명 점수 전환"
            % (len(rows), ", ".join("%s %d" % (S2_TIER_KR[k], v) for k, v in
                                    sorted(tiers.items())),
               gifts, n_eggs, candies, tickets, n_all))


# 시즌 7 보상표. 시즌 6 과 같은 틀 · 같은 도구 (season.S7_REWARDS · S7_ITEMS - **여기 숫자를 적는다**, 규칙 2).
# 1등의 관장 등록(season.S7_PERKS)은 운영자가 따로 들어준다 - 선물로 넣을 것이 없다. 1:1 랭크만 - 2:2 랭크는 보상이 없다.
S7_TIER_RP = S6_TIER_RP
S7_SEATS = S6_SEATS
S7_MIG_REWARDS = {
    "champion": ("s7_champion", "gold", 1, "legendary"),
    "elite": ("s7_elite", "silver", 1, "mythical"),
    "master": ("s7_master", "master", 1, None),
    "hyper": ("s7_hyper", None, 0, None),
    "super": ("s7_super", None, 0, None),
}
S7_MIG_ITEMS = {
    "champion": (("RANKTICKETTMTYPE", 1, "타입 확정 기술머신 뽑기권"),),
    "elite": (("RANKTICKETTM", 1, "랜덤 기술머신 뽑기권"),),
}
S7_TITLE_KR = {"s7_champion": "시즌 7 챔피언", "s7_elite": "시즌 7 사천왕",
               "s7_master": "시즌 7 마스터볼", "s7_hyper": "시즌 7 하이퍼볼",
               "s7_super": "시즌 7 슈퍼볼"}
S7_GIFT_TITLE = "시즌 7 보상"
# 시즌 7 을 닫았다는 표시 (meta). 손질 끝 표시(mig:0400-...)는 이 함수가 돌아온 **뒤에** 적혀서, 함수를 곧바로 두 번
# 부르면 점수를 두 번 반으로 깎는다 (0390 까지의 손질이 그렇다). 같은 트랜잭션에 적어 두고, 있으면 아무것도 안 한다.
S7_CLOSED_KEY = "season:7:closed"


def _s7_tier(rp):
    key = S7_TIER_RP[0][0]
    for k, need in S7_TIER_RP:
        if rp >= need:
            key = k
    return key


def _season8_open(conn):
    """시즌 7 을 닫고 시즌 8 을 연다 (2026-12-16 - 2:2 랭크가 한 사람 대 한 사람 · 시간의 균열).

    시즌 7 열기(_season7_open)와 같은 순서 · 같은 틀이다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 1:1 시즌 7 순위표(RP 순)를 season_result 에 옮긴다 - 명예의 전당
      2) 최고 티어·자리대로 보상을 선물(gift)로 넣는다 - 맨 위 다섯 자리에는 기술머신 뽑기권도 (S7_MIG_ITEMS)
      3) 2:2 시즌 7 순위표(rank2_stat, RP 순)를 season_result2 에 옮긴다 - **선물은 없다** (시즌 7 에 2:2 보상은 없다고
         알렸다). 티어는 2:2 순위표가 보이던 그대로 끝날 때의 RP 로 (2:2 에는 챔피언 · 사천왕 자리가 없다)
      4) 그다음에 두 장부의 점수를 같은 식으로 비운다 - 숨은 점수는 1000 쪽으로 절반, RP · 판수 · 연승 · 배치 · 첫 승 날짜는
         0. 하루 판수(fought · fought_day)는 그날의 한도라 그대로 둔다 (1:1 과 같다).

    두 번 불러도 아무것도 하지 않는다 (S7_CLOSED_KEY). 중간에 터지면 run() 이 통째로 되돌린다.

    **이 손질은 서버가 새 판으로 뜨는 순간에 돈다** - 그때 시즌 7 이 닫힌다 (자정에 맞춰 배포).
    """
    if conn.execute("SELECT 1 FROM meta WHERE k=?", (S7_CLOSED_KEY,)).fetchone():
        return "시즌 7 은 이미 닫았다 - 건너뜀"
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.peak_rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    master_rp = S7_TIER_RP[-1][1]
    seated = gifts = candies = n_eggs = tickets = 0
    tiers = {}
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        peak = max(rp, int(_v(r, "peak_rp", 4) or 0))
        seat = None
        if rp >= master_rp and seated < S7_SEATS:
            seat = "champion" if seated == 0 else "elite"
            seated += 1
        tier = seat or _s7_tier(peak)
        tiers[tier] = tiers.get(tier, 0) + 1
        reward = S7_MIG_REWARDS.get(tier)
        title = reward[0] if reward else None
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (7,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 5), _v(r, "wins", 6), _v(r, "losses", 7),
             _v(r, "draws", 8), title, now))
        if reward is None:
            continue            # 몬스터볼은 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S7_GIFT_TITLE)).fetchone():
            continue
        title, frame, n, egg = reward
        extra = S7_MIG_ITEMS.get(tier, ())
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S7_TITLE_KR[title])
        if frame:
            bits.append(S2_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        for _item, cnt, kr in extra:
            bits.append("%s %d장" % (kr, cnt))
        if seat:
            head = "시즌 7 을 %s 자리로 마쳤습니다 (최종 %d위)." % (S2_TIER_KR[seat], i)
        else:
            head = "시즌 7 에서 %s 티어까지 올랐습니다 (최종 %d위)." % (S2_TIER_KR[tier], i)
        msg = "%s %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            head, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        if seat == "champion":
            msg += " 관장 등록은 따로 안내해 드립니다."
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for item, cnt, _kr in extra:
            lines.append(("item", item, cnt))
            tickets += cnt
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S7_GIFT_TITLE, msg, now))
            gifts += 1

    # 2:2 랭크 (시즌 7 에 처음 열었다) - 보관만, 선물 없음. 순서는 pvp2.ranking 과 같다.
    rows2 = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank2_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    tiers2 = {}
    for i, r in enumerate(rows2, 1):
        rp = int(_v(r, "rp", 3) or 0)
        tier = _s7_tier(rp)
        tiers2[tier] = tiers2.get(tier, 0) + 1
        conn.execute(
            "INSERT INTO season_result2 (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (7,?,?,?,?,?,?,?,?,?,?,NULL,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (_v(r, "user_id", 0), i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 4), _v(r, "wins", 5), _v(r, "losses", 6),
             _v(r, "draws", 7), now))

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    n_all2 = conn.execute("SELECT COUNT(*) FROM rank2_stat").fetchone()[0]
    for table in ("rank_stat", "rank2_stat"):
        conn.execute(
            "UPDATE %s SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
            " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
            " rp=0, peak_rp=0, win_day='', updated_at=?" % table, (now,))
        conn.execute("UPDATE %s SET best = rating" % table)
    conn.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (S7_CLOSED_KEY, now))

    def _tally(t):
        return ", ".join("%s %d" % (S2_TIER_KR[k], v) for k, v in sorted(t.items()))
    return ("시즌 7 순위 %d명 보관 (%s), 선물 %d줄 (알 %d개, 이로치사탕 %d개, 뽑기권 %d장), %d명 점수 전환"
            " · 2:2 순위 %d명 보관 (%s) - 선물 없음, %d명 점수 전환"
            % (len(rows), _tally(tiers), gifts, n_eggs, candies, tickets, n_all,
               len(rows2), _tally(tiers2), n_all2))


# ---- 2:2 랭크를 닫는 몫 (시즌 8 부터 칭호를 준다)
S8_DOUBLE_TITLES = {"champion": ("s8_dchampion", "시즌 8 더블 챔피언"), "elite": ("s8_delite", "시즌 8 더블 사천왕")}
S8_DOUBLE_GIFT_TITLE = "시즌 8 2:2 랭크 보상"


def _double_close(conn, no, now, titles, gift_title):
    """끝나는 시즌 no 의 2:2 순위를 season_result2 에 옮기고 맨 위 다섯 자리에 칭호를 선물로 넣는다 (12/27 사용자, #1374).

    시즌을 여는 손질(_season9_open)이 rank2_stat 을 비우기 **전에** 부른다. 자리는 1:1 과 같은 규칙: 마스터볼 안에서 RP 순으로
    1위 챔피언 · 2~5위 사천왕. 순서는 pvp2.ranking 과 같다.
    두 번 불러도 순위표 · 선물이 늘지 않는다. (보관한 사람 수, 선물 수) 를 돌려준다."""
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank2_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    seated = gifts = 0
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        tier = _s7_tier(rp)
        if rp >= S7_TIER_RP[-1][1] and seated < S7_SEATS:
            tier = "champion" if seated == 0 else "elite"
            seated += 1
        title, title_kr = titles.get(tier, (None, None))
        conn.execute(
            "INSERT INTO season_result2 (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (no, uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 4), _v(r, "wins", 5), _v(r, "losses", 6),
             _v(r, "draws", 7), title, now))
        if title is None or conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                                         (uid, gift_title)).fetchone():
            continue
        conn.execute(
            "INSERT INTO gift (user_id, kind, item_id, count, title, message, created_at) VALUES (?,?,?,?,?,?,?)",
            (uid, "title", title, 1, gift_title,
             "시즌 %d 2:2 랭크를 %s 자리로 마쳤습니다 (최종 %d위). 칭호 '%s'을(를) 드립니다. "
             "칭호는 랭킹 탭에서 바꿀 수 있습니다." % (no, S2_TIER_KR[tier], i, title_kr), now))
        gifts += 1
    return len(rows), gifts


# 시즌 8 보상표. 시즌 7 과 같은 틀 · 같은 도구 (season.S8_REWARDS · S8_ITEMS - **여기 숫자를 적는다**, 규칙 2).
# 1등의 관장 등록(season.S8_PERKS)은 운영자가 따로 들어준다 - 선물로 넣을 것이 없다. 2:2 몫은 위의 S8_DOUBLE_TITLES (칭호만).
S8_TIER_RP = S7_TIER_RP
S8_SEATS = S7_SEATS
S8_MIG_REWARDS = {
    "champion": ("s8_champion", "gold", 1, "legendary"),
    "elite": ("s8_elite", "silver", 1, "mythical"),
    "master": ("s8_master", "master", 1, None),
    "hyper": ("s8_hyper", None, 0, None),
    "super": ("s8_super", None, 0, None),
}
S8_MIG_ITEMS = {
    "champion": (("RANKTICKETTMTYPE", 1, "타입 확정 기술머신 뽑기권"),),
    "elite": (("RANKTICKETTM", 1, "랜덤 기술머신 뽑기권"),),
}
S8_TITLE_KR = {"s8_champion": "시즌 8 챔피언", "s8_elite": "시즌 8 사천왕",
               "s8_master": "시즌 8 마스터볼", "s8_hyper": "시즌 8 하이퍼볼",
               "s8_super": "시즌 8 슈퍼볼"}
S8_GIFT_TITLE = "시즌 8 보상"
# 시즌 8 을 닫았다는 표시 (meta). S7_CLOSED_KEY 와 같은 까닭 - 함수를 곧바로 두 번 불러도 점수를 두 번 깎지 않는다.
S8_CLOSED_KEY = "season:8:closed"


def _season9_open(conn):
    """시즌 8 을 닫고 시즌 9 를 연다 (2027-01-01).

    시즌 8 열기(_season8_open)와 같은 순서 · 같은 틀이다 (규칙 1 — 먼저 주고 나중에 지운다).
      1) 1:1 시즌 8 순위표(RP 순)를 season_result 에 옮긴다 - 명예의 전당
      2) 최고 티어·자리대로 보상을 선물(gift)로 넣는다 - 맨 위 다섯 자리에는 기술머신 뽑기권도 (S8_MIG_ITEMS)
      3) 2:2 시즌 8 순위표(rank2_stat, RP 순)를 season_result2 에 옮기고 맨 위 다섯 자리에 칭호를 선물로 넣는다
         (_double_close). **rank2_stat 을 비우기 전이어야 한다** - 비운 뒤에는 순위도 자리도 없다
      4) 그다음에 두 장부의 점수를 같은 식으로 비운다 - 숨은 점수는 1000 쪽으로 절반, RP · 판수 · 연승 · 배치 · 첫 승 날짜는
         0. 하루 판수(fought · fought_day)는 그날의 한도라 그대로 둔다 (1:1 과 같다).

    두 번 불러도 아무것도 하지 않는다 (S8_CLOSED_KEY). 중간에 터지면 run() 이 통째로 되돌린다.

    **이 손질은 서버가 새 판으로 뜨는 순간에 돈다** - 그때 시즌 8 이 닫힌다 (자정에 맞춰 배포).
    """
    if conn.execute("SELECT 1 FROM meta WHERE k=?", (S8_CLOSED_KEY,)).fetchone():
        return "시즌 8 은 이미 닫았다 - 건너뜀"
    now = datetime.datetime.now(datetime.timezone.utc).replace(
        microsecond=0).isoformat()
    rows = conn.execute(
        "SELECT r.user_id, u.username, r.rating, r.rp, r.peak_rp, r.games, r.wins,"
        " r.losses, r.draws FROM rank_stat r JOIN users u ON u.id=r.user_id"
        " WHERE r.ranked=1 ORDER BY r.rp DESC, r.rating DESC, r.wins DESC").fetchall()
    master_rp = S8_TIER_RP[-1][1]
    seated = gifts = candies = n_eggs = tickets = 0
    tiers = {}
    for i, r in enumerate(rows, 1):
        uid = _v(r, "user_id", 0)
        rp = int(_v(r, "rp", 3) or 0)
        peak = max(rp, int(_v(r, "peak_rp", 4) or 0))
        seat = None
        if rp >= master_rp and seated < S8_SEATS:
            seat = "champion" if seated == 0 else "elite"
            seated += 1
        tier = seat or _s7_tier(peak)
        tiers[tier] = tiers.get(tier, 0) + 1
        reward = S8_MIG_REWARDS.get(tier)
        title = reward[0] if reward else None
        conn.execute(
            "INSERT INTO season_result (season, user_id, rank, name, rating,"
            " rp, tier, games, wins, losses, draws, title, at)"
            " VALUES (8,?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(season, user_id) DO NOTHING",
            (uid, i, _v(r, "username", 1), _v(r, "rating", 2), rp, tier,
             _v(r, "games", 5), _v(r, "wins", 6), _v(r, "losses", 7),
             _v(r, "draws", 8), title, now))
        if reward is None:
            continue            # 몬스터볼은 보관만 하고 보상은 없다
        if conn.execute("SELECT 1 FROM gift WHERE user_id=? AND title=?",
                        (uid, S8_GIFT_TITLE)).fetchone():
            continue
        title, frame, n, egg = reward
        extra = S8_MIG_ITEMS.get(tier, ())
        bits = []
        if egg:
            bits.append(S1_EGG_KR[egg])
        bits.append("칭호 '%s'" % S8_TITLE_KR[title])
        if frame:
            bits.append(S2_FRAME_KR[frame])
        if n:
            bits.append("이로치사탕 %d개" % n)
        for _item, cnt, kr in extra:
            bits.append("%s %d장" % (kr, cnt))
        if seat:
            head = "시즌 8 을 %s 자리로 마쳤습니다 (최종 %d위)." % (S2_TIER_KR[seat], i)
        else:
            head = "시즌 8 에서 %s 티어까지 올랐습니다 (최종 %d위)." % (S2_TIER_KR[tier], i)
        msg = "%s %s을(를) 드립니다. %s은(는) 랭킹 탭에서 바꿀 수 있습니다." % (
            head, ", ".join(bits), "칭호와 명패" if frame else "칭호")
        if n:
            msg += " 이로치사탕은 가방에서 포켓몬에게 먹이면 이로치가 됩니다."
        if egg:
            msg += (" 알은 바탕화면에 나타나고, 게임을 켜 둔 시간만큼 자라서 "
                    "부화합니다.")
        if seat == "champion":
            msg += " 관장 등록은 따로 안내해 드립니다."
        lines = []
        if egg:
            lines.append(("egg", egg, 1))
            n_eggs += 1
        lines.append(("title", title, 1))
        if frame:
            lines.append(("frame", frame, 1))
        if n:
            lines.append(("item", "SHINYCANDY", n))
            candies += n
        for item, cnt, _kr in extra:
            lines.append(("item", item, cnt))
            tickets += cnt
        for kind, rid, cnt in lines:
            conn.execute(
                "INSERT INTO gift (user_id, kind, item_id, count, title,"
                " message, created_at) VALUES (?,?,?,?,?,?,?)",
                (uid, kind, rid, cnt, S8_GIFT_TITLE, msg, now))
            gifts += 1

    # 2:2 랭크 - 순위 보관 + 맨 위 다섯 자리의 칭호. **아래에서 rank2_stat 을 비우기 전에** 부른다.
    n_rows2, gifts2 = _double_close(conn, 8, now, S8_DOUBLE_TITLES, S8_DOUBLE_GIFT_TITLE)

    n_all = conn.execute("SELECT COUNT(*) FROM rank_stat").fetchone()[0]
    n_all2 = conn.execute("SELECT COUNT(*) FROM rank2_stat").fetchone()[0]
    for table in ("rank_stat", "rank2_stat"):
        conn.execute(
            "UPDATE %s SET rating = 1000 + CAST((rating - 1000) / 2 AS INTEGER),"
            " games=0, wins=0, losses=0, draws=0, streak=0, ranked=0,"
            " rp=0, peak_rp=0, win_day='', updated_at=?" % table, (now,))
        conn.execute("UPDATE %s SET best = rating" % table)
    conn.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (S8_CLOSED_KEY, now))

    return ("시즌 8 순위 %d명 보관 (%s), 선물 %d줄 (알 %d개, 이로치사탕 %d개, 뽑기권 %d장), %d명 점수 전환"
            " · 2:2 순위 %d명 보관, 칭호 %d개, %d명 점수 전환"
            % (len(rows), ", ".join("%s %d" % (S2_TIER_KR[k], v) for k, v in sorted(tiers.items())),
               gifts, n_eggs, candies, tickets, n_all, n_rows2, gifts2, n_all2))


def _db_bytes():
    return sum(os.path.getsize(config.DB_PATH + s) for s in ("", "-wal")
               if os.path.exists(config.DB_PATH + s))


def _prune_battles(conn):
    """10/28: 끝난 배틀을 처음으로 치우고 파일을 줄인다.

    gym_battle 이 한 번도 안 지워져서 DB 3.1GB 중 2.3GB 였다(housekeep.py). 요청을 받기 전이라
    덩어리를 크게, 쉬지 않고 지운다. 그다음 VACUUM - 지운 자리는 그냥 두면 새 줄이 다시 쓰지만
    파일은 안 줄어서, 백업(하루 하나씩 14개, 압축 없음)이 계속 DB 크기만큼 디스크를 먹는다.
    VACUUM 은 트랜잭션 밖에서만 돈다. 지우기는 db.run 이 이미 커밋했다.
    """
    from . import housekeep
    conn.commit()
    done = housekeep.prune_battles(batch=5000, pause=0)
    note = ", ".join("%s %d줄" % kv for kv in done.items())
    if db.using_turso():
        return note
    before = _db_bytes()
    conn.execute("VACUUM")
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return "%s · 파일 %dMB -> %dMB" % (note, before // 1000000, _db_bytes() // 1000000)


ONCE = [
    ("0140-refund-heals", _refund_heals),
    ("0190-season1-reset", _season1_reset),
    ("0250-dex-evolved", _dex_evolved),
    ("0260-season2-open", _season2_open),
    ("0270-egg-slots", _egg_slots),
    ("0280-mmr-recenter", _mmr_recenter),
    # 시즌 3 (1.7.0, 2026-10-02). 서버가 새 판으로 뜨는 순간 한 번 돈다.
    ("0290-season3-open", _season3_open),
    ("0300-s3-void-early", _s3_void_early),
    ("0310-box-overflow", _box_overflow),
    # 시즌 4 (2026-10-17). **서버가 이 판으로 뜨는 순간 시즌 3 이 닫힌다** - 자정에 맞춰 배포한다.
    ("0320-season4-open", _season4_open),
    # 끝난 배틀 첫 정리 + VACUUM (10/28). **서버가 뜨는 데 그만큼 더 걸린다** - 배포 뒤 health 를 기다릴 것.
    ("0330-prune-battles", _prune_battles),
    # 버전 2 (main 의 0330-prune-battles 다음). 서버가 이 판으로 뜨는 순간 모두에게 발자국 선물.
    ("0340-v2-paw-gift", _v2_paw_gift),
    # 시즌 5 (2026-11-01, 버전 2). **서버가 이 판으로 뜨는 순간 시즌 4 가 닫힌다.**
    ("0350-season5-open", _season5_open),
    # 2.0.3: 안산시 상록구 관장이 WhiteSna 로 바뀌었다 - 타로를 이긴 기록은 지워 다시 미클리어로.
    ("0360-gym-swap-reset", _gym_swap_reset),
    # 시즌 6 (2026-11-16, 2.5.0). **서버가 이 판으로 뜨는 순간 시즌 5 가 닫힌다** - 자정에 맞춰 배포한다.
    ("0370-season6-open", _season6_open),
    # 시즌 5 챔피언 지우가 동대문구로 이사, 동백은 청주시 상당구로 - 동백 기록은 따라가고 새 지우는 모두 다시.
    ("0380-gym-move-jiwoo", _gym_move_jiwoo),
    # 시즌 7 (2026-12-01). **서버가 이 판으로 뜨는 순간 시즌 6 이 닫힌다** - 자정에 맞춰 배포한다. 1:1 랭크만 (2:2 는 손대지 않는다).
    ("0390-season7-open", _season7_open),
    # 시즌 8 (2026-12-16). **서버가 이 판으로 뜨는 순간 시즌 7 이 닫힌다** - 자정에 맞춰 배포한다. 1:1 은 보상까지, 2:2 는 보관 · 초기화만.
    ("0400-season8-open", _season8_open),
    # 시즌 9 (2027-01-01). **서버가 이 판으로 뜨는 순간 시즌 8 이 닫힌다** - 자정에 맞춰 배포한다. 1:1 은 보상까지, 2:2 는 맨 위 다섯
    # 자리의 칭호까지 (장부를 비우기 전에).
    ("0410-season9-open", _season9_open),
    # 시즌 7 챔피언 WhiteSna 의 관장이 우승 파티로 바뀌었다 (2.8.0 에 같이 나간다) - 상록구는 모두 다시.
    ("0420-gym-rematch-whitesna", _gym_rematch_whitesna),
]


def run():
    """아직 안 끝난 손질을 돈다. db.init() 다음에 부른다."""
    conn = db.connect()
    for name, fn in ONCE:
        key = "mig:" + name
        try:
            done = conn.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        except Exception as e:                              # noqa: BLE001
            print("[migrate] meta 를 읽지 못했습니다: %s" % e)
            return
        if done:
            continue
        try:
            note = fn(conn)
            conn.execute("INSERT INTO meta (k, v) VALUES (?, ?)",
                         (key, datetime.datetime.now(
                             datetime.timezone.utc).isoformat()))
            conn.commit()
            print("[migrate] %s 완료 (%s)" % (name, note or ""))
        except Exception as e:                              # noqa: BLE001
            # 손질 하나가 터졌다고 서버가 안 뜨면 더 나쁘다. 다음에 다시 해본다.
            # **반쯤 한 것은 되돌린다.** 커밋 안 한 쓰기가 이 연결에 남아
            # 있으면 다음 db.run 의 커밋에 딸려 들어간다 - 선물은 넣었는데
            # '끝냈다' 는 표시가 없어서 다음에 또 넣는 일이 생긴다.
            try:
                conn.rollback()
            except Exception:                               # noqa: BLE001
                pass
            print("[migrate] %s 실패: %s" % (name, e))
            return
