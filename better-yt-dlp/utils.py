from functools import lru_cache
from ipaddress import ip_address,ip_network
import re
import socket
from urllib.parse import SplitResult
from urlpattern import URLPattern

_PRIVATE_V4 = [
    ip_network("10.0.0.0/8"),
    ip_network("172.16.0.0/12"),
    ip_network("192.168.0.0/16"),
]
_PRIVATE_V6 = [ip_network("fc00::/7")]

@lru_cache(maxsize=None)
def _compile_pattern(rule:str)->URLPattern | None:
    rule = (rule or "").strip()
    if not rule:
        return None
    try:
        return URLPattern(rule)
    except (ValueError, TypeError):
        return None

def is_url_match_pattern(uri:SplitResult | str,pattern:str)->bool:
    url = uri.geturl() if isinstance(uri, SplitResult) else str(uri)
    cpattern = _compile_pattern(pattern)
    if cpattern is None:
        return False
    try:
        return cpattern.test(url)
    except (ValueError, TypeError):
        return False

def is_url_match_any_pattern(uri:SplitResult | str,patterns:list[str])->bool:
    for pattern in patterns:
        if is_url_match_pattern(uri,pattern):
            return True
    return False

_TEMPLATE_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

def expand_uri_template(uri:SplitResult,template:str)->str:
    try:
        port = str(uri.port) if uri.port is not None else ""
    except ValueError:
        port = ""
    values = {
        "path": uri.path or "",
        "netloc": uri.netloc or "",
        "host": uri.hostname or "",
        "query": f"?{uri.query}" if uri.query else "",
        "fragments": f"#{uri.fragment}" if uri.fragment else "",
        "scheme": uri.scheme or "",
        "port": port,
    }
    def replace(match:re.Match)->str:
        name = match.group(1)
        if name == "fragements":
            name = "fragments"
        if name not in values:
            raise ValueError(f"unknown override template variable: {name}")
        return values[name]
    return _TEMPLATE_PATTERN.sub(replace,template)

def can_tcp_connect(host, port, timeout=0.5):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

def is_localhost(uri:SplitResult)->bool:
    host = uri.hostname   
    if not host:
        return False
    host = host.rstrip(".") 
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False

def is_private_network(uri: SplitResult) -> bool:
    host = uri.hostname
    if not host:
        return False
    try:
        ip = ip_address(host)
    except ValueError:
        return False
    nets = _PRIVATE_V4 if ip.version == 4 else _PRIVATE_V6
    return any(ip in n for n in nets)

def build_args_map(args:list[str])->dict[str,str]:
    is_option = lambda arg:arg.startswith("-") and len(arg) > 1
    args_map = {}
    i = 0
    while i < len(args):
        arg = args[i]
        if not is_option(arg):
            i += 1
            continue
        if i + 1 < len(args) and not is_option(args[i + 1]):
            args_map[arg] = args[i + 1]
            i += 2
        else:
            args_map[arg] = ""
            i += 1
    return args_map
