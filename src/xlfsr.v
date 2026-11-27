/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * 32-stage Fibonacci LFSR with XNOR feedback and two 32:1 multiplexers:
 *   length mux: selects the last stage (also the output)
 *   tap mux:    selects the feedback tap
 * New bit = last stage XNOR tap stage. All 32 stages always shift, so
 * stages beyond the length act as a plain delay line.
 *
 * Lock-up: with XNOR feedback the forbidden state is all ones. A fixed
 * detector over all 32 stages forces a 0 into stage 1. With a short length
 * the lock is released once the unused upper stages have also filled with
 * ones (a short gap, part of the mechanics). Reset clears to all zeros,
 * which is a valid state, so no seed is needed.
 *
 * Never equal: if both select values are the same, the tap moves by one
 * stage (lowest select bit inverted). End stage and tap stage are never the
 * same stage, so the feedback never degenerates to a constant 1. Without
 * this rule the cross-coupled pair can trap itself in a near-all-ones state
 * (see dual-lfsr-spec.md, finding 2026-11-27).
 *
 * LOAD: while high, stage 1 takes DATA instead of the feedback, so any
 * 32-bit state can be clocked in (32 steps).
 */

`default_nettype none

module xlfsr (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        step,      // shift enable (rising edge of the external clock)
    input  wire [4:0]  len_sel,   // 0 = stage 1 ... 31 = stage 32
    input  wire [4:0]  tap_sel,   // 0 = stage 1 ... 31 = stage 32
    input  wire        load,      // 1 = shift DATA in instead of the feedback
    input  wire        data,
    output reg  [31:0] q,         // q[i] = stage i+1
    output wire        out        // last stage
);

  // equality comparator: 5 XNOR (same bit?) + AND (all the same?)
  wire       same    = (tap_sel == len_sel);
  wire [4:0] tap_eff = {tap_sel[4:1], tap_sel[0] ^ same};

  wire last = q[len_sel];
  wire tap  = q[tap_eff];
  wire lock = &q;                       // all ones: the XNOR trap
  wire fb   = lock ? 1'b0 : ~(last ^ tap);
  wire din  = load ? data : fb;

  assign out = last;

  always @(posedge clk) begin
    if (!rst_n)
      q <= 32'd0;
    else if (step)
      q <= {q[30:0], din};
  end

endmodule
