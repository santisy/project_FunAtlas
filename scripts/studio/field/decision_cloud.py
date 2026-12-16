"""Keyless Google Cloud access for the standalone, operator-run data screening job."""

import argparse
import json
import os
import re
import subprocess
import time
from threading import Lock

import httpx

from funatlas.studio.reader import no_duplicates

MODEL = "gemini-decision-2"
PLATFORM = "aiplatform.googleapis.com"
SERVICE = "https://serviceusage.googleapis.com/v1/"
PROJECT = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
OPERATION = re.compile(r"operations/[0-9a-zA-Z_.-]+")
ERROR_NAME = re.compile(r"[A-Z][A-Z_0-9]{1,80}")


class CloudError(RuntimeError):
    """Only propagate the status and a short machine-readable reason."""

    def __init__(self, code, reason):
        self.code = code
        self.reason = (
            reason if isinstance(reason, str) and ERROR_NAME.fullmatch(reason) else "UNKNOWN"
        )
        super().__init__(f"Google Cloud {code} {self.reason}")


class ADC:
    """Obtain short-lived access through gcloud ADC without loading a key into our code."""

    def __init__(self):
        self.lock = Lock()
        self._bearer = ""
        self.expires = 0.0

    def token(self, prior=None):
        with self.lock:
            if self._bearer and self._bearer != prior and time.monotonic() < self.expires:
                return self._bearer
            try:
                run = subprocess.run(
                    ["gcloud", "auth", "application-default", "print-access-token", "--quiet"],
                    env={
                        k: v
                        for k, v in os.environ.items()
                        if k
                        in {
                            "HOME",
                            "PATH",
                            "CLOUDSDK_CONFIG",
                            "GOOGLE_APPLICATION_CREDENTIALS",
                            "LANG",
                            "LC_ALL",
                            "USER",
                        }
                    },
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=30,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                raise CloudError(0, "ADC_UNAVAILABLE") from None
            token = run.stdout.strip()
            if run.returncode or not re.fullmatch(rb"[a-zA-Z0-9_.~+/-]{20,12000}=*", token):
                raise CloudError(0, "ADC_LOGIN_REQUIRED")
            self._bearer = token.decode("ascii")
            self.expires = time.monotonic() + 1200
            return self._bearer


def diagnostic(response):
    try:
        data = response.json()["error"]
        reason = next(
            (d["reason"] for d in data.get("details", []) if "reason" in d), data.get("status")
        )
    except (KeyError, TypeError, ValueError, RecursionError, AttributeError):
        reason = "UNKNOWN"
    return CloudError(response.status_code, reason)


class Decisions:
    """Only the Google global standard service, with an explicit quota project."""

    def __init__(self, project: str, *, credentials=None, transport=None):
        if not PROJECT.fullmatch(project):
            raise ValueError("Expected a Google Cloud project ID")
        self.project = project
        self.auth = credentials or ADC()
        self.client = httpx.Client(
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(35, connect=8),
            limits=httpx.Limits(max_connections=64),
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.client.close()

    def _send(self, method, url, data=None):
        token = self.auth.token()
        # Service Usage resolves its own consumer. An override can prevent
        # discovery even when the target model service is already enabled.
        quota = {} if url.startswith(SERVICE) else {"X-Goog-User-Project": self.project}
        try:
            response = self.client.request(
                method,
                url,
                content=data,
                headers={
                    "Authorization": f"Bearer {token}",
                    **quota,
                    "Content-Type": "application/json",
                },
            )
        except httpx.HTTPError:
            raise CloudError(0, "TRANSPORT_UNRESOLVED") from None
        if response.status_code != 200:
            if response.status_code == 401:
                self.auth.token(prior=token)
            raise diagnostic(response)
        return response.content

    def decide(self, data: bytes):
        url = f"https://{PLATFORM}/v1/projects/{self.project}/locations/global/decisions"
        return self._send("POST", url, data)

    def service(self, project_number, *, enable=False):
        if not re.fullmatch("[1-9][0-9]{4,24}", project_number):
            raise ValueError("Expected a numeric project number")
        target = f"projects/{project_number}/services/{PLATFORM}"

        def fetch(resource, method="GET", data=None):
            raw = self._send(method, SERVICE + resource, data)
            try:
                doc = json.loads(raw, object_pairs_hook=no_duplicates)
                if not isinstance(doc, dict):
                    raise ValueError
            except (ValueError, TypeError, RecursionError):
                raise CloudError(0, "SERVICE_STATE_UNRESOLVED") from None
            return doc

        def status():
            doc = fetch(f"projects/{self.project}/services/{PLATFORM}")
            if doc.get("name") != target or doc.get("state") not in ("DISABLED", "ENABLED"):
                raise CloudError(0, "SERVICE_STATE_UNRESOLVED")
            return doc["state"]

        state = status()
        if not enable or state == "ENABLED":
            return state
        result = fetch(target + ":enable", "POST", b"{}")
        operation = result.get("name")
        if not isinstance(operation, str) or not OPERATION.fullmatch(operation):
            raise CloudError(0, "INVALID_SERVICE_OPERATION")
        for _ in range(40):
            if result.get("error"):
                raise CloudError(0, "ENABLE_FAILED")
            if result.get("done") is True:
                return status()
            time.sleep(2)
            result = fetch(operation)
        raise CloudError(0, "ENABLE_PENDING")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("status", "enable"))
    ap.add_argument("--project", required=True)
    ap.add_argument("--number", required=True)
    args = ap.parse_args()
    try:
        with Decisions(args.project) as client:
            print(PLATFORM, client.service(args.number, enable=args.action == "enable"))
    except CloudError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
