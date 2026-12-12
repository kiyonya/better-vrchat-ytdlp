
DEFAULT_URL_SCHEMAS = {"http", "https", "ws", "wss", "ftp"}
DEFAULT_PORTS = {"http": 80, "https": 443, "ftp": 21, "ws": 80, "wss": 443}
DEFAULT_CUSTOM_YTDLP_ARGS_MAP:dict = {
    "--extractor-args": "youtube:player_js_variant=tv",
    "--flat-playlist": "",
    "--socket-timeout": "4"
}
DEFAULT_REMOVE_YTDLP_ARGS:list = ["--exp-allow","--wild-allow","--rm-cache-dir","--no-cache-dir"]
DEFAULT_DIRECT_HOSTNAMES = [
    "cdn.pypy.dance",
    "806bb815.cdn.pypy.dance",
    "dance.judy.moe",
    "judy.b-cdn.net",
    "*cdn.pypy.dance",
    "*bilivideo.com",
    "bili.nekocha.top",
    "bili.nekocha.moe",
    "*googlevideo.com",
    "api.udon.dance",
    "play.udon.dance",
    "api.kipfel.vrchat.org.cn",
    "127.0.0.1",
    "localhost"
]
DEFAULT_PREFLIGHT_HOSTNAMES = [
    "api.pypy.dance"
]
DEFAULT_OVERRIDE_HOSTNAMES:dict = {}
DEFAULT_STRIP_URL_QUERIES = {
    "*youtube.com":["list", "index", "t", "start_radio"],
    "*youtu.be":["list", "index", "t", "start_radio"],
    "*yt.be":["list", "index", "t", "start_radio"],
    "*youtubekids.com":["list", "index", "t", "start_radio"],
    "*x.com":["s", "a"]
}