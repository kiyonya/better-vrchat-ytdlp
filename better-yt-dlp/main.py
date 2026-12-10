import contextlib
import io
import os
import shutil
import socket
import sys
import stat
import time
import traceback
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

import requests
import yaml
from yt_dlp import YoutubeDL, parse_options

import logger
from proxy import get_windows_sys_proxy

COOKIES_FILE = "cookies.txt"
CACHE_DIR = "cache"
INCLUDE_BINARY = "bin"
INCLUDE_QJS_RUNTIME = "qjs.exe"

APP_DATA = "ytdlp-appdata"
CONFIG_FILE = "ytdlp-config.yaml"
URL_SCHEMES = {"http", "https", "ws", "wss", "ftp"}
DEFAULT_PORTS = {"http": 80, "https": 443, "ftp": 21, "ws": 80, "wss": 443}
YT_HOSTS = ["*youtube.com", "*youtu.be", "*youtubekids.com", "*yt.be"]
YOUTUBE_URI_IGNORE_QUERIES = ["list", "index", "t", "start_radio", "pp"]
EXTRA_YTDLP_ARGS = {
    "--extractor-args":"youtube:player_js_variant=tv",
    "--rm-cache-dir":"",
    "--no-cache-dir":""
}
RM_VRCHAT_YTDLP_ARGS = ["--exp-allow","--wild-allow"]
CONFIG_TEMPLATE = \
"""
# Config of Better-VRChat-Ytdlp
# Use browser cookies, e.g. chrome / firefox / edge; leave empty to use local cookies.txt
cookies-from-browser: ""
rules:
  direct:
    - "cdn.pypy.dance"
    - "806bb815.cdn.pypy.dance"
    - "dance.judy.moe"
    - "judy.b-cdn.net"
    - "*cdn.pypy.dance"
    - "*bilivideo.com"
    - "bili.nekocha.top"
    - "bili.nekocha.moe"
    - "*googlevideo.com"
    - "api.udon.dance"
    - "play.udon.dance"
    - "api.kipfel.vrchat.org.cn"
    - "127.0.0.1"
    - "localhost"
  preflight:
    - "api.pypy.dance"
  override:
"""
config = None
proxy_env = {}
log = logger.NullLog()

app_dir = installer_tempdir = app_data_dir = ""

def _has_option(arguments, *names):
    for key in arguments:
        if key in names:
            return True
        if any(name + "=" in key for name in names):
            return True
    return False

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

def _make_tempcookies():
    source = os.path.join(app_data_dir, COOKIES_FILE)
    if not os.path.exists(source):
        return None
    path = os.path.join(installer_tempdir, f"cookies-{os.getpid()}.txt")
    try:
        shutil.copyfile(source, path)
    except OSError:
        return None
    return path

def run_vrchat_geturl_dlp(arguments, uri):
    if uri is None:
        raise ValueError("no url provided to run yt-dlp!")
    uri = strip_youtube_query(uri)
    assert uri is not None
    url = uri.geturl()
    log.debug(f"start yt-dlp with url: {url}")
    args = dict(arguments or {})
    proxy = select_proxy(uri)
    if proxy and not _has_option(args, "--proxy", "-p"):
        args["--proxy"] = proxy
    cookies_from_browser = (config.cookies_from_browser if config else "").strip()
    if cookies_from_browser and not _has_option(
        args, "--cookies-from-browser", "--cookies"
    ):
        args["--cookies-from-browser"] = cookies_from_browser

    if not _has_option(args, "--js-runtime"):
        js_runtime = _resolve_js_runtime()
        if js_runtime:
            args["--js-runtime"] = js_runtime

    if not _has_option(args, "--cache-dir") and not _has_option(
        args, "--no-cache-dir"
    ):
        args["--cache-dir"] = os.path.join(app_data_dir, CACHE_DIR)

    if not _has_option(args, "--format", "-f"):
        args["--format"] = "mp4/best"

    temp_cookies = None
    if not _has_option(args, "--cookies", "--cookies-from-browser"):
        temp_cookies = _make_tempcookies()
        log.debug(f"create temp cookies {temp_cookies}")
        if temp_cookies:
            args["--cookies"] = temp_cookies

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

@dataclass
class RulesConfig:
    direct: list = field(default_factory=list)
    preflight: list = field(default_factory=list)
    override: dict = field(default_factory=dict)

@dataclass
class AppConfig:
    rules: RulesConfig = field(default_factory=RulesConfig)
    cookies_from_browser: str = ""

def load_app_config(path):
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(CONFIG_TEMPLATE)
        return AppConfig()
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    rules = data.get("rules") or {}
    return AppConfig(
        rules=RulesConfig(
            direct=list(rules.get("direct") or []),
            preflight=list(rules.get("preflight") or []),
            override=dict(rules.get("override") or {}),
        ),
        cookies_from_browser=str(data.get("cookies-from-browser") or "").strip(),
    )

def find_target_url(args):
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
        if parsed.scheme.lower() in URL_SCHEMES and parsed.hostname:
            return current, args[:i] + args[i + 1:]
    return None, args

def is_option(arg):
    return arg.startswith("-") and len(arg) > 1

def parse_arguments_map(args):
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

def effective_port(uri):
    try:
        port = uri.port
    except ValueError:
        port = None
    if port is not None:
        return port
    return DEFAULT_PORTS.get((uri.scheme or "").lower())

def split_host_port(raw):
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


def matches_hostname(uri, rule):
    trimmed = rule.strip()
    if not trimmed:
        return False
    rule_host, rule_port = split_host_port(trimmed)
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
    if rule_port is not None and effective_port(uri) != rule_port:
        return False
    return True


def find_hostname_override(overrides, uri):
    for rule, value in overrides.items():
        if matches_hostname(uri, rule):
            return value
    return None


def is_hostname_matches_any(uri, rules):
    if not rules:
        return False
    return any(matches_hostname(uri, rule) for rule in rules)


def can_connect(host, port, timeout=0.5):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def replace_host_port(uri, host, port):
    host_part = f"[{host}]" if ":" in host and not host.startswith("[") else host
    include_port = port is not None and port != DEFAULT_PORTS.get((uri.scheme or "").lower())
    netloc = f"{host_part}:{port}" if include_port else host_part
    if uri.username:
        userinfo = uri.username
        if uri.password:
            userinfo += ":" + uri.password
        netloc = f"{userinfo}@{netloc}"
    return uri._replace(netloc=netloc)


def strip_youtube_query(uri):
    if uri is None or not is_hostname_matches_any(uri, YT_HOSTS):
        return uri
    pairs = parse_qsl(uri.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if k not in YOUTUBE_URI_IGNORE_QUERIES]
    return uri._replace(query=urlencode(kept, doseq=True))


def read_proxy_env():
    def get(name):
        return (
            os.environ.get(name)
            or os.environ.get(name.lower())
            or os.environ.get(name.upper())
        )

    return {"https": get("HTTPS_PROXY"), "http": get("HTTP_PROXY")}


def init_proxy_env():
    sys_proxy = get_windows_sys_proxy()
    if sys_proxy.get("http") or sys_proxy.get("https"):
        return sys_proxy
    return read_proxy_env()


def select_proxy(uri):
    https = proxy_env.get("https")
    http = proxy_env.get("http")
    if uri is not None and (uri.scheme or "").lower() in ("https", "wss"):
        return https or http
    return http or https


def preflight_url(uri):
    chosen_proxy = select_proxy(uri)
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
    uri = urlsplit(url) if url is not None else None

    if uri is not None:
        assert config is not None
        override = find_hostname_override(config.rules.override, uri)
        if override is not None:
            new_host, new_port = split_host_port(override)
            if new_host:
                is_localhost = (
                    new_host.lower() == "localhost"
                    or new_host in ("127.0.0.1", "::1")
                )
                if is_localhost:
                    log.info(f"hostname override to localhost: {uri.hostname} -> {new_host}")
                can_override = (
                    can_connect(new_host, new_port if new_port is not None else 80)
                    if is_localhost
                    else True
                )
                if can_override:

                    before = f"{uri.hostname}:{effective_port(uri)}"
                    new_port_effective = new_port if new_port is not None else uri.port
                    uri = replace_host_port(uri, new_host, new_port_effective)
                    log.info(
                        f"hostname override {before} -> "
                        f"{uri.hostname}:{effective_port(uri)}"
                    )
                else:
                    log.info("hostname override skipped")

    is_get_url_mode = "--get-url" in arguments
    if uri is not None and is_get_url_mode:
        assert config is not None
        if is_hostname_matches_any(uri, config.rules.direct):
            log.info(f"direct match: {uri.geturl()}")
            return uri.geturl()

        if allow_preflight and is_hostname_matches_any(uri, config.rules.preflight):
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

    log.info(
        f"pass to yt-dlp: {uri.geturl() if uri is not None else '(no uri)'}"
    )
    if not is_get_url_mode:
        log.warning("yt-dlp function cannot run when no --get-url argument, it will be added automatically. this is not yt-dlp.exe for you to download videos :(")
        arguments.setdefault("--get-url","")
    return run_vrchat_geturl_dlp(arguments, uri)


def _app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

def main():
    global config, proxy_env, log,app_dir,app_data_dir,installer_tempdir

    # - lsdir
    app_dir = _app_dir()
    app_data_dir = os.path.join(app_dir,APP_DATA)
    os.makedirs(app_data_dir, exist_ok=True)
    installer_tempdir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    os.chdir(app_dir)
    exe = os.path.abspath(sys.executable) if sys.executable and getattr(sys, "frozen", False) and os.path.isfile(os.path.abspath(sys.executable)) else None
    # - 

    start = int(time.time() * 1000)
    log = logger.AppLog.create(os.path.join(app_data_dir, "logs"))

    log.info(f"app_dir={app_dir},app_data_dir={app_data_dir},installer_tempdir={installer_tempdir},exe={exe}")
    
    try:
        proxy_env = init_proxy_env()
        log.debug(f"proxy_env={proxy_env}")
        args = sys.argv[1:]
        config_path = os.path.join(app_data_dir, CONFIG_FILE)
        config = load_app_config(config_path)
        if len(args) <= 0:
            log.error(f"no arguments,exit")
            return 2
        url, rest = find_target_url(args)
        arguments_map = parse_arguments_map(rest)
        for d in RM_VRCHAT_YTDLP_ARGS:
            if arguments_map.get(d,None):
                del arguments_map[d]
        for k, v in EXTRA_YTDLP_ARGS.items():
            arguments_map[k] = v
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
