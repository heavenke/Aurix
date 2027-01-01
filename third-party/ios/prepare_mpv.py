"""Prepare a local, pinned MPVKit package for the arm64 device target.

Route the FFmpeg VT session imports and only the MPV video decoder calls
to our adapters in verified MPVKit 1.1.1 static archive members
before linking. Keep the upstream download and all system symbols untouched.
"""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import struct
import shutil
import subprocess

REV = "a92e5605ec66108cb9d11ec8e5d9165feba0b255"
SOURCE_URL = "https://codeload.github.com/mpvkit/MPVKit/zip/" + REV
SOURCE_SHA = "48d2bccf6e589c8fb54b6f8324d53bf204330600b768321cf21f4218516903e6"
CODEC_URL = "https://github.com/mpvkit/MPVKit/releases/download/1.1.1/Libavcodec.xcframework.zip"
CODEC_SHA = "e597b100ea857e45dacad62672009a6370b0964ce1c39d0af79863708934b985"
OBJECT_SHA = "2e45957cf7baf1460955e62343b99679e843cd59f026913527ab02cec9e7c513"
IMPORTS = {
    b"_VTDecompressionSessionDecodeFrame": b"_AuroraVTDecodeFrame",
    b"_VTDecompressionSessionCreate": b"_AuroraVTSessionCreate",
    b"_VTDecompressionSessionWaitForAsynchronousFrames": b"_AuroraVTWaitFrames",
    b"_VTDecompressionSessionInvalidate": b"_AuroraVTInvalidate",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fetch(directory, filename, url, expected):
    path = directory / filename
    if not path.is_file() or sha256(path.read_bytes()).hexdigest() != expected:
        subprocess.run(["curl", "-fLsS", "--retry", "4", "--retry-connrefused", "-o", str(path), url], check=True)
    require(sha256(path.read_bytes()).hexdigest() == expected, "Checksum mismatch for " + filename)
    return path


VIDEO_IMPORTS = {
    b"_avcodec_open2": b"_AuroraAVOpen",
    b"_avcodec_send_packet": b"_AuroraSendPacket",
    b"_avcodec_receive_frame": b"_AuroraVideoReceive",
    b"_avcodec_free_context": b"_AuroraVideoFree",
    b"_avcodec_flush_buffers": b"_AuroraVideoFlush",
}
VIDEO_SHA = "716fc90cbb705444df4fcc65afd15bcb12c2786440c50ff76a256d773b1f6f0c"
MPV_SHA = "260b538f948e077afc1516b44ae3a4849651ceb4ee501392c54108b748398305"
UTIL_SHA = "116a9a04bd6b5ff806bf81bfbf9522d9574a22fe734f79b9091afc1ae3c41e36"


def redirect(blob, member=b"videotoolbox.o", digest=OBJECT_SHA, mapping=IMPORTS):
    # Fail closed on any change in the library, architecture, object or symbol.
    magic, count, cpu, _, offset, size = struct.unpack_from(">6I", blob)
    require((magic, count, cpu) == (0xcafebabe, 1, 0x100000c), "Expected only arm64")
    end = offset + size
    require(end <= len(blob) and blob[offset:offset+8] == b"!<arch>\n", "Expected static archive")
    pos = offset + 8
    found = []
    while pos < end:
        header = blob[pos:pos+60]
        require(header[58:] == b"\x60\n", "Bad archive member")
        length = int(header[48:58])
        pos += 60
        require(length > 0 and pos + length <= end, "Invalid member size")
        if header.startswith(b"#1/"):
            n = int(header[3:16])
            if blob[pos:pos+n].rstrip(b"\0") == member:
                found.append((pos+n, pos+length))
        pos += length + length % 2
    require(len(found) == 1, "Expected one videotoolbox.o")
    start, stop = found[0]
    obj = blob[start:stop]
    require(sha256(obj).hexdigest() == digest, "Unexpected decoder object")
    magic, cpu, _, filetype, commands = struct.unpack_from("<5I", obj)
    require((magic,cpu,filetype) == (0xfeedfacf,0x100000c,1), "Not an arm64 object")
    cursor = 32
    imports = {}
    for _ in range(commands):
        command, length = struct.unpack_from("<II",obj,cursor)
        if command == 2:  # LC_SYMTAB
            sym, total, strings, strsize = struct.unpack_from("<4I",obj,cursor+8)
            for i in range(total):
                name, flags = struct.unpack_from("<IB",obj,sym+i*16)
                at = strings+name
                require(name<strsize, "Invalid symbol table")
                old = obj[at:obj.index(b"\0",at,strings+strsize)]
                require(old not in mapping.values(), "Adapter already linked")
                if old in mapping:
                    require(flags==1 and old not in imports, "Expected a single undefined external")
                    imports[old] = start+at
        cursor += length
    require(imports.keys()==mapping.keys(), "Decoder import missing")
    # Keep all symbol indices, section offsets and instructions intact.
    output = bytearray(blob)
    for old,new in mapping.items():
        at = imports[old]
        require(len(new)<=len(old), "Adapter name too long")
        output[at:at+len(old)] = new.ljust(len(old),b"\0")
        require(old not in output[start:start+len(obj)] and output.count(new)==1, "Invalid adapter input")
    return bytes(output)


def prepare(work):
    work.mkdir(parents=True,exist_ok=True)
    src = fetch(work, "src.zip", SOURCE_URL, SOURCE_SHA)
    codec = fetch(work, "Libavcodec.xcframework.zip", CODEC_URL, CODEC_SHA)
    package = work/"MPVKit"
    package.mkdir(exist_ok=True)
    with ZipFile(src) as source:
        prefix = "MPVKit-"+REV+"/"
        for name in source.namelist():
            rel = name[len(prefix):]
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            if rel in ("Package.swift","LICENSE") or rel.startswith(("Sources/_FFmpeg","Sources/_MPVKit")):
                target = package/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(source.read(name))
    with ZipFile(codec) as archive:
        archive.extractall(package)
    library = package/"Libavcodec.xcframework/ios-arm64/Libavcodec.framework/Libavcodec"
    library.write_bytes(redirect(library.read_bytes()))
    manifest = package/"Package.swift"
    text = manifest.read_text(encoding="utf8")
    remote = 'url: "'+CODEC_URL+'",\n            checksum: "'+CODEC_SHA+'"'
    require(text.count(remote)==1,"MPVKit manifest changed")
    text = text.replace(remote,'path: "Libavcodec.xcframework"')
    for name, checksum in (("Libmpv",MPV_SHA),("Libavutil",UTIL_SHA)):
        url=CODEC_URL.replace("Libavcodec",name)
        binary=fetch(work,name+".xcframework.zip",url,checksum)
        remote='url: "'+url+'",\n            checksum: "'+checksum+'"'
        require(text.count(remote)==1,"Unexpected MPVKit package declaration for "+name)
        text=text.replace(remote,'path: "'+name+'.xcframework"')
        with ZipFile(binary) as archive:
            archive.extractall(package)
    video=package/"Libmpv.xcframework/ios-arm64/Libmpv.framework/Libmpv"
    video.write_bytes(redirect(video.read_bytes(),b"video_decode_vd_lavc.c.o",VIDEO_SHA,VIDEO_IMPORTS))
    for lib in ("Libavutil","Libavcodec"):
        headers=package/(lib+".xcframework")/"ios-arm64"/(lib+".framework")/"Headers"
        shutil.copytree(headers,work/"av-headers"/lib.lower(),dirs_exist_ok=True)
    manifest.write_text(text,encoding="utf8")
    print("Verified MPVKit 1.1.1 and FFmpeg arm64 VideoToolbox adapter input")


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parent/"VendorBuild")
