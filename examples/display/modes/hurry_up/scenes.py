"""The hurry-up's scene: what it's still worth, counting down, over turning rays."""

from vukery.media.scenes import Scene, Shader, Text, scene


@scene
def hurry_up():
    # assets/shaders/rays.frag, over the whole scene; its uniforms by name, from values
    rays = Shader("rays", values={"rays": 16, "color": [1.0, 0.8, 0.0]})
    title = Text("HURRY UP", y=0.75, size=0.15)
    worth = Text("{hurry_up.worth}", y=0.4, size=0.25)      # published by count_from

    return Scene(rays, title, worth, font="Courier New")      # first is under the rest
