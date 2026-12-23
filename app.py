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


def detect_left_card_bounds(arr: np.ndarray) -> tuple[int, int, int, int]:
    """Deteksi batas horizontal kartu kiri (depan) pada template."""
    h, w, _ = arr.shape
    mid_y = arr[int(h * 0.50), :, :]
    non_white = (mid_y[:, 0] < 245) | (mid_y[:, 1] < 245) | (mid_y[:, 2] < 245)
    runs = _find_runs(non_white, min_len=int(w * 0.20))
    if runs:
        x0, x1 = runs[0]
        return (x0, 0, x1, h)
    return (0, 0, int(w * 0.48), h)


def detect_photo_box(arr: np.ndarray, card_x0: int, card_x1: int) -> tuple[int, int, int, int]:
    """Deteksi kotak putih tempat foto di kartu kiri."""
    h, _, _ = arr.shape
    cx_mid = (card_x0 + card_x1) // 2
    roi_x0 = card_x0 + int((card_x1 - card_x0) * 0.16)
    roi_x1 = card_x0 + int((card_x1 - card_x0) * 0.84)
    roi_y0 = int(h * 0.26)
    roi_y1 = int(h * 0.68)

    roi = arr[roi_y0:roi_y1, roi_x0:roi_x1]
    white_mask = (roi[:, :, 0] > 235) & (roi[:, :, 1] > 235) & (roi[:, :, 2] > 235)

    r_runs = _find_runs(white_mask.mean(axis=1) > 0.60, min_len=30)
    c_runs = _find_runs(white_mask.mean(axis=0) > 0.60, min_len=30)

    if r_runs and c_runs:
        # Pilih run yang paling dekat tengah kartu
        best_c = min(c_runs, key=lambda r: abs((roi_x0 + (r[0] + r[1]) / 2) - cx_mid))
        ry0, ry1 = r_runs[0]
        return (roi_x0 + best_c[0], roi_y0 + ry0, roi_x0 + best_c[1], roi_y0 + ry1)

    cw = card_x1 - card_x0
    return (card_x0 + int(cw * 0.19), int(h * 0.30), card_x0 + int(cw * 0.81), int(h * 0.64))


def detect_text_boxes(arr: np.ndarray, card_x0: int, card_x1: int, photo_y1: int):
    """
    Deteksi otomatis:
    - name_box: bar biru lebar di bawah foto
    - role_box: kapsul putih tepat di bawah bar nama
    - id_box: kapsul biru kecil di bawah kapsul jabatan
    """
    h, _, _ = arr.shape
    cw = card_x1 - card_x0
    cx_mid = (card_x0 + card_x1) // 2

    search_y0 = max(photo_y1 + 6, int(h * 0.63))
    search_y1 = int(h * 0.88)
    roi = arr[search_y0:search_y1, card_x0:card_x1]

    # Mask biru tua/menengah (bar nama & kapsul ID)
    blue_mask = (roi[:, :, 2] > 100) & (roi[:, :, 2] > roi[:, :, 0] + 35)
    blue_runs = _find_runs(blue_mask.mean(axis=1) > 0.30, min_len=14)

    if len(blue_runs) >= 2:
        ny0, ny1 = blue_runs[0]
        iy0, iy1 = blue_runs[-1]

        name_y0, name_y1 = search_y0 + ny0, search_y0 + ny1
        id_y0, id_y1 = search_y0 + iy0, search_y0 + iy1

        # Lebar horizontal aktual bar nama
        name_row = blue_mask[ny0:ny1, :].mean(axis=0) > 0.35
        n_cols = _find_runs(name_row, min_len=20)
        if n_cols:
            best_n = min(n_cols, key=lambda r: abs((card_x0 + (r[0] + r[1]) / 2) - cx_mid))
            name_x0, name_x1 = card_x0 + best_n[0], card_x0 + best_n[1]
        else:
            name_x0, name_x1 = card_x0 + int(cw * 0.12), card_x1 - int(cw * 0.12)

        # Lebar horizontal aktual kapsul ID
        id_row = blue_mask[iy0:iy1, :].mean(axis=0) > 0.35
        i_cols = _find_runs(id_row, min_len=16)
        if i_cols:
            best_i = min(i_cols, key=lambda r: abs((card_x0 + (r[0] + r[1]) / 2) - cx_mid))
            id_x0, id_x1 = card_x0 + best_i[0], card_x0 + best_i[1]
        else:
            id_x0, id_x1 = cx_mid - int(cw * 0.24), cx_mid + int(cw * 0.24)

        name_box = (name_x0, name_y0, name_x1, name_y1)
        id_box = (id_x0, id_y0, id_x1, id_y1)
        role_box = (name_x0, name_y1 + 3, name_x1, max(name_y1 + 24, id_y0 - 3))
        return name_box, role_box, id_box

    # Fallback proporsi kartu kiri (sesuai referensi aaaa.png)
    name_box = (card_x0 + int(cw * 0.12), int(h * 0.665), card_x1 - int(cw * 0.12), int(h * 0.725))
    role_box = (card_x0 + int(cw * 0.12), int(h * 0.728), card_x1 - int(cw * 0.12), int(h * 0.780))
    id_box = (cx_mid - int(cw * 0.24), int(h * 0.795), cx_mid + int(cw * 0.24), int(h * 0.845))
    return name_box, role_box, id_box


def paste_photo_autofit(card: Image.Image, photo: Image.Image, box: tuple[int, int, int, int], radius: int = 16) -> Image.Image:
    x0, y0, x1, y1 = box
    target_w = max(1, x1 - x0)
    target_h = max(1, y1 - y0)

    photo = ImageOps.exif_transpose(photo).convert("RGBA")
    fitted = ImageOps.fit(
        photo,
        (target_w, target_h),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.22),
    )

    mask = Image.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (target_w, target_h)], radius=radius, fill=255)
    card.paste(fitted, (x0, y0), mask)
    return card


def fit_font_to_box(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], bold: bool, min_size: int, max_size: int):
    x0, y0, x1, y1 = box
    max_w = max(24, (x1 - x0) * 0.92)
    max_h = max(16, (y1 - y0) * 0.72)

    lo = max(14, min_size)
    hi = max(lo + 4, max_size)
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
    arr = np.array(card.convert("RGB"))
    h, w, _ = arr.shape

    card_x0, _, card_x1, _ = detect_left_card_bounds(arr)
    photo_box = detect_photo_box(arr, card_x0, card_x1)
    name_box, role_box, id_box = detect_text_boxes(arr, card_x0, card_x1, photo_box[3])

    if photo is not None:
        card = paste_photo_autofit(card, photo, photo_box, radius=16)

    draw = ImageDraw.Draw(card)

    nama_clean = nama.strip().upper()
    jabatan_clean = jabatan.strip()
    id_clean = id_karyawan.strip()

    if nama_clean:
        f_name = fit_font_to_box(draw, nama_clean, name_box, bold=True, min_size=18, max_size=max(30, int(h * 0.042)))
        draw_centered_text(draw, nama_clean, name_box, f_name, fill=(255, 255, 255, 255))

    if jabatan_clean:
        f_role = fit_font_to_box(draw, jabatan_clean, role_box, bold=True, min_size=16, max_size=max(26, int(h * 0.036)))
        draw_centered_text(draw, jabatan_clean, role_box, f_role, fill=(10, 55, 115, 255))

    if id_clean:
        id_text = id_clean if id_clean.upper().startswith("ID") else f"ID : {id_clean}"
        f_id = fit_font_to_box(draw, id_text, id_box, bold=True, min_size=14, max_size=max(24, int(h * 0.030)))
        draw_centered_text(draw, id_text, id_box, f_id, fill=(255, 255, 255, 255))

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
