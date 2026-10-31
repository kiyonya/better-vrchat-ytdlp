import 'dart:convert';
import 'dart:io';

import 'package:path/path.dart' as path;
import 'package:urlpattern_dart/urlpattern_dart.dart';

import '../libs/config.dart';
import '../libs/sysproxy.dart';
import '../libs/log.dart';
import '../libs/lock.dart';

Directory getApplicationDirectory() {
  final script = Platform.script;
  if (script.scheme == 'file' &&
      script.toFilePath().toLowerCase().endsWith('.dart')) {
    return File.fromUri(script).parent.absolute;
  }
  return File(Platform.resolvedExecutable).parent.absolute;
}

String? getLastUrlArgument(List<String> args) {
  if (args.isEmpty) {
    return null;
  }
  final String candidate = args.last;
  if (candidate.startsWith("-")) {
    return null;
  }
  final Uri? uri = Uri.tryParse(candidate);
  if (uri == null || !uri.hasScheme) {
    return null;
  }
  return candidate;
}

Map<String, String> parseArgumentsMap(List<String> args) {
  bool isOption(String arg) => arg.startsWith('-') && arg.length > 1;
  final arguments = <String, String>{};
  var i = 0;
  while (i < args.length) {
    final arg = args[i];
    if (!isOption(arg)) {
      i++;
      continue;
    }
    if (i + 1 < args.length && !isOption(args[i + 1])) {
      arguments[arg] = args[i + 1];
      i += 2;
    } else {
      arguments[arg] = '';
      i++;
    }
  }
  return arguments;
}

bool isUrlDirectIgnore(String url, AppConfig config) {
  return config.directs.any((pattern) {
    try {
      final URLPattern matcher = URLPattern(pattern);
      return matcher.test(url);
    } catch (e) {
      return false;
    }
  });
}

String formatList(Iterable<String> values) {
  return values.isEmpty ? "[]" : "[${values.join(', ')}]";
}

String formatArgsMap(Map<String, String> values) {
  return values.entries
      .map((entry) => "${entry.key}=${entry.value}")
      .join(", ");
}

Future<Directory> ensureDir({
  required Directory dir,
  bool recursive = true,
}) async {
  if (!await dir.exists()) {
    await dir.create(recursive: recursive);
  }
  return dir;
}

String nullablePathOrDefault(String? dir, String defaultPath) {
  if (dir != null) {
    return path.absolute(path.normalize(dir));
  }
  return defaultPath;
}

Future<void> main(List<String> args) async {
  final Directory appDir = getApplicationDirectory();
  final Directory appContentDir = await ensureDir(
    dir: Directory(path.join(appDir.path, 'yt-dlp')),
  );

  final File configFile = File(
    path.join(appContentDir.path, "ytdlp.config.json"),
  );
  final AppConfig config = await loadAppConfig(configFile);

  AppLog? logger;
  if (config.enableLog) {
    final Directory logsDir = await ensureDir(
      dir: Directory(
        nullablePathOrDefault(
          config.logDir,
          path.join(appContentDir.path, "logs"),
        ),
      ),
    );
    logger = await AppLog.create(logsDir);
  }

  try {
    await logger?.info(
      "start: appDir=${appDir.path}, appContentDir=${appContentDir.path}",
    );
    await logger?.info("config file: ${configFile.path}");
    await logger?.debug(
      "config: directs=${formatList(config.directs)}, "
      "cacheDir=(enable=${config.enableYtdlpCache}, dir=${config.ytdlpCacheDir}), "
      "tempDir=${config.ytdlpCwd}, proxy=${config.proxy}, "
      "log=(enable=${config.enableLog}, dir=${config.logDir}), "
      "cookiesFile=${config.cookiesFile}, "
      "jsRuntime=(type=${config.jsRuntimeType}, path=${config.jsRuntimePath}), "
      "customArguments=${formatList(config.customArguments)}, "
      "deleteArguments=${formatList(config.deleteArguments)}, "
      "ytdlpExecutable=${config.ytdlpExecutable}, "
      "ytdlpPluginsDir=${config.ytdlpPluginsDir}",
    );

    await logger?.info("arguments: ${formatList(args)}");
    final String? url = getLastUrlArgument(args);
    await logger?.info("url: ${url ?? "(none)"}");

    if (url != null && isUrlDirectIgnore(url, config)) {
      await logger?.info("direct bypass matched: $url");
      stdout.writeln(url);
      await stdout.flush();
      exitCode = 0;
      return;
    }
    await logger?.debug("direct bypass: no match");

    //运行环境
    final Directory binaryDir = Directory(path.join(appContentDir.path, "bin"));
    final File ytdlpFile = File(
      nullablePathOrDefault(
        config.ytdlpExecutable,
        path.join(binaryDir.path, "yt-dlp.exe"),
      ),
    );
    await logger?.info("yt-dlp binary: ${ytdlpFile.absolute.path} ");
    if (!await ytdlpFile.exists()) {
      await logger?.error(
        "yt-dlp binary not found: ${ytdlpFile.absolute.path}",
      );
      exit(1);
    }

    final List<String> optionArgs = url != null
        ? args.sublist(0, args.length - 1)
        : args;
    await logger?.debug("option arguments: ${formatList(optionArgs)}");
    await logger?.debug(
      "custom arguments: ${formatList(config.customArguments)}",
    );
    final Map<String, String> argumentsMap = parseArgumentsMap([
      ...optionArgs,
      ...(config.customArguments),
    ]);
    await logger?.debug("merged arguments: ${formatArgsMap(argumentsMap)}");

    if (config.deleteArguments.isNotEmpty) {
      for (final key in config.deleteArguments) {
        final removed = argumentsMap.remove(key);
        await logger?.debug(
          "delete argument: $key (removed=${removed != null}, "
          "value=${removed ?? "(none)"})",
        );
      }
      await logger?.debug(
        "arguments after delete: ${formatArgsMap(argumentsMap)}",
      );
    }

    if (!argumentsMap.containsKey("--js-runtime")) {
      final String? customJsRuntimeType = config.jsRuntimeType;
      if (customJsRuntimeType != null) {
        final File? customJsRuntimeFile = config.jsRuntimePath != null
            ? File(path.absolute(path.normalize(config.jsRuntimePath!)))
            : null;
        if (customJsRuntimeFile != null && await customJsRuntimeFile.exists()) {
          argumentsMap["--js-runtime"] =
              "$customJsRuntimeType:${customJsRuntimeFile.absolute.path}";
          await logger?.info(
            "set --js-runtime from config: "
            "$customJsRuntimeType:${customJsRuntimeFile.absolute.path}",
          );
        } else {
          argumentsMap["--js-runtime"] = customJsRuntimeType;
          await logger?.info(
            "set --js-runtime from config type: $customJsRuntimeType "
            "(path=${config.jsRuntimePath}, exists=false)",
          );
        }
      } else {
        final File defaultQjsRuntime = File(
          path.join(binaryDir.path, "qjs.exe"),
        );
        if (await defaultQjsRuntime.exists()) {
          argumentsMap["--js-runtime"] =
              "quickjs:${defaultQjsRuntime.absolute.path}";
          await logger?.info(
            "set --js-runtime from default qjs: "
            "${defaultQjsRuntime.absolute.path}",
          );
        } else {
          await logger?.debug(
            "skip --js-runtime: no config type and default qjs not found "
            "(${defaultQjsRuntime.absolute.path})",
          );
        }
      }
    } else {
      await logger?.debug(
        "keep --js-runtime from arguments: ${argumentsMap["--js-runtime"]}",
      );
    }

    if (!argumentsMap.containsKey("--proxy") && config.proxy != null) {
      if (config.proxy == "system") {
        final Map<String, String> systemProxies = await getSystemProxies();
        await logger?.debug("system proxies: ${formatArgsMap(systemProxies)}");
        final httpProxy = systemProxies["http"];
        if (httpProxy != null && httpProxy.isNotEmpty) {
          argumentsMap["--proxy"] = httpProxy;
          await logger?.info("set --proxy from system: $httpProxy");
        } else {
          await logger?.debug("skip --proxy: no system http proxy");
        }
      } else {
        argumentsMap["--proxy"] = config.proxy!;
        await logger?.info("set --proxy from config: ${config.proxy}");
      }
    } else if (argumentsMap.containsKey("--proxy")) {
      await logger?.debug(
        "keep --proxy from arguments: ${argumentsMap["--proxy"]}",
      );
    } else {
      await logger?.debug("skip --proxy: not configured");
    }

    if (!argumentsMap.containsKey("--cache-dir") && config.enableYtdlpCache) {
      argumentsMap.remove("--no-cache-dir");
      argumentsMap.remove("--rm-cache-dir");
      final Directory cacheDir = await ensureDir(
        dir: Directory(
          nullablePathOrDefault(
            config.ytdlpCacheDir,
            path.join(appContentDir.path, "cache"),
          ),
        ),
      );
      argumentsMap["--cache-dir"] = cacheDir.absolute.path;
      await logger?.info("set --cache-dir: ${cacheDir.absolute.path}");
    } else if (argumentsMap.containsKey("--cache-dir")) {
      await logger?.debug(
        "keep --cache-dir from arguments: ${argumentsMap["--cache-dir"]}",
      );
    } else {
      await logger?.debug("skip --cache-dir: disabled");
    }

    if (!argumentsMap.containsKey("--cookies")) {
      final File cookieJarFile = File(
        nullablePathOrDefault(
          config.cookiesFile,
          path.join(appContentDir.path, "cookies.txt"),
        ),
      );
      if (await cookieJarFile.exists()) {
        argumentsMap["--cookies"] = cookieJarFile.absolute.path;
        await logger?.info("set --cookies: ${cookieJarFile.absolute.path}");
      } else {
        await logger?.debug(
          "skip --cookies: file not found (${cookieJarFile.absolute.path})",
        );
      }
    } else {
      await logger?.debug(
        "keep --cookies from arguments: ${argumentsMap["--cookies"]}",
      );
    }

    final Directory ytdlpCwd = await ensureDir(
      dir: Directory(
        nullablePathOrDefault(config.ytdlpCwd, appDir.absolute.path),
      ),
    );

    final Map<String, String> childEnvironment = {
      ...Platform.environment,
      "TEMP": ytdlpCwd.absolute.path,
      "TMP": ytdlpCwd.absolute.path,
    };

    final List<String> processArgs = [];
    for (final entry in argumentsMap.entries) {
      if (entry.key.isNotEmpty) {
        processArgs.add(entry.key);
      }
      if (entry.value.isNotEmpty) {
        processArgs.add(entry.value);
      }
    }
    if (url != null) {
      processArgs.add(url);
    }

    await logger?.info(
      "spawn native ytdlp process. cwd=${ytdlpCwd.absolute.path}, command=${ytdlpFile.absolute.path}, arguments=${formatList(processArgs)}",
    );

    final Process process;
    try {
      process = await Process.start(
        ytdlpFile.absolute.path,
        processArgs,
        workingDirectory: ytdlpCwd.path,
        environment: childEnvironment,
        mode: ProcessStartMode.normal,
      );
    } on ProcessException catch (error) {
      await logger?.error("failed to start ytdlp: ${error.message}");
      stderr.writeln("failed to start ytdlp: ${error.message}");
      await stderr.flush();
      exitCode = 1;
      return;
    }
    await logger?.info("child process started: pid=${process.pid}");

    final List<int> childStdout = <int>[];
    final List<int> childStderr = <int>[];
    final Future<void> stdoutDone = process.stdout.forEach(childStdout.addAll);
    final Future<void> stderrDone = process.stderr.forEach(childStderr.addAll);

    await process.stdin.close();
    final int code = await process.exitCode;
    await Future.wait(<Future<void>>[stdoutDone, stderrDone]);

    final String childStdoutText = utf8.decode(
      childStdout,
      allowMalformed: true,
    );
    final String childStderrText = utf8.decode(
      childStderr,
      allowMalformed: true,
    );
    await logger?.info("child stdout: ${childStdout.length} bytes");
    await logger?.writeLines(LogLevel.info, "child stdout", childStdoutText);
    await logger?.info("child stderr: ${childStderr.length} bytes");
    await logger?.writeLines(LogLevel.warning, "child stderr", childStderrText);
    await logger?.info("child exited with code: $code");

    stdout.add(childStdout);
    await stdout.flush();
    stderr.add(childStderr);
    await stderr.flush();
    exitCode = code;
  } finally {
    final bool locked = await selfLockReadOnly();
    if (locked) {
      await logger?.info(
        "executable locked read-only: ${Platform.resolvedExecutable}",
      );
    } else {
      await logger?.debug(
        "skip read-only lock: not a compiled exe or attrib failed",
      );
    }
    await logger?.close();
  }
}
