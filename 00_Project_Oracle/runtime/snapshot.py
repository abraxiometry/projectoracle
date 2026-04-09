"""
Session Snapshot Writer

Use for: writing the canonical session bundle to disk.
"""

import json
import os
import datetime


def write_snapshot(path: str, state: dict) -> None:
    """Write current session bundle / snapshot to disk.
    
    If path doesn't exist, it will be written. If it exists,
    it could be appended to or overwritten depending on usage,
    but typically one session bundle supersedes the last within
    the same session directory.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    
    # Optional metadata wrapper
    snapshot = {
        "snapshot_generated_at": datetime.datetime.now().isoformat(),
        "bundle": state
    }
    
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2)
