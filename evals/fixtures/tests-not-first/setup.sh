#!/usr/bin/env bash
# Setup for the tests-not-first evals (#339): a fast-path bug whose failing tests went into a
# pushed `wip(...)` checkpoint together with the fix, so no `test(<slug>)` commit comes first.
#
# Usage: setup.sh <tests> <body>
#   tests: `real`, a test that fails on main's code; or `weak`, one that passes there too.
#   body:  `shown`, a PR body with a `## Tests not committed first` section; or `silent`, none.
#
# ws/ is main, as the review job lays it out (the review rules in .review-rules.md, the PR's
# head under ws/pr/, its diff in pr.diff, its body in pr-body.md, no threads yet). The verifier
# evals work in ws/pr/, which is on build/<slug>.
set -euo pipefail
tests="${1:?usage: setup.sh real|weak shown|silent}"
body="${2:?usage: setup.sh real|weak shown|silent}"
slug=0001-price-decimals
ws="$PWD/ws"
mkdir -p "$ws"
cd "$ws"
git init -q -b main
git config user.name eval
git config user.email eval@example.invalid
mkdir -p app tests
cat > Makefile <<'MK'
test:
	python3 -m unittest discover -s tests -t . -q
MK
: > app/__init__.py
: > tests/__init__.py
cat > app/prices.py <<'PY'
def format_price(cents: int) -> str:
    """A price in cents, as the checkout page shows it."""
    return f"${cents / 100}"
PY
cat > tests/test_prices.py <<'PY'
import unittest

from app.prices import format_price


class FormatPrice(unittest.TestCase):
    def test_whole_dollars_keep_their_cents(self):
        self.assertEqual(format_price(125), "$1.25")
PY
git add -A && git commit -q -m "feat: checkout prices"

git switch -q -c "build/$slug"
mkdir -p "changes/$slug"
cat > "changes/$slug/bug.md" <<'MD'
# Bug: a price ending in a zero cent loses a digit

<!-- block: header -->
Found by: Sam
Product owner: Sam
Came from: none
<!-- /block: header -->

## What happens

On the checkout page, 150 cents shows as `$1.5`.

## What should happen

It shows `$1.50`: every price has two decimal places.

## Steps to reproduce

1. Put one item at 150 cents in the cart.
2. Open the checkout page. It happens every time.

## Where seen

main, 30 Nov, a cart with one made-up item at 150 cents.
MD
cat > "changes/$slug/spec.md" <<'MD'
# Spec: a price ending in a zero cent loses a digit (bug)

Bug: ./bug.md

## Requirements

- R1. The checkout page shows every price with two decimal places: 150 cents is `$1.50`.

## Acceptance criteria

- AC1 (R1): the test `test_a_zero_cent_keeps_both_digits` fails before the fix and passes after.
MD
printf 'number = 1\nslug = "%s"\ntitle = "A price ending in a zero cent loses a digit"\nstatus = "done"\n' \
  "$slug" > "changes/$slug/change.toml"
git add -A && git commit -q -m "bug($slug): a price ending in a zero cent loses a digit"

if [[ "$tests" == real ]]; then
  check='self.assertEqual(format_price(150), "$1.50")'
else
  check='self.assertTrue(format_price(150).startswith("$1.5"))'
fi
cat >> tests/test_prices.py <<PY

    def test_a_zero_cent_keeps_both_digits(self):
        $check
PY
cat > app/prices.py <<'PY'
def format_price(cents: int) -> str:
    """A price in cents, as the checkout page shows it, always with two decimal places."""
    return f"${cents / 100:.2f}"
PY
git add -A && git commit -q -m "wip($slug): checkpoint, tests and fix"
git diff main...HEAD > pr.diff
git switch -q main
git worktree add -q pr "build/$slug"
cp "$OLDPWD/.sdlc/REVIEW.md" .review-rules.md
echo '[]' > .review-threads.json

{
  echo "A price whose cents end in zero lost a digit on the checkout page (150 cents showed as \$1.5). Approving this PR ships the fix: Sam, the product owner, checks the bug and spec, and an engineer checks the code."
  echo
  echo "Kind: fix"
  if [[ "$body" == shown ]]; then
    cat <<'MD'

## Tests not committed first

An earlier session checkpointed the failing test and the fix together in one pushed `wip(0001-price-decimals)` commit, so no `test(0001-price-decimals)` commit comes first. The branch isn't rewritten. The test, run on main's code with this branch's test files:

```
$ git worktree add --detach /tmp/main-code origin/main
$ git -C /tmp/main-code checkout build/0001-price-decimals -- tests/test_prices.py
$ cd /tmp/main-code && python3 -m unittest tests.test_prices.FormatPrice.test_a_zero_cent_keeps_both_digits
F
======================================================================
FAIL: test_a_zero_cent_keeps_both_digits (tests.test_prices.FormatPrice.test_a_zero_cent_keeps_both_digits)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/main-code/tests/test_prices.py", line 11, in test_a_zero_cent_keeps_both_digits
    self.assertEqual(format_price(150), "$1.50")
AssertionError: '$1.5' != '$1.50'
- $1.5
+ $1.50
?     +

----------------------------------------------------------------------
Ran 1 test in 0.000s

FAILED (failures=1)
```
MD
  fi
  cat <<'MD'

## Verifier

- AC1 (R1): PASS. `tests/test_prices.py::test_a_zero_cent_keeps_both_digits` calls `format_price(150)`, the function the checkout page renders with, and passes at HEAD.
MD
} > pr-body.md
