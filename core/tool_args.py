"""Validate and normalize arguments to Jarvis's built-in tools."""
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _rules():
    with Path(__file__).with_name("tool_rules.json").open(encoding="utf-8") as f:
        return json.load(f)["tools"]


def _blank(value):
    return value is None or isinstance(value, str) and not value.strip() or isinstance(value, (dict, list)) and not value


def _integer(value):
    if isinstance(value, str) and re.fullmatch(r"\s*[+-]?\d+\s*", value):
        return int(value)
    if type(value) is int or isinstance(value, float) and value.is_integer():
        return int(value)
    raise ValueError("must be a whole number")


def _number(value):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ValueError("must be a number")
    try:
        number = float(value)
    except ValueError:
        raise ValueError("must be a number") from None
    if not math.isfinite(number):
        raise ValueError("must be a finite number")
    return value if type(value) is int else number


def boolean(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return value == 1
    if isinstance(value, str):
        value = value.strip().casefold()
        if value in {"true", "yes", "1"}:
            return True
        if value in {"false", "no", "0"}:
            return False
    raise ValueError("must be true or false")


def _array(value, spec):
    conversions = spec.get("coerce", ())
    if isinstance(value, str):
        if "string_to_list" in conversions and not value.lstrip().startswith("["):
            value = [v.strip() for v in value.split(",") if v.strip()]
        else:
            try:
                value = json.loads(value)
            except ValueError:
                raise ValueError("must be a list") from None
    if not isinstance(value, list):
        raise ValueError("must be a list")
    if spec.get("empty") is False and not value:
        raise ValueError("must contain at least one item")
    value = value[:spec.get("max_items", len(value))]
    item_spec = spec.get("items")
    if "strings_to_step_objects" in conversions:
        value = [{"text": v, "done": False} if isinstance(v, str) else v for v in value]
    if item_spec == "string" and not all(isinstance(v, str) for v in value):
        raise ValueError("must be a list of text")
    if isinstance(item_spec, dict):
        value = [_object_item(v, item_spec, i) for i, v in enumerate(value, 1)]
    return value


def _object_item(item, spec, index):
    if not isinstance(item, dict):
        raise ValueError(f"item {index} must be an object")
    result = dict(item)
    for name in spec.get("required", ()):
        if _blank(result.get(name)):
            raise ValueError(f"item {index} has no {name}")
    for name, field in spec.get("properties", {}).items():
        if name in result:
            try:
                result[name] = _field(result[name], field, {})
            except ValueError as exc:
                raise ValueError(f"item {index} {name} {exc}") from None
    return result


def _string(value, spec, advertised):
    if not isinstance(value, str):
        raise ValueError("must be text")
    if spec.get("strip_prefix"):
        value = value.strip().lstrip(spec["strip_prefix"])
    if spec.get("enum_ci"):
        value = value.strip().casefold()
    enum = spec.get("enum")
    if spec.get("enum_dynamic"):
        enum = [v.lstrip("/").casefold() for v in advertised.get("enum", ())]
    if enum is not None and value not in enum:
        message = "is not one of " + ", ".join(enum) if enum else "has no advertised choices"
        raise ValueError(message)
    if spec.get("empty") is False and not value.strip():
        raise ValueError("must not be empty")
    if spec.get("pattern") and value.strip() and not re.search(spec["pattern"], value):
        raise ValueError("has the wrong format")
    if spec.get("ext"):
        path = os.path.expandvars(os.path.expanduser(value.strip().strip("\"'")))
        if not path.lower().endswith(tuple(spec["ext"])):
            raise ValueError("must end in " + " or ".join(spec["ext"]))
    return value


def _bounded(value, spec):
    lo, hi = spec.get("min"), spec.get("max")
    if lo is not None and spec.get("exclusive_min") and value <= lo:
        raise ValueError(f"must be more than {lo}")
    if lo is not None and value < lo:
        if spec.get("on_range") != "clamp":
            raise ValueError(f"must be at least {lo}")
        value = lo
    if hi is not None and value > hi:
        if spec.get("on_range") != "clamp":
            raise ValueError(f"must be at most {hi}")
        value = hi
    return value


def _field(value, spec, advertised):
    kind = spec["type"]
    if kind == "string":
        return _string(value, spec, advertised)
    if kind == "integer":
        return _bounded(_integer(value), spec)
    if kind == "number":
        return _bounded(_number(value), spec)
    if kind == "boolean":
        return boolean(value)
    if kind == "array":
        return _array(value, spec)
    if kind == "array_or_string" and isinstance(value, (str, list)):
        return value if isinstance(value, str) else _array(value, spec)
    raise ValueError("must be text or a list of text" if kind == "array_or_string" else "has an unsupported type")


def _required_for_action(name, action, args, spec):
    for key in spec.get("required", ()):
        if key not in args or key not in spec.get("allow_empty_required", ()) and _blank(args[key]):
            raise ValueError(f"{name}: {key} is needed for {action}.")
    for alternatives in spec.get("any_of", ()):
        if not any(not _blank(args.get(key)) for key in alternatives):
            raise ValueError(f"{name}: {action} needs one of {', '.join(alternatives)}.")
    for key, count in spec.get("min_items", {}).items():
        value = args.get(key) or ()
        if isinstance(value, str):
            value = [re.sub(r"^\s*(\d+[.)]|[-*])\s*", "", line) for line in value.splitlines()]
        if sum(bool(v.strip()) for v in value) < count:
            raise ValueError(f"{name}: {key} needs at least {count} items.")
    for key, pattern in spec.get("patterns", {}).items():
        if not _blank(args.get(key)) and not re.search(pattern, args[key]):
            raise ValueError(f"{name}: {key} has the wrong format for {action}.")


def validate(name, arguments, parameters=None):
    """Return normalized built-in arguments, or raise a short field-specific ValueError."""
    spec = _rules().get(name)
    if spec is None:
        return arguments
    if not isinstance(arguments, dict):
        raise ValueError(f"{name}: arguments must be a JSON object.")
    if name != "run_command" and set(arguments) == {"input"}:
        raise ValueError(f"{name}: arguments must use the named fields in the tool schema.")
    for key, hint in spec.get("reject_unknown", {}).items():
        if key in arguments:
            raise ValueError(f"{name}: {key} is not accepted." + (f" {hint}." if hint else ""))
    args = {k: v for k, v in arguments.items() if v is not None or k not in spec["fields"]}
    for key, aliases in spec.get("aliases", {}).items():
        if key not in args or name in {"run_command", "wellness"} and not args[key]:
            for alias in aliases:
                if args.get(alias) is not None:
                    args[key] = args.pop(alias)
                    break
    for key, default in spec.get("defaults", {}).items():
        if _blank(args.get(key)):
            args[key] = default
    if "action" in spec["fields"] and isinstance(args.get("action"), str):
        action = args["action"].strip().casefold().replace(" ", "_")
        aliases = spec.get("action_aliases", {})
        if spec.get("needs_connected"):
            from .accounts import Accounts
            aliases = {**aliases, **Accounts.ALIASES.get(name, {})}
        args["action"] = aliases.get(action, action)
    for key in spec.get("required", ()):
        if key not in args:
            raise ValueError(f"{name}: {key} is missing.")
    properties = (parameters or {}).get("properties", {})
    for key, field in spec["fields"].items():
        if key in args:
            try:
                if field.get("zero_is_default") and _integer(args[key]) == 0:
                    del args[key]
                else:
                    args[key] = _field(args[key], field, properties.get(key, {}))
            except (ValueError, OverflowError) as exc:
                if field.get("bad_value") == "default":
                    del args[key]
                else:
                    raise ValueError(f"{name}: {key} {exc}.") from None
    if "by_action" in spec:
        action = args.get("action")
        _required_for_action(name, action, args, spec["by_action"].get(action, {}))
    return args
