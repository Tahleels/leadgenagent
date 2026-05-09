import streamlit as st
import pandas as pd
from st_aggrid import AgGrid, GridOptionsBuilder, DataReturnMode
from streamlit_lottie import st_lottie
import requests
import time
from io import BytesIO

@st.cache_data
def load_lottieurl(url: str):
    try:
        r = requests.get(url)
        return r.json() if r.status_code == 200 else None
    except:
        return None

def run_agent_in_ui(niche: str, num_searches: int, graph_instance):
    config = {"configurable": {"thread_id": niche}}
    initial_state = {"target_niche": niche, "num_searches": num_searches}
    
    status_text = st.empty()
    progress_bar = st.progress(0)
    
    try:
        for i, event in enumerate(graph_instance.stream(initial_state, config, stream_mode="values")):
            lead = event.get("current_lead", {})
            name = lead.get("company_name", "")
            
            if name:
                status_text.info(f"Targeting logic executing on: **{name}**")
            else:
                status_text.info("Graph is prospecting for targets...")
                
            progress_bar.progress(min((i * 15) % 100, 95))
    except Exception as e:
        st.error(f"Agent error: {e}")
        
    progress_bar.progress(100)
    status_text.success("Graph execution paused for manual review! Finalizing matrix...")
    time.sleep(2)
    st.session_state.stage = "dashboard"

def show_home():
    st.markdown('<p class="big-font">Autonomous Extraction System</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-font">Discover, enrich, and map out your leads instantly with Gemini & LangGraph.</p>', unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        query = st.text_input("Enter your target niche configuration", placeholder="e.g. AI Startups in Bangalore", label_visibility="collapsed")
        num_searches = st.number_input("Number of domains to discover", min_value=1, max_value=100, value=10)
        
        st.write("")
        if st.button("Start Discovery \u2b50", use_container_width=True):
            if query:
                st.session_state.niche_query = query
                st.session_state.num_searches = num_searches
                st.session_state.stage = "loading"
                st.rerun()

def show_loading(graph_instance):
    st.markdown("<h2 style='text-align: center'>Initiating Search Protocol...</h2>", unsafe_allow_html=True)
    lottie_search = load_lottieurl("https://lottie.host/88afcf7b-03da-47df-bcbf-dc32b7baeae9/lB6149D266.json")
    if not lottie_search:
        lottie_search = load_lottieurl("https://assets5.lottiefiles.com/packages/lf20_t2b40d4u.json")
        
    if lottie_search:
         st_lottie(lottie_search, height=400, key="search_anim")
    
    with st.spinner("Compiling LangGraph nodes and navigating..."):
         run_agent_in_ui(st.session_state.niche_query, st.session_state.get("num_searches", 10), graph_instance)
         st.rerun()

def fetch_all_leads(supabase_client):
    if not supabase_client: return pd.DataFrame()
    res = supabase_client.table("leads").select("*").execute()
    return pd.DataFrame(res.data) if res.data else pd.DataFrame()

def show_dashboard(supabase_client, graph_instance):
    st.header("Executive Intelligence Grid")
    
    colA, colB, colC = st.columns([6, 2, 2])
    with colB:
        if st.button("Refresh Grid", use_container_width=True):
            st.rerun()
    with colC:
        if st.button("\u2b05 New Search", use_container_width=True):
            st.session_state.stage = "home"
            st.rerun()
            
    df = fetch_all_leads(supabase_client)
    if df.empty:
        st.info("No leads found in database. Please run the agent first.")
        return
        
    # --- UI Filters ---
    st.markdown("### Filters")
    f_col1, f_col2 = st.columns(2)
    with f_col1:
        niches = ["All"] + list(df['target_niche'].dropna().unique())
        selected_niche = st.selectbox("By Niche", niches, index=niches.index(st.session_state.niche_query) if st.session_state.niche_query in niches else 0)
    with f_col2:
        statuses = ["All"] + list(df['status'].dropna().unique())
        selected_status = st.selectbox("By Status", statuses, index=0)
        
    filtered_df = df.copy()
    if selected_niche != "All":
        filtered_df = filtered_df[filtered_df['target_niche'] == selected_niche]
    if selected_status != "All":
        filtered_df = filtered_df[filtered_df['status'] == selected_status]

    if filtered_df.empty:
        st.warning("No leads match the specified filters.")
        return
        
    display_cols = ["id", "company_name", "industry", "description", "lead_name", "lead_role", "website", "email", "phone", "status"]
    filtered_df = filtered_df[[c for c in display_cols if c in filtered_df.columns]]
    
    gb = GridOptionsBuilder.from_dataframe(filtered_df)
    gb.configure_pagination(paginationAutoPageSize=True)
    gb.configure_side_bar()
    gb.configure_selection('multiple', use_checkbox=True, header_checkbox=True)
    gb.configure_column("description", editable=True, wrapText=True, autoHeight=True, flex=3)
    gb.configure_column("industry", editable=True, flex=1)
    gb.configure_column("company_name", pinned="left", flex=1)
    gb.configure_column("status", editable=False)
    
    grid_options = gb.build()
    
    try:
        grid_response = AgGrid(
            filtered_df,
            gridOptions=grid_options,
            data_return_mode=DataReturnMode.AS_INPUT,
            update_on=['selectionChanged', 'cellValueChanged'], # fixes update_mode deprecation
            fit_columns_on_grid_load=True,
            theme='alpine',  # more robust theme
            height=500
        )
    except Exception as e:
        st.error(f"Error rendering AGGrid: {e}")
        return
    
    selected = grid_response.get('selected_rows', [])
    updated_df = grid_response.get('data', pd.DataFrame())
    
    st.markdown("### Action Center")
    col1, col2, col3 = st.columns([2, 2, 4])
    
    with col1:
        if st.button("✅ Approve Selected", use_container_width=True, type="primary"):
            process_lead_action(selected, "APPROVED", supabase_client, graph_instance)
            st.rerun()
            
    with col2:
        if st.button("❌ Reject Selected", use_container_width=True):
            process_lead_action(selected, "REJECTED", supabase_client, graph_instance)
            st.rerun()
            
    with col3:
        if isinstance(updated_df, pd.DataFrame) and not updated_df.empty:
            output = BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                updated_df.to_excel(writer, index=False, sheet_name='Leads')
            
            st.download_button(
                label="📥 Download Grid to Excel",
                data=output.getvalue(),
                file_name="apollo_leads_export.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

def process_lead_action(selected_rows, new_status, supabase_client, graph_instance):
    if selected_rows is None or len(selected_rows) == 0:
        st.warning("No rows selected!")
        return

    sel_records = selected_rows.to_dict('records') if isinstance(selected_rows, pd.DataFrame) else selected_rows
        
    for row in sel_records:
        if supabase_client:
            supabase_client.table("leads").update({
                "description": row.get("description", ""),
                "industry": row.get("industry", ""),
                "status": new_status
            }).eq("id", row.get("id")).execute()
        
        # Resume agent if it was pending
        if new_status in ["APPROVED", "REJECTED"]:
            try:
                thread_id = row.get("target_niche", st.session_state.niche_query)
                config = {"configurable": {"thread_id": thread_id}}
                state = graph_instance.get_state(config)
                if state.next:
                    graph_instance.invoke(None, config)
            except:
                pass
    st.success(f"Successfully marked {len(sel_records)} row(s) as {new_status}!")
