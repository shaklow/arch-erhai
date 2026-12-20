"""Verify the session switch recipe and its no-restart behavior."""
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages/erhai-session-switch"
CLI = PACKAGE / "erhai-session.sh"
APPLY = PACKAGE / "apply-switch.sh"

FAKE_SYSTEMCTL = r"""#!/bin/bash
printf '%s\n' "$*" >> "$SYSTEMCTL_LOG"
state=$(cat "$SYSTEMCTL_STATE" 2>/dev/null || echo none)
case "$1" in
  is-active)
    unit="${!#}"
    if [[ "$state" == "$unit" ]]; then exit 0; else exit 1; fi
    ;;
  stop)
    shift
    for unit in "$@"; do
      [[ "$state" == "$unit" ]] && state=none
    done
    printf '%s\n' "$state" > "$SYSTEMCTL_STATE"
    ;;
  start)
    shift
    [[ "${1:-}" == "--no-block" ]] && shift
    unit="${1:-}"
    case "$unit" in
      erhai-session-switch@*) ;;
      *) printf '%s\n' "$unit" > "$SYSTEMCTL_STATE" ;;
    esac
    ;;
  *)
    ;;
esac
exit 0
"""


class SessionSwitchRecipe(unittest.TestCase):
    def test_recipe_sources_match_checksums(self):
        lines = subprocess.check_output([
            "bash", "-ec",
            'source "$1"; for i in "${!source[@]}"; do echo "${sha256sums[i]} ${source[i]}"; done',
            "_", PACKAGE / "PKGBUILD",
        ], text=True).splitlines()
        self.assertEqual(len(lines), 7)
        for line in lines:
            digest, name = line.split()
            with self.subTest(name=name):
                self.assertEqual(
                    hashlib.sha256((PACKAGE / name).read_bytes()).hexdigest(), digest)

    def test_installed_layout_and_conflicts(self):
        recipe = (PACKAGE / "PKGBUILD").read_text()
        for fragment in (
            '"$pkgdir/usr/bin/erhai-session"',
            '"$pkgdir/usr/lib/erhai-session/apply-switch"',
            '"$pkgdir/usr/lib/systemd/system/umbriel-session.service"',
            '"$pkgdir/usr/lib/systemd/system/erhai-session-switch@.service"',
            '"$pkgdir/usr/share/licenses/$pkgname/LICENSE"',
        ):
            self.assertIn(fragment, recipe)
        unit = (PACKAGE / "umbriel-session.service").read_text()
        self.assertIn("Conflicts=denial.service getty@tty1.service", unit)
        self.assertIn("ExecStart=/usr/bin/start-umbriel", unit)
        denial = (PACKAGE / "denial-conflict.conf").read_text()
        self.assertIn("Conflicts=umbriel-session.service", denial)
        switch = (PACKAGE / "switch@.service").read_text()
        self.assertIn("ExecStart=/usr/lib/erhai-session/apply-switch %i", switch)

    def run_script(self, script, args, active):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            commands = {
                "systemctl": FAKE_SYSTEMCTL,
                "id": "#!/bin/sh\necho 0\n",
                "sleep": "#!/bin/sh\nexit 0\n",
                "journalctl": "#!/bin/sh\nexit 0\n",
            }
            for name, body in commands.items():
                path = bin_dir / name
                path.write_text(body)
                path.chmod(0o755)
            log = root / "systemctl.log"
            state = root / "state"
            state.write_text(active + "\n")
            env = os.environ.copy()
            env["PATH"] = f"{bin_dir}:{env['PATH']}"
            env["SYSTEMCTL_LOG"] = str(log)
            env["SYSTEMCTL_STATE"] = str(state)
            result = subprocess.run(
                ["bash", str(script), *args],
                capture_output=True, text=True, env=env,
            )
            calls = log.read_text().splitlines() if log.exists() else []
            return result, calls, state.read_text().strip()

    def test_temporary_same_session_does_not_touch_services(self):
        result, calls, state = self.run_script(CLI, ["-t", "denial"], "denial.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already active", result.stdout)
        self.assertEqual(state, "denial.service")
        self.assertFalse([
            call for call in calls
            if call.split()[0] in {"stop", "start", "enable", "disable"}
        ])

    def test_persistent_same_session_only_updates_default(self):
        result, calls, state = self.run_script(CLI, ["denial"], "denial.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no restart", result.stdout)
        self.assertEqual(state, "denial.service")
        self.assertIn("disable denial.service umbriel-session.service", calls)
        self.assertIn("enable denial.service", calls)
        self.assertFalse([
            call for call in calls
            if call.split()[0] in {"stop", "start"}
        ])

    def test_temporary_switch_queues_detached_helper(self):
        result, calls, state = self.run_script(CLI, ["-t", "umbriel"], "denial.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("start --no-block erhai-session-switch@umbriel-temp.service", calls)
        self.assertEqual(state, "denial.service")
        self.assertFalse([
            call for call in calls
            if call.split()[0] in {"stop", "enable", "disable"}
        ])

    def test_persistent_switch_queues_default_update(self):
        result, calls, state = self.run_script(CLI, ["umbriel"], "denial.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("start --no-block erhai-session-switch@umbriel.service", calls)
        self.assertEqual(state, "denial.service")

    def test_apply_switch_temporary_skips_enable_disable(self):
        result, calls, state = self.run_script(APPLY, ["umbriel-temp"], "denial.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state, "umbriel-session.service")
        self.assertIn("stop denial.service", calls)
        self.assertIn("stop umbriel-session.service", calls)
        self.assertIn("start umbriel-session.service", calls)
        self.assertFalse([
            call for call in calls
            if call.split()[0] in {"enable", "disable"}
        ])

    def test_apply_switch_persistent_updates_default(self):
        result, calls, state = self.run_script(APPLY, ["umbriel"], "denial.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state, "umbriel-session.service")
        self.assertIn("disable denial.service umbriel-session.service", calls)
        self.assertIn("enable umbriel-session.service", calls)
        self.assertIn("start umbriel-session.service", calls)

    def test_apply_switch_already_active_does_not_restart(self):
        result, calls, state = self.run_script(APPLY, ["umbriel-temp"], "umbriel-session.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state, "umbriel-session.service")
        self.assertNoCalls(calls, {"stop", "start", "enable", "disable"})

    def test_apply_switch_already_active_persistent_only_updates_default(self):
        result, calls, state = self.run_script(APPLY, ["umbriel"], "umbriel-session.service")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(state, "umbriel-session.service")
        self.assertIn("disable denial.service umbriel-session.service", calls)
        self.assertIn("enable umbriel-session.service", calls)
        self.assertNoCalls(calls, {"stop", "start"})

    def assertNoCalls(self, calls, forbidden):
        self.assertFalse([
            call for call in calls
            if call.split()[0] in forbidden
        ], calls)