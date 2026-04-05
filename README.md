# Fabric Data Agent — Entra ID Chatbot

A Streamlit chatbot that connects to a **Microsoft Fabric Data Agent** using **Microsoft Entra ID** (Azure AD) authentication with user-identity passthrough.

## Architecture

```
┌─────────────┐    Entra ID     ┌──────────────────┐    Identity     ┌──────────────┐
│  Streamlit   │───────────────▶│  Fabric Data      │──Passthrough──▶│  Lakehouse /  │
│  Chatbot     │   User Token   │  Agent API        │   User Token   │  Warehouse    │
│  (localhost) │◀───────────────│  (OpenAI Assist.) │◀──────────────│  (Data Source) │
└─────────────┘    Response     └──────────────────┘    Query Data   └──────────────┘
```

## Auth Methods

| Method | Flow | Best For |
|--------|------|----------|
| **Interactive Browser** | Browser tab opens → login → token returned | Local development |
| **Device Code** | Code displayed → enter at microsoft.com/devicelogin | Remote / headless machines |

Both use **user identity**, which means the Data Agent can pass your credentials through to underlying data sources (lakehouses, warehouses).

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure .env (already pre-filled)
#    Edit TENANT_ID, WORKSPACE_NAME, AGENT_NAME, DATA_AGENT_URL as needed

# 3. Run
streamlit run app.py
```

## Configuration (.env)

| Variable | Description |
|----------|-------------|
| `TENANT_ID` | Your Azure / Entra ID tenant GUID |
| `WORKSPACE_NAME` | Fabric workspace containing the agent |
| `AGENT_NAME` | Display name of the published Data Agent |
| `DATA_AGENT_URL` | Published URL from Fabric portal (recommended) |

## Prerequisites

- Python 3.10+
- Published Fabric Data Agent
- Fabric capacity F2 or higher
- Entra ID account with access to the workspace and data sources

## Why Entra ID (not Service Principal)?

Fabric Data Agents use **identity passthrough** — the agent queries data sources using the caller's identity. Service Principals are machine identities that don't carry user context, so data source connections fail. Entra ID user authentication is **required** for Data Agent chat.

## Project Structure

```
fabric-dataagent-entraid/
├── app.py              # Streamlit chatbot UI
├── fabric_client.py    # Fabric Data Agent client (Entra ID auth)
├── requirements.txt    # Python dependencies
├── .env                # Configuration (not committed)
├── .gitignore
└── README.md
```
