import 'dart:convert';
import 'dart:io';

import 'package:path/path.dart' as path;
import 'package:urlpattern_dart/urlpattern_dart.dart';

import '../libs/config.dart';
import '../libs/sysproxy.dart';
import '../libs/log.dart';

class YTDlpStdException implements Exception {
  final String stderr;
  final int exitCode;
  YTDlpStdException({required this.stderr, required this.exitCode});
  @override
  String toString() {
    return stderr;
  }
}

Future<Directory> _ensureDir({
  required Directory dir,
  bool recursive = true,
}) async {
  if (!await dir.exists()) {
    await dir.create(recursive: recursive);
  }
  return dir;
}

Directory _appContentDir(Directory appDir) {
  return Directory(path.join(appDir.path, "yt-dlp"));
}

Directory _binaryDir(Directory appDir) {
  return Directory(path.join(_appContentDir(appDir).path, "bin"));
}

Map<String, String> _pathVariables(Directory appDir) {
  return {
    'APP_DIR': appDir.absolute.path,
    'APP_CONTENT_DIR': _appContentDir(appDir).absolute.path,
    'APP_BIN_DIR': _binaryDir(appDir).absolute.path,
  };
}

String _resolvePath(
  String? value, {
  required String fallback,
  required Directory appDir,
}) {
  final String raw = value != null && value.isNotEmpty ? value : fallback;
  var result = raw;
  _pathVariables(appDir).forEach((key, replacement) {
    result = result.replaceAll('\${$key}', replacement);
  });
  return path.normalize(result);
}

File _ytdlpExecutable({required AppConfig config, required Directory appDir}) {
  return File(
    _resolvePath(
      config.Ytdlp.Executable,
      fallback: path.join(_binaryDir(appDir).path, "yt-dlp.exe"),
      appDir: appDir,
    ),
  );
}

File _defaultQuickJsRuntimeExecutable(Directory appDir) {
  return File(path.join(_binaryDir(appDir).path, "qjs.exe"));
}

Future<String?> _resolveJsRuntimeArg({
  required AppConfig config,
  required Directory appDir,
}) async {
  final JsRuntimeConfig jsRuntimeConfig = config.Ytdlp.JsRuntime;
  final String? name = jsRuntimeConfig.Name;
  if (name != null && name.isNotEmpty) {
    String runtime = name;
    final String? runtimePath = jsRuntimeConfig.Path;
    if (runtimePath != null && runtimePath.isNotEmpty) {
      final File jsRuntimeExecutable = File(
        _resolvePath(runtimePath, fallback: runtimePath, appDir: appDir),
      );
      if (await jsRuntimeExecutable.exists()) {
        runtime += ":${jsRuntimeExecutable.absolute.path}";
      }
    }
    return runtime;
  } else {
    final File defaultExecutable = _defaultQuickJsRuntimeExecutable(appDir);
    if (await defaultExecutable.exists()) {
      return "quickjs:${defaultExecutable.absolute.path}";
    }
  }
  return null;
}

Future<Map<String, Uri>> _resolveProxies({
  required AppConfig config,
  AppLog? log,
}) async {
  final ProxyConfig proxyConfig = config.Proxy;
  if (!proxyConfig.Enable) {
    await log?.debug("proxy disabled");
    return <String, Uri>{};
  }
  final String proxyServer = proxyConfig.ProxyServer ?? '';
  if (proxyServer == 'system') {
    final systemProxies = await getSystemProxies();
    final Map<String, Uri> proxies = {};
    for (final entry in systemProxies.entries) {
      final Uri? proxyUri = Uri.tryParse(entry.value);
      if (proxyUri != null && proxyUri.host.isNotEmpty) {
        proxies[entry.key.toLowerCase()] = proxyUri;
      }
    }
    await log?.debug("proxies: ${proxies.keys.join(',')}");
    return proxies;
  }
  final Uri? proxyUri = Uri.tryParse(proxyServer);
  if (proxyUri != null && proxyUri.host.isNotEmpty) {
    await log?.debug("proxy: ${proxyUri.host}:${proxyUri.port}");
    return {'http': proxyUri, 'https': proxyUri};
  }
  await log?.debug("proxy: none");
  return <String, Uri>{};
}

Uri? _matchProxyUri(Map<String, Uri> proxies, Uri uri) {
  if (proxies.keys.isEmpty) {
    return null;
  }
  return proxies[uri.scheme.toLowerCase()] ?? proxies['http'];
}

typedef PreflightResult = ({Uri next, bool isEnd});
Future<PreflightResult?> _preflightUrl({
  required Uri uri,
  required Map<String, Uri> proxies,
  AppLog? log,
  Duration timeout = const Duration(seconds: 5),
}) async {
  final HttpClient httpClient = HttpClient();
  try {
    httpClient.connectionTimeout = timeout;
    httpClient.idleTimeout = timeout;
    httpClient.findProxy = proxies.keys.isEmpty
        ? null
        : (Uri uri) {
            final Uri? proxyUri =
                proxies[uri.scheme.toLowerCase()] ?? proxies['http'];
            if (proxyUri != null && proxyUri.host.isNotEmpty) {
              final String scheme = proxyUri.scheme.toLowerCase();
              final int port = proxyUri.hasPort
                  ? proxyUri.port
                  : (scheme.startsWith('socks') ? 1080 : 80);
              if (scheme.startsWith('socks')) {
                return 'SOCKS5 ${proxyUri.host}:$port';
              }
              return 'PROXY ${proxyUri.host}:$port';
            }
            return 'DIRECT';
          };
    final req = await httpClient.headUrl(uri);
    req.followRedirects = false;
    final res = await req.close();
    final int status = res.statusCode;
    await res.drain<void>();
    await log?.debug("preflight status=$status");

    if (const [200].contains(status)) {
      final String? contentType = res.headers['content-type']?[0];
      if (contentType != null &&
          (contentType.contains("video/") || contentType.contains("audio/"))) {
        return (next: uri, isEnd: true);
      }
    } else if (const [301, 302, 307].contains(status)) {
      final List<String>? locationHeader = res.headers['location'];
      final String? firstLocation = locationHeader?[0];
      if (firstLocation != null && firstLocation.isNotEmpty) {
        final Uri? next = Uri.tryParse(firstLocation);
        if (next != null && next != uri) {
          return (next: next, isEnd: false);
        }
      }
    }
    return null;
  } catch (e) {
    await log?.warning("preflight failed for $uri: $e");
    return null;
  } finally {
    httpClient.close(force: true);
  }
}

bool _isUrlMatchesAnyPattern({
  required Uri uri,
  List<String> patterns = const [],
}) {
  if (patterns.isEmpty) {
    return false;
  }
  return patterns.any((pattern) {
    try {
      final URLPattern matcher = URLPattern(pattern);
      return matcher.test(uri.toString());
    } catch (e) {
      return false;
    }
  });
}

Future<({String stdout, String stderr, int exitCode})> _spawnYtdlpProcess({
  required AppConfig config,
  required Directory appDir,
  required Map<String, String> arguments,
  required Map<String, Uri> proxies,
  required AppLog? log,
  required Uri? uri,
}) async {
  final File ytdlpExecutable = _ytdlpExecutable(config: config, appDir: appDir);
  if (!await ytdlpExecutable.exists()) {
    await log?.error(
      "yt-dlp executable not found: ${ytdlpExecutable.absolute.path}",
    );
    throw Exception("cannot find yt-dlp executable");
  }
  //js runtime
  if (!arguments.containsKey("--js-runtime")) {
    final String? jsRuntimeArg = await _resolveJsRuntimeArg(
      config: config,
      appDir: appDir,
    );
    if (jsRuntimeArg != null) {
      await log?.debug("jsruntime: $jsRuntimeArg");
      arguments["--js-runtime"] = jsRuntimeArg;
    }
  }
  //proxy
  if (!arguments.containsKey("--proxy") && config.Proxy.Enable) {
    if (uri != null) {
      final Uri? proxy = _matchProxyUri(proxies, uri);
      if (proxy != null) {
        await log?.info("proxy: ${proxy.host}:${proxy.port}");
        arguments["--proxy"] = proxy.toString();
      } else {
        await log?.info("proxy: none (direct)");
      }
    }
  }
  //cache
  if (!arguments.containsKey("--cache-dir") && config.Ytdlp.Cache.Enable) {
    if (config.Ytdlp.Cache.RemoveVrchatCacheConfig) {
      arguments.remove("--no-cache-dir");
      arguments.remove("--rm-cache-dir");
    }
    final Directory cacheDir = await _ensureDir(
      dir: Directory(
        _resolvePath(
          config.Ytdlp.Cache.CacheDir,
          fallback: path.join(_appContentDir(appDir).path, "cache"),
          appDir: appDir,
        ),
      ),
    );
    await log?.debug("cache: ${cacheDir.absolute.path}");
    arguments["--cache-dir"] = cacheDir.absolute.path;
  }
  //cookies
  if (!arguments.containsKey("--cookies") && config.Ytdlp.Cookies.Enable) {
    final File cookieJarFile = File(
      _resolvePath(
        config.Ytdlp.Cookies.CookiesTxt,
        fallback: path.join(_appContentDir(appDir).path, "cookies.txt"),
        appDir: appDir,
      ),
    );
    if (await cookieJarFile.exists()) {
      await log?.debug("cookies: ${cookieJarFile.absolute.path}");
      arguments["--cookies"] = cookieJarFile.absolute.path;
    }
  }

  //cwd //env
  final Directory ytdlpCwd = await _ensureDir(
    dir: Directory(
      _resolvePath(
        config.Ytdlp.Cwd,
        fallback: appDir.absolute.path,
        appDir: appDir,
      ),
    ),
  );
  final Map<String, String> childEnvironment = {
    ...Platform.environment,
    "TEMP": ytdlpCwd.absolute.path,
    "TMP": ytdlpCwd.absolute.path,
  };
  final List<String> processArgs = [];
  for (final entry in arguments.entries) {
    if (entry.key.isNotEmpty) {
      processArgs.add(entry.key);
    }
    if (entry.value.isNotEmpty) {
      processArgs.add(entry.value);
    }
  }
  if (uri != null) {
    processArgs.add(uri.toString());
  }

  //process
  final Process process;
  try {
    await log?.info(
      "start yt-dlp process: "
      "command=${ytdlpExecutable.absolute.path} "
      "arguments=[${processArgs.join(', ')}] "
      "cwd=${ytdlpCwd.absolute.path}",
    );
    process = await Process.start(
      ytdlpExecutable.absolute.path,
      processArgs,
      workingDirectory: ytdlpCwd.path,
      environment: childEnvironment,
      mode: ProcessStartMode.normal,
    );
    await log?.info("yt-dlp started, pid=${process.pid}");

    final List<int> childStdout = <int>[];
    final List<int> childStderr = <int>[];
    final Future<void> stdoutDone = process.stdout.forEach(childStdout.addAll);
    final Future<void> stderrDone = process.stderr.forEach(childStderr.addAll);
    await process.stdin.close();
    final int code = await process.exitCode;
    await Future.wait(<Future<void>>[stdoutDone, stderrDone]);
    final String childStdoutText = utf8
        .decode(childStdout, allowMalformed: true)
        .trim();
    final String childStderrText = utf8
        .decode(childStderr, allowMalformed: true)
        .trim();

    return (stderr: childStderrText, stdout: childStdoutText, exitCode: code);
  } catch (e) {
    await log?.error("failed to start yt-dlp: $e");
    rethrow;
  }
}

Future<String> _processLoop({
  required AppConfig config,
  required Directory appDir,
  required Map<String, String> arguments,
  required Map<String, Uri> proxies,
  required AppLog? log,
  required Uri? uri,
  required bool allowPreflight,
}) async {
  final bool isGetUrlMode = arguments.keys.contains("--get-url");
  if (uri != null && isGetUrlMode) {
    final bool isDirect = _isUrlMatchesAnyPattern(
      uri: uri,
      patterns: config.Rules.Direct,
    );
    if (isDirect) {
      await log?.info("direct match: $uri");
      return uri.toString();
    }
    final bool isPreflight =
        allowPreflight &&
        _isUrlMatchesAnyPattern(uri: uri, patterns: config.Rules.Preflight);
    if (isPreflight) {
      await log?.info("preflight match: $uri");
      final PreflightResult? preflightResult = await _preflightUrl(
        uri: uri,
        proxies: proxies,
        log: log,
      );
      if (preflightResult != null) {
        final Uri next = preflightResult.next;
        final bool isEnd = preflightResult.isEnd;
        await log?.info("preflight redirect: $uri -> $next");
        if (isEnd) {
          return next.toString();
        }
        return await _processLoop(
          config: config,
          appDir: appDir,
          arguments: arguments,
          proxies: proxies,
          log: log,
          uri: next,
          allowPreflight: false,
        );
      }
      await log?.info("preflight no redirect: $uri");
    }
  }
  await log?.info("pass to yt-dlp: ${uri ?? '(no uri)'}");
  final processResult = await _spawnYtdlpProcess(
    config: config,
    appDir: appDir,
    arguments: arguments,
    proxies: proxies,
    log: log,
    uri: uri,
  );
  if (processResult.exitCode != 0) {
    throw YTDlpStdException(
      stderr: processResult.stderr,
      exitCode: processResult.exitCode,
    );
  }
  return processResult.stdout;
}

Future<String> resolve({
  required AppConfig config,
  required Directory appDir,
  required Map<String, String> argumentsMap,
  required Uri? uri,
  bool allowPreflight = true,
}) async {
  AppLog? log;
  if (config.Log.Enable) {
    final Directory logDir = await _ensureDir(
      dir: Directory(
        _resolvePath(
          config.Log.LogDir,
          fallback: path.join(_appContentDir(appDir).path, "logs"),
          appDir: appDir,
        ),
      ),
    );
    log = await AppLog.create(logDir);
  }
  await log?.info("start uri=${uri?.toString() ?? '(none)'}");
  final int start = DateTime.now().millisecondsSinceEpoch;
  final Map<String, String> arguments = Map<String, String>.of(argumentsMap);
  try {
    final Map<String, Uri> proxies = uri == null
        ? const <String, Uri>{}
        : await _resolveProxies(config: config, log: log);
    final String result = await _processLoop(
      config: config,
      appDir: appDir,
      arguments: arguments,
      proxies: proxies,
      log: log,
      uri: uri,
      allowPreflight: allowPreflight,
    );
    final int end = DateTime.now().millisecondsSinceEpoch;
    await log?.info("done! result=$result");
    await log?.info("everything done in ${end - start}ms");
    return result;
  } catch (e) {
    await log?.error("failed: $e");
    rethrow;
  } finally {
    await log?.close();
  }
}
