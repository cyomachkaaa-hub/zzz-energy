"""Читает заряд ZZZ из HoYoLAB и пишет energy.json для виджета Cascade.

Запускается из GitHub Actions раз в 5 минут.
Токены берутся из GitHub Secrets (LTOKEN_V2, LTUID_V2) и не попадают в репозиторий.
"""
import hashlib
import json
import os
import random
import string
import time
import urllib.parse
import urllib.request
from pathlib import Path

SALT = "6s25p5ox5y14umn1p61aqyyvbvvl3lrt"
CARD_URL = "https://bbs-api-os.hoyolab.com/game_record/card/wapi/getGameRecordCard"
NOTE_URL = "https://sg-act-nap-api.hoyolab.com/event/game_record_zzz/api/zzz/note"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/112.0.0.0 Safari/537.36 Edg/112.0.1722.46"
)

LTOKEN_V2 = os.environ["LTOKEN_V2"].strip()
LTUID_V2 = os.environ["LTUID_V2"].strip()
UID = (os.environ.get("UID") or "1505070753").strip()
SERVER = (os.environ.get("SERVER") or "prod_gf_eu").strip()


def make_ds():
    t = str(int(time.time()))
    r = "".join(random.choice(string.ascii_letters) for _ in range(6))
    h = hashlib.md5(f"salt={SALT}&t={t}&r={r}".encode()).hexdigest()
    return f"{t},{r},{h}"


def headers(extra=None):
    h = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://hoyolab.com",
        "Origin": "https://hoyolab.com",
        "user-agent": UA,
        "x-rpc-app_version": "1.5.0",
        "x-rpc-client_type": "5",
        "x-rpc-language": "ru-ru",
        "Cookie": (
            f"ltoken_v2={LTOKEN_V2}; ltuid_v2={LTUID_V2}; "
            f"account_id={LTUID_V2}; account_id_v2={LTUID_V2}"
        ),
    }
    if extra:
        h.update(extra)
    return h


def get_json(url):
    req = urllib.request.Request(url, headers=headers({"DS": make_ds()}))
    with urllib.request.urlopen(req, timeout=25) as res:
        return json.loads(res.read().decode("utf-8"))


def get_role():
    # Автоопределение по карте аккаунтов; UID/SERVER — подстраховка
    try:
        card = get_json(f"{CARD_URL}?uid={urllib.parse.quote(LTUID_V2)}")
        for item in (card.get("data") or {}).get("list") or []:
            if item.get("game_id") == 8 and item.get("game_role_id"):
                return str(item["game_role_id"]), str(item["region"])
    except Exception as exc:
        print("Карта аккаунтов недоступна:", exc)
    return UID, SERVER


def main():
    uid, server = get_role()
    url = NOTE_URL + "?" + urllib.parse.urlencode(
        {"server": server, "role_id": uid, "lang": "ru-ru"}
    )
    body = get_json(url)
    if body.get("retcode") != 0 or not (body.get("data") or {}).get("energy"):
        raise RuntimeError("HoYoLAB: " + str(body.get("message") or body.get("retcode")))

    en = body["data"]["energy"]
    current = float(en["progress"]["current"])
    max_energy = float(en["progress"]["max"] or 240)
    now_sec = int(time.time())
    ts = int(en.get("current_ts") or now_sec)
    full_raw = int(en.get("stamina_full_ts") or 0)

    restore = float(en.get("restore") or 0)
    if not (0 < restore <= 3600):
        restore = (
            round((full_raw - ts) / (max_energy - current))
            if full_raw > ts and max_energy > current
            else 360
        )
    full_ts = full_raw if full_raw > ts else ts + round((max_energy - current) * restore)

    out = {
        "current": current,
        "max": max_energy,
        "restore": int(round(restore)),
        "ts": ts,
        "fullTs": int(full_ts),
    }
    Path("energy.json").write_text(
        json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print("energy.json:", out)


if __name__ == "__main__":
    main()
