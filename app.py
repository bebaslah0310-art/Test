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
    candidates = [
        BASE_DIR / "assets" / "fonts" / ("Bold.ttf" if bold else "Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def detect_photo_box(template: Image.Image) -> tuple[int, int, int, int]:
    arr = np.array(template.convert("RGB"))
    h, w, _ = arr.shape

    sx0, sx1 = int(w * 0.08), int(w * 0.42)
    sy0, sy1 = int(h * 0.25), int(h * 0.72)
    roi = arr[sy0:sy1, sx0:sx1]

    white_mask = (roi[:, :, 0] > 240) & (roi[:, :, 1] > 240) & (roi[:, :, 2] > 240)
    row_ratio = white_mask.mean(axis=1)
    col_ratio = white_mask.mean(axis=0)

    rows = np.where(row_ratio > 0.55)[0]
    cols = np.where(col_ratio > 0.55)[0]

    if len(rows) > 20 and len(cols) > 20:
        return (sx0 + int(cols[0]), sy0 + int(rows[0]), sx0 + int(cols[-1]), sy0 + int(rows[-1]))

    return (int(w * 0.145), int(h * 0.305), int(w * 0.355), int(h * 0.665))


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


def draw_centered_text(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], font, fill):
    x0, y0, x1, y1 = box
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = x0 + (x1 - x0 - tw) / 2
    ty = y0 + (y1 - y0 - th) / 2
    draw.text((tx, ty), text, font=font, fill=fill)


def generate_card(
    template: Image.Image,
    photo: Image.Image | None,
    nama: str,
    jabatan: str,
    id_karyawan: str,
    photo_box: tuple[int, int, int, int],
    corner_radius: int,
    add_text: bool,
) -> Image.Image:
    card = template.copy().convert("RGBA")

    if photo is not None:
        card = paste_photo_autofit(card, photo, photo_box, radius=corner_radius)

    if add_text:
        w, h = card.size
        draw = ImageDraw.Draw(card)

        name_box = (int(w * 0.115), int(h * 0.700), int(w * 0.385), int(h * 0.755))
        role_box = (int(w * 0.105), int(h * 0.762), int(w * 0.395), int(h * 0.815))
        id_box = (int(w * 0.155), int(h * 0.825), int(w * 0.345), int(h * 0.875))

        # Tutup teks lama pada template sebelum menulis teks baru
        draw.rounded_rectangle(name_box, radius=8, fill=(8, 63, 136, 255))
        draw.rounded_rectangle(role_box, radius=8, fill=(245, 248, 252, 255))
        draw.rounded_rectangle(id_box, radius=8, fill=(8, 63, 136, 255))

        font_name = load_font(int((name_box[3] - name_box[1]) * 0.52), bold=True)
        font_role = load_font(int((role_box[3] - role_box[1]) * 0.50), bold=False)
        font_id = load_font(int((id_box[3] - id_box[1]) * 0.52), bold=True)

        draw_centered_text(draw, nama.strip().upper(), name_box, font_name, fill=(255, 255, 255, 255))
        draw_centered_text(draw, jabatan.strip(), role_box, font_role, fill=(10, 55, 115, 255))
        draw_centered_text(draw, f"ID : {id_karyawan.strip()}", id_box, font_id, fill=(255, 255, 255, 255))

    return card


st.title("🪪 Kaumpandak City Waterpark — ID Card Generator")
st.caption("Upload foto pegawai dan foto akan otomatis masuk serta menyesuaikan ukuran bingkai ID card.")

if not TEMPLATE_PATH.exists():
    st.error(f"Template tidak ditemukan di `{TEMPLATE_PATH}`.")
    st.stop()

template_img = Image.open(TEMPLATE_PATH).copy()
W, H = template_img.size
auto_box = detect_photo_box(template_img)

col_form, col_preview = st.columns([1, 1.35], gap="large")

with col_form:
    st.subheader("Upload & Data Karyawan")
    foto_file = st.file_uploader(
        "Upload Foto Pegawai (otomatis masuk & menyesuaikan bingkai)",
        type=["png", "jpg", "jpeg", "webp"],
    )

    add_text = st.checkbox("Tulis ulang Nama / Jabatan / ID", value=True)
    nama = st.text_input("Nama Karyawan", value="REZA MAULANA", disabled=not add_text)
    jabatan = st.text_input("Jabatan", value="Staff Operasional", disabled=not add_text)
    id_karyawan = st.text_input("ID Karyawan", value="KWP-03", disabled=not add_text)

    with st.expander("Penyesuaian Halus Kotak Foto (opsional)", expanded=False):
        st.caption(f"Terdeteksi otomatis: {auto_box} dari ukuran {W}×{H} px")
        p_x0 = st.number_input("X0 (Kiri)", 0, W, auto_box[0])
        p_y0 = st.number_input("Y0 (Atas)", 0, H, auto_box[1])
        p_x1 = st.number_input("X1 (Kanan)", 0, W, auto_box[2])
        p_y1 = st.number_input("Y1 (Bawah)", 0, H, auto_box[3])
        corner_radius = st.slider("Lengkungan Sudut Foto", 0, 40, 14)

photo_img = Image.open(foto_file) if foto_file else None
result = generate_card(
    template=template_img,
    photo=photo_img,
    nama=nama,
    jabatan=jabatan,
    id_karyawan=id_karyawan,
    photo_box=(int(p_x0), int(p_y0), int(p_x1), int(p_y1)),
    corner_radius=corner_radius,
    add_text=add_text,
)

with col_preview:
    st.subheader("Preview Hasil")
    st.image(result, width="stretch")

    buf = BytesIO()
    result.convert("RGB").save(buf, format="PNG", quality=95)
    st.download_button(
        label="⬇️ Download ID Card (PNG)",
        data=buf.getvalue(),
        file_name=f"ID_{(id_karyawan.strip() or 'karyawan')}_{nama.strip().replace(' ', '_')}.png",
        mime="image/png",
        type="primary",
    )
