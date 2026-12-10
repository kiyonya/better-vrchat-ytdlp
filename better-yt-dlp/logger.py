import os
from datetime import datetime


class NullLog:
    def debug(self, message):
        pass

    def info(self, message):
        pass

    def warning(self, message):
        pass

    def error(self, message):
        pass

    def close(self):
        pass


class AppLog:
    def __init__(self, path, stream):
        self._path = path
        self._stream = stream

    @classmethod
    def create(cls, log_dir):
        try:
            os.makedirs(log_dir, exist_ok=True)
            base = datetime.now().strftime("%Y.%m.%d-%H.%M.%S")
            path = os.path.join(log_dir, base + ".log")
            index = 1
            while os.path.exists(path):
                path = os.path.join(log_dir, f"{base}-{index}.log")
                index += 1
            return cls(path, open(path, "a", encoding="utf-8"))
        except OSError:
            return NullLog()

    def _write(self, level, message):
        timestamp = datetime.now().strftime("%Y.%m.%d %H.%M.%S")
        assert self._stream is not None
        self._stream.write(f"{timestamp} {level:<10} - {message}\n")
        self._stream.flush()

    def debug(self, message):
        self._write("Debug", message)

    def info(self, message):
        self._write("Info", message)

    def warning(self, message):
        self._write("Warning", message)

    def error(self, message):
        self._write("Error", message)

    def close(self):
        if self._stream:
            self._stream.close()
            self._stream = None
