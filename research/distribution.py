"""Verify a dependency-free wheel against public checkout files and the wheel RECORD."""

import argparse
import base64
import csv
import io
from configparser import ConfigParser
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from worldbranch import __version__

ROOT = Path(__file__).resolve().parents[1]


def verify(wheel):
    name = f"worldbranch-{__version__}"
    prefix = name + ".dist-info/"
    if wheel.name != name + "-py3-none-any.whl":
        raise ValueError("unexpected wheel filename")
    package = ROOT / "worldbranch"
    paths = {
        p.relative_to(ROOT).as_posix(): p
        for g in (
            "*.py",
            "data/*.json",
            "data/*.csv",
            "static/*.js",
            "static/*.css",
            "static/*.html",
            "static/*.svg",
            "static/type/*.woff2",
            "static/type/LICENSE.txt",
        )
        for p in package.glob(g)
        if p.is_file() and not p.name.startswith(".")
    }
    paths[prefix + "licenses/LICENSE"] = ROOT / "LICENSE"
    extras = {prefix + k for k in ("WHEEL", "RECORD", "METADATA", "entry_points.txt")}
    expected = set(paths) | extras
    with ZipFile(wheel) as z:
        files = [i.filename for i in z.infolist() if not i.is_dir()]
        if set(files) != expected or len(files) != len(expected) or z.testzip():
            raise ValueError(("unexpected or missing wheel files", set(files) ^ expected))
        for key, local in paths.items():
            if local.read_bytes() != z.read(key):
                raise ValueError("file differs: " + key)
        meta = BytesParser().parsebytes(z.read(prefix + "METADATA"))
        if (meta["Name"], meta["Version"], meta["License-Expression"]) != (
            "worldbranch",
            __version__,
            "AGPL-3.0-only",
        ):
            raise ValueError("wheel identity changed")
        if any("extra ==" not in r for r in meta.get_all("Requires-Dist", [])):
            raise ValueError("unexpected runtime dependency")
        if meta.get_all("Requires-Python") != [">=3.11"]:
            raise ValueError("wrong interpreter requirement")
        config = ConfigParser(interpolation=None)
        config.optionxform = str
        config.read_string(z.read(prefix + "entry_points.txt").decode())
        if (
            config.defaults()
            or config.sections() != ["console_scripts"]
            or dict(config["console_scripts"]) != {"worldbranch": "worldbranch.cli:main"}
        ):
            raise ValueError("wrong console command")
        seen = set()
        for key, h, n in csv.reader(io.StringIO(z.read(prefix + "RECORD").decode())):
            if key in seen:
                raise ValueError("duplicate wheel receipt")
            seen.add(key)
            if key == prefix + "RECORD" and not h and not n:
                continue
            payload = z.read(key)
            recorded = base64.urlsafe_b64encode(sha256(payload).digest()).decode().rstrip("=")
            if "sha256=" + recorded != h or str(len(payload)) != n:
                raise ValueError("wheel digest mismatch: " + key)
        if seen != expected:
            raise ValueError("incomplete receipt")
    print(sha256(wheel.read_bytes()).hexdigest(), wheel.name, len(files), "verified members")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    verify(parser.parse_args().wheel)
