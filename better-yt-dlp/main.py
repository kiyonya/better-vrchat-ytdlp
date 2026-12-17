import os
import re
import stat
import sys
import time
import traceback
from urllib.parse import parse_qsl, urlencode,SplitResult,urlsplit
from init import ParserContext
from preflight import preflight_url
from utils import is_url_match_pattern,is_url_match_any_pattern,is_localhost,is_private_network,can_tcp_connect,expand_uri_template
from ytdlp import ytdlp
import plugins.bilibili
from default import DEFAULT_PORTS
from fallback import fallback_resolver

def _strip_url(uri:SplitResult,strip_queries:list[str]):
    pairs = parse_qsl(uri.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if k not in strip_queries]
    return uri._replace(query=urlencode(kept, doseq=True))

def loop(ctx:ParserContext,lp:int = 1) -> str:
    if lp>ctx.config.max_parse_loop_depth:
        raise RuntimeError(f"max_parse_loop_depth exceeded, url={ctx.url}")
    ctx.log.debug(f"[loop={lp}] start url={ctx.url}")
    try:
        strips = ctx.config.rules.strip_query
        if len(strips.keys()):
            for rule in strips.keys():
                if is_url_match_pattern(ctx.uri,rule):
                    strip = strips.get(rule,[])
                    before = ctx.url
                    ctx.uri = _strip_url(ctx.uri,strip)
                    after = ctx.url
                    if before != after:
                        ctx.log.debug(f"[strip-url] rule={rule} stripped_queries={strip} url={before} -> {after}")
                    else:
                        ctx.log.debug(f"[strip-url] rule={rule} matched but nothing stripped url={before}")

        # ${path} ${netloc} ${host} ${query} ${fragments} ${scheme} ${port}
        is_override,o_rule,override_target = ctx.is_override
        if  is_override and override_target is not None:
            try:
                expanded_target = expand_uri_template(ctx.uri,str(override_target))
                if "://" not in expanded_target:
                    expanded_target = f"{ctx.uri.scheme}://{expanded_target}"
                target = urlsplit(expanded_target)
                target.port
                if not target.scheme or not target.netloc:
                    raise ValueError("override target requires scheme and netloc")
            except Exception as e:
                ctx.log.warning(f"[override] invalid target rule={o_rule} target={override_target} error={e}")
            else:
                overrided = SplitResult(scheme=target.scheme,netloc=target.netloc,path=target.path,query=target.query,fragment=target.fragment)
                ctx.log.info(f"[override] match rule={o_rule} target={expanded_target}")
                ispl = is_localhost(overrided) or is_private_network(overrided)
                tcp_check_port: int | None = overrided.port or DEFAULT_PORTS.get((overrided.scheme or "").lower(), None)

                can_override = tcp_check_port and can_tcp_connect(overrided.hostname,tcp_check_port) if ispl else True
                if can_override:
                    ctx.uri = overrided
                    ctx.log.info(f"[override] applied override={override_target} target={expanded_target} url={ctx.url} is_private_or_localhost={ispl} tcp_port={tcp_check_port}")
                    return loop(ctx,lp+1)
                ctx.log.warning(f"[override] override skipped! is_private_or_localhost={ispl} tcp_port={tcp_check_port}, please check your connection")
            
        if ctx.is_geturl_mode:
            if ctx.config.plugins.enable_bilibili_resolver and is_url_match_any_pattern(ctx.uri,plugins.bilibili.ALLOW_URL_PATTERNS):
                url = ctx.url
                path = ctx.uri.path
                bv_match = re.match(
                    r"^/video/(BV[0-9A-Za-z]{10})(?:/|$)", path or ""
                )
                if bv_match:
                    bvid = bv_match.group(1)
                    ctx.log.info(f"[bilibili] match url={url} bvid={bvid}")
                    try:
                        return plugins.bilibili.get_bilibili_play_url(bvid)
                    except Exception as e:
                        ctx.log.warning(f"[bilibili] parse failed bvid={bvid} error={e}, fallback to next rule")

            is_direct,d_rule = ctx.is_direct
            if is_direct and d_rule is not None:
                url = ctx.url
                ctx.log.info(f"[direct] match rule={d_rule} url={url}")
                return url

            is_preflight,p_rule = ctx.is_preflight
            if is_preflight and p_rule is not None:
                url = ctx.url
                ctx.log.info(f"[preflight] match rule={p_rule} url={url}")
                next_uri,is_end = preflight_url(ctx)
                if is_end:
                    ctx.log.info(f"[preflight] resolved url={url}")
                    return url
                if next_uri is not None:
                    ctx.uri = next_uri
                    ctx.log.info(f"[preflight] redirect url={url} -> {next_uri.geturl()}")
                    return loop(ctx,lp+1)
        try:
            return ytdlp(ctx)
        except Exception as e:
            ctx.log.warning(f"[ytdlp] parse failed url={ctx.url} error={e}")

        try:
            return fallback_resolver(ctx)
        except Exception as e:
            ctx.log.warning(f"[fallback] parse failed url={ctx.url} error={e}")

        raise RuntimeError(f"failed to resolve url={ctx.url}")
    finally:
        pass

def main() -> int:
    ctx:ParserContext | None = None
    exe = os.path.abspath(sys.executable) if sys.executable and getattr(sys, "frozen", False)and os.path.isfile(os.path.abspath(sys.executable)) else None
    try:
        start = int(time.time() * 1000)
        args = sys.argv[1:]
        ctx = ParserContext(args)
        result:str = loop(ctx)
        elapsed = int(time.time() * 1000) - start
        if result is not None:
            sys.stdout.write(result)
            sys.stdout.flush()
        ctx.log.info(f"[result] url={result}")
        ctx.log.info(f"[result] elapsed={elapsed}ms")
        return 0
    except Exception as e:
        es = traceback.format_exc().rstrip()
        if ctx is not None:
            ctx.log.error(f"[error] unhandled exception: {type(e).__name__}: {e}\n{es}")
        sys.stderr.write(es)
        sys.stderr.flush()
        return 1
    finally:
        try:
            if exe is not None:
                current_mode = os.stat(exe).st_mode
                new_mode = current_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
                if new_mode != current_mode:
                    os.chmod(exe, new_mode)
                    if ctx is not None:
                        ctx.log.info(f"[cleanup] executable set to read-only path={exe}")
                elif ctx is not None:
                    ctx.log.debug(f"[cleanup] executable already read-only path={exe}")
        except Exception as e:
            if ctx is not None:
                ctx.log.warning(f"[cleanup] failed to set executable read-only path={exe} error={e}")

if __name__ == "__main__":
   sys.exit(main())