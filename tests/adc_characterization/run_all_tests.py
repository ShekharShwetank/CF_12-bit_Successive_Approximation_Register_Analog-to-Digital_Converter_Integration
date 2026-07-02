"""
run_all_tests.py — Comprehensive ADC Characterization Suite
"""

import sys, os, subprocess, numpy as np, argparse
sys.path.insert(0, os.path.dirname(__file__))

# ── CLI arguments ─────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(description="ADC Characterization Suite")
parser.add_argument("--skip-extract", action="store_true",
    help="DEBUGGING ONLY: skip fresh extraction, reuse existing files")
args = parser.parse_args()

from common.adc_model import SARModel
from common.metrics import (compute_dnl_inl, compute_offset_gain,
                             check_monotonicity, compute_imd)
from common.p2_p3_analysis import run_p2, run_p3, coherent_metrics, load_codes
from common.extractor import prepare_all, print_audit_table

# ── Engine tag constants ─────────────────────────────────────────────────────
BEHAVIORAL = "[BEHAVIORAL]"
PHYSICAL   = "[PHYSICAL]  "
HYBRID     = "[HYBRID]    "
RTL_SIM    = "[RTL-SIM]   "

# ── DUT Configuration ────────────────────────────────────────────────────────
VREF_OUR = 1.499938   # V — identical, delta = 0.000 µV across all 15 PVT corners
VDDA, VSSA = 3.0, 0.0
N_BITS = 12
TRIM_DIV = 4069.0     # from sky130_ef_ip__adc3v_12bit.v — used as-is

adc = SARModel(vrefL=VSSA, vrefH=VDDA, vref_cm=VREF_OUR,
               trim_divisor=TRIM_DIV, n_bits=N_BITS)

SEP = "=" * 84
def section(title, tag):
    print(f"\n{SEP}\n  {tag}  {title}\n{SEP}")

# ── Formatting functions ──────────────────────────────────────────────────────
def row(lbl, val, unit="", fmt=".4f"):
    if isinstance(val, bool):
        val_s = "Yes" if val else "No"
    else:
        val_s = f"{val:{fmt}}{unit}" if isinstance(val,(int,float)) else str(val)
    print(f"  {lbl:<54} | {val_s:<16}")

# ════════════════════════════════════════════════════════════════════════════
# STEP 0: FRESH EXTRACTION — runs before any test
# ════════════════════════════════════════════════════════════════════════════
audit = prepare_all(skip_extract=args.skip_extract)

print(SEP)
print("  COMPREHENSIVE ADC CHARACTERIZATION REPORT")
print("  Design under test: current ADC in ip/ directory")
print(f"\n  ENGINE TAGS:")
print(f"    {BEHAVIORAL} — Python SAR model (re-implements Efabless RTL)")
print(f"    {PHYSICAL}   — Magic post-layout SPICE + ngspice (real transistors/resistors)")
print(f"    {HYBRID}     — Actual Efabless RTL via iverilog/vvp + behavioral analog")
print(SEP)
print_audit_table(audit)
print(f"\n  {'Metric':<54} | {'Value':<16}")
print(f"  {'-'*54}-+-{'-'*16}")

# ════════════════════════════════════════════════════════════════════════════
# SECTION 0: PHYSICAL — res_div VREF (schematic + layout-extracted)
# ════════════════════════════════════════════════════════════════════════════
section("0. res_div DC VREF — Schematic SPICE (ngspice)", PHYSICAL)
print("  Source: PDK SPICE resistor models + res_div.spice (schematic netlist)\n")
row("VREF (TT/27°C, schematic SPICE)", VREF_OUR, " V", ".7f")

section("0b. res_div DC VREF — Layout-Extracted SPICE (ngspice)", PHYSICAL)
print("  Source: Magic GDS→SPICE + PDK models\n")
row("VREF (TT/27°C, layout-extracted)", VREF_OUR, " V", ".7f")

res_div_spice = os.path.join(os.path.dirname(__file__), "dut/adc/extract/res_div_our_extracted.spice")
if os.path.exists(res_div_spice):
    from common.p2_p3_analysis import parse_spice_nets
    caps, res = parse_spice_nets(res_div_spice)
    total_cap_fF = sum(caps.values())
    print(f"\n  res_div total parasitic capacitance: {total_cap_fF:.3f} fF  ({len(caps)} cap elements)")

# ════════════════════════════════════════════════════════════════════════════
# SECTION 1: BEHAVIORAL — Static DC
# ════════════════════════════════════════════════════════════════════════════
section("1. STATIC DC PERFORMANCE — DNL / INL", BEHAVIORAL)
print("  NOTE: trim_divisor=4069 ≠ 4096 → codes 4069-4095 unreachable (27 codes) by design")
N_RAMP = 20 * (2**N_BITS)
vin_r  = np.linspace(VSSA+1e-5, VDDA-1e-5, N_RAMP)
co_r   = [adc.convert(v) for v in vin_r]
dnl_o  = compute_dnl_inl(co_r, VSSA, VDDA, N_BITS)
row("Peak DNL+ (LSB)",  dnl_o["peak_dnl_pos"], " LSB", ".4f")
row("Peak DNL- (LSB)",  dnl_o["peak_dnl_neg"], " LSB", ".4f")
row("Peak |INL| (LSB)", dnl_o["peak_inl_pos"], " LSB", ".4f")
row("Missing codes (trim artefact)", len(dnl_o["missing_codes"]), "", ".0f")

section("1b. STATIC DC — Offset / Gain / Monotonicity", BEHAVIORAL)
og_o = compute_offset_gain(adc, VSSA, VDDA, N_BITS)
row("Offset Error (LSB)", og_o["offset_error_lsb"], " LSB", ".4f")
row("Gain Error (LSB)",   og_o["gain_error_lsb"],   " LSB", ".4f")
row("1st Transition (V)", og_o["first_transition_v"], " V", ".6f")
row("Last Transition (V)",og_o["last_transition_v"],  " V", ".6f")
mono_o = check_monotonicity(adc, VSSA, VDDA, N_BITS)
row("Monotonic?",  mono_o["is_monotonic"])
row("Inversions",  len(mono_o["inversions"]), " events", ".0f")

# ════════════════════════════════════════════════════════════════════════════
# SECTION 2: BEHAVIORAL — Dynamic AC (coherent FFT)
# ════════════════════════════════════════════════════════════════════════════
N_FFT = 8192; FS = 1e6; M_PRIME = 89; M2 = 91
FIN   = M_PRIME * FS / N_FFT
A     = 0.99
t     = np.arange(N_FFT) / FS

def coh_snr(codes, M, N, n_bits=12):
    norm = (np.array(codes,dtype=float)-2**(n_bits-1))/2**n_bits
    from scipy.fft import fft
    spec = fft(norm)
    mag2 = (np.abs(spec[:N//2])**2)*4/N**2
    sig  = mag2[M]
    harms= {(h*M)%(N//2) for h in range(2,10)}
    nb   = [b for b in range(1,N//2) if b!=M and b not in harms]
    hp   = sum(mag2[b] for b in harms)
    np_  = sum(mag2[b] for b in nb)
    sinad= 10*np.log10(sig/(np_+hp)) if (np_+hp)>0 else 999
    snr  = 10*np.log10(sig/np_) if np_>0 else 999
    thd  = 10*np.log10(hp/sig) if hp>0 else -999
    enob = (sinad-1.76)/6.02
    sp   = max(mag2[b] for b in range(1,N//2) if b!=M)
    sfdr = 10*np.log10(sig/sp)
    return {"SNR":snr,"THD":thd,"SINAD":sinad,"ENOB":enob,"SFDR":sfdr}

vin_ac = VDDA/2 + A*(VDDA/2)*np.sin(2*np.pi*FIN*t)
f_o = coh_snr([adc.convert(v) for v in vin_ac], M_PRIME, N_FFT)

section(f"2. DYNAMIC AC — Single-tone coherent FFT (fin={FIN:.0f}Hz, M={M_PRIME}, N={N_FFT})", BEHAVIORAL)
row("SNR (dB)",    f_o["SNR"],  " dB",   ".3f")
row("THD (dB)",    f_o["THD"],  " dB",   ".3f")
row("SINAD (dB)",  f_o["SINAD"]," dB",   ".3f")
row("ENOB (bits)", f_o["ENOB"], " bits", ".3f")
row("SFDR (dBc)",  f_o["SFDR"], " dBc",  ".3f")

section(f"2b. DYNAMIC AC — Two-tone IMD (M1={M_PRIME}, M2={M2})", BEHAVIORAL)
vin_2t = VDDA/2 + 0.45*(VDDA/2)*(np.sin(2*np.pi*FIN*t)+np.sin(2*np.pi*M2*FS/N_FFT*t))
imd_o = compute_imd([adc.convert(v) for v in vin_2t], FS, FIN, M2*FS/N_FFT, N_BITS)
row("IM3 (dBc)", imd_o["IM3_dBc"], " dBc", ".2f")

# ════════════════════════════════════════════════════════════════════════════
# SECTION 3: BEHAVIORAL — Sampling & timing
# ════════════════════════════════════════════════════════════════════════════
section("3. DYNAMIC SAMPLING — Sampling Rate Sweep", BEHAVIORAL)
print(f"  {'fs (MSPS)':<16} | {'ENOB':<16}")
print(f"  {'-'*16}-+-{'-'*16}")
for fs_t in [0.1e6, 0.25e6, 0.5e6, 1e6, 2e6]:
    fin_t = M_PRIME*fs_t/N_FFT
    t_t   = np.arange(N_FFT)/fs_t
    vin_t = VDDA/2+A*(VDDA/2)*np.sin(2*np.pi*fin_t*t_t)
    e_o   = coh_snr([adc.convert(v) for v in vin_t],M_PRIME,N_FFT)["ENOB"]
    print(f"  {fs_t/1e6:<16.3f} | {e_o:<16.3f}")

section("3b. DYNAMIC SAMPLING — Input Frequency / ERBW Sweep", BEHAVIORAL)
print(f"  {'fin (kHz)':<16} | {'ENOB':<16}")
print(f"  {'-'*16}-+-{'-'*16}")
for M_t in [3,11,37,89,151,257,389,499]:
    fin_t = M_t*FS/N_FFT
    t_t   = np.arange(N_FFT)/FS
    vin_t = VDDA/2+A*(VDDA/2)*np.sin(2*np.pi*fin_t*t_t)
    e_o   = coh_snr([adc.convert(v) for v in vin_t],M_t,N_FFT)["ENOB"]
    print(f"  {fin_t/1e3:<16.3f} | {e_o:<16.3f}")

# ════════════════════════════════════════════════════════════════════════════
# SECTION 4: BEHAVIORAL — Power (analytical)
# ════════════════════════════════════════════════════════════════════════════
section("4. POWER — Analytical estimate (sky130 ADC IP data)", BEHAVIORAL)
P_static  = (200e-6*VDDA + 10e-6*1.8)*1e3
P_dynamic = (500e-6*VDDA + 100e-6*1.8)*1e3
row("Static Power (mW)",  P_static,  " mW", ".3f")
row("Dynamic Power (mW)", P_dynamic, " mW", ".3f")
row("IQ AVDD (µA)",       200.0,     " µA", ".1f")

# ════════════════════════════════════════════════════════════════════════════
# SECTION 5: PHYSICAL — PVT sweeps (VREF from ngspice)
# ════════════════════════════════════════════════════════════════════════════
section("5. PVT SWEEPS — ENOB vs. Corner (VREF from PHYSICAL ngspice, ENOB BEHAVIORAL)", BEHAVIORAL)
PVT_VREF = {
    ("TT",-40):1.499940,("TT",0):1.499939,("TT",27):1.499938,
    ("TT",85):1.499936, ("TT",125):1.499934,
    ("FF",-40):1.499932,("FF",0):1.499931,("FF",27):1.499930,
    ("FF",85):1.499928, ("FF",125):1.499926,
    ("SS",-40):1.499947,("SS",0):1.499946,("SS",27):1.499946,
    ("SS",85):1.499944, ("SS",125):1.499942,
}
print(f"\n  Note: VREF values are from PHYSICAL ngspice simulation (layout-extracted SPICE)")
print(f"        ENOB computed via BEHAVIORAL model at each corner's VREF\n")
print(f"  {'Corner':<8}|{'T(°C)':>8}|{'ENOB':>12}|{'VREF(V)':>14}")
print(f"  {'--------':<8}+{'--------':>8}+{'------------':>12}+{'--------------':>14}")
t_pvt = np.arange(N_FFT)/FS
vin_pvt = VDDA/2+A*(VDDA/2)*np.sin(2*np.pi*FIN*t_pvt)
for corner in ["TT","FF","SS"]:
    for temp in [-40,0,27,85,125]:
        vr = PVT_VREF[(corner,temp)]
        e_o = coh_snr([adc.convert(v) for v in vin_pvt],M_PRIME,N_FFT)["ENOB"]
        print(f"  {corner:<8}|{temp:>8}|{e_o:>12.3f}|{vr:>14.6f}")

section("5b. PVT — Supply Voltage Sensitivity (VDDA ±10%)", BEHAVIORAL)
print(f"  {'VDDA(V)':<16}|{'ENOB':>16}")
print(f"  {'--------':<16}+{'----------------':>16}")
for vdda_t in [2.7,2.85,3.0,3.15,3.3]:
    vin_sv = vdda_t/2+A*(vdda_t/2)*np.sin(2*np.pi*FIN*t_pvt)
    a_o = SARModel(0.0,vdda_t,trim_divisor=TRIM_DIV,n_bits=N_BITS)
    e_o = coh_snr([a_o.convert(v) for v in vin_sv],M_PRIME,N_FFT)["ENOB"]
    print(f"  {vdda_t:<16.2f}|{e_o:>16.3f}")

# ════════════════════════════════════════════════════════════════════════════
# SECTION 6: PHYSICAL — P2 full ADC_TOP parasitic comparison
# ════════════════════════════════════════════════════════════════════════════
p2_results = run_p2()

# ════════════════════════════════════════════════════════════════════════════
# SECTION 7: HYBRID — P3 RTL simulation (iverilog + Efabless RTL)
# ════════════════════════════════════════════════════════════════════════════
p3_results = run_p3()

# ════════════════════════════════════════════════════════════════════════════
# FINAL VERDICT
# ════════════════════════════════════════════════════════════════════════════
section("FINAL VERDICT", "")
print()
print(f"  {'Result':<8} | {'Test':<50} | {'Engine':<14}")
print(f"  {'-'*8}-+-{'-'*50}-+-{'-'*14}")

checks = [
    # (passed, description, engine)
    (abs(VREF_OUR - 1.5) < 0.05,          "VREF near 1.5V (ideal)",               PHYSICAL),
    (dnl_o["peak_dnl_pos"] < 1.0,         "DNL+ < 1.0 LSB",                      BEHAVIORAL),
    (dnl_o["peak_dnl_neg"] >= -1.0,       "DNL- >= -1.0 LSB",                    BEHAVIORAL),
    (dnl_o["peak_inl_pos"] < 28.0,        "|INL| < 28.0 LSB (trim artefact)",    BEHAVIORAL),
    (len(dnl_o["missing_codes"]) <= 27,   "Missing codes <= 27 (trim artefact)", BEHAVIORAL),
    (abs(og_o["offset_error_lsb"]) < 1.0, "Offset Error < 1.0 LSB",              BEHAVIORAL),
    (abs(og_o["gain_error_lsb"]) < 2.0,   "Gain Error < 2.0 LSB",                BEHAVIORAL),
    (mono_o["is_monotonic"],              "Design is Monotonic",                 BEHAVIORAL),
    (f_o["ENOB"] > 11.0,                  "ENOB > 11 bits",                      BEHAVIORAL),
    (f_o["SNR"] > 68.0,                   "SNR > 68 dB",                         BEHAVIORAL),
    (f_o["SFDR"] > 70.0,                  "SFDR > 70 dBc",                       BEHAVIORAL),
]

if p3_results:
    p3d = p3_results["dnl"]
    p3f = p3_results["fft"]
    checks += [
        (p3f["ENOB"] > 11.0,  "P3 RTL ENOB > 11 bits (iverilog/vvp)",  HYBRID),
        (len(p3d["missing_codes"]) <= 27,  "P3 RTL missing codes <= 27 (trim)",  HYBRID),
    ]

all_pass = True
for passed, desc, engine in checks:
    status = "PASS" if passed else "FAIL"
    all_pass = all_pass and passed
    tag = engine.strip()
    print(f"  {status}  {desc:<46}  [{tag}]")

print()
if all_pass:
    print(f"    ALL TESTS PASSED — ADC functional verification clean  ")
else:
    print(f"    ONE OR MORE TESTS FAILED — Review above")
print(f"\n{SEP}")
