"""The start screen. Positions and sizes are fractions of the display (0.5, 0.5 is the middle)."""

from vukery.media.scenes import Image, Scene, Text, scene


@scene
def start_screen():
    return Scene(
        Image("stars"),   # assets/images/stars.png, filling the screen; listed first, so it's behind the texts
        Text("vukery", y=0.6, size=0.2, color="ffcc00"),
        Text("PRESS START", y=0.3, size=0.08).blinks(every=0.5),   # on half a second, off half a second
    )
