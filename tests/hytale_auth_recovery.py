"""Exercise the management entry point with a simulated downloader and systemd."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
LINK = "https://oauth.accounts.hytale.com/oauth2/device/verify?user_code=example"


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.creds = self.root / ".hytale-downloader-credentials.json"
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                        HYTALE_DIR=str(self.root), SERVICE_NAME="game",
                        START_STABLE_SECONDS="1", DOWNLOAD_TIMEOUT_SECONDS="5")
        self.script("systemctl", 'echo "$*" >> "$HYTALE_DIR/systemctl.log"\n[[ $1 != is-failed ]]')
        self.script("sudo", 'shift; case "$1" in systemctl|test) exec "$@" ;; apt-get) exit 0 ;; *) exit 99 ;; esac')
        self.script("dpkg", "echo amd64")
        self.script("apt-get", "exit 99")
        self.env["AMD64_SOURCES_FILE"] = str(self.root / "dpkg")
        self.env["BACKUP_DIR"] = str(self.root / "backups")
        # Preserve the isolated command PATH when the wrapper asks for a login shell.
        self.script("bash", 'if [[ $1 == -lc ]]; then shift; exec /bin/bash -c "$@"; fi; exec /bin/bash "$@"')
        # A successful install stands in for the archive extraction sequence.
        self.script("bundled-updater", 'echo install >> "$HYTALE_DIR/installed"')
        self.env["HYTALE_REPO_DOWNLOADER_SCRIPT"] = str(self.root / "bundled-updater")
        self.env["HYTALE_UPDATE_COMMAND"] = f"{self.root}/bundled-updater update"
        self.env["HYTALE_CHECK_UPDATE_COMMAND"] = f"{self.root}/bundled-updater check-update"
        self.script("hytale-downloader-linux-amd64", '''
echo "$*" >> calls
if [[ " $* " != *" -print-version "* ]]; then exit 7; fi
creds=.hytale-downloader-credentials.json
while (($#)); do
  if [[ $1 == -credentials-path ]]; then creds=$2; shift; fi
  shift
done
if [[ -f fail-network ]]; then echo "network timeout" >&2; exit 1; fi
if [[ -f "$creds" && $(cat "$creds") == rejected ]]; then
  echo 'error fetching manifest: oauth2: "invalid_grant"' >&2; exit 1
fi
if [[ ! -s "$creds" ]]; then
  echo 'Please visit the following URL to authenticate:'
  echo 'LINK'
  while [[ ! -f approved ]]; do sleep 0.05; done
  echo valid > "$creds"
fi
echo "1.2.3"
'''.replace("LINK", LINK))

    def script(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o755)

    def manage(self, action="update", **env):
        return subprocess.run([DEPLOY / "hytale-manage.sh", action], cwd=self.root,
                              env=self.env | env, capture_output=True, text=True, timeout=8)

    def test_recovery(self):
        for stored in ("rejected", None):
            with self.subTest(stored=stored):
                self.creds.unlink(missing_ok=True)
                if stored:
                    self.creds.write_text(stored)
                result = self.manage()
                self.assertEqual(result.returncode, 0, result)
                self.assertIn(LINK, result.stdout)
                busy = self.manage()
                self.assertIn("in progress", busy.stdout)
                self.assertIn("in progress", self.manage("check-update").stdout)
                self.assertFalse((self.root / "systemctl.log").exists())
                self.assertEqual((self.root / "calls").read_text().count("-print-version"),
                                 2 if stored else 1)
                (self.root / "approved").touch()
                for _ in range(100):
                    if self.creds.exists() and self.creds.read_text().strip() == "valid":
                        break
                    time.sleep(0.03)
                self.assertEqual(self.creds.read_text().strip(), "valid")
                self.assertFalse((self.root / "systemctl.log").exists())
                # The next invocation can reach the ordinary stop/update path.
                for _ in range(100):
                    again = self.manage()
                    if (self.root / "systemctl.log").exists():
                        break
                    time.sleep(0.03)
                self.assertIn("stop game", (self.root / "systemctl.log").read_text(), again)
                self.assertEqual(again.returncode, 0, again)
                self.assertEqual((self.root / "installed").read_text(), "install\n")
                for filename in ("approved", "systemctl.log", "calls", "installed"):
                    (self.root / filename).unlink()

    def test_expired_link_allows_retry(self):
        self.assertIn(LINK, self.manage(DOWNLOAD_TIMEOUT_SECONDS="1").stdout)
        time.sleep(1.5)
        self.assertIn(LINK, self.manage().stdout)
        (self.root / "approved").touch()
        self.assertFalse((self.root / "systemctl.log").exists())
        for _ in range(100):
            if self.creds.is_file():
                break
            time.sleep(0.03)
        self.assertTrue(self.creds.is_file())

    def test_immediate_approval_only_authorizes(self):
        (self.root / "approved").touch()
        result = self.manage()
        self.assertEqual(result.returncode, 0, result)
        self.assertIn(LINK, result.stdout)
        self.assertFalse((self.root / "systemctl.log").exists())
        self.assertFalse((self.root / "installed").exists())

    def test_unrelated_error(self):
        self.creds.write_text("original")
        (self.root / "fail-network").touch()
        result = self.manage()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("version check failed", result.stdout)
        self.assertNotIn(LINK, result.stdout)
        self.assertFalse((self.root / "systemctl.log").exists())
        self.assertEqual(self.creds.read_text(), "original")

    def test_custom_update(self):
        result = self.manage(HYTALE_UPDATE_COMMAND="echo custom-update")
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("custom-update", result.stdout)
        self.assertFalse((self.root / "calls").exists())


if __name__ == "__main__":
    unittest.main()
