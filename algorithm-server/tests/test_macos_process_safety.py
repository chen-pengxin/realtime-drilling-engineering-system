"""Regression for the native PROJ/SQLite pre-exec crash, not just HTTP liveness."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.shared import subprocess_safe


def test_health_sampling_never_starts_a_child(monkeypatch):
    from app.main import _process_rss, health

    def forbidden(*args, **kwargs):
        raise AssertionError("health sampling must not launch a subprocess")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: _process_rss(), range(100)))
    assert all(rss > 0 for rss, _ in results)
    assert all(source in {"PROCESS_RSS_PROC", "PROCESS_RSS_PSUTIL"} for _, source in results)
    assert health()["status"] == "UP"


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS PROJ at-fork regression")
def test_parallel_tools_after_proj_use_posix_spawn_and_never_fork(monkeypatch):
    from pyproj import Transformer

    transformer = Transformer.from_crs(4326, 32631, always_xy=True)
    assert transformer.transform(3, 50)[0] == pytest.approx(500000)
    spawned = []
    original = subprocess.Popen._posix_spawn

    def spawn(self, *args, **kwargs):
        spawned.append(True)
        return original(self, *args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("the loaded numerical server must never fork")

    monkeypatch.setattr(subprocess.Popen, "_posix_spawn", spawn)
    monkeypatch.setattr(subprocess, "_fork_exec", forbidden)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: subprocess_safe.run(
            [sys.executable, "-c", "print('ok')"], capture_output=True, text=True,
            timeout=10, check=True), range(24)))
    assert len(spawned) == 24
    assert all(result.stdout.strip() == "ok" for result in results)


@pytest.mark.skipif(os.name != "posix", reason="POSIX session semantics")
def test_tools_preserve_cwd_session_environment_pipes_and_unicode(tmp_path):
    directory = tmp_path / "中文 目录"
    directory.mkdir()
    script = ("import json,os,sys;print(json.dumps({'cwd':os.getcwd(),"
              "'session':os.getsid(0)==os.getpid(),'value':os.environ['RDES_SPAWN_TEST'],"
              "'arg':sys.argv[1],'input':sys.stdin.read()}))")
    result = subprocess_safe.run(
        [sys.executable, "-c", script, "参数'\" $()"],
        cwd=directory, env={**os.environ, "RDES_SPAWN_TEST": "原始值"},
        input="测试输入", capture_output=True, text=True, timeout=10,
        start_new_session=True, check=True)
    data = json.loads(result.stdout)
    assert data == {"cwd": str(directory), "session": True, "value": "原始值",
                    "arg": "参数'\" $()", "input": "测试输入"}


@pytest.mark.skipif(os.name != "posix", reason="POSIX descriptor test")
def test_default_close_fds_does_not_leak_inheritable_descriptors(tmp_path):
    with (tmp_path / "private.txt").open("w") as handle:
        os.set_inheritable(handle.fileno(), True)
        script = ("import os,sys\ntry:os.fstat(int(sys.argv[1]))\n"
                  "except OSError:print('closed')\nelse:print('leaked')")
        result = subprocess_safe.run([sys.executable, "-c", script, str(handle.fileno())],
                                     capture_output=True, text=True, timeout=10, check=True)
    assert result.stdout.strip() == "closed"


def test_popen_returns_real_process_with_streams_and_exit_code():
    with subprocess_safe.Popen([sys.executable, "-c", "import sys;print('ready');sys.exit(7)"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
        output, _ = process.communicate(timeout=10)
    assert process.returncode == 7
    assert output.strip() == "ready"


def test_tool_timeout_remains_a_timeout():
    with pytest.raises(subprocess.TimeoutExpired):
        subprocess_safe.run([sys.executable, "-c", "import time;time.sleep(10)"], timeout=.3)


def test_missing_tool_is_reported_before_launch():
    with pytest.raises(FileNotFoundError):
        subprocess_safe.run(["rdes-nonexistent-tool-2940"])


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS fail-closed contract")
def test_unsupported_launch_options_cannot_silently_fall_back_to_fork():
    with pytest.raises(ValueError, match="preexec_fn"):
        subprocess_safe.run([sys.executable, "-c", "pass"], preexec_fn=lambda: None)
