## Better-VRCHAT-Ytdlp
<img src="./icon/icon.png" width="128" height="128">

## 这是什么
Better-VRChat-Ytdlp并不是重写的yt-dlp，他是一个包装器，接受VRCHAT的参数，像自带的yt-dlp一样返回结果，但是解析的全过程可控可修改。设计目的是允许你控制视频应该如何解析，避免不必要的解析来提高解析的速度和成功率。

VRChat自带的yt-dlp可以胜任绝大多数情况，但是由于VRChat默认将所有视频的链接都交由yt-dlp处理，很多情况下这个处理是没有必要且不可控的。

Better-VRChat-Ytdlp允许你配置哪些视频应当交由yt-dlp处理，如何处理，以及哪些视频不需要处理，允许你对视频链接进行修改，覆写，换源等操作从入口处控制视频解析的流程，同时支持对yt-dlp的解析参数进行个性化的配置，例如提取器参数或者cookies，这些是VRChat自带的yt-dlp无法做到的事情。

> [!IMPORTANT]
> 这份程序是我为我自己的设备编写，所有测试也仅在我的设备上进行，不代表它能在你的设备上运行良好，如果你并不是很需要这些功能，你应该选择vrchat官方的或者[VRCVideoCacher](https://github.com/EllyVR/VRCVideoCacher)

## 这个程序如何工作
这个程序会把自己变成yt-dlp.exe（偷梁换柱），接受VRChat传入的参数，返回解析后的结果。解析的过程是递归，在每一轮中决定是否需要修改url，是否需要交由yt-dlp处理，是否需要直接返回url，或者直接返回错误。你可以配置一次进行的最大递归深度。

1. 自定义规则，提供`direct`,`preflight`,`override`,`strip_query`四种规则配置。
  - `direct`允许你指定哪些链接不需要进行解析，直接返回，例如一些可以直接播放的视频地址(cdn.pypy.dance,cdn.discordapp.com等)
  - `preflight`可以使用一个轻量的HEAD请求，判断当前地址是否满足直接播放的条件或者重定向，preflight的结果交由下一轮处理
  - `override`允许你指定哪些链接需要被覆写为其他链接，这通常对替换视频源很有用，例如 (`'*://api.pypy.dance/*': http://localhost:40960${path}${query}`)
  - `strip_query`允许你指定哪些链接需要去掉query参数，例如你可以去掉youtube地址的list参数来避免yt-dlp解析整个播放列表，去掉x.com的a参数避免不必要的追踪

2. 插件，内置了bilibili的解析插件（实际上是一个mini版的解析站），yt-dlp本身可以解析b站视频，但是b站视频具有防盗链，yt-dlp的解析结果大多都会因为没有携带Referer头而无法播放，Better-VRChat-Ytdlp内置的bilibili插件可以在不使用yt-dlp的情况下解析出无需Referer头也可以播放的链接，并且支持你在VRChat的播放器中直接播放。**你可以直接在播放器地址中输入b站的视频地址，例如https://www.bilibili.com/video/BV19i421f7AE，之后程序会返回直接播放的地址(https://upos-sz-mirrorcos.bilivideo.com/upgcxcode/...)，你的播放器可以自行播放，当然只有你的播放器和其他也使用这个程序的玩家的播放器可以播放这个视频**

3. 自定义参数，允许你为yt-dlp指定自定义参数，或者提取器参数，format参数等，这些参数会覆盖掉VRChat的默认参数
4. 自定义cookies，允许你为yt-dlp指定cookies文件，减少被youtube当成机器人的概率，同时支持更高清的视频分辨率
5. 自定义移除参数，VRChat有一些参数可能会导致yt-dlp解析失败，例如`--wild-allow`，Better-VRChat-Ytdlp允许你移除这些参数
6. 自动代理适应，如果你的系统开启了代理，Better-VRChat-Ytdlp会自动将系统代理传递给yt-dlp，避免yt-dlp无法访问网络的问题，对于TUN模式的代理无需额外配置。
7. 自带quickjs运行时，即使你的设备没有安装 node或者deno等js运行时，也能够帮你完成youtube的js挑战。它也会自动识别你的电脑是否有安装node或者deno，切换他们为首选运行时。

## 配置与使用
程序会在首次运行时在程序当前目录创建 `ytdlp-appdata` 文件夹 和配置文件 `ytdlp-appdata/ytdlp-config.yaml`，其中已经写入默认配置，通常你无需修改。
```yaml
rules:
  direct:
  - '*://cdn.pypy.dance/*'
  - '*://806bb815.cdn.pypy.dance/*'
  - '*://703d8929.cdn.pypy.dance/*'
  - '*://dance.judy.moe/*'
  - '*://judy.b-cdn.net/*'
  - '*://*bilivideo.com/*'
  - '*://bili.nekocha.moe/*'
  - '*://oss.nekocha.moe/shared/*.mp4'
  - '*://*googlevideo.com/*'
  - '*://api.udon.dance/*'
  - '*://play.udon.dance/*'
  - '*://api.kipfel.vrchat.org.cn/*'
  - '*://movie.vketcdn.com/*'
  - '*://oss.wangqaq.com/storage-file/f59c28ba-a653-48db-a7ed-5f89b395399b'
  - '*://127.0.0.1:*/*'
  - '*://localhost:*/*'
  preflight:
  - '*://api.pypy.dance/video*'
  override: {}
  strip_query:
    '*://*youtube.com/*':
    - list
    - index
    - t
    - start_radio
    '*://*youtu.be/*':
    - list
    - index
    - t
    - start_radio
    '*://*yt.be/*':
    - list
    - index
    - t
    - start_radio
    '*://*youtubekids.com/*':
    - list
    - index
    - t
    - start_radio
    '*://*x.com/*':
    - s
    - a
plugins:
  enable_bilibili_resolver: true
custom_arguments:
- --extractor-args
- youtube:player_js_variant=tv;youtube:player_client=tv
- --no-playlist
- --socket-timeout
- '4'
remove_arguments:
- --exp-allow
- --wild-allow
- --rm-cache-dir
- --no-cache-dir
cookies: cookies.txt
max_parse_loop_depth: 10
```
**所有的对于url的规则使用URLPattern规范**
配置项简述：
- `rules.direct`：匹配到的链接直接返回，不再解析。
- `rules.preflight`：匹配到的链接先发送 HEAD 请求，根据结果决定直接返回还是继续解析重定向地址。
- `rules.override`：将匹配到的链接替换为指定地址，支持 `${path}`、`${query}`、`${fragments}`、`${host}`、`${port}`、`${scheme}` 等变量。**注意：当override的目标为私有地址或者本地地址时会先尝试建立TCP连接，能够连接的才会进行替换**
- `rules.strip_query`：按域名规则移除链接中的指定 query 参数。
- `plugins.enable_bilibili_resolver`：启用内置 bilibili 解析，直接返回可播放地址。
- `custom_arguments`：追加或覆盖传给 yt-dlp 的参数，例如 `--extractor-args`、`--no-playlist`。
- `remove_arguments`：移除 VRChat 传入的指定 yt-dlp 参数。
- `cookies`：cookies 文件名，相对于 `ytdlp-appdata` 目录，文件不存在则不使用。
- `max_parse_loop_depth`：规则递归解析的最大轮数，防止无限重定向。

## LICENSE
该仓库基于 **MIT License** 开源

## Credits
- [QuickJS Javascript Engine](https://github.com/bellard/quickjs) MIT License
Copyright (c) 2017-2021 Fabrice Bellard
Copyright (c) 2017-2021 Charlie Gordon

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) Unlicense

- [python-urlpattern](https://github.com/bangseongbeom/python-urlpattern) MIT License
Copyright (c) 2024 방성범 (Bang Seongbeom)

- [requests](https://github.com/psf/requests) Apache-2.0 License