"""Record a local ConfigWard invocation in the assisted trial workspace."""

import json
import os
from pathlib import Path
import resource
import stat
import subprocess
import sys
import tempfile


LIMIT = 256 * 1024


def cap_child_files():
    # This pilot runs on Linux. Bound subprocess output even before reading it.
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT + 1, LIMIT + 1))


def capture(command, cwd):
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        error = None
        try:
            proc = subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                  stdout=stdout, stderr=stderr, timeout=60,
                                  preexec_fn=cap_child_files)
            code = proc.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            code, error = None, str(exc)
        streams = []
        for stream in (stdout, stderr):
            stream.seek(0)
            data = stream.read(LIMIT + 1)
            if len(data) > LIMIT:
                error = "Subprocess output exceeded the capture limit."
            streams.append(data[:LIMIT].decode("utf-8", errors="replace"))
        return dict(returncode=code, stdout=streams[0], stderr=streams[1], error=error)


def read_regular(path, maximum, *, dir_fd=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            raise ValueError(f"Invalid file type or size: {Path(path).name}")
        data = source.read(maximum + 1)
        if len(data) > maximum:
            raise ValueError(f"File exceeded size limit: {Path(path).name}")
        return data


def normalize(text, root, interpreter):
    text = text.replace(str(root), "<workspace>").replace(str(interpreter), "<python>")
    prefix = interpreter.parent.parent
    if (prefix / "pyvenv.cfg").is_file():
        text = text.replace(str(prefix), "<venv>")
    return text


def main(args):
    root = Path(__file__).absolute().parent
    interpreter = Path(read_regular(root / "interpreter.txt", 4096).decode().strip())
    if not interpreter.is_absolute():
        raise ValueError("The configured interpreter path must be absolute.")
    result = capture([str(interpreter), "-I", "-m", "configward", *args], root / "project")
    event = {key: normalize(value, root, interpreter) if isinstance(value, str) else value
             for key, value in result.items()}
    event["argv"] = [normalize(arg, root, interpreter) for arg in args]
    data = (json.dumps(event, ensure_ascii=True, sort_keys=True) + "\n").encode()
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(root / "calls.jsonl", flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("The call log must be a regular file.")
        if os.write(fd, data) != len(data):
            raise OSError("Incomplete append to call log.")
    finally:
        os.close(fd)
    sys.stdout.write(result["stdout"])
    sys.stderr.write(result["stderr"])
    if result["error"]:
        print(result["error"], file=sys.stderr)
        return 2
    return result["returncode"]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
