import math
import re
import subprocess
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
import pyautogui
import pygetwindow as gw
import requests
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.005

COLOR_RGB = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "gray": (127, 127, 127),
    "grey": (127, 127, 127),
    "red": (237, 28, 36),
    "orange": (255, 127, 39),
    "yellow": (255, 242, 0),
    "green": (34, 177, 76),
    "blue": (0, 162, 232),
    "dark blue": (63, 72, 204),
    "purple": (163, 73, 164),
    "pink": (255, 174, 201),
    "brown": (185, 122, 87),
}


def _ui_click(x: int, y: int) -> None:
    """Performs a 60ms mouse press-and-release so Windows 11 Paint ribbon buttons register reliably."""
    pyautogui.moveTo(x, y)
    time.sleep(0.05)
    pyautogui.mouseDown()
    time.sleep(0.06)
    pyautogui.mouseUp()
    time.sleep(0.15)


def _get_paint_window():
    for win in gw.getAllWindows():
        if win.title:
            title = win.title.lower().strip()
            if (title == "paint" or title.endswith("- paint")) and "visual studio" not in title:
                return win
    return None


def _ensure_paint_canvas() -> Tuple[int, int, int, int, int, int]:
    """Opens/focuses MS Paint, maximizes it, and returns (cx, cy, left, top, width, height)."""
    win = _get_paint_window()
    if not win:
        subprocess.Popen(["mspaint.exe"])
        time.sleep(2.5)
        win = _get_paint_window()

    if win:
        try:
            if win.isMinimized:
                win.restore()
            win.activate()
            if not win.isMaximized:
                win.maximize()
            time.sleep(0.5)
        except Exception:
            pass
        cx = win.left + win.width // 2
        cy = win.top + int(win.height * 0.58)
        return cx, cy, win.left, win.top, win.width, win.height

    sw, sh = pyautogui.size()
    return sw // 2, int(sh * 0.58), 0, 0, sw, sh


def open_or_focus_paint() -> str:
    """Opens MS Paint if closed, or brings the existing Paint window to the front."""
    _ensure_paint_canvas()
    return "Microsoft Paint is ready."


def _select_color_swatch(color_name: str, left: int, top: int, width: int, height: int) -> bool:
    target = COLOR_RGB.get(color_name.lower().strip())
    if not target:
        return False

    rx = max(0, left + int(width * 0.48))
    ry = max(0, top + int(height * 0.07))
    rw = int(width * 0.20)
    rh = int(height * 0.10)

    shot = pyautogui.screenshot(region=(rx, ry, rw, rh))
    arr = np.array(shot, dtype=np.float32)

    tr, tg, tb = target
    dist = np.sqrt((arr[:, :, 0] - tr) ** 2 + (arr[:, :, 1] - tg) ** 2 + (arr[:, :, 2] - tb) ** 2)
    min_idx = np.unravel_index(np.argmin(dist), dist.shape)
    if dist[min_idx] > 90:
        return False

    sx, sy = rx + int(min_idx[1]), ry + int(min_idx[0])
    _ui_click(sx, sy)
    return True


def _click_fill_bucket(left: int, top: int, width: int, height: int) -> None:
    _ui_click(max(0, left + int(width * 0.196)), max(0, top + int(height * 0.115)))


def _click_eraser_tool(left: int, top: int, width: int, height: int) -> None:
    _ui_click(max(0, left + int(width * 0.169)), max(0, top + int(height * 0.148)))


def _click_brush_tool(left: int, top: int, width: int, height: int) -> None:
    _ui_click(max(0, left + int(width * 0.262)), max(0, top + int(height * 0.120)))
    pyautogui.press("escape")


def change_brush_size(direction: str, steps: int = 5) -> str:
    _ensure_paint_canvas()
    key = "add" if direction.lower().strip() in {"increase", "up", "bigger", "thick", "thicker"} else "subtract"
    for _ in range(steps):
        pyautogui.hotkey("ctrl", key)
        time.sleep(0.05)
    return "Increased brush size in Paint." if key == "add" else "Decreased brush size in Paint."


def _find_white_interior_point(cx: int, cy: int) -> Tuple[int, int]:
    """Finds a white pixel near (cx, cy) so Fill Bucket doesn't accidentally click a black line."""
    shot = pyautogui.screenshot(region=(cx - 60, cy - 60, 120, 120))
    arr = np.array(shot)
    for r in range(0, 55, 5):
        for dx, dy in [(0, 0), (r, 0), (-r, 0), (0, r), (0, -r), (r, r), (-r, -r)]:
            px, py = 60 + dx, 60 + dy
            if np.all(arr[py, px] > 235):
                return cx + dx, cy + dy
    return cx, cy


def fill_with_color(color_name: str, x: int | None = None, y: int | None = None) -> str:
    """Fills the drawing at (x, y) or canvas center with the requested color."""
    cx, cy, left, top, width, height = _ensure_paint_canvas()
    _click_fill_bucket(left, top, width, height)
    if not _select_color_swatch(color_name, left, top, width, height):
        _click_brush_tool(left, top, width, height)
        return f"Could not find color '{color_name}' in Paint palette."

    tx = x if x is not None else cx
    ty = y if y is not None else cy
    tx, ty = _find_white_interior_point(tx, ty)

    _ui_click(tx, ty)
    time.sleep(0.1)
    _ui_click(tx, ty)
    time.sleep(0.15)
    _select_color_swatch("black", left, top, width, height)
    _click_brush_tool(left, top, width, height)
    return f"Colored it {color_name} in Paint."


def paint_tool_action(action: str) -> str:
    """Runs Paint actions: clear/erase, new_file, undo, redo, zoom_in, zoom_out."""
    cx, cy, left, top, width, height = _ensure_paint_canvas()
    act = action.lower().strip()

    if act in {"clear", "erase", "erase everything", "clear all", "clear page"}:
        _click_eraser_tool(left, top, width, height)
        for dy in (-100, 0, 100):
            pyautogui.moveTo(cx - 200, cy + dy)
            pyautogui.dragTo(cx + 200, cy + dy, duration=0.1, button="left")
        time.sleep(0.2)
        _ui_click(cx, cy)
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.35)
        pyautogui.press("delete")
        time.sleep(0.2)
        pyautogui.press("escape")
        _click_brush_tool(left, top, width, height)
        return "Erased the page in Paint."

    if act in {"new", "new_file", "new file", "new page"}:
        pyautogui.hotkey("ctrl", "n")
        time.sleep(0.5)
        pyautogui.press("n")
        return "Opened a new blank file in Paint."

    if act == "undo":
        pyautogui.hotkey("ctrl", "z")
        return "Undid the last action in Paint."
    if act == "redo":
        pyautogui.hotkey("ctrl", "y")
        return "Redid the last action in Paint."
    if act == "zoom_in":
        pyautogui.hotkey("ctrl", "add")
        return "Zoomed in."
    if act == "zoom_out":
        pyautogui.hotkey("ctrl", "subtract")
        return "Zoomed out."
    return f"Unknown Paint action '{action}'."


def _draw_polyline(points: List[Tuple[int, int]], duration: float = 0.005) -> None:
    if len(points) < 2:
        return
    pyautogui.moveTo(points[0][0], points[0][1])
    for x, y in points[1:]:
        pyautogui.dragTo(x, y, duration=duration, button="left")


def _draw_oval(cx: int, cy: int, rx: int, ry: int, steps: int = 28) -> None:
    pts = [
        (int(cx + rx * math.cos(a)), int(cy + ry * math.sin(a)))
        for a in [i * (2 * math.pi / steps) for i in range(steps + 1)]
    ]
    _draw_polyline(pts, duration=0.01)


def _draw_basic_shape(obj: str, cx: int, cy: int) -> bool:
    if obj == "circle":
        _draw_oval(cx, cy, 110, 110, steps=36)
        return True
    if obj == "square":
        d = 100
        _draw_polyline([(cx - d, cy - d), (cx + d, cy - d), (cx + d, cy + d), (cx - d, cy + d), (cx - d, cy - d)], duration=0.1)
        return True
    if obj == "rectangle":
        w, h = 145, 85
        _draw_polyline([(cx - w, cy - h), (cx + w, cy - h), (cx + w, cy + h), (cx - w, cy + h), (cx - w, cy - h)], duration=0.1)
        return True
    if obj == "triangle":
        _draw_polyline([(cx, cy - 120), (cx + 120, cy + 90), (cx - 120, cy + 90), (cx, cy - 120)], duration=0.1)
        return True
    if obj == "star":
        r_outer, r_inner = 120, 48
        pts = [
            (int(cx + (r_outer if i % 2 == 0 else r_inner) * math.cos(-math.pi / 2 + i * (math.pi / 5))),
             int(cy + (r_outer if i % 2 == 0 else r_inner) * math.sin(-math.pi / 2 + i * (math.pi / 5))))
            for i in range(11)
        ]
        _draw_polyline(pts, duration=0.08)
        return True
    if obj == "heart":
        pts = []
        for i in range(41):
            t = i * (2 * math.pi / 40)
            x = 16 * (math.sin(t) ** 3)
            y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((int(cx + x * 6.5), int(cy + y * 6.5)))
        _draw_polyline(pts, duration=0.02)
        return True
    return False


def _trace_gray_image(gray: np.ndarray, cx: int, cy: int, target_size: int = 440, max_contours: int = 110) -> bool:
    h, w = gray.shape
    scale = target_size / max(h, w)
    resized = cv2.resize(gray, (int(w * scale), int(h * scale)))
    blurred = cv2.GaussianBlur(resized, (3, 3), 0)
    edges = cv2.Canny(blurred, 50, 150)

    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return False

    contours = sorted(contours, key=lambda c: cv2.arcLength(c, False), reverse=True)[:max_contours]
    rh, rw = resized.shape
    offset_x = cx - rw // 2
    offset_y = cy - rh // 2

    for cnt in contours:
        if cv2.arcLength(cnt, False) < 16:
            continue
        approx = cv2.approxPolyDP(cnt, 1.3, False)
        pts = [(int(offset_x + pt[0][0]), int(offset_y + pt[0][1])) for pt in approx]
        if len(pts) >= 2:
            _draw_polyline(pts, duration=0.002)

    return True


def _fetch_fast_lineart(query: str, cx: int, cy: int) -> bool:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    # 1. Google Images Line-Art filter (accurate query match + fast tbn thumbnails)
    try:
        q = urllib.parse.quote(f"{query} line drawing")
        r = requests.get(
            f"https://www.google.com/search?tbm=isch&tbs=itp:lineart&q={q}",
            headers=headers,
            timeout=3.5,
        )
        if r.status_code == 200:
            urls = re.findall(r'https://encrypted-tbn0\.gstatic\.com/images\?q=tbn:[^"&\\]+', r.text)
            for u in urls[:5]:
                try:
                    img_r = requests.get(u.replace("\\u003d", "=").replace("&amp;", "&"), headers=headers, timeout=2.5)
                    if img_r.status_code == 200 and len(img_r.content) > 1500:
                        arr = np.frombuffer(img_r.content, dtype=np.uint8)
                        gray = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
                        if gray is not None and float(np.mean(gray)) > 150.0:
                            return _trace_gray_image(gray, cx, cy, target_size=460, max_contours=180)
                except Exception:
                    continue
    except Exception:
        pass

    # 2. Bing fallback (without overly strict photo-linedrawing filter)
    try:
        q = urllib.parse.quote(f"{query} coloring page outline")
        r = requests.get(f"https://www.bing.com/images/async?q={q}&first=1&count=5", headers=headers, timeout=3.5)
        if r.status_code == 200:
            urls = re.findall(r'https://tse[0-9]+\.mm\.bing\.net/th[^"&\\]+', r.text)
            for u in urls[:4]:
                try:
                    img_r = requests.get(u.replace("&amp;", "&"), headers=headers, timeout=2.5)
                    if img_r.status_code == 200 and len(img_r.content) > 1500:
                        arr = np.frombuffer(img_r.content, dtype=np.uint8)
                        gray = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
                        if gray is not None and float(np.mean(gray)) > 160.0:
                            return _trace_gray_image(gray, cx, cy, target_size=460, max_contours=180)
                except Exception:
                    continue
    except Exception:
        pass
    return False


def _generate_svg_3d_drawing(query: str, cx: int, cy: int) -> bool:
    try:
        import os, config
        groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
        if not groq_key:
            return False
        prompt = (
            f"Generate a rich, detailed 3D-perspective line-art SVG of '{query}' on a 512x512 canvas. "
            "Include 15 to 35 distinct <path>, <polygon>, <rect>, <circle>, and <line> elements for all major parts, "
            "foreground/background elements, and 3D depth/perspective edges. "
            "Use ONLY black outlines (stroke='#000000' fill='none' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'). "
            "Return ONLY raw <svg viewBox='0 0 512 512' xmlns='http://www.w3.org/2000/svg'>...</svg> with no markdown or text."
        )
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
            json={
                "model": "openai/gpt-oss-120b",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 3500,
                "temperature": 0.2,
            },
            timeout=12,
        )
        if r.status_code != 200:
            return False
        raw = r.json()["choices"][0]["message"]["content"]
        from paint_ai_engine import validate_svg
        safe_svg = validate_svg(raw)
        if not safe_svg:
            return False
        renderer = QSvgRenderer(QByteArray(safe_svg.encode("utf-8")))
        if not renderer.isValid():
            return False
        size = 512
        qimg = QImage(size, size, QImage.Format_RGBA8888)
        qimg.fill(Qt.white)
        painter = QPainter(qimg)
        renderer.render(painter)
        painter.end()
        arr = np.frombuffer(qimg.bits(), dtype=np.uint8).reshape((size, size, 4))
        gray = cv2.cvtColor(arr, cv2.COLOR_RGBA2GRAY)
        return _trace_gray_image(gray, cx, cy, target_size=440, max_contours=240)
    except Exception:
        return False


def _generate_ai_coloring_page(query: str, cx: int, cy: int) -> bool:
    prompt = (
        f"black and white coloring book line art diagram of {query}, "
        f"3d perspective, clean thick black outlines, pure white background, no shading"
    )
    encoded = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=512&height=512&nologo=true"
    print(f"[Paint] Generating 3D coloring outline for '{query}'...")

    resp = requests.get(url, timeout=35)
    if resp.status_code != 200 or len(resp.content) < 1000:
        return False

    arr = np.frombuffer(resp.content, dtype=np.uint8)
    gray = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        return False

    return _trace_gray_image(gray, cx, cy, target_size=460, max_contours=110)


def _trace_iconify_fallback(query: str, cx: int, cy: int) -> bool:
    preferred_prefixes = ("openmoji:", "icon-park-outline:", "tabler:", "lucide:", "game-icons:", "mdi:")
    resp = requests.get("https://api.iconify.design/search", params={"query": re.sub(r'^(?:3d|simple|cute|big|small)\s+', '', query.strip()), "limit": 15}, timeout=8)
    icons = resp.json().get("icons", [])
    if not icons:
        return False

    chosen = next((ic for pref in preferred_prefixes for ic in icons if ic.startswith(pref)), icons[0])
    prefix, name = chosen.split(":", 1)
    svg_resp = requests.get(f"https://api.iconify.design/{prefix}/{name}.svg?height=360", timeout=8)
    if svg_resp.status_code != 200:
        return False

    renderer = QSvgRenderer(QByteArray(svg_resp.content))
    if not renderer.isValid():
        return False

    size = 380
    qimg = QImage(size, size, QImage.Format_RGBA8888)
    qimg.fill(Qt.white)
    painter = QPainter(qimg)
    renderer.render(painter)
    painter.end()

    arr = np.frombuffer(qimg.bits(), dtype=np.uint8).reshape((size, size, 4))
    gray = cv2.cvtColor(arr, cv2.COLOR_RGBA2GRAY)
    return _trace_gray_image(gray, cx, cy, target_size=360, max_contours=50)


def save_paint(filename: str = "") -> str:
    win = _get_paint_window()
    if not win:
        return "MS Paint is not open."
    try:
        if win.isMinimized:
            win.restore()
        win.activate()
        time.sleep(0.3)
    except Exception:
        pass

    pics_dir = Path.home() / "Pictures"
    pics_dir.mkdir(parents=True, exist_ok=True)
    if not filename.strip():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"mantis_paint_{stamp}.png"
    else:
        clean_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", filename.strip())
        filename = f"{clean_name}.png"

    save_path = pics_dir / filename
    pyautogui.hotkey("ctrl", "s")
    time.sleep(0.9)
    pyautogui.write(str(save_path), interval=0.02)
    pyautogui.press("enter")
    return f"Saved Paint drawing to {save_path}"


_LAST_STROKE_COUNT = 0


def _trace_color_layers(bgr: np.ndarray, cx: int, cy: int, left: int, top: int, width: int, height: int, target_size: int = 460) -> int:
    h, w = bgr.shape[:2]
    scale = target_size / max(h, w)
    resized = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    rh, rw = resized.shape[:2]
    offset_x, offset_y = cx - rw // 2, cy - rh // 2
    strokes = 0

    for cname, (r, g, b) in COLOR_RGB.items():
        if cname in {"white", "gray", "grey"}:
            continue
        target_bgr = np.array([b, g, r], dtype=np.float32)
        dist = np.linalg.norm(resized.astype(np.float32) - target_bgr, axis=2)
        mask = (dist < 75).astype(np.uint8) * 255
        if cv2.countNonZero(mask) < 120:
            continue
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = sorted(contours, key=lambda c: cv2.arcLength(c, False), reverse=True)[:25]
        if not contours or not _select_color_swatch(cname, left, top, width, height):
            continue
        for cnt in contours:
            if cv2.arcLength(cnt, False) < 14:
                continue
            approx = cv2.approxPolyDP(cnt, 2.0, False)
            pts = [(int(offset_x + pt[0][0]), int(offset_y + pt[0][1])) for pt in approx]
            if len(pts) >= 2:
                _draw_polyline(pts, duration=0.012)
                strokes += 1
    _select_color_swatch("black", left, top, width, height)
    return strokes


def draw_with_ai_engine(command: str) -> str:
    global _LAST_STROKE_COUNT
    from paint_ai_engine import generate_ai_image_bytes, load_drawing_history, parse_drawing_command, save_drawing_history

    low = (command or "").lower().strip(" .!?")
    if low in {"erase the last object", "erase last object", "undo last object"}:
        _ensure_paint_canvas()
        steps = max(1, min(_LAST_STROKE_COUNT, 40))
        for _ in range(steps):
            pyautogui.hotkey("ctrl", "z")
            time.sleep(0.02)
        return f"Erased last object ({steps} undo step(s))."

    if low in {"export png", "export as png", "save my drawing", "save drawing"}:
        return save_paint("")

    parsed = parse_drawing_command(command)
    if parsed["mode"] == "regenerate":
        hist = load_drawing_history()
        if not hist:
            return "No previous drawing to regenerate."
        last = hist[-1]
        parsed["subject"] = last.get("subject", parsed["subject"])
        parsed["style"] = last.get("style", "3d")
        parsed["enhanced_prompt"] = last.get("enhanced_prompt", parsed["subject"])
        parsed["is_colored"] = last.get("is_colored", False)

    cx, cy, left, top, width, height = _ensure_paint_canvas()
    if parsed["mode"] in {"new", "regenerate"} and "without clearing" not in low:
        pass
    if parsed["mode"] == "add":
        cy = max(top + 180, cy - 90) if "background" in low else cy

    img_bytes, backend = generate_ai_image_bytes(parsed["enhanced_prompt"])
    if img_bytes is not None:
        arr = np.frombuffer(img_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is not None:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            ok = _trace_gray_image(gray, cx, cy, target_size=460, max_contours=180)
            extra = _trace_color_layers(bgr, cx, cy, left, top, width, height) if parsed["is_colored"] else 0
            if ok:
                _LAST_STROKE_COUNT = 25 + extra
                save_drawing_history({
                    "subject": parsed["subject"],
                    "style": parsed["style"],
                    "enhanced_prompt": parsed["enhanced_prompt"],
                    "is_colored": parsed["is_colored"],
                    "backend": backend,
                })
                return f"Drew {parsed['subject']} ({parsed['style']} style via {backend}) in Paint."

    if _generate_svg_3d_drawing(parsed["subject"], cx, cy):
        _LAST_STROKE_COUNT = 20
        return f"Drew {parsed['subject']} (SVG fallback) in Paint."
    return f"Could not generate '{parsed['subject']}' ({backend})."


def draw_in_paint(shape: str) -> str:
    """Draws basic geometric shapes or traces 3D coloring-book diagrams stroke-by-stroke with the cursor."""
    s = shape.lower().strip()
    cx, cy, left, top, width, height = _ensure_paint_canvas()

    if any(w in s for w in ["clear", "erase"]):
        return paint_tool_action("clear")

    pen_color = None
    fill_color_name = None

    for cname in COLOR_RGB:
        if re.search(rf"\b(?:with|using|in)\s+(?:a\s+)?{re.escape(cname)}\s+(?:pen|pencil|brush|color|colour)\b", s):
            pen_color = cname
            s = re.sub(rf"\b(?:with|using|in)\s+(?:a\s+)?{re.escape(cname)}\s+(?:pen|pencil|brush|color|colour)\b", "", s).strip()
            break

    if not pen_color:
        for cname in COLOR_RGB:
            if re.search(rf"\b{re.escape(cname)}\b", s):
                fill_color_name = cname
                s = re.sub(rf"\b(and\s+)?colou?r\s+(it\s+)?(with\s+)?{re.escape(cname)}(\s+colou?r)?\b", "", s).strip()
                break

    if pen_color:
        _select_color_swatch(pen_color, left, top, width, height)

    try:
        if s in {"circle", "square", "rectangle", "triangle", "star", "heart"}:
            _draw_basic_shape(s, cx, cy)
            if fill_color_name:
                fill_with_color(fill_color_name, cx, cy)
                return f"Drew {s} and colored it {fill_color_name} in Paint."
            return f"Drew {s} in Paint."

        if _generate_ai_coloring_page(s, cx, cy) or _trace_iconify_fallback(s, cx, cy):
            if fill_color_name:
                fill_with_color(fill_color_name, cx, cy)
            return f"Drew {shape} in Paint."
        return f"Could not generate a drawing for '{s}'."
    except Exception as exc:
        return f"Failed to draw '{shape}' in Paint: {exc}"
    finally:
        if pen_color:
            _select_color_swatch("black", left, top, width, height)


if __name__ == "__main__":
    print(draw_in_paint("circle"))
    time.sleep(0.5)
    print(fill_with_color("yellow"))
    time.sleep(1.0)
    print(paint_tool_action("clear"))