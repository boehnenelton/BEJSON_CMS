# Domains: [global, python, data_bejson, branding, libraries_104]
"""
Tier 2 Infrastructure: Thread-Safe MFDB Database Context & Write Mutex.

Provides a process-wide reentrant lock (`DB_WRITE_LOCK`) and a thin locked
wrapper around `CMSCore` so concurrent background threads (static site builds,
media upload workers, and interactive Admin requests) never race on mutating
MFDB writes or Factory Reset.

Pure Python — zero Flask dependency.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from infra.inf_paths import CMSPaths, ensure_lib_on_syspath, get_default_paths

ensure_lib_on_syspath()
import lib_bejson_CMS_cms_core as CMSCore  # noqa: E402

# Process-wide reentrant lock guarding mutating MFDB operations & Factory Reset.
DB_WRITE_LOCK = threading.RLock()


@contextmanager
def db_write_transaction() -> Iterator[None]:
    """Acquire the global MFDB write lock for multi-step atomic mutations."""
    with DB_WRITE_LOCK:
        yield


class LockedCMSCore:
    """
    Drop-in thread-safe proxy around `CMSCore.CMSCore`.

    All mutating operations acquire `DB_WRITE_LOCK`; read-only queries delegate
    directly while exposing the underlying CMSCore attributes transparently.
    """

    def __init__(self, manifest_path: str | Path, lock: Optional[threading.RLock] = None):
        self._manifest_path = str(manifest_path)
        self._lock = lock or DB_WRITE_LOCK
        self._core = CMSCore.CMSCore(self._manifest_path)

    @property
    def manifest_path(self) -> str:
        return self._manifest_path

    def mount(self) -> Any:
        with self._lock:
            return self._core.mount()

    def get_records(self, entity_name: str, *args: Any, **kwargs: Any) -> list[dict]:
        return self._core.get_records(entity_name, *args, **kwargs)

    def add_record(self, entity_name: str, record: dict, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._core.add_record(entity_name, record, *args, **kwargs)

    def update_record(self, entity_name: str, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._core.update_record(entity_name, *args, **kwargs)

    def delete_record(self, entity_name: str, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._core.delete_record(entity_name, *args, **kwargs)

    def commit(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._core.commit(*args, **kwargs)

    def sync_manifest_count(self, entity_name: str, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._core.sync_manifest_count(entity_name, *args, **kwargs)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._core, item)


_DB_INSTANCES: dict[str, LockedCMSCore] = {}
_DB_REGISTRY_LOCK = threading.Lock()


def get_db(paths: Optional[CMSPaths] = None, manifest_path: Optional[str | Path] = None) -> LockedCMSCore:
    """Return a cached thread-safe `LockedCMSCore` instance for the given manifest."""
    if manifest_path is not None:
        mpath = str(Path(manifest_path).resolve())
    else:
        p = paths or get_default_paths()
        mpath = str(p.manifest_path.resolve())
    with _DB_REGISTRY_LOCK:
        inst = _DB_INSTANCES.get(mpath)
        if inst is None:
            inst = LockedCMSCore(mpath)
            _DB_INSTANCES[mpath] = inst
        return inst


def reset_db_cache(manifest_path: Optional[str | Path] = None) -> None:
    """Drop cached DB handle(s) (useful in isolated tests or after Factory Reset)."""
    with _DB_REGISTRY_LOCK:
        if manifest_path is None:
            _DB_INSTANCES.clear()
        else:
            _DB_INSTANCES.pop(str(Path(manifest_path).resolve()), None)
