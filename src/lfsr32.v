/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * 32-stage Fibonacci LFSR with XOR feedback.
 *
 * MUX A (32:1, on-chip equivalent of one ADG732) selects the second
 * feedback tap; the first tap is fixed at stage 32 (every maximum-length
 * polynomial includes x^n, so stage n is always a tap).
 *
 * All-zero lock-up elimination: a NOR across all 32 stages injects a 1
 * into the feedback. This also acts as automatic seeding — after reset
 * (all zeros) the detector kicks the register alive. Digital counterpart
 * of the discrete Lock-up_Protection board (which guards the XNOR
 * all-ones state; here the feedback is XOR, so the trap is all-zeros).
 */

`default_nettype none

module lfsr32 (
    input  wire        clk,     // system clock
    input  wire        rst_n,   // active-low reset (clears to 0; zero detector re-seeds)
    input  wire        step,    // shift enable from the clock divider (pitch)
    input  wire [4:0]  fb_sel,  // MUX A: second feedback tap, 0 = stage 1 ... 31 = stage 32
    input  wire        freeze,  // 1 = stop XOR feedback, rotate stored bits (loop mode)
    input  wire        inject,  // force a 1 into the feedback while high (disturb/seed)
    output reg  [31:0] q        // register state; q[i] = stage i+1
);

  // MUX A: select the second tap
  wire tap = q[fb_sel];

  // modulo-2 addition of stage 32 and the selected tap
  wire fb_xor = q[31] ^ tap;

  // De Bruijn modification: when stages 1..31 are all zero, invert the
  // feedback. This inserts the all-zero state as a legal step in the
  // cycle, extending the sequence from 2^n - 1 to the full 2^n described
  // in the hardware-lfsr repo (lock-up elimination). It also self-seeds: after
  // reset (q = 0) the inverted feedback shifts in a 1.
  wire nor31 = ~(|q[30:0]);

  // freeze: recirculate stage 32 (pure rotation, no feedback).
  // Note: a frozen all-zero register stays silent until INJECT is used.
  wire fb = (freeze ? q[31] : (fb_xor ^ nor31)) | inject;

  always @(posedge clk) begin
    if (!rst_n)
      q <= 32'd0;                // zero detector seeds the register afterwards
    else if (step)
      q <= {q[30:0], fb};        // shift towards stage 32
  end

endmodule
