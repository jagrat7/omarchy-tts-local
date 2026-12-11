"""Local audio.cpp synthesis and the private Kokoro warm server."""

import argparse
import array
from contextlib import ExitStack, contextmanager
import ctypes as c
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time

from kokoro_assets import ESPEAK_DATA, LIBRARY, MODEL, engine_path, installed_generation, is_installed

MAX_TEXT_BYTES = 1_048_576
MAX_REQUEST_BYTES = 6 * MAX_TEXT_BYTES + 512
VULKAN_VISIBLE_DEVICES = "GGML_VK_VISIBLE_DEVICES"
GGML_BACKEND_DEVICE_TYPE_IGPU = 2
VOICE_CATALOGUE = Path(__file__).with_name("kokoro-voices.json")
VOICE_GROUPS = json.loads(VOICE_CATALOGUE.read_bytes())
VOICE_LANGUAGES = {f"{prefix}_{voice}": group["language"].encode()
                   for prefix, group in VOICE_GROUPS.items() for voice in group["voices"]}

Pointer = c.c_void_p
String = c.c_char_p
Int = c.c_int
Size = c.c_size_t
Out = c.POINTER
Samples = Out(c.c_float)
LogCallback = c.CFUNCTYPE(None, Int, String, Pointer)
PacketSize = struct.Struct("!I")
MODEL_FAMILY = b"kokoro_tts"


class BackendConfig(c.Structure):
    _fields_ = [("backend", String), ("device", Int), ("threads", Int)]


class ModelConfig(c.Structure):
    _fields_ = [("family_hint", String), ("config_id", String), ("weight_id", String),
                ("model_spec_override", String)]


class AudioError(RuntimeError):
    def __init__(self, operation, detail=b""):
        super().__init__(f"audio.cpp {operation} failed")
        self.detail = detail or b""


def bind_native(path):
    library = c.CDLL(str(path))
    functions = {
        "abi_version": (c.c_uint32,),
        "last_error": (String,),
        "status_string": (String, Int),
        "log_set": (None, LogCallback, Pointer),
        "registry_create": (Int, String, Out(Pointer)),
        "registry_free": (None, Pointer),
        "model_load": (Int, Pointer, String, Out(ModelConfig), Pointer, Out(Pointer)),
        "model_free": (None, Pointer),
        "model_supports": (Int, Pointer, String, String),
        "session_create": (Int, Pointer, String, String, Out(BackendConfig), Pointer, Out(Pointer)),
        "session_free": (None, Pointer),
        "session_run": (Int, Pointer, Pointer, Out(Pointer)),
        "request_create": (Pointer,),
        "request_free": (None, Pointer),
        "request_set_text": (Int, Pointer, String, String),
        "request_set_option": (Int, Pointer, String, String),
        "stream_start": (Int, Pointer, Pointer),
        "stream_next_event": (Int, Pointer, Out(Pointer)),
        "stream_reset": (Int, Pointer),
        "event_as_result": (Pointer, Pointer),
        "event_free": (None, Pointer),
        "result_named_audio_count": (Size, Pointer),
        "result_audio": (Int, Pointer, Out(Samples), Out(Size), Out(Int), Out(Int)),
        "result_named_audio": (Int, Pointer, Size, Out(String), Out(Samples), Out(Size), Out(Int), Out(Int)),
        "result_free": (None, Pointer),
    }
    ggml_functions = {
        "reg_by_name": (Pointer, String),
        "reg_dev_count": (Size, Pointer),
        "reg_dev_get": (Pointer, Pointer, Size),
        "dev_type": (Int, Pointer),
        "dev_description": (String, Pointer),
    }
    for prefix, signatures in (("audiocpp_", functions), ("ggml_backend_", ggml_functions)):
        for name, (result, *arguments) in signatures.items():
            fn = getattr(library, prefix + name)
            fn.restype, fn.argtypes = result, arguments
            setattr(library, name, fn)
    return library


def check(library, code, operation):
    if code:
        detail = library.last_error()
        status = library.status_string(code).decode()
        raise AudioError(f"{operation} ({status})", detail)


def backend_devices(library, name):
    registry = library.reg_by_name(name)
    devices = []
    if registry:
        for index in range(library.reg_dev_count(registry)):
            device = library.reg_dev_get(registry, index)
            devices.append((index, library.dev_type(device), library.dev_description(device) or b""))
    return devices


def backend_candidates(vulkan_devices, cpu_description, preserve_vulkan_order):
    if not preserve_vulkan_order:
        vulkan_devices = sorted(vulkan_devices, key=lambda device: device[1] == GGML_BACKEND_DEVICE_TYPE_IGPU)
    candidates = [(b"vulkan", index, description) for index, _, description in vulkan_devices]
    candidates.append((b"cpu", 0, cpu_description))
    return candidates


@contextmanager
def load(root, device, generation):
    if installed_generation(root, hash_files=True) != generation:
        raise ValueError("Kokoro installation changed while starting")
    with ExitStack() as cleanup:
        cache = cleanup.enter_context(tempfile.TemporaryDirectory(prefix="kokoro-espeak-"))
        os.environ["AUDIOCPP_ESPEAK_DATA"] = str(root / ESPEAK_DATA)
        os.environ["AUDIOCPP_ESPEAK_CACHE"] = cache
        os.environ.pop("GGML_BACKEND_PATH", None)
        previous_dir = Path.cwd()
        cleanup.callback(os.chdir, previous_dir)
        os.chdir(root / "libs")
        library = bind_native(root / LIBRARY)
        if library.abi_version() >> 16 != 0:
            raise RuntimeError("Unsupported audio.cpp ABI")
        quiet_log = LogCallback(lambda *_: None)
        library.log_set(quiet_log, None)
        cleanup.callback(library.log_set, LogCallback(), None)
        registry, model, session = Pointer(), Pointer(), Pointer()
        check(library, library.registry_create(None, c.byref(registry)), "registry creation")
        cleanup.callback(library.registry_free, registry)
        model_config = ModelConfig(family_hint=MODEL_FAMILY)
        check(library, library.model_load(registry, os.fsencode(root / MODEL), c.byref(model_config), None,
                                          c.byref(model)), "model load")
        cleanup.callback(library.model_free, model)
        mode = b"streaming" if library.model_supports(model, b"tts", b"streaming") == 1 else b"offline"
        threads = max(1, min(8, len(os.sched_getaffinity(0)) - 1))
        vulkan_devices = backend_devices(library, b"Vulkan") if device == "gpu" else []
        cpu_devices = backend_devices(library, b"CPU")
        cpu_description = cpu_devices[0][2] if cpu_devices else b""
        candidates = backend_candidates(vulkan_devices, cpu_description, VULKAN_VISIBLE_DEVICES in os.environ)
        for backend, index, description in candidates:
            config = BackendConfig(backend, index, threads)
            status = library.session_create(model, b"tts", mode, c.byref(config), None, c.byref(session))
            if not status:
                break
        check(library, status, "session creation")
        cleanup.callback(library.session_free, session)
        label = b" ".join((b"%s:%d" % (backend, index), *description.split()))
        yield library, session, mode, label


def split_point(text):
    middle = len(text) // 2
    for pattern in (r"(?<=[.!?;:,。！？；，])\s*|\n+", r"\s+"):
        cuts = [match.end() for match in re.finditer(pattern, text)
                if len(text) // 4 <= match.end() <= len(text) * 3 // 4]
        if cuts:
            middle = min(cuts, key=lambda cut: abs(cut - middle))
            break
    return middle


def pieces(text):
    for sentence in re.split(r"(?<=[.!?;:])\s+|\n+", text):
        sentence = sentence.strip()
        while len(sentence) > 350:
            cut = split_point(sentence[:350])
            yield sentence[:cut].strip()
            sentence = sentence[cut:].lstrip()
        if sentence:
            yield sentence


def read_audio(library, result):
    samples, frames, rate, channels = Samples(), Size(), Int(), Int()
    output = tuple(c.byref(item) for item in (samples, frames, rate, channels))
    if library.result_named_audio_count(result):
        status = library.result_named_audio(result, 0, None, *output)
    else:
        status = library.result_audio(result, *output)
    check(library, status, "audio read")
    if not 8000 <= rate.value <= 384000 or not 1 <= channels.value <= 8:
        raise ValueError("audio.cpp returned an invalid audio format")
    pcm = array.array("h", (int(max(-1.0, min(1.0, sample)) * 32767)
                            for sample in samples[:frames.value * channels.value]))
    if sys.byteorder != "little":
        pcm.byteswap()
    return rate.value, channels.value, pcm.tobytes()


def run_piece(engine, text, voice, speed):
    library, session, mode, _ = engine
    request = library.request_create()
    if not request:
        raise AudioError("request allocation")
    try:
        check(library, library.request_set_text(request, text.encode(), VOICE_LANGUAGES[voice]), "request text")
        for key, value in ((b"voice_id", voice.encode()), (b"speed", str(speed).encode())):
            check(library, library.request_set_option(request, key, value), "request option")
        if mode == b"offline":
            result = Pointer()
            check(library, library.session_run(session, request, c.byref(result)), "synthesis")
            try:
                yield read_audio(library, result)
            finally:
                library.result_free(result)
            return

        try:
            check(library, library.stream_start(session, request), "stream start")
            while True:
                event = Pointer()
                check(library, library.stream_next_event(session, c.byref(event)), "stream synthesis")
                if not event:
                    break
                try:
                    result = library.event_as_result(event)
                    if result:
                        yield read_audio(library, result)
                finally:
                    library.event_free(event)
        finally:
            library.stream_reset(session)
    finally:
        library.request_free(request)


def synthesise_piece(engine, text, voice, speed):
    emitted = False
    try:
        for rate, channels, pcm in run_piece(engine, text, voice, speed):
            if pcm:
                emitted = True
                yield rate, channels, pcm
    except AudioError as exc:
        if emitted or len(text) < 2 or not re.search(rb"exceeds \d+ symbols", exc.detail):
            raise
        cut = split_point(text)
        for part in (text[:cut].strip(), text[cut:].strip()):
            if part:
                yield from synthesise_piece(engine, part, voice, speed)


def render(engine, request):
    voice, text, speed = request["voice"], request["text"], float(request["speed"])
    if voice not in VOICE_LANGUAGES or not isinstance(text, str) or not math.isfinite(speed):
        raise ValueError("Invalid Kokoro utterance")
    speed = min(2.0, max(0.5, speed))
    audio_format = None
    for piece in pieces(text):
        for rate, channels, pcm in synthesise_piece(engine, piece, voice, speed):
            if audio_format is None:
                audio_format = (rate, channels)
                yield b"%d %d %s\n" % (rate, channels, engine[3])
            if (rate, channels) != audio_format:
                raise AudioError("audio format changed during synthesis")
            yield pcm
    if audio_format is None:
        raise AudioError("returned no audio")


def private_runtime():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    root = Path(runtime) / "omarchy-tts-local" if runtime else state / "omarchy-tts-local" / "run"
    try:
        if root.is_symlink():
            return None
        root.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if os.fstat(descriptor).st_uid != os.getuid():
                return None
            os.fchmod(descriptor, 0o700)
        finally:
            os.close(descriptor)
    except OSError:
        return None
    return root


def peer_is_owner(connection):
    credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return struct.unpack("3i", credentials)[1] == os.getuid()


def output(packet):
    sys.stdout.buffer.write(packet)
    sys.stdout.buffer.flush()


def read_exact(source, size):
    packet = source.read(size)
    if len(packet) != size:
        raise AudioError("server ended without finishing the utterance")
    return packet


def connect(path):
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        client.connect(str(path))
        if peer_is_owner(client):
            return client
    except OSError:
        pass
    client.close()
    return None


def ask(client, request):
    with client, client.makefile("rb") as source:
        client.sendall(json.dumps(request).encode() + b"\n")
        while True:
            size, = PacketSize.unpack(read_exact(source, PacketSize.size))
            if not size:
                return 0
            output(read_exact(source, size))


def serve(args, root, generation):
    path = Path(args.socket)
    staging = path.with_suffix(f".{os.getpid()}.sock")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    with load(root, args.device, generation) as engine, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(staging))
        listener.listen(4)
        published = staging.stat().st_ino
        try:
            staging.replace(path)
            if args.startup_lock is not None:
                os.close(args.startup_lock)
            listener.settimeout(args.idle)
            while True:
                try:
                    connection, _ = listener.accept()
                except TimeoutError:
                    return 0
                with connection:
                    if not peer_is_owner(connection):
                        continue
                    try:
                        connection.settimeout(5)
                        with connection.makefile("rb") as source:
                            line = source.readline(MAX_REQUEST_BYTES + 1)
                        if len(line) > MAX_REQUEST_BYTES or not line.endswith(b"\n"):
                            continue
                        connection.settimeout(30)
                        for packet in render(engine, json.loads(line)):
                            connection.sendall(PacketSize.pack(len(packet)) + packet)
                        connection.sendall(PacketSize.pack(0))
                    except (OSError, AudioError, ValueError, KeyError, TypeError):
                        continue
        finally:
            staging.unlink(missing_ok=True)
            try:
                if path.stat().st_ino == published:
                    path.unlink()
            except FileNotFoundError:
                pass


def warm_client(args, root, generation):
    runtime = private_runtime()
    if runtime is None:
        return None
    key = hashlib.sha256(os.fsencode(root) + generation.encode()
                         + Path(__file__).read_bytes() + VOICE_CATALOGUE.read_bytes()
                         + json.dumps(os.environ.get(VULKAN_VISIBLE_DEVICES)).encode()).hexdigest()[:16]
    path = runtime / f"kc-{args.device}-{key}.sock"
    if len(os.fsencode(path)) >= 96:
        return None
    client = connect(path)
    if client is not None:
        return client
    try:
        fd = os.open(runtime / f"kc-{args.device}.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    except OSError:
        return None
    with os.fdopen(fd, "wb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        client = connect(path)
        if client is not None:
            return client
        server = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "serve", "--engine", str(root),
             "--socket", str(path), "--idle", str(args.idle), "--device", args.device,
             "--generation", generation, "--startup-lock", str(lock.fileno())],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, pass_fds=(lock.fileno(),),
        )
        deadline = time.monotonic() + 30
        while server.poll() is None and time.monotonic() < deadline:
            client = connect(path)
            if client is not None:
                return client
            time.sleep(0.05)
        if server.poll() is None:
            server.terminate()
    return None


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("play", "probe", "once", "serve", "ask"))
    parser.add_argument("--engine", type=Path, default=engine_path())
    parser.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    parser.add_argument("--socket")
    parser.add_argument("--generation")
    parser.add_argument("--startup-lock", type=int)
    parser.add_argument("--idle", type=int, default=600)
    parser.add_argument("--voice", default="af_heart")
    parser.add_argument("--speed", type=float, default=1.0)
    args = parser.parse_args()
    root = args.engine.absolute()
    if args.mode == "probe":
        return 0 if is_installed(root) else 1
    try:
        if args.mode == "serve":
            if not args.socket or not args.generation:
                parser.error("serve needs a socket and installation generation")
            return serve(args, root, args.generation)
        text = sys.stdin.buffer.read(MAX_TEXT_BYTES + 2)
        if len(text) == MAX_TEXT_BYTES + 1 and text.endswith(b"\n"):
            text = text[:-1]
        if len(text) > MAX_TEXT_BYTES:
            raise ValueError("Kokoro input exceeds 1 MiB")
        if args.voice not in VOICE_LANGUAGES:
            raise ValueError("Unknown Kokoro voice")
        request = {"text": text.decode(), "voice": args.voice, "speed": args.speed}
        if args.mode == "ask":
            client = connect(args.socket)
            return ask(client, request) if client is not None else 75
        try:
            generation = installed_generation(root)
        except (OSError, ValueError, KeyError, TypeError):
            raise RuntimeError("Kokoro needs installation or repair from the Providers tab") from None
        if args.mode == "play" and args.idle > 0:
            client = warm_client(args, root, generation)
            if client is not None:
                return ask(client, request)
        with load(root, args.device, generation) as engine:
            for packet in render(engine, request):
                output(packet)
        return 0
    except BrokenPipeError:
        return 1
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"speak: Kokoro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
