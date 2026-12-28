# vukery: notes for agents

This is `AGENTS.md`; `CLAUDE.md` is a link to it, for agents that read only their own file.

vukery is a very opinionated pinball framework based on the Mission Pinball
Framework (MPF) 0.57 (the 0.57.x branch), built to be simple, lean and LLM-friendly.

**Docs live in two places:**
- **`docs/`** holds the user-facing docs, which are committed and published
  to vukery.com. `README.md` is a symlink to `docs/index.md`.
- **`notes/`** holds the build notes, which are **git-ignored**:
  `notes/PLAN.md` (what we're building and in what order) and
  `notes/DECISIONS.md` (every decision, with why and what it costs). They
  may not exist in your checkout.

  Never move build notes into `docs/`, and never link to `notes/` from a
  committed file.

When a decision conflicts with your instincts, the decision wins. If you
think one is wrong, say so instead of working around it.

## Hard rules

- **Nothing but praise for MPF and the Mission Pinball team.** vukery is
  an opinionated departure, never a criticism. In docs, comments, commit
  messages and anything public, describe what vukery does ("vukery checks
  the firmware minimum"), never what MPF gets wrong. "Coming from MPF"
  sections map names and concepts; they don't compare quality.

- **Never depend on the `mpf` package.** Don't install, import or vendor
  it. Copying individual MPF files is fine, but only with
  `scripts/import_mpf.py`:
  - it fetches from GitHub at the pinned commit
    `9ef886f4f263db44704f09a87bfd11229036ab5c` (0.57.x head, 0.57.6);
  - it adds a permalink header and an entry in `vukery/_mpf/NOTICE`;
  - it commits the verbatim copy on its own.

  Change the copied code only in later commits. Never hand-copy MPF code,
  and never copy from a local `site-packages`.
- **YAML is only for configurable things:** the hardware, displays, sound
  tracks, a sound that needs a setting, keyboard, operator settings, and
  where each light and switch physically sits (`config/dashboard.yaml`).
  Everything a game does is Python, in the mode it belongs to: rules,
  scenes, shows (`@show` functions in `shows.py`), multiballs, ball saves,
  ball holds and player variables. MPF's YAML for those still loads, so a
  game can move over a piece at a time; never write new ones that way.
- **Migrations are rewrites.** A game moving from MPF is written as if it
  had been made in vukery: the MPF version says how it should behave, never
  how the code is laid out.
- **No `CustomCode`.** Anything that hooks into the machine is a `Mode`,
  named for what it does (`HoleScore`, not `Custom`). Always-on code uses
  `is_game = False`. Customize a built-in mode by subclassing it.
- **No Godot, no MPF 0.8x, no BCP.** Media controllers use vukery's own
  JSON media protocol. The default media controller uses pyglet, and the
  engine never imports any media library.
- **Every `vuk` command reads as "vuk ___"** (`vuk it`, `vuk me`, `vuk us`,
  `vuk you`, `vuk up`, `vuk on`, `vuk off`, `vuk what`…). Name a new one the same way.
- **The CLI is `vuk`.** Environment variables, not flags, set the
  environment and logging: `VUK_ENV` (default `development`) and `VUK_LOG`
  (one level for everything: `debug`, `info`, `warning` or `error`).
  Per-component levels go in the `logging:` config. Components log under
  dotted names through `vukery.core.log`, never a private debug flag.
- **Environments are enforced in code:**
  - `test` never opens serial ports or touches hardware;
  - `development` needs `--hardware` to touch hardware;
  - `production` refuses to start without coil limits and the watchdog
    (CobraPin and legacy OPP boards have no watchdog: there it starts with a
    warning);
  - the simulated platforms are named `development` and `test`, never
    "virtual" or "smart_virtual";
  - game code never branches on the environment.
- **Linux and macOS only. No Windows**, now or later (user's call). Don't
  add Windows code paths, ports or docs; `vuk` refuses to run there.
- **Coil safety isn't optional.** Pulse and hold limits are enforced in
  the engine, and the `vuk me` dashboard can never fire a coil.

## Conventions

- Python 3.15. Use `uv`, `ruff`, `pyright` in strict mode, `pytest-cov`
  and `pytest`.
- **Run `uv run pyright` and `uv run ruff check vukery tests examples scripts`
  on the whole project before committing**, not just the files you changed;
  CI fails on either. Files copied from MPF are listed in `pyproject.toml`
  and left out of both; add a new copy there, and nothing else.
- **Readable layout** (user's convention, here and in COMBAT), checked by
  hand in review, with ruff's line-length check (E501) failing past 100:
  - **name the parts:** build a nested value step by step in named variables
    (`warning = Scene(...)`, then `return Scene(warning.blinks(...))`), not as
    one nested expression or a chain of calls across lines;
  - **one argument per line, with a trailing comma,** once a call, signature
    or literal doesn't fit on one line or holds another call;
  - **a blank line between the steps** of a function (building the parts,
    then using them; the early returns, then the work);
  - **lines of 100 at most;** a comment that would go past it goes on its
    own line above. Aligned trailing comments are fine (they explain lines
    in the examples): no `ruff format`.
  - Code copied from MPF keeps MPF's style until it's actually reworked
    (it's left out of ruff already).
- **Sandi Metz's rules** (`vukery/sizes.py`): a class of 100 lines of code at
  most, a function of 10 steps (statements), 4 parameters (`self`, `*args` and
  `**kwargs` aside). `tests/test_its_own_size.py` fails on anything new past
  them; what was past them already is in `tests/still_too_big.txt`, to cross
  off as it's fixed, never to add to. `_mpf` and the templates are left out.
- **Prefer `match` / `case` over chains of `if` / `elif` / `else`** wherever
  it fits: dispatching on values, types, config shapes or message headers.
  Plain `if` is fine for a single condition or guard. Code copied from MPF
  stays close to the original until it's properly reworked, so its diffs
  against the import commit stay readable.
- **Anything that answers yes or no reads like a question,** in Python and in
  YAML: a function, a property, a setting, an option, a config key. It starts
  with `is_`, `will_`, `can_` or `has_`, never `does_` (`will_ball_return()`,
  `is_complete`, `will_block=True`, `is_auto_launch: false`, `can_enable`).
  Actions that also report how they went (`eject()`, `reset()`) keep their
  verb. So does state: `is_enabled`, a mode's `is_active`, a drop target's
  `is_complete`.
- **Keep MPF's names wherever there's an equivalent,** except where they
  repeat their place or a yes or no isn't a question: events (`ball_started`,
  `mode_<name>_started`, `<switch>_active`), sections, config keys and device
  fields (`fast:`, `io_loop`). That's what makes MPF games easy to migrate
  with an LLM. A name that repeats its place is shorter (`BallHold(balls=…)`,
  `balls:` in `ball_holds:`, not `balls_to_hold`). Every name vukery changed
  is in the tables in `docs/getting-started/coming-from-mpf.md`, and refused
  with its new one: a mode setting in `RENAMED` (`vukery/core/modes.py`), a
  config key in `RENAMED_SETTINGS` (`vukery/core/errors.py`). Events, saved
  machine variables and code copied from MPF keep MPF's names.
- **One method per concept, with options. Never combined helper names.**
  Tests use pytest with pytest-describe (`describe_` / `context_` /
  `it_`):
  - `game.switch("s_hole")` (with options `state=`, `hold=`, `times=`,
    `every=`) replaces MPF's `hit_and_release_switch` family;
  - `game.advance(seconds)` is always a separate, consecutive call;
  - assertions are `expect(...)` matchers named after MPF's assertions
    (`expect(game.mode("base")).to_be_running()`), **never a bare `assert`**.
    Add a matcher to `vukery.testing` when one is missing.
- **Game folder layout:**
  - `config/`, with `config/environments/<env>` deep-merged over the
    shared files. By convention each section has its file
    (`CONFIG_FILES` in `vukery/core/config.py`: `switches.yaml`,
    `lights.yaml`, `coils.yaml`, `playfield.yaml`, `game.yaml`,
    `media.yaml`, `sounds.yaml`…, the rest in `machine.yaml`); never
    enforced, and `vuk it --organize` applies it. A new section needs a
    file there;
  - `modes/<name>/`, one folder per mode: `mode.py` holds the class and
    whatever configures it (settings, the scoring table); bigger parts go
    in files next to it (`scenes.py`, `shows.py`, helper modules). One file is
    allowed (only `examples/basic` does it). `modes/vukery/` is reserved for
    game-specific overrides and monkey patches, and `modes/shared/` for what
    several modes use (the theme, shared scenes, helpers): a mode never imports
    from another mode;
  - `assets/{sounds,images,videos,shaders,fonts}/`, where assets are named by file
    name without the extension. A folder in `sounds/` is a track's, and
    numbered sounds (`rev1`, `rev2`) are a pool (`rev`).
- **Game code is written as `docs/getting-started/conventions.md` says,** and
  `vuk it` puts the short version in a new machine's `AGENTS.md`: keep both in
  step. Handlers take only the arguments they use (never `**_`), one `@on`
  takes several names, lights are lit with `self.light`, scenes take
  `seconds=`, every player variable is in its mode's `player_vars` (any other
  is an error), and games have no type hints.
- **Modular:** build one implementation, but keep a clean plug-in
  boundary (entry points) for media controllers, platforms and mode
  libraries.
- **Lean:** don't add features no current game needs. Check the non-goals
  in `notes/PLAN.md` before expanding scope.
- **Versioning: every push to `main` bumps the patch version.**
  - Run `uv version --bump patch` (the version lives only in
    `pyproject.toml`; `vukery.__version__` reads it).
  - Run `uv run python scripts/docs_hooks.py`: it stamps the new version
    where the docs name the latest (a docs spec fails until it's done).
  - Add an entry to `docs/changelog.md`.
  - Commit, then tag `vX.Y.Z` and push the tag with `main`.
  - A breaking change bumps the minor version (`uv version --bump minor`): 0.1.0 shortened
    names that repeated their place. Otherwise patch.
  - **A minor version gets at least a day out before the next one:** no minor bump within
    24 hours of the last `vX.Y.0` tag (`git log -1 --format=%ci vX.Y.0`). A breaking change
    before then ships as a patch that keeps the old names working (turned into the new ones),
    and the next minor removes them.
- **Run the specs with `uv run vuk you`** here, and `vuk you` (or
  `uv run vuk you`) in machine folders, never plain `pytest`. In a machine
  folder, an installed `vuk` hands off to the machine's own (`uv run vuk`). It sets the test environment and measures coverage.
- **Coverage stays at 95% or more** (`fail_under` in `pyproject.toml`): the
  whole suite fails under it, here and in CI. New code comes with specs that
  run it. The window specs need a screen (CI draws on a virtual one): with the
  Mac's display asleep they skip, and a local total reads about half a point low.
- **Record new decisions** in `notes/DECISIONS.md`, newest first, with what
  was decided, why, and what it costs.
- **Every config setting is in `examples/reference`.** A section keeps the
  settings it takes in a named constant (`SETTINGS`…) and refuses anything
  else. Adding a setting or a section means showing it there, with its
  default and choices; its specs fail until you do. Nobody should learn a
  setting exists by searching the code.
- **Examples are the tutorial.** Code in `examples/` (config, modes, specs) has
  comments on the lines that show a concept (priority, scoring, blocks,
  scenes…), not on every line. Keep them current when an example changes.
- **In `docs/`, every mention of COMBAT links to
  [its repo](https://github.com/deathsave/combat)** (code blocks aside).
- **Build the docs as you build the features.** Every user-visible change
  updates its page in `docs/` and its line in `docs/reference/status.md` in the same
  commit. Pages say plainly what works in 0.1.x and what's planned, and never
  describe planned features as working. User docs (how to use vukery,
  `MIGRATING.md`, `MEDIA_PROTOCOL.md`, `SEMANTICS.md`) go in `docs/`, are
  listed in `mkdocs.yml`'s `nav`, and must pass
  `uv run mkdocs build --strict`.
- **The docs cover the code, and a report says how much:** `uv run python
  scripts/docs_coverage.py`, run by the specs and CI. Everything public has a
  docstring (a setting, a public `ClassVar`, has one under it) and is named on
  its page in the guides; every event vukery posts is named in the docs;
  changes since the last tag have an entry under `## Unreleased`; and all the
  code's docstrings stay above `AT_LEAST`, which only goes up.
  `scripts/api_reference.py` says what's public and what only vukery calls; the
  API reference's pages are written from it as the site is built.

## Reference material

- MPF 0.57.x on GitHub at the pinned commit is the reference for the
  rewrite. MPF's tests list the behaviors to cover.
- Two games run on vukery: COMBAT (`../combat`, FAST Nano) and Grand Prix
  (`../grand-prix`, legacy OPP boards and a CobraPin). In each, the vukery
  version is the repo's `main` and the MPF version its `mpf` branch. Fallout
  (`../fallout`) comes later.
