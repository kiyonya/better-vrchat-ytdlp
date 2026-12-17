import requests
from init import ParserContext

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36 Edg/159.0.0.0"
PLAYABLE_MIMETYPES = (
    "video/",
    "audio/",
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
    "application/dash+xml",
)

def fallback_resolver(ctx:ParserContext) -> str:

    url = ctx.url
    res = requests.head(url,timeout=5,allow_redirects=True,proxies=ctx.proxies,headers={
                "User-Agent":_UA
            })
    content_type = res.headers.get("content-type",None)
    res_url = res.url
    status = res.status_code
    if status == 200:
        if content_type is not None:
            for mt in PLAYABLE_MIMETYPES:
                if content_type.startswith(mt):
                    ctx.log.info(f"[fallback] playable url={res_url} content_type={content_type!r}")
                    return res_url
    raise RuntimeError(f"failed to resolve url={url} status={status} content_type={content_type!r}")
        