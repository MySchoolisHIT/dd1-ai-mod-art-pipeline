"""Regenerate <mod-root>/modfiles.txt following Darkest Dungeon mod manifest rules.

Format: '<relative_path_forward_slash> <byte_size>' sorted lexicographically, UTF-8 without BOM, LF.
Excludes modfiles.txt itself and any starting_save path.
"""
import argparse
import os


def main():
    ap = argparse.ArgumentParser(description="Regenerate modfiles.txt for a Darkest Dungeon 1 mod.")
    ap.add_argument("--mod-root", default="./mod", help="Path to the mod root folder (default: ./mod)")
    a = ap.parse_args()

    mod_root = os.path.abspath(a.mod_root)
    if not os.path.isdir(mod_root):
        raise SystemExit(f"Mod root directory not found: {mod_root}")

    entries = []
    for root, _, files in os.walk(mod_root):
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, mod_root).replace("\\", "/")
            if rel == "modfiles.txt" or "starting_save" in rel:
                continue
            entries.append((rel, os.path.getsize(full)))

    entries.sort(key=lambda x: x[0])
    out_path = os.path.join(mod_root, "modfiles.txt")
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        for rel, sz in entries:
            fh.write(f"{rel} {sz}\n")
    print(f"Updated {out_path}: {len(entries)} entries")


if __name__ == "__main__":
    main()
