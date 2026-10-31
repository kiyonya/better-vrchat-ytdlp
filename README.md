# Better VRChat yt-dlp

一个面向 VRChat 的 `yt-dlp` 包装器。 
**老实等视频加载，很枯燥吧**

VRChat 自带的 yt-dlp 不会主动使用系统代理，解析视频时也相对较慢 （真的很慢而且开代理时反而会更慢）。本项目在不修改 VRChat 的前提下，作为 `yt-dlp.exe` 的替代入口。

- 自动检测并使用系统代理。
- 启用缓存目录，减少重复解析耗时。
- 使用 QuickJS JavaScript Runtime。
- 支持 Cookies、追加参数、删除参数、URL 直通和运行日志。
- 原样转发 yt-dlp。

## 如何使用

`C:\Users\<用户名>\AppData\LocalLow\VRChat\VRChat\Tools` 下存放VRChat自带的yt-dlp.exe</br>
使用本项目的yt-dlp.exe覆盖掉自带的,并将yt-dlp文件夹拷贝到这个目录即可。

安装完成后推荐执行一次`yt-dlp.exe`，此时程序会将自身设置为只读，防止VRChat覆盖。

如果你想恢复VRChat自带的yt-dlp.exe,删掉yt-dlp.exe即可,VRChat会在启动游戏，切换世界或者播放视频时自动将默认的下载回来。

就像这样，很简单吧:
![就像这样](imgs/image.png)

## 配置
在首次执行yt-dlp.exe（手动执行或者被VRChat调用时）会在当前目录下的 yt-dlp 文件夹创建 `ytdlp.config.json` 配置文件 (使用任意文本编辑器打开编辑)

**如果你并不想研究如何配置推荐你使用默认的配置**

**如果你经常去跳舞房间或者使用解析站看视频的，推荐这个配置**
```json
{
  "directs": ["*://cdn.pypy.dance/*","*://*.cdn.pypy.dance/*","*://play.udon.dance","*://global-cdn.dudufit.dance/videos/*","*://*bilivideo.com/*","*://api.kipfel.vrchat.org.cn/v3/vrc-danmaku/*","*://bili.nekocha.top/*","*://*googlevideo.com/*"],
  "ytdlpExecutable": null,
  "ytdlpPluginsDir": null,
  "enableYtdlpCache": true,
  "ytdlpCacheDir": null,
  "ytdlpCwd": null,
  "proxy": "system",
  "enableLog": true,
  "logDir": null,
  "cookiesFile": null,
  "jsRuntimeType": null,
  "jsRuntimePath": null,
  "customArguments": [],
  "deleteArguments": []
}
```

### 配置项

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `directs` | string[] | `[]` | URLPattern 匹配规则。匹配的 URL 直接输出，不传给 yt-dlp |
| `ytdlpExecutable` | string \| null | `null` | 自定义原生 yt-dlp 路径。默认为 `<app>/yt-dlp/bin/yt-dlp.exe` |
| `ytdlpPluginsDir` | string \| null | `null` | 预留字段，当前版本会解析但不会传给 yt-dlp |
| `enableYtdlpCache` | bool | `true` | 是否启用缓存目录 |
| `ytdlpCacheDir` | string \| null | `null` | 缓存目录。默认为 `<app>/yt-dlp/cache` |
| `ytdlpCwd` | string \| null | `null` | yt-dlp 工作目录，同时用于子进程的 `TEMP` 和 `TMP`。默认为程序所在目录 |
| `proxy` | string \| null | `"system"` | 代理设置。`"system"` 表示自动检测系统代理，也可填写 `http://127.0.0.1:7890` |
| `enableLog` | bool | `true` | 是否写入运行日志 |
| `logDir` | string \| null | `null` | 日志目录。默认为 `<app>/yt-dlp/logs` |
| `cookiesFile` | string \| null | `null` | Cookies 文件。默认为 `<app>/yt-dlp/cookies.txt`，仅在文件存在时使用 |
| `jsRuntimeType` | string \| null | `null` | JavaScript Runtime 类型，例如 `quickjs`、`deno` |
| `jsRuntimePath` | string \| null | `null` | JavaScript Runtime 可执行文件路径，文件存在时会组合为 `<type>:<path>` |
| `customArguments` | string[] | `[]` | 追加到最终 yt-dlp 参数中 |
| `deleteArguments` | string[] | `[]` | 从最终参数中删除指定选项，例如 `["--proxy", "--no-cache-dir"]` |


## LICENSE

本项目使用了以下代码
- [QuickJS Javascript Engine](https://github.com/bellard/quickjs) MIT
Copyright (c) 2017-2021 Fabrice Bellard
Copyright (c) 2017-2021 Charlie Gordon

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) Unlicense