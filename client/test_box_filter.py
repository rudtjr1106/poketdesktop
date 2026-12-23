# -*- coding: utf-8 -*-
"""포켓몬 관리 창의 거르기(box_filter) 검사.

    python client/test_box_filter.py

창을 안 만드는 순수 계산이라 화면 없이 돌아간다. 도감은 저장소의
pokedex.json 을 그대로 읽는다 - 타입 id 와 한글 이름이 진짜여야 한다.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("POKET_HOME",
                      os.path.join(tempfile.gettempdir(), "poket-test-boxfilter"))

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from common import pokelogic as P                           # noqa: E402
from poketdesktop import box_filter as F                    # noqa: E402

OK = FAIL = 0


def chk(name, cond, got=""):
    global OK, FAIL
    if cond:
        OK += 1
    else:
        FAIL += 1
        print("  FAIL %s   %r" % (name, got))


def mon(dex, num, nickname=None, pid=None):
    sp = dex.get(num)
    m = {"id": pid or num, "species": sp["internal"], "num": num,
         "nickname": nickname, "level": 10,
         "info": {"name": nickname or sp["kr"], "species": sp["kr"]}}
    return m


def main():
    p = os.path.join(HERE, "..", "server", "data", "pokedex.json")
    with open(p, encoding="utf-8") as f:
        dex = P.Pokedex(json.load(f))

    mons = [mon(dex, 4, "불꽃이"), mon(dex, 7), mon(dex, 1), mon(dex, 25),
            mon(dex, 133, "이브"), mon(dex, 6)]          # 파이리(별명) 꼬부기 이상해씨 피카츄 이브이(별명) 리자몽

    print("-- 아무것도 안 걸면 전부")
    chk("전부 나온다", len(F.apply(mons, dex)) == 6)
    chk("순서가 그대로", [m["num"] for m in F.apply(mons, dex)] == [4, 7, 1, 25, 133, 6])

    print("-- 타입")
    fire = F.apply(mons, dex, type_id="FIRE")
    chk("불꽃 타입만 (파이리·리자몽)", sorted(m["num"] for m in fire) == [4, 6], [m["num"] for m in fire])
    chk("두 타입 중 하나만 맞아도 (리자몽은 불꽃/비행)",
        [m["num"] for m in F.apply(mons, dex, type_id="FLYING")] == [6])
    chk("없는 타입이면 빈 목록", F.apply(mons, dex, type_id="DRAGON") == [])

    print("-- 이름")
    chk("종 이름으로", [m["num"] for m in F.apply(mons, dex, query="꼬부기")] == [7])
    chk("별명으로", [m["num"] for m in F.apply(mons, dex, query="불꽃이")] == [4])
    chk("별명이 있어도 종 이름으로 찾힌다", [m["num"] for m in F.apply(mons, dex, query="파이리")] == [4])
    chk("앞글자만", sorted(m["num"] for m in F.apply(mons, dex, query="이")) >= [1],
        [m["num"] for m in F.apply(mons, dex, query="이")])
    chk("이상해씨·이브이·불꽃이 셋 다 '이' 가 들어간다",
        sorted(m["num"] for m in F.apply(mons, dex, query="이")) == [1, 4, 133],
        [m["num"] for m in F.apply(mons, dex, query="이")])
    chk("도감 번호로", [m["num"] for m in F.apply(mons, dex, query="25")] == [25])
    chk("네 자리 번호로", [m["num"] for m in F.apply(mons, dex, query="0007")] == [7])
    chk("빈칸은 무시", [m["num"] for m in F.apply(mons, dex, query="  꼬부기 ")] == [7])
    chk("없는 이름이면 빈 목록", F.apply(mons, dex, query="뮤츠") == [])

    print("-- 타입 + 이름")
    chk("둘 다 걸면 둘 다 맞아야", [m["num"] for m in F.apply(mons, dex, "FIRE", "리자몽")] == [6])
    chk("타입은 맞는데 이름이 다르면 없음", F.apply(mons, dex, "FIRE", "꼬부기") == [])

    print("-- 메가진화 가능한 것만 (12/22 게시판 #1326)")
    chk("리자몽만 (진화 전 파이리 · 이상해씨 · 꼬부기는 아니다)",
        [m["num"] for m in F.apply(mons, dex, type_id=F.MEGA)] == [6], [m["num"] for m in F.apply(mons, dex, type_id=F.MEGA)])
    chk("이름과 같이 걸 수 있다", F.apply(mons, dex, F.MEGA, "꼬부기") == []
        and [m["num"] for m in F.apply(mons, dex, F.MEGA, "리자")] == [6])
    chk("스톤이 없어도 되는 레쿠쟈도 나온다", F.can_mega(mon(dex, 384), dex))
    chk("메가 폼이 있는 종 모두", all(F.can_mega({"species": k}, dex) for k in dex.mega_of) and len(dex.mega_of) > 40)
    chk("진짜 타입과 안 겹친다", all(F.MEGA not in (dex.get(n).get("types") or []) for n in (1, 4, 7, 25, 6)))
    chk("도감이 없거나 알이어도 안 터진다", not F.can_mega(mons[5], None)
        and F.apply([{"id": -3, "isEgg": True}], dex, F.MEGA) == [])

    print("-- 갖고 있는 타입만")
    types = F.types_present(mons, dex)
    chk("불꽃·물·풀·전기·노말·비행·독", set(types) == {"FIRE", "WATER", "GRASS", "POISON", "ELECTRIC", "NORMAL", "FLYING"}, types)
    chk("처음 나온 순서", types[0] == "FIRE" and types[1] == "WATER", types[:3])

    print("-- 거름망은 PC 박스에만")
    for m in mons[:3]:
        m["onDesktop"] = True                 # 파이리·꼬부기·이상해씨가 파티
    party, box = F.split(mons)
    chk("파티 셋 · 박스 셋", ([m["num"] for m in party], [m["num"] for m in box]) == ([4, 7, 1], [25, 133, 6]))
    party, box = F.apply_box(mons, dex, type_id="FIRE")
    chk("타입을 걸어도 파티는 그대로", [m["num"] for m in party] == [4, 7, 1], [m["num"] for m in party])
    chk("박스만 걸러진다 (리자몽)", [m["num"] for m in box] == [6], [m["num"] for m in box])
    party, box = F.apply_box(mons, dex, query="꼬부기")
    chk("이름을 걸어도 파티는 그대로 (꼬부기는 파티에 있다)", [m["num"] for m in party] == [4, 7, 1])
    chk("박스에는 없으니 빈 목록", box == [])
    party, box = F.apply_box(mons, dex, type_id="DRAGON")
    chk("아무것도 안 맞아도 파티는 남는다", len(party) == 3 and box == [])
    chk("박스에 있는 타입만 (전기·노말·불꽃·비행)", set(F.types_present(F.split(mons)[1], dex)) == {"ELECTRIC", "NORMAL", "FIRE", "FLYING"},
        F.types_present(F.split(mons)[1], dex))
    for m in mons[:3]:
        m["onDesktop"] = False

    print("-- 순서는 받은 그대로 (창이 이 순서를 믿고 줄을 끼워 넣는다)")
    # 포켓몬 관리 창은 줄을 다시 만들지 않고 담았다 뺐다만 한다. 새로 보일
    # 줄은 '순서상 바로 앞 줄의 뒤' 에 끼우므로, 걸러진 목록이 원래 순서를
    # 한 번이라도 뒤섞으면 줄이 엉뚱한 자리에 들어간다.
    order = [mon(dex, 7), mon(dex, 4, "불꽃이"), mon(dex, 1), mon(dex, 25),
             mon(dex, 133, "이브"), mon(dex, 6), mon(dex, 16), mon(dex, 43)]
    for m in order[:3]:
        m["onDesktop"] = True       # 파티 순서는 꼬부기·파이리·이상해씨 (번호 순이 아니다)
    party, box = F.apply_box(order, dex, query="이")
    chk("파티는 받은 순서 그대로 (번호 순으로 바뀌지 않는다)",
        [m["num"] for m in party] == [7, 4, 1], [m["num"] for m in party])
    full_box = F.split(order)[1]
    for t, q in ((None, "이"), ("FIRE", ""), ("NORMAL", "이브"), ("GRASS", ""),
                 ("FLYING", "피"), (None, "없는이름")):
        _p, got = F.apply_box(order, dex, t, q)
        at = [full_box.index(m) for m in got]
        chk("걸러진 박스는 전체 박스 순서를 지킨다 (%s / %r)" % (t, q),
            at == sorted(at), [m["num"] for m in got])
        chk("거름망이 뭐든 파티는 그대로 (%s / %r)" % (t, q),
            [m["num"] for m in _p] == [7, 4, 1])

    print("-- 알도 한 줄 (1.4.1)")
    ms = [dict(mon(dex, 7), onDesktop=True, slot=0), dict(mon(dex, 4), onDesktop=True, slot=2),
          mon(dex, 1), mon(dex, 25)]
    eggs = [{"id": 3, "kind": "legendary", "name": "전설의 포켓몬 알", "gotSec": 12 * 3600,
             "needSec": 48 * 3600, "leftSec": 36 * 3600, "onDesktop": True, "slot": 1},
            {"id": 4, "kind": "mythical", "name": "환상의 포켓몬 알", "gotSec": 0,
             "needSec": 36 * 3600, "leftSec": 36 * 3600, "onDesktop": False, "slot": None},
            {"id": 5, "kind": "mythical", "name": "환상의 포켓몬 알", "gotSec": 36 * 3600,
             "needSec": 36 * 3600, "leftSec": 0, "hatched": True, "onDesktop": True, "slot": 3}]
    rows = F.merge_eggs(ms, eggs)
    chk("파티는 자리 순서 (꼬부기 · 알 · 파이리), 박스는 알이 먼저, 깬 알은 없다",
        [m["id"] for m in rows] == [ms[0]["id"], -3, ms[1]["id"], -4, ms[2]["id"], ms[3]["id"]],
        [m["id"] for m in rows])
    er = rows[1]
    chk("알 줄: id 는 음수, 알 표시, 데리고 다님",
        er["id"] == -3 and er["isEgg"] and er["onDesktop"] and er["egg"] is eggs[0], er)
    party, box = F.split(rows)
    chk("나누기에도 그대로 (파티 셋 · 박스 셋)", len(party) == 3 and len(box) == 3)
    chk("이름 '알' 로 찾힌다 (박스 알)",
        [m["id"] for m in F.apply_box(rows, dex, query="알")[1]] == [-4])
    chk("타입을 고르면 알은 빠진다", -4 not in [m["id"] for m in F.apply_box(rows, dex, "GRASS")[1]])
    chk("알에는 타입이 없다", F.types_present([er], dex) == [])
    chk("자란 정도 25%% · 36시간", F.egg_progress(eggs[0]) == (25, 36), F.egg_progress(eggs[0]))
    chk("남은 시간은 올림 (1초 남아도 1시간)",
        F.egg_progress({"gotSec": 3599, "needSec": 3600, "leftSec": 1}) == (99, 1))
    chk("다 자란 알 (100%%, 0시간)", F.egg_progress(eggs[2]) == (100, 0))
    chk("값이 비어도 안 터진다", F.egg_progress({}) == (0, 1), F.egg_progress({}))
    chk("알이 없으면 목록 그대로", F.merge_eggs(ms, None) == ms)

    print("-- 종족값 높은 순 (1.10.1)")
    chk("종족값 합계: 이상해꽃 525 · 뮤츠 680 · 잉어킹 200",
        [F.bst_of(mon(dex, n), dex) for n in (3, 150, 129)] == [525, 680, 200],
        [F.bst_of(mon(dex, n), dex) for n in (3, 150, 129)])
    pool = [mon(dex, n) for n in (129, 3, 150, 25, 6, 143)]      # 잉어킹·이상해꽃·뮤츠·피카츄·리자몽·잠만보
    pool[4]["info"]["ivPercent"], pool[4]["level"] = 10.0, 5     # 리자몽: 개체값·레벨이 낮아도
    pool[3]["info"]["ivPercent"], pool[3]["level"] = 100.0, 99   # 피카츄: 개체값·레벨이 높아도
    got = [m["num"] for m in F.sort_bst(pool, dex)]
    chk("개체값·레벨이 아니라 종족값이 순서를 정한다", got == [150, 143, 6, 3, 25, 129], got)
    chk("받은 목록은 그대로 둔다", [m["num"] for m in pool] == [129, 3, 150, 25, 6, 143])
    a, b, c = mon(dex, 6, pid=1), mon(dex, 6, pid=2), mon(dex, 6, pid=3)
    a["info"]["ivPercent"], b["info"]["ivPercent"], c["info"]["ivPercent"] = 50.0, 90.0, 50.0
    a["level"], c["level"] = 30, 60
    chk("같은 종이면 개체값 높은 순, 그것도 같으면 레벨 높은 순",
        [m["id"] for m in F.sort_bst([a, b, c], dex)] == [2, 3, 1], [m["id"] for m in F.sort_bst([a, b, c], dex)])
    egg_row = F.egg_row({"id": 9, "name": "포켓몬 알", "needSec": 100, "gotSec": 10})
    chk("알은 맨 뒤", F.sort_bst([egg_row] + pool, dex)[-1] is egg_row and F.bst_of(egg_row, dex) == -1)
    chk("도감이 없거나 모르는 종이어도 안 터진다", F.bst_of(pool[0], None) == 0
        and F.bst_of({"species": "NOPE"}, dex) == 0 and len(F.sort_bst(pool, None)) == len(pool))
    chk("개체값 순 정렬은 없앴다 (1.10.0 의 것)", not hasattr(F, "sort_iv"))

    print("-- 도감 번호 · 이름 · 레벨 순 (1.10.6)")
    pool = [mon(dex, n, pid=100 + i) for i, n in enumerate((129, 3, 150, 25, 6, 143))]
    for m, lv in zip(pool, (40, 12, 70, 99, 5, 40)):
        m["level"] = lv
    chk("도감 번호 낮은 것부터", [m["num"] for m in F.sort_by(pool, dex, "num")] == [3, 6, 25, 129, 143, 150],
        [m["num"] for m in F.sort_by(pool, dex, "num")])
    chk("레벨 높은 것부터 (같으면 종족값 높은 것 먼저: 잠만보 540 > 잉어킹 200)",
        [m["num"] for m in F.sort_by(pool, dex, "level")] == [25, 150, 143, 129, 3, 6],
        [(m["num"], m["level"]) for m in F.sort_by(pool, dex, "level")])
    names = [F.name_of(m) for m in F.sort_by(pool, dex, "name")]
    chk("이름 가나다 순", names == sorted(names) and names[0] == "리자몽" and names[-1] == "피카츄", names)
    nick = mon(dex, 25, pid=200)
    nick["info"]["name"] = "가가"
    eng = mon(dex, 25, pid=201)
    eng["info"]["name"] = "Zed"
    got = [F.name_of(m) for m in F.sort_by(pool + [nick, eng], dex, "name")]
    chk("  별명이 있으면 별명으로 (영어는 한글보다 앞에 선다)", got[0] == "Zed" and got[1] == "가가", got[:3])
    twin_a, twin_b = mon(dex, 25, pid=301), mon(dex, 25, pid=300)
    twin_a["level"], twin_b["level"] = 10, 60
    chk("같은 종은 레벨 높은 것 먼저 (도감 번호 순)", [m["id"] for m in F.sort_by([twin_a, twin_b], dex, "num")] == [300, 301])
    same = [mon(dex, 25, pid=9), mon(dex, 25, pid=4), mon(dex, 25, pid=7)]
    chk("끝까지 같으면 먼저 잡은 것부터 (늘 같은 순서가 나온다)",
        all([m["id"] for m in F.sort_by(same, dex, k)] == [4, 7, 9] for k in ("num", "name", "level")))
    chk("알은 어느 기준에서도 맨 뒤", all(F.sort_by([egg_row] + pool, dex, k)[-1] is egg_row for k in F.SORTS))
    chk("받은 목록은 그대로 두고, 종족값은 예전 그대로다", [m["num"] for m in pool] == [129, 3, 150, 25, 6, 143]
        and F.sort_by(pool, dex, "bst") == F.sort_bst(pool, dex))
    chk("모르는 기준이면 순서를 안 바꾼다", F.sort_by(pool, dex, "nope") == pool and F.sort_by(pool, dex, None) == pool)
    chk("기준마다 사람 말이 있다", set(F.SORT_KR) == set(F.SORTS) and F.SORT_KR["num"] == "도감 번호 순")

    print("-- 도감이 없어도 안 터진다")
    chk("dex None 이면 타입 거르기는 전부 걸러진다", F.apply(mons, None, type_id="FIRE") == [])
    chk("dex None 이어도 이름으로는 찾는다", [m["num"] for m in F.apply(mons, None, query="불꽃이")] == [4])

    print()
    print("======================================================")
    print("  합계  OK %d   FAIL %d" % (OK, FAIL))
    print("======================================================")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
