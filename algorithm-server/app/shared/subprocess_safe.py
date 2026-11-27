"""Launch tools without forking loaded native libraries on macOS.

PROJ/SQLite at-fork handlers can crash a threaded service child before exec.
Keep the parent on posix_spawn; do cwd/setsid/fd cleanup in a fresh isolated
interpreter, then exec the tool. Other platforms keep subprocess semantics.
"""
from __future__ import annotations

import errno
import os
from pathlib import Path
import subprocess as _subprocess
import sys

PIPE = _subprocess.PIPE
STDOUT = _subprocess.STDOUT
DEVNULL = _subprocess.DEVNULL
TimeoutExpired = _subprocess.TimeoutExpired
CalledProcessError = _subprocess.CalledProcessError
SubprocessError = _subprocess.SubprocessError
CREATE_NEW_PROCESS_GROUP = getattr(_subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
_DARWIN = sys.platform == "darwin"
_BOOTSTRAP = """
import os, sys
if sys.argv[1]:
    os.chdir(sys.argv[1])
if sys.argv[2] == '1':
    os.setsid()
if sys.argv[3] == '1':
    for name in os.listdir('/dev/fd'):
        fd = int(name)
        if fd > 2:
            try:
                os.close(fd)
            except OSError:
                pass
os.execve(sys.argv[4], sys.argv[5:], os.environ)
"""


def _prepare(args, options):
    options = dict(options)
    if not _DARWIN:
        return args, options
    if not getattr(_subprocess, "_USE_POSIX_SPAWN", False):
        raise RuntimeError("macOS 外部工具启动需要 posix_spawn，已阻止不安全的 fork 回退")
    if isinstance(args, (str, bytes, os.PathLike)) or not args:
        raise ValueError("外部工具命令必须使用非空参数列表")
    if options.get("shell") or options.get("preexec_fn") is not None or options.get("pass_fds"):
        raise ValueError("macOS 外部工具不支持 shell、preexec_fn 或 pass_fds")
    for key, default in (("process_group", -1), ("user", None), ("group", None),
                         ("extra_groups", None), ("umask", -1)):
        if options.get(key, default) != default:
            raise ValueError(f"macOS 外部工具不支持 {key}")
    command = [os.fsdecode(value) for value in args]
    cwd = options.pop("cwd", None)
    directory = Path(cwd).absolute() if cwd is not None else Path.cwd()
    if not directory.is_dir():
        code = errno.ENOTDIR if directory.exists() else errno.ENOENT
        raise OSError(code, os.strerror(code), str(directory))
    executable = os.fsdecode(options.pop("executable", None) or command[0])
    if os.path.dirname(executable):
        target = Path(executable)
        if not target.is_absolute():
            target = directory / target
    else:
        target = None
        for entry in os.get_exec_path(options.get("env")):
            base = Path(entry)
            candidate = (base if base.is_absolute() else directory / base) / executable
            if candidate.is_file() and os.access(candidate, os.X_OK):
                target = candidate
                break
        if target is None:
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), executable)
    if not target.exists():
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(target))
    if not target.is_file() or not os.access(target, os.X_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(target))
    new_session = options.pop("start_new_session", False)
    close_fds = options.pop("close_fds", True)
    command = [sys.executable, "-I", "-S", "-c", _BOOTSTRAP,
               str(directory) if cwd is not None else "", str(int(bool(new_session))),
               str(int(bool(close_fds))), str(target), *command]
    # The fresh bootstrap preserves close_fds=True while the parent remains
    # eligible for posix_spawn. Never use preexec_fn for this setup.
    options["close_fds"] = False
    return command, options


class Popen(_subprocess.Popen):
    def __init__(self, args, **kwargs):
        command, options = _prepare(args, kwargs)
        super().__init__(command, **options)


def run(args, **kwargs):
    command, options = _prepare(args, kwargs)
    return _subprocess.run(command, **options)
