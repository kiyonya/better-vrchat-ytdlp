// ignore_for_file: non_constant_identifier_names

import 'dart:io';

import 'package:yaml/yaml.dart';

const String defaultConfigYaml = r'''
rules:
  direct:
    - "*://cdn.pypy.dance/*"
    - "*://806bb815.cdn.pypy.dance/*"
    - "*://dance.judy.moe/*"
    - "*://judy.b-cdn.net/*"
    - "*://*cdn.pypy.dance/*"
    - "*://*bilivideo.com/*"
    - "*://bili.nekocha.top/*"
    - "*://*googlevideo.com/*"
    - "*://api.udon.dance/Api/Songs/play*"
    - "*://play.udon.dance/*"
    - "*://api.kipfel.vrchat.org.cn/v3/vrc-danmaku*"
  preflight:
    - "*://api.pypy.dance/*"

proxy:
  enable: true
  proxy-server: "system"

log:
  enable: true
  log-dir: "${APP_CONTENT_DIR}/logs"

ytdlp:
  executable: "${APP_BIN_DIR}/yt-dlp.exe"
  cwd: "${APP_DIR}"
  js-runtime:
    name: "quickjs"
    path: "${APP_BIN_DIR}/qjs.exe"
  cookies:
    enable: true
    cookies-txt: "${APP_CONTENT_DIR}/cookies.txt"
  cache:
    enable: true
    cache-dir: "${APP_CONTENT_DIR}/cache"
    remove-vrchat-cache-config: true
  custom-arguments: []
  delete-arguments: []

lock-file: true
''';

class RulesConfig {
  const RulesConfig({
    this.Direct = const <String>[],
    this.Preflight = const <String>[],
  });

  final List<String> Direct;
  final List<String> Preflight;
}

class ProxyConfig {
  const ProxyConfig({this.Enable = true, this.ProxyServer = "system"});

  final bool Enable;
  final String? ProxyServer;
}

class LogConfig {
  const LogConfig({this.Enable = true, this.LogDir});

  final bool Enable;
  final String? LogDir;
}

class JsRuntimeConfig {
  const JsRuntimeConfig({this.Name, this.Path});

  final String? Name;
  final String? Path;
}

class CookiesConfig {
  const CookiesConfig({this.Enable = true, this.CookiesTxt});

  final bool Enable;
  final String? CookiesTxt;
}

class CacheConfig {
  const CacheConfig({
    this.Enable = true,
    this.CacheDir,
    this.RemoveVrchatCacheConfig = false,
  });

  final bool Enable;
  final String? CacheDir;
  final bool RemoveVrchatCacheConfig;
}

class YtdlpConfig {
  const YtdlpConfig({
    this.Executable,
    this.Cwd,
    this.JsRuntime = const JsRuntimeConfig(),
    this.Cookies = const CookiesConfig(),
    this.Cache = const CacheConfig(),
    this.CustomArguments = const <String>[],
    this.DeleteArguments = const <String>[],
  });

  final String? Executable;
  final String? Cwd;
  final JsRuntimeConfig JsRuntime;
  final CookiesConfig Cookies;
  final CacheConfig Cache;
  final List<String> CustomArguments;
  final List<String> DeleteArguments;
}

class AppConfig {
  const AppConfig({
    this.Rules = const RulesConfig(),
    this.Proxy = const ProxyConfig(),
    this.Log = const LogConfig(),
    this.Ytdlp = const YtdlpConfig(),
    this.LockFile = true,
  });

  final RulesConfig Rules;
  final ProxyConfig Proxy;
  final LogConfig Log;
  final YtdlpConfig Ytdlp;
  final bool LockFile;
}

final AppConfig defaultAppConfig = _fromYaml(loadYaml(defaultConfigYaml));

Object? _get(Object? map, String key) => map is Map ? map[key] : null;

String? _readString(Object? value) {
  if (value is! String) {
    return null;
  }
  final String trimmed = value.trim();
  return trimmed.isEmpty ? null : trimmed;
}

bool? _readBool(Object? value) => value is bool ? value : null;

List<String> _readStringList(Object? value) {
  if (value is! List) {
    return const <String>[];
  }
  return value
      .whereType<String>()
      .map((item) => item.trim())
      .where((item) => item.isNotEmpty)
      .toList(growable: false);
}

AppConfig _fromYaml(Object? document) {
  final Object? rules = _get(document, 'rules');
  final Object? proxy = _get(document, 'proxy');
  final Object? log = _get(document, 'log');
  final Object? ytdlp = _get(document, 'ytdlp');
  final Object? jsRuntime = _get(ytdlp, 'js-runtime');
  final Object? cookies = _get(ytdlp, 'cookies');
  final Object? cache = _get(ytdlp, 'cache');

  return AppConfig(
    Rules: RulesConfig(
      Direct: _readStringList(_get(rules, 'direct')),
      Preflight: _readStringList(_get(rules, 'preflight')),
    ),
    Proxy: ProxyConfig(
      Enable: _readBool(_get(proxy, 'enable')) ?? true,
      ProxyServer: _readString(_get(proxy, 'proxy-server')) ?? "system",
    ),
    Log: LogConfig(
      Enable: _readBool(_get(log, 'enable')) ?? true,
      LogDir: _readString(_get(log, 'log-dir')),
    ),
    Ytdlp: YtdlpConfig(
      Executable: _readString(_get(ytdlp, 'executable')),
      Cwd: _readString(_get(ytdlp, 'cwd')),
      JsRuntime: JsRuntimeConfig(
        Name: _readString(_get(jsRuntime, 'name')),
        Path: _readString(_get(jsRuntime, 'path')),
      ),
      Cookies: CookiesConfig(
        Enable: _readBool(_get(cookies, 'enable')) ?? true,
        CookiesTxt: _readString(_get(cookies, 'cookies-txt')),
      ),
      Cache: CacheConfig(
        Enable: _readBool(_get(cache, 'enable')) ?? true,
        CacheDir: _readString(_get(cache, 'cache-dir')),
        RemoveVrchatCacheConfig:
            _readBool(_get(cache, 'remove-vrchat-cache-config')) ?? false,
      ),
      CustomArguments: _readStringList(_get(ytdlp, 'custom-arguments')),
      DeleteArguments: _readStringList(_get(ytdlp, 'delete-arguments')),
    ),
    LockFile: _readBool(_get(document, 'lock-file')) ?? true,
  );
}

Future<AppConfig> loadAppConfig(File file) async {
  if (!await file.exists()) {
    try {
      await file.parent.create(recursive: true);
      await file.writeAsString(defaultConfigYaml);
    } on Object catch (error) {
      stderr.writeln("cannot create app config: $error");
    }
    return defaultAppConfig;
  }
  try {
    final Object? document = loadYaml(await file.readAsString());
    if (document is! Map) {
      return defaultAppConfig;
    }
    return _fromYaml(document);
  } on Object catch (error) {
    stderr.writeln("cannot load app config: $error");
    return defaultAppConfig;
  }
}
