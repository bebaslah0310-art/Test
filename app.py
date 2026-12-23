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


def paste_photo_autofit(card: Image.Image, photo: Image.Image, box: tuple[int, int, int, int], radius: int = 18) -> Image.Image:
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

    # 1. Foto otomatis masuk ke bingkai putih (kartu kiri)
    photo_box = (int(w * 0.185), int(h * 0.282), int(w * 0.388), int(h * 0.642))
    if photo is not None:
        card = paste_photo_autofit(card, photo, photo_box, radius=18)

    # 2. Nama (bar biru atas)
    nama_clean = nama.strip().upper()
    if nama_clean:
        nx0, ny0, nx1, ny1 = int(w * 0.125), int(h * 0.668), int(w * 0.448), int(h * 0.728)
        f_name = fit_font(draw, nama_clean, (nx1 - nx0) * 0.92, (ny1 - ny0) * 0.72, bold=True, start_size=int(h * 0.036), min_size=18)
        bbox = draw.textbbox((0, 0), nama_clean, font=f_name)
        tx = nx0 + ((nx1 - nx0) - (bbox[2] - bbox[0])) / 2 - bbox[0]
        ty = ny0 + ((ny1 - ny0) - (bbox[3] - bbox[1])) / 2 - bbox[1]
        draw.text((tx, ty), nama_clean, font=f_name, fill=(255, 255, 255, 255))

    # 3. Jabatan (kapsul putih tengah - font lebih halus & lega)
    jabatan_clean = jabatan.strip()
    if jabatan_clean:
        rx0, ry0, rx1, ry1 = int(w * 0.125), int(h * 0.728), int(w * 0.448), int(h * 0.782)
        f_role = fit_font(draw, jabatan_clean, (rx1 - rx0) * 0.86, (ry1 - ry0) * 0.66, bold=False, start_size=int(h * 0.028), min_size=15)
        bbox = draw.textbbox((0, 0), jabatan_clean, font=f_role)
        tx = rx0 + ((rx1 - rx0) - (bbox[2] - bbox[0])) / 2 - bbox[0]
        ty = ry0 + ((ry1 - ry0) - (bbox[3] - bbox[1])) / 2 - bbox[1]
        draw.text((tx, ty), jabatan_clean, font=f_role, fill=(14, 54, 110, 255))

    # 4. ID (sejajar di sebelah kanan "ID :" pada kapsul bawah)
    id_clean = id_karyawan.strip().upper()
    if id_clean:
        ix0, iy0, ix1, iy1 = int(w * 0.278), int(h * 0.794), int(w * 0.398), int(h * 0.842)
        f_id = fit_font(draw, id_clean, (ix1 - ix0) * 0.94, (iy1 - iy0) * 0.65, bold=True, start_size=int(h * 0.021), min_size=12)
        bbox = draw.textbbox((0, 0), id_clean, font=f_id)
        tx = ix0 + ((ix1 - ix0) - (bbox[2] - bbox[0])) / 2 - bbox[0]
        ty = iy0 + ((iy1 - iy0) - (bbox[3] - bbox[1])) / 2 - bbox[1]
        draw.text((tx, ty), id_clean, font=f_id, fill=(255, 255, 255, 255))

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
