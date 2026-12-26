"""Bounded, read-only validation of Agent Skills metadata and local references."""

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import unicodedata
from urllib.parse import unquote, urlsplit

from configward import LIMIT, SECRET, SKIP, __version__


@dataclass(frozen=True)
class Rule:
    severity: str
    message: str
    action: str


RULES = {
    "SKILLS_READ": Rule("error", "Could not read the skill as UTF-8.", "Review file access and encoding."),
    "SKILLS_LIMIT": Rule("warning", "A validation limit was reached.", "Inspect the omitted portion locally; do not truncate content merely to pass validation."),
    "SKILLS_HEADER": Rule("error", "Expected opening and closing YAML front matter delimiters.", "Restore the required metadata header."),
    "SKILLS_YAML": Rule("error", "Invalid YAML front matter.", "Correct the indicated YAML syntax using a trusted editor."),
    "SKILLS_YAML_UNSUPPORTED": Rule("warning", "YAML anchors, aliases or explicit tags are outside the bounded review subset.", "Use ordinary mapping/scalar syntax or review manually with a trusted YAML validator."),
    "SKILLS_DUPLICATE_KEY": Rule("error", "Repeated YAML mapping key.", "Resolve the ambiguity manually; do not automatically discard one value."),
    "SKILLS_MAP": Rule("error", "Expected YAML metadata mapping with string keys.", "Use a mapping of named metadata fields."),
    "SKILLS_NAME": Rule("error", "Skill name does not satisfy the naming constraints.", "Use 1–64 lowercase alphanumeric or hyphen characters, without leading, trailing or consecutive hyphens."),
    "SKILLS_DIRECTORY": Rule("error", "Skill name does not match the containing directory.", "Review the intended name and directory before renaming either."),
    "SKILLS_DESCRIPTION": Rule("error", "Description must be a nonempty string of at most 1024 characters.", "Describe the task and when the agent should use the skill."),
    "SKILLS_COMPATIBILITY": Rule("error", "Compatibility must be a nonempty string of at most 500 characters.", "Describe only the relevant environment requirements."),
    "SKILLS_METADATA": Rule("error", "Metadata must map string keys to string values.", "Quote numeric-looking or boolean-looking metadata values if they are intended as text."),
    "SKILLS_QUERY_SCOPE": Rule("error", "The ConfigWard query scope must be one meaningful ASCII alphanumeric term of 2–64 characters.", "Use one specific required term, not a phrase, punctuation or a common function word."),
    "SKILLS_LICENSE": Rule("warning", "License metadata is not a nonempty string.", "Provide a license name or a reference to bundled terms."),
    "SKILLS_TOOLS": Rule("error", "Allowed-tools metadata must be a string.", "Consult the target client's supported syntax; this field is experimental."),
    "SKILLS_BROAD_TOOLS": Rule("warning", "Allowed-tools contains a broadly scoped tool token.", "Review actual client permissions and restrict scope where appropriate."),
    "SKILLS_EXTENSION_FIELD": Rule("warning", "A nonstandard top-level metadata field is present.", "Confirm that the target client supports this extension."),
    "SKILLS_EMPTY_BODY": Rule("warning", "No instruction body was found.", "Add meaningful instructions before using this skill."),
    "SKILLS_LENGTH": Rule("warning", "The skill exceeds the recommended 500-line guideline.", "Move optional detail into focused reference files."),
    "SKILLS_DUPLICATE_NAME": Rule("warning", "Another inspected skill declares the same name.", "Check whether these are intentional client-specific copies or conflicting definitions."),
    "SKILLS_REFERENCE_MISSING": Rule("warning", "A simple relative Markdown link target was not found.", "Check the intended bundled file or correct the relative link."),
    "SKILLS_REFERENCE_SCOPE": Rule("warning", "A local link points outside the supported relative-path scope.", "Review the reference and use a relative target inside the skill directory."),
    "SKILLS_REFERENCE_LINK": Rule("warning", "A reference traverses a symbolic link or reparse point.", "Review manually; the validator will not follow the link."),
    "SKILLS_REFERENCE_READ": Rule("warning", "A reference target could not be inspected.", "Check access locally; the validator only examines path metadata."),
    "SKILLS_SECRET": Rule("error", "A recognized possible credential pattern was found.", "Do not share the value. Rotate it if real and use supported secret references."),
}

STANDARD = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
MAX_HEADER_BYTES = 65536
MAX_YAML_DEPTH = 24
MAX_YAML_EVENTS = 8192
MAX_REFERENCES = 256
MAX_CANDIDATES = 64
RECOMMEND_FORMAT = "configward-skill-recommendation-v1"
# Small, fixed English/Spanish function-word list, including Skill boilerplate.
COMMON_QUERY_TERMS = frozenset(
    "a an and for in of on or the to use when with "
    "al de del el en la las los o para por un una y".split()
)
# Deliberately limited Markdown link syntax, not a CommonMark parser.
LINK = re.compile(r"\[[^\[\]\r\n]{0,512}\]\(([^()\s<>]{1,4096})\)")
FENCE = re.compile(r"^[ \t]{0,3}(\x60{3,}|~{3,})(.*)$")


class InspectionLimit(ValueError):
    def __init__(self, code, line=0):
        self.code, self.line = code, line


def _is_linklike(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _string(node):
    return node is not None and node.tag == "tag:yaml.org,2002:str"


def _nonempty(node, maximum=None):
    return (_string(node) and bool(node.value.strip()) and
            (maximum is None or len(node.value) <= maximum))


def _valid_name(value):
    return (1 <= len(value) <= 64 and value == value.lower() and
            all(ch.isalnum() or ch == "-" for ch in value) and
            not value.startswith("-") and not value.endswith("-") and "--" not in value)


def _node_line(node):
    return node.start_mark.line + 2


def _yaml_mapping(header, yaml):
    if len(header.encode("utf-8")) > MAX_HEADER_BYTES:
        raise InspectionLimit("SKILLS_LIMIT")
    depth = 0
    # Inspect the event stream before composing nodes. No constructors run,
    # and aliases cannot cause expansion or cyclic references.
    for count, event in enumerate(yaml.parse(header, Loader=yaml.SafeLoader), 1):
        line = getattr(getattr(event, "start_mark", None), "line", -1) + 2
        if count > MAX_YAML_EVENTS:
            raise InspectionLimit("SKILLS_LIMIT", line)
        if isinstance(event, yaml.events.AliasEvent) or getattr(event, "anchor", None) or getattr(event, "tag", None):
            raise InspectionLimit("SKILLS_YAML_UNSUPPORTED", line)
        if isinstance(event, (yaml.events.MappingStartEvent, yaml.events.SequenceStartEvent)):
            depth += 1
            if depth > MAX_YAML_DEPTH:
                raise InspectionLimit("SKILLS_LIMIT", line)
        elif isinstance(event, (yaml.events.MappingEndEvent, yaml.events.SequenceEndEvent)):
            depth -= 1
    root = yaml.compose(header, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.nodes.MappingNode):
        raise InspectionLimit("SKILLS_MAP", _node_line(root) if root is not None else 2)
    stack = [root]
    while stack:
        node = stack.pop()
        if isinstance(node, yaml.nodes.MappingNode):
            keys = set()
            for key, value in node.value:
                if not isinstance(key, yaml.nodes.ScalarNode) or not _string(key):
                    raise InspectionLimit("SKILLS_MAP", _node_line(key))
                if key.value in keys:
                    raise InspectionLimit("SKILLS_DUPLICATE_KEY", _node_line(key))
                keys.add(key.value)
                stack.append(value)
        elif isinstance(node, yaml.nodes.SequenceNode):
            stack.extend(node.value)
    return {key.value: value for key, value in root.value}


def _reference_code(directory, target):
    # External links are not fetched. Only simple local paths are inspected.
    if target.startswith("#"):
        return None
    if "\\" in target or re.match(r"^[A-Za-z]:", target):
        return "SKILLS_REFERENCE_SCOPE"
    try:
        parts = urlsplit(target)
    except ValueError:
        return "SKILLS_REFERENCE_SCOPE"
    if parts.scheme and parts.scheme.lower() != "file":
        return None
    if parts.scheme or parts.netloc or target.startswith("/"):
        return "SKILLS_REFERENCE_SCOPE"
    if not parts.path:
        return None
    try:
        decoded = unquote(parts.path, errors="strict")
    except UnicodeError:
        return "SKILLS_REFERENCE_SCOPE"
    path = PurePosixPath(decoded)
    if (path.is_absolute() or ".." in path.parts or "\\" in decoded or ":" in decoded or
            any(ord(char) < 32 or ord(char) == 127 for char in decoded) or
            any(component.endswith((" ", ".")) for component in path.parts)):
        return "SKILLS_REFERENCE_SCOPE"
    current = directory
    try:
        for component in path.parts:
            current = current / component
            if _is_linklike(current):
                return "SKILLS_REFERENCE_LINK"
    except (FileNotFoundError, NotADirectoryError):
        return "SKILLS_REFERENCE_MISSING"
    except OSError:
        return "SKILLS_REFERENCE_READ"
    return None


def _inspect_skill(path, rel, yaml, *, metadata=None):
    findings = []
    complete = True
    name = None
    reference_count = 0

    def add(code, line=0):
        findings.append({"path": rel, "code": code, "line": line, **asdict(RULES[code])})

    try:
        if _is_linklike(path) or not stat.S_ISREG(path.lstat().st_mode):
            add("SKILLS_READ")
            return findings, False, None, 0
        with path.open("rb") as handle:
            data = handle.read(LIMIT + 1)
        if len(data) > LIMIT:
            add("SKILLS_LIMIT")
            return findings, False, None, 0
        content = data.decode("utf-8-sig")
    except (OSError, UnicodeError):
        add("SKILLS_READ")
        return findings, False, None, 0

    lines = content.splitlines()
    for line, value in enumerate(lines, 1):
        if SECRET.search(value):
            add("SKILLS_SECRET", line)
    if len(lines) > 500:
        add("SKILLS_LENGTH")
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip(" \t") == "---"), None)
    if not lines or lines[0].rstrip(" \t") != "---" or end is None:
        add("SKILLS_HEADER", 1)
        return findings, False, None, 0
    try:
        fields = _yaml_mapping("\n".join(lines[1:end]), yaml)
    except InspectionLimit as exc:
        add(exc.code, exc.line)
        return findings, False, None, 0
    except (yaml.YAMLError, RecursionError, UnicodeError) as exc:
        mark = getattr(exc, "problem_mark", None)
        add("SKILLS_YAML", mark.line + 2 if mark is not None else 2)
        return findings, False, None, 0

    node = fields.get("name")
    if not _nonempty(node, 64) or not _valid_name(node.value):
        add("SKILLS_NAME", _node_line(node) if node is not None else 2)
    else:
        name = node.value
        if name != path.parent.name:
            add("SKILLS_DIRECTORY", _node_line(node))
    node = fields.get("description")
    if not _nonempty(node, 1024):
        add("SKILLS_DESCRIPTION", _node_line(node) if node is not None else 2)
    elif metadata is not None:
        metadata.update(description=node.value, bytes=len(data))
    for field, maximum, code in (
        ("compatibility", 500, "SKILLS_COMPATIBILITY"),
        ("license", None, "SKILLS_LICENSE"),
        ("allowed-tools", None, "SKILLS_TOOLS"),
    ):
        node = fields.get(field)
        if node is not None and not _nonempty(node, maximum):
            add(code, _node_line(node))
    metadata_node = fields.get("metadata")
    if metadata_node is not None:
        if (not isinstance(metadata_node, yaml.nodes.MappingNode) or
                any(not _string(key) or not _string(value) for key, value in metadata_node.value)):
            add("SKILLS_METADATA", _node_line(metadata_node))
        else:
            scope = next((value for key, value in metadata_node.value
                          if key.value == "configward-required-query-term"), None)
            if scope is not None:
                if (not re.fullmatch(r"[A-Za-z0-9]{2,64}", scope.value) or
                        scope.value.lower() in COMMON_QUERY_TERMS):
                    add("SKILLS_QUERY_SCOPE", _node_line(scope))
                elif metadata is not None:
                    metadata["required_query_term"] = scope.value.lower()
    tools = fields.get("allowed-tools")
    if _string(tools) and set(tools.value.split()) & {"*", "Bash", "Bash(*)", "Shell", "Shell(*)"}:
        add("SKILLS_BROAD_TOOLS", _node_line(tools))
    for key, value in fields.items():
        if key not in STANDARD:
            add("SKILLS_EXTENSION_FIELD", _node_line(value))

    body = lines[end + 1:]
    if not any(line.strip() for line in body):
        add("SKILLS_EMPTY_BODY", end + 1)
    fence = None
    for line_number, line in enumerate(body, end + 2):
        match = FENCE.match(line)
        if match:
            marker, tail = match.groups()
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence) and not tail.strip():
                fence = None
            continue
        if fence or "\x60" in line or line.startswith(("    ", "\t")):
            continue
        for match in LINK.finditer(line):
            if reference_count >= MAX_REFERENCES:
                add("SKILLS_LIMIT", line_number)
                return findings, False, name, reference_count
            reference_count += 1
            code = _reference_code(path.parent, match.group(1))
            if code:
                add(code, line_number)
                if code in {"SKILLS_REFERENCE_LINK", "SKILLS_REFERENCE_READ", "SKILLS_REFERENCE_SCOPE"}:
                    complete = False
    return findings, complete, name, reference_count


def review(path):
    """Review metadata and simple links. Never read or execute linked content."""
    try:
        import yaml
    except ImportError:
        raise RuntimeError("Install the optional skills extra: python -m pip install 'rossellforge-configward[skills]'") from None
    root = Path(path).absolute()
    if _is_linklike(root):
        raise ValueError("Expected a non-symlink skill file or directory")
    skipped = []
    if root.is_file():
        if root.name != "SKILL.md":
            raise ValueError("Expected SKILL.md")
        base, candidates = root.parent, (root,)
    elif root.is_dir():
        base = root

        def walk():
            def error(exc):
                # Do not expose the OS exception or absolute path.
                skipped.append("directory_access_error")

            for folder, dirs, names in os.walk(root, followlinks=False, onerror=error):
                retained = []
                for item in sorted(dirs):
                    if item in SKIP:
                        continue
                    try:
                        if not _is_linklike(Path(folder) / item):
                            retained.append(item)
                    except OSError:
                        skipped.append("directory_access_error")
                dirs[:] = retained
                if "SKILL.md" in names:
                    yield Path(folder) / "SKILL.md"

        candidates = walk()
    else:
        raise ValueError("Expected SKILL.md or directory")
    findings = []
    named = {}
    checked = complete_count = references = 0
    for candidate in candidates:
        rel = candidate.relative_to(base).as_posix()
        items, complete, name, count = _inspect_skill(candidate, rel, yaml)
        checked += 1
        complete_count += int(complete)
        references += count
        findings.extend(items)
        if name is not None:
            named.setdefault(name, []).append(rel)
    for duplicates in named.values():
        if len(duplicates) > 1:
            for rel in duplicates:
                findings.append({"path": rel, "code": "SKILLS_DUPLICATE_NAME", "line": 0,
                                 **asdict(RULES["SKILLS_DUPLICATE_NAME"])})
    return {
        "version": __version__,
        "skills_checked": checked,
        "skills_fully_reviewed": complete_count,
        "simple_links_examined": references,
        "coverage_complete": checked > 0 and complete_count == checked and not skipped,
        "discovery_errors": len(skipped),
        "summary": {level: sum(f["severity"] == level for f in findings) for level in ("error", "warning")},
        "findings": findings,
        "notice": "Bounded metadata and simple-link review only. Absence of findings does not establish safety or client compatibility.",
    }


def _query_terms(value):
    folded = unicodedata.normalize("NFC", unicodedata.normalize("NFC", value).casefold())
    # Keep standalone C-family language spellings distinct from the letter C.
    return set(re.findall(r"(?<![^\W_])c(?:\+\+|#)(?!(?:[^\W_]|[+#]))|[^\W_]+", folded))


def _candidate_path(root, value):
    if (not isinstance(value, str) or not value or len(value) > 512
            or "\\" in value or ":" in value or SECRET.search(value)
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError("Invalid candidate path.")
    relative = PurePosixPath(value)
    if (relative.is_absolute() or relative.as_posix() != value
            or ".." in relative.parts or relative.name != "SKILL.md"
            or len(relative.parts) < 2
            or any(part.endswith((" ", ".")) for part in relative.parts)):
        raise ValueError("Use a relative candidate path inside the selected root.")
    path = root
    for part in relative.parts:
        path = path / part
        if _is_linklike(path):
            raise ValueError("Linked candidates are not supported.")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Candidate must be a regular, nonlinked file.")
    return path


def recommend(root, candidates, query, *, limit=3, byte_budget=16000):
    """Propose a bounded set from explicitly chosen local skill files."""
    if (not isinstance(query, str) or len(query.encode("utf-8")) > 1024
            or SECRET.search(query) or not _query_terms(query)):
        raise ValueError("Select a nonsecret query containing words or numbers.")
    if (type(limit) is not int or not 1 <= limit <= MAX_CANDIDATES
            or type(byte_budget) is not int or not 1 <= byte_budget <= LIMIT):
        raise ValueError("Invalid recommendation limit or byte budget.")
    if (not isinstance(candidates, (list, tuple)) or not 1 <= len(candidates) <= MAX_CANDIDATES
            or any(not isinstance(value, str) for value in candidates)
            or len(set(candidates)) != len(candidates)):
        raise ValueError("Select one to 64 distinct candidate paths.")
    root = Path(root).absolute()
    if _is_linklike(root) or not root.is_dir():
        raise ValueError("Select an accessible, nonlinked directory.")
    paths = [(rel, _candidate_path(root, rel)) for rel in sorted(candidates)]
    try:
        import yaml
    except ImportError:
        raise RuntimeError("Install the optional skills extra in a reviewed environment.") from None
    terms = _query_terms(query) - COMMON_QUERY_TERMS
    rows, names, matches, name_matches = {}, {}, {}, {}
    for rel, path in paths:
        meta = {}
        findings, complete, name, _ = _inspect_skill(path, rel, yaml, metadata=meta)
        codes = sorted({item["code"] for item in findings})
        row = {"path": rel, "bytes": None, "matched_terms": 0,
               "findings": codes, "decision": "review-required"}
        rows[rel] = row
        if name is not None:
            names.setdefault(name, []).append(rel)
        if complete and not codes and name is not None and meta:
            name_matches[rel] = terms & _query_terms(name)
            matches[rel] = name_matches[rel] | (terms & _query_terms(meta["description"]))
            row.update(bytes=meta["bytes"], matched_terms=len(matches[rel]),
                       decision="candidate" if matches[rel] else "no-query-match")
            required = meta.get("required_query_term")
            if required is not None and required not in terms:
                row["decision"] = "scope-mismatch"
    for paths_with_name in names.values():
        if len(paths_with_name) > 1:
            for rel in paths_with_name:
                rows[rel]["decision"] = "duplicate-name-review"
                rows[rel]["findings"] = sorted(set(rows[rel]["findings"]) | {"SKILLS_DUPLICATE_NAME"})
    pending = {rel for rel, row in rows.items() if row["decision"] == "candidate"}
    selected, uncovered, remaining = [], set(terms), byte_budget
    while pending and len(selected) < limit:
        eligible = [rel for rel in pending if rows[rel]["bytes"] <= remaining and matches[rel] & uncovered]
        if not eligible:
            break
        rel = min(eligible, key=lambda rel: (-len(matches[rel] & uncovered),
                  -len(name_matches[rel] & uncovered), rows[rel]["bytes"], rel))
        selected.append(rel)
        pending.remove(rel)
        uncovered.difference_update(matches[rel])
        remaining -= rows[rel]["bytes"]
        rows[rel]["decision"] = "selected"
    for rel in pending:
        rows[rel]["decision"] = ("no-new-query-terms" if not matches[rel] & uncovered
                                 else "selection-limit" if len(selected) == limit
                                 else "byte-budget")
    return {
        "format": RECOMMEND_FORMAT,
        "status": "proposed" if selected else "no-selection",
        "selected": selected, "candidates": list(rows.values()),
        "byte_budget": byte_budget, "selected_bytes": byte_budget - remaining,
        "selection_limit": limit, "distinct_query_terms": len(terms),
        "covered_query_terms": len(terms) - len(uncovered),
        "notice": ("Lexical metadata overlap only, not semantic quality, compatibility or safety. "
                   "Bytes count selected SKILL.md files, not referenced resources or provider tokens. "
                   "No skill is installed, loaded or executed; review permissions and instructions locally."),
    }


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("path", nargs="?", help="SKILL.md or directory (default: current directory)")
    parser.add_argument("--json", action="store_true", help="Machine-readable findings")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings as well as errors")
    parser.add_argument("--list-rules", action="store_true", help="List validation and review rules")
    parser.add_argument("--recommend", metavar="QUERY", help="Propose relevant explicitly selected skills as JSON")
    parser.add_argument("--candidate", action="append", default=[], metavar="RELATIVE_SKILL_MD")
    parser.add_argument("--max-selected", type=int, help="Maximum selected skills (default 3)")
    parser.add_argument("--byte-budget", type=int, help="Maximum selected SKILL.md bytes (default 16000)")
    args = parser.parse_args(argv)
    if args.recommend is not None:
        if args.path is None or args.strict or args.list_rules:
            parser.error("--recommend requires an explicit root and cannot be combined with --strict or --list-rules")
        try:
            result = recommend(args.path, args.candidate, args.recommend,
                               limit=3 if args.max_selected is None else args.max_selected,
                               byte_budget=16000 if args.byte_budget is None else args.byte_budget)
        except (RuntimeError, ValueError, OSError, UnicodeError):
            parser.error("Invalid recommendation inputs or missing skills dependency; review local files and options")
        print(json.dumps(result, indent=2))
        return 0
    if args.candidate or args.max_selected is not None or args.byte_budget is not None:
        parser.error("Selection options require --recommend")
    if args.list_rules:
        if args.path is not None or args.strict:
            parser.error("--list-rules cannot be combined with a path or --strict")
        entries = [{"code": key, **asdict(rule)} for key, rule in sorted(RULES.items())]
        if args.json:
            print(json.dumps({"rules": entries}, indent=2))
        else:
            for rule in entries:
                print(rule["severity"].upper() + " " + rule["code"] + ": " + rule["message"])
                print("  Review: " + rule["action"])
        return 0
    try:
        report = review(args.path or ".")
    except RuntimeError as exc:
        parser.error(str(exc))
    except (OSError, ValueError):
        parser.error("Expected an accessible SKILL.md or directory")
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for f in report["findings"]:
            print(f["severity"].upper() + " " + f["code"] + " " + json.dumps(f["path"]) +
                  ":" + str(f["line"]) + ": " + f["message"])
            print("  Review: " + f["action"])
        print(str(report["skills_fully_reviewed"]) + "/" + str(report["skills_checked"]) + " skill(s) reviewed.")
        if not report["coverage_complete"]:
            print("Review incomplete: some inputs could not be assessed or no skills were found.")
        print(report["notice"])
    if not report["coverage_complete"]:
        return 2
    return int(bool(report["summary"]["error"] or (args.strict and report["summary"]["warning"])))


if __name__ == "__main__":
    raise SystemExit(main())
