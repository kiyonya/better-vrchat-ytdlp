import 'dart:convert';
import 'dart:io';

const Map<String, Object?> defaultConfigJson = {
  "directs": <String>[],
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
  "customArguments": <String>[],
  "deleteArguments": <String>[],
};

class AppConfig {
  const AppConfig({
    this.directs = const <String>[],
    this.ytdlpExecutable,
    this.ytdlpPluginsDir,
    this.enableYtdlpCache = true,
    this.ytdlpCacheDir,
    this.ytdlpCwd,
    this.proxy = "system",
    this.enableLog = true,
    this.logDir,
    this.cookiesFile,
    this.jsRuntimeType,
    this.jsRuntimePath,
    this.customArguments = const <String>[],
    this.deleteArguments = const <String>[],
  });

  final List<String> directs;
  final String? ytdlpExecutable;
  final String? ytdlpPluginsDir;
  final bool enableYtdlpCache;
  final String? ytdlpCacheDir;
  final String? ytdlpCwd;
  final String? proxy;
  final bool enableLog;
  final String? logDir;
  final String? cookiesFile;
  final String? jsRuntimeType;
  final String? jsRuntimePath;
  final List<String> customArguments;
  final List<String> deleteArguments;
}

const AppConfig defaultAppConfig = AppConfig();

Future<AppConfig> loadAppConfig(File file) async {
  if (!await file.exists()) {
    try {
      await file.parent.create(recursive: true);
      await file.writeAsString(
        const JsonEncoder.withIndent("  ").convert(defaultConfigJson),
      );
    } on Object catch (error) {
      stderr.writeln("cannot create app config: $error");
    }
    return defaultAppConfig;
  }
  try {
    final Object? document = jsonDecode(await file.readAsString());
    if (document is! Map) {
      return defaultAppConfig;
    }
    return AppConfig(
      directs: _readList<String>(document["directs"])
          .map((e) => e.trim())
          .where((e) => e.isNotEmpty)
          .toList(growable: false),
      ytdlpExecutable: _readString(document["ytdlpExecutable"]),
      ytdlpPluginsDir: _readString(document["ytdlpPluginsDir"]),
      enableYtdlpCache:
          _readBool(document["enableYtdlpCache"]) ??
          defaultAppConfig.enableYtdlpCache,
      ytdlpCacheDir: _readString(document["ytdlpCacheDir"]),
      ytdlpCwd: _readString(document["ytdlpCwd"]),
      proxy: _readString(document["proxy"]) ?? defaultAppConfig.proxy,
      enableLog: _readBool(document["enableLog"]) ?? defaultAppConfig.enableLog,
      logDir: _readString(document["logDir"]),
      cookiesFile: _readString(document["cookiesFile"]),
      jsRuntimeType: _readString(document["jsRuntimeType"]),
      jsRuntimePath: _readString(document["jsRuntimePath"]),
      customArguments: _readArgsList(document["customArguments"]),
      deleteArguments: _readArgsList(document["deleteArguments"]),
    );
  } on Object catch (error) {
    stderr.writeln("cannot load app config: $error");
    return defaultAppConfig;
  }
}

String? _readString(Object? value) {
  if (value is! String) {
    return null;
  }
  final String trimmed = value.trim();
  return trimmed.isEmpty ? null : trimmed;
}

bool? _readBool(Object? value) => value is bool ? value : null;

List<T> _readList<T>(Object? value) {
  if (value is! List) {
    return const [];
  }
  return value.whereType<T>().toList(growable: false);
}

List<String> _readArgsList(Object? value) {
  return _readList<String>(value)
      .map((item) => item.trim())
      .where((item) => item.isNotEmpty)
      .toList(growable: false);
}
