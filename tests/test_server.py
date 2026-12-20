# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path

import pytest

from asistente.server import (
    LocalServer,
    ModelMissingError,
    ServerError,
    ServerSettings,
    llama_hint,
)


class FakeProc:
    def __init__(self, exits_with=None):
        self._exit = exits_with
        self.terminated = False
        self.killed = False

    def poll(self):
        return self._exit

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True


class Harness:
    def __init__(self, health, proc=None, binary="/usr/bin/llama-server"):
        self._health = list(health)
        self.proc = proc or FakeProc()
        self.started = []
        self.binary = binary
        self.now = 0.0

    def probe(self, url):
        return self._health.pop(0) if len(self._health) > 1 else self._health[0]

    def popen(self, cmd, **kwargs):
        self.started.append((cmd, kwargs))
        return self.proc

    def which(self, name):
        return self.binary

    def sleep(self, seconds):
        self.now += seconds

    def clock(self):
        return self.now


def _server(h, tmp_path, model=True, base_url="http://127.0.0.1:8080/v1", timeout=10):
    model_path = tmp_path / "m.gguf"
    if model:
        model_path.write_bytes(b"gguf")
    settings = ServerSettings(binary="llama-server", model_path=model_path, threads=8, context=4096)
    return LocalServer(
        settings,
        base_url,
        log_path=tmp_path / "server.log",
        popen=h.popen,
        probe=h.probe,
        which=h.which,
        sleep=h.sleep,
        clock=h.clock,
        startup_timeout=timeout,
    )


def test_does_not_start_a_second_server_when_one_answers(tmp_path):
    h = Harness(health=[True])
    assert _server(h, tmp_path).ensure_running() is False
    assert h.started == []


def test_starts_server_on_localhost_with_an_argument_list(tmp_path):
    h = Harness(health=[False, False, True])
    assert _server(h, tmp_path).ensure_running() is True
    cmd, kwargs = h.started[0]
    assert cmd[0] == "/usr/bin/llama-server"
    assert cmd[cmd.index("--host") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--port") + 1] == "8080"
    assert cmd[cmd.index("-m") + 1] == str(tmp_path / "m.gguf")
    assert "--jinja" in cmd and "--no-webui" in cmd
    assert cmd[cmd.index("-t") + 1] == "8"
    assert cmd[cmd.index("-c") + 1] == "4096"
    assert "shell" not in kwargs


def test_stop_terminates_only_a_server_it_started(tmp_path):
    h = Harness(health=[True])
    server = _server(h, tmp_path)
    server.ensure_running()
    server.stop()
    assert h.proc.terminated is False

    h2 = Harness(health=[False, True])
    server2 = _server(h2, tmp_path)
    server2.ensure_running()
    server2.stop()
    assert h2.proc.terminated is True


def test_refuses_to_start_a_server_that_is_not_local(tmp_path):
    h = Harness(health=[False])
    with pytest.raises(ServerError, match="127.0.0.1"):
        _server(h, tmp_path, base_url="http://192.168.1.10:8080/v1").ensure_running()
    assert h.started == []


def test_clear_error_when_the_binary_is_missing(tmp_path):
    h = Harness(health=[False], binary=None)
    with pytest.raises(ServerError, match="llama-server") as exc:
        _server(h, tmp_path).ensure_running()
    assert llama_hint(sys.platform) in str(exc.value)


def test_llama_hint_depends_on_the_system():
    releases = "https://github.com/ggml-org/llama.cpp/releases"
    linux, windows, mac = llama_hint("linux"), llama_hint("win32"), llama_hint("darwin")
    assert "gestor de paquetes" in linux and releases in linux
    assert ".zip" in windows and "llama-server.exe" in windows and releases in windows
    assert "brew install llama.cpp" in mac
    for hint in (linux, windows, mac):
        assert "[servidor] binary" in hint  # installed but not on PATH


def test_clear_error_when_the_model_file_is_missing(tmp_path):
    h = Harness(health=[False])
    with pytest.raises(ModelMissingError, match="modelo"):
        _server(h, tmp_path, model=False).ensure_running()
    assert h.started == []
    assert issubclass(ModelMissingError, ServerError)


def test_clear_error_when_the_server_dies_while_starting(tmp_path):
    h = Harness(health=[False], proc=FakeProc(exits_with=1))
    with pytest.raises(ServerError, match="server.log"):
        _server(h, tmp_path).ensure_running()


def test_gives_up_and_stops_the_process_after_the_timeout(tmp_path):
    h = Harness(health=[False])
    with pytest.raises(ServerError, match="tard"):
        _server(h, tmp_path, timeout=3).ensure_running()
    assert h.proc.terminated is True


def test_log_file_goes_to_the_given_path(tmp_path):
    h = Harness(health=[False, True])
    _server(h, tmp_path).ensure_running()
    _, kwargs = h.started[0]
    assert Path(kwargs["stdout"].name) == tmp_path / "server.log"


def test_a_binary_that_cannot_run_gives_a_clear_error_and_closes_the_log(tmp_path):
    h = Harness(health=[False])

    def broken(cmd, **kwargs):
        broken.log = kwargs["stdout"]
        raise OSError(8, "Exec format error")

    h.popen = broken
    with pytest.raises(ServerError, match="no se puede ejecutar"):
        _server(h, tmp_path).ensure_running()
    assert broken.log.closed


def test_ctrl_c_while_loading_stops_the_server(tmp_path):
    h = Harness(health=[False])

    def interrupted(seconds):
        raise KeyboardInterrupt

    h.sleep = interrupted
    with pytest.raises(KeyboardInterrupt):
        _server(h, tmp_path).ensure_running()
    assert h.proc.terminated


def test_a_server_that_ignores_terminate_is_killed_and_reaped(tmp_path):
    class Stubborn(FakeProc):
        def __init__(self):
            super().__init__()
            self.waits = 0

        def wait(self, timeout=None):
            self.waits += 1
            if self.waits == 1:
                import subprocess

                raise subprocess.TimeoutExpired("llama-server", timeout)
            return -9

    h = Harness(health=[False, True], proc=Stubborn())
    server = _server(h, tmp_path)
    server.ensure_running()
    server.stop()
    assert h.proc.killed and h.proc.waits == 2
