from dataclasses import dataclass, field
import os
import yaml
from default import *

@dataclass
class _RulesConfig:
    direct: list = field(default_factory=list)
    preflight: list = field(default_factory=list)
    override: dict = field(default_factory=dict)
    strip_query:dict = field(default_factory=dict)

    @classmethod
    def load(cls,rules:dict | None):
        if rules is None:
            return _RulesConfig(
                direct=list(DEFAULT_DIRECT_PATTERNS),
                preflight=list(DEFAULT_PREFLIGHT_PATTERNS),
                override=dict(DEFAULT_OVERRIDE_PATTERNS),
                strip_query=dict(DEFAULT_STRIP_URL_QUERIES)
            )
        cfg = _RulesConfig(
            direct=list(rules.get("direct") or DEFAULT_DIRECT_PATTERNS),
            preflight=list(rules.get("preflight") or DEFAULT_PREFLIGHT_PATTERNS),
            override=dict(rules.get("override") or DEFAULT_OVERRIDE_PATTERNS),
            strip_query=dict(rules.get("strip_query") or DEFAULT_STRIP_URL_QUERIES)
        )
        return cfg

    def to_dict(self):
        return {
            "direct":list(self.direct),
            "preflight":list(self.preflight),
            "override":dict(self.override),
            "strip_query":dict(self.strip_query)
        }

@dataclass 
class _PluginsConfig:
    enable_bilibili_resolver:bool | None = field(default_factory=lambda: True)
    @classmethod
    def load(cls,plugins:dict | None):
        if plugins is None:
            return _PluginsConfig(
                enable_bilibili_resolver=True,
            )
        cfg = _PluginsConfig(
            enable_bilibili_resolver=plugins.get("enable_bilibili_resolver",True),
        )
        return cfg

    def to_dict(self):
        return {
            "enable_bilibili_resolver":bool(self.enable_bilibili_resolver)
        }

@dataclass
class AppConfig:
    rules: _RulesConfig = field(default_factory=_RulesConfig)
    plugins: _PluginsConfig = field(default_factory=_PluginsConfig)
    remove_arguments: list = field(default_factory=list)
    custom_arguments: list = field(default_factory=list)
    cookies:str = field(default_factory=str)
    max_parse_loop_depth:int = field(default_factory=int)

    def to_dict(self) -> dict:
        return {
        "rules": self.rules.to_dict(),
        "plugins": self.plugins.to_dict(),
        "custom_arguments": list(self.custom_arguments),
        "remove_arguments": list(self.remove_arguments),
        "cookies":str(self.cookies),
        "max_parse_loop_depth":int(self.max_parse_loop_depth)
    }

    @staticmethod
    def _v_default_bool(v,default:bool = False):
        if not v or v is None:
            return default
        return v
        
    @classmethod
    def load_app_config(cls,path):
        data:dict = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}

        cfg = AppConfig(
            rules=_RulesConfig.load(data.get("rules",None)),
            plugins=_PluginsConfig.load(data.get("plugins",None)),
            custom_arguments=list(data.get("custom_arguments") or DEFAULT_CUSTOM_YTDLP_ARGS),
            remove_arguments=list(data.get("remove_arguments") or DEFAULT_REMOVE_YTDLP_ARGS),
            cookies=str(data.get("cookies") or DEFAULT_COOKIES_FILE_NAME),
            max_parse_loop_depth=int(data.get("max_parse_loop_depth") or DEFAULT_PARSE_LOOP_DEPTH)
        )
        try:
            ct = yaml.safe_dump(cfg.to_dict(), allow_unicode=True, sort_keys=False,     default_flow_style=False)
            tmp = f"{path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(ct)
            os.replace(tmp, path)
        except:
            pass
        return cfg
