"""Resolve the layered review-hub configuration and print the effective config as JSON.

Levels, lowest first: the bundled defaults, the user's global config, the project config.
With `enforce: true` in the global config, the global config overrides the project config.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("review-hub: PyYAML is required: pip install pyyaml")


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
BUNDLED_PLUGIN = "review-hub"
DEFAULT_CONFIG_PATH = PLUGIN_ROOT / "config" / "config.yml"
CONFIG_FILENAME = "config.yml"
DEFAULT_HOME = Path.home() / ".config" / "review-hub"
HOME_ENV_VAR = "REVIEW_HUB_HOME"
STDIN = "-"

NAME_PATTERN = r"[a-zA-Z0-9]+(?:[-_][a-zA-Z0-9]+)*"
RESERVED_NAMES = {"fixer"}
CHECK_TYPES = ("skill", "agent")
PRIORITIES = ("low", "medium", "high")
FIXER_MODES = ("ask", "auto")

SCALAR_KEYS = ("max-concurrent-checks", "check-timeout", "fixer-mode", "fixer-budget", "max-rounds", "static", "profile")
MAP_KEYS = ("checks", "groups", "profiles")
GLOBAL_ONLY_KEYS = ("enforce",)
CHECK_KEYS = {"type", "plugin", "target", "priority"}


class ConfigError(ValueError):
    pass


class UniqueKeyLoader(yaml.SafeLoader):
    """A safe loader that rejects duplicate keys instead of keeping the last one."""

    def construct_mapping(self, node, deep=False):
        keys = set()
        for key_node, _value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in keys:
                raise ConfigError(f"duplicate key '{key}' at line {key_node.start_mark.line + 1}")
            keys.add(key)
        return super().construct_mapping(node, deep=deep)


def is_name(value):
    return isinstance(value, str) and re.fullmatch(NAME_PATTERN, value) is not None


def read_level(path, level):
    """Read one level from a file, or from stdin when path is '-'. A missing file returns None."""
    if path == STDIN:
        text = sys.stdin.read()
        path = "<stdin>"
    else:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    try:
        data = yaml.load(text, Loader=UniqueKeyLoader)
    except yaml.YAMLError as error:
        raise ConfigError(f"{path}: invalid YAML: {error}") from None
    except ConfigError as error:
        raise ConfigError(f"{path}: {error}") from None

    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the top level must be a mapping")

    allowed = set(SCALAR_KEYS) | set(MAP_KEYS) | (set(GLOBAL_ONLY_KEYS) if level == "global" else set())
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ConfigError(f"{path}: unknown keys for the {level} config: {', '.join(unknown)}")

    for key in MAP_KEYS:
        if key in data and not isinstance(data[key], dict):
            raise ConfigError(f"{path}: {key} must be a mapping of names")
    if "enforce" in data and not isinstance(data["enforce"], bool):
        raise ConfigError(f"{path}: enforce must be true or false")

    return data


def merge(levels):
    """Apply levels in order: scalars are replaced, map entries are replaced by name."""
    result = {key: {} for key in MAP_KEYS}
    for data in levels:
        for key in SCALAR_KEYS:
            if key in data:
                result[key] = data[key]
        for key in MAP_KEYS:
            result[key].update(data.get(key, {}))
    return result


def validate_check(name, check):
    if not is_name(name) or name in RESERVED_NAMES:
        raise ConfigError(f"check name '{name}': use letters, digits, '-' and '_'; 'fixer' is reserved")
    if not isinstance(check, dict):
        raise ConfigError(f"check {name}: must be a mapping")

    unknown = sorted(set(check) - CHECK_KEYS)
    if unknown:
        raise ConfigError(f"check {name}: unknown keys: {', '.join(unknown)}")
    if check.get("type") not in CHECK_TYPES:
        raise ConfigError(f"check {name}: type must be skill or agent")
    if not is_name(check.get("target")):
        raise ConfigError(f"check {name}: target must be a skill or agent name without a plugin prefix")
    plugin = check.get("plugin") or ""
    if plugin and not is_name(plugin):
        raise ConfigError(f"check {name}: plugin must be a full plugin name, or empty for a local one")
    if check.get("priority") not in PRIORITIES:
        raise ConfigError(f"check {name}: priority must be low, medium or high")


def validate(config):
    limit = config.get("max-concurrent-checks")
    if type(limit) is not int or limit < 1:
        raise ConfigError("max-concurrent-checks must be a positive integer")
    timeout = config.get("check-timeout")
    if type(timeout) is not int or timeout < 1:
        raise ConfigError("check-timeout must be a positive integer of minutes")
    for key in ("fixer-budget", "max-rounds"):
        value = config.get(key)
        if type(value) is not int or value < 1:
            raise ConfigError(f"{key} must be a positive integer")
    if config.get("fixer-mode") not in FIXER_MODES:
        raise ConfigError("fixer-mode must be ask or auto")
    static = config.get("static")
    if static is not None and (not isinstance(static, str) or not static.strip()):
        raise ConfigError("static must be a command string, or null for none")

    for name, check in config["checks"].items():
        validate_check(name, check)

    for name, members in config["groups"].items():
        if not is_name(name):
            raise ConfigError(f"group name '{name}': use letters, digits, '-' and '_'")
        if not isinstance(members, list) or not members:
            raise ConfigError(f"group {name}: must be a non-empty list of check names")
        for member in members:
            if member not in config["checks"]:
                raise ConfigError(f"group {name}: unknown check '{member}'")

    for name, groups in config["profiles"].items():
        if not is_name(name):
            raise ConfigError(f"profile name '{name}': use letters, digits, '-' and '_'")
        if not isinstance(groups, list) or not groups:
            raise ConfigError(f"profile {name}: must be a non-empty list of group names")
        for group in groups:
            if group not in config["groups"]:
                raise ConfigError(f"profile {name}: unknown group '{group}'")

    if config.get("profile") not in config["profiles"]:
        raise ConfigError(f"profile '{config.get('profile')}' is not defined in profiles")


def build_pool(config):
    pool = []
    seen = set()
    for group in config["profiles"][config["profile"]]:
        for name in config["groups"][group]:
            if name in seen:
                continue
            seen.add(name)
            check = config["checks"][name]
            plugin = check.get("plugin") or ""
            entry = {
                "name": name,
                "type": check["type"],
                "plugin": plugin,
                "target": check["target"],
                "priority": check["priority"],
            }
            if plugin == BUNDLED_PLUGIN and check["type"] == "agent":
                entry["instructions"] = str(PLUGIN_ROOT / "agents" / f"{check['target']}.md")
            pool.append(entry)
    return pool


def resolve(home, project_config, profile):
    default_data = read_level(DEFAULT_CONFIG_PATH, "default")
    if default_data is None:
        raise ConfigError(f"bundled config is missing: {DEFAULT_CONFIG_PATH}")

    global_path = home / CONFIG_FILENAME
    global_data = read_level(global_path, "global")

    project_data = None
    if project_config is not None:
        project_data = read_level(project_config, "project")

    upper = [global_data, project_data]
    if global_data and global_data.get("enforce"):
        upper.reverse()
    config = merge([default_data] + [data for data in upper if data is not None])
    if profile is not None:
        config["profile"] = profile
    validate(config)

    return {
        "profile": config["profile"],
        "max-concurrent-checks": config["max-concurrent-checks"],
        "check-timeout": config["check-timeout"],
        "fixer-mode": config["fixer-mode"],
        "fixer-budget": config["fixer-budget"],
        "max-rounds": config["max-rounds"],
        "static": config.get("static"),
        "checks": build_pool(config),
    }


def main():
    parser = argparse.ArgumentParser(description="Resolve the layered review-hub configuration.")
    parser.add_argument("operation", choices=["resolve"])
    parser.add_argument("--project-config", help="path of the project config file, or '-' to read it from stdin")
    parser.add_argument("--profile", help="run this profile instead of the configured one")
    arguments = parser.parse_args()

    home = Path(os.environ.get(HOME_ENV_VAR) or DEFAULT_HOME).expanduser().resolve()
    project_config = arguments.project_config
    if project_config is not None and project_config != STDIN:
        project_config = Path(project_config).expanduser().resolve()

    try:
        result = resolve(home, project_config, arguments.profile)
    except (OSError, UnicodeError, ConfigError) as error:
        parser.exit(1, f"review-hub: {error}\n")

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
