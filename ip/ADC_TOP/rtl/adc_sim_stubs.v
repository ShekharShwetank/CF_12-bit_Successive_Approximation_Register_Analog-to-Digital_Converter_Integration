`default_nettype none

module res_div(
    inout vdda,
    inout vssa,
    inout vsub,
    inout vref
);
    // Stub module for simulation
endmodule

module follower_amp(
    inout vdd,
    inout vss,
    inout vsub,
    input in,
    output out,
    input ena
);
    // Stub module for simulation  
    assign out = in;
endmodule

`default_nettype wire
