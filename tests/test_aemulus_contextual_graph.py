import copy
import unittest

from aemulus.contextual_graph import build_graph, GraphRefusal


DIGEST = "a" * 64


def document():
    return {
        "schema": "dio.aemulus.capability_facets.v1",
        "census_sha256_from_index": DIGEST,
        "facets": [
            {
                "organ": "ARDA",
                "classification": "REPORTED_LIVE_PASS",
                "source_text": "Current boot PASS",
                "source_lines": [100],
                "source_basis": "OPERATOR_SUPPLIED_CENSUS",
                "independently_reverified": False,
                "public_claim_authorized": False,
            }
        ],
    }


class ContextualGraphTests(unittest.TestCase):

    def test_valid_graph_structure(self):
        graph = build_graph(document())

        self.assertEqual(len(graph["nodes"]), 3)
        self.assertEqual(len(graph["edges"]), 2)
        self.assertEqual(graph["external_release"], "REFUSE")
        self.assertFalse(graph["execution_independently_verified"])

    def test_deterministic_output(self):
        first = build_graph(document())
        second = build_graph(document())
        self.assertEqual(first, second)

    def test_rejects_public_claim_promotion(self):
        data = document()
        data["facets"][0]["public_claim_authorized"] = True

        with self.assertRaises(GraphRefusal):
            build_graph(data)

    def test_rejects_verification_promotion(self):
        data = document()
        data["facets"][0]["independently_reverified"] = True

        with self.assertRaises(GraphRefusal):
            build_graph(data)

    def test_rejects_missing_source_lines(self):
        data = document()
        data["facets"][0]["source_lines"] = []

        with self.assertRaises(GraphRefusal):
            build_graph(data)

    def test_rejects_invalid_source_digest(self):
        data = document()
        data["census_sha256_from_index"] = "not-a-digest"

        with self.assertRaises(GraphRefusal):
            build_graph(data)

    def test_shared_source_span(self):
        data = document()
        second = copy.deepcopy(data["facets"][0])
        second["organ"] = "SOPHIA"
        data["facets"].append(second)

        graph = build_graph(data)

        source_nodes = [
            n for n in graph["nodes"]
            if n["kind"] == "SOURCE_SPAN"
        ]

        self.assertEqual(len(source_nodes), 1)
        self.assertEqual(len(graph["edges"]), 4)


if __name__ == "__main__":
    unittest.main()
