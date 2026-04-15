"""Thin HTTP client for the Claude Managed Agents beta API."""

from __future__ import annotations

import os
from typing import Any

import httpx

API_BASE = "https://api.anthropic.com/v1"
BETA_HEADER = "managed-agents-2026-04-01"


class ManagedAgentsClient:
    def __init__(self, api_key: str | None = None, timeout: float = 60.0):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self._http = httpx.Client(
            base_url=API_BASE,
            timeout=timeout,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "anthropic-beta": BETA_HEADER,
                "content-type": "application/json",
            },
        )

    def _request(
        self,
        method: str,
        path: str,
        json: Any = None,
        extra_betas: list[str] | None = None,
    ) -> dict:
        headers = self._beta_headers(extra_betas)
        resp = self._http.request(method, path, json=json, headers=headers)
        return self._decode(resp)

    def _multipart(
        self,
        method: str,
        path: str,
        files: dict,
        data: dict | None = None,
        extra_betas: list[str] | None = None,
    ) -> dict:
        headers = self._beta_headers(extra_betas)
        # httpx sets its own Content-Type for multipart; drop the JSON default.
        headers.pop("content-type", None)
        resp = self._http.request(
            method, path, files=files, data=data or {}, headers=headers
        )
        return self._decode(resp)

    def _beta_headers(self, extra_betas: list[str] | None) -> dict[str, str]:
        betas = [BETA_HEADER] + list(extra_betas or [])
        return {"anthropic-beta": ",".join(betas)}

    def _decode(self, resp: httpx.Response) -> dict:
        if resp.status_code >= 400:
            try:
                body = resp.json()
            except Exception:
                body = {"raw": resp.text}
            return {"error": {"status": resp.status_code, "body": body}}
        if resp.status_code == 204 or not resp.content:
            return {"ok": True}
        return resp.json()

    def download(
        self, path: str, output_path: str, extra_betas: list[str] | None = None
    ) -> dict:
        headers = self._beta_headers(extra_betas)
        with self._http.stream("GET", path, headers=headers) as resp:
            if resp.status_code >= 400:
                try:
                    body = resp.json()
                except Exception:
                    body = {"raw": resp.text}
                return {"error": {"status": resp.status_code, "body": body}}
            with open(output_path, "wb") as fh:
                for chunk in resp.iter_bytes():
                    fh.write(chunk)
        return {"ok": True, "output_path": output_path}

    # ---- Agents ---------------------------------------------------------

    def create_agent(self, payload: dict) -> dict:
        return self._request("POST", "/agents", json=payload)

    def get_agent(self, agent_id: str) -> dict:
        return self._request("GET", f"/agents/{agent_id}")

    def update_agent(self, agent_id: str, payload: dict) -> dict:
        return self._request("POST", f"/agents/{agent_id}", json=payload)

    def list_agents(self, limit: int = 20) -> dict:
        return self._request("GET", f"/agents?limit={limit}")

    def list_agent_versions(self, agent_id: str, limit: int = 20) -> dict:
        return self._request("GET", f"/agents/{agent_id}/versions?limit={limit}")

    def archive_agent(self, agent_id: str) -> dict:
        return self._request("POST", f"/agents/{agent_id}/archive")

    # ---- Environments ---------------------------------------------------

    def create_environment(self, payload: dict) -> dict:
        return self._request("POST", "/environments", json=payload)

    def get_environment(self, environment_id: str) -> dict:
        return self._request("GET", f"/environments/{environment_id}")

    def list_environments(self, limit: int = 20) -> dict:
        return self._request("GET", f"/environments?limit={limit}")

    def archive_environment(self, environment_id: str) -> dict:
        return self._request("POST", f"/environments/{environment_id}/archive")

    def delete_environment(self, environment_id: str) -> dict:
        return self._request("DELETE", f"/environments/{environment_id}")

    # ---- Sessions -------------------------------------------------------

    def create_session(self, payload: dict, extra_betas: list[str] | None = None) -> dict:
        return self._request("POST", "/sessions", json=payload, extra_betas=extra_betas)

    def get_session(self, session_id: str, extra_betas: list[str] | None = None) -> dict:
        return self._request("GET", f"/sessions/{session_id}", extra_betas=extra_betas)

    def list_sessions(self, limit: int = 20) -> dict:
        return self._request("GET", f"/sessions?limit={limit}")

    def archive_session(self, session_id: str) -> dict:
        return self._request("POST", f"/sessions/{session_id}/archive")

    def delete_session(self, session_id: str) -> dict:
        return self._request("DELETE", f"/sessions/{session_id}")

    def send_session_events(
        self, session_id: str, events: list[dict], extra_betas: list[str] | None = None
    ) -> dict:
        return self._request(
            "POST",
            f"/sessions/{session_id}/events",
            json={"events": events},
            extra_betas=extra_betas,
        )

    def list_session_events(
        self, session_id: str, limit: int = 50, extra_betas: list[str] | None = None
    ) -> dict:
        return self._request(
            "GET",
            f"/sessions/{session_id}/events?limit={limit}",
            extra_betas=extra_betas,
        )

    # ---- Files ----------------------------------------------------------

    FILES_BETA = "files-api-2025-04-14"

    def upload_file_content(
        self, filename: str, content: str | bytes, mime_type: str = "text/plain"
    ) -> dict:
        data = content.encode("utf-8") if isinstance(content, str) else content
        return self._multipart(
            "POST",
            "/files",
            files={"file": (filename, data, mime_type)},
            extra_betas=[self.FILES_BETA],
        )

    def upload_file_from_path(self, local_path: str) -> dict:
        import mimetypes
        import os.path

        filename = os.path.basename(local_path)
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        with open(local_path, "rb") as fh:
            return self._multipart(
                "POST",
                "/files",
                files={"file": (filename, fh.read(), mime)},
                extra_betas=[self.FILES_BETA],
            )

    def list_files(self, scope_id: str | None = None, limit: int = 50) -> dict:
        qs = f"limit={limit}"
        if scope_id:
            qs += f"&scope_id={scope_id}"
        return self._request("GET", f"/files?{qs}", extra_betas=[self.FILES_BETA])

    def download_file(self, file_id: str, output_path: str) -> dict:
        return self.download(
            f"/files/{file_id}/content",
            output_path,
            extra_betas=[self.FILES_BETA],
        )

    # ---- Memory stores --------------------------------------------------

    def create_memory_store(self, name: str, description: str | None) -> dict:
        payload: dict[str, Any] = {"name": name}
        if description is not None:
            payload["description"] = description
        return self._request("POST", "/memory_stores", json=payload)

    def list_memory_stores(self, limit: int = 20) -> dict:
        return self._request("GET", f"/memory_stores?limit={limit}")

    def list_memories(
        self, store_id: str, path_prefix: str | None = None, limit: int = 50
    ) -> dict:
        qs = f"limit={limit}"
        if path_prefix:
            qs += f"&path_prefix={path_prefix}"
        return self._request("GET", f"/memory_stores/{store_id}/memories?{qs}")

    def get_memory(self, store_id: str, memory_id: str) -> dict:
        return self._request(
            "GET", f"/memory_stores/{store_id}/memories/{memory_id}"
        )

    def write_memory(
        self,
        store_id: str,
        path: str,
        content: str,
        precondition: dict | None = None,
    ) -> dict:
        payload: dict[str, Any] = {"path": path, "content": content}
        if precondition is not None:
            payload["precondition"] = precondition
        return self._request(
            "POST", f"/memory_stores/{store_id}/memories", json=payload
        )

    def update_memory(
        self,
        store_id: str,
        memory_id: str,
        content: str | None = None,
        path: str | None = None,
        precondition: dict | None = None,
    ) -> dict:
        payload: dict[str, Any] = {}
        if content is not None:
            payload["content"] = content
        if path is not None:
            payload["path"] = path
        if precondition is not None:
            payload["precondition"] = precondition
        return self._request(
            "PATCH",
            f"/memory_stores/{store_id}/memories/{memory_id}",
            json=payload,
        )

    def delete_memory(self, store_id: str, memory_id: str) -> dict:
        return self._request(
            "DELETE", f"/memory_stores/{store_id}/memories/{memory_id}"
        )

    def close(self):
        self._http.close()
