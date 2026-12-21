# A worked example

One real change in [sdlc-sandbox](https://github.com/stickleprojects/sdlc-sandbox), the public practice repo: a video catalogue for a made-up streaming site. It has been taken as far as the spec, so the later steps below say what happens without showing output.

## 1. Intent: what is the problem?

```
make new-change NAME=video-catalogue
```

In Claude Code, `/sdlc-intent` brainstorms it with you and writes [intent.md](https://github.com/stickleprojects/sdlc-sandbox/blob/main/changes/0001-video-catalogue/intent.md). An extract:

> ## Problem
>
> StreamLite has nothing to watch. A visitor who opens the home page sees only "Nothing to watch yet.", with no way to find out what videos the service offers.

It goes up as [a PR](https://github.com/stickleprojects/sdlc-sandbox/pull/6). The product owner merges it.

## 2. Spec: what must be true when it's done?

Merging the intent starts *Spec from intent*, which opens [the spec PR](https://github.com/stickleprojects/sdlc-sandbox/pull/7) with [spec.md](https://github.com/stickleprojects/sdlc-sandbox/blob/main/changes/0001-video-catalogue/spec.md): numbered requirements, and an acceptance criterion for each. For example:

> - R7. `GET /videos/<id>` for an id not in the catalogue (including malformed ids) returns a 404 response, and the id is never echoed unescaped in the response.
> - A5 (R7): a test fetches `/videos/does-not-exist` and `/videos/<script>` and checks 404 with no unescaped input echoed.

The Claude review reads it, the product owner answers its findings with `/sdlc-pr`, and merges.

## 3. Plan: how will we build it?

`/sdlc-plan` explores the code in plan mode and saves `plan.md`: the files to change, the order, how it's verified, and anything it proposes to leave untested (a *descope*, which needs a named person's approval). The engineer merges it.

## 4. Build

`/sdlc-build` writes the code and tests, then runs `make local-check` and the [verifier](../.sdlc/agents/verifier.md), which reports PASS or FAIL for each acceptance criterion and each clause of each requirement.

## 5. Review and merge

The code goes up as a PR, Claude reviews it, `/sdlc-pr` works through the findings, and a person merges.

A small bug takes a shorter route: see [the bug fast path](../.sdlc/docs/bug-fast-path.md).
