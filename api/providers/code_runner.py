"""CodeRunner implementations (Mock / Judge0 stub for Phase 0)."""

from typing import Any, Dict, List

from providers.base import CodeRunner


class MockCodeRunner(CodeRunner):
    """Placeholder CodeRunner for Phase 0; replaced by Judge0 in Phase 4."""

    provider_name = "mock"

    async def run_code(
        self,
        language: str,
        source_code: str,
        test_cases: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        del source_code
        results = [
            {
                "case_index": idx,
                "passed": True,
                "stdout": str(case.get("expected_output", "")),
                "expected": str(case.get("expected_output", "")),
                "runtime_ms": 12,
            }
            for idx, case in enumerate(test_cases)
        ]
        return {
            "provider": self.provider_name,
            "language": language,
            "passed_count": len(results),
            "total_count": len(results),
            "results": results,
        }
