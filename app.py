import streamlit as st
import pandas as pd
import plotly.express as px
import hashlib
import hmac
from datetime import datetime
from db_config import get_db_connection

# पेज सेटअप और टाइटल
st.set_page_config(page_title="Retail Sales BI System", layout="wide")
# Login or Password

App_Users = {
    "admin" : hashlib.sha256("admin123".encode()).hexdigest(),
}

if"logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.username = ""  

if not st.session_state.logged_in:
    st.title("Retail Sales Analytics - Login")
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")

        if submitted:
            hashed_password = hashlib.sha256(password.encode()).hexdigest()
            stored_hash = App_Users.get(username.strip())

            if stored_hash and hmac.compare_digest(stored_hash, hashed_password):
                st.session_state.logged_in = True
                st.session_state.username = username
                st.rerun()
            else:
                st.error("Invalid username or password.")
        st.stop()
st.sidebar.caption(f"Logged in as: {st.session_state.username}")
if st.sidebar.button("Logout"):
    st.session_state.logged_in = False
    st.session_state.username = ""
    st.rerun()
st.title("📊 Retail Sales Analytics & Business Intelligence System")

# ==========================================
# 1. Sidebar: CSV और Excel फ़ाइल अपलोडर
# ==========================================
st.sidebar.header("Data Management")
uploaded_file = st.sidebar.file_uploader(
    "Upload Sales File (CSV or Excel)", type=["csv", "xlsx", "xls"]
)

if uploaded_file is not None:
    try:
        if uploaded_file.name.lower().endswith(".csv"):
            try:
                df_upload = pd.read_csv(uploaded_file, encoding="utf-8")
            except UnicodeDecodeError:
                uploaded_file.seek(0)
                df_upload = pd.read_csv(uploaded_file, encoding="latin1")
        else:
            df_upload = pd.read_excel(uploaded_file)
    except Exception as e:
        st.sidebar.error(f"File read error: {e}")
        st.stop()

    # कॉलम के नामों को ऑटो-क्लीन करना ('Order ID' -> 'order_id', 'Sub-Category' -> 'sub_category')
    df_upload.columns = (
        df_upload.columns.str.strip()
        .str.lower()
        .str.replace(" ", "_", regex=False)
        .str.replace("-", "_", regex=False)
    )

    # डेट फ़ॉर्मेट सही करना (invalid date ko None rakhein taaki MySQL DATE error na aaye)
    if "order_date" in df_upload.columns:
        parsed_dates = pd.to_datetime(df_upload["order_date"], errors="coerce")
        df_upload["order_date"] = parsed_dates.dt.strftime("%Y-%m-%d").where(
            parsed_dates.notna(), None
        )

    st.sidebar.write("Preview:", df_upload.head(3))

    if st.sidebar.button("Insert Data into MySQL"):
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            # batch_label

            stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            batch_label = f"{uploaded_file.name}_{stamp}"

            sql = """
            INSERT INTO sales_transactions (
                    order_id, order_date, region, category, sub_category,
                    product_name, sales, quantity, discount, profit, upload_batch
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """

            rows_to_insert = []
            for _, row in df_upload.iterrows():
                order_date_val = row.get("order_date", None)
                if pd.isna(order_date_val) or order_date_val == "":
                    order_date_val = None

                sales_val = pd.to_numeric(row.get("sales", 0), errors="coerce")
                qty_val = pd.to_numeric(row.get("quantity", 0), errors="coerce")
                discount_val = pd.to_numeric(row.get("discount", 0), errors="coerce")
                profit_val = pd.to_numeric(row.get("profit", 0), errors="coerce")

                rows_to_insert.append(
                    (
                        str(row.get("order_id", "")),
                        order_date_val,
                        str(row.get("region", "")),
                        str(row.get("category", "")),
                        str(row.get("sub_category", "")),
                        str(row.get("product_name", "")),
                        0.0 if pd.isna(sales_val) else float(sales_val),
                        0 if pd.isna(qty_val) else int(qty_val),
                        0.0 if pd.isna(discount_val) else float(discount_val),
                        0.0 if pd.isna(profit_val) else float(profit_val), batch_label

                    )
                )

            cursor.executemany(sql, rows_to_insert)
            conn.commit()
            st.sidebar.success(f"{len(rows_to_insert)} rows inserted successfully!")
            st.rerun()
        except Exception as e:
            st.sidebar.error(f"Error: {e}")
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

# ==========================================
# 2. MySQL डेटाबेस से डेटा लोड करना
# ==========================================
try:
    conn = get_db_connection()
    batches_df = pd.read_sql(
        """
        SELECT upload_batch, MAX(uploaded_at) as lastest_time
        From sales_transactions
        GROUP BY upload_batch
        Order BY lastest_time DESC
        """,
        conn
    )
    batches = batches_df["upload_batch"].tolist()

    if batches:
        selected_batch = st.sidebar.selectbox(
            "dataset history(default: latest)",
            options=batches,
            index=0,
        )
        df = pd.read_sql(
            "SELECT * FROM sales_transactions WHERE upload_batch = %s",
            conn,
            params=(selected_batch,),
        )
    else:
        df = pd.DataFrame()
    conn.close()
except Exception as e:
    st.error(f"Database Connection Error: {e}")
    st.stop()
if df.empty:
    st.info("abhi database me koi data nahi hai . Sidebar se file upload karein.")
    st.stop()
# MySQL se aane wale column names ko bhi lowercase snake_case mein normalize karna
df.columns = (
    df.columns.str.strip()
    .str.lower()
    .str.replace(" ", "_", regex=False)
    .str.replace("-", "_", regex=False)
)



# ==========================================
# 3. Sidebar फ़िल्टर्स (Region और Category)
# ==========================================
st.sidebar.header("Filter Data")
region_options = df["region"].dropna().unique().tolist()
category_options = df["category"].dropna().unique().tolist()

regions = st.sidebar.multiselect(
    "Select Region:", options=region_options, default=region_options
)
categories = st.sidebar.multiselect(
    "Select Category:", options=category_options, default=category_options
)

df_filtered = df[(df["region"].isin(regions)) & (df["category"].isin(categories))]

if df_filtered.empty:
    st.warning("चुने गए फ़िल्टर के लिए कोई डेटा उपलब्ध नहीं है।")
    st.stop()

# ==========================================
# 4. मुख्य KPIs (Key Performance Indicators)
# ==========================================
total_sales = df_filtered["sales"].sum()
total_profit = df_filtered["profit"].sum()
total_orders = len(df_filtered)
profit_margin = (total_profit / total_sales * 100) if total_sales > 0 else 0

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Sales", f"₹{total_sales:,.2f}")
col2.metric("Total Profit", f"₹{total_profit:,.2f}")
col3.metric("Total Orders", f"{total_orders}")
col4.metric("Profit Margin", f"{profit_margin:.2f}%")

st.markdown("---")

# ==========================================
# 5. विज़ुअल चार्ट्स (Charts)
# ==========================================
chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.subheader("Sales by Region")
    sales_by_region = df_filtered.groupby("region", as_index=False)["sales"].sum()
    fig_region = px.bar(
        sales_by_region,
        x="region",
        y="sales",
        color="region",
        text_auto=".2s",
        template="plotly_dark",
    )
    st.plotly_chart(fig_region, use_container_width=True)

with chart_col2:
    st.subheader("Profit by Category")
    profit_by_cat = df_filtered.groupby("category", as_index=False)["profit"].sum()
    if (profit_by_cat["profit"] < 0).any():
        fig_cat = px.bar(
            profit_by_cat,
            x="category",
            y="profit",
            color="category",
            text_auto=".2s",
            template="plotly_dark",
        )
    else:
        fig_cat = px.pie(
            profit_by_cat,
            names="category",
            values="profit",
            hole=0.4,
            template="plotly_dark",
        )
    st.plotly_chart(fig_cat, use_container_width=True)

# ==========================================
# 6. सेल्स डेटा टेबल (Sales Data Table)
# ==========================================
st.subheader("Sales Data Table")
st.dataframe(df_filtered, use_container_width=True)
