"""
Fabric Data Agent Chatbot — Microsoft Entra ID Authentication

Features:
  • Interactive Browser or Device Code login
  • Config validation on startup
  • Token-expiry indicator in sidebar
  • Persistent conversation threads (toggle)
  • Sample quick-prompts for first-time users
  • Response-time display per message
  • Export chat history as JSON or Markdown
"""

import json
import time
import streamlit as st
from datetime import datetime
from dotenv import load_dotenv
import os

from fabric_client import FabricAgentClient, ConfigError

load_dotenv()

# ── Config ────────────────────────────────────────────────────────────
TENANT_ID = os.getenv("TENANT_ID", "")
WORKSPACE_NAME = os.getenv("WORKSPACE_NAME", "")
AGENT_NAME = os.getenv("AGENT_NAME", "")
DATA_AGENT_URL = os.getenv("DATA_AGENT_URL", "")

SAMPLE_PROMPTS = [
    "What data sources are available?",
    "Give me an executive summary of the data.",
    "What are the key metrics and KPIs?",
    "Show me the most recent trends.",
    "Are there any data quality issues?",
]

# ── Page ──────────────────────────────────────────────────────────────
st.set_page_config(page_title="Fabric Agent – Entra ID", page_icon="🏭", layout="centered")

st.markdown(
    """
    <style>
    .block-container { max-width: 850px; }
    div[data-testid="stChatMessage"] { font-size: .95rem; }
    .response-time { font-size: 0.75rem; color: #888; margin-top: 4px; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ── Session state defaults ────────────────────────────────────────────
_defaults = {
    "messages": [],
    "client": None,
    "connected": False,
    "use_persistent_thread": False,
    "thread_name": None,
    "msg_count": 0,
}
for key, default in _defaults.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ── Config validation ─────────────────────────────────────────────────
config_ok = True
missing = []
if not TENANT_ID or TENANT_ID.startswith("<"):
    missing.append("`TENANT_ID`")
if not DATA_AGENT_URL or DATA_AGENT_URL.startswith("<"):
    if not WORKSPACE_NAME or WORKSPACE_NAME.startswith("<"):
        missing.append("`WORKSPACE_NAME`")
    if not AGENT_NAME or AGENT_NAME.startswith("<"):
        missing.append("`AGENT_NAME`")
if missing:
    config_ok = False

# ── Sidebar ───────────────────────────────────────────────────────────
with st.sidebar:
    st.header("🏭 Fabric Data Agent")

    if config_ok:
        if WORKSPACE_NAME:
            st.markdown(f"**Workspace:** `{WORKSPACE_NAME}`")
        if AGENT_NAME:
            st.markdown(f"**Agent:** `{AGENT_NAME}`")
    st.divider()

    # ── Config error banner ───────────────────────────────────────────
    if not config_ok:
        st.error(
            "**Missing .env configuration**\n\n"
            f"Please set: {', '.join(missing)} in your `.env` file and restart."
        )
        st.code(
            "# .env\n"
            "TENANT_ID=<your-tenant-id>\n"
            "WORKSPACE_NAME=<your-workspace-name>\n"
            "AGENT_NAME=<your-agent-name>\n"
            "DATA_AGENT_URL=<published-url>",
            language="ini",
        )
        st.stop()

    # ── Auth & Connect ────────────────────────────────────────────────
    if not st.session_state.connected:
        auth_mode = st.radio(
            "🔐 Entra ID auth method",
            ["Interactive Browser", "Device Code"],
            help=(
                "**Interactive Browser** — opens a browser tab for login.\n\n"
                "**Device Code** — shows a code to enter at "
                "`microsoft.com/devicelogin` (useful for remote / headless machines)."
            ),
        )

        st.session_state.use_persistent_thread = st.toggle(
            "🔗 Persistent thread",
            value=st.session_state.use_persistent_thread,
            help="Keep conversation context across messages (multi-turn). "
                 "Disable for independent single-turn questions.",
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
                    resolve_msg = client.resolve()
                st.success(resolve_msg)

                if st.session_state.use_persistent_thread:
                    st.session_state.thread_name = f"session-{datetime.now():%Y%m%d-%H%M%S}"

                st.session_state.client = client
                st.session_state.connected = True
                st.rerun()

            except ConfigError as e:
                st.error(f"⚙️ Config error:\n\n{e}")
            except Exception as e:
                st.error(f"❌ Connection failed")
                with st.expander("Error details"):
                    st.code(str(e))

    else:
        mode_label = (
            "Browser" if st.session_state.client.auth_mode == "browser" else "Device Code"
        )
        st.success(f"✅ Connected — Entra ID ({mode_label})")

        # Token expiry
        expiry = st.session_state.client.token_expiry
        if expiry:
            st.caption(f"🕐 Token expires: {expiry:%H:%M:%S UTC}")

        # Thread info
        if st.session_state.use_persistent_thread and st.session_state.thread_name:
            st.caption(f"🔗 Thread: `{st.session_state.thread_name}`")

        st.divider()

        # ── Export chat ───────────────────────────────────────────────
        if st.session_state.messages:
            st.subheader("📥 Export Chat")
            col1, col2 = st.columns(2)

            with col1:
                json_str = json.dumps(st.session_state.messages, indent=2)
                st.download_button(
                    "JSON", json_str, "chat_history.json",
                    mime="application/json", use_container_width=True,
                )
            with col2:
                md_lines = []
                for m in st.session_state.messages:
                    role = "**You**" if m["role"] == "user" else "**Agent**"
                    ts = m.get("timestamp", "")
                    md_lines.append(f"{role} ({ts}):\n{m['content']}\n")
                md_str = "\n---\n\n".join(md_lines)
                st.download_button(
                    "Markdown", md_str, "chat_history.md",
                    mime="text/markdown", use_container_width=True,
                )

            st.divider()

        # ── Actions ───────────────────────────────────────────────────
        if st.button("🗑️ Clear Chat", use_container_width=True):
            st.session_state.messages = []
            st.session_state.msg_count = 0
            if st.session_state.use_persistent_thread:
                st.session_state.thread_name = f"session-{datetime.now():%Y%m%d-%H%M%S}"
            st.rerun()
        if st.button("🔌 Disconnect", use_container_width=True):
            st.session_state.client = None
            st.session_state.connected = False
            st.session_state.messages = []
            st.session_state.thread_name = None
            st.session_state.msg_count = 0
            st.rerun()

    st.divider()
    st.caption("Auth: Microsoft Entra ID · User identity passthrough")
    with st.expander("ℹ️ About"):
        st.markdown(
            "This chatbot connects to a **Microsoft Fabric Data Agent** "
            "using **Entra ID** user-identity authentication.\n\n"
            "Your identity is passed through to underlying data sources "
            "(Lakehouses, Warehouses) so per-user security is enforced.\n\n"
            "Built with Streamlit · azure-identity · OpenAI SDK"
        )

# ── Main area ─────────────────────────────────────────────────────────
st.title("🏭 Fabric Data Agent Chat")
st.caption("Authenticated with Microsoft Entra ID — your identity is passed through to data sources")

if not st.session_state.connected:
    st.info("👈 Choose an auth method and click **Connect to Agent** to start.")
    st.stop()

# ── Chat history ──────────────────────────────────────────────────────
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("response_time"):
            st.markdown(
                f'<div class="response-time">⏱ {msg["response_time"]:.1f}s</div>',
                unsafe_allow_html=True,
            )

# ── Sample prompts (only when no messages yet) ───────────────────────
if not st.session_state.messages:
    st.markdown("##### 💡 Try one of these prompts:")
    cols = st.columns(len(SAMPLE_PROMPTS))
    for i, prompt_text in enumerate(SAMPLE_PROMPTS):
        with cols[i]:
            if st.button(prompt_text, key=f"sample_{i}", use_container_width=True):
                st.session_state["_pending_prompt"] = prompt_text
                st.rerun()

# ── Handle pending sample prompt ──────────────────────────────────────
pending = st.session_state.pop("_pending_prompt", None)

# ── User input ────────────────────────────────────────────────────────
user_input = st.chat_input("Ask your data agent a question…")
prompt = pending or user_input

if prompt:
    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            t0 = time.time()
            try:
                thread = (
                    st.session_state.thread_name
                    if st.session_state.use_persistent_thread
                    else None
                )
                answer = st.session_state.client.ask(prompt, thread_name=thread)
            except Exception as e:
                answer = f"❌ Error: {e}"
            elapsed = time.time() - t0
        st.markdown(answer)
        st.markdown(
            f'<div class="response-time">⏱ {elapsed:.1f}s</div>',
            unsafe_allow_html=True,
        )

    st.session_state.messages.append({
        "role": "assistant",
        "content": answer,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "response_time": elapsed,
    })
    st.session_state.msg_count += 1
