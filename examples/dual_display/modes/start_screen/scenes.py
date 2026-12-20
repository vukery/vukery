"""Between games: a title on the main display, "press start" on the apron."""

from vukery.media.scenes import Scene, Text, scene


@scene
def title():
    name = Text("vukery", y=0.45, size=0.25, color="ffcc00")

    # From where it's placed (y=0.45) up to y=0.55 and back again, forever
    return Scene(name.moves(y=0.55, seconds=2, does_repeat=True, does_return=True))


@scene
def press_start():
    prompt = Text("PRESS START", y=0.5, size=0.2)

    return Scene(
        prompt.blinks(every=0.4, does_fade=True),   # fades out and in
        background="202060",
    )
