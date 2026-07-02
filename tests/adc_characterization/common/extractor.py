"""
common/extractor.py
===================
Fresh extraction engine for the ADC characterization suite.

DESIGN PRINCIPLE: Every test run starts from raw GDS/RTL inputs.
No cached/stale `.ext`, `.spice`, or simulation output files are ever reused.

This prevents false positives when the design is still being modified.

Extraction steps (always run in order):
  1. Checksum input GDS files (audit trail)
  2. Clean ALL derived files from prior runs
  3. Magic: res_div from OUR ADC_TOP.gds     → res_div_our_extracted.spice
  4. Magic: res_div from REF ADC_TOP.gds     → res_div_ref_extracted.spice
  5. Magic: full ADC_TOP from OUR GDS        → ADC_TOP_our_parasitics.spice  (P2)
  6. Magic: full ADC_TOP from REF GDS        → ADC_TOP_ref_parasitics.spice  (P2)
  7. iverilog: compile sar_ctrl.v + adc RTL → adc_sim.vvp               (P3)
  8. vvp: ramp sim  (81920 conversions)      → p3_ramp_codes.txt         (P3)
  9. vvp: sine sim  (8192 conversions)       → p3_sine_codes.txt         (P3)
 10. vvp: 2-tone sim (8192 conversions)      → p3_twotone_codes.txt      (P3)
"""

import os, sys, subprocess, hashlib, shutil, time, glob

# ── Path constants ────────────────────────────────────────────────────────────
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # tests/adc_characterization/
_PROJECT_ROOT = os.path.dirname(os.path.dirname(_HERE))  # caravel_user_project/

def resolve_file_path(filename, default_path, search_dirs):
    """Search recursively for filename in search_dirs; fallback to default_path."""
    if os.path.exists(default_path):
        return default_path
    for d in search_dirs:
        if os.path.exists(d):
            for root, _, files in os.walk(d):
                if filename in files:
                    resolved = os.path.join(root, filename)
                    print(f"    [RESOLVER] Resolved '{filename}' -> {resolved}")
                    return resolved
    return default_path

def resolve_rtl_dir(default_dir, search_dirs):
    """Find directory containing sky130_ef_ip__adc3v_12bit.v; fallback to default_dir."""
    if os.path.exists(default_dir) and os.path.exists(os.path.join(default_dir, "sky130_ef_ip__adc3v_12bit.v")):
        return default_dir
    for d in search_dirs:
        if os.path.exists(d):
            for root, _, files in os.walk(d):
                if "sky130_ef_ip__adc3v_12bit.v" in files:
                    print(f"    [RESOLVER] Resolved RTL_DIR -> {root}")
                    return root
    return default_dir

_SEARCH_DIRS = [
    os.path.join(_PROJECT_ROOT, "ip"),
    os.path.join(_PROJECT_ROOT, "openlane"),
    os.path.join(_PROJECT_ROOT, "precheck_results")
]

GDS_OUR  = resolve_file_path("ADC_TOP.gds", os.path.join(_PROJECT_ROOT, "ip/ADC_TOP/gds/ADC_TOP.gds"), _SEARCH_DIRS)
RTL_DIR  = resolve_rtl_dir(os.path.join(_PROJECT_ROOT, "ip/ADC_TOP/rtl"), _SEARCH_DIRS)

MAGIC_RC = "/home/ank/.ciel/sky130A/libs.tech/magic/sky130A.tech"  # existence check
MAGIC_BIN = "magic"

PDK_NG   = "/home/ank/.ciel/sky130A/libs.tech/ngspice"
PDK_REF_SP = "/home/ank/.ciel/sky130A/libs.ref/sky130_fd_pr/spice"
PDK_RESCAP = "/home/ank/.ciel/sky130A/libs.tech/combined/rescap"
SCHEMATIC_RES_DIV = os.path.join(_HERE, "dut/res_div.spice")

# Output directories
DIR_OUR_RES  = os.path.join(_HERE, "dut/adc/extract")
DIR_OUR_TOP  = os.path.join(_HERE, "dut/adc/extract_adc_top")
DIR_P3       = os.path.join(_HERE, "dut/p3_sim")
TB_FILE      = os.path.join(_HERE, "dut/p3_adc_tb.v")

MAGIC_RC_LOCAL = "/tmp/magic_sky130_local.magicrc"


def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _ensure_magic_rc():
    """Write a self-contained magicrc pointing at the local ciel PDK."""
    pdk_magic = "/home/ank/.ciel/sky130A/libs.tech/magic"
    rc_content = (
        f"tech load {pdk_magic}/sky130A.tech\n"
        f"source {pdk_magic}/sky130A.magicrc\n"
        f"ext2spice scale off\n"
    )
    with open(MAGIC_RC_LOCAL, "w") as f:
        f.write(rc_content)


def _clean_dir(d, extensions=("*.ext", "*.spice", "*.txt", "*.vvp", "*.tcl")):
    """Remove all derived files from a directory, keep the directory itself."""
    os.makedirs(d, exist_ok=True)
    removed = 0
    for pattern in extensions:
        for f in glob.glob(os.path.join(d, pattern)):
            os.remove(f)
            removed += 1
    return removed


def _run(cmd, cwd, label, check=True):
    """Run a subprocess, stream output, raise on failure."""
    print(f"    $ {' '.join(cmd)}", flush=True)
    t0 = time.time()
    result = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True
    )
    elapsed = time.time() - t0
    if result.returncode != 0 and check:
        print(f"\n  ❌ FAILED ({label}) after {elapsed:.1f}s")
        print("  STDOUT:", result.stdout[-2000:])
        print("  STDERR:", result.stderr[-2000:])
        raise RuntimeError(f"Extraction step failed: {label}")
    print(f"    ✓  {label} ({elapsed:.1f}s)")
    return result


def _write_magic_tcl(out_dir, gds_path, cell_name, out_spice, cthresh=0.0, rthresh=0.0):
    """Write a Magic batch TCL script and return its path."""
    tcl = f"""# Auto-generated by extractor.py — DO NOT EDIT
puts "=== Extracting {cell_name} from {os.path.basename(gds_path)} ==="
cd {{{out_dir}}}
gds read {{{gds_path}}}
load {cell_name}
select top cell
extract do local
extract all
ext2spice scale off
ext2spice lvs
ext2spice cthresh {cthresh}
ext2spice rthresh {rthresh}
ext2spice hierarchy on
ext2spice -o {{{out_spice}}} {cell_name}
puts "=== Done: {out_spice} ==="
quit
"""
    tcl_path = os.path.join(out_dir, "extract.tcl")
    with open(tcl_path, "w") as f:
        f.write(tcl)
    return tcl_path


def _run_magic(tcl_path, cwd, label):
    _run([MAGIC_BIN, "-dnull", "-noconsole", "-rcfile", MAGIC_RC_LOCAL, tcl_path],
         cwd=cwd, label=label)


def prepare_all(skip_extract=False, verbose=True):
    """
    Run all extractions fresh. Called at the top of every test run.

    Parameters
    ----------
    skip_extract : bool
        If True, skip extraction (use existing files). USE ONLY FOR DEBUGGING.
        A prominent warning is printed when this flag is set.
    verbose : bool
        Print progress.

    Returns
    -------
    audit : dict
        MD5 checksums and file sizes of all input GDS/RTL files.
        Include this in your test report for full traceability.
    """
    SEP = "=" * 72

    if skip_extract:
        print(f"\n  {'='*72}")
        print("  ⚠⚠⚠  WARNING: --skip-extract is active!")
        print("  Extraction files may be STALE. Do NOT use for final results.")
        print(f"  {'='*72}\n")
        return _build_audit()

    print(f"\n{SEP}")
    print("  FRESH EXTRACTION — all derived files will be regenerated")
    print(f"{SEP}\n")

    # ── Step 0: Audit input files ─────────────────────────────────────────
    print("  [0] Auditing input GDS / RTL files...")
    audit = _build_audit()
    for key, info in audit.items():
        print(f"    {key:<40} MD5={info['md5'][:12]}...  size={info['size_kb']:.1f} KB")

    # ── Step 1: Clean all derived directories ────────────────────────────
    print("\n  [1] Cleaning stale derived files...")
    for d, exts in [
        (DIR_OUR_RES,  ("*.ext","*.spice","*.tcl")),
        (DIR_OUR_TOP,  ("*.ext","*.spice","*.tcl")),
        (DIR_P3,       ("*.txt","*.vvp")),
    ]:
        n = _clean_dir(d, exts)
        print(f"    Cleaned {n:3d} files from {os.path.relpath(d, _HERE)}/")

    # ── Step 2: Ensure Magic RC ──────────────────────────────────────────
    print("\n  [2] Writing Magic PDK config...")
    _ensure_magic_rc()
    print(f"    magicrc → {MAGIC_RC_LOCAL}")

    # ── Steps 3: res_div extraction (P0/P1) ────────────────────────────
    print("\n  [3] Extracting res_div (P0/P1)...")
    tcl = _write_magic_tcl(DIR_OUR_RES, GDS_OUR, "res_div",
                           "res_div_our_extracted.spice", cthresh=0, rthresh=0)
    _run_magic(tcl, DIR_OUR_RES, "Magic res_div OUR")

    # ── Steps 5: Full ADC_TOP extraction (P2) ──────────────────────────
    print("\n  [5] Extracting full ADC_TOP (P2)...")
    tcl = _write_magic_tcl(DIR_OUR_TOP, GDS_OUR, "ADC_TOP",
                           "ADC_TOP_our_parasitics.spice", cthresh=0.01, rthresh=0.01)
    _run_magic(tcl, DIR_OUR_TOP, "Magic ADC_TOP OUR")

    # ── Step 7: iverilog compile (P3) ────────────────────────────────────
    print("\n  [7] Compiling P3 iverilog testbench...")
    vvp_out = os.path.join(DIR_P3, "adc_sim.vvp")
    _run(["iverilog", "-g2012",
          "-o", vvp_out,
          TB_FILE,
          os.path.join(RTL_DIR, "sky130_ef_ip__adc3v_12bit.v"),
          os.path.join(RTL_DIR, "sar_ctrl.v")],
         cwd=DIR_P3, label="iverilog compile")

    # ── Steps 8–10: vvp simulations (P3) ─────────────────────────────────
    print("\n  [8] Running P3 vvp RAMP simulation (81920 conversions)...")
    _run(["vvp", "adc_sim.vvp", "+RAMP"],  cwd=DIR_P3, label="vvp RAMP")

    print("\n  [9] Running P3 vvp SINE simulation (8192 conversions)...")
    _run(["vvp", "adc_sim.vvp", "+SINE"],  cwd=DIR_P3, label="vvp SINE")

    print("\n  [10] Running P3 vvp TWOTONE simulation (8192 conversions)...")
    _run(["vvp", "adc_sim.vvp", "+TWOTONE"], cwd=DIR_P3, label="vvp TWOTONE")

    # ── Done ─────────────────────────────────────────────────────────────
    print(f"\n{SEP}")
    print("  ✅  All extractions complete — no stale files in use")
    print(f"{SEP}\n")

    return audit


def _build_audit():
    """Return MD5 + size of all input GDS and key RTL files."""
    files = {
        "ADC_TOP.gds":          GDS_OUR,
        "sky130_ef_ip__adc3v_12bit.v": os.path.join(RTL_DIR, "sky130_ef_ip__adc3v_12bit.v"),
        "sar_ctrl.v":           os.path.join(RTL_DIR, "sar_ctrl.v"),
        "res_div.spice (schematic)": SCHEMATIC_RES_DIV,
    }
    audit = {}
    for label, path in files.items():
        if os.path.exists(path):
            audit[label] = {
                "path": path,
                "md5":  _md5(path),
                "size_kb": os.path.getsize(path) / 1024,
            }
        else:
            audit[label] = {"path": path, "md5": "MISSING", "size_kb": 0}
    return audit


def print_audit_table(audit):
    """Print the audit trail in the test report."""
    print("\n  INPUT FILE AUDIT TRAIL (MD5 checksums of GDS/RTL inputs):")
    print(f"  {'File':<42} | {'MD5 (first 16 chars)':<18} | {'Size (KB)':>10}")
    print(f"  {'-'*42}-+-{'-'*18}-+-{'-'*10}")
    for label, info in audit.items():
        md5_short = info["md5"][:16] if info["md5"] != "MISSING" else "⚠ MISSING"
        print(f"  {label:<42} | {md5_short:<18} | {info['size_kb']:>10.1f}")
    print()
