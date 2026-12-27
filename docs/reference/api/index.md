# API reference

Every class, function, method, property and setting a game can use, each with its docstring: what
`vukery`, `vukery.shows`, `vukery.media.scenes`, `vukery.modes` and `vukery.testing` export, and
what a part is as its mode runs. The rest of these docs say how they're used, with examples; this
says what each one is.

- [Modes](modes.md): `Mode`, `on`, `Score`, `Award` and `BLOCK`
- [Parts](parts.md): banks, counters and ladders, mystery awards, skill shots, extra balls,
  carousels and music
- [Ball devices](ball-devices.md): multiballs, multiball locks, ball holds and ball saves
- [Shows and scenes](shows-and-scenes.md): `vukery.shows` and `vukery.media.scenes`
- [Built-in modes](built-in-modes.md): `vukery.modes`, each one's own settings and methods
- [Testing](testing.md): `expect` and the `game` a spec takes
- [Events](events.md): every event vukery posts, and where each is described

Its pages are written from the code as the site is built, so they're never behind it. A spec
(`tests/test_public_api.py`) and the docs' coverage report (`scripts/docs_coverage.py`) fail when
something public has no docstring, or isn't described in the guides.
