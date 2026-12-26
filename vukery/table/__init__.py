"""Balls on vuk me's playfield: the table they roll on, in plain Python (no window, no pyglet).

``vuk me`` draws it and plays it against the simulated game; specs play it on their own. The
engine never imports it. Lengths are in playfield widths (a table is 1 wide and, from a 1:2
map, 2 long), from its bottom left, so y goes up the table, as the dashboard's positions do.

- **A field** (:mod:`vukery.table.field`) is a level's walls, from its black and white map:
  white rolls, black is a wall.
- **Balls** roll down the table's slope, bounce off the walls and each other, and can be held
  and dragged (:mod:`vukery.table.ball`).
- **Flippers** (:mod:`vukery.table.flipper`) swing up while they're up and back when they're
  not, and hit the ball with the speed of the part that meets it.
- **The table** (:mod:`vukery.table.table`) steps them all, and says which switches went active or
  inactive, and which ball device took one.
"""
