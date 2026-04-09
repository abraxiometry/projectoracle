"""
Worker Abstraction (Optional)

Use for: optional worker wrapper if you decide to offload
clustering, ledger reduction, or snapshot writing later.
"""

def make_task(task_id: str, op: str, data: dict) -> dict:
    """Wrap an operation in a standard task envelope."""
    return {
        "task_id": task_id,
        "op": op,
        "payload": data,
        "status": "pending"
    }


def handle_result(result: dict) -> dict:
    """Unwrap or handle a worker result."""
    if result.get("status") == "error":
        raise RuntimeError(f"Worker error on {result.get('op')}: {result.get('error')}")
    return result.get("result", {})
