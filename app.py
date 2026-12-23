from io import BytesIO
from pathlib import Path
import numpy as np
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps

st.set_page_config(
    page_title="Kaumpandak ID Card Generator",
    page_icon="🪪",
    layout="wide",
)

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = BASE_DIR / "assets" / "template_idcard.png"


def load_font(size: int, bold: bool = False):
    size = max(14, int(size))
    candidates = [
        BASE_DIR / "assets" / "fonts" / ("Bold.ttf" if bold else "Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
    ]
    for p in candidates:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _find_runs(mask_1d: np.ndarray, min_len: int = 12):
    runs = []
    start = None
    for i, val in enumerate(mask_1d):
        if val and start is None:
            start = i
        elif not val and start is not None:
            if i - start >= min_len:
                runs.append((start, i - 1))
            start = None
    if start is not None and len(mask_1d) - start >= min_len:
        runs.append((start, len(mask_1d) - 1))
    return runs


def detect_photo_box(arr: np.ndarray) -> tuple[int, int, int, int]:
    h, w, _ = arr.shape
    roi_x0, roi_x1 = int(w * 0.14), int(w * 0.44)
    roi_y0, roi_y1 = int(h * 0.25), int(h * 0.68)
    roi = arr[roi_y0:roi_y1, roi_x0:roi_x1]

    white_mask = (roi[:, :, 0] > 235) & (roi[:, :, 1] > 235) & (roi[:, :, 2] > 235)
    r_runs = _find_runs(white_mask.mean(axis=1) > 0.60, min_len=30)
    c_runs = _find_runs(white_mask.mean(axis=0) > 0.60, min_len=30)

    if r_runs and c_runs:
        ry0, ry1 = r_runs[0]
        cx0, cx1 = c_runs[0]
        return (roi_x0 + cx0, roi_y0 + ry0, roi_x0 + cx1, roi_y0 + ry1)

    return (int(w * 0.185), int(h * 0.285), int(w * 0.385), int(h * 0.645))


def detect_bars_on_left_card(arr: np.ndarray, photo_box: tuple[int, int, int, int]):
    h, w, _ = arr.shape
    px0, _, px1, py1 = photo_box
    card_center_x = (px0 + px1) // 2
    card_w = max(120, px1 - px0)

    x0_search = max(0, card_center_x - int(card_w * 0.90))
    x1_search = min(w, card_center_x + int(card_w * 0.90))
    y0_search = max(py1 + 6, int(h * 0.64))
    y1_search = int(h * 0.88)

    roi = arr[y0_search:y1_search, x0_search:x1_search]
    blue_mask = (roi[:, :, 2] > 105) & (roi[:, :, 2] > roi[:, :, 0] + 35)
    row_runs = _find_runs(blue_mask.mean(axis=1) > 0.25, min_len=14)

    bar_half = int(card_w * 0.82)
    if len(row_runs) >= 2:
        ny0, ny1 = row_runs[0]
        iy0, iy1 = row_runs[-1]
        name_y0, name_y1 = y0_search + ny0, y0_search + ny1
        id_y0, id_y1 = y0_search + iy0, y0_search + iy1

        id_cols = _find_runs(blue_mask[iy0:iy1, :].mean(axis=0) > 0.35, min_len=20)
        if id_cols:
            best_id = min(id_cols, key=lambda r: abs((x0_search + (r[0] + r[1]) / 2) - card_center_x))
            ix0, ix1 = x0_search + best_id[0], x0_search + best_id[1]
        else:
            ix0 = card_center_x - int(card_w * 0.45)
            ix1 = card_center_x + int(card_w * 0.45)

        name_bar = (card_center_x - bar_half, name_y0, card_center_x + bar_half, name_y1)
        role_bar = (card_center_x - bar_half, name_y1 + 2, card_center_x + bar_half, max(name_y1 + 18, id_y0 - 2))
        id_bar = (ix0, id_y0, ix1, id_y1)
        return name_bar, role_bar, id_bar

    name_bar = (card_center_x - bar_half, int(h * 0.665), card_center_x + bar_half, int(h * 0.725))
    role_bar = (card_center_x - bar_half, int(h * 0.728), card_center_x + bar_half, int(h * 0.780))
    id_bar = (card_center_x - int(card_w * 0.45), int(h * 0.795), card_center_x + int(card_w * 0.45), int(h * 0.845))
    return name_bar, role_bar, id_bar


def paste_photo_autofit(card: Image.Image, photo: Image.Image, box: tuple[int, int, int, int], radius: int = 18) -> Image.Image:
    x0, y0, x1, y1 = box
    target_w = max(1, x1 - x0)
    target_h = max(1, y1 - y0)

    photo = ImageOps.exif_transpose(photo).convert("RGBA")
    fitted = ImageOps.fit(
        photo,
        (target_w, target_h),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.20),
    )

    mask = Image.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (target_w, target_h)], radius=radius, fill=255)
    card.paste(fitted, (x0, y0), mask)
    return card


def measure_tracked_text(draw: ImageDraw.ImageDraw, text: str, font, tracking: float):
    chars = list(text)
    if not chars:
        return 0, 0, 0, 0
    widths = []
    min_top, max_bottom = 10**9, -(10**9)
    for ch in chars:
        bbox = draw.textbbox((0, 0), ch, font=font)
        widths.append(bbox[2] - bbox[0])
        min_top = min(min_top, bbox[1])
        max_bottom = max(max_bottom, bbox[3])
    total_w = sum(widths) + tracking * max(0, len(chars) - 1)
    total_h = max(1, max_bottom - min_top)
    return total_w, total_h, min_top, widths


def fit_tracked_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: tuple[int, int, int, int],
    bold: bool,
    min_size: int,
    max_size: int,
    tracking_ratio: float = 0.04,
    w_ratio: float = 0.90,
    h_ratio: float = 0.72,
):
    x0, y0, x1, y1 = box
    max_w = max(16, (x1 - x0) * w_ratio)
    max_h = max(14, (y1 - y0) * h_ratio)

    lo = max(12, min_size)
    hi = max(lo + 4, max_size)
    best_font = load_font(lo, bold=bold)
    best_tracking = lo * tracking_ratio

    while lo <= hi:
        mid = (lo + hi) // 2
        f = load_font(mid, bold=bold)
        trk = mid * tracking_ratio
        tw, th, _, _ = measure_tracked_text(draw, text, f, trk)
        if tw <= max_w and th <= max_h:
            best_font, best_tracking = f, trk
            lo = mid + 1
        else:
            hi = mid - 1
    return best_font, best_tracking


def draw_centered_tracked_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: tuple[int, int, int, int],
    font,
    tracking: float,
    fill,
    shadow_fill=None,
    shadow_offset=(0, 2),
):
    x0, y0, x1, y1 = box
    tw, th, min_top, widths = measure_tracked_text(draw, text, font, tracking)
    cursor_x = x0 + (x1 - x0 - tw) / 2
    base_y = y0 + (y1 - y0 - th) / 2 - min_top

    if shadow_fill is not None:
        sx, sy = shadow_offset
        cx = cursor_x + sx
        for ch, cw in zip(text, widths):
            draw.text((cx, base_y + sy), ch, font=font, fill=shadow_fill)
            cx += cw + tracking

    cx = cursor_x
    for ch, cw in zip(text, widths):
        draw.text((cx, base_y), ch, font=font, fill=fill)
        cx += cw + tracking


def generate_card(template: Image.Image, photo: Image.Image | None, nama: str, jabatan: str, id_karyawan: str) -> Image.Image:
    card = template.copy().convert("RGBA")
    arr = np.array(card.convert("RGB"))
    h, w, _ = arr.shape

    photo_box = detect_photo_box(arr)
    if photo is not None:
        card = paste_photo_autofit(card, photo, photo_box, radius=18)

    name_bar, role_bar, id_bar = detect_bars_on_left_card(arr, photo_box)
    draw = ImageDraw.Draw(card)

    nama_clean = nama.strip().upper()
    jabatan_clean = jabatan.strip()
    id_clean = id_karyawan.strip().upper()

    if nama_clean:
        f_name, t_name = fit_tracked_font(
            draw,
            nama_clean,
            name_bar,
            bold=True,
            min_size=22,
            max_size=max(42, int(h * 0.050)),
            tracking_ratio=0.06,
            w_ratio=0.88,
            h_ratio=0.68,
        )
        draw_centered_tracked_text(
            draw,
            nama_clean,
            name_bar,
            f_name,
            t_name,
            fill=(255, 255, 255, 255),
            shadow_fill=(4, 34, 82, 160),
            shadow_offset=(0, 2),
        )

    if jabatan_clean:
        f_role, t_role = fit_tracked_font(
            draw,
            jabatan_clean,
            role_bar,
            bold=True,
            min_size=18,
            max_size=max(34, int(h * 0.040)),
            tracking_ratio=0.02,
            w_ratio=0.88,
            h_ratio=0.66,
        )
        draw_centered_tracked_text(
            draw,
            jabatan_clean,
            role_bar,
            f_role,
            t_role,
            fill=(11, 56, 118, 255),
        )

    if id_clean:
        ix0, iy0, ix1, iy1 = id_bar
        id_w = ix1 - ix0
        # Jarak aman setelah label "ID :" bawaan template dan tepi kanan kapsul
        id_value_box = (ix0 + int(id_w * 0.37), iy0, ix1 - int(id_w * 0.06), iy1)
        f_id, t_id = fit_tracked_font(
            draw,
            id_clean,
            id_value_box,
            bold=True,
            min_size=15,
            max_size=max(26, int(h * 0.030)),
            tracking_ratio=0.04,
            w_ratio=0.92,
            h_ratio=0.66,
        )
        draw_centered_tracked_text(
            draw,
            id_clean,
            id_value_box,
            f_id,
            t_id,
            fill=(255, 255, 255, 255),
            shadow_fill=(4, 34, 82, 150),
            shadow_offset=(0, 1),
        )

    return card


st.title("🪪 Kaumpandak City Waterpark — ID Card Generator")
st.caption("Otomatis menyesuaikan foto dan teks ke template kosong.")

if not TEMPLATE_PATH.exists():
    st.error(f"Template tidak ditemukan di `{TEMPLATE_PATH}`.")
    st.stop()

template_img = Image.open(TEMPLATE_PATH).copy()

col_form, col_preview = st.columns([1, 1.35], gap="large")

with col_form:
    st.subheader("Data Karyawan")
    foto_file = st.file_uploader("Upload Foto Pegawai", type=["png", "jpg", "jpeg", "webp"])
    nama = st.text_input("Nama Karyawan", value="REZA MAULANA")
    jabatan = st.text_input("Jabatan", value="Staff Operasional")
    id_karyawan = st.text_input("ID Karyawan", value="KCW-003")

photo_img = Image.open(foto_file) if foto_file else None
result = generate_card(template_img, photo_img, nama, jabatan, id_karyawan)

with col_preview:
    st.subheader("Preview Hasil")
    st.image(result, width="stretch")

    buf = BytesIO()
    result.convert("RGB").save(buf, format="PNG", quality=95)
    st.download_button(
        label="⬇️ Download ID Card (PNG)",
        data=buf.getvalue(),
        file_name=f"ID_{(id_karyawan.strip() or 'karyawan')}_{(nama.strip().replace(' ', '_') or 'pegawai')}.png",
        mime="image/png",
        type="primary",
    )
