"""Render one native editable slide. Check its package and exported image objects."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("pptx", type=Path)
parser.add_argument("--vector", action="store_true", help="Reject slide pictures and raster PDF objects")
parser.add_argument("--replace", action="store_true", help="Update previous PDF and PNG exports")
args = parser.parse_args()
src = args.pptx.resolve(strict=True)
if src.suffix.lower() != ".pptx":
    parser.error("Expected a .pptx file")
pdf = src.with_suffix(".pdf")
png = src.with_name(src.stem + "-preview.png")
for path in (pdf, png):
    if path.exists() and not args.replace:
        parser.error(f"Already exists: {path}")
with zipfile.ZipFile(src) as package:
    if package.testzip():
        parser.error("Damaged PPTX archive")
    slides = [n for n in package.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
    if len(slides) != 1:
        parser.error("Expected one slide per figure")
    root = ET.fromstring(package.read(slides[0]))
    labels = root.findall(".//{*}t")
    pictures = root.findall(".//{*}pic")
    if not labels or not root.findall(".//{*}sp"):
        parser.error("No editable labels or native shapes found")
    if args.vector and pictures:
        parser.error("Picture objects found in native-shape mode")
    print(len(labels), "text runs,", len(pictures), "pictures")
office = shutil.which("soffice") or shutil.which("libreoffice")
if not office or not all(shutil.which(cmd) for cmd in ("pdfimages", "pdftoppm")):
    parser.error("Install LibreOffice and Poppler utilities")
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    subprocess.run([office, "-env:UserInstallation="+(base/"profile").as_uri(), "--headless",
                    "--convert-to", "pdf", "--outdir", tmp, str(src)], check=True, timeout=120)
    result = base/pdf.name
    images = subprocess.check_output(["pdfimages", "-list", result], text=True)
    rows = [r for r in images.splitlines() if r.split() and r.split()[0].isdigit()]
    if args.vector and rows:
        parser.error("Raster images found in exported PDF")
    subprocess.run(["pdftoppm", "-singlefile", "-scale-to", "1500", "-png",
                    result, base/"preview"], check=True)
    shutil.copyfile(result, pdf)
    shutil.copyfile(base/"preview.png", png)
    print(len(rows), "PDF image objects", pdf, png)
