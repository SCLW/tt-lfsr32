![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Dual Cross-Coupled LFSR

A Lunetta-style sound generator on one Tiny Tapeout tile (SKY130): two
32-stage linear-feedback shift registers (LFSRs) that control each other.
The bit streams are sent to the output pins. No
microcontroller is involved.

This chip is the custom-silicon stage of the LFSR multichannel project. The
concept, the discrete-logic prototype and demonstrations are described in
**[SCLW/hardware-lfsr](https://github.com/SCLW/hardware-lfsr)**.

## Status

- Submitted to the Tiny Tapeout shuttle **TTSKY26e** (SkyWater 130 nm),
  which closed on 30 November 2026.
- The submitted design is commit
  [`1d5e1c4`](https://github.com/SCLW/tt-lfsr32/commit/1d5e1c4830eb94fba204e8fea43520c567795aa1),
  built by [this GDS run](https://github.com/SCLW/tt-lfsr32/actions/runs/46294557776)
  and merged into the shuttle with
  [TinyTapeout/tinytapeout-sky-26e#281](https://github.com/TinyTapeout/tinytapeout-sky-26e/pull/281).
- Chips are expected around mid-2027 (Tiny Tapeout's estimate, see
  [tinytapeout.com/runs](https://www.tinytapeout.com/runs)).
- Layout: [3D viewer](https://sclw.github.io/tt-lfsr32/).

## What it does

- **Two registers, two clocks.** Registers A and B each step on their own
  external clock (`CLK_A`, `CLK_B`), for example an external CMOS-oscillator with a potentiometer.
- **Length and tap.** Each register has two 32:1 multiplexers: one picks
  the end stage (which is also the output), one picks the feedback tap. The
  new bit is end bit XNOR tap bit.
- **Cross-coupling.** The select bits of A's multiplexers come from B's
  stages, and vice versa. Each register keeps changing the other's
  length and tap.
- **Holds.** Four inputs freeze the current length or tap of each register
  (intended for touch fields).
- **Coupling several boards.** Two gate inputs, `EXT_A` and `EXT_B`, let the
  output of another board (or the same board) gate the feedback.
- **Outputs.** `OUT_A`, `OUT_B`, `OUT_A XOR OUT_B`, and 11 stages of A in
  parallel.
- **Reference mode.** A microcontroller can set length and tap directly and
  load any register state, for bit-exact comparison with other
  implementations of the same LFSR.

**Planned Pmod board.** A Pmod adapter board for the Tiny Tapeout demo board
is in preparation: CMOS oscillators with potentiometers for `CLK_A` and
`CLK_B`, touch fields or push buttons for the holds, connectors with
pull-ups for coupling boards via `EXT_A` and `EXT_B`, and level shifters for
patching into CD4000-series (Lunetta) circuits.

Full description, pinout and test instructions: **[datasheet](docs/info.md)**.
Pin names: [`info.yaml`](info.yaml).

## Files

| Path | Content |
|---|---|
| `src/project.v` | top module `tt_um_sclw_dual_lfsr`: inputs, cross-coupling, holds, reference mode, outputs |
| `src/xlfsr.v` | one register: 32-stage XNOR LFSR with length and tap multiplexers |
| `test/test.py` | cocotb tests with a cycle-exact model (run with `test/run.sh` or `make` in `test/`) |
| `docs/info.md` | datasheet |
| `info.yaml` | Tiny Tapeout project metadata and pinout |

## License

Apache-2.0, see [LICENSE](LICENSE).
