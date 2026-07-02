"""
common/adc_model.py
SAR ADC simulation engine using the post-layout behavioral model equation.
Implements the 12-bit successive approximation register (SAR) algorithm
using the behavioral model: dac_value = vrefL + dac_val * (vrefH - vrefL) / 4069.0
(4069.0 is the trim constant baked into sky130_ef_ip__adc3v_12bit.v)
"""

class SARModel:
    """
    12-bit SAR ADC behavioral model.
    Parameters:
        vrefL   - lower reference voltage (V). Default 0.0 V.
        vrefH   - upper reference voltage (V). Default 3.0 V.
        vref_cm - common-mode (bias) voltage from res_div (V). Not used in
                  the comparator logic but stored for documentation.
        trim_divisor - ADC trim constant (4069.0 from the behavioral model).
        n_bits  - number of bits (12 for sky130_ef_ip__adc3v_12bit).
    """
    def __init__(self, vrefL=0.0, vrefH=3.0, vref_cm=1.4999, trim_divisor=4069.0, n_bits=12):
        self.vrefL = vrefL
        self.vrefH = vrefH
        self.vref_cm = vref_cm
        self.trim_divisor = trim_divisor
        self.n_bits = n_bits
        self.full_scale = 2 ** n_bits  # 4096

    def _comparator(self, held_value, dac_val):
        """
        Behavioral model comparator.
        dac_value = vrefL + dac_val * (vrefH - vrefL) / 4069.0
        adc0_comp_out = 1 if held_value > dac_value else 0
        """
        dac_value = self.vrefL + dac_val * (self.vrefH - self.vrefL) / self.trim_divisor
        return 1 if held_value > dac_value else 0

    def convert(self, vin):
        """
        Run 12-bit SAR conversion for analog input voltage vin.
        Returns 12-bit digital code (integer 0..4095).
        """
        code = 0
        # SAR binary search: start from MSB
        for bit in range(self.n_bits - 1, -1, -1):
            trial_code = code | (1 << bit)
            comp_out = self._comparator(vin, trial_code)
            if comp_out:  # held_value > dac_value → keep bit
                code = trial_code
            # else: clear bit (don't set it)
        return code

    def code_to_voltage(self, code):
        """
        Convert a digital output code back to the ideal analog input voltage.
        (ideal 1 LSB = (vrefH - vrefL) / full_scale)
        """
        lsb = (self.vrefH - self.vrefL) / self.full_scale
        return self.vrefL + code * lsb

    @property
    def lsb_voltage(self):
        return (self.vrefH - self.vrefL) / self.full_scale

    def __repr__(self):
        return (f"SARModel(n={self.n_bits}bit, vrefL={self.vrefL:.3f}V, "
                f"vrefH={self.vrefH:.3f}V, trim={self.trim_divisor}, "
                f"vref_cm={self.vref_cm:.6f}V)")
