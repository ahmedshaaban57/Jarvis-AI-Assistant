"""Docling conversion in a local child process, with a tiny setup smoke check."""

from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory


def pdf_bytes(text="Local lecture reader check"):
    """A one-page, text-layer PDF for setup and the tests."""
    words = text.encode("ascii").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    stream = b"BT /F1 12 Tf 30 120 Td (" + words + b") Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(b"xref\n0 6\n0000000000 65535 f \n")
    pdf.extend("".join(f"{off:010d} 00000 n \n" for off in offsets).encode())
    pdf.extend(f"trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(pdf)


def _image_only_pages(path):
    try:
        from pypdf import PdfReader
        return [n for n, page in enumerate(PdfReader(path).pages, 1) if not (page.extract_text() or "").strip()]
    except Exception:  # the main conversion can still process text with OCR off
        return []


def _ocr_options(artifacts):
    from docling.datamodel.pipeline_options import EasyOcrOptions

    for model in artifacts.rglob("craft_mlt_25k.pth"):
        folder = model.parent
        if (folder / "arabic.pth").is_file():
            return EasyOcrOptions(lang=["ar", "en"], model_storage_directory=str(folder), download_enabled=False)
        if (folder / "english_g2.pth").is_file():
            return EasyOcrOptions(lang=["en"], model_storage_directory=str(folder), download_enabled=False)
    return None


def convert(path, artifacts):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    ext = path.suffix.lower()
    if ext != ".pdf":
        document = DocumentConverter().convert(path).document
        if ext == ".pptx":
            return [(f"slide {i}", document.export_to_markdown(page_no=i)) for i in sorted(document.pages)]
        loc = "Word document" if ext == ".docx" else "workbook"
        return [(loc, document.export_to_markdown())]

    def converter(ocr=None):
        options = PdfPipelineOptions(artifacts_path=artifacts, do_ocr=ocr is not None, enable_remote_services=False)
        if ocr is not None:
            options.ocr_options = ocr
        return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})

    document = converter().convert(path).document
    pages = {i: document.export_to_markdown(page_no=i) for i in sorted(document.pages)}
    blank = _image_only_pages(path)
    ocr = _ocr_options(artifacts) if blank else None
    if ocr is not None:
        reader = converter(ocr)
        for page in blank:
            doc = reader.convert(path, page_range=(page, page)).document
            text = doc.export_to_markdown()
            if text.strip():
                pages[page] = text
    if not pages:
        return [("document", document.export_to_markdown())]
    return [(f"p.{i}", text) for i, text in sorted(pages.items())]


def _disable_network():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_XET="1",
                      HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1")

    class OfflineSocket(socket.socket):
        def connect(self, address):
            raise OSError("Network disabled during local lecture conversion")

        def connect_ex(self, address):
            raise OSError("Network disabled during local lecture conversion")

    socket.socket = OfflineSocket


def _size(path):
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())


def main(argv):
    artifacts = Path(argv[0]).resolve()
    if argv[1] == "--size":
        print(_size(artifacts))
        return
    _disable_network()
    if argv[1] == "--smoke":
        before = int(argv[2]) if len(argv) > 2 else 0
        print(f"Model files added {(max(0, _size(artifacts) - before)) / 1_000_000:.1f} MB", flush=True)
        with TemporaryDirectory() as tmp:
            sample = Path(tmp) / "reader-check.pdf"
            sample.write_bytes(pdf_bytes())
            with redirect_stdout(sys.stderr):
                pages = convert(sample, artifacts)
            if not any("Local lecture reader check" in value for _, value in pages):
                raise RuntimeError("Docling did not read the expected PDF text")
        print("Docling ready")
        return
    path = Path(argv[1])
    with redirect_stdout(sys.stderr):
        result = [(loc, text) for loc, text in convert(path, artifacts) if text.strip()]
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main(sys.argv[1:])
