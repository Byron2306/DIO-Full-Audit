"""Read-only native evidence bridge for Aemulus M1.3."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import csv

SCHEMA = "dio.aemulus.native_evidence.v1"
REQUEST_SCHEMA = "dio.aemulus.organ_request.v1"

SOURCE_ANCHORS = {
    "hivenance": (
        "adapters/hivenance/commercial_phoenix.py",
        "market_sensorium/ingest.py",
    ),
    "sensorium": (
        "adapters/sensorium/commercial_episode.py",
        "market_sensorium/competitive_offers.py",
    ),
    "market_command": (
        "market_command/commercial_opportunity_projection.py",
        "market_command/commercial_opportunity_read.py",
    ),
    "legalis": (
        "adapters/legalis/service.py",
        "adapters/legalis/decision_ledger.py",
    ),
    "metamorphosis": (
        "metamorphic/registry.py",
        "metamorphic/resolver.py",
        "metamorphic/composition.py",
    ),
}

def _digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()

def source_inventory(repo_root: str | Path) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    organs = {}

    for organ, paths in SOURCE_ANCHORS.items():
        records = []

        for relative in paths:
            path = root / relative

            if path.is_file():
                records.append({
                    "path": relative,
                    "state": "SOURCE_PRESENT",
                    "sha256": _digest(path),
                })
            else:
                records.append({
                    "path": relative,
                    "state": "SOURCE_MISSING",
                    "sha256": None,
                })

        organs[organ] = records

    return {
        "schema": SCHEMA,
        "organ_sources": organs,
        "runtime_verified": False,
        "external_effects": False,
        "authority_created": False,
    }

def atlas_snapshot(repo_root: str | Path) -> dict[str, Any]:
    """Read native ATLAS signature CSV without importing execution engines.

    This is a source-level projection, not AtlasRegistry.load validation.
    """
    root = Path(repo_root).resolve()

    registry_source = root / "atlas/registry.py"
    if not registry_source.is_file():
        raise FileNotFoundError("ATLAS_REGISTRY_SOURCE_MISSING")

    import ast

    tree = ast.parse(
        registry_source.read_text(encoding="utf-8")
    )

    constants = {}

    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue

        if len(node.targets) != 1:
            continue

        target = node.targets[0]

        if not isinstance(target, ast.Name):
            continue

        if target.id not in (
            "ATLAS_CONFIG_ROOT", "SIGNATURE_FILE"
        ):
            continue

        try:
            constants[target.id] = ast.literal_eval(node.value)
        except (ValueError, TypeError):
            pass

    if not all(
        key in constants
        for key in ("ATLAS_CONFIG_ROOT", "SIGNATURE_FILE")
    ):
        raise ValueError(
            "ATLAS_SIGNATURE_CONFIG_UNRESOLVED"
        )

    cfg = (root / constants["ATLAS_CONFIG_ROOT"]).resolve()
    signature_file = (cfg / constants["SIGNATURE_FILE"]).resolve()

    if not signature_file.is_relative_to(root):
        raise ValueError("ATLAS_SIGNATURE_PATH_ESCAPE")

    if not signature_file.is_file():
        raise FileNotFoundError(
            "ATLAS_SIGNATURE_FILE_MISSING"
        )

    signatures = []

    with signature_file.open(
        newline="", encoding="utf-8-sig"
    ) as handle:
        reader = csv.DictReader(handle)

        required = {
            "signature_id", "capability_id", "unit_id",
            "authority_ceiling", "execution_truth_class",
            "registry_binding", "analogy_state",
            "work_pattern_ids", "primitive_ids"
        }

        if not required.issubset(reader.fieldnames or []):
            raise ValueError(
                "ATLAS_SIGNATURE_SCHEMA_MISMATCH"
            )

        for row in reader:
            if not all(
                row.get(key)
                for key in (
                    "signature_id", "capability_id", "unit_id"
                )
            ):
                raise ValueError(
                    "ATLAS_SIGNATURE_ROW_INCOMPLETE"
                )

            signatures.append({
                "signature_id": row["signature_id"],
                "capability_id": row["capability_id"],
                "unit_id": row["unit_id"],
                "authority_ceiling": row["authority_ceiling"],
                "execution_truth_class": row[
                    "execution_truth_class"
                ],
                "registry_binding": row["registry_binding"],
                "analogy_state": row["analogy_state"],
                "work_pattern_ids": [
                    value.strip()
                    for value in row["work_pattern_ids"].split("|")
                    if value.strip()
                ],
                "primitive_ids": [
                    value.strip()
                    for value in row["primitive_ids"].split("|")
                    if value.strip()
                ],
            })

    signatures.sort(
        key=lambda row: (
            row["capability_id"],
            row["signature_id"]
        )
    )

    return {
        "schema": "dio.aemulus.atlas_snapshot.v1",
        "source": "ATLAS_CANONICAL_SIGNATURE_CSV",
        "source_path": str(
            signature_file.relative_to(root)
        ),
        "source_sha256": _digest(signature_file),
        "signature_count": len(signatures),
        "signatures": signatures,
        "registry_validation": "NOT_PERFORMED",
        "native_execution_reverified": False,
        "authority_created": False,
    }


def research_request(
    finding_id: str,
    rival: str,
    capability: str,
    question: str,
    counterhypothesis: str,
    source_inventory_digest: str,
) -> dict[str, Any]:
    required = (
        finding_id, rival, capability, question,
        counterhypothesis, source_inventory_digest
    )
    if not all(isinstance(x, str) and x.strip() for x in required):
        raise ValueError("INCOMPLETE_RESEARCH_REQUEST")

    return {
        "schema": REQUEST_SCHEMA,
        "destination": "hivenance",
        "finding_id": finding_id,
        "subject": rival,
        "capability": capability,
        "research_question": question,
        "counterhypothesis": counterhypothesis,
        "required_outputs": [
            "source_urls",
            "source_provenance",
            "publication_or_observation_dates",
            "supporting_evidence",
            "contradicting_evidence",
            "unresolved_questions",
        ],
        "source_inventory_digest": source_inventory_digest,
        "state": "PREPARED_NOT_DISPATCHED",
        "external_effects": False,
        "authority_created": False,
    }

def review_packets(
    finding_id: str,
    research_digest: str,
) -> dict[str, Any]:
    if not finding_id.strip() or not research_digest.strip():
        raise ValueError("MISSING_REVIEW_BINDING")

    purposes = {
        "sensorium": "OBSERVATION_CANDIDATE",
        "market_command": "OPPORTUNITY_RESEARCH_CANDIDATE",
        "legalis": "COMPARATIVE_CLAIM_REVIEW_CANDIDATE",
        "metamorphosis": "COMPOSITION_HYPOTHESIS_CANDIDATE",
    }

    return {
        organ: {
            "schema": REQUEST_SCHEMA,
            "destination": organ,
            "finding_id": finding_id,
            "research_digest": research_digest,
            "purpose": purpose,
            "state": "PREPARED_NOT_DISPATCHED",
            "external_effects": False,
            "authority_created": False,
        }
        for organ, purpose in purposes.items()
    }

def canonical_digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
        ensure_ascii=True
    ).encode()
    return "sha256:" + hashlib.sha256(encoded).hexdigest()
