<!---
This file is used to generate your project datasheet.
-->

## How it works

A Lunetta-style sound generator: a 32-stage Fibonacci linear-feedback shift register (LFSR) produces pseudo-random bit streams that are sent raw — as square pulses — to the output pins. It is the custom-silicon stage of the [LFSR multichannel project](https://github.com/SCLW/hardware-lfsr), which built the same architecture from off-the-shelf logic chips (CD4094 + XNOR + ADG732 multiplexers).

The signal chain: the system clock feeds a divider (`RATE3..0`, divide by 2^rate up to 32768) that sets the LFSR step rate — the pitch. Each step shifts the register by one; the new input bit is the XOR of stage 32 and a second tap selected by **MUX A** (`FB_SEL4..0`, an on-chip 32:1 multiplexer with 5 parallel select lines, like an ADG732). The tap choice sets the sequence length — from maximum-length pseudo-noise down to short tonal loops — i.e. the timbre. **MUX B** (`OUT_SEL4..0`) picks which register stage drives the main output `MUX_OUT`.

Lock-up elimination uses the de Bruijn modification: a NOR across stages 1–31 inverts the feedback at the right moment, making the all-zero state a legal step in the cycle. Sequences therefore have the full length 2ⁿ (as described in the hardware-lfsr repo), and the register self-seeds after reset.

For multichannel use, stages 4, 8, 12, 16, 20, 24 and 28 are brought out in parallel on `TAP4..TAP28` — seven copies of the sequence, each phase-shifted by four steps, for distribution over a loudspeaker ring.

A second, 8-stage modulator LFSR (fixed maximal taps 8,6,5,4, also de Bruijn) acts as the chip's LFO. The `FREEZE` and `INJECT` inputs select four modes:

| FREEZE | INJECT | Mode |
|--------|--------|------|
| 0 | 0 | normal: free-running LFSR |
| 1 | 0 | freeze: feedback off, the 32 stored bits rotate as a loop |
| 0 | 1 | inject: feedback forced to 1 (disturb/re-seed by hand) |
| 1 | 1 | **MOD**: the FB_SEL switches become an LFO routing matrix |

In MOD mode the five FB_SEL switches are repurposed as patch switches that route the modulator to its destinations (the feedback tap is then fixed at stages 32+22 unless the LFO drives it):

| Switch | Routes the LFO to |
|--------|-------------------|
| FB_SEL0 | rhythm gate: modulator output pauses/resumes the main LFSR (pseudo-random stutter) |
| FB_SEL1 | MUX B select: the output channel hops pseudo-randomly |
| FB_SEL2 | MUX A select: the feedback tap mutates — sequence length and timbre change pseudo-randomly |
| FB_SEL4..3 | LFO speed: 00 = every 4 main steps, 01 = /16, 10 = /64, 11 = /256 |

All control is via parallel logic inputs — switches, not a CPU.

## How to test

Clock the design at any rate (audio results are best with a few hundred kHz to a few MHz at the clock pin, then divide down with `RATE`). After reset, the LFSR seeds itself and `MUX_OUT` outputs a bit stream.

Set `FB_SEL` to choose the feedback tap (value k selects stage k+1; e.g. `FB_SEL=21` gives taps 32+22). Set `OUT_SEL` to listen to different stages — neighbouring stages give the same stream shifted by one step. Set `RATE` for pitch. Listen on `MUX_OUT` (uo[7], TT Audio Pmod position), or connect several `TAP` pins to separate speakers for the multichannel effect.

The cocotb testbench (`test/`) checks the bit stream against a golden software model, the divider, both multiplexers, lock-up elimination and freeze mode.

## External hardware

- TT Audio Pmod (or any amp/speaker on uo[7] through a series resistor + capacitor)
- DIP switches / jumpers on ui[7:0] and uio[7:0] for the parallel control inputs
- Optional: up to 7 additional speaker channels on uo[6:0]
