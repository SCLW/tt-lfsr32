/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * 8-stage modulator LFSR ("the LFO of the chip").
 *
 * Fixed maximum-length taps 8,6,5,4 (XAPP052) with the de Bruijn
 * modification, giving a full 256-step cycle including the all-zero
 * state — and therefore self-seeding after reset.
 *
 * In MOD mode (FREEZE+INJECT both high) this register:
 *   - gates the main LFSR's step enable with its output bit (q[7]):
 *     pseudo-random stuttering/rhythm ("coupled LFSRs", paper sec. 6.2)
 *   - drives MUX B's select with q[4:0]: the output tap hops
 *     pseudo-randomly (random channel selection, paper sec. 4.2)
 */

`default_nettype none

module lfsr8 (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       step,  // one pulse every 16 main LFSR steps
    output reg  [7:0] q
);

  wire fb_xor = q[7] ^ q[5] ^ q[4] ^ q[3];  // taps 8,6,5,4
  wire nor7   = ~(|q[6:0]);                 // de Bruijn modification
  wire fb     = fb_xor ^ nor7;

  always @(posedge clk) begin
    if (!rst_n)
      q <= 8'd0;            // self-seeds via the de Bruijn feedback
    else if (step)
      q <= {q[6:0], fb};
  end

endmodule
