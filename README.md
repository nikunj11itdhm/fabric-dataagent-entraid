# Fabric Data Agent — Streamlit Chatbot

A production-ready **Streamlit chatbot** that connects to a **Microsoft Fabric Data Agent** using **Microsoft Entra ID** authentication with user-identity passthrough.

Ask natural-language questions about your enterprise data — the agent translates them into SQL/DAX/KQL, queries your Lakehouses and Warehouses, and returns human-readable answers.

---

## 📑 Table of Contents

- [Features](#-features)
- [Architecture](#-architecture)
- [End-to-End Guide: Create a Fabric Data Agent](#-end-to-end-guide-create-a-fabric-data-agent)
  - [Step 1 — Prerequisites and Tenant Settings](#step-1--prerequisites-and-tenant-settings)
  - [Step 2 — Prepare Your Data Sources](#step-2--prepare-your-data-sources)
  - [Step 3 — Create the Data Agent](#step-3--create-the-data-agent)
  - [Step 4 — Add Data Sources to the Agent](#step-4--add-data-sources-to-the-agent)
  - [Step 5 — Configure Agent Instructions](#step-5--configure-agent-instructions-recommended)
  - [Step 6 — Test the Agent in Fabric Portal](#step-6--test-the-agent-in-fabric-portal)
  - [Step 7 — Publish the Agent](#step-7--publish-the-agent)
  - [Step 8 — Copy the Published URL](#step-8--copy-the-published-url)
- [Set Up the Chatbot App](#-set-up-the-chatbot-app)
- [Configuration](#-configuration)
- [Authentication Methods](#-authentication-methods)
- [Multi-Turn Conversations](#-multi-turn-conversations)
- [Programmatic Usage](#-programmatic-usage)
- [Troubleshooting](#-troubleshooting)
- [FAQ](#-faq)
- [Project Structure](#-project-structure)
- [Dependencies](#-dependencies)
- [References](#-references)
- [License](#-license)

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| **Entra ID Authentication** | Interactive Browser and Device Code flows |
| **Identity Passthrough** | Your user token flows end-to-end to data sources |
| **Config Validation** | Clear error messages when `.env` is incomplete |
| **Retry with Backoff** | Automatic retry on 429 (rate-limit) and 5xx errors |
| **Persistent Threads** | Toggle multi-turn conversations with context |
| **Token Auto-Refresh** | Seamless token renewal before expiry (5-min buffer) |
| **Sample Prompts** | Quick-start buttons for first-time users |
| **Response Timing** | Per-message latency display |
| **Chat Export** | Download history as JSON or Markdown |
| **Connection Health** | Built-in `test_connection()` for diagnostics |

---

## 🏗️ Architecture

```
┌──────────────┐   Entra ID    ┌───────────────────┐   Identity      ┌───────────────┐
│  Streamlit   │──────────────▶│  Fabric Data      │──Passthrough──▶│  Lakehouse /   │
│  Chatbot     │  User Token   │  Agent API        │  User Token    │  Warehouse     │
│  (localhost) │◀──────────────│  (OpenAI Assist.) │◀──────────────│  (Data Source)  │
└──────────────┘   Response    └───────────────────┘   Query Data   └───────────────┘
```

**How it works:**

1. User authenticates via Microsoft Entra ID and receives an access token
2. Token is sent as `Bearer` header to the Fabric Data Agent API endpoint
3. The Data Agent uses the **same token** (identity passthrough) to query Lakehouses, Warehouses, and Semantic Models
4. Data source security (RLS, workspace roles) is enforced using the **user's identity**
5. The agent returns a natural-language answer to the chatbot

---

## 📘 End-to-End Guide: Create a Fabric Data Agent

Follow these steps to create, configure, and publish a Data Agent in Microsoft Fabric before connecting this chatbot app.

---

### Step 1 — Prerequisites and Tenant Settings

#### Fabric Capacity

- You need **Fabric capacity F2 or higher** (or Power BI Premium P1+)
- Free/shared capacity does **not** support Data Agents

#### Tenant Admin Settings

Go to **Fabric Admin Portal** → **Tenant Settings** and enable the following:

| Setting | Location | Required |
|---------|----------|----------|
| Users can use Copilot and AI features | Copilot and Azure OpenAI Service | Yes |
| Users can use data agents | Copilot and Azure OpenAI Service | Yes |
| Data sent to Azure OpenAI can be processed outside your capacity's geographic region | Copilot and Azure OpenAI Service | Yes (for cross-geo) |

> **Note:** Tenant settings can take up to **1 hour** to propagate after changes.

#### User Permissions

- At minimum, **Contributor** role on the workspace where the agent will be created
- **Read** access on all data sources the agent will query

---

### Step 2 — Prepare Your Data Sources

The Data Agent can connect to these Fabric data sources:

| Source Type | Description |
|-------------|-------------|
| **Lakehouse** | Delta tables in OneLake (accessed via SQL endpoint) |
| **Warehouse** | Fabric Synapse Data Warehouse |
| **Power BI Semantic Model** | Published dataset with measures and relationships |
| **KQL Database** | Kusto / Eventhouse for real-time and time-series data |

**Tips for better agent results:**

- Use **descriptive column names** (e.g., `total_revenue` instead of `col_7`)
- Add **table descriptions** and **column descriptions** in your Lakehouse or Warehouse settings
- Define **relationships** between tables where applicable
- Ensure representative data is loaded before creating the agent

---

### Step 3 — Create the Data Agent

1. Go to [Microsoft Fabric portal](https://app.fabric.microsoft.com/)
2. Open your target **workspace** (must be on F2+ capacity)
3. Click **+ New item**
4. Search for **"Data Agent"** and select it
5. Enter a **name** for your agent (e.g., `Sales-Insights-Agent`)
6. Click **Create**

The agent editor opens with the OneLake catalog panel.

---

### Step 4 — Add Data Sources to the Agent

1. In the agent editor, click **+ Add data source**
2. The **OneLake catalog** appears — browse or search for your data items
3. Select one or more data sources (up to **5 sources** per agent)
4. For each source, choose the specific **tables and views** the agent should access
5. Click **Add** to confirm

**Example configuration:**

```
Agent: Sales-Insights-Agent
├── Lakehouse: sales_lakehouse
│   ├── fact_sales
│   ├── dim_product
│   ├── dim_customer
│   └── dim_date
└── Warehouse: finance_warehouse
    ├── budget_actuals
    └── revenue_summary
```

---

### Step 5 — Configure Agent Instructions (Recommended)

Agent instructions help the AI understand your data context and generate accurate queries. This step is optional but **strongly recommended**.

1. Click the **Instructions** tab in the agent editor
2. Add guidance such as:

```text
You are a sales analytics assistant.

Key relationships:
- fact_sales.product_id → dim_product.product_id
- fact_sales.customer_id → dim_customer.customer_id
- fact_sales.date_key → dim_date.date_key

Important metrics:
- Revenue = SUM(fact_sales.amount)
- Units Sold = SUM(fact_sales.quantity)
- Average Order Value = Revenue / COUNT(DISTINCT fact_sales.order_id)

When asked about "this year", use the current calendar year.
When asked about "top products", order by revenue descending.
Always include the time period in your response.
```

3. Optionally add **example questions** to guide the agent:
   - "What are the top 10 products by revenue this year?"
   - "Show me monthly sales trends for the last 12 months"
   - "Which customer segment has the highest average order value?"

---

### Step 6 — Test the Agent in Fabric Portal

Before publishing, test the agent using the built-in chat panel.

1. Use the **chat panel** on the right side of the agent editor
2. Ask a few test questions:
   - "What data sources are connected?"
   - "How many rows are in the sales table?"
   - "Show me total revenue by product category"
3. Verify that:
   - The agent generates correct SQL/DAX/KQL queries
   - Results are accurate and match your expectations
   - The agent handles unsupported questions gracefully
4. If results are not accurate, go back to **Step 5** and refine your instructions

---

### Step 7 — Publish the Agent

Once you are satisfied with the test results:

1. Click the **Publish** button (top-right corner of the agent editor)
2. Confirm the publish action in the dialog
3. The agent status changes to **Published**

> **Important:** The agent **must be published** before it can be accessed via the REST API. Unpublished agents return `Stage configuration not found` errors when called from external apps.

---

### Step 8 — Copy the Published URL

This is the URL you will use in the chatbot app's `.env` file.

1. After publishing, go to your agent's **Settings** page in the Fabric portal
2. Find the **Published endpoint** or **API URL** section
3. Copy the URL — it follows this format:

```
https://api.fabric.microsoft.com/v1/workspaces/<workspace-id>/dataagents/<agent-id>/aiassistant/openai
```

4. Paste this URL into your `.env` file as `DATA_AGENT_URL`

**Alternative — Find the IDs manually:**

- **Workspace ID:** Visible in the browser URL when you open the workspace → `app.fabric.microsoft.com/groups/<workspace-id>`
- **Agent ID:** Visible in the browser URL when you open the agent → `.../items/<agent-id>`

---

## 🚀 Set Up the Chatbot App

Now that your Data Agent is published, connect this chatbot to it.

```bash
# 1. Clone the repository
git clone https://github.com/nikunj11itdhm/fabric-dataagent-streamlit-chatbot.git
cd fabric-dataagent-streamlit-chatbot

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create your .env file from the template
cp .env.example .env

# 4. Edit .env with your values
#    - TENANT_ID   → Azure portal → Entra ID → Overview → Tenant ID
#    - DATA_AGENT_URL → Copied in Step 8 above

# 5. Run the chatbot
streamlit run app.py
```

Open **http://localhost:8501** in your browser → select an auth method → click **Connect to Agent** → start chatting!

---

## ⚙️ Configuration

Create a `.env` file from the provided `.env.example`:

```ini
# Required — Your Microsoft Entra ID tenant GUID
TENANT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

# Option A (Recommended): Published Data Agent URL from Fabric portal
DATA_AGENT_URL=https://api.fabric.microsoft.com/v1/workspaces/.../dataagents/.../aiassistant/openai

# Option B: Name-based resolution (if you don't have the published URL)
WORKSPACE_NAME=My-Workspace
AGENT_NAME=My-Data-Agent
```

| Variable | Required | Description |
|----------|----------|-------------|
| `TENANT_ID` | Always | Azure / Entra ID tenant GUID |
| `DATA_AGENT_URL` | Option A | Published URL from Fabric portal (recommended) |
| `WORKSPACE_NAME` | Option B | Fabric workspace display name |
| `AGENT_NAME` | Option B | Data Agent display name |

> **Tip:** Using `DATA_AGENT_URL` is more reliable — it skips the workspace/agent resolution API calls.

---

## 🔐 Authentication Methods

| Method | Flow | Best For |
|--------|------|----------|
| **Interactive Browser** | Browser tab opens → user logs in → token returned | Local development, demos |
| **Device Code** | Code displayed → enter at `microsoft.com/devicelogin` | Remote servers, VMs, headless machines |

Both use **user identity**, ensuring the Data Agent can pass your credentials through to underlying data sources.

> **Service Principal (SPN) is not supported** for Data Agent chat queries. SPNs are machine identities — the Data Agent uses identity passthrough, which requires a real user context. SPN calls authenticate but fail when the agent tries to query data sources.

---

## 🔄 Multi-Turn Conversations

Toggle **Persistent Thread** in the sidebar before connecting:

| Setting | Behavior |
|---------|----------|
| **Off** (default) | Each message creates a new thread — no context between messages |
| **On** | All messages share one thread — agent remembers previous Q&A |

Use persistent threads for follow-up analysis:

```
You:   "Show me sales by region"
Agent: [table of sales by region]
You:   "What about Q4 specifically?"        ← agent remembers the context
Agent: [table filtered to Q4]
```

---

## 🧪 Programmatic Usage

Use `fabric_client.py` standalone without Streamlit:

```python
from fabric_client import FabricAgentClient

client = FabricAgentClient(
    tenant_id="your-tenant-id",
    data_agent_url="your-published-url",
    auth_mode="browser",  # or "device_code"
)
client.authenticate()
client.resolve()

# Single question
answer = client.ask("What are the top 5 products by revenue?")
print(answer)

# Multi-turn conversation
thread = "my-analysis"
client.ask("Show me sales by region", thread_name=thread)
client.ask("What about Q4 specifically?", thread_name=thread)

# Health check
result = client.test_connection()
print(f"OK: {result['ok']}, Latency: {result['latency_ms']}ms")
```

---

## 🔧 Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `TENANT_ID is missing` | `.env` not created or values are placeholders | Copy `.env.example` to `.env` and fill in real values |
| `Workspace 'X' not found` | Name mismatch or user lacks access | Check spelling; verify user has Contributor role on workspace |
| `Agent 'X' not found` | Agent not published or wrong name | Publish the agent in Fabric portal (Step 7); verify name |
| `Stage configuration not found` | Agent is not published | Open agent in Fabric → click **Publish** |
| `401 Unauthorized` | Token expired or wrong tenant | Re-authenticate; verify `TENANT_ID` in `.env` |
| `429 Too Many Requests` | Rate-limited by Fabric API | Client retries automatically (3 attempts with backoff) |
| `Data source connection error` | SPN used instead of user identity | Use Interactive Browser or Device Code (not SPN) |
| `AADSTS65001` | App not consented in tenant | Tenant admin must consent the Azure CLI app |
| `EntityNotFound` | Wrong workspace or agent ID in URL | Re-copy the published URL from Fabric portal |
| Token expires during chat | Session idle longer than 1 hour | Client auto-refreshes; reconnect if needed |
| `AI features not available` | Workspace not on AI-enabled capacity | Move workspace to F2+ capacity in an AI-enabled region |

---

## ❓ FAQ

**Q: Why can't I use a Service Principal (SPN)?**
> Fabric Data Agents use **identity passthrough** — the agent queries data sources using the caller's identity. SPNs are machine identities without user context, so data sources reject the connection. This is a confirmed platform limitation.

**Q: Can I deploy this to Azure App Service?**
> Yes. Use the **Device Code** flow for server-side auth, or implement the Authorization Code flow by registering a custom Entra ID application with redirect URIs.

**Q: What Fabric capacity do I need?**
> Minimum **F2** capacity. Data Agent features are not available on shared or free capacity.

**Q: Does Row-Level Security (RLS) work?**
> Yes. Your user identity is passed through, so all RLS rules defined in Semantic Models and Warehouses are enforced automatically.

**Q: How do I update the agent after publishing?**
> Open the agent in Fabric portal → make changes (add sources, update instructions) → click **Publish** again. The chatbot will use the updated agent on the next request.

**Q: Can I connect multiple agents?**
> Not in a single app instance. To switch agents, update `DATA_AGENT_URL` in `.env` and restart the app.

**Q: What data sources does the agent support?**
> Lakehouses, Warehouses, Power BI Semantic Models, and KQL Databases. Up to 5 sources per agent.

**Q: Why is the agent giving wrong answers?**
> Improve the **Agent Instructions** (Step 5): add table relationships, column descriptions, key business metrics, and example questions. The agent relies on metadata to generate accurate queries.

---

## 📁 Project Structure

```
fabric-dataagent-streamlit-chatbot/
├── app.py              # Streamlit chatbot UI
│                       #   • Config validation on startup
│                       #   • Auth flow selection (Browser / Device Code)
│                       #   • Persistent thread toggle
│                       #   • Sample quick-prompts
│                       #   • Response time tracking
│                       #   • Chat export (JSON / Markdown)
├── fabric_client.py    # Fabric Data Agent client library
│                       #   • Entra ID auth (Browser + Device Code)
│                       #   • Retry with exponential backoff
│                       #   • Token auto-refresh
│                       #   • Workspace / Agent name resolution
│                       #   • OpenAI Assistants API integration
│                       #   • Connection health test
├── requirements.txt    # Python dependencies
├── .env.example        # Configuration template (safe to commit)
├── .env                # Your config with real values (git-ignored)
├── .gitignore
└── README.md
```

---

## 📦 Dependencies

| Package | Purpose |
|---------|---------|
| `streamlit` | Web UI framework for the chatbot |
| `azure-identity` | Microsoft Entra ID authentication |
| `openai` | OpenAI Assistants API client (used internally by Fabric agent) |
| `requests` | HTTP calls to Fabric REST API |
| `python-dotenv` | Load `.env` configuration |

---

## 🔗 References

- [Create a Fabric Data Agent — Microsoft Learn](https://learn.microsoft.com/en-us/fabric/data-science/how-to-create-data-agent)
- [Data Agent End-to-End Tutorial — Microsoft Learn](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-end-to-end-tutorial)
- [Consume Data Agent from External Apps — Microsoft Learn](https://learn.microsoft.com/en-us/fabric/data-science/consume-data-agent-python)
- [Fabric Data Agent Tenant Settings — Microsoft Learn](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-tenant-settings)
- [Microsoft Fabric Data Agent Client — GitHub](https://github.com/microsoft/fabric_data_agent_client)

---

## 📄 License

This project is provided as-is for demonstration and educational purposes.
