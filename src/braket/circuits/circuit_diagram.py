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

from abc import ABC, abstractmethod

import braket.circuits.circuit as cir


class CircuitDiagram(ABC):
    """A class that builds circuit diagrams."""

    @staticmethod
    @abstractmethod
    def build_diagram(circuit: cir.Circuit) -> object:
        """Build a diagram for the specified `circuit`.

        Subclasses narrow the return type: text diagrams return a ``str``, and
        graphical diagrams return a drawing object such as a matplotlib ``Figure``.

        Args:
            circuit (cir.Circuit): The circuit to build a diagram for.

        Returns:
            object: The circuit diagram.
        """
