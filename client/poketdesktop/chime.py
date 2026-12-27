# -*- coding: utf-8 -*-
"""알림 소리 - '띠링' 한 번 (2.7.6, 12/26 게시판 #1366 '풀숲이나 낚시나 균열이 올 때 알람 소리'). **기본은 꺼짐.**

    chime.ring(app, "grass", 야생 번호)     설정(alertSound)이 켜져 있으면 한 번 울린다
    chime.play()                            설정과 상관없이 한 번 (설정을 켤 때 들려주기)

울리는 때는 셋: 풀숲이 돋았다(grass) · 찌에 입질이 왔다(bite) · 시간의 균열 집결 빛기둥이 섰다(rift). 숨은 포켓몬(숨바꼭질)은
알림 없이 발견하는 놀이라 울리지 않는다.

  · 같은 일로는 한 번만: 풀숲은 야생 번호, 집결은 회차로 가린다. 둘이 겹쳐도 GAP 초 안에는 다시 안 울린다.
  · 긴급 숨기기 중이면 울리지 않는다. 윈도우는 전체 화면 앱 · 발표 중에도 (맥은 그것을 알 길이 없다 - PLAT.fullscreen_busy).
  · 소리 파일은 안 넣는다. 짧은 두 음을 처음 쓸 때 만들어 데이터 폴더에 둔다 (chime-1.wav).
  · 윈도우는 winsound, 맥은 NSSound. 둘 다 기다리지 않고 돌아온다. 크기는 컴퓨터의 소리 크기를 따른다.
  · 소리를 못 내도(장치 없음 등) 게임은 그대로 돈다 - 기록에 한 줄만 남긴다.
"""
import array
import io
import math
import os
import sys
import time
import wave

from . import config
from . import platform_os as PLAT

NAME = "chime-1.wav"            # 소리를 바꾸면 번호를 올린다 (예전에 만든 파일을 안 쓰게)
RATE = 22050
VOLUME = 0.30                   # 가장 큰 자리 (1.0 이 한도) - 업무 중에 놀라지 않을 만큼
NOTES = ((0.00, 1318.5), (0.11, 1760.0))      # (시작 초, 음 Hz) - 미 · 라
SECONDS = 0.62
GAP = 3.0                       # 이 안에는 다시 안 울린다

_last = [None]                  # 마지막으로 울린 때 (time.monotonic)
_rang = {}                      # 종류 -> 마지막으로 울린 번호 · 회차
_keep = [None]                  # 맥: NSSound 를 놓치면 소리가 끊긴다
_said = [False]                 # 못 냈다고 이미 적었나


def wav_bytes():
    """두 음이 겹쳐 사라지는 짧은 소리 (16비트 · 한 줄)."""
    n = int(RATE * SECONDS)
    buf = [0.0] * n
    for start, hz in NOTES:
        i0 = int(start * RATE)
        for i in range(i0, n):
            t = (i - i0) / float(RATE)
            env = min(1.0, t / 0.004) * math.exp(-t * 9.0)
            buf[i] += env * (math.sin(2 * math.pi * hz * t) + 0.25 * math.sin(4 * math.pi * hz * t))
    fade = int(RATE * 0.03)                                 # 끝에서 뚝 끊기지 않게
    for i in range(fade):
        buf[n - 1 - i] *= i / float(fade)
    top = max(abs(v) for v in buf) or 1.0
    pcm = array.array("h", (int(v / top * VOLUME * 32767) for v in buf))
    if sys.byteorder == "big":
        pcm.byteswap()
    out = io.BytesIO()
    w = wave.open(out, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(pcm.tobytes())
    w.close()
    return out.getvalue()


def path():
    """소리 파일의 자리. 없으면 만든다."""
    p = os.path.join(config.data_dir(), NAME)
    if not os.path.exists(p) or os.path.getsize(p) < 1000:
        tmp = p + ".part"
        with open(tmp, "wb") as f:
            f.write(wav_bytes())
        os.replace(tmp, p)
    return p


def _sound(p):
    """운영체제에 맡겨 튼다 (기다리지 않는다). 검사는 이 함수를 갈아 끼운다 - 소리를 내지 않는다."""
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    elif sys.platform == "darwin":
        from AppKit import NSSound
        s = NSSound.alloc().initWithContentsOfFile_byReference_(p, True)
        if s is None:
            raise RuntimeError("소리 파일을 못 읽었습니다")
        _keep[0] = s
        s.play()


def play():
    """한 번 울린다. 못 내면 False."""
    try:
        _sound(path())
        return True
    except Exception as e:                                  # noqa: BLE001
        if not _said[0]:
            _said[0] = True
            config.log("알림 소리를 못 냈습니다: %s" % e)
        return False


def on(settings):
    return bool((settings or {}).get("alertSound", False))


def _hushed():
    """긴급 숨기기 중 · 전체 화면 앱 · 발표 중."""
    try:
        from . import stealth
        if stealth.active():
            return True
    except Exception:                                       # noqa: BLE001
        pass
    try:
        return bool(PLAT.fullscreen_busy())
    except Exception:                                       # noqa: BLE001
        return False


def ring(app, kind, key=None):
    """kind 의 일이 생겼다. 켜져 있고 울려도 되는 때면 한 번 울린다 (울렸으면 True).

    key 를 주면 같은 key 로는 다시 안 울린다 - 못 울린 때(숨기기 중 · 방금 울림)도 지나간 일로 친다. 뒤늦게 울리면
    무슨 소리인지 알 수 없다."""
    if not on(getattr(app, "settings", None)):
        return False
    if key is not None:
        if _rang.get(kind) == key:
            return False
        _rang[kind] = key
    now = time.monotonic()
    if _last[0] is not None and now - _last[0] < GAP:
        return False
    if _hushed():
        return False
    _last[0] = now
    return play()
