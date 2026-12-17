import dis
import inspect
import sys

import PyInstaller.__main__

# 3.10
def _patch_dis_unpack_opargs():
    func = getattr(dis, "_unpack_opargs", None)
    if func is None:
        return
    try:
        if len(inspect.signature(func).parameters) != 1:
            return
    except (TypeError, ValueError):
        return

    def _unpack_opargs(code):
        extended_arg = 0
        for i in range(0, len(code), 2):
            op = code[i]
            if op >= dis.HAVE_ARGUMENT:
                arg = code[i + 1] | extended_arg
                extended_arg = (arg << 8) if op == dis.EXTENDED_ARG else 0
            else:
                arg = None
                extended_arg = 0
            yield (i, op, arg)

    dis._unpack_opargs = _unpack_opargs


if sys.version_info[:2] == (3, 10):
    _patch_dis_unpack_opargs()

PyInstaller.__main__.run([
    "better-yt-dlp/main.py",
    "--onefile", "--noconfirm", "--clean",
    "--name", "yt-dlp",
    "--collect-submodules", "yt_dlp",
    "--collect-data", "yt_dlp",
    "--collect-binaries", "yt_dlp",
    "--collect-submodules", "yt_dlp_ejs",
    "--collect-data", "yt_dlp_ejs",
    "--collect-submodules", "urlpattern",
    "--collect-data", "urlpattern",
    "--hidden-import", "socks",
    "--hidden-import", "urllib3.contrib.socks",
    "--add-data", "better-yt-dlp/bin/qjs.exe;bin",
    "--add-data", "better-yt-dlp/bin/libwinpthread-1.dll;bin",
    "-i", "./icon/icon.ico",
    "--runtime-tmpdir",
    r"%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Tools",
])