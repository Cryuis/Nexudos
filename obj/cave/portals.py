"""The acts behind the portals, and whether the player may go there yet.

To open another act, build the place it leads to, as obj/cave/act_one.py does for
Act 1, add it to GridGame.act_place in main.py, and set the act's is_open to True
here. Its chains and its "Opens soon" then go away by themselves.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Act:
    number: int
    is_open: bool
    light: tuple  # color of the light it throws into the cave

    @property
    def name(self):
        return f"Act {self.number}"


ACTS = (
    Act(1, True, (130, 230, 170)),
    Act(2, False, (232, 160, 84)),
    Act(3, False, (255, 84, 28)),
    Act(4, False, (110, 190, 255)),
    Act(5, False, (176, 96, 255)),
)
BY_NUMBER = {act.number: act for act in ACTS}
OPENS_SOON = "Opens soon"
