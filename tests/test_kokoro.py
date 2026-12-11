import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from test_cli import ROOT, SPEAK, load_setup_module

load_setup_module()
import kokoro_assets as assets
import kokoro_engine as engine


def spec_for(data):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def write_bundle(path, members):
    with tarfile.open(path, "w:gz") as bundle:
        for name, value in members.items():
            member = tarfile.TarInfo(name)
            if isinstance(value, str):
                member.type = tarfile.SYMTYPE
                member.linkname = value
                bundle.addfile(member)
            else:
                member.size = len(value)
                bundle.addfile(member, io.BytesIO(value))


class KokoroInstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.setup = load_setup_module()
        self.setup.ENGINE = self.root / "engines"
        self.setup.write_state = lambda *args: None
        self.setup.prove = lambda target: self.assertTrue(assets.is_installed(self.setup.ENGINE / target))
        self.setup.run_checked = self.download_fixture
        self.source = self.root / "upstream"
        self.source.mkdir()
        self.members = {assets.LIBRARY: b"native library",
                        "libs/libaudiocpp.so.0": "libaudiocpp.so.0.1.0"}
        self.bundle = self.source / "engine.tar.gz"
        write_bundle(self.bundle, self.members)
        self.archive_spec = spec_for(self.bundle.read_bytes()) | {
            "url": "https://example.invalid/engine.tar.gz",
            "members": {name: {"link": data} if isinstance(data, str) else spec_for(data)
                        for name, data in self.members.items()},
        }
        self.file_specs = {}
        for name in (assets.MODEL, assets.ESPEAK_DATA):
            data = name.encode()
            (self.source / name).write_bytes(data)
            self.file_specs[name] = spec_for(data) | {"url": f"https://example.invalid/{name}"}
        specs = patch.object(assets, "specifications", return_value=(self.archive_spec, self.file_specs))
        specs.start()
        self.addCleanup(specs.stop)
        self.target = self.setup.ENGINE / assets.ENGINE_NAME

    def download_fixture(self, argv):
        self.assertEqual(argv[0], "curl")
        self.assertIn("--max-filesize", argv)
        shutil.copyfile(self.source / argv[-3].rsplit("/", 1)[1], argv[-1])

    def install(self):
        self.setup.install_engine_transaction(assets.ENGINE_NAME, self.setup.build_kokoro)

    def test_install_publishes_only_verified_files_and_detects_later_tampering(self):
        self.install()
        self.assertTrue(assets.is_installed(self.target))
        self.assertEqual((self.target / "libs/libaudiocpp.so.0").resolve(), self.target / assets.LIBRARY)
        self.assertFalse((self.target / self.bundle.name).exists())
        self.assertTrue(assets.installed_generation(self.target, hash_files=True))
        model = self.target / assets.MODEL
        model.write_bytes(b"X" * model.stat().st_size)
        self.assertFalse(assets.is_installed(self.target))
        files = assets.snapshot(self.target, self.archive_spec, self.file_specs)
        self.setup.replace_json(self.target / assets.STAMP, files)
        with patch.object(engine, "bind_native") as load_library:
            with self.assertRaisesRegex(ValueError, "failed verification"):
                with engine.load(self.target, "cpu", assets.installed_generation(self.target)):
                    self.fail("A corrupt model reached native load")
            load_library.assert_not_called()

    def test_install_survives_a_remount_that_renumbers_the_device(self):
        self.install()
        generation = assets.installed_generation(self.target)
        lstat = Path.lstat

        class Remounted:
            def __init__(self, info):
                self.info = info

            def __getattr__(self, name):
                value = getattr(self.info, name)
                return value + 2 if name == "st_dev" else value

        with patch.object(Path, "lstat", lambda path: Remounted(lstat(path))):
            self.assertEqual(assets.installed_generation(self.target), generation)

    def test_bad_download_size_or_digest_leaves_the_old_install_in_place(self):
        self.install()
        generation = assets.installed_generation(self.target)
        source = self.source / assets.MODEL
        for data, reason in ((b"x", "size"), (b"x" * source.stat().st_size, "digest")):
            with self.subTest(reason=reason):
                source.write_bytes(data)
                with self.assertRaisesRegex(RuntimeError, reason):
                    self.install()
                self.assertEqual(assets.installed_generation(self.target), generation)
                self.assertEqual(list(self.setup.ENGINE.iterdir()), [self.target])

    def test_extraction_rejects_unknown_paths_and_changed_library_links(self):
        for members in (
            self.members | {"../escaped": b"x"},
            self.members | {str(self.root / "escaped"): b"x"},
            self.members | {"libs/unexpected.so": b"x"},
            self.members | {"libs/libaudiocpp.so.0": "../../escaped"},
        ):
            with self.subTest(members=members):
                write_bundle(self.bundle, members)
                self.archive_spec.update(spec_for(self.bundle.read_bytes()))
                with self.assertRaisesRegex(ValueError, "Unexpected Kokoro archive member"):
                    self.install()
                self.assertFalse(self.target.exists())
                self.assertFalse((self.root / "escaped").exists())
                self.assertEqual(list(self.setup.ENGINE.iterdir()), [])


class KokoroRuntimeTests(unittest.TestCase):
    def test_backend_selection_prefers_discrete_then_integrated_then_cpu(self):
        integrated = (0, engine.GGML_BACKEND_DEVICE_TYPE_IGPU, b"Intel UHD")
        discrete = (1, 1, b"Quadro P3200")
        intel = (b"vulkan", 0, b"Intel UHD")
        quadro = (b"vulkan", 1, b"Quadro P3200")
        cpu = (b"cpu", 0, b"Intel CPU")
        for devices, preserve_order, expected in (
            ([integrated, discrete], False, [quadro, intel, cpu]),
            ([integrated, discrete], True, [intel, quadro, cpu]),
            ([integrated], False, [intel, cpu]),
            ([discrete], False, [quadro, cpu]),
            ([], False, [cpu]),
        ):
            with self.subTest(devices=devices, preserve_order=preserve_order):
                self.assertEqual(engine.backend_candidates(devices, cpu[2], preserve_order), expected)

    def test_private_runtime_fallback_and_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_RUNTIME_DIR": "", "XDG_STATE_HOME": tmp}):
            run = Path(tmp) / "omarchy-tts-local" / "run"
            run.mkdir(parents=True, mode=0o755)
            self.assertEqual(engine.private_runtime(), run)
            self.assertEqual(run.stat().st_mode & 0o777, 0o700)
            run.rmdir()
            run.symlink_to(tmp, target_is_directory=True)
            self.assertIsNone(engine.private_runtime())

    def test_socket_peer_uid_checked_before_sending_text(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as listener:
            path = Path(tmp) / "test.sock"
            listener.bind(str(path))
            listener.listen()
            uid = os.getuid()
            with patch.object(engine.os, "getuid", return_value=uid + 1):
                self.assertIsNone(engine.connect(path))
            connection, _ = listener.accept()
            with connection:
                self.assertEqual(connection.recv(1), b"")
            with engine.connect(path) as client:
                self.assertTrue(engine.peer_is_owner(client))

    def test_long_text_retries_at_punctuation_without_replaying_audio(self):
        fake_session = (None, None, b"streaming", b"cpu:0 Intel CPU")
        sentence = "This is a sentence, and this is another clause"
        calls = []

        def synthesise(_engine, text, voice, speed):
            calls.append((text, voice, speed))
            if text == sentence:
                raise engine.AudioError("synthesis", b"input exceeds 510 symbols")
            yield 22050, 1, b"\x01\x00"

        with patch.object(engine, "run_piece", side_effect=synthesise):
            packets = list(engine.render(fake_session, {"text": sentence, "voice": "ff_siwis", "speed": 1.25}))
        self.assertEqual(packets, [b"22050 1 cpu:0 Intel CPU\n", b"\x01\x00", b"\x01\x00"])
        self.assertEqual(calls, [(sentence, "ff_siwis", 1.25), ("This is a sentence,", "ff_siwis", 1.25),
                                 ("and this is another clause", "ff_siwis", 1.25)])

    def test_bundled_voices_show_languages_and_can_be_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "XDG_CONFIG_HOME": tmp, "XDG_CACHE_HOME": tmp,
                   "XDG_DATA_HOME": tmp, "XDG_RUNTIME_DIR": tmp}
            command = ROOT / "bin" / "speak-voice"
            result = subprocess.run([command, "kokoro", "--json"], env=env, capture_output=True, text=True, check=True)
            voices = json.loads(result.stdout)
            self.assertEqual(len(voices), 41)
            self.assertEqual({v["language"] for v in voices}, {"en-us", "en-gb", "es", "fr-fr", "hi", "it", "pt-br"})
            subprocess.run([command, "use", "pf_dora"], env=env, capture_output=True, text=True, check=True)
            result = subprocess.run([SPEAK, "--info"], env=env, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)["voice"], "pf_dora")
