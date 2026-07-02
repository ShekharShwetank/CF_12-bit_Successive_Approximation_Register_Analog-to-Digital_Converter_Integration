`default_nettype none

module adc_wb_wrapper (
`ifdef USE_POWER_PINS
    inout VPWR,
    inout VGND,
    inout AVPWR,
    inout AVGND,
`endif
    input wire        clk_i,
    input wire        rst_i,
    input wire [31:0] adr_i,
    input wire [31:0] dat_i,
    output wire [31:0] dat_o,
    input wire [3:0]  sel_i,
    input wire        cyc_i,
    input wire        stb_i,
    output reg        ack_o,
    input wire        we_i,
    input wire        adc_in
);

    localparam CTRL_REG_OFFSET   = 16'h0000;
    localparam STATUS_REG_OFFSET = 16'h0004;
    localparam DATA_REG_OFFSET   = 16'h0008;
    localparam CONFIG_REG_OFFSET = 16'h000C;

    wire clk = clk_i;
    wire rst_n = ~rst_i;

    wire wb_valid = cyc_i & stb_i;
    wire wb_we = we_i & wb_valid;
    wire wb_re = ~we_i & wb_valid;

    reg [31:0] ctrl_reg;
    reg [31:0] config_reg;
    wire [31:0] status_reg;
    wire [31:0] data_reg;

    wire soc = ctrl_reg[0];
    wire adc_en = ctrl_reg[1];
    wire ena_follower_amp = ctrl_reg[2];
    wire [3:0] swidth = config_reg[3:0];

    wire [11:0] adc_data;
    wire eoc;
    wire sample_n;
    wire dac_rst;
    wire adc_cmp;

    assign status_reg = {30'b0, eoc, 1'b0};
    assign data_reg = {20'b0, adc_data};

    sar_ctrl #(
        .SIZE(12)
    ) i_sar_ctrl (
        .clk(clk),
        .rst_n(rst_n),
        .soc(soc),
        .cmp(adc_cmp),
        .en(adc_en),
        .swidth(swidth),
        .sample_n(sample_n),
        .data(adc_data),
        .eoc(eoc),
        .dac_rst(dac_rst)
    );

    ADC_TOP i_adc_top (
`ifdef USE_POWER_PINS
        .AVPWR(AVPWR),
        .AVGND(AVGND),
        .DVPWR(VPWR),
        .DVGND(VGND),
`endif
        .adc_in(adc_in),
        .ena_follower_amp(ena_follower_amp),
        .ena_adc(adc_en),
        .adc_reset(dac_rst),
        .adc_hold(sample_n),
        .adc_dac_val(adc_data),
        .adc_cmp(adc_cmp)
    );

    always @(posedge clk or posedge rst_i) begin
        if (rst_i) begin
            ctrl_reg <= 32'b0;
            config_reg <= 32'h4;
        end else if (wb_we) begin
            case (adr_i[15:0])
                CTRL_REG_OFFSET: begin
                    if (sel_i[0]) ctrl_reg[7:0] <= dat_i[7:0];
                    if (sel_i[1]) ctrl_reg[15:8] <= dat_i[15:8];
                    if (sel_i[2]) ctrl_reg[23:16] <= dat_i[23:16];
                    if (sel_i[3]) ctrl_reg[31:24] <= dat_i[31:24];
                end
                CONFIG_REG_OFFSET: begin
                    if (sel_i[0]) config_reg[7:0] <= dat_i[7:0];
                    if (sel_i[1]) config_reg[15:8] <= dat_i[15:8];
                    if (sel_i[2]) config_reg[23:16] <= dat_i[23:16];
                    if (sel_i[3]) config_reg[31:24] <= dat_i[31:24];
                end
            endcase
        end
    end

    reg [31:0] dat_o_reg;
    always @(*) begin
        case (adr_i[15:0])
            CTRL_REG_OFFSET:   dat_o_reg = ctrl_reg;
            STATUS_REG_OFFSET: dat_o_reg = status_reg;
            DATA_REG_OFFSET:   dat_o_reg = data_reg;
            CONFIG_REG_OFFSET: dat_o_reg = config_reg;
            default:           dat_o_reg = 32'hDEADBEEF;
        endcase
    end

    assign dat_o = dat_o_reg;

    always @(posedge clk or posedge rst_i) begin
        if (rst_i)
            ack_o <= 1'b0;
        else if (wb_valid && !ack_o)
            ack_o <= 1'b1;
        else
            ack_o <= 1'b0;
    end

endmodule

`default_nettype wire
