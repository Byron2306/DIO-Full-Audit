"""Aemulus M2.1: read-only, source-bound ATLAS capability graph."""

from __future__ import annotations

from pathlib import Path

from aemulus.atlas_federation import TABLES, read_table, split_ids


def _tables(root):
    root = Path(root).resolve(strict=True)
    return {
        name: read_table(root, filename, key)
        for name, (filename, key) in TABLES.items()
    }


def _index(rows, key):
    return {row[key]: row for row in rows}


def explore_incarnation(root, incarnation):
    if not isinstance(incarnation, str) or not incarnation.strip():
        raise ValueError("MISSING_INCARNATION")

    tables = _tables(root)
    candidates = [
        row for row in tables["incarnations"]
        if row["incarnation"].casefold() == incarnation.strip().casefold()
    ]
    if len(candidates) != 1:
        raise ValueError("INCARNATION_NOT_UNIQUELY_FOUND")

    record = candidates[0]
    domains = _index(tables["domains"], "domain_id")
    patterns = _index(tables["patterns"], "work_pattern_id")
    primitives = _index(tables["primitives"], "primitive_id")

    pattern_ids = tuple(dict.fromkeys(
        split_ids(record.get("canonical_work_pattern_ids")) +
        split_ids(record.get("candidate_work_pattern_ids"))
    ))

    domain_ids = split_ids(record.get("atlas_domain_ids"))

    primitive_ids = tuple(dict.fromkeys(
        primitive_id
        for pattern_id in pattern_ids
        for primitive_id in split_ids(
            patterns.get(pattern_id, {}).get("primitive_ids")
        )
    ))

    signature_matches = [
        {
            "signature_id": row["signature_id"],
            "capability_id": row["capability_id"],
            "unit_id": row["unit_id"],
            "execution_truth_class": row["execution_truth_class"],
            "registry_binding": row["registry_binding"],
            "match_basis": "EXACT_CAPABILITY_ID",
            "runtime_verified": False,
        }
        for row in tables["signatures"]
        if row["capability_id"] == record["incarnation"]
    ]

    unresolved = [
        {"kind": "domain", "id": value}
        for value in domain_ids if value not in domains
    ] + [
        {"kind": "pattern", "id": value}
        for value in pattern_ids if value not in patterns
    ] + [
        {"kind": "primitive", "id": value}
        for value in primitive_ids if value not in primitives
    ]

    return {
        "schema": "dio.aemulus.capability_graph.v1",
        "incarnation": record["incarnation"],
        "primary_family": record.get("primary_family", ""),
        "source_maturity": record.get("source_maturity", ""),
        "execution_truth_class": record.get("execution_truth_class", ""),
        "metamorphic_registry_binding": record.get(
            "metamorphic_registry_binding", ""
        ),
        "domains": [
            {
                "domain_id": value,
                "domain_name": domains[value].get("domain_name", ""),
                "professional_authority_required": domains[value].get(
                    "professional_authority_required", ""
                ),
                "safety_criticality": domains[value].get(
                    "safety_criticality", ""
                ),
            }
            for value in domain_ids if value in domains
        ],
        "work_patterns": [
            {
                "work_pattern_id": value,
                "work_pattern_name": patterns[value].get(
                    "work_pattern_name", ""
                ),
                "canonical_status": patterns[value].get(
                    "canonical_status", ""
                ),
            }
            for value in pattern_ids if value in patterns
        ],
        "primitives": [
            {
                "primitive_id": value,
                "primitive_name": primitives[value].get(
                    "primitive_name", ""
                ),
                "authority_sensitive": primitives[value].get(
                    "authority_sensitive", ""
                ),
            }
            for value in primitive_ids if value in primitives
        ],
        "signature_matches": signature_matches,
        "unresolved_references": unresolved,
        "relationship_basis": "ATLAS_DECLARED_CROSSWALKS",
        "composition_execution_verified": False,
        "runtime_execution_verified": False,
        "comparative_verdict": "UNDETERMINED",
        "external_release": "REFUSE",
        "external_effects": False,
    }
