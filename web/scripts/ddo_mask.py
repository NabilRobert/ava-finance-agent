"""DDO's background motif for make_themes.py: Doom's hooded mask as a one-colour stencil, in a
60 x 66 half-drop tile. Copied from the redesign's yosan-redesign-scripts/mask.py (the drawing
the DDO boards use, 2026-12-14), so the app's tile and the boards' are the same shape.

DDO's background motif: Doom's hooded mask as a small one-colour stencil, in a half-drop repeat.

An original, simplified drawing in the style of the user's flat reference icon: a rounded hood whose
edge dips to a point over the forehead, a steel mask in the hood's opening with rivets, slanted eye
slits, a nose wedge, cheek seams and a barred mouth grille. One mask is about 25 x 27 px; the tile
is 60 x 66 with a second mask offset by half in both directions, like a wallpaper of the icon.

It is one evenodd path built from nested shapes: hood (filled) > opening (hole) > mask (filled) >
eyes, rivets, nose, seams, mouth (holes) > grille bars (filled). Shapes at one level never overlap
each other, so evenodd keeps the nesting exact.
"""

TILE_W, TILE_H = 60, 66
# One mask's reach around its anchor (centre of the top edge): left, top, right, bottom.
REACH = (-13, -2, 13, 27)


def circle(cx: float, cy: float, r: float) -> str:
    return f"M{cx + r} {cy}a{r} {r} 0 1 0-{2 * r} 0a{r} {r} 0 1 0 {2 * r} 0Z"


def hood(x: float, y: float) -> str:
    """The hood (filled, its tip flopping up at the top left) and its opening (hole), whose
    top dips to a point over the forehead."""
    outer = (
        f"M{x - 11} {y + 7}Q{x - 11.6} {y + 1} {x - 8.8} {y - 1.8}Q{x - 6.4} {y} {x - 3} {y}"
        f"H{x + 4}Q{x + 11} {y} {x + 11} {y + 7}"
        f"L{x + 12.5} {y + 21}Q{x + 12.5} {y + 27} {x + 6.5} {y + 27}H{x - 6.5}"
        f"Q{x - 12.5} {y + 27} {x - 12.5} {y + 21}Z"
    )
    opening = (
        f"M{x - 8} {y + 6.5}Q{x - 8} {y + 4} {x - 5} {y + 4}H{x - 2.5}L{x} {y + 7}"
        f"L{x + 2.5} {y + 4}H{x + 5}Q{x + 8} {y + 4} {x + 8} {y + 6.5}"
        f"L{x + 9} {y + 19}Q{x + 9} {y + 24.5} {x + 4} {y + 24.5}H{x - 4}"
        f"Q{x - 9} {y + 24.5} {x - 9} {y + 19}Z"
    )
    return outer + opening


def face(x: float, y: float) -> str:
    """The steel mask (filled), sitting in the opening with a shadow gap all round."""
    return (
        f"M{x - 6.8} {y + 6.8}H{x - 3}L{x} {y + 9.6}L{x + 3} {y + 6.8}H{x + 6.8}L{x + 7.3} {y + 16}"
        f"L{x + 5.6} {y + 19.5}"
        f"L{x + 3.4} {y + 23}H{x - 3.4}L{x - 5.6} {y + 19.5}L{x - 7.3} {y + 16}Z"
    )


def features(x: float, y: float) -> str:
    """Holes in the mask: rivets, eye slits (low by the nose), nose wedge, cheek seams, mouth;
    then the bars."""
    rivets = circle(x - 4.6, y + 8.6, 0.65) + circle(x + 4.6, y + 8.6, 0.65)
    left_eye = f"M{x - 6} {y + 11}L{x - 1.8} {y + 12.2}V{y + 13.8}L{x - 6} {y + 13.2}Z"
    right_eye = f"M{x + 6} {y + 11}L{x + 1.8} {y + 12.2}V{y + 13.8}L{x + 6} {y + 13.2}Z"
    nose = f"M{x} {y + 13.6}L{x + 1.2} {y + 16.8}H{x - 1.2}Z"
    left_seam = f"M{x - 5.4} {y + 14.6}H{x - 4.8}L{x - 3.9} {y + 19.6}H{x - 4.5}Z"
    right_seam = f"M{x + 5.4} {y + 14.6}H{x + 4.8}L{x + 3.9} {y + 19.6}H{x + 4.5}Z"
    mouth = f"M{x - 3.1} {y + 18.6}H{x + 3.1}V{y + 20.1}H{x - 3.1}Z"
    bars = f"M{x - 1.3} {y + 18.6}h.5v1.5h-.5ZM{x + 0.8} {y + 18.6}h.5v1.5h-.5Z"
    return rivets + left_eye + right_eye + nose + left_seam + right_seam + mouth + bars


def mask(x: float, y: float) -> str:
    """Path data for one hooded mask anchored at the centre of its top edge."""
    return hood(x, y) + face(x, y) + features(x, y)


def visible_copies(bases: tuple[tuple[int, int], ...]) -> list[tuple[int, int]]:
    """Each mask plus its copies one tile over, where they overlap this tile, so the repeat
    has no seams."""
    copies = []
    for x, y in bases:
        for dx in (-TILE_W, 0, TILE_W):
            for dy in (-TILE_H, 0, TILE_H):
                cx, cy = x + dx, y + dy
                left, top, right, bottom = (
                    cx + REACH[0],
                    cy + REACH[1],
                    cx + REACH[2],
                    cy + REACH[3],
                )
                if right > 0 and left < TILE_W and bottom > 0 and top < TILE_H:
                    copies.append((cx, cy))
    return copies


def tile_shapes() -> str:
    """SVG shapes for one tile, with {colour} and {opacity} placeholders like patterns.TILES."""
    faces = "".join(mask(x, y) for x, y in visible_copies(((15, 3), (45, 36))))
    return f"<path fill='{{colour}}' fill-opacity='{{opacity}}' fill-rule='evenodd' d='{faces}'/>"
