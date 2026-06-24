/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * Clock divider: produces a one-cycle step-enable pulse every 2^rate
 * system clocks. rate = 0 -> step every clock; rate = 15 -> every 32768
 * clocks. Sets the LFSR step rate, i.e. the pitch.
 *
 * The LFSR itself always runs on the system clock and is only enabled
 * by `step` — no derived (gated) clocks, which keeps the design clean
 * for synthesis and static timing analysis.
 */

`default_nettype none

module clkdiv (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [3:0] rate,  // divide by 2^rate
    output wire       step   // one-cycle enable pulse
);

  reg [15:0] cnt;

  always @(posedge clk) begin
    if (!rst_n)
      cnt <= 16'd0;
    else
      cnt <= cnt + 16'd1;
  end

  wire [15:0] mask = (16'd1 << rate) - 16'd1;
  assign step = ((cnt & mask) == 16'd0);

endmodule
