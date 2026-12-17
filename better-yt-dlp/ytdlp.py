
import contextlib
import io
import logging
import os
import shutil
from yt_dlp import YoutubeDL, parse_options
from init import ParserContext
from logging import Logger

def _single_line(message: str) -> str:
    return " ".join(part.strip() for part in str(message).splitlines() if part.strip())

class LoggerAdapter:
    def __init__(
        self,
        ydl: YoutubeDL | None = None,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self.ydl = ydl
        self.logger = logger or logging.getLogger("yt_dlp")
        self.stdout_buffer = io.StringIO()
        self.stderr_buffer = io.StringIO()

    def debug(self, message: str) -> None:
        text = _single_line(message)
        if message.startswith("[debug] "):
            self.logger.debug(f"[ytdlp] {text}")
        else:
            self.logger.info(f"[ytdlp] {text}")
    def info(self, message: str) -> None:
        self.logger.info(f"[ytdlp] {_single_line(message)}")

    def warning(
        self,
        message: str,
        *,
        once: bool = False,
        only_once: bool = False,
    ) -> None:
        self.logger.warning(f"[ytdlp] {_single_line(message)}")

    def error(self, message: str) -> None:
        self.logger.error(f"[ytdlp] {_single_line(message)}")

    def stdout(self, message: str) -> None:
        self.stdout_buffer.write(message)
        if not message.endswith("\n"):
            self.stdout_buffer.write("\n")
        self.logger.info(f"[ytdlp:stdout] {_single_line(message)}")

    def stderr(self, message: str) -> None:
        self.stderr_buffer.write(message)
        if not message.endswith("\n"):
            self.stderr_buffer.write("\n")
        self.logger.error(f"[ytdlp:stderr] {_single_line(message)}")

    def get_stdout(self) -> str:
        return self.stdout_buffer.getvalue()

    def get_stderr(self) -> str:
        return self.stderr_buffer.getvalue()

def _flatten_arguments(arguments:dict[str,str]):
    process_args = []
    for key, value in arguments.items():
        if key:
            process_args.append(key)
        if value:
            process_args.append(str(value))
    return process_args

def _resolve_js_runtime(ctx:ParserContext):
    if shutil.which("node"):
        return "node"
    if shutil.which("deno"):
        return "deno"
    if ctx.internel_qjs_file is not None and os.path.exists(ctx.internel_qjs_file):
        return f"quickjs:{os.path.abspath(ctx.internel_qjs_file)}"
    return None

def _create_temp_cookies(ctx:ParserContext):
    if ctx.cookies_file is None:
        return None
    if not os.path.exists(ctx.config_file):
        return None
    path = os.path.join(ctx.installer_tempdir, f"cookies-{os.getpid()}.txt")
    try:
        shutil.copyfile(ctx.cookies_file, path)
    except OSError:
        return None
    return path

def ytdlp(ctx:ParserContext) -> str:
    url = ctx.uri.geturl()
    ctx.log.debug(f"[ytdlp] start url={url}")
    args = dict(ctx.args_map or {})
    args.setdefault("--get-url","")

    if "--proxy" not in args and "-p" not in args:
        ytdlp_proxy = ctx.proxy
        if ytdlp_proxy:
            args["--proxy"] = ytdlp_proxy

    temp_cookies = None
    if "--cookies-from-browser" not in args and "--cookies" not in args and "--no-cookies" not in args:
        temp_cookies = _create_temp_cookies(ctx)
        if temp_cookies:
            ctx.log.debug(f"[ytdlp] temp cookies created path={temp_cookies}")
            args["--cookies"] = temp_cookies
        else:
            ctx.log.debug("[ytdlp] temp cookies not used reason=not available")
    else:
        ctx.log.debug("[ytdlp] temp cookies skipped reason=user cookies option specified")

    if "--format" not in args and "-f" not in args:
        args["--format"] = "mp4/best"

    if "--cache-dir" not in args and "--no-cache-dir" not in args:
        args["--cache-dir"] = ctx.app_cache_dir

    if "--js-runtime" not in args:
        js_runtime = _resolve_js_runtime(ctx)
        if js_runtime:
            args["--js-runtime"] = js_runtime

    process_args = _flatten_arguments(args)
    process_args.append(url)
    ctx.log.info(f"[ytdlp] run arguments={process_args}")

    out = io.StringIO()
    err = io.StringIO()
    info = None
    before_cwd = os.getcwd()
    try:
        try:
            os.chdir(ctx.installer_tempdir)
            ctx.log.debug(f"[ytdlp] cwd changed path={ctx.installer_tempdir}")
        except OSError as e:
            ctx.log.warning(f"[ytdlp] cwd change failed path={ctx.installer_tempdir} error={e}")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                parsed = parse_options(process_args)
            except SystemExit:
                error = err.getvalue().strip() or "invalid yt-dlp arguments"
                ctx.log.error(f"[ytdlp] invalid arguments error={_single_line(error)}")
                raise RuntimeError(error)
            parsed.ydl_opts["quiet"] = True
            adapter = LoggerAdapter(logger=ctx.log)
            parsed.ydl_opts["logger"] = adapter # type: ignore
            ctx.log.debug(f"[ytdlp] extract start url={url}")
            with YoutubeDL(parsed.ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
    finally:
        try:
            os.chdir(before_cwd)
            ctx.log.debug(f"[ytdlp] cwd restored path={before_cwd}")
        except OSError as e:
            ctx.log.warning(f"[ytdlp] cwd restore failed path={before_cwd} error={e}")
        if temp_cookies and os.path.exists(temp_cookies):
            try:
                os.remove(temp_cookies)
                ctx.log.debug(f"[ytdlp] temp cookies removed path={temp_cookies}")
            except OSError as e:
                ctx.log.warning(f"[ytdlp] temp cookies remove failed path={temp_cookies} error={e}")

    error_message = err.getvalue().strip()
    ctx.log.debug(f"[ytdlp] extract finished url={url} has_info={bool(info)} error={_single_line(error_message)!r}")
    if not info:
        raise RuntimeError(error_message or "yt-dlp returned no info")
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise RuntimeError(error_message or "empty playlist")
        ctx.log.debug(f"[ytdlp] playlist entries={len(entries)}, using first entry")
        info = entries[0]

    result = info.get("url")
    if not result:
        requested = info.get("requested_formats") or []
        if requested:
            result = requested[0].get("url") # type: ignore
    if not result:
        raise RuntimeError(error_message or "no url in info")
    return result