"""The bed in the cottage interior."""

from obj.interior.prop import InteriorProp


class Bed(InteriorProp):
    """A timber bed with a straw mattress, headboard along the back-right wall."""

    sprite = "bed"
    height = 92
    footprint = (2, 3)
    blocks = True
    # The headboard stands against the wall, at the far end of the footprint.
    draw_offset = (6, -8)
