import io
import json
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from tool_schema_check.cli import check_text, main

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
ZERO = (
    "summary tool-list=0 strict-object=0 strict-keyword=0 strict-limits=0 "
    "transform-hazard=0 branch-type=0\n"
)


def run(argv: List[str], stdin: bytes = b"") -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(argv, io.BytesIO(stdin), out, err)
    return code, out.getvalue(), err.getvalue()


def run_sample(target: str, name: str) -> Tuple[int, str, str]:
    return run(["--target", target, str(SAMPLES / name)])


def strict_tool(schema: Dict[str, Any], strict: bool = True) -> str:
    """One Anthropic-format tool named `t`, as JSON text."""
    return json.dumps([{"name": "t", "input_schema": schema, "strict": strict}])


def obj(props: Dict[str, Any], extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    node: Dict[str, Any] = {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }
    node.update(extra or {})
    return node


class SampleTests(unittest.TestCase):
    def test_clean_openai_both_targets(self) -> None:
        for target in ("openai", "anthropic"):
            self.assertEqual(run_sample(target, "clean-openai.json"), (0, ZERO, ""))

    def test_clean_anthropic_both_targets(self) -> None:
        for target in ("openai", "anthropic"):
            self.assertEqual(run_sample(target, "clean-anthropic.json"), (0, ZERO, ""))

    def test_recursive_ref_openai_passes(self) -> None:
        self.assertEqual(run_sample("openai", "recursive-ref.json"), (0, ZERO, ""))

    def test_recursive_ref_anthropic_fails(self) -> None:
        code, out, err = run_sample("anthropic", "recursive-ref.json")
        self.assertEqual((code, err), (1, ""))
        self.assertIn(
            "strict-keyword save_outline "
            "/0/function/parameters/$defs/node/properties/children/items/$ref: "
            "recursive-ref\n",
            out,
        )

    def test_allof_openai_fails(self) -> None:
        code, out, err = run_sample("openai", "allof.json")
        self.assertEqual((code, err), (1, ""))
        self.assertIn(
            "strict-keyword set_priority "
            "/0/function/parameters/properties/level/allOf: unsupported allOf\n",
            out,
        )

    def test_allof_anthropic_passes(self) -> None:
        self.assertEqual(run_sample("anthropic", "allof.json"), (0, ZERO, ""))

    def test_missing_additional_fails_both(self) -> None:
        line = (
            "strict-object book_room /0/function/parameters/properties/slot: "
            "additional-properties-not-false\n"
        )
        for target in ("openai", "anthropic"):
            code, out, err = run_sample(target, "missing-additional.json")
            self.assertEqual((code, err), (1, ""))
            self.assertIn(line, out)

    def test_not_required_openai_only(self) -> None:
        code, out, err = run_sample("openai", "not-required.json")
        self.assertEqual((code, err), (1, ""))
        self.assertIn(
            "strict-object search_notes /0/function/parameters/properties/limit: "
            "not-required\n",
            out,
        )
        self.assertEqual(run_sample("anthropic", "not-required.json"), (0, ZERO, ""))

    def test_root_anyof_openai_fails(self) -> None:
        code, out, err = run_sample("openai", "root-anyof.json")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("strict-object lookup_event /0/function/parameters: root-not-object\n", out)
        self.assertIn(
            "strict-object lookup_event /0/function/parameters/anyOf: root-anyof\n", out
        )

    def test_tool_list_findings(self) -> None:
        code, out, err = run_sample("openai", "tool-list.json")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(
            out,
            "tool-list get_weather /1/name: duplicate-name\n"
            "tool-list #" "2 /2/function: no-name\n"
            "tool-list flat_tool /3: bad-tool\n"
            "tool-list list_events /4/input_schema/properties: properties-not-object\n"
            "summary tool-list=4 strict-object=0 strict-keyword=0 strict-limits=0 "
            "transform-hazard=0 branch-type=0\n",
        )

    def test_prefix_items_warning_exits_0(self) -> None:
        code, out, err = run_sample("openai", "prefix-items.json")
        self.assertEqual((code, err), (0, ""))
        self.assertIn(
            "transform-hazard plot_point "
            "/0/function/parameters/properties/point/prefixItems: prefix-items\n",
            out,
        )
        self.assertIn("transform-hazard=1", out)

    def test_oneof_branch_type_warnings_exit_0(self) -> None:
        code, out, err = run_sample("anthropic", "oneof-branch-type.json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            out,
            "branch-type find_record /0/input_schema/oneOf/0/properties/id: "
            "branch-only-type\n"
            "branch-type find_record /0/input_schema/oneOf/1/properties/name: "
            "branch-only-type\n"
            "summary tool-list=0 strict-object=0 strict-keyword=0 strict-limits=0 "
            "transform-hazard=0 branch-type=2\n",
        )

    def test_oneof_fixed_no_warnings(self) -> None:
        self.assertEqual(run_sample("anthropic", "oneof-fixed.json"), (0, ZERO, ""))

    def test_anthropic_keywords(self) -> None:
        code, out, err = run_sample("anthropic", "anthropic-keywords.json")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(
            out,
            "strict-keyword plan_trip /0/input_schema/properties/nights/minimum: "
            "unsupported minimum\n"
            "strict-keyword plan_trip /0/input_schema/properties/nights/maximum: "
            "unsupported maximum\n"
            "strict-keyword plan_trip /0/input_schema/properties/note/maxLength: "
            "unsupported maxLength\n"
            "strict-keyword plan_trip /0/input_schema/properties/stops/minItems: "
            "min-items-not-0-or-1\n"
            "summary tool-list=0 strict-object=0 strict-keyword=4 strict-limits=0 "
            "transform-hazard=0 branch-type=0\n",
        )
        self.assertEqual(run_sample("openai", "anthropic-keywords.json"), (0, ZERO, ""))

    def test_non_strict_exits_0(self) -> None:
        for target in ("openai", "anthropic"):
            self.assertEqual(run_sample(target, "non-strict.json"), (0, ZERO, ""))

    def test_invalid_json_exits_2(self) -> None:
        self.assertEqual(run_sample("openai", "invalid.json"), (2, "", "error: invalid JSON\n"))


class TextTests(unittest.TestCase):
    def test_anyof_required_only_branch_no_warning(self) -> None:
        schema = {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "anyOf": [{"required": ["id"]}, {"properties": {"id": {"minLength": 2}}}],
        }
        self.assertEqual(check_text(strict_tool(schema, strict=False), "openai"), (ZERO, 0))

    def test_anyof_branch_type_warning(self) -> None:
        schema = {"type": "object", "anyOf": [{"properties": {"n": {"type": "integer"}}}]}
        out, code = check_text(strict_tool(schema, strict=False), "anthropic")
        self.assertEqual(code, 0)
        self.assertIn("branch-type t /0/input_schema/anyOf/0/properties/n: branch-only-type\n", out)

    def test_allof_branch_types_no_warning(self) -> None:
        schema = {"type": "object", "allOf": [{"properties": {"n": {"type": "integer"}}}]}
        self.assertEqual(check_text(strict_tool(schema, strict=False), "anthropic"), (ZERO, 0))

    def test_root_ref_is_recursive_for_anthropic(self) -> None:
        schema = obj({"next": {"anyOf": [{"$ref": "#"}, {"type": "null"}]}})
        out, code = check_text(strict_tool(schema), "anthropic")
        self.assertEqual(code, 1)
        self.assertIn(
            "strict-keyword t /0/input_schema/properties/next/anyOf/0/$ref: recursive-ref\n", out
        )
        self.assertEqual(check_text(strict_tool(schema), "openai"), (ZERO, 0))

    def test_external_ref_anthropic(self) -> None:
        schema = obj({"a": {"$ref": "https://example.com/a.json"}})
        out, code = check_text(strict_tool(schema), "anthropic")
        self.assertEqual(code, 1)
        self.assertIn("strict-keyword t /0/input_schema/properties/a/$ref: external-ref\n", out)

    def test_anyof_with_type_anthropic(self) -> None:
        schema = obj({"a": {"type": "string", "anyOf": [{"enum": ["x"]}, {"enum": ["y"]}]}})
        out, code = check_text(strict_tool(schema), "anthropic")
        self.assertEqual(code, 1)
        self.assertIn("strict-keyword t /0/input_schema/properties/a/anyOf: anyof-with-type\n", out)

    def test_min_items_one_allowed_anthropic(self) -> None:
        schema = obj({"a": {"type": "array", "items": {"type": "string"}, "minItems": 1}})
        self.assertEqual(check_text(strict_tool(schema), "anthropic"), (ZERO, 0))

    def test_openai_keywords(self) -> None:
        schema = obj({"a": {"type": "string", "not": {"enum": ["x"]}}}, {"if": {"required": ["a"]}})
        out, code = check_text(strict_tool(schema), "openai")
        self.assertEqual(code, 1)
        self.assertIn("strict-keyword t /0/input_schema/if: unsupported if\n", out)
        self.assertIn("strict-keyword t /0/input_schema/properties/a/not: unsupported not\n", out)

    def test_transform_hazards(self) -> None:
        schema = obj(
            {
                "pair": {"type": "array", "items": False},
                "old": {"type": "array", "items": [{"type": "string"}]},
                "ref": {"$ref": "#/$defs/s", "description": "sibling"},
            },
            {"$defs": {"s": {"type": "string"}}, "allOf": [{"required": ["pair"]}]},
        )
        out, code = check_text(strict_tool(schema), "anthropic")
        self.assertEqual(code, 0)
        self.assertIn("transform-hazard t /0/input_schema/properties/pair/items: items-boolean\n", out)
        self.assertIn("transform-hazard t /0/input_schema/properties/old/items: items-list\n", out)
        self.assertIn("transform-hazard t /0/input_schema/properties/ref/$ref: ref-with-siblings\n", out)
        self.assertIn(
            "transform-hazard t /0/input_schema/allOf: single-allof-with-properties\n", out
        )
        self.assertIn("transform-hazard=4", out)

    def test_depth_limit_openai(self) -> None:
        schema: Dict[str, Any] = obj({"leaf": {"type": "string"}})
        for _ in range(10):
            schema = obj({"n": schema})
        out, code = check_text(strict_tool(schema), "openai")
        self.assertEqual(code, 1)
        self.assertIn("strict-limits t /0/input_schema" + "/properties/n" * 10 + ": too-deep 11\n", out)
        self.assertEqual(check_text(strict_tool(schema), "anthropic"), (ZERO, 0))

    def test_enum_limit_openai(self) -> None:
        schema = obj({"a": {"type": "string", "enum": ["v%d" % i for i in range(1001)]}})
        out, code = check_text(strict_tool(schema), "openai")
        self.assertEqual(code, 1)
        self.assertIn("strict-limits t /0/input_schema: too-many-enum-values 1001\n", out)

    def test_property_limit_openai(self) -> None:
        schema = obj({"p%d" % i: {"type": "string"} for i in range(5001)})
        out, code = check_text(strict_tool(schema), "openai")
        self.assertEqual(code, 1)
        self.assertIn("strict-limits t /0/input_schema: too-many-properties 5001\n", out)

    def test_schema_not_object(self) -> None:
        text = json.dumps([{"name": "t", "input_schema": "object"}])
        out, code = check_text(text, "anthropic")
        self.assertEqual(code, 1)
        self.assertIn("tool-list t /0/input_schema: schema-not-object\n", out)

    def test_pointer_escapes(self) -> None:
        schema = {"type": "object", "anyOf": [{"properties": {"a/b c~": {"type": "string"}}}]}
        out, code = check_text(strict_tool(schema, strict=False), "openai")
        self.assertEqual(code, 0)
        self.assertIn("/0/input_schema/anyOf/0/properties/a~1b\\u0020c~0: branch-only-type\n", out)


class ErrorTests(unittest.TestCase):
    def test_missing_target_exits_2(self) -> None:
        self.assertEqual(run(["-"], b"[]"), (2, "", "error: missing --target\n"))

    def test_bad_target_exits_2(self) -> None:
        self.assertEqual(
            run(["--target", "gemini", "-"], b"[]"),
            (2, "", "error: --target must be openai or anthropic\n"),
        )

    def test_target_needs_value_exits_2(self) -> None:
        self.assertEqual(run(["-", "--target"]), (2, "", "error: --target needs a value\n"))

    def test_target_twice_exits_2(self) -> None:
        self.assertEqual(
            run(["--target", "openai", "--target", "anthropic", "-"], b"[]"),
            (2, "", "error: --target given twice\n"),
        )

    def test_two_files_exits_2(self) -> None:
        self.assertEqual(
            run(["--target", "openai", "a.json", "b.json"]),
            (2, "", "error: expected one FILE argument (or - for stdin)\n"),
        )

    def test_unknown_option_exits_2(self) -> None:
        self.assertEqual(
            run(["--target", "openai", "--fix", "-"]), (2, "", "error: unknown option\n")
        )

    def test_stdin_ok(self) -> None:
        self.assertEqual(run(["--target", "openai", "-"], b"[]"), (0, ZERO, ""))

    def test_non_utf8_stdin_exits_2(self) -> None:
        self.assertEqual(
            run(["--target", "openai", "-"], b"[\"\xff\"]"), (2, "", "error: input is not UTF-8\n")
        )

    def test_too_large_stdin_exits_2(self) -> None:
        data = b"[" + b" " * 1048576 + b"]"
        self.assertEqual(
            run(["--target", "openai", "-"], data), (2, "", "error: input is too large\n")
        )

    def test_not_array_exits_2(self) -> None:
        self.assertEqual(
            run(["--target", "openai", "-"], b"{}"),
            (2, "", "error: top level must be a JSON array of tools\n"),
        )

    def test_nan_is_invalid_json(self) -> None:
        self.assertEqual(
            run(["--target", "openai", "-"], b"[NaN]"), (2, "", "error: invalid JSON\n")
        )

    def test_deep_json_exits_2(self) -> None:
        data = b"[" * 100000 + b"]" * 100000
        self.assertEqual(
            run(["--target", "openai", "-"], data), (2, "", "error: input nests too deeply\n")
        )
        self.assertEqual(
            run(["--target", "openai", "-"], b"[" * 993), (2, "", "error: input nests too deeply\n")
        )

    def test_brackets_in_a_string_are_not_depth(self) -> None:
        data = b'[{"name":"' + b"[" * 2000 + b'"}]'
        code, _out, err = run(["--target", "openai", "-"], data)
        self.assertNotEqual((code, err), (2, "error: input nests too deeply\n"))

    def test_unreadable_file_exits_2(self) -> None:
        def fail(path: str) -> bytes:
            raise OSError("no")

        out, err = io.StringIO(), io.StringIO()
        code = main(["--target", "openai", "x.json"], io.BytesIO(b""), out, err, read_bytes=fail)
        self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", "error: cannot read input\n"))


if __name__ == "__main__":
    unittest.main()
