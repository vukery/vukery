"""The hurry-up's scene: what it's still worth, counting down."""

from vukery.media.scenes import Scene, Text, scene


@scene
def hurry_up():
    title = Text("HURRY UP", y=0.75, size=0.15)
    worth = Text("{hurry_up.worth}", y=0.4, size=0.25)      # published by count_from

    return Scene(title, worth, font="Courier New")
