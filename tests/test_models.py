# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import sys
from pathlib import Path

import httpx
import pytest

from asistente import models
from asistente.models import ModelError, ensure_file

URL = "https://example.test/modelo.bin"
PAYLOAD = b"contenido-del-modelo" * 50
GOOD = hashlib.sha256(PAYLOAD).hexdigest()


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def _serving(payload=PAYLOAD, status=200, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(str(request.url))
        return httpx.Response(status, content=payload)

    return handler


def _no_leftovers(dest):
    return not dest.exists() and not list(dest.parent.glob("*.part"))


def test_ensure_file_downloads_and_verifies(tmp_path):
    dest = tmp_path / "m" / "modelo.bin"
    out = ensure_file(URL, dest, GOOD, max_bytes=10_000, client=_client(_serving()))
    assert out == dest
    assert dest.read_bytes() == PAYLOAD
    assert not list(dest.parent.glob("*.part"))


def test_wrong_hash_raises_and_leaves_no_files(tmp_path):
    dest = tmp_path / "modelo.bin"
    with pytest.raises(ModelError):
        ensure_file(URL, dest, "0" * 64, max_bytes=10_000, client=_client(_serving()))
    assert _no_leftovers(dest)


def test_existing_valid_file_is_not_downloaded_again(tmp_path):
    dest = tmp_path / "modelo.bin"
    dest.write_bytes(PAYLOAD)
    seen = []
    ensure_file(URL, dest, GOOD, max_bytes=10_000, client=_client(_serving(seen=seen)))
    assert seen == []


def test_existing_corrupt_file_is_replaced(tmp_path):
    dest = tmp_path / "modelo.bin"
    dest.write_bytes(b"corrupto")
    ensure_file(URL, dest, GOOD, max_bytes=10_000, client=_client(_serving()))
    assert dest.read_bytes() == PAYLOAD


def test_http_error_raises_model_error_and_cleans_part(tmp_path):
    dest = tmp_path / "modelo.bin"
    with pytest.raises(ModelError):
        ensure_file(URL, dest, GOOD, max_bytes=10_000, client=_client(_serving(status=500)))
    assert _no_leftovers(dest)


def test_network_error_raises_model_error(tmp_path):
    def handler(request):
        raise httpx.ConnectError("sin red")

    dest = tmp_path / "modelo.bin"
    with pytest.raises(ModelError):
        ensure_file(URL, dest, GOOD, max_bytes=10_000, client=_client(handler))
    assert _no_leftovers(dest)


def test_truncated_download_detected(tmp_path):
    dest = tmp_path / "modelo.bin"
    with pytest.raises(ModelError):
        ensure_file(
            URL, dest, GOOD, max_bytes=10_000, client=_client(_serving(payload=PAYLOAD[:100]))
        )
    assert _no_leftovers(dest)


def test_rejects_non_https_url(tmp_path):
    seen = []
    dest = tmp_path / "modelo.bin"
    with pytest.raises(ModelError):
        ensure_file(
            "http://example.test/modelo.bin",
            dest,
            GOOD,
            max_bytes=10_000,
            client=_client(_serving(seen=seen)),
        )
    assert seen == []


def test_aborts_when_larger_than_max_bytes(tmp_path):
    dest = tmp_path / "modelo.bin"
    with pytest.raises(ModelError):
        ensure_file(URL, dest, GOOD, max_bytes=100, client=_client(_serving()))
    assert _no_leftovers(dest)


def test_ensure_voice_downloads_model_and_config(tmp_path, monkeypatch):
    config = b'{"audio": {"sample_rate": 22050}}'
    spec = models.VoiceSpec(
        url_model="https://example.test/v.onnx",
        sha256_model=GOOD,
        url_config="https://example.test/v.onnx.json",
        sha256_config=hashlib.sha256(config).hexdigest(),
        credit="Voz de prueba (CC0)",
        size_mb=1,
    )
    monkeypatch.setitem(models.VOICES, "prueba", spec)

    def handler(request):
        return httpx.Response(
            200, content=config if request.url.path.endswith(".json") else PAYLOAD
        )

    path = models.ensure_voice("prueba", tmp_path, client=_client(handler))
    assert path.name == "v.onnx"
    assert path.read_bytes() == PAYLOAD
    assert (tmp_path / "v.onnx.json").read_bytes() == config


def test_ensure_voice_unknown_name(tmp_path):
    with pytest.raises(ModelError):
        models.ensure_voice("no-existe", tmp_path)


def test_constants_are_pinned_and_https():
    for name, rev in models.WHISPER_REVISIONS.items():
        assert len(rev) == 40, name
    assert models.DEFAULT_VOICE in models.VOICES
    for spec in models.VOICES.values():
        for url in (spec.url_model, spec.url_config):
            assert url.startswith("https://")
        assert len(spec.sha256_model) == 64
        assert len(spec.sha256_config) == 64


def test_describe_download_mentions_source_and_size():
    text = models.describe_download("whisper", "small")
    assert "huggingface.co" in text
    assert "MB" in text
    voice_text = models.describe_download("voice", models.DEFAULT_VOICE)
    assert "huggingface.co" in voice_text
    assert "MB" in voice_text


def test_ensure_whisper_unknown_name(tmp_path):
    with pytest.raises(ModelError):
        models.ensure_whisper("gigante", tmp_path)


def test_ensure_whisper_pins_the_revision(tmp_path, monkeypatch):
    seen = {}

    def fake_download(**kwargs):
        seen.update(kwargs)
        return str(kwargs["local_dir"])

    monkeypatch.setattr(models, "snapshot_download", fake_download)
    path = models.ensure_whisper("small", tmp_path)
    assert seen["repo_id"] == "Systran/faster-whisper-small"
    assert seen["revision"] == models.WHISPER_REVISIONS["small"]
    assert path == tmp_path / "whisper-small"


def test_ensure_whisper_wraps_download_errors(tmp_path, monkeypatch):
    def boom(**kwargs):
        raise OSError("sin red")

    monkeypatch.setattr(models, "snapshot_download", boom)
    with pytest.raises(ModelError):
        models.ensure_whisper("small", tmp_path)


def test_whisper_ready_checks_model_file(tmp_path):
    assert not models.whisper_ready("small", tmp_path)
    target = tmp_path / "whisper-small"
    target.mkdir()
    (target / "model.bin").write_bytes(b"x")
    assert models.whisper_ready("small", tmp_path)


def test_voice_ready_checks_both_hashes(tmp_path, monkeypatch):
    config = b"{}"
    spec = models.VoiceSpec(
        url_model="https://example.test/v.onnx",
        sha256_model=GOOD,
        url_config="https://example.test/v.onnx.json",
        sha256_config=hashlib.sha256(config).hexdigest(),
        credit="x",
        size_mb=1,
    )
    monkeypatch.setitem(models.VOICES, "prueba", spec)
    assert not models.voice_ready("prueba", tmp_path)
    (tmp_path / "v.onnx").write_bytes(PAYLOAD)
    (tmp_path / "v.onnx.json").write_bytes(b"corrupto")
    assert not models.voice_ready("prueba", tmp_path)
    (tmp_path / "v.onnx.json").write_bytes(config)
    assert models.voice_ready("prueba", tmp_path)


def test_speaker_model_is_pinned_https_and_credited():
    spec = models.SPEAKER_MODEL
    assert spec.url.startswith("https://huggingface.co/Wespeaker/")
    assert "f0c48c298fd835726c27956a5d617bad7115627e" in spec.url
    assert len(spec.sha256) == 64
    assert "CC BY 4.0" in models.describe_download("speaker", "")


def test_ensure_speaker_downloads_and_checks_the_hash(tmp_path, monkeypatch):
    spec = models.SpeakerSpec(url="https://example.test/s.onnx", sha256=GOOD, size_mb=1)
    monkeypatch.setattr(models, "SPEAKER_MODEL", spec)
    assert models.speaker_ready(tmp_path) is False
    path = models.ensure_speaker(tmp_path, client=_client(_serving()))
    assert path.name == "s.onnx" and path.read_bytes() == PAYLOAD
    assert models.speaker_ready(tmp_path) is True


# --- language model (Gemma) and resumable downloads ---------------------------------------


def test_llm_model_is_pinned_https_and_matches_the_known_file():
    spec = models.LLM_MODEL
    assert spec.url.startswith("https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/resolve/")
    assert "bfc15c382204943c3a8fff0c750b94ae2364d7a3" in spec.url
    assert spec.url.endswith("/gemma-4-E4B-it-Q4_K_M.gguf")
    assert spec.sha256 == "85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87"
    assert spec.size_bytes == 4_977_171_584


def test_llm_path_is_under_models_llm(tmp_path):
    assert models.llm_path(tmp_path) == tmp_path / "llm" / "gemma-4-E4B-it-Q4_K_M.gguf"


def test_describe_llm_download_mentions_source_size_and_license():
    text = models.describe_download("llm", "")
    assert "huggingface.co" in text and "5,0 GB" in text and "Apache 2.0" in text


def _ranged(payload=PAYLOAD, seen=None, honour=True):
    def handler(request):
        rng = request.headers.get("range")
        if seen is not None:
            seen.append(rng)
        if rng and honour:
            start = int(rng.removeprefix("bytes=").rstrip("-"))
            return httpx.Response(206, content=payload[start:])
        return httpx.Response(200, content=payload)

    return handler


def test_resume_continues_a_partial_download(tmp_path):
    dest = tmp_path / "modelo.bin"
    dest.with_name("modelo.bin.part").write_bytes(PAYLOAD[:100])
    seen = []
    ensure_file(URL, dest, GOOD, max_bytes=10_000, client=_client(_ranged(seen=seen)), resume=True)
    assert seen == ["bytes=100-"]
    assert dest.read_bytes() == PAYLOAD
    assert not dest.with_name("modelo.bin.part").exists()


def test_resume_starts_over_when_the_server_ignores_the_range(tmp_path):
    dest = tmp_path / "modelo.bin"
    dest.with_name("modelo.bin.part").write_bytes(PAYLOAD[:100])
    ensure_file(
        URL, dest, GOOD, max_bytes=10_000, client=_client(_ranged(honour=False)), resume=True
    )
    assert dest.read_bytes() == PAYLOAD


def test_resumable_download_keeps_the_part_when_cut(tmp_path):
    big = bytes(range(256)) * 1000  # several 64 KB chunks

    def cut():
        yield big[:150_000]
        raise httpx.ReadError("cortado")

    def handler(request):
        return httpx.Response(200, content=cut())

    dest = tmp_path / "modelo.bin"
    good = hashlib.sha256(big).hexdigest()
    with pytest.raises(ModelError):
        ensure_file(URL, dest, good, max_bytes=len(big), client=_client(handler), resume=True)
    kept = dest.with_name("modelo.bin.part").read_bytes()
    assert kept and big.startswith(kept)
    assert not dest.exists()


def test_resumed_file_with_a_bad_hash_is_thrown_away(tmp_path):
    dest = tmp_path / "modelo.bin"
    dest.with_name("modelo.bin.part").write_bytes(b"X" * 100)
    with pytest.raises(ModelError):
        ensure_file(URL, dest, GOOD, max_bytes=10_000, client=_client(_ranged()), resume=True)
    assert _no_leftovers(dest)


def test_progress_reports_bytes_done_and_total(tmp_path):
    seen = []
    ensure_file(
        URL,
        tmp_path / "modelo.bin",
        GOOD,
        max_bytes=10_000,
        client=_client(_serving()),
        progress=lambda done, total: seen.append((done, total)),
    )
    assert seen[-1] == (len(PAYLOAD), 10_000)


def test_ensure_llm_downloads_resumably_to_the_llm_path(tmp_path, monkeypatch):
    spec = models.LlmSpec(url="https://example.test/g.gguf", sha256=GOOD, size_bytes=len(PAYLOAD))
    monkeypatch.setattr(models, "LLM_MODEL", spec)
    path = models.ensure_llm(tmp_path, client=_client(_serving()))
    assert path == tmp_path / "llm" / "g.gguf"
    assert path.read_bytes() == PAYLOAD


def test_ensure_llm_refuses_when_the_disk_is_too_full(tmp_path, monkeypatch):
    import shutil

    spec = models.LlmSpec(url="https://example.test/g.gguf", sha256=GOOD, size_bytes=len(PAYLOAD))
    monkeypatch.setattr(models, "LLM_MODEL", spec)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10, 10, 5))
    seen = []
    with pytest.raises(ModelError, match="libres"):
        models.ensure_llm(tmp_path, client=_client(_serving(seen=seen)))
    assert seen == []


# --- free space before the voice downloads ------------------------------------------------


def _full_disk(monkeypatch):
    import shutil

    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10, 10, 5))


def test_ensure_whisper_refuses_when_the_disk_is_too_full(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(models, "snapshot_download", lambda **kw: calls.append(kw))
    _full_disk(monkeypatch)
    with pytest.raises(ModelError, match="libres"):
        models.ensure_whisper("small", tmp_path)
    assert calls == []


def test_ensure_whisper_already_there_needs_no_free_space(tmp_path, monkeypatch):
    (tmp_path / "whisper-small").mkdir()
    (tmp_path / "whisper-small" / "model.bin").write_bytes(b"x")
    monkeypatch.setattr(models, "snapshot_download", lambda **kw: str(kw["local_dir"]))
    _full_disk(monkeypatch)
    assert models.ensure_whisper("small", tmp_path) == tmp_path / "whisper-small"


def test_ensure_voice_refuses_when_the_disk_is_too_full(tmp_path, monkeypatch):
    seen = []
    _full_disk(monkeypatch)
    with pytest.raises(ModelError, match="libres"):
        models.ensure_voice(models.DEFAULT_VOICE, tmp_path, client=_client(_serving(seen=seen)))
    assert seen == []


def test_ensure_speaker_refuses_when_the_disk_is_too_full(tmp_path, monkeypatch):
    seen = []
    _full_disk(monkeypatch)
    with pytest.raises(ModelError, match="libres"):
        models.ensure_speaker(tmp_path, client=_client(_serving(seen=seen)))
    assert seen == []


# --- live sessions: the data folder lives in RAM ------------------------------------------

_DISK = "34 2 0:30 /@ / rw,noatime shared:1 - btrfs /dev/nvme0n1p6 rw,subvol=/@\n"
_RUN = "33 34 0:29 / /run rw,nosuid shared:12 - tmpfs run rw,mode=755\n"


def _mountinfo(tmp_path, text):
    path = tmp_path / "mountinfo"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.skipif(sys.platform != "linux", reason="mountinfo paths are Linux paths")
def test_in_ram_is_false_on_a_disk(tmp_path):
    assert models.in_ram(Path("/home/u/.local/share"), _mountinfo(tmp_path, _RUN + _DISK)) is False


@pytest.mark.skipif(sys.platform != "linux", reason="mountinfo paths are Linux paths")
def test_in_ram_on_a_tmpfs_mount(tmp_path):
    home = "40 34 0:40 / /home rw - tmpfs vivo rw,size=75%\n"
    info = _mountinfo(tmp_path, _DISK + home)
    assert models.in_ram(Path("/home/u/.local/share"), info) is True
    assert models.in_ram(Path("/homework"), info) is False  # a prefix is not a parent


@pytest.mark.skipif(sys.platform != "linux", reason="mountinfo paths are Linux paths")
def test_in_ram_on_an_overlay_whose_upper_layer_is_in_tmpfs(tmp_path):
    root = "50 1 0:50 / / rw - overlay overlay rw,lowerdir=/sfs,upperdir=/run/vivo/up,workdir=/run/vivo/w\n"
    assert models.in_ram(Path("/home/naranjos"), _mountinfo(tmp_path, _RUN + root)) is True


@pytest.mark.skipif(sys.platform != "linux", reason="mountinfo paths are Linux paths")
def test_in_ram_on_an_overlay_whose_upper_layer_is_hidden(tmp_path):
    root = "50 1 0:50 / / rw - overlay overlay rw,lowerdir=/sfs,upperdir=/vivo/up,workdir=/vivo/w\n"
    assert models.in_ram(Path("/home/naranjos"), _mountinfo(tmp_path, root)) is True  # can't tell


@pytest.mark.skipif(sys.platform != "linux", reason="mountinfo paths are Linux paths")
def test_in_ram_on_an_overlay_whose_upper_layer_is_on_disk(tmp_path):
    data = "60 34 0:60 / /var/lib/c rw - overlay overlay rw,lowerdir=/a,upperdir=/srv/up,workdir=/srv/w\n"
    assert models.in_ram(Path("/var/lib/c/x"), _mountinfo(tmp_path, _DISK + data)) is False


def test_in_ram_without_mountinfo_is_false(tmp_path):
    assert models.in_ram(Path("/home/u"), tmp_path / "no-existe") is False  # Windows, macOS


def _live(monkeypatch, tmp_path, available_bytes):
    import shutil

    meminfo = tmp_path / "meminfo"
    meminfo.write_text(f"MemTotal: 8000000 kB\nMemAvailable: {available_bytes // 1024} kB\n")
    monkeypatch.setattr(models, "in_ram", lambda folder, *a: True)
    monkeypatch.setattr(models, "_MEMINFO", meminfo)
    big = 10**12
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(big, 0, big))


def test_live_session_download_needs_free_ram_for_the_system(tmp_path, monkeypatch):
    _live(monkeypatch, tmp_path, available_bytes=6 * 1024**3)  # a VM with 8 GB
    spec = models.LlmSpec(url="https://example.test/g.gguf", sha256=GOOD, size_bytes=5 * 1024**3)
    monkeypatch.setattr(models, "LLM_MODEL", spec)
    with pytest.raises(ModelError, match="RAM"):
        models.ensure_llm(tmp_path / "models", client=_client(_serving()))


def test_live_session_download_goes_ahead_with_enough_ram(tmp_path, monkeypatch):
    _live(monkeypatch, tmp_path, available_bytes=20 * 1024**3)
    spec = models.LlmSpec(url="https://example.test/g.gguf", sha256=GOOD, size_bytes=len(PAYLOAD))
    monkeypatch.setattr(models, "LLM_MODEL", spec)
    assert models.ensure_llm(tmp_path / "models", client=_client(_serving())).exists()


def test_ram_warning_only_in_a_live_session(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "in_ram", lambda folder, *a: False)
    assert models.ram_warning(tmp_path) == ""
    monkeypatch.setattr(models, "in_ram", lambda folder, *a: True)
    assert "RAM" in models.ram_warning(tmp_path) and "apagar" in models.ram_warning(tmp_path)
