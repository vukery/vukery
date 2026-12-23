"""Sandi Metz's rules, measured: what counts as a step, a line and a parameter."""

import ast

from vukery.sizes import parameters, steps, too_big
from vukery.testing import expect


def _function(code):
    return ast.parse(code).body[0]


def describe_steps():
    def it_counts_a_call_over_many_lines_once():
        call = "def f():\n    post(\n        'a',\n        'b',\n        'c',\n    )\n"
        expect(steps(_function(call))).to_equal(1)

    def it_leaves_out_the_docstring():
        expect(steps(_function('def f():\n    """What it does."""\n    go()\n'))).to_equal(1)

    def it_counts_whats_inside_an_if_and_its_else():
        code = "def f(x):\n    if x:\n        a()\n        b()\n    else:\n        c()\n"
        expect(steps(_function(code))).to_equal(4)

    def it_counts_each_case_and_each_except():
        code = (
            "def f(x):\n"
            "    match x:\n"
            "        case 1:\n"
            "            a()\n"
            "        case _:\n"
            "            pass\n"
            "    try:\n"
            "        b()\n"
            "    except OSError:\n"
            "        c()\n"
        )
        # the match, 2 cases and their bodies; the try, b, the except and c
        expect(steps(_function(code))).to_equal(9)

    def it_counts_a_function_inside_as_one():
        code = "def f():\n    def g():\n        a()\n        b()\n    return g\n"
        expect(steps(_function(code))).to_equal(2)


def describe_parameters():
    def it_leaves_out_self_and_what_passes_through():
        code = "def f(self, a, b, *args, c=1, **kwargs):\n    pass\n"
        expect(parameters(_function(code))).to_equal(3)


def describe_lines_of_a_class():
    def it_counts_code_not_blanks_comments_or_docstrings():
        body = '    """Says what it is."""\n\n    # a comment\n' + "    a = 1\n" * 99
        code = f"class Big:\n{body}"                  # with its class line, 100
        expect(list(too_big(ast.parse(code), code.splitlines()))).to_equal([])

        code += "    b = 2\n"
        found = list(too_big(ast.parse(code), code.splitlines()))
        expect([(big.kind, big.size) for big in found]).to_equal([("class", 101)])
