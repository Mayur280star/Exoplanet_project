import streamlit as st
import numpy as np
import pandas as pd
import plotly.express as px
import os
import matplotlib.pyplot as plt

# -------------------------------
# CONFIG
# -------------------------------
st.set_page_config(page_title="Exoplanet Light Curve Dashboard",
                   layout="wide")

DATA_FOLDER = "processed_curves2"   # <-- unzip your curves here

# -------------------------------
# CACHED LOADER
# -------------------------------
@st.cache_data
def load_and_process_curves(data_folder: str):
    """Load and process all curves with caching."""
    records = []

    for file in os.listdir(data_folder):
        if file.endswith(".npz"):
            curve_id = file.replace(".npz", "")
            filepath = os.path.join(data_folder, file)

            try:
                data = np.load(filepath)
                keys = data.files

                if "time" in keys and "flux" in keys:
                    time = data["time"]
                    flux = data["flux"]

                    if len(time) > 0 and len(flux) > 0:
                        status = "Complete"
                        n_points = len(time)
                        time_range = f"{time.min():.2f} - {time.max():.2f}"
                    else:
                        status = "Incomplete"
                        n_points = 0
                        time_range = "-"
                else:
                    status = "Incomplete"
                    n_points = 0
                    time_range = "-"

            except Exception:
                status = "Erroneous"
                n_points = 0
                time_range = "-"

            records.append({
                "Curve_ID": curve_id,
                "Status": status,
                "n_points": n_points,
                "time_range": time_range
            })

    return pd.DataFrame(records)

# -------------------------------
# LOAD DATA (cached)
# -------------------------------
with st.spinner("Loading and processing curves..."):
    df = load_and_process_curves(DATA_FOLDER)

st.success("✅ Curves loaded and cached!")

# -------------------------------
# TOP METRICS
# -------------------------------
min_needed = 5000
completed_count = int((df["Status"] == "Complete").sum())
remaining_count = max(min_needed - completed_count, 0)
total_curves = len(df)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Completed Curves", completed_count)
col2.metric("Remaining Curves Needed", remaining_count)
col3.metric("Total Curves Processed", total_curves)
col4.metric("Minimum Curves Needed", min_needed)
st.markdown("---")

# -------------------------------
# PIE + BAR CHARTS
# -------------------------------
col1, col2 = st.columns(2)

with col1:
    st.subheader("Curve Processing Status")

    erroneous_count = int((df["Status"] == "Erroneous").sum())
    incomplete_count = max(min_needed - completed_count, 0)

    status_counts = pd.DataFrame({
        "Status": ["Complete", "Incomplete", "Erroneous"],
        "Count": [completed_count, incomplete_count, erroneous_count]
    })

    fig_pie = px.pie(status_counts, names="Status", values="Count",
                     color="Status", hole=0.4)
    st.plotly_chart(fig_pie, use_container_width=True)

with col2:
    st.subheader("Curve Length Distribution")
    fig_bar = px.histogram(df[df["n_points"] > 0], x="n_points", nbins=30,
                           title="Number of Points per Curve")
    st.plotly_chart(fig_bar, use_container_width=True)

# -------------------------------
# SIDEBAR – CURVE VIEWER
# -------------------------------
st.sidebar.title("Curve Explorer")

selected_curve = st.sidebar.selectbox("Select Curve ID", df["Curve_ID"])

if selected_curve:
    filepath = os.path.join(DATA_FOLDER, f"{selected_curve}.npz")
    try:
        data = np.load(filepath)
        if "time" in data and "flux" in data:
            time = data["time"]
            flux = data["flux"]

            st.sidebar.subheader("Light Curve Plot")
            fig, ax = plt.subplots()
            ax.plot(time, flux, ".", markersize=2, alpha=0.7)
            ax.set_xlabel("Time")
            ax.set_ylabel("Flux")
            ax.set_title(f"Curve {selected_curve}")
            st.sidebar.pyplot(fig)
    except:
        st.sidebar.error("Could not load curve data.")

# -------------------------------
# LIST OF CURVES
# -------------------------------
st.sidebar.markdown("---")
st.sidebar.subheader("List of Curve IDs")
st.sidebar.write(df["Curve_ID"].tolist())

# -------------------------------
# SQL-LIKE TABLE
# -------------------------------
st.subheader("Processed Curves Metadata")
st.dataframe(df, use_container_width=True)
