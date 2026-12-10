"""Report one result to the manager, then finish any pending device login."""
import os
from pathlib import Path
import re
import subprocess
import tempfile


CREDENTIALS = Path(".hytale-downloader-credentials.json")
DEVICE_LINK = re.compile(
    r"https://(?:oauth\.accounts\.hytale\.com/oauth2/device/verify|accounts\.hytale\.com/device)"
    r"\?user_code=[A-Za-z0-9_-]+"
)


def probe(credentials):
    rejected = prompted = False
    command = [
        "timeout", "--kill-after=5s", os.environ.get("DOWNLOAD_TIMEOUT_SECONDS", "1800"),
        "./hytale-downloader-linux-amd64", "-skip-update-check", "-print-version",
        "-patchline", os.environ.get("PATCHLINE", "pre-release"),
        "-credentials-path", str(credentials),
    ]
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as child:
        for line in child.stdout:
            if not prompted and DEVICE_LINK.fullmatch(line.strip()):
                print(line.strip(), flush=True)
                prompted = True
            if 'oauth2: "invalid_grant"' in line:
                rejected = True
        return child.wait(), prompted, rejected


def main():
    os.umask(0o077)
    os.chdir(os.environ["HYTALE_DIR"])
    if CREDENTIALS.exists():
        status, prompted, rejected = probe(CREDENTIALS)
        if prompted:
            return
        if status == 0:
            print("ready", flush=True)
            return
        if not rejected:
            print(f"Downloader version check failed (exit {status}).", flush=True)
            return

    # Keep rejected credentials in place until the CLI saves a fresh grant.
    with tempfile.TemporaryDirectory(dir=".") as directory:
        fresh = Path(directory) / CREDENTIALS
        status, prompted, _ = probe(fresh)
        if status == 0 and fresh.is_file():
            fresh.replace(CREDENTIALS)
        if not prompted:
            print(f"Downloader did not issue a device link (exit {status}).", flush=True)


if __name__ == "__main__":
    main()
