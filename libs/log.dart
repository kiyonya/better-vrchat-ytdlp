import 'dart:convert';
import 'dart:io';

import 'package:path/path.dart' as path;

enum LogLevel {
  debug("Debug"),
  info("Info"),
  warning("Warning"),
  error("Error");

  const LogLevel(this.label);

  final String label;
}

class AppLog {
  AppLog._(this.file, this._sink);

  final File file;
  final IOSink _sink;

  bool _closed = false;
  Future<void> _pending = Future<void>.value();

  static Future<AppLog?> create(Directory logDir) async {
    try {
      if (!await logDir.exists()) {
        await logDir.create(recursive: true);
      }
      final String baseName = _formatTimestamp(
        DateTime.now(),
        forFileName: true,
      );
      File file = File(path.join(logDir.path, "$baseName.log"));
      var suffix = 1;
      while (await file.exists()) {
        file = File(path.join(logDir.path, "$baseName-$suffix.log"));
        suffix++;
      }

      final IOSink sink = file.openWrite(
        mode: FileMode.writeOnlyAppend,
        encoding: utf8,
      );
      return AppLog._(file, sink);
    } on Object catch (error) {
      stderr.writeln("cannot create run log: $error");
      return null;
    }
  }

  Future<void> debug(String message) => _write(LogLevel.debug, message);

  Future<void> info(String message) => _write(LogLevel.info, message);

  Future<void> warning(String message) => _write(LogLevel.warning, message);

  Future<void> error(String message) => _write(LogLevel.error, message);

  Future<void> writeLines(LogLevel level, String title, String content) async {
    final String trimmed = content.trimRight();
    if (trimmed.isEmpty) {
      await _write(level, "$title: (empty)");
      return;
    }
    for (final String line in const LineSplitter().convert(trimmed)) {
      await _write(level, "$title: $line");
    }
  }

  Future<void> close() {
    return _enqueue(() async {
      if (_closed) {
        return;
      }
      _closed = true;
      try {
        await _sink.flush();
        await _sink.close();
      } on Object catch (error) {
        stderr.writeln("cannot close run log: $error");
      }
    });
  }

  Future<void> _enqueue(Future<void> Function() action) {
    final Future<void> result = _pending.then((_) => action());
    _pending = result.then<void>((_) {}, onError: (Object _) {});
    return result;
  }

  Future<void> _write(LogLevel level, String message) {
    return _enqueue(() async {
      if (_closed) {
        return;
      }
      try {
        _sink.writeln(
          "${_formatTimestamp(DateTime.now())} ${level.label.padRight(10)} - $message",
        );
        await _sink.flush();
      } on Object catch (error) {
        stderr.writeln("cannot write run log: $error");
      }
    });
  }

  static String _formatTimestamp(DateTime time, {bool forFileName = false}) {
    String two(int value) => value.toString().padLeft(2, "0");
    final String date = "${time.year}.${two(time.month)}.${two(time.day)}";
    final String clock =
        "${two(time.hour)}.${two(time.minute)}.${two(time.second)}";
    return forFileName ? "$date-$clock" : "$date $clock";
  }
}
