import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from configward import __version__, audit
from configward_convert import convert_config


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "portable"


class PublishedExampleTests(unittest.TestCase):
    @staticmethod
    def source_cli(script, *args):
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env["PYTHONUTF8"] = "1"
        return subprocess.run(
            # -S keeps the real source CLI isolated from installed site-packages.
            [sys.executable, "-S", str(ROOT / script), *map(str, args)],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=30, check=False)

    def test_first_run_from_checkout_without_installation(self):
        scan = self.source_cli("configward.py", "examples/portable", "--strict")
        self.assertEqual(scan.returncode, 0, scan.stderr)
        self.assertEqual(scan.stdout.strip(), "2 file(s) checked; 0 finding(s).")
        tools = self.source_cli("configward.py", "--tools")
        self.assertEqual(tools.returncode, 0, tools.stderr)
        for group in ("Core:", "Workflow:", "Labs:"):
            self.assertIn(group, tools.stdout)

    def test_documented_assist_request_runs_without_optional_dependencies(self):
        documentation = (ROOT / "docs" / "assist.md").read_text(encoding="utf-8")
        section = documentation.split("### Try Assist from a source checkout", 1)[1]
        code = section.split("~~~python\n", 1)[1].split("\n~~~", 1)[0]
        example = EXAMPLE / ".mcp.json"
        original = example.read_bytes()
        with tempfile.TemporaryDirectory(prefix="assist demo ") as temp:
            script = Path(temp) / "assist-demo.py"
            script.write_text(code, encoding="utf-8")
            result = self.source_cli(script)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            report = json.loads(result.stdout)
            self.assertEqual(report["tools"], ["doctor", "risk"])
            self.assertEqual(report["status"], "clear-within-scope")
            self.assertTrue(report["result"]["risk"]["coverage_complete"])
        self.assertEqual(example.read_bytes(), original)

    def test_documented_vscode_editor_review_pipeline_from_checkout(self):
        documentation = (ROOT / "examples" / "README.md").read_text(encoding="utf-8")
        section = documentation.split("## Review a synthetic VS Code editor fragment from a checkout", 1)[1]
        code = section.split("~~~python\n", 1)[1].split("\n~~~", 1)[0]
        source = EXAMPLE.parent / "vscode-review" / "editor-review-fragment.jsonc"
        inputs = (source, EXAMPLE / ".mcp.json", EXAMPLE / ".codex" / "config.toml")
        originals = {path: path.read_bytes() for path in inputs}
        scan = {"files_checked": 1, "files_read": 1, "findings": 0, "coverage_complete": True}
        expected = {
            "source": scan,
            "targets": [
                {"format": kind, "scan": scan, "assist": "clear-within-scope",
                 "risk_coverage_complete": True, "comparison": "match", "matching_servers": 2}
                for kind in ("claude", "codex")
            ],
        }
        with tempfile.TemporaryDirectory(prefix="editor review demo ") as temp:
            directory = Path(temp).resolve()
            script = directory / "editor-review-demo.py"
            script.write_text(code, encoding="utf-8")
            work = directory / "disposable"
            work.mkdir()
            # Observe cleanup of the documented recipe's private temporary
            # output paths without exposing or relying on their random names.
            with patch.dict(os.environ, {"TMPDIR": str(work), "TEMP": str(work), "TMP": str(work)}):
                result = self.source_cli(script)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(json.loads(result.stdout), expected)
            self.assertEqual(list(work.iterdir()), [])
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)
        # Keep the existing published portable pair and its first-run
        # coverage contract separate from this development-only example.
        self.assertEqual(audit(EXAMPLE), (2, []))

    def recommended_release(self, guide):
        recommendations = re.findall(
            r"\*\*Recommended GitHub pre-release: (\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?)\.\*\*",
            guide,
        )
        self.assertEqual(len(recommendations), 1)
        version = recommendations[0]
        anchor = version.replace(".", "")
        self.assertIn(
            f"**Recommended GitHub pre-release: {version}.** "
            f"[Install and verify the exact wheel](#install-the-{anchor}-github-pre-release).",
            guide,
        )
        self.assertIn(f"## Install the {version} GitHub pre-release", guide)
        return version

    def test_readme_uses_evergreen_release_links(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("[GitHub pre-releases](https://github.com/rossell93/configward/releases)", readme)
        self.assertIn("[GitHub Releases](https://github.com/rossell93/configward/releases)", readme)
        self.assertIn(
            "[current verified installation guide]"
            "(https://github.com/rossell93/configward/blob/main/docs/installation.md"
            "#versions-and-recorded-release-status)",
            readme,
        )
        self.assertNotIn("/releases/latest", readme)
        self.assertNotRegex(readme, r"\*\*Try \d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?:\*\*")
        self.assertNotIn("alpha source candidate", readme)
        self.assertIn(f"{__version__} **alpha source**", readme)
        self.assertIn("recorded 0.4.0 PyPI release", readme)

    def test_public_page_cli_quickstart_matches_recommended_release(self):
        guide = (ROOT / "docs" / "installation.md").read_text(encoding="utf-8")
        page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        version = self.recommended_release(guide)
        section = page.split("<h2>Install the optional CLI</h2>", 1)[1].split("</section>", 1)[0]
        anchor = version.replace(".", "")
        for expected in (
            f"docs/installation.md#install-the-{anchor}-github-pre-release",
            f"Install and verify the {version} GitHub pre-release wheel",
            f"reviewed v{version} checkout",
            f"/tree/v{version}/examples/portable",
            f"Expected version: {version}. Coverage: 2 files checked and read, no findings, exit 0.",
        ):
            with self.subTest(reference=expected):
                self.assertIn(expected, section)
        self.assertEqual(section.count(version), 4)
        self.assertIn('href="https://pypi.org/project/rossellforge-configward/0.4.0/">PyPI 0.4.0</a>', section)
        self.assertIn("<pre>configward --version\nconfigward examples/portable --strict --require-coverage</pre>",
                      section)

    def test_recommended_pre_release_guide_has_consistent_wheel_digest(self):
        guide = (ROOT / "docs" / "installation.md").read_text(encoding="utf-8")
        version = self.recommended_release(guide)
        section = guide.split(f"## Install the {version} GitHub pre-release", 1)[1].split("\n## ", 1)[0]
        wheel = f"rossellforge_configward-{version}-py3-none-any.whl"
        recorded = re.search(r"~~~text\n([0-9a-f]{64})\n~~~", section)
        self.assertIsNotNone(recorded)
        digests = re.findall(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", section)
        self.assertEqual(digests, [recorded.group(1)] * 3)
        self.assertEqual(section.count(wheel), 4)
        self.assertIn(f"https://github.com/rossell93/configward/releases/tag/v{version}", section)
        self.assertEqual(section.count("--no-index --no-deps --no-cache-dir"), 2)
        self.assertIn("SHA256SUMS.txt", section)
        self.assertIn(f"Expect version `{version}`", section)

    def test_documented_required_coverage_first_run(self):
        scan = self.source_cli("configward.py", "examples/portable",
                               "--strict", "--require-coverage")
        self.assertEqual(scan.returncode, 0, scan.stderr)
        self.assertEqual(scan.stdout.strip().splitlines(), [
            "2 file(s) checked; 0 finding(s).",
            "Coverage complete: 2/2 attempted file(s) read.",
        ])

    def test_documented_disposable_copy_requires_supported_path(self):
        original = (EXAMPLE / ".codex" / "config.toml").read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            scratch = Path(temp)
            misplaced = scratch / "config.toml"
            misplaced.write_bytes(original)
            legacy = self.source_cli("configward.py", scratch, "--strict", "--json")
            self.assertEqual(legacy.returncode, 0, legacy.stderr)
            self.assertEqual(json.loads(legacy.stdout)["files_checked"], 0)

            required = self.source_cli("configward.py", scratch, "--strict",
                                       "--require-coverage", "--json")
            self.assertEqual(required.returncode, 2, required.stderr)
            report = json.loads(required.stdout)
            self.assertFalse(report["coverage_complete"])
            self.assertEqual(report["coverage"], {"files_checked": 0, "files_read": 0})
            self.assertEqual(report["incomplete"], [
                {"path": ".", "reason": "no_supported_files"},
            ])
            self.assertEqual(misplaced.read_bytes(), original)

            correct = scratch / ".codex" / "config.toml"
            correct.parent.mkdir()
            misplaced.rename(correct)
            scan = self.source_cli("configward.py", scratch, "--strict",
                                   "--require-coverage")
            self.assertEqual(scan.returncode, 0, scan.stderr)
            self.assertEqual(scan.stdout.strip().splitlines(), [
                "1 file(s) checked; 0 finding(s).",
                "Coverage complete: 1/1 attempted file(s) read.",
            ])
            self.assertEqual(correct.read_bytes(), original)
        self.assertEqual((EXAMPLE / ".codex" / "config.toml").read_bytes(), original)

    def test_source_conversion_commands_preserve_example_files(self):
        claude_path = EXAMPLE / ".mcp.json"
        codex_path = EXAMPLE / ".codex" / "config.toml"
        original = (claude_path.read_bytes(), codex_path.read_bytes())
        codex = self.source_cli("configward_convert.py", "--from", "claude",
                                "--to", "codex", claude_path)
        self.assertEqual(codex.returncode, 0, codex.stderr)
        self.assertEqual(tomllib.loads(codex.stdout),
                         tomllib.loads(original[1].decode("utf-8")))
        claude = self.source_cli("configward_convert.py", "--from", "codex",
                                 "--to", "claude", codex_path)
        self.assertEqual(claude.returncode, 0, claude.stderr)
        self.assertEqual(json.loads(claude.stdout), json.loads(original[0]))
        self.assertEqual((claude_path.read_bytes(), codex_path.read_bytes()), original)

    def test_source_converter_rejects_bad_example_without_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".mcp.json"
            original = '{"mcpServers":{"demo":{"command":"demo","args":[42]}}}'
            path.write_text(original, encoding="utf-8")
            converted = self.source_cli("configward_convert.py", "--from", "claude",
                                        "--to", "codex", path)
            self.assertEqual(converted.returncode, 2)
            self.assertEqual(converted.stdout, "")
            self.assertNotIn("demo", converted.stderr)
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_source_comparer_example_match_and_drift_have_distinct_exit_codes(self):
        claude_path = EXAMPLE / ".mcp.json"
        codex_path = EXAMPLE / ".codex" / "config.toml"
        unchanged = (claude_path.read_bytes(), codex_path.read_bytes())
        cli = ("--from", "claude", "--to", "codex")
        matched = self.source_cli("configward_compare.py", *cli, claude_path, codex_path)
        self.assertEqual(matched.returncode, 0, matched.stderr)
        report = json.loads(matched.stdout)
        self.assertEqual(report["status"], "match")
        self.assertTrue(report["coverage_complete"])
        self.assertEqual(report["summary"]["matching"], 2)

        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / ".codex" / "config.toml"
            target.parent.mkdir()
            drifted = unchanged[1].replace(b"demo-server", b"changed-demo-server", 1)
            self.assertNotEqual(drifted, unchanged[1])
            target.write_bytes(drifted)
            scanned = self.source_cli("configward.py", target, "--strict")
            self.assertEqual(scanned.returncode, 0, scanned.stderr)
            difference = self.source_cli("configward_compare.py", *cli, claude_path, target)
            self.assertEqual(difference.returncode, 1, difference.stderr)
            output = json.loads(difference.stdout)
            self.assertEqual(output["status"], "drift")
            self.assertTrue(output["coverage_complete"])
            self.assertEqual(output["summary"]["matching"], 1)
            self.assertEqual(output["summary"]["different"], 1)
            self.assertEqual(
                [(row["server"], row["fields"]) for row in output["servers"]
                 if row["status"] == "different"], [("local", ["command"])])
            self.assertNotIn("changed-demo-server", difference.stdout)
            self.assertEqual(target.read_bytes(), drifted)
        self.assertEqual((claude_path.read_bytes(), codex_path.read_bytes()), unchanged)

    def test_source_comparer_incomplete_is_never_mistaken_for_match(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / ".codex" / "config.toml"
            target.parent.mkdir()
            target.write_text('[mcp_servers.local]\ncommand = "demo-server"\nenabled = false\n'
                              '[mcp_servers.remote]\nurl = "https://example.invalid/mcp"\n',
                              encoding="utf-8")
            result = self.source_cli("configward_compare.py", "--from", "claude",
                                     "--to", "codex", EXAMPLE / ".mcp.json", target)
            self.assertEqual(result.returncode, 2, result.stderr)
            output = json.loads(result.stdout)
            self.assertEqual(output["status"], "incomplete")
            self.assertIs(output["coverage_complete"], False)
            self.assertEqual(output["summary"]["unassessed"], 1)

    def test_examples_are_clean(self):
        self.assertEqual(audit(EXAMPLE), (2, []))

    def test_examples_convert_both_ways(self):
        claude = (EXAMPLE / ".mcp.json").read_text(encoding="utf-8")
        codex = (EXAMPLE / ".codex" / "config.toml").read_text(encoding="utf-8")
        self.assertEqual(tomllib.loads(convert_config(claude, "claude", "codex")),
                         tomllib.loads(codex))
        self.assertEqual(json.loads(convert_config(codex, "codex", "claude")),
                         json.loads(claude))


if __name__ == "__main__":
    unittest.main()
