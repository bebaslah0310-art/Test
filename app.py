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
    size = max(10, int(size))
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


def detect_layout_boxes(template: Image.Image):
    """
    Deteksi otomatis kotak foto, bar nama, area jabatan, dan area ID
    pada kartu bagian depan (sisi kiri template kosong).
    """
    arr = np.array(template.convert("RGB"))
    h, w, _ = arr.shape

    # Batas horizontal kartu depan (kiri)
    card_x0, card_x1 = int(w * 0.04), int(w * 0.47)

    # 1. Kotak foto putih
    photo_roi = arr[int(h * 0.25) : int(h * 0.72), int(w * 0.08) : int(w * 0.42)]
    white_mask = (photo_roi[:, :, 0] > 240) & (photo_roi[:, :, 1] > 240) & (photo_roi[:, :, 2] > 240)
    r_runs = _find_runs(white_mask.mean(axis=1) > 0.55, min_len=30)
    c_runs = _find_runs(white_mask.mean(axis=0) > 0.55, min_len=30)

    if r_runs and c_runs:
        ry0, ry1 = r_runs[0]
        cx0, cx1 = c_runs[0]
        photo_box = (
            int(w * 0.08) + cx0,
            int(h * 0.25) + ry0,
            int(w * 0.08) + cx1,
            int(h * 0.25) + ry1,
        )
    else:
        photo_box = (int(w * 0.145), int(h * 0.305), int(w * 0.355), int(h * 0.665))

    # 2. Deteksi 2 bar biru (nama & ID) di bawah foto
    bar_roi = arr[int(h * 0.68) : int(h * 0.90), card_x0:card_x1]
    blue_mask = (bar_roi[:, :, 2] > 120) & (bar_roi[:, :, 2] > bar_roi[:, :, 0] + 45)
    bar_runs = _find_runs(blue_mask.mean(axis=1) > 0.35, min_len=16)

    if len(bar_runs) >= 2:
        ny0, ny1 = bar_runs[0]
        iy0, iy1 = bar_runs[-1]
        name_box = (int(w * 0.09), int(h * 0.68) + ny0, int(w * 0.42), int(h * 0.68) + ny1)
        id_box = (int(w * 0.15), int(h * 0.68) + iy0, int(w * 0.36), int(h * 0.68) + iy1)
        role_box = (int(w * 0.09), name_box[3] + 4, int(w * 0.42), id_box[1] - 4)
    else:
        name_box = (int(w * 0.09), int(h * 0.715), int(w * 0.42), int(h * 0.770))
        role_box = (int(w * 0.09), int(h * 0.772), int(w * 0.42), int(h * 0.822))
        id_box = (int(w * 0.15), int(h * 0.832), int(w * 0.36), int(h * 0.880))

    return photo_box, name_box, role_box, id_box


def paste_photo_autofit(card: Image.Image, photo: Image.Image, box: tuple[int, int, int, int], radius: int = 14) -> Image.Image:
    x0, y0, x1, y1 = box
    target_w = max(1, x1 - x0)
    target_h = max(1, y1 - y0)

    photo = ImageOps.exif_transpose(photo).convert("RGBA")
    fitted = ImageOps.fit(
        photo,
        (target_w, target_h),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.25),
    )

    mask = Image.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (target_w, target_h)], radius=radius, fill=255)
    card.paste(fitted, (x0, y0), mask)
    return card


def fit_font_to_box(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], bold: bool, max_ratio: float = 0.62):
    x0, y0, x1, y1 = box
    max_w = max(10, (x1 - x0) * 0.90)
    max_h = max(10, (y1 - y0) * max_ratio)

    lo, hi = 10, int(max_h)
    best = load_font(lo, bold=bold)
    while lo <= hi:
        mid = (lo + hi) // 2
        f = load_font(mid, bold=bold)
        bbox = draw.textbbox((0, 0), text, font=f)
        if (bbox[2] - bbox[0]) <= max_w and (bbox[3] - bbox[1]) <= max_h:
            best = f
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def draw_centered_text(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], font, fill):
    x0, y0, x1, y1 = box
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = x0 + (x1 - x0 - tw) / 2 - bbox[0]
    ty = y0 + (y1 - y0 - th) / 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=fill)


def generate_card(template: Image.Image, photo: Image.Image | None, nama: str, jabatan: str, id_karyawan: str) -> Image.Image:
    card = template.copy().convert("RGBA")
    photo_box, name_box, role_box, id_box = detect_layout_boxes(card)

    if photo is not None:
        card = paste_photo_autofit(card, photo, photo_box, radius=14)

    draw = ImageDraw.Draw(card)

    nama_clean = nama.strip().upper()
    jabatan_clean = jabatan.strip()
    id_clean = id_karyawan.strip()

    if nama_clean:
        f_name = fit_font_to_box(draw, nama_clean, name_box, bold=True, max_ratio=0.62)
        draw_centered_text(draw, nama_clean, name_box, f_name, fill=(255, 255, 255, 255))

    if jabatan_clean:
        f_role = fit_font_to_box(draw, jabatan_clean, role_box, bold=True, max_ratio=0.60)
        draw_centered_text(draw, jabatan_clean, role_box, f_role, fill=(10, 55, 115, 255))

    if id_clean:
        # Geser sedikit ke kanan agar tidak menumpuk prefix "ID :" bawaan bar biru template
        ix0, iy0, ix1, iy1 = id_box
        id_value_box = (ix0 + int((ix1 - ix0) * 0.22), iy0, ix1, iy1)
        f_id = fit_font_to_box(draw, id_clean, id_value_box, bold=True, max_ratio=0.60)
        draw_centered_text(draw, id_clean, id_value_box, f_id, fill=(255, 255, 255, 255))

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
    id_karyawan = st.text_input("ID Karyawan", value="KWP-03")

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
