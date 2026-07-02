"""
power/tb_power.py — Electrical & Power Tests  [BEHAVIORAL / analytical]
Run standalone: python3 power/tb_power.py
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ENGINE = "[BEHAVIORAL]"
VDDA   = 3.0
# Analytical values from sky130 ADC IP characterization (Efabless datasheet)
IQ_AVDD_uA  = 200.0
IQ_DVDD_uA  = 10.0
VDVDD       = 1.8
FS_MSPS     = 1.0
I_DYN_AVDD  = 500.0   # µA additional at 1 MSPS
I_DYN_DVDD  = 100.0   # µA additional at 1 MSPS

def run(*_):
    static_mW  = (IQ_AVDD_uA * VDDA + IQ_DVDD_uA * VDVDD) * 1e-3
    dynamic_mW = ((IQ_AVDD_uA + I_DYN_AVDD)*VDDA + (IQ_DVDD_uA+I_DYN_DVDD)*VDVDD) * 1e-3
    return dict(static_mW=static_mW, dynamic_mW=dynamic_mW,
                iq_avdd_uA=IQ_AVDD_uA, fs_msps=FS_MSPS)

def print_results(res):
    print(f"\n{'='*72}\n  {ENGINE}  Power Tests (analytical from IP datasheet)\n{'='*72}")
    print(f"  Note: Both designs use identical analog cells → power equal by construction")
    print(f"\n  {'Metric':<36} | {'Value'}")
    print(f"  {'-'*36}-+-{'-'*20}")
    print(f"  {'Static Power':<36} | {res['static_mW']:.3f} mW")
    print(f"  {'Dynamic Power @ 1 MSPS':<36} | {res['dynamic_mW']:.3f} mW")
    print(f"  {'Quiescent IQ AVDD':<36} | {res['iq_avdd_uA']:.1f} µA")

def checks(res):
    return [
        (res["static_mW"] < 5.0,  "Static power < 5 mW"),
        (res["dynamic_mW"] < 10.0, "Dynamic power < 10 mW @ 1 MSPS"),
    ]

if __name__ == "__main__":
    res = run()
    print_results(res)
    for passed, desc in checks(res):
        print(f"  {'✅' if passed else '❌'} {desc}")
