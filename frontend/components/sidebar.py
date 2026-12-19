import streamlit as st


def render_sidebar():

    st.sidebar.markdown(
        """
        <div style="padding:10px 0 20px 0;">
            <h1 style="color:#60a5fa; margin-bottom:0;">
                🔍 EVIDENCE EYE
            </h1>
            <p style="color:#94a3b8; font-size:12px;">
                DIGITAL FORENSIC ANALYSIS
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.sidebar.divider()

    st.sidebar.caption("OVERVIEW")

    if st.sidebar.button("🏠 Dashboard", use_container_width=True):
        st.session_state.page = "Dashboard"

    st.sidebar.divider()

    st.sidebar.caption("INVESTIGATION")

    if st.sidebar.button("➕ New Investigation", use_container_width=True):
        st.session_state.page = "New Investigation"

    if st.sidebar.button("📂 All Investigations", use_container_width=True):
        st.session_state.page = "All Investigations"

    st.sidebar.divider()

    st.sidebar.caption("ANALYSIS")

    if st.sidebar.button("🔴 Duplicate Files", use_container_width=True):
        st.session_state.page = "Duplicate Files"

    if st.sidebar.button("🖼️ Image Comparison", use_container_width=True):
        st.session_state.page = "Image Comparison"

    if st.sidebar.button("🛡️ Integrity Verification", use_container_width=True):
        st.session_state.page = "Integrity Verification"

    if st.sidebar.button("📋 File Metadata", use_container_width=True):
        st.session_state.page = "File Metadata"

    st.sidebar.divider()

    st.sidebar.caption("OUTPUT")

    if st.sidebar.button("📄 Reports", use_container_width=True):
        st.session_state.page = "Reports"

    return st.session_state.get("page", "Dashboard")