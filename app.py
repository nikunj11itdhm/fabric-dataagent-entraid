"""
Fabric Data Agent Chatbot — Microsoft Entra ID Authentication
Interactive Browser or Device Code login for user-identity-based access.
"""

import streamlit as st
from dotenv import load_dotenv
import os

from fabric_client import FabricAgentClient

load_dotenv()

# ── Config ────────────────────────────────────────────────────────────
TENANT_ID = os.getenv("TENANT_ID", "")
WORKSPACE_NAME = os.getenv("WORKSPACE_NAME", "")
AGENT_NAME = os.getenv("AGENT_NAME", "")
DATA_AGENT_URL = os.getenv("DATA_AGENT_URL", "")

# ── Page ──────────────────────────────────────────────────────────────
st.set_page_config(page_title="Fabric Agent – Entra ID", page_icon="🏭", layout="centered")

st.markdown(
    "<style>.block-container{max-width:820px} "
    "div[data-testid='stChatMessage']{font-size:.95rem}</style>",
    unsafe_allow_html=True,
)

# ── State ─────────────────────────────────────────────────────────────
for key, default in [("messages", []), ("client", None), ("connected", False)]:
    if key not in st.session_state:
        st.session_state[key] = default

# ── Sidebar ───────────────────────────────────────────────────────────
with st.sidebar:
    st.image("https://img.icons8.com/fluency/48/microsoft.png", width=36)
    st.header("Fabric Data Agent")
    st.markdown(f"**Workspace:** `{WORKSPACE_NAME}`")
    st.markdown(f"**Agent:** `{AGENT_NAME}`")
    st.divider()

    if not st.session_state.connected:
        auth_mode = st.radio(
            "🔐 Entra ID auth method",
            ["Interactive Browser", "Device Code"],
            help=(
                "**Interactive Browser** – opens a browser tab for login.\n\n"
                "**Device Code** – shows a code to enter at microsoft.com/devicelogin "
                "(useful for remote/headless machines)."
            ),
        )

        if st.button("Connect to Agent", type="primary", use_container_width=True):
            mode = "browser" if "Browser" in auth_mode else "device_code"
            try:
                client = FabricAgentClient(
                    tenant_id=TENANT_ID,
                    workspace_name=WORKSPACE_NAME,
                    agent_name=AGENT_NAME,
                    data_agent_url=DATA_AGENT_URL or None,
                    auth_mode=mode,
                )

                if mode == "device_code":
                    st.info("⏳ Check below for the device code…")

                with st.spinner("Signing in via Entra ID…"):
                    auth_msg = client.authenticate()
                    if mode == "device_code" and client.device_code_message:
                        st.warning(client.device_code_message)
                st.success(auth_msg)

                with st.spinner("Resolving agent…"):
                    st.success(client.resolve())

                st.session_state.client = client
                st.session_state.connected = True
                st.rerun()
            except Exception as e:
                st.error(f"❌ {e}")
    else:
        mode_label = (
            "Browser" if st.session_state.client.auth_mode == "browser" else "Device Code"
        )
        st.success(f"✅ Connected — Entra ID ({mode_label})")
        if st.button("🗑️ Clear Chat", use_container_width=True):
            st.session_state.messages = []
            st.rerun()
        if st.button("🔌 Disconnect", use_container_width=True):
            st.session_state.client = None
            st.session_state.connected = False
            st.session_state.messages = []
            st.rerun()

    st.divider()
    st.caption("Auth: Microsoft Entra ID · User identity passthrough")

# ── Main area ─────────────────────────────────────────────────────────
st.title("🏭 Fabric Data Agent Chat")
st.caption("Authenticated with Microsoft Entra ID — your identity is passed through to data sources")

if not st.session_state.connected:
    st.info("👈 Choose an auth method and click **Connect to Agent** to start.")
    st.stop()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Ask your data agent a question…"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                answer = st.session_state.client.ask(prompt)
            except Exception as e:
                answer = f"❌ Error: {e}"
        st.markdown(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})
