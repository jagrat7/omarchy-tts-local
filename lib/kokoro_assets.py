"""Pinned files shared by Kokoro setup and the speech worker."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tarfile

ENGINE_NAME = "kokoro_audiocpp"
MODEL = "kokoro-82m-q8_0.gguf"
ESPEAK_DATA = "espeak-ng-data.bin"
LIBRARY = "libs/libaudiocpp.so.0.1.0"
STAMP = ".verified.json"
MANIFEST = Path(__file__).resolve().parent / "engines" / "models.json"


def engine_path():
    default_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return Path(os.environ.get("TTS_DATA_DIR") or default_data / "omarchy-tts-local") / "engines" / ENGINE_NAME


def specifications(manifest=MANIFEST, machine=None):
    if manifest.is_symlink():
        raise ValueError("Unsafe model manifest")
    spec = json.loads(manifest.read_bytes())[ENGINE_NAME]
    archive = spec["archives"].get(machine or os.uname().machine)
    if archive is None:
        raise ValueError("Kokoro needs a 64-bit x86 or ARM processor")
    return archive, spec["files"]


def directories(files):
    paths = {parent.as_posix() for name in files for parent in Path(name).parents}
    return paths - {"."}


def verify_bytes(path, entry):
    with path.open("rb") as source:
        return (os.fstat(source.fileno()).st_size == entry["size"]
                and hashlib.file_digest(source, "sha256").hexdigest() == entry["sha256"])


def extract_engine(archive, target, files):
    """Extract only the pinned member types, names, bytes and link targets."""
    dirs = directories(files)
    for name in sorted(dirs):
        (target / name).mkdir(exist_ok=False)
    seen = set()
    with tarfile.open(archive, "r:gz") as bundle:
        for member in bundle:
            name = member.name.removeprefix("./")
            if name in seen:
                raise ValueError(f"Duplicate Kokoro archive member: {name}")
            seen.add(name)
            if member.isdir() and name in dirs | {"."}:
                continue
            if name not in files:
                raise ValueError(f"Unexpected Kokoro archive member: {name}")
            entry = files[name]
            dest = target / name
            if (member.issym() and "link" in entry and member.linkname == entry["link"]
                    and Path(name).with_name(member.linkname).as_posix() in files):
                dest.symlink_to(member.linkname)
            elif member.isfile() and "size" in entry and member.size == entry["size"]:
                with bundle.extractfile(member) as source, dest.open("xb") as sink:
                    shutil.copyfileobj(source, sink)
                if not verify_bytes(dest, entry):
                    raise ValueError(f"Kokoro archive member failed verification: {name}")
            else:
                raise ValueError(f"Unexpected Kokoro archive member type or size: {name}")
    if files.keys() - seen:
        raise ValueError("Kokoro archive is missing expected members")


def file_id(info):
    # btrfs gives a subvolume a new st_dev at every mount, so it is left out.
    return [info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def directory_id(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError(f"Unsafe Kokoro directory: {path.name}")
    return file_id(info)


def snapshot(root, archive, assets, *, hash_files=False):
    files = archive["members"] | assets
    for name in directories(files):
        directory_id(root / name)
    if set((root / "libs").iterdir()) != {root / name for name in files if name.startswith("libs/")}:
        raise ValueError("Unexpected contents in the Kokoro library directory")
    recorded = {}
    for name, entry in files.items():
        path = root / name
        info = path.lstat()
        if "link" in entry:
            valid = stat.S_ISLNK(info.st_mode) and os.readlink(path) == entry["link"]
        else:
            valid = stat.S_ISREG(info.st_mode) and info.st_size == entry["size"]
            if valid and hash_files:
                valid = verify_bytes(path, entry)
        if not valid or info.st_uid != os.getuid():
            raise ValueError(f"Kokoro file failed verification: {name}")
        recorded[name] = file_id(info)
    return {"archive": archive["sha256"], "files": recorded,
            "assets": {name: entry["sha256"] for name, entry in assets.items()}}


def installed_generation(root, *, hash_files=False):
    directory_id(root)
    archive, assets = specifications()
    expected = snapshot(root, archive, assets, hash_files=hash_files)
    descriptor = os.open(root / STAMP, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as stamp:
        info = os.fstat(stamp.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > 65536:
            raise ValueError("Unsafe Kokoro verification stamp")
        if json.load(stamp) != expected:
            raise ValueError("Kokoro files changed since setup verified them")
    return hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()


def is_installed(root):
    try:
        installed_generation(root)
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False
