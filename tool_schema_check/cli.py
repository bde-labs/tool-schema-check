"""Command line: python3 -B -m tool_schema_check --target openai|anthropic FILE."""
import json
import sys
from typing import Any, BinaryIO, Callable, List, Optional, TextIO, Tuple

from tool_schema_check.rules import TARGETS, check_tools, render

MAX_BYTES = 1048576
# Python 3.9 raises RecursionError near this depth. Python 3.12 parses in C
# and reports a different JSON error. Reject before json.loads.
MAX_JSON_DEPTH = 992


class InputError(Exception):
    """Bad arguments or unreadable input: one `error:` line, exit 2."""


def read_file(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(MAX_BYTES + 1)


def parse_args(argv: List[str]) -> Tuple[str, str]:
    target: Optional[str] = None
    paths: List[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--target":
            if i + 1 >= len(argv):
                raise InputError("--target needs a value")
            if target is not None:
                raise InputError("--target given twice")
            target = argv[i + 1]
            i += 2
            continue
        if arg.startswith("-") and arg != "-":
            raise InputError("unknown option")
        paths.append(arg)
        i += 1
    if target is None:
        raise InputError("missing --target")
    if target not in TARGETS:
        raise InputError("--target must be openai or anthropic")
    if len(paths) != 1:
        raise InputError("expected one FILE argument (or - for stdin)")
    return target, paths[0]


def reject_constant(name: str) -> Any:
    raise ValueError("non-standard JSON constant")


def container_depth(text: str) -> int:
    depth = 0
    max_depth = 0
    quoted = False
    escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            continue
        if char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > max_depth:
                max_depth = depth
        elif char in "]}" and depth:
            depth -= 1
    return max_depth


def load_tools(data: bytes) -> List[Any]:
    if len(data) > MAX_BYTES:
        raise InputError("input is too large")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("input is not UTF-8")
    if container_depth(text) > MAX_JSON_DEPTH:
        raise InputError("input nests too deeply")
    try:
        tools = json.loads(text, parse_constant=reject_constant)
    except RecursionError:
        raise InputError("input nests too deeply")
    except ValueError:
        raise InputError("invalid JSON")
    if not isinstance(tools, list):
        raise InputError("top level must be a JSON array of tools")
    return tools


def check_text(text: str, target: str) -> Tuple[str, int]:
    """Check a JSON tool list given as text. Returns (stdout, exit code)."""
    try:
        tools = load_tools(text.encode("utf-8"))
    except InputError:
        return "", 2
    return render(check_tools(tools, target))


def main(
    argv: List[str],
    stdin: BinaryIO,
    out: TextIO,
    err: TextIO,
    read_bytes: Callable[[str], bytes] = read_file,
) -> int:
    try:
        target, path = parse_args(argv)
        if path == "-":
            data = stdin.read(MAX_BYTES + 1)
        else:
            try:
                data = read_bytes(path)
            except OSError:
                raise InputError("cannot read input")
        tools = load_tools(data)
    except InputError as exc:
        err.write("error: %s\n" % exc)
        return 2
    text, code = render(check_tools(tools, target))
    out.write(text)
    return code


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments and streams."""
    return main(sys.argv[1:], sys.stdin.buffer, sys.stdout, sys.stderr)
