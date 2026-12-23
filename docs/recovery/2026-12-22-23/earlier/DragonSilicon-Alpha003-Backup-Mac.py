#!/usr/bin/env python3
"""Create a private source snapshot of the CURRENT Mac workspace; never modify it."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import stat
import zipfile

EXCLUDED_DIRS = {"target", "__pycache__", ".pytest_cache", ".mypy_cache", "node_modules", ".venv", "venv", ".cache"}
EXCLUDED_FILES = {".DS_Store", ".env", "id_rsa", "id_ed25519", "credentials.json", "service-account.json", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}

def excluded(parts):
    for p in parts:
        if p in EXCLUDED_DIRS or p in EXCLUDED_FILES or p.startswith(".env.") or Path(p).suffix.lower() in EXCLUDED_SUFFIXES:
            return True
    return False

def sha256(data): return hashlib.sha256(data).hexdigest()

def main():
    parser = argparse.ArgumentParser(description="Back up the live DragonSilicon Alpha003 source tree to a ZIP and SHA256 file")
    parser.add_argument("--source", default=str(Path.home() / "DragonHub" / "DragonSilicon"))
    parser.add_argument("--output", default=str(Path.home() / "Downloads"))
    parser.add_argument("--exclude-git", action="store_true", help="Exclude .git history to reduce size; default includes it")
    args = parser.parse_args()
    src = Path(args.source).expanduser().resolve()
    dst = Path(args.output).expanduser().resolve()
    if not src.is_dir() or not (src / "Cargo.toml").is_file():
        parser.error(f"Not a DragonSilicon Rust source directory (Cargo.toml missing): {src}")
    dst.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now().astimezone()
    stem = f"DragonSilicon-Alpha003-M2-LIVE-SOURCE-{now:%Y%m%d-%H%M%S}"
    archive = dst / f"{stem}.zip"
    manifest = {"project": "DragonSilicon", "stage": "Alpha003", "backup_type": "LIVE_SOURCE_SNAPSHOT", "source": str(src), "created_at": now.isoformat(), "host": os.uname().nodename, "architecture": os.uname().machine, "included_git_history": not args.exclude_git, "excluded": "target/build caches, environment files, obvious private keys and credentials", "files": []}
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for root, dirs, files in os.walk(src, followlinks=False):
            parent = Path(root)
            rel_parent = parent.relative_to(src)
            dirs[:] = sorted(d for d in dirs if not excluded(rel_parent.parts + (d,)) and (not args.exclude_git or d != ".git"))
            for fn in sorted(files):
                p = parent / fn
                rel = p.relative_to(src)
                if excluded(rel.parts) or (args.exclude_git and ".git" in rel.parts): continue
                # Symlinks are preserved as Unix symlinks, not followed out of the project.
                if p.is_symlink():
                    target = os.readlink(p)
                    info = zipfile.ZipInfo(f"DragonSilicon/{rel.as_posix()}")
                    info.create_system = 3
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    data = target.encode("utf-8")
                    z.writestr(info, data)
                    typ = "symlink"
                elif p.is_file():
                    data = p.read_bytes()
                    z.writestr(f"DragonSilicon/{rel.as_posix()}", data)
                    typ = "file"
                else: continue
                manifest["files"].append({"path": rel.as_posix(), "type": typ, "bytes": len(data), "sha256": sha256(data)})
        z.writestr("BACKUP_MANIFEST.json", json.dumps(manifest, indent=2) + "\n")
    checksum = sha256(archive.read_bytes())
    checkfile = dst / f"{stem}.zip.sha256"
    checkfile.write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")
    print(f"Created: {archive}\nSHA256: {checksum}\nFiles: {len(manifest['files'])}\nChecksum file: {checkfile}\n")
    print("NEXT: Upload BOTH the ZIP and .sha256 file to Google Drive/DragonHub/DragonSilicon/Alpha003 Backups. Keep GitHub unchanged until tests and code are reviewed.")

if __name__ == "__main__": main()
