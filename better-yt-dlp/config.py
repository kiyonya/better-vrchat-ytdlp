from dataclasses import dataclass, field

import yaml
from default import *
import os

@dataclass
class _RulesConfig:
    direct: list = field(default_factory=list)
    preflight: list = field(default_factory=list)
    override: dict = field(default_factory=dict)

@dataclass
class _AppConfig:
    rules: _RulesConfig = field(default_factory=_RulesConfig)
    remove_arguments: list = field(default_factory=list)
    enable_biliplugin:bool = field(default_factory=bool)
    custom_arguments: list = field(default_factory=list)
    strip_url_queries: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
        "rules": {
            "direct": list(self.rules.direct),
            "preflight": list(self.rules.preflight),
            "override": dict(self.rules.override),
        },
        "custom_arguments": list(self.custom_arguments),
        "remove_arguments": list(self.remove_arguments),
        "enable_biliplugin":bool(self.enable_biliplugin),
        "strip_url_queries":dict(self.strip_url_queries)
    }

def load_app_config(path):
    rules:dict = {}
    data:dict = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
            rules = data.get("rules") or {}

    cfg =_AppConfig(
        rules=_RulesConfig(
            direct=list(rules.get("direct") or DEFAULT_DIRECT_HOSTNAMES),
            preflight=list(rules.get("preflight") or DEFAULT_PREFLIGHT_HOSTNAMES),
            override=dict(rules.get("override") or DEFAULT_OVERRIDE_HOSTNAMES),
        ),
        custom_arguments=list(data.get("custom_arguments") or DEFAULT_CUSTOM_YTDLP_ARGS_MAP),
        remove_arguments=list(data.get("remove_arguments") or DEFAULT_REMOVE_YTDLP_ARGS),
        enable_biliplugin=bool(data.get("enable_biliplugin") or True),
        strip_url_queries=dict(data.get("strip_url_queries") or DEFAULT_STRIP_URL_QUERIES)
    )
    try:
        ct = yaml.safe_dump(cfg.to_dict(), allow_unicode=True, sort_keys=False, default_flow_style=False)
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(ct)
        os.replace(tmp, path)
    except:
        pass
    return cfg