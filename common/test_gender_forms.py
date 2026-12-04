# -*- coding: utf-8 -*-
"""성별로 정해지는 폼 (게시판 #1137, 2.6.3).

암컷 냐오닉스가 수컷 도트에 수컷 숨은 특성 '짓궂은마음' 이었다. 도감 forms 에 kind gender 폼을 얹어
암컷이면 늘 그 폼(도트 번호 · 특성 · 종족값 · 레벨업 기술)이 되게 했다.

    python common/test_gender_forms.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "client"))

from common import battle as B              # noqa: E402
from common import pokelogic as P           # noqa: E402

DEX = P.Pokedex.load(os.path.join(os.path.dirname(HERE), "server", "data", "pokedex.json"))


def mon(species, gender, ability=None, level=50, hidden=False):
    sp = DEX.get(species)
    m = {"species": species, "level": level, "gender": gender, "moves": ["TACKLE"],
         "ability": ability or sp["abil"][0], "ivs": dict((s, 31) for s in P.STATS),
         "evs": dict((s, 0) for s in P.STATS), "nature": "HARDY", "shiny": False}
    if hidden:
        m["hiddenAbility"] = True
    return m


def test_female_meowstic_is_its_own_form():
    f = DEX.form_for(mon("MEOWSTIC", "F"))
    assert f and f["internal"] == "MEOWSTIC_FEMALE" and f["num"] == 10025
    assert DEX.form_for(mon("MEOWSTIC", "M")) is None
    assert DEX.look(mon("MEOWSTIC", "F"))["num"] == 10025
    assert DEX.look(mon("MEOWSTIC", "M"))["num"] == 678


def test_female_meowstic_hidden_ability_is_competitive():
    # 예전에 수컷 숨은 특성(짓궂은마음)으로 들어간 암컷도 승기가 된다 - DB 를 고치지 않아도 된다
    old = mon("MEOWSTIC", "F", ability="PRANKSTER")
    assert DEX.form_ability(old) == "COMPETITIVE"
    assert DEX.describe(dict(old, exp=0, id=1))["ability"] == DEX.ability_name("COMPETITIVE")
    assert DEX.form_ability(mon("MEOWSTIC", "M", ability="PRANKSTER")) == "PRANKSTER"
    # 보통 특성은 그대로 (날카로운눈 · 틈새포착은 암수 같다)
    assert DEX.form_ability(mon("MEOWSTIC", "F", ability="INFILTRATOR")) == "INFILTRATOR"


def test_battle_uses_female_form():
    f = B.Fighter(DEX, mon("MEOWSTIC", "F", ability="PRANKSTER"))
    assert f.species["num"] == 10025
    assert f.ability == "COMPETITIVE"


def test_other_gender_forms():
    ind = DEX.form_for(mon("INDEEDEE", "F"))
    assert ind and ind["hidden"] == "PSYCHICSURGE" and ind["base"]["spd"] == 105
    assert DEX.form_for(mon("BASCULEGION", "F"))["num"] == 10248
    oink = DEX.form_for(mon("OINKOLOGNE", "F", ability="LINGERINGAROMA"))
    assert oink and oink["num"] == 10254
    assert DEX.form_ability(mon("OINKOLOGNE", "F", ability="LINGERINGAROMA")) == "AROMAVEIL"
    # 퍼퓨돈도 암컷이 나온다 (PokeAPI 종 성비 0 - 수컷만 - 을 바로잡았다)
    assert DEX.get("OINKOLOGNE")["femaleRatio"] == 0.5


def test_gender_forms_do_not_touch_other_species():
    assert DEX.form_for(mon("PIKACHU", "F")) is None
    assert DEX.form_for(mon("FROSLASS", "F")) is None
    for m in DEX.forms:
        if m["formKind"] == "gender":
            assert not m.get("useItem") and not m.get("items") and m["spawnable"] is False


def test_bag_stone_gender_note():
    from poketdesktop.ui_bag import stone_gender_note
    dawn = {"id": "DAWNSTONE"}
    assert stone_gender_note(DEX, dawn, mon("SNORUNT", "M")) == "암컷만 진화"
    assert stone_gender_note(DEX, dawn, mon("SNORUNT", "F")) == ""
    assert stone_gender_note(DEX, dawn, mon("KIRLIA", "F")) == "수컷만 진화"
    assert stone_gender_note(DEX, dawn, mon("KIRLIA", "M")) == ""
    assert stone_gender_note(DEX, {"id": "FIRESTONE"}, mon("VULPIX", "M")) == ""
    assert stone_gender_note(None, dawn, mon("SNORUNT", "M")) == ""


def main():
    bad = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  OK   %s" % name)
            except AssertionError as e:                   # noqa: PERF203
                bad += 1
                print("  FAIL %s %s" % (name, e))
    print("실패 %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
