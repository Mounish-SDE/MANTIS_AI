import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import ollama
import requests

import config


MODEL_NAME = getattr(config, "OLLAMA_MODEL", "qwen2.5:3b")
_SESSION = requests.Session()


def _output_dir() -> Path:
    folder = Path.home() / "Documents" / "MANTIS_Files"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _safe_path(title: str, ext: str) -> Path:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (title or "mantis_file").strip()).strip("_")[:40]
    if not slug:
        slug = "mantis_file"
    path = _output_dir() / f"{slug}.{ext}"
    if path.exists():
        path = _output_dir() / f"{slug}_{int(time.time())}.{ext}"
    return path


def _ask_llm(prompt: str, max_tokens: int = 1200) -> str:
    today_str = datetime.now().strftime("%B %d, %Y")
    dated_prompt = f"Today's date is {today_str}. Use current, up-to-date information.\n\n{prompt}"

    groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
    if groq_key:
        for model_name in ("openai/gpt-oss-120b", "openai/gpt-oss-20b"):
            try:
                resp = _SESSION.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": model_name,
                        "messages": [{"role": "user", "content": dated_prompt}],
                        "max_tokens": max_tokens,
                        "temperature": 0.2,
                        "reasoning_effort": "low",
                    },
                    timeout=18,
                )
                if resp.status_code == 200:
                    out = (resp.json()["choices"][0]["message"].get("content") or "").strip()
                    if out:
                        return out
            except Exception:
                continue

    resp = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": dated_prompt}],
        keep_alive="15m",
        options={"temperature": 0.2, "num_predict": 650, "num_ctx": 2048},
    )
    return resp["message"]["content"].strip()


def _ask_json(prompt: str) -> dict:
    raw = _ask_llm(prompt, max_tokens=1500)
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        return json.loads(match.group(0))
    return json.loads(raw)


def _clean_pdf_text(text: str) -> str:
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2022": "-",
        "\u00a0": " ",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "ignore").decode("latin-1")


def create_excel_sheet(topic: str) -> str:
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        return "openpyxl is not installed. Run: pip install openpyxl"

    prompt = (
        f"Create a practical, accurate spreadsheet table for: '{topic}'. "
        'Return ONLY valid JSON with this exact format: '
        '{"title": "Short Title", "headers": ["Col1", "Col2", "Col3"], '
        '"rows": [["val1", "val2", "val3"], ["val4", "val5", "val6"]]}. '
        "Match any requested item count (otherwise include 6 to 10 useful rows) and use current dates/years."
    )
    try:
        data = _ask_json(prompt)
    except Exception as e:
        return f"Could not generate spreadsheet data: {e}"

    title = data.get("title") or topic
    headers = data.get("headers") or ["Item", "Details", "Status"]
    rows = data.get("rows") or []

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "MANTIS Sheet"

    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in rows:
        ws.append([str(v) for v in row])

    ws.freeze_panes = "A2"

    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = str(cell.value or "")
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = min(max_len + 4, 45)

    out_path = _safe_path(title, "xlsx")
    wb.save(out_path)
    os.startfile(str(out_path))
    return f"Created Excel file '{out_path.name}' in MANTIS_Files and opened it."


def create_powerpoint(topic: str, num_slides: int = 5) -> str:
    try:
        from pptx import Presentation
        from pptx.dml.color import RGBColor
        from pptx.util import Inches, Pt
    except ImportError:
        return "python-pptx is not installed. Run: pip install python-pptx"

    num_slides = max(3, min(10, int(num_slides)))
    prompt = (
        f"Create a {num_slides}-slide presentation about: '{topic}'. "
        'Return ONLY valid JSON with this exact format: '
        '{"title": "Main Title", "subtitle": "Short Subtitle", '
        '"slides": [{"heading": "Slide Heading", "bullets": ["Point 1", "Point 2", "Point 3"]}]}. '
        "Keep bullets concise (under 15 words each)."
    )
    try:
        data = _ask_json(prompt)
    except Exception as e:
        return f"Could not generate presentation content: {e}"

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Title Slide
    title_slide = prs.slides.add_slide(blank_layout)
    bg = title_slide.background.fill
    bg.solid()
    bg.fore_color.rgb = RGBColor(15, 23, 42)

    t_box = title_slide.shapes.add_textbox(Inches(1.0), Inches(2.4), Inches(11.3), Inches(1.5))
    tf = t_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = data.get("title") or topic
    p.font.size = Pt(42)
    p.font.bold = True
    p.font.color.rgb = RGBColor(56, 189, 248)

    s_box = title_slide.shapes.add_textbox(Inches(1.0), Inches(4.0), Inches(11.3), Inches(1.0))
    stf = s_box.text_frame
    stf.word_wrap = True
    sp = stf.paragraphs[0]
    sp.text = data.get("subtitle") or "Generated by MANTIS AI"
    sp.font.size = Pt(20)
    sp.font.color.rgb = RGBColor(203, 213, 225)

    # Content Slides
    for slide_data in data.get("slides", []):
        slide = prs.slides.add_slide(blank_layout)
        sbg = slide.background.fill
        sbg.solid()
        sbg.fore_color.rgb = RGBColor(248, 250, 252)

        h_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.6), Inches(11.7), Inches(1.0))
        htf = h_box.text_frame
        htf.word_wrap = True
        hp = htf.paragraphs[0]
        hp.text = slide_data.get("heading", "Overview")
        hp.font.size = Pt(30)
        hp.font.bold = True
        hp.font.color.rgb = RGBColor(15, 23, 42)

        b_box = slide.shapes.add_textbox(Inches(1.0), Inches(1.8), Inches(11.3), Inches(5.0))
        btf = b_box.text_frame
        btf.word_wrap = True
        bullets = slide_data.get("bullets", [])
        for idx, bullet in enumerate(bullets):
            bp = btf.paragraphs[0] if idx == 0 else btf.add_paragraph()
            bp.text = f"- {bullet}"
            bp.font.size = Pt(20)
            bp.font.color.rgb = RGBColor(51, 65, 85)
            bp.space_after = Pt(14)

    out_path = _safe_path(data.get("title") or topic, "pptx")
    prs.save(out_path)
    os.startfile(str(out_path))
    return f"Created PowerPoint '{out_path.name}' in MANTIS_Files and opened it."


def create_pdf_guide(topic: str, mode: str = "notes") -> str:
    try:
        from fpdf import FPDF
    except ImportError:
        return "fpdf2 is not installed. Run: pip install fpdf2"

    mode_instructions = {
        "notes": "Create clear, structured study notes with key definitions, concepts, and examples.",
        "questions": "Create exam preparation material: 5 MCQs (with answers), three 2-mark questions, two 5-mark questions, and one 10-mark question.",
        "flashcards": "Create 8 concise Q&A flashcards for quick revision.",
        "report": "Create a clean, structured executive report with Overview, Key Points, and Conclusion.",
    }
    instruction = mode_instructions.get(mode.lower(), mode_instructions["notes"])

    raw_body = _ask_llm(
        f"Topic: {topic}\nTask: {instruction}\n"
        "Use plain text with clear headings. Do not use markdown asterisks like **.",
        max_tokens=1500,
    )
    body = _clean_pdf_text(raw_body)
    clean_title = _clean_pdf_text(topic.title())

    pdf = FPDF()
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_fill_color(15, 23, 42)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(pdf.epw, 14, f"MANTIS Study Guide: {clean_title[:55]}", fill=True, align="C")
    pdf.ln(18)

    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "", 11)
    for line in body.splitlines():
        pdf.set_x(pdf.l_margin)
        stripped = line.strip()
        if not stripped:
            pdf.ln(4)
        else:
            pdf.multi_cell(pdf.epw, 6.5, stripped, wrapmode="CHAR")

    out_path = _safe_path(f"{topic}_{mode}", "pdf")
    pdf.output(str(out_path))
    os.startfile(str(out_path))
    return f"Created PDF '{out_path.name}' in MANTIS_Files and opened it."