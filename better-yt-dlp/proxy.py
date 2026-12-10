import winreg

_INTERNET_SETTINGS = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"


def _url(host_port):
    host_port = host_port.strip()
    return host_port if "://" in host_port else f"http://{host_port}"


def _parse(raw):
    raw = (raw or "").strip()
    if not raw:
        return {}
    if "=" not in raw:
        return {"all": _url(raw)}
    mapping = {}
    for part in raw.split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            if key.strip() and value.strip():
                mapping[key.strip().lower()] = _url(value)
    return mapping


def get_windows_sys_proxy():
    result = {"https": None, "http": None}
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _INTERNET_SETTINGS, 0, winreg.KEY_READ
        ) as key:
            try:
                if winreg.QueryValueEx(key, "ProxyEnable")[0] != 1:
                    return result
            except FileNotFoundError:
                return result
            try:
                raw = winreg.QueryValueEx(key, "ProxyServer")[0]
            except FileNotFoundError:
                return result
    except OSError:
        return result

    mapping = _parse(raw)
    single = mapping.get("all")
    socks = mapping.get("socks")
    http = mapping.get("http") or single or socks
    https = mapping.get("https") or single or socks or http
    if socks and not single and not mapping.get("http") and not mapping.get("https"):
        http = socks.replace("http://", "socks5://")
        https = http
    result["http"] = str(http) # type: ignore
    result["https"] = str(https) # type: ignore
    return result
