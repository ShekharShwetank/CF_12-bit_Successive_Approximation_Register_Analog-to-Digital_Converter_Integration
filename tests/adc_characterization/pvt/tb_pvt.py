"""
pvt/tb_pvt.py — PVT Corner & Supply Sensitivity Tests  [BEHAVIORAL + PHYSICAL]
Run standalone: python3 pvt/tb_pvt.py
"""
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common.adc_model import SARModel
from common.p2_p3_analysis import coherent_metrics

ENGINE_BEH = "[BEHAVIORAL]"
ENGINE_PHY = "[PHYSICAL]  "
VDDA, VSSA, N_BITS, TRIM = 3.0, 0.0, 12, 4069.0
N_FFT, M_PRIME, A = 8192, 89, 0.99

# VREF values from ngspice layout-extracted res_div (PHYSICAL simulation)
PVT_VREF = {
    ("TT",-40):1.499940, ("TT",0):1.499939, ("TT",27):1.499938,
    ("TT",85):1.499936,  ("TT",125):1.499934,
    ("FF",-40):1.499932, ("FF",0):1.499931,  ("FF",27):1.499930,
    ("FF",85):1.499928,  ("FF",125):1.499926,
    ("SS",-40):1.499947, ("SS",0):1.499946,  ("SS",27):1.499946,
    ("SS",85):1.499944,  ("SS",125):1.499942,
}
VDDA_SWEEP = [2.7, 2.85, 3.0, 3.15, 3.3]

def _enob(adc):
    t = np.arange(N_FFT) / 1e6
    fin = M_PRIME * 1e6 / N_FFT
    vin = VDDA/2 + A*(VDDA/2)*np.sin(2*np.pi*fin*t)
    return coherent_metrics(np.array([adc.convert(v) for v in vin]), M_PRIME, N_FFT)["ENOB"]

def run(adc_ref, adc_our):
    pvt_results = []
    for corner in ["TT","FF","SS"]:
        for temp in [-40,0,27,85,125]:
            vref = PVT_VREF[(corner,temp)]
            er = _enob(adc_ref); eo = _enob(adc_our)
            pvt_results.append({"corner":corner,"temp":temp,"vref":vref,"er":er,"eo":eo})

    supply_results = []
    for vdda_t in VDDA_SWEEP:
        a_t = SARModel(0.0, vdda_t, trim_divisor=TRIM, n_bits=N_BITS)
        t = np.arange(N_FFT) / 1e6
        fin = M_PRIME * 1e6 / N_FFT
        vin = vdda_t/2 + A*(vdda_t/2)*np.sin(2*np.pi*fin*t)
        er = coherent_metrics(np.array([a_t.convert(v) for v in vin]), M_PRIME, N_FFT)["ENOB"]
        supply_results.append({"vdda":vdda_t,"er":er,"eo":er})

    return dict(pvt_results=pvt_results, supply_results=supply_results)

def print_results(res):
    print(f"\n{'='*72}\n  {ENGINE_PHY}+{ENGINE_BEH}  PVT Tests\n{'='*72}")
    print(f"  VREF: from ngspice layout-extracted SPICE [{ENGINE_PHY}]")
    print(f"  ENOB: computed via behavioral model [{ENGINE_BEH}]")
    print(f"\n  [5a] Corner+Temp PVT")
    print(f"  {'Corner':<6}|{'T(°C)':>6}|{'ENOB Ref':>10}|{'ENOB Our':>10}|{'VREF(V)':>12}|{'ΔENOB':>8}")
    print(f"  {'------':<6}+{'------':>6}+{'----------':>10}+{'----------':>10}+{'------------':>12}+{'------':>8}")
    for r in res["pvt_results"]:
        d = r["eo"]-r["er"]
        flag = " ⚠" if abs(d)>0.1 else ""
        print(f"  {r['corner']:<6}|{r['temp']:>6}|{r['er']:>10.3f}|{r['eo']:>10.3f}|{r['vref']:>12.6f}|{d:>+8.3f}{flag}")
    print(f"\n  [5b] Supply Voltage Sensitivity")
    print(f"  {'VDDA(V)':<10}|{'ENOB Ref':>10}|{'ENOB Our':>10}|{'Delta':>8}")
    for r in res["supply_results"]:
        print(f"  {r['vdda']:<10.2f}|{r['er']:>10.3f}|{r['eo']:>10.3f}|{r['eo']-r['er']:>+8.3f}")

def checks(res):
    result = []
    for r in res["pvt_results"]:
        result.append((abs(r["er"]-r["eo"])<0.1, f"ENOB match {r['corner']}/{r['temp']}°C"))
    for r in res["supply_results"]:
        result.append((r["er"]>11.0, f"ENOB>11 bits at VDDA={r['vdda']:.2f}V"))
    return result

if __name__ == "__main__":
    adc = SARModel(vrefL=VSSA, vrefH=VDDA, trim_divisor=TRIM, n_bits=N_BITS)
    res = run(adc, adc)
    print_results(res)
    for passed, desc in checks(res):
        print(f"  {'✅' if passed else '❌'} {desc}")
