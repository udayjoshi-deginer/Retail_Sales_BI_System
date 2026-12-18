
import pymysql
import streamlit as st

def get_db_connection():
    try:
        return pymysql.connect(
            host=st.secrets["DB_HOST"],
            user=st.secrets["DB_USER"],
            password=st.secrets["DB_PASSWORD"],
            database=st.secrets["DB_NAME"],
            port=int(st.secrets.get("DB_PORT", 3306)),
        )
    except Exception as e:
        st.error(f"Asli MySQL Error: {e}")
        return None
