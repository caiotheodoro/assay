"""Stage-one EXVAL-MECH registration and census machinery.

This module is deliberately not a validation scorer. It builds three things and
no more: the pre-census vocabulary freeze, a deterministic public candidate
census, and exact power arithmetic for the registered binary detection design.
It never runs an Assay audit, never executes a candidate, and never turns an
unreadable Python program into a negative label.

The important soundness rule is in `scan_python_source`: unrestricted Python
reachability is undecidable, so the only negative result this module may emit is
`RESTRICTED_GRAMMAR_NEGATIVE_PROOF` inside a deliberately tiny grammar. Anything
else is `UNKNOWN`. An AST with no visible shuffle is not evidence of absence.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable

from . import minhash
from .astscan import dotted, import_bindings, resolve

STAGE1_VOCABULARY_SCHEMA = "exval.stage1.vocabulary.v1"
CENSUS_SCHEMA = "exval_mech.census.v1"
OPENEDNESS_SCHEMA = "exval_mech.openedness.v1"
POWER_SCHEMA = "exval_mech.power_reference.v1"

MECHANISMS = ("CONSTRUCTION_NONDETERMINISM", "SCORER_ACCEPTANCE")
EVIDENCE_STATES = (
    "POSITIVE_EVIDENCE",
    "RESTRICTED_GRAMMAR_NEGATIVE_PROOF",
    "UNKNOWN",
)
CENSUS_VERDICTS = (
    "CENSUS_COMPLETE_MINIMUM_MET",
    "PILOT_UNDERPOWERED",
    "INFEASIBLE",
)


class SchemaError(ValueError):
    """A census or registration artifact does not satisfy its strict schema."""


# ---------------------------------------------------------------------------
# A small JSON-schema validator for the subset these schemas use.
# ---------------------------------------------------------------------------

_TYPE_CHECKS = {
    "object": lambda x: isinstance(x, dict),
    "array": lambda x: isinstance(x, list),
    "string": lambda x: isinstance(x, str),
    "integer": lambda x: isinstance(x, int) and not isinstance(x, bool),
    "number": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool),
    "boolean": lambda x: isinstance(x, bool),
    "null": lambda x: x is None,
}


def validate_json_schema(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Validate the schema subset used by the EXVAL artifacts.

    This is intentionally small rather than a hidden dependency on whatever
    jsonschema version an environment happens to carry. Unsupported schema
    features are errors, so loosening a schema cannot pass by going unread.
    """

    errors: list[str] = []
    supported = {
        "$schema", "$id", "title", "description", "type", "required", "properties",
        "additionalProperties", "items", "enum", "const", "minItems", "maxItems",
        "minLength", "pattern", "minimum", "maximum", "oneOf", "anyOf", "definitions",
    }
    unsupported = sorted(set(schema) - supported)
    if unsupported:
        return [f"{path}: unsupported schema keys {unsupported}"]

    if "oneOf" in schema or "anyOf" in schema:
        key = "oneOf" if "oneOf" in schema else "anyOf"
        matches = []
        collected = []
        for i, sub in enumerate(schema[key]):
            sub_errors = validate_json_schema(value, sub, f"{path}.{key}[{i}]")
            collected.extend(sub_errors)
            if not sub_errors:
                matches.append(i)
        if key == "oneOf" and len(matches) != 1:
            errors.append(f"{path}: expected exactly one {key} branch to match, got {len(matches)}")
        elif key == "anyOf" and not matches:
            errors.append(f"{path}: no anyOf branch matched")
            errors.extend(collected[:8])
        return errors

    typ = schema.get("type")
    if typ is not None:
        types = typ if isinstance(typ, list) else [typ]
        if not any(_TYPE_CHECKS[t](value) for t in types if t in _TYPE_CHECKS):
            errors.append(f"{path}: expected type {typ}, got {type(value).__name__}")
            return errors
        unknown_types = [t for t in types if t not in _TYPE_CHECKS]
        if unknown_types:
            errors.append(f"{path}: unsupported schema types {unknown_types}")

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: string shorter than minLength")
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            errors.append(f"{path}: string does not match schema pattern")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum")

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                errors.append(f"{path}: missing required key {key!r}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extras = sorted(set(value) - set(properties))
            for key in extras:
                errors.append(f"{path}: additional property {key!r}")
        for key, subschema in properties.items():
            if key in value:
                errors.extend(validate_json_schema(value[key], subschema, f"{path}.{key}"))
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for i, item in enumerate(value):
                errors.extend(validate_json_schema(item, item_schema, f"{path}[{i}]"))
    return errors


def validate_or_raise(value: Any, schema: dict[str, Any], name: str) -> None:
    errors = validate_json_schema(value, schema)
    if errors:
        joined = "\n  ".join(errors[:30])
        raise SchemaError(f"{name} failed strict schema validation:\n  {joined}")


# ---------------------------------------------------------------------------
# Canonical hashing and MinHash deduplication.
# ---------------------------------------------------------------------------


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="surrogateescape")).hexdigest()


def tree_digest(files: Iterable[tuple[str, str]]) -> str:
    """Digest over sorted `(path, sha256)` pairs, with paths bound to content."""
    h = hashlib.sha256()
    for path, digest in sorted(files):
        h.update(path.encode("utf-8") + b"\0" + digest.encode("ascii") + b"\n")
    return h.hexdigest()


def content_fingerprint(texts: dict[str, str]) -> dict[str, Any]:
    """Hash content without publishing benchmark text.

    `texts` is a path-to-text mapping. The concatenation binds paths and lengths
    so two different file layouts cannot collide merely because concatenated
    bytes happen to agree.
    """
    h = hashlib.sha256()
    normalized_parts: list[str] = []
    for path in sorted(texts):
        data = texts[path]
        h.update(path.encode("utf-8", errors="surrogateescape"))
        h.update(b"\0")
        h.update(str(len(data)).encode("ascii"))
        h.update(b"\0")
        h.update(data.encode("utf-8", errors="surrogateescape"))
        h.update(b"\n")
        normalized_parts.append(data)
    normalized = "\n".join(normalized_parts)
    # MinHash is quadratic in visible words under the dependency-free
    # implementation (128 permutations over every shingle). The census uses a
    # deterministic prefix so a multi-megabyte test bundle cannot make census
    # construction unbounded. The exact implementation hash above still covers
    # every byte; this cap applies only to near-duplicate estimation and is
    # printed into the method string rather than hidden.
    words = minhash.normalize(normalized)
    minhash_input = " ".join(words[:2048])
    sig = minhash.signature(minhash_input)
    bands = []
    rows_per_band = 8
    for band in range(len(sig) // rows_per_band):
        part = sig[band * rows_per_band : (band + 1) * rows_per_band]
        bands.append(hashlib.sha256(repr(part).encode("ascii")).hexdigest())
    return {
        "implementation_sha256": h.hexdigest(),
        "normalized_exact_sha256": hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest(),
        "minhash_128_sha256": hashlib.sha256(repr(sig).encode("ascii")).hexdigest(),
        "minhash_band_sha256": bands,
        "minhash_method": "5-word shingles over a deterministic prefix of the first 2048 normalized words, 128 permutations, seed 7, 16 bands of 8 rows, two band collisions required before full comparison; exact hashes cover full content; text itself is not stored",
        "_signature": sig,
    }


def deduplicate(candidates: list[dict[str, Any]], threshold: float = 0.8) -> None:
    """Populate exact and near-duplicate fields in-place, deterministically.

    Exact duplicates are byte-normalization duplicates. Near duplicates are
    inferred only inside shared MinHash bands and carry an estimated Jaccard,
    not a claim of semantic identity.
    """
    ordered = sorted(candidates, key=lambda c: c["candidate_id"])
    sigs = {c["candidate_id"]: c["content_hashes"].pop("_signature", ()) for c in ordered}
    for c in ordered:
        c["dedup"] = {
            "exact_duplicate_of": None,
            "near_duplicate_of": None,
            "nearest_jaccard_estimate": 0.0,
            "method": "exact normalized hash plus MinHash two-band-collision comparison; threshold 0.8; order-independent canonical candidate_id order",
        }

    by_exact: dict[str, str] = {}
    for c in ordered:
        exact = c["content_hashes"]["normalized_exact_sha256"]
        if exact in by_exact:
            c["dedup"]["exact_duplicate_of"] = by_exact[exact]
        else:
            by_exact[exact] = c["candidate_id"]

    blocks: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for c in ordered:
        for band, band_hash in enumerate(c["content_hashes"]["minhash_band_sha256"]):
            blocks.setdefault((band, band_hash), []).append(c)

    pair_votes: dict[tuple[str, str], int] = {}
    exemplars: dict[tuple[str, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    for group in blocks.values():
        if len(group) < 2:
            continue
        for i, left in enumerate(group):
            for right in group[i + 1 :]:
                pair = tuple(sorted((left["candidate_id"], right["candidate_id"])))
                pair_votes[pair] = pair_votes.get(pair, 0) + 1
                exemplars[pair] = (left, right)

    # One shared LSH band is often boilerplate in benchmark scaffolding. Two
    # band collisions are required before paying for a 128-row comparison. This
    # is still a near-duplicate screen, not a semantic proof; exact duplicates
    # are handled above independent of the MinHash path.
    for pair, votes in sorted(pair_votes.items()):
        if votes < 2:
            continue
        left, right = exemplars[pair]
        est = minhash.estimated_jaccard(sigs[pair[0]], sigs[pair[1]])
        for c, other in ((left, right), (right, left)):
            if est > c["dedup"]["nearest_jaccard_estimate"]:
                c["dedup"]["nearest_jaccard_estimate"] = round(est, 6)
            if est >= threshold and c["dedup"]["near_duplicate_of"] is None:
                # The survivor is the lexicographically first member of the pair.
                if other["candidate_id"] < c["candidate_id"]:
                    c["dedup"]["near_duplicate_of"] = other["candidate_id"]


# ---------------------------------------------------------------------------
# Exact power arithmetic for the registered binary detection design.
# ---------------------------------------------------------------------------


def hypergeom_tail_fraction(k: int, total: int, positives: int, draws: int) -> Fraction:
    """Exact one-sided hypergeometric tail P(X >= k) as a Fraction."""
    if not (0 <= positives <= total and 0 <= draws <= total and 0 <= k <= positives):
        raise ValueError("invalid hypergeometric shape")
    denominator = math.comb(total, draws)
    numerator = sum(
        math.comb(positives, i) * math.comb(total - positives, draws - i)
        for i in range(k, min(positives, draws) + 1)
        if 0 <= draws - i <= total - positives
    )
    return Fraction(numerator, denominator)


def exact_detection_power(
    positive_clusters: int,
    negative_clusters: int,
    sensitivity: str | float,
    false_positive_rate: str | float,
    alpha: str | float = "0.025",
) -> Fraction:
    """Exact power under the registered independent-cluster Bernoulli model.

    The sharp null is random assignment of the same total number of cluster
    flags, with true positive clusters exchangeable within the fixed cluster
    set. This is exact only under independent Bernoulli correctness/false-fire
    outcomes across clusters. It is not exact under cross-repository dependence.
    """
    if positive_clusters < 0 or negative_clusters < 0:
        raise ValueError("cluster counts must be non-negative")
    s = Fraction(str(sensitivity))
    q = Fraction(str(false_positive_rate))
    a = Fraction(str(alpha))
    if not (0 <= s <= 1 and 0 <= q <= 1 and 0 < a < 1):
        raise ValueError("probabilities outside [0,1] or alpha outside (0,1)")
    total_power = Fraction(0)
    positives = positive_clusters
    negatives = negative_clusters
    for tp in range(positives + 1):
        p_tp = Fraction(math.comb(positives, tp)) * s**tp * (1 - s) ** (positives - tp)
        for fp in range(negatives + 1):
            p_fp = Fraction(math.comb(negatives, fp)) * q**fp * (1 - q) ** (negatives - fp)
            flags = tp + fp
            if flags == 0:
                p_value = Fraction(1)
            else:
                p_value = hypergeom_tail_fraction(tp, positives + negatives, positives, flags)
            if p_value <= a:
                total_power += p_tp * p_fp
    return total_power


def power_reference() -> dict[str, Any]:
    """The artifact-bound exact-power reference table required by the critique."""
    rows = []
    for clusters in (8, 10, 12, 15, 18, 20):
        for sensitivity in ("0.7", "0.8"):
            power = exact_detection_power(clusters, clusters, sensitivity, "0.1", "0.025")
            rows.append({
                "positive_clusters": clusters,
                "negative_clusters": clusters,
                "sensitivity": float(sensitivity),
                "false_positive_rate": 0.1,
                "alpha_one_sided": 0.025,
                "exact_power_decimal": format(float(power), ".12f"),
                "exact_power_rational": f"{power.numerator}/{power.denominator}",
            })
    return {
        "schema_version": POWER_SCHEMA,
        "method": {
            "formula": "sum_t sum_f Binomial(t;P,s) Binomial(f;N,q) 1[HypergeometricTail(tp=t;P,N,flags=t+f) <= alpha]",
            "sharp_null": "random assignment of the same total number of flags across the fixed positive and negative independent clusters",
            "exactness_boundary": "exact under the registered independent-cluster Bernoulli design model only; not exact under cross-cluster dependence",
            "arithmetic": "exact integer/Fraction arithmetic in src/assay/exval_stage1.py; decimals are renderings, not inputs",
        },
        "correction": {
            "prior_design_error": "the round-28 design displayed 0.675 for 10 positive/10 negative clusters at sensitivity 0.7; exact enumeration gives 0.666917247688",
            "corrected_row": "10/10 sensitivity 0.7 false-fire 0.1 exact power 0.666917247688",
        },
        "design_requirement": {
            "minimum_positive_clusters": 12,
            "minimum_negative_clusters": 12,
            "reason": "12/12 is the lowest registered count whose exact detection power exceeds 0.8 at sensitivity 0.7 and false-fire 0.1",
        },
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# Restricted-grammar mechanical evidence scan.
# ---------------------------------------------------------------------------

_RANDOM_ROOTS = ("random", "numpy.random", "np.random", "secrets")
_RANDOM_NAMES = ("shuffle", "sample", "choice", "choices", "randint", "random", "rand", "permutation")
_SEED_KWARGS = {"seed", "random_state", "random_seed"}
_DYNAMIC_NAMES = {
    "eval", "exec", "compile", "__import__", "globals", "locals", "vars",
    "importlib.import_module", "setattr", "delattr",
}
_SAFE_BUILTINS = {
    "len", "str", "int", "float", "bool", "list", "dict", "set", "tuple", "sorted",
    "range", "enumerate", "zip", "min", "max", "sum", "print", "isinstance", "type",
}


def _literal_constant(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is not None


def _call_name(node: ast.Call, bindings: dict[str, str]) -> str | None:
    name = dotted(node.func)
    return resolve(name, bindings) if name else None


def _calls(tree: ast.AST, bindings: dict[str, str]) -> list[tuple[ast.Call, str]]:
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = _call_name(node, bindings)
            if name:
                out.append((node, name))
    return out


def _is_randomish(name: str) -> bool:
    parts = name.split(".")
    leaf = parts[-1]
    # These operations are randomish only when the receiver is a random module
    # or a dataset-like object. `inspect_ai.scorer.choice`, by contrast, is a
    # multiple-choice scorer constructor and must not become positive evidence
    # by lexical accident.
    random_receiver = any(root in name for root in _RANDOM_ROOTS) or name.split(".")[0] in {"rng", "random"}
    dataset_receiver = any(part in name.lower() for part in ("dataset", "hf_dataset"))
    return leaf in {"shuffle", "permutation", "sample", "choice", "choices", "randint", "random", "rand"} and (random_receiver or dataset_receiver)


def _seeded(call: ast.Call) -> bool:
    for kw in call.keywords:
        if kw.arg in _SEED_KWARGS and _literal_constant(kw.value):
            return True
    return False


def _dynamic_constructs(tree: ast.AST, bindings: dict[str, str]) -> list[dict[str, Any]]:
    hits = []
    for node, name in _calls(tree, bindings):
        if name in _DYNAMIC_NAMES:
            hits.append({"line": node.lineno, "call": name, "kind": "dynamic_call"})
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)) and not isinstance(node, ast.Import):
            # Conditional/import-time dynamicity is handled conservatively below;
            # import syntax itself is not dynamic.
            continue
        if isinstance(node, ast.Call) and dotted(node.func) == "getattr":
            if len(node.args) < 2 or not isinstance(node.args[1], ast.Constant):
                hits.append({"line": node.lineno, "call": "getattr", "kind": "dynamic_attribute"})
        elif isinstance(node, ast.Starred):
            hits.append({"line": node.lineno, "call": "*unpacking", "kind": "dynamic_argument_shape"})
    return hits


def _function_defs(tree: ast.AST) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    return {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _decorated_task(name: str, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for dec in fn.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        text = dotted(target) or ""
        if text.split(".")[-1] == "task":
            return True
    return name.startswith("task_") or name.endswith("_task")


def _unknown_calls(
    tree: ast.AST,
    scope: ast.AST,
    bindings: dict[str, str],
) -> list[dict[str, Any]]:
    local = set(_function_defs(tree))
    unknown = []
    for node, name in _calls(scope, bindings):
        root = name.split(".")[0]
        leaf = name.split(".")[-1]
        if root in local or leaf in _SAFE_BUILTINS or name in _SAFE_BUILTINS:
            continue
        # Attributes on objects are opaque unless they are explicitly randomish;
        # allowing them would turn an unreadable external implementation into a
        # false negative proof.
        if "." in name or root not in local:
            unknown.append({"line": node.lineno, "call": name})
    return unknown


def scan_python_source(
    source: str,
    filename: str = "<memory>",
    candidate_names: Iterable[str] = (),
) -> dict[str, Any]:
    """Mechanical evidence scan for construction nondeterminism.

    The three states are deliberately asymmetric:

    * `POSITIVE_EVIDENCE` means a direct randomish shuffle/sample/choice call in
      a candidate task factory lacks a constant seed keyword. It is evidence to
      be adjudicated, not a final label.
    * `RESTRICTED_GRAMMAR_NEGATIVE_PROOF` means the whole reachable construction
      grammar visible in this file is small enough to enumerate: no dynamic
      dispatch, no opaque external calls, and no unseeded randomish call.
    * `UNKNOWN` is everything else. In particular, no visible shuffle in
      unrestricted Python is *not* a negative.
    """
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        return {
            "status": "UNKNOWN",
            "positive_evidence": [],
            "negative_proof": None,
            "unknown_reason": f"python source does not parse: {exc.msg} at line {exc.lineno}",
            "restricted_grammar": False,
            "scan_scope": filename,
        }

    bindings = import_bindings(tree)
    functions = _function_defs(tree)
    names = set(candidate_names)
    targets = [
        (name, fn) for name, fn in sorted(functions.items())
        if (names and name in names) or (not names and _decorated_task(name, fn))
    ]
    if not targets and names:
        return {
            "status": "UNKNOWN",
            "positive_evidence": [],
            "negative_proof": None,
            "unknown_reason": "candidate factory is not statically present in this file",
            "restricted_grammar": False,
            "scan_scope": filename,
        }
    if not targets:
        targets = sorted(functions.items())[:1]
        if not targets:
            return {
                "status": "UNKNOWN",
                "positive_evidence": [],
                "negative_proof": None,
                "unknown_reason": "no Python function definitions visible",
                "restricted_grammar": False,
                "scan_scope": filename,
            }

    positive = []
    unknown_reasons = []
    all_dynamic = []
    all_unknown = []
    all_random = []
    for name, fn in targets:
        default_true_shuffle_params = set()
        positional = list(fn.args.posonlyargs) + list(fn.args.args) + list(fn.args.kwonlyargs)
        defaults = list(fn.args.defaults) + list(fn.args.kw_defaults)
        default_args = list(fn.args.args)[len(fn.args.args) - len(fn.args.defaults):] + list(fn.args.kwonlyargs)
        for arg, default in zip(default_args, defaults, strict=False):
            if arg.arg == "shuffle" and isinstance(default, ast.Constant) and default.value is True:
                default_true_shuffle_params.add(arg.arg)
        for node, call in _calls(fn, bindings):
            if _is_randomish(call):
                row = {
                    "line": node.lineno,
                    "function": name,
                    "call": call,
                    "seeded_with_constant": _seeded(node),
                }
                all_random.append(row)
                if not row["seeded_with_constant"]:
                    positive.append({**row, "kind": "unseeded_randomish_call"})
            shuffle_kw = next((kw for kw in node.keywords if kw.arg == "shuffle"), None)
            if shuffle_kw is not None and not _seeded(node):
                shuffle_defaulted = (
                    isinstance(shuffle_kw.value, ast.Constant) and shuffle_kw.value.value is True
                ) or (
                    isinstance(shuffle_kw.value, ast.Name) and shuffle_kw.value.id in default_true_shuffle_params
                )
                if shuffle_defaulted:
                    positive.append({
                        "line": node.lineno,
                        "function": name,
                        "call": call,
                        "seeded_with_constant": False,
                        "kind": "default_true_shuffle_keyword_without_constant_seed",
                    })
        all_dynamic.extend(_dynamic_constructs(fn, bindings))
        all_unknown.extend(_unknown_calls(tree, fn, bindings))

    if positive:
        return {
            "status": "POSITIVE_EVIDENCE",
            "positive_evidence": positive,
            "negative_proof": None,
            "unknown_reason": None,
            "restricted_grammar": False,
            "scan_scope": filename,
        }

    if all_dynamic:
        unknown_reasons.append(f"dynamic dispatch/reflection constructs at lines {sorted({h['line'] for h in all_dynamic})}")
    if all_unknown:
        unknown_reasons.append(f"opaque external or attribute calls at lines {sorted({h['line'] for h in all_unknown})}")
    if all_random:
        unknown_reasons.append("randomish calls exist and their full dataflow is outside the restricted grammar")
    if unknown_reasons:
        return {
            "status": "UNKNOWN",
            "positive_evidence": [],
            "negative_proof": None,
            "unknown_reason": "; ".join(unknown_reasons),
            "restricted_grammar": False,
            "scan_scope": filename,
        }

    return {
        "status": "RESTRICTED_GRAMMAR_NEGATIVE_PROOF",
        "positive_evidence": [],
        "negative_proof": {
            "grammar": "single-file Python; statically named candidate factory; no opaque external or attribute calls; no dynamic dispatch/reflection; no randomish shuffle/sample/choice/permutation call",
            "target_functions": [name for name, _ in targets],
            "proof_scope": "construction nondeterminism only inside this restricted grammar; not a proof about unrestricted Python or external datasets",
        },
        "unknown_reason": None,
        "restricted_grammar": True,
        "scan_scope": filename,
    }


def scan_scorer_acceptance_source(source: str, filename: str = "<memory>") -> dict[str, Any]:
    """Narrow mechanical evidence scan for scorer acceptance.

    Positive evidence is limited to visible substring/containment credit.
    Negative proof is limited to a single-file exact-equality scorer in the
    restricted grammar, and even then only for the registered constant/substring
    acceptance mechanism. Anything richer is unknown.
    """
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        return {
            "status": "UNKNOWN",
            "positive_evidence": [],
            "negative_proof": None,
            "unknown_reason": f"python source does not parse: {exc.msg} at line {exc.lineno}",
            "restricted_grammar": False,
            "scan_scope": filename,
        }
    positive = []
    exact_compare = False
    dynamic = _dynamic_constructs(tree, import_bindings(tree))
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
            positive.append({"line": node.lineno, "kind": "containment_comparison", "code": ast.unparse(node)})
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            exact_compare = True
    if positive:
        return {
            "status": "POSITIVE_EVIDENCE",
            "positive_evidence": positive,
            "negative_proof": None,
            "unknown_reason": None,
            "restricted_grammar": False,
            "scan_scope": filename,
        }
    unknown_calls = _unknown_calls(tree, tree, import_bindings(tree))
    if dynamic or unknown_calls or not exact_compare:
        reason = []
        if dynamic:
            reason.append("dynamic constructs are present")
        if unknown_calls:
            reason.append("opaque calls are present")
        if not exact_compare:
            reason.append("no exact-equality comparison is visible")
        return {
            "status": "UNKNOWN",
            "positive_evidence": [],
            "negative_proof": None,
            "unknown_reason": "; ".join(reason),
            "restricted_grammar": False,
            "scan_scope": filename,
        }
    return {
        "status": "RESTRICTED_GRAMMAR_NEGATIVE_PROOF",
        "positive_evidence": [],
        "negative_proof": {
            "grammar": "single-file exact-equality scorer with no opaque calls or dynamic constructs",
            "mechanism_scope": "constant-string and substring acceptance only; not semantic correctness, reward hacking, or exploit completeness",
        },
        "unknown_reason": None,
        "restricted_grammar": True,
        "scan_scope": filename,
    }


# ---------------------------------------------------------------------------
# Census power gate.
# ---------------------------------------------------------------------------


def mechanism_cluster_counts(candidates: list[dict[str, Any]], mechanism: str, strict_only: bool = True) -> dict[str, Any]:
    """Count independent clusters by mechanical evidence state, never labels.

    `strict_only` counts candidates whose openedness stratum is
    `NO_TRACKED_OPENING_EVIDENCE`, are not duplicates, and have no pre-run
    exclusion. Unknowns are reported rather than diluted into either count.
    """
    eligible = []
    for c in candidates:
        if strict_only and not c["selection"]["eligible_for_stage_two_strict"]:
            continue
        eligible.append(c)
    states: dict[str, set[str]] = {state: set() for state in EVIDENCE_STATES}
    for c in eligible:
        state = c["mechanism_evidence"][mechanism]["status"]
        states[state].add(c["independence"]["effective_cluster"])
    out = {
        "mechanism": mechanism,
        "strict_only": strict_only,
        "positive_clusters": len(states["POSITIVE_EVIDENCE"]),
        "negative_clusters": len(states["RESTRICTED_GRAMMAR_NEGATIVE_PROOF"]),
        "unknown_clusters": len(states["UNKNOWN"]),
        "positive_cluster_ids": sorted(states["POSITIVE_EVIDENCE"]),
        "negative_cluster_ids": sorted(states["RESTRICTED_GRAMMAR_NEGATIVE_PROOF"]),
        "unknown_cluster_ids": sorted(states["UNKNOWN"]),
    }
    if out["positive_clusters"] and out["negative_clusters"]:
        p = exact_detection_power(
            min(out["positive_clusters"], 30),
            min(out["negative_clusters"], 30),
            "0.7",
            "0.1",
            "0.025",
        )
        out["reference_power_at_design_cell_capped_at_30"] = format(float(p), ".12f")
    else:
        out["reference_power_at_design_cell_capped_at_30"] = None
    return out


def census_power_gate(
    candidates: list[dict[str, Any]],
    provider_errors: list[str],
    ecosystems_represented: set[str],
) -> dict[str, Any]:
    mechanisms = {
        mechanism: mechanism_cluster_counts(candidates, mechanism, strict_only=True)
        for mechanism in MECHANISMS
    }
    reasons = []
    verdict = "CENSUS_COMPLETE_MINIMUM_MET"
    if provider_errors:
        verdict = "INFEASIBLE"
        reasons.append("one or more provider enumerations failed; an unavailable provider is never an empty universe")
    if len(ecosystems_represented) < 3:
        verdict = "INFEASIBLE"
        reasons.append("fewer than three public ecosystems/suites are represented in the census")
    for mechanism, counts in mechanisms.items():
        if counts["positive_clusters"] < 12 or counts["negative_clusters"] < 12:
            if verdict == "CENSUS_COMPLETE_MINIMUM_MET":
                verdict = "PILOT_UNDERPOWERED"
            reasons.append(
                f"{mechanism}: strict mechanically evidenced independent clusters are "
                f"{counts['positive_clusters']} positive/{counts['negative_clusters']} negative; required 12/12"
            )
    return {
        "verdict": verdict,
        "fail_closed": verdict != "CENSUS_COMPLETE_MINIMUM_MET",
        "minimum_required": {"positive_clusters": 12, "negative_clusters": 12, "ecosystems": 3},
        "mechanisms": mechanisms,
        "reasons": reasons,
        "interpretation_ceiling": "stage-one census feasibility only; this is not validation scoring and cannot support an external-validation claim",
    }
