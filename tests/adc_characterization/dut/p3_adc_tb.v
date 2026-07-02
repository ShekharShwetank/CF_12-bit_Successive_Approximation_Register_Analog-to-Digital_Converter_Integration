// P3 Hybrid Mixed-Signal Testbench
// Instantiates the ACTUAL Efabless RTL:
//   - sky130_ef_ip__adc3v_12bit.v  (analog comparator + DAC model — Efabless licensed)
//   - sar_ctrl.v                   (actual SAR digital controller RTL)
// Drives a DC ramp / sine via real-valued ports.
// Dumps codes to a file for Python post-processing.
`timescale 1ns/1ps
`default_nettype none

module adc_tb;

// ── Parameters ─────────────────────────────────────────────────────────────
parameter integer N_BITS   = 12;
parameter integer N_CODES  = 4096;
parameter real    CLK_HALF = 5.0;   // 5 ns half-period = 100 MHz clock
parameter real    VDDA     = 3.0;
parameter real    VSSA     = 0.0;
parameter real    TRIM     = 4069.0;
parameter integer SWIDTH   = 4;     // sample hold width in clock cycles

// ── Clock & Reset ───────────────────────────────────────────────────────────
reg clk = 0;
always #(CLK_HALF) clk = ~clk;

reg rst_n = 0;
initial begin
    rst_n = 0;
    repeat(4) @(posedge clk);
    rst_n = 1;
end

// ── Analog signals (real) ───────────────────────────────────────────────────
real  vin_real   = 0.0;

// ── SAR controller wires ────────────────────────────────────────────────────
reg         soc       = 0;
reg         en        = 1;
wire        sample_n;
wire [11:0] dac_val;
wire        eoc;
wire        dac_rst;
wire        comp_out;

// ── ADC IP wires ────────────────────────────────────────────────────────────
// hold = ~sample_n (hold when not sampling)
wire        hold = ~sample_n;

// ── DUT: SAR controller (SIZE=12) ───────────────────────────────────────────
sar_ctrl #(.SIZE(12)) u_sar (
    .clk      (clk),
    .rst_n    (rst_n),
    .soc      (soc),
    .cmp      (comp_out),
    .en       (en),
    .swidth   (SWIDTH[3:0]),
    .sample_n (sample_n),
    .data     (dac_val),
    .eoc      (eoc),
    .dac_rst  (dac_rst)
);

// ── DUT: Efabless 12-bit ADC analog model ───────────────────────────────────
sky130_ef_ip__adc3v_12bit #(.FUNCTIONAL(1)) u_adc (
    .adc_trim       (TRIM),
    .adc_vCM        (VDDA / 2.0),
    .adc_vrefL      (VSSA),
    .adc_vrefH      (VDDA),
    .adc0           (vin_real),
    .adc0_ena       (1'b1),
    .adc0_reset     (1'b0),
    .adc0_hold      (hold),
    .adc0_dac_val_0 (dac_val),
    .adc0_comp_out  (comp_out)
);

// ── Conversion task ─────────────────────────────────────────────────────────
integer code_out;
task do_conversion;
    input real vin;
    begin
        vin_real = vin;
        @(posedge clk); #1;
        soc = 1;
        @(posedge clk); #1;
        soc = 0;
        // Wait for end-of-conversion
        @(posedge eoc);
        @(posedge clk); #1;
        code_out = dac_val;
    end
endtask

// ── Output file ─────────────────────────────────────────────────────────────
integer fd;
integer i;
real    vin_step;
real    vin_v;

// ── TEST MODE selection via plusargs ────────────────────────────────────────
// +RAMP        → DC ramp (DNL/INL)
// +SINE=M,N,A  → Coherent sine (SNR/ENOB), M=bin, N=FFT pts, A=amplitude
// +TWOTONE     → Two-tone IMD
integer  TEST_RAMP  = 0;
integer  TEST_SINE  = 0;
integer  TEST_ITWOT = 0;
integer  M_BIN      = 89;
integer  N_FFT      = 8192;
real     A_AMP      = 0.99;
integer  M_BIN2     = 91;

initial begin
    if ($test$plusargs("RAMP"))    TEST_RAMP  = 1;
    if ($test$plusargs("SINE"))    TEST_SINE  = 1;
    if ($test$plusargs("TWOTONE")) TEST_ITWOT = 1;
    if (!TEST_RAMP && !TEST_SINE && !TEST_ITWOT) begin
        TEST_RAMP = 1; TEST_SINE = 1;  // default: run both
    end
end

// ── MAIN ────────────────────────────────────────────────────────────────────
integer n_ramp_pts;
real    pi;
real    f1_phase, f2_phase;

initial begin
    pi = 3.14159265358979;
    wait (rst_n);
    @(posedge clk);

    // ── DC RAMP TEST ────────────────────────────────────────────────────────
    if (TEST_RAMP) begin
        fd = $fopen("p3_ramp_codes.txt", "w");
        n_ramp_pts = 20 * N_CODES;       // 20x oversampled
        vin_step   = (VDDA - VSSA - 2e-4) / (n_ramp_pts - 1);
        $fdisplay(fd, "# P3 DC RAMP: %0d pts, VDDA=%.2f", n_ramp_pts, VDDA);
        for (i = 0; i < n_ramp_pts; i = i + 1) begin
            vin_v = VSSA + 1e-4 + i * vin_step;
            do_conversion(vin_v);
            $fdisplay(fd, "%0d %0.6f", code_out, vin_v);
        end
        $fclose(fd);
        $display("RAMP done: %0d conversions", n_ramp_pts);
    end

    // ── COHERENT SINE TEST ──────────────────────────────────────────────────
    if (TEST_SINE) begin
        fd = $fopen("p3_sine_codes.txt", "w");
        $fdisplay(fd, "# P3 SINE: M=%0d N=%0d A=%.3f VDDA=%.2f", M_BIN, N_FFT, A_AMP, VDDA);
        for (i = 0; i < N_FFT; i = i + 1) begin
            f1_phase = 2.0 * pi * M_BIN * i / N_FFT;
            vin_v = (VDDA/2.0) + A_AMP * (VDDA/2.0) * $sin(f1_phase);
            do_conversion(vin_v);
            $fdisplay(fd, "%0d %0.6f", code_out, vin_v);
        end
        $fclose(fd);
        $display("SINE done: %0d conversions", N_FFT);
    end

    // ── TWO-TONE IMD TEST ───────────────────────────────────────────────────
    if (TEST_ITWOT) begin
        fd = $fopen("p3_twotone_codes.txt", "w");
        $fdisplay(fd, "# P3 TWOTONE: M1=%0d M2=%0d N=%0d VDDA=%.2f", M_BIN, M_BIN2, N_FFT, VDDA);
        for (i = 0; i < N_FFT; i = i + 1) begin
            f1_phase = 2.0 * pi * M_BIN  * i / N_FFT;
            f2_phase = 2.0 * pi * M_BIN2 * i / N_FFT;
            vin_v = (VDDA/2.0) + 0.45*(VDDA/2.0)*($sin(f1_phase)+$sin(f2_phase));
            do_conversion(vin_v);
            $fdisplay(fd, "%0d %0.6f", code_out, vin_v);
        end
        $fclose(fd);
        $display("TWOTONE done: %0d conversions", N_FFT);
    end

    $display("ALL DONE");
    $finish;
end

// Timeout watchdog
initial begin
    #100_000_000;  // 100ms sim limit
    $display("TIMEOUT");
    $finish;
end

endmodule
`default_nettype wire
