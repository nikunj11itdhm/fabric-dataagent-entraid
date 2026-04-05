"""
Fabric Data Agent Client — Microsoft Entra ID Authentication
Supports Interactive Browser and Device Code flows for user-identity-based access.
"""

import time
import uuid
import warnings
import requests
from typing import Optional

from azure.identity import InteractiveBrowserCredential, DeviceCodeCredential
from openai import OpenAI

warnings.filterwarnings(
    "ignore", category=DeprecationWarning, message=r".*Assistants API is deprecated.*"
)

FABRIC_API = "https://api.fabric.microsoft.com/v1"
FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"


class FabricAgentClient:
    """Fabric Data Agent client authenticated via Microsoft Entra ID."""

    def __init__(
        self,
        tenant_id: str,
        workspace_name: str = "",
        agent_name: str = "",
        data_agent_url: Optional[str] = None,
        auth_mode: str = "browser",
    ):
        self.tenant_id = tenant_id
        self.workspace_name = workspace_name
        self.agent_name = agent_name
        self.data_agent_url = data_agent_url
        self.auth_mode = auth_mode  # "browser" | "device_code"
        self.credential = None
        self.token = None
        self._device_msg: Optional[str] = None

    # ── Authentication ────────────────────────────────────────────────
    def authenticate(self) -> str:
        if self.auth_mode == "device_code":
            return self._auth_device_code()
        return self._auth_browser()

    def _auth_browser(self) -> str:
        self.credential = InteractiveBrowserCredential(tenant_id=self.tenant_id)
        self._refresh()
        return "✅ Entra ID — Interactive Browser authenticated"

    def _auth_device_code(self) -> str:
        def _cb(details):
            self._device_msg = details.message

        self.credential = DeviceCodeCredential(
            tenant_id=self.tenant_id,
            client_id="04b07795-ee59-4f55-b3cf-4e3e3c1f765a",
            prompt_callback=_cb,
        )
        self._refresh()
        return "✅ Entra ID — Device Code authenticated"

    @property
    def device_code_message(self) -> Optional[str]:
        return self._device_msg

    def _refresh(self):
        if not self.credential:
            raise RuntimeError("authenticate() not called")
        self.token = self.credential.get_token(FABRIC_SCOPE)

    def _ensure_token(self):
        if not self.token:
            raise RuntimeError("Not authenticated")
        if self.token.expires_on <= time.time() + 300:
            self._refresh()

    def _headers(self) -> dict:
        self._ensure_token()
        return {
            "Authorization": f"Bearer {self.token.token}",
            "Content-Type": "application/json",
        }

    # ── Workspace / Agent Resolution ──────────────────────────────────
    def resolve(self) -> str:
        if self.data_agent_url:
            return f"✅ Using published agent URL"
        wid = self._find_workspace()
        aid = self._find_agent(wid)
        self.data_agent_url = (
            f"{FABRIC_API}/workspaces/{wid}/dataagents/{aid}/aiassistant/openai"
        )
        return f"✅ Workspace: {wid}\n✅ Agent: {aid}"

    def _find_workspace(self) -> str:
        r = requests.get(f"{FABRIC_API}/workspaces", headers=self._headers(), timeout=30)
        r.raise_for_status()
        for ws in r.json().get("value", []):
            if ws["displayName"].lower() == self.workspace_name.lower():
                return ws["id"]
        raise ValueError(f"Workspace '{self.workspace_name}' not found")

    def _find_agent(self, wid: str) -> str:
        r = requests.get(
            f"{FABRIC_API}/workspaces/{wid}/items",
            headers=self._headers(),
            params={"type": "DataAgent"},
            timeout=30,
        )
        r.raise_for_status()
        for item in r.json().get("value", []):
            if item["displayName"].lower() == self.agent_name.lower():
                return item["id"]
        raise ValueError(f"Agent '{self.agent_name}' not found")

    # ── OpenAI Assistants helpers ─────────────────────────────────────
    def _oai(self) -> OpenAI:
        self._ensure_token()
        return OpenAI(
            api_key="n/a",
            base_url=self.data_agent_url,
            default_query={"api-version": "2024-05-01-preview"},
            default_headers={
                "Authorization": f"Bearer {self.token.token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "ActivityId": str(uuid.uuid4()),
            },
        )

    def _thread(self, name: Optional[str] = None) -> dict:
        name = name or f"chat-{uuid.uuid4()}"
        base = self.data_agent_url.removesuffix("/openai").replace(
            "/aiassistant", "/__private/aiassistant"
        )
        r = requests.get(
            f'{base}/threads/fabric?tag="{name}"',
            headers={
                "Authorization": f"Bearer {self.token.token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "ActivityId": str(uuid.uuid4()),
            },
            timeout=30,
        )
        r.raise_for_status()
        t = r.json()
        t["name"] = name
        return t

    # ── Chat ──────────────────────────────────────────────────────────
    def ask(self, question: str, thread_name: Optional[str] = None, timeout: int = 120) -> str:
        if not self.data_agent_url:
            raise RuntimeError("Call resolve() first")

        client = self._oai()
        assistant = client.beta.assistants.create(model="n/a")
        thread = self._thread(thread_name)

        client.beta.threads.messages.create(
            thread_id=thread["id"], role="user", content=question
        )
        run = client.beta.threads.runs.create(
            thread_id=thread["id"], assistant_id=assistant.id
        )

        t0 = time.time()
        while run.status in ("queued", "in_progress"):
            if time.time() - t0 > timeout:
                return "⏱️ Timed out — try a simpler question."
            time.sleep(2)
            run = client.beta.threads.runs.retrieve(thread_id=thread["id"], run_id=run.id)

        if run.status != "completed":
            return f"⚠️ Run ended with status: {run.status}"

        msgs = client.beta.threads.messages.list(thread_id=thread["id"], order="asc")
        out = []
        for m in msgs.data:
            if m.role == "assistant":
                try:
                    c = m.content[0]
                    out.append(c.text.value if hasattr(c, "text") and hasattr(c.text, "value") else str(c))
                except (IndexError, AttributeError):
                    out.append(str(m.content))

        try:
            client.beta.threads.delete(thread_id=thread["id"])
        except Exception:
            pass

        return "\n".join(out) if out else "No response received."
