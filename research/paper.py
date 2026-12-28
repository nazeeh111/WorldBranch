"""Pack the two-source paper, compile the exact bundle, reject missing references and overflows."""

import argparse
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .figures import generate

ROOT = Path(__file__).resolve().parents[1]
EPOCH = int(datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc).timestamp())


def build(temp, out, strict=True):
    src = ROOT / "manuscripts"
    if generate() != (src / "figures.tex").read_text():
        raise ValueError("figure source is stale")
    temp.mkdir(parents=True, exist_ok=False)
    out.mkdir(parents=True, exist_ok=True)
    (out / "pdf").mkdir(exist_ok=True)
    bundle = temp / "claims-arxiv.zip"
    with ZipFile(bundle, "x") as z:
        for name in ("claims.tex", "figures.tex"):
            item = ZipInfo(name, (2026, 12, 28, 0, 0, 0))
            item.external_attr = 0o100644 << 16
            item.compress_type = ZIP_DEFLATED
            raw = (src / name).read_bytes()
            if b"/Users/" in raw:
                raise ValueError("local file reference")
            z.writestr(item, raw)
    stage = temp / "extracted"
    with ZipFile(bundle) as z:
        if z.testzip() or sorted(z.namelist()) != ["claims.tex", "figures.tex"]:
            raise ValueError("unexpected source archive")
        z.extractall(stage)
    env = dict(os.environ, SOURCE_DATE_EPOCH=str(EPOCH), FORCE_SOURCE_DATE="1", TZ="UTC")
    for run in (1, 2):
        proc = subprocess.run(
            [
                os.getenv("PDFLATEX", "pdflatex"),
                "-interaction=nonstopmode",
                "-no-shell-escape",
                "-halt-on-error",
                "claims.tex",
            ],
            cwd=stage,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        (temp / f"pass-{run}.log").write_bytes(proc.stdout)
        if proc.returncode:
            print(proc.stdout.decode(errors="replace")[-2000:])
            raise RuntimeError(f"pdfLaTeX failed on pass {run}")
    log = (stage / "claims.log").read_text(errors="replace")
    flags = [
        line
        for line in log.splitlines()
        if re.search(
            r"Overfull|Missing character|undefined|multiply defined|Rerun to get|LaTeX Warning|Package hyperref Warning|Underfull",
            line,
        )
    ]
    print("\n".join(flags) if flags else "No box, glyph, reference or citation warnings.")
    if strict and any(not line.startswith("Underfull") for line in flags):
        raise ValueError("inspect flagged lines in log")
    target = out / "pdf" / "claims.pdf"
    target.write_bytes((stage / "claims.pdf").read_bytes())
    (out / bundle.name).write_bytes(bundle.read_bytes())
    print(re.search(r"Output written on [^\n]+", log)[0])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", type=Path, default=ROOT / "build" / "article")
    ap.add_argument("--out", type=Path, default=ROOT / "output")
    ap.add_argument("--draft", action="store_true")
    args = ap.parse_args()
    build(args.work, args.out, not args.draft)
