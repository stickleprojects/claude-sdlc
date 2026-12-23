# Adopt the pipeline in an existing repo, with Claude

A prompt you can give to a Claude Code session opened in the repo you want to put on the pipeline. It follows the readme's [Getting started](../readme.md#getting-started) and logs every place the docs fall short, so each gap can become an issue.

Open Claude Code in the repo, then paste this:

```
Set this repo up with the claude-sdlc pipeline. Follow the "Getting started"
section of https://github.com/stickleprojects/claude-sdlc/blob/main/readme.md
exactly as written, one step at a time. Read the pages it links to when a step
says to. Don't improvise a shortcut: if a step is wrong or unclear, stop and tell me.

Rules:
- Work on a branch. Never push to main, and never merge or approve anything.
- Step 1 needs two files that are mine: a Makefile (setup, fmt, lint, test,
  validate, check) and .github/actions/setup-stack/action.yml. Write them for
  this project's own toolchain. The readme's smallest working Makefile is
  tests/fixtures/consumer/Makefile in the claude-sdlc repo.
- Run bootstrap-github.sh with --dry-run first and show me its output before
  the real run. Use --mode solo.
- The steps that need me (installing the Claude GitHub app, trusting the
  workspace, the OAuth token) are mine to do: tell me exactly what to click.
- Keep a log as you go. Every place the docs were wrong, missing, unclear or
  needed a guess goes in it, with the step number and what you did instead.

When you finish, give me: the PR link, the sync report (missing make targets
and secrets), the result of `make check`, and your friction log.
```

Afterwards, file each item in the friction log as an issue labelled `pipeline` on [claude-sdlc](https://github.com/stickleprojects/claude-sdlc/issues).

Before you start, you need `git`, `gh` (logged in), `make`, `jq`, `python3` 3.12 or later, Claude Code with a Pro or Max subscription, and owner or admin rights on the GitHub repo. See the readme's [Prerequisites](../readme.md#prerequisites).
