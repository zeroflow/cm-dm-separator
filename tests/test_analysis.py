"""Model sanity checks and a synthetic round trip through the measurement evaluation."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import analysis  # noqa: E402


def mode_impedance(S):
    g_cm, g_dm = S[0, 0] + S[0, 1], S[0, 0] - S[0, 1]
    return [abs(50 * (1 + g) / (1 - g)) for g in (g_cm, g_dm)]


@pytest.mark.parametrize("f", [0.15e6, 1e6, 10e6, 30e6])
def test_matched_inputs_see_50_ohm(f):
    z_cm, z_dm = mode_impedance(analysis.s_matrix(f, matched=True))
    assert z_cm == pytest.approx(50, rel=0.03) and z_dm == pytest.approx(50, rel=0.07)


def test_plain_transformer_is_25_and_100_ohm():
    z_cm, z_dm = mode_impedance(analysis.s_matrix(1e6, matched=False))
    assert z_cm == pytest.approx(100, rel=0.02) and z_dm == pytest.approx(25, rel=0.02)


def test_matched_reads_the_definitions_and_isolates_inputs():
    S = analysis.s_matrix(1e6, matched=True)
    r = analysis.figures(S[2, 0], S[2, 1], S[3, 0], S[3, 1])
    assert abs(r["cm_gain"]) == pytest.approx(1, abs=0.01) and abs(r["dm_gain"]) == pytest.approx(1, abs=0.01)
    assert abs(S[1, 0]) < 0.03  # IN1 -> IN2 nearly isolated (-37 dB; 49.9 vs 50 ohm, finite inductance)


def test_round_trip_and_asymmetry(tmp_path, capsys):
    seps = []
    for pf in (0.5, 2.0):
        d = tmp_path / f"c{pf}"
        analysis.synth(d, pf * 1e-12)
        analysis.evaluate(d, d)
        assert (d / "measurement.png").exists()
        f, _, s_cm1 = analysis.read_s2p(d / "in1_cm.s2p")
        _, _, s_cm2 = analysis.read_s2p(d / "in2_cm.s2p")
        seps.append(np.abs(s_cm1 - s_cm2)[-1] / np.abs(s_cm1 + s_cm2)[-1])
    assert "separation worst" in capsys.readouterr().out
    assert seps[1] / seps[0] == pytest.approx(4, rel=0.05)  # leakage grows linearly with the extra capacitance
