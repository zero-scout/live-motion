"""Package one seamless MP4 as a silent Android Motion Photo and verify the embedded clip."""
import argparse
import hashlib
import json
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2

HEADER=b'http://ns.adobe.com/xap/1.0/\x00'


def decoded_seam(path: Path, frames: int) -> dict:
    """Re-check the two sides of the actual encoded boundary in display order."""
    cap = cv2.VideoCapture(str(path))
    edge = {}
    try:
        for i in range(frames):
            if not cap.grab():
                raise RuntimeError(f"Missing frame {i} in {path}")
            if i in (0, 1, frames - 2, frames - 1):
                ok, im = cap.retrieve()
                if not ok:
                    raise RuntimeError(f"Unreadable frame {i} in {path}")
                edge[i] = im
        if cap.grab():
            raise RuntimeError(f"Extra frames after {frames} in {path}")
    finally:
        cap.release()

    def delta(i, j):
        return float(cv2.absdiff(edge[i], edge[j]).mean())

    seam = delta(frames - 1, 0)
    ref = (delta(0, 1) + delta(frames - 2, frames - 1)) * .5
    ratio = seam / max(ref, 1e-6)
    return {"seam_diff": round(seam, 4), "local_neighbor_diff": round(ref, 4),
            "local_seam_ratio": round(ratio, 5), "pass": .8 <= ratio <= 1.2}


def pack(cover, data):
    n = len(data)
    xml=f"""<x:xmpmeta xmlns:x="adobe:ns:meta/">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:GCamera="http://ns.google.com/photos/1.0/camera/"
 xmlns:Container="http://ns.google.com/photos/1.0/container/" xmlns:Item="http://ns.google.com/photos/1.0/container/item/"
 xmlns:MiCamera="http://ns.xiaomi.com/photos/1.0/camera/"
 GCamera:MotionPhoto="1" GCamera:MotionPhotoVersion="1" GCamera:MotionPhotoPresentationTimestampUs="0"
 GCamera:MicroVideo="1" GCamera:MicroVideoVersion="1" GCamera:MicroVideoOffset="{n}" GCamera:MicroVideoPresentationTimestampUs="0"
 MiCamera:XMPMeta="&lt;?xml version='1.0' encoding='UTF-8' standalone='yes' ?&gt;">
<Container:Directory><rdf:Seq>
<rdf:li rdf:parseType="Resource"><Container:Item Item:Mime="image/jpeg" Item:Semantic="Primary" Item:Length="0" Item:Padding="0"/></rdf:li>
<rdf:li rdf:parseType="Resource"><Container:Item Item:Mime="video/mp4" Item:Semantic="MotionPhoto" Item:Length="{n}"/></rdf:li>
</rdf:Seq></Container:Directory>
</rdf:Description></rdf:RDF></x:xmpmeta>"""
    xmp = HEADER + xml.encode()
    return cover[:2] + b"\xff\xe1" + struct.pack(">H", len(xmp)+2) + xmp + cover[2:] + data


def read_video(raw):
    """Read this exporter's APP1 directory and cross-check the legacy EOF offset."""
    if raw[:4] != b"\xff\xd8\xff\xe1" or not raw[6:].startswith(HEADER):
        raise ValueError("Expected JPEG with Motion Photo XMP")
    end = 4 + int.from_bytes(raw[4:6], "big")
    try:
        tree = ET.fromstring(raw[6+len(HEADER):end])
    except ET.ParseError as err:
        raise ValueError("Invalid XMP") from err
    desc = tree.find(".//{*}Description")
    items = tree.findall(".//{*}Item")
    item = "{http://ns.google.com/photos/1.0/container/item/}"
    camera = "{http://ns.google.com/photos/1.0/camera/}"
    if desc is None or [x.get(item+"Semantic") for x in items] != ["Primary", "MotionPhoto"]:
        raise ValueError("Invalid image/video directory")
    n = int(items[1].get(item+"Length", "0"))
    if n < 8 or desc.get(camera+"MicroVideoOffset") != str(n):
        raise ValueError("Mismatched video length")
    if raw[-n-2:-n] != b"\xff\xd9" or raw[-n:][4:8] != b"ftyp":
        raise ValueError("Invalid JPEG/MP4 boundary")
    return raw[-n:]


def export_photo(source: Path, folder: Path) -> dict:
    source, folder = Path(source), Path(folder)
    cap = cv2.VideoCapture(str(source))
    try:
        if not cap.isOpened():
            raise ValueError(f"Cannot open {source}")
        w, h = (int(cap.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
    finally:
        cap.release()
    if source.stem.endswith("_3x") or abs(fps-60) > .01 or not 120 <= frames <= 180:
        raise ValueError("This preset expects a single 2–3 s loop at 60 fps, not the preview.")
    scale = min(1., 768/max(w, h))
    width, height = (max(2, round(v*scale/2)*2) for v in (w, h))
    folder.mkdir(parents=True, exist_ok=True)
    stem = source.stem
    if stem == "live_loop":
        stem = source.parent.parent.name if source.parent.name == "output" else source.parent.name
    name = "MVIMG_" + stem.replace(" ", "_") + "_MP.jpg"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        clip = tmp / "small.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(source),
                        "-vf", f"scale={width}:{height}:flags=lanczos", "-an", "-c:v", "libx264",
                        "-qp", "22", "-g", "1", "-preset", "fast", "-threads", "6",
                        "-movflags", "+faststart", "-pix_fmt", "yuv420p", str(clip)], check=True)
        cap = cv2.VideoCapture(str(clip))
        try:
            ok, first = cap.read()
            if not ok or first.shape[:2] != (height,width) or abs(cap.get(cv2.CAP_PROP_FPS)-60) > .01:
                raise ValueError("Unexpected cover dimensions or frame rate")
        finally:
            cap.release()
        ok, encoded = cv2.imencode(".jpg", first, [cv2.IMWRITE_JPEG_QUALITY, 96])
        if not ok:
            raise ValueError("Could not encode cover")
        jpg = tmp / name
        data = clip.read_bytes()
        jpg.write_bytes(pack(encoded.tobytes(), data))
        raw = jpg.read_bytes()
        if read_video(raw) != data:
            raise ValueError("Embedded video changed during packaging")
        seam = decoded_seam(clip, frames)
        if not seam["pass"]:
            raise ValueError(f"Mobile encode seam failed: {seam['local_seam_ratio']}. Keep the master MP4.")
        archive = jpg.with_suffix(".zip")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as bundle:
            bundle.write(jpg, jpg.name)
        info = dict(file=jpg.name, zip=archive.name, sha256=hashlib.sha256(raw).hexdigest(),
                    bytes=len(raw), size=[width,height], fps=60, frames=frames,
                    round_trip=True, seam=seam)
        jpg.replace(folder / jpg.name)
        archive.replace(folder / archive.name)
    (folder / "motion_photo_audit.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[motion photo] {folder / name} | {len(raw)} bytes | seam={seam['local_seam_ratio']}")
    return info


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mp4", type=Path)
    cli.add_argument("--output-dir", type=Path)
    args = cli.parse_args()
    export_photo(args.mp4, args.output_dir or args.mp4.parent)
