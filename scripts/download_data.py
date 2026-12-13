"""Download and verify the Port Hueneme UF field dataset (Zenodo mirror of the Dryad deposit).

Usage:
    python scripts/download_data.py            # download (if missing) and verify
    python scripts/download_data.py --verify   # verify only

Source: Cohen, Y., Zhou, Y., Khan, B., Gu, H. "UF pre-treatment of seawater RO feedwater - performance
data", https://doi.org/10.5068/D1310B, CC0 1.0. Deposited on Dryad (version 8) and mirrored on Zenodo
(record 4630769). Dryad's API now requires a token for downloads, so the archive is fetched from Zenodo
and checked against both the MD5 Zenodo publishes and the SHA-256 Dryad publishes for the same file.
"""
import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
ARCHIVE = {
    "name": "data_in_UF-RO_system.rar",
    "url": "https://zenodo.org/api/records/4630769/files/data_in_UF-RO_system.rar/content",
    "sha256": "d71e75ac5f9bd5bbb706b75a16350fcbb48180b8d1ed2df6c2413873c48fc28d",  # Dryad
    "md5": "317ba90d029d86fd7d69208c53b3c4d6",  # Zenodo
    "size": 356136879,
}


def digest(path, algo, chunk=1 << 20):
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def download(url, dest, expected_size):
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "uf-trust-downloader/0.1"})
    with urllib.request.urlopen(req) as resp, open(tmp, "wb") as out:
        total = int(resp.headers.get("Content-Length") or expected_size)
        done = 0
        while block := resp.read(1 << 20):
            out.write(block)
            done += len(block)
            print(f"\r  {done / 1e6:7.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    tmp.replace(dest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    dest = RAW / ARCHIVE["name"]
    if not dest.exists() and not args.verify:
        print(f"Downloading {ARCHIVE['name']} ({ARCHIVE['size'] / 1e6:.0f} MB) from Zenodo")
        download(ARCHIVE["url"], dest, ARCHIVE["size"])
    if not dest.exists():
        sys.exit(f"{dest} missing")
    ok = True
    for algo in ("sha256", "md5"):
        value = digest(dest, algo)
        match = value == ARCHIVE[algo]
        ok &= match
        print(f"{dest.name}: {algo} {'OK' if match else 'MISMATCH ' + value}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
