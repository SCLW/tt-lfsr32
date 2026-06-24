# SPDX-FileCopyrightText: © 2026 Lorenz Schwarz
# SPDX-License-Identifier: Apache-2.0
#
# Testbench for the LFSR Lunetta sound generator.
# A Python golden model mirrors the RTL registers (divider counter +
# LFSR state) cycle by cycle and checks all outputs.

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

MASK32 = 0xFFFF_FFFF

# fixed parallel taps on uo_out[6:0]: stages 4,8,12,16,20,24,28 (q[3],q[7],...)
PARALLEL_TAPS = [3, 7, 11, 15, 19, 23, 27]


class GoldenModel:
    """Mirrors all chip registers: main LFSR (de Bruijn), divider counter,
    substep counter and the 8-bit modulator LFSR."""

    def __init__(self):
        self.q = 0       # main LFSR
        self.cnt = 0     # clkdiv counter
        self.q2 = 0      # modulator LFSR
        self.sub = 0     # substep counter (modulator rate = step/16)

    @staticmethod
    def _routes(fb_sel, freeze, inject):
        """In MOD mode the FB_SEL pins are the LFO routing matrix."""
        mod = freeze & inject
        gate = mod and (fb_sel >> 0) & 1
        muxb = mod and (fb_sel >> 1) & 1
        muxa = mod and (fb_sel >> 2) & 1
        speed = (fb_sel >> 3) & 3
        if not mod:
            smask = 0x0F
        else:
            smask = {0: 0x03, 1: 0x0F, 2: 0x3F, 3: 0xFF}[speed]
        return mod, gate, muxb, muxa, smask

    def clock_edge(self, fb_sel, rate, freeze=0, inject=0):
        mod, gate, _muxb, muxa, smask = self._routes(fb_sel, freeze, inject)
        freeze_eff = freeze & (1 - inject)
        inject_eff = inject & (1 - freeze)

        mask = (1 << rate) - 1
        step = (self.cnt & mask) == 0
        step2 = step and (self.sub & smask) == 0
        step_main = step and ((not gate) or ((self.q2 >> 7) & 1) == 1)

        if not mod:
            fb_sel_eff = fb_sel
        elif muxa:
            fb_sel_eff = (self.q2 >> 3) & 0x1F
        else:
            fb_sel_eff = 21

        # compute next states from current values (like simultaneous flops)
        q_next, q2_next, sub_next = self.q, self.q2, self.sub
        if step_main:
            tap = (self.q >> fb_sel_eff) & 1
            fb_xor = ((self.q >> 31) & 1) ^ tap
            nor31 = 1 if (self.q & 0x7FFF_FFFF) == 0 else 0
            fb = ((self.q >> 31) & 1) if freeze_eff else (fb_xor ^ nor31)
            fb |= inject_eff
            q_next = ((self.q << 1) | fb) & MASK32
        if step2:
            fb2 = (
                (self.q2 >> 7) ^ (self.q2 >> 5) ^ (self.q2 >> 4) ^ (self.q2 >> 3)
            ) & 1
            fb2 ^= 1 if (self.q2 & 0x7F) == 0 else 0
            q2_next = ((self.q2 << 1) | fb2) & 0xFF
        if step:
            sub_next = (self.sub + 1) & 0xFF

        self.q, self.q2, self.sub = q_next, q2_next, sub_next
        self.cnt = (self.cnt + 1) & 0xFFFF

    def uo_expected(self, out_sel, freeze=0, inject=0, fb_sel=0):
        _mod, _gate, muxb, _muxa, _ = self._routes(fb_sel, freeze, inject)
        sel = (self.q2 & 0x1F) if muxb else out_sel
        mux_out = (self.q >> sel) & 1
        val = mux_out << 7
        for i, t in enumerate(PARALLEL_TAPS):
            val |= ((self.q >> t) & 1) << i
        return val


async def reset(dut):
    """Pulse rst_n. Control pins (ui_in/uio_in) are left untouched —
    call set_pins() before reset."""
    dut.ena.value = 1
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1


def set_pins(dut, fb_sel, rate, out_sel, freeze=0, inject=0):
    dut.ui_in.value = (fb_sel & 0x1F) | ((rate & 0x7) << 5)
    dut.uio_in.value = (
        (out_sel & 0x1F) | (freeze << 5) | (inject << 6) | (((rate >> 3) & 1) << 7)
    )


# In gate-level simulation the synthesized cells carry unit delays and the
# flip-flops power up as X (unknown) for the first cycles. Therefore:
# sample well after the clock edge, and skip assertions during a short
# warm-up (the golden model still tracks every cycle, so alignment holds).
SETTLE_NS = 200
WARMUP_CYCLES = 5


async def run_and_check(dut, model, cycles, fb_sel, rate, out_sel,
                        freeze=0, inject=0):
    for i in range(cycles):
        await ClockCycles(dut.clk, 1)
        model.clock_edge(fb_sel, rate, freeze, inject)
        if i < WARMUP_CYCLES:
            continue
        await Timer(SETTLE_NS, unit="ns")
        got = dut.uo_out.value.to_unsigned()
        exp = model.uo_expected(out_sel, freeze, inject, fb_sel)
        assert got == exp, (
            f"mismatch: q={model.q:08x} q2={model.q2:02x} cnt={model.cnt} "
            f"uo={got:02x} expected={exp:02x}"
        )


@cocotb.test()
async def test_lockup_escape_and_sequence(dut):
    """After reset (all zeros) the zero detector must seed the LFSR,
    and the output stream must follow the golden model bit for bit."""
    clock = Clock(dut.clk, 1, unit="us")
    cocotb.start_soon(clock.start())

    fb_sel, rate, out_sel = 21, 0, 31  # taps 32+22, full rate, listen to stage 32
    set_pins(dut, fb_sel, rate, out_sel)
    await reset(dut)

    model = GoldenModel()
    await run_and_check(dut, model, 500, fb_sel, rate, out_sel)

    assert model.q != 0, "LFSR stuck at zero — lock-up elimination failed"
    dut._log.info(f"LFSR alive, state after 500 steps: {model.q:08x}")


@cocotb.test()
async def test_clock_divider(dut):
    """With rate=3 the LFSR must step only every 8th clock."""
    clock = Clock(dut.clk, 1, unit="us")
    cocotb.start_soon(clock.start())

    fb_sel, rate, out_sel = 27, 3, 31  # taps 32+28
    set_pins(dut, fb_sel, rate, out_sel)
    await reset(dut)

    model = GoldenModel()
    await run_and_check(dut, model, 400, fb_sel, rate, out_sel)


@cocotb.test()
async def test_mux_b_select(dut):
    """MUX B: every OUT_SEL value must route the matching register stage
    to uo_out[7]."""
    clock = Clock(dut.clk, 1, unit="us")
    cocotb.start_soon(clock.start())

    fb_sel, rate = 21, 0
    set_pins(dut, fb_sel, rate, 0)
    await reset(dut)

    model = GoldenModel()
    # let the register fill with a pseudo-random pattern
    for _ in range(100):
        await ClockCycles(dut.clk, 1)
        model.clock_edge(fb_sel, rate)

    # freeze the divider? no — instead check combinationally per step
    for out_sel in range(32):
        set_pins(dut, fb_sel, rate, out_sel)
        await ClockCycles(dut.clk, 1)
        model.clock_edge(fb_sel, rate)
        await Timer(SETTLE_NS, unit="ns")
        expected = (model.q >> out_sel) & 1
        assert dut.uo_out.value.to_unsigned() >> 7 == expected, (
            f"MUX B wrong for OUT_SEL={out_sel}"
        )


@cocotb.test()
async def test_freeze_rotates(dut):
    """FREEZE high: register contents rotate unchanged (period 32)."""
    clock = Clock(dut.clk, 1, unit="us")
    cocotb.start_soon(clock.start())

    fb_sel, rate, out_sel = 21, 0, 31
    set_pins(dut, fb_sel, rate, out_sel)
    await reset(dut)

    model = GoldenModel()
    for _ in range(75):
        await ClockCycles(dut.clk, 1)
        model.clock_edge(fb_sel, rate)

    snapshot = model.q
    assert snapshot != 0

    set_pins(dut, fb_sel, rate, out_sel, freeze=1)
    for _ in range(32):
        await ClockCycles(dut.clk, 1)
        model.clock_edge(fb_sel, rate, freeze=1)
    await Timer(SETTLE_NS, unit="ns")

    assert model.q == snapshot, "32 frozen steps must restore the state"
    assert dut.uo_out.value.to_unsigned() == model.uo_expected(out_sel)


@cocotb.test()
async def test_mod_mode_matrix(dut):
    """FREEZE+INJECT together: FB_SEL pins act as the LFO routing matrix.
    Try several routings and speeds; all outputs must follow the model."""
    clock = Clock(dut.clk, 1, unit="us")
    cocotb.start_soon(clock.start())

    rate, out_sel = 0, 31

    # routing[4:3]=speed, [2]=muxa, [1]=muxb, [0]=gate
    routings = [
        0b00111,  # everything routed, fastest LFO (/4)
        0b01001,  # gate only, /16
        0b10010,  # channel hop only, /64
        0b11100,  # timbre mutation only, /256
        0b00000,  # nothing routed: plain LFSR with fixed taps 32+22
    ]

    first = True
    model = GoldenModel()
    for routing in routings:
        set_pins(dut, routing, rate, out_sel, freeze=1, inject=1)
        if first:
            await reset(dut)
            first = False
        await run_and_check(dut, model, 600, routing, rate, out_sel,
                            freeze=1, inject=1)

    assert model.q != 0, "main LFSR must run in MOD mode"
    assert model.q2 != 0, "modulator LFSR must run"
