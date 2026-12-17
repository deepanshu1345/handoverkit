"""Collapse one person's several emails into one author identity.

Two sources, with different trust levels. `.mailmap` is explicit and
authoritative — git itself already resolves identity through it, so we do
too, with no confirmation needed. Everything else is a *suggestion*: same
email local-part, or a similar name, is evidence two identities are the same
person, not proof. The CLI's `handover aliases` command shows suggestions and
only merges the ones a human confirms (see spec section 7); this module
never merges on a guess by itself.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher

from handoverkit.parsing.git_log import Commit

NAME_SIMILARITY_THRESHOLD = 0.82

_MAILMAP_LINE = re.compile(
    r"""^\s*
    (?:(?P<proper_name>[^<#][^<]*?)\s+)?<(?P<proper_email>[^>]+)>
    \s*
    (?:(?P<commit_name>[^<#][^<]*?)\s+)?(?:<(?P<commit_email>[^>]+)>)?
    \s*$""",
    re.VERBOSE,
)


def parse_mailmap(text: str) -> dict[str, str]:
    """Map a raw commit email (lowercased) to the canonical email `.mailmap` names.

    Supports the two common forms:
        Proper Name <proper@email.com> <commit@email.com>
        Proper Name <proper@email.com> Commit Name <commit@email.com>
    A line naming only the proper identity (no second email) is ignored —
    there is nothing to redirect.
    """
    result: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _MAILMAP_LINE.match(line)
        if not match or not match.group("commit_email"):
            continue
        result[match.group("commit_email").lower()] = match.group("proper_email").lower()
    return result


def _local_part(email: str) -> str:
    return email.split("@", 1)[0].lower()


@dataclass(frozen=True, slots=True)
class MergeSuggestion:
    emails: frozenset[str]
    reason: str
    confidence: float


def suggest_merges(identities: Iterable[tuple[str, str]]) -> list[MergeSuggestion]:
    """Suggest, never apply: groups of (name, email) pairs that may be one person.

    `identities` is every distinct (author_name, author_email) pair seen in
    the history. Two kinds of evidence, each its own suggestion so a human
    can accept one without the other:
      - the email's local part matches another email's local part exactly
        (`bob.rao@work.com` and `bob.rao@gmail.com`);
      - the names are similar enough (`SequenceMatcher` ratio) that they are
        very likely the same person typed differently
        (`Bob Rao` vs `Bob K. Rao`), even on different emails.
    """
    pairs = list({(name.strip(), email.strip().lower()) for name, email in identities})
    suggestions: list[MergeSuggestion] = []
    seen_groups: set[frozenset[str]] = set()

    by_local_part: dict[str, set[str]] = {}
    for _, email in pairs:
        by_local_part.setdefault(_local_part(email), set()).add(email)
    for local_part, emails in by_local_part.items():
        if len(emails) > 1:
            group = frozenset(emails)
            if group not in seen_groups:
                seen_groups.add(group)
                suggestions.append(
                    MergeSuggestion(
                        emails=group,
                        reason=f"shared email local part '{local_part}'",
                        confidence=0.9,
                    )
                )

    for i, (name_a, email_a) in enumerate(pairs):
        for name_b, email_b in pairs[i + 1 :]:
            if email_a == email_b or not name_a or not name_b:
                continue
            ratio = SequenceMatcher(None, name_a.lower(), name_b.lower()).ratio()
            if ratio >= NAME_SIMILARITY_THRESHOLD:
                group = frozenset({email_a, email_b})
                if group not in seen_groups:
                    seen_groups.add(group)
                    suggestions.append(
                        MergeSuggestion(
                            emails=group,
                            reason=f"similar names '{name_a}' / '{name_b}'",
                            confidence=round(ratio, 2),
                        )
                    )

    return sorted(suggestions, key=lambda s: (-s.confidence, sorted(s.emails)))


class AliasResolver:
    """Resolves a commit to one canonical author identity.

    Built from `.mailmap` (trusted outright) plus whichever suggested groups
    a human has confirmed. Unconfirmed suggestions change nothing: an
    identity with no mailmap entry and no confirmation resolves to itself.
    """

    def __init__(
        self,
        mailmap: dict[str, str] | None = None,
        confirmed_groups: Iterable[frozenset[str]] = (),
    ) -> None:
        self._canonical: dict[str, str] = dict(mailmap or {})
        for group in confirmed_groups:
            canonical = min(group)  # deterministic: lowest email in the group
            for email in group:
                # .mailmap always wins over a similarity-based confirmation.
                self._canonical.setdefault(email.lower(), canonical)

    def resolve(self, email: str) -> str:
        return self._canonical.get(email.lower(), email.lower())

    def author_of(self, commit: Commit) -> str:
        return self.resolve(commit.author_email)
