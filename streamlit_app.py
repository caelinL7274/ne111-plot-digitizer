import csv
import hashlib
import io
import math

import streamlit as st
from PIL import Image, ImageDraw, ImageOps
from streamlit_image_coordinates import streamlit_image_coordinates

st.set_page_config(page_title="NE 111 Plot Digitizer", page_icon="📈", layout="wide")

st.title("NE 111 Plot Digitizer")
st.write("Upload a graph image, then calibrate it by clicking the origin and one reference point on each axis.")

uploaded_file = st.file_uploader(
    "Choose a plot image",
    type=["png", "jpg", "jpeg", "gif", "tif", "tiff"],
    help="Supported formats: PNG, JPG, GIF, and TIFF.",
)

if uploaded_file is None:
    st.info("Upload a plot image to begin.")
    st.stop()

try:
    image = Image.open(uploaded_file)
    image.seek(0)  # Use the first frame if the uploaded image is animated.
    image = ImageOps.exif_transpose(image).convert("RGB")
except (OSError, ValueError) as error:
    st.error(f"I couldn't read that image. Try another PNG, JPG, GIF, or TIFF file. Details: {error}")
    st.stop()

# Keep the coordinate surface a manageable size; all saved clicks refer to this image.
image.thumbnail((1000, 1000))
image_id = hashlib.sha256(uploaded_file.getvalue()).hexdigest()
if st.session_state.get("image_id") != image_id:
    st.session_state.image_id = image_id
    st.session_state.calibration_clicks = []
    st.session_state.calibration_done = False
    st.session_state.data_sets = []
    st.session_state.active_data_set = None

st.subheader("Calibrate the plot")
st.caption(f"Image size: {image.width} × {image.height} pixels. Click the requested location directly on the image.")

clicks = st.session_state.calibration_clicks
steps = [
    ("origin", "1 of 3 — Click the graph origin (the intersection of the axes)."),
    ("x_reference", "2 of 3 — Click a known point on the X axis, away from the origin."),
    ("y_reference", "3 of 3 — Click a known point on the Y axis, away from the origin."),
]

if not st.session_state.calibration_done:
    step_index = len(clicks)
    if step_index < len(steps):
        step_key, instruction = steps[step_index]
        st.info(instruction)
        marked_image = image.copy()
        draw = ImageDraw.Draw(marked_image)
        colors = [("origin", "red"), ("x_reference", "dodgerblue"), ("y_reference", "limegreen")]
        for (saved_x, saved_y), (label, color) in zip(clicks, colors):
            radius = 7
            draw.ellipse((saved_x - radius, saved_y - radius, saved_x + radius, saved_y + radius), fill=color, outline="white", width=2)
            draw.text((saved_x + 10, saved_y + 5), label.replace("_", " "), fill=color, stroke_width=2, stroke_fill="white")

        point = streamlit_image_coordinates(marked_image, key=f"calibration_{image_id}_{step_key}")
        if point is not None and point.get("x") is not None and point.get("y") is not None:
            px, py = int(point["x"]), int(point["y"])
            if 0 <= px < image.width and 0 <= py < image.height:
                clicks.append((px, py))
                st.session_state.calibration_clicks = clicks
                if len(clicks) == 3:
                    origin, x_point, y_point = clicks
                    vx = (x_point[0] - origin[0], x_point[1] - origin[1])
                    vy = (y_point[0] - origin[0], y_point[1] - origin[1])
                    determinant = vx[0] * vy[1] - vx[1] * vy[0]
                    if abs(determinant) < 1e-6:
                        st.session_state.calibration_clicks = []
                        st.error("Those three clicks are on a straight line. Please click the origin and distinct X- and Y-axis points.")
                    else:
                        st.session_state.calibration_done = True
                st.rerun()

if st.session_state.calibration_done:
    origin, x_point, y_point = st.session_state.calibration_clicks

    # Show the calibrated plot and the data-set control directly below it.
    final_image = image.copy()
    final_draw = ImageDraw.Draw(final_image)
    final_markers = [
        (origin, "origin", "red"),
        (x_point, "x reference", "dodgerblue"),
        (y_point, "y reference", "limegreen"),
    ]
    for (px, py), label, color in final_markers:
        radius = 7
        final_draw.ellipse((px - radius, py - radius, px + radius, py + radius), fill=color, outline="white", width=2)
        final_draw.text((px + 10, py + 5), label, fill=color, stroke_width=2, stroke_fill="white")
    st.image(final_image, caption="Calibrated plot", use_container_width=True)

    if st.session_state.active_data_set is None:
        if st.button("Start new data set", type="primary"):
            st.session_state.data_sets.append({"name": f"Data set {len(st.session_state.data_sets) + 1}", "points": []})
            st.session_state.active_data_set = len(st.session_state.data_sets) - 1
            st.rerun()
    else:
        st.info(f"Collecting points for {st.session_state.data_sets[st.session_state.active_data_set]['name']}. Click each point on the image below, then click Done.")

    st.success("Calibration complete! Enter the axis values, scales, and labels below.")

    with st.expander("Axis calibration settings", expanded=True):
        col_x, col_y = st.columns(2)
        with col_x:
            st.markdown("**X axis**")
            x_label = st.text_input("X-axis label", value="X", key="x_axis_label")
            x_scale = st.selectbox("X-axis scale", ["Linear", "Logarithmic"], key="x_scale")
            x_origin = st.number_input("X value at the origin click", value=0.0, key="x_origin")
            x_reference = st.number_input("X value at the X-axis reference click", value=1.0, key="x_reference")
        with col_y:
            st.markdown("**Y axis**")
            y_label = st.text_input("Y-axis label", value="Y", key="y_axis_label")
            y_scale = st.selectbox("Y-axis scale", ["Linear", "Logarithmic"], key="y_scale")
            y_origin = st.number_input("Y value at the origin click", value=0.0, key="y_origin")
            y_reference = st.number_input("Y value at the Y-axis reference click", value=1.0, key="y_reference")

    def transform_value(value, scale_name):
        if scale_name == "Logarithmic":
            if value <= 0:
                raise ValueError("Values on a logarithmic axis must be greater than zero.")
            return math.log10(value)
        return value

    def pixel_to_data(px, py):
        """Map an image pixel to calibrated data coordinates, including rotated axes."""
        x_origin_transformed = transform_value(x_origin, x_scale)
        x_reference_transformed = transform_value(x_reference, x_scale)
        y_origin_transformed = transform_value(y_origin, y_scale)
        y_reference_transformed = transform_value(y_reference, y_scale)
        if x_origin_transformed == x_reference_transformed:
            raise ValueError("The origin and X reference must have different X values.")
        if y_origin_transformed == y_reference_transformed:
            raise ValueError("The origin and Y reference must have different Y values.")

        vx = (x_point[0] - origin[0], x_point[1] - origin[1])
        vy = (y_point[0] - origin[0], y_point[1] - origin[1])
        determinant = vx[0] * vy[1] - vx[1] * vy[0]
        if abs(determinant) < 1e-6:
            raise ValueError("The calibration points do not define two distinct axes.")
        dx, dy = px - origin[0], py - origin[1]
        x_fraction = (dx * vy[1] - dy * vy[0]) / determinant
        y_fraction = (vx[0] * dy - vx[1] * dx) / determinant
        x_value_transformed = x_origin_transformed + x_fraction * (x_reference_transformed - x_origin_transformed)
        y_value_transformed = y_origin_transformed + y_fraction * (y_reference_transformed - y_origin_transformed)
        x_value = 10 ** x_value_transformed if x_scale == "Logarithmic" else x_value_transformed
        y_value = 10 ** y_value_transformed if y_scale == "Logarithmic" else y_value_transformed
        return x_value, y_value

    try:
        transform_value(x_origin, x_scale)
        transform_value(x_reference, x_scale)
        transform_value(y_origin, y_scale)
        transform_value(y_reference, y_scale)
        if transform_value(x_origin, x_scale) == transform_value(x_reference, x_scale):
            raise ValueError("The origin and X reference must have different X values.")
        if transform_value(y_origin, y_scale) == transform_value(y_reference, y_scale):
            raise ValueError("The origin and Y reference must have different Y values.")
        st.markdown(
            f"- Origin pixel: **{origin}** → data value **({x_origin:g}, {y_origin:g})**\n"
            f"- X reference pixel: **{x_point}** → **{x_label} = {x_reference:g}** ({x_scale.lower()})\n"
            f"- Y reference pixel: **{y_point}** → **{y_label} = {y_reference:g}** ({y_scale.lower()})"
        )
        calibration_error = None
    except (ValueError, OverflowError) as error:
        calibration_error = str(error)
        st.error(calibration_error)

    if st.session_state.active_data_set is not None:
        active_index = st.session_state.active_data_set
        active_set = st.session_state.data_sets[active_index]
        if st.button("Done", key=f"done_{active_index}"):
            st.session_state.active_data_set = None
            st.rerun()

        if calibration_error is None:
            digitizing_image = image.copy()
            digitizing_draw = ImageDraw.Draw(digitizing_image)
            for index, (px, py) in enumerate(active_set["points"], start=1):
                radius = 5
                digitizing_draw.ellipse((px - radius, py - radius, px + radius, py + radius), fill="orange", outline="white", width=2)
                digitizing_draw.text((px + 8, py + 4), str(index), fill="orange", stroke_width=2, stroke_fill="white")
            next_point_number = len(active_set["points"])
            point = streamlit_image_coordinates(
                digitizing_image,
                key=f"digitizing_{image_id}_{active_index}_{next_point_number}",
            )
            if point is not None and point.get("x") is not None and point.get("y") is not None:
                px, py = int(point["x"]), int(point["y"])
                if 0 <= px < image.width and 0 <= py < image.height:
                    try:
                        data_x, data_y = pixel_to_data(px, py)
                        active_set["points"].append({"pixel_x": px, "pixel_y": py, "x": data_x, "y": data_y})
                        st.session_state.data_sets[active_index] = active_set
                        st.rerun()
                    except (ValueError, OverflowError) as error:
                        st.error(f"Could not convert that point using the current calibration: {error}")
        else:
            st.warning("Fix the axis calibration settings before selecting points.")

    if st.session_state.data_sets:
        st.subheader("Digitized data")
        table_rows = []
        for data_set in st.session_state.data_sets:
            for point_index, saved_point in enumerate(data_set["points"], start=1):
                table_rows.append({
                    "Data set": data_set["name"],
                    "Point": point_index,
                    x_label: saved_point["x"],
                    y_label: saved_point["y"],
                })
        if table_rows:
            st.dataframe(table_rows, use_container_width=True, hide_index=True)
            csv_buffer = io.StringIO()
            writer = csv.DictWriter(csv_buffer, fieldnames=["Data set", "Point", x_label, y_label])
            writer.writeheader()
            writer.writerows(table_rows)
            st.download_button(
                "Download digitized points as CSV",
                data=csv_buffer.getvalue(),
                file_name="digitized_data.csv",
                mime="text/csv",
            )
        else:
            st.caption("No points have been collected yet.")

    if st.button("Calibrate again"):
        st.session_state.calibration_clicks = []
        st.session_state.calibration_done = False
        st.session_state.data_sets = []
        st.session_state.active_data_set = None
        st.rerun()

st.divider()
st.caption("NE 111 Fall 2026 term project")
