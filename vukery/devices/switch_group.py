"""Switch groups (``switch_groups:``): an ordered set of switches that acts like one switch.

```yaml
switch_groups:
  lanes: s_lane_a, s_lane_b, s_lane_c   # or a list
```

The order means something: a switch's place in the group is its ``index``.
``@on.switch("lanes")`` runs when any of them changes, and can take
``index`` and ``switch`` (the one that changed). A ``Bank`` pairs a switch
group with a light group of the same length.
"""

from collections.abc import Iterator, Mapping
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.switches import Switch
from vukery.core.yaml_values import names


class SwitchGroup:
    def __init__(self, name: str, switches: list[Switch]):
        self.name = name
        self.switches = switches

    @classmethod
    def from_yaml(cls, name: str, value: Any, switches: Mapping[str, Switch]) -> SwitchGroup:
        members = names(value, f"switch_groups: {name}")
        if not members:
            raise ConfigError(f"switch_groups: {name}: list its switches, in order")
        if name in switches:
            raise ConfigError(f"switch_groups: {name}: there's already a switch with that name")
        if unknown := [member for member in members if member not in switches]:
            raise ConfigError(f"switch_groups: {name}: no switch named {', '.join(unknown)}")
        if len(set(members)) != len(members):
            raise ConfigError(f"switch_groups: {name}: a switch is listed twice")
        return cls(name, [switches[member] for member in members])

    def __iter__(self) -> Iterator[Switch]:
        return iter(self.switches)

    def __len__(self) -> int:
        return len(self.switches)

    def __getitem__(self, index: int) -> Switch:
        return self.switches[index]

    def index(self, name: str) -> int:
        """Where a switch is in the group."""
        return [switch.name for switch in self.switches].index(name)

    def __repr__(self) -> str:
        return f"<SwitchGroup {self.name}: {', '.join(switch.name for switch in self.switches)}>"
