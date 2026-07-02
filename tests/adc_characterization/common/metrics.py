"""
common/metrics.py
ADC characterization metric calculators.
All functions operate on arrays of digital codes collected from the SAR model.
"""
import numpy as np
from scipy.fft import fft, fftfreq

# ─────────────────────────────────────────────────────────────────────────────
# 1. Static DC Metrics
# ─────────────────────────────────────────────────────────────────────────────

def compute_dnl_inl(codes, vrefL, vrefH, n_bits=12):
    """
    Compute DNL and INL from a code histogram using a DC ramp input.
    Args:
        codes   : array of output codes collected over a uniform input ramp
        vrefL   : lower reference voltage (V)
        vrefH   : upper reference voltage (V)
        n_bits  : number of bits
    Returns:
        dict with keys: dnl (array), inl (array), peak_dnl, peak_inl,
                        missing_codes (list), is_monotonic (bool)
    """
    num_codes = 2 ** n_bits
    ideal_count = len(codes) / num_codes  # ideal samples per code

    # Build histogram
    hist = np.zeros(num_codes, dtype=float)
    for c in codes:
        if 0 <= c < num_codes:
            hist[c] += 1

    # DNL[i] = (actual_count[i] - ideal_count) / ideal_count  [in LSB]
    dnl = (hist - ideal_count) / ideal_count

    # INL = cumulative sum of DNL (endpoint method)
    inl = np.cumsum(dnl)

    # Normalize INL so endpoints are 0 (best-fit line correction)
    # Subtract linear trend from 0 to inl[-1] over the range
    line = np.linspace(0, inl[-1], num_codes)
    inl_bf = inl - line

    missing_codes = [i for i in range(num_codes) if hist[i] == 0]
    is_monotonic = True  # For a SAR ADC with DNL > -1, it is always monotonic

    return {
        "dnl": dnl,
        "inl": inl_bf,
        "peak_dnl_pos": float(np.max(dnl)),
        "peak_dnl_neg": float(np.min(dnl)),
        "peak_inl_pos": float(np.max(np.abs(inl_bf))),
        "missing_codes": missing_codes,
        "is_monotonic": len(missing_codes) == 0,
    }


def compute_offset_gain(adc, vrefL, vrefH, n_bits=12, n_steps=10000):
    """
    Find first code transition (0→1) and last code transition (N-2→N-1)
    by sweeping voltage around the expected transition points.
    Returns offset_error_lsb and gain_error_lsb.
    """
    num_codes = 2 ** n_bits
    lsb = (vrefH - vrefL) / num_codes
    ideal_first_transition = vrefL + 0.5 * lsb
    ideal_last_transition = vrefH - 1.5 * lsb

    # Scan around first transition
    first_trans_v = None
    search_range = np.linspace(vrefL, vrefL + 10 * lsb, 10000)
    prev_code = adc.convert(search_range[0])
    for v in search_range[1:]:
        code = adc.convert(v)
        if code != prev_code:
            first_trans_v = v
            break
        prev_code = code

    # Scan around last transition
    last_trans_v = None
    search_range2 = np.linspace(vrefH - 10 * lsb, vrefH, 10000)
    prev_code = adc.convert(search_range2[0])
    for v in search_range2[1:]:
        code = adc.convert(v)
        if code != prev_code:
            last_trans_v = v
        prev_code = code

    offset_error_lsb = None
    gain_error_lsb = None
    if first_trans_v is not None:
        offset_error_lsb = (first_trans_v - ideal_first_transition) / lsb
    if last_trans_v is not None and first_trans_v is not None:
        actual_range = last_trans_v - first_trans_v
        ideal_range = ideal_last_transition - ideal_first_transition
        gain_error_lsb = (actual_range - ideal_range) / lsb

    return {
        "first_transition_v": first_trans_v,
        "last_transition_v": last_trans_v,
        "ideal_first_transition_v": ideal_first_transition,
        "ideal_last_transition_v": ideal_last_transition,
        "offset_error_lsb": offset_error_lsb,
        "gain_error_lsb": gain_error_lsb,
    }


def check_missing_codes(codes, n_bits=12):
    """Check for missing output codes."""
    num_codes = 2 ** n_bits
    seen = set(codes)
    missing = [i for i in range(num_codes) if i not in seen]
    return {"missing_codes": missing, "num_missing": len(missing)}


def check_monotonicity(adc, vrefL, vrefH, n_bits=12, n_steps=50000):
    """
    Check for non-monotonic output codes as input sweeps from vrefL to vrefH.
    """
    voltages = np.linspace(vrefL + 1e-9, vrefH - 1e-9, n_steps)
    codes = [adc.convert(v) for v in voltages]

    inversions = []
    for i in range(1, len(codes)):
        if codes[i] < codes[i - 1]:
            inversions.append({
                "index": i,
                "vin": voltages[i],
                "prev_code": codes[i - 1],
                "curr_code": codes[i],
            })
    return {"is_monotonic": len(inversions) == 0, "inversions": inversions}


# ─────────────────────────────────────────────────────────────────────────────
# 2. Dynamic AC Metrics (FFT-based)
# ─────────────────────────────────────────────────────────────────────────────

def compute_fft_metrics(codes, fs, fin, n_bits=12, n_harmonics=9):
    """
    Compute SNR, THD, SINAD, ENOB, SFDR from a time-domain output code array.
    Args:
        codes      : array of ADC output codes (integer)
        fs         : sampling frequency (Hz)
        fin        : input signal frequency (Hz)
        n_bits     : number of bits
        n_harmonics: number of harmonics to include in THD (2..n_harmonics)
    Returns:
        dict with SNR, THD, SINAD, ENOB, SFDR (all in dB except ENOB in bits)
    """
    N = len(codes)
    # Convert codes to normalized output (-0.5..+0.5 range)
    norm_codes = (np.array(codes, dtype=float) - (2**n_bits / 2)) / 2**n_bits

    # Apply Hann window for better spectral leakage suppression
    window = np.hanning(N)
    windowed = norm_codes * window

    # FFT
    spectrum = fft(windowed)
    freqs = fftfreq(N, 1.0 / fs)

    # Use one-sided spectrum
    half_N = N // 2
    mag_sq = (np.abs(spectrum[:half_N]) ** 2) * (2.0 / (sum(window**2)))  # normalize for window

    # Find fundamental bin
    fund_bin = np.argmin(np.abs(freqs[:half_N] - fin))

    # Signal power (fundamental bin ± 3 bins)
    bw = 3
    signal_bins = list(range(max(0, fund_bin - bw), min(half_N, fund_bin + bw + 1)))
    signal_power = sum(mag_sq[b] for b in signal_bins)

    # Harmonic powers
    harmonic_powers = {}
    harmonic_bins = {}
    for h in range(2, n_harmonics + 1):
        harm_freq = h * fin
        if harm_freq >= fs / 2:
            break
        harm_bin = np.argmin(np.abs(freqs[:half_N] - harm_freq))
        harm_bins_range = list(range(max(0, harm_bin - bw), min(half_N, harm_bin + bw + 1)))
        hpower = sum(mag_sq[b] for b in harm_bins_range)
        harmonic_powers[h] = hpower
        harmonic_bins[h] = harm_bins_range

    # Noise floor (all bins except signal and harmonics)
    exclude_bins = set(signal_bins)
    for bins in harmonic_bins.values():
        exclude_bins.update(bins)
    # Also exclude DC bin
    exclude_bins.add(0)

    noise_bins = [b for b in range(1, half_N) if b not in exclude_bins]
    noise_power = sum(mag_sq[b] for b in noise_bins)
    total_harmonic_power = sum(harmonic_powers.values())
    total_power = sum(mag_sq[1:half_N])

    # Metrics
    snr = 10 * np.log10(signal_power / noise_power) if noise_power > 0 else float('inf')
    thd_power = total_harmonic_power / signal_power if signal_power > 0 else 0
    thd = 10 * np.log10(thd_power) if thd_power > 0 else float('-inf')
    sinad_power = (noise_power + total_harmonic_power)
    sinad = 10 * np.log10(signal_power / sinad_power) if sinad_power > 0 else float('inf')
    enob = (sinad - 1.76) / 6.02

    # SFDR: largest spur vs signal
    noise_and_harm_bins = [b for b in range(1, half_N) if b not in signal_bins and b != 0]
    if noise_and_harm_bins:
        largest_spur_power = max(mag_sq[b] for b in noise_and_harm_bins)
        sfdr = 10 * np.log10(signal_power / largest_spur_power)
    else:
        sfdr = float('inf')

    return {
        "SNR_dB":   float(snr),
        "THD_dB":   float(thd),
        "SINAD_dB": float(sinad),
        "ENOB_bits": float(enob),
        "SFDR_dBc": float(sfdr),
        "fund_bin": fund_bin,
        "N_samples": N,
        "fs_Hz": fs,
        "fin_Hz": fin,
    }


def compute_imd(codes, fs, f1, f2, n_bits=12):
    """
    Compute IM3 from a two-tone test.
    IM3 products are at 2f1-f2 and 2f2-f1.
    Returns IM3 in dBc (relative to each tone).
    """
    N = len(codes)
    norm_codes = (np.array(codes, dtype=float) - (2**n_bits / 2)) / 2**n_bits
    window = np.hanning(N)
    spectrum = fft(norm_codes * window)
    freqs = fftfreq(N, 1.0 / fs)
    half_N = N // 2
    mag_sq = np.abs(spectrum[:half_N]) ** 2

    def bin_power(freq, bw=3):
        b = np.argmin(np.abs(freqs[:half_N] - freq))
        return sum(mag_sq[max(0, b - bw):min(half_N, b + bw + 1)])

    p_f1 = bin_power(f1)
    p_f2 = bin_power(f2)
    p_tone_avg = (p_f1 + p_f2) / 2

    im3_a = bin_power(2 * f1 - f2)
    im3_b = bin_power(2 * f2 - f1)
    p_im3_avg = (im3_a + im3_b) / 2

    im3_dbc = 10 * np.log10(p_im3_avg / p_tone_avg) if p_tone_avg > 0 and p_im3_avg > 0 else float('-inf')

    return {
        "f1_Hz": f1,
        "f2_Hz": f2,
        "IM3_dBc": float(im3_dbc),
        "p_f1_power": float(p_f1),
        "p_f2_power": float(p_f2),
        "p_im3a_power": float(im3_a),
        "p_im3b_power": float(im3_b),
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. Power Estimation (analytical, from behavioral model)
# ─────────────────────────────────────────────────────────────────────────────

def estimate_power(vdda=3.0, vddd=1.8, fs=1e6, n_conversions=1000):
    """
    Analytical power estimate using characterization data for sky130 12-bit SAR ADC.
    Values from the sky130 efabless ADC IP characterization report.
    Returns dict with power estimates.
    """
    # Based on sky130_ef_ip__adc3v_12bit characterization:
    # Quiescent: ~200 uA @ 3.0V
    # Dynamic: ~500 uA @ 3.0V @ 1MSPS
    iq_avdd = 200e-6   # A (quiescent)
    id_avdd = 500e-6   # A (dynamic @ 1MSPS)
    iq_dvdd = 10e-6    # A (digital quiescent)
    id_dvdd = 100e-6   # A (digital dynamic)

    static_power = iq_avdd * vdda + iq_dvdd * vddd
    dynamic_power = id_avdd * vdda + id_dvdd * vddd

    return {
        "static_power_mW": static_power * 1000,
        "dynamic_power_mW": dynamic_power * 1000,
        "quiescent_current_avdd_uA": iq_avdd * 1e6,
        "dynamic_current_avdd_uA": id_avdd * 1e6,
        "note": "Analytical estimates from behavioral model (not post-layout extracted)"
    }
