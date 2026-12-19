"""Download the carbon-intensity traces used by fsor_example.py.

The traces were published by Wiesner et al. with "Let's Wait Awhile: How Temporal Workload
Shifting Can Reduce Carbon Emissions in the Cloud" (Middleware 2021), derived from the ENTSO-E
Transparency Platform. They are not redistributed here; this script fetches them from the
authors' repository at a fixed commit and checks each file against its SHA-256 checksum.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

COMMIT = "5e0d1553f5858337ac33ed30f6cf683cc5365116"
BASE = f"https://raw.githubusercontent.com/dos-group/lets-wait-awhile/{COMMIT}/data/"
FILES = {
    "ger_ci.csv": "bb9aa67ed4ce191d8fa0d48346c0c6c0fa8fe82f8e4c94e7cf1c8156c7fb001c",
    "fr_ci.csv": "c097e7f5c64afdfb6e168fc4ba5a920b90f84614fe7eb4e60f2daf65cdde0142",
    "gb_ci.csv": "5c771b6d31c6082343e0d9e3a3fc03d05defb6f4cdcc525a374a26ec337a86ac",
}

def main():
    out = Path(__file__).resolve().parent / "data"
    out.mkdir(exist_ok=True)
    for name, sha in FILES.items():
        path = out / name
        if not path.exists():
            print(f"Downloading {name} ...")
            urllib.request.urlretrieve(BASE + name, path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != sha:
            sys.exit(f"{name}: checksum mismatch (got {digest}). Delete the file and run again.")
        print(f"{name}: OK")

if __name__ == "__main__":
    main()
