from urllib.parse import urljoin, urlsplit,SplitResult
import requests
from init import ParserContext

def preflight_url(ctx:ParserContext) -> tuple[SplitResult | None,bool]:
    proxies = ctx.proxies
    if proxies:
        ctx.log.info(f"[preflight] using proxy={proxies}")
    session = requests.Session()
    session.trust_env = False
    cluri = ctx.cluri
    url = ctx.url
    try:
        resp = session.head(
            url,
            allow_redirects=False,
            timeout=5,
            proxies=ctx.proxies,
        )
        status = resp.status_code
        content_type = resp.headers.get("content-type", "")
        location = resp.headers.get("location")
        ctx.log.debug(
            f"[preflight] head url={url} status={status} content_type={content_type!r} location={location!r}"
        )
        if status == 200:
            if "video/" in content_type or "audio/" in content_type:
                ctx.log.debug(f"[preflight] media response url={url} content_type={content_type!r}")
                return cluri,True
            ctx.log.debug(f"[preflight] non-media response url={url} content_type={content_type!r}")
        elif status in (301, 302, 307):
            if location:
                next_url = urljoin(url, location)
                try:
                    next_uri = urlsplit(next_url)
                    next_uri.port
                except ValueError:
                    ctx.log.warning(f"[preflight] invalid redirect url={url} location={location!r}")
                    return None,False
                if next_uri != ctx.uri:
                    ctx.log.debug(f"[preflight] redirect url={url} status={status} next={next_uri.geturl()}")
                    return next_uri,False
                ctx.log.debug(f"[preflight] redirect ignored url={url} reason=same destination")
            else:
                ctx.log.debug(f"[preflight] redirect without location url={url} status={status}")
        else:
            ctx.log.debug(f"[preflight] no usable response url={url} status={status}")
        return None,False
    except Exception as e:
        ctx.log.warning(f"[preflight] request failed url={url} error={e}")
        return None,False
    finally:
        session.close()
