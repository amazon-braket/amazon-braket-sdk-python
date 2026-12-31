# Copyright Amazon.com Inc. or its affiliates. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License"). You
# may not use this file except in compliance with the License. A copy of
# the License is located at
#
#     http://aws.amazon.com/apache2.0/
#
# or in the "license" file accompanying this file. This file is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF
# ANY KIND, either express or implied. See the License for the specific
# language governing permissions and limitations under the License.

"""Tests for MatplotlibCircuitDiagram.

Each test mirrors a corresponding test in test_unicode_circuit_diagram.py.
Since graphical output cannot be compared as strings we verify:
  - build_diagram() returns a matplotlib Figure
  - _compute_layout() produces the correct layout primitives
"""

import dataclasses
from unittest.mock import patch

import numpy as np
import pytest
from matplotlib.colors import to_hex
from matplotlib.figure import Figure

from braket.circuits import Circuit, FreeParameter, Gate, Instruction, Observable, Operator
from braket.circuits.compiler_directives import Barrier
from braket.circuits.graphical_diagram_builders.graphical_diagram_utils import (
    BarrierMarker,
    CircuitLayout,
    Connection,
    ControlDot,
    GateBox,
    SwapMarker,
)
from braket.circuits.graphical_diagram_builders.matplotlib_circuit_diagram import (
    MatplotlibCircuitDiagram,
)


def _layout(circ: Circuit) -> CircuitLayout:
    return MatplotlibCircuitDiagram._compute_layout(circ)


def _fig(circ: Circuit) -> Figure:
    return MatplotlibCircuitDiagram.build_diagram(circ)


def _elements_of_type(layout: CircuitLayout, cls):
    return [e for e in layout.elements if isinstance(e, cls)]


def _gate_labels(layout: CircuitLayout) -> list[str]:
    return [e.label for e in layout.elements if isinstance(e, GateBox)]


def test_empty_circuit():
    fig = _fig(Circuit())
    assert isinstance(fig, Figure)


def test_only_gphase_circuit():
    fig = _fig(Circuit().gphase(0.1))
    assert isinstance(fig, Figure)


def test_one_gate_one_qubit():
    layout = _layout(Circuit().h(0))
    assert layout.qubit_labels == ["q0"]
    assert layout.num_moments == 1
    gates = _elements_of_type(layout, GateBox)
    assert len(gates) == 1
    assert gates[0] == GateBox(col=0, row=0, label="H")
    assert isinstance(_fig(Circuit().h(0)), Figure)


def test_one_gate_one_qubit_rotation_with_parameter():
    theta = FreeParameter("theta")
    layout = _layout(Circuit().rx(angle=theta, target=0))
    gates = _elements_of_type(layout, GateBox)
    assert len(gates) == 1
    assert gates[0].label == "Rx(theta)"
    assert layout.unassigned_parameters == ["theta"]


def test_global_phase_label_only_where_added_and_footer_has_total():
    circ = Circuit().h(0).gphase(0.25).x(0).gphase(0.5)
    texts = [t.get_text() for t in _fig(circ).axes[0].texts]
    assert "Global phase: 0.75" in texts
    assert [t for t in texts if t.startswith("GP ")] == ["GP 0.25", "GP 0.50"]


def test_global_phase_label_follows_subclass():
    class Tagged(MatplotlibCircuitDiagram):
        GLOBAL_PHASE_LABEL = "phase={}"

    texts = [t.get_text() for t in Tagged.build_diagram(Circuit().h(0).gphase(0.5)).axes[0].texts]
    assert "phase=0.50" in texts


def test_one_gate_with_zero_global_phase():
    layout = _layout(Circuit().gphase(-0.15).x(target=0).gphase(0.15))
    assert layout.global_phase == pytest.approx(0.0)


def test_one_gate_one_qubit_rotation_with_parameter_assigned():
    theta = FreeParameter("theta")
    circ = Circuit().rx(angle=theta, target=0)
    new_circ = circ.make_bound_circuit({"theta": np.pi})
    layout = _layout(new_circ)
    gates = _elements_of_type(layout, GateBox)
    assert gates[0].label == "Rx(3.14)"
    assert layout.unassigned_parameters == []


def test_qubit_width():
    layout = _layout(Circuit().h(0).h(100))
    assert layout.qubit_labels == ["q0", "q100"]
    assert layout.num_qubits == 2
    gates = _elements_of_type(layout, GateBox)
    assert len(gates) == 2
    assert all(g.label == "H" for g in gates)


def test_different_size_boxes():
    layout = _layout(Circuit().cnot(0, 1).rx(2, 0.3))
    gates = _elements_of_type(layout, GateBox)
    gate_labels = [g.label for g in gates]
    assert "X" in gate_labels
    assert "Rx(0.30)" in gate_labels
    controls = _elements_of_type(layout, ControlDot)
    assert len(controls) == 1
    assert controls[0].filled is True


def test_swap():
    layout = _layout(Circuit().swap(0, 2).x(1))
    swaps = _elements_of_type(layout, SwapMarker)
    assert len(swaps) == 2
    assert {s.row for s in swaps} == {0, 2}
    gates = _elements_of_type(layout, GateBox)
    assert any(g.label == "X" for g in gates)


def test_time_width():
    circ = Circuit()
    num_qubits = 8
    for qubit in range(num_qubits - 1):
        circ.cnot(qubit, qubit + 1)
    layout = _layout(circ)
    assert layout.num_qubits == 8
    assert layout.num_moments == 7
    gates = _elements_of_type(layout, GateBox)
    assert all(g.label == "X" for g in gates)
    controls = _elements_of_type(layout, ControlDot)
    assert len(controls) == 7
    connections = _elements_of_type(layout, Connection)
    assert len(connections) == 7


def test_neg_control_qubits():
    layout = _layout(Circuit().x(1, control=[0, 2], control_state=[0, 1]))
    controls = _elements_of_type(layout, ControlDot)
    filled_states = {c.row: c.filled for c in controls}
    # q0 has control_state=0 → anti-control (not filled)
    # q2 has control_state=1 → control (filled)
    assert filled_states[0] is False
    assert filled_states[2] is True


def test_only_neg_control_qubits():
    layout = _layout(Circuit().x(2, control=[0, 1], control_state=0))
    controls = _elements_of_type(layout, ControlDot)
    assert len(controls) == 2
    assert all(c.filled is False for c in controls)


_VERBATIM_BODIES = {
    "1q": (Circuit().h(0), 0),
    "2q": (Circuit().h(0).cnot(0, 1), 1),
    "3q": (Circuit().h(0).cnot(0, 1).cnot(1, 2), 2),
}


@pytest.mark.parametrize("size", list(_VERBATIM_BODIES))
@pytest.mark.parametrize("position", ["no_other_gates", "preceding", "following"])
def test_verbatim_box_keeps_inner_and_outer_gates(size, position):
    body, n_cnots = _VERBATIM_BODIES[size]
    circ = Circuit()
    if position == "preceding":
        circ.h(0)
    circ.add_verbatim_box(body)
    if position == "following":
        circ.h(0)
    gate_labels = _gate_labels(_layout(circ))
    assert "StartVerbatim" in gate_labels
    assert "EndVerbatim" in gate_labels
    assert gate_labels.count("H") == (1 if position == "no_other_gates" else 2)
    assert gate_labels.count("X") == n_cnots
    assert isinstance(_fig(circ), Figure)


def test_ignore_non_gates():
    class Foo(Operator):
        @property
        def name(self) -> str:
            return "foo"

        def to_ir(self, target):
            return "foo"

    circ = Circuit().h(0).h(1).cnot(1, 2).add_instruction(Instruction(Foo(), 0))
    layout = _layout(circ)
    gate_labels = _gate_labels(layout)
    assert "foo" not in gate_labels
    assert "H" in gate_labels


def test_single_qubit_result_types_target_none():
    layout = _layout(Circuit().h(0).probability())
    gate_labels = _gate_labels(layout)
    assert "Pr" in gate_labels


def test_result_types_target_none():
    layout = _layout(Circuit().h(0).h(100).probability())
    gate_labels = _gate_labels(layout)
    assert gate_labels.count("Pr") == 2


def test_additional_result_types():
    circ = Circuit().h(0).h(1).h(100).state_vector().amplitude(["110", "001"])
    layout = _layout(circ)
    assert "StateVector" in layout.additional_result_types
    assert "Amplitude(110,001)" in layout.additional_result_types


def test_multiple_result_types():
    circ = (
        Circuit()
        .cnot(0, 2)
        .cnot(1, 3)
        .h(0)
        .variance(observable=Observable.Y(), target=0)
        .expectation(observable=Observable.Y(), target=2)
        .sample(observable=Observable.Y())
    )
    layout = _layout(circ)
    gate_labels = _gate_labels(layout)
    assert any(g.startswith("Var[") for g in gate_labels)
    assert any(g.startswith("E[") for g in gate_labels)
    assert any("Sample" in g for g in gate_labels)


@pytest.mark.parametrize(
    "circ,label,count",
    [
        pytest.param(Circuit().h(0).x(1).bit_flip(1, 0.1), "BF(0.1)", 1, id="1qubit"),
        pytest.param(Circuit().h(1).kraus((0, 2), [np.eye(4)]), "KR", 2, id="2qubit"),
        pytest.param(
            Circuit().h(0).x(1).pauli_channel(1, 0.1, 0.2, 0.3),
            "PC(0.1,0.2,0.3)",
            1,
            id="multi_probabilities",
        ),
    ],
)
def test_noise_box_per_target(circ, label, count):
    assert _gate_labels(_layout(circ)).count(label) == count


def test_hamiltonian():
    circ = (
        Circuit()
        .h(0)
        .cnot(0, 1)
        .rx(0, FreeParameter("theta"))
        .adjoint_gradient(
            4 * (2e-5 * Observable.Z() + 2 * (3 * Observable.X() @ (2 * Observable.Y()))),
            [[0], [1, 2]],
        )
    )
    layout = _layout(circ)
    gate_labels = _gate_labels(layout)
    assert any("AdjointGradient" in g for g in gate_labels)
    assert layout.unassigned_parameters == ["theta"]


def test_power():
    class Foo(Gate):
        def __init__(self):
            super().__init__(qubit_count=1, ascii_symbols=["FOO"])

    class CFoo(Gate):
        def __init__(self):
            super().__init__(qubit_count=2, ascii_symbols=["C", "FOO"])

    class FooFoo(Gate):
        def __init__(self):
            super().__init__(qubit_count=2, ascii_symbols=["FOO", "FOO"])

    circ = Circuit().h(0, power=1).h(1, power=0).h(2, power=-3.14)
    circ.add_instruction(Instruction(Foo(), 0, power=-1))
    circ.add_instruction(Instruction(CFoo(), (0, 1), power=2))
    circ.add_instruction(Instruction(CFoo(), (1, 2), control=0, power=3))
    circ.add_instruction(Instruction(FooFoo(), (1, 3), control=[0, 2], power=4))
    layout = _layout(circ)
    gate_labels = _gate_labels(layout)
    assert "H" in gate_labels
    assert "H^0" in gate_labels
    assert "H^-3.14" in gate_labels
    assert "FOO^-1" in gate_labels
    assert "FOO^2" in gate_labels
    assert "FOO^3" in gate_labels
    assert "FOO^4" in gate_labels


def test_unbalanced_ascii_symbols():
    class FooFoo(Gate):
        def __init__(self):
            super().__init__(qubit_count=2, ascii_symbols=["FOOO", "FOO"])

    circ = Circuit().add_instruction(Instruction(FooFoo(), (1, 3), control=[0, 2], power=4))
    layout = _layout(circ)
    gate_labels = _gate_labels(layout)
    assert "FOOO^4" in gate_labels
    assert "FOO^4" in gate_labels


@pytest.mark.parametrize(
    "circ,expected_rows",
    [
        pytest.param(
            Circuit().h(0).cnot(0, 1).cnot(1, 2).cnot(2, 3).measure([0, 2, 3]),
            [0, 2, 3],
            id="one_measure",
        ),
        pytest.param(
            Circuit().h(0).cnot(0, 1).cnot(1, 2).cnot(2, 3).measure([0, 2]).measure(3).measure(1),
            [0, 1, 2, 3],
            id="multiple_measures",
        ),
        pytest.param(
            Circuit()
            .h(0)
            .cnot(0, 1)
            .cnot(1, 2)
            .cnot(2, 3)
            .measure(0)
            .measure(1)
            .h(3)
            .cnot(3, 4)
            .measure([2, 3]),
            [0, 1, 2, 3],
            id="instructions_after_measure",
        ),
    ],
)
def test_measure_one_box_per_measured_row(circ, expected_rows):
    rows = sorted(e.row for e in _elements_of_type(_layout(circ), GateBox) if e.label == "M")
    assert rows == expected_rows


def _global_barrier_circuit() -> Circuit:
    circ = Circuit().x(0).x(1)
    circ.add_instruction(Instruction(Barrier([]), []))
    return circ.h(2)


@pytest.mark.parametrize(
    ("circ", "expected_rows"),
    [
        # Rows follow sorted qubits: {0, 100} -> rows 0, 1.
        pytest.param(Circuit().barrier(target=[0, 100]), [0, 1], id="without_other_gates"),
        # Qubits {0, 3, 100} -> rows 0, 1, 2. Barrier on q0 and q100.
        pytest.param(Circuit().x(0).barrier(target=[0, 100]).h(3), [0, 2], id="with_other_gates"),
        pytest.param(Circuit().x(0).x(1).barrier(target=[0]).h(2), [0], id="single_qubit"),
        pytest.param(
            Circuit().x(0).x(1).barrier(target=[0, 1]).h(0).h(2),
            [0, 1],
            id="multiple_qubits_with_gates",
        ),
        pytest.param(_global_barrier_circuit(), [0, 1, 2], id="global_marks_all_qubits"),
        # q1 is skipped, so it gets no marker.
        pytest.param(
            Circuit().h(0).h(1).h(2).barrier([0, 2]).cnot(0, 1).cnot(1, 2),
            [0, 2],
            id="non_contiguous_target",
        ),
        pytest.param(
            Circuit().h(0).h(1).h(2).barrier([0, 1]).cnot(0, 1),
            [0, 1],
            id="contiguous_target",
        ),
    ],
)
def test_barrier_one_marker_per_targeted_row(circ, expected_rows):
    barriers = _elements_of_type(_layout(circ), BarrierMarker)
    assert sorted(b.row for b in barriers) == expected_rows


def test_barrier_target_not_mutated_by_diagram():
    circ = Circuit()
    circ.h(0)
    circ.h(1)
    circ.h(2)
    circ.barrier([0, 1])
    circ.rx(2, 0.5)
    circ.cnot(0, 1)

    barrier_instr = circ.instructions[3]
    original_target = list(barrier_instr.target)
    assert len(original_target) == 2
    assert 0 in original_target
    assert 1 in original_target
    assert 2 not in original_target

    # Build diagram should not mutate barrier target
    _fig(circ)

    assert len(barrier_instr.target) == 2
    assert 0 in barrier_instr.target
    assert 1 in barrier_instr.target
    assert 2 not in barrier_instr.target


@pytest.mark.parametrize(
    "circ",
    [
        Circuit().h(0),
        Circuit().cnot(0, 1),
        Circuit().h(0).cnot(0, 1).cnot(1, 2),
        Circuit().swap(0, 2).x(1),
        Circuit().x(1, control=[0, 2], control_state=[0, 1]),
        Circuit().h(0).h(1).h(100).state_vector(),
        Circuit().h(0).cnot(0, 1).measure([0, 1]),
    ],
    ids=[
        "single_h",
        "cnot",
        "chain",
        "swap_and_x",
        "neg_control",
        "state_vector",
        "measure",
    ],
)
def test_build_diagram_returns_figure(circ):
    fig = _fig(circ)
    assert isinstance(fig, Figure)
    # Verify figure has axes
    assert len(fig.axes) == 1


def test_draw_elements_ignores_unknown_element():
    # Feeds an unrecognised layout element straight into _render_layout so the
    # final elif in _draw_elements falls through.
    class UnknownElement:
        col = 0
        row = 0

    layout = CircuitLayout(
        num_qubits=1,
        num_moments=1,
        qubit_labels=["q0"],
        moment_labels=["0"],
        elements=[GateBox(col=0, row=0, label="H"), UnknownElement()],
        global_phase=None,
        additional_result_types=[],
        unassigned_parameters=[],
    )
    fig = MatplotlibCircuitDiagram._render_layout(layout)
    assert isinstance(fig, Figure)


def test_result_type_labels_default_and_override():
    short = MatplotlibCircuitDiagram._short_label
    assert short("Expectation(Z)") == "E[Z]"
    assert short("Variance(Z@Y)") == "Var[Z@Y]"
    assert short("Probability") == "Pr"
    assert short("Sample(Z)") == "Sample(Z)"
    assert short("Amplitude(01)") == "Amplitude(01)"
    assert short("AdjointGradient(Z)") == "AdjointGradient(Z)"
    assert short("StateVector") == "StateVector"
    assert short("DensityMatrix") == "DensityMatrix"
    assert short("Rx(0.25)") == "Rx(0.25)"

    class Custom(MatplotlibCircuitDiagram):
        EXPECTATION_LABEL = "Expectation({})"
        SAMPLE_LABEL = "S[{}]"
        STATE_VECTOR_LABEL = "|psi>"
        ADJOINT_GRADIENT_LABEL = "Grad[{}]"

    assert Custom._short_label("Expectation(Z)") == "Expectation(Z)"
    assert Custom._short_label("Sample(Z)") == "S[Z]"
    assert Custom._short_label("StateVector") == "|psi>"
    assert Custom._short_label("AdjointGradient(Z)") == "Grad[Z]"
    assert Custom._short_label("Probability") == "Pr"


def test_verbatim_is_drawn_as_one_box():
    circ = Circuit().h(0).add_verbatim_box(Circuit().h(0).cnot(0, 1)).h(1)
    layout = _layout(circ)
    ((start, end),) = MatplotlibCircuitDiagram._verbatim_ranges(layout)
    assert start < end
    assert MatplotlibCircuitDiagram._verbatim_edge_cols(layout) == {start, end}
    _, widths = MatplotlibCircuitDiagram._compute_column_x(layout)
    assert widths[start] == widths[end] == MatplotlibCircuitDiagram.VERBATIM_EDGE_WIDTH
    fig = MatplotlibCircuitDiagram.build_diagram(circ)
    texts = [t.get_text() for t in fig.axes[0].texts]
    assert "VerbatimBox" in texts
    assert "StartVerbatim" not in texts
    assert "EndVerbatim" not in texts

    class CustomLabel(MatplotlibCircuitDiagram):
        VERBATIM_LABEL = "V"

    texts = [t.get_text() for t in CustomLabel.build_diagram(circ).axes[0].texts]
    assert "V" in texts
    assert "VerbatimBox" not in texts

    class NoLabel(MatplotlibCircuitDiagram):
        VERBATIM_LABEL = ""

    texts = [t.get_text() for t in NoLabel.build_diagram(circ).axes[0].texts]
    assert "VerbatimBox" not in texts
    assert "" not in texts


def test_verbatim_inline_labels_only_first_qubit():
    class Inline(MatplotlibCircuitDiagram):
        VERBATIM_STYLE = "inline"

    circ = Circuit().h(0).h(1).add_verbatim_box(Circuit().h(0).cnot(0, 1)).h(1)
    assert Inline._verbatim_edge_cols(_layout(circ)) == set()
    texts = [t.get_text() for t in Inline.build_diagram(circ).axes[0].texts]
    assert texts.count("StartVerbatim") == 1
    assert texts.count("EndVerbatim") == 1
    assert "VerbatimBox" not in texts
    dashed = [ln for ln in Inline.build_diagram(circ).axes[0].lines if ln.get_linestyle() == "--"]
    assert len(dashed) == 4  # two double lines: one for the start, one for the end


def test_verbatim_style_rejects_unknown_value():
    class Bad(MatplotlibCircuitDiagram):
        VERBATIM_STYLE = "nope"

    with pytest.raises(ValueError, match="VERBATIM_STYLE"):
        Bad.build_diagram(Circuit().h(0).add_verbatim_box(Circuit().h(0)))


def test_background_and_label_colors_follow_subclass():
    class Dark(MatplotlibCircuitDiagram):
        BACKGROUND_COLOR = "#0B1021"
        LABEL_COLOR = "#E8EAED"

    fig = Dark.build_diagram(Circuit().h(0).cnot(0, 1))
    assert to_hex(fig.get_facecolor()) == "#0b1021"
    qubit_labels = [t for t in fig.axes[0].texts if t.get_text().startswith("q")]
    assert qubit_labels
    assert all(to_hex(t.get_color()) == "#e8eaed" for t in qubit_labels)


def test_font_family_follows_subclass():
    class Serif(MatplotlibCircuitDiagram):
        FONT_FAMILY = "serif"

    fig = Serif.build_diagram(Circuit().h(0).cnot(0, 1))
    assert all(t.get_fontfamily() == ["serif"] for t in fig.axes[0].texts)
    fig = MatplotlibCircuitDiagram.build_diagram(Circuit().h(0))
    assert all(t.get_fontfamily() == ["monospace"] for t in fig.axes[0].texts)


def test_footer_items_wrap_between_names():
    prefix = "Unassigned parameters: "
    names = [f"theta_{i}" for i in range(12)]
    lines = MatplotlibCircuitDiagram._wrap_items(prefix, names, max_chars=40)
    assert len(lines) > 1
    assert all(len(line) <= 40 for line in lines)
    assert lines[0].startswith(prefix)
    assert all(line.startswith(" " * len(prefix)) for line in lines[1:])
    joined = " ".join(line.strip() for line in lines).removeprefix(prefix.strip()).strip()
    assert joined == ", ".join(names)
    assert MatplotlibCircuitDiagram._wrap_items(prefix, names, None) == [prefix + ", ".join(names)]


def test_long_footers_wrap_in_figure():
    # A short circuit with long footers: the circuit stays one row, the footers wrap.
    layout = dataclasses.replace(
        _layout(Circuit().h(0).cnot(0, 1)),
        additional_result_types=[f"Amplitude({i:05b})" for i in range(12)],
        unassigned_parameters=[f"theta_{i}" for i in range(30)],
    )
    texts = [t.get_text() for t in MatplotlibCircuitDiagram._render_layout(layout).axes[0].texts]
    params = [t for t in texts if "theta_" in t]
    results = [t for t in texts if "Amplitude(" in t]
    assert len(params) > 1
    assert len(results) > 1
    assert params[0].startswith("Unassigned parameters: ")
    assert results[0].startswith("Additional result types: ")


def test_diagram_visualize_displays_and_returns_none():
    with patch("matplotlib.pyplot.show") as show:
        assert MatplotlibCircuitDiagram.visualize(Circuit().h(0)) is None
    show.assert_called_once_with()
