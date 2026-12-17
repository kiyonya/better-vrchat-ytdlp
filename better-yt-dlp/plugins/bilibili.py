# https://github.com/kiyonya/BiliParser-API
import hashlib
import hmac
import secrets
import time
import uuid
from urllib.parse import quote

import requests

ALLOW_URL_PATTERNS = ["*://bilibili.com/*", "*://*.bilibili.com/*"]

_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36 Edg/149.0.0.0"
)
_REFERER = "https://www.bilibili.com"
_VIDEO_VIEW_API = "https://api.bilibili.com/x/web-interface/view"
_VIDEO_PLAY_URL_API = "https://api.bilibili.com/x/player/playurl"
_VIDEO_WBI_PLAY_URL_API = "https://api.bilibili.com/x/player/wbi/playurl"
_FINGER_SPI_API = "https://api.bilibili.com/x/frontend/finger/spi"
_WEB_TICKET_API = (
    "https://api.bilibili.com/bapis/bilibili.api.ticket.v1.Ticket/GenWebTicket"
)
_WEB_NAV_API = "https://api.bilibili.com/x/web-interface/nav"
_MIXIN_KEY_CHARSET = (
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
)
_MIXIN_KEY_ENC = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]


def _md5_hex(value):
    return hashlib.md5(value.encode("utf-8")).hexdigest()


def _hmac_sha256_hex(key, value):
    return hmac.new(
        key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def _file_stem(url):
    last = url.rsplit("/", 1)[-1]
    return last.split(".", 1)[0]


def _extract_durl(data):
    if not isinstance(data, dict) or data.get("code") != 0:
        return None
    durl = (data.get("data") or {}).get("durl") or []
    if not durl or not isinstance(durl[0], dict):
        return None
    url = durl[0].get("url")
    return url if isinstance(url, str) and url else None


def get_bilibili_play_url(bvid):
    ts = int(time.time())
    with requests.Session() as session:
        session.trust_env = False
        session.headers.update({"User-Agent": _BROWSER_UA})

        buvid3 = buvid4 = ticket = None
        ticket_expires = None
        wbi_img = wbi_sub = None
        try:
            data = session.get(_FINGER_SPI_API, timeout=10).json().get("data") or {}
            buvid3 = data.get("b_3")
            buvid4 = data.get("b_4")
        except Exception:
            pass

        try:
            hexsign = _hmac_sha256_hex("XgwSnGZ1p", f"ts{ts}")
            data = session.post(
                _WEB_TICKET_API,
                params={
                    "key_id": "ec02",
                    "hexsign": hexsign,
                    "context[ts]": str(ts),
                    "csrf": "",
                },
                timeout=10,
            ).json().get("data") or {}
            ticket = data.get("ticket")
            created_at = data.get("created_at")
            ttl = data.get("ttl")
            if isinstance(created_at, (int, float)) and isinstance(ttl, (int, float)):
                ticket_expires = int(created_at) + int(ttl)
            nav = data.get("nav") or {}
            wbi_img = nav.get("img")
            wbi_sub = nav.get("sub")
        except Exception:
            pass

        hex37 = secrets.token_hex(19)[:37]
        cookies = {
            "enable_web_push": "DISABLE",
            "b_lsid": secrets.token_hex(4).upper() + "_" + format(ts, "X"),
            "theme_style": "light",
            "_uuid": str(uuid.uuid4()).upper() + f"{ts % 100000:05d}infoc",
            "buvid3": buvid3
            or f"{hex37[0:8]}-{hex37[8:12]}-{hex37[12:16]}-"
            f"{hex37[16:20]}-{hex37[20:]}infoc",
        }
        if ticket:
            cookies["bili_ticket"] = ticket
        if buvid4:
            cookies["buvid4"] = buvid4
        if ticket_expires is not None:
            cookies["bili_ticket_expires"] = str(ticket_expires)
        cookies["b_nut"] = str(ts)
        cookies["buvid_fp"] = _md5_hex(str(uuid.uuid4()))
        cookies["CURRENT_FNVAL"] = "2000"
        cookies["lang"] = "zh-Hans"

        session.headers.update(
            {
                "Referer": _REFERER,
                "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items()),
            }
        )

        view = session.get(
            _VIDEO_VIEW_API, params={"bvid": bvid}, timeout=10
        ).json()
        if view.get("code") != 0:
            raise RuntimeError(
                f"cannot get bilibili video info: "
                f"{view.get('message') or view.get('code')}"
            )
        data = view.get("data") or {}
        cid = None
        for item in data.get("pages") or []:
            if item.get("page") == 1:
                cid = item.get("cid")
                break
        if not cid:
            cid = data.get("cid")
        if not cid or cid <= 0:
            raise RuntimeError("cannot find bilibili video part p=1")

        play_params = {
            "cid": str(cid),
            "qn": "112",
            "try_look": "1",
            "platform": "html5",
            "high_quality": "1",
            "otype": "json",
            "fnval": "1",
            "fourk": "1",
            "fnver": "0",
            "bvid": bvid,
        }

        try:
            url = _extract_durl(
                session.get(
                    _VIDEO_PLAY_URL_API, params=play_params, timeout=10
                ).json()
            )
            if url:
                return url
        except Exception:
            pass

        if not wbi_img or not wbi_sub:
            nav = session.get(_WEB_NAV_API, timeout=10).json()
            wbi = (nav.get("data") or {}).get("wbi_img") or {}
            wbi_img = wbi.get("img_url")
            wbi_sub = wbi.get("sub_url")
        if not wbi_img or not wbi_sub:
            raise RuntimeError("cannot get nav wbi")

        origin = _file_stem(wbi_img) + _file_stem(wbi_sub)
        mixin_key = "".join(
            origin[index] for index in _MIXIN_KEY_ENC if index < len(origin)
        )[:32]

        full_params = {**play_params, "wts": str(int(time.time()))}
        query = "&".join(
            f"{key}={quote(str(value), safe='')}"
            for key, value in full_params.items()
        )
        signed = {
            **full_params,
            "w_rid": _md5_hex(query + mixin_key),
            "qv_id": "".join(
                secrets.choice(_MIXIN_KEY_CHARSET) for _ in range(32)
            ),
        }
        url = _extract_durl(
            session.get(
                _VIDEO_WBI_PLAY_URL_API, params=signed, timeout=10
            ).json()
        )
        if url:
            return url
        raise RuntimeError("cannot get bilibili play url")
