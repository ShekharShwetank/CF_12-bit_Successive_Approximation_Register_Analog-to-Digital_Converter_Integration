"""
static/tb_static.py
====================
Static DC Performance Tests  [ENGINE: BEHAVIORAL]

Tests:
  - DNL / INL           (20× oversampled DC ramp)
  - Offset Error
  - Gain Error
  - Missing Codes
  - Monotonicity

Run standalone:
    python3 static/tb_static.py

Or imported by run_all_tests.py.
"""

import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from common.adc_model import SARModel
from common.metrics import compute_dnl_inl, compute_offset_gain, check_monotonicity

ENGINE  = "[BEHAVIORAL]"
VDDA    = 3.0
VSSA    = 0.0
N_BITS  = 12
TRIM    = 4069.0
N_RAMP  = 20 * (2**N_BITS)   # 20× oversampled


def run(adc_ref: SARModel, adc_our: SARModel) -> dict:
    """
    Run all static tests on both ADC models.

    Parameters
    ----------
    adc_ref, adc_our : SARModel
        Pre-configured model instances for reference and our design.

    Returns
    -------
    dict with keys: dnl_ref, dnl_our, og_ref, og_our, mono_ref, mono_our
    """
    vin = np.linspace(VSSA + 1e-5, VDDA - 1e-5, N_RAMP)
    codes_ref = [adc_ref.convert(v) for v in vin]
    codes_our = [adc_our.convert(v) for v in vin]

    dnl_ref  = compute_dnl_inl(codes_ref, VSSA, VDDA, N_BITS)
    dnl_our  = compute_dnl_inl(codes_our, VSSA, VDDA, N_BITS)
    og_ref   = compute_offset_gain(adc_ref, VSSA, VDDA, N_BITS)
    og_our   = compute_offset_gain(adc_our, VSSA, VDDA, N_BITS)
    mono_ref = check_monotonicity(adc_ref, VSSA, VDDA, N_BITS)
    mono_our = check_monotonicity(adc_our, VSSA, VDDA, N_BITS)

    return dict(dnl_ref=dnl_ref, dnl_our=dnl_our,
                og_ref=og_ref, og_our=og_our,
                mono_ref=mono_ref, mono_our=mono_our)


def print_results(res: dict):
    SEP = "=" * 72
    print(f"\n{SEP}")
    print(f"  {ENGINE}  Static DC Performance Tests")
    print(f"  NOTE: trim_divisor={TRIM} → codes 4069-4095 unreachable (27 codes)")
    print(f"{SEP}")

    def row(lbl, r, o, unit="", fmt=".4f"):
        rs = f"{r:{fmt}}{unit}" if isinstance(r, (int, float)) else str(r)
        os_= f"{o:{fmt}}{unit}" if isinstance(o, (int, float)) else str(o)
        d  = (o - r) if isinstance(r, (int, float)) else None
        ds = f"{d:+{fmt}}{unit}" if d is not None else "N/A"
        flag = " ⚠" if d is not None and abs(d) > 0 else ""
        print(f"  {lbl:<40} | {rs:<14} | {os_:<14} | {ds}{flag}")

    print(f"\n  [1a] DNL / INL  ({N_RAMP:,} pts, 20× oversampled DC ramp)")
    print(f"  {'Metric':<40} | {'Reference':<14} | {'Our Design':<14} | {'Delta'}")
    print(f"  {'-'*40}-+-{'-'*14}-+-{'-'*14}-+-{'-'*12}")
    r, o = res["dnl_ref"], res["dnl_our"]
    row("Peak DNL+ (LSB)",  r["peak_dnl_pos"],   o["peak_dnl_pos"],  " LSB")
    row("Peak DNL- (LSB)",  r["peak_dnl_neg"],   o["peak_dnl_neg"],  " LSB")
    row("Peak |INL| (LSB)", r["peak_inl_pos"],   o["peak_inl_pos"],  " LSB")
    row("Missing codes",    len(r["missing_codes"]), len(o["missing_codes"]), "", ".0f")

    print(f"\n  [1b] Offset / Gain Error")
    r, o = res["og_ref"], res["og_our"]
    row("Offset Error (LSB)",  r["offset_error_lsb"], o["offset_error_lsb"],  " LSB")
    row("Gain Error (LSB)",    r["gain_error_lsb"],   o["gain_error_lsb"],    " LSB")
    row("1st Transition (V)",  r["first_transition_v"],o["first_transition_v"]," V",  ".6f")
    row("Last Transition (V)", r["last_transition_v"], o["last_transition_v"], " V",  ".6f")

    print(f"\n  [1c] Monotonicity")
    r, o = res["mono_ref"], res["mono_our"]
    row("Monotonic?",  str(r["is_monotonic"]), str(o["is_monotonic"]))
    row("Inversions",  len(r["inversions"]),   len(o["inversions"]),  " events", ".0f")


def checks(res: dict) -> list:
    """Return list of (passed: bool, description: str) tuples for the final verdict."""
    r, o = res["dnl_ref"], res["dnl_our"]
    mr, mo = res["mono_ref"], res["mono_our"]
    og_r, og_o = res["og_ref"], res["og_our"]
    return [
        (abs(r["peak_dnl_pos"] - o["peak_dnl_pos"]) < 0.01, "DNL+ identical (< 0.01 LSB)"),
        (abs(r["peak_dnl_neg"] - o["peak_dnl_neg"]) < 0.01, "DNL- identical (< 0.01 LSB)"),
        (abs(r["peak_inl_pos"] - o["peak_inl_pos"]) < 0.5,  "|INL| identical (< 0.5 LSB)"),
        (len(r["missing_codes"]) == len(o["missing_codes"]),  "Missing code count identical"),
        (abs(og_r["offset_error_lsb"] - og_o["offset_error_lsb"]) < 0.01, "Offset error identical"),
        (abs(og_r["gain_error_lsb"]   - og_o["gain_error_lsb"])   < 0.01, "Gain error identical"),
        (mr["is_monotonic"] == mo["is_monotonic"],             "Monotonicity identical"),
    ]


if __name__ == "__main__":
    adc_ref = SARModel(vrefL=VSSA, vrefH=VDDA, trim_divisor=TRIM, n_bits=N_BITS)
    adc_our = SARModel(vrefL=VSSA, vrefH=VDDA, trim_divisor=TRIM, n_bits=N_BITS)
    res = run(adc_ref, adc_our)
    print_results(res)
    print("\n  Pass/Fail:")
    for passed, desc in checks(res):
        print(f"    {'✅' if passed else '❌'} {desc}")
