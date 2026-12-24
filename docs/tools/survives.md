# What survives: `vuk what survives`

Coverage (`vuk you` prints it) says what code the specs ran, not what they checked.
To find a rule with no spec, break it: **`vuk what survives`** puts a `return` at the
top of each function in `modes/`, in turn, and runs the specs that run it. If none
fails, nothing checks what that function does. Either it needs a spec, or the
function does nothing a player could notice and can go.

```text
$ vuk what survives modes/bombs_dropped
Running the specs once, to see which run what...
modes/bombs_dropped/mode.py:45 mode_start: caught
modes/bombs_dropped/mode.py:67 lock_no_more: survived
...
8 of 9 functions broken, and a spec noticed.

Broken, and every spec still passed: spec what they do, or take them out.
  modes/bombs_dropped/mode.py:67 lock_no_more
```

Each function ends one of three ways:

| | |
|---|---|
| **caught** | a spec failed once it was broken: something checks it |
| **survived** | every spec still passed: listed, to spec or take out |
| **unrun** | no spec runs it at all: listed under *No spec runs these* |

A function with nothing to break (only a docstring, `pass` or a bare `return`) is
left out.

It works in a copy of the game, so your files never change, and it takes a while:
about a minute for every 20 functions. A path (`modes/bombs_dropped`, or one file)
breaks only what's under it. Like `vuk you --entirely`, it's for before a release.

Writing the specs it asks for is [Writing specs](../testing/writing-specs.md).
