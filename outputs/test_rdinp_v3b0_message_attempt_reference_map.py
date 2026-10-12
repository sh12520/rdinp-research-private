import hashlib
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MAP_PATH = ROOT / "rdinp-v3b0-message-attempt-reference-map-v1-20260924.json"
PROFILE_PATH = ROOT / "rdinp-v3b0-qualification-candidate-profile-v1-20260924.json"
INTERFACE_PATH = ROOT / "rdinp-v3b0-clock-qualification-v3-interface-draft.md"


def _resolve_ref(root, ref):
    if "#" in ref:
        external_path, pointer = ref.split("#", 1)
        target_root = json.loads((ROOT / external_path).read_text(encoding="utf-8")) if external_path else root
    else:
        raise ValueError("schema reference must include a JSON pointer: " + ref)
    if not pointer.startswith("/"):
        raise ValueError("unsupported schema reference fragment: " + ref)
    value = target_root
    for part in pointer[1:].split("/"):
        value = value[part.replace("~1", "/").replace("~0", "~")]
    return target_root, value


def _effective_properties(node, root, seen=None):
    seen = set() if seen is None else seen
    properties = {}
    required = set()
    if "$ref" in node:
        ref = node["$ref"]
        if ref not in seen:
            target_root, target = _resolve_ref(root, ref)
            p, r = _effective_properties(target, target_root, seen | {ref})
            properties.update(p)
            required.update(r)
    for child in node.get("allOf", []):
        p, r = _effective_properties(child, root, seen)
        properties.update(p)
        required.update(r)
    properties.update(node.get("properties", {}))
    required.update(node.get("required", []))
    return properties, required


def _collect_message_schemas(filename):
    root = json.loads((ROOT / filename).read_text(encoding="utf-8"))
    found = {}
    nodes = root.get("$defs", {}).values() if isinstance(root.get("$defs"), dict) else (root,)
    for node in nodes:
        props, required = _effective_properties(node, root)
        type_schema = props.get("type", {})
        message_type = type_schema.get("const") if isinstance(type_schema, dict) else None
        if message_type is None and isinstance(type_schema, dict):
            values = type_schema.get("enum", [])
            if len(values) == 1:
                message_type = values[0]
        if isinstance(message_type, str) and message_type.startswith("B0_"):
            if message_type in found:
                raise ValueError("duplicate message type definition: " + message_type)
            found[message_type] = (props, required)
    if not found:
        props, required = _effective_properties(root, root)
        type_schema = props.get("type", {})
        message_type = type_schema.get("const") if isinstance(type_schema, dict) else None
        if isinstance(message_type, str) and message_type.startswith("B0_"):
            found[message_type] = (props, required)
    return found


class MessageAttemptReferenceMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = json.loads(MAP_PATH.read_text(encoding="utf-8"))
        cls.profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))

    def test_map_has_exact_unique_coverage_of_24_wire_message_types(self):
        rows = self.mapping["messages"]
        observed = [row["messageType"] for row in rows]
        self.assertEqual(len(rows), 24)
        self.assertEqual(len(observed), len(set(observed)))
        schema_types = {}
        for filename in self.mapping["sourceSchemaSha256"]:
            schema_types.update(_collect_message_schemas(filename))
        self.assertEqual(set(observed), set(schema_types))

    def test_each_attempt_field_is_required_by_its_pinned_schema(self):
        rows_by_type = {row["messageType"]: row for row in self.mapping["messages"]}
        self.assertEqual(set(self.mapping["sourceSchemaSha256"]),
                         {row["schemaFile"] for row in self.mapping["messages"]})
        for filename, expected_hash in self.mapping["sourceSchemaSha256"].items():
            actual_hash = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
            self.assertEqual(actual_hash, expected_hash, filename)
            schemas = _collect_message_schemas(filename)
            for message_type, (properties, required) in schemas.items():
                row = rows_by_type[message_type]
                attempt_fields = [field for field in ("messageAttempt", "responseToAttempt")
                                  if field in properties]
                self.assertEqual(attempt_fields, [row["attemptField"]], message_type)
                self.assertIn(row["attemptField"], required, message_type)

    def test_direction_matches_interface_table_where_explicitly_tabulated(self):
        direction_names = {
            ("client", "server"): "CLIENT_TO_SERVER",
            ("server", "client"): "SERVER_TO_CLIENT",
        }
        table_directions = {}
        row_re = re.compile(r"^\|\s*(B0_[A-Z0-9_]+)\s*\|\s*(client|server)\s*→\s*(client|server)\s*\|")
        for line in INTERFACE_PATH.read_text(encoding="utf-8").splitlines():
            match = row_re.match(line)
            if match:
                message_type, sender, receiver = match.groups()
                table_directions[message_type] = direction_names[(sender, receiver)]
        rows = {row["messageType"]: row for row in self.mapping["messages"]}
        self.assertTrue(table_directions)
        for message_type, direction in table_directions.items():
            self.assertEqual(rows[message_type]["direction"], direction, message_type)

    def test_server_to_client_chunk_uses_its_own_message_attempt(self):
        row = next(row for row in self.mapping["messages"]
                   if row["messageType"] == "B0_TRANSFER_CHUNK")
        self.assertEqual(row["direction"], "SERVER_TO_CLIENT")
        self.assertEqual(row["attemptField"], "messageAttempt")

    def test_candidate_profile_pins_the_schema_derived_map(self):
        accounting = self.profile["retryAccounting"]
        self.assertEqual(accounting["attemptReferenceMapId"], self.mapping["mapId"])
        self.assertEqual(accounting["attemptReferenceNormalization"],
                         self.mapping["normalizationId"])


if __name__ == "__main__":
    unittest.main()
