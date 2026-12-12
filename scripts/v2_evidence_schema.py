"""Strict byte-oriented JSON and JSONL codec boundary for prefreeze fixtures.

This module is intentionally pure: it accepts bytes already admitted by a
caller and never opens paths, enumerates directories, infers schemas, executes
comparators, or assigns scientific meaning to records.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any

MAX_RECORD_BYTES = 1024 * 1024
MAX_JSONL_BYTES = 16 * 1024 * 1024
MAX_JSONL_ROWS = 100_000
MAX_JSON_DEPTH = 64
INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1
_JSON_WHITESPACE = b" \t\r\n"


@dataclass(frozen=True)
class CodecErrorDetail:
    code: str
    where: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "where": self.where, "detail": self.detail}


class StrictCodecError(ValueError):
    """Typed codec failure; parser implementation exceptions never leak."""

    def __init__(self, code: str, where: str, detail: str):
        self.code = code
        self.where = where
        self.detail = detail
        super().__init__(f"{where}: {code}: {detail}")

    def as_dict(self) -> dict[str, str]:
        return CodecErrorDetail(self.code, self.where, self.detail).as_dict()


def _utf8(data: bytes, what: str) -> str:
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise StrictCodecError("E_UTF8_INVALID", what, f"malformed UTF-8 at byte {exc.start}") from None


def _depth_preflight(text: str, what: str, max_depth: int) -> None:
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > max_depth:
                raise StrictCodecError(
                    "E_JSON_DEPTH_EXCEEDED",
                    what,
                    f"JSON nesting depth {depth} exceeds limit {max_depth}",
                )
        elif char in "]}":
            depth -= 1


def _reject_constant(value: str) -> Any:
    raise StrictCodecError("E_JSON_NUMBER_POLICY", "number", f"nonfinite literal {value} is not admitted")


def _int64(text: str) -> int:
    digits = text[1:] if text.startswith("-") else text
    if len(digits) > 19:
        raise StrictCodecError("E_JSON_NUMBER_POLICY", "integer", "integer exceeds signed 64-bit policy")
    try:
        value = int(text, 10)
    except ValueError:
        raise StrictCodecError("E_JSON_NUMBER_POLICY", "integer", "integer cannot be represented exactly") from None
    if value < INT64_MIN or value > INT64_MAX:
        raise StrictCodecError("E_JSON_NUMBER_POLICY", "integer", "integer exceeds signed 64-bit policy")
    return value


def _finite_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise StrictCodecError("E_JSON_NUMBER_POLICY", "number", "number cannot be represented") from None
    if not math.isfinite(value):
        raise StrictCodecError(
            "E_JSON_NUMBER_POLICY", "number", "number is nonfinite or overflows float representation"
        )
    return value


def _object_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise StrictCodecError("E_JSON_DUPLICATE_KEY", "object", f"duplicate object key {key!r}")
        out[key] = value
    return out


def _loads_strict(text: str, what: str, max_depth: int) -> Any:
    _depth_preflight(text, what, max_depth)
    try:
        return json.loads(
            text,
            object_pairs_hook=_object_no_duplicates,
            parse_constant=_reject_constant,
            parse_int=_int64,
            parse_float=_finite_float,
        )
    except StrictCodecError as exc:
        if exc.where in {"number", "integer", "object"}:
            raise StrictCodecError(exc.code, what, exc.detail) from None
        raise
    except json.JSONDecodeError as exc:
        raise StrictCodecError("E_JSON_PARSE", what, f"invalid JSON at line {exc.lineno} column {exc.colno}") from None
    except RecursionError:
        raise StrictCodecError("E_JSON_DEPTH_EXCEEDED", what, "parser recursion limit reached") from None
    except (ValueError, OverflowError) as exc:
        raise StrictCodecError("E_JSON_PARSE", what, f"JSON parser rejected input: {type(exc).__name__}") from None


def strict_json_object_bytes(data: bytes, *, what: str, max_depth: int = MAX_JSON_DEPTH) -> dict[str, Any]:
    """Parse exact bytes as one strict UTF-8 JSON object document."""
    if len(data) > MAX_RECORD_BYTES:
        raise StrictCodecError(
            "E_BYTES_EXCEED_LIMIT", what, f"record has {len(data)} bytes over limit {MAX_RECORD_BYTES}"
        )
    text = _utf8(data, what)
    value = _loads_strict(text, what, max_depth)
    if not isinstance(value, dict):
        raise StrictCodecError("E_JSON_ROOT_TYPE", what, f"root is {type(value).__name__}, not object")
    return value


def strict_jsonl_object_bytes(
    data: bytes,
    *,
    what: str,
    max_depth: int = MAX_JSON_DEPTH,
    max_rows: int = MAX_JSONL_ROWS,
    max_bytes: int = MAX_JSONL_BYTES,
) -> list[dict[str, Any]]:
    """Parse exact bytes as strict JSONL objects, failing closed on blank rows."""
    if len(data) > max_bytes:
        raise StrictCodecError("E_BYTES_EXCEED_LIMIT", what, f"JSONL has {len(data)} bytes over limit {max_bytes}")
    if not data:
        return []
    parts = data.split(b"\n")
    if data.endswith(b"\n"):
        parts.pop()  # an ordinary final newline terminates the last row; it is not another row
    if len(parts) > max_rows:
        raise StrictCodecError("E_BYTES_EXCEED_LIMIT", what, f"JSONL row count {len(parts)} exceeds limit {max_rows}")
    rows: list[dict[str, Any]] = []
    for row_number, row_bytes in enumerate(parts, 1):
        row_where = f"{what}:row {row_number}"
        if not row_bytes.strip(_JSON_WHITESPACE):
            raise StrictCodecError("E_JSONL_BLANK_ROW", row_where, "empty or whitespace-only JSONL row")
        row = strict_json_object_bytes(row_bytes, what=row_where, max_depth=max_depth)
        rows.append(row)
    return rows
