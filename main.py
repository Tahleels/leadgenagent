import streamlit as st
import sys
import os

# Append current directory to sys.path to ensure local modules load correctly
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.settings import supabase
from agent.graph import graph
from ui.pages import show_home, show_loading, show_dashboard

st.set_page_config(page_title="Executive Intelligence Apollo", layout="wide", page_icon="📡")

# Custom UI CSS
st.markdown("""
    <style>
    .big-font {
        font-size: 3.5rem !important;
        font-weight: 800;
        background: -webkit-linear-gradient(#f9f9f9, #777);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        text-align: center;
        margin-bottom: -10px;
    }
    .sub-font {
        text-align: center;
        font-size: 1.2rem;
        color: #888;
        margin-bottom: 40px;
    }
    .stTextInput>div>div>input {
        font-size: 1.3rem;
        padding: 0.8rem;
        border-radius: 8px;
        background-color: #1e1e24;
        color: white;
    }
    .stButton>button {
        width: 100%;
        border-radius: 8px;
        background: linear-gradient(90deg, #4f46e5 0%, #3730a3 100%);
        color: white;
        font-weight: 600;
        border: none;
        padding: 0.8rem;
        transition: 0.3s;
    }
    .stButton>button:hover {
        background: linear-gradient(90deg, #6366f1 0%, #4338ca 100%);
        transform: scale(1.02);
    }
    </style>
    """, unsafe_allow_html=True)

if "stage" not in st.session_state:
    st.session_state.stage = "home"
if "niche_query" not in st.session_state:
    st.session_state.niche_query = ""

# State Router
if st.session_state.stage == "home":
    show_home()
elif st.session_state.stage == "loading":
    show_loading(graph)
elif st.session_state.stage == "dashboard":
    show_dashboard(supabase, graph)
