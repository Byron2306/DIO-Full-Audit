"""Verified, read-only Pictora pose catalogue and paired DWPose assets.

The browser receives catalogue metadata only. Render-time resolution reads the
server-owned catalogue, validates confined paths and SHA-256 digests, and
returns immutable bytes for the pose photograph and its paired skeleton map.
No image generation or mutation occurs here.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
STORE = HERE / "deliverables" / "pictora_image_editor" / "pose-library"
CATALOG = STORE / "catalog.json"

SCHEMA = "dio.pictora.pose_catalogue.v1"
POSE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{2,95}$")
SHA256 = re.compile(r"^[a-f0-9]{64}$")
MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
MAX_IMAGE_BYTES = 20 * 1024 * 1024


class PoseLibraryRefusal(ValueError):
    """Raised when catalogue or paired pose provenance cannot be verified."""


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_asset_path(relative: Any, role: str) -> Path:
    if not isinstance(relative, str) or not relative:
        raise PoseLibraryRefusal(f"POSE_{role.upper()}_PATH_MISSING")
    candidate = Path(relative)
    if candidate.is_absolute() or not candidate.parts or ".." in candidate.parts:
        raise PoseLibraryRefusal(f"POSE_{role.upper()}_PATH_INVALID")
    if candidate.suffix.lower() not in MIME:
        raise PoseLibraryRefusal(f"POSE_{role.upper()}_FORMAT_UNSUPPORTED")
    root = STORE.resolve(strict=True)
    resolved = (root / candidate).resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise PoseLibraryRefusal(f"POSE_{role.upper()}_OUTSIDE_LIBRARY")
    if resolved.stat().st_size < 1 or resolved.stat().st_size > MAX_IMAGE_BYTES:
        raise PoseLibraryRefusal(f"POSE_{role.upper()}_SIZE_INVALID")
    return resolved


def _read_verified(row: dict, path_key: str, hash_key: str, role: str) -> tuple[bytes, Path]:
    expected = row.get(hash_key)
    if not isinstance(expected, str) or not SHA256.fullmatch(expected):
        raise PoseLibraryRefusal(f"POSE_{role.upper()}_HASH_INVALID")
    path = _safe_asset_path(row.get(path_key), role)
    payload = path.read_bytes()
    if _digest(payload) != expected:
        raise PoseLibraryRefusal(f"POSE_{role.upper()}_HASH_MISMATCH")
    return payload, path


def _load_catalog() -> dict:
    try:
        data = json.loads(CATALOG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PoseLibraryRefusal(f"POSE_CATALOG_UNAVAILABLE: {exc}") from exc
    if (
        not isinstance(data, dict)
        or data.get("schema") != SCHEMA
        or not isinstance(data.get("poses"), list)
        or data.get("pose_count") != len(data["poses"])
    ):
        raise PoseLibraryRefusal("POSE_CATALOG_SCHEMA_INVALID")
    seen: set[str] = set()
    for row in data["poses"]:
        if not isinstance(row, dict):
            raise PoseLibraryRefusal("POSE_CATALOG_ENTRY_INVALID")
        pose_id = row.get("id")
        if not isinstance(pose_id, str) or not POSE_ID.fullmatch(pose_id) or pose_id in seen:
            raise PoseLibraryRefusal("POSE_CATALOG_ID_INVALID_OR_DUPLICATED")
        seen.add(pose_id)
        if not isinstance(row.get("label"), str) or not row["label"].strip():
            raise PoseLibraryRefusal("POSE_CATALOG_LABEL_INVALID")
        if row.get("variant") not in {"body_only", "body_and_hands"}:
            raise PoseLibraryRefusal("POSE_CATALOG_VARIANT_INVALID")
        if not isinstance(row.get("hand_detection"), bool):
            raise PoseLibraryRefusal("POSE_CATALOG_HAND_FLAG_INVALID")
        # Verify both sides on catalogue reads. The render path repeats these
        # checks for the selected entry immediately before copying/submission.
        _read_verified(row, "original_path", "source_hash", "source")
        _read_verified(row, "skeleton_path", "map_hash", "skeleton")
    return data


def catalog() -> dict:
    """Return safe UI metadata after verifying every registered asset."""
    data = _load_catalog()
    poses = []
    for row in data["poses"]:
        poses.append({
            "id": row["id"],
            "label": row["label"],
            "variant": row["variant"],
            "group": row.get("group", "uncategorized"),
            "hand_detection": row["hand_detection"],
            "camera_framing": row.get("camera_framing", "UNVERIFIED"),
            "approval": row.get("approval", "PENDING_REVIEW"),
            "commercial_clearance": row.get("commercial_clearance", "NOT_ASSESSED"),
            "source_sha256": row["source_hash"],
            "skeleton_sha256": row["map_hash"],
            "thumbnail_url": f"/api/studio/pose-library/source/{row['id']}",
        })
    return {
        "schema": SCHEMA,
        "version": data.get("version", 1),
        "pose_count": len(poses),
        "poses": poses,
        "integrity": "ALL_REGISTERED_ASSETS_VERIFIED",
    }


def _find_pose(pose_id: str) -> dict:
    if not isinstance(pose_id, str) or not POSE_ID.fullmatch(pose_id):
        raise PoseLibraryRefusal("POSE_ID_INVALID")
    data = _load_catalog()
    matches = [row for row in data["poses"] if row["id"] == pose_id]
    if len(matches) != 1:
        raise PoseLibraryRefusal("POSE_NOT_FOUND_OR_DUPLICATED")
    return matches[0]


def source_image(pose_id: str) -> tuple[bytes, str, str]:
    """Return verified original pose photograph bytes, MIME and SHA-256."""
    row = _find_pose(pose_id)
    payload, path = _read_verified(row, "original_path", "source_hash", "source")
    return payload, MIME[path.suffix.lower()], row["source_hash"]


def verified_pose(pose_id: str) -> dict:
    """Return verified pose and skeleton bytes for render-time server binding."""
    row = _find_pose(pose_id)
    source_bytes, source_path = _read_verified(
        row, "original_path", "source_hash", "source"
    )
    skeleton_bytes, skeleton_path = _read_verified(
        row, "skeleton_path", "map_hash", "skeleton"
    )
    return {
        "id": row["id"],
        "label": row["label"],
        "group": row.get("group", "uncategorized"),
        "variant": row["variant"],
        "hand_detection": row["hand_detection"],
        "camera_framing": row.get("camera_framing", "UNVERIFIED"),
        "approval": row.get("approval", "PENDING_REVIEW"),
        "commercial_clearance": row.get("commercial_clearance", "NOT_ASSESSED"),
        "source_bytes": source_bytes,
        "source_filename": source_path.name,
        "source_mime": MIME[source_path.suffix.lower()],
        "source_sha256": row["source_hash"],
        "skeleton_bytes": skeleton_bytes,
        "skeleton_filename": skeleton_path.name,
        "skeleton_mime": MIME[skeleton_path.suffix.lower()],
        "skeleton_sha256": row["map_hash"],
    }
