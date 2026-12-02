"""SQLite persistence for exposure and conversion events."""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from abtest.events import ConversionEvent, ExposureEvent, ensure_utc, utc_now
from abtest.exceptions import InvalidConfigurationError, StorageError


class SqliteEventStore:
    """Local SQLite event log, separate from JSON experiment config storage."""

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.path),
            check_same_thread=False,
            isolation_level=None,
            timeout=30.0,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._migrate()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _migrate(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS exposures (
                event_id TEXT PRIMARY KEY,
                experiment_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                variant TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_exposures_exp_user
                ON exposures (experiment_id, user_id, timestamp_utc);

            CREATE TABLE IF NOT EXISTS conversions (
                event_id TEXT PRIMARY KEY,
                experiment_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                event_name TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_conversions_exp_user_event
                ON conversions (experiment_id, user_id, event_name, timestamp_utc);
            """
        )

    def record_exposure(self, event: ExposureEvent) -> None:
        self._upsert_idempotent(
            table="exposures",
            event_id=event.event_id,
            columns={
                "experiment_id": event.experiment_id,
                "user_id": event.user_id,
                "variant": event.variant,
                "timestamp_utc": ensure_utc(event.timestamp).isoformat(),
            },
            insert_sql="""
                INSERT INTO exposures (
                    event_id, experiment_id, user_id, variant, timestamp_utc, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            insert_params=(
                event.event_id,
                event.experiment_id,
                event.user_id,
                event.variant,
                ensure_utc(event.timestamp).isoformat(),
                utc_now().isoformat(),
            ),
        )

    def record_conversion(self, event: ConversionEvent) -> None:
        self._upsert_idempotent(
            table="conversions",
            event_id=event.event_id,
            columns={
                "experiment_id": event.experiment_id,
                "user_id": event.user_id,
                "event_name": event.event_name,
                "timestamp_utc": ensure_utc(event.timestamp).isoformat(),
            },
            insert_sql="""
                INSERT INTO conversions (
                    event_id, experiment_id, user_id, event_name, timestamp_utc, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            insert_params=(
                event.event_id,
                event.experiment_id,
                event.user_id,
                event.event_name,
                ensure_utc(event.timestamp).isoformat(),
                utc_now().isoformat(),
            ),
        )

    def list_exposures(self, experiment_id: str) -> list[ExposureEvent]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT event_id, experiment_id, user_id, variant, timestamp_utc
                FROM exposures
                WHERE experiment_id = ?
                ORDER BY timestamp_utc ASC, event_id ASC
                """,
                (experiment_id,),
            ).fetchall()
        return [
            ExposureEvent(
                event_id=row["event_id"],
                experiment_id=row["experiment_id"],
                user_id=row["user_id"],
                variant=row["variant"],
                timestamp=datetime.fromisoformat(row["timestamp_utc"]),
            )
            for row in rows
        ]

    def list_conversions(self, experiment_id: str, event_name: str | None = None) -> list[ConversionEvent]:
        query = """
            SELECT event_id, experiment_id, user_id, event_name, timestamp_utc
            FROM conversions
            WHERE experiment_id = ?
        """
        params: list[str] = [experiment_id]
        if event_name is not None:
            query += " AND event_name = ?"
            params.append(event_name)
        query += " ORDER BY timestamp_utc ASC, event_id ASC"
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [
            ConversionEvent(
                event_id=row["event_id"],
                experiment_id=row["experiment_id"],
                user_id=row["user_id"],
                event_name=row["event_name"],
                timestamp=datetime.fromisoformat(row["timestamp_utc"]),
            )
            for row in rows
        ]

    def _upsert_idempotent(
        self,
        *,
        table: str,
        event_id: str,
        columns: dict[str, str],
        insert_sql: str,
        insert_params: tuple,
    ) -> None:
        if not event_id or not isinstance(event_id, str):
            raise InvalidConfigurationError("event_id must be a non-empty string")

        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                existing = self._conn.execute(
                    f"SELECT * FROM {table} WHERE event_id = ?",
                    (event_id,),
                ).fetchone()
                if existing is not None:
                    for key, value in columns.items():
                        if existing[key] != value:
                            self._conn.execute("ROLLBACK")
                            raise StorageError(
                                f"event_id '{event_id}' already exists in {table} "
                                "with different payload"
                            )
                    self._conn.execute("COMMIT")
                    return
                self._conn.execute(insert_sql, insert_params)
                self._conn.execute("COMMIT")
            except StorageError:
                raise
            except sqlite3.Error as exc:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise StorageError(f"failed to write {table} event '{event_id}'") from exc
