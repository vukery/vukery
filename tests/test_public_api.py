"""The docs cover vukery: what's public (scripts/api_reference.py says what is) has a docstring
and is described in the guides, every event is named, changes have a changelog entry, and the
API reference has every class a game gets. The numbers are scripts/docs_coverage.py's: its report
is these, a line each."""

from scripts import api_reference, docs_coverage
from scripts.api_reference import classes, exported, where
from vukery.testing import expect


def describe_the_docs_coverage():
    def it_names_everything_a_game_can_import():
        expect(docs_coverage.imports_named().missing).to_equal([])

    def it_gives_everything_a_game_can_import_a_docstring():
        expect(docs_coverage.imports_described().missing).to_equal([])

    def it_gives_every_class_a_docstring():
        expect(docs_coverage.classes_described().missing).to_equal([])

    def it_names_every_public_member_on_its_page():
        expect(docs_coverage.members_on_their_page().missing).to_equal([])

    def it_says_where_each_module_is_described():
        modules = {owner.__module__ for cls in classes() for owner, _ in api_reference.members(cls)}
        expect(sorted(modules - docs_coverage.GUIDES.keys())).to_equal([])

    def it_gives_every_public_member_a_docstring():
        expect(docs_coverage.members_described().missing).to_equal([])

    def it_names_every_event_vukery_posts():
        expect(docs_coverage.events_named().missing).to_equal([])

    def it_has_a_changelog_entry_for_changes_since_the_last_tag():
        expect(docs_coverage.changelog_kept().missing).to_equal([])

    def it_keeps_all_the_codes_docstrings_above_their_floor():
        expect(docs_coverage.all_code_described().is_covered).to_be_true()


def describe_the_api_reference():
    def it_has_every_class_a_game_gets():
        written = "\n".join(api_reference.pages().values())
        paths = {value: f"{module}.{name}" for module, name, value in exported()}
        missing = [
            where(cls)
            for cls in classes()
            if f"::: {paths.get(cls)}\n" not in written and f"::: {where(cls)}\n" not in written
        ]
        expect(sorted(missing)).to_equal([])

    def it_lists_every_event():
        page = docs_coverage.events_page()
        expect(page.count("\n| `")).to_equal(len(docs_coverage.events()))

    def it_sums_up_each_page_in_a_table():
        parts = api_reference.pages()["parts.md"]
        row = "| [`Ladder`](#vukery.Ladder) | A ladder counts steps on a light group"
        expect(parts).to_contain(row)

    def it_shows_each_class_with_its_guides_example_and_its_events():
        parts = api_reference.pages()["parts.md"]
        expect(parts).to_contain("Described in [Ladders](../../modes/groups.md#ladders).")
        expect(parts).to_contain('bonus_x = Ladder("l_bonus_x", color="orange")')
        expect(parts).to_contain("**Posts** ([events](events.md)): `<name>_advanced`")

    def it_links_a_member_described_above_instead_of_repeating_it():
        parts = api_reference.pages()["parts.md"]
        also = "Also, as above: [`is_complete`](#vukery.core.groups.RunningCounter.is_complete)"
        expect(parts).to_contain(also)
        expect(parts.count("::: vukery.core.groups.RunningCounter.is_complete")).to_equal(0)

    def it_links_from_a_guides_words_to_the_guide():
        words = "Only [change them](index.md#core), as [MPF](https://missionpinball.org) does."
        section = api_reference.Section("modes/built-in/attract-and-game.md", "Attract", words)
        expect(section.summary).to_equal(
            "Only [change them](../../modes/built-in/index.md#core), as "
            "[MPF](https://missionpinball.org) does."
        )


def describe_the_api_reference_as_text():
    # llms-full.txt's: what mkdocstrings renders, for an agent to read in one file
    def it_has_each_class_with_how_its_made_and_its_members():
        parts = api_reference.text_pages()["parts.md"]

        expect(parts).to_contain("## Shot\n\n```python\nShot(hit_by: Names = (), *, lit_on:")
        expect(parts).to_contain("### light\n\n`light() -> bool`")
        expect(parts).not_to_contain(":::")

    def it_has_a_settings_default_and_docstring():
        modes = api_reference.text_pages()["modes.md"]

        expect(modes).to_contain("`priority = 100`")
