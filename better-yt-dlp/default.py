DEFAULT_CUSTOM_YTDLP_ARGS:list[str] = [
    "--extractor-args",
    "youtube:player_js_variant=tv",
    "--no-playlist",
    "--socket-timeout",
    "4"
]
DEFAULT_REMOVE_YTDLP_ARGS:list = ["--exp-allow","--wild-allow","--rm-cache-dir","--no-cache-dir"]
DEFAULT_DIRECT_PATTERNS = [
    #pypydance cdn
    "*://cdn.pypy.dance/*",
    "*://806bb815.cdn.pypy.dance/*",
    "*://703d8929.cdn.pypy.dance/*",
    "*://dance.judy.moe/*",
    "*://judy.b-cdn.net/*",
    #bilibili
    "*://*bilivideo.com/*",
    #nekocha
    "*://bili.nekocha.moe/*",
    "*://oss.nekocha.moe/shared/*.mp4",
    #youtube
    "*://*googlevideo.com/*",
    #wannadance
    "*://api.udon.dance/*",
    "*://play.udon.dance/*",
    #vrchat
    "*://api.kipfel.vrchat.org.cn/*",
    "*://movie.vketcdn.com/*",
    #银河台球厅
    "*://oss.wangqaq.com/storage-file/f59c28ba-a653-48db-a7ed-5f89b395399b",
    #localhost
    "*://127.0.0.1:*/*",
    "*://localhost:*/*"
]
DEFAULT_PREFLIGHT_PATTERNS = [
    "*://api.pypy.dance/video*"
]
DEFAULT_OVERRIDE_PATTERNS:dict = {}
DEFAULT_STRIP_URL_QUERIES = {
    "*://*youtube.com/*":["list", "index", "t", "start_radio"],
    "*://*youtu.be/*":["list", "index", "t", "start_radio"],
    "*://*yt.be/*":["list", "index", "t", "start_radio"],
    "*://*youtubekids.com/*":["list", "index", "t", "start_radio"],
    "*://*x.com/*":["s", "a"]
}
DEFAULT_COOKIES_FILE_NAME = "cookies.txt"
DEFAULT_URL_SCHEMAS = {"http", "https", "ws", "wss", "ftp"}
DEFAULT_PORTS = {"http": 80, "https": 443, "ftp": 21, "ws": 80, "wss": 443}
DEFAULT_PARSE_LOOP_DEPTH = 10
