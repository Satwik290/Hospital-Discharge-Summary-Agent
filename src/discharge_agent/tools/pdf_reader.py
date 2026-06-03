from __future__ import annotations

import os
from pathlib import Path

from discharge_agent.models import DocumentPage, ToolResult, ToolStatus


class PdfReaderTool:
    """Local PDF text extractor with per-document failure reporting."""

    def __init__(self, *, enable_ocr: bool = True, ocr_dpi: int = 200, ocr_max_pages: int = 0) -> None:
        self.enable_ocr = enable_ocr
        self.ocr_dpi = ocr_dpi
        self.ocr_max_pages = ocr_max_pages

    def read_patient_source(self, patient_source: Path, patient_id: str) -> ToolResult:
        pdfs = [patient_source] if patient_source.is_file() and patient_source.suffix.lower() == ".pdf" else sorted(patient_source.glob("*.pdf"))
        if not pdfs:
            return ToolResult(
                status=ToolStatus.FAILED,
                error=f"No PDFs found in {patient_source}",
                data=[],
            )

        pages: list[DocumentPage] = []
        errors: list[str] = []
        for pdf in pdfs:
            try:
                pages.extend(self._read_pdf(pdf, patient_id))
            except Exception as exc:  # Tool boundary: never crash orchestration.
                errors.append(f"{pdf.name}: {exc}")

        if pages:
            return ToolResult(
                status=ToolStatus.OK,
                data={"pages": pages, "errors": errors},
                error="; ".join(errors) if errors else None,
            )
        return ToolResult(status=ToolStatus.FAILED, data={"pages": [], "errors": errors}, error="; ".join(errors))

    def _read_pdf(self, pdf: Path, patient_id: str) -> list[DocumentPage]:
        try:
            from pypdf import PdfReader
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency pypdf. Install with: pip install -e .") from exc

        reader = PdfReader(str(pdf))
        note_type = classify_note_type(pdf.name)
        pages: list[DocumentPage] = []

        fitz_doc = None
        if self.enable_ocr:
            try:
                import fitz
                import pytesseract
                from PIL import Image
                configure_tesseract_executable(pytesseract)
                fitz_doc = fitz.open(str(pdf))
            except Exception:
                pass

        page_count = len(reader.pages)
        if self.ocr_max_pages > 0:
            page_count = min(page_count, self.ocr_max_pages)

        for index in range(1, page_count + 1):
            page = reader.pages[index - 1]
            text = page.extract_text() or ""
            text_cleaned = clean_text(text)

            # If page text is empty/very short and OCR is enabled, perform OCR on this page
            if (not text_cleaned.strip() or len(text_cleaned) < 20) and fitz_doc is not None:
                try:
                    zoom = self.ocr_dpi / 72
                    matrix = fitz.Matrix(zoom, zoom)
                    fitz_page = fitz_doc.load_page(index - 1)
                    pixmap = fitz_page.get_pixmap(matrix=matrix, alpha=False)
                    image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
                    ocr_text = pytesseract.image_to_string(image, config="--psm 6")
                    text_cleaned = clean_text(ocr_text)
                except Exception:
                    pass

            if text_cleaned.strip():
                pages.append(
                    DocumentPage(
                        patient_id=patient_id,
                        document=pdf.name,
                        page=index,
                        note_type=note_type,
                        text=text_cleaned,
                    )
                )

        if fitz_doc is not None:
            fitz_doc.close()

        if not pages:
            raise RuntimeError("No extractable text found; OCR is disabled or unavailable")
        return pages

    def _read_pdf_with_ocr(self, pdf: Path, patient_id: str) -> list[DocumentPage]:
        try:
            import fitz
            import pytesseract
            from PIL import Image
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "OCR fallback requires optional dependencies. Install with: pip install -e .[ocr]"
            ) from exc

        configure_tesseract_executable(pytesseract)

        note_type = classify_note_type(pdf.name)
        pages: list[DocumentPage] = []
        zoom = self.ocr_dpi / 72
        matrix = fitz.Matrix(zoom, zoom)
        document = fitz.open(str(pdf))
        page_count = len(document)
        if self.ocr_max_pages > 0:
            page_count = min(page_count, self.ocr_max_pages)
        for page_index in range(page_count):
            page = document.load_page(page_index)
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
            image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
            text = pytesseract.image_to_string(image, config="--psm 6")
            if text.strip():
                pages.append(
                    DocumentPage(
                        patient_id=patient_id,
                        document=pdf.name,
                        page=page_index + 1,
                        note_type=note_type,
                        text=clean_text(text),
                    )
                )
        document.close()
        return pages


def configure_tesseract_executable(pytesseract_module) -> None:
    configured = os.getenv("TESSERACT_CMD")
    candidates = [
        Path(configured) if configured else None,
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    for candidate in candidates:
        if candidate and candidate.exists():
            pytesseract_module.pytesseract.tesseract_cmd = str(candidate)
            return


def clean_text(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def classify_note_type(filename: str) -> str:
    lowered = filename.lower()
    if "admission" in lowered or "admit" in lowered:
        return "admission_note"
    if "progress" in lowered:
        return "progress_note"
    if "lab" in lowered or "result" in lowered:
        return "laboratory_results"
    if "med" in lowered or "mar" in lowered or "medication" in lowered:
        return "medication_record"
    if "discharge" in lowered:
        return "discharge_note"
    return "unknown"
