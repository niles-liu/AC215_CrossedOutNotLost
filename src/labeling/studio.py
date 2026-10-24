"""A small client for Label Studio's REST API: enough to set a project up and export it."""

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class StudioError(Exception):
    """Label Studio refused a call; the message says which and why."""


class Studio:
    def __init__(self, url: str, token: str) -> None:
        self.url = url.rstrip("/")
        # A personal access token is a JWT, traded for a short-lived access token; a legacy
        # token (LABEL_STUDIO_USER_TOKEN) is sent as it is.
        if token.count(".") == 2:
            access = self._call("POST", "/api/token/refresh", {"refresh": token}, auth=None)
            self.auth: str | None = f"Bearer {access['access']}"
        else:
            self.auth = f"Token {token}"

    def _call(self, method: str, path: str, body: Any = None, auth: str | None = "") -> Any:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"{self.url}{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if (header := self.auth if auth == "" else auth) is not None:
            req.add_header("Authorization", header)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                text = resp.read().decode()
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            raise StudioError(f"{method} {path}: HTTP {e.code}: {detail}") from None
        except urllib.error.URLError as e:
            raise StudioError(f"{method} {path}: can't reach {self.url} ({e.reason})") from None
        return json.loads(text) if text else None

    def project(self, title: str) -> dict[str, Any] | None:
        query = urllib.parse.urlencode({"title": title, "page_size": 100})
        found = self._call("GET", f"/api/projects?{query}")
        rows = found.get("results", found) if isinstance(found, dict) else found
        return next((p for p in rows if p["title"] == title), None)

    def create_project(self, title: str, label_config: str) -> int:
        return self._call("POST", "/api/projects", {"title": title, "label_config": label_config})[
            "id"
        ]

    def add_local_storage(self, project: int, path: str, title: str) -> None:
        body = {"project": project, "title": title, "path": path, "use_blob_urls": False}
        self._call("POST", "/api/storages/localfiles", body)

    def add_gcs_storage(
        self, project: int, bucket: str, prefix: str, title: str, credentials: str
    ) -> None:
        body = {
            "project": project,
            "title": title,
            "bucket": bucket,
            "prefix": prefix,
            "presign": True,
            "presign_ttl": 3600,
            "google_application_credentials": credentials,
            "use_blob_urls": True,
        }
        self._call("POST", "/api/storages/gcs", body)

    def import_tasks(self, project: int, tasks: list[dict[str, Any]]) -> int:
        return self._call("POST", f"/api/projects/{project}/import", tasks)["task_count"]

    def tasks(self, project: int) -> list[dict[str, Any]]:
        resp = self._call("GET", f"/api/projects/{project}/tasks?page_size=10000")
        return resp.get("tasks", resp) if isinstance(resp, dict) else resp

    def annotate(self, task_id: int, result: list[dict[str, Any]]) -> int:
        return self._call("POST", f"/api/tasks/{task_id}/annotations", {"result": result})["id"]

    def delete_project(self, project: int) -> None:
        self._call("DELETE", f"/api/projects/{project}")

    def export(self, project: int) -> list[dict[str, Any]]:
        return self._call("GET", f"/api/projects/{project}/export?exportType=JSON")
