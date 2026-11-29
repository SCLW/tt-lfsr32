# SPDX-FileCopyrightText: © 2026 Lorenz Schwarz
# SPDX-License-Identifier: Apache-2.0
#
# Testbench for the dual cross-coupled LFSR.
# A Python golden model mirrors every register of the RTL (input
# synchronizers, edge detectors, hold/config registers, both LFSRs) clock by
# clock and checks all outputs. Further tests check behaviour against theory
# independently of the model: a maximum-length period in reference mode,
# loading a register state, the lock, never equal, the EXT gate with zero
# rescue, and the separation of play mode (EXT) and reference mode (LOAD).

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

M32 = 0xFFFF_FFFF

# phase taps (0-based stage index) on uo_out[7:3] and uio_out[7:2]
UO_TAPS = [1, 4, 7, 10, 13]           # uo_out[3..7]
UIO_TAPS = [16, 19, 22, 25, 28, 31]   # uio_out[2..7]


def bit(x, i):
    return (x >> i) & 1


class GoldenModel:
    def __init__(self):
        self.reset()

    def reset(self):
        self.sync1 = 0
        self.sync2 = 0
        self.prev = 0
        self.r = [0, 0, 0, 0]  # len_a, tap_a, len_b, tap_b
        self.qa = 0
        self.qb = 0

    # current (combinational) select values
    def sels(self):
        s = self.sync2
        ref = bit(s, 6)
        holds = [bit(s, 2), bit(s, 3), bit(s, 4), bit(s, 5)]
        live = [(self.qb >> 5) & 31, self.qb & 31, (self.qa >> 5) & 31, self.qa & 31]
        return [self.r[k] if (ref or holds[k]) else live[k] for k in range(4)], live, holds, ref

    @staticmethod
    def tap_eff(length, tap):
        # never equal: move the tap by one stage if both select values match
        return tap ^ 1 if tap == length else tap

    @classmethod
    def lfsr_next(cls, q, length, tap, load, data, ext):
        tap = cls.tap_eff(length, tap)
        if load:
            din = data
        elif q == M32:
            din = 0                                   # lock
        else:
            din = 1 - (bit(q, length) ^ bit(q, tap))  # XNOR
            if q != 0:                                # zero rescue
                din &= ext                            # EXT gate
        return ((q << 1) | din) & M32

    def clock(self, raw):
        """One rising clock edge with the given raw input bits (10 bits)."""
        s = self.sync2
        clk_a, clk_b, data, cfg, load_pin = bit(s, 0), bit(s, 1), bit(s, 7), bit(s, 8), bit(s, 9)
        step_a = clk_a and not bit(self.prev, 0)
        step_b = clk_b and not bit(self.prev, 1)
        cfg_step = cfg and not bit(self.prev, 2)
        (len_a, tap_a, len_b, tap_b), live, holds, ref = self.sels()
        ext_a, ext_b = (1, 1) if ref else (cfg, load_pin)   # EXT only in play mode
        load = load_pin if ref else 0                        # LOAD only in reference mode

        qa_n = self.lfsr_next(self.qa, len_a, tap_a, load, data, ext_a) if step_a else self.qa
        qb_n = self.lfsr_next(self.qb, len_b, tap_b, load, data, ext_b) if step_b else self.qb

        r_n = list(self.r)
        if ref:
            if cfg_step:
                chain = (self.r[0] << 15) | (self.r[1] << 10) | (self.r[2] << 5) | self.r[3]
                chain = ((chain << 1) | data) & 0xFFFFF
                r_n = [(chain >> 15) & 31, (chain >> 10) & 31, (chain >> 5) & 31, chain & 31]
        else:
            for k in range(4):
                if not holds[k]:
                    r_n[k] = live[k]

        self.prev = (cfg << 2) | (clk_b << 1) | clk_a
        self.sync2 = self.sync1
        self.sync1 = raw & 0x3FF
        self.qa, self.qb, self.r = qa_n, qb_n, r_n

    def outputs(self):
        (len_a, _ta, len_b, _tb), _l, _h, _r = self.sels()
        oa, ob = bit(self.qa, len_a), bit(self.qb, len_b)
        uo = oa | (ob << 1) | ((oa ^ ob) << 2)
        for n, st in enumerate(UO_TAPS):
            uo |= bit(self.qa, st) << (3 + n)
        uio = 0
        for n, st in enumerate(UIO_TAPS):
            uio |= bit(self.qa, st) << (2 + n)
        return uo, uio


def raw_of(ui, uio):
    return (ui & 0xFF) | ((uio & 0x03) << 8)


async def start(dut):
    clock = Clock(dut.clk, 100, unit="ns")  # 10 MHz system clock
    cocotb.start_soon(clock.start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    model = GoldenModel()
    return model


async def tick(dut, model, ui, uio, check=True):
    """Drive inputs (between edges), clock once, compare outputs."""
    dut.ui_in.value = ui
    dut.uio_in.value = uio
    await RisingEdge(dut.clk)
    model.clock(raw_of(ui, uio))
    await FallingEdge(dut.clk)
    if check:
        uo, uio_exp = model.outputs()
        got_uo = int(dut.uo_out.value)
        got_uio = int(dut.uio_out.value) & 0xFC
        assert got_uo == uo, f"uo_out {got_uo:08b} != model {uo:08b}"
        assert got_uio == uio_exp, f"uio_out {got_uio:08b} != model {uio_exp:08b}"


@cocotb.test()
async def test_pins(dut):
    """uio[1:0] are inputs, uio[7:2] outputs."""
    await start(dut)
    await ClockCycles(dut.clk, 2)
    assert int(dut.uio_oe.value) == 0b1111_1100


@cocotb.test()
async def test_free_running(dut):
    """Two clocks at different rates, no holds, EXT open (pulled up): matches the model and is alive."""
    model = await start(dut)
    seen_a, seen_b = set(), set()
    for n in range(6000):
        ca = (n // 3) & 1          # CLK_A: period 6 system clocks
        cb = (n // 11) & 1         # CLK_B: period 22 system clocks
        await tick(dut, model, ca | (cb << 1), 0b11)
        uo = int(dut.uo_out.value)
        seen_a.add(uo & 1)
        seen_b.add((uo >> 1) & 1)
    assert seen_a == {0, 1} and seen_b == {0, 1}, "outputs stuck"


@cocotb.test()
async def test_random_inputs(dut):
    """Random clocks, holds, REF, DATA and the two uio inputs (EXT_A/CFG_CLK, EXT_B/LOAD): matches the model."""
    model = await start(dut)
    rng = random.Random(20261127)
    ui, uio = 0, 0
    for n in range(20000):
        if rng.random() < 0.25:
            ui ^= 1                                  # CLK_A
        if rng.random() < 0.07:
            ui ^= 2                                  # CLK_B
        if rng.random() < 0.01:
            ui ^= 1 << rng.randrange(2, 6)           # one HOLD toggles
        if rng.random() < 0.002:
            ui ^= 1 << 6                             # REF
        if rng.random() < 0.2:
            ui ^= 1 << 7                             # DATA
        if rng.random() < 0.05:
            uio ^= 1                                 # CFG_CLK
        if rng.random() < 0.02:
            uio ^= 2                                 # EXT_B / LOAD
        await tick(dut, model, ui, uio)
        (la, ta, lb, tb), _l, _h, _r = model.sels()
        assert model.tap_eff(la, ta) != la and model.tap_eff(lb, tb) != lb


async def pulse(dut, model, base_ui, base_uio, ui_bit=None, uio_bit=None, hold=3):
    """One rising edge on a clock input, each level held for `hold` clocks."""
    hi_ui = base_ui | (ui_bit or 0)
    hi_uio = base_uio | (uio_bit or 0)
    for _ in range(hold):
        await tick(dut, model, hi_ui, hi_uio)
    for _ in range(hold):
        await tick(dut, model, base_ui, base_uio)


async def load_config(dut, model, len_a, tap_a, len_b, tap_b):
    """REF high, shift the 20-bit config in MSB first via DATA / CFG_CLK."""
    REF = 1 << 6
    chain = (len_a << 15) | (tap_a << 10) | (len_b << 5) | tap_b
    for k in range(19, -1, -1):
        d = ((chain >> k) & 1) << 7
        await tick(dut, model, REF | d, 0)
        await pulse(dut, model, REF | d, 0, uio_bit=1)
    assert model.r == [len_a, tap_a, len_b, tap_b]


@cocotb.test()
async def test_reference_period(dut):
    """REF: length 7, tap 6 is a maximum-length XNOR LFSR: OUT_A repeats after exactly 127 steps."""
    model = await start(dut)
    REF = 1 << 6
    await load_config(dut, model, 6, 5, 31, 21)
    outs = []
    for _ in range(2 * 127 + 60):
        await pulse(dut, model, REF, 0, ui_bit=1)
        outs.append(int(dut.uo_out.value) & 1)
    seq = outs[40:]                          # skip settling of the upper stages
    assert all(seq[k] == seq[k + 127] for k in range(len(seq) - 127)), "period is not 127"
    assert any(seq[k] != seq[k + 1] for k in range(len(seq) - 1)), "output constant"
    period = next(p for p in range(1, 128) if all(seq[k] == seq[k + p] for k in range(len(seq) - p)))
    assert period == 127, f"shortest period {period}"


@cocotb.test()
async def test_load_state(dut):
    """LOAD: clock a 32-bit state into A, then read it back on the phase taps."""
    model = await start(dut)
    REF = 1 << 6
    await load_config(dut, model, 31, 21, 31, 12)
    value = 0xDEADBEEF
    for k in range(31, -1, -1):              # stage 32 bit first, stage 1 bit last
        d = ((value >> k) & 1) << 7
        await tick(dut, model, REF | d, 2)
        await pulse(dut, model, REF | d, 2, ui_bit=1)
    await tick(dut, model, REF, 0)
    assert model.qa == value
    uo, uio = int(dut.uo_out.value), int(dut.uio_out.value)
    for n, st in enumerate(UO_TAPS):
        assert bit(uo, 3 + n) == bit(value, st), f"stage {st + 1}"
    for n, st in enumerate(UIO_TAPS):
        assert bit(uio, 2 + n) == bit(value, st), f"stage {st + 1}"


@cocotb.test()
async def test_lock_release(dut):
    """All-ones (the XNOR trap): the detector forces a 0 into stage 1."""
    model = await start(dut)
    REF = 1 << 6
    LOAD = 2
    await load_config(dut, model, 31, 21, 31, 12)
    for _ in range(32):                           # load the lock state
        await tick(dut, model, REF | (1 << 7), LOAD)
        await pulse(dut, model, REF | (1 << 7), LOAD, ui_bit=1)
    await tick(dut, model, REF, 0)
    assert model.qa == M32
    await pulse(dut, model, REF, 0, ui_bit=1)     # one normal step
    assert model.qa == (M32 << 1) & M32, "a 0 must enter stage 1"


@cocotb.test()
async def test_never_equal(dut):
    """Config with length = tap: the tap moves by one stage, so no flood of ones."""
    model = await start(dut)
    REF = 1 << 6
    await load_config(dut, model, 9, 9, 31, 12)   # A: length = tap = stage 10
    for _ in range(300):
        await pulse(dut, model, REF, 0, ui_bit=1)
    assert model.qa != M32, "register flooded with ones"
    assert 0 < bin(model.qa).count("1") < 32


@cocotb.test()
async def test_ext_gate_zero_rescue(dut):
    """EXT_A = 0 (gate closed): A cannot die; from all zeros a single 1 travels through, once every 33 steps."""
    model = await start(dut)
    EXT_B = 2                                     # EXT_A low, EXT_B open
    states = []
    for _ in range(3 * 33):
        await pulse(dut, model, 0, EXT_B, ui_bit=1)
        states.append(model.qa)
    assert all(bin(q).count("1") <= 1 for q in states), "gate closed: at most one 1 in the register"
    ones = [k for k, q in enumerate(states) if q == 1]
    assert len(ones) == 3 and ones[1] - ones[0] == 33 and ones[2] - ones[1] == 33, f"rescue period: {ones}"
    assert 0 not in [states[k] for k in range(1, len(states)) if states[k - 1] == 0], "all zeros twice in a row"


@cocotb.test()
async def test_ext_gate_loop(dut):
    """Closed loop on one board (EXT_A <- OUT_B, EXT_B <- OUT_A): never silent, both outputs keep changing."""
    model = await start(dut)
    seen_a, seen_b = set(), set()
    zero_both = 0
    uio = 0
    for n in range(8000):
        ca = (n // 3) & 1
        cb = (n // 7) & 1
        await tick(dut, model, ca | (cb << 1), uio)
        uo = int(dut.uo_out.value)
        oa, ob = uo & 1, (uo >> 1) & 1
        uio = ob | (oa << 1)                      # jumpers: OUT_B -> EXT_A, OUT_A -> EXT_B
        if n > 4000:
            seen_a.add(oa)
            seen_b.add(ob)
            zero_both += (model.qa == 0 and model.qb == 0)
    assert seen_a == {0, 1} and seen_b == {0, 1}, "loop went silent"
    assert zero_both < 400, f"both registers all zeros too often: {zero_both}"


@cocotb.test()
async def test_load_only_in_ref(dut):
    """Play mode: the LOAD pin is EXT_B and must not load DATA into the registers.
    (Reference mode ignoring EXT is covered by test_reference_period, which runs with both uio pins low.)"""
    model = await start(dut)
    DATA = 1 << 7
    for _ in range(40):                           # REF low, LOAD/EXT_B high, DATA high, step A
        await pulse(dut, model, DATA, 0b11, ui_bit=1)
    assert model.qa != M32, "LOAD acted outside reference mode"
    assert any(bit(model.qa, k) == 0 for k in range(32))
