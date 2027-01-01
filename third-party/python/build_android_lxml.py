#!/usr/bin/env python3
"""Build Chaquopy-compatible lxml wheels for CPython 3.11, Android API 21.

Use the NDK LLVM bin directory and the Chaquopy 3.11.6-0 target directory
from Gradle's module cache. Write generated wheels to app/python-wheels.
"""

import argparse
import base64
import csv
import hashlib
import io
import os
from pathlib import Path
import subprocess
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


SOURCES = (
    ("libxml2-2.15.4.tar.xz", "https://download.gnome.org/sources/libxml2/2.15/libxml2-2.15.4.tar.xz",
     "98087fd181d9070724f3fbc65c7377db03038eb92bd882374daff44940138821"),
    ("libxslt-1.1.45.tar.xz", "https://download.gnome.org/sources/libxslt/1.1/libxslt-1.1.45.tar.xz",
     "9acfe68419c4d06a45c550321b3212762d92f41465062ca4ea19e632ee5d216e"),
    ("lxml-6.2.1.tar.gz", "https://files.pythonhosted.org/packages/source/l/lxml/lxml-6.2.1.tar.gz",
     "6cb01e7459e7a99d0e446ef323ec4e2c50549407d606756d1ed5f3e0dc82b8c6"),
)
ABIS = {
    "armeabi-v7a": ("arm-linux-androideabi", "armv7a-linux-androideabi21"),
    "arm64-v8a": ("aarch64-linux-android", "aarch64-linux-android21"),
}
PYTHON_TARGET_SHA256 = {
    "armeabi-v7a": "5b5db001126dfcaabd7e8ee40dfbaa4af2f3e52708e4b7b584f5b155c3d96121",
    "arm64-v8a": "29c7ccf2d37b2fe57fa83e80885a5582d7359ed490122d165ed3397db8846740",
}
MODULES = ("etree", "objectify", "builder", "_elementpath", "html/diff", "html/_difflib", "sax")
PACKAGE = "lxml-6.2.1"


def prepare_sources(work):
    downloads = work / "upstream"
    sources = work / "sources"
    downloads.mkdir(parents=True, exist_ok=True)
    sources.mkdir(parents=True, exist_ok=True)
    for name, url, digest in SOURCES:
        archive = downloads / name
        if not archive.exists():
            with urlopen(url, timeout=60) as response:
                archive.write_bytes(response.read())
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Source checksum mismatch: {name}")
        directory = name.split(".tar.", 1)[0]
        if not (sources / directory).exists():
            subprocess.run(["tar", "-xf", str(archive), "-C", str(sources)], check=True)
    return sources


def build_native(work, ndk_bin, targets, abi, jobs):
    host, target = ABIS[abi]
    compiler = ndk_bin / f"{target}-clang"
    sources = prepare_sources(work)
    build = work / "native" / abi
    prefix = build / "prefix"
    python_target = work / "python-target" / abi
    archive_name = f"target-3.11.6-0-{abi}.zip"
    target_archive = next(targets.rglob(archive_name), None)
    if target_archive is None or hashlib.sha256(target_archive.read_bytes()).hexdigest() != PYTHON_TARGET_SHA256[abi]:
        raise ValueError(f"Missing or unexpected Chaquopy target archive: {archive_name}")
    with ZipFile(target_archive) as archive:
        for name in archive.namelist():
            if name.startswith(("include/python3.11/", f"jniLibs/{abi}/")):
                archive.extract(name, python_target)

    env = dict(os.environ, CC=str(compiler), AR=str(ndk_bin / "llvm-ar"),
               RANLIB=str(ndk_bin / "llvm-ranlib"), STRIP=str(ndk_bin / "llvm-strip"),
               CFLAGS="-O2 -fPIC", PKG_CONFIG_LIBDIR=str(prefix / "lib/pkgconfig"))
    for name, options in (
        ("libxml2-2.15.4", ["--without-iconv", "--without-modules", "--without-python", "--with-zlib"]),
        ("libxslt-1.1.45", ["--without-python", "--without-crypto", f"--with-libxml-prefix={prefix}"]),
    ):
        target_dir = build / name
        target_dir.mkdir(parents=True, exist_ok=True)
        with (target_dir / "build.log").open("wb") as log:
            subprocess.run([str(sources / name / "configure"), f"--host={host}", f"--prefix={prefix}",
                            "--disable-shared", "--enable-static", *options],
                           cwd=target_dir, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            subprocess.run(["make", f"-j{jobs}", "install"], cwd=target_dir, env=env,
                           stdout=log, stderr=subprocess.STDOUT, check=True)

    source = sources / PACKAGE / "src/lxml"
    output = build / "modules"
    for module in MODULES:
        result = output / (module + ".so")
        result.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            str(compiler), "-shared", "-O2", "-fPIC", "-fvisibility=hidden", "-ffunction-sections", "-fdata-sections",
            f"-ffile-prefix-map={work}=.", "-DCYTHON_CLINE_IN_TRACEBACK=0",
            f"-I{python_target}/include/python3.11", f"-I{prefix}/include",
            f"-I{prefix}/include/libxml2", f"-I{source}", f"-I{source}/includes", str(source / (module + ".c")),
            *(str(prefix / f"lib/lib{library}.a") for library in ("exslt", "xslt", "xml2")),
            f"-L{python_target}/jniLibs/{abi}", "-lpython3.11", "-lz", "-lm",
            "-Wl,--exclude-libs,ALL", "-Wl,--gc-sections", "-Wl,--no-undefined", "-Wl,-z,max-page-size=16384",
            "-o", str(result),
        ], check=True)
        subprocess.run([str(ndk_bin / "llvm-strip"), "--strip-unneeded", str(result)], check=True)


def package_wheel(work, destination, abi):
    sources = work / "sources"
    source = sources / PACKAGE
    source_package = source / "src/lxml"
    modules = work / "native" / abi / "modules"
    tag = f"cp311-cp311-android_21_{abi.replace('-', '_')}"
    dist_info = f"{PACKAGE}.dist-info"
    files = {}
    for path in source_package.rglob("*"):
        relative = path.relative_to(source_package)
        if path.is_file() and "tests" not in relative.parts and (
            path.suffix in {".py", ".pyx", ".pyi", ".pxd", ".pxi", ".h"} or "resources" in relative.parts
        ):
            files[f"lxml/{relative.as_posix()}"] = path.read_bytes()
    for module in MODULES:
        files[f"lxml/{module}.so"] = (modules / f"{module}.so").read_bytes()
    for name in ("LICENSE.txt", "LICENSES.txt"):
        files[f"{dist_info}/licenses/{name}"] = (source / name).read_bytes()
    for library, version in (("libxml2", "2.15.4"), ("libxslt", "1.1.45")):
        files[f"{dist_info}/licenses/{library}-Copyright"] = (sources / f"{library}-{version}/Copyright").read_bytes()
    files[f"{dist_info}/METADATA"] = (source / "PKG-INFO").read_bytes()
    files[f"{dist_info}/WHEEL"] = (
        f"Wheel-Version: 1.0\nGenerator: AuroraTV Android build\nRoot-Is-Purelib: false\nTag: {tag}\n"
    ).encode("ascii")
    record = io.StringIO()
    writer = csv.writer(record, lineterminator="\n")
    for name, content in sorted(files.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode("ascii")
        writer.writerow([name, f"sha256={digest}", len(content)])
    writer.writerow([f"{dist_info}/RECORD", "", ""])
    files[f"{dist_info}/RECORD"] = record.getvalue().encode("utf-8")

    destination.mkdir(parents=True, exist_ok=True)
    wheel = destination / f"{PACKAGE}-{tag}.whl"
    with ZipFile(wheel, "w") as archive:
        for name, content in sorted(files.items()):
            entry = ZipInfo(name)
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    print(f"{wheel.name}  {hashlib.sha256(wheel.read_bytes()).hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--ndk-bin", required=True, type=Path)
    parser.add_argument("--chaquopy-targets", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    work = args.work.resolve()
    for abi in ABIS:
        build_native(work, args.ndk_bin.resolve(), args.chaquopy_targets.resolve(), abi, args.jobs)
        package_wheel(work, args.output, abi)


if __name__ == "__main__":
    main()
