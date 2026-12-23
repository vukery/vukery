"""vukery holds itself to Sandi Metz's rules (``vukery.sizes``), as ``vuk what smells`` does a game.

What was past them when the rules came in is listed in ``still_too_big.txt``: it can only get
shorter. Something new past them fails, and so does something listed that isn't any more, so the
list says how much is left. ``_mpf`` (MPF's own code) and the templates aren't held to them.
"""

import ast
from pathlib import Path

from vukery.sizes import too_big
from vukery.testing import expect

VUKERY = Path(__file__).parent.parent / "vukery"
LEFT_OUT = ("_mpf", "templates")
LISTED = Path(__file__).parent / "still_too_big.txt"


def past_the_rules():
    """Each class, function and list of parameters past them, as ``path name kind``."""
    found = set()
    for path in sorted(VUKERY.rglob("*.py")):
        if any(part in path.parts for part in LEFT_OUT):
            continue
        source = path.read_text()
        for big in too_big(ast.parse(source), source.splitlines()):
            found.add(f"{path.relative_to(VUKERY.parent)} {big.name} {big.kind}")
    return found


def _listed():
    lines = LISTED.read_text().splitlines()
    return {line for line in lines if line and not line.startswith("#")}


def describe_vukerys_own_code():
    def it_adds_nothing_past_sandi_metzs_rules():
        expect(sorted(past_the_rules() - _listed())).to_equal([])

    def it_crosses_off_what_isnt_past_them_any_more():
        expect(sorted(_listed() - past_the_rules())).to_equal([])
