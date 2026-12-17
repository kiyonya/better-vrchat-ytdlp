from datetime import datetime
import os
import re
import sys
from urllib.parse import SplitResult, urlsplit
from proxy import get_windows_sys_proxy
import logging
from utils import is_url_match_pattern,build_args_map
from config import AppConfig,DEFAULT_CUSTOM_YTDLP_ARGS,DEFAULT_REMOVE_YTDLP_ARGS,DEFAULT_URL_SCHEMAS


class ParserContext:
    log:logging.Logger
    config:AppConfig
    config_file:str
    app_dir:str
    app_data_dir:str
    app_cache_dir:str
    app_bin_dir:str
    app_log_dir:str
    internel_qjs_file:str | None
    cookies_file:str | None
    installer_tempdir:str
    proxies:dict[str,str] | None
    uri:SplitResult
    args_map:dict[str,str] = {}

    _INTERNAL_BINARY_DIR = "bin"
    _INTERNAL_QUICKJS_RUNTIME_FILE = "qjs.exe"
    _APP_DATA_DIR = "ytdlp-appdata"
    _APP_CACHE_DIR = "cache"
    _APP_LOG_DIR = "logs"
    _CONFIG_FILE = "ytdlp-config.yaml"

    @property
    def cluri(self)->SplitResult:
        return urlsplit(self.uri.geturl())

    @property
    def url(self)->str:
        return self.uri.geturl()

    @property
    def proxy(self) -> str | None:
        if not self.proxies:
            return None
        https = self.proxies.get("https")
        http = self.proxies.get("http")
        if self.uri is not None and (self.uri.scheme or "").lower() in ("https", "wss"):
            return https or http
        return http or https or None

    @property
    def is_geturl_mode(self):
        return "--get-url" in self.args_map

    @property
    def is_direct(self) -> tuple[bool,str|None]:
        if not len(self.config.rules.direct):
            return (False,None)
        for rule in self.config.rules.direct:
            if is_url_match_pattern(self.uri,rule):
                return (True,rule)
        return (False,None)

    @property
    def is_preflight(self) -> tuple[bool,str|None]:
        if not len(self.config.rules.preflight):
            return (False,None)
        for rule in self.config.rules.preflight:
            if is_url_match_pattern(self.uri,rule):
                return (True,rule)
        return (False,None)

    @property
    def is_override(self) -> tuple[bool,str|None,str | None]:
        if not len(self.config.rules.override.keys()):
            return (False,None,None)
        for rule,netloc in self.config.rules.override.items():
            if is_url_match_pattern(self.uri,rule):
                return (True,rule,netloc)
        return (False,None,None)
    

    def __init__(self,args:list[str]) -> None:
        # resolve path
        self.app_dir = self._get_app_dir()
        os.chdir(self.app_dir)
        self.app_data_dir = os.path.join(self.app_dir,self._APP_DATA_DIR)
        
        self.installer_tempdir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        self.app_bin_dir = os.path.join(self.installer_tempdir,self._INTERNAL_BINARY_DIR)
        self.app_cache_dir = os.path.join(self.app_data_dir,self._APP_CACHE_DIR)
        self.app_log_dir = os.path.join(self.app_data_dir,self._APP_LOG_DIR)

        os.makedirs(self.app_cache_dir, exist_ok=True)
        os.makedirs(self.app_data_dir, exist_ok=True)
        os.makedirs(self.app_log_dir, exist_ok=True)

        # make logger
        try:
            logger = self._mk_logger()
            self.log = logger
        except:
            self.log = logging.Logger("empty")

        self.log.debug(f"[init] arguments={args}")
        self.log.debug(f"[init] paths app_dir={self.app_dir}, app_data_dir={self.app_data_dir}, cwd={os.getcwd()}")
        
        # resolve config
        self.config_file = os.path.join(self.app_data_dir, self._CONFIG_FILE)
        self.config = AppConfig.load_app_config(self.config_file)

        # resolve file
        cookies_file = os.path.join(self.app_data_dir,self.config.cookies)
        self.cookies_file = cookies_file if os.path.exists(cookies_file) else None
    
        internel_qjs = os.path.join(self.app_bin_dir,self._INTERNAL_QUICKJS_RUNTIME_FILE)
        self.internel_qjs_file = internel_qjs if os.path.exists(internel_qjs) else None

        # uri
        if not len(args):
            self.log.error("input arguments is empty, exit!")
            raise ValueError("input arguments is empty, exit!")
        uri,rest = self._split_input_args(args)
        if not uri:
            raise ValueError("cannot find url or url is error pattern")
        self.uri = uri
        self.log.debug(f"[init] url={self.uri.geturl()}")

        # args
        self.args_map = build_args_map(rest) or {}
        config_custom_arguments_map = build_args_map(self.config.custom_arguments)
        rm_args = {*DEFAULT_REMOVE_YTDLP_ARGS,*self.config.remove_arguments}
        custom_args = {**config_custom_arguments_map}
        rm_args -= custom_args.keys()
        # 兼容UnityPlayer 不支持m3u8和hls protocol会被指定 需要继承到-f或者--format
        format_keys = ("-f", "--format")
        protocol_filter_pattern = r"\[protocol[^\]]*\]"
        inherited_protocol_filters:list[str] = []
        for fk in format_keys:
            for pf in re.findall(protocol_filter_pattern, str(self.args_map.get(fk) or "")):
                if pf not in inherited_protocol_filters:
                    inherited_protocol_filters.append(pf)
        for k,v in custom_args.items():
            if k in format_keys and isinstance(v, str) and not re.search(protocol_filter_pattern, v):
                v = v + "".join(inherited_protocol_filters)
            self.args_map[k] = v
        for r in rm_args:
            self.args_map.pop(r,None)
        self.args_map.setdefault("--get-url","")
        self.log.debug(f"[init] args_map={self.args_map}")

        # resolve proxy
        self.proxies = self._get_proxy()
        self.log.debug(f"[init] proxies={self.proxies}, selected_proxy{self.proxy}")

    def _split_input_args(self,args:list[str]):
        for i, current in enumerate(args):
            last = args[i - 1] if i >= 1 else None
            if last in ("--proxy", "-p", "--proxy="):
                continue
            if current.startswith("--proxy="):
                continue
            try:
                parsed = urlsplit(current)
                parsed.port
                if parsed.scheme.lower() in DEFAULT_URL_SCHEMAS and parsed.hostname and parsed.netloc:
                    return parsed, args[:i] + args[i + 1:]
            except ValueError:
                continue
        return None, args

    def _get_proxy(self):
        winproxy = get_windows_sys_proxy()
        win_http_proxy:str | None = winproxy.get("http",None)
        win_https_proxy:str | None = winproxy.get("https",win_http_proxy)
        if win_http_proxy and win_https_proxy:
            return {"http":win_http_proxy,"https":win_https_proxy}
        env_http_proxy:str | None = os.environ.get("HTTP_PROXY")
        env_https_proxy:str | None = os.environ.get("HTTPS_PROXY",env_http_proxy)
        if env_http_proxy and env_https_proxy:
            return {"http":env_http_proxy,"https":env_https_proxy}
        return None

    def _get_app_dir(self):
        if getattr(sys, "frozen", False):
            return os.path.dirname(os.path.abspath(sys.executable))
        return os.path.dirname(os.path.abspath(__file__))

    def _mk_logger(self):
        base = datetime.now().strftime("%Y.%m.%d-%H.%M.%S")
        path = os.path.join(self.app_log_dir, base + ".log")
        index = 1
        while os.path.exists(path):
            path = os.path.join(self.app_log_dir, f"{base}-{index}.log")
            index += 1

        fhandler = logging.FileHandler(path)
        fmt = logging.Formatter("%(asctime)s %(levelname)s  - %(message)s")
        fhandler.formatter = fmt

        logger = logging.getLogger()
        logger.handlers.clear()
        logger.setLevel(logging.DEBUG)
        logger.addHandler(fhandler)

        return logger

    def split_host_port(self,raw:str):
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

    def change_current_uri(self,uri:SplitResult):
        self.uri = uri

    def change_current_uri_netloc(self,netloc:str):
        self.uri = self.uri._replace(netloc=netloc)
