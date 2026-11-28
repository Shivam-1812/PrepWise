"""CodeRunner implementations: Mock (tests), Local (dev only, unsandboxed), Judge0 (hosted)."""

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

import httpx

from providers.base import CodeRunner

SUPPORTED_LANGUAGES = ["python", "javascript", "java", "cpp"]
JUDGE0_LANGUAGE_IDS = {"python": 71, "javascript": 63, "java": 62, "cpp": 54}
OUTPUT_LIMIT = 10_000


def _normalize(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def _case_result(idx: int, case: Dict[str, Any], stdout: str, stderr: str, runtime_ms: int, error: Optional[str]) -> Dict[str, Any]:
    expected = str(case.get("expected", case.get("expected_output", "")))
    passed = error is None and _normalize(stdout) == _normalize(expected)
    return {
        "case_index": idx,
        "passed": passed,
        "stdout": stdout[:OUTPUT_LIMIT],
        "expected": expected,
        "stderr": stderr[:OUTPUT_LIMIT],
        "error": error,
        "runtime_ms": runtime_ms,
    }


def _summary(provider: str, language: str, results: List[Dict[str, Any]]) -> Dict[str, Any]:
    passed = sum(1 for r in results if r["passed"])
    return {
        "provider": provider,
        "language": language,
        "passed_count": passed,
        "total_count": len(results),
        "results": results,
    }


class MockCodeRunner(CodeRunner):
    """Always passes. For unit tests of unrelated code only; never use for real verdicts."""

    provider_name = "mock"

    async def run_code(self, language: str, source_code: str, test_cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        del source_code
        results = [
            _case_result(i, c, str(c.get("expected", c.get("expected_output", ""))), "", 12, None)
            for i, c in enumerate(test_cases)
        ]
        return _summary(self.provider_name, language, results)


class LocalCodeRunner(CodeRunner):
    """Runs code in a local subprocess with a timeout.

    DEV/DEMO ONLY: this is NOT a sandbox. Candidate code runs with your user's permissions.
    Use Judge0 (CODE_RUNNER_PROVIDER=judge0) for anything exposed beyond your own machine.
    """

    provider_name = "local"

    def __init__(self, timeout_sec: float = 5.0) -> None:
        self.timeout_sec = timeout_sec

    def _command(self, language: str, path: str) -> Optional[List[str]]:
        if language == "python":
            return [sys.executable, "-I", path]
        if language == "javascript":
            node = shutil.which("node")
            return [node, path] if node else None
        return None

    def _run_sync(self, language: str, source_code: str, cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        suffix = {"python": ".py", "javascript": ".js"}.get(language, ".txt")
        results: List[Dict[str, Any]] = []
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, f"solution{suffix}")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(source_code)
            cmd = self._command(language, path)
            for i, case in enumerate(cases):
                if cmd is None:
                    results.append(_case_result(i, case, "", "", 0, f"{language} is not available on the local runner; configure Judge0."))
                    continue
                start = time.perf_counter()
                try:
                    proc = subprocess.run(
                        cmd, input=str(case.get("input", "")), capture_output=True, text=True,
                        timeout=self.timeout_sec, cwd=tmp,
                    )
                    ms = int((time.perf_counter() - start) * 1000)
                    err = None if proc.returncode == 0 else f"Runtime error (exit {proc.returncode})"
                    results.append(_case_result(i, case, proc.stdout, proc.stderr, ms, err))
                except subprocess.TimeoutExpired:
                    results.append(_case_result(i, case, "", "", int(self.timeout_sec * 1000), "Time limit exceeded"))
        return _summary(self.provider_name, language, results)

    async def run_code(self, language: str, source_code: str, test_cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        return await asyncio.to_thread(self._run_sync, language, source_code, test_cases)


class Judge0CodeRunner(CodeRunner):
    """Hosted Judge0 (RapidAPI) client. Falls back to an error verdict, never to fake passes."""

    provider_name = "judge0"

    def __init__(self, api_url: str, api_key: str) -> None:
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    async def _submit(self, client: httpx.AsyncClient, language_id: int, source: str, stdin: str) -> Dict[str, Any]:
        host = self.api_url.split("//", 1)[-1]
        res = await client.post(
            f"{self.api_url}/submissions",
            params={"base64_encoded": "false", "wait": "true"},
            headers={"X-RapidAPI-Key": self.api_key, "X-RapidAPI-Host": host},
            json={"language_id": language_id, "source_code": source, "stdin": stdin, "cpu_time_limit": 5},
        )
        res.raise_for_status()
        return res.json()

    async def run_code(self, language: str, source_code: str, test_cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        language_id = JUDGE0_LANGUAGE_IDS.get(language)
        if language_id is None or not self.api_key:
            msg = f"Unsupported language '{language}'." if language_id is None else "JUDGE0_API_KEY is not configured."
            return _summary(self.provider_name, language, [_case_result(i, c, "", "", 0, msg) for i, c in enumerate(test_cases)])
        results: List[Dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=30.0) as client:
            for i, case in enumerate(test_cases):
                try:
                    data = await self._submit(client, language_id, source_code, str(case.get("input", "")))
                except Exception as exc:
                    results.append(_case_result(i, case, "", "", 0, f"Judge0 request failed: {exc}"))
                    continue
                status = (data.get("status") or {}).get("id")
                err = None if status in (3, 4) else (data.get("status") or {}).get("description", "Execution error")
                stderr = (data.get("stderr") or "") + (data.get("compile_output") or "")
                ms = int(float(data.get("time") or 0) * 1000)
                results.append(_case_result(i, case, data.get("stdout") or "", stderr, ms, err))
        return _summary(self.provider_name, language, results)
