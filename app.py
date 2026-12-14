import streamlit as st
import pandas as pd
import plotly.express as px
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

st.set_page_config(page_title="Earthquake Monitoring", page_icon="🌍", layout="wide")
st.title("🌍 Global Earthquake Monitoring Dashboard")
st.caption("Pipeline: USGS API → PySpark (Google Colab) → Supabase PostgreSQL → Streamlit Cloud")

@st.cache_resource
def get_engine():
    cfg = st.secrets["database"]
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["dbname"],
        query={"sslmode": "require"},
    )
    return create_engine(url, pool_pre_ping=True)

@st.cache_data(ttl=60)
def load_data():
    engine = get_engine()
    with engine.connect() as conn:
        df_clean = pd.read_sql(
            text("SELECT * FROM public.earthquakes_clean ORDER BY event_time DESC"), conn
        )
        df_summary = pd.read_sql(
            text("SELECT * FROM public.earthquakes_summary ORDER BY total_events DESC"), conn
        )
    return df_clean, df_summary

if st.button("🔄 Refresh Data from Supabase"):
    st.cache_data.clear()

df_clean, df_summary = load_data()

# Kategori
mag_order = ["Minor", "Light", "Moderate", "Strong"]
depth_order = ["Shallow", "Intermediate", "Deep"]

def mag_category(m):
    if m < 3: return "Minor"
    if m < 4: return "Light"
    if m < 5: return "Moderate"
    return "Strong"

def depth_category(d):
    if pd.isna(d): return None
    if d < 70: return "Shallow"
    if d <= 300: return "Intermediate"
    return "Deep"

df_clean["magnitude_category"] = df_clean["magnitude"].apply(mag_category)
df_clean["depth_category"] = df_clean["depth_km"].apply(depth_category)

# Filter di sidebar
st.sidebar.header("Filter Data")
min_mag = st.sidebar.slider("Minimum Magnitude", 0.0, 8.0, 0.0, 0.5)
categories = st.sidebar.multiselect("Magnitude Category", mag_order, default=mag_order)
search_place = st.sidebar.text_input("Search Location (e.g., Alaska, Japan)")

filtered = df_clean[
    (df_clean["magnitude"] >= min_mag) & df_clean["magnitude_category"].isin(categories)
].copy()
if search_place:
    filtered = filtered[filtered["place"].str.contains(search_place, case=False, na=False)]

# KPI
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Events", len(filtered))
c2.metric("Average Magnitude", f"{filtered['magnitude'].mean():.2f}" if len(filtered) else "0.00")
c3.metric("Max Magnitude", f"{filtered['magnitude'].max():.2f}" if len(filtered) else "0.00")
c4.metric("Tsunami Alerts", int(filtered["tsunami"].fillna(0).sum()) if len(filtered) else 0)

# Grafik magnitudo dan peta
col_left, col_right = st.columns([1, 1.3])
with col_left:
    st.subheader("Events by Magnitude Category")
    mag_counts = (
        filtered["magnitude_category"].value_counts()
        .reindex(mag_order, fill_value=0)
        .rename_axis("magnitude_category")
        .reset_index(name="total_events")
    )
    st.plotly_chart(
        px.bar(mag_counts, x="magnitude_category", y="total_events",
               color="magnitude_category", text="total_events"),
        width="stretch",
    )
with col_right:
    st.subheader("Earthquake Epicenter Map")
    if len(filtered) > 0:
        st.map(filtered.rename(columns={"latitude": "lat", "longitude": "lon"}))

# Distribusi kedalaman
st.subheader("Depth Distribution")
depth_stats = (
    filtered.groupby("depth_category")
    .agg(total_events=("id", "count"), average_magnitude=("magnitude", "mean"))
    .reindex(depth_order)
    .rename_axis("depth_category")
    .reset_index()
)
depth_stats["total_events"] = depth_stats["total_events"].fillna(0).astype(int)
st.plotly_chart(
    px.bar(depth_stats, x="depth_category", y="total_events",
           color="depth_category", text="total_events"),
    width="stretch",
)
st.dataframe(depth_stats.round(2), width="stretch", hide_index=True)

st.subheader("Cleaned Earthquake Records")
st.dataframe(filtered, width="stretch")
