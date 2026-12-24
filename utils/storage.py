"""Storage abstraction with an atomic JSON persistence implementation.

Keeping persistence behind a clean interface allows swapping JSON files for
SQLite, PostgreSQL, or a cloud datastore later without changing business logic.
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Tuple

_JSON_CACHE: Dict[Path, Tuple[int, int, Any]] = {}


class StorageError(RuntimeError):
    """Raised when persistent storage cannot be read or written safely."""


class StorageBackend(ABC):
    """Abstract interface for document/collection persistence."""

    @abstractmethod
    def load(self, default: Any = None) -> Any:
        """Load persisted data or return ``default`` when empty/missing."""

    @abstractmethod
    def save(self, data: Any) -> None:
        """Persist data atomically."""

    @abstractmethod
    def clear(self, empty_value: Any = None) -> None:
        """Reset stored data to ``empty_value``."""


class JSONStorage(StorageBackend):
    """Atomic JSON file storage backend with corruption recovery."""

    def __init__(self, file_path: Path | str) -> None:
        self.file_path = Path(file_path)

    def _ensure_parent(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

    def load(self, default: Any = None) -> Any:
        """Read and deserialize JSON data with mtime-keyed in-memory caching."""
        fallback = [] if default is None else default
        if not self.file_path.exists():
            _JSON_CACHE.pop(self.file_path.resolve(), None)
            return fallback
        try:
            stat = self.file_path.stat()
            cache_key = self.file_path.resolve()
            cached = _JSON_CACHE.get(cache_key)
            if cached is not None and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
                return copy.deepcopy(cached[2])
            raw = self.file_path.read_text(encoding="utf-8").strip()
            if not raw:
                return fallback
            parsed = json.loads(raw)
            _JSON_CACHE[cache_key] = (stat.st_mtime_ns, stat.st_size, parsed)
            return copy.deepcopy(parsed)
        except json.JSONDecodeError:
            # Preserve corrupt file as .bak so user data is never silently lost
            _JSON_CACHE.pop(self.file_path.resolve(), None)
            try:
                backup_path = self.file_path.with_suffix(self.file_path.suffix + ".bak")
                os.replace(self.file_path, backup_path)
            except OSError:
                pass
            return fallback
        except OSError as exc:
            raise StorageError(f"Failed to read storage file: {self.file_path.name}") from exc

    def save(self, data: Any) -> None:
        """Write JSON atomically using a temporary file in the same directory."""
        self._ensure_parent()
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.file_path.parent),
            prefix=f".{self.file_path.stem}_",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                json.dump(data, tmp_file, indent=2, ensure_ascii=False)
                tmp_file.flush()
            os.replace(tmp_name, self.file_path)
            stat = self.file_path.stat()
            _JSON_CACHE[self.file_path.resolve()] = (stat.st_mtime_ns, stat.st_size, copy.deepcopy(data))
        except (OSError, TypeError, ValueError) as exc:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise StorageError(f"Failed to write storage file: {self.file_path.name}") from exc

    def clear(self, empty_value: Any = None) -> None:
        """Overwrite storage with an empty structure."""
        target = [] if empty_value is None else empty_value
        self.save(target)
