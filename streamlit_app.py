import streamlit as st
from PIL import Image, ImageOps

st.set_page_config(page_title="NE 111 Plot Digitizer", page_icon="📈", layout="wide")

st.title("NE 111 Plot Digitizer")
st.write("Upload a graph image to get started. Calibration and point digitizing can be added next.")

uploaded_file = st.file_uploader(
    "Choose a plot image",
    type=["png", "jpg", "jpeg", "gif", "tif", "tiff"],
    help="Supported formats: PNG, JPG, GIF, and TIFF.",
)

if uploaded_file is not None:
    try:
        image = Image.open(uploaded_file)
        image.seek(0)
        preview = ImageOps.exif_transpose(image).convert("RGB")
        st.subheader("Plot preview")
        st.image(preview, use_container_width=True)
        st.caption(f"Image size: {preview.width} × {preview.height} pixels")
    except (OSError, ValueError) as error:
        st.error(f"I couldn't read that image. Try another PNG, JPG, GIF, or TIFF file. Details: {error}")
else:
    st.info("Upload a plot image using the control above.")

st.divider()
st.caption("NE 111 Fall 2026 term project")
