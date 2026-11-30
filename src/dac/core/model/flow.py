"""A declared program flow: ordered steps, each naming the function that performs it."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FlowStep:
    """One step of the flow a project declares in `[tool.dac.map]`.

    `target` is `package.module:function` or `package.module:Class.method`, with the absolute
    module name; `group` is a free label shared by consecutive steps that belong together.
    """

    name: str
    target: str
    group: str = ""
