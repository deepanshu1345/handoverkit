"""Mailmap parsing, merge suggestions, and resolving aliases to one identity."""

from __future__ import annotations

from handoverkit.knowledge.aliases import (
    AliasResolver,
    parse_mailmap,
    suggest_merges,
)


def test_a_mailmap_line_with_both_emails_redirects_the_commit_email():
    mailmap = parse_mailmap("Bob Rao <bob@work.com> <bob@personal.com>\n")

    assert mailmap == {"bob@personal.com": "bob@work.com"}


def test_a_mailmap_line_with_both_names_and_both_emails_still_resolves():
    mailmap = parse_mailmap("Bob Rao <bob@work.com> bob.r <bob@personal.com>\n")

    assert mailmap == {"bob@personal.com": "bob@work.com"}


def test_a_mailmap_line_naming_only_the_proper_identity_is_ignored():
    mailmap = parse_mailmap("Bob Rao <bob@work.com>\n")

    assert mailmap == {}


def test_mailmap_comments_and_blank_lines_are_skipped():
    mailmap = parse_mailmap("# comment\n\nBob Rao <bob@work.com> <bob@personal.com>\n")

    assert mailmap == {"bob@personal.com": "bob@work.com"}


def test_mailmap_lookup_is_case_insensitive():
    mailmap = parse_mailmap("Bob Rao <bob@work.com> <Bob@Personal.com>\n")

    assert mailmap == {"bob@personal.com": "bob@work.com"}


def test_shared_email_local_part_is_suggested():
    identities = [("Bob Rao", "bob.rao@work.com"), ("Bob Rao", "bob.rao@gmail.com")]

    suggestions = suggest_merges(identities)

    assert len(suggestions) == 1
    assert suggestions[0].emails == frozenset({"bob.rao@work.com", "bob.rao@gmail.com"})
    assert "local part" in suggestions[0].reason


def test_similar_names_on_different_emails_are_suggested():
    identities = [("Bob Rao", "br1@work.com"), ("Bob K. Rao", "br2@other.com")]

    suggestions = suggest_merges(identities)

    assert any(s.emails == frozenset({"br1@work.com", "br2@other.com"}) for s in suggestions)


def test_unrelated_names_and_emails_are_not_suggested():
    identities = [("Bob Rao", "bob@work.com"), ("Carol Lin", "carol@other.com")]

    assert suggest_merges(identities) == []


def test_the_same_identity_listed_twice_produces_no_self_suggestion():
    identities = [("Bob Rao", "bob@work.com"), ("Bob Rao", "bob@work.com")]

    assert suggest_merges(identities) == []


def test_suggestions_are_sorted_by_confidence_descending():
    identities = [
        ("Bob Rao", "bob@work.com"),
        ("Bob Rao", "bob@gmail.com"),  # exact local-part match: high confidence
        ("Bb Ra", "weird@other.com"),  # loosely similar name: lower confidence
    ]

    suggestions = suggest_merges(identities)

    assert suggestions == sorted(suggestions, key=lambda s: -s.confidence)


def test_resolver_with_no_mailmap_or_confirmations_resolves_to_itself():
    resolver = AliasResolver()

    assert resolver.resolve("bob@work.com") == "bob@work.com"
    assert resolver.resolve("Bob@Work.com") == "bob@work.com"


def test_resolver_applies_mailmap_without_confirmation():
    resolver = AliasResolver(mailmap={"bob@personal.com": "bob@work.com"})

    assert resolver.resolve("bob@personal.com") == "bob@work.com"
    assert resolver.resolve("bob@work.com") == "bob@work.com"


def test_resolver_applies_a_confirmed_similarity_group():
    resolver = AliasResolver(confirmed_groups=[frozenset({"bob@work.com", "bob@gmail.com"})])

    assert resolver.resolve("bob@work.com") == resolver.resolve("bob@gmail.com")


def test_mailmap_wins_over_a_confirmed_group_for_the_same_email():
    resolver = AliasResolver(
        mailmap={"bob@personal.com": "bob@work.com"},
        confirmed_groups=[frozenset({"bob@personal.com", "bob@old.com"})],
    )

    assert resolver.resolve("bob@personal.com") == "bob@work.com"


def test_author_of_resolves_a_commits_email(tmp_path):
    from fixtures.builder import RepoBuilder, Write

    from handoverkit.parsing.git_log import parse_log

    repo = (
        RepoBuilder(tmp_path / "r")
        .commit("Bob", Write("a.py", "x\n"), email="bob@personal.com")
        .build()
    )
    resolver = AliasResolver(mailmap={"bob@personal.com": "bob@work.com"})
    commit = next(parse_log(repo))

    assert resolver.author_of(commit) == "bob@work.com"
