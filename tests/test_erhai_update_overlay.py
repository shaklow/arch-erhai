"""Tests for redirecting macOS in-system erhai-update to shaklow/arch-erhai."""
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tablet"))
import pack  # noqa: E402


SAMPLE_UPSTREAM_SCRIPT = """#!/usr/bin/env -i /bin/sh
set -eu
PATH=/usr/bin:/bin:/usr/sbin:/sbin
umask 022
PACKAGE=/private/var/db/erhai-update
RELEASES=https://github.com/yzddmr6/onepluspad-2pro-macos/releases/download
RELAYS='https://mirror.example/'

fail() { echo "erhai-update: $*" >&2; exit 1; }
get() { curl -q -fsSL --retry 3 --connect-timeout 15 --speed-limit 1000 --speed-time 30 "$@"; }

version=${1:-}
case $version in '' | *[!0-9.]*) fail 'usage: erhai-update VERSION [--relays]' ;; esac
case ${2:-} in '') RELAYS= ;; --relays) ;; *) fail "unknown option $2" ;; esac
[ "$(id -u)" = 0 ] || fail 'run it as root'
release=$RELEASES/v$version

proxy=
[ -z "$proxy" ] || export https_proxy="$proxy"

# The digests come from GitHub itself. What another release, or this one made anew, left goes; the rest is taken up.
sums=$(get "$release/PREBUILT-SHA256SUMS") || fail "GitHub does not bring version $version"
echo "RESOLVED=$release"
echo "SUMS=$sums"
"""


class ErhaiUpdateOverlayTests(unittest.TestCase):
    def _run_patched_script(self, version, responses):
        patched = pack.patch_erhai_update(SAMPLE_UPSTREAM_SCRIPT)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mock_bin = root / "bin"
            mock_bin.mkdir()
            (root / "responses.json").write_text(json.dumps(responses))

            fake_id = mock_bin / "id"
            fake_id.write_text("#!/bin/sh\necho 0\n")
            fake_id.chmod(0o755)

            fake_curl = mock_bin / "curl"
            fake_curl.write_text(
                f"""#!/usr/bin/env python3
import json, sys
url = sys.argv[-1]
data = json.loads(open({str(root / "responses.json")!r}).read())
if url not in data:
    sys.exit(22)
val = data[url]
if val is None:
    sys.exit(22)
sys.stdout.write(val)
"""
            )
            fake_curl.chmod(0o755)

            # Allow the test harness to inject mock id/curl while keeping jq on PATH.
            harness = patched.replace(
                "#!/usr/bin/env -i /bin/sh",
                "#!/bin/sh",
                1,
            ).replace(
                "PATH=/usr/bin:/bin:/usr/sbin:/sbin",
                f"PATH={mock_bin}:/usr/bin:/bin:/usr/sbin:/sbin",
                1,
            )
            script = root / "erhai-update"
            script.write_text(harness)
            script.chmod(0o755)
            return subprocess.run(
                ["/bin/sh", str(script), version],
                capture_output=True,
                text=True,
            )

    def test_selects_highest_published_arch_revision_and_ignores_drafts(self):
        api_url = "https://api.github.com/repos/shaklow/arch-erhai/releases?per_page=100&page=1"
        releases = [
            {
                "tag_name": "tablet-v1.3.1-9",
                "draft": True,
                "assets": [{"name": "PREBUILT-SHA256SUMS"}],
            },
            {
                "tag_name": "tablet-v1.3.1-2",
                "draft": False,
                "assets": [{"name": "PREBUILT-SHA256SUMS"}],
            },
            {
                "tag_name": "tablet-v1.3.1-10",
                "draft": False,
                "assets": [{"name": "PREBUILT-SHA256SUMS"}],
            },
            {
                "tag_name": "tablet-v1.3.1-11",
                "draft": False,
                "assets": [{"name": "SHA256SUMS"}],
            },
            {
                "tag_name": "tablet-v1.3.0-1",
                "draft": False,
                "assets": [{"name": "PREBUILT-SHA256SUMS"}],
            },
        ]
        target_sums = "https://github.com/shaklow/arch-erhai/releases/download/tablet-v1.3.1-10/PREBUILT-SHA256SUMS"
        proc = self._run_patched_script(
            "1.3.1",
            {api_url: json.dumps(releases), target_sums: "abc  installer.img\n"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(
            "RESOLVED=https://github.com/shaklow/arch-erhai/releases/download/tablet-v1.3.1-10",
            proc.stdout,
        )
        self.assertIn("SUMS=abc  installer.img", proc.stdout)

    def test_fails_cleanly_when_arch_release_is_not_published_yet(self):
        api_url = "https://api.github.com/repos/shaklow/arch-erhai/releases?per_page=100&page=1"
        releases = [
            {
                "tag_name": "tablet-v1.3.0-1",
                "draft": False,
                "assets": [{"name": "PREBUILT-SHA256SUMS"}],
            },
        ]
        proc = self._run_patched_script("1.3.1", {api_url: json.dumps(releases)})
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("not published yet", proc.stderr)

    def test_fails_cleanly_when_github_api_errors(self):
        api_url = "https://api.github.com/repos/shaklow/arch-erhai/releases?per_page=100&page=1"
        proc = self._run_patched_script("1.3.1", {api_url: None})
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("cannot check Arch Erhai releases", proc.stderr)

    def test_repack_userland_preserves_modes_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_tar = root / "userland.tar"
            archive = root / "erhai-prebuilt-userland.tar.zst"
            with tarfile.open(raw_tar, "w") as tar:
                script_bytes = SAMPLE_UPSTREAM_SCRIPT.encode("utf-8")
                info = tarfile.TarInfo(pack.ERHAI_UPDATE_MEMBER)
                info.mode = 0o755
                info.size = len(script_bytes)
                tar.addfile(info, io.BytesIO(script_bytes))

                bin_bytes = b"\xcf\xfa\xed\xfe"
                bin_info = tarfile.TarInfo("utilities/install/usr/local/bin/boot-switch")
                bin_info.mode = 0o755
                bin_info.size = len(bin_bytes)
                tar.addfile(bin_info, io.BytesIO(bin_bytes))

                sym = tarfile.TarInfo("graphics/TurnipMetal.bundle/Current")
                sym.type = tarfile.SYMTYPE
                sym.linkname = "A"
                sym.mode = 0o777
                tar.addfile(sym)

            subprocess.run(["zstd", "-q", "-f", str(raw_tar), "-o", str(archive)], check=True)
            pack.repack_userland(archive)

            out_tar = root / "out.tar"
            subprocess.run(["zstd", "-dq", "-f", str(archive), "-o", str(out_tar)], check=True)
            with tarfile.open(out_tar, "r") as tar:
                members = {m.name: m for m in tar.getmembers()}
                self.assertEqual(
                    set(members),
                    {
                        pack.ERHAI_UPDATE_MEMBER,
                        "utilities/install/usr/local/bin/boot-switch",
                        "graphics/TurnipMetal.bundle/Current",
                    },
                )
                self.assertEqual(members[pack.ERHAI_UPDATE_MEMBER].mode, 0o755)
                self.assertTrue(members["graphics/TurnipMetal.bundle/Current"].issym())
                self.assertEqual(members["graphics/TurnipMetal.bundle/Current"].linkname, "A")
                patched = tar.extractfile(members[pack.ERHAI_UPDATE_MEMBER]).read().decode("utf-8")
                self.assertIn("shaklow/arch-erhai", patched)
                self.assertNotIn("yzddmr6/onepluspad-2pro-macos", patched)


if __name__ == "__main__":
    unittest.main()
