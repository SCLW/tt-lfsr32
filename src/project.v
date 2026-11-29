/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * Dual cross-coupled LFSR — Lunetta-style sound generator.
 * Part of the PRNG multichannel project (https://github.com/SCLW/hardware-lfsr).
 *
 * Two 32-stage XNOR LFSRs (A, B), each stepped by its own external clock
 * (e.g. a CD40106 oscillator with a pot). Each LFSR has a length mux and a
 * tap mux; their 5 select bits come from the OTHER LFSR:
 *   A's tap    <- B stages 1-5     A's length <- B stages 6-10
 *   B's tap    <- A stages 1-5     B's length <- A stages 6-10
 * Four HOLD inputs freeze the current select value of each mux.
 *
 * Coupling (REF low): EXT_A on uio[0] and EXT_B on uio[1] gate the feedback
 * of A and B: new bit = (end XNOR tap) AND EXT. Connect them to outputs of
 * another board (OUT_A, OUT_B, A XOR B) to cascade boards. Open EXT pins
 * need a pull-up on the board (EXT = 1 = no effect). A register that is all
 * zeros ignores EXT (zero rescue), so closed loops of boards cannot die.
 *
 * Reference mode (REF high, for comparisons with other implementations):
 *   EXT is ignored. All four muxes use the config register, i.e. the four
 *   hold registers chained into 20 bits {lenA, tapA, lenB, tapB}, shifted in
 *   MSB first from DATA on rising CFG_CLK.
 *   LOAD high: stage 1 of both LFSRs takes DATA instead of the feedback on
 *   each of their steps, so any register state can be clocked in.
 *
 * Pin map:
 *   ui_in[0]  CLK_A        ui_in[4]  HOLD_LEN_B
 *   ui_in[1]  CLK_B        ui_in[5]  HOLD_TAP_B
 *   ui_in[2]  HOLD_LEN_A   ui_in[6]  REF
 *   ui_in[3]  HOLD_TAP_A   ui_in[7]  DATA (REF high)
 *   uio[0]    EXT_A (REF low) / CFG_CLK (REF high)
 *   uio[1]    EXT_B (REF low) / LOAD    (REF high)
 *   uo_out[0] OUT_A   uo_out[1] OUT_B   uo_out[2] OUT_A XOR OUT_B
 *   uo_out[7:3]  A stages 14, 11, 8, 5, 2
 *   uio_out[7:2] A stages 32, 29, 26, 23, 20, 17
 * All inputs pass through 2-flip-flop synchronizers on clk.
 */

`default_nettype none

module tt_um_sclw_dual_lfsr (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  // ---------------------------------------------------------------- inputs
  // 2-flip-flop synchronizers for all asynchronous inputs
  wire [9:0] raw = {uio_in[1:0], ui_in};
  reg  [9:0] sync1, sync2;
  always @(posedge clk) begin
    if (!rst_n) begin
      sync1 <= 10'd0;
      sync2 <= 10'd0;
    end else begin
      sync1 <= raw;
      sync2 <= sync1;
    end
  end

  wire clk_a    = sync2[0];
  wire clk_b    = sync2[1];
  wire hold_len_a = sync2[2];
  wire hold_tap_a = sync2[3];
  wire hold_len_b = sync2[4];
  wire hold_tap_b = sync2[5];
  wire ref_mode = sync2[6];
  wire data     = sync2[7];
  wire cfg_clk  = sync2[8];            // same pin as EXT_A
  wire load_pin = sync2[9];            // same pin as EXT_B

  // coupling gates only in play mode, LOAD only in reference mode
  wire ext_a    = ref_mode | sync2[8];
  wire ext_b    = ref_mode | sync2[9];
  wire load     = ref_mode & load_pin;

  // rising-edge detection for the three clock inputs
  reg [2:0] prev;
  always @(posedge clk) begin
    if (!rst_n)
      prev <= 3'd0;
    else
      prev <= {cfg_clk, clk_b, clk_a};
  end
  wire step_a   = clk_a   & ~prev[0];
  wire step_b   = clk_b   & ~prev[1];
  wire cfg_step = cfg_clk & ~prev[2];

  // ---------------------------------------------------------------- LFSRs
  wire [31:0] qa, qb;
  wire        out_a, out_b;

  // live select values, wired from the other LFSR
  wire [4:0] live_len_a = qb[9:5];
  wire [4:0] live_tap_a = qb[4:0];
  wire [4:0] live_len_b = qa[9:5];
  wire [4:0] live_tap_b = qa[4:0];

  // hold / config registers: track the live value unless held; in REF mode
  // they form a 20-bit shift chain loaded from DATA on CFG_CLK
  reg [4:0] r_len_a, r_tap_a, r_len_b, r_tap_b;
  always @(posedge clk) begin
    if (!rst_n) begin
      r_len_a <= 5'd0;
      r_tap_a <= 5'd0;
      r_len_b <= 5'd0;
      r_tap_b <= 5'd0;
    end else if (ref_mode) begin
      if (cfg_step)
        {r_len_a, r_tap_a, r_len_b, r_tap_b} <= {r_len_a[3:0], r_tap_a, r_len_b, r_tap_b, data};
    end else begin
      if (!hold_len_a) r_len_a <= live_len_a;
      if (!hold_tap_a) r_tap_a <= live_tap_a;
      if (!hold_len_b) r_len_b <= live_len_b;
      if (!hold_tap_b) r_tap_b <= live_tap_b;
    end
  end

  wire [4:0] len_a = (ref_mode | hold_len_a) ? r_len_a : live_len_a;
  wire [4:0] tap_a = (ref_mode | hold_tap_a) ? r_tap_a : live_tap_a;
  wire [4:0] len_b = (ref_mode | hold_len_b) ? r_len_b : live_len_b;
  wire [4:0] tap_b = (ref_mode | hold_tap_b) ? r_tap_b : live_tap_b;

  xlfsr lfsr_a (
      .clk    (clk),
      .rst_n  (rst_n),
      .step   (step_a),
      .len_sel(len_a),
      .tap_sel(tap_a),
      .ext    (ext_a),
      .load   (load),
      .data   (data),
      .q      (qa),
      .out    (out_a)
  );

  xlfsr lfsr_b (
      .clk    (clk),
      .rst_n  (rst_n),
      .step   (step_b),
      .len_sel(len_b),
      .tap_sel(tap_b),
      .ext    (ext_b),
      .load   (load),
      .data   (data),
      .q      (qb),
      .out    (out_b)
  );

  // ---------------------------------------------------------------- outputs
  assign uo_out  = {qa[13], qa[10], qa[7], qa[4], qa[1], out_a ^ out_b, out_b, out_a};
  assign uio_out = {qa[31], qa[28], qa[25], qa[22], qa[19], qa[16], 2'b00};
  assign uio_oe  = 8'b1111_1100;

  // list unused inputs to prevent warnings
  wire _unused = &{ena, uio_in[7:2], 1'b0};

endmodule
