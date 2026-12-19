import streamlit as st


def metric_card(title, value, description, color, icon):

    st.markdown(
        f"""
        <div style="
            background: linear-gradient(135deg, #17243a, #1e3150);
            border: 1px solid {color};
            border-radius: 14px;
            padding: 20px;
            min-height: 135px;
        ">
            <div style="font-size: 28px;">{icon}</div>
            <div style="
                color: #aabbd0;
                font-size: 14px;
                margin-top: 8px;
            ">{title}</div>
            <div style="
                color: {color};
                font-size: 32px;
                font-weight: 800;
                margin-top: 4px;
            ">{value}</div>
            <div style="
                color: #94a3b8;
                font-size: 12px;
            ">{description}</div>
        </div>
        """,
        unsafe_allow_html=True
    )


def section_header(title, description=None):

    st.markdown(
        f"""
        <h3 style="color:#e2e8f0; margin-bottom:4px;">
            {title}
        </h3>
        """,
        unsafe_allow_html=True
    )

    if description:
        st.caption(description)