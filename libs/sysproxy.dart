import 'dart:io';

Future<Map<String, String>> getSystemProxies() async {
  if (Platform.isWindows) {
    final proxies = await _getWindowsProxies();
    if (proxies.isNotEmpty) {
      return proxies;
    }
  }
  return _getEnvironmentProxies();
}

Future<Map<String, String>> _getWindowsProxies() async {
  const key =
      r'HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings';
  try {
    final result = await Process.run('reg', ['query', key]);
    if (result.exitCode != 0) {
      return {};
    }

    final values = <String, String>{};
    final linePattern = RegExp(r'^\s+(\S+)\s+REG_\w+\s+(.*)$');
    for (final line in result.stdout.toString().split(RegExp(r'\r?\n'))) {
      final match = linePattern.firstMatch(line);
      if (match != null) {
        values[match.group(1)!] = match.group(2)!.trim();
      }
    }

    final enabled = values['ProxyEnable'];
    if (enabled == null || (enabled != '0x1' && enabled != '1')) {
      return {};
    }

    final server = values['ProxyServer'];
    if (server == null || server.isEmpty) {
      return {};
    }

    return _parseProxyServer(server);
  } on Object {
    return {};
  }
}

Map<String, String> _parseProxyServer(String value) {
  final proxies = <String, String>{};
  if (!value.contains('=')) {
    final url = _normalizeProxyUrl(value, 'http');
    if (url != null) {
      proxies['http'] = url;
      proxies['https'] = url;
    }
    return proxies;
  }

  for (final entry in value.split(';')) {
    final separator = entry.indexOf('=');
    if (separator <= 0 || separator == entry.length - 1) {
      continue;
    }
    final protocol = entry.substring(0, separator).trim().toLowerCase();
    final url = _normalizeProxyUrl(
      entry.substring(separator + 1).trim(),
      protocol,
    );
    if (protocol.isNotEmpty && url != null) {
      proxies[protocol] = url;
    }
  }
  return proxies;
}

String? _normalizeProxyUrl(String value, String protocol) {
  var proxy = value.trim();
  if (proxy.isEmpty) {
    return null;
  }
  if (!proxy.contains('://')) {
    proxy = '${protocol == 'socks' ? 'socks5' : 'http'}://$proxy';
  }
  return proxy;
}

Map<String, String> _getEnvironmentProxies() {
  final env = Platform.environment;
  final proxies = <String, String>{};

  void add(String protocol, String? value) {
    final url = value == null ? null : _normalizeProxyUrl(value, protocol);
    if (url != null) {
      proxies[protocol] = url;
    }
  }

  add('http', env['http_proxy'] ?? env['HTTP_PROXY']);
  add('https', env['https_proxy'] ?? env['HTTPS_PROXY']);

  final all = env['all_proxy'] ?? env['ALL_PROXY'];
  final allUrl = all == null ? null : _normalizeProxyUrl(all, 'http');
  if (allUrl != null) {
    proxies.putIfAbsent('http', () => allUrl);
    proxies.putIfAbsent('https', () => allUrl);
  }

  return proxies;
}
