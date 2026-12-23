from io import BytesIO
from pathlib import Path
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


def fit_font(draw: ImageDraw.ImageDraw, text: str, max_w: float, max_h: float, bold: bool, start_size: int, min_size: int = 14):
    size = start_size
    while size >= min_size:
        font = load_font(size, bold=bold)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_w and (bbox[3] - bbox[1]) <= max_h:
            return font
        size -= 1
    return load_font(min_size, bold=bold)


def draw_centered(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], font, fill):
    x0, y0, x1, y1 = box
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = x0 + (x1 - x0 - tw) / 2 - bbox[0]
    ty = y0 + (y1 - y0 - th) / 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=fill)


def paste_photo_autofit(card: Image.Image, photo: Image.Image, box: tuple[int, int, int, int], radius: int = 22) -> Image.Image:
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


def generate_card(template: Image.Image, photo: Image.Image | None, nama: str, jabatan: str, id_karyawan: str) -> Image.Image:
    card = template.copy().convert("RGBA")
    w, h = card.size
    draw = ImageDraw.Draw(card)

    # Batas kartu kiri (depan) pada template polos
    cx0, cx1 = int(w * 0.025), int(w * 0.475)
    card_mid = (cx0 + cx1) // 2
    card_w = cx1 - cx0

    # 1. Bingkai foto putih + border biru tua
    pw = int(card_w * 0.46)
    ph = int(h * 0.33)
    px0 = card_mid - pw // 2
    py0 = int(h * 0.275)
    px1 = px0 + pw
    py1 = py0 + ph
    photo_box = (px0, py0, px1, py1)

    draw.rounded_rectangle(
        (px0 - 6, py0 - 6, px1 + 6, py1 + 6),
        radius=28,
        fill=(255, 255, 255, 255),
        outline=(8, 72, 165, 255),
        width=6,
    )
    if photo is not None:
        card = paste_photo_autofit(card, photo, photo_box, radius=22)

    # 2. Text box Nama (bar biru tua)
    bar_w = int(card_w * 0.80)
    nx0 = card_mid - bar_w // 2
    nx1 = card_mid + bar_w // 2
    ny0 = int(h * 0.645)
    ny1 = int(h * 0.703)
    draw.rounded_rectangle((nx0, ny0, nx1, ny1), radius=16, fill=(7, 56, 128, 255))

    nama_clean = nama.strip().upper()
    if nama_clean:
        f_name = fit_font(draw, nama_clean, bar_w * 0.90, (ny1 - ny0) * 0.66, bold=True, start_size=int(h * 0.036), min_size=18)
        draw_centered(draw, nama_clean, (nx0, ny0, nx1, ny1), f_name, (255, 255, 255, 255))

    # 3. Text box Jabatan (kapsul biru muda/putih)
    ry0 = ny1 + 2
    ry1 = int(h * 0.752)
    draw.rounded_rectangle((nx0, ry0, nx1, ry1), radius=14, fill=(232, 243, 253, 255))

    jabatan_clean = jabatan.strip()
    if jabatan_clean:
        f_role = fit_font(draw, jabatan_clean, bar_w * 0.86, (ry1 - ry0) * 0.60, bold=False, start_size=int(h * 0.028), min_size=16)
        draw_centered(draw, jabatan_clean, (nx0, ry0, nx1, ry1), f_role, (14, 54, 110, 255))

    # 4. Text box ID (kapsul biru tua + garis tipis kiri-kanan)
    id_w = int(card_w * 0.46)
    ix0 = card_mid - id_w // 2
    ix1 = card_mid + id_w // 2
    iy0 = int(h * 0.778)
    iy1 = int(h * 0.826)
    id_mid_y = (iy0 + iy1) // 2

    line_len = int(card_w * 0.11)
    draw.line((ix0 - line_len - 12, id_mid_y, ix0 - 12, id_mid_y), fill=(12, 68, 148, 255), width=3)
    draw.line((ix1 + 12, id_mid_y, ix1 + line_len + 12, id_mid_y), fill=(12, 68, 148, 255), width=3)
    draw.rounded_rectangle((ix0, iy0, ix1, iy1), radius=18, fill=(7, 56, 128, 255))

    id_clean = id_karyawan.strip().upper()
    if id_clean:
        id_text = id_clean if id_clean.startswith("ID") else f"ID : {id_clean}"
        f_id = fit_font(draw, id_text, id_w * 0.88, (iy1 - iy0) * 0.58, bold=True, start_size=int(h * 0.023), min_size=14)
        draw_centered(draw, id_text, (ix0, iy0, ix1, iy1), f_id, (255, 255, 255, 255))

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
