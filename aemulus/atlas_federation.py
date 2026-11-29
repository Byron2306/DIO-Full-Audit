"""Read-only ATLAS federation for Aemulus M2.0."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

TABLES = {
    "signatures": ("dio_atlas_capability_signatures.csv", "signature_id"),
    "domains": ("dio_atlas_universal_domain_registry.csv", "domain_id"),
    "primitives": ("dio_atlas_work_primitives.csv", "primitive_id"),
    "patterns": ("dio_atlas_work_pattern_crosswalk.csv", "work_pattern_id"),
    "morphologies": ("dio_atlas_job_morphologies.csv", "template_id"),
    "pivot_tasks": ("dio_atlas_pivot_gauntlet.csv", "task_id"),
    "sources": ("dio_atlas_source_federation.csv", "source_id"),
    "incarnations": ("dio_meta_incarnation_crosswalk.csv", "incarnation"),
    "profiles": ("dio_meta_profile_crosswalk.csv", "profile_name"),
}


def split_ids(value):
    return tuple(x.strip() for x in (value or "").split("|") if x.strip())


def read_table(root, filename, key):
    path = root / filename
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or key not in reader.fieldnames:
            raise ValueError(f"INVALID_TABLE_SCHEMA:{filename}")
        rows = list(reader)

    if any(None in row for row in rows):
        raise ValueError(f"MALFORMED_CSV_ROW:{filename}")

    ids = [row[key].strip() for row in rows]
    if any(not value for value in ids):
        raise ValueError(f"MISSING_IDENTIFIER:{filename}")
    if len(ids) != len(set(ids)):
        raise ValueError(f"DUPLICATE_IDENTIFIER:{filename}")

    return rows


def build_federation(root):
    root = Path(root).resolve(strict=True)
    tables = {
        name: read_table(root, filename, key)
        for name, (filename, key) in TABLES.items()
    }

    known = {
        name: {row[key] for row in tables[name]}
        for name, (_, key) in TABLES.items()
    }

    # Referential checks are restricted to canonical local IDs.
    relationships = (
        ("signatures", "primitive_ids", "primitives"),
        ("signatures", "work_pattern_ids", "patterns"),
        ("morphologies", "required_primitive_ids", "primitives"),
        ("morphologies", "required_work_pattern_ids", "patterns"),
        ("pivot_tasks", "required_primitive_ids", "primitives"),
        ("pivot_tasks", "required_work_pattern_ids", "patterns"),
        ("pivot_tasks", "domain_id", "domains"),
        ("incarnations", "canonical_work_pattern_ids", "patterns"),
        ("incarnations", "candidate_work_pattern_ids", "patterns"),
        ("incarnations", "atlas_domain_ids", "domains"),
        ("profiles", "atlas_domain_ids", "domains"),
        ("domains", "parent_domain_id", "domains"),
    )

    unresolved = []
    for source, field, target in relationships:
        source_key = TABLES[source][1]
        for row in tables[source]:
            for identifier in split_ids(row.get(field)):
                if identifier not in known[target]:
                    unresolved.append({
                        "table": source,
                        "record": row[source_key],
                        "field": field,
                        "missing": identifier,
                    })

    signatures = [
        {
            "signature_id": row["signature_id"],
            "capability_id": row["capability_id"],
            "unit_id": row["unit_id"],
            "execution_truth_class": row["execution_truth_class"],
            "registry_binding": row["registry_binding"],
            "authority_ceiling": row["authority_ceiling"],
            "primitive_ids": split_ids(row["primitive_ids"]),
            "work_pattern_ids": split_ids(row["work_pattern_ids"]),
            "runtime_verified_by_aemulus": False,
        }
        for row in tables["signatures"]
    ]

    incarnations = [
        {
            "incarnation": row["incarnation"],
            "primary_family": row["primary_family"],
            "execution_truth_class": row["execution_truth_class"],
            "metamorphic_registry_binding": row["metamorphic_registry_binding"],
            "atlas_domain_ids": split_ids(row["atlas_domain_ids"]),
            "runtime_verified_by_aemulus": False,
        }
        for row in tables["incarnations"]
    ]

    result = {
        "schema": "dio.aemulus.atlas_federation.v1",
        "counts": {name: len(rows) for name, rows in tables.items()},
        "signatures": signatures,
        "incarnations": incarnations,
        "unresolved_references": unresolved,
        "registry_validation": "STRUCTURAL_ONLY",
        "runtime_execution_validation": "NOT_PERFORMED",
        "candidate_promotion": "REFUSE",
        "external_release": "REFUSE",
        "external_effects": False,
    }

    canonical = json.dumps(
        result, sort_keys=True, separators=(",", ":")
    ).encode()
    result["projection_sha256"] = hashlib.sha256(canonical).hexdigest()
    return result
