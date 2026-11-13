import 'dart:io';

import 'package:path/path.dart' as path;

import '../libs/config.dart';
import '../libs/lock.dart';
import 'process.dart';

Directory getApplicationDirectory() {
  final script = Platform.script;
  if (script.scheme == 'file' &&
      script.toFilePath().toLowerCase().endsWith('.dart')) {
    return File.fromUri(script).parent.absolute;
  }
  return File(Platform.resolvedExecutable).parent.absolute;
}

Uri? getLastUrlArgument(List<String> args) {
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
  return uri;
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

Future<void> main(List<String> args) async {
  try {
    final Directory appDir = getApplicationDirectory();
    final File configFile = File(path.join(appDir.path, "ytdlp.config.yaml"));
    final AppConfig config = await loadAppConfig(configFile);
    if (args.isEmpty) {
      exitCode = 1;
      stderr.write("no params provided");
      return;
    }
    final Uri? uri = getLastUrlArgument(args);

    final List<String> optionArgs = uri != null
        ? args.sublist(0, args.length - 1)
        : args;

    final Map<String, String> argumentsMap = parseArgumentsMap([
      ...optionArgs,
      ...(config.Ytdlp.CustomArguments),
    ]);

    if (config.Ytdlp.DeleteArguments.isNotEmpty) {
      for (final key in config.Ytdlp.DeleteArguments) {
        argumentsMap.remove(key);
      }
    }
    final String result = await resolve(
      config: config,
      appDir: appDir,
      argumentsMap: argumentsMap,
      uri: uri,
    );
    stdout.write(result);
    exitCode = 0;
  } catch (e,st) {
    if (e is YTDlpStdException) {
      stderr.writeln(e.stderr);
      final int code = e.exitCode;
      exitCode = code != 0 ? code : 1;
    } else {
      stderr.writeln(e);
      stderr.writeln(st);
      exitCode = 1;
    }
  } finally {
    await Future.wait([
      stdout.flush().catchError((_) {}),
      stderr.flush().catchError((_) {}),
    ]);
    await selfLockReadOnly();
  }
}
