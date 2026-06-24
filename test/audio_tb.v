/*
 * Copyright (c) 2026 Lorenz Schwarz
 * SPDX-License-Identifier: Apache-2.0
 *
 * Capture testbench: runs the chip in simulation and writes the state of
 * all 8 output pins (one line per clock) to a text file. The Python
 * script make_audio.py turns that capture into WAV files and plots.
 *
 * Plusargs:
 *   +fb_sel=<0..31>   feedback tap select (MUX A)
 *   +out_sel=<0..31>  output stage select (MUX B)
 *   +freeze_after=<n> assert FREEZE after n steps (0 = never)
 *   +cycles=<n>       number of clocks to capture
 *   +out=<file>       output file name
 */

`timescale 1ns / 1ps
`default_nettype none

module audio_tb;

  reg clk = 0;
  reg rst_n = 0;
  reg ena = 1;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out, uio_out, uio_oe;

  integer f, i, fb_sel, out_sel, freeze_after, cycles;
  reg [1023:0] fname;

  tt_um_sclw_lfsr32 dut (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  always #500 clk = ~clk;  // 1 MHz

  initial begin
    if (!$value$plusargs("fb_sel=%d", fb_sel)) fb_sel = 21;
    if (!$value$plusargs("out_sel=%d", out_sel)) out_sel = 31;
    if (!$value$plusargs("freeze_after=%d", freeze_after)) freeze_after = 0;
    if (!$value$plusargs("cycles=%d", cycles)) cycles = 48000;
    if (!$value$plusargs("out=%s", fname)) fname = "capture.txt";

    ui_in  = fb_sel[4:0];          // RATE = 0: step every clock
    uio_in = out_sel[4:0];

    repeat (5) @(posedge clk);
    rst_n = 1;

    if (freeze_after > 0) begin
      repeat (freeze_after) @(posedge clk);
      uio_in = out_sel[4:0] | 8'h20;  // FREEZE
    end

    f = $fopen(fname, "w");
    for (i = 0; i < cycles; i = i + 1) begin
      @(posedge clk);
      #1;
      $fwrite(f, "%b\n", uo_out);
    end
    $fclose(f);
    $finish;
  end

endmodule
