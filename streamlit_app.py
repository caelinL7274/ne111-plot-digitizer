import csv
import hashlib
import io
import math

import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageOps
from streamlit_image_coordinates import streamlit_image_coordinates

# NE-111 Project
# Caelin Leonard
# Submitted December 4th, 2026
# Streamlit public link available here:
# https://ne111-plot-digitizer-dfgbt6j6ghudcbmcezhz35.streamlit.app/

st.set_page_config(page_title="NE-111 Plot Digitizer", page_icon="📈", layout="wide")

st.title("NE-111 Plot Digitizer - Caelin Leonard")
st.write("Upload a graph image, calibrate its axes, then click points to digitize one or more datasets.")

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
    image.seek(0)
    image = ImageOps.exif_transpose(image).convert("RGB")
except (OSError, ValueError) as error:
    st.error(f"I couldn't read that image. Try another PNG, JPG, GIF, or TIFF file. Details: {error}")
    st.stop()

image.thumbnail((1000, 1000))
image_id = hashlib.sha256(uploaded_file.getvalue()).hexdigest()

if st.session_state.get("image_id") != image_id:
    st.session_state.image_id = image_id
    st.session_state.calibration_clicks = []
    st.session_state.calibration_done = False
    st.session_state.data_sets = []
    st.session_state.active_data_set = None

palette = ["orange", "magenta", "cyan", "yellow", "violet", "lime"]


def draw_marker(draw, px, py, label, color, radius=7):
    draw.ellipse(
        (px - radius, py - radius, px + radius, py + radius),
        fill=color,
        outline="white",
        width=2,
    )
    if label:
        draw.text(
            (px + radius + 3, py + 4),
            label,
            fill=color,
            stroke_width=2,
            stroke_fill="black",
        )


def plot_with_markers():
    result = image.copy()
    draw = ImageDraw.Draw(result)

    calibration_labels = [
        ("origin", "red"),
        ("X ref", "dodgerblue"),
        ("Y ref", "limegreen"),
    ]

    for (px, py), (label, color) in zip(
        st.session_state.calibration_clicks,
        calibration_labels,
    ):
        draw_marker(draw, px, py, label, color)

    for set_index, data_set in enumerate(st.session_state.data_sets):
        color = palette[set_index % len(palette)]
        for point_index, point in enumerate(data_set["points"], start=1):
            draw_marker(
                draw,
                point["pixel_x"],
                point["pixel_y"],
                str(point_index),
                color,
                radius=5,
            )

    return result


if not st.session_state.calibration_done:
    st.subheader("Calibrate the plot")
    st.caption(
        f"Image size: {image.width} × {image.height} pixels. "
        "Click the requested location on the image."
    )

    steps = [
        ("origin", "1 of 3 — Click the graph origin (the intersection of the axes)."),
        ("x_reference", "2 of 3 — Click a known point on the X axis, away from the origin."),
        ("y_reference", "3 of 3 — Click a known point on the Y axis, away from the origin."),
    ]

    clicks = st.session_state.calibration_clicks
    step_key, instruction = steps[len(clicks)]

    st.info(instruction)
    calibration_image = plot_with_markers()
    point = streamlit_image_coordinates(
        calibration_image,
        key=f"calibration_{image_id}_{step_key}",
    )

    if point is not None and point.get("x") is not None and point.get("y") is not None:
        px, py = int(point["x"]), int(point["y"])

        if 0 <= px < image.width and 0 <= py < image.height:
            clicks.append((px, py))
            st.session_state.calibration_clicks = clicks

            if len(clicks) == 3:
                origin, x_point, y_point = clicks
                vx = (
                    x_point[0] - origin[0],
                    x_point[1] - origin[1],
                )
                vy = (
                    y_point[0] - origin[0],
                    y_point[1] - origin[1],
                )
                determinant = vx[0] * vy[1] - vx[1] * vy[0]

                if abs(determinant) < 1e-6:
                    st.session_state.calibration_clicks = []
                    st.error(
                        "Those three clicks are on a straight line. "
                        "Please click the origin and distinct X- and Y-axis points."
                    )
                else:
                    st.session_state.calibration_done = True

            st.rerun()

    st.stop()

origin, x_point, y_point = st.session_state.calibration_clicks
active_index = st.session_state.active_data_set

st.subheader("Plot preview and digitizing")

if active_index is None:
    st.caption("Calibrated plot preview")
    # Use the same image-coordinate component as digitizing so the preview
    # retains the same rendered size before, during, and after data collection.
    streamlit_image_coordinates(
        plot_with_markers(),
        key=f"preview_{image_id}",
    )

    default_name = f"Data set {len(st.session_state.data_sets) + 1}"
    new_name = st.text_input(
        "New data set name",
        value=default_name,
        key=f"new_dataset_name_{len(st.session_state.data_sets)}",
    )

    start_col, selection_col, remove_col = st.columns([1, 2, 1])

    with start_col:
        start_new_data_set = st.button(
            "Start new data set",
            type="primary",
        )

    if st.session_state.data_sets:
        with selection_col:
            selected_dataset_index = st.selectbox(
                "Data set to remove",
                options=range(len(st.session_state.data_sets)),
                format_func=lambda index: st.session_state.data_sets[index]["name"],
                key=f"remove_dataset_selection_{len(st.session_state.data_sets)}",
                label_visibility="collapsed",
            )

        with remove_col:
            remove_data_set = st.button(
                "Remove data set",
                key=f"remove_dataset_{len(st.session_state.data_sets)}",
            )
    else:
        selected_dataset_index = None
        remove_data_set = False

        with selection_col:
            st.caption("No data sets to remove.")

        with remove_col:
            st.button(
                "Remove data set",
                key="remove_dataset_empty",
                disabled=True,
            )

    if start_new_data_set:
        st.session_state.data_sets.append({
            "name": new_name.strip() or default_name,
            "points": [],
        })
        st.session_state.active_data_set = len(st.session_state.data_sets) - 1
        st.rerun()

    if remove_data_set and selected_dataset_index is not None:
        st.session_state.data_sets.pop(selected_dataset_index)
        st.rerun()

else:
    active_set = st.session_state.data_sets[active_index]
    st.info(
        f"Collecting points for **{active_set['name']}**. "
        "Click each data point on the preview."
    )
    interactive_plot = plot_with_markers()
    point_number = len(active_set["points"])
    clicked_point = streamlit_image_coordinates(
        interactive_plot,
        key=f"digitizing_{image_id}_{active_index}_{point_number}",
    )

# Keep Undo and Done directly above the axis calibration settings.
if active_index is not None:
    undo_col, done_col = st.columns(2)

    with undo_col:
        if st.button(
            "Undo last point",
            key=f"undo_{active_index}",
            disabled=not active_set["points"],
        ):
            active_set["points"].pop()
            st.session_state.data_sets[active_index] = active_set
            st.rerun()

    with done_col:
        if st.button("Save data set", key=f"done_{active_index}"):
            st.session_state.active_data_set = None
            st.rerun()

st.success("Calibration complete. Review or adjust the settings below.")

with st.expander("Axis calibration settings", expanded=True):
    col_x, col_y = st.columns(2)

    with col_x:
        st.markdown("**X axis**")
        x_label = st.text_input("X-axis label", value="X", key="x_axis_label")
        x_scale = st.selectbox(
            "X-axis scale",
            ["Linear", "Logarithmic"],
            key="x_scale",
        )
        x_origin = st.number_input(
            "X value at the origin click",
            value=0.0,
            key="x_origin",
        )
        x_reference = st.number_input(
            "X value at the X-axis reference click",
            value=1.0,
            key="x_reference",
        )

    with col_y:
        st.markdown("**Y axis**")
        y_label = st.text_input("Y-axis label", value="Y", key="y_axis_label")
        y_scale = st.selectbox(
            "Y-axis scale",
            ["Linear", "Logarithmic"],
            key="y_scale",
        )
        y_origin = st.number_input(
            "Y value at the origin click",
            value=0.0,
            key="y_origin",
        )
        y_reference = st.number_input(
            "Y value at the Y-axis reference click",
            value=1.0,
            key="y_reference",
        )


def transform_value(value, scale_name):
    if scale_name == "Logarithmic":
        if value <= 0:
            raise ValueError(
                "Values on a logarithmic axis must be greater than zero."
            )
        return math.log10(value)
    return value


def pixel_to_data(px, py):
    """Map a pixel to data coordinates using the calibrated, possibly rotated axes."""
    x0 = transform_value(x_origin, x_scale)
    x1 = transform_value(x_reference, x_scale)
    y0 = transform_value(y_origin, y_scale)
    y1 = transform_value(y_reference, y_scale)

    if x0 == x1 or y0 == y1:
        raise ValueError(
            "The origin and reference values on each axis must be different."
        )

    vx = (x_point[0] - origin[0], x_point[1] - origin[1])
    vy = (y_point[0] - origin[0], y_point[1] - origin[1])
    determinant = vx[0] * vy[1] - vx[1] * vy[0]

    if abs(determinant) < 1e-6:
        raise ValueError(
            "The calibration points do not define two distinct axes."
        )

    dx, dy = px - origin[0], py - origin[1]
    x_fraction = (dx * vy[1] - dy * vy[0]) / determinant
    y_fraction = (vx[0] * dy - vx[1] * dx) / determinant

    transformed_x = x0 + x_fraction * (x1 - x0)
    transformed_y = y0 + y_fraction * (y1 - y0)

    data_x = 10 ** transformed_x if x_scale == "Logarithmic" else transformed_x
    data_y = 10 ** transformed_y if y_scale == "Logarithmic" else transformed_y

    return data_x, data_y


try:
    pixel_to_data(*origin)
    calibration_error = None
except (ValueError, OverflowError) as error:
    calibration_error = str(error)
    st.error(calibration_error)

if active_index is not None:
    if (
        clicked_point is not None
        and clicked_point.get("x") is not None
        and clicked_point.get("y") is not None
    ):
        px, py = int(clicked_point["x"]), int(clicked_point["y"])

        if (
            0 <= px < image.width
            and 0 <= py < image.height
            and calibration_error is None
        ):
            try:
                data_x, data_y = pixel_to_data(px, py)
                active_set["points"].append({
                    "pixel_x": px,
                    "pixel_y": py,
                    "x": data_x,
                    "y": data_y,
                })
                st.session_state.data_sets[active_index] = active_set
                st.rerun()
            except (ValueError, OverflowError) as error:
                st.error(
                    f"Could not convert that point using the current calibration: {error}"
                )

if st.session_state.data_sets:
    st.subheader("Digitized data")

    data_sets = st.session_state.data_sets
    row_count = max(
        (len(data_set["points"]) for data_set in data_sets),
        default=0,
    )

    column_headers = []
    column_values = []

    for data_set in data_sets:
        points = data_set["points"]

        column_headers.extend([
            (data_set["name"], x_label),
            (data_set["name"], y_label),
        ])

        x_values = [point["x"] for point in points]
        y_values = [point["y"] for point in points]

        column_values.extend([
            x_values + [None] * (row_count - len(x_values)),
            y_values + [None] * (row_count - len(y_values)),
        ])

    multi_index = pd.MultiIndex.from_tuples(column_headers)
    table_data = list(zip(*column_values)) if row_count else []
    digitized_table = pd.DataFrame(table_data, columns=multi_index)

    if row_count:
        st.dataframe(
            digitized_table,
            use_container_width=True,
            hide_index=True,
        )

        csv_buffer = io.StringIO()
        writer = csv.writer(csv_buffer)

        writer.writerow([
            data_set["name"]
            for data_set in data_sets
            for _ in range(2)
        ])

        writer.writerow([
            label
            for _ in data_sets
            for label in (x_label, y_label)
        ])

        for row in table_data:
            writer.writerow([
                "" if value is None else value
                for value in row
            ])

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
