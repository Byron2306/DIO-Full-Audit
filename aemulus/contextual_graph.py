"""Conservative, source-bound Aemulus capability graph."""

import hashlib
import json
from pathlib import Path


class GraphRefusal(ValueError):
    pass


def build_graph(facet_document):
    if facet_document.get("schema") != "dio.aemulus.capability_facets.v1":
        raise GraphRefusal("REFUSE_UNSUPPORTED_FACET_SCHEMA")

    digest = facet_document.get("census_sha256_from_index")
    if not isinstance(digest, str) or len(digest) != 64:
        raise GraphRefusal("REFUSE_MISSING_SOURCE_DIGEST")
    try:
        bytes.fromhex(digest)
    except ValueError as exc:
        raise GraphRefusal("REFUSE_INVALID_SOURCE_DIGEST") from exc

    facets = facet_document.get("facets")
    if not isinstance(facets, list):
        raise GraphRefusal("REFUSE_MISSING_FACETS")

    nodes = {}
    edges = {}

    def add_node(identifier, kind, **fields):
        value = {"id": identifier, "kind": kind, **fields}
        if identifier in nodes and nodes[identifier] != value:
            raise GraphRefusal("REFUSE_NODE_COLLISION")
        nodes[identifier] = value

    def add_edge(source, relation, target):
        key = (source, relation, target)
        edges[key] = {
            "source": source,
            "relation": relation,
            "target": target,
        }

    for facet in facets:
        if not isinstance(facet, dict):
            raise GraphRefusal("REFUSE_INVALID_FACET")

        organ = facet.get("organ")
        category = facet.get("classification")
        text = facet.get("source_text")
        lines = facet.get("source_lines")

        if not all(
            isinstance(value, str) and value.strip()
            for value in (organ, category, text)
        ):
            raise GraphRefusal("REFUSE_INCOMPLETE_FACET")

        if (
            not isinstance(lines, list)
            or not lines
            or any(type(n) is not int or n < 1 for n in lines)
            or lines != sorted(set(lines))
        ):
            raise GraphRefusal("REFUSE_INVALID_SOURCE_SPAN")

        if (
            facet.get("independently_reverified") is not False
            or facet.get("public_claim_authorized") is not False
            or facet.get("source_basis") != "OPERATOR_SUPPLIED_CENSUS"
        ):
            raise GraphRefusal("REFUSE_UNSUPPORTED_EVIDENCE_PROMOTION")

        organ_id = f"organ:{organ}"
        source_id = f"source:{digest}:{','.join(map(str, lines))}"

        identity = json.dumps(
            [organ, category, lines, text],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        facet_id = "facet:" + hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()

        add_node(organ_id, "ORGAN", name=organ)
        add_node(
            facet_id,
            "FACET",
            classification=category,
            source_text=text,
            independently_reverified=False,
            public_claim_authorized=False,
        )
        add_node(
            source_id,
            "SOURCE_SPAN",
            census_sha256=digest,
            lines=lines,
            source_basis="OPERATOR_SUPPLIED_CENSUS",
        )

        add_edge(organ_id, "HAS_FACET", facet_id)
        add_edge(facet_id, "SUPPORTED_BY_SOURCE", source_id)

    return {
        "schema": "dio.aemulus.contextual_graph.v1",
        "census_sha256": digest,
        "nodes": sorted(nodes.values(), key=lambda n: n["id"]),
        "edges": sorted(
            edges.values(),
            key=lambda e: (e["source"], e["relation"], e["target"]),
        ),
        "source_content_verified_by_builder": False,
        "execution_independently_verified": False,
        "composition_independently_verified": False,
        "external_release": "REFUSE",
    }


def build_from_file(path):
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return build_graph(document)
