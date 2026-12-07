# tool-schema-check

Find the AI-agent tool schemas that OpenAI or Anthropic strict mode will refuse, before you send them to a model.

[![Checks](https://github.com/bde-labs/tool-schema-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/tool-schema-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/tool-schema-check tool-schema-check --target openai tools.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/tool-schema-check
tool-schema-check --target openai tools.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/tool-schema-check.git && cd tool-schema-check
python3 -B -m tool_schema_check --target openai samples/clean-openai.json
python3 -B -m tool_schema_check --target anthropic samples/anthropic-keywords.json
bash check
```

Output of `python3 -B -m tool_schema_check --target openai samples/missing-additional.json` (exit code 1):

```text
strict-object book_room /0/function/parameters/properties/slot: additional-properties-not-false
summary tool-list=0 strict-object=1 strict-keyword=0 strict-limits=0 transform-hazard=0 branch-type=0
```

Offline checker for the list of tools an AI agent sends to a model. It reads one JSON file holding tools in OpenAI function format (`{"type": "function", "function": {...}}`) or Anthropic format (`{"name": ..., "input_schema": ...}`) and says which tools OpenAI's or Anthropic's strict mode is documented to refuse, plus shapes that are known to trip SDK schema converters or self-hosted model servers. It only reads the file. It never calls a model, needs no API key and uses no network.

## Usage

```bash
python3 -B -m tool_schema_check --target openai tools.json
python3 -B -m tool_schema_check --target anthropic - < tools.json
```

The file must be a JSON array of tools, UTF-8, at most 1 MiB. Each finding is one line, `<check-id> <tool> <pointer>: <message>`, where `<tool>` is the tool name (or `#<index>` when the name is missing or unusual) and `<pointer>` is a JSON pointer into the input file. Spaces and non-ASCII characters in a pointer are written as `\uXXXX`. One `summary` line with a count per check id ends the output.

Exit 0: no errors (warnings may be printed). Exit 1: at least one `tool-list`, `strict-object`, `strict-keyword` or `strict-limits` finding. Exit 2: bad arguments or input that cannot be read, is not UTF-8, is larger than 1 MiB, is not valid JSON (`NaN` and `Infinity` count as invalid), or is not a JSON array.

## Checks

Strict rules apply only to tools with `"strict": true`. Local `$ref` values (`#`, `#/$defs/...`, `#/definitions/...`) are compared, never fetched or expanded.

| Check id | Kind | Targets | Rule |
|---|---|---|---|
| `tool-list` | error | both, every tool | `duplicate-name`, `no-name`, `bad-tool` (neither format), `properties-not-object`, `schema-not-object` |
| `strict-object` | error | both | every object node (`"type": "object"` or has `properties`) needs `"additionalProperties": false` |
| `strict-object` | error | openai | every key in `properties` is in `required`; the root has `"type": "object"` and no `anyOf` |
| `strict-keyword` | error | openai | `allOf`, `not`, `dependentRequired`, `dependentSchemas`, `if`, `then`, `else` |
| `strict-keyword` | error | anthropic | `oneOf`, `not`, `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`, `multipleOf`, `minLength`, `maxLength`, `maxItems`; `minItems` other than 0 or 1; `anyOf` in the same node as `type` or `properties`; a `$ref` not starting with `#`; a `$ref` that points to the root or to a node that encloses it (recursion) |
| `strict-limits` | error | openai | more than 5000 object properties in one schema, more than 10 nested object levels, more than 1000 enum values |
| `transform-hazard` | warning | both | boolean or list `items`, any `prefixItems`, a `$ref` with sibling keywords, a single-entry `allOf` next to local `properties` |
| `branch-type` | warning | both, every tool | an object's `oneOf` or `anyOf` branch types a property that the object itself does not type, so a wrongly typed value can fail only that branch and still pass |

Recursion is detected only when a `$ref` points at the root or at a node that encloses the `$ref`. Two definitions that point at each other are not reported. `allOf` branches are not checked for `branch-type`, because every `allOf` branch must match. The OpenAI Responses API flat tool shape (`{"type": "function", "name": ...}` with no `function` object) is reported as `bad-tool`.

## Sources (read Nov 26, 2026)

- OpenAI, Structured Outputs, "Supported schemas": https://developers.openai.com/api/docs/guides/structured-outputs
- Anthropic, Structured outputs, "JSON Schema limitations": https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- SDK converter issues: `openai/openai-python` issue 4272 and `anthropics/anthropic-sdk-python` issue 2064 on GitHub
- The `oneOf` type-check bypass closed in the MCP spec examples: https://github.com/modelcontextprotocol/modelcontextprotocol/pull/3185
- vLLM server issues: `vllm-project/vllm` issue 68579 (duplicate tool names) and issue 69790 (non-object `properties`) on GitHub

The rule table is a dated reading of two docs pages and can go stale. A clean result does not guarantee the provider will accept the schema, and providers can change limits without notice. No code was copied from either SDK or from existing schema linters.

## Samples

Synthetic weather, calendar and to-do tools with made-up fields, in `samples/`.

## Check

`bash check` runs the tests and a short CLI smoke test. Run it from this directory as the repository root.

## Contributing

Bug reports and ideas are welcome. Open an issue at https://github.com/bde-labs/tool-schema-check/issues or start a thread at https://github.com/bde-labs/tool-schema-check/discussions. Run `bash check` before you send a pull request.
