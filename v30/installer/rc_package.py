"""Recover the reviewed map from QA1, then bind this candidate to its exact build."""

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from qa_national_pin import verify_map
from verify_install_manifest import validate_manifest
from verify_signed_manifest import verified_map_pin

MAP = "b75518fdbf161055dcbe747eba03e793ba7822967762fb8cfa35622b4bf316b6"
ARCHIVE = "3ec80d4453ec773bd84c6972d83679a261208ab149df40a864ba17ff20035fd5"
BOARD = "lilygo-t-deck-plus"
NAME = "V30-PRO-RC1"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def prepare(source, target):
    check(source.stat().st_size == 4031869, "QA1 size")
    check(digest(source.read_bytes()) == ARCHIVE, "QA1 digest")
    target.mkdir()
    with zipfile.ZipFile(source) as bundle:
        for name in ("map.bin", "coverage.json", "provenance.json", "manifest.json"):
            (target / name).write_bytes(bundle.read(name))
    items = json.loads((target / "manifest.json").read_bytes())["artifacts"]
    part = next(i for i in items if i["kind"] == "map")
    image = (target / "map.bin").read_bytes()
    check(digest(image) == part["sha256"], "QA1 map image")
    (target / "candidate.tiles.bin").write_bytes(image)
    (target / "candidate.meshmap").write_bytes(image[:part["pack_size"]])
    check(verify_map(target) == MAP, "QA1 map provenance")


def package(root, source):
    check(re.fullmatch("[0-9a-f]{40}", source), "source commit")
    manifest = root / "manifest.json"
    data = json.loads(manifest.read_bytes())
    check(data["board"] == BOARD and data["production"] is False, "candidate only")
    app = (root / "app0.bin").read_bytes()
    check(MAP.encode() in app, "no map pin in firmware")
    check(b"V30 PRO RC1" in app, "RC1 label missing")
    data.update(version=NAME, source_commit=source, map_sha256=MAP,
                physical_flash_tested=False, rf_max=False)
    validate_manifest(data, root)
    payload = (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()
    manifest.write_bytes(payload)

    # Build-specific signature. The website pins this key separately by digest.
    key = Ed25519PrivateKey.generate()
    pub, sig = root / "build.pub", root / "manifest.sig"
    pub.write_bytes(key.public_key().public_bytes_raw())
    sig.write_bytes(key.sign(payload))
    del key
    pin = digest(pub.read_bytes())
    check(verified_map_pin(manifest, sig, pub, pin) == MAP, "signed inventory")
    target = Path(NAME + ".zip")
    names = [entry["path"] for entry in data["artifacts"]]
    names += ["manifest.json", "manifest.sig", "build.pub", "coverage.json", "provenance.json"]
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name in names:
            bundle.write(root / name, name)
    check(target.stat().st_size < 4450000, "web download size")
    with zipfile.ZipFile(target) as bundle:
        check(bundle.testzip() is None, "archive verification")
    info = dict(version=NAME, source=source, size=target.stat().st_size,
                sha256=digest(target.read_bytes()), build_key_sha256=pin,
                manifest_sha256=digest(payload), parts=data["artifacts"])
    print("V30_PIN " + json.dumps(info, separators=(",", ":")))
    Path("V30-PRO-RC1.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "map":
        prepare(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 4 and sys.argv[1] == "package":
        package(Path(sys.argv[2]), sys.argv[3])
    else:
        raise SystemExit("use map ZIP FOLDER or package FOLDER SHA")
