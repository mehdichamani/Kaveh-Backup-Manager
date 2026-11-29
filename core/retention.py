import os
import time
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple

@dataclass
class CleanupResult:
    files_removed: int
    bytes_freed: int
    errors: List[str]

def run_retention_policy(target_dir: str, max_age_days: int) -> CleanupResult:
    from .copier import resolve_path
    dir_path = resolve_path(target_dir)
    if not dir_path.exists() or max_age_days <= 0:
        return CleanupResult(files_removed=0, bytes_freed=0, errors=[])

    now = time.time()
    cutoff = now - (max_age_days * 86400)
    removed_count = 0
    freed_bytes = 0
    errors = []

    try:
        for root, _, files in os.walk(dir_path):
            for fn in files:
                fp = Path(root) / fn
                try:
                    stat = fp.stat()
                    if stat.st_mtime < cutoff:
                        size = stat.st_size
                        fp.unlink()
                        removed_count += 1
                        freed_bytes += size
                except Exception as e:
                    errors.append(f"Failed to delete {fp}: {str(e)}")
    except Exception as e:
        errors.append(f"Retention error walking directory {target_dir}: {str(e)}")

    return CleanupResult(files_removed=removed_count, bytes_freed=freed_bytes, errors=errors)


def run_source_cleanup(source_dir: str, dest_dir: str, max_age_days: int) -> CleanupResult:
    """Deletes files older than max_age_days from source_dir only if they exist in dest_dir with matching size."""
    from .copier import resolve_path
    src_path = resolve_path(source_dir)
    dst_path = resolve_path(dest_dir)
    if not src_path.exists() or not dst_path.exists() or max_age_days <= 0:
        return CleanupResult(files_removed=0, bytes_freed=0, errors=[])

    now = time.time()
    cutoff = now - (max_age_days * 86400)
    removed_count = 0
    freed_bytes = 0
    errors = []

    try:
        for root, _, files in os.walk(src_path):
            for fn in files:
                fp = Path(root) / fn
                try:
                    stat = fp.stat()
                    if stat.st_mtime < cutoff:
                        rel = fp.relative_to(src_path)
                        dst_fp = dst_path / rel
                        if dst_fp.exists() and dst_fp.stat().st_size == stat.st_size:
                            size = stat.st_size
                            fp.unlink()
                            removed_count += 1
                            freed_bytes += size
                except Exception as e:
                    errors.append(f"Failed to delete source file {fp}: {str(e)}")
    except Exception as e:
        errors.append(f"Source cleanup error walking directory {source_dir}: {str(e)}")

    return CleanupResult(files_removed=removed_count, bytes_freed=freed_bytes, errors=errors)
