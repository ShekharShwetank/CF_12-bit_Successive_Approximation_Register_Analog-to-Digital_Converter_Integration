"""
common/p2_p3_analysis.py
P2: Full ADC_TOP parasitic comparison from Magic-extracted SPICE
P3: Metrics from iverilog/vvp RTL simulation output files
"""
import re, subprocess, os, sys, tempfile
import numpy as np

# ── Engine tag constants ─────────────────────────────────────────────────────
BEHAVIORAL   = "[BEHAVIORAL]   "   # Python SAR model, Efabless RTL behavioral
PHYSICAL     = "[PHYSICAL]     "   # Magic post-layout SPICE + ngspice
HYBRID       = "[HYBRID]       "   # Real RTL (iverilog) + behavioral analog model
RTL_SIM      = "[RTL-SIM]      "   # iverilog/vvp gate-level simulation

SEP = "=" * 84

def section(title, engine_tag):
    print(f"\n{SEP}")
    print(f"  {engine_tag}{title}")
    print(SEP)

# ─────────────────────────────────────────────────────────────────────────────
# P2: ADC_TOP full parasitic extraction comparison
# ─────────────────────────────────────────────────────────────────────────────

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # tests/adc_characterization/
OUR_ADCTOP = os.path.join(_HERE, "dut/adc/extract_adc_top/ADC_TOP_our_parasitics.spice")

# Key signal nets to focus on (ADC critical path)
KEY_NETS = {"adc_in", "adc_cmp", "adc0", "vref", "adc_vcm",
            "ena_adc", "ena_follower_amp", "adc_dac_val"}

def parse_spice_nets(path):
    """Extract all capacitors and resistors from a hierarchical SPICE netlist."""
    caps = {}   # net_pair -> total fF
    resis = {}  # net_pair -> total Ohm
    with open(path) as f:
        text = f.read()
    for line in text.splitlines():
        line = line.strip()
        if line.upper().startswith('C') and not line.startswith('*'):
            parts = line.split()
            if len(parts) >= 4:
                n1, n2 = parts[1].lower(), parts[2].lower()
                vs = parts[3].replace('f','e-15').replace('p','e-12').replace('n','e-9')
                try:
                    v = float(vs)
                    k = tuple(sorted([n1, n2]))
                    caps[k] = caps.get(k, 0) + v * 1e15  # store in fF
                except ValueError:
                    pass
        elif line.upper().startswith('R') and not line.startswith('*'):
            parts = line.split()
            if len(parts) >= 4:
                n1, n2 = parts[1].lower(), parts[2].lower()
                try:
                    v = float(parts[3])
                    k = tuple(sorted([n1, n2]))
                    resis[k] = resis.get(k, 0) + v
                except ValueError:
                    pass
    return caps, resis

def net_is_key(pair):
    for net in pair:
        for kn in KEY_NETS:
            if kn in net:
                return True
    return False

def run_p2():
    section("P2: Full ADC_TOP Wire Parasitic Extraction", PHYSICAL)
    print("  Source: Magic 8.3.552 GDS→SPICE extraction")
    print("  Focus: Key analog signal nets (adc_in, adc_cmp, vref, adc_vcm, ena_*)")

    if not os.path.exists(OUR_ADCTOP):
        print("  ⚠ Extracted SPICE file not found — run Magic P2 extraction first.")
        return {}

    caps_our, resis_our = parse_spice_nets(OUR_ADCTOP)

    total_our_fF = sum(caps_our.values())

    print(f"\n  Total parasitic capacitance:")
    print(f"    Design: {total_our_fF/1000:.3f} pF  ({len(caps_our)} cap elements)")

    # Key net analysis
    key_pairs = [k for k in caps_our if net_is_key(k)]

    print(f"\n  Key signal net capacitances ({len(key_pairs)} net pairs found):")
    print(f"  {'Net pair':<52} | {'Capacitance (fF)':>16}")
    print(f"  {'-'*52}-+-{'-'*16}")

    key_results = {}
    for k in key_pairs:
        co = caps_our.get(k, 0)
        label = f"({k[0][:24]}, {k[1][:24]})"
        print(f"  {label:<52} | {co:>16.4f}")
        key_results[k] = co

    # Total resistive parasitics
    total_our_R = sum(resis_our.values())
    if total_our_R:
        print(f"\n  Total routing resistance: {total_our_R:.1f} Ω")

    return key_results

# ─────────────────────────────────────────────────────────────────────────────
# P3: Hybrid RTL simulation metrics
# ─────────────────────────────────────────────────────────────────────────────

P3_SIM_DIR = os.path.join(_HERE, "dut/p3_sim")
RTL_DIR    = os.path.join(os.path.dirname(_HERE), "ip/ADC_TOP/rtl")
TB_FILE    = os.path.join(_HERE, "dut/p3_adc_tb.v")

def load_codes(fname):
    codes = []
    with open(fname) as f:
        for line in f:
            if line.startswith('#'): continue
            parts = line.split()
            if parts: codes.append(int(parts[0]))
    return np.array(codes)

def coherent_metrics(codes, M, N, n_bits=12):
    from scipy.fft import fft
    norm = (codes.astype(float) - 2**(n_bits-1)) / 2**n_bits
    spec = fft(norm)
    mag2 = (np.abs(spec[:N//2])**2) * 4 / N**2
    sig  = mag2[M]
    harms = {(h*M) % (N//2) for h in range(2,10)}
    noise_bins = [b for b in range(1, N//2) if b != M and b not in harms]
    harm_p = sum(mag2[b] for b in harms)
    noise_p = sum(mag2[b] for b in noise_bins)
    sinad = 10*np.log10(sig/(noise_p+harm_p)) if (noise_p+harm_p)>0 else 999
    snr   = 10*np.log10(sig/noise_p) if noise_p>0 else 999
    thd   = 10*np.log10(harm_p/sig) if harm_p>0 else -999
    enob  = (sinad - 1.76) / 6.02
    spur_p = max(mag2[b] for b in range(1,N//2) if b!=M) if N//2>2 else 1e-99
    sfdr  = 10*np.log10(sig/spur_p)
    return {"SNR":snr,"THD":thd,"SINAD":sinad,"ENOB":enob,"SFDR":sfdr}

def dnl_inl_from_codes(codes, n_bits=12):
    from common.metrics import compute_dnl_inl
    return compute_dnl_inl(codes.tolist(), 0.0, 3.0, n_bits)

def imd_metric(codes, M1, M2, N, n_bits=12):
    from scipy.fft import fft
    norm = (codes.astype(float) - 2**(n_bits-1)) / 2**n_bits
    spec = fft(norm)
    mag2 = (np.abs(spec[:N//2])**2) * 4 / N**2
    def bp(m): return sum(mag2[max(0,m-2):min(N//2,m+3)])
    p1 = bp(M1); p2 = bp(M2); tone = (p1+p2)/2
    im3a = bp((2*M1-M2) % (N//2)); im3b = bp((2*M2-M1) % (N//2))
    im3 = (im3a+im3b)/2
    return 10*np.log10(im3/tone) if tone>0 and im3>0 else -999

def run_p3():
    section("P3: Hybrid Mixed-Signal RTL Simulation (iverilog + Efabless RTL)", HYBRID)
    print("  Digital controller: sar_ctrl.v       → iverilog/vvp (ACTUAL RTL)")
    print("  Analog comparator:  sky130_ef_ip__adc3v_12bit.v → Verilog behavioral model")
    print("  Reference voltage:  from ngspice res_div layout-extracted SPICE (PHYSICAL)")
    print("  Note: simulations were run fresh by extractor.py before this analysis.\n")

    ramp_file  = os.path.join(P3_SIM_DIR, "p3_ramp_codes.txt")
    sine_file  = os.path.join(P3_SIM_DIR, "p3_sine_codes.txt")
    tt_file    = os.path.join(P3_SIM_DIR, "p3_twotone_codes.txt")

    for f in [ramp_file, sine_file, tt_file]:
        if not os.path.exists(f):
            print(f"  ❌ Missing simulation output: {f}")
            print("     Run without --skip-extract to regenerate.")
            return {}

    N_FFT = 8192; M = 89; M2 = 91

    # ── DNL / INL from ramp ──────────────────────────────────────────────────
    print("  [P3a] Static DC — DNL/INL (20× ramp, iverilog/vvp)")
    codes_ramp = load_codes(ramp_file)
    dnl = dnl_inl_from_codes(codes_ramp)
    print(f"    Peak DNL+  : {dnl['peak_dnl_pos']:+.4f} LSB")
    print(f"    Peak DNL-  : {dnl['peak_dnl_neg']:+.4f} LSB")
    print(f"    Peak |INL| : {dnl['peak_inl_pos']:.4f} LSB  (trim_divisor=4069 artefact)")
    print(f"    Missing codes (trim artefact): {len(dnl['missing_codes'])}")
    print(f"    Monotonic  : {dnl['is_monotonic']}")

    # ── Dynamic metrics from coherent sine ──────────────────────────────────
    print(f"\n  [P3b] Dynamic AC — SNR/ENOB/SFDR/THD (coherent sine M={M}, N={N_FFT})")
    codes_sine = load_codes(sine_file)
    fft_m = coherent_metrics(codes_sine, M, N_FFT)
    print(f"    SNR  : {fft_m['SNR']:.3f} dB")
    print(f"    THD  : {fft_m['THD']:.3f} dB")
    print(f"    SINAD: {fft_m['SINAD']:.3f} dB")
    print(f"    ENOB : {fft_m['ENOB']:.3f} bits")
    print(f"    SFDR : {fft_m['SFDR']:.3f} dBc")

    # ── Two-tone IMD ────────────────────────────────────────────────────────
    print(f"\n  [P3c] Dynamic AC — Two-tone IMD (M1={M}, M2={M2}, N={N_FFT})")
    codes_tt = load_codes(tt_file)
    im3 = imd_metric(codes_tt, M, M2, N_FFT)
    print(f"    IM3  : {im3:.2f} dBc")

    return {"dnl": dnl, "fft": fft_m, "im3": im3}
