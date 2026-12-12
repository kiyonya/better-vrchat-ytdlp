import contextlib
import io
import os
import re
import shutil
import socket
import sys
import stat
import time
import traceback
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

import requests
from yt_dlp import YoutubeDL, parse_options

import logger
from plugins.bilibili import get_bilibili_play_url
from proxy import get_windows_sys_proxy
from default import *
from config import load_app_config

COOKIES_FILE = "cookies.txt"
INCLUDE_BINARY = "bin"
INCLUDE_QJS_RUNTIME = "qjs.exe"

APP_DATA = "ytdlp-appdata"
APP_CACHE = "cache"
CONFIG_FILE = "ytdlp-config.yaml"

config = None
proxy_env = {}
log = logger.NullLog()

app_dir = installer_tempdir = app_data_dir = app_cache_dir = ""

def _flatten_arguments(arguments):
    process_args = []
    for key, value in arguments.items():
        if key:
            process_args.append(key)
        if value:
            process_args.append(str(value))
    return process_args

def _resolve_js_runtime():
    if shutil.which("node"):
        return "node"
    if shutil.which("deno"):
        return "deno"
    qjs = os.path.join(installer_tempdir, INCLUDE_BINARY, INCLUDE_QJS_RUNTIME)
    if os.path.exists(qjs):
        return f"quickjs:{os.path.abspath(qjs)}"
    return None

def _create_temp_cookies():
    source = os.path.join(app_data_dir, COOKIES_FILE)
    if not os.path.exists(source):
        return None
    path = os.path.join(installer_tempdir, f"cookies-{os.getpid()}.txt")
    try:
        shutil.copyfile(source, path)
    except OSError:
        return None
    return path

def _find_target_url(args):
    for i, current in enumerate(args):
        last = args[i - 1] if i >= 1 else None
        if last in ("--proxy", "-p", "--proxy="):
            continue
        if current.startswith("--proxy="):
            continue
        try:
            parsed = urlsplit(current)
            parsed.port
        except ValueError:
            continue
        if parsed.scheme.lower() in DEFAULT_URL_SCHEMAS and parsed.hostname:
            return current, args[:i] + args[i + 1:]
    return None, args

def is_option(arg):
    return arg.startswith("-") and len(arg) > 1

def _parse_arguments_map(args):
    arguments = {}
    i = 0
    while i < len(args):
        arg = args[i]
        if not is_option(arg):
            i += 1
            continue
        if i + 1 < len(args) and not is_option(args[i + 1]):
            arguments[arg] = args[i + 1]
            i += 2
        else:
            arguments[arg] = ""
            i += 1
    return arguments

def _is_effective_port(uri):
    try:
        port = uri.port
    except ValueError:
        port = None
    if port is not None:
        return port
    return DEFAULT_PORTS.get((uri.scheme or "").lower())

def _split_host_port(raw):
    s = raw.strip()
    if s.startswith("["):
        end = s.find("]")
        if end < 0:
            return s, None
        host = s[1:end]
        rest = s[end + 1:]
        port = None
        if rest.startswith(":"):
            try:
                port = int(rest[1:])
            except ValueError:
                port = None
        return host, port
    idx = s.rfind(":")
    if idx < 0:
        return s, None
    try:
        port = int(s[idx + 1:])
    except ValueError:
        return s, None
    return s[:idx], port

def _matches_hostname(uri, rule):
    trimmed = rule.strip()
    if not trimmed:
        return False
    rule_host, rule_port = _split_host_port(trimmed)
    if not rule_host:
        return False
    host = (uri.hostname or "").lower()
    normalized = rule_host.lower()
    if normalized.startswith("*"):
        suffix = normalized[1:]
        host_matches = host == suffix or host.endswith(suffix)
    else:
        host_matches = host == normalized
    if not host_matches:
        return False
    if rule_port is not None and _is_effective_port(uri) != rule_port:
        return False
    return True

def _find_hostname_override(overrides, uri):
    for rule, value in overrides.items():
        if _matches_hostname(uri, rule):
            return value
    return None

def _is_hostname_matches_any(uri, rules):
    if not rules:
        return False
    return any(_matches_hostname(uri, rule) for rule in rules)

def _can_tcp_connect(host, port, timeout=0.5):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

def _replace_host_port(uri, host, port):
    host_part = f"[{host}]" if ":" in host and not host.startswith("[") else host
    include_port = port is not None and port != DEFAULT_PORTS.get((uri.scheme or "").lower())
    netloc = f"{host_part}:{port}" if include_port else host_part
    if uri.username:
        userinfo = uri.username
        if uri.password:
            userinfo += ":" + uri.password
        netloc = f"{userinfo}@{netloc}"
    return uri._replace(netloc=netloc)

def _read_proxy_from_env():
    def get(name):
        return (
            os.environ.get(name)
            or os.environ.get(name.lower())
            or os.environ.get(name.upper())
        )

    return {"https": get("HTTPS_PROXY"), "http": get("HTTP_PROXY")}

def _get_proxy():
    sys_proxy = get_windows_sys_proxy()
    if sys_proxy.get("http") or sys_proxy.get("https"):
        return sys_proxy
    return _read_proxy_from_env()

def _select_proxy(uri):
    if not len(proxy_env.keys()):
        return None
    https = proxy_env.get("https")
    http = proxy_env.get("http")
    if uri is not None and (uri.scheme or "").lower() in ("https", "wss"):
        return https or http
    return http or https

def _strip_url(uri,strip_queries):
    pairs = parse_qsl(uri.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if k not in strip_queries]
    return uri._replace(query=urlencode(kept, doseq=True))

def create_yt_dlp(arguments, uri):
    if uri is None:
        raise ValueError("no url provided to run yt-dlp!")

    assert config is not None
    if len(config.strip_url_queries.keys()):
        for host in config.strip_url_queries.keys():
            if _matches_hostname(uri,host):
                strips = config.strip_url_queries.get(host,[])
                log.debug(f"match strip url hostname <{host}> with strips [{' '.join(strips)}]")
                uri = _strip_url(uri,strips)

    url = uri.geturl()
    log.debug(f"start yt-dlp with url: {url}")
    args = dict(arguments or {})
    args.setdefault("--get-url","")

    if "--proxy" not in args and "-p" not in args:
        ytdlp_proxy = _select_proxy(uri)
        if ytdlp_proxy:
            args["--proxy"] = ytdlp_proxy

    temp_cookies = None
    if "--cookies-from-browser" not in args and "--cookies" not in args and "--no-cookies" not in args:
        temp_cookies = _create_temp_cookies()
        log.debug(f"create temp cookies {temp_cookies}")
        if temp_cookies:
            args["--cookies"] = temp_cookies

    if "--format" not in args and "-f" not in args:
        args["--format"] = "mp4/best"

    if "--cache-dir" not in args and "--no-cache-dir" not in args:
        args["--cache-dir"] = app_cache_dir

    if "--js-runtime" not in args:
        js_runtime = _resolve_js_runtime()
        if js_runtime:
            args["--js-runtime"] = js_runtime

    process_args = _flatten_arguments(args)
    process_args.append(url)
    log.info(f"start yt-dlp with arguments: [{' '.join(process_args)}]")

    out = io.StringIO()
    err = io.StringIO()
    info = None
    before_cwd = os.getcwd()
    try:
        try:
            os.chdir(installer_tempdir)
            log.debug(f"change cwd={installer_tempdir}")
        except OSError:
            pass
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                parsed = parse_options(process_args)
            except SystemExit:
                raise RuntimeError(
                    err.getvalue().strip() or "invalid yt-dlp arguments"
                )
            parsed.ydl_opts["quiet"] = True
            with YoutubeDL(parsed.ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
    finally:
        try:
            os.chdir(before_cwd)
            log.debug(f"restore cwd={before_cwd}")
        except OSError:
            pass
        if temp_cookies and os.path.exists(temp_cookies):
            try:
                os.remove(temp_cookies)
                log.debug(f"removed temp cookies {temp_cookies}")
            except OSError:
                pass

    error_message = err.getvalue().strip()
    if not info:
        raise RuntimeError(error_message or "yt-dlp returned no info")
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise RuntimeError(error_message or "empty playlist")
        info = entries[0]

    result = info.get("url")
    if not result:
        requested = info.get("requested_formats") or []
        if requested:
            result = requested[0].get("url") # type: ignore
    if not result:
        raise RuntimeError(error_message or "no url in info")
    return result

def preflight_url(uri):
    chosen_proxy = _select_proxy(uri)
    proxies = None
    if chosen_proxy:
        proxies = {"http": chosen_proxy, "https": chosen_proxy}
        log.info(f"preflight with proxy: {chosen_proxy}")
    session = requests.Session()
    session.trust_env = False
    try:
        resp = session.head(
            uri.geturl(),
            allow_redirects=False,
            timeout=5,
            proxies=proxies,
        )
        status = resp.status_code
        log.debug(f"preflight status={status}")
        if status == 200:
            content_type = resp.headers.get("content-type", "")
            if "video/" in content_type or "audio/" in content_type:
                return uri, True
        elif status in (301, 302, 307):
            location = resp.headers.get("location")
            if location:
                next_url = urljoin(uri.geturl(), location)
                try:
                    next_uri = urlsplit(next_url)
                    next_uri.port
                except ValueError:
                    return None
                if next_uri != uri:
                    return next_uri, False
        return None
    except Exception as e:
        log.warning(f"preflight failed for {uri.geturl()}: {e}")
        return None
    finally:
        session.close()

def process_loop(arguments, url, allow_preflight=True):
    if url is None:
        raise ValueError("no url provided to process_loop")
    uri = urlsplit(url)

    assert config is not None
    override = _find_hostname_override(config.rules.override, uri)
    if override is not None:
        new_host, new_port = _split_host_port(override)
        if new_host:
            is_localhost = (
                new_host.lower() == "localhost"
                or new_host in ("127.0.0.1", "::1")
            )
            if is_localhost:
                log.info(f"hostname override to localhost: {uri.hostname} -> {new_host}")
            can_override = (
                _can_tcp_connect(new_host, new_port if new_port is not None else 80)
                if is_localhost
                else True
            )
            if can_override:
                before = f"{uri.hostname}:{_is_effective_port(uri)}"
                new_port_effective = new_port if new_port is not None else uri.port
                uri = _replace_host_port(uri, new_host, new_port_effective)
                log.info(
                    f"hostname override {before} -> "
                    f"{uri.hostname}:{_is_effective_port(uri)}"
                )
            else:
                log.info("hostname override skipped")

    is_get_url_mode = "--get-url" in arguments
    if is_get_url_mode:

        if config.enable_biliplugin:
            host = (uri.hostname or "").lower()
            bilibili_match = re.match(
                r"^/video/(BV[0-9A-Za-z]{10})(?:/|$)", uri.path or ""
            )
            if (host in ("bilibili.com", "www.bilibili.com", "m.bilibili.com") and bilibili_match):
                bvid = bilibili_match.group(1)
                log.info(f"bilibili match: {uri.geturl()} bvid={bvid}")
                try:
                    return get_bilibili_play_url(bvid)
                except Exception as e:
                    log.warning(f"bilibili parse failed, process next: {e}")

               
        if _is_hostname_matches_any(uri, config.rules.direct):
            log.info(f"direct match: {uri.geturl()}")
            return uri.geturl()

        if allow_preflight and _is_hostname_matches_any(uri, config.rules.preflight):
            log.info(f"preflight match: {uri.geturl()}")
            pre = preflight_url(uri)
            if pre is not None:
                next_uri, is_end = pre
                log.info(
                    f"preflight redirect: {uri.geturl()} -> {next_uri.geturl()}"
                )
                if is_end:
                    return next_uri.geturl()
                return process_loop(
                    arguments, next_uri.geturl(), allow_preflight=False
                )
            log.info(f"preflight skipped or no redirect: {uri.geturl()}")

    log.info(f"pass to yt-dlp: {uri.geturl()}")
    return create_yt_dlp(arguments, uri)

def _get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

def main():
    global config, proxy_env, log,app_dir,app_data_dir,installer_tempdir,app_cache_dir

    # - lsdir
    app_dir = _get_app_dir()
    app_data_dir = os.path.join(app_dir,APP_DATA)
    os.makedirs(app_data_dir, exist_ok=True)
    installer_tempdir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    app_cache_dir = os.path.join(app_data_dir,APP_CACHE)
    os.makedirs(app_cache_dir, exist_ok=True)
    os.chdir(app_dir)
    exe = os.path.abspath(sys.executable) if sys.executable and getattr(sys, "frozen", False) and os.path.isfile(os.path.abspath(sys.executable)) else None
    # - 

    start = int(time.time() * 1000)
    log = logger.AppLog.create(os.path.join(app_data_dir, "logs"))

    log.info(f"app_dir={app_dir},app_data_dir={app_data_dir},installer_tempdir={installer_tempdir},app_cache_dir={app_cache_dir},exe={exe}")
    
    try:
        proxy_env = _get_proxy()
        log.debug(f"proxy_env={proxy_env}")
        args = sys.argv[1:]
        config = load_app_config(os.path.join(app_data_dir, CONFIG_FILE))
        if len(args) <= 0:
            log.error(f"no arguments,exit")
            return 2
        
        url, rest = _find_target_url(args)
        # args
        arguments_map = _parse_arguments_map(rest)
        config_custom_arguments_map = _parse_arguments_map(config.custom_arguments)
        rm_args = {*DEFAULT_REMOVE_YTDLP_ARGS,*config.remove_arguments}
        custom_args = {**DEFAULT_CUSTOM_YTDLP_ARGS_MAP,**config_custom_arguments_map}
        rm_args -= custom_args.keys()
        for k,v in custom_args.items():
            arguments_map[k] = v
        for r in rm_args:
            arguments_map.pop(r,None)
        # ---

        log.debug(f"url={url}")
        log.debug(f"map={arguments_map}")
        log.info(f"start uri={url if url is not None else '(none)'}")
        try:
            result = process_loop(arguments_map, url)
        except Exception as e:
            es = traceback.format_exc().rstrip()
            log.error(traceback.format_exc().rstrip())
            sys.stderr.write(es)
            return 1
        log.info(f"done! result={result}")
        log.info(f"everything done in {int(time.time() * 1000) - start}ms")
        if result is not None:
            sys.stdout.write(result)
        sys.stdout.flush()
        return 0
    finally:
        try:
            if exe is not None:
                current_mode = os.stat(exe).st_mode
                new_mode = current_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
                os.chmod(exe, new_mode)
                log.info(f"set executable file to read-only: {exe}")
        except Exception as e:
            log.warning(f"failed to set executable file to read-only: {e}")
            pass
        log.close()

if __name__ == "__main__":
    sys.exit(main())
