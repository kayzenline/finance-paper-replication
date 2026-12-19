"""Package a committed revision, never the working directory. Python 3.12 + Git."""
import argparse
import hashlib
import io
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
from time import gmtime
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "report.pdf": "output/pdf/图1与表1_复现报告.pdf",
    "results.xlsx": "output/图1与表1_数据与核算.xlsx",
    "parameters.html": "output/图1与表1_参数对照.html",
}
GUIDE = "00_先读我.md"
COMMON = [
    "verify.py", "reestimate.R", "docs/复现步骤与参数.md", "docs/数据来源与核验.md",
]
BASE = [
    "README.md", GUIDE, "run.py", "重跑复现.command", "requirements.txt",
    "requirements-lock.txt", "requirements-fetch.txt", "tools/build_release.py",
    "data/README.md", "data/SHA256SUMS", "docs/README.md", "docs/发布包校验.md",
    "src/README.md", "tests/README.md", "output/README.md", *ASSETS.values(), *COMMON,
]
PATTERNS = [
    "src/*.py", "src/*.mjs", "src/*.html", "tests/*.py",
    "output/figures/*.png", "output/figures/*.svg", "output/tables/*.csv",
    "output/tables/*.parquet", "output/tables/*.tex", "output/tables/*.json",
    "output/diagnostics/*.csv", "output/diagnostics/*.csv.gz", "output/diagnostics/*.json",
]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest(items):
    return "".join(f"{digest(items[k])}  {k}\n" for k in sorted(items)).encode()


def read_commit(commit):
    inputs = {}
    for line in git("show", commit + ":data/SHA256SUMS").decode().splitlines():
        sha, path = line.split("  ", 1)
        if not re.fullmatch(r"data/(sources|reference)/[\w.-]+\.(csv|parquet|json)", path):
            raise ValueError(f"Unexpected input path: {path}")
        inputs[path] = sha
    paths = set(BASE) | set(inputs)
    for raw in git("ls-tree", "-r", "--name-only", "-z", commit).split(b"\0"):
        if not raw:
            continue
        name = raw.decode()
        p = PurePosixPath(name)
        if any(p.match(pat) and len(p.parts) == len(PurePosixPath(pat).parts)
               for pat in PATTERNS) and not p.name.startswith("."):
            paths.add(name)
    data = {}
    archive = git("archive", "--format=tar", commit, "--", *sorted(paths))
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tf:
        for obj in tf:
            if obj.isdir():
                continue
            if not obj.isfile() or obj.name not in paths or not obj.size:
                raise ValueError(f"Unexpected archive entry: {obj.name}")
            data[obj.name] = tf.extractfile(obj).read()
    if set(data) != paths or len(inputs) != 19:
        raise ValueError("Incomplete source tree or input manifest")
    for name, sha in inputs.items():
        if digest(data[name]) != sha:
            raise ValueError(f"Input checksum mismatch: {name}")
    return data


def make_zip(path, prefix, files, stamp):
    files = {**files, "MANIFEST.sha256": manifest(files)}
    temp = path.with_suffix(".part")
    with zipfile.ZipFile(temp, "w") as out:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(prefix + "/" + name, stamp)
            info.create_system = 3
            mode = 0o100755 if name.endswith(".command") else 0o100644
            info.external_attr = mode << 16
            out.writestr(info, content, zipfile.ZIP_DEFLATED, compresslevel=6)
    with zipfile.ZipFile(temp) as check:
        if len(check.infolist()) != len(files):
            raise ValueError("Mismatched ZIP entry count")
        for name, content in files.items():
            if check.read(prefix + "/" + name) != content:
                raise ValueError(f"ZIP verification failed: {name}")
    temp.replace(path)
    print(f"{path.name}   {len(files)} files   {path.stat().st_size / 2**20:.2f} MiB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="release tag, e.g. v1.0.0")
    parser.add_argument("--ref", help="commit to use before the release tag exists")
    args = parser.parse_args()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.version):
        parser.error("version must be a vX.Y.Z tag")
    commit = git("rev-parse", "--verify", "--end-of-options",
                 (args.ref or args.version) + "^{commit}").decode().strip()
    stamp = gmtime(int(git("show", "-s", "--format=%ct", commit)))[:6]
    print("Source commit", commit)
    files = read_commit(commit)
    results = {p: b for p, b in files.items() if p.startswith("output/") or p in COMMON}
    results["README.md"] = files[GUIDE]
    dest = ROOT / "outputs" / "release" / args.version
    dest.mkdir(parents=True, exist_ok=True)
    published = []
    for label, subset in (("replication", files), ("results", results)):
        prefix = "finance-paper-" + label
        path = dest / f"{prefix}-{args.version}.zip"
        make_zip(path, prefix, subset, stamp)
        published.append(path)
    for filename, source in ASSETS.items():
        path = dest / filename
        path.write_bytes(files[source])
        published.append(path)
    sums = manifest({p.name: p.read_bytes() for p in published})
    (dest / "SHA256SUMS").write_bytes(sums)
    print(sums.decode(), end="")


if __name__ == "__main__":
    main()
