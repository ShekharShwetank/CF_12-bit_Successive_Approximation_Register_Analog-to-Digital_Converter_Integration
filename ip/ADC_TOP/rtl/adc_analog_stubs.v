`default_nettype none

module res_div (
    inout vdda,
    inout vssa,
    inout vsub,
    output vref
);
    assign vref = 1'b0;
endmodule

module follower_amp (
    inout vdd,
    inout vss,
    inout vsub,
    input in,
    output out,
    input ena
);
    assign out = ena ? in : 1'b0;
endmodule

module sky130_ef_ip__adc3v_12bit (
    inout vccd,
    inout vssd,
    inout vdda,
    inout vssa,
    input adc_trim,
    input adc_vCM,
    input adc_vrefL,
    input adc_vrefH,
    input adc_in,
    input adc_ena,
    input adc_reset,
    input adc_hold,
    input [11:0] adc_dac_val,
    output reg adc_comp_out
);

    always @(posedge adc_hold or posedge adc_reset) begin
        if (adc_reset)
            adc_comp_out <= 1'b0;
        else if (adc_ena && adc_hold)
            adc_comp_out <= adc_dac_val[0];
    end

endmodule

`default_nettype wire
