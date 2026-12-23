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


def fit_font_to_box(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], bold: bool, max_ratio: float = 0.65):
    x0, y0, x1, y1 = box
    max_w = max(10, (x1 - x0) * 0.92)
    max_h = max(10, (y1 - y0) * max_ratio)

    hi = int(max_h)
    lo = 10
    best_font = load_font(lo, bold=bold)
    while lo <= hi:
        mid = (lo + hi) // 2
        f = load_font(mid, bold=bold)
        bbox = draw.textbbox((0, 0), text, font=f)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw <= max_w and th <= max_h:
            best_font = f
            lo = mid + 1
        else:
            hi = mid - 1
    return best_font


def draw_centered_text(draw: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int], font, fill):
    x0, y0, x1, y1 = box
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = x0 + (x1 - x0 - tw) / 2 - bbox[0]
    ty = y0 + (y1 - y0 - th) / 2 - bbox[1]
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
    cover_old_text: bool,
    show_guides: bool,
    offsets: dict,
) -> Image.Image:
    card = template.copy().convert("RGBA")
    w, h = card.size

    if photo is not None:
        card = paste_photo_autofit(card, photo, photo_box, radius=corner_radius)

    # Kotak teks di kartu kiri (sesuai proporsi template)
    name_box = (
        int(w * 0.085 + offsets["nx"]),
        int(h * 0.715 + offsets["ny"]),
        int(w * 0.415 + offsets["nx"]),
        int(h * 0.770 + offsets["ny"]),
    )
    role_box = (
        int(w * 0.085 + offsets["rx"]),
        int(h * 0.772 + offsets["ry"]),
        int(w * 0.415 + offsets["rx"]),
        int(h * 0.822 + offsets["ry"]),
    )
    id_box = (
        int(w * 0.145 + offsets["ix"]),
        int(h * 0.832 + offsets["iy"]),
        int(w * 0.355 + offsets["ix"]),
        int(h * 0.880 + offsets["iy"]),
    )

    draw = ImageDraw.Draw(card)

    if add_text:
        if cover_old_text:
            draw.rounded_rectangle(name_box, radius=10, fill=(5, 58, 128, 255))
            draw.rounded_rectangle(role_box, radius=6, fill=(255, 255, 255, 255))
            draw.rounded_rectangle(id_box, radius=10, fill=(5, 58, 128, 255))

        nama_clean = nama.strip().upper()
        jabatan_clean = jabatan.strip()
        id_clean = f"ID : {id_karyawan.strip()}"

        if nama_clean:
            f_name = fit_font_to_box(draw, nama_clean, name_box, bold=True, max_ratio=0.65)
            draw_centered_text(draw, nama_clean, name_box, f_name, fill=(255, 255, 255, 255))

        if jabatan_clean:
            f_role = fit_font_to_box(draw, jabatan_clean, role_box, bold=True, max_ratio=0.62)
            draw_centered_text(draw, jabatan_clean, role_box, f_role, fill=(10, 55, 115, 255))

        if id_karyawan.strip():
            f_id = fit_font_to_box(draw, id_clean, id_box, bold=True, max_ratio=0.62)
            draw_centered_text(draw, id_clean, id_box, f_id, fill=(255, 255, 255, 255))

    if show_guides:
        draw.rectangle(photo_box, outline=(255, 0, 0, 255), width=3)
        draw.rectangle(name_box, outline=(0, 255, 0, 255), width=2)
        draw.rectangle(role_box, outline=(255, 165, 0, 255), width=2)
        draw.rectangle(id_box, outline=(0, 255, 255, 255), width=2)

    return card


st.title("🪪 Kaumpandak City Waterpark — ID Card Generator")
st.caption("Upload foto pegawai dan atur posisi teks bila perlu.")

if not TEMPLATE_PATH.exists():
    st.error(f"Template tidak ditemukan di `{TEMPLATE_PATH}`.")
    st.stop()

template_img = Image.open(TEMPLATE_PATH).copy()
W, H = template_img.size
auto_box = detect_photo_box(template_img)

col_form, col_preview = st.columns([1, 1.35], gap="large")

with col_form:
    st.subheader("Upload & Data Karyawan")
    foto_file = st.file_uploader("Upload Foto Pegawai", type=["png", "jpg", "jpeg", "webp"])

    add_text = st.checkbox("Tulis ulang Nama / Jabatan / ID", value=True)
    cover_old_text = st.checkbox("Tutup teks lama pada template", value=True, disabled=not add_text)
    show_guides = st.checkbox("Tampilkan garis kotak panduan (untuk kalibrasi)", value=False)

    nama = st.text_input("Nama Karyawan", value="REZA MAULANA", disabled=not add_text)
    jabatan = st.text_input("Jabatan", value="Staff Operasional", disabled=not add_text)
    id_karyawan = st.text_input("ID Karyawan", value="KWP-03", disabled=not add_text)

    with st.expander("Kalibrasi Posisi Foto & Teks (px)", expanded=False):
        p_x0 = st.number_input("Foto X0", 0, W, auto_box[0])
        p_y0 = st.number_input("Foto Y0", 0, H, auto_box[1])
        p_x1 = st.number_input("Foto X1", 0, W, auto_box[2])
        p_y1 = st.number_input("Foto Y1", 0, H, auto_box[3])
        corner_radius = st.slider("Lengkungan Sudut Foto", 0, 40, 14)

        nx = st.slider("Geser Nama X", -150, 150, 0)
        ny = st.slider("Geser Nama Y", -150, 150, 0)
        rx = st.slider("Geser Jabatan X", -150, 150, 0)
        ry = st.slider("Geser Jabatan Y", -150, 150, 0)
        ix = st.slider("Geser ID X", -150, 150, 0)
        iy = st.slider("Geser ID Y", -150, 150, 0)

photo_img = Image.open(foto_file) if foto_file else None
offsets = {"nx": nx, "ny": ny, "rx": rx, "ry": ry, "ix": ix, "iy": iy}

result = generate_card(
    template=template_img,
    photo=photo_img,
    nama=nama,
    jabatan=jabatan,
    id_karyawan=id_karyawan,
    photo_box=(int(p_x0), int(p_y0), int(p_x1), int(p_y1)),
    corner_radius=corner_radius,
    add_text=add_text,
    cover_old_text=cover_old_text,
    show_guides=show_guides,
    offsets=offsets,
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
