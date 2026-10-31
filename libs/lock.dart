import 'dart:io';

bool get isCompiledExecutable {
  final Uri script = Platform.script;
  return script.scheme == 'file' &&
      !script.toFilePath().toLowerCase().endsWith('.dart');
}

Future<bool> setReadOnly(File executable) async {
  if (!Platform.isWindows || !await executable.exists()) {
    return false;
  }
  try {
    final ProcessResult result = await Process.run('attrib', [
      '+R',
      executable.absolute.path,
    ]);
    return result.exitCode == 0;
  } on Object {
    return false;
  }
}

Future<bool> selfLockReadOnly() async {
  if (!Platform.isWindows || !isCompiledExecutable) {
    return false;
  }
  return setReadOnly(File(Platform.resolvedExecutable));
}
