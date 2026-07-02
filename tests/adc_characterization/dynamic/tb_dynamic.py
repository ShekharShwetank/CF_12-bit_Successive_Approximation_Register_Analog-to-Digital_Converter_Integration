"""
dynamic/tb_dynamic.py
======================
Dynamic AC Performance Tests  [ENGINE: BEHAVIORAL + HYBRID(P3)]

Tests:
  - Single-tone coherent FFT: SNR, THD, SINAD, ENOB, SFDR
  - Two-tone IMD (IM3)
  - P3 cross-check: same metrics from actual iverilog/vvp RTL simulation

Run standalone:
    python3 dynamic/tb_dynamic.py

Or imported by run_all_tests.py.
"""

import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from common.adc_model import SARModel
from common.metrics import compute_imd
from common.p2_p3_analysis import coherent_metrics, load_codes, imd_metric

ENGINE_BEH  = "[BEHAVIORAL]"
ENGINE_HYB  = "[HYBRID]    "

VDDA    = 3.0
VSSA    = 0.0
N_BITS  = 12
TRIM    = 4069.0
FS      = 1e6
N_FFT   = 8192
M_PRIME = 89       # coherent prime bin
M2      = 91       # second tone
A       = 0.99     # amplitude (fraction of FS)

P3_SIM_DIR = os.path.join(os.path.dirname(__file__), "..", "dut", "p3_sim")


def _coherent_vin(M, N=N_FFT, fs=FS, amp=A):
    fin = M * fs / N
    t   = np.arange(N) / fs
    return VDDA/2 + amp*(VDDA/2)*np.sin(2*np.pi*fin*t), fin


def run(adc_ref: SARModel, adc_our: SARModel) -> dict:
    vin_ac, fin = _coherent_vin(M_PRIME)

    codes_ref_ac = [adc_ref.convert(v) for v in vin_ac]
    codes_our_ac = [adc_our.convert(v) for v in vin_ac]
    fft_ref = coherent_metrics(np.array(codes_ref_ac), M_PRIME, N_FFT)
    fft_our = coherent_metrics(np.array(codes_our_ac), M_PRIME, N_FFT)

    # Two-tone
    t = np.arange(N_FFT) / FS
    fin2 = M2 * FS / N_FFT
    vin_2t = VDDA/2 + 0.45*(VDDA/2)*(np.sin(2*np.pi*fin*t) + np.sin(2*np.pi*fin2*t))
    imd_ref = compute_imd([adc_ref.convert(v) for v in vin_2t], FS, fin, fin2, N_BITS)
    imd_our = compute_imd([adc_our.convert(v) for v in vin_2t], FS, fin, fin2, N_BITS)

    # P3 hybrid (reads pre-run vvp output files)
    p3_sine = os.path.join(P3_SIM_DIR, "p3_sine_codes.txt")
    p3_tt   = os.path.join(P3_SIM_DIR, "p3_twotone_codes.txt")
    p3_fft, p3_im3 = None, None
    if os.path.exists(p3_sine):
        p3_fft = coherent_metrics(load_codes(p3_sine), M_PRIME, N_FFT)
    if os.path.exists(p3_tt):
        p3_im3 = imd_metric(load_codes(p3_tt), M_PRIME, M2, N_FFT)

    return dict(fft_ref=fft_ref, fft_our=fft_our,
                imd_ref=imd_ref, imd_our=imd_our,
                fin_hz=fin, p3_fft=p3_fft, p3_im3=p3_im3)


def print_results(res: dict):
    SEP = "=" * 72
    fin_hz = res["fin_hz"]
    print(f"\n{SEP}")
    print(f"  {ENGINE_BEH}  Dynamic AC — Single-tone coherent FFT")
    print(f"  fin={fin_hz:.0f} Hz  M={M_PRIME}  fs={FS/1e6:.1f} MSPS  N={N_FFT}  A={A*100:.0f}%FS")
    print(f"{SEP}")

    def row(lbl, r, o, unit="", fmt=".3f"):
        rs = f"{r:{fmt}}{unit}"
        os_= f"{o:{fmt}}{unit}"
        d  = o - r
        print(f"  {lbl:<36} | {rs:<14} | {os_:<14} | {d:+{fmt}}{unit}")

    print(f"\n  {'Metric':<36} | {'Reference':<14} | {'Our Design':<14} | {'Delta'}")
    print(f"  {'-'*36}-+-{'-'*14}-+-{'-'*14}-+-{'-'*12}")
    r, o = res["fft_ref"], res["fft_our"]
    row("SNR (dB)",    r["SNR"],   o["SNR"],   " dB")
    row("THD (dB)",    r["THD"],   o["THD"],   " dB")
    row("SINAD (dB)",  r["SINAD"], o["SINAD"], " dB")
    row("ENOB (bits)", r["ENOB"],  o["ENOB"],  " bits")
    row("SFDR (dBc)",  r["SFDR"],  o["SFDR"],  " dBc")

    print(f"\n  {ENGINE_BEH}  Two-tone IMD  (M1={M_PRIME}, M2={M2})")
    print(f"  {'IM3 (dBc)':<36} | {res['imd_ref']['IM3_dBc']:<14.2f} | {res['imd_our']['IM3_dBc']:<14.2f} | {res['imd_our']['IM3_dBc']-res['imd_ref']['IM3_dBc']:+.2f} dBc")

    if res["p3_fft"]:
        p = res["p3_fft"]
        print(f"\n  {ENGINE_HYB}  P3 cross-check — same metrics from iverilog/vvp RTL")
        print(f"  SNR={p['SNR']:.3f} dB  ENOB={p['ENOB']:.3f} bits  SFDR={p['SFDR']:.3f} dBc", end="")
        if res["p3_im3"] is not None:
            print(f"  IM3={res['p3_im3']:.2f} dBc")
        else:
            print()
        delta_enob = abs(p["ENOB"] - r["ENOB"])
        match = "✅ matches behavioral" if delta_enob < 0.1 else f"⚠ delta={delta_enob:.3f} bits"
        print(f"  RTL ENOB vs behavioral: {match}")


def checks(res: dict) -> list:
    r, o = res["fft_ref"], res["fft_our"]
    result = [
        (abs(r["SNR"]  - o["SNR"])  < 0.5,  "SNR match < 0.5 dB"),
        (abs(r["THD"]  - o["THD"])  < 0.5,  "THD match < 0.5 dB"),
        (abs(r["SINAD"]- o["SINAD"])< 0.5,  "SINAD match < 0.5 dB"),
        (abs(r["ENOB"] - o["ENOB"]) < 0.1,  "ENOB match < 0.1 bits"),
        (abs(r["SFDR"] - o["SFDR"]) < 0.5,  "SFDR match < 0.5 dBc"),
        (r["ENOB"] > 11.0,                   "Ref ENOB > 11 bits"),
        (o["ENOB"] > 11.0,                   "Our ENOB > 11 bits"),
        (abs(res["imd_ref"]["IM3_dBc"] - res["imd_our"]["IM3_dBc"]) < 0.5, "IM3 match < 0.5 dBc"),
    ]
    if res["p3_fft"]:
        result += [
            (res["p3_fft"]["ENOB"] > 11.0,                          "P3 RTL ENOB > 11 bits"),
            (abs(res["p3_fft"]["ENOB"] - r["ENOB"]) < 0.1,          "P3 RTL matches behavioral ENOB"),
        ]
    return result


if __name__ == "__main__":
    adc_ref = SARModel(vrefL=VSSA, vrefH=VDDA, trim_divisor=TRIM, n_bits=N_BITS)
    adc_our = SARModel(vrefL=VSSA, vrefH=VDDA, trim_divisor=TRIM, n_bits=N_BITS)
    res = run(adc_ref, adc_our)
    print_results(res)
    print("\n  Pass/Fail:")
    for passed, desc in checks(res):
        print(f"    {'✅' if passed else '❌'} {desc}")
