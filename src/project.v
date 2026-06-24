/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * LFSR Lunetta sound generator — custom-silicon stage of the PRNG
 * multichannel project (https://github.com/SCLW/hardware-lfsr).
 *
 * 32-stage XOR-feedback LFSR, two 32-channel multiplexers with parallel
 * 5-bit select inputs (ADG732 style, no CPU required), clock divider for
 * pitch, all-zero lock-up elimination, and 7 fixed phase-shifted register
 * taps as parallel outputs for multichannel use.
 *
 * Pin map (parallel control):
 *   ui_in[4:0]  FB_SEL   MUX A select: second feedback tap (stage 1..32)
 *   ui_in[7:5]  RATE     clock divider select, low 3 bits (pitch)
 *   uio_in[4:0] OUT_SEL  MUX B select: register stage driven to MUX_OUT
 *   uio_in[5]   FREEZE   stop feedback, rotate stored bits (loop mode)
 *   uio_in[6]   INJECT   force a 1 into the feedback (disturb/seed)
 *   uio_in[7]   RATE3    divider range extension (x256)
 *   uo_out[7]   MUX_OUT  selected bit -> TT Audio Pmod / speaker
 *   uo_out[6:0] TAP4..TAP28  stages 4,8,12,16,20,24,28 in parallel
 */

`default_nettype none

module tt_um_sclw_lfsr32 (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  // control inputs
  wire [4:0] fb_sel  = ui_in[4:0];
  wire [3:0] rate    = {uio_in[7], ui_in[7:5]};
  wire [4:0] out_sel = uio_in[4:0];
  wire       freeze  = uio_in[5];
  wire       inject  = uio_in[6];

  // FREEZE+INJECT both high = MOD mode. In MOD mode the FB_SEL switches
  // become an LFO routing matrix for the 8-bit modulator LFSR:
  //   FB_SEL0  route LFO -> rhythm gate (pseudo-random stutter)
  //   FB_SEL1  route LFO -> MUX B select (output channel hopping)
  //   FB_SEL2  route LFO -> MUX A select (feedback tap mutates: timbre)
  //   FB_SEL4..3  LFO speed: 00=/4, 01=/16, 10=/64, 11=/256 main steps
  // The feedback tap is fixed at stages 32+22 in MOD mode unless the LFO
  // drives it. FREEZE and INJECT keep their normal meaning only when
  // asserted alone.
  wire mod_mode   = freeze & inject;
  wire freeze_eff = freeze & ~inject;
  wire inject_eff = inject & ~freeze;

  wire route_gate = mod_mode & ui_in[0];
  wire route_muxb = mod_mode & ui_in[1];
  wire route_muxa = mod_mode & ui_in[2];
  wire [1:0] lfo_speed = ui_in[4:3];

  // all bidirectional pins are used as inputs
  assign uio_oe  = 8'b0000_0000;
  assign uio_out = 8'b0000_0000;

  // clock divider: step-enable pulse sets the pitch
  wire step;
  clkdiv divider (
      .clk  (clk),
      .rst_n(rst_n),
      .rate (rate),
      .step (step)
  );

  // modulator LFSR step rate: /16 in normal mode, switch-selected in MOD
  wire [7:0] speed_mask = !mod_mode       ? 8'h0F :
                          lfo_speed == 2'd0 ? 8'h03 :
                          lfo_speed == 2'd1 ? 8'h0F :
                          lfo_speed == 2'd2 ? 8'h3F : 8'hFF;
  reg [7:0] substep;
  always @(posedge clk) begin
    if (!rst_n)
      substep <= 8'd0;
    else if (step)
      substep <= substep + 8'd1;
  end
  wire step2 = step & ((substep & speed_mask) == 8'd0);

  wire [7:0] q2;
  lfsr8 modulator (
      .clk  (clk),
      .rst_n(rst_n),
      .step (step2),
      .q    (q2)
  );

  // routed LFO destinations:
  // rhythm gate: modulator output bit pauses the main LFSR
  wire step_main = step & (~route_gate | q2[7]);

  // MUX A: feedback tap — manual, fixed (stages 32+22), or LFO-driven
  wire [4:0] fb_sel_eff = !mod_mode  ? fb_sel :
                          route_muxa ? q2[7:3] : 5'd21;

  // 32-stage LFSR core with MUX A (feedback tap select)
  wire [31:0] q;
  lfsr32 core (
      .clk   (clk),
      .rst_n (rst_n),
      .step  (step_main),
      .fb_sel(fb_sel_eff),
      .freeze(freeze_eff),
      .inject(inject_eff),
      .q     (q)
  );

  // MUX B: selected register stage -> audio output (TT Audio Pmod pin).
  wire [4:0] out_sel_eff = route_muxb ? q2[4:0] : out_sel;
  assign uo_out[7] = q[out_sel_eff];

  // fixed phase-shifted taps (stages 4,8,12,16,20,24,28) for multichannel
  assign uo_out[6:0] = {q[27], q[23], q[19], q[15], q[11], q[7], q[3]};

  // list unused inputs to prevent warnings
  wire _unused = &{ena, 1'b0};

endmodule
