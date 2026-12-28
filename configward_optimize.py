"""Local context inventory and conservative, non-destructive redundancy review."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from configward import LIMIT, MARKDOWN, SKIP, __version__
import configward_quality_gate as gate


MAX_FILES = 512
MAX_TOTAL_BYTES = 16_000_000
MAX_CANDIDATES = 10_000
MIN_PARAGRAPH_CHARS = 80
MIN_PARAGRAPH_WORDS = 12
DEFAULT_FILE_BUDGET = 16_000
DEFAULT_CORPUS_BUDGET = 64_000

FENCE = re.compile(r"^[ \t]{0,3}(\x60{3,}|~{3,})(.*)$")
STRUCTURAL = re.compile(r"^(?:#{1,6}\s|[>#|<]|[-+*]\s|\d+[.)]\s|[-=_*]{3,}\s*$)")


def _linklike(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _token_proxy(byte_count):
    # A transparent sizing heuristic, not a model-specific tokenizer.
    return (byte_count + 3) // 4


def _discover(root, errors, omissions):
    def onerror(_exc):
        errors.append("directory_access_error")

    def omit(child, reason):
        # Bound the number of new directory paths in the report independently
        # of the file review budget. Count additional encountered omissions
        # without retaining their names or descending into linked directories.
        if len(omissions) < MAX_FILES:
            omissions.append({"path": child.relative_to(root).as_posix(), "reason": reason})
        elif len(omissions) == MAX_FILES:
            omissions.append({"reason": "directory_omission_limit", "count": 1})
        else:
            omissions[-1]["count"] += 1

    for folder, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        retained = []
        for name in sorted(dirs):
            if name in SKIP:
                continue
            child = Path(folder) / name
            try:
                info = child.lstat()
            except OSError:
                errors.append("directory_access_error")
                continue
            if _linklike(info):
                omit(child, "linked_directory")
            elif not stat.S_ISDIR(info.st_mode):
                errors.append("directory_access_error")
            else:
                if name in MARKDOWN:
                    omit(child, "link_or_nonregular_file")
                retained.append(name)
        dirs[:] = retained
        for name in sorted(names):
            if name in MARKDOWN:
                yield Path(folder) / name


def _paragraphs(content, is_skill):
    """Yield exact plain-text paragraphs only, outside front matter and code.

    This is deliberately not a full Markdown parser. Entire mixed structural
    blocks are excluded, not just the individual syntax-marked lines.
    """
    lines = content.splitlines()
    start = 0
    if lines and lines[0].rstrip(" \t") == "---":
        end = next((i for i in range(1, len(lines))
                    if lines[i].rstrip(" \t") == "---"), None)
        if end is None:
            return
        start = end + 1
    elif is_skill:
        return
    fence = None
    comment_open = False
    block = []
    first = 0
    excluded = False

    def candidate():
        if excluded or not block:
            return None
        text = "\n".join(block)
        if len(text) >= MIN_PARAGRAPH_CHARS and len(text.split()) >= MIN_PARAGRAPH_WORDS:
            return first, first + len(block) - 1, text
        return None

    for number, line in enumerate(lines[start:], start + 1):
        marker = FENCE.match(line)
        if fence is not None:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            continue
        if marker and not comment_open:
            item = candidate()
            if item is not None:
                yield item
            block, excluded = [], False
            fence = marker[1]
            continue
        # A standalone HTML comment may contain blank lines and fence-like
        # text. Keep its state independently of paragraph boundaries. Do not
        # interpret comment markers in fenced code or arbitrary inline HTML.
        # Up to three spaces may precede a Markdown HTML block. A tab or
        # four spaces can start indented code, not a standalone comment.
        comment_line = comment_open or re.match(r"^ {0,3}<!--", line) is not None
        if comment_line:
            offset = 0
            while True:
                delimiter = "-->" if comment_open else "<!--"
                position = line.find(delimiter, offset)
                if position < 0:
                    break
                comment_open = not comment_open
                offset = position + len(delimiter)
        if not line.strip():
            item = candidate()
            if item is not None:
                yield item
            block, excluded = [], False
            continue
        if not block:
            first = number
        block.append(line)
        if (comment_line or line[0].isspace() or STRUCTURAL.match(line) or
                any(symbol in line for symbol in ("\x60", "<", ">", "|", "[", "]", "\\"))):
            excluded = True
    item = candidate()
    if item is not None:
        yield item


def review(path, *, file_budget=DEFAULT_FILE_BUDGET, corpus_budget=DEFAULT_CORPUS_BUDGET):
    """Return size inventory and review-only duplicate locations, never source text."""
    if file_budget <= 0 or corpus_budget <= 0:
        raise ValueError("Budgets must be positive byte counts")
    root = Path(path).absolute()
    info = root.lstat()
    if _linklike(info):
        raise ValueError("Expected a non-symlink instruction file or directory")
    discovery_errors, directory_omissions = [], []
    if stat.S_ISREG(info.st_mode):
        if root.name not in MARKDOWN:
            raise ValueError("Unsupported instruction filename")
        base, candidates = root.parent, (root,)
    elif stat.S_ISDIR(info.st_mode):
        base, candidates = root, _discover(root, discovery_errors, directory_omissions)
    else:
        raise ValueError("Expected an instruction file or directory")

    files, incomplete, findings = [], [], []
    groups = {}
    total_bytes = total_chars = total_lines = 0
    candidates_examined = discovered = 0
    duplicate_limit = False

    def warn(code, path=None):
        findings.append({"code": code, "severity": "warning", "path": path})

    for candidate in candidates:
        if discovered >= MAX_FILES:
            incomplete.append({"reason": "file_count_limit"})
            break
        discovered += 1
        rel = candidate.relative_to(base).as_posix()
        try:
            info = candidate.lstat()
            if not gate._regular(info):
                incomplete.append({"path": rel, "reason": "link_or_nonregular_file"})
                continue
            if info.st_size > LIMIT:
                incomplete.append({"path": rel, "reason": "file_size_limit"})
                continue
            # Reuse the bounded reader's opened-file identity and snapshot checks.
            raw = gate._read(candidate, LIMIT)
            if total_bytes + len(raw) > MAX_TOTAL_BYTES:
                incomplete.append({"reason": "corpus_read_limit"})
                break
            content = raw.decode("utf-8-sig")
        except (OSError, UnicodeError, gate.GateError):
            incomplete.append({"path": rel, "reason": "read_error"})
            continue

        size = len(raw)
        chars = len(content)
        lines = len(content.splitlines())
        total_bytes += size
        total_chars += chars
        total_lines += lines
        files.append({
            "path": rel, "bytes": size, "characters": chars, "lines": lines,
            "token_proxy": _token_proxy(size),
        })
        if size > file_budget:
            warn("CONTEXT_FILE_BUDGET", rel)
        if not content.strip():
            warn("CONTEXT_EMPTY", rel)
        if duplicate_limit:
            continue
        for first, last, paragraph in _paragraphs(content, candidate.name == "SKILL.md"):
            if candidates_examined >= MAX_CANDIDATES:
                duplicate_limit = True
                incomplete.append({"reason": "paragraph_candidate_limit"})
                break
            candidates_examined += 1
            data = paragraph.encode("utf-8")
            # Internal digest only; neither text nor digest is serialized.
            key = (len(data), hashlib.sha256(data).digest())
            groups.setdefault(key, []).append({
                "path": rel, "line_start": first, "line_end": last,
            })

    duplicates = []
    within_bytes = cross_bytes = 0
    for (size, _digest), locations in groups.items():
        if len(locations) < 2:
            continue
        by_file = Counter(location["path"] for location in locations)
        within = sum(count - 1 for count in by_file.values()) * size
        cross = (len(by_file) - 1) * size
        within_bytes += within
        cross_bytes += cross
        duplicates.append({
            "occurrences": locations, "normalized_paragraph_bytes": size,
            "within_file_redundant_bytes": within,
            "cross_file_repeated_bytes": cross,
            "review": "Check instruction scope and precedence before consolidating; repetition may be intentional.",
        })
    duplicates.sort(key=lambda group: (
        -(group["within_file_redundant_bytes"] + group["cross_file_repeated_bytes"]),
        group["occurrences"][0]["path"], group["occurrences"][0]["line_start"],
    ))
    if duplicates:
        warn("CONTEXT_DUPLICATE_PARAGRAPHS")
    if total_bytes > corpus_budget:
        warn("CONTEXT_CORPUS_BUDGET")
    if directory_omissions and directory_omissions[-1]["reason"] == "directory_omission_limit":
        # Show the count before retained directory details, including in
        # consumers with a bounded row display.
        incomplete.append(directory_omissions.pop())
    incomplete.extend(directory_omissions)
    if discovery_errors:
        incomplete.append({"reason": "directory_access_error", "count": len(discovery_errors)})
    if not files:
        incomplete.append({"reason": "no_readable_instruction_files"})
    files.sort(key=lambda item: (-item["bytes"], item["path"]))
    return {
        "version": __version__,
        "coverage_complete": not incomplete,
        "incomplete": incomplete,
        "budgets": {"file_bytes": file_budget, "corpus_bytes": corpus_budget},
        "summary": {
            "files_reviewed": len(files), "bytes": total_bytes,
            "characters": total_chars, "lines": total_lines,
            "token_proxy": _token_proxy(total_bytes),
            "paragraph_candidates_examined": candidates_examined,
            "duplicate_groups": len(duplicates),
            "within_file_redundant_bytes": within_bytes,
            "cross_file_repeated_bytes": cross_bytes,
            "warnings": len(findings),
        },
        "files": files, "findings": findings, "duplicate_groups": duplicates,
        "token_proxy_method": "ceil(UTF-8 file bytes / 4); rough sizing heuristic, not measured model tokens",
        "notice": "Corpus inventory is not an assembled prompt. Duplicate locations are review candidates, not safe deletions or guaranteed savings. No files modified.",
    }


def _positive(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Expected a positive byte count") from None
    if number <= 0:
        raise argparse.ArgumentTypeError("Expected a positive byte count")
    return number


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("path", nargs="?", default=".", help="Supported instruction file or directory")
    parser.add_argument("--json", action="store_true", help="Machine-readable inventory")
    parser.add_argument("--strict", action="store_true", help="Fail on review warnings")
    parser.add_argument("--file-budget", type=_positive, default=DEFAULT_FILE_BUDGET,
                        help="Warn above this byte count for one file")
    parser.add_argument("--corpus-budget", type=_positive, default=DEFAULT_CORPUS_BUDGET,
                        help="Warn above this byte count across reviewed files")
    args = parser.parse_args(argv)
    try:
        report = review(args.path, file_budget=args.file_budget, corpus_budget=args.corpus_budget)
    except (OSError, ValueError):
        parser.error("Expected an accessible supported instruction file or directory")
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        summary = report["summary"]
        print("Context inventory: " + str(summary["files_reviewed"]) + " file(s)")
        print("  " + str(summary["bytes"]) + " bytes; rough token proxy: " + str(summary["token_proxy"]))
        for item in report["files"]:
            print(str(item["bytes"]) + " bytes  " + json.dumps(item["path"]))
        for finding in report["findings"]:
            print("REVIEW " + finding["code"] + (" " + json.dumps(finding["path"]) if finding["path"] else ""))
        for index, group in enumerate(report["duplicate_groups"], 1):
            print("Duplicate paragraph group " + str(index) + " (review only):")
            for item in group["occurrences"]:
                print("  " + json.dumps(item["path"]) + ":" + str(item["line_start"]) +
                      "-" + str(item["line_end"]))
        for item in report["incomplete"]:
            detail = " " + json.dumps(item["path"]) if "path" in item else ""
            if item["reason"] == "directory_omission_limit":
                detail = " (" + str(item["count"]) + " additional directory omissions not listed)"
            print("UNASSESSED " + item["reason"] + detail)
        print(report["token_proxy_method"])
        print(report["notice"])
    if not report["coverage_complete"]:
        return 2
    return int(bool(args.strict and report["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
