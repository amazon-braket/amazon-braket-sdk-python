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

from __future__ import annotations

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure

import braket.circuits.circuit as cir
from braket.circuits.graphical_diagram_builders.graphical_circuit_diagram import (
    GraphicalCircuitDiagram,
)
from braket.circuits.graphical_diagram_builders.graphical_diagram_utils import (
    BarrierMarker,
    CircuitLayout,
    Connection,
    ControlDot,
    GateBox,
    GlobalPhaseLabel,
    SwapMarker,
)
from braket.circuits.moments import MomentType


class MatplotlibCircuitDiagram(GraphicalCircuitDiagram):
    """Renders circuit diagrams as matplotlib Figures.

    The visual style mirrors the Unicode text diagram:
    - Gates are drawn as labelled boxes
    - Control qubits are filled/open circles
    - Multi-qubit connections are vertical lines
    - SWAP gates are drawn as ``x`` markers
    - Barriers are hatched markers on each targeted qubit wire
    - Verbatim blocks are one dashed box around the columns they enclose
      (``VERBATIM_STYLE = "box"``), or the start and end markers drawn in place
      on the first qubit with a double dashed line down to the others (``"inline"``)
    """

    # Layout parameters
    COL_WIDTH = 0.5  # default/minimum column width, used as a lower bound
    COL_GAP = 0.25  # horizontal gap between adjacent column boxes
    ROW_HEIGHT = 0.8
    WIRE_EXTEND = 0.3  # extra wire length before first / after last column

    # Gate box style
    GATE_BOX_HEIGHT = 0.4
    GATE_BOX_MIN_WIDTH = 0.4
    GATE_BOX_PADDING = -0.1  # horizontal padding inside the box around the label
    #: Font family for all text: a name, a list of names, or None to use matplotlib's rcParams.
    FONT_FAMILY: str | list[str] | None = "monospace"
    GATE_FONT_SIZE = 10
    GATE_FILL_COLOR = "#D4E6F1"
    GATE_EDGE_COLOR = "black"
    GATE_TEXT_COLOR = "black"

    # Figure style
    BACKGROUND_COLOR = "white"
    LABEL_COLOR = "black"  # qubit labels
    MOMENT_LABEL_COLOR = "#555555"
    FOOTER_COLOR = "#333333"
    OPEN_CONTROL_FILL_COLOR = "white"  # fill of an open (zero-state) control dot

    # Wire style
    WIRE_COLOR = "#333333"
    WIRE_LW = 1.0

    # Control dot style
    CONTROL_DOT_RADIUS = 0.08
    CONTROL_DOT_COLOR = "black"

    # Connection / barrier style
    CONNECTION_LW = 1.5
    CONNECTION_COLOR = "black"
    BARRIER_COLOR = "#888888"
    BARRIER_FILL_COLOR = "#DDDDDD"
    BARRIER_LW = 1.0
    BARRIER_WIDTH = 0.25  # horizontal width of the per-qubit barrier marker
    BARRIER_HEIGHT_FRAC = 0.6  # fraction of ROW_HEIGHT covered by the marker
    BARRIER_HATCH = "///"

    # Verbatim style
    VERBATIM_STYLE = "box"  # "box": dashed box around the block; "inline": markers in place
    VERBATIM_LINE_GAP = 0.06  # "inline" only: space between the two dashed lines
    VERBATIM_EDGE_WIDTH = 0.3  # width of the columns that hold the box's two edges
    VERBATIM_COLOR = "#2E6F9E"
    VERBATIM_LW = 1.2
    VERBATIM_LABEL = "VerbatimBox"  # tag drawn above the box; set "" to hide it
    VERBATIM_LABEL_FONT_SIZE = 8

    # Global phase tag
    GLOBAL_PHASE_FONT_SIZE = 8
    GLOBAL_PHASE_PADDING = 0.4  # gap above the top wire, as a fraction of ROW_HEIGHT

    # Label style
    QUBIT_LABEL_FONT_SIZE = 11
    MOMENT_LABEL_FONT_SIZE = 9
    FOOTER_FONT_SIZE = 9

    # Marker sizes
    SWAP_MARKER_SIZE = 8

    @classmethod
    def _display(cls, figure: object) -> None:  # noqa: ARG003
        """Show open matplotlib figures. Jupyter draws the figure inline."""
        plt.show()

    @classmethod
    def build_diagram(cls, circuit: cir.Circuit) -> Figure:
        """Build a matplotlib Figure for *circuit*.

        Args:
            circuit: The circuit to visualise.

        Returns:
            A ``matplotlib.figure.Figure``.
        """
        if not circuit.instructions:
            fig, ax = plt.subplots(figsize=(2, 1))
            ax.text(0.5, 0.5, "(empty circuit)", ha="center", va="center", fontsize=12)
            ax.axis("off")
            return fig

        if all(m.moment_type == MomentType.GLOBAL_PHASE for m in circuit._moments):
            fig, ax = plt.subplots(figsize=(3, 1))
            ax.text(
                0.5,
                0.5,
                f"Global phase: {circuit.global_phase}",
                ha="center",
                va="center",
                fontsize=12,
            )
            ax.axis("off")
            return fig

        layout = cls._compute_layout(circuit)
        return cls._render_layout(layout)

    @classmethod
    def _gate_box_width(cls, label: str) -> float:
        """Return the width of a gate box rendered with *label*."""
        char_width = cls.GATE_FONT_SIZE * 0.012
        text_width = len(label) * char_width
        return max(cls.GATE_BOX_MIN_WIDTH, text_width + cls.GATE_BOX_PADDING)

    @classmethod
    def _compute_column_x(cls, layout: CircuitLayout) -> tuple[list[float], list[float]]:
        """Compute the x center and width of each column based on box sizes.

        Columns are sized to fit the widest gate box they contain, plus a
        fixed gap. Columns with no boxes fall back to the default width.

        Returns:
            Tuple of ``(centers, widths)`` lists of length ``num_moments``.
        """
        n_cols = max(layout.num_moments, 1)
        widths = [cls.COL_WIDTH] * n_cols
        edge_cols = cls._verbatim_edge_cols(layout)
        for col in edge_cols:
            widths[col] = cls.VERBATIM_EDGE_WIDTH
        for elem in layout.elements:
            if isinstance(elem, GateBox) and elem.col not in edge_cols:
                widths[elem.col] = max(
                    widths[elem.col], cls._gate_box_width(elem.label) + cls.COL_GAP
                )
        centers: list[float] = []
        cursor = 0.0
        for w in widths:
            centers.append(cursor + w / 2)
            cursor += w
        return centers, widths

    @classmethod
    def _render_layout(cls, layout: CircuitLayout) -> Figure:
        n_rows = max(layout.num_qubits, 1)

        col_x, col_w = cls._compute_column_x(layout)
        total_width = sum(col_w)
        right_edge = total_width

        fig_width = max(4, cls.WIRE_EXTEND * 2 + total_width + 1.5)
        fig_height = max(2, n_rows * cls.ROW_HEIGHT + 1.5)
        fig, ax = plt.subplots(figsize=(fig_width, fig_height))
        fig.patch.set_facecolor(cls.BACKGROUND_COLOR)
        ax.set_facecolor(cls.BACKGROUND_COLOR)

        left_wire = col_x[0] - col_w[0] / 2 - cls.WIRE_EXTEND
        right_wire = right_edge + cls.WIRE_EXTEND

        cls._draw_qubit_wires(ax, layout, left_wire, right_wire)

        label_y_top = cls.ROW_HEIGHT * 0.8
        label_y_bottom = -(n_rows - 1) * cls.ROW_HEIGHT - cls.ROW_HEIGHT * 0.8
        cls._draw_moment_labels(ax, layout, col_x, label_y_top, label_y_bottom)

        cls._draw_elements(ax, layout, col_x)

        footer_width = right_wire + 0.5 - left_wire  # the footer's share of the x axis
        footer_lines = cls._build_footer_lines(layout, max_width=footer_width)
        if footer_lines:
            cls._draw_footer(ax, footer_lines, left_wire, label_y_bottom)

        cls._configure_axes(ax, left_wire, right_wire, label_y_top, label_y_bottom, footer_lines)
        fig.tight_layout()
        return fig

    @classmethod
    def _draw_qubit_wires(
        cls, ax: Axes, layout: CircuitLayout, left_wire: float, right_wire: float
    ) -> None:
        for row_idx, label in enumerate(layout.qubit_labels):
            y = -row_idx * cls.ROW_HEIGHT
            ax.plot(
                [left_wire, right_wire],
                [y, y],
                color=cls.WIRE_COLOR,
                lw=cls.WIRE_LW,
                zorder=1,
            )
            ax.text(
                left_wire - 0.15,
                y,
                f"{label} :",
                ha="right",
                va="center",
                fontsize=cls.QUBIT_LABEL_FONT_SIZE,
                fontfamily=cls.FONT_FAMILY,
                color=cls.LABEL_COLOR,
            )

    @classmethod
    def _draw_moment_labels(
        cls,
        ax: Axes,
        layout: CircuitLayout,
        col_x: list[float],
        label_y_top: float,
        label_y_bottom: float,
    ) -> None:
        moment_col_ranges: list[tuple[str, int, int]] = []
        for col_idx, label in enumerate(layout.moment_labels):
            if moment_col_ranges and moment_col_ranges[-1][0] == label:
                moment_col_ranges[-1] = (label, moment_col_ranges[-1][1], col_idx)
            else:
                moment_col_ranges.append((label, col_idx, col_idx))

        for label, col_start, col_end in moment_col_ranges:
            cx = (col_x[col_start] + col_x[col_end]) / 2
            for y_pos in (label_y_top, label_y_bottom):
                ax.text(
                    cx,
                    y_pos,
                    label,
                    ha="center",
                    va="center",
                    fontsize=cls.MOMENT_LABEL_FONT_SIZE,
                    fontfamily=cls.FONT_FAMILY,
                    color=cls.MOMENT_LABEL_COLOR,
                )

    @classmethod
    def _draw_elements(cls, ax: Axes, layout: CircuitLayout, col_x: list[float]) -> None:
        edge_cols, inline_cols, hidden_boxes = cls._verbatim_plan(layout)
        for elem in layout.elements:
            x = col_x[elem.col]
            if isinstance(elem, GateBox):
                if elem.col not in edge_cols and (elem.col, elem.row) not in hidden_boxes:
                    cls._draw_gate_box(ax, elem, x)
            elif isinstance(elem, ControlDot):
                cls._draw_control_dot(ax, elem, x)
            elif isinstance(elem, SwapMarker):
                cls._draw_swap_marker(ax, elem, x)
            elif isinstance(elem, Connection):
                if elem.col in inline_cols:
                    cls._draw_verbatim_line(ax, elem, x)
                elif elem.col not in edge_cols:
                    cls._draw_connection(ax, elem, x)
            elif isinstance(elem, BarrierMarker):
                cls._draw_barrier(ax, elem, x)
        cls._draw_verbatim_boxes(ax, layout, col_x)
        cls._draw_global_phase_labels(ax, layout, col_x)

    @classmethod
    def _verbatim_plan(
        cls, layout: CircuitLayout
    ) -> tuple[set[int], set[int], set[tuple[int, int]]]:
        """Return the verbatim edge columns, inline columns and hidden ``(col, row)`` boxes.

        In ``"box"`` mode the start and end columns are edges and draw no boxes. In
        ``"inline"`` mode the markers draw only on their first row, and the connection
        at their columns becomes a double dashed line.
        """
        if cls.VERBATIM_STYLE not in {"box", "inline"}:
            raise ValueError("VERBATIM_STYLE must be 'box' or 'inline'")
        if cls.VERBATIM_STYLE == "box":
            return cls._verbatim_edge_cols(layout), set(), set()
        names = {cls._short_label("StartVerbatim"), cls._short_label("EndVerbatim")}
        markers = [e for e in layout.elements if isinstance(e, GateBox) and e.label in names]
        first_row = min((e.row for e in markers), default=0)
        hidden = {(e.col, e.row) for e in markers if e.row != first_row}
        return set(), {e.col for e in markers}, hidden

    @classmethod
    def _draw_verbatim_boxes(cls, ax: Axes, layout: CircuitLayout, col_x: list[float]) -> None:
        """Draw one dashed box per verbatim block when ``VERBATIM_STYLE`` is ``"box"``."""
        if cls.VERBATIM_STYLE != "box":
            return
        for start_col, end_col in cls._verbatim_ranges(layout):
            cls._draw_verbatim_box(ax, col_x[start_col], col_x[end_col], max(layout.num_qubits, 1))

    @classmethod
    def _verbatim_ranges(cls, layout: CircuitLayout) -> list[tuple[int, int]]:
        """Return ``(start_col, end_col)`` for each verbatim block, in order."""
        boxes = [e for e in layout.elements if isinstance(e, GateBox)]
        starts = sorted({e.col for e in boxes if e.label == cls._short_label("StartVerbatim")})
        ends = sorted({e.col for e in boxes if e.label == cls._short_label("EndVerbatim")})
        return list(zip(starts, ends, strict=False))

    @classmethod
    def _verbatim_edge_cols(cls, layout: CircuitLayout) -> set[int]:
        """Columns that only hold a box edge. Empty unless drawn as a box."""
        if cls.VERBATIM_STYLE != "box":
            return set()
        return {col for pair in cls._verbatim_ranges(layout) for col in pair}

    @classmethod
    def _draw_verbatim_line(cls, ax: Axes, elem: Connection, x: float) -> None:
        """Draw an inline verbatim marker's line as two parallel dashed lines."""
        y_start = -elem.row_start * cls.ROW_HEIGHT
        y_end = -elem.row_end * cls.ROW_HEIGHT
        for dx in (-cls.VERBATIM_LINE_GAP / 2, cls.VERBATIM_LINE_GAP / 2):
            ax.plot(
                [x + dx, x + dx],
                [y_start, y_end],
                color=cls.CONNECTION_COLOR,
                lw=cls.CONNECTION_LW * 0.7,
                linestyle="--",
                zorder=2,
            )

    @classmethod
    def _draw_verbatim_box(cls, ax: Axes, x_start: float, x_end: float, n_rows: int) -> None:
        """Draw one dashed box around a verbatim block, across every qubit row."""
        top = cls.ROW_HEIGHT * 0.5
        bottom = -(n_rows - 1) * cls.ROW_HEIGHT - cls.ROW_HEIGHT * 0.5
        ax.add_patch(
            mpatches.FancyBboxPatch(
                (x_start, bottom),
                x_end - x_start,
                top - bottom,
                boxstyle=mpatches.BoxStyle.Round(pad=0.0, rounding_size=0.08),
                facecolor="none",
                edgecolor=cls.VERBATIM_COLOR,
                linewidth=cls.VERBATIM_LW,
                linestyle="--",
                zorder=1,
            )
        )
        if not cls.VERBATIM_LABEL:
            return
        ax.text(
            x_start + 0.2,
            top + 0.03,
            cls.VERBATIM_LABEL,
            ha="left",
            va="bottom",
            fontsize=cls.VERBATIM_LABEL_FONT_SIZE,
            fontfamily=cls.FONT_FAMILY,
            color=cls.VERBATIM_COLOR,
            zorder=4,
        )

    @classmethod
    def _build_footer_lines(
        cls, layout: CircuitLayout, max_width: float | None = None
    ) -> list[str]:
        """Return the footer text, one entry per drawn line.

        The additional-result-type and unassigned-parameter lists wrap to
        ``max_width`` (axis units), breaking only between items. ``None`` keeps
        each list on one line.
        """
        footer_lines: list[str] = []
        if layout.global_phase:
            footer_lines.append(f"Global phase: {layout.global_phase}")
        max_chars = (
            None if max_width is None else max(40, int(max_width / (cls.FOOTER_FONT_SIZE * 0.012)))
        )
        if layout.additional_result_types:
            footer_lines.extend(
                cls._wrap_items(
                    "Additional result types: ", layout.additional_result_types, max_chars
                )
            )
        if layout.unassigned_parameters:
            footer_lines.extend(
                cls._wrap_items("Unassigned parameters: ", layout.unassigned_parameters, max_chars)
            )
        return footer_lines

    @staticmethod
    def _wrap_items(prefix: str, items: list[str], max_chars: int | None) -> list[str]:
        """Join *items* after *prefix*, starting a new, indented line when one is full."""
        lines: list[str] = []
        line = prefix
        indent = " " * len(prefix)
        for i, item in enumerate(items):
            piece = item + ("," if i < len(items) - 1 else "")
            start = line in {prefix, indent}
            candidate = line + ("" if start else " ") + piece
            if max_chars is not None and not start and len(candidate) > max_chars:
                lines.append(line)
                line = indent + piece
            else:
                line = candidate
        lines.append(line)
        return lines

    @classmethod
    def _draw_footer(
        cls, ax: Axes, footer_lines: list[str], left_wire: float, label_y_bottom: float
    ) -> None:
        footer_y = label_y_bottom - cls.ROW_HEIGHT * 0.7
        for i, line in enumerate(footer_lines):
            ax.text(
                left_wire,
                footer_y - i * cls.ROW_HEIGHT * 0.5,
                line,
                ha="left",
                va="top",
                fontsize=cls.FOOTER_FONT_SIZE,
                fontfamily=cls.FONT_FAMILY,
                color=cls.FOOTER_COLOR,
            )

    @classmethod
    def _configure_axes(
        cls,
        ax: Axes,
        left_wire: float,
        right_wire: float,
        label_y_top: float,
        label_y_bottom: float,
        footer_lines: list[str],
    ) -> None:
        ax.set_xlim(left_wire - 1.5, right_wire + 0.5)
        y_top = label_y_top + 0.4
        y_bottom = label_y_bottom - 0.4
        if footer_lines:
            y_bottom -= len(footer_lines) * cls.ROW_HEIGHT * 0.5
        ax.set_ylim(y_bottom, y_top)
        ax.set_aspect("equal")
        ax.axis("off")

    @classmethod
    def _draw_gate_box(cls, ax: Axes, elem: GateBox, x: float) -> None:
        y = -elem.row * cls.ROW_HEIGHT

        box_width = cls._gate_box_width(elem.label)

        rect = mpatches.FancyBboxPatch(
            (x - box_width / 2, y - cls.GATE_BOX_HEIGHT / 2),
            box_width,
            cls.GATE_BOX_HEIGHT,
            boxstyle=mpatches.BoxStyle.Round(pad=0.05),
            facecolor=cls.GATE_FILL_COLOR,
            edgecolor=cls.GATE_EDGE_COLOR,
            linewidth=1.2,
            zorder=3,
        )
        ax.add_patch(rect)
        ax.text(
            x,
            y,
            elem.label,
            ha="center",
            va="center",
            fontsize=cls.GATE_FONT_SIZE,
            fontfamily=cls.FONT_FAMILY,
            color=cls.GATE_TEXT_COLOR,
            zorder=4,
        )

    @classmethod
    def _draw_control_dot(cls, ax: Axes, elem: ControlDot, x: float) -> None:
        y = -elem.row * cls.ROW_HEIGHT
        if elem.filled:
            circle = plt.Circle(
                (x, y),
                cls.CONTROL_DOT_RADIUS,
                color=cls.CONTROL_DOT_COLOR,
                zorder=4,
            )
        else:
            circle = plt.Circle(
                (x, y),
                cls.CONTROL_DOT_RADIUS,
                facecolor=cls.OPEN_CONTROL_FILL_COLOR,
                edgecolor=cls.CONTROL_DOT_COLOR,
                linewidth=1.5,
                zorder=4,
            )
        ax.add_patch(circle)

    @classmethod
    def _draw_swap_marker(cls, ax: Axes, elem: SwapMarker, x: float) -> None:
        y = -elem.row * cls.ROW_HEIGHT
        ax.plot(
            x,
            y,
            "x",
            markersize=cls.SWAP_MARKER_SIZE,
            color=cls.CONNECTION_COLOR,
            markeredgewidth=2,
            zorder=4,
        )

    @classmethod
    def _draw_global_phase_labels(cls, ax: Axes, layout: CircuitLayout, col_x: list[float]) -> None:
        for elem in layout.elements:
            if isinstance(elem, GlobalPhaseLabel):
                ax.text(
                    col_x[elem.col],
                    cls.ROW_HEIGHT * cls.GLOBAL_PHASE_PADDING,
                    elem.label,
                    ha="center",
                    va="bottom",
                    fontsize=cls.GLOBAL_PHASE_FONT_SIZE,
                    fontfamily=cls.FONT_FAMILY,
                    color=cls.CONNECTION_COLOR,
                    zorder=4,
                )

    @classmethod
    def _draw_connection(cls, ax: Axes, elem: Connection, x: float) -> None:
        y_start = -elem.row_start * cls.ROW_HEIGHT
        y_end = -elem.row_end * cls.ROW_HEIGHT
        ax.plot(
            [x, x],
            [y_start, y_end],
            color=cls.CONNECTION_COLOR,
            lw=cls.CONNECTION_LW,
            zorder=2,
        )

    @classmethod
    def _draw_barrier(cls, ax: Axes, elem: BarrierMarker, x: float) -> None:
        """Draw a barrier marker on a single qubit wire.

        Rendered as a small hatched rectangle centered on the qubit wire.
        One marker per targeted qubit; qubits not in the barrier's target
        get no marker.
        """
        y = -elem.row * cls.ROW_HEIGHT
        half_h = cls.ROW_HEIGHT * cls.BARRIER_HEIGHT_FRAC / 2
        half_w = cls.BARRIER_WIDTH / 2
        rect = mpatches.Rectangle(
            (x - half_w, y - half_h),
            cls.BARRIER_WIDTH,
            half_h * 2,
            facecolor=cls.BARRIER_FILL_COLOR,
            edgecolor=cls.BARRIER_COLOR,
            hatch=cls.BARRIER_HATCH,
            linewidth=cls.BARRIER_LW,
            zorder=2,
        )
        ax.add_patch(rect)
