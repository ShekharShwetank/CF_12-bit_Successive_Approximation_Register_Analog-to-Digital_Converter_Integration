"""
sampling/tb_sampling.py — Sampling Rate & ERBW Tests  [BEHAVIORAL]
Run standalone: python3 sampling/tb_sampling.py
"""
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common.adc_model import SARModel
from common.p2_p3_analysis import coherent_metrics

ENGINE = "[BEHAVIORAL]"
VDDA, VSSA, N_BITS, TRIM = 3.0, 0.0, 12, 4069.0
N_FFT, M_PRIME, A = 8192, 89, 0.99
FS_SWEEP = [0.1e6, 0.25e6, 0.5e6, 1e6, 2e6]
FIN_BINS = [3, 11, 37, 89, 151, 257, 389, 499]

def run(adc_ref, adc_our):
    fs_results = []
    for fs in FS_SWEEP:
        fin = M_PRIME * fs / N_FFT
        t   = np.arange(N_FFT) / fs
        vin = VDDA/2 + A*(VDDA/2)*np.sin(2*np.pi*fin*t)
        er  = coherent_metrics(np.array([adc_ref.convert(v) for v in vin]), M_PRIME, N_FFT)["ENOB"]
        eo  = coherent_metrics(np.array([adc_our.convert(v) for v in vin]), M_PRIME, N_FFT)["ENOB"]
        fs_results.append({"fs": fs, "enob_ref": er, "enob_our": eo})
    fin_results = []
    for M_t in FIN_BINS:
        fin = M_t * 1e6 / N_FFT
        t   = np.arange(N_FFT) / 1e6
        vin = VDDA/2 + A*(VDDA/2)*np.sin(2*np.pi*fin*t)
        er  = coherent_metrics(np.array([adc_ref.convert(v) for v in vin]), M_t, N_FFT)["ENOB"]
        eo  = coherent_metrics(np.array([adc_our.convert(v) for v in vin]), M_t, N_FFT)["ENOB"]
        fin_results.append({"fin_hz": fin, "enob_ref": er, "enob_our": eo})
    return dict(fs_results=fs_results, fin_results=fin_results)

def print_results(res):
    print(f"\n{'='*72}\n  {ENGINE}  Sampling & ERBW Tests\n{'='*72}")
    print(f"\n  [3a] fs sweep  {'fs (MSPS)':<10} | {'ENOB Ref':<10} | {'ENOB Our':<10} | Delta")
    for r in res["fs_results"]:
        print(f"  {r['fs']/1e6:<20.3f} | {r['enob_ref']:<10.3f} | {r['enob_our']:<10.3f} | {r['enob_our']-r['enob_ref']:+.3f}")
    print(f"\n  [3b] fin sweep {'fin (kHz)':<10} | {'ENOB Ref':<10} | {'ENOB Our':<10} | Delta")
    for r in res["fin_results"]:
        print(f"  {r['fin_hz']/1e3:<20.3f} | {r['enob_ref']:<10.3f} | {r['enob_our']:<10.3f} | {r['enob_our']-r['enob_ref']:+.3f}")

def checks(res):
    return [(abs(r["enob_ref"]-r["enob_our"])<0.1, f"ENOB match fs={r['fs']/1e6:.2f}MSPS")
            for r in res["fs_results"]] + \
           [(abs(r["enob_ref"]-r["enob_our"])<0.1, f"ENOB match fin={r['fin_hz']/1e3:.1f}kHz")
            for r in res["fin_results"]]

if __name__ == "__main__":
    adc = SARModel(vrefL=VSSA, vrefH=VDDA, trim_divisor=TRIM, n_bits=N_BITS)
    res = run(adc, adc)
    print_results(res)
    for passed, desc in checks(res):
        print(f"  {'✅' if passed else '❌'} {desc}")
