"""Versioned JSON contracts and command-line error formatting."""
from __future__ import annotations

import argparse
import json
import sys

CONTRACT_VERSION = "1.3"
CLI_ERROR_SCHEMA = {
    "type": "object",
    "required": ["code", "message"],
    "properties": {"code": {"type": "string"}, "message": {"type": "string"}},
    "additionalProperties": True,
}
NOTE_WORKLOAD_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Trace workload note",
    "type": "object",
    "required": ["pid"],
    "if": {"not": {"properties": {"keep": {"const": True}}, "required": ["keep"]}},
    "then": {"required": ["pid", "pgid", "started_at"]},
    "properties": {
        "pid": {"type": "integer", "minimum": 2},
        "pgid": {"type": "integer", "minimum": 2},
        "started_at": {"type": "string", "minLength": 1},
        "cwd": {"type": "string"},
        "command": {"type": "string"},
        "kind": {"type": "string"},
        "keep": {"type": "boolean", "description": "Keep this workload for this session only; a keep request needs only pid."},
        "reason": {"type": "string", "description": "Optional reason for a requested session keep."},
    },
    "additionalProperties": False,
}
CLI_CONTRACT_SCHEMAS = {
    "doctor": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace doctor",
        "type": "object",
        "required": ["contract", "contract_version", "status", "hosts", "missing", "fixes"],
        "properties": {
            "contract": {"const": "trace.cli/doctor"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "hosts": {"type": "object"},
            "missing": {"type": "array", "items": {"type": "string"}},
            "fixes": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "init": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace init result",
        "type": "object",
        "required": ["contract", "contract_version", "status", "hosts", "actions"],
        "properties": {
            "contract": {"const": "trace.cli/init"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "hosts": {"type": "object"},
            "actions": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "status": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace status",
        "type": "object",
        "required": ["contract", "contract_version", "status", "hosts", "projects", "sessions",
                     "open_sessions", "decide_later_count", "totals"],
        "properties": {
            "contract": {"const": "trace.cli/status"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "hosts": {"type": "object"},
            "projects": {"type": "array"}, "sessions": {"type": "array"},
            "open_sessions": {"type": "integer"}, "decide_later_count": {"type": "integer"},
            "totals": {"type": "object"}, "items": {"type": "array"},
            "decide_later": {"type": "array"}, "activity": {"type": "array"},
        },
        "additionalProperties": True,
    },
    "uninstall": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace uninstall",
        "type": "object",
        "required": ["contract", "contract_version", "status", "actions"],
        "properties": {
            "contract": {"const": "trace.cli/uninstall"}, "contract_version": {"const": "1.3"},
            "status": {"enum": ["uninstalled", "dry-run", "error"]},
            "actions": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "prefs": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Trace project preferences",
        "type": "object",
        "required": ["contract", "contract_version", "status", "project", "preferences"],
        "properties": {
            "contract": {"const": "trace.cli/prefs"}, "contract_version": {"const": "1.3"},
            "status": {"type": "string"}, "project": {"type": "string"},
            "preferences": {"type": "object"}, "actions": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": True,
    },
    "run": {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Trace run",
        "type": "object", "required": ["contract", "contract_version", "status", "run_id"],
        "properties": {"contract": {"const": "trace.cli/run"}, "contract_version": {"const": "1.3"},
                       "status": {"type": "string"}, "run_id": {"type": "string"}},
        "additionalProperties": True,
    },
    "projects": {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Trace projects",
        "type": "object", "required": ["contract", "contract_version", "status", "projects", "discoveries"],
        "properties": {"contract": {"const": "trace.cli/projects"}, "contract_version": {"const": "1.3"},
                       "status": {"type": "string"}, "projects": {"type": "array"}, "discoveries": {"type": "array"}},
        "additionalProperties": True,
    },
    "memory": {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Trace memory update",
        "type": "object", "required": ["contract", "contract_version", "status", "item", "event_id"],
        "properties": {"contract": {"const": "trace.cli/memory"}, "contract_version": {"const": "1.3"},
                       "status": {"type": "string"}, "item": {"type": "string"}, "event_id": {"type": "string"}},
        "additionalProperties": True,
    },
}

# Success payload fields remain required for successful responses. Error
# responses use the same command contract/version envelope and this shared
# error shape instead.
for _schema in CLI_CONTRACT_SCHEMAS.values():
    _success_required = _schema["required"]
    _schema["required"] = ["contract", "contract_version", "status"]
    _schema["$defs"] = {"error": CLI_ERROR_SCHEMA}
    _schema["allOf"] = [{
        "if": {"properties": {"status": {"const": "error"}}, "required": ["status"]},
        "then": {"required": ["error"], "properties": {"error": {"$ref": "#/$defs/error"}}},
        "else": {"required": _success_required},
    }]


def _contract_error(name: str, code: str, message: str, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"contract": f"trace.cli/{name}", "contract_version": CONTRACT_VERSION,
                          "status": "error", "error": {"code": code, "message": message}},
                         ensure_ascii=False))
    else:
        print(f"tracectl {name}: error: {message}", file=sys.stderr)


class _ContractArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        args = sys.argv[1:]
        command = next((arg for arg in args if arg in CLI_CONTRACT_SCHEMAS), None)
        if command and "--json" in args:
            _contract_error(command, "invalid_request", message, as_json=True)
            raise SystemExit(2)
        super().error(message)
