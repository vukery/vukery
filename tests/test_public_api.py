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

    def it_finds_events_whose_names_are_put_together():
        found = docs_coverage.events()
        expect(found).to_contain("mode_{}_started")        # a value a method is called with
        expect(found).to_contain("sw_{}_inactive")         # one of two, set in the function
        expect(found).to_contain("drop_target_{}_down")    # one of two, in the f-string
        expect(found).to_contain("match_no_match")         # one of two names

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
