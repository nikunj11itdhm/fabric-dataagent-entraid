"""
Fabric Data Agent Client — Microsoft Entra ID Authentication

Supports Interactive Browser and Device Code flows for user-identity-based
access to Microsoft Fabric Data Agents.  Includes retry logic, connection
testing, config validation, and persistent-thread support.
"""

import logging
import time
import uuid
import warnings
import requests
from datetime import datetime, timezone
from typing import Optional

from azure.identity import InteractiveBrowserCredential, DeviceCodeCredential
from openai import OpenAI

warnings.filterwarnings(
    "ignore", category=DeprecationWarning, message=r".*Assistants API is deprecated.*"
)

log = logging.getLogger("fabric_agent")

FABRIC_API = "https://api.fabric.microsoft.com/v1"
FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"

# Retry defaults
MAX_RETRIES = 3
RETRY_BACKOFF = 2  # seconds; doubled each attempt


# ── Helpers ───────────────────────────────────────────────────────────
class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


def validate_config(tenant_id: str, workspace_name: str, agent_name: str,
                    data_agent_url: Optional[str]) -> list[str]:
    """Return a list of human-readable validation errors (empty = OK)."""
    errors: list[str] = []
    if not tenant_id or tenant_id.startswith("<"):
        errors.append("TENANT_ID is missing or still a placeholder.")
    if not data_agent_url or data_agent_url.startswith("<"):
        if not workspace_name or workspace_name.startswith("<"):
            errors.append("WORKSPACE_NAME is required when DATA_AGENT_URL is not set.")
        if not agent_name or agent_name.startswith("<"):
            errors.append("AGENT_NAME is required when DATA_AGENT_URL is not set.")
    return errors


def _retry_request(method: str, url: str, **kwargs) -> requests.Response:
    """HTTP request with exponential-backoff retry on transient errors."""
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.request(method, url, **kwargs)
            if resp.status_code == 429:
                wait = RETRY_BACKOFF ** attempt
                log.warning("Rate-limited (429). Retrying in %ss…", wait)
                time.sleep(wait)
                continue
            if resp.status_code >= 500:
                wait = RETRY_BACKOFF ** attempt
                log.warning("Server error %s. Retrying in %ss…", resp.status_code, wait)
                time.sleep(wait)
                continue
            return resp
        except requests.ConnectionError as exc:
            last_exc = exc
            wait = RETRY_BACKOFF ** attempt
            log.warning("Connection error (attempt %s/%s): %s", attempt, MAX_RETRIES, exc)
            time.sleep(wait)
    raise requests.ConnectionError(
        f"Failed after {MAX_RETRIES} retries: {last_exc}"
    ) from last_exc


# ── Client ────────────────────────────────────────────────────────────
class FabricAgentClient:
    """Fabric Data Agent client authenticated via Microsoft Entra ID.

    Features
    --------
    * Interactive Browser **or** Device Code auth flows.
    * Automatic token refresh (5-minute buffer before expiry).
    * Retry with exponential back-off on 429 / 5xx errors.
    * Connection-test helper for quick health checks.
    * Persistent-thread support for multi-turn conversations.
    * Config validation before any network call.
    """

    def __init__(
        self,
        tenant_id: str,
        workspace_name: str = "",
        agent_name: str = "",
        data_agent_url: Optional[str] = None,
        auth_mode: str = "browser",
    ):
        # Validate early
        errors = validate_config(tenant_id, workspace_name, agent_name, data_agent_url)
        if errors:
            raise ConfigError(
                "Configuration errors:\n• " + "\n• ".join(errors)
                + "\n\nPlease check your .env file."
            )

        self.tenant_id = tenant_id
        self.workspace_name = workspace_name
        self.agent_name = agent_name
        self.data_agent_url = data_agent_url if data_agent_url else None
        self.auth_mode = auth_mode  # "browser" | "device_code"
        self.credential = None
        self.token = None
        self._device_msg: Optional[str] = None
        self._workspace_id: Optional[str] = None
        self._agent_id: Optional[str] = None

    # ── Authentication ────────────────────────────────────────────────
    def authenticate(self) -> str:
        """Perform Entra ID login. Returns a status message."""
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
            client_id="04b07795-ee59-4f55-b3cf-4e3e3c1f765a",  # Azure CLI public client
            prompt_callback=_cb,
        )
        self._refresh()
        return "✅ Entra ID — Device Code authenticated"

    @property
    def device_code_message(self) -> Optional[str]:
        return self._device_msg

    @property
    def token_expiry(self) -> Optional[datetime]:
        """Return token expiry as a timezone-aware datetime, or None."""
        if self.token:
            return datetime.fromtimestamp(self.token.expires_on, tz=timezone.utc)
        return None

    def _refresh(self):
        if not self.credential:
            raise RuntimeError("authenticate() has not been called.")
        self.token = self.credential.get_token(FABRIC_SCOPE)
        log.info("Token refreshed — expires %s", self.token_expiry)

    def _ensure_token(self):
        if not self.token:
            raise RuntimeError("Not authenticated. Call authenticate() first.")
        if self.token.expires_on <= time.time() + 300:
            log.info("Token expiring soon — refreshing.")
            self._refresh()

    def _headers(self) -> dict:
        self._ensure_token()
        return {
            "Authorization": f"Bearer {self.token.token}",
            "Content-Type": "application/json",
        }

    # ── Workspace / Agent resolution ──────────────────────────────────
    def resolve(self) -> str:
        """Resolve workspace & agent names → IDs, or validate published URL."""
        if self.data_agent_url:
            return "✅ Using published agent URL"

        self._workspace_id = self._find_workspace()
        self._agent_id = self._find_agent(self._workspace_id)
        self.data_agent_url = (
            f"{FABRIC_API}/workspaces/{self._workspace_id}"
            f"/dataagents/{self._agent_id}/aiassistant/openai"
        )
        return (
            f"✅ Workspace resolved: `{self._workspace_id}`\n"
            f"✅ Agent resolved: `{self._agent_id}`"
        )

    def _find_workspace(self) -> str:
        r = _retry_request("GET", f"{FABRIC_API}/workspaces",
                           headers=self._headers(), timeout=30)
        r.raise_for_status()
        names = []
        for ws in r.json().get("value", []):
            names.append(ws["displayName"])
            if ws["displayName"].lower() == self.workspace_name.lower():
                return ws["id"]
        raise ValueError(
            f"Workspace '{self.workspace_name}' not found.\n"
            f"Available workspaces: {', '.join(names[:10])}"
        )

    def _find_agent(self, wid: str) -> str:
        r = _retry_request(
            "GET", f"{FABRIC_API}/workspaces/{wid}/items",
            headers=self._headers(), params={"type": "DataAgent"}, timeout=30,
        )
        r.raise_for_status()
        names = []
        for item in r.json().get("value", []):
            names.append(item["displayName"])
            if item["displayName"].lower() == self.agent_name.lower():
                return item["id"]
        hint = f"Available agents: {', '.join(names)}" if names else "No Data Agent items found in this workspace."
        raise ValueError(
            f"Agent '{self.agent_name}' not found in workspace '{self.workspace_name}'.\n{hint}"
        )

    # ── Connection test ───────────────────────────────────────────────
    def test_connection(self) -> dict:
        """Quick health-check: authenticate, resolve, send a test message.

        Returns a dict with ``ok`` (bool), ``latency_ms`` (float), and
        ``detail`` (str).
        """
        t0 = time.time()
        try:
            answer = self.ask("Hello", timeout=30)
            return {
                "ok": True,
                "latency_ms": round((time.time() - t0) * 1000, 1),
                "detail": answer[:200],
            }
        except Exception as exc:
            return {
                "ok": False,
                "latency_ms": round((time.time() - t0) * 1000, 1),
                "detail": str(exc),
            }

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
        r = _retry_request(
            "GET",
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
    def ask(
        self,
        question: str,
        thread_name: Optional[str] = None,
        timeout: int = 120,
    ) -> str:
        """Send *question* to the Data Agent and return the answer.

        Parameters
        ----------
        question : str
            Natural-language question about your data.
        thread_name : str, optional
            A stable name to reuse across calls for multi-turn context.
            If ``None``, a new disposable thread is created each time.
        timeout : int
            Maximum seconds to wait for the agent to finish.

        Returns
        -------
        str
            The agent's response text.
        """
        if not self.data_agent_url:
            raise RuntimeError("Call resolve() before asking questions.")
        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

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
                return "⏱️ Timed out — try a simpler question or increase the timeout."
            time.sleep(2)
            run = client.beta.threads.runs.retrieve(
                thread_id=thread["id"], run_id=run.id
            )

        if run.status == "failed":
            err = getattr(run, "last_error", None)
            detail = f" ({err.message})" if err and hasattr(err, "message") else ""
            return f"⚠️ Agent run failed{detail}. Check that the agent is published and data sources are accessible."

        if run.status != "completed":
            return f"⚠️ Run ended with status: {run.status}"

        msgs = client.beta.threads.messages.list(thread_id=thread["id"], order="asc")
        out: list[str] = []
        for m in msgs.data:
            if m.role == "assistant":
                try:
                    c = m.content[0]
                    text = (
                        c.text.value
                        if hasattr(c, "text") and hasattr(c.text, "value")
                        else str(c)
                    )
                    out.append(text)
                except (IndexError, AttributeError):
                    out.append(str(m.content))

        # Cleanup thread (only for disposable threads)
        if thread_name is None:
            try:
                client.beta.threads.delete(thread_id=thread["id"])
            except Exception:
                pass

        return "\n".join(out) if out else "No response received from the agent."
