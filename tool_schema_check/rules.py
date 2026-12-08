"""Closed rule table for strict tool schemas (provider docs read Nov 26, 2026)."""
import re
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Set, Tuple

CHECK_IDS = (
    "tool-list",
    "strict-object",
    "strict-keyword",
    "strict-limits",
    "transform-hazard",
    "branch-type",
)
ERROR_IDS = ("tool-list", "strict-object", "strict-keyword", "strict-limits")
TARGETS = ("openai", "anthropic")

OPENAI_UNSUPPORTED = (
    "allOf", "not", "dependentRequired", "dependentSchemas", "if", "then", "else",
)
ANTHROPIC_UNSUPPORTED = (
    "oneOf", "not", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
    "multipleOf", "minLength", "maxLength", "maxItems",
)
OPENAI_MAX_PROPERTIES = 5000
OPENAI_MAX_DEPTH = 10
OPENAI_MAX_ENUM_VALUES = 1000

# Keywords whose value is one subschema, a map of subschemas, or a list of them.
ONE_SCHEMA = (
    "additionalProperties", "not", "if", "then", "else", "contains",
    "propertyNames", "unevaluatedProperties", "unevaluatedItems", "additionalItems",
)
SCHEMA_MAP = ("properties", "patternProperties", "$defs", "definitions", "dependentSchemas")
SCHEMA_LIST = ("allOf", "anyOf", "oneOf", "prefixItems")

NAME_SHOWN = re.compile(r"[A-Za-z0-9_-]{1,64}")

Path = Tuple[str, ...]
Emit = Callable[[str, Path, str], None]


class Finding(NamedTuple):
    check_id: str
    tool: str
    pointer: str
    message: str


class Tool(NamedTuple):
    index: int
    shown: str
    name: Optional[str]
    name_path: Path
    tool_path: Path
    schema: Any
    schema_path: Path
    has_schema: bool
    strict: bool


def pointer(path: Path) -> str:
    """RFC 6901 pointer into the input file, with unsafe characters escaped."""
    out = []
    for token in path:
        token = token.replace("~", "~0").replace("/", "~1")
        shown = []
        for ch in token:
            if ch == "\\":
                shown.append("\\\\")
            elif "!" <= ch <= "~":
                shown.append(ch)
            else:
                shown.append("\\u%04x" % ord(ch) if ord(ch) <= 0xFFFF else "\\U%08x" % ord(ch))
        out.append("/" + "".join(shown))
    return "".join(out)


def read_tool(index: int, raw: Any) -> Optional[Tool]:
    """Detect the tool format. None means neither OpenAI nor Anthropic."""
    base: Path = (str(index),)
    if isinstance(raw, dict) and raw.get("type") == "function" and isinstance(raw.get("function"), dict):
        fn = raw["function"]
        name = fn.get("name")
        return Tool(
            index, "", name if isinstance(name, str) else None,
            base + ("function", "name"), base + ("function",),
            fn.get("parameters"), base + ("function", "parameters"),
            "parameters" in fn, fn.get("strict") is True,
        )
    if isinstance(raw, dict) and "input_schema" in raw:
        name = raw.get("name")
        return Tool(
            index, "", name if isinstance(name, str) else None,
            base + ("name",), base,
            raw["input_schema"], base + ("input_schema",),
            True, raw.get("strict") is True,
        )
    return None


def shown_name(index: int, name: Optional[str]) -> str:
    if name is not None and NAME_SHOWN.fullmatch(name):
        return name
    return "#%d" % index


def is_object_node(node: Dict[str, Any]) -> bool:
    kind = node.get("type")
    if kind == "object" or "properties" in node:
        return True
    return isinstance(kind, list) and "object" in kind


def children(node: Dict[str, Any], path: Path) -> List[Tuple[Any, Path]]:
    """Subschemas of a node, in the node's key order."""
    found: List[Tuple[Any, Path]] = []
    for key, value in node.items():
        if key in ONE_SCHEMA or (key == "items" and not isinstance(value, list)):
            found.append((value, path + (key,)))
        elif key in SCHEMA_MAP and isinstance(value, dict):
            for sub_key, sub in value.items():
                found.append((sub, path + (key, sub_key)))
        elif (key in SCHEMA_LIST or key == "items") and isinstance(value, list):
            for i, sub in enumerate(value):
                found.append((sub, path + (key, str(i))))
    return found


def ref_tokens(ref: str) -> Optional[Path]:
    """Tokens of a same-document JSON pointer ref (`#` or `#/...`), else None."""
    if ref == "#":
        return ()
    if not ref.startswith("#/"):
        return None
    return tuple(t.replace("~1", "/").replace("~0", "~") for t in ref[2:].split("/"))


def typed(schema: Any) -> bool:
    return isinstance(schema, dict) and "type" in schema


def node_checks(
    tool: Tool, target: str, node: Dict[str, Any], path: Path, rel: Path, emit: Emit
) -> None:
    """Checks for one schema node. `rel` is the path inside the tool's schema."""
    props = node.get("properties")
    if "properties" in node and not isinstance(props, dict):
        emit("tool-list", path + ("properties",), "properties-not-object")
    if tool.strict:
        if is_object_node(node) and node.get("additionalProperties") is not False:
            emit("strict-object", path, "additional-properties-not-false")
        if target == "openai":
            if rel == ():
                if node.get("type") != "object":
                    emit("strict-object", path, "root-not-object")
                if "anyOf" in node:
                    emit("strict-object", path + ("anyOf",), "root-anyof")
            if isinstance(props, dict):
                required = node.get("required")
                listed = required if isinstance(required, list) else []
                for key in props:
                    if key not in listed:
                        emit("strict-object", path + ("properties", key), "not-required")
        keyword_checks(target, node, path, rel, emit)
        hazard_checks(node, path, emit)
    branch_checks(node, path, emit)


def keyword_checks(target: str, node: Dict[str, Any], path: Path, rel: Path, emit: Emit) -> None:
    banned = OPENAI_UNSUPPORTED if target == "openai" else ANTHROPIC_UNSUPPORTED
    for key in node:
        if key in banned:
            emit("strict-keyword", path + (key,), "unsupported " + key)
    if target != "anthropic":
        return
    if "minItems" in node:
        value = node["minItems"]
        allowed = isinstance(value, int) and not isinstance(value, bool) and value in (0, 1)
        if not allowed:
            emit("strict-keyword", path + ("minItems",), "min-items-not-0-or-1")
    if "anyOf" in node and ("type" in node or "properties" in node):
        emit("strict-keyword", path + ("anyOf",), "anyof-with-type")
    ref = node.get("$ref")
    if isinstance(ref, str):
        if not ref.startswith("#"):
            emit("strict-keyword", path + ("$ref",), "external-ref")
        else:
            tokens = ref_tokens(ref)
            if tokens is not None and rel[: len(tokens)] == tokens:
                emit("strict-keyword", path + ("$ref",), "recursive-ref")


def hazard_checks(node: Dict[str, Any], path: Path, emit: Emit) -> None:
    items = node.get("items")
    if isinstance(items, bool):
        emit("transform-hazard", path + ("items",), "items-boolean")
    elif isinstance(items, list):
        emit("transform-hazard", path + ("items",), "items-list")
    if "prefixItems" in node:
        emit("transform-hazard", path + ("prefixItems",), "prefix-items")
    if "$ref" in node and len(node) > 1:
        emit("transform-hazard", path + ("$ref",), "ref-with-siblings")
    all_of = node.get("allOf")
    if isinstance(all_of, list) and len(all_of) == 1 and "properties" in node:
        emit("transform-hazard", path + ("allOf",), "single-allof-with-properties")


def branch_checks(node: Dict[str, Any], path: Path, emit: Emit) -> None:
    if not is_object_node(node):
        return
    own = node.get("properties")
    own_props: Dict[str, Any] = own if isinstance(own, dict) else {}
    for key in ("oneOf", "anyOf"):
        branches = node.get(key)
        if not isinstance(branches, list):
            continue
        for i, branch in enumerate(branches):
            if not isinstance(branch, dict) or not isinstance(branch.get("properties"), dict):
                continue
            for name, sub in branch["properties"].items():
                if typed(sub) and not typed(own_props.get(name)):
                    emit(
                        "branch-type",
                        path + (key, str(i), "properties", name),
                        "branch-only-type",
                    )


def check_tools(tools: List[Any], target: str) -> List[Finding]:
    findings: List[Finding] = []
    seen: Set[str] = set()
    for index, raw in enumerate(tools):
        tool = read_tool(index, raw)
        if tool is None:
            name = raw.get("name") if isinstance(raw, dict) else None
            shown = shown_name(index, name if isinstance(name, str) else None)
            findings.append(Finding("tool-list", shown, pointer((str(index),)), "bad-tool"))
            continue
        tool = tool._replace(shown=shown_name(index, tool.name))
        findings.extend(check_one(tool, target, seen))
    return findings


def check_one(tool: Tool, target: str, seen: Set[str]) -> List[Finding]:
    found: List[Finding] = []

    def emit(check_id: str, path: Path, message: str) -> None:
        found.append(Finding(check_id, tool.shown, pointer(path), message))

    if not tool.name:
        emit("tool-list", tool.tool_path, "no-name")
    elif tool.name in seen:
        emit("tool-list", tool.name_path, "duplicate-name")
    else:
        seen.add(tool.name)
    if not tool.has_schema:
        return found
    if not isinstance(tool.schema, dict):
        emit("tool-list", tool.schema_path, "schema-not-object")
        return found
    total_props = 0
    total_enum = 0
    deep_path: Optional[Path] = None
    max_depth = 0
    stack: List[Tuple[Any, Path, int]] = [(tool.schema, (), 0)]
    while stack:
        node, rel, depth = stack.pop()
        if not isinstance(node, dict):
            continue
        path = tool.schema_path + rel
        if is_object_node(node):
            depth += 1
        if depth > max_depth:
            max_depth = depth
            if depth > OPENAI_MAX_DEPTH and deep_path is None:
                deep_path = path
        props = node.get("properties")
        if isinstance(props, dict):
            total_props += len(props)
        enum = node.get("enum")
        if isinstance(enum, list):
            total_enum += len(enum)
        node_checks(tool, target, node, path, rel, emit)
        kids = children(node, ())
        for sub, sub_rel in reversed(kids):
            stack.append((sub, rel + sub_rel, depth))
    if tool.strict and target == "openai":
        root = tool.schema_path
        if total_props > OPENAI_MAX_PROPERTIES:
            emit("strict-limits", root, "too-many-properties %d" % total_props)
        if deep_path is not None:
            emit("strict-limits", deep_path, "too-deep %d" % max_depth)
        if total_enum > OPENAI_MAX_ENUM_VALUES:
            emit("strict-limits", root, "too-many-enum-values %d" % total_enum)
    return found


def render(findings: List[Finding]) -> Tuple[str, int]:
    counts = {check_id: 0 for check_id in CHECK_IDS}
    lines = []
    for f in findings:
        counts[f.check_id] += 1
        lines.append("%s %s %s: %s\n" % (f.check_id, f.tool, f.pointer, f.message))
    summary = " ".join("%s=%d" % (c, counts[c]) for c in CHECK_IDS)
    lines.append("summary " + summary + "\n")
    code = 1 if any(counts[c] for c in ERROR_IDS) else 0
    return "".join(lines), code
