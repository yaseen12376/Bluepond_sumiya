"""What a module is (modules-v1, 6 Dec 2026; the user: "make every thing modular so I can use things according to modules").

A module is one area of the app a reviewer can switch on or off as a whole (Reading documents, Estimates & payments,
Photos, Rooms, Intake). Each module has parts: the feature switches it is made of, each still read where the code always
read it (os.environ or app.config.settings). The registry (app/modules/registry.py) decides each switch's value and
writes it there; this file only describes them.
"""
from __future__ import annotations

from dataclasses import dataclass, field

ON, OFF = "on", "off"
TRUE_WORDS = ("on", "1", "true", "yes")


@dataclass(frozen=True)
class Part:
    key: str  # the switch, as named in backend/.env (FORM_KIND_DESC)
    label: str  # what a reviewer calls it, in plain words
    about: str  # one sentence: what it does when on
    default: str = OFF  # the code's own default, when neither the Admin page nor backend/.env says
    choices: tuple[str, ...] = (OFF, ON)  # the first is the "off" value a module-off forces
    attr: str | None = None  # app.config.settings attribute that mirrors it, if the code reads it there
    note: str = ""  # what is known about it (its last check), shown beside it
    proof: str = ""  # passed | trial | failed: the badge beside it
    restart: bool = False  # read once at startup: a change applies at the next restart

    @property
    def off(self) -> str:
        return self.choices[0]

    def parse(self, value: str):
        """The value as app.config.settings holds it: a bool for on/off switches, else the text."""
        if self.choices == (OFF, ON):
            return value.strip().lower() in TRUE_WORDS
        return value


@dataclass(frozen=True)
class Module:
    key: str  # reading | intake | payments | photos | rooms
    label: str
    about: str
    parts: tuple[Part, ...] = field(default_factory=tuple)
    screens: str = ""  # where it shows in the app, for the Admin page

    @property
    def switch(self) -> str:
        """The module's own switch: MODULE_PHOTOS=off turns every part off, whatever each part says."""
        return f"MODULE_{self.key.upper()}"
