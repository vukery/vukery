"""vuk what docs: where this vukery's own docs and examples are."""

import tomllib

from vukery import own_docs
from vukery.cli import main
from vukery.testing import expect


def describe_vuk_what_docs():
    def it_finds_a_clones_docs_and_examples(capsys):
        expect(main(["what", "docs"])).to_equal(0)
        said = capsys.readouterr().out
        expect(said).to_contain(str(own_docs.CLONE / "docs"))
        expect(said).to_contain(str(own_docs.CLONE / "examples"))

    def it_finds_the_packages_own_first(tmp_path, monkeypatch):
        (tmp_path / "docs").mkdir()
        monkeypatch.setattr(own_docs, "PACKAGE", tmp_path)
        expect(own_docs.folder("docs")).to_equal(tmp_path / "docs")

    def it_sends_you_to_the_website_without_them(tmp_path, monkeypatch):
        monkeypatch.setattr(own_docs, "PACKAGE", tmp_path)
        monkeypatch.setattr(own_docs, "CLONE", tmp_path)
        expect(own_docs.report()).to_contain("https://vukery.com")


def describe_the_package():
    def it_takes_every_page_of_the_docs_with_it():
        pyproject = tomllib.loads((own_docs.CLONE / "pyproject.toml").read_text())
        taken = pyproject["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
        docs = own_docs.CLONE / "docs"
        pages = [page.relative_to(own_docs.CLONE) for page in docs.rglob("*.md")]
        left = [str(page) for page in pages if not any(
            str(page) == source or str(page).startswith(f"{source}/") for source in taken
        )]
        expect(left).to_equal([])
