"""Prepare page-indexed paper text, reusing the result across retries."""
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def source_digest(pdf):
    digest = hashlib.sha256()
    with pdf.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def native_pages(pdf):
    if shutil.which("pdftotext"):
        data = subprocess.check_output(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"])
        pages = data.decode("utf-8").split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        return pages
    from pypdf import PdfReader
    return [page.extract_text() or "" for page in PdfReader(str(pdf)).pages]


def readable(text):
    return sum(c.isalnum() for c in text) >= 40 and text.count("\ufffd") < len(text) * 0.02


def ocr_page(pdf, number, folder, language):
    image = str(folder / "page")
    subprocess.run(["pdftoppm", "-f", str(number), "-l", str(number), "-singlefile",
                    "-r", "200", "-png", str(pdf), image], check=True)
    cli = ["tesseract"] if shutil.which("tesseract") else ["conda", "run", "-n", "env_tesseract", "tesseract"]
    subprocess.run(cli + [image + ".png", image, "-l", language], check=True)
    return Path(image + ".txt").read_text(encoding="utf-8")


def prepare(pdf, workdir, language):
    fingerprint = source_digest(pdf)
    settings = hashlib.sha256(("page-text-v1:200:" + language).encode()).hexdigest()[:12]
    cache = workdir / ".tmp" / "batch_ocr"
    cache.mkdir(parents=True, exist_ok=True)
    dest = cache / (fingerprint + "-" + settings + ".txt")
    if dest.is_file() and dest.stat().st_size > 0:
        return fingerprint, dest
    pages = native_pages(pdf)
    with tempfile.TemporaryDirectory(dir=str(cache)) as scratch:
        folder = Path(scratch)
        for index, page in enumerate(pages):
            if not readable(page):
                recognized = ocr_page(pdf, index + 1, folder, language)
                if sum(c.isalnum() for c in recognized) >= sum(c.isalnum() for c in page):
                    pages[index] = recognized
        if not any(readable(page) for page in pages):
            raise ValueError("OCR_FAILED: no usable source text")
        complete = folder / "indexed.txt"
        with complete.open("w", encoding="utf-8") as stream:
            for number, page in enumerate(pages, 1):
                stream.write("[Page {}]\n{}\n\n".format(number, page.strip()))
        os.replace(str(complete), str(dest))
    return fingerprint, dest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdf", type=Path)
    cli.add_argument("workdir", type=Path)
    cli.add_argument("--language", default="eng")
    args = cli.parse_args()
    digest, path = prepare(args.pdf.resolve(), args.workdir.resolve(), args.language)
    print(digest)
    print(path)
