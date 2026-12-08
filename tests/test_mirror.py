"""Run the production mirror step against a local fake GitHub CLI."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/mirror.yml"
FIRST_RUN_BLOCK = WORKFLOW.read_text(encoding="utf-8").split("        run: |\n", 1)[1]
lines = []
for line in FIRST_RUN_BLOCK.splitlines():
    if line and not line.startswith("          "):
        break
    lines.append(line[10:])
MIRROR_STEP = "\n".join(lines)


class MirrorTest(unittest.TestCase):
    def run_case(self, *, fail_list=False, public_tag="android-v1.2.3"):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stub = root / "gh"
            stub.write_text(r"""#!/usr/bin/env bash
set -eu
printf '%s %s\n' "${1:-}" "${2:-}" >> "$TRACE"
case "$1 ${2:-}" in
  "release list")
    if [[ "$FAIL_LIST" == 1 ]]; then echo "fake list failure" >&2; exit 42; fi
    printf '%s\n' "$PUBLIC_TAG" ;;
  api\ *) printf '%s\t%s\tfalse\n' "android-v1.2.3" "Synthetic release" ;;
  "release download") printf 'test asset\n' > dl/test-arm64.apk ;;
  "release create") ;;
  *) exit 90 ;;
esac
""", encoding="utf-8")
            stub.chmod(0o700)
            trace = root / "trace"
            env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"],
                   "TRACE": str(trace), "FAIL_LIST": str(int(fail_list)),
                   "PUBLIC_TAG": public_tag, "SRC_TOKEN": "fake",
                   "GH_TOKEN": "fake", "GITHUB_REPOSITORY": "example/mirror"}
            result = subprocess.run(["bash", "-c", MIRROR_STEP], cwd=root, env=env,
                                    text=True, capture_output=True, timeout=10)
            return result, trace.read_text().splitlines()

    def test_list_failure_aborts_before_contacting_source(self):
        result, calls = self.run_case(fail_list=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fake list failure", result.stderr)
        self.assertEqual(calls, ["release list"])

    def test_literal_existing_tag_is_not_duplicated(self):
        result, calls = self.run_case()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 2)
        self.assertNotIn("release create", calls)

    def test_similarly_named_tag_does_not_block_copy(self):
        result, calls = self.run_case(public_tag="android-v1x2x3")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("release create", calls)


if __name__ == "__main__":
    unittest.main()
