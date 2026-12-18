# -*- coding: utf-8 -*-
"""꾸미기 부위 좌표 기록용 - 걷는 도트가 있는 모든 종 · 폼 · 메가의 시트와 meta 를 받는다.

서버와 **같은 코드**(server/app/main._anim_meta)로 받아서, 앱이 실제로 받는 것과 같은 시트 · 같은 meta
(머리 점 pts/head/center 포함)가 tools/_cache/walk/<번호 4자리>/ 에 남는다. 서버 · 운영 DB 는 안 건드린다.

    .venv/bin/python tools/deco_anchors_fetch.py                 # 걷기 (이미 받은 것은 건너뛴다)
    .venv/bin/python tools/deco_anchors_fetch.py --force         # 전부 다시
    .venv/bin/python tools/deco_anchors_fetch.py --anims Idle,Sleep [--shiny]

끝에 tools/_cache/walk/_report.json 을 쓴다 (설계: design-notes/2026-12-09-deco-anchors.md).
"""
import argparse
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "tools", "_cache")
WALK = os.path.join(CACHE, "walk")
APP_WALK = os.path.expanduser("~/Library/Application Support/poketdesktop/walk")

os.environ.setdefault("POKET_DB", os.path.join(tempfile.mkdtemp(prefix="poket-anchors-"), "t.db"))
os.environ["POKET_SPRITE_DIR"] = os.path.join(CACHE, "sprites")
os.environ["POKET_WALK_DIR"] = WALK
sys.path.insert(0, os.path.join(ROOT, "server"))
sys.path.insert(0, ROOT)
try:                                    # 맥의 python.org 파이썬은 인증서 묶음이 없다 - certifi 것을 쓴다
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass


def all_nums():
    """걷는 도트가 있을 수 있는 번호 전부: 1~1025 + walk 가 적힌 폼 · 메가."""
    with open(os.path.join(ROOT, "server", "data", "pokedex.json"), encoding="utf-8") as f:
        d = json.load(f)
    extra = [int(m["num"]) for m in list(d.get("forms") or []) + list(d.get("megas") or []) if m.get("walk")]
    return list(range(1, 1026)) + sorted(set(extra))


def folder(num, shiny=False):
    return os.path.join(WALK, "%04d%s" % (int(num), "s" if shiny else ""))


def have(num, name, shiny=False):
    p = os.path.join(folder(num, shiny), "%s.json" % name)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--anims", default="Walk")
    ap.add_argument("--shiny", action="store_true")
    ap.add_argument("--nums", default="")
    ap.add_argument("--threads", type=int, default=8)
    a = ap.parse_args()
    from app import main as M                                   # noqa: E402
    names = [n for n in a.anims.split(",") if n]
    nums = [int(x) for x in a.nums.split(",") if x] or all_nums()
    jobs = [(n, nm) for n in nums for nm in names]
    out = {}

    def one(job):
        num, name = job
        if not a.force:
            got = have(num, name, a.shiny)
            if got is not None:
                return job, got
        if a.force:
            for ext in ("png", "json"):
                p = os.path.join(folder(num, a.shiny), "%s.%s" % (name, ext))
                if os.path.exists(p):
                    os.remove(p)
        meta = None
        for i in range(3):
            try:
                meta = M._anim_meta(num, name, a.shiny)
            except Exception as e:                              # noqa: BLE001
                meta = None
                sys.stderr.write("!! %s %s: %s\n" % (num, name, e))
            if meta is not None:
                break
            time.sleep(1.5 * (i + 1))
        return job, meta

    t0 = time.time()
    with ThreadPoolExecutor(a.threads) as ex:
        for i, (job, meta) in enumerate(ex.map(one, jobs)):
            out[job] = meta
            if (i + 1) % 100 == 0:
                print("  %d / %d  (%.0fs)" % (i + 1, len(jobs), time.time() - t0), flush=True)
    rep = {"ok": [], "none": [], "retry": [], "src": {}, "nopts": [], "drift": [], "anims": names, "shiny": a.shiny}
    for (num, name), meta in sorted(out.items()):
        tag = num if names == ["Walk"] else "%d/%s" % (num, name)
        if meta is None:
            rep["retry"].append(tag)
        elif not meta.get("ok"):
            rep["none"].append(tag)
        else:
            rep["ok"].append(tag)
            rep["src"][meta.get("src")] = rep["src"].get(meta.get("src"), 0) + 1
            if meta.get("src") == "pmd" and meta.get("pts") != 1:
                rep["nopts"].append(tag)
            mine = os.path.join(folder(num, a.shiny), "%s.png" % name)
            app = os.path.join(APP_WALK, "%04d%s" % (num, "s" if a.shiny else ""), "%s.png" % name)
            if os.path.exists(app) and os.path.exists(mine):
                with open(app, "rb") as f1, open(mine, "rb") as f2:
                    if f1.read() != f2.read():
                        rep["drift"].append(tag)
    name = "_report%s%s.json" % ("" if names == ["Walk"] else "_anims", "_shiny" if a.shiny else "")
    with open(os.path.join(WALK, name), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False)
    print("받음 %d · 없음 %d · 다시 %d · 출처 %s · 머리 점 없음 %d · 앱 캐시와 다름 %d  (%.0fs)" % (
        len(rep["ok"]), len(rep["none"]), len(rep["retry"]), rep["src"], len(rep["nopts"]), len(rep["drift"]),
        time.time() - t0))
    return 1 if rep["retry"] else 0


if __name__ == "__main__":
    sys.exit(main())
