# Spec: <short title>

<!-- Stage 2 (Design). Generated from intent.md with the policy skills applied.
Reviewed by the product owner; flagged concerns resolved with policy owners. -->

Intent: ./intent.md

## Summary

One paragraph restating the outcome in implementable terms.

## Requirements

Numbered, testable requirements, one `- R<n>.` bullet each. The checks read only this form:

- R1. <what the change must do>.

## Acceptance criteria

Quantifiable checks that prove each requirement, one `- AC<n> (R…):` bullet each (`- A<n>` also
reads). One added between two others takes a lowercase letter (`- AC6a`), so the rest keep their
numbers. The checks only read bullets in this form, not a numbered list:

- AC1 (R1): <command> exits 0 and prints X.

Every clause of a requirement (each separate outcome) is tested by at least one criterion. A
clause that can't be tested is listed as `- Untestable (R<n>): "<clause>" because <reason>.`

## Policy concerns

Flags raised by the policy skills, especially where policies conflict. Write "None" if none.

## Out of scope

What this change deliberately does not do.
