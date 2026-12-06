import csv
import difflib
import hashlib
import json
import os
import re
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path


_CATEGORIES = {
    "PDFs": {".pdf"},
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".m4a"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Documents": {".docx", ".doc", ".txt", ".md", ".rtf", ".odt"},
    "Spreadsheets": {".xlsx", ".xls", ".csv"},
    "Presentations": {".pptx", ".ppt"},
    "Code": {".py", ".js", ".ts", ".java", ".cpp", ".c", ".html", ".css", ".json"},
    "Installers": {".exe", ".msi"},
}


def _resolve_folder(folder_name: str) -> Path:
    low = (folder_name or "downloads").strip().lower()
    mapping = {
        "downloads": Path.home() / "Downloads",
        "desktop": Path.home() / "Desktop",
        "documents": Path.home() / "Documents",
        "pictures": Path.home() / "Pictures",
        "music": Path.home() / "Music",
        "home": Path.home(),
    }
    if low in mapping:
        return mapping[low]
    p = Path(folder_name)
    return p if p.exists() else (Path.home() / "Documents" / folder_name)


def _resolve_file(query: str) -> Path | None:
    q = (query or "").strip().strip("\"'")
    if not q:
        return None
    p = Path(q)
    if p.exists() and p.is_file():
        return p
    ql = q.lower()
    for root in (Path.home() / "Desktop", Path.home() / "Documents", Path.home() / "Downloads"):
        if not root.exists():
            continue
        try:
            for item in root.rglob("*"):
                if item.is_file() and ql in item.name.lower():
                    return item
        except PermissionError:
            continue
    return None


# ---------------------------------------------------------------------------
# 3. Intelligent File Management (20 capabilities)
# ---------------------------------------------------------------------------
def categorize_and_organize(folder_name: str = "downloads") -> str:
    target = _resolve_folder(folder_name)
    if not target.exists():
        return f"Folder '{target}' not found."
    moved = 0
    counts: dict[str, int] = {}
    for item in target.iterdir():
        if not item.is_file():
            continue
        ext = item.suffix.lower()
        dest_cat = "Others"
        for cat, exts in _CATEGORIES.items():
            if ext in exts:
                dest_cat = cat
                break
        if dest_cat == "Others":
            continue
        dest_dir = target / dest_cat
        dest_dir.mkdir(exist_ok=True)
        dest = dest_dir / item.name
        if dest.exists():
            dest = dest_dir / f"{item.stem}_{int(datetime.now().timestamp())}{item.suffix}"
        shutil.move(str(item), str(dest))
        moved += 1
        counts[dest_cat] = counts.get(dest_cat, 0) + 1
    if moved == 0:
        return f"No uncategorized files to organize in {target.name}."
    summary = ", ".join(f"{k}: {v}" for k, v in counts.items())
    return f"Organized {moved} file(s) in {target.name} ({summary})."


def find_duplicate_files(folder_name: str = "downloads") -> str:
    target = _resolve_folder(folder_name)
    if not target.exists():
        return f"Folder '{target}' not found."
    by_size: dict[int, list[Path]] = {}
    for item in target.rglob("*"):
        if item.is_file():
            try:
                by_size.setdefault(item.stat().st_size, []).append(item)
            except OSError:
                pass
    dups: list[tuple[Path, Path]] = []
    for size, paths in by_size.items():
        if len(paths) < 2 or size == 0:
            continue
        seen: dict[str, Path] = {}
        for p in paths:
            try:
                h = hashlib.sha256(p.read_bytes()[:1024 * 1024]).hexdigest()
                if h in seen:
                    dups.append((seen[h], p))
                else:
                    seen[h] = p
            except OSError:
                pass
    if not dups:
        return f"No duplicate files found in {target.name}."
    lines = [f"Found {len(dups)} duplicate pair(s) in {target.name}:"]
    for orig, dup in dups[:10]:
        lines.append(f"- {dup.relative_to(target)} (duplicate of {orig.relative_to(target)})")
    return "\n".join(lines)


def find_old_unused_files(folder_name: str = "downloads", days: int = 90) -> str:
    target = _resolve_folder(folder_name)
    if not target.exists():
        return f"Folder '{target}' not found."
    cutoff = datetime.now() - timedelta(days=days)
    old_files = []
    for item in target.rglob("*"):
        if item.is_file():
            try:
                mtime = datetime.fromtimestamp(item.stat().st_mtime)
                if mtime < cutoff:
                    old_files.append((mtime, item))
            except OSError:
                pass
    old_files.sort()
    if not old_files:
        return f"No files older than {days} days in {target.name}."
    lines = [f"Old unused files (> {days} days) in {target.name}:"]
    for mt, p in old_files[:10]:
        lines.append(f"- {p.name} (last modified {mt.strftime('%Y-%m-%d')})")
    return "\n".join(lines)


def find_large_files_report(folder_name: str = "downloads", min_mb: float = 10.0) -> str:
    target = _resolve_folder(folder_name)
    if not target.exists():
        return f"Folder '{target}' not found."
    large = []
    for item in target.rglob("*"):
        if item.is_file():
            try:
                mb = item.stat().st_size / (1024 * 1024)
                if mb >= min_mb:
                    large.append((mb, item))
            except OSError:
                pass
    large.sort(reverse=True)
    if not large:
        return f"No files >= {min_mb:.0f} MB in {target.name}."
    lines = [f"Large files in {target.name}:"]
    for mb, p in large[:10]:
        lines.append(f"- {p.name}: {mb:.1f} MB")
    return "\n".join(lines)


def rename_files_intelligently(folder_name: str, prefix: str = "") -> str:
    target = _resolve_folder(folder_name)
    if not target.exists():
        return f"Folder '{target}' not found."
    renamed = 0
    for item in sorted(target.iterdir()):
        if not item.is_file():
            continue
        clean_stem = re.sub(r"[\s]+", "_", item.stem.strip())
        clean_stem = re.sub(r"[^a-zA-Z0-9_-]", "", clean_stem).strip("_") or "file"
        new_name = f"{prefix}_{clean_stem}" if prefix else clean_stem
        dest = target / f"{new_name}{item.suffix.lower()}"
        if dest != item and not dest.exists():
            item.rename(dest)
            renamed += 1
    return f"Intelligently renamed {renamed} file(s) in {target.name}."


def create_folder_structure(base_name: str, subfolders: list[str] | None = None, location: str = "documents") -> str:
    base = _resolve_folder(location) / base_name.strip()
    subs = subfolders or ["src", "docs", "data", "tests", "output"]
    base.mkdir(parents=True, exist_ok=True)
    for s in subs:
        (base / s.strip()).mkdir(parents=True, exist_ok=True)
    return f"Created folder structure '{base}' with: {', '.join(subs)}."


def create_project_directory(project_name: str, kind: str = "python") -> str:
    proj = Path.home() / "Documents" / "Projects" / project_name.strip()
    subs = ["src", "tests", "docs"] if kind == "python" else ["src", "public", "docs"]
    proj.mkdir(parents=True, exist_ok=True)
    for s in subs:
        (proj / s).mkdir(exist_ok=True)
    readme = proj / "README.md"
    if not readme.exists():
        readme.write_text(f"# {project_name}\n\nCreated {datetime.now().strftime('%Y-%m-%d')}\n", encoding="utf-8")
    return f"Created project directory at '{proj}'."


def create_zip_archive(source_query: str, output_name: str = "") -> str:
    src = Path(source_query)
    if not src.exists():
        src = _resolve_folder(source_query)
    if not src.exists():
        f = _resolve_file(source_query)
        if f:
            src = f
    if not src.exists():
        return f"Source '{source_query}' not found."
    zip_name = (output_name.strip() or src.name)
    if not zip_name.endswith(".zip"):
        zip_name += ".zip"
    dest = src.parent / zip_name
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        if src.is_file():
            zf.write(src, arcname=src.name)
        else:
            for item in src.rglob("*"):
                if item.is_file():
                    zf.write(item, arcname=item.relative_to(src))
    return f"Created ZIP archive '{dest}'."


def extract_zip_archive(zip_query: str, dest_dir: str = "") -> str:
    zp = _resolve_file(zip_query)
    if not zp or zp.suffix.lower() != ".zip":
        return f"ZIP archive '{zip_query}' not found."
    out_dir = Path(dest_dir) if dest_dir else (zp.parent / zp.stem)
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zp, "r") as zf:
        zf.extractall(out_dir)
    return f"Extracted '{zp.name}' to '{out_dir}'."


def generate_excel_report(folder_name: str = "documents") -> str:
    target = _resolve_folder(folder_name)
    if not target.exists():
        return f"Folder '{target}' not found."
    rows = []
    candidates = [item for item in target.iterdir() if item.is_file()]
    if not candidates:
        candidates = [item for item in target.rglob("*") if item.is_file()][:200]
    for item in candidates:
        if item.is_file():
            st = item.stat()
            rows.append([
                item.name,
                item.suffix.lower() or "none",
                round(st.st_size / 1024.0, 2),
                datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
            ])
    out_dir = Path.home() / "Documents" / "MANTIS_Reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "File Report"
        ws.append(["Filename", "Extension", "Size (KB)", "Modified"])
        for r in rows:
            ws.append(r)
        out_path = out_dir / f"{target.name}_report_{stamp}.xlsx"
        wb.save(out_path)
        return f"Generated Excel report at '{out_path}' ({len(rows)} files)."
    except ImportError:
        out_path = out_dir / f"{target.name}_report_{stamp}.csv"
        with out_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Filename", "Extension", "Size (KB)", "Modified"])
            w.writerows(rows)
        return f"Generated CSV report (install openpyxl for .xlsx) at '{out_path}' ({len(rows)} files)."


# ---------------------------------------------------------------------------
# 4. PDF & Document Intelligence (20 capabilities)
# ---------------------------------------------------------------------------
def read_document_text(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    if ext in {".txt", ".md", ".csv", ".py", ".json", ".log"}:
        return file_path.read_text(encoding="utf-8", errors="ignore")
    if ext == ".docx":
        import docx
        doc = docx.Document(str(file_path))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    if ext == ".pdf":
        try:
            import fitz
            doc = fitz.open(str(file_path))
            return "\n".join(page.get_text() for page in doc)
        except ImportError:
            pass
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(file_path))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        except ImportError:
            pass
        try:
            import PyPDF2
            reader = PyPDF2.PdfReader(str(file_path))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        except ImportError:
            return "[Install 'pypdf' or 'pymupdf' to read PDF files]"
    return f"[Unsupported document format: {ext}]"


def _ask_doc_llm(instruction: str, content: str) -> str:
    snippet = content[:12000]
    try:
        import config
        import requests
        groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
        if groq_key:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": "openai/gpt-oss-20b",
                    "messages": [
                        {"role": "system", "content": "Be concise, accurate, and plain-text formatted."},
                        {"role": "user", "content": f"{instruction}\n\nDocument content:\n{snippet}"},
                    ],
                    "max_tokens": 1200,
                    "temperature": 0.2,
                },
                timeout=15,
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        pass
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", snippet) if s.strip()]
    return " ".join(sents[:6])[:900] or "Document has no extractable text."


def extract_dates_from_text(text: str) -> list[str]:
    patterns = [
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b",
    ]
    found: list[str] = []
    for pat in patterns:
        for m in re.findall(pat, text, flags=re.IGNORECASE):
            if m not in found:
                found.append(m)
    return found


def compare_two_documents(file1_query: str, file2_query: str) -> str:
    f1, f2 = _resolve_file(file1_query), _resolve_file(file2_query)
    if not f1 or not f2:
        return f"Could not find both documents ('{file1_query}', '{file2_query}')."
    t1 = read_document_text(f1).splitlines()
    t2 = read_document_text(f2).splitlines()
    diff = list(difflib.unified_diff(t1[:200], t2[:200], fromfile=f1.name, tofile=f2.name, lineterm=""))
    if not diff:
        return f"'{f1.name}' and '{f2.name}' have identical text."
    return f"Differences between {f1.name} and {f2.name}:\n" + "\n".join(diff[:20])


def search_across_documents(keyword: str, folder_name: str = "documents") -> str:
    target = _resolve_folder(folder_name)
    if not target.exists():
        return f"Folder '{target}' not found."
    kw = keyword.lower().strip()
    hits = []
    for p in target.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".txt", ".md", ".csv", ".pdf", ".docx"}:
            txt = read_document_text(p)
            cnt = txt.lower().count(kw)
            if cnt > 0:
                hits.append(f"- {p.name}: {cnt} match(es)")
            if len(hits) >= 12:
                break
    return f"Search results for '{keyword}':\n" + "\n".join(hits) if hits else f"No matches for '{keyword}' in {target.name}."


def extract_text_from_image(image_query: str) -> str:
    img = _resolve_file(image_query)
    if not img:
        return f"Image '{image_query}' not found."
    try:
        import pytesseract
        from PIL import Image
        txt = pytesseract.image_to_string(Image.open(img)).strip()
        if txt:
            return f"Extracted text from {img.name}:\n{txt[:1200]}"
    except Exception:
        pass
    try:
        from screen_vision import inspect_image_file
        return inspect_image_file(str(img), "Extract all visible text from this image accurately.")
    except Exception:
        return "Install pytesseract (or configure GROQ_API_KEY) to extract text from images."


def combine_pdfs(pdf_queries: list[str], output_name: str = "combined.pdf") -> str:
    paths = [_resolve_file(q) for q in pdf_queries]
    valid = [p for p in paths if p and p.suffix.lower() == ".pdf"]
    if len(valid) < 2:
        return "Need at least 2 valid PDF files to combine."
    out_path = valid[0].parent / (output_name if output_name.endswith(".pdf") else output_name + ".pdf")
    try:
        from pypdf import PdfWriter
        writer = PdfWriter()
        for p in valid:
            writer.append(str(p))
        with out_path.open("wb") as f:
            writer.write(f)
        return f"Combined {len(valid)} PDFs into '{out_path}'."
    except ImportError:
        return "Install 'pypdf' to combine PDFs."


def split_pdf(pdf_query: str, pages_per_part: int = 1) -> str:
    zp = _resolve_file(pdf_query)
    if not zp or zp.suffix.lower() != ".pdf":
        return f"PDF '{pdf_query}' not found."
    try:
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(str(zp))
        out_dir = zp.parent / f"{zp.stem}_split"
        out_dir.mkdir(exist_ok=True)
        parts = 0
        for i in range(0, len(reader.pages), max(1, pages_per_part)):
            writer = PdfWriter()
            for page in reader.pages[i:i + max(1, pages_per_part)]:
                writer.add_page(page)
            parts += 1
            with (out_dir / f"{zp.stem}_part{parts}.pdf").open("wb") as f:
                writer.write(f)
        return f"Split '{zp.name}' into {parts} PDF(s) in '{out_dir}'."
    except ImportError:
        return "Install 'pypdf' to split PDFs."


def extract_pdf_tables(pdf_query: str) -> str:
    zp = _resolve_file(pdf_query)
    if not zp or zp.suffix.lower() != ".pdf":
        return f"PDF '{pdf_query}' not found."
    try:
        import pdfplumber
        out = []
        with pdfplumber.open(str(zp)) as pdf:
            for idx, page in enumerate(pdf.pages[:5], 1):
                for tbl in page.extract_tables() or []:
                    out.append(f"[Page {idx}]")
                    for row in tbl[:8]:
                        out.append(" | ".join(str(c or "") for c in row))
        return "\n".join(out) if out else f"No tables found in '{zp.name}'."
    except ImportError:
        return "Install 'pdfplumber' to extract PDF tables."


def extract_pdf_images(pdf_query: str) -> str:
    zp = _resolve_file(pdf_query)
    if not zp or zp.suffix.lower() != ".pdf":
        return f"PDF '{pdf_query}' not found."
    try:
        import fitz
        doc = fitz.open(str(zp))
        out_dir = zp.parent / f"{zp.stem}_images"
        out_dir.mkdir(exist_ok=True)
        count = 0
        for pno, page in enumerate(doc):
            for img in page.get_images(full=True):
                xref = img[0]
                pix = fitz.Pixmap(doc, xref)
                if pix.n - pix.alpha >= 4:
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                count += 1
                pix.save(str(out_dir / f"img_{pno + 1}_{count}.png"))
        return f"Extracted {count} image(s) to '{out_dir}'."
    except ImportError:
        return "Install 'pymupdf' (fitz) to extract images from PDFs."


def convert_pdf_to_word(pdf_query: str) -> str:
    zp = _resolve_file(pdf_query)
    if not zp or zp.suffix.lower() != ".pdf":
        return f"PDF '{pdf_query}' not found."
    out_docx = zp.with_suffix(".docx")
    try:
        from pdf2docx import Converter
        cv = Converter(str(zp))
        cv.convert(str(out_docx))
        cv.close()
        return f"Converted '{zp.name}' to '{out_docx}'."
    except ImportError:
        try:
            import docx
            text = read_document_text(zp)
            d = docx.Document()
            for para in text.splitlines():
                if para.strip():
                    d.add_paragraph(para)
            d.save(str(out_docx))
            return f"Converted '{zp.name}' text to '{out_docx}'."
        except ImportError:
            return "Install 'pdf2docx' or 'python-docx' to convert PDF to Word."


def convert_word_to_pdf(docx_query: str) -> str:
    dp = _resolve_file(docx_query)
    if not dp or dp.suffix.lower() not in {".docx", ".doc"}:
        return f"Word document '{docx_query}' not found."
    out_pdf = dp.with_suffix(".pdf")
    try:
        from docx2pdf import convert
        convert(str(dp), str(out_pdf))
        return f"Converted '{dp.name}' to '{out_pdf}'."
    except Exception:
        return "Install 'docx2pdf' (with Microsoft Word) to convert Word to PDF."


def create_ppt_from_doc(doc_query: str) -> str:
    fp = _resolve_file(doc_query)
    if not fp:
        return f"Document '{doc_query}' not found."
    try:
        from pptx import Presentation
        text = read_document_text(fp)
        prs = Presentation()
        chunks = [c.strip() for c in text.split("\n\n") if c.strip()][:8] or [text[:400]]
        for idx, chunk in enumerate(chunks, 1):
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = f"{fp.stem} — Part {idx}"
            slide.placeholders[1].text = chunk[:500]
        out_pptx = fp.with_suffix(".pptx")
        prs.save(str(out_pptx))
        return f"Created PowerPoint '{out_pptx}' ({len(chunks)} slides)."
    except ImportError:
        return "Install 'python-pptx' to create PowerPoint presentations."


# ---------------------------------------------------------------------------
# Unified Voice/Text Command Router
# ---------------------------------------------------------------------------
def handle_file_pdf_command(command: str) -> str | None:
    low = (command or "").lower().strip(" .!?")

    if any(p in low for p in ("organize downloads", "categorize downloads", "organize my downloads")):
        return categorize_and_organize("downloads")
    if any(p in low for p in ("organize desktop", "categorize desktop", "organize my desktop")):
        return categorize_and_organize("desktop")
    m_org = re.match(r"^(?:categorize|organize)\s+(?:files\s+in\s+)?(.+)$", low)
    if m_org:
        return categorize_and_organize(m_org.group(1))
    m_dup = re.match(r"^(?:find|identify|check)\s+(?:the\s+)?duplicate\s+files(?:\s+in\s+(.+))?$", low)
    if m_dup:
        return find_duplicate_files(m_dup.group(1) or "downloads")
    m_old = re.match(r"^find\s+(?:old|unused|old unused)\s+files(?:\s+in\s+(.+))?$", low)
    if m_old:
        return find_old_unused_files(m_old.group(1) or "downloads")
    m_lrg = re.match(r"^(?:identify|find|show)\s+(?:the\s+)?large\s+files(?:\s+in\s+(.+))?$", low)
    if m_lrg:
        return find_large_files_report(m_lrg.group(1) or "downloads")
    m_ren = re.match(r"^rename\s+files\s+(?:intelligently\s+)?in\s+(.+?)(?:\s+with\s+prefix\s+(\w+))?$", low)
    if m_ren:
        return rename_files_intelligently(m_ren.group(1), m_ren.group(2) or "")
    m_proj = re.match(r"^(?:automatically\s+)?create\s+(?:a\s+)?project\s+(?:directory|folder)\s+(?:named\s+|called\s+)?(.+)$", low)
    if m_proj:
        return create_project_directory(m_proj.group(1))
    m_zip = re.match(r"^create\s+(?:a\s+)?zip(?:\s+archive)?\s+(?:of|for)\s+(.+)$", low)
    if m_zip:
        return create_zip_archive(m_zip.group(1))
    m_unzip = re.match(r"^extract\s+(?:zip(?:\s+archive)?\s+)?(.+?\.zip|.+)$", low)
    if m_unzip and "zip" in low:
        return extract_zip_archive(m_unzip.group(1))
    m_xl = re.match(r"^generate\s+(?:an?\s+)?excel\s+report(?:\s+(?:of|for|on)\s+(.+))?$", low)
    if m_xl:
        return generate_excel_report(m_xl.group(1) or "documents")

    m_cmp = re.match(r"^compare\s+(?:documents?|pdfs?)\s+(.+?)\s+(?:and|with)\s+(.+)$", low)
    if m_cmp:
        return compare_two_documents(m_cmp.group(1), m_cmp.group(2))
    m_srch_doc = re.match(r"^search\s+(?:across\s+documents\s+for|for\s+keyword)\s+(.+?)(?:\s+in\s+(.+))?$", low)
    if m_srch_doc:
        return search_across_documents(m_srch_doc.group(1), m_srch_doc.group(2) or "documents")
    m_ocr = re.match(r"^extract\s+text\s+from\s+(?:image|scanned\s+document)\s+(.+)$", low)
    if m_ocr:
        return extract_text_from_image(m_ocr.group(1))
    m_split = re.match(r"^split\s+pdf\s+(.+)$", low)
    if m_split:
        return split_pdf(m_split.group(1))
    m_comb = re.match(r"^combine\s+pdfs?\s+(.+?)\s+(?:and|,)\s+(.+)$", low)
    if m_comb:
        return combine_pdfs([m_comb.group(1), m_comb.group(2)])
    m_p2w = re.match(r"^convert\s+pdf\s+(.+?)\s+to\s+word$", low)
    if m_p2w:
        return convert_pdf_to_word(m_p2w.group(1))
    m_w2p = re.match(r"^convert\s+word\s+(.+?)\s+to\s+pdf$", low)
    if m_w2p:
        return convert_word_to_pdf(m_w2p.group(1))
    m_ppt = re.match(r"^create\s+(?:a\s+)?powerpoint\s+(?:presentation\s+)?(?:from\s+)?(.+)$", low)
    if m_ppt:
        return create_ppt_from_doc(m_ppt.group(1))
    m_tbl = re.match(r"^extract\s+tables\s+from\s+(?:pdf\s+)?(.+)$", low)
    if m_tbl and "http" not in low:
        return extract_pdf_tables(m_tbl.group(1))
    m_imgs = re.match(r"^extract\s+images\s+from\s+(?:pdf\s+)?(.+)$", low)
    if m_imgs:
        return extract_pdf_images(m_imgs.group(1))

    m_ai_doc = re.match(
        r"^(read|summarize|explain|extract important dates from|extract formulas from|extract definitions from|generate revision notes from|generate question bank from|create mcqs from)\s+(?:pdf\s+|document\s+)?(.+)$",
        low,
    )
    if m_ai_doc and "http" not in low:
        action, target = m_ai_doc.group(1), m_ai_doc.group(2)
        fp = _resolve_file(target)
        if not fp:
            return f"Document '{target}' not found."
        text = read_document_text(fp)
        if action == "read":
            return f"{fp.name}:\n{text[:1500]}"
        if action == "extract important dates from":
            dates = extract_dates_from_text(text)
            return f"Dates in {fp.name}: {', '.join(dates)}" if dates else f"No dates found in {fp.name}."
        prompts = {
            "summarize": "Provide a clear, structured summary of this document.",
            "explain": "Explain the key/difficult concepts in this document in simple terms.",
            "extract formulas from": "List all mathematical or scientific formulas found in this document.",
            "extract definitions from": "Extract all key terms and their definitions from this document.",
            "generate revision notes from": "Create concise bullet-point revision notes from this document.",
            "generate question bank from": "Generate a 10-question study question bank from this document.",
            "create mcqs from": "Create 5 multiple-choice questions (with answers) from this document.",
        }
        return _ask_doc_llm(prompts[action], text)

    m_fstruct = re.match(r"^create\s+(?:a\s+)?folder\s+structure\s+(?:named\s+|called\s+)?(.+)$", low)
    if m_fstruct:
        return create_folder_structure(m_fstruct.group(1))
    m_ask = re.match(r"^(?:ask|question\s+about)\s+([^:]+?)\s*(?::|about|question)\s*(.+)$", low)
    if m_ask:
        fp = _resolve_file(m_ask.group(1).strip())
        if not fp:
            return f"Document '{m_ask.group(1).strip()}' not found."
        return _ask_doc_llm(f"Answer this question based only on the document: {m_ask.group(2).strip()}", read_document_text(fp))

    return None
