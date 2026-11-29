/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * 32-stage Fibonacci LFSR with XNOR feedback and two 32:1 multiplexers:
 *   length mux: selects the end stage (also the output)
 *   tap mux:    selects the feedback tap
 * New bit = (end bit XNOR tap bit) AND EXT. All 32 stages always shift, so
 * stages beyond the length act as a plain delay line.
 *
 * EXT (coupling input from another board): while EXT is 0, zeros enter
 * stage 1 (a gate). An open EXT pin is pulled up on the board, so EXT = 1
 * means no effect.
 *
 * Zero rescue: a register that is all zeros ignores EXT. Without it, a closed
 * loop of gates (board 1 gates board 2 gates board 1) can fall into all
 * zeros and stay silent for ever. With it, a closed gate gives one 1 every
 * 33 steps instead of silence.
 *
 * Lock-up: with XNOR feedback the forbidden state is all ones. A fixed
 * detector over all 32 stages forces a 0 into stage 1; it is applied last,
 * so EXT cannot hold a register in the trap. Reset clears to all zeros,
 * which is a valid state, so no seed is needed.
 *
 * Never equal: if both select values are the same, the tap moves by one
 * stage (lowest select bit inverted). End stage and tap stage are never the
 * same stage, so the feedback never degenerates to a constant 1.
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
    input  wire        ext,       // coupling gate: 1 = open (no effect), 0 = insert zeros
    input  wire        load,      // 1 = shift DATA in instead of the feedback
    input  wire        data,
    output reg  [31:0] q,         // q[i] = stage i+1
    output wire        out        // end stage
);

  // equality comparator: 5 XNOR (same bit?) + AND (all the same?)
  wire       same    = (tap_sel == len_sel);
  wire [4:0] tap_eff = {tap_sel[4:1], tap_sel[0] ^ same};

  wire last = q[len_sel];
  wire tap  = q[tap_eff];
  wire lock = &q;                       // all ones: the XNOR trap
  wire zero = ~|q;                      // all zeros: zero rescue
  wire gate = ext | zero;
  wire fb   = lock ? 1'b0 : (~(last ^ tap) & gate);
  wire din  = load ? data : fb;

  assign out = last;

  always @(posedge clk) begin
    if (!rst_n)
      q <= 32'd0;
    else if (step)
      q <= {q[30:0], din};
  end

endmodule
