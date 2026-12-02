"""JSON filesystem storage with atomic writes."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterable

from abtest.exceptions import StorageError
from abtest.models import Experiment
from abtest.storage.base import StorageBackend


class FilesystemStorage(StorageBackend):
    """Store each experiment as a JSON file under a root directory."""

    def __init__(self, root_dir: str | os.PathLike[str]) -> None:
        self.root = Path(root_dir)
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(f"unable to create storage directory: {self.root}") from exc

    def _path_for(self, experiment_id: str) -> Path:
        safe_id = experiment_id.replace(os.sep, "_").replace("/", "_").replace("\\", "_")
        return self.root / f"{safe_id}.json"

    def save(self, experiment: Experiment) -> None:
        path = self._path_for(experiment.id)
        payload = json.dumps(experiment.to_dict(), indent=2, sort_keys=True)
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=self.root)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_name, path)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
        except OSError as exc:
            raise StorageError(f"failed to save experiment '{experiment.id}'") from exc

    def load(self, experiment_id: str) -> Experiment | None:
        path = self._path_for(experiment_id)
        if not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            return Experiment.from_dict(data)
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"failed to load experiment '{experiment_id}'") from exc

    def delete(self, experiment_id: str) -> bool:
        path = self._path_for(experiment_id)
        if not path.exists():
            return False
        try:
            path.unlink()
            return True
        except OSError as exc:
            raise StorageError(f"failed to delete experiment '{experiment_id}'") from exc

    def list_ids(self) -> Iterable[str]:
        try:
            for path in sorted(self.root.glob("*.json")):
                try:
                    with path.open("r", encoding="utf-8") as handle:
                        data = json.load(handle)
                    yield str(data["id"])
                except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                    raise StorageError(f"failed to read experiment file: {path.name}") from exc
        except OSError as exc:
            raise StorageError(f"failed to list experiments in {self.root}") from exc
