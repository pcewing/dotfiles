#!/usr/bin/env python

from __future__ import annotations

import contextlib
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from dot.lib.common.log import Log


class VersionCache:
    """
    A small TTL-based cache for "latest version" lookups.

    File schema (YAML):
    versions:
      foo:
        version: "v1.2.3"
        source: "github:owner/repo"
        update_time: "2025-12-14T17:42:10Z"
        last_attempt: "2025-12-14T17:42:10Z"
        last_error: "optional string"
    """

    CACHE_PATH = Path("./version_cache.yaml")
    MAX_AGE_DAYS = 7
    ENABLED = True

    @staticmethod
    def init(
        enabled: bool,
        cache_path: Path,
        max_age_days: int,
    ) -> None:
        VersionCache.ENABLED = enabled
        VersionCache.CACHE_PATH = cache_path
        VersionCache.MAX_AGE_DAYS = max_age_days

    @staticmethod
    def get_version(
        name: str,
        *,
        use_stale_on_failed_attempt: bool = True,
        failure_cooldown_seconds: int | None = None,
    ) -> dict[str, Any] | None:
        """
        Returns the cached entry for `name`, or None if not present / not usable.

        Cache freshness is controlled by VersionCache.MAX_AGE_DAYS:
          - MAX_AGE_DAYS > 0 : entry must be newer than that many days
          - MAX_AGE_DAYS <= 0: freshness check disabled; always accept cached entry

        Negative caching behavior:
          - If the entry is stale (or missing) and there's evidence of a more recent
            failed attempt (last_attempt > update_time), then (optionally) return the
            cached entry anyway and print a warning, instead of treating it as a miss.
          - If failure_cooldown_seconds is set, the "failed attempt" shortcut only
            applies when last_attempt is within that cooldown window from now.
        """
        if not VersionCache.ENABLED:
            return None

        data = VersionCache._load()
        versions = data.get("versions", {})
        if not isinstance(versions, dict):
            # Corrupt schema; treat as empty.
            return None

        entry = versions.get(name)
        if not isinstance(entry, dict):
            return None

        # An entry made only by add_failed_attempt has no version to offer.
        if not entry.get("version"):
            return None

        # If TTL is disabled, return entry immediately
        max_age_days = getattr(VersionCache, "MAX_AGE_DAYS", None)
        if max_age_days is None or max_age_days <= 0:
            return entry

        max_age_seconds = max_age_days * 24 * 60 * 60

        now = VersionCache._utc_now()
        update_dt = VersionCache._parse_iso_utc(entry.get("update_time"))

        if update_dt is not None:
            age = (now - update_dt).total_seconds()
            if age <= max_age_seconds:
                return entry

        # Entry is stale (or missing update_time). Consider negative caching.
        if use_stale_on_failed_attempt:
            last_attempt_dt = VersionCache._parse_iso_utc(entry.get("last_attempt"))
            if last_attempt_dt is not None:
                # Failed attempt after last successful update?
                failed_after_update = update_dt is None or last_attempt_dt > update_dt

                within_cooldown = True
                if failure_cooldown_seconds is not None:
                    within_cooldown = (
                        now - last_attempt_dt
                    ).total_seconds() <= failure_cooldown_seconds

                if failed_after_update and within_cooldown:
                    last_err = entry.get("last_error")
                    msg = (
                        f"[VersionCache] Using stale cached version for '{name}' "
                        f"because a recent fetch attempt failed."
                    )
                    if last_err:
                        msg += f" Last error: {last_err}"
                    Log.warn(msg)
                    return entry

        return None

    @staticmethod
    def update_version(
        name: str, version: str, source: str | None = None
    ) -> dict[str, Any]:
        """
        Upserts a successful version lookup.
        - Sets update_time to now (UTC ISO8601, Z).
        - Also sets last_attempt to now (since we just attempted).
        - Clears last_error.
        Returns the updated entry.
        """
        data = VersionCache._load()
        versions = data.setdefault("versions", {})
        if not isinstance(versions, dict):
            data["versions"] = {}
            versions = data["versions"]

        now_iso = VersionCache._utc_now_iso()

        entry = versions.get(name)
        if not isinstance(entry, dict):
            entry = {}
            versions[name] = entry

        entry["version"] = version
        if source is not None:
            entry["source"] = source
        entry["update_time"] = now_iso
        entry["last_attempt"] = now_iso
        entry.pop("last_error", None)

        VersionCache._save(data)
        return entry

    @staticmethod
    def add_failed_attempt(
        name: str, error: str | None = None, source: str | None = None
    ) -> dict[str, Any]:
        """
        Records a failed attempt to refresh a version.
        - Sets last_attempt to now (UTC ISO8601, Z).
        - Stores last_error (if provided).
        - Optionally updates source.
        Does NOT modify update_time/version.
        Returns the updated entry.
        """
        data = VersionCache._load()
        versions = data.setdefault("versions", {})
        if not isinstance(versions, dict):
            data["versions"] = {}
            versions = data["versions"]

        now_iso = VersionCache._utc_now_iso()

        entry = versions.get(name)
        if not isinstance(entry, dict):
            entry = {}
            versions[name] = entry

        if source is not None:
            entry["source"] = source
        entry["last_attempt"] = now_iso
        if error is not None:
            entry["last_error"] = error

        VersionCache._save(data)
        return entry

    # -----------------------------
    # Internal helpers
    # -----------------------------

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(UTC)

    @staticmethod
    def _utc_now_iso() -> str:
        # Use second precision, Z suffix.
        return (
            VersionCache._utc_now()
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )

    @staticmethod
    def _parse_iso_utc(value: Any) -> datetime | None:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, str) and value:
            try:
                s = value.strip()
                # Accept "...Z" and "+00:00"
                if s.endswith("Z"):
                    s = s[:-1] + "+00:00"
                dt = datetime.fromisoformat(s)
            except Exception:
                return None
        else:
            return None
        if dt.tzinfo is None:
            # Assume UTC if timezone omitted (best-effort)
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    @staticmethod
    def _load() -> dict[str, Any]:
        path = VersionCache.CACHE_PATH
        if not path.exists():
            return {"versions": {}}

        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception:
            # If unreadable, don't clobber the file automatically; just act like empty.
            Log.warn(f"[VersionCache] failed to parse cache file: {path}")
            return {"versions": {}}

        if not isinstance(data, dict):
            return {"versions": {}}
        data.setdefault("versions", {})
        return data

    @staticmethod
    def _save(data: dict[str, Any]) -> None:
        path = VersionCache.CACHE_PATH
        path.parent.mkdir(parents=True, exist_ok=True)

        serialized = yaml.safe_dump(data, sort_keys=True, default_flow_style=False)

        # Atomic write: temp file in same directory, then replace.
        tmp_fd = None
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(path.parent),
                delete=False,
                prefix=path.name + ".tmp.",
            ) as f:
                tmp_fd = f.fileno()
                tmp_path = f.name
                f.write(serialized)
                f.flush()
                os.fsync(tmp_fd)

            os.replace(tmp_path, path)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                with contextlib.suppress(Exception):
                    os.remove(tmp_path)
