#!/usr/bin/env python3
"""
export.py — Vendor non-standard KiCad libraries into the project.

Dry-run by default (shows what would be copied).
Pass --apply to copy files and write project-level lib tables.
"""

import re
import shutil
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

PROJECT_DIR  = Path(__file__).parent
KICAD_PREFS  = Path.home() / "Library/Preferences/kicad/9.0"
KICAD_INSTALL = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport")
LIBS_DIR     = PROJECT_DIR / "libs"

KICAD_VARS = {
    "${KICAD9_SYMBOL_DIR}":    str(KICAD_INSTALL / "symbols"),
    "${KICAD9_FOOTPRINT_DIR}": str(KICAD_INSTALL / "footprints"),
    "${KICAD9_3DMODEL_DIR}":   str(KICAD_INSTALL / "3dmodels"),
    "${KICAD9_3RD_PARTY}":     str(Path.home() / "Documents/KiCad/9.0/3rdparty"),
    "${KICAD8_3RD_PARTY}":     str(Path.home() / "Documents/KiCad/9.0/3rdparty"),
    "${KIPRJMOD}":             str(PROJECT_DIR),
}

# Symbol libs that have no backing .kicad_sym file (built-in to KiCad)
BUILTIN_SYM_LIBS = {"power"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def expand(s: str) -> Path:
    for k, v in KICAD_VARS.items():
        s = s.replace(k, v)
    return Path(s)

def is_standard(p: Path) -> bool:
    try:
        p.relative_to(KICAD_INSTALL)
        return True
    except ValueError:
        return False

def read_lib_table(path) -> dict:
    """Parse a KiCad lib table file → {name: uri_string}."""
    result = {}
    try:
        content = Path(path).read_text()
    except FileNotFoundError:
        return result
    for m in re.finditer(r'\(lib\s+\(name\s+"([^"]+)"\).*?\(uri\s+"([^"]+)"', content):
        result[m.group(1)] = m.group(2)
    return result

# ---------------------------------------------------------------------------
# Gather references from project files
# ---------------------------------------------------------------------------

def gather_symbol_libs() -> set:
    used = set()
    for sch in PROJECT_DIR.glob("*.kicad_sch"):
        for m in re.finditer(r'\(lib_id\s+"([^:"]+):[^"]*"', sch.read_text()):
            used.add(m.group(1))
    return used

def gather_footprint_refs() -> dict:
    """Return {lib_name: set_of_fp_names} for all footprints used in the project."""
    refs: dict = {}
    for sch in PROJECT_DIR.glob("*.kicad_sch"):
        for m in re.finditer(r'\(property\s+"Footprint"\s+"([^:"]+):([^"]*)"', sch.read_text()):
            refs.setdefault(m.group(1), set()).add(m.group(2))
    pcb = PROJECT_DIR / "dds3.kicad_pcb"
    if pcb.exists():
        for m in re.finditer(r'\(footprint\s+"([^:"]+):([^"]*)"', pcb.read_text()):
            refs.setdefault(m.group(1), set()).add(m.group(2))
    return refs

def gather_model_refs() -> dict:
    """Return {original_uri_string: resolved_Path} for all 3D models in PCB."""
    refs = {}
    pcb = PROJECT_DIR / "dds3.kicad_pcb"
    if not pcb.exists():
        return refs
    for m in re.finditer(r'\(model\s+"([^"]+)"', pcb.read_text()):
        orig = m.group(1)
        if orig not in refs:
            refs[orig] = expand(orig)
    return refs

# ---------------------------------------------------------------------------
# Classify into standard vs custom
# ---------------------------------------------------------------------------

global_sym = read_lib_table(KICAD_PREFS / "sym-lib-table")
global_fp  = read_lib_table(KICAD_PREFS / "fp-lib-table")

sym_libs_used = gather_symbol_libs()
fp_refs_used  = gather_footprint_refs()
model_refs    = gather_model_refs()

# Custom symbol libs: not built-in, not under KICAD_INSTALL
custom_syms = {}
for lib in sorted(sym_libs_used):
    if lib in BUILTIN_SYM_LIBS:
        continue
    uri = global_sym.get(lib)
    if uri is None:
        custom_syms[lib] = None
        continue
    resolved = expand(uri)
    if not is_standard(resolved):
        custom_syms[lib] = (uri, resolved)

# Custom footprint libs: not under KICAD_INSTALL
custom_fps = {}
for lib, fps in sorted(fp_refs_used.items()):
    uri = global_fp.get(lib)
    if uri is None:
        custom_fps[lib] = (None, None, fps)
        continue
    resolved = expand(uri)
    if not is_standard(resolved):
        custom_fps[lib] = (uri, resolved, fps)

# Custom 3D models: not under KICAD_INSTALL
custom_models = {orig: resolved for orig, resolved in model_refs.items()
                 if not is_standard(resolved)}

# ---------------------------------------------------------------------------
# Report (dry-run output)
# ---------------------------------------------------------------------------

def report():
    W = 60

    print("=" * W)
    print("SYMBOLS — non-standard")
    print("=" * W)
    if not custom_syms:
        print("  (none)")
    for lib, info in custom_syms.items():
        if info is None:
            print(f"  [NOT IN LIB TABLE] {lib}")
            continue
        uri, resolved = info
        ok = "ok" if resolved.exists() else "MISSING"
        dest_name = resolved.name
        print(f"  {lib}")
        print(f"    src : {resolved}  [{ok}]")
        print(f"    dest: libs/symbols/{dest_name}")

    print()
    print("=" * W)
    print("FOOTPRINTS — non-standard (only files used by this project)")
    print("=" * W)
    if not custom_fps:
        print("  (none)")
    for lib, (uri, resolved, fps) in custom_fps.items():
        if resolved is None:
            print(f"  [NOT IN LIB TABLE] {lib}")
            continue
        dest_pretty = f"{lib}.pretty"
        print(f"  {lib}")
        print(f"    src : {resolved}")
        print(f"    dest: libs/footprints/{dest_pretty}/")
        for fp in sorted(fps):
            src_fp = resolved / f"{fp}.kicad_mod"
            ok = "ok" if src_fp.exists() else "MISSING"
            print(f"      {fp}.kicad_mod  [{ok}]")

    print()
    print("=" * W)
    print("3D MODELS — non-standard")
    print("=" * W)
    if not custom_models:
        print("  (none)")
    for orig, resolved in custom_models.items():
        ok = "ok" if resolved.exists() else "MISSING"
        parent = resolved.parent
        dest_subdir = parent.name if parent.name.endswith(".3dshapes") else "custom.3dshapes"
        print(f"  {resolved.name}  [{ok}]")
        print(f"    src : {resolved}")
        print(f"    dest: libs/3dmodels/{dest_subdir}/{resolved.name}")
        print(f"    uri : ${{KIPRJMOD}}/libs/3dmodels/{dest_subdir}/{resolved.name}")

    print()
    if "--apply" not in sys.argv:
        print("Re-run with --apply to copy files and write project lib tables.")

# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------

def apply():
    print("-" * 60)
    print("Applying...")
    print()

    sym_entries = []
    fp_entries  = []

    # 1. Symbols
    sym_dest = LIBS_DIR / "symbols"
    sym_dest.mkdir(parents=True, exist_ok=True)

    for lib, info in custom_syms.items():
        if info is None:
            print(f"  SKIP (not in lib table): {lib}")
            continue
        uri, resolved = info
        if not resolved.exists():
            print(f"  SKIP (file missing): {resolved}")
            continue
        dest = sym_dest / resolved.name
        shutil.copy2(resolved, dest)
        print(f"  sym  copied: {resolved.name} → libs/symbols/")
        sym_entries.append(
            f'  (lib (name "{lib}")(type "KiCad")'
            f'(uri "${{KIPRJMOD}}/libs/symbols/{resolved.name}")'
            f'(options "")(descr ""))'
        )

    # 2. Footprints (only used .kicad_mod files)
    fp_root = LIBS_DIR / "footprints"
    fp_root.mkdir(parents=True, exist_ok=True)

    for lib, (uri, resolved, fps) in custom_fps.items():
        if resolved is None:
            print(f"  SKIP (not in lib table): {lib}")
            continue
        dest_pretty = fp_root / f"{lib}.pretty"
        dest_pretty.mkdir(exist_ok=True)
        copied = 0
        for fp in sorted(fps):
            src_fp = resolved / f"{fp}.kicad_mod"
            if not src_fp.exists():
                print(f"  SKIP (fp missing): {src_fp.name}")
                continue
            shutil.copy2(src_fp, dest_pretty / src_fp.name)
            copied += 1
        print(f"  fp   copied: {copied} file(s) → libs/footprints/{dest_pretty.name}/")
        fp_entries.append(
            f'  (lib (name "{lib}")(type "KiCad")'
            f'(uri "${{KIPRJMOD}}/libs/footprints/{dest_pretty.name}")'
            f'(options "")(descr ""))'
        )

    # 3. 3D models + collect PCB path replacements
    model_root = LIBS_DIR / "3dmodels"
    model_root.mkdir(parents=True, exist_ok=True)
    pcb_replacements = {}

    for orig, resolved in custom_models.items():
        if not resolved.exists():
            print(f"  SKIP (model missing): {resolved}")
            continue
        parent = resolved.parent
        dest_subdir = parent.name if parent.name.endswith(".3dshapes") else "custom.3dshapes"
        dest_dir = model_root / dest_subdir
        dest_dir.mkdir(exist_ok=True)
        shutil.copy2(resolved, dest_dir / resolved.name)
        print(f"  3dm  copied: {resolved.name} → libs/3dmodels/{dest_subdir}/")
        pcb_replacements[orig] = f"${{KIPRJMOD}}/libs/3dmodels/{dest_subdir}/{resolved.name}"

    # 4. Write project sym-lib-table
    if sym_entries:
        content = "(sym_lib_table\n  (version 7)\n" + "\n".join(sym_entries) + "\n)\n"
        (PROJECT_DIR / "sym-lib-table").write_text(content)
        print(f"\n  wrote: sym-lib-table  ({len(sym_entries)} entr{'y' if len(sym_entries)==1 else 'ies'})")

    # 5. Write project fp-lib-table
    if fp_entries:
        content = "(fp_lib_table\n  (version 7)\n" + "\n".join(fp_entries) + "\n)\n"
        (PROJECT_DIR / "fp-lib-table").write_text(content)
        print(f"  wrote: fp-lib-table   ({len(fp_entries)} entr{'y' if len(fp_entries)==1 else 'ies'})")

    # 6. Patch .kicad_pcb 3D model paths
    if pcb_replacements:
        pcb = PROJECT_DIR / "dds3.kicad_pcb"
        content = pcb.read_text()
        for old, new in pcb_replacements.items():
            content = content.replace(f'"{old}"', f'"{new}"')
        pcb.write_text(content)
        print(f"  patched: dds3.kicad_pcb  ({len(pcb_replacements)} model path(s))")

    print("\nDone. Commit libs/, sym-lib-table, fp-lib-table, and dds3.kicad_pcb.")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    report()
    if "--apply" in sys.argv:
        print()
        apply()
